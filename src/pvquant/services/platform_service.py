"""24.10 Faz 1 — PLATFORM KİMLİĞİ ve MÜŞTERİ YÖNETİMİ (PVQuant personeli).

Kimlik modeli (docs/YONETICI-PANELI-YOL-HARITASI-2026-10-24.md §3): platform kullanıcıları AYRI tabloda
(platform_kullanicilar), kiracıya bağlı değil. Jeton iddiaları {sub, kapsam:"platform", rol, sv, exp ≤ 4 sa};
müşteri jetonundan kapsamla ayrılır ve iki yüz birbirinin ucunu açamaz (deps). İki adımlı doğrulama: açıksa zorunlu;
açık değilse giriş yine olur ama yanıt `iki_adim_kurulmali: true` taşır (ilk sahip kurulumu için; Faz 2 arayüzü
kurulumu dayatır). Parola bcrypt, TOTP pyotp (valid_window=1); kurtarma kodu bu fazda yok (telefon kaybı → başka sahip
`operator_guncelle` ile 2FA'yı sıfırlar; tek sahipse CLI).

Kiracı işleri RLS dışı çalışır (platform_baglami: aktörlü, izli). Kiracı oluşturma: tenants + ilk admin (rastgele
parola, KİMSEYE gösterilmez) + 72 saatlik davet bağlantısı (parola_sifirlama tablosu, mevcut /parola-yenile akışı).
Posta yapılandırılmamışsa bağlantı yanıtta döner ki operatör elden iletsin (bir kez görünür; denetim izine YAZILMAZ)."""
from __future__ import annotations

import base64
import datetime as dt
import hashlib
import json as _json
import os
import secrets
import time
import uuid as _uuid

import jwt
import pyotp
from passlib.hash import bcrypt
from sqlalchemy import text

from pvquant.db import platform_baglami, sistem_baglami
from pvquant.guvenlik import sir as _sir  # v2.570
from pvquant.services import (
    abonelik_service,  # v2.609 (F6-A): çift yazım
    auth_service,
    yetki_service,  # v2.609 (F6-B): modül sözlüğü
)
from pvquant.services import kalite_sozlugu as _ks  # v2.598 (F4-C): flag süzgeci tek sözlükten
from pvquant.services import karne_kurali as _kk  # G3 (26.11): gölge koşu dışlaması

ROLLER = ("operator", "sahip")
JWT_SAAT = 4
DAVET_SAAT = 72
ONBELLEK_SN = 60
_ISSUER = "PVQuant Platform"
_onbellek: dict[str, tuple[float, dict | None]] = {}


class PlatformHata(ValueError):
    """Kullanıcıya gösterilebilir, 422'ye çevrilen hata."""


# ---------------- kimlik ----------------
def _jeton(row, ilk: int | None = None, yontem: str | None = None) -> str:
    """ilk: oturumun İLK giriş anı (epoch sn) — yenilemelerde taşınır; deps.platform_yetkisi MUTLAK_SAAT sonra 401 (25.10 O8).
    yontem (A3): "kurtarma" ise oturum kurtarma koduyla açıldı — hassas sahip işlemleri (yeniden_dogrula) bu oturumda 403; yenilemede taşınır."""
    iddia = {"sub": str(row.id), "kapsam": "platform", "rol": row.rol, "sv": int(row.oturum_surumu),
             "ilk": int(ilk or time.time()), "exp": dt.datetime.utcnow() + dt.timedelta(hours=JWT_SAAT)}
    if yontem:
        iddia["yontem"] = yontem
    return jwt.encode(iddia, auth_service._sir(), algorithm="HS256")


_KUKLA_HASH = bcrypt.hash("kukla-" + "x" * 16)   # yalnız zamanlama eşitlemek için; hiçbir parolayla eşleşmez


def eposta_kayitli(email: str | None) -> bool:
    """Sıra 06 (01.01.2027): başarısız giriş izi için — adres bir personel hesabına ait mi (yanıta sızmaz, yalnız ize: kayıtlı değilse
    adres düz yazılmaz, `denetim_service.eposta_ozeti` yazılır)."""
    with sistem_baglami() as s:
        return s.execute(text("SELECT 1 FROM platform_kullanicilar WHERE email=:e"), {"e": (email or "").strip().lower()}).first() is not None


def giris(email: str, sifre: str, kod: str | None = None) -> dict | None:
    """None = hatalı (varlık sızdırılmaz); {"iki_adim_gerekli": True} = parola doğru, kod şart;
    {token, rol, email, iki_adim_kurulmali} = oturum açıldı."""
    with sistem_baglami() as s:
        row = s.execute(text(
            "SELECT id, email, pw_hash, rol, aktif, totp_secret, totp_zarf, totp_son_adim, totp_aktif, oturum_surumu "
            "FROM platform_kullanicilar WHERE email=:e"), {"e": (email or "").strip().lower()}).first()
        if not row:
            bcrypt.verify(sifre or "", _KUKLA_HASH)   # 26.10 denetim-3: hesap yokken de bcrypt koşar — zamanlamayla varlık sızmasın
            return None
        dogru = bcrypt.verify(sifre or "", row.pw_hash)   # pasif hesapta da koşar (kısa devre 6 ms ↔ 280 ms varlığı ele veriyordu)
        if not row.aktif or not dogru:
            return None
    yontem = None
    kalan = None
    if row.totp_aktif:
        if not kod:
            return {"iki_adim_gerekli": True}
        sirr = _sir.oku(getattr(row, "totp_zarf", None), row.totp_secret, f"platform:{row.id}:totp")
        ok, adim = _sir.totp_dogrula(sirr, kod, getattr(row, "totp_son_adim", None))   # v2.570: tekrar koruması
        if ok:
            with sistem_baglami() as s:
                if not _adim_yaz(s, row.id, adim):
                    return None
            yontem = "totp"
        else:
            # A3 (§22-R): parola DOĞRULANDIKTAN sonra kurtarma kodu — tek kullanım, atomik; başarısızsa 'hatalı' (hangi faktörün yanlış olduğu sızmaz)
            kalan = kurtarma_tuket(str(row.id), kod)
            if kalan is None:
                return None
            yontem = "kurtarma"
    with sistem_baglami() as s:
        s.execute(text("UPDATE platform_kullanicilar SET last_login=now() WHERE id=:i"), {"i": row.id})
    y = {"token": _jeton(row, yontem=yontem), "rol": row.rol, "email": row.email, "iki_adim_kurulmali": not row.totp_aktif, "ikinci_adim": yontem}
    if yontem == "kurtarma":
        y["kurtarma_kalan"] = kalan
        y["kurtarma_uyari"] = (f"Kurtarma koduyla girdiniz; {kalan} kod kaldı. Doğrulayıcıyı yeniden kurun ya da kodları yenileyin."
                               if kalan <= KURTARMA_UYARI_ESIK else None)
    return y


