"""Mod C M2 — tek santral YÖNETİŞİMLİ kalibrasyon aracı (işletme/test; 07.12.2026). Worker'ın `aylik_kalibrasyon` akışının aynısı
(ingest_service.veri_ozeti → calib_service.kalibrasyon_bayat_mi → calib_service.kalibre_et(hibrit=True)); C artefaktı üretilirse
calib_service v2676 alanlarını (artefakt_sha16/sha256, sürüm, onay_durumu, holdout_json, kiyas_json) kendisi yazar — aktivasyon AYRI
(scripts/mod_c_aktivasyon.py). Varsayılan KURU koşu: hiçbir şey yazmaz, yalnız uygunluk raporu. `--yaz` ile yazar (üretimde ayrı yetki ister).
Kullanım (PVQ_DB_URL sistem/sahip URL'si, PYTHONPATH=src):
    python scripts/kalibrasyon_kos.py --plant <uuid>                 # kuru: tazelik, geçerli saat, panel teknolojisi, mevcut kalibrasyon/artefakt
    python scripts/kalibrasyon_kos.py --plant <uuid> --yaz           # worker akışıyla aynı; bayat veri → atlanır (mevcut ayar korunur)
    python scripts/kalibrasyon_kos.py --plant <uuid> --yaz --bayat-yoksay   # elle (panel) kalibrasyon gibi tazelik eşiğine takılmaz
Çekirdek (calibration.py, modeller, eşikler) DEĞİŞMEZ; bu araç yalnız mevcut servisleri çağırır."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import pandas as pd


def santral_getir(plant_id: str) -> dict | None:
    from sqlalchemy import text

    from pvquant.db import sistem_baglami
    with sistem_baglami() as s:
        r = s.execute(text("SELECT p.*, p.tenant_id FROM plants p JOIN tenants t ON t.id = p.tenant_id "
                           "WHERE p.id = :p AND t.status = 'active' AND NOT p.archived"), {"p": plant_id}).mappings().first()
        return dict(r) if r else None


def uygunluk(plant: dict) -> dict:
    """SALT OKUNUR uygunluk raporu (kuru koşu)."""
    from pvquant.services import calib_service, ingest_service
    from pvquant.services import mod_c_aktivasyon_service as ms
    oz = ingest_service.veri_ozeti(plant["tenant_id"], plant["id"])
    bayat, neden = calib_service.kalibrasyon_bayat_mi(oz.get("son_ts"))
    tek, bilinen = calib_service.panel_teknolojisi_bilgi(plant.get("panel_tech"))
    try:
        mevcut = calib_service.kalibrasyon_ozeti(plant["tenant_id"], plant["id"])
    except Exception as e:   # özet yoksa kalibrasyon aracı yine koşabilir
        mevcut = {"hata": f"{type(e).__name__}: {e}"}
    artefaktlar = ms.artefaktlar(plant["tenant_id"], plant["id"])
    pencere = pencere_bilgisi(plant)   # 08.12 (T1): NWP arşiv kesimi sonrası geçerli saat — 0 ise kalibrasyon mümkün değil (kesim öncesi veri giremez)
    return {"santral": {"id": str(plant["id"]), "ad": plant.get("name"), "kwp": plant.get("capacity_kwp")},
            "veri": {"son_ts": str(oz.get("son_ts")), "valid_saat": oz.get("valid_saat"), "bayat": bayat, "tazelik": neden, "pencere": pencere},
            "panel_tech": {"kayit": plant.get("panel_tech"), "spec": tek, "bilinen": bilinen},
            "mevcut_kalibrasyon": mevcut, "artefaktlar": artefaktlar,
            "hukum": ("UYGUN DEĞİL: veri bayat" if bayat else ("UYGUN DEĞİL: panel teknolojisi bilinmiyor" if not bilinen else
                      ("UYGUN DEĞİL: kalibrasyon penceresi boş (NWP arşiv kesimi sonrası ölçüm yok)" if pencere.get("saat") == 0 else "uygun (kuru koşu; yazmak için --yaz)")))}


def pencere_bilgisi(plant: dict) -> dict:
    """SALT OKUNUR: NWP arşiv kesimi (acik_nwp.ARSIV_KESIM_UTC) sonrası geçerli ölçüm saati ve kesim tarihi; hesaplanamazsa {'saat': None}."""
    try:
        from pvquant.io.acik_nwp import ARSIV_KESIM_UTC
        from pvquant.services import calib_service, ingest_service
        df = calib_service.kalibrasyon_penceresi(ingest_service.scada_oku(plant["tenant_id"], plant["id"]))
        n = int(df["power_kw"].dropna().shape[0]) if df is not None and len(df) and "power_kw" in df.columns else 0
        _, pb = calib_service.pencere_sec(ingest_service.scada_oku(plant["tenant_id"], plant["id"]), plant, "otomatik")
        return {"saat": n, "kesim_utc": str(ARSIV_KESIM_UTC), "otomatik_secim": pb,
                "not": ("kesim öncesi veri yalnız tarihsel pencerede (dış meteo zinciri: CAMS e-postası) kullanılır; kesim sonrası ≥100 temiz gündüz saati olunca "
                        "otomatik seçim operasyonel (Mod B kapısı ayrıca holdout ve tavan ister; 500 = hibrit/Mod C eğitim asgarisi)"
                        if n < calib_service.MOD_B_ASGARI_SAAT else "operasyonel pencere örneklemi yeterli (kapı ayrıca holdout/tavan ister)")}
    except Exception as e:   # bilgi amaçlı; aracı düşürmez
        return {"saat": None, "hata": f"{type(e).__name__}: {e}"[:120]}


def meteo_dosyadan(yol: str):
    """08.12 (tarihsel kalibrasyon, yerel doğrulama): Open-Meteo ARŞİV API yanıtı biçimindeki JSON dosyasını (hourly: time, shortwave_radiation,
    temperature_2m, wind_speed_10m; ör. araştırma arşivindeki ERA5 Konya 2025) MeteoData'ya çevirir — kaynak «dosya:open-meteo-arsiv» etiketi.
    Üretim zinciri değil; yalnız izole DB'de gerçek geçmiş veriyle kalibrasyon kanıtı için. Değer üretmez/uydurmaz: dosya ne diyorsa o."""
    import dataclasses
    import json

    from pvquant.io.meteo import OpenMeteoClient
    with open(yol, encoding="utf-8") as f:
        veri = json.load(f)
    md = OpenMeteoClient()._parse_response(veri)
    model = "ERA5 (Open-Meteo arşivi, dosya)" if "era5" in str(yol).lower() else "Open-Meteo arşivi (dosya)"
    birim = (veri.get("hourly_units") or {}).get("wind_speed_10m", "km/h")   # Open-Meteo arşiv varsayılanı km/h; MeteoData sözleşmesi m/s
    ws = md.wind_speed_10m / 3.6 if str(birim).lower() in ("km/h", "kmh") else md.wind_speed_10m
    md = dataclasses.replace(md, kaynak="dosya:open-meteo-arsiv", nwp_model=f"{model}; rüzgar {birim}→m/s", wind_speed_10m=ws)

    def _getir(plant, df_index):
        bas, bit = pd.Timestamp(df_index.min()).tz_convert("UTC"), pd.Timestamp(df_index.max()).tz_convert("UTC")
        kes = {k: (getattr(md, k).loc[(getattr(md, k).index >= bas - pd.Timedelta(days=1)) & (getattr(md, k).index <= bit + pd.Timedelta(days=1))]
                   if getattr(md, k) is not None else None) for k in ("ghi", "temp_air", "wind_speed_10m", "relative_humidity", "cloud_cover", "precipitation", "snowfall")}
        return dataclasses.replace(md, **kes)
    return _getir


