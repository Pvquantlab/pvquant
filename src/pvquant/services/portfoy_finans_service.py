"""v2.594 (Faz 3 F3-G) — PORTFÖY FİNANSAL ETKİ SERVİSİ: zamanlı üyelikle santral kümesi; santral başına Faz 2 FEM sonucu (gece kaydı ≤36 sa, yoksa anında
`ozet`, kaydedilmez); DSG portföyünde F3-D perspektifleri; saf `ext/platform/portfoy_finans.birlestir`. Uzlaştırma, tarife, FEM formülleri DOKUNULMAZ."""
from __future__ import annotations

from datetime import date, timedelta

import pandas as pd

from pvquant.ext.platform import finans as fn
from pvquant.ext.platform import portfoy_finans as pf
from pvquant.ext.turkiye import on_hesap as _oh  # K-1 (M4b)
from pvquant.services import finansal_etki_service as fe
from pvquant.services import kural_sicili_service as _kss  # v2.600 (F4-F): sonuç meta damgası
from pvquant.services import portfoy_dsg_service as sd
from pvquant.services import portfoy_tahmin_service as pt
from pvquant.services import portfoy_varlik_service as pv

SURUM = pf.SURUM


def kapanis_kaydi(tenant_id, portfoy_id, donem_kodu: str) -> dict | None:
    """Faz 3 tur 2 P1 (F-05, E-07): kapanmış ay için gece işinin yazdığı `portfoy_sonuc(tur='kapanis')` kaydı (en yüksek revizyon); yaş sınırı yok.
    14.12 P-A: `kesin=True` — kapanış tek KESİN kaynaktır (ara kaydı kesin değildir)."""
    r = pv.son_sonuc(tenant_id, portfoy_id, "kapanis", donem_kodu, azami_yas_saat=None)
    if not r:
        return None
    out = dict(r["sonuc_json"] or {})
    out["kayitli"] = True; out["kesin"] = True
    out["kayit"] = {"id": r["id"], "hesap_zamani": r["hesap_zamani"], "tur": "kapanis", "revizyon_no": r.get("revizyon_no"), "neden": r.get("neden")}
    # K-1 (M4b, ON-06): 2027 teslim günü içeren ve K-1 damgası taşımayan (M öncesi yazılmış) kapanış kaydı teyitsiz EDT içerebilir — kayıt DEĞİŞTİRİLMEZ,
    # ama KESİN sunulmaz: `kesin=False` ve makinece okunur ön hesap durumu eklenir (tutarlar kayıttaki gibi; ayrıştırılamaz → `eski_kayit`).
    bas, bit = _kss._gun(r.get("donem_bas")), _kss._gun(r.get("donem_bit"))
    if bas and bit and ((out.get("meta") or {}).get("k1") != _oh.SURUM or _oh.kesin_engeli(out)):
        d_on = out.get("on_hesap") or _oh.donem_durumu(bas, bit, eski_kayit=True)
        if d_on:
            out["kesin"] = False; out["on_hesap"] = d_on
    return out


ARA_KAYIT_AZAMI_YAS_SAAT = 30.0   # 14.12 P-A: gece işi (04:05 TSİ) kaydı ertesi gece yenilenene dek taze sayılır; daha eskisi okunmaz (bayat değer servis edilmez)
ARA_KAYIT_NOTU = "Gece hesabı (ara kayıt): kesinleşmemiş dönem sonucu; bugünün saatleri dâhil değildir, kapanış kaydı ayrıdır."