def yeniden_dogrula(pid: str, sifre: str | None, kod: str | None) -> bool:
    """26.10 denetim-3 (bağımsız kontrol 1.1): hassas sahip işlemleri (sahip hesabı açma/yükseltme, başkasının 2FA'sını sıfırlama)
    çalınmış bir JETONLA yapılamasın — aktörün parolası + TOTP kodu yeniden istenir. 2FA kurulu değilse (platform kapısı zaten
    yalnız kurulum uçlarını açar) parola yetmez: False."""
    with sistem_baglami() as s:
        r = s.execute(text("SELECT pw_hash, totp_secret, totp_zarf, totp_son_adim, totp_aktif, aktif FROM platform_kullanicilar WHERE id=:i"), {"i": str(pid)}).first()
    if r is None or not r.aktif or not r.totp_aktif:
        bcrypt.verify(sifre or "", _KUKLA_HASH)
        return False
    if not bcrypt.verify(sifre or "", r.pw_hash):
        return False
    sirr = _sir.oku(getattr(r, "totp_zarf", None), r.totp_secret, f"platform:{pid}:totp")
    ok, adim = _sir.totp_dogrula(sirr, kod, getattr(r, "totp_son_adim", None))
    if not ok:
        return False
    with sistem_baglami() as s:
        return _adim_yaz(s, pid, adim)


def oturum_durumu(pid: str) -> dict | None:
    simdi = time.monotonic()
    k = _onbellek.get(str(pid))
    if k is not None and simdi - k[0] < ONBELLEK_SN:
        return k[1]
    with sistem_baglami() as s:
        r = s.execute(text("SELECT oturum_surumu, aktif, rol, email, totp_aktif FROM platform_kullanicilar WHERE id=:i"),
                      {"i": str(pid)}).first()
    # 25.10 denetim Y2: totp_aktif kapıda okunur — 2FA kurulmadan jeton yalnız kurulum uçlarını açar (deps.platform_yetkisi)
    d = None if r is None else {"sv": int(r.oturum_surumu), "aktif": bool(r.aktif), "rol": r.rol, "email": r.email,
                                "totp_aktif": bool(r.totp_aktif)}
    _onbellek[str(pid)] = (simdi, d)
    return d


def oturum_onbellegi_dusur(pid: str | None = None) -> None:
    if pid is None:
        _onbellek.clear()
    else:
        _onbellek.pop(str(pid), None)


def _surum_artir(s, pid) -> None:
    s.execute(text("UPDATE platform_kullanicilar SET oturum_surumu = oturum_surumu + 1 WHERE id=:i"), {"i": str(pid)})
    oturum_onbellegi_dusur(pid)


def oturum_yenile(pid: str, ilk: int | None = None, yontem: str | None = None) -> dict | None:
    with sistem_baglami() as s:
        row = s.execute(text("SELECT id, email, rol, aktif, totp_aktif, oturum_surumu FROM platform_kullanicilar WHERE id=:i"),
                        {"i": str(pid)}).first()
    if row is None or not row.aktif:
        return None
    return {"token": _jeton(row, ilk, yontem), "rol": row.rol, "email": row.email, "iki_adim_kurulmali": not row.totp_aktif}


def ben(pid: str) -> dict | None:
    with sistem_baglami() as s:
        r = s.execute(text("SELECT id, email, rol, totp_aktif, last_login, created_at FROM platform_kullanicilar WHERE id=:i"),
                      {"i": str(pid)}).first()
    return None if r is None else {"id": str(r.id), "email": r.email, "rol": r.rol, "totp_aktif": bool(r.totp_aktif),
                                   "son_giris": r.last_login.isoformat() if r.last_login else None,
                                   "olusturma": r.created_at.isoformat(),
                                   "kalan_kurtarma": (kurtarma_kalan(str(r.id)) if r.totp_aktif else None)}   # A3


def parola_degistir(pid: str, eski: str, yeni: str) -> None:
    if len(yeni or "") < 12:
        raise PlatformHata("yeni parola en az 12 karakter olmalı")
    with sistem_baglami() as s:
        r = s.execute(text("SELECT pw_hash FROM platform_kullanicilar WHERE id=:i AND aktif"), {"i": str(pid)}).first()
        if r is None or not bcrypt.verify(eski or "", r.pw_hash):
            raise PlatformHata("mevcut parola hatalı")
        s.execute(text("UPDATE platform_kullanicilar SET pw_hash=:h WHERE id=:i"), {"i": str(pid), "h": bcrypt.hash(yeni)})
        _surum_artir(s, pid)


def _adim_yaz(s, pid, adim: int | None) -> bool:
    """v2.570: kabul edilen TOTP adımını atomik yazar; 0 satır = eşzamanlı tekrar → red."""
    if adim is None:
        return False
    r = s.execute(text("UPDATE platform_kullanicilar SET totp_son_adim=:a WHERE id=:i AND (totp_son_adim IS NULL OR totp_son_adim < :a)"), {"a": int(adim), "i": str(pid)})
    return getattr(r, "rowcount", 1) != 0


def iki_adim_baslat(pid: str) -> dict:
    """Yeni sır üretir (etkinleştirme dogrula ile); açıksa önce kapatılmalı (bu fazda kapatma yalnız başka sahip eliyle)."""
    with sistem_baglami() as s:
        r = s.execute(text("SELECT email, totp_aktif FROM platform_kullanicilar WHERE id=:i"), {"i": str(pid)}).first()
        if r is None:
            raise PlatformHata("kullanıcı yok")
        if r.totp_aktif:
            raise PlatformHata("iki adımlı doğrulama zaten açık")
        sir = pyotp.random_base32()
        zarf, duz = _sir.sakla(sir, f"platform:{pid}:totp")   # v2.570
        s.execute(text("UPDATE platform_kullanicilar SET totp_secret=:s, totp_zarf=CAST(:z AS jsonb), totp_son_adim=NULL WHERE id=:i"), {"s": duz, "z": _json.dumps(zarf) if zarf else None, "i": str(pid)})
    uri = pyotp.totp.TOTP(sir).provisioning_uri(name=r.email, issuer_name=_ISSUER)
    return {"secret": sir, "otpauth_uri": uri}


