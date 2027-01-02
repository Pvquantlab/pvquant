"""Sıra 06 (01.01.2027) — KVKK arka ucu: kişisel veri dışa aktarma, kullanıcı anonimleştirme, aydınlatma onay kaydı.

Kapsam: müşteri (kiracı) kullanıcıları. PVQuant personeli (`platform_kullanicilar`) bu modülün DIŞINDADIR.

- `disa_aktar`: bir kullanıcının KENDİ kişisel verisi. Sır ve özet (parola, iki adım sırrı, kurtarma kodu, sıfırlama jetonu, API anahtarı,
  webhook sırrı, bulut kimlik bilgisi), başka kullanıcıların ve personelin verisi ile santral üretim verisi pakete GİRMEZ.
- `anonimlestir`: kalıcı silme YOK. `users.id` ve ona bağlı operasyonel kayıtlar durur; kimlik kişiye bağlanamaz hâle gelir. Tek işlemde:
  e-posta `silindi-<id>@anonim.invalid`, parola rastgele, iki adım boş, `aktif=false`, `oturum_surumu+1`, son giriş boş; kurtarma kodları,
  sıfırlama jetonları ve grup üyelikleri silinir; kiracının santrallerindeki alarm / rapor alıcı listelerinden adres çıkar;
  `denetim_izi` ve `kvkk_onay` SECURITY DEFINER `kvkk_kisi_maskele` ile maskelenir (göç v2696).
  Sistem bağlamında koşar (grup üyeliği silme ve maskeleme işlevi yalnız pvq_api'ye açık); kullanıcı önce kiracı süzgeciyle doğrulanır.
  Müşteri ucu kiracının DIŞINA yazmaz (O1, 02.01.2027): maskeleme yalnız o kiracının izinde. Başvuru kaydındaki adresin ve öteki
  kiracıların izinin maskelenmesi yalnız platform ucundadır (`platform=True`).
- `onay_*`: aydınlatma «bilgilendirildim» kaydı (açık rıza değil). Sürüm ve özet `kvkk_metin` sicilinden; metin yayımlanmadıysa kayıt alınmaz.
"""
from __future__ import annotations

import datetime as dt
import json
import secrets
import uuid

from passlib.hash import bcrypt
from sqlalchemy import text

from pvquant.db import sistem_baglami, tenant_baglami
from pvquant.services import auth_service, kvkk_metin

HARIC = ("parola özeti", "iki adımlı doğrulama sırrı", "kurtarma kodları", "parola sıfırlama jetonları", "API anahtarları",
         "webhook sırları", "bulut kimlik bilgileri", "başka kullanıcıların verisi", "PVQuant personelinin verisi", "santral üretim verisi")
IZ_AZAMI = 20_000   # dışa aktarımda denetim izi satır tavanı (aşılırsa `kesildi` işaretlenir; `toplam` gerçek sayıdır)


class OnayHatasi(Exception):
    """Onay kaydı alınamaz (metin yayımlanmadı ya da sürüm / özet güncel metinle uyuşmuyor); uç 409 döner."""


def _kimlik(deger) -> str | None:
    try:
        return str(uuid.UUID(str(deger)))
    except (ValueError, AttributeError, TypeError):
        return None


def _iso(z) -> str | None:
    return z.isoformat() if z is not None else None


def _liste(deger) -> list[str]:
    return [x for x in (deger or []) if isinstance(x, str)] if isinstance(deger, list) else []


def _sozluk(deger) -> dict:
    if isinstance(deger, dict):
        return deger
    if isinstance(deger, str) and deger:
        try:
            d = json.loads(deger)
            return d if isinstance(d, dict) else {}
        except ValueError:
            return {}
    return {}


