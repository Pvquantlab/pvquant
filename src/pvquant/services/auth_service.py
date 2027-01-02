"""Kimlik: kayit, giris, JWT. 3 rol: viewer|editor|admin."""
from __future__ import annotations
import os, datetime as dt
import jwt
from passlib.hash import bcrypt
from sqlalchemy import text
from pvquant.db import sistem_baglami

JWT_SAAT = 12


def _sir() -> str:
    """v2.79 — bos sir gurultuyle reddedilir (gece vakasi: compose'un
    ${PVQ_JWT_SECRET:-} kalibi degiskeni BOS DIZEyle set eder; get'in
    varsayilani devreye girmez, jwt 'HMAC key must not be empty' ile
    sessizce 500 verirdi). Bos != yok: bos -> aciklamali hata;
    hic yok -> yerel dev varsayilani (davranis genisletilmedi)."""
    s = os.environ.get("PVQ_JWT_SECRET")
    if s == "":
        raise RuntimeError(
            "PVQ_JWT_SECRET BOS dize — .env'e gercek sir yazin "
            "(openssl rand -hex 32). Bos sirla oturum imzalanmaz.")
    return s if s is not None else "dev-secret-DEGISTIR"


def tenant_ve_admin_olustur(firma_adi, email, sifre):
    with sistem_baglami() as s:
        tid = s.execute(text(
            "INSERT INTO tenants(name) VALUES(:n) RETURNING id"),
            {"n": firma_adi}).scalar()
        uid = s.execute(text(
            "INSERT INTO users(tenant_id,email,pw_hash,role) "
            "VALUES(:t,:e,:h,'admin') RETURNING id"),
            {"t": tid, "e": email.lower(), "h": bcrypt.hash(sifre)}).scalar()
    return str(tid), str(uid)


def kullanici_davet(tenant_id, email, sifre, role):
    assert role in ("viewer", "editor", "admin")
    with sistem_baglami() as s:
        return str(s.execute(text(
            "INSERT INTO users(tenant_id,email,pw_hash,role) "
            "VALUES(:t,:e,:h,:r) RETURNING id"),
            {"t": tenant_id, "e": email.lower(),
             "h": bcrypt.hash(sifre), "r": role}).scalar())


def eposta_getir(user_id) -> str:
    """v2.338 — kullanıcının e-postası (2FA otpauth etiketi için; JWT'de yok)."""
    with sistem_baglami() as s:
        row = s.execute(text("SELECT email FROM users WHERE id=:i"), {"i": user_id}).first()
    if row is None:
        raise ValueError("kullanıcı yok")
    return row.email


class KiraciAskida(Exception):
    """24.10 Faz 0 — kiracı `status != 'active'`: parola doğru olsa da oturum açılmaz; uç 403 «hesap askıda» der.
    Hesap varlığı sızdırılmaz: parola YANLIŞSA yine None (hatalı) döner, askı yalnız doğru parolaya söylenir."""


_KUKLA_HASH = bcrypt.hash("kukla-" + "x" * 16)   # yalnız zamanlama eşitlemek için; hiçbir parolayla eşleşmez