def iki_adim_dogrula(pid: str, kod: str) -> None:
    with sistem_baglami() as s:
        r = s.execute(text("SELECT totp_secret, totp_zarf, totp_son_adim, totp_aktif FROM platform_kullanicilar WHERE id=:i"), {"i": str(pid)}).first()
        sirr = _sir.oku(getattr(r, "totp_zarf", None), getattr(r, "totp_secret", None), f"platform:{pid}:totp") if r is not None else None
        if not sirr:
            raise PlatformHata("önce kurulumu başlatın")
        ok, adim = _sir.totp_dogrula(sirr, kod, getattr(r, "totp_son_adim", None))
        if not ok or not _adim_yaz(s, pid, adim):
            raise PlatformHata("kod doğrulanamadı (aynı kod ikinci kez kullanılamaz)")
        s.execute(text("UPDATE platform_kullanicilar SET totp_aktif=true WHERE id=:i"), {"i": str(pid)})
        kodlar = _kurtarma_uret(s, str(pid))   # A3: kurulumla birlikte 10 kurtarma kodu (bir kez gösterilir)
    oturum_onbellegi_dusur(pid)   # kapı 60 sn beklemeden tam kapsamı açsın
    return {"kurtarma_kodlari": kodlar}


def parola_sifirla_cli(email: str, sifre: str) -> str:
    """26.10 denetim D4 — kilitlenme çıkışı (sunucuda, gizli girdiyle): parola yenilenir, açık oturumlar düşer, 2FA aynı kalır. Döner id."""
    if len(sifre or "") < 12:
        raise PlatformHata("parola en az 12 karakter olmalı")
    with sistem_baglami() as s:
        pid = s.execute(text("UPDATE platform_kullanicilar SET pw_hash=:h, oturum_surumu = oturum_surumu + 1 WHERE email=:e AND aktif RETURNING id"),
                        {"h": bcrypt.hash(sifre), "e": email.strip().lower()}).scalar()
    if pid is None:
        raise PlatformHata("etkin hesap bulunamadı")
    oturum_onbellegi_dusur(str(pid))
    return str(pid)


HESAP_SINIR_AD = "ygiris-hesap"   # R2: apps/api/yonetim.HESAP_SINIR_AD ile aynı dizgi (test pinler)


def iki_adim_sifirla_cli(email: str) -> str:
    """R2 (Faz 0 §24, 21.11) — kilitlenme çıkışı (sunucuda, denetimli): doğrulayıcı VE kurtarma kodları birlikte kaybolduğunda tek sahibin
    2FA'sı sıfırlanır (sır, son adım, kodlar silinir), açık oturumlar düşer; parola AYNI kalır → sonraki girişte kurulum zorunlu.
    Yalnız ETKİN hesap. Döner id. Hiçbir sır okunmaz/yazılmaz."""
    with sistem_baglami() as s:
        pid = s.execute(text("UPDATE platform_kullanicilar SET totp_secret=NULL, totp_zarf=NULL, totp_son_adim=NULL, totp_aktif=false, "
                             "oturum_surumu = oturum_surumu + 1 WHERE email=:e AND aktif RETURNING id"), {"e": (email or "").strip().lower()}).scalar()
        if pid is None:
            raise PlatformHata("etkin hesap bulunamadı")
        _kurtarma_sil(s, str(pid))
    oturum_onbellegi_dusur(str(pid))
    return str(pid)


def kilit_ac_cli(email: str) -> int:
    """R2 — hesap başına hız penceresini (10 başarısız/15 dk) sunucudan açar; silinen pencere satırı sayısını döner (0 = kilit yoktu).
    Hesap varlığına bakmaz (var olmayan e-posta da sayılıyor olabilir)."""
    from pvquant.services import kullanim_service
    return kullanim_service.pencere_sil(kullanim_service.hesap_anahtari(HESAP_SINIR_AD, email))


def _plan_dogrula(plan: str | None) -> None:
    """26.10 denetim-2: bilinmeyen plan FK hatasıyla 500 vermesin — 422 «plan yok»."""
    with sistem_baglami() as s:
        if s.execute(text("SELECT 1 FROM planlar WHERE ad = :a"), {"a": plan or ""}).first() is None:
            raise PlatformHata(f"plan yok: {plan}")


# ---------------- platform kullanıcıları (operatörler) ----------------
def ilk_sahip_olustur(email: str, sifre: str) -> str:
    """Kurulum/CLI: ilk 'sahip'. Zaten sahip varsa CLI yine açabilir (kilitlenme çıkışı) — denetim izine yazılır (çağıran)."""
    if len(sifre or "") < 12:
        raise PlatformHata("parola en az 12 karakter olmalı")
    with sistem_baglami() as s:
        return str(s.execute(text(
            "INSERT INTO platform_kullanicilar(email, pw_hash, rol) VALUES(:e, :h, 'sahip') RETURNING id"),
            {"e": email.strip().lower(), "h": bcrypt.hash(sifre)}).scalar())


def operator_listesi() -> list[dict]:
    with sistem_baglami() as s:
        rows = s.execute(text("SELECT id, email, rol, aktif, totp_aktif, last_login, created_at FROM platform_kullanicilar "
                              "ORDER BY created_at")).mappings().all()
    return [{"id": str(r["id"]), "email": r["email"], "rol": r["rol"], "aktif": bool(r["aktif"]),
             "totp_aktif": bool(r["totp_aktif"]), "son_giris": r["last_login"].isoformat() if r["last_login"] else None,
             "olusturma": r["created_at"].isoformat()} for r in rows]


def operator_ekle(email: str, rol: str) -> dict:
    """Geçici parola YALNIZ yanıtta; yeni operatör ilk girişte parolasını değiştirir ve 2FA kurar."""
    if rol not in ROLLER:
        raise PlatformHata(f"rol: {ROLLER}")
    email = (email or "").strip().lower()
    if "@" not in email:
        raise PlatformHata("geçerli e-posta gerekli")
    gecici = secrets.token_urlsafe(12)
    with sistem_baglami() as s:
        if s.execute(text("SELECT 1 FROM platform_kullanicilar WHERE email=:e"), {"e": email}).first():
            raise PlatformHata("bu e-posta zaten kayıtlı")
        pid = s.execute(text("INSERT INTO platform_kullanicilar(email, pw_hash, rol) VALUES(:e, :h, :r) RETURNING id"),
                        {"e": email, "h": bcrypt.hash(gecici), "r": rol}).scalar()
    return {"id": str(pid), "email": email, "rol": rol, "gecici_parola": gecici}


def operator_guncelle(pid: str, *, rol: str | None = None, aktif: bool | None = None, iki_adim_sifirla: bool = False) -> bool:
    if rol is not None and rol not in ROLLER:
        raise PlatformHata(f"rol: {ROLLER}")
    with sistem_baglami() as s:
        r = s.execute(text("SELECT rol, aktif FROM platform_kullanicilar WHERE id=:i"), {"i": str(pid)}).first()
        if r is None:
            return False
        dusuruyor = r.rol == "sahip" and r.aktif and ((rol is not None and rol != "sahip") or (aktif is not None and not aktif))
        if dusuruyor and int(s.execute(text("SELECT count(*) FROM platform_kullanicilar WHERE rol='sahip' AND aktif")).scalar()) <= 1:
            raise PlatformHata("son etkin sahip düşürülemez")
        s.execute(text("UPDATE platform_kullanicilar SET rol=COALESCE(:r, rol), aktif=COALESCE(:a, aktif)"
                       + (", totp_secret=NULL, totp_zarf=NULL, totp_son_adim=NULL, totp_aktif=false" if iki_adim_sifirla else "") + " WHERE id=:i"),
                  {"r": rol, "a": aktif, "i": str(pid)})
        if iki_adim_sifirla:
            _kurtarma_sil(s, str(pid))   # A3: sıfırlama kurtarma kodlarını da geçersiz kılar
        _surum_artir(s, pid)
    return True


