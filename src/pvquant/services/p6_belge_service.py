"""P6 V2 — 6.9 DSG uzlaştırma belgesi (servis). Belge önizlenir (yazmaz), kullanıcı onayıyla `p6_belge` tablosuna SÜRÜM olarak eklenir (yalnız ekleme;
kapanmış kayıt ezilmez; aynı dosya aynı döneme ikinci kez yazılmaz). Ham dosya SAKLANMAZ: yalnız ayrıştırılmış satırlar ve dosya özeti tutulur; satırları
yalnız düzenleme yetkisi olan görür, izleyici özet görür. Belge tek santral mutabakatına AKTARILMAZ; hesabın ve sözleşme dağılımının üzerine yazmaz.
Kıyasın «hesaplanan» tarafı mevcut portföy DSG dönem kaydıdır (`portfoy_sonuc`, tür «dsg»); bu servis hesap üretmez."""
from __future__ import annotations

import hashlib
import json
from datetime import date
from decimal import Decimal

from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from pvquant.db import tenant_baglami
from pvquant.ext.platform import p6_belge as pb
from pvquant.ext.platform import p6_k1

YAZAN_ROLLER = ("editor", "admin")


class BelgeYok(LookupError):
    pass


class BelgeYetki(PermissionError):
    pass


class BelgeCakisma(Exception):
    pass


def _rol(aktor: dict | None) -> str:
    r = (aktor or {}).get("role")
    if r not in YAZAN_ROLLER:
        raise BelgeYetki("Belge yüklemek için düzenleme yetkisi gerekir.")
    return r


def dsg_portfoyu(tenant_id, portfoy_id) -> dict:
    """Portföy DSG değilse belge yüklenmez (toplayıcı ve DSG kayıtları birbirine karıştırılmaz)."""
    with tenant_baglami(tenant_id) as s:
        r = s.execute(text("SELECT p.id, p.ad, p.tur, d.dsg_kodu FROM portfoy p LEFT JOIN dsg_grubu d ON d.portfoy_id = p.id WHERE p.id = CAST(:p AS uuid)"), {"p": str(portfoy_id)}).first()
    if r is None:
        raise BelgeYok("portföy bulunamadı")
    if r.tur != "dsg" or not r.dsg_kodu:
        raise pb.BelgeHatasi("Uzlaştırma belgesi yalnız DSG portföyüne yüklenir; bu portföy DSG değil ya da DSG kodu tanımlı değil.")
    return {"id": str(r.id), "ad": r.ad, "tur": r.tur, "dsg_kodu": r.dsg_kodu}


def _uyeler(tenant_id, portfoy_id, donem: str) -> list[dict]:
    from pvquant.services import portfoy_varlik_service as pv
    return [{"kod": u.get("katilimci_kodu"), "ad": u["santral"], "plant_id": str(u["plant_id"])} for u in pv.uyeler(tenant_id, portfoy_id, date(int(donem[:4]), int(donem[5:7]), 1))
            if not u.get("archived")]


def onizle(tenant_id, portfoy_id, fatura_donemi: str, icerik: bytes, dosya_adi: str | None = None, kaynak_turu: str = "diger", versiyon_donemi: str | None = None,
           revizyon: str | None = None, esleme: dict | None = None, kalem_esleme: dict | None = None, ondalik: str | None = None) -> dict:
    """Önizleme. HİÇBİR ŞEY YAZMAZ."""
    p = dsg_portfoyu(tenant_id, portfoy_id)
    fd = pb.donem_dogrula(fatura_donemi, "fatura dönemi")
    o = pb.belge_dogrula(pb.belge_oku(icerik, dosya_adi), fd, p["dsg_kodu"], _uyeler(tenant_id, p["id"], fd), kaynak_turu, versiyon_donemi or None, revizyon, esleme,
                         kalem_esleme, ondalik)
    o["portfoy"] = p
    return o


