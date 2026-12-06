"""Mod C C2 — santral kapsamlı aktivasyon aracı (işletme; 01.12.2026). Kullanım (PVQ_DB_URL kiracı/sistem URL'si ile):
    python scripts/mod_c_aktivasyon.py --tenant <uuid> --plant <uuid> liste
    python scripts/mod_c_aktivasyon.py --tenant <uuid> --plant <uuid> ac --ml-model <uuid> --onaylayan "ad soyad" --gerekce "..."
    python scripts/mod_c_aktivasyon.py --tenant <uuid> --plant <uuid> kapat --onaylayan "ad soyad" --gerekce "..."
    python scripts/mod_c_aktivasyon.py --tenant <uuid> --plant <uuid> geri-al --ml-model <eski uuid> --onaylayan "ad soyad"
Yalnız ekleme: her karar yeni satır (denetim izi). Küresel kesici (`mod_c_musteri`) ayarı bu araçla DEĞİŞMEZ."""
from __future__ import annotations

import argparse
import json


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--tenant", required=True)
    p.add_argument("--plant", required=True)
    p.add_argument("eylem", choices=["liste", "ac", "kapat", "geri-al"])
    p.add_argument("--ml-model")
    p.add_argument("--onaylayan")
    p.add_argument("--gerekce")
    a = p.parse_args()
    from pvquant.services import mod_c_aktivasyon_service as ms
    if a.eylem == "liste":
        print(json.dumps({"son_onay": ms.son_onay(a.tenant, a.plant), "artefaktlar": ms.artefaktlar(a.tenant, a.plant),
                          "gecmis": ms.gecmis(a.tenant, a.plant)}, ensure_ascii=False, indent=2, default=str))
        return 0
    if not a.onaylayan:
        p.error("--onaylayan zorunlu")
    if a.eylem == "ac":
        if not a.ml_model:
            p.error("--ml-model zorunlu")
        print(json.dumps(ms.onay_yaz(a.tenant, a.plant, durum="acik", onaylayan=a.onaylayan, gerekce=a.gerekce, ml_model_id=a.ml_model), ensure_ascii=False))
    elif a.eylem == "kapat":
        print(json.dumps(ms.onay_yaz(a.tenant, a.plant, durum="kapali", onaylayan=a.onaylayan, gerekce=a.gerekce, ml_model_id=a.ml_model), ensure_ascii=False))
    else:
        if not a.ml_model:
            p.error("--ml-model zorunlu")
        print(json.dumps(ms.sampiyonu_geri_al(a.tenant, a.plant, a.ml_model, aktor=a.onaylayan, gerekce=a.gerekce), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
