"""v2.591 (Faz 3 F3-D) — PORTFÖY DSG SERVİSİ: üç perspektif (bağımsız santral / DSG içi / sözleşmesel dağılım) zamanlı üyelik ve sözleşme kayıtlarıyla.

Hesap çekirdeği DOKUNULMAZ: `dengesizlik_service.dsg_hesapla_df` (→ `ext/turkiye/dengesizlik.dsg_saatlik`: eşikli netleşme, KÜPST üye bazında).
Girdiler FEM ile aynı (bildirilen KGÜP › öneri, SCADA/sayaç, pozisyon ayarı, fiyat); katılımcı birleştirmesi `dsg_ozet` ile tutarlı (B9 bulgusu notta).
Üyelik: dönemin son günü ya da bugün itibarıyla `portfoy_uyelik` (F3-A); üyelik yoksa hesap yok (beyana düşülmez — portföy seçili). Sözleşme: o tarihte geçerli
`ticari_sozlesme` (tür dsg_uyelik, dağıtım yöntemi dolu) → anahtar ve parametreler; yoksa `anahtar` (varsayılan sapma) ve «Varsayımsal maliyet dağılımı».
Kural künyesi: eşik ve dayanağı, Geçici m.39 notu, 2027 belirsizlik bayrağı; formül değişmez, etiket taşınır."""
from __future__ import annotations

from datetime import date, timedelta

import pandas as pd

from pvquant.ext.platform import dagitim as dg
from pvquant.ext.platform import finans as fn
from pvquant.ext.turkiye import kurallar as kr
from pvquant.ext.turkiye import on_hesap as _oh  # K-1 (M4b)
from pvquant.services import dengesizlik_service as ds
from pvquant.services import finansal_etki_service as fe
from pvquant.services import kural_sicili_service as _kss  # v2.600 (F4-F): sonuç meta damgası
from pvquant.services import piyasa_service
from pvquant.services import portfoy_tahmin_service as pt
from pvquant.services import portfoy_varlik_service as pv

SURUM = dg.SURUM
NOT_B9 = ("Aynı piyasa katılımcısı kodunu taşıyan santraller DSG hesabında tek üye olarak toplanır; KÜPST bu birleşik seriden hesaplanır (doğrulama bekleyen "
          "bulgu B9: mevzuat KÜPST'ü UEVÇB bazında tanımlar).")
NOT_HESAP = "Tutarlar PVQuant'ın yürürlükteki kuralla yeniden hesabıdır; EPİAŞ uzlaştırma sonucu ya da DSG faturası değildir."


def _program_df(tenant_id, plant: dict, dn: dict, uretim: str | None) -> tuple[pd.DataFrame, dict]:
    """FEM girdilerinden program_df biçimi (ts_utc, gercek_kw, kgup_kw = bildirilen › öneri) ve kaynak sayımı."""
    g = fe.girdiler(tenant_id, plant, dn, uretim)
    prog, kaynak = fe.program_serisi(g["df"], g["bildirilen"], g["izgara"])
    df = pd.DataFrame({"ts_utc": g["izgara"], "gercek_kw": pd.to_numeric(g["df"]["gercek_kw"], errors="coerce").reindex(g["izgara"]).values if "gercek_kw" in g["df"].columns else float("nan"),
                       "kgup_kw": (prog * 1000.0).values})
    return df, {"bildirilen_saat": int((kaynak == "bildirilen").sum()), "oneri_saat": int((kaynak == "oneri").sum()), "yok_saat": int(kaynak.isna().sum()),
                "segment": g["segment"], "uretim": g["uretim"], "pj": g["pj"], "ariza_sayisi": g["ariza_sayisi"], "luy_istisna": g["luy_istisna"]}


def _sozlesme_sec(tenant_id, portfoy_id, tarih: date) -> dict | None:
    adaylar = [z for z in pv.sozlesmeler(tenant_id, portfoy_id=portfoy_id, tarih=tarih) if z["tur"] == "dsg_uyelik" and z.get("dagitim_yontemi")]
    return adaylar[0] if adaylar else None   # gecerli_bas DESC sıralı → en yeni


