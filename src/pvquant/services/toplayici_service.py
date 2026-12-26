"""v2.275 — Dalga 4 tamamlayıcısı: toplayıcı / DSG çıktı biçimi (smartPulse, Volue vb.) ve 15 dakikalık hazırlık.

Toplayıcılar üye santralden saatlik MW program ve bant ister (15 dk DGP uzlaştırması en erken 1.1.2028, DUY Geçici 40; fiilî tarih duyuruya bağlı). Resmî smartPulse/Volue şablonları
kamuya açık değil (teyit edilemedi); bu çıktı genel bir şablondur: Tarih;Saat;[Ceyrek];UEVCB;P10_MW;P50_MW;P90_MW;EAK_MW.
Kolon adları params_json.toplayici_sablon ile eşlenebilir (ör. {"P50_MW": "Forecast"}). 15 dk: saatlik seri açık gök
profiliyle enerji korunarak bölünür (pvquant.ext.tahmin.alt_saatlik) — 15 dk veri hazırlığı (uzlaştırma kavramı: alt_saatlik docstring).
"""
from __future__ import annotations

import io
from datetime import date

import numpy as np
import pandas as pd

from pvquant.zaman import PIYASA_TZ

IST = PIYASA_TZ   # v2.599
KOLONLAR = ["Tarih", "Saat", "Ceyrek", "UEVCB", "P10_MW", "P50_MW", "P90_MW", "EAK_MW"]


def tablo_uret(df: pd.DataFrame, gun: date, uevcb: str, eak_mw: float, lat: float, lon: float, adim: int = 60) -> pd.DataFrame:
    """SAF. df: ts_utc index (UTC), p50_kw/p10_kw/p90_kw. Piyasa günü İstanbul 00–24; adim 60 → 24 satır, 15 → 96 satır."""
    from pvquant.ext.tahmin.alt_saatlik import saatlikten_15dk
    idx = pd.DatetimeIndex(df.index)
    idx = idx.tz_localize("UTC") if idx.tz is None else idx
    d0 = pd.Timestamp(gun).tz_localize(IST); d1 = d0 + pd.Timedelta(days=1)
    x = df.copy(); x.index = idx
    x = x[(x.index >= d0) & (x.index < d1)]
    if len(x) < 20:
        raise ValueError("bu gün için saatlik seri eksik")
    def mw(kol):
        s = x[kol].astype(float) / 1000.0 if kol in x and x[kol].notna().any() else None
        return s
    p50, p10, p90 = mw("p50_kw"), mw("p10_kw"), mw("p90_kw")
    if adim == 15:
        def bol(s):
            """Açık gök profiliyle böl; açık gökün ~0 olduğu ama tahminin >0 olduğu saatlerde (gün doğumu kenarı) düz böl — enerji kaybolmasın."""
            q = saatlikten_15dk(s, lat, lon)
            saat_ort = q.resample("h").mean().reindex(s.index).fillna(0.0)
            eksik = s.index[(s > 0) & (saat_ort <= 0)]
            for t in eksik:
                q.loc[(q.index >= t) & (q.index < t + pd.Timedelta(hours=1))] = float(s[t])
            return q
        p50 = bol(p50)
        p10 = bol(p10) if p10 is not None else None
        p90 = bol(p90) if p90 is not None else None
        p50 = p50[(p50.index >= d0) & (p50.index < d1)]
    dagitim_yontemi = getattr(p50, "attrs", {}).get("yontem") if adim == 15 else None   # v2.599: 15 dk satırlar dağıtımdır, çıktı künyesine yazılır
    yerel = p50.index.tz_convert(IST)
    kirpmalar = _kirpma_izi({"P10": p10.reindex(p50.index) if p10 is not None else None, "P50": p50,
                             "P90": p90.reindex(p50.index) if p90 is not None else None}, yerel, eak_mw, adim)   # P6 V2 T1: değerleri değiştirmez
    out = pd.DataFrame({"Tarih": yerel.strftime("%d.%m.%Y"), "Saat": yerel.hour, "Ceyrek": yerel.minute, "UEVCB": uevcb,
                        "P10_MW": (p10.reindex(p50.index).clip(upper=eak_mw).round(3).values if p10 is not None else None),
                        "P50_MW": p50.clip(upper=eak_mw).round(3).values,
                        "P90_MW": (p90.reindex(p50.index).clip(upper=eak_mw).round(3).values if p90 is not None else None),
                        "EAK_MW": round(float(eak_mw), 3)})
    if adim == 60:
        out = out.drop(columns=["Ceyrek"])
    if dagitim_yontemi:
        out.attrs["dagitim_yontemi"] = dagitim_yontemi
    out = out.reset_index(drop=True)
    out.attrs["kirpmalar"] = kirpmalar   # P6 V2 T1: kolonlar ve değerler aynı; iz yalnız attrs içinde (dosyaya yazılmaz)
    return out