def ara_kaydi(tenant_id, portfoy_id, donem_kodu: str, azami_yas_saat: float | None = ARA_KAYIT_AZAMI_YAS_SAAT) -> dict | None:
    """14.12.2026 P-A (portföy soğuk açılış): gece işinin (`_portfoy_isi`, `pfs.donem(kapanis_oku=False)`) aynı dönem için yazdığı
    `portfoy_sonuc(tur='finans')` kaydı — AYNI hesap yolu, AYNI formül/eşikler; yalnız önceden hesaplanmış. Kapanış DEĞİLDİR: `kesin=False`,
    `ara=True`, `ara_not` taşır; `azami_yas_saat`ten eski kayıt okunmaz (bayat/eksik değer kesin gibi servis edilmez → None, anında hesap sürer)."""
    r = pv.son_sonuc(tenant_id, portfoy_id, "finans", donem_kodu, azami_yas_saat=azami_yas_saat)
    if not r:
        return None
    out = dict(r["sonuc_json"] or {})
    if out.get("durum") != "ok":
        return None
    # M4 (MT-405 / PT-1001): 2027 kuralından etkilenen dönemde (dönem kodunun TAKVİM son günü ya da kaydın yazıldığı andaki son günü ≥ 01.01.2027) kayıt
    # bugünkü kural siciliyle yazılmamışsa (eski ya da boş kimlik) kullanılmaz → None, çağıran anında hesaplar. `donem_bit` hariç uçtur (son gün = bit − 1).
    # Takvim sonu saatten bağımsızdır (duvar saatine bakılmaz): yıl sınırını geçen hafta, 2027 saati dolmadan önce de «etkilenen» sayılır (temkinli).
    kayit_bit = _kss._gun(r.get("donem_bit"))
    try:
        istenen_son = fn.donem_cozumle(donem_kodu, date(9000, 1, 1), tz=fn.IST_AD)["takvim_bit"] - timedelta(days=1)
    except (ValueError, KeyError, OverflowError):
        istenen_son = None
    if _kss.ara_kayit_reddi(out.get("meta") or r.get("meta_json"), istenen_son, (kayit_bit - timedelta(days=1)) if kayit_bit else None):
        return None
    out["kayitli"] = True; out["ara"] = True; out["kesin"] = False; out["ara_not"] = ARA_KAYIT_NOTU
    out["kayit"] = {"id": r["id"], "hesap_zamani": r["hesap_zamani"], "tur": "finans", "revizyon_no": r.get("revizyon_no"), "neden": r.get("neden")}
    return out


