"""P6 V2 — 6.4 üye bazlı finansal dağılım belgeleri (servis). Girdi, mevcut portföy DSG dönem kaydıdır (`portfoy_sonuc`, tür «dsg»): grup tutarı, üyelerin bireysel
tutarı, KÜPST'ü, ücreti ve dağılım anahtarı oradan okunur; ham hesap yeniden yapılmaz ve değiştirilmez. Bu servis grup payını kuruş düzeyinde kapatır ve üyeye
ayrılmış belgeleri `p6_uye_belgesi` tablosunda sürümler.

Yetki: toplu görünüm (grup toplamı ve bütün üyeler) yalnız düzenleme yetkisi olana; belge üretimi ve yayımı yöneticide; yayımı üreten kişi yapamaz (ikinci
yönetici; DB tetikleyicisi de zorlar). Üye kuruluş YALNIZ kendi yayımlanmış belgesini görür (RLS); taslak ve başka üyenin belgesi görünmez."""
from __future__ import annotations

import io
import json
import zipfile
from datetime import date

from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from pvquant.db import tenant_baglami
from pvquant.ext.platform import p6_dagilim as pd_
from pvquant.ext.platform import p6_k1
from pvquant.services import p6_ayar, p6_uye_veri

YAZAN_ROLLER = ("editor", "admin")
BICIMLER = {"json": ("application/json; charset=utf-8", pd_.belge_json), "xlsx": ("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", pd_.belge_xlsx),
            "pdf": ("application/pdf", pd_.belge_pdf)}
DURUM_AD = {"taslak": "TASLAK (yayımlanmadı)", "yayimlandi": "Yayımlandı", "gecersiz": "GEÇERSİZ"}


class DagilimYok(LookupError):
    pass


class DagilimYetki(PermissionError):
    pass


class DagilimCakisma(Exception):
    pass


def _yetkili(aktor: dict | None, yonetici: bool = False) -> None:
    r = (aktor or {}).get("role")
    if r not in (("admin",) if yonetici else YAZAN_ROLLER):
        raise DagilimYetki("Bu işlem için yönetici yetkisi gerekir." if yonetici else "Toplu dağılım görünümü için düzenleme yetkisi gerekir.")


def _donem(donem: str) -> tuple[date, date]:
    try:
        y, a = int(donem[:4]), int(donem[5:7])
        if len(donem) != 7 or donem[4] != "-" or not 1 <= a <= 12:
            raise ValueError
    except (ValueError, TypeError):
        raise pd_.DagilimHatasi("dönem YYYY-AA biçiminde olmalı") from None
    bas = date(y, a, 1)
    return bas, date(y + (a == 12), (a % 12) + 1, 1)