def _on_hesap_isaretle(dagilim: dict, per: dict, on_hesap: dict) -> None:
    """K-1 (M4b). Dağılım ve perspektifleri YERİNDE ön hesap olarak işaretler: etiket `Ön hesap — kurum teyidi bekliyor` olur (sözleşme etiketi
    `etiket_sozlesme`de saklanır), nitelik en çok «senaryo» (eksik aynen), `kesin=False`, kullanım notu ilk sıraya. Tutarlara DOKUNULMAZ (mevcut yöntem)."""
    def _nit(n):
        return n if n == fn.Nitelik.EKSIK.value else fn.en_zayif(fn.Nitelik(n), fn.Nitelik.SENARYO).value
    dagilim["etiket_sozlesme"] = dagilim.get("etiket"); dagilim["etiket"] = _oh.ETIKET
    dagilim["nitelik"] = _nit(dagilim.get("nitelik") or fn.Nitelik.SENARYO.value); dagilim["kesin"] = False; dagilim["on_hesap"] = True
    dagilim["notlar"] = [_oh.NOT_KULLANIM, *(dagilim.get("notlar") or [])]
    for k in ("bagimsiz", "dsg_ici", "ozet"):
        per[k]["nitelik"] = _nit(per[k].get("nitelik") or fn.Nitelik.SENARYO.value)
    per["ozet"]["etiket"] = _oh.ETIKET; per["ozet"]["etiket_sozlesme"] = dagilim["etiket_sozlesme"]; per["on_hesap"] = on_hesap