# ---------------- kiracılar ----------------
def kiraci_listesi(aktor_id: str) -> list[dict]:
    with platform_baglami(aktor_id) as s:
        rows = s.execute(text("""
            SELECT t.id, t.name, t.plan, t.status, t.created_at, t.updated_at, t.notlar,
                   (SELECT count(*) FROM plants p WHERE p.tenant_id=t.id AND NOT p.archived) AS santral,
                   (SELECT coalesce(sum(p.capacity_kwp),0) FROM plants p WHERE p.tenant_id=t.id AND NOT p.archived) AS kwp,
                   (SELECT count(*) FROM users u WHERE u.tenant_id=t.id AND u.aktif) AS kullanici,
                   (SELECT max(u.last_login) FROM users u WHERE u.tenant_id=t.id) AS son_giris,
                   a.plan AS abonelik_plan, a.durum AS abonelik_kayit, a.bitis AS abonelik_bitis, a.pilot_bitis AS abonelik_pilot_bitis
            FROM tenants t LEFT JOIN kiraci_abonelik a ON a.tenant_id = t.id ORDER BY t.created_at""")).mappings().all()
    bugun = dt.date.today()
    return [{"id": str(r["id"]), "ad": r["name"], "plan": r["plan"], "durum": r["status"],
             "olusturma": r["created_at"].isoformat(), "guncelleme": r["updated_at"].isoformat() if r["updated_at"] else None,
             "notlar": r["notlar"], "santral": int(r["santral"]), "kurulu_guc_kwp": float(r["kwp"]),
             "kullanici": int(r["kullanici"]), "son_giris": r["son_giris"].isoformat() if r["son_giris"] else None,
             **_abonelik_ozeti(r, bugun)}
            for r in rows]


def _abonelik_ozeti(r, bugun: dt.date) -> dict:
    """P0 (26.12.2026, denetim 49 B2): Müşteriler listesinde ABONELİK durumu — `tenants.status` (etkin/askıda) kiracı hesabının durumudur,
    aboneliğin değil; iki pilot 21/23.11'de sona erdiği hâlde liste «etkin» gösteriyordu. Kural yetki_service.durum_turet'in aynısı
    (Kullanım ekranı ve abonelik kapılarıyla tek kaynak); kiraci_abonelik satırı yoksa tenants'tan türetilen sanal kayıt."""
    from pvquant.services import yetki_service as _ys
    plan_ad = r["abonelik_plan"] or r["plan"] or "pilot"
    if r["abonelik_kayit"] is not None or r["abonelik_bitis"] is not None or r["abonelik_pilot_bitis"] is not None:
        kayit = {"durum": r["abonelik_kayit"], "bitis": r["abonelik_bitis"], "pilot_bitis": r["abonelik_pilot_bitis"]}
    else:
        kayit = _ys.varsayilan_kayit(plan_ad, r["created_at"], bugun)
    durum = _ys.durum_turet(plan_ad, r["status"], kayit, bugun)
    bitis = kayit.get("pilot_bitis") if plan_ad == "pilot" else kayit.get("bitis")
    return {"abonelik_durum": durum, "abonelik_etiketi": _ys.DURUM_ETIKET[durum],
            "abonelik_bitis": bitis.isoformat() if hasattr(bitis, "isoformat") else bitis}


def kiraci_detay(aktor_id: str, tid: str) -> dict | None:
    with platform_baglami(aktor_id) as s:
        t = s.execute(text("SELECT id, name, plan, status, created_at, updated_at, notlar, yonetici_2fa_zorunlu FROM tenants WHERE id=:t"),
                      {"t": str(tid)}).mappings().first()
        if t is None:
            return None
        kullanicilar = s.execute(text(
            "SELECT id, email, role, aktif, totp_aktif, last_login, created_at FROM users WHERE tenant_id=:t ORDER BY created_at"),
            {"t": str(tid)}).mappings().all()
        santraller = s.execute(text(
            "SELECT p.id, p.name, p.capacity_kwp, p.ac_limit_kw, p.tz, p.archived, p.created_at, p.params_json, "
            f"(SELECT max(ts_utc) FILTER (WHERE ts_utc <= now()) FROM scada_hourly sh WHERE sh.plant_id=p.id AND {_ks.sql_kosulu('tazelik', 'sh')}) AS son_scada, "
            f"(SELECT max(run_at) FROM forecast_runs r WHERE r.plant_id=p.id AND {_kk.golge_disi_sql('r')}) AS son_kosu, "   # G3: gölge son koşu sayılmaz
            # P0 (26.12.2026, denetim 49 B3): bugün geçerli künye sürümü (santral_kunye_service.guncel kuralı; platform bağlamında tek sorgu)
            "k.ac_kw AS kunye_ac_kw, k.dc_kwp AS kunye_dc_kwp, k.lisans_durumu AS kunye_lisans, k.devreye_alma_tarihi AS kunye_devreye_alma, "
            "k.dogrulama AS kunye_dogrulama, k.kaynak AS kunye_kaynak, k.gecerli_bas AS kunye_gecerli_bas "
            "FROM plants p LEFT JOIN LATERAL (SELECT ac_kw, dc_kwp, lisans_durumu, devreye_alma_tarihi, dogrulama, kaynak, gecerli_bas FROM santral_kunye sk "
            "  WHERE sk.plant_id = p.id AND sk.gecerli_bas <= CURRENT_DATE AND (sk.gecerli_bit IS NULL OR sk.gecerli_bit > CURRENT_DATE) "
            "  ORDER BY sk.gecerli_bas DESC LIMIT 1) k ON true "
            "WHERE p.tenant_id=:t ORDER BY p.name"), {"t": str(tid)}).mappings().all()
    iso = lambda v: v.isoformat() if v else None  # noqa: E731
    return {"id": str(t["id"]), "ad": t["name"], "plan": t["plan"], "durum": t["status"], "notlar": t["notlar"],
            "olusturma": iso(t["created_at"]), "guncelleme": iso(t["updated_at"]), "yonetici_2fa_zorunlu": bool(t["yonetici_2fa_zorunlu"]),
            "kullanicilar": [{"id": str(u["id"]), "email": u["email"], "rol": u["role"], "aktif": bool(u["aktif"]),
                              "totp_aktif": bool(u["totp_aktif"]), "son_giris": iso(u["last_login"]), "olusturma": iso(u["created_at"])}
                             for u in kullanicilar],
            "santraller": [{"id": str(p["id"]), "ad": p["name"], "kapasite_kwp": float(p["capacity_kwp"]), "tz": p["tz"],
                            "arsivli": bool(p["archived"]), "olusturma": iso(p["created_at"]), "son_scada": iso(p["son_scada"]),
                            "son_kosu": iso(p["son_kosu"]),
                            "ac_limit_kw": float(p["ac_limit_kw"]) if p["ac_limit_kw"] is not None else None,   # P0 (26.12): plants.ac_limit_kw
                            "sinif": _sinif(p["params_json"]), "kunye": _kunye(p),
                            **{k: v for k, v in _segment(p["params_json"]).items()}} for p in santraller]}