def girdi(tenant_id, portfoy_id, donem: str) -> dict:
    """Hesap kaydından dağılım girdisi. Kayıt yoksa ya da üye adı birden çok santrale karşılık geliyorsa (kayıt adla anahtarlıdır) dağılım üretilmez."""
    from pvquant.services import portfoy_dsg_service as pds
    from pvquant.services import portfoy_varlik_service as pv
    bas, bit = _donem(donem)
    with tenant_baglami(tenant_id) as s:
        p = s.execute(text("SELECT p.id, p.ad, p.tur, d.dsg_kodu FROM portfoy p LEFT JOIN dsg_grubu d ON d.portfoy_id = p.id WHERE p.id = CAST(:p AS uuid)"), {"p": str(portfoy_id)}).first()
    if p is None:
        raise DagilimYok("portföy bulunamadı")
    r = pv.son_sonuc(tenant_id, portfoy_id, "dsg", donem, azami_yas_saat=None)
    if not r:
        raise pd_.DagilimHatasi(f"{donem} dönemi için hesap kaydı yok; dağılım hesap kaydı olmadan üretilmez.")
    sj = r.get("sonuc_json") or {}; mj = r.get("meta_json") or {}
    # Bağımsız denetim (P22) — 6.3'teki korumanın aynısı: 2027 kuralından etkilenen dönemde eski ya da eksik kural kimlikli kayıttan dağılım ve belge üretilmez.
    red = p6_k1.kayit_kimligi_reddi(mj, bas, bit)
    if red:
        raise pd_.DagilimHatasi(f"{donem} dönemi güncel kural kimliğiyle hesaplanmamış ({p6_k1.RED_METNI[red]}); yeniden hesaplanmadan dağılım ve üye belgesi üretilmez.")
    anlik = mj.get("uyelik_anlik") or []
    ad_pid: dict[str, list[str]] = {}
    for u in anlik:
        ad_pid.setdefault(u["santral"], []).append(str(u["plant_id"]))
    coklu = sorted(a for a, v in ad_pid.items() if len(set(v)) > 1)
    if coklu:
        raise pd_.DagilimHatasi("Aynı adlı birden çok üye var (" + ", ".join(coklu) + "); hesap kaydı adla anahtarlı olduğundan üye belgesi güvenle ayrılamıyor.")
    soz_satir = ((sj.get("perspektifler") or {}).get("sozlesmesel") or {}).get("satirlar") or []
    sapma = {x["santral"]: x.get("sapma_mwh") for x in ((sj.get("perspektifler") or {}).get("bagimsiz") or {}).get("satirlar") or []}
    izinler = p6_uye_veri.izin_haritasi(tenant_id, str(portfoy_id), None) if p6_ayar.kuruluslar_arasi_acik() else {}
    uyeler = []
    for x in soz_satir:
        ids = ad_pid.get(x["santral"])
        if not ids:
            raise pd_.DagilimHatasi(f"Hesap kaydındaki «{x['santral']}» üyesinin santral kimliği kayıtta yok; dağılım üretilmedi.")
        uyeler.append({"plant_id": ids[0], "ad": x["santral"], "edt_bireysel_tl": x.get("edt_bireysel_tl") or 0, "kupst_tl": x.get("kupst_tl"), "ucret_tl": x.get("ucret_tl") or 0,
                       "edt_tek_tl": x.get("edt_tek_tl"), "grup_payi_mwh": x.get("grup_payi_mwh"), "uretim_mwh": x.get("uretim_mwh"), "sapma_mwh": sapma.get(x["santral"]),
                       "uye_tenant_id": (izinler.get(ids[0]) or {}).get("kaynak_tenant_id")})
    soz = pds._sozlesme_sec(tenant_id, portfoy_id, bas)
    k1 = p6_k1.donem_durumu(bas, bit)
    return {"portfoy": {"id": str(p.id), "ad": p.ad, "tur": p.tur, "dsg_kodu": p.dsg_kodu}, "donem": donem, "grup_edt_tl": (sj.get("dsg") or {}).get("edt_grup_tl"), "uyeler": uyeler,
            "yontem": sj.get("yontem") or (soz or {}).get("dagitim_yontemi") or "sapma", "parametreler": (soz or {}).get("parametreler_json") or {}, "sozlesme": soz,
            "tur": "toplayici" if p.tur == "toplayici" else "dsg", "uyelikler_onayli": bool(anlik) and all(u.get("onay_durumu") == "onaylandi" for u in anlik),
            "k1": k1["etiket"] if k1 else None,
            "kaynak": {"kayit_id": str(r.get("id")), "hesap_zamani": str(r.get("hesap_zamani")), "tur": "portföy DSG dönem kaydı", "kural_sicili_sha": mj.get("kural_sicili_sha")}}


def hesapla(tenant_id, aktor: dict | None, portfoy_id, donem: str) -> dict:
    """Yetkili toplu görünüm: grup toplamı ve bütün üyeler. HİÇBİR ŞEY YAZMAZ."""
    _yetkili(aktor)
    g = girdi(tenant_id, portfoy_id, donem)
    d = pd_.dagilim_kur(g["grup_edt_tl"], g["uyeler"], g["yontem"], g["parametreler"], g["sozlesme"], g["tur"], g["uyelikler_onayli"], donem, g["portfoy"]["dsg_kodu"] or g["portfoy"]["ad"],
                        g["k1"], g["kaynak"])
    d["portfoy"] = g["portfoy"]
    return d


_SUTUN = "id, portfoy_id, uye_plant_id, uye_tenant_id, donem, surum, durum, etiket, icerik_json, icerik_sha256, olusturan_id, olusturma_zamani, yayimlayan_id, yayim_zamani, gecersiz_neden"