def giris(email, sifre, kod=None) -> dict | None:
    with sistem_baglami() as s:
        row = s.execute(text(
            "SELECT u.id, u.tenant_id, u.pw_hash, u.role, u.aktif, u.totp_aktif, u.oturum_surumu, t.status AS kiraci_durum, t.yonetici_2fa_zorunlu "
            "FROM users u JOIN tenants t ON t.id = u.tenant_id WHERE u.email=:e"), {"e": email.lower()}).first()
        if not row:
            bcrypt.verify(sifre or "", _KUKLA_HASH)   # 26.10 denetim-3: hesap yokken de bcrypt koşar — zamanlamayla varlık sızmasın
            return None
        dogru = bcrypt.verify(sifre, row.pw_hash)   # 26.10 denetim-3: pasif hesapta da koşar — zamanlama pasifliği ele vermesin
        if not row.aktif or not dogru:
            return None   # v2.299: pasif hesap da 'hatalı' der — hesap varlığı sızdırılmaz
    if row.kiraci_durum != "active":
        raise KiraciAskida()   # 24.10 Faz 0: askıdaki kiracı giremez (parola doğrulandıktan sonra)
    # v2.338: parola doğru; iki adımlı doğrulama açıksa ikinci adım şart.
    # Kod yoksa TOKEN ÜRETİLMEZ; istemciye "kod iste" işareti döner (parola
    # doğrulaması geçildi ama oturum henüz açılmadı — last_login de yazılmaz).
    ikinci_adim = None
    if row.totp_aktif:
        if not kod:
            return {"iki_adim_gerekli": True}
        from pvquant.services import iki_adim_service
        ikinci_adim = iki_adim_service.giris_dogrula_yontem(row.id, kod)   # Faz 0 P0-08 (20.11): "totp" | "kurtarma" | None
        if ikinci_adim is None:
            return None   # yanlış kod da 'hatalı' — deneme sızdırılmaz
    with sistem_baglami() as s:
        s.execute(text("UPDATE users SET last_login=now() WHERE id=:i"),
                  {"i": row.id})
    token = jwt.encode({
        "sub": str(row.id), "tenant_id": str(row.tenant_id),
        "role": row.role, "sv": int(row.oturum_surumu),   # 24.10 Faz 0: oturum sürümü — iptal için
        "exp": dt.datetime.utcnow() + dt.timedelta(hours=JWT_SAAT)},
        _sir(), algorithm="HS256")
    return {"token": token, "user_id": str(row.id),
            "tenant_id": str(row.tenant_id), "role": row.role,
            "ikinci_adim": ikinci_adim,   # Faz 0 P0-08: kurtarma koduyla giriş denetim izinde ayrışır
            "iki_adim_kurulmali": iki_adim_kurulmali(row.role, row.totp_aktif, getattr(row, "yonetici_2fa_zorunlu", False))}   # Faz 0 P0-08: oturum_durumu ile tek formül


def iki_adim_kurulmali(role, totp_aktif, yonetici_2fa_zorunlu) -> bool:
    """Faz 0 P0-08 (inceleme): kiracı «yöneticiler için 2FA zorunlu» politikası — tek formül (giriş yanıtı ve oturum_durumu)."""
    return bool(yonetici_2fa_zorunlu) and role == "admin" and not bool(totp_aktif)


def eposta_kiracisi(email: str):
    """Faz 0 P0-08 (20.11): başarısız giriş izi için kiracı (hesap yoksa None; yanıt gövdesine sızmaz, yalnız denetim izine)."""
    with sistem_baglami() as s:
        r = s.execute(text("SELECT tenant_id FROM users WHERE email=:e"), {"e": (email or "").lower()}).first()
    return str(r.tenant_id) if r else None


def token_coz(token) -> dict | None:
    try:
        return jwt.decode(token, _sir(), algorithms=["HS256"])
    except jwt.PyJWTError:
        return None


# ---------------- 24.10 Faz 0: jeton iptali + kiracı durumu ----------------
# Jeton imzası 12 saat geçerliydi ve gecerli_kullanici DB'ye bakmıyordu: pasifleştirilen üye, rolü düşürülen üye,
# parolası sıfırlanan hesap ve askıya alınan kiracı süre dolana dek içeride kalıyordu. Şimdi her isteğin iddiaları
# kullanıcının DB'deki oturum sürümü (users.oturum_surumu), aktifliği ve kiracı durumuyla kıyaslanır. Sorgu süreç
# içinde kullanıcı başına ONBELLEK_SN saniye önbelleklenir: iptal en geç bu kadar sürede tüm işçilerde etkir;
# sürümü artıran işlemler kendi sürecinin önbelleğini anında düşürür.
ONBELLEK_SN = 60
_oturum_onbellegi: dict[str, tuple[float, dict | None]] = {}