def _sinif(params_json) -> dict:
    """P0 (26.12.2026, denetim 49 B1/B3): santral türü ve veri türü (durum_sozlugu.santral_sinifi ile aynı kural; beyan yoksa varsayılan ve
    `beyan_edildi=False`). Platform yalnız OKUR — beyan müşteri panelinden (Santralim › Ayarlar) girilir; sınıf hizmet sağlığında
    tazeliğin izlenip izlenmediğini belirler (Format Lab / PVDAQ Golden 33 beyansızken yanlış KRİTİK üretiyordu)."""
    from pvquant.services.durum_sozlugu import santral_sinifi
    c = santral_sinifi(params_json)
    return {k: c[k] for k in ("santral_turu", "veri_turu", "santral_turu_etiketi", "veri_turu_etiketi", "tazelik_izlenir", "beyan_edildi")}


def _kunye(p) -> dict | None:
    """P0 (26.12.2026): bugün geçerli künye sürümünün salt okunur özeti; künye satırı yoksa None (göç öncesi santral)."""
    if p["kunye_gecerli_bas"] is None:
        return None
    f = lambda v: None if v is None else float(v)  # noqa: E731
    d = lambda v: v.isoformat() if v is not None and hasattr(v, "isoformat") else v  # noqa: E731
    return {"ac_kw": f(p["kunye_ac_kw"]), "dc_kwp": f(p["kunye_dc_kwp"]), "lisans_durumu": p["kunye_lisans"],
            "devreye_alma_tarihi": d(p["kunye_devreye_alma"]), "dogrulama": p["kunye_dogrulama"], "kaynak": p["kunye_kaynak"],
            "gecerli_bas": d(p["kunye_gecerli_bas"])}


def _segment(params_json) -> dict:
    """v2.515: santralın piyasa segmenti ve UEVÇB kodu (params_json) — platform tablolarında görünür; yoksa None."""
    from pvquant.services.dengesizlik_service import segment_bilgisi
    sb = segment_bilgisi(params_json)
    return {"segment": sb["segment"], "uevcb": sb.get("uevcb"), "kgup_yukumlu": sb["kgup_yukumlu"]}


def _davet_baglantisi(s, user_id, saat: int) -> str:
    jeton = secrets.token_urlsafe(32)
    s.execute(text("DELETE FROM parola_sifirlama WHERE user_id=:u AND used_at IS NULL"), {"u": str(user_id)})
    s.execute(text("INSERT INTO parola_sifirlama(user_id, token_hash, expires_at) "
                   "VALUES(:u, :h, now() + make_interval(hours => :sa))"),
              {"u": str(user_id), "h": auth_service._jeton_ozet(jeton), "sa": int(saat)})
    taban = os.environ.get("PVQ_TABAN_URL") or f"https://{os.environ.get('PVQ_DOMAIN') or 'localhost'}"
    return f"{taban}/parola-yenile?jeton={jeton}"


def _davet_postala(eposta: str, firma: str, baglanti: str, saat: int, ilk: bool) -> bool:
    from pvquant.services import posta_service
    govde = ("Merhaba,\n\n"
             + (f"{firma} için PVQuant hesabınız açıldı. " if ilk else f"PVQuant ({firma}) hesabınız için parola belirleme bağlantınız hazır. ")
             + f"Parolanızı belirlemek için aşağıdaki bağlantıyı kullanın; bağlantı {saat} saat geçerlidir ve tek kez kullanılabilir:\n\n"
             + f"{baglanti}\n\n"
             + "Girişten sonra Portföy → Hesap ve ekip bölümünden iki adımlı doğrulamayı açmanızı öneririz.\n\nPVQuant")
    return posta_service.gonder(eposta, "PVQuant — hesabınız hazır" if ilk else "PVQuant — parola belirleme", govde)


def kiraci_olustur(aktor_id: str, firma: str, yonetici_eposta: str, plan: str = "pilot", rol: str | None = None) -> dict:
    firma = (firma or "").strip(); eposta = (yonetici_eposta or "").strip().lower()
    if len(firma) < 2:
        raise PlatformHata("firma adı gerekli")
    if "@" not in eposta:
        raise PlatformHata("geçerli yönetici e-postası gerekli")
    _plan_dogrula(plan)
    with platform_baglami(aktor_id) as s:
        if s.execute(text("SELECT 1 FROM users WHERE email=:e"), {"e": eposta}).first():
            raise PlatformHata("bu e-posta başka bir hesapta kayıtlı")
        if s.execute(text("SELECT 1 FROM tenants WHERE lower(name)=lower(:n)"), {"n": firma}).first():
            raise PlatformHata("bu adla bir müşteri zaten var")
        tid = s.execute(text("INSERT INTO tenants(name, plan) VALUES(:n, :p) RETURNING id"), {"n": firma, "p": plan}).scalar()
        abonelik_service.varsayilan_olustur(s, tid, plan, aktor=str(aktor_id))   # v2.609 (F6-A): çift yazım — abonelik satırı + geçmiş
        # ilk yönetici: parola RASTGELE ve kimseye gösterilmez — davet bağlantısıyla kendisi belirler
        uid = s.execute(text("INSERT INTO users(tenant_id, email, pw_hash, role) VALUES(:t, :e, :h, 'admin') RETURNING id"),
                        {"t": tid, "e": eposta, "h": bcrypt.hash(secrets.token_urlsafe(24))}).scalar()
        baglanti = _davet_baglantisi(s, uid, DAVET_SAAT)
    gonderildi = _davet_postala(eposta, firma, baglanti, DAVET_SAAT, ilk=True)
    return {"tenant_id": str(tid), "user_id": str(uid), "davet_gonderildi": gonderildi, **_baglanti_yaniti(gonderildi, baglanti, rol, "davet_baglantisi")}