def _satir(r, icerik: bool = False) -> dict:
    ic = r.icerik_json or {}
    d = {"belge_id": str(r.id), "portfoy_id": str(r.portfoy_id), "uye_plant_id": str(r.uye_plant_id), "uye_adi": (ic.get("uye") or {}).get("ad"), "donem": r.donem, "surum": int(r.surum),
         "durum": r.durum, "durum_adi": DURUM_AD[r.durum], "etiket": r.etiket, "net_tl": ic.get("net_tl"), "olusturma_zamani": r.olusturma_zamani.isoformat(),
         "yayim_zamani": r.yayim_zamani.isoformat() if r.yayim_zamani else None, "gecersiz_neden": r.gecersiz_neden, "uye_kurulusu_gorur": bool(r.uye_tenant_id) and r.durum != "taslak"}
    if icerik:
        d["icerik"] = ic
    return d


def belgeler(tenant_id, aktor: dict | None, portfoy_id, donem: str | None = None) -> list[dict]:
    _yetkili(aktor)
    with tenant_baglami(tenant_id) as s:
        rows = s.execute(text(f"SELECT {_SUTUN} FROM p6_uye_belgesi WHERE tenant_id = CAST(:t AS uuid) AND portfoy_id = CAST(:p AS uuid) AND (CAST(:d AS text) IS NULL OR donem = :d) "
                              "ORDER BY donem DESC, uye_plant_id, surum DESC"), {"t": str(tenant_id), "p": str(portfoy_id), "d": donem}).fetchall()
    return [_satir(r) for r in rows]


def uret(tenant_id, aktor: dict, portfoy_id, donem: str) -> dict:
    """Her üye için TASLAK belge sürümü üretir (yalnız yönetici). İçeriği son geçerli sürümle aynı olan üyeye yeni sürüm açılmaz. Yayım ayrı adımdır."""
    _yetkili(aktor, yonetici=True)
    d = hesapla(tenant_id, aktor, portfoy_id, donem)
    if d["durum"] != "ok":
        raise pd_.DagilimHatasi(d.get("neden") or "Dağılım hesaplanamadı; belge üretilmedi.")
    yeni, ayni = [], []
    with tenant_baglami(tenant_id, aktor.get("sub")) as s:
        s.execute(text("SELECT pg_advisory_xact_lock(hashtext(:k))"), {"k": f"p6-uye-belgesi:{tenant_id}:{portfoy_id}:{donem}"})
        for u in d["uyeler"]:
            son = s.execute(text("SELECT id, surum, durum, icerik_json FROM p6_uye_belgesi WHERE tenant_id = CAST(:t AS uuid) AND portfoy_id = CAST(:p AS uuid) AND uye_plant_id = CAST(:u AS uuid) "
                                 "AND donem = :d ORDER BY surum DESC LIMIT 1"), {"t": str(tenant_id), "p": str(portfoy_id), "u": u["plant_id"], "d": donem}).first()
            surum = int(son.surum) + 1 if son is not None else 1
            b = pd_.uye_belgesi(d, u["plant_id"], revizyon=surum)
            if son is not None and son.durum != "gecersiz" and {**(son.icerik_json or {}), "revizyon": 0} == {**json.loads(json.dumps(b, ensure_ascii=False)), "revizyon": 0}:
                ayni.append(str(son.id)); continue
            bid = s.execute(text("INSERT INTO p6_uye_belgesi(tenant_id, portfoy_id, uye_plant_id, uye_tenant_id, donem, surum, etiket, icerik_json, icerik_sha256, olusturan_id) "
                                 "VALUES(CAST(:t AS uuid), CAST(:p AS uuid), CAST(:u AS uuid), CAST(:ut AS uuid), :d, :s, :e, CAST(:i AS jsonb), :h, CAST(:a AS uuid)) RETURNING id"),
                            {"t": str(tenant_id), "p": str(portfoy_id), "u": u["plant_id"], "ut": u.get("uye_tenant_id"), "d": donem, "s": surum, "e": b["etiket"],
                             "i": json.dumps(b, ensure_ascii=False), "h": pd_.icerik_ozeti(b), "a": str(aktor["sub"])}).scalar()
            yeni.append(str(bid))
    return {"donem": donem, "uretilen": yeni, "degismeyen": ayni, "durum": "taslak",
            "not": "Belgeler taslak olarak üretildi. Yayım için ikinci bir yöneticinin onayı gerekir; üye kuruluş taslağı görmez."}