# ---------------------------------------------------------------------------------------------- dışa aktarma
def disa_aktar(tenant_id, user_id) -> dict | None:
    """Kullanıcının kişisel veri paketi (JSON). Kullanıcı bu kiracıda yoksa None. Okumalar kiracı bağlamında (RLS); `denetim_izi`
    RLS'siz olduğundan `denetim_service.kisi_izleri` açık kiracı + aktör süzgeciyle okur."""
    from pvquant.services import denetim_service
    uid = _kimlik(user_id)
    if uid is None or _kimlik(tenant_id) is None:
        return None
    with tenant_baglami(tenant_id) as s:
        u = s.execute(text(
            "SELECT u.id, u.email, u.role, u.aktif, u.created_at, u.last_login, u.totp_aktif, t.name AS kurulus "
            "FROM users u JOIN tenants t ON t.id = u.tenant_id WHERE u.id = CAST(:u AS uuid)"), {"u": uid}).mappings().first()
        if u is None:
            return None
        eposta = (u["email"] or "").strip().lower()
        santraller = s.execute(text("SELECT id, name, params_json FROM plants ORDER BY name")).mappings().all()
        paylasimlar = s.execute(text(
            "SELECT id, plant_id, izinler, takma_ad, baslangic, bitis, iptal FROM paylasimlar "
            "WHERE kaynak_tenant = CAST(:t AS uuid) AND olusturan = CAST(:u AS uuid) ORDER BY created_at DESC"),
            {"t": str(tenant_id), "u": uid}).mappings().all()
        islemler = s.execute(text(
            "SELECT zaman, eylem, plant_id, sonuc FROM paylasim_denetim WHERE kullanici = CAST(:u AS uuid) ORDER BY zaman DESC"),
            {"u": uid}).mappings().all()
        onaylar = s.execute(text(
            "SELECT metin_turu, metin_surumu, metin_sha256, zaman, ip FROM kvkk_onay WHERE user_id = CAST(:u AS uuid) ORDER BY zaman"),
            {"u": uid}).mappings().all()
        bulut = s.execute(text(
            "SELECT plant_id, saglayici, onay_json->>'zaman' AS zaman FROM bulut_kimlik WHERE onay_json->>'aktor_id' = :u ORDER BY saglayici"),
            {"u": uid}).mappings().all()
    alici = []
    for p in santraller:
        pj = _sozluk(p["params_json"])
        for ad, liste in (("alarm", _liste(pj.get("alarm_alicilar"))), ("rapor", _liste(_sozluk(pj.get("rapor_gonderim")).get("alicilar")))):
            if eposta and any(x.strip().lower() == eposta for x in liste):
                alici.append({"santral_id": str(p["id"]), "santral": p["name"], "liste": ad})
    izler = denetim_service.kisi_izleri(tenant_id, uid, eposta, IZ_AZAMI)
    return {
        "meta": {"olusturma": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "kapsam": "kişisel veri dışa aktarımı",
                 "bicim_surumu": 1, "haric": list(HARIC)},
        "hesap": {"id": str(u["id"]), "eposta": u["email"], "rol": u["role"], "aktif": bool(u["aktif"]), "olusturma": _iso(u["created_at"]),
                  "son_giris": _iso(u["last_login"]), "iki_adim_acik": bool(u["totp_aktif"]), "kurulus": u["kurulus"]},
        "denetim_izleri": izler["islemler"],
        "giris_denemeleri": izler["denemeler"],
        "alici_listeleri": alici,
        "paylasimlar": [{"id": str(r["id"]), "santral_id": str(r["plant_id"]), "izinler": list(r["izinler"] or []), "takma_ad": r["takma_ad"],
                         "baslangic": _iso(r["baslangic"]), "bitis": _iso(r["bitis"]), "iptal": bool(r["iptal"])} for r in paylasimlar],
        "paylasim_islemleri": [{"zaman": _iso(r["zaman"]), "eylem": r["eylem"], "santral_id": str(r["plant_id"]) if r["plant_id"] else None,
                                "sonuc": r["sonuc"]} for r in islemler],
        "onay_kayitlari": {
            "aydinlatma": [{"tur": r["metin_turu"], "surum": r["metin_surumu"], "sha256": r["metin_sha256"], "zaman": _iso(r["zaman"]),
                            "ip": r["ip"]} for r in onaylar],
            "bulut_kimlik": [{"santral_id": str(r["plant_id"]), "saglayici": r["saglayici"], "zaman": r["zaman"]} for r in bulut]},
    }


