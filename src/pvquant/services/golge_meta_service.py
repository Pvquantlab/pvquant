"""K8.4 (19.12.2026) — gölge (paralel kanıt) koşusu META VERİSİ, müşteri özeti için YALNIZ OKUMA.
Gölge motoru/arşivi (golge_service) burada çağrılmaz; API bu modülü tanır, motoru değil (tests/test_golge_etiket_dislama G2 pini korunur).
Hiçbir alan Mod C aktivasyonu, kabul ya da başarı anlamı taşımaz; eşik/kıyas değeri yoktur."""
from __future__ import annotations

import pandas as pd
from sqlalchemy import text as _text

from pvquant.services.karne_kurali import ETIKET_GOLGE

GOLGE_META_ESKI_SAAT = 48          # son gölge koşusu bundan eskiyse «eski» (günlük koşu + bir gün tolerans)
GOLGE_META_PENCERE_GUN = 30        # protokol penceresi (bilgi; karar değil)


def golge_meta_saf(kosular: list[dict], simdi, listede: bool | None = None) -> dict:
    """K8.4 (19.12.2026) SAF. Müşteri özetine gölge (paralel kanıt) koşusu META VERİSİ: son başarılı koşu zamanı, o koşudaki modlar, 30 günlük
    pencere ilerlemesi. Üç durum ayrılır: 'yok' (hiç gölge koşusu yok / santral listede değil), 'eski' (son koşu > GOLGE_META_ESKI_SAAT), 'var'.
    Hiçbir yerde Mod C aktivasyonu, kabul ya da başarı ima edilmez; eşik/kıyas değeri taşımaz. kosular: [{run_at, mode}] etiket='golge' satırları."""
    simdi = pd.Timestamp(simdi).tz_convert("UTC") if pd.Timestamp(simdi).tzinfo else pd.Timestamp(simdi, tz="UTC")
    sat = []
    for k in kosular or []:
        t = k.get("run_at")
        if t is None:
            continue
        t = pd.Timestamp(t); t = t.tz_convert("UTC") if t.tzinfo else t.tz_localize("UTC")
        if t <= simdi:
            sat.append((t, str(k.get("mode") or "").upper()))
    not_ = "paralel kanıt koşusu; müşteri tahminini ve yayını etkilemez; aktivasyon kararı değildir"
    if not sat:
        return {"durum": "yok", "son_kosu": None, "modlar": [], "pencere": {"gun": 0, "hedef_gun": GOLGE_META_PENCERE_GUN, "ilk_kosu": None},
                "listede": listede, "not": not_}
    sat.sort()
    son = sat[-1][0]
    son_gun = son.normalize()
    modlar = sorted({m for t, m in sat if t.normalize() == son_gun and m})
    pencere_bas = simdi - pd.Timedelta(days=GOLGE_META_PENCERE_GUN)
    gunler = {t.normalize() for t, _ in sat if t >= pencere_bas}
    yas_saat = (simdi - son).total_seconds() / 3600.0
    durum = "eski" if yas_saat > GOLGE_META_ESKI_SAAT else "var"
    return {"durum": durum, "son_kosu": son.isoformat(), "yas_saat": round(yas_saat, 1), "modlar": modlar,
            "pencere": {"gun": len(gunler), "hedef_gun": GOLGE_META_PENCERE_GUN, "ilk_kosu": sat[0][0].isoformat()},
            "listede": listede, "not": not_}


def golge_meta(tenant_id, plant_id, simdi: pd.Timestamp | None = None, ayar=None) -> dict:
    """DB (salt okunur, kiracı bağlamı — RLS): santralın etiket='golge' koşuları (son 45 gün) → golge_meta_saf. Hata özet ucunu düşürmez."""
    from pvquant.db import tenant_baglami
    simdi = pd.Timestamp.now(tz="UTC") if simdi is None else simdi
    bas = (pd.Timestamp(simdi).tz_convert("UTC") - pd.Timedelta(days=GOLGE_META_PENCERE_GUN + 15)).to_pydatetime()
    with tenant_baglami(tenant_id) as s:
        rows = s.execute(_text("SELECT run_at, mode FROM forecast_runs WHERE plant_id=:p AND etiket=:e AND run_at >= :b ORDER BY run_at"),
                         {"p": plant_id, "e": ETIKET_GOLGE, "b": bas}).all()
    try:
        listede = str(plant_id).lower() in _golge_santraller(ayar).get("santraller", frozenset())
    except Exception:
        listede = None
    return golge_meta_saf([{"run_at": r[0], "mode": r[1]} for r in rows], simdi, listede)




def _golge_santraller(ayar=None) -> dict:
    """Ayar: gölge listesindeki santral kimlikleri (küçük harf) — fail-closed (okunamazsa boş)."""
    try:
        from pvquant.config import Settings
        s = ayar or Settings()
        return {"santraller": frozenset(x.strip().lower() for x in str(getattr(s, "golge_santraller", "") or "").split(",") if x.strip())}
    except Exception:
        return {"santraller": frozenset()}
