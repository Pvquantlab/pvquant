"""v2.280 — Tablo 3.2 satır 11: portföy / hiyerarşik uzlaştırma (MinT — Wickramasuriya, Athanasopoulos & Hyndman 2019).

Hiyerarşi: portföy (toplam) → santraller. Taban tahminler santralların son koşuları (P50 ve bant); üst düğüm için bağımsız
tahmin yoksa (portföy düzeyinde ayrı model yok) bottom-up = toplam (zaten tutarlı). ≥2 santral ve ≥14 gün ortak artık
geçmişi varsa MinT-shrink: santral artık kovaryansı (büzülmüş) ile ağırlıklı en küçük kareler — bir santralin sistematik
hatası ötekilerle dengelenir; sonuç yine toplamı tutar (tutarlilik_kontrol). Kantiller taban kantilleri ayrı ayrı
uzlaştırılarak (yaklaşık). Tek santralde dürüstçe 'bottom-up (uzlaştırma gerekmez)'. Kayıt yazmaz; sunum katmanı.
"""
from __future__ import annotations

from pvquant.zaman import PIYASA_TZ

import numpy as np
import pandas as pd

from pvquant.ext.tahmin import portfoy as hp
from pvquant.ext.tahmin import portfoy_belirsizlik as pb   # Faz 3 tur 2 (T-01): P10/P90 bağımlılıklı bant, naif kantil toplamı değil
from pvquant.services import kalite_sozlugu as _ks   # v2.598 (F4-C): flag süzgeci tek sözlükten
from pvquant.services.karne_kurali import yayin_kosu_sql as _yayin_sql   # v2.597 (F4-B): yayımlanmış koşu süzgeci

MIN_GUN = 14