def _baglanti_yaniti(gonderildi: bool, baglanti: str, rol: str | None, anahtar: str) -> dict:
    """26.10 denetim-3: posta gitmezse parola belirleme bağlantısı YALNIZ sahibe yanıtta düşer. Operatöre düşerse 24–72 saatlik
    bağlantıyla tam yazma yetkili müşteri hesabına girebilirdi (Faz 5'in «yalnız sahip, salt okunur» modeli boşa çıkar)."""
    if gonderildi:
        return {}
    if rol == "sahip":
        return {anahtar: baglanti, "not": "posta yapılandırılmamış ya da gönderilemedi; bağlantıyı elden iletin"}
    return {"not": "posta gönderilemedi; bağlantıyı yalnız sahip görebilir, sahipten isteyin"}


def kiraci_guncelle(aktor_id: str, tid: str, *, status: str | None = None, plan: str | None = None,
                    ad: str | None = None, notlar: str | None = None) -> dict | None:
    if status is not None and status not in ("active", "suspended"):
        raise PlatformHata("durum: active | suspended")
    if plan is not None:
        _plan_dogrula(plan)
    if ad is not None:
        ad = ad.strip()                     # 26.10 denetim-3 (1.3): oluşturmadaki kırpma + uzunluk kuralı güncellemede de
        if len(ad) < 2:
            raise PlatformHata("firma adı gerekli")
    with platform_baglami(aktor_id) as s:
        eski = s.execute(text("SELECT name, plan, status FROM tenants WHERE id=:t"), {"t": str(tid)}).mappings().first()
        if eski is None:
            return None
        if ad is not None and s.execute(text("SELECT 1 FROM tenants WHERE lower(name)=lower(:n) AND id<>:t"),
                                        {"n": ad, "t": str(tid)}).first():
            raise PlatformHata("bu adla bir müşteri zaten var")   # 26.10 denetim-3: oluşturmadaki benzersizlik güncellemede de
        s.execute(text("UPDATE tenants SET name=COALESCE(:n, name), plan=COALESCE(:p, plan), status=COALESCE(:s, status), "
                       "notlar=COALESCE(:no, notlar), updated_at=now() WHERE id=:t"),
                  {"n": ad, "p": plan, "s": status, "no": notlar, "t": str(tid)})
        if status is not None and status != eski["status"]:
            # askıya alma/açma: kiracının TÜM açık jetonları düşer (Faz 0 modeli), ≤60 sn içinde her işçide
            s.execute(text("UPDATE users SET oturum_surumu = oturum_surumu + 1 WHERE tenant_id=:t"), {"t": str(tid)})
        if plan is not None or status is not None:   # v2.609 (F6-A): abonelik satırı tenants ile eşzamanlı
            abonelik_service.senkron(s, tid, plan=plan, status=status, aktor=str(aktor_id))
    if status is not None and status != eski["status"]:
        auth_service.oturum_onbellegi_dusur()
    return {"eski": dict(eski), "yeni": {"name": ad or eski["name"], "plan": plan or eski["plan"], "status": status or eski["status"]}}


# ---------------- kiracı kullanıcıları ----------------
def kullanici_ara(aktor_id: str, q: str = "", limit: int = 100) -> list[dict]:
    with platform_baglami(aktor_id) as s:
        rows = s.execute(text(
            "SELECT u.id, u.email, u.role, u.aktif, u.totp_aktif, u.last_login, u.created_at, t.id AS tid, t.name AS firma "
            "FROM users u JOIN tenants t ON t.id=u.tenant_id "
            "WHERE (:q = '' OR u.email ILIKE :qq OR t.name ILIKE :qq) ORDER BY t.name, u.email LIMIT :n"),
            {"q": q or "", "qq": f"%{q}%", "n": max(1, min(int(limit), 500))}).mappings().all()
    return [{"id": str(r["id"]), "email": r["email"], "rol": r["role"], "aktif": bool(r["aktif"]), "totp_aktif": bool(r["totp_aktif"]),
             "son_giris": r["last_login"].isoformat() if r["last_login"] else None, "olusturma": r["created_at"].isoformat(),
             "tenant_id": str(r["tid"]), "firma": r["firma"]} for r in rows]


def kullanici_getir(aktor_id: str, uid: str) -> dict | None:
    with platform_baglami(aktor_id) as s:
        r = s.execute(text("SELECT u.id, u.email, u.tenant_id, u.role, u.aktif, t.name AS firma FROM users u JOIN tenants t ON t.id=u.tenant_id WHERE u.id=:i"),
                      {"i": str(uid)}).mappings().first()
    return None if r is None else {"id": str(r["id"]), "email": r["email"], "tenant_id": str(r["tenant_id"]), "rol": r["role"],
                                   "aktif": bool(r["aktif"]), "firma": r["firma"]}


def davet_gonder(aktor_id: str, uid: str, saat: int = 24, rol: str | None = None) -> dict | None:
    """Operatör eliyle parola belirleme bağlantısı (destek: 'parolamı unuttum' çalışmayanlar). Kullanıcı etkin olmalı.
    Posta gitmezse bağlantı yalnız sahibe döner (_baglanti_yaniti)."""
    from pvquant.services import posta_service
    k = kullanici_getir(aktor_id, uid)
    if k is None or not k["aktif"]:
        return None
    if rol != "sahip" and not posta_service.yapilandirildi():
        # 26.10 denetim-3 (bağımsız kontrol 3): operatör göremeyeceği jetonu üretmesin — müşterinin bekleyen bağlantısı da bozulmasın
        return {"gonderildi": False, **_baglanti_yaniti(False, "", rol, "baglanti")}
    with platform_baglami(aktor_id) as s:
        baglanti = _davet_baglantisi(s, uid, saat)
    gonderildi = _davet_postala(k["email"], k["firma"], baglanti, saat, ilk=False)
    if not gonderildi and rol != "sahip":
        with platform_baglami(aktor_id) as s:   # posta arızası: kimsenin görmeyeceği canlı jeton DB'de kalmasın
            s.execute(text("DELETE FROM parola_sifirlama WHERE user_id=:u AND used_at IS NULL"), {"u": str(uid)})
    return {"gonderildi": gonderildi, **_baglanti_yaniti(gonderildi, baglanti, rol, "baglanti")}


# ---------------- 26.10 Faz 5: planlar (uyarı kipi) ----------------
PLAN_LIMITLER = ("santral_limit", "kullanici_limit", "api_rpm_limit", "aylik_rapor_limit", "aylik_dis_api_limit",
                 "ac_mw_limit", "portfoy_limit", "aylik_isleme_saat_limit")   # v2.609 (F6-B): üç yeni kota; ac_mw ondalıklı (NUMERIC)
ONDALIKLI_LIMITLER = ("ac_mw_limit",)
LIMIT_UST = 1_000_000_000   # planlar sütunları INTEGER; «sınırsız» için None kullanılır


