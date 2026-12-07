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
        return {"saat": n, "kesim_utc": str(ARSIV_KESIM_UTC), "not": ("kesim öncesi veri kalibrasyona giremez; ≥500 temiz gündüz saati gerekir" if n < 500 else "yeterli")}
    except Exception as e:   # bilgi amaçlı; aracı düşürmez
        return {"saat": None, "hata": f"{type(e).__name__}: {e}"[:120]}


def kos(plant: dict, bayat_yoksay: bool) -> dict:
    """Worker `aylik_kalibrasyon` ile aynı akış; yazar."""
    from pvquant.services import calib_service, ingest_service
    oz = ingest_service.veri_ozeti(plant["tenant_id"], plant["id"])
    bayat, neden = calib_service.kalibrasyon_bayat_mi(oz.get("son_ts"))
    if bayat and not bayat_yoksay:
        return {"durum": "atlandi", "mesaj": f"kalibrasyon atlandı: {neden}; mevcut ayar korunur"}
    r = calib_service.kalibre_et(plant["tenant_id"], plant, hibrit=True)
    if not isinstance(r, dict):
        return {"durum": "error", "mesaj": "kalibre_et sözlük döndürmedi"}
    g = r.get("gate") or {}
    return {"durum": "ok" if r.get("mode") != "atlandi" else "atlandi", "mode": r.get("mode"), "calibration_id": str(r.get("calibration_id")),
            "mod_b_kapisi": r.get("kapi"), "mod_b_kapi_kaydi": r.get("kapi_kaydi"),   # 07.12: kapı reddi sebebi görünür (canlıda «atlandi» sebepsizdi)
            "artefakt": r.get("artefakt"),   # 07.12 ayrışma: aday artefakt (active=false, aday|reddedildi, bağlı kalibrasyon, sha16, idempotent)
            "hibrit_gecti": bool(g.get("gecti")), "hibrit_sebep": g.get("sebep"), "hibrit_hata": r.get("hibrit_hata"),
            "holdout_wmape": g.get("holdout_wmape"), "iyilesme_pct": g.get("iyilesme_pct"), "bayat_yoksayildi": bool(bayat and bayat_yoksay),
            "not": "artefakt active=false yazilir (aday|reddedildi); servis icin onay AYRI: scripts/mod_c_aktivasyon.py durum/ac (bag + sha yeniden dogrulanir)"}


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--plant", required=True)
    p.add_argument("--yaz", action="store_true", help="kuru koşu yerine gerçekten kalibre et (calibrations + ml_models yazar)")
    p.add_argument("--bayat-yoksay", action="store_true", help="tazelik eşiğine takılma (elle kalibrasyon)")
    a = p.parse_args()
    plant = santral_getir(a.plant)
    if plant is None:
        print(json.dumps({"durum": "error", "mesaj": "santral yok ya da arşivli/pasif kiracı"}, ensure_ascii=False))
        return 2
    sonuc = kos(plant, a.bayat_yoksay) if a.yaz else uygunluk(plant)
    print(json.dumps(sonuc, ensure_ascii=False, indent=2, default=str))
    return 0 if sonuc.get("durum", "ok") != "error" else 1


if __name__ == "__main__":
    raise SystemExit(main())