def uzlastir_df(tahminler: dict[str, pd.DataFrame], artiklar: pd.DataFrame | None, kapasiteler: dict[str, float] | None = None, tz: str = PIYASA_TZ) -> tuple[pd.DataFrame, dict]:
    """SAF. tahminler[santral] = ts index'li p50/p10/p90 (kW). artiklar: kolon=santral, satır=saat (p50−gerçek) ya da None.
    Döner (portföy çerçevesi p50/p10/p90 + santral başına uzlaşık p50, meta).
    Faz 3 tur 2 (T-01 / ZR-11, AT-15): P50 için MinT (≥ 2 santral ve ≥ MIN_GUN gerçek ORTAK GÜN artık) — bu yalnız «P50 tutarlılığı»dır (G·S = I ile
    toplam Σ santral P50 olarak kalır); P10/P90 artık `portfoy_belirsizlik.saatlik_bant` ile santraller arası büzülmüş korelasyonla kurulur
    (bağımsız sınır ≤ bant ≤ naif toplam, ρ ≥ 0 iken); ρ için yeterli gün yoksa ρ = 1 (naif) ve `bant_durumu = yetersiz_veri`."""
    adlar = list(tahminler)
    if not adlar:
        raise ValueError("santral yok")
    idx = None
    for df in tahminler.values():
        idx = df.index if idx is None else idx.intersection(df.index)
    if idx is None or len(idx) == 0:
        raise ValueError("ortak saat yok")
    S, dugumler = hp.toplama_matrisi({"portfoy": adlar}, adlar)
    out = pd.DataFrame(index=idx)
    meta = {"santral": len(adlar), "yontem": "bottom-up", "n_saat": int(len(idx)), "artik_eksik": []}
    if artiklar is not None:
        # v2.477 — artık tablosunda sütunu olmayan santral (SCADA'sı eski/yok) NaN sütun olur; MinT'in W kovaryansı tüm
        # santrallerin ORTAK artığını ister (hp.mint dropna), ortak satır kalmayınca eşik tutmaz → dürüstçe bottom-up.
        meta["artik_eksik"] = [a for a in adlar if a not in artiklar.columns or artiklar[a].notna().sum() == 0]
        artiklar = artiklar.reindex(columns=adlar)
    ortak = artiklar.dropna() if artiklar is not None else pd.DataFrame()
    if len(ortak):
        oi = pd.DatetimeIndex(ortak.index); oi = oi.tz_localize("UTC") if oi.tz is None else oi
        ortak_gun = int(pd.Series(oi.tz_convert(tz).date).nunique())
    else:
        ortak_gun = 0
    meta["artik_gun"] = ortak_gun
    yeterli = artiklar is not None and len(adlar) >= 2 and ortak_gun >= MIN_GUN   # «14 gün» gerçekten gün (satır değil)
    for kol in ("p50", "p10", "p90"):
        taban = pd.DataFrame({a: tahminler[a][kol].reindex(idx).astype(float) for a in adlar})
        top = taban.sum(axis=1)
        if yeterli and kol == "p50":
            Y = pd.concat([top.rename("portfoy"), taban], axis=1)[dugumler]
            E = pd.concat([artiklar[adlar].sum(axis=1).rename("portfoy"), artiklar[adlar]], axis=1)[dugumler]
            uz = hp.mint(Y, S, dugumler, E, yontem="shrink").clip(lower=0.0)
            meta["yontem"] = "MinT (büzülmüş kovaryans)"; meta["tutarli"] = hp.tutarlilik_kontrol(uz, S, dugumler)
            out["p50"] = uz["portfoy"]
            for a in adlar:
                out[f"{a}__p50"] = uz[a]
        else:
            out[kol] = top
            if kol == "p50":
                for a in adlar:
                    out[f"{a}__p50"] = taban[a]
    # bağımlılıklı bant (T-01): santral yarı genişlikleri × ρ; naif ve bağımsız sınırlar yanında
    h = pb.hizala({a: tahminler[a].reindex(idx) for a in adlar})
    ko = pb.korelasyon(artiklar.reindex(columns=adlar) if artiklar is not None else None, tz=tz)
    kaps = {a: float((kapasiteler or {}).get(a) or 0.0) for a in adlar}
    if not any(kaps.values()):
        kaps = {a: float(np.nanmax(tahminler[a]["p90"].values)) if len(tahminler[a]) else 0.0 for a in adlar}   # kapasite verilmedi: kırpma üst sınırı P90 tepesi
    bant = pb.saatlik_bant(h, ko["rho"], kaps).reindex(idx)
    out["p10_naif"] = out["p10"]; out["p90_naif"] = out["p90"]
    out["p10"] = bant["p10"].fillna(out["p10_naif"]); out["p90"] = bant["p90"].fillna(out["p90_naif"])
    out["p10_bagimsiz"] = bant["p10_bagimsiz"]; out["p90_bagimsiz"] = bant["p90_bagimsiz"]
    out["p10"] = np.minimum(out["p10"], out["p50"]); out["p90"] = np.maximum(out["p90"], out["p50"])
    meta["bant"] = "santral yarı genişlikleri × büzülmüş korelasyon (naif kantil toplamı değil)"
    meta["bant_durumu"] = ko["durum"]; meta["rho_n_gun"] = ko["n_gun"]
    meta["p50_notu"] = ("P50 tutarlılığı: santral P50'leri geçmiş hata ilişkileriyle birlikte düzeltildi, toplam korunur" if meta["yontem"].startswith("MinT")
                        else "P50 = Σ santral P50 (birlikte düzeltme yok)")
    return out, meta