# ---------------------------------------------------------------------------------------------- anonimleştirme
def _alicidan_cikar(pj: dict, eposta: str) -> dict:
    """SAF: santral ayarındaki alarm / rapor alıcı listelerinden adresi çıkarır; yalnız DEĞİŞEN üst anahtarları döndürür ({} = değişiklik yok)."""
    degisen: dict = {}
    alarm = pj.get("alarm_alicilar")
    if isinstance(alarm, list):
        kalan = [x for x in alarm if not (isinstance(x, str) and x.strip().lower() == eposta)]
        if len(kalan) != len(alarm):
            degisen["alarm_alicilar"] = kalan
    rapor = pj.get("rapor_gonderim")
    if isinstance(rapor, dict) and isinstance(rapor.get("alicilar"), list):
        kalan = [x for x in rapor["alicilar"] if not (isinstance(x, str) and x.strip().lower() == eposta)]
        if len(kalan) != len(rapor["alicilar"]):
            degisen["rapor_gonderim"] = {**rapor, "alicilar": kalan}
    return degisen


def anonimlestir(tenant_id, user_id, platform: bool = False) -> dict | None:
    """Kullanıcıyı anonimleştirir (tek işlem; yarıda kalmaz). Kullanıcı bu kiracıda yoksa None.
    ValueError: son etkin yönetici (kiracı kilitlenmesin) ya da hesap zaten anonim. Dönen sözlükte e-posta YOKTUR (yalnız sayılar).

    KAPSAM (02.01.2027, denetim bulgusu O1). Kiracı yöneticisi `POST /v1/takim` ile herhangi bir adresi ekibine ekleyebilir; bu yüzden
    müşteri yolu (`platform=False`, varsayılan) kiracının DIŞINA yazmaz: `vitrin_basvurulari` güncellenmez (platform kaydıdır) ve
    `kvkk_kisi_maskele` kiracı kimliğiyle çağrılır — yalnız bu kiracının `denetim_izi` satırları maskelenir; dönen `maskelenen`
    sözlüğünde `basvuru` anahtarı BULUNMAZ. `platform=True` yalnız platform ucundan (sahip + yeniden doğrulama) gelir: başvuru
    kaydındaki adres de maskelenir ve işlev kiracı süzgeci olmadan (platform çapı) çalışır."""
    uid, tid = _kimlik(user_id), _kimlik(tenant_id)
    if uid is None or tid is None:
        return None
    yeni = auth_service.anonim_eposta(uid)
    with sistem_baglami() as s:
        # kiracının etkin yöneticileri kilitlenir: eşzamanlı iki anonimleştirme «son yönetici» kuralını birlikte aşamasın
        yoneticiler = {str(r.id) for r in s.execute(text(
            "SELECT id FROM users WHERE tenant_id = CAST(:t AS uuid) AND role = 'admin' AND aktif FOR UPDATE"), {"t": tid})}
        r = s.execute(text("SELECT email, role, aktif FROM users WHERE id = CAST(:u AS uuid) AND tenant_id = CAST(:t AS uuid) FOR UPDATE"),
                      {"u": uid, "t": tid}).first()
        if r is None:
            return None
        if r.email == yeni:
            raise ValueError("hesap zaten anonimleştirilmiş")
        if uid in yoneticiler and len(yoneticiler) <= 1:
            raise ValueError("son etkin yönetici anonimleştirilemez — önce başka bir yönetici atayın")
        eski = (r.email or "").strip().lower()
        s.execute(text(
            "UPDATE users SET email = :e, pw_hash = :h, totp_secret = NULL, totp_zarf = NULL, totp_aktif = false, totp_son_adim = NULL, "
            "aktif = false, last_login = NULL, oturum_surumu = oturum_surumu + 1 WHERE id = CAST(:u AS uuid) AND tenant_id = CAST(:t AS uuid)"),
            {"e": yeni, "h": bcrypt.hash(secrets.token_urlsafe(32)), "u": uid, "t": tid})
        sayi = {
            "kurtarma_kodu": s.execute(text("DELETE FROM kurtarma_kodlari WHERE user_id = CAST(:u AS uuid)"), {"u": uid}).rowcount,
            "sifirlama_jetonu": s.execute(text("DELETE FROM parola_sifirlama WHERE user_id = CAST(:u AS uuid)"), {"u": uid}).rowcount,
            "grup_uyeligi": s.execute(text("DELETE FROM user_groups WHERE user_id = CAST(:u AS uuid)"), {"u": uid}).rowcount,
        }
        alici = 0
        if eski:
            santraller = s.execute(text(
                "SELECT id, params_json FROM plants WHERE tenant_id = CAST(:t AS uuid) AND position(:e in lower(coalesce(params_json::text, ''))) > 0 "
                "FOR UPDATE"), {"t": tid, "e": eski}).mappings().all()
            for p in santraller:
                degisen = _alicidan_cikar(_sozluk(p["params_json"]), eski)
                if degisen:
                    s.execute(text("UPDATE plants SET params_json = COALESCE(params_json, '{}'::jsonb) || CAST(:j AS jsonb) "
                                   "WHERE id = :p AND tenant_id = CAST(:t AS uuid)"),
                              {"j": json.dumps(degisen, ensure_ascii=False), "p": p["id"], "t": tid})
                    alici += 1
        sayi["alici_listesi_santral"] = alici
        if platform:   # kiracı dışı yazma YALNIZ platform yolunda (O1): başvuru kaydı ve öteki kiracıların izi
            sayi["basvuru"] = s.execute(text("UPDATE vitrin_basvurulari SET eposta = :y WHERE lower(eposta) = :e"),
                                        {"y": yeni, "e": eski}).rowcount if eski else 0
        sayi["denetim_izi"] = int(s.execute(text("SELECT kvkk_kisi_maskele(CAST(:u AS uuid), :e, CAST(:k AS uuid))"),
                                            {"u": uid, "e": eski, "k": None if platform else tid}).scalar() or 0)
    auth_service.oturum_onbellegi_dusur(uid)   # açık jetonlar bu süreçte anında düşer (öteki işçilerde en geç ONBELLEK_SN)
    _onayli.discard((uid, kvkk_metin.GUNCEL_SURUM))
    return {"id": uid, "tamam": True, "maskelenen": sayi}