def oturum_durumu(user_id: str) -> dict | None:
    """{sv, aktif, kiraci_durum} ya da None (kullanıcı yok)."""
    import time
    simdi = time.monotonic()
    k = _oturum_onbellegi.get(str(user_id))
    if k is not None and simdi - k[0] < ONBELLEK_SN:
        return k[1]
    with sistem_baglami() as s:
        r = s.execute(text(
            "SELECT u.oturum_surumu, u.aktif, t.status, u.role, u.totp_aktif, t.yonetici_2fa_zorunlu FROM users u "
            "JOIN tenants t ON t.id = u.tenant_id WHERE u.id = :i"), {"i": str(user_id)}).first()
    # 26.10 Faz 6 (O7): kiracı «yöneticiler için 2FA zorunlu» politikası — kapı (deps) bu alanlarla karar verir, jeton değişmez
    d = None if r is None else {"sv": int(r.oturum_surumu), "aktif": bool(r.aktif), "kiraci_durum": r.status,
                                "iki_adim_kurulmali": iki_adim_kurulmali(r.role, r.totp_aktif, r.yonetici_2fa_zorunlu)}
    _oturum_onbellegi[str(user_id)] = (simdi, d)
    return d


def oturum_onbellegi_dusur(user_id: str | None = None) -> None:
    if user_id is None:
        _oturum_onbellegi.clear()
    else:
        _oturum_onbellegi.pop(str(user_id), None)


def oturum_surumu_artir(s, user_id) -> None:
    """Aynı oturum (s) içinde: kullanıcının açık jetonlarını geçersiz kılar."""
    s.execute(text("UPDATE users SET oturum_surumu = oturum_surumu + 1 WHERE id=:i"), {"i": str(user_id)})
    oturum_onbellegi_dusur(user_id)


# ---------------- v2.299: ekip yönetimi ----------------
ROLLER = ("viewer", "editor", "admin")


def takim_listesi(tenant_id) -> list[dict]:
    with sistem_baglami() as s:
        rows = s.execute(text(
            "SELECT id, email, role, aktif, last_login, created_at, totp_aktif FROM users "
            "WHERE tenant_id=:t ORDER BY created_at"), {"t": tenant_id}).mappings().all()
    return [{"id": str(r["id"]), "email": r["email"], "rol": r["role"], "aktif": bool(r["aktif"]),
             "son_giris": r["last_login"].isoformat() if r["last_login"] else None,
             "iki_adim": bool(r["totp_aktif"]),   # v2.339: yönetici kimin 2FA'lı olduğunu görür
             "olusturma": r["created_at"].isoformat() if r["created_at"] else None} for r in rows]


def kullanici_ekle(tenant_id, email: str, role: str) -> dict:
    """Geçici parolayı SUNUCU üretir ve YALNIZ bu yanıtta gösterir (API anahtarı kalıbı);
    kullanıcı ilk girişten sonra kendi parolasını değiştirir."""
    import secrets
    email = (email or "").strip().lower()
    if role not in ROLLER:
        raise ValueError(f"rol: {ROLLER}")
    if "@" not in email or "." not in email.split("@")[-1]:
        raise ValueError("geçerli bir e-posta girin")
    with sistem_baglami() as s:
        if s.execute(text("SELECT 1 FROM users WHERE email=:e"), {"e": email}).first():
            raise ValueError("bu e-posta zaten kayıtlı")
        gecici = secrets.token_urlsafe(9)
        uid = s.execute(text(
            "INSERT INTO users(tenant_id,email,pw_hash,role) VALUES(:t,:e,:h,:r) RETURNING id"),
            {"t": tenant_id, "e": email, "h": bcrypt.hash(gecici), "r": role}).scalar()
    return {"id": str(uid), "email": email, "rol": role, "gecici_parola": gecici}


# ---------------- Sıra 06 (01.01.2027): anonimleştirilmiş hesap ----------------
ANONIM_ALAN = "anonim.invalid"   # .invalid (RFC 2606): bu adrese posta ASLA teslim edilemez


def anonim_eposta(user_id) -> str:
    """Anonimleştirilen hesabın e-posta yerine taşıdığı değer: `silindi-<id>@anonim.invalid` (benzersizlik kısıtı korunur; göç v2696'nın
    `kvkk_kisi_maskele` işlevi aynı biçimi arar — değişirse ikisi birlikte değişir)."""
    return f"silindi-{user_id}@{ANONIM_ALAN}"