def donem(tenant_id, portfoy_id, kod: str | None = None, uretim: str | None = None, bugun: date | None = None, tarih: date | None = None,
          anahtar: str | None = None, tur_motoru: str | None = None) -> dict:
    """Faz 3 tur 2 P6: `tur_motoru="toplayici"` → toplayıcı portföyü aynı çekirdekle ama EŞİKSİZ (bütün sapma tek birimde netleşir, DUY m.110(6)),
    KÜPST UEVÇB bazında, dağılım anahtarı Σ|e| (PK-01). Varsayılan: yalnız DSG."""
    bugun = bugun or pd.Timestamp.now(tz=fn.IST_AD).date()
    with_tz = fn.IST_AD
    dn = fn.donem_cozumle(kod, bugun, tz=with_tz)
    try:
        p_bilgi = pv.portfoy(tenant_id, portfoy_id, tarih or min(dn["bit"] - timedelta(days=1), bugun))
    except pv.PortfoyHatasi:
        return {"durum": "portfoy_yok", "not": "Portföy bulunamadı."}
    toplayici = tur_motoru == "toplayici" and p_bilgi["tur"] == "toplayici"   # yalnız açık istekle (alan ucu); eski /dsg ucu toplayıcıda dsg_degil döner
    if p_bilgi["tur"] != "dsg" and not toplayici:
        return {"durum": "dsg_degil", "portfoy_id": str(portfoy_id), "tur": p_bilgi["tur"], "not": "Bu portföy bir DSG değil; DSG netleşmesi yalnız DSG türündeki portföyler için hesaplanır."}
    uyelik_tarihi = tarih or min(dn["bit"] - timedelta(days=1), bugun)
    plants = pt.santraller(tenant_id, portfoy_id, uyelik_tarihi)
    if not plants:
        return {"durum": "uye_yok", "portfoy_id": str(portfoy_id), "donem": _d(dn), "not": "Bu tarihte DSG'nin geçerli üyesi yok."}
    tz = pt._portfoy_tz(plants)
    if tz != with_tz:
        dn = fn.donem_cozumle(kod, bugun, tz=tz)
    izgara = fn.saat_kumesi(dn)
    programlar, kaynak, segmentler, ariza, luy, pozisyonlar, kodlar, hatalar = {}, {}, {}, {}, {}, {}, {}, {}
    for p in plants:
        try:
            df, k = _program_df(tenant_id, p, dn, uretim)
        except Exception as ex:   # noqa: BLE001 — bir üyenin girdisi okunamazsa listelenir, hesap kalan üyelerle sürer
            hatalar[p["name"]] = f"{type(ex).__name__}: {ex}"; continue
        programlar[p["name"]] = df; kaynak[p["name"]] = {kk: k[kk] for kk in ("bildirilen_saat", "oneri_saat", "yok_saat", "uretim")}
        segmentler[p["name"]] = k["segment"]; ariza[p["name"]] = k["ariza_sayisi"]; luy[p["name"]] = k["luy_istisna"]
        pozisyonlar[p["name"]] = ds._pozisyon_serisi(k["pj"], df)
        kodlar[p["name"]] = (ds.segment_bilgisi(k["pj"]).get("piyasa_katilimcisi") or "")
    fiyat = piyasa_service.fiyatlar(izgara) if len(izgara) else pd.DataFrame(columns=["ptf", "smf", "yon", "kaynak"])
    fiyat_ozeti = {"epias_saat": int((fiyat["kaynak"] == "epias").sum()), "senaryo_saat": int((fiyat["kaynak"] != "epias").sum())}
    soz = _sozlesme_sec(tenant_id, portfoy_id, uyelik_tarihi)
    yontem = (soz["dagitim_yontemi"] if soz else (anahtar or "sapma"))
    cekirdek_anahtar = yontem if yontem in ("sapma", "esit", "uretim") else "sapma"   # çekirdek yalnız üç anahtarı bilir; sabit/özel dağılım saf modülde
    kb = ds.katilimci_birlestir(programlar, kodlar, pozisyonlar, segmentler, ariza, luy)
    dsg = ds.dsg_hesapla_df(kb["programlar"], fiyat, segmentler=kb["segmentler"], ariza_sayilari=kb["ariza"], dagitim_anahtari=cekirdek_anahtar,
                            luy_istisnalar=kb["luy"], pozisyonlar=kb["pozisyonlar"], esik_oran=(float("nan") if toplayici else None))
    dog = {p["name"]: p["uyelik"]["dogrulama"] for p in plants}
    for yeni, adlar in kb["ad_haritasi"].items():   # birleşik üyenin doğrulaması = en zayıf
        dog[yeni] = "dogrulandi" if all(dog.get(a) == "dogrulandi" for a in adlar) else "beyan"
    uy = dsg.get("uyeler") or {}
    pid_ad = {p["name"]: str(p["id"]) for p in plants}
    dag_girdi = {a: {"edt_tek_tl": v.get("edt_tek_tl"), "edt_bireysel_tl": v.get("edt_bireysel_tl"), "kupst_tl": v.get("kupst_tl"), "grup_payi_mwh": v.get("grup_payi_mwh"),
                     "uretim_mwh": _uretim_mwh(kb["programlar"].get(a)), "sapma_mwh": v.get("sapma_mwh"),
                     "plant_ids": [pid_ad[x] for x in kb["ad_haritasi"].get(a, [a]) if x in pid_ad]} for a, v in uy.items()}   # D-3: paylar plant_id anahtarlı
    onay = {p["name"]: p["uyelik"].get("onay_durumu", "onaylandi") for p in plants}   # onay sütunu yoksa (eski kayıt okuma) etiket yalnız sözleşmeye bakar
    hepsi_onayli = all(onay.get(x) == "onaylandi" for a in uy for x in kb["ad_haritasi"].get(a, [a])) if uy else None
    dagilim = dg.dagit(dsg.get("edt_grup_tl"), dag_girdi, yontem, (soz or {}).get("parametreler_json") or {}, soz, tur=("toplayici" if toplayici else "dsg"), uyelikler_onayli=hepsi_onayli)
    per = dg.perspektifler(dsg, dagilim, dog, fiyat_ozeti["senaryo_saat"])
    on_hesap = dsg.get("on_hesap")
    if on_hesap:   # K-1 (M4b): 2027 saati içeren dönemde dağılım ve perspektifler ÖN HESAPTIR — kesin üye payı üretilmez (etiket ve nitelik)
        _on_hesap_isaretle(dagilim, per, on_hesap)
    bakislar = _bakislar(kb["programlar"], fiyat, dsg, kb["segmentler"], kb["ariza"], kb["luy"], kb["pozisyonlar"], izgara)   # Faz 3 tur 2 P1: NS-01..04
    son_gun = dn["bit"] - timedelta(days=1)
    k_son = kr.kural(son_gun)
    # M2 (P6-20261222-V2): eşik, kaynağı ve dayanağı AYNI dilime (hesabın son saatine) aittir — eskiden eşik son saatten, kaynak ilk saatten, dayanak dönemin
    # son gününden geliyordu (yıl sınırını geçen dönemde %4,9 yanında 2026 kararı). Dönemdeki bütün dilimler `esik_dilimleri`nde. Eşik dışarıdan verilmişse
    # (toplayıcı: eşik yok) dayanak eskisi gibi dönemin son gününün kaydıdır. `belirsiz_2027` dengesizlik FORMÜLÜ için açık kalır (oran belirsiz değil).
    _ek = dsg.get("esik_kaynak")
    kural = {"esik": dsg.get("esik"), "esik_kaynak": _ek, "dsg_dayanak": (_ek if _ek and _ek != "parametre" else k_son.dsg_dayanak), "esik_dilimleri": dsg.get("esik_dilimleri") or [],
             "gecici_m39": kr.gecici_m39_notu(son_gun),
             "belirsiz_2027": bool(k_son.belirsiz_2027 or kr.kural(dn["bas"]).belirsiz_2027), "belirsiz_gerekce": kr.BELIRSIZ_2027_GEREKCE if (k_son.belirsiz_2027 or kr.kural(dn["bas"]).belirsiz_2027) else None}
    uyelik_degisti = any((p["uyelik"]["gecerli_bas"] or "0001-01-01") > dn["bas"].isoformat() for p in plants)
    notlar = [NOT_HESAP, dagilim["notlar"][0]] + ([_oh.NOT_KULLANIM] if on_hesap and dagilim["notlar"][0] != _oh.NOT_KULLANIM else [])
    if toplayici:
        notlar.append("Toplayıcı portföyü: üye eşiği yok, bütün sapma portföy biriminde netleşir (DUY m.110(6)); KÜPST santral (UEVÇB) bazında; dağılım anahtarı santralin bütün |sapma|sı (PK-01).")
    if kb["gruplar"]:
        notlar.append(NOT_B9)
    if uyelik_degisti:
        notlar.append("Dönem içinde üyelik değişti; hesap dönemin son günündeki (ya da bugünkü) üyelikle yapıldı, önceki günler için eski üyelikle ayrı dönem seçin.")
    if dsg.get("not"):
        notlar.append(dsg["not"])
    if fiyat_ozeti["senaryo_saat"]:
        notlar.append(f"{fiyat_ozeti['senaryo_saat']} saatte EPİAŞ fiyatı yok; senaryo fiyatı kullanıldı, sonuç senaryo niteliğindedir.")
    return {"durum": "ok", "portfoy_id": str(portfoy_id), "portfoy": {"ad": p_bilgi["ad"], "dsg_kodu": p_bilgi.get("dsg_kodu"), "yonetici_kurulus_id": p_bilgi.get("yonetici_kurulus_id")},
            "donem": _d(dn), "tz": tz, "uyelik_tarihi": uyelik_tarihi.isoformat(), "santral": len(plants), "hesaba_giren": len(uy), "disi": dsg.get("disi") or [], "hatalar": hatalar,
            "uyeler": [{"santral": p["name"], "kapasite_kwp": p["capacity_kwp"], "segment": segmentler.get(p["name"]), **p["uyelik"], "program": kaynak.get(p["name"])} for p in plants],
            "katilimci_gruplari": kb["gruplar"], "dsg": {k: dsg.get(k) for k in ("n_saat", "edt_tek_tl", "edt_dsg_tl", "edt_grup_tl", "edt_bireysel_tl", "netlesme_farki_tl", "kupst_uye_tl",
                                                                                   "hesaplanamayan_saat", "sapma_net_mwh", "sapma_ayri_mwh", "uretim_mwh", "dagitim_anahtari", "not",
                                                                                   "dagitilamayan_tl", "dagitim_hesaplanamayan_saat", "uyarilar", "ph_kaynak",
                                                                                   "kural_surumu", "kural_surumu_tam", "on_hesap")},   # M4: kimlik sonuçta; K-1: ön hesap durumu
            "uye_detay": {a: {k: v.get(k) for k in ("kupst_uevcb", "santraller", "dagitim_durumu", "ph_kaynak", "pay_pct")} for a, v in uy.items()},
            "perspektifler": per, "bakislar": bakislar, "sozlesme": ({k: soz.get(k) for k in ("id", "tur", "gecerli_bas", "gecerli_bit", "dagitim_yontemi", "dogrulama", "belge_adi", "dagilim_etiketi", "taraf_a_ad", "taraf_b_ad")} if soz else None),
            "yontem": yontem, "yontem_ad": dg.YONTEM_AD.get(yontem, yontem), "kural": kural, "fiyat": fiyat_ozeti, "notlar": notlar,
            "on_hesap": on_hesap, "kesin": (False if on_hesap else None),   # K-1 (M4b): makinece okunur durum; 2027 saati içeren dönem kesinleşmez
            "meta": {"surum": SURUM, **_kss.meta_damgasi(), "kural_surumu": dsg.get("kural_surumu"), "kural_surumu_tam": dsg.get("kural_surumu_tam"),   # M4
                     "k1": _oh.SURUM, "on_hesap": on_hesap,   # K-1 (M4b)
                     "uretim_girdisi": uretim or "santral ayarı", "uyelik_anlik": pv.uyelik_anlik(tenant_id, portfoy_id, uyelik_tarihi),
                     "sozlesme_anlik": pv.sozlesme_anlik(tenant_id, portfoy_id, uyelik_tarihi), "uyelik_pencerede_degisti": bool(uyelik_degisti), "isaret": fn.ISARET_KURALI,
                     "cekirdek": "dengesizlik_service.dsg_hesapla_df (dsg_saatlik); formül değişmedi",
                     # v2.601 (F4-G): fiyat damgası (M6), hesap durumu, çıktı sürümü
                     "fiyat": {**fiyat_ozeti, "sha16": piyasa_service.fiyat_sha16(fiyat), "itibariyle": None},
                     "hesap_durumu": ("hesaplanamadi" if not uy else "senaryo" if fiyat_ozeti["epias_saat"] == 0 and fiyat_ozeti["senaryo_saat"] else
                                      "kismi" if (fiyat_ozeti["senaryo_saat"] or hatalar or dsg.get("hesaplanamayan_saat")) else "tam"),
                     "cikti_surumu": "1.1"}}


