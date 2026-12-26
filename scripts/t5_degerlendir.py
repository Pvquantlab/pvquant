#!/usr/bin/env python3
"""T5 (21.12.2026) — TEK KOMUTLUK değerlendirme: A–H paketlerinin yalıtılmış, tekrar çalıştırılabilir, makinece okunur çıktısı.

    python scripts/t5_degerlendir.py --cikti /tmp/t5_cikti                  # sentetik + depodaki kabul verisi; DB yok, ağ yok
    python scripts/t5_degerlendir.py --cikti DIZIN --paket A,B,H            # yalnız seçilen paketler
    python scripts/t5_degerlendir.py --cikti DIZIN --kurulus <uuid> --santral <uuid> --bas 2026-11-21 --bit 2026-12-21
                                                                            # ek olarak: arşivden SALT OKUNUR saha değerlendirmesi (A, B, H)

Ne yapar
  A  Mod A/B/C kıyası (kabul verisi; ortak koşu seçimi, ortak saat kümesi)        E  bölgesel meteoroloji turu (çevrimdışı, sentetik kaynaklar)
  B  F4b finansal kıyas (mevcut kural motoru; kabul verisinin programları)        F  Atlas v1.0.1 denetimi + V1.1 değerlendirmesi (E turuyla bağlı)
  C  hata nedenleri (aynı sabit modelin iki hava serisiyle tekrar oynatımı)       G  kar ve kirlenme senaryo kıyası + girdi denetimi
  D  yeni müşteri kalibrasyonu aday akışı (0 / 7 / 14 / 30 / 90 gün)              H  belirsizlik: ham / mevcut / aday bandın ileri dilim kıyası

Ne YAPMAZ: hiçbir tabloya yazmaz; bayrak, ayar, model, kalibrasyon, Atlas dosyası, eşik değiştirmez; ağa çıkmaz; tahmin zincirinde çağrılmaz.
Saha kipi yalnız SELECT çalıştırır (kiracı bağlamı, RLS).

Çıktı (DIZIN altında)
  t5_degerlendirme.json   belirleyici sonuç (aynı kod + aynı girdi → bayt bayt aynı dosya); her paket kendi künyesini taşır (veri türü dahil)
  t5_degerlendirme.sha256 yukarıdaki dosyanın özeti
  t5_calisma.json         DEĞİŞKEN alanlar ayrı: başlangıç zamanı, süreler, sürümler, komut satırı (karşılaştırmaya girmez)
  paket_<X>.json          paket başına aynı sonucun ayrı dosyası
Çıkış kodu: 0 = istenen her paket sonuç üretti; 1 = en az bir paket hata verdi (hata t5_degerlendirme.json içinde paket altında yazılıdır)."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import platform
import sys
import time
import traceback
from datetime import date, datetime, timezone
from pathlib import Path

KOK = Path(__file__).resolve().parents[1]
if str(KOK / "src") not in sys.path:
    sys.path.insert(0, str(KOK / "src"))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

PAKETLER = ("A", "B", "C", "D", "E", "F", "G", "H")
PAKET_ADI = {"A": "Mod A/B/C karşılaştırması", "B": "F4b finansal model karşılaştırması", "C": "G4-P4 tahmin hatasının nedenleri",
             "D": "Yeni müşteri kalibrasyonu", "E": "Bölgesel meteoroloji", "F": "Atlas V1.1 değerlendirmesi", "G": "Kar ve kirlenme",
             "H": "Belirsizlik kalibrasyonu"}
HANE = 9   # kayan nokta gürültüsü dosyaya sızmasın: sayılar 9 anlamlı ondalığa yuvarlanır (değerlendirme hassasiyetinin çok altında)


def _json(o):
    """Belirleyici JSON dönüştürücü: numpy / pandas türleri, zaman damgaları, kümeler; NaN/inf → None."""
    if isinstance(o, dict):
        return {str(k): _json(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_json(v) for v in o]
    if isinstance(o, (set, frozenset)):
        return sorted(_json(v) for v in o)
    if isinstance(o, (bool, np.bool_)):
        return bool(o)
    if isinstance(o, (int, np.integer)):
        return int(o)
    if isinstance(o, (float, np.floating)):
        f = float(o)
        return round(f, HANE) if math.isfinite(f) else None
    if isinstance(o, (pd.Timestamp, datetime)):
        return pd.Timestamp(o).isoformat()
    if isinstance(o, date):
        return o.isoformat()
    if isinstance(o, pd.Timedelta):
        return o.total_seconds()
    if isinstance(o, pd.Series):
        return {str(k): _json(v) for k, v in o.items()}
    if isinstance(o, pd.DataFrame):
        return [_json(r) for r in o.to_dict("records")]
    if isinstance(o, np.ndarray):
        return [_json(v) for v in o.tolist()]
    if o is None or isinstance(o, str):
        return o
    if o is pd.NaT:
        return None
    return str(o)


def _yaz(yol: Path, veri) -> str:
    metin = json.dumps(_json(veri), ensure_ascii=False, indent=1, sort_keys=True) + "\n"
    yol.write_text(metin, encoding="utf-8")
    return hashlib.sha256(metin.encode("utf-8")).hexdigest()


# ---- paketler (sentetik / kabul verisi) ----------------------------------------------------------------------------------------------------
def paket_a() -> dict:
    from pvquant.services.degerlendirme import model_kiyas as mk
    from pvquant.services.degerlendirme import secim as sc
    from pvquant.services.degerlendirme import sentetik as sn
    asli, ek = sn.kabul_satirlari(), sn.kabul_satirlari(ek=True)
    kap = float(asli.attrs["kapasite_kwp"])
    out = {"veri": "depodaki kabul verisi (tests/data/t5/kabul); gerçek müşteri verisi değildir", "kurallar": {}}
    for kural in sc.KURALLAR:
        sec, rapor = sc.kosu_sec(pd.concat([ek, asli], ignore_index=True), kural, kanal="golge", tenant_id="K1", plant_id="S1")
        out["kurallar"][kural] = mk.kiyasla(sec, kap, tz="UTC", secim_raporu=rapor)
    sec, rapor = sc.kosu_sec(asli, "golge_kova", kanal="golge", tenant_id="K1", plant_id="S1")
    yalniz = mk.kiyasla(sec, kap, tz="UTC", secim_raporu=rapor)
    out["kabul_yalniz_asli"] = yalniz
    out["duz_satirlar"] = mk.duz_satirlar(yalniz)
    beklenen = json.loads((sn.kabul_dizini() / "04_beklenen.json").read_text(encoding="utf-8"))
    u = yalniz["kovalar"]["00-24"]["uclu"]
    out["kabul_karsilastirma"] = {m: {a: {"hesaplanan": u["mod"][m][a], "beklenen": beklenen[m][a], "tutuyor": abs(u["mod"][m][a] - beklenen[m][a]) < 5e-7}
                                      for a in ("wmape_pct", "sapma_pct", "rmse_kw")} for m in "ABC"}
    out["kabul_tutuyor"] = all(x["tutuyor"] for m in out["kabul_karsilastirma"].values() for x in m.values())
    return out


def paket_b() -> dict:
    from pvquant.ext.turkiye import dengesizlik as d
    from pvquant.services.degerlendirme import maliyet_kiyas as mq
    from pvquant.services.degerlendirme import secim as sc
    from pvquant.services.degerlendirme import sentetik as sn
    asli = sn.kabul_satirlari()
    sec, _ = sc.kosu_sec(asli, "golge_kova", kanal="golge", tenant_id="K1", plant_id="S1")
    sec = sec[(sec["kova"] == "00-24") & ~sec["celiskili"]]
    programlar = {m: sec[sec["mode"] == m].set_index("ts_utc")["p50_kw"].sort_index() for m in sc.MODLAR}
    gercek = sec.groupby("ts_utc")["gercek_kw"].first().sort_index()
    idx = pd.DatetimeIndex(gercek.index)
    cift = idx.hour % 2 == 0
    fiyat = pd.DataFrame({"ptf": 3000.0, "smf": np.where(cift, 3500.0, 2500.0), "yon": np.where(cift, "acik", "fazla"), "kaynak": "sentetik"}, index=idx)
    r = mq.program_maliyetleri(programlar, gercek, fiyat, kat=d.Katsayilar(), segment="lisansli_serbest",
                               kunye={"veri_turu": "sentetik", "fiyat": "sabit sentetik fiyat (PTF 3.000; SMF çift saat 3.500, tek saat 2.500 TL/MWh)"})
    return {"veri": "kabul verisinin model programları + sabit sentetik fiyat; resmî uzlaştırma değildir", "sonuc": {k: v for k, v in r.items() if k != "saatlik_tl"},
            "sunum": mq.sunum(r)}


def paket_c() -> dict:
    from pvquant.services.degerlendirme import hata_nedeni as hn
    from pvquant.services.degerlendirme import sentetik as sn
    plant = sn.santral(1000.0)
    spec = sn.plant_spec(plant, {"eta_bos": 0.9})
    gercek_hava = sn.meteo("2026-05-01", 30)
    temiz = sn.model_ciktisi(gercek_hava, spec)
    poa = temiz[hn._poa_kolonu(temiz)]
    olcum = pd.DataFrame({"power_kw": temiz["p_ac_kw"], "poa_wm2": poa})
    out = {"veri": "sentetik: gerçek üretim ürün fizik zinciriyle bilinen havadan; tahmin bilinen bozulmalı havadan", "senaryolar": {}}
    senaryolar = {"hatasiz": gercek_hava, "isinim_yuzde15_fazla": sn.meteo_kopya(gercek_hava, ghi=gercek_hava.ghi * 1.15),
                  "sicaklik_8C_dusuk": sn.meteo_kopya(gercek_hava, temp_air=gercek_hava.temp_air - 8.0)}
    for ad, hava in senaryolar.items():
        r = hn.hata_nedenleri(olcum, hava, spec, kapasite_kwp=1000.0, kunye={"veri_turu": "sentetik"})
        out["senaryolar"][ad] = {k: v for k, v in r.items() if k not in ("saatlik",)}
    return out


def paket_d() -> dict:
    from pvquant.services.degerlendirme import sentetik as sn
    from pvquant.services.degerlendirme import yeni_musteri as ym
    plant = sn.santral(1000.0, params_json={"izleyici": "sabit", "olcum_siniri": "inverter_ac"})
    hava = sn.meteo("2026-04-01", 150)
    p = sn.model_ciktisi(hava, sn.plant_spec(plant, {"eta_bos": 0.85}))["p_ac_kw"].astype(float)
    uretim = (p * np.exp(np.random.default_rng(7).normal(0.0, 0.03, len(p)))).clip(lower=0.0, upper=1000.0)
    out = {"veri": "sentetik: bilinen sistem verimi 0,85 + %3 belirleyici gürültü; aday akışı yalnız santral bilgilerini ve ölçümü görür", "tarihce_gun": {}}
    for gun in (0, 7, 14, 30, 90, 150):
        olcum = None if gun == 0 else pd.DataFrame({"power_kw": uretim.iloc[: gun * 24]})
        out["tarihce_gun"][str(gun)] = ym.aday_degerlendir(plant, olcum, hava if gun else None, kunye={"veri_turu": "sentetik"})
    out["artan_pencere"] = ym.artan_pencere(plant, pd.DataFrame({"power_kw": uretim}), hava)
    return out


def paket_e() -> dict:
    from pvquant.services.degerlendirme import bolgesel_meteo as bm
    from pvquant.services.degerlendirme import sentetik as sn
    return {"veri": "sentetik: dört santral, çevrimdışı sentetik kaynaklar; ağ yok", "tur": bm.bolgesel_tur("sentetik-kurulus", sn.bolgesel_girdiler(4), kunye={"veri_turu": "sentetik"})}


def paket_f(e_sonuc: dict | None) -> dict:
    from pvquant.services.degerlendirme import atlas as at
    denetim = at.denetim()
    tur = (e_sonuc or {}).get("tur")
    return {"veri": "depodaki Atlas dosyası (salt okunur) + E paketinin sentetik turu; yayın ya da sürüm yükseltme yapılmaz",
            "denetim": denetim, "v1_1_dosyalari": at.v1_1_bul(), "aday_semasi": at.aday_semasi(),
            "degerlendirme": at.degerlendir(tur, denetim_sonucu=denetim), "e_turu_baglandi": tur is not None,
            "guvenli_donus": at.guvenli_donus_denetimi()}


def paket_g() -> dict:
    from pvquant.services.degerlendirme import kar_kirlenme as kk
    from pvquant.services.degerlendirme import sentetik as sn
    v = sn.kar_kirlenme_girdileri()
    return {"veri": "sentetik: kış dönemi, bilinen kar olayları ve kirlenme; gerçek saha ölçümü değildir",
            "girdi_denetimi": kk.girdi_denetimi(v["meteo"], v["spec"]),
            "senaryo_kiyasi": kk.senaryo_kiyasi(v["meteo"], v["spec"], v["olcum_kw"], kapasite_kwp=1000.0, kunye={"veri_turu": "sentetik"}),
            "yeniden_uyarlama": kk.yeniden_uyarlama_deneyi(v["meteo"], v["spec"], v["olcum_kw"], kapasite_kwp=1000.0)}


def paket_h() -> dict:
    from pvquant.services.degerlendirme import belirsizlik as bl
    from pvquant.services.degerlendirme import sentetik as sn
    return {"veri": "sentetik: 100 gün, ham aralığı bilerek dar üretilmiş tahmin satırları",
            "ileri_degerlendirme": bl.ileri_degerlendir(sn.bant_satirlari(), 1000.0, kunye={"veri_turu": "sentetik"})}


# ---- saha kipi (arşivden salt okunur; isteğe bağlı) -----------------------------------------------------------------------------------------
def saha(kurulus: str, santral: str, bas: str, bit: str) -> dict:
    """Arşivlenmiş koşulardan A, B, H — YALNIZ SELECT, kiracı bağlamında. Gerçek veride çalıştırma kararı kullanıcınındır; betik hiçbir şey yazmaz."""
    from pvquant.services import plant_service
    from pvquant.services.degerlendirme import belirsizlik as bl
    from pvquant.services.degerlendirme import maliyet_kiyas as mq
    from pvquant.services.degerlendirme import model_kiyas as mk
    plant = plant_service.getir(kurulus, santral)
    if plant is None:
        return {"durum": "yok", "neden": "santral bu kuruluşta bulunamadı"}
    plant = {**plant, "id": str(plant["id"])}
    b0, b1 = pd.Timestamp(bas, tz="UTC"), pd.Timestamp(bit, tz="UTC")
    out = {"durum": "var", "kapsam": {"kurulus": str(kurulus), "santral": str(santral), "bas": b0, "bit": b1}}
    for ad, f in (("A", lambda: mk.model_kiyas(kurulus, plant, b0, b1)),
                  ("B", lambda: {k: v for k, v in mq.maliyet_kiyas(kurulus, plant, b0, b1).items() if k != "saatlik_tl"}),
                  ("H", lambda: bl.santral_belirsizlik(kurulus, plant, b0, b1))):
        try:
            out[ad] = f()
        except Exception as e:   # bir paket düşerse öbürleri yine raporlanır
            out[ad] = {"durum": "hata", "hata": f"{type(e).__name__}: {e}"}
    return out


def calistir(cikti: Path, paketler=PAKETLER, saha_kapsami: dict | None = None) -> int:
    from pvquant.services.degerlendirme import DENEY_SURUMU
    cikti.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    sonuc: dict = {"deney_surumu": DENEY_SURUMU, "paketler": {}}
    sureler, ozetler, hata_var = {}, {}, False
    islev = {"A": paket_a, "B": paket_b, "C": paket_c, "D": paket_d, "E": paket_e, "G": paket_g, "H": paket_h}
    for p in PAKETLER:
        if p not in paketler:
            continue
        t = time.time()
        try:
            if p == "F":
                e = sonuc["paketler"].get("E")
                r = paket_f(e if e and e.get("durum") == "tamam" else (paket_e() if "E" not in paketler else None))
            else:
                r = islev[p]()
            sonuc["paketler"][p] = {"ad": PAKET_ADI[p], "durum": "tamam", **r}
        except Exception as e:
            hata_var = True
            sonuc["paketler"][p] = {"ad": PAKET_ADI[p], "durum": "hata", "hata": f"{type(e).__name__}: {e}"}
            print(f"[{p}] HATA {type(e).__name__}: {e}", file=sys.stderr)
            traceback.print_exc()
        sureler[p] = round(time.time() - t, 2)
        ozetler[p] = _yaz(cikti / f"paket_{p}.json", sonuc["paketler"][p])
        print(f"[{p}] {PAKET_ADI[p]}: {sonuc['paketler'][p]['durum']} ({sureler[p]} sn)")
    if saha_kapsami:
        t = time.time()
        sonuc["saha"] = saha(**saha_kapsami)
        sureler["saha"] = round(time.time() - t, 2)
        print(f"[saha] arşivden salt okunur değerlendirme: {sonuc['saha'].get('durum')} ({sureler['saha']} sn)")
    ozet = _yaz(cikti / "t5_degerlendirme.json", sonuc)
    (cikti / "t5_degerlendirme.sha256").write_text(f"{ozet}  t5_degerlendirme.json\n", encoding="utf-8")
    _yaz(cikti / "t5_calisma.json", {
        "not": "DEĞİŞKEN alanlar: iki çalıştırma arasında farklı olması beklenir; sonuç karşılaştırmasına girmez",
        "baslangic_utc": datetime.fromtimestamp(t0, tz=timezone.utc).isoformat(timespec="seconds"), "toplam_sure_sn": round(time.time() - t0, 2), "paket_sure_sn": sureler,
        "paket_sha256": ozetler, "sonuc_sha256": ozet, "komut": [Path(sys.argv[0]).name, *sys.argv[1:]],
        "surumler": {"python": platform.python_version(), "numpy": np.__version__, "pandas": pd.__version__, "platform": platform.platform()}})
    print(f"sonuç: {cikti / 't5_degerlendirme.json'}  sha256 {ozet}")
    return 1 if hata_var else 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="T5 A–H tek komutluk değerlendirme (salt okunur; yazmaz, ağa çıkmaz)")
    ap.add_argument("--cikti", required=True, help="çıktı dizini (yoksa oluşturulur)")
    ap.add_argument("--paket", default=",".join(PAKETLER), help="virgülle paket harfleri (varsayılan: hepsi)")
    ap.add_argument("--kurulus", help="saha kipi: kuruluş kimliği (uuid)")
    ap.add_argument("--santral", help="saha kipi: santral kimliği (uuid)")
    ap.add_argument("--bas", help="saha kipi: dönem başı (UTC, dahil)")
    ap.add_argument("--bit", help="saha kipi: dönem sonu (UTC, hariç)")
    a = ap.parse_args(argv)
    paketler = tuple(x.strip().upper() for x in a.paket.split(",") if x.strip())
    bilinmeyen = [x for x in paketler if x not in PAKETLER]
    if bilinmeyen:
        ap.error("bilinmeyen paket: " + ", ".join(bilinmeyen))
    alan = [a.kurulus, a.santral, a.bas, a.bit]
    if any(alan) and not all(alan):
        ap.error("saha kipi için --kurulus, --santral, --bas ve --bit birlikte verilmelidir")
    return calistir(Path(a.cikti), paketler, {"kurulus": a.kurulus, "santral": a.santral, "bas": a.bas, "bit": a.bit} if all(alan) else None)


if __name__ == "__main__":
    raise SystemExit(main())