def donem(tenant_id, portfoy_id, kod: str | None = None, uretim: str | None = None, bugun: date | None = None, tarih: date | None = None, taze: bool = False,
          dsg_sonuc: dict | None = None, gorunum: str = "santraller", kapanis_oku: bool = True) -> dict:
    """v2.601 (F4-G): `dsg_sonuc` verilirse DSG perspektifi yeniden hesaplanmaz (gece işi DSG dönemini bir kez hesaplar, iki kayda paylaştırır).
    Faz 3 tur 2 P1: kapanmış ayda önce kapanış kaydı okunur (taze değilse); santral sonucu kayıtlı (≤36 sa) ve F0 biçimliyse (cikti ≥ 1.2) kullanılır,
    aksi hâlde HAFİF anında hesap (toplama girmeyen kalemler atlanır; kaydedilmez). Eski biçimli kayıt toplanmaz (FD-02)."""
    bugun = bugun or pd.Timestamp.now(tz=fn.IST_AD).date()
    dn = fn.donem_cozumle(kod, bugun, tz=fn.IST_AD)
    uyelik_tarihi = tarih or min(dn["bit"] - timedelta(days=1), bugun)
    try:
        p_bilgi = pv.portfoy(tenant_id, portfoy_id, uyelik_tarihi)
    except pv.PortfoyHatasi:
        return {"durum": "portfoy_yok", "not": "Portföy bulunamadı."}
    if kapanis_oku and not taze and dn["bit"] <= bugun:   # kapanış kaydı okunamazsa (geçersiz kimlik, bağlantı) anında hesap sürer
        try:
            k = kapanis_kaydi(tenant_id, portfoy_id, dn["kod"])
            if k and k.get("durum") == "ok" and (k.get("meta") or {}).get("gorunum", "santraller") == gorunum:
                return k
        except Exception:   # noqa: BLE001
            pass
    if kapanis_oku and not taze:   # 14.12 P-A: kapanış yoksa (süren ay ya da kapanışı henüz üretilememiş ay) TAZE gece kaydı — ara, kesin değil
        try:
            a = ara_kaydi(tenant_id, portfoy_id, dn["kod"])
            if a and (a.get("meta") or {}).get("gorunum", "santraller") == gorunum:
                return a
        except Exception:   # noqa: BLE001
            pass
    plants = pt.santraller(tenant_id, portfoy_id, uyelik_tarihi)
    if not plants:
        return {"durum": "uye_yok", "portfoy_id": str(portfoy_id), "donem_kodu": dn["kod"], "not": "Bu tarihte portföyün geçerli üyesi yok."}
    ozetler, kaynak = {}, {}
    kimlik_reddi: list[str] = []   # M4: kural kimliği uymadığı için kullanılmayan kayıtlı santral sonuçları (yeniden hesaplandı)
    for p in plants:
        plant = {"id": p["id"], "name": p["name"], "capacity_kwp": p["capacity_kwp"], "tz": p["tz"], "lat": p.get("lat"), "lon": p.get("lon"), "params_json": p.get("params_json") or {}, "archived": False}
        try:
            o = None if taze else fe.son(tenant_id, p["id"], dn["kod"], uretim, donem_bit=dn["bit"], plant=plant)
            if o is not None and pf.eski_bicim(o):   # FD-02: F0 öncesi kayıt toplanmaz → hafif yeniden hesap
                o = None
            # M4 (MT-405 / PT-1001): portföy, 2027 kuralından etkilenen dönemde eski ya da boş sicil kimlikli santral kaydını toplamaz → hafif yeniden hesap.
            # Koruma BURADADIR; `fe.son` (tek santral yolu) değişmedi.
            if o is not None and _kss.ara_kayit_reddi(o.get("meta"), dn["bit"] - timedelta(days=1)):
                o = None; kimlik_reddi.append(p["name"])
            if o is not None and _oh.etiketsiz_2027_kaydi(o):   # K-1 (ON-06): etiketsiz teyitsiz tutar taşıyabilecek kayıt toplanmaz → hafif yeniden hesap
                o = None
            if o is None:
                o = fe.ozet(tenant_id, plant, dn["kod"], uretim, bugun, hafif=True); kaynak[p["name"]] = "anında"
            else:
                kaynak[p["name"]] = "kayıtlı"
            o["plant_id"] = p["id"]
            ozetler[p["name"]] = o
        except Exception as ex:   # noqa: BLE001 — bir santralın hatası portföyü düşürmez
            ozetler[p["name"]] = {"hata": f"{type(ex).__name__}: {ex}"}; kaynak[p["name"]] = "hata"
    dsg = None
    if p_bilgi["tur"] == "dsg":
        if dsg_sonuc is not None:
            dsg = dsg_sonuc
        else:
            try:
                dsg = sd.donem(tenant_id, portfoy_id, kod, uretim, bugun, tarih=uyelik_tarihi)
            except Exception as ex:   # noqa: BLE001
                dsg = {"durum": "hata", "not": f"{type(ex).__name__}: {ex}"}
    kaps = {p["name"]: p["capacity_kwp"] for p in plants}
    out = pf.birlestir(ozetler, dsg if dsg and dsg.get("durum") == "ok" else None, kaps, dn["kod"], gorunum=gorunum)
    out.update({"durum": "ok", "portfoy_id": str(portfoy_id), "portfoy": {"ad": p_bilgi["ad"], "tur": p_bilgi["tur"], "dsg_kodu": p_bilgi.get("dsg_kodu")},
                "donem": {k: (v.isoformat() if hasattr(v, "isoformat") else v) for k, v in dn.items()}, "uyelik_tarihi": uyelik_tarihi.isoformat(), "santral": len(plants),
                "kaynaklar": kaynak, "dsg_durum": (dsg or {}).get("durum") if p_bilgi["tur"] == "dsg" else "dsg_degil", "dsg_not": (dsg or {}).get("not") if dsg and dsg.get("durum") != "ok" else None,
                "meta": {"surum": SURUM, **_kss.meta_damgasi(), "uretim_girdisi": uretim or "santral ayarı", "gorunum": gorunum, "uyelik_anlik": pv.uyelik_anlik(tenant_id, portfoy_id, uyelik_tarihi),
                         "sozlesme_anlik": pv.sozlesme_anlik(tenant_id, portfoy_id, uyelik_tarihi), "taze": bool(taze),
                         # M4: tam kural kimliği (üye santrallerin ve DSG hesabının farklı `surum_tam` değerleri) ve kimliği uymadığı için yeniden hesaplanan kayıtlar
                         "kural_surumu_tam": _kimlik_birlesimi(ozetler, dsg), "kimlik_reddi": kimlik_reddi,
                         # v2.601 (F4-G): girdi referansları — santral başına kayıt/anında + girdi sha, DSG fiyat damgası; hesap durumu en zayıf üye
                         "cikti_surumu": fe.CIKTI_SURUMU, "girdi": _girdi_referanslari(ozetler, kaynak, dsg),
                         "hesap_durumu": _hesap_durumu(ozetler, dsg if dsg and dsg.get("durum") == "ok" else None)}})
    # K-1 (M4b): portföy sonucunun ön hesap durumu — santrallerin ve (varsa) DSG hesabının durumlarından; toplamlara ön hesap GİRMEZ (pf.birlestir)
    on = _on_hesap_portfoy(ozetler, dsg if dsg and dsg.get("durum") == "ok" else None, dn)
    out["on_hesap"] = on; out["meta"]["k1"] = _oh.SURUM; out["meta"]["on_hesap"] = on
    if on:
        out["kesin"] = False
    return out


