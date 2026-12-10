"""Mod C C2 — santral kapsamlı aktivasyon aracı (işletme; 01.12.2026). Kullanım (PVQ_DB_URL kiracı/sistem URL'si ile):
    python scripts/mod_c_aktivasyon.py --tenant <uuid> --plant <uuid> liste
    python scripts/mod_c_aktivasyon.py --tenant <uuid> --plant <uuid> ac --ml-model <uuid> --onaylayan "ad soyad" --gerekce "..."
    python scripts/mod_c_aktivasyon.py --tenant <uuid> --plant <uuid> kapat --onaylayan "ad soyad" --gerekce "..."
    python scripts/mod_c_aktivasyon.py --tenant <uuid> --plant <uuid> geri-al --ml-model <eski uuid> --onaylayan "ad soyad"
    python scripts/mod_c_aktivasyon.py --tenant <uuid> --plant <uuid> durum          # M3 (07.12.2026): bayraklar, bekçi ÖN hükmü, gölge hazırlık kontrolü
    … ac|kapat|geri-al --kuru                                                       # M3: yazmadan ne yazılacağını göster
Yalnız ekleme: her karar yeni satır (denetim izi). Küresel kesici (`mod_c_musteri`) ayarı bu araçla DEĞİŞMEZ."""
from __future__ import annotations

import argparse
import json


def durum(tenant: str, plant: str) -> dict:
    """M3 (07.12.2026; SALT OKUNUR): küresel/gölge bayrakları, santralın son onayı ve artefaktları, bekçi ÖN hükmü (on_karar; pickle
    yüklemeden), gölge hazırlık kontrolü (C3) — işletme aracı için tek bakış. DB/ağ yazmaz."""
    from sqlalchemy import text

    from pvquant.config import get_settings
    from pvquant.db import sistem_baglami
    from pvquant.services import golge_service as gs
    from pvquant.services import mod_c_aktivasyon_service as ms
    from pvquant.services import mod_c_bekcisi as mb
    ayar = get_settings()
    akt, golge = mb.mod_c_aktivasyon(ayar), mb.golge_aktivasyon(ayar)
    son = ms.son_onay(tenant, plant)
    art = ms.artefaktlar(tenant, plant)
    aktif = next((x for x in art if x.get("active")), None)
    sha = (aktif or {}).get("artefakt_sha16")
    kal_id = ms.aktif_kalibrasyon_id(tenant, plant)   # 07.12 ayrisma: servis kalibrasyonu; artefakt bagi bununla eslesmeli
    mode, neden = mb.on_karar(akt, sha, son, artefakt_var=aktif is not None,
                              bagli_kalibrasyon_id=(aktif or {}).get("kalibrasyon_id"), aktif_kalibrasyon_id=kal_id)
    with sistem_baglami() as s:
        ids = [str(r[0]) for r in s.execute(text("SELECT id FROM plants WHERE NOT archived"))]
    hazir = gs.golge_hazirlik_kontrolu(ayar, ids, onayli_sha16=golge["onayli"], goc_var=True)
    return {"bayraklar": {"mod_c_musteri": akt["etkin"], "mod_c_golge": golge["etkin"], "onayli_sha16": sorted(akt["onayli"]),
                          "golge": gs.golge_ayarlari(ayar)},
            "santral": {"son_onay": son, "aktif_artefakt": aktif, "artefakt_sayisi": len(art), "aktif_kalibrasyon_id": kal_id,
                        "bekleyen_adaylar": [{"id": x["id"], "surum": x.get("surum"), "sha16": x.get("artefakt_sha16"), "kalibrasyon_id": x.get("kalibrasyon_id"),
                                              "bag_uyumlu": mb.kalibrasyon_bagi_uyumlu(x.get("kalibrasyon_id"), kal_id)}
                                             for x in art if x.get("onay_durumu") == "aday"]},
            "bekci_on_hukmu": {"mode": mode, "geri_dusus": neden,
                               "not": "C = pickle yukleme/kod uyumu haric tum kapilar gecti; nihai karar calisma aninda ml_artefakti_sec"},
            "golge_hazirlik": hazir}


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--tenant", required=True)
    p.add_argument("--plant", required=True)
    p.add_argument("eylem", choices=["liste", "ac", "kapat", "geri-al", "durum"])
    p.add_argument("--ml-model")
    p.add_argument("--onaylayan")
    p.add_argument("--gerekce")
    p.add_argument("--kuru", action="store_true", help="M3: kuru deneme, yazma yok; eklenecek kaydi goster")
    a = p.parse_args()
    from pvquant.services import mod_c_aktivasyon_service as ms
    if a.eylem == "durum":
        print(json.dumps(durum(a.tenant, a.plant), ensure_ascii=False, indent=2, default=str))
        return 0
    if a.kuru and a.eylem in ("ac", "kapat", "geri-al"):
        print(json.dumps({"kuru": True, "eylem": a.eylem, "tenant": a.tenant, "plant": a.plant, "ml_model": a.ml_model, "onaylayan": a.onaylayan,
                          "gerekce": a.gerekce, "not": "kuru deneme, yazma yok; --kuru kaldirilinca mod_c_aktivasyon tablosuna yeni kayit eklenir (yalniz ekleme)"}, ensure_ascii=False, indent=2))
        return 0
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