def yayimla(tenant_id, aktor: dict, portfoy_id, belge_id) -> dict:
    """Taslağı yayımlar. Üreten kişi yayımlayamaz (servis + DB tetikleyicisi). Teyitsiz 2027 döneminin ön hesap belgesi yayımlanmaz (K-1)."""
    _yetkili(aktor, yonetici=True)
    try:
        with tenant_baglami(tenant_id, aktor.get("sub")) as s:
            r = s.execute(text(f"SELECT {_SUTUN} FROM p6_uye_belgesi WHERE id = CAST(:b AS uuid) AND tenant_id = CAST(:t AS uuid) AND portfoy_id = CAST(:p AS uuid) FOR UPDATE"),
                          {"b": str(belge_id), "t": str(tenant_id), "p": str(portfoy_id)}).first()
            if r is None:
                raise DagilimYok("belge bulunamadı")
            if r.durum != "taslak":
                raise DagilimCakisma(f"Belge «{DURUM_AD[r.durum]}» durumunda; yalnız taslak yayımlanır.")
            # Bağımsız denetim (P22, K-1): ön hesap niteliğindeki belge üye kuruluşa yayımlanmaz. Hem belgenin kendi içeriğine hem dönemin bugünkü durumuna bakılır.
            if (r.icerik_json or {}).get("k1") or p6_k1.donem_durumu(*_donem(r.donem)):
                raise DagilimCakisma(f"{p6_k1.ETIKET}: {r.donem} döneminin dengesizlik formülü için kurum teyidi bekleniyor. Ön hesap niteliğindeki belge üye kuruluşa "
                                     "yayımlanmaz; taslak olarak kalır.")
            if str(r.olusturan_id) == str(aktor.get("sub")):
                raise DagilimYetki("Belgeyi üreten kişi yayımlayamaz; ikinci bir yöneticinin onayı gerekir.")
            s.execute(text("UPDATE p6_uye_belgesi SET durum = 'yayimlandi' WHERE id = CAST(:b AS uuid)"), {"b": str(belge_id)})
            r2 = s.execute(text(f"SELECT {_SUTUN} FROM p6_uye_belgesi WHERE id = CAST(:b AS uuid)"), {"b": str(belge_id)}).first()
    except DBAPIError as e:
        raise DagilimYetki("Yayım reddedildi: " + str(getattr(e, "orig", e)).splitlines()[0][:160]) from None
    return _satir(r2)


def gecersiz_kil(tenant_id, aktor: dict, portfoy_id, donem: str, neden: str) -> dict:
    """Dönemin taslak ve yayımlanmış bütün belgelerini «geçersiz» yapar (ör. grubun geçmişe dönük dağılması). Yeni belge yine üretim + ikinci yönetici yayımı ister."""
    _yetkili(aktor, yonetici=True)
    _donem(donem)
    n = (neden or "").strip()
    if len(n) < 5 or len(n) > 300:
        raise pd_.DagilimHatasi("Geçersiz kılma nedeni 5–300 karakter olmalı.")
    with tenant_baglami(tenant_id, aktor.get("sub")) as s:
        ids = [str(x[0]) for x in s.execute(text("UPDATE p6_uye_belgesi SET durum = 'gecersiz', gecersiz_neden = :n WHERE tenant_id = CAST(:t AS uuid) AND portfoy_id = CAST(:p AS uuid) "
                                                 "AND donem = :d AND durum IN ('taslak','yayimlandi') RETURNING id"), {"n": n, "t": str(tenant_id), "p": str(portfoy_id), "d": donem})]
    return {"donem": donem, "gecersiz_kilinan": ids, "neden": n}


def _belge(s, kosul: str, prm: dict):
    r = s.execute(text(f"SELECT {_SUTUN} FROM p6_uye_belgesi WHERE {kosul}"), prm).first()
    if r is None:
        raise DagilimYok("belge bulunamadı")
    return r


def _cikti(r, fmt: str) -> dict:
    if fmt not in BICIMLER:
        raise pd_.DagilimHatasi("fmt json, xlsx ya da pdf olmalı")
    mime, yaz = BICIMLER[fmt]
    b = dict(r.icerik_json or {})
    if r.durum == "gecersiz":
        b["gecersiz_neden"] = r.gecersiz_neden
    return {"icerik": yaz(b, DURUM_AD[r.durum]), "tur_mime": mime, "ad": f"uye_dagilim_belgesi_{r.donem}_s{int(r.surum)}.{fmt}", "durum": r.durum}