# ---------------------------------------------------------------------------------------------- aydınlatma onayı
_onayli: set[tuple[str, str]] = set()   # (kullanıcı, sürüm): onay satırı kalıcıdır, olumlu sonuç süreç içinde tutulur (olumsuz tutulmaz)


def onayli_mi(tenant_id, user_id, surum: str | None = None) -> bool:
    """Kullanıcının güncel sürüm için onay kaydı var mı (kapı `apps/api/deps.py` bunu sorar)."""
    surum = surum or kvkk_metin.GUNCEL_SURUM
    anahtar = (str(user_id), surum)
    if anahtar in _onayli:
        return True
    if _kimlik(user_id) is None or _kimlik(tenant_id) is None:
        return False
    with tenant_baglami(tenant_id) as s:
        var = s.execute(text("SELECT 1 FROM kvkk_onay WHERE user_id = CAST(:u AS uuid) AND metin_turu = :t AND metin_surumu = :s"),
                        {"u": str(user_id), "t": kvkk_metin.METIN_TURU, "s": surum}).first() is not None
    if var:
        _onayli.add(anahtar)
    return var


def onay_onbellegi_dusur() -> None:
    _onayli.clear()


def onay_durumu(tenant_id, user_id, metin_dahil: bool = False) -> dict:
    """Güncel sürüm, metnin yayımlanıp yayımlanmadığı, kullanıcının onayı ve zorunluluk durumu. `metin_dahil` ile metnin kendisi de döner."""
    g = kvkk_metin.guncel()
    kayit = None
    if _kimlik(user_id) is not None and _kimlik(tenant_id) is not None:
        with tenant_baglami(tenant_id) as s:
            kayit = s.execute(text(
                "SELECT metin_sha256, zaman FROM kvkk_onay WHERE user_id = CAST(:u AS uuid) AND metin_turu = :t AND metin_surumu = :s"),
                {"u": str(user_id), "t": g["tur"], "s": g["surum"]}).first()
    zorunlu = kvkk_metin.zorunlu()
    out = {"tur": g["tur"], "guncel_surum": g["surum"], "metin_yayimlandi": g["yayimlandi"], "metin_sha256": g["sha256"],
           "onaylandi": kayit is not None, "onay_zamani": _iso(kayit.zaman) if kayit is not None else None,
           "zorunlu": zorunlu, "onay_gerekli": bool(zorunlu and kayit is None)}
    if metin_dahil:
        out["metin"] = kvkk_metin.metin()
    return out