def meteo_plan_ayristir(metin: str | None) -> dict | None:
    """SAF (M2): 'ghi=cams,temp=era5_land' → {"ghi": "cams", "temp": "era5_land"}; None/boş → None. Doğrulama calib_service.meteo_plani'de."""
    if not metin:
        return None
    out = {}
    for parca in metin.split(","):
        if "=" not in parca:
            raise SystemExit(f"--meteo-plan biçimi 'bilesen=kaynak,...' olmalı; hatalı parça: {parca!r}")
        k, v = parca.split("=", 1)
        out[k.strip()] = v.strip()
    return out


def deney_calistir(a) -> int:
    """M3: rapor-only karşılaştırma (DB'den SCADA ya da --scada-dosya ile dosyadan); JSON rapor; çıkış 0."""
    import pandas as pd

    from pvquant.services import deney_service
    planlar = [meteo_plan_ayristir(x) if x.strip() not in ("otomatik", "") else {} for x in a.deney.split(";")]
    scada = None
    plant = None
    if a.scada_dosya:
        from pvquant.io.scada import SCADAData
        from pvquant.services import calib_service as cs
        plant = json.loads(Path(a.plant_json).read_text()) if a.plant_json else None
        if plant is None:
            raise SystemExit("--scada-dosya için --plant-json gerekir")
        plant.setdefault("id", "dosya")
        plant.setdefault("tenant_id", "dosya")
        plant.setdefault("name", "Dosya GES")
        df = pd.read_csv(a.scada_dosya, index_col=0, parse_dates=True)
        df.index = pd.DatetimeIndex(df.index)
        df.index = df.index.tz_localize("UTC") if df.index.tz is None else df.index.tz_convert("UTC")
        df = cs._kalibrasyon_izgarasi(df, plant)
        _o = lambda k: df[k] if k in df.columns and df[k].notna().any() else None   # noqa: E731
        scada = SCADAData(power_kw=df["power_kw"], energy_kwh=_o("energy_kwh"), poa_irradiance=_o("poa_wm2"), temp_ambient=_o("t_air"),
                          temp_module=_o("t_module"), wind_speed=_o("wind_ms"), plant_name=plant["name"], timestep_minutes=60)
    else:
        plant = santral_getir(a.plant)
        if plant is None:
            print(json.dumps({"durum": "error", "mesaj": "santral yok"}, ensure_ascii=False))
            return 1
    r = deney_service.karsilastir(plant["tenant_id"], plant, planlar, pencere=a.pencere, scada=scada, pb={"sinif": "dosya" if scada is not None else a.pencere},
                                  ilerleme=lambda ad, t, m: print(f"[deney] {ad}/{t} {m}", file=sys.stderr))
    print(json.dumps(r, ensure_ascii=False, indent=1, default=str))
    return 0


