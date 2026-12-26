"""MÜŞTERİ ALIM PROVASI (T1, 08.12.2026) — gerçek veri dosyasıyla uçtan uca, tekrarlanabilir, YEREL test DB'de.
Kullanım (PYTHONPATH=src, PVQ_DB_URL = yerel test DB):
  python scripts/onboarding_prova.py --dosya <csv|xlsx> --kwp 1.43 --lat 37.87 --lon 32.49 [--ac-limit 1.2] [--tz Europe/Istanbul]
         [--firma "Prova A.Ş."] [--santral "Prova GES"] [--donusturucu zenodo_konya --yil 2025] [--hibrit] [--cikti prova.json]
Adımlar: DB güvenlik kapısı → kiracı (idempotent, e-postaya göre) → santral (ada göre) → [dönüştürücü] → içe alma (ingestion pipeline)
→ veri özeti → veri kalitesi taraması (T2; yalnız rapor) → kalibrasyon (Mod B; --hibrit ile C adayı) → tahmin + arşiv (ağ: Open-Meteo)
→ karne (gece_skill) → Finansal Etki üretim özeti → alarm taraması. Her adım JSON'a yazılır; ilk FAIL'de durur (çıkış 1).
GÜVENLİK: PVQ_DB_URL ana makinesi localhost/127.0.0.1/::1/db değilse --uretim-onayi olmadan ÇALIŞMAZ (üretime yazmaz). Gerçek kiracılara dokunmaz.
Çekirdek/eşik değişmez; yalnız mevcut servisleri zincirler (smoke.py kalıbı)."""
from __future__ import annotations

import argparse
import json
import secrets
import sys
import time
import traceback
from pathlib import Path
from urllib.parse import urlparse

import pandas as pd

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO))   # apps.worker (karne işi) depo kökünden içe alınır

YEREL_HOSTLAR = {"localhost", "127.0.0.1", "::1", "db", "[::1]"}


def zenodo_konya_donustur(xlsx: Path, yil: int, cikti: Path) -> dict:
    """Zenodo 19245713 (Konya, KTÜN; 5 panelli çatı sistemi): DATA sayfası başlıksız; kolon 0 = yılın günü (1..295), 2 = saat (1..24),
    4 = hava sıcaklığı °C, 6 = rüzgâr m/s, 9 = güneş ışınımı W/m² (GHI), 20 = toplam PV gücü W. Saat N → aralık başı N−1 (yerel saat).
    Çıktı CSV: Time, Active Power(kW), Ambient Temperature(°C), Wind Speed(m/s), GHI(W/m2). GHI, POA olarak EŞLENMEZ (fizik uydurmasına girmez);
    yalnız veri kalitesi taraması okur. Hiçbir değer düzeltilmez."""
    df = pd.read_excel(xlsx, sheet_name="DATA", header=None)
    gun, saat = df[0].astype(int), df[2].astype(int)
    ts = pd.to_datetime(f"{yil}-01-01") + pd.to_timedelta(gun - 1, unit="D") + pd.to_timedelta(saat - 1, unit="h")
    out = pd.DataFrame({"Time": ts.dt.strftime("%Y-%m-%d %H:%M:%S"), "Active Power(kW)": (df[20].astype(float) / 1000.0).round(4),
                        "Ambient Temperature(°C)": df[4].astype(float), "Wind Speed(m/s)": df[6].astype(float), "GHI(W/m2)": df[9].astype(float)})
    out.to_csv(cikti, index=False)
    return {"satir": len(out), "bas": out["Time"].iloc[0], "bit": out["Time"].iloc[-1], "kw_max": float(out["Active Power(kW)"].max()), "cikti": str(cikti)}


DONUSTURUCULER = {"zenodo_konya": zenodo_konya_donustur}