def _kirpma_izi(seriler: dict, yerel: pd.DatetimeIndex, eak_mw: float, adim: int) -> list[dict]:
    """P6 V2 T1 — SAF. P10/P50/P90'ın EAK'ye kırpıldığı satırlar: {saat, [ceyrek], kantil, ham_mw, sinir_mw, neden}. Tablo değerlerine dokunmaz."""
    out: list[dict] = []
    for i in range(len(yerel)):
        for kantil, s in seriler.items():
            if s is None:
                continue
            v = s.iloc[i]
            if pd.notna(v) and float(v) > float(eak_mw) + 1e-9:
                k = {"saat": int(yerel[i].hour), "kantil": kantil, "ham_mw": round(float(v), 6), "sinir_mw": round(float(eak_mw), 6), "neden": "eak"}
                if adim == 15:
                    k["ceyrek"] = int(yerel[i].minute)
                out.append(k)
    return out


def eslesme_uygula(tablo: pd.DataFrame, sablon: dict | None) -> pd.DataFrame:
    if not sablon:
        return tablo
    return tablo.rename(columns={k: str(v) for k, v in sablon.items() if k in tablo.columns and v})


def dosya(tablo: pd.DataFrame, fmt: str) -> tuple[bytes, str, str]:
    """(içerik, MIME, uzantı). csv: ';' ayraç ve ',' ondalık (TR); xlsx: openpyxl; json: kayıt listesi."""
    if fmt == "xlsx":
        b = io.BytesIO()
        with pd.ExcelWriter(b, engine="openpyxl") as w:
            tablo.to_excel(w, index=False, sheet_name="Program")
        return b.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "xlsx"
    if fmt == "json":
        return tablo.to_json(orient="records", force_ascii=False).encode("utf-8"), "application/json", "json"
    buf = io.StringIO(); tablo.to_csv(buf, sep=";", decimal=",", index=False)
    return buf.getvalue().encode("utf-8-sig"), "text/csv; charset=utf-8", "csv"


def uret(tenant_id, plant: dict, gun: date, fmt: str = "csv", adim: int = 60, senaryo: pd.Series | None = None) -> dict:
    """Teslim kesimi öncesi koşu (KGÜP kuralıyla aynı kaynak); yoksa {'hata':…}.
    Faz 3 tur 2 P5 (FD-15): `senaryo` (saatlik MWh, UTC index) verilirse dosyanın programı o seçeneğin santral programıdır — yalnız dosya üretir, hiçbir yere YAZMAZ/bildirmez."""
    from pvquant.services import kgup_service
    from pvquant.services.kgup_service import eak_etkin
    df, kosu = kgup_service.kaynak_kosu_df(tenant_id, plant["id"], gun, "p50", tum_kantiller=True)
    if kosu is None:
        return {"hata": "bu gün için teslim penceresi öncesinde verilmiş koşu yok", "gun": gun.isoformat()}
    senaryo_notu = None
    if senaryo is not None and len(senaryo):
        sk = pd.to_numeric(senaryo, errors="coerce"); sk.index = pd.DatetimeIndex(sk.index)
        sk.index = sk.index.tz_localize("UTC") if sk.index.tz is None else sk.index.tz_convert("UTC")
        ts = pd.to_datetime(df["ts_utc"], utc=True)
        yeni = sk.reindex(ts).to_numpy(dtype=float) * 1000.0
        var = np.isfinite(yeni)
        df = df.copy(); df.loc[var, "p50_kw"] = yeni[var]
        for k in ("p10_kw", "p90_kw"):
            if k in df.columns:
                df.loc[var, k] = np.minimum(df.loc[var, k], df.loc[var, "p50_kw"]) if k == "p10_kw" else np.maximum(df.loc[var, k], df.loc[var, "p50_kw"])
        senaryo_notu = f"program senaryo seçeneğinden ({int(var.sum())} saat); koşu kantilleri yalnız bant"
    pj = plant.get("params_json") or {}
    eak = eak_etkin(plant, gun)
    engel = kgup_service.eak_kaynak_engeli(eak, gun)   # P6 V2 T2: ayar kapalıyken (varsayılan) None; açıkken EAK kaynağı eksikse dosya yok
    if engel:
        return {**engel, "kosu": kosu}
    tablo = tablo_uret(df.set_index("ts_utc"), gun, pj.get("uevcb") or str(plant["id"])[:8].upper(), eak["eak_mw"], float(plant["lat"]), float(plant["lon"]), adim)
    kirpmalar = list(tablo.attrs.get("kirpmalar") or [])   # P6 V2 T1: eşleme yeniden adlandırmasından önce alınır
    tablo = eslesme_uygula(tablo, pj.get("toplayici_sablon"))
    icerik, mime, uz = dosya(tablo, fmt)
    return {"gun": gun.isoformat(), "adim": adim, "satir": int(len(tablo)), "kosu": kosu, "eak": eak, "icerik": icerik, "mime": mime, "senaryo": senaryo_notu,
            "kirpmalar": kirpmalar,   # P6 V2 T1: dosya içeriği aynı; iz yanıt alanında ve X-PVQ-Kirpma başlığında
            "eak_kaynak_uyarisi": kgup_service.eak_kaynak_uyarisi(eak),   # P6 V2 T2: dosya aynı; uyarı yanıt alanında ve X-PVQ-EAK-Uyari başlığında
            "dosya_adi": f"TOPLAYICI_{pj.get('uevcb') or 'UEVCB'}_{gun.isoformat()}_{adim}dk.{uz}",
            "not": "smartPulse/Volue resmî şablonu teyit edilemedi; kolon adları params_json.toplayici_sablon ile eşlenir"}