def onay_kaydet(tenant_id, user_id, surum: str, sha256: str, ip: str | None = None) -> dict | None:
    """Güncel aydınlatma metni için «bilgilendirildim» kaydı. İstemcinin gönderdiği sürüm ve özet SUNUCUDAKİ güncel metinle birebir
    uyuşmalıdır (kullanıcıya gösterilen metin bu metindir); uyuşmazsa ya da metin yayımlanmadıysa OnayHatasi. Aynı sürüm ikinci kez
    onaylanırsa yeni satır açılmaz (ilk kayıt geçerlidir). Kullanıcı bu kiracıda yoksa None."""
    g = kvkk_metin.guncel()
    if not g["yayimlandi"]:
        raise OnayHatasi("aydınlatma metni henüz yayımlanmadı; onay kaydı alınamaz")
    if (surum or "").strip() != g["surum"] or (sha256 or "").strip().lower() != g["sha256"]:
        raise OnayHatasi("onay güncel aydınlatma metniyle uyuşmuyor; metni yeniden yükleyip onaylayın")
    uid = _kimlik(user_id)
    if uid is None or _kimlik(tenant_id) is None:
        return None
    with tenant_baglami(tenant_id) as s:
        yeni = s.execute(text(
            "INSERT INTO kvkk_onay(tenant_id, user_id, metin_turu, metin_surumu, metin_sha256, ip) "
            "SELECT u.tenant_id, u.id, :t, :s, :h, :ip FROM users u WHERE u.id = CAST(:u AS uuid) "
            "ON CONFLICT (user_id, metin_turu, metin_surumu) DO NOTHING RETURNING zaman"),
            {"t": g["tur"], "s": g["surum"], "h": g["sha256"], "ip": (ip or None), "u": uid}).first()
        kayit = s.execute(text(
            "SELECT metin_sha256, zaman FROM kvkk_onay WHERE user_id = CAST(:u AS uuid) AND metin_turu = :t AND metin_surumu = :s"),
            {"u": uid, "t": g["tur"], "s": g["surum"]}).first()
    if kayit is None:
        return None   # kullanıcı bu kiracıda yok
    _onayli.add((uid, g["surum"]))
    return {"tamam": True, "tur": g["tur"], "surum": g["surum"], "sha256": kayit.metin_sha256, "zaman": _iso(kayit.zaman), "yeni": yeni is not None}