def anonim_mi(user_id, email) -> bool:
    return (email or "") == anonim_eposta(str(user_id))


def _etkin_admin_sayisi(s, tenant_id) -> int:
    return int(s.execute(text(
        "SELECT count(*) FROM users WHERE tenant_id=:t AND role='admin' AND aktif"), {"t": tenant_id}).scalar())


def kullanici_guncelle(tenant_id, user_id, rol: str | None = None, aktif: bool | None = None) -> bool:
    """Rol/durum değişimi. Son etkin yönetici düşürülemez ve pasifleştirilemez — kiracı kilitlenmesin."""
    if rol is not None and rol not in ROLLER:
        raise ValueError(f"rol: {ROLLER}")
    with sistem_baglami() as s:
        r = s.execute(text("SELECT role, aktif, email FROM users WHERE id=:i AND tenant_id=:t"),
                      {"i": user_id, "t": tenant_id}).first()
        if r is None:
            return False
        if anonim_mi(user_id, r.email):   # Sıra 06: anonim hesap geri açılamaz, rolü değiştirilemez (kimlik artık bir kişiye ait değil)
            raise ValueError("anonimleştirilmiş hesap değiştirilemez")
        dusuruyor = r.role == "admin" and r.aktif and (
            (rol is not None and rol != "admin") or (aktif is not None and not aktif))
        if dusuruyor and _etkin_admin_sayisi(s, tenant_id) <= 1:
            raise ValueError("son etkin yönetici düşürülemez — önce başka bir yönetici atayın")
        s.execute(text("UPDATE users SET role=COALESCE(:r, role), aktif=COALESCE(:a, aktif) "
                       "WHERE id=:i AND tenant_id=:t"),
                  {"r": rol, "a": aktif, "i": user_id, "t": tenant_id})
        oturum_surumu_artir(s, user_id)   # 24.10 Faz 0: rol/durum değişimi açık jetonları düşürür
    return True


def parola_degistir(user_id, eski: str, yeni: str) -> None:
    """Kullanıcının KENDİ parolası: eskisi doğrulanır, yenisi ≥ 10 karakter."""
    if len(yeni or "") < 10:
        raise ValueError("yeni parola en az 10 karakter olmalı")
    with sistem_baglami() as s:
        r = s.execute(text("SELECT pw_hash FROM users WHERE id=:i AND aktif"), {"i": user_id}).first()
        if r is None or not bcrypt.verify(eski or "", r.pw_hash):
            raise ValueError("mevcut parola hatalı")
        s.execute(text("UPDATE users SET pw_hash=:h WHERE id=:i"), {"i": user_id, "h": bcrypt.hash(yeni)})
        oturum_surumu_artir(s, user_id)   # 24.10 Faz 0: parola değişince eski jetonlar düşer (bu istemci yenisini tazeler)


def oturum_yenile(user_id) -> dict | None:
    """v2.300 — geçerli oturumdan yeni jeton. Rol/durum DB'den TAZE okunur: pasifleştirilen kullanıcı
    tazeleyemez, rolü değişen yeni rolüyle devam eder. Panel açıkken oturum kayarak uzar;
    kapalı tarayıcıda 12 saatlik ömür aynen geçerlidir."""
    with sistem_baglami() as s:
        # v2.355: firma adı da döner — kabuğun hesap kutusu gerçek kiracıyı yazar
        # (koda gömülü "Meridyen Enerji" sabiti canlıda Deneme Lab girişiyle yakalandı).
        row = s.execute(text(
            "SELECT u.id, u.tenant_id, u.role, u.aktif, u.email, u.oturum_surumu, t.name AS firma, t.status AS kiraci_durum, "
            "u.totp_aktif, t.yonetici_2fa_zorunlu "
            "FROM users u JOIN tenants t ON t.id = u.tenant_id WHERE u.id=:i"),
            {"i": user_id}).first()
    if row is None or not row.aktif:
        return None
    if row.kiraci_durum != "active":
        raise KiraciAskida()   # 24.10 Faz 0
    token = jwt.encode({
        "sub": str(row.id), "tenant_id": str(row.tenant_id), "role": row.role, "sv": int(row.oturum_surumu),
        "exp": dt.datetime.utcnow() + dt.timedelta(hours=JWT_SAAT)}, _sir(), algorithm="HS256")
    return {"token": token, "role": row.role, "firma": row.firma, "email": row.email,
            "iki_adim_kurulmali": bool(row.yonetici_2fa_zorunlu) and row.role == "admin" and not bool(row.totp_aktif)}   # 26.10 Faz 6