def indir(tenant_id, aktor: dict | None, portfoy_id, belge_id, fmt: str = "json") -> dict:
    """Üreten kuruluşun yetkilisi için tek üyenin belgesi (taslak «TASLAK» etiketiyle)."""
    _yetkili(aktor)
    with tenant_baglami(tenant_id) as s:
        r = _belge(s, "id = CAST(:b AS uuid) AND tenant_id = CAST(:t AS uuid) AND portfoy_id = CAST(:p AS uuid)", {"b": str(belge_id), "t": str(tenant_id), "p": str(portfoy_id)})
    return _cikti(r, fmt)


def toplu_indir(tenant_id, aktor: dict | None, portfoy_id, donem: str) -> dict:
    """Tam yetkili için üyeye göre AYRILMIŞ toplu indirme: her üyenin son geçerli belgesi kendi dizininde üç biçimde. Üye dizinlerinde başka üyenin verisi yoktur;
    grup toplamı yalnız ayrı `TOPLU_GORUNUM.json` dosyasındadır (üyeye gönderilmez)."""
    _yetkili(aktor)
    toplu = hesapla(tenant_id, aktor, portfoy_id, donem)
    with tenant_baglami(tenant_id) as s:
        rows = s.execute(text(f"SELECT DISTINCT ON (uye_plant_id) {_SUTUN} FROM p6_uye_belgesi WHERE tenant_id = CAST(:t AS uuid) AND portfoy_id = CAST(:p AS uuid) AND donem = :d "
                              "AND durum <> 'gecersiz' ORDER BY uye_plant_id, surum DESC"), {"t": str(tenant_id), "p": str(portfoy_id), "d": donem}).fetchall()
    if not rows:
        raise DagilimYok("bu dönem için geçerli üye belgesi yok")
    y, a = int(donem[:4]), int(donem[5:7]); tampon = io.BytesIO()
    with zipfile.ZipFile(tampon, "w", zipfile.ZIP_DEFLATED) as z:
        def yaz(yol, b):
            zi = zipfile.ZipInfo(yol, (y, a, 1, 0, 0, 0)); zi.compress_type = zipfile.ZIP_DEFLATED; zi.external_attr = 0o644 << 16
            z.writestr(zi, b)
        for i, r in enumerate(sorted(rows, key=lambda r: str(r.uye_plant_id)), start=1):
            for fmt in ("json", "xlsx", "pdf"):
                yaz(f"UYE_{i:03d}_{str(r.uye_plant_id)[:8]}/belge.{fmt}", _cikti(r, fmt)["icerik"])
        yaz("TOPLU_GORUNUM.json", json.dumps({**toplu, "not": "Grup toplamı ve bütün üyeler: yalnız yetkili kullanım içindir; üyelere gönderilmez."}, ensure_ascii=False, indent=1).encode("utf-8"))
    return {"icerik": tampon.getvalue(), "tur_mime": "application/zip", "ad": f"uye_dagilim_belgeleri_{donem}.zip", "durum": "toplu"}


def uye_belgelerim(tenant_id, donem: str | None = None) -> list[dict]:
    """ÜYE kuruluşun görünümü: yalnız kendisine ayrılmış ve YAYIMLANMIŞ (ya da sonradan geçersiz kılınmış) belgeler. Kuruluşlar arası ayar kapalıysa boş."""
    if not p6_ayar.kuruluslar_arasi_acik():
        return []
    with tenant_baglami(tenant_id) as s:      # RLS: uye_tenant_id = bu kuruluş VE durum yayimlandi/gecersiz
        rows = s.execute(text(f"SELECT {_SUTUN} FROM p6_uye_belgesi WHERE uye_tenant_id = CAST(:t AS uuid) AND (CAST(:d AS text) IS NULL OR donem = :d) ORDER BY donem DESC, surum DESC"),
                         {"t": str(tenant_id), "d": donem}).fetchall()
    return [{k: v for k, v in _satir(r).items() if k not in ("portfoy_id", "uye_kurulusu_gorur")} for r in rows]


def uye_indir(tenant_id, belge_id, fmt: str = "json") -> dict:
    if not p6_ayar.kuruluslar_arasi_acik():
        raise DagilimYok("belge bulunamadı")
    with tenant_baglami(tenant_id) as s:
        r = _belge(s, "id = CAST(:b AS uuid) AND uye_tenant_id = CAST(:t AS uuid)", {"b": str(belge_id), "t": str(tenant_id)})
    return _cikti(r, fmt)