def onayla(tenant_id, aktor: dict, portfoy_id, fatura_donemi: str, icerik: bytes, kapsam_ozeti: str, bilinmeyen_onay: bool = False, **kw) -> dict:
    """Kullanıcı onayıyla yeni SÜRÜM. Önizlemedeki `kapsam_ozeti` aynen gelmeli. Bilinmeyen kalem ya da sütun varsa `bilinmeyen_onay` gerekir.
    Aynı dosya aynı döneme ikinci kez yazılmaz (ilk kaydın sürümü döner)."""
    rol = _rol(aktor)
    o = onizle(tenant_id, portfoy_id, fatura_donemi, icerik, **kw)
    if o["kapsam_ozeti"] != (kapsam_ozeti or ""):
        raise BelgeCakisma("Önizlemeden sonra dosya, eşleme ya da üyeler değişti; yeni önizleme alın.")
    if o["durum"] != "gecerli":
        raise pb.BelgeHatasi(f"Belgede {len(o['hatalar'])} hata var; hiçbir kayıt yazılmadı.")
    if o["onay_gerekli"] and not bilinmeyen_onay:
        raise pb.BelgeHatasi("Belgede bilinmeyen kalem ya da sütun var; inceleme listesini onaylamadan kaydedilmez.")
    ic = o["icerik"]; sha = o["dosya"]["sha256"]
    try:
        with tenant_baglami(tenant_id, aktor.get("sub")) as s:
            anahtar = int.from_bytes(hashlib.sha256(f"p6-belge:{tenant_id}:{portfoy_id}:{ic['fatura_donemi']}:{ic['belge_turu']}".encode()).digest()[:8], "big", signed=True)
            s.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": anahtar})
            onceki = s.execute(text("SELECT id, surum FROM p6_belge WHERE portfoy_id = CAST(:p AS uuid) AND fatura_donemi = :f AND belge_turu = :b AND dosya_sha256 = :d"),
                               {"p": str(portfoy_id), "f": ic["fatura_donemi"], "b": ic["belge_turu"], "d": sha}).first()
            if onceki is not None:
                return {"belge_id": str(onceki.id), "surum": int(onceki.surum), "tekrar": True, "not": f"Bu dosya bu döneme zaten sürüm {int(onceki.surum)} olarak kayıtlı; ikinci kez yazılmadı."}
            surum = int(s.execute(text("SELECT COALESCE(max(surum), 0) + 1 FROM p6_belge WHERE portfoy_id = CAST(:p AS uuid) AND fatura_donemi = :f AND belge_turu = :b"),
                                  {"p": str(portfoy_id), "f": ic["fatura_donemi"], "b": ic["belge_turu"]}).scalar())
            bid = s.execute(text("INSERT INTO p6_belge(tenant_id, portfoy_id, fatura_donemi, versiyon_donemi, belge_turu, kaynak_turu, revizyon, surum, dosya_sha256, dosya_adi, "
                                 "icerik_json, yukleyen_id, yukleyen_rol) VALUES(CAST(:t AS uuid), CAST(:p AS uuid), :f, :v, :b, :k, :r, :s, :d, :ad, CAST(:i AS jsonb), CAST(:a AS uuid), :rol) "
                                 "RETURNING id"),
                            {"t": str(tenant_id), "p": str(portfoy_id), "f": ic["fatura_donemi"], "v": ic["versiyon_donemi"], "b": ic["belge_turu"], "k": ic["kaynak_turu"],
                             "r": ic["revizyon"], "s": surum, "d": sha, "ad": o["dosya"]["ad"] or None,
                             "i": json.dumps({**ic, "esleme": o["esleme"], "kalem_esleme": o["kalem_esleme"], "uyarilar": o["uyarilar"], "bilinmeyen_onaylandi": bool(o["onay_gerekli"])},
                                             ensure_ascii=False), "a": str(aktor["sub"]), "rol": rol}).scalar()
    except IntegrityError:
        raise BelgeCakisma("Bu dosya bu döneme az önce kaydedildi; listeyi yenileyin.") from None
    from pvquant.services import portfoy_varlik_service as pv
    pv._iz("p6_belge_yukle", tenant_id, aktor, "p6_belge", bid, {"portfoy_id": str(portfoy_id), "fatura_donemi": ic["fatura_donemi"], "versiyon_donemi": ic["versiyon_donemi"],
                                                               "belge_turu": ic["belge_turu"], "surum": surum, "dosya_sha256": sha, "yukleyen_rol": rol})
    return {"belge_id": str(bid), "surum": surum, "tekrar": False, "belge_turu": ic["belge_turu"], "fatura_donemi": ic["fatura_donemi"], "versiyon_donemi": ic["versiyon_donemi"],
            "not": "Belge yeni sürüm olarak eklendi; önceki sürümler ve hesap kayıtları değişmedi."}


def _ozet(r) -> dict:
    ic = r.icerik_json or {}
    return {"belge_id": str(r.id), "fatura_donemi": r.fatura_donemi, "versiyon_donemi": r.versiyon_donemi, "kural_donemi": r.fatura_donemi, "nakit_donemi": r.versiyon_donemi,
            "belge_turu": r.belge_turu, "belge_turu_adi": pb.BELGE_TURU_AD[r.belge_turu], "kaynak_turu": r.kaynak_turu, "kaynak_adi": pb.KAYNAK_AD[r.kaynak_turu], "revizyon": r.revizyon,
            "surum": int(r.surum), "dosya_sha256": r.dosya_sha256, "dosya_adi": r.dosya_adi, "yukleyen_rol": r.yukleyen_rol, "yukleme_zamani": r.yukleme_zamani.isoformat(),
            "toplamlar": ic.get("toplamlar"), "uye_kirilimi": ic.get("uye_kirilimi"), "bilinmeyen_kalemler": ic.get("bilinmeyen_kalemler"), "satir_sayisi": len(ic.get("satirlar") or []),
            "etiket": pb.ETIKET_BELGE, "grup": ic.get("grup"), "birim": "TL", "isaret": ic.get("isaret")}