# ---- v2.335: "şifremi unuttum" — tek kullanımlık sıfırlama jetonu ----------
# Jeton yalnız SHA-256 özetiyle saklanır (API anahtarı kalıbı); ömür 30 dk.
# İstek ucu HER e-posta için sessizce "tamam" der — hesap varlığı sızdırılmaz.

_SIFIRLAMA_DK = 30


def _jeton_ozet(jeton: str) -> str:
    import hashlib
    return hashlib.sha256((jeton or "").encode()).hexdigest()


def parola_sifirlama_istek(eposta: str) -> bool:
    """Kayıtlı ve etkin hesap varsa sıfırlama bağlantısını e-postalar.
    Dönüş yalnız log/test içindir; UÇ bu değeri istemciye SIZDIRMAZ."""
    from pvquant.services import posta_service
    eposta = (eposta or "").strip().lower()[:255]
    if not eposta:
        return False
    with sistem_baglami() as s:
        row = s.execute(text(
            "SELECT id, email FROM users WHERE email=:e AND aktif"),
            {"e": eposta}).first()
        if row is None:
            return False
        import secrets
        jeton = secrets.token_urlsafe(32)
        # kullanıcının önceki açık jetonları düşer: aynı anda tek geçerli bağlantı
        s.execute(text("DELETE FROM parola_sifirlama WHERE user_id=:u AND used_at IS NULL"),
                  {"u": row.id})
        s.execute(text(
            "INSERT INTO parola_sifirlama(user_id, token_hash, expires_at) "
            "VALUES(:u, :h, now() + make_interval(mins => :dk))"),
            {"u": row.id, "h": _jeton_ozet(jeton), "dk": _SIFIRLAMA_DK})
    taban = os.environ.get("PVQ_TABAN_URL") or f"https://{os.environ.get('PVQ_DOMAIN') or 'localhost'}"
    return posta_service.gonder(
        row.email, "PVQuant — parola sıfırlama",
        "Merhaba,\n\n"
        "PVQuant hesabınız için parola sıfırlama isteği aldık. Yeni parolanızı "
        "belirlemek için aşağıdaki bağlantıyı kullanın; bağlantı "
        f"{_SIFIRLAMA_DK} dakika geçerlidir ve tek kez kullanılabilir:\n\n"
        f"{taban}/parola-yenile?jeton={jeton}\n\n"
        "Bu isteği siz yapmadıysanız bu iletiyi yok sayabilirsiniz; "
        "parolanız değişmedi.\n\nPVQuant")


def parola_sifirla(jeton: str, yeni: str) -> None:
    """Jeton geçerliyse parolayı değiştirir; jeton kullanılmış sayılır.
    Hatalar ValueError — uç 422'ye çevirir."""
    if len(yeni or "") < 10:
        raise ValueError("yeni parola en az 10 karakter olmalı")
    with sistem_baglami() as s:
        row = s.execute(text(
            "SELECT ps.id, ps.user_id FROM parola_sifirlama ps "
            "JOIN users u ON u.id = ps.user_id AND u.aktif "
            "WHERE ps.token_hash=:h AND ps.used_at IS NULL AND ps.expires_at > now()"),
            {"h": _jeton_ozet(jeton)}).first()
        if row is None:
            raise ValueError("bağlantı geçersiz ya da süresi dolmuş")
        s.execute(text("UPDATE users SET pw_hash=:p WHERE id=:u"),
                  {"u": row.user_id, "p": bcrypt.hash(yeni)})
        oturum_surumu_artir(s, row.user_id)   # 24.10 Faz 0: sıfırlama = ele geçirilmiş oturumları da kapat
        s.execute(text("UPDATE parola_sifirlama SET used_at=now() WHERE id=:i"),
                  {"i": row.id})