def portfoy_tahmini(tenant_id, gun: int = 7) -> dict:
    from sqlalchemy import text
    from pvquant.db import tenant_baglami
    from pvquant.services import forecast_service
    with tenant_baglami(tenant_id) as s:
        santraller = [dict(r._mapping) for r in s.execute(text("SELECT id, name, tz, capacity_kwp FROM plants WHERE NOT archived ORDER BY name"))]
        art = pd.read_sql(text(
            "SELECT p.name, f.ts_utc, f.p50_kw - s.power_kw AS artik FROM forecast_values f JOIN forecast_runs r ON r.id=f.run_id "
            f"JOIN scada_hourly s ON s.plant_id=f.plant_id AND s.ts_utc=f.ts_utc AND {_ks.sql_kosulu('uzlastirma', 's')} JOIN plants p ON p.id=f.plant_id "
            "WHERE f.ts_utc >= now() - interval '60 days' AND f.ts_utc - r.run_at BETWEEN INTERVAL '0 hour' AND INTERVAL '24 hour' "
            f"AND {_yayin_sql('r')} "
            "AND s.power_kw > 0.02 * p.capacity_kwp"), s.connection(), parse_dates=["ts_utc"])
    tahminler = {}; santral_eksik: list[str] = []   # 03.11: koşusu olmayan santral tabloda YOK — özet kartı «—» der, tablo adını söyler
    for p in santraller:
        df = forecast_service.son_kosu(tenant_id, str(p["id"]))
        if df is None or df.empty:
            santral_eksik.append(p["name"]); continue
        d = pd.DataFrame({"p50": df["p50_kw"], "p10": df["p10_kw"], "p90": df["p90_kw"]})
        d.index = pd.DatetimeIndex(d.index); d.index = d.index.tz_localize("UTC") if d.index.tz is None else d.index
        tahminler[p["name"]] = d
    if not tahminler:
        return {"durum": "kosu_yok", "santral": len(santraller)}
    artiklar = art.pivot_table(index="ts_utc", columns="name", values="artik") if not art.empty else None
    uz, meta = uzlastir_df(tahminler, artiklar, {p["name"]: float(p["capacity_kwp"] or 0.0) for p in santraller}, santraller[0].get("tz") or PIYASA_TZ)
    tz = santraller[0].get("tz") or PIYASA_TZ
    yerel = uz.index.tz_convert(tz)
    g = uz.groupby(yerel.date).agg({"p50": "sum", "p10": "sum", "p90": "sum"}) / 1000.0
    say = uz.groupby(yerel.date).size()
    gunler = [{"gun": d.isoformat(), "p50_mwh": round(float(r["p50"]), 1), "p10_mwh": round(float(r["p10"]), 1), "p90_mwh": round(float(r["p90"]), 1),
               "saat": int(say[d])} for d, r in g.iterrows() if say[d] >= 20][:gun]
    santral_gunluk = {a: round(float(uz[f"{a}__p50"].groupby(yerel.date).sum().iloc[0]) / 1000.0, 1) for a in tahminler if f"{a}__p50" in uz}
    return {"durum": "ok", **meta, "kapasite_kwp": float(sum(p["capacity_kwp"] for p in santraller)), "gunler": gunler,
            "santral_bugun_mwh": santral_gunluk, "artik_gun": int(art["ts_utc"].dt.date.nunique()) if not art.empty else 0,
            "santral_eksik": santral_eksik,
            "bant_notu": ("Tahmin aralığı santraller arası bağımlılıkla kuruldu; santral aralıklarının toplamı değildir." if meta.get("bant_durumu") == "yeterli"
                          else "Santraller arası bağımlılık için yeterli ortak geçmiş yok; aralık ihtiyatlı (tam bağımlı) varsayımla verildi."),
            "not": ("Tek santral: portföy toplamı santral tahminine eşittir." if len(tahminler) == 1 else   # 15.11: müşteri yüzeyinde yöntem adı yok (MinT/bottom-up); «uzlaştırma» EPİAŞ terimiyle karışmasın
                    ("Santral P50 tahminleri geçmiş hata ilişkilerine göre toplamla tutarlı hale getirildi (P50 tutarlılığı); aralık ayrı, bağımlılıkla kuruldu." if meta["yontem"].startswith("MinT") else
                     (f"Hata geçmişi olmayan santral: {', '.join(meta['artik_eksik'])} (geçerli SCADA ölçümü yok); "
                      f"birlikte düzeltme bütün santrallerin ortak hata geçmişini ister — toplam, santral tahminlerinin toplamıdır." if meta.get("artik_eksik") else
                      f"Birlikte düzeltme için en az 2 santral ve {MIN_GUN} gün ortak hata geçmişi gerekir — şimdilik santral tahminlerinin toplamı.")))}