def _bakislar(programlar: dict, fiyat: pd.DataFrame, dsg: dict, segmentler: dict, ariza: dict, luy: dict, pozisyonlar: dict, izgara: pd.DatetimeIndex) -> dict:
    """Faz 3 tur 2 P1 (ZR-03, 02 §7.1 NS-01…NS-04). Ortak saat kümesi H = bütün (hesaba giren) üyelerde program ∧ ölçüm ∧ fiyat olan saatler; DSG çekirdeği zaten
    H üzerinde çalışır (kesişim), dolayısıyla `edt_tek_tl` ve `edt_dsg_tl` aynı saat kümesindedir. H dışı saatler: ölçümü olan üye o saatte TEK BAŞINA
    dengesizlik tutarıyla sayılır (aynı saatlik çekirdek `dengesizlik.saatlik`, üyenin kendi pozisyonu ve segmentiyle), netleşme varsayılmaz; ölçümü olmayan
    üye o saatte hesaba girmez ve kapsamda «eksik» yazılır. Sıfır uydurulmaz. Formül yok; saf çekirdek yeniden kullanılır."""
    from pvquant.ext.turkiye import dengesizlik as d
    uyeler = list((dsg.get("uyeler") or {}).keys())
    gecerli = {}
    for ad in uyeler:
        df = programlar.get(ad)
        if df is None or df.empty:
            gecerli[ad] = pd.DatetimeIndex([], tz="UTC"); continue
        x = df.dropna(subset=["gercek_kw", "kgup_kw"])
        i = pd.DatetimeIndex(pd.to_datetime(x["ts_utc"], utc=True))
        f = fiyat.reindex(i)
        gecerli[ad] = i[f["ptf"].notna().values & f["smf"].notna().values] if len(i) else i
    H = None
    for ad in uyeler:
        H = gecerli[ad] if H is None else H.intersection(gecerli[ad])
    H = H if H is not None else pd.DatetimeIndex([], tz="UTC")
    h_disi_tl = 0.0; h_disi_saat = 0; h_disi_uye: dict = {}; eksik_saat: dict = {}
    for ad in uyeler:
        disi = gecerli[ad].difference(H)
        eksik_saat[ad] = int(len(izgara) - len(gecerli[ad]))
        if len(disi) == 0:
            h_disi_uye[ad] = 0.0; continue
        df = programlar[ad].dropna(subset=["gercek_kw", "kgup_kw"]).set_index(pd.to_datetime(programlar[ad].dropna(subset=["gercek_kw", "kgup_kw"])["ts_utc"], utc=True))
        K = df["kgup_kw"].astype(float).loc[disi] / 1000.0; G = df["gercek_kw"].astype(float).loc[disi] / 1000.0
        f = fiyat.reindex(disi); yon, _ = ds._yon_ve_kaynak(f)
        poz = (pozisyonlar or {}).get(ad)
        poz = poz.reindex(disi) if poz is not None else None
        try:
            sa = d.saatlik(K, G, f["ptf"].astype(float), f["smf"].astype(float), yon=yon, segment=segmentler.get(ad), ariza_sayisi=int((ariza or {}).get(ad) or 0),
                           luy_istisna=bool((luy or {}).get(ad)), pozisyon_mwh=poz)
            t = float(pd.to_numeric(sa["edt_net"], errors="coerce").sum(skipna=True))
        except Exception:   # noqa: BLE001 — bir üyenin H dışı saati hesaplanamazsa o saatler kapsamda eksik kalır (0 yazılmaz)
            t = 0.0; eksik_saat[ad] += int(len(disi)); disi = disi[:0]
        h_disi_uye[ad] = round(t, 2); h_disi_tl += t; h_disi_saat += int(len(disi))
    tek_H = dsg.get("edt_tek_tl"); kural_H = dsg.get("edt_dsg_tl")
    fark = None if tek_H is None or kural_H is None else round(float(kural_H) - float(tek_H), 2)
    return {"saat_kumesi": {"h_saat": int(len(H)), "h_disi_saat": h_disi_saat, "beklenen_saat": int(len(izgara)), "eksik_saat": eksik_saat, "h_disi_uye": h_disi_uye},
            "tek_basina_H_tl": (round(float(tek_H), 2) if tek_H is not None else None), "kural_H_tl": (round(float(kural_H), 2) if kural_H is not None else None),
            "netlesme_farki_H_tl": fark, "h_disi_tek_basina_tl": round(h_disi_tl, 2) if uyeler else None,
            "portfoy_dengesizlik_tl": (round(float(kural_H) + h_disi_tl, 2) if kural_H is not None else None),
            "not": ("Tek başına ve DSG içi tutarlar aynı saat kümesinde (H); H dışı saatlerde ölçümü olan üye tek başına sayılır, netleşme varsayılmaz; "
                    "ölçümü olmayan üye o saatte hesaba girmez (sıfır uydurulmaz). Netleşme farkı yalnız H'de ve bilgi satırıdır.")}


def _uretim_mwh(df: pd.DataFrame | None) -> float | None:
    if df is None or df.empty or "gercek_kw" not in df.columns:
        return None
    v = pd.to_numeric(df["gercek_kw"], errors="coerce")
    return None if v.notna().sum() == 0 else float(v.sum()) / 1000.0


def _d(dn: dict) -> dict:
    return {k: (v.isoformat() if hasattr(v, "isoformat") else v) for k, v in dn.items() if k != "izgara"}