def _on_hesap_portfoy(ozetler: dict, dsg: dict | None, dn: dict) -> dict | None:
    """K-1 (M4b): üye santrallerin FEM ön hesap durumları (2027 saatlerinin EDT'si, toplanmayan bileşen) ve DSG hesabının durumu tek sözlükte.
    `santral_tutar_tl` yalnız HER ön hesaplı santralin tutarı varsa toplamdır (eksik 0 sayılmaz); DSG tutarları `dsg` altında aynen."""
    sant = {ad: o["on_hesap"] for ad, o in ozetler.items() if isinstance(o, dict) and isinstance(o.get("on_hesap"), dict) and o["on_hesap"].get("durum") == _oh.DURUM}
    d_on = (dsg or {}).get("on_hesap") if dsg else None
    if not sant and not d_on:
        return None
    a = _oh.donem_araligi(dn["bas"], dn["bit"])
    if a is None:   # dönem künyesi ile saat bayrağı ayrışırsa (saat dilimi) durumların kendi dönemi
        ilk = min(date.fromisoformat(x["donem"]["bas"]) for x in [*sant.values(), *([d_on] if d_on else [])]); son = max(date.fromisoformat(x["donem"]["bit"]) for x in [*sant.values(), *([d_on] if d_on else [])])
    else:
        ilk, son = a
    tutarlar = [v.get("tutar_tl") for v in sant.values()]
    return _oh.durum(ilk, son, None, santral_sayisi=len(sant), santraller=sorted(sant),
                     santral_tutar_tl=(round(sum(float(t) for t in tutarlar), 2) if tutarlar and all(t is not None for t in tutarlar) else None),
                     dsg=({k: d_on.get(k) for k in ("tutarlar", "kesin_tutarlar", "saat", "kesin_saat", "donem")} if d_on else None))


def _kimlik_birlesimi(ozetler: dict, dsg: dict | None) -> str | None:
    """M4: sonuca giren tam kural kimlikleri — santral özetlerinin `meta.kural_surumu_tam`ı ile (varsa) DSG hesabınınki; parçalar ayrıştırılıp sıralı ve tekil yazılır."""
    parca: set[str] = set()
    for o in list(ozetler.values()) + ([dsg] if dsg else []):
        v = ((o or {}).get("meta") or {}).get("kural_surumu_tam")
        if v:
            parca.update(x.strip() for x in str(v).split(" | ") if x.strip())
    return " | ".join(sorted(parca)) or None


_DURUM_SIRA = {"hesaplanamadi": 0, "senaryo": 1, "kismi": 2, "tam": 3}


def _hesap_durumu(ozetler: dict, dsg: dict | None) -> str:
    """En zayıf üye durumu (hata = hesaplanamadi); DSG senaryo fiyatı kullandıysa en iyi «kismi»."""
    durumlar = [("hesaplanamadi" if "hata" in o else ((o.get("meta") or {}).get("hesap_durumu") or "kismi")) for o in ozetler.values()]
    if dsg and ((dsg.get("meta") or {}).get("hesap_durumu") in ("senaryo", "kismi")):
        durumlar.append((dsg.get("meta") or {}).get("hesap_durumu"))
    return min(durumlar, key=lambda d: _DURUM_SIRA.get(d, 0)) if durumlar else "hesaplanamadi"


def _girdi_referanslari(ozetler: dict, kaynak: dict, dsg: dict | None) -> dict:
    """Santral başına {kaynak: kayıtlı|anında|hata, kayit_id, girdi_sha16, hesap_durumu}; DSG fiyat damgası; bileşik sha (üye sha'ları + DSG fiyat sha)."""
    import hashlib
    import json
    santraller = {}
    for ad, o in ozetler.items():
        m = o.get("meta") or {}
        santraller[ad] = {"kaynak": kaynak.get(ad), "kayit_id": o.get("id") if o.get("kayitli") else None, "girdi_sha16": (m.get("girdi") or {}).get("sha16"),
                          "hesap_durumu": m.get("hesap_durumu"), "hata": o.get("hata")}
    dsg_fiyat = ((dsg or {}).get("meta") or {}).get("fiyat") if dsg else None
    birlesik = hashlib.sha256(json.dumps({"santraller": {a: v["girdi_sha16"] for a, v in santraller.items()}, "dsg_fiyat": (dsg_fiyat or {}).get("sha16")},
                                         sort_keys=True).encode("utf-8")).hexdigest()[:16]
    return {"santraller": santraller, "dsg_fiyat": dsg_fiyat, "sha16": birlesik}