_SUTUN = "id, fatura_donemi, versiyon_donemi, belge_turu, kaynak_turu, revizyon, surum, dosya_sha256, dosya_adi, icerik_json, yukleyen_rol, yukleme_zamani"


def liste(tenant_id, portfoy_id, donem: str | None = None, n: int = 50) -> list[dict]:
    """Belge sürümleri (en yeni önce); satır içerikleri olmadan."""
    with tenant_baglami(tenant_id) as s:
        rows = s.execute(text(f"SELECT {_SUTUN} FROM p6_belge WHERE portfoy_id = CAST(:p AS uuid) AND (CAST(:d AS text) IS NULL OR fatura_donemi = :d) "
                              "ORDER BY fatura_donemi DESC, belge_turu, surum DESC LIMIT :n"), {"p": str(portfoy_id), "d": donem, "n": max(1, min(int(n), 200))}).fetchall()
    return [_ozet(r) for r in rows]


def getir(tenant_id, aktor: dict | None, portfoy_id, belge_id) -> dict:
    """Belge özeti; ayrıştırılmış satırlar yalnız düzenleme yetkisi olana (ham belgeye erişim sınırlı)."""
    with tenant_baglami(tenant_id) as s:
        r = s.execute(text(f"SELECT {_SUTUN} FROM p6_belge WHERE id = CAST(:b AS uuid) AND portfoy_id = CAST(:p AS uuid)"), {"b": str(belge_id), "p": str(portfoy_id)}).first()
    if r is None:
        raise BelgeYok("belge bulunamadı")
    o = _ozet(r); ic = r.icerik_json or {}
    yetkili = (aktor or {}).get("role") in YAZAN_ROLLER
    o["satirlar"] = ic.get("satirlar") if yetkili else None
    o["inceleme_listesi"] = ic.get("inceleme_listesi") if yetkili else None
    o["uye_tutarlari"] = ic.get("uye_tutarlari") if yetkili else None
    o["satir_erisimi"] = "tam" if yetkili else "Satırları yalnız düzenleme yetkisi olan görür."
    o["uyarilar"] = ic.get("uyarilar") or []
    o["_icerik"] = ic
    return o


def hesap_kaydi(tenant_id, portfoy_id, donem: str) -> dict | None:
    """Sistemde hesaplanan taraf: mevcut portföy DSG dönem kaydı (tür «dsg», dönem kodu YYYY-AA; en yeni). İşaret mevcut kuralla aynıdır (artı lehte, eksi borç).
    Kayıt yoksa None: kıyas yapılmaz (hesap burada üretilmez)."""
    from pvquant.services import portfoy_varlik_service as pv
    r = pv.son_sonuc(tenant_id, portfoy_id, "dsg", donem, azami_yas_saat=None)
    if not r:
        return None
    sj = r.get("sonuc_json") or {}; mj = r.get("meta_json") or {}
    v = (sj.get("dsg") or {}).get("edt_grup_tl")
    return {"grup_edt_tl": (Decimal(str(v)) if v is not None else None), "donem": r.get("donem_kodu"), "grup": (sj.get("portfoy") or {}).get("dsg_kodu"), "birim": "TL",
            "kural_sicili_sha": mj.get("kural_sicili_sha"), "kayit_id": str(r.get("id")), "hesap_zamani": str(r.get("hesap_zamani")), "kaynak": "portföy DSG dönem kaydı"}


def kiyasla(tenant_id, aktor: dict | None, portfoy_id, belge_id) -> dict:
    """Belge ↔ hesap kıyası. Teyitsiz 2027 döneminde hesaplanan taraf ön hesaptır (K-1): fark kesin sayılmaz, etiketiyle gösterilir."""
    b = getir(tenant_id, aktor, portfoy_id, belge_id)
    ic = b.pop("_icerik"); fd = ic["kural_donemi"]
    bas = date(int(fd[:4]), int(fd[5:7]), 1); bit = date(bas.year + (bas.month == 12), (bas.month % 12) + 1, 1)
    k1 = p6_k1.donem_durumu(bas, bit)
    # Bağımsız denetim (P22): güncel sicil eşleşmesi yalnız 2027 kuralından etkilenen dönemde zorunludur (6.3 ve 6.4 ile aynı ölçüt). Daha önceki dönemlerde hesap
    # kaydının bir kural kimliği taşıması yeter; sicil sonradan güncellendi diye eski sicille hesaplanmış 2026 kaydı «kıyaslanamaz» olmaz.
    guncel_sicil = p6_k1.kural_kimligi(date.fromisoformat(k1["donem"]["bas"]))["sicil_sha16"] if k1 else None
    o = pb.kiyas(ic, hesap_kaydi(tenant_id, portfoy_id, fd), guncel_sicil, k1["etiket"] if k1 else None)
    o["belge"] = {k: v for k, v in b.items() if k not in ("satirlar", "inceleme_listesi", "uye_tutarlari")}
    return o