def plan_listesi() -> list[dict]:
    """v2.609 (F6-B): yeni kota sütunları ve plan → modül varsayılanları (plan_modulleri; salt okunur, düzenleme F6-C) da döner."""
    with sistem_baglami() as s:
        rows = s.execute(text("SELECT ad, baslik, " + ", ".join(PLAN_LIMITLER) + ", notlar, sira, "
                              "guncelleme, (SELECT count(*) FROM tenants t WHERE t.plan = p.ad) AS kiraci FROM planlar p ORDER BY sira, ad")).mappings().all()
        mods = s.execute(text("SELECT plan_ad, modul, dahil, sinir FROM plan_modulleri ORDER BY plan_ad, modul")).mappings().all()
    satir: dict[str, dict] = {}
    for m in mods:
        satir.setdefault(m["plan_ad"], {})[m["modul"]] = m

    def moduller(plan_ad: str) -> dict:   # F6-C inceleme: HER modül, sözlükteki ad/durumla (dahil olmayan da adıyla görünür); satırı yoksa dahil=false
        out = {}
        for kod, soz in yetki_service.MODULLER.items():
            m = satir.get(plan_ad, {}).get(kod)
            out[kod] = {"dahil": bool(m["dahil"]) if m else False, "sinir": m["sinir"] if m else None, "ad": soz["ad"], "durum": soz["durum"],
                        "durum_etiketi": yetki_service.MODUL_DURUM_ETIKET[soz["durum"]]}
        return out
    return [{"ad": r["ad"], "baslik": r["baslik"], **{k: (float(r[k]) if k in ONDALIKLI_LIMITLER and r[k] is not None else r[k]) for k in PLAN_LIMITLER},
             "notlar": r["notlar"], "sira": int(r["sira"]), "guncelleme": r["guncelleme"].isoformat(), "kiraci": int(r["kiraci"]),
             "moduller": moduller(r["ad"])} for r in rows]


def plan_guncelle(ad: str, *, baslik: str | None = None, notlar: str | None = None, **limitler) -> dict | None:
    """Sahip: limitleri değiştirir (None = sınırsız; negatif reddedilir). Zorlama yok — rozetler yeni eşikle çizilir."""
    alanlar = {k: v for k, v in limitler.items() if k in PLAN_LIMITLER}
    for k, v in alanlar.items():
        if v is not None and float(v) < 0:
            raise PlatformHata(f"{k} negatif olamaz")
        if v is not None and float(v) > LIMIT_UST:
            raise PlatformHata(f"{k} en çok {LIMIT_UST}")   # 26.10 denetim-3: INTEGER taşması 500 veriyordu
    if baslik is not None and not baslik.strip():
        raise PlatformHata("başlık boş olamaz")
    with sistem_baglami() as s:
        eski = s.execute(text("SELECT ad FROM planlar WHERE ad = :a"), {"a": ad}).first()
        if eski is None:
            return None
        setler = [f"{k} = :{k}" for k in alanlar] + (["baslik = :baslik"] if baslik is not None else []) + (["notlar = :notlar"] if notlar is not None else [])
        if setler:
            s.execute(text(f"UPDATE planlar SET {', '.join(setler)}, guncelleme = now() WHERE ad = :a"),
                      {"a": ad, **{k: (None if v is None else (float(v) if k in ONDALIKLI_LIMITLER else int(v))) for k, v in alanlar.items()}, "baslik": baslik, "notlar": notlar})
    return next((x for x in plan_listesi() if x["ad"] == ad), None)


def plan_modul_guncelle(ad: str, moduller: dict) -> dict | None:
    """v2.609 (F6-C, sahip): plan → modül varsayılanları; {kod: {dahil: bool, sinir: dict|None}}; sözlük dışı kod reddedilir; verilmeyen kodlar dokunulmaz."""
    for kod, m in (moduller or {}).items():
        if kod not in yetki_service.MODULLER:
            raise PlatformHata(f"bilinmeyen modül: {kod}")
        if not isinstance(m, dict) or "dahil" not in m:
            raise PlatformHata(f"{kod}: dahil alanı gerekli")
        if m.get("sinir") is not None and not isinstance(m["sinir"], dict):
            raise PlatformHata(f"{kod}: sınır nesne olmalı")
    with sistem_baglami() as s:
        if s.execute(text("SELECT 1 FROM planlar WHERE ad = :a"), {"a": ad}).first() is None:
            return None
        for kod, m in (moduller or {}).items():
            s.execute(text("INSERT INTO plan_modulleri(plan_ad, modul, dahil, sinir) VALUES (:p, :m, :d, CAST(:s AS jsonb)) "
                           "ON CONFLICT (plan_ad, modul) DO UPDATE SET dahil = EXCLUDED.dahil, sinir = EXCLUDED.sinir"),
                      {"p": ad, "m": kod, "d": bool(m["dahil"]), "s": _json.dumps(m.get("sinir"), ensure_ascii=False) if m.get("sinir") is not None else None})
    yetki_service.onbellek_dusur()
    return next((x for x in plan_listesi() if x["ad"] == ad), None)


# ---------------- 26.10 Faz 5: kimliğe bürünme (salt okunur, 15 dk) ----------------
TEMSIL_DK = 15


def temsil_jetonu(aktor_id: str, tid: str) -> dict | None:
    """Sahip → kiracıyı MÜŞTERİ GÖZÜYLE, salt okunur: kapsam müşteri, rol viewer, `temsil` = platform aktörü, 15 dk.
    deps.gecerli_kullanici temsil jetonunu yalnız GET'te kabul eder; yazma kapıları ayrıca reddeder. Denetim izi çağıranda."""
    with sistem_baglami() as s:
        t = s.execute(text("SELECT id, name, status FROM tenants WHERE id = CAST(:t AS uuid)"), {"t": str(tid)}).first()
        d = oturum_durumu(aktor_id)
    if t is None:
        return None
    if t.status != "active":
        raise PlatformHata("müşteri askıda; görüntüleme açılmaz")
    if d is None or not d["aktif"]:
        raise PlatformHata("aktör etkin değil")
    bitis = dt.datetime.utcnow() + dt.timedelta(minutes=TEMSIL_DK)
    token = jwt.encode({"sub": str(aktor_id), "tenant_id": str(t.id), "role": "viewer", "sv": int(d["sv"]),
                        "temsil": str(aktor_id), "exp": bitis}, auth_service._sir(), algorithm="HS256")
    return {"token": token, "tenant_id": str(t.id), "kiraci": t.name, "sure_dk": TEMSIL_DK,
            "bitis": bitis.replace(tzinfo=dt.timezone.utc).isoformat()}


def kiraci_durumu(tid: str) -> str | None:
    with sistem_baglami() as s:
        return s.execute(text("SELECT status FROM tenants WHERE id = CAST(:t AS uuid)"), {"t": str(tid)}).scalar()