class Prova:
    def __init__(self, a: argparse.Namespace):
        self.a = a
        self.rapor: dict = {"baslangic": pd.Timestamp.now("UTC").isoformat(), "adimlar": []}
        self.tid = self.pid = None
        self.plant: dict | None = None
        self.dosya = Path(a.dosya)
        self.ghi: pd.Series | None = None

    # -- yardımcılar
    def adim(self, ad, fn):
        t0 = time.perf_counter()
        try:
            detay = fn() or {}
            self.rapor["adimlar"].append({"adim": ad, "durum": "OK", "sure_sn": round(time.perf_counter() - t0, 1), **detay})
            print(f"  [OK]   {ad} ({time.perf_counter() - t0:.1f} s) {json.dumps(detay, ensure_ascii=False, default=str)[:200]}")
        except Exception as e:
            self.rapor["adimlar"].append({"adim": ad, "durum": "FAIL", "hata": f"{type(e).__name__}: {e}"[:400], "iz": traceback.format_exc()[-1200:]})
            print(f"  [FAIL] {ad}: {type(e).__name__}: {e}")
            self.bitir(1)

    def bitir(self, kod: int):
        self.rapor["bitis"] = pd.Timestamp.now("UTC").isoformat()
        self.rapor["sonuc"] = "PASS" if kod == 0 else "FAIL"
        if self.a.cikti:
            Path(self.a.cikti).write_text(json.dumps(self.rapor, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
            print(f"rapor → {self.a.cikti}")
        print(f"PROVA: {self.rapor['sonuc']}")
        sys.exit(kod)

    # -- adımlar
    def a0_guvenlik(self):
        import os
        url = os.environ.get("PVQ_DB_URL", "")
        host = (urlparse(url.replace("postgresql+psycopg", "postgresql")).hostname or "").lower()
        if host not in YEREL_HOSTLAR and not self.a.uretim_onayi:
            raise RuntimeError(f"PVQ_DB_URL ana makinesi '{host}' yerel değil — prova üretime yazmaz; bilinçli ise --uretim-onayi")
        from sqlalchemy import text

        from pvquant.db import sistem_baglami
        with sistem_baglami() as s:
            n = s.execute(text("SELECT count(*) FROM tenants")).scalar()
            surum = s.execute(text("SELECT version_num FROM alembic_version")).scalar()
        return {"db_host": host, "tenants": n, "alembic": surum}

    def a1_kiraci(self):
        from sqlalchemy import text

        from pvquant.db import sistem_baglami
        from pvquant.services import auth_service
        eposta = self.a.eposta
        with sistem_baglami() as s:
            row = s.execute(text("SELECT tenant_id FROM users WHERE email=:e"), {"e": eposta}).first()
        if row:
            self.tid = str(row.tenant_id)
            return {"tenant": self.tid[:8], "yeni": False}
        self.tid, _ = auth_service.tenant_ve_admin_olustur(self.a.firma, eposta, secrets.token_urlsafe(24))   # parola rastgele, gösterilmez
        return {"tenant": self.tid[:8], "yeni": True}

    def a2_santral(self):
        from pvquant.services import plant_service
        ps = [p for p in plant_service.listele(self.tid) if p["name"] == self.a.santral]
        if ps:
            self.pid = str(ps[0]["id"])
        else:
            self.pid = plant_service.olustur(self.tid, name=self.a.santral, lat=self.a.lat, lon=self.a.lon, tz=self.a.tz, capacity_kwp=self.a.kwp,
                                             tilt=self.a.tilt, azimuth=self.a.azimuth, panel_tech=self.a.panel_tech, ac_limit_kw=self.a.ac_limit)
        self.plant = dict(plant_service.getir(self.tid, self.pid))
        self.plant.setdefault("tenant_id", self.tid)
        self.plant["id"] = str(self.plant["id"])
        return {"plant": self.pid[:8], "kwp": self.plant.get("capacity_kwp"), "panel": self.plant.get("panel_tech")}

    def a3_donustur(self):
        if not self.a.donusturucu:
            return {"atlandi": "dönüştürücü yok (dosya doğrudan)"}
        cikti = self.dosya.with_suffix(".prova.csv")
        r = DONUSTURUCULER[self.a.donusturucu](self.dosya, self.a.yil, cikti)
        self.dosya = cikti
        return r

    def a4_ice_al(self):
        from pvquant.services.ingest_service import yukle_ve_kaydet
        r = yukle_ve_kaydet(self.tid, self.pid, self.dosya, capacity_kwp=self.a.kwp, latitude=self.a.lat, longitude=self.a.lon, source_timezone=self.a.tz)
        if r["n_satir"] <= 0:
            raise RuntimeError("içe alma 0 satır")
        if self.a.ghi_sutun:
            ham = pd.read_csv(self.dosya)
            ts = pd.to_datetime(ham["Time"]).dt.tz_localize(self.a.tz, ambiguous="NaT", nonexistent="shift_forward").dt.tz_convert("UTC")
            self.ghi = pd.Series(ham[self.a.ghi_sutun].astype(float).values, index=ts).dropna()
        return {"batch": r["batch_id"][:8], "satir": r["n_satir"], "ghi_sutun": self.a.ghi_sutun}

    def a5_veri_ozeti(self):
        import importlib.util

        from pvquant.services import ingest_service
        oz = ingest_service.veri_ozeti(self.tid, self.pid)
        spec = importlib.util.spec_from_file_location("kalibrasyon_kos", REPO / "scripts" / "kalibrasyon_kos.py")
        kk = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(kk)
        pencere = kk.pencere_bilgisi({**self.plant, "tenant_id": self.tid})   # NWP arşiv kesimi sonrası saat: 0 → kalibrasyon mümkün değil
        return {**{k: (str(v) if k == "son_ts" else v) for k, v in oz.items()}, "kalibrasyon_penceresi": pencere}

    def a6_veri_kalitesi(self):
        from pvquant.services import veri_kalite_tarama as vk
        r = vk.santral_tara(self.tid, self.plant, ghi=self.ghi)
        kisa = {k: r.get(k, {}).get("sinif") for k in ("zaman_kaymasi", "ac_asimi", "kis_uretim_kaybi")}
        kisa["kaynak_ghi"] = r.get("kaynak", {}).get("ghi")
        kisa["mesajlar"] = {k: r.get(k, {}).get("mesaj") for k in ("zaman_kaymasi", "ac_asimi", "kis_uretim_kaybi")}
        self.rapor["veri_kalitesi"] = r
        return kisa

    def a7_kalibrasyon(self):
        import importlib.util

        from pvquant.services import calib_service
        spec = importlib.util.spec_from_file_location("kalibrasyon_kos", REPO / "scripts" / "kalibrasyon_kos.py")
        kk = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(kk)
        r = calib_service.kalibre_et(self.tid, self.plant, hibrit=self.a.hibrit, pencere=self.a.pencere,
                                     meteo_getir=(kk.meteo_dosyadan(self.a.meteo_dosya) if self.a.meteo_dosya else None))   # 08.12 tarihsel pencere / yerel meteo dosyası
        if r.get("mode") == "atlandi":
            return {"mode": "atlandi", "mod_b_kapisi": r.get("kapi"), "artefakt": (r.get("artefakt") or {}).get("onay_durumu"), "pencere": r.get("pencere")}
        if not r.get("calibration_id"):
            raise RuntimeError("calibrations satırı yok")
        g = r.get("gate") or {}
        return {"mode": r["mode"], "eta_bos": round(float(r["eta_bos"]), 4), "n_valid_hours": r.get("n_valid_hours"), "pencere": r.get("pencere"), "challenger_notu": r.get("challenger_notu"),
                "hibrit": ({"gecti": g.get("gecti"), "holdout_wmape": g.get("holdout_wmape"), "artefakt": (r.get("artefakt") or {}).get("onay_durumu")} if self.a.hibrit else "istenmedi")}

    def a8_tahmin(self):
        from pvquant.services import forecast_service
        run_id = forecast_service.uret_ve_kaydet(self.tid, self.plant, etiket="elle")   # etiket sözlüğü: elle = operatör koşusu (prova sözlük dışı)
        df = forecast_service.son_kosu(self.tid, self.pid)
        if df is None or len(df) < 24:
            raise RuntimeError(f"son_kosu={0 if df is None else len(df)}")
        return {"run": str(run_id)[:8], "saat": len(df)}

    def a9_karne(self):
        from sqlalchemy import text

        import apps.worker.main as w
        from pvquant.db import tenant_baglami
        w.gece_skill({**self.plant, "tenant_id": self.tid}, pencere_gun=400)
        with tenant_baglami(self.tid) as s:
            n = s.execute(text("SELECT count(*) FROM skill_daily WHERE plant_id=:p"), {"p": self.pid}).scalar()
        return {"skill_daily": n, "not": ("tahmin–ölçüm örtüşmesi yok (geçmiş dosya); karne gece işinde ölçüm geldikçe dolar" if n == 0 else "dolu")}

    def a10_fem(self):
        from pvquant.services import finansal_etki_service as fe
        oz = fe.uretim_ozeti(self.tid, self.plant, None)
        return {"donem": (oz.get("donem") or {}).get("kod") if isinstance(oz.get("donem"), dict) else oz.get("donem"),
                "hesap_durumu": oz.get("hesap_durumu") or oz.get("durum"), "anahtarlar": sorted(oz.keys())[:12]}

    def a11_alarm(self):
        from pvquant.services.alarm_service import tara
        tara({**self.plant, "tenant_id": self.tid})
        return {"tarandi": True}

    def calistir(self):
        print(f"PVQuant müşteri alım provası — {self.a.firma} / {self.a.santral} / {self.dosya.name}")
        for ad, fn in (("0 DB güvenlik kapısı", self.a0_guvenlik), ("1 kiracı", self.a1_kiraci), ("2 santral", self.a2_santral),
                       ("3 dönüştürücü", self.a3_donustur), ("4 içe alma", self.a4_ice_al), ("5 veri özeti", self.a5_veri_ozeti),
                       ("6 veri kalitesi taraması", self.a6_veri_kalitesi), ("7 kalibrasyon", self.a7_kalibrasyon), ("8 tahmin+arşiv", self.a8_tahmin),
                       ("9 karne", self.a9_karne), ("10 finansal etki özeti", self.a10_fem), ("11 alarm taraması", self.a11_alarm)):
            self.adim(ad, fn)
        self.bitir(0)


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--dosya", required=True)
    p.add_argument("--kwp", type=float, required=True)
    p.add_argument("--lat", type=float, required=True)
    p.add_argument("--lon", type=float, required=True)
    p.add_argument("--tz", default="Europe/Istanbul")
    p.add_argument("--ac-limit", dest="ac_limit", type=float, default=None)
    p.add_argument("--tilt", type=float, default=None)
    p.add_argument("--azimuth", type=float, default=None)
    p.add_argument("--panel-tech", dest="panel_tech", default="monofacial")
    p.add_argument("--firma", default="Prova Müşterisi A.Ş.")
    p.add_argument("--santral", default="Prova GES")
    p.add_argument("--eposta", default="prova@pvquant.internal")
    p.add_argument("--donusturucu", choices=sorted(DONUSTURUCULER), default=None)
    p.add_argument("--yil", type=int, default=2025, help="dönüştürücü için takvim yılı (Zenodo gün-of-year)")
    p.add_argument("--ghi-sutun", dest="ghi_sutun", default=None, help="dönüştürülen/verilen CSV'de GHI sütunu (veri kalitesi taraması için)")
    p.add_argument("--hibrit", action="store_true", help="kalibrasyonda Mod C adayı da üret (yavaş; LightGBM)")
    p.add_argument("--pencere", choices=("otomatik", "operasyonel", "tarihsel"), default="otomatik")
    p.add_argument("--meteo-dosya", dest="meteo_dosya", default=None, help="YALNIZ yerel doğrulama: Open-Meteo arşiv JSON")
    p.add_argument("--cikti", default=None)
    p.add_argument("--uretim-onayi", dest="uretim_onayi", action="store_true", help="yerel olmayan DB'ye bilinçli yazım (varsayılan reddedilir)")
    Prova(p.parse_args()).calistir()
    return 0


if __name__ == "__main__":
    sys.exit(main())