def kos(plant: dict, bayat_yoksay: bool, pencere: str = "otomatik", meteo_dosya: str | None = None, meteo_plan: dict | None = None) -> dict:
    """Worker `aylik_kalibrasyon` ile aynı akış; yazar. `pencere`: otomatik|operasyonel|tarihsel; `meteo_dosya`: yalnız yerel doğrulama."""
    from pvquant.services import calib_service, ingest_service
    oz = ingest_service.veri_ozeti(plant["tenant_id"], plant["id"])
    bayat, neden = calib_service.kalibrasyon_bayat_mi(oz.get("son_ts"))
    if bayat and not bayat_yoksay:
        return {"durum": "atlandi", "mesaj": f"kalibrasyon atlandı: {neden}; mevcut ayar korunur"}
    r = calib_service.kalibre_et(plant["tenant_id"], plant, hibrit=True, pencere=pencere, meteo_getir=(meteo_dosyadan(meteo_dosya) if meteo_dosya else None),
                                 meteo_plan=meteo_plan)   # 08.12 M2: --meteo-plan
    if not isinstance(r, dict):
        return {"durum": "error", "mesaj": "kalibre_et sözlük döndürmedi"}
    g = r.get("gate") or {}
    return {"durum": "ok" if r.get("mode") != "atlandi" else "atlandi", "mode": r.get("mode"), "calibration_id": str(r.get("calibration_id")),
            "mod_b_kapisi": r.get("kapi"), "mod_b_kapi_kaydi": r.get("kapi_kaydi"),   # 07.12: kapı reddi sebebi görünür (canlıda «atlandi» sebepsizdi)
            "artefakt": r.get("artefakt"),   # 07.12 ayrışma: aday artefakt (active=false, aday|reddedildi, bağlı kalibrasyon, sha16, idempotent)
            "pencere": r.get("pencere"), "challenger_notu": r.get("challenger_notu"), "tarihsel_hata": r.get("tarihsel_hata"),   # 08.12 tarihsel kalibrasyon
            "meteo": r.get("meteo"),   # 08.12 M2: plan istenen + gerçekleşen kaynak künyesi
            "hibrit_gecti": bool(g.get("gecti")), "hibrit_sebep": g.get("sebep"), "hibrit_hata": r.get("hibrit_hata"),
            "holdout_wmape": g.get("holdout_wmape"), "iyilesme_pct": g.get("iyilesme_pct"), "bayat_yoksayildi": bool(bayat and bayat_yoksay),
            "not": "artefakt active=false yazilir (aday|reddedildi); servis icin onay AYRI: scripts/mod_c_aktivasyon.py durum/ac (bag + sha yeniden dogrulanir)"}


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--plant", required=True)
    p.add_argument("--yaz", action="store_true", help="kuru koşu yerine gerçekten kalibre et (calibrations + ml_models yazar)")
    p.add_argument("--bayat-yoksay", action="store_true", help="tazelik eşiğine takılma (elle kalibrasyon)")
    p.add_argument("--pencere", choices=("otomatik", "operasyonel", "tarihsel"), default="otomatik", help="08.12: tarihsel = kesim öncesi ölçüm + dış meteo zinciri (CAMS)")
    p.add_argument("--meteo-dosya", dest="meteo_dosya", default=None, help="YALNIZ yerel doğrulama: Open-Meteo arşiv JSON dosyasından meteo")
    p.add_argument("--deney", default=None, help="09.12 M3: RAPOR-ONLY kaynak karşılaştırması; planlar ';' ile: 'otomatik;temp=era5;temp=nasa_power' (en çok 4); kayıt yazmaz")
    p.add_argument("--scada-dosya", dest="scada_dosya", default=None, help="YALNIZ yerel doğrulama: ölçüm CSV'si (ts,power_kw[,poa_wm2,t_air]); --deney ile; santral künyesi --plant-json")
    p.add_argument("--plant-json", dest="plant_json", default=None, help="YALNIZ yerel doğrulama: santral künyesi JSON (name,lat,lon,capacity_kwp,tilt,azimuth,ac_limit_kw,tz)")
    p.add_argument("--meteo-plan", dest="meteo_plan", default=None, help="08.12 M2: elle kaynak planı 'ghi=cams,temp=era5_land,wind=nasa_power' (eksik bileşen otomatik); kapsamıyorsa atlandi")
    a = p.parse_args()
    if a.deney is not None:
        return deney_calistir(a)
    plant = santral_getir(a.plant)
    if plant is None:
        print(json.dumps({"durum": "error", "mesaj": "santral yok ya da arşivli/pasif kiracı"}, ensure_ascii=False))
        return 2
    sonuc = kos(plant, a.bayat_yoksay, a.pencere, a.meteo_dosya, meteo_plan_ayristir(a.meteo_plan)) if a.yaz else uygunluk(plant)
    print(json.dumps(sonuc, ensure_ascii=False, indent=2, default=str))
    return 0 if sonuc.get("durum", "ok") != "error" else 1


if __name__ == "__main__":
    raise SystemExit(main())