# ---------------- A3 (Faz 0 C3-a, 21.11.2026; rapor §22-R): platform 2FA KURTARMA KODLARI ----------------
KURTARMA_ADET = 10
KURTARMA_UYARI_ESIK = 2
_KURTARMA_ALFABE = set("ABCDEFGHIJKLMNOPQRSTUVWXYZ234567")


def kurtarma_normalize(kod: str | None) -> str | None:
    """Tire/boşluk atılır, büyük harf; base32 alfabesi dışı ya da uzunluk ≠ 26 → None (TOTP 6 hanesi buraya hiç uymaz)."""
    ham = "".join(ch for ch in (kod or "").upper() if ch not in "- \t")
    return ham if len(ham) == 26 and set(ham) <= _KURTARMA_ALFABE else None


def _kurtarma_ozet(ham: str) -> str:
    return hashlib.sha256(ham.encode("ascii")).hexdigest()   # 128 bit rastgele sır → SHA-256 yeterli; tek indeksli sorgu (bcrypt: 10 aday × ~100 ms + DoS yüzeyi)


def _kurtarma_tablo_var(s) -> bool:
    """Göç v2642 uygulanmamış/geri alınmışsa tablo yoktur. Aynı işlemde to_regclass ile bakılır (istisna fırlatmaz → işlem iptal olmaz;
    QA A3 göç geri dönüşü denemesi 21.11: ProgrammingError kurulumun totp_aktif yazımını da geri alıyordu)."""
    return s.execute(text("SELECT to_regclass('platform_kurtarma_kodlari')")).scalar() is not None


def _kurtarma_uret(s, pid: str) -> list[str]:
    """10 × 128 bit (`secrets.token_bytes(16)`) → base32 26 karakter, 5'li gruplar (gösterim). Eski grup silinir. Düz kod yalnız dönüş değerinde.
    Tablo yokken (göç geri alınmış) [] döner: TOTP kurulumu tamamlanır, kurtarma dalı dürüstçe kapalı kalır."""
    if not _kurtarma_tablo_var(s):
        return []
    s.execute(text("DELETE FROM platform_kurtarma_kodlari WHERE platform_user_id = CAST(:p AS uuid)"), {"p": pid})
    grup = str(_uuid.uuid4())
    kodlar = []
    for _ in range(KURTARMA_ADET):
        ham = base64.b32encode(secrets.token_bytes(16)).decode("ascii").rstrip("=")   # 26 karakter
        s.execute(text("INSERT INTO platform_kurtarma_kodlari(platform_user_id, kod_hash, grup_id) VALUES(CAST(:p AS uuid), :h, CAST(:g AS uuid))"),
                  {"p": pid, "h": _kurtarma_ozet(ham), "g": grup})
        kodlar.append("-".join(ham[i:i + 5] for i in range(0, 26, 5)))
    return kodlar


def _kurtarma_sil(s, pid: str) -> None:
    if not _kurtarma_tablo_var(s):   # tablo yok → silinecek kod da yok
        return
    s.execute(text("DELETE FROM platform_kurtarma_kodlari WHERE platform_user_id = CAST(:p AS uuid)"), {"p": pid})


def kurtarma_kalan(pid: str) -> int:
    try:
        with sistem_baglami() as s:
            return int(s.execute(text("SELECT count(*) FROM platform_kurtarma_kodlari WHERE platform_user_id = CAST(:p AS uuid) AND kullanildi_at IS NULL"),
                                 {"p": pid}).scalar() or 0)
    except Exception:   # tablo yoksa (göç geri alınmış) 0 — TOTP yolu etkilenmez
        return 0


def kurtarma_tuket(pid: str, kod: str | None) -> int | None:
    """Parola doğrulandıktan SONRA çağrılır. Kod normalize edilip SHA-256 ile aranır; atomik UPDATE (kullanildi_at IS NULL) → yarışta yalnız biri
    geçer (tekrar koruması). Başarı: kalan kullanılmamış kod sayısı; başarısızlık/tablo yok: None. Düz kod hiçbir yere yazılmaz."""
    ham = kurtarma_normalize(kod)
    if ham is None:
        return None
    try:
        with sistem_baglami() as s:
            r = s.execute(text("UPDATE platform_kurtarma_kodlari SET kullanildi_at = now() WHERE platform_user_id = CAST(:p AS uuid) AND kod_hash = :h "
                               "AND kullanildi_at IS NULL RETURNING id"), {"p": pid, "h": _kurtarma_ozet(ham)}).first()
            if r is None:
                return None
            kalan = int(s.execute(text("SELECT count(*) FROM platform_kurtarma_kodlari WHERE platform_user_id = CAST(:p AS uuid) AND kullanildi_at IS NULL"),
                                  {"p": pid}).scalar() or 0)
            _surum_artir_yok = None  # oturum sürümü değişmez; kurtarma girişi diğer oturumları düşürmez (kullanıcı kararı: yeniden kurulumda düşer)
            return kalan
    except Exception:   # tablo yok (göç geri alınmış): kurtarma yolu dürüstçe kapalı
        return None


def kurtarma_yenile(pid: str, kod: str) -> list[str]:
    """Rotasyon: geçerli TOTP kodu ŞART (kurtarma koduyla yenileme yok); eski grup silinir, 10 yeni kod döner."""
    with sistem_baglami() as s:
        r = s.execute(text("SELECT totp_secret, totp_zarf, totp_son_adim, totp_aktif FROM platform_kullanicilar WHERE id=:i"), {"i": str(pid)}).first()
        if r is None or not r.totp_aktif:
            raise PlatformHata("iki adımlı doğrulama açık değil")
        sirr = _sir.oku(getattr(r, "totp_zarf", None), getattr(r, "totp_secret", None), f"platform:{pid}:totp")
        ok, adim = _sir.totp_dogrula(sirr, kod, getattr(r, "totp_son_adim", None))
        if not ok or not _adim_yaz(s, pid, adim):
            raise PlatformHata("kod doğrulanamadı (aynı kod ikinci kez kullanılamaz)")
        return _kurtarma_uret(s, str(pid))


def iki_adim_yeniden_kur(pid: str) -> dict:
    """Kilitlenme çıkışı (A3): kurtarma oturumunda (ya da TOTP ile yeniden doğrulanmış sahipte) eski sır ve kodlar silinir, yeni kurulum
    başlar (`iki_adim_baslat` payload'ı). Açık oturumlar düşer (sürüm artar) — ele geçirilmiş oturum yeni sırrı kuramasın."""
    with sistem_baglami() as s:
        s.execute(text("UPDATE platform_kullanicilar SET totp_secret=NULL, totp_zarf=NULL, totp_son_adim=NULL, totp_aktif=false WHERE id=:i"), {"i": str(pid)})
        _kurtarma_sil(s, str(pid))
        _surum_artir(s, pid)
    oturum_onbellegi_dusur(pid)
    return iki_adim_baslat(pid)
