"""v2.263 — Dalga 5.15: portföy görünümü — kiracının tüm santralleri tek tabloda.

Satır başına: kurulu güç, son ölçüm, 30 günlük WMAPE (0–24 s), bugün/yarın beklenen (forecast_daily P50),
açık alarm (son 7 gün, okunmamış), son koşu. Toplamlar: kapasite, beklenen toplamı (bir santral eksikse
toplam da eksik — sessiz eksik toplam yok; pvquant.ext.platform.portfoy kuralı), kapasite-ağırlıklı WMAPE,
açık alarm toplamı. Hiyerarşik uzlaştırma (MinT) ileride; bu dalga yalnız toplama ve görüntüleme.
29.10.2026 (05 §3, 08 #10): «program durumu» — yarının KGÜP kaynağı var mı (15:30 kesimi öncesi koşu), bildirim penceresi,
yalnız KGÜP yükümlü segmentte; program yükümlülüğü olmayan santrale zorunlu operasyon gibi sunulmaz (segment yoksa «segment seçilmedi»).
"""
from __future__ import annotations

from pvquant.zaman import PIYASA_TZ

from datetime import date, timedelta

import numpy as np
import pandas as pd

from pvquant.ext.platform import portfoy as pf
from pvquant.services import durum_sozlugu as _ds  # YH-013: santral sınıfı işareti tek sözlükten
from pvquant.services import gun_kapsami as _gk  # Paket 7: yerel gün kapsamı tek yardımcıdan
from pvquant.services import kalite_sozlugu as _ks  # v2.598 (F4-C): flag süzgeci tek sözlükten
from pvquant.services.karne_kurali import (
    yayin_kosu_sql as _yayin_sql,  # v2.597 (F4-B): yayımlanmış koşu süzgeci
)


def _kapsam_alani(gun: dict | None) -> dict | None:
    """gunluk_toplamlar satırı → {kapsam, gecerli_gunduz_saat, beklenen_gunduz_saat}; gün yazılmadıysa None."""
    if not gun:
        return None
    return {"kapsam": gun.get("kapsam"), "gecerli_gunduz_saat": gun.get("gecerli_gunduz_saat"), "beklenen_gunduz_saat": gun.get("beklenen_gunduz_saat")}


def _toplam(v: list) -> float | None:
    """Bir santral bile None ise toplam None (eksik sessizce sıfır sayılmaz)."""
    if not v or any(x is None for x in v):
        return None
    return float(sum(v))


def gunluk_toplamlar(df: pd.DataFrame, tz: str, min_saat: int = 20, lat=None, lon=None, aralik: bool = False, tavan_kw: float | None = None) -> dict[str, dict]:
    """Saatlik koşu çerçevesi → yerel gün toplamları {gun: {p50_kwh, p10_kwh, p90_kwh, saat, kapsam, kismi, gecerli_gunduz_saat, beklenen_gunduz_saat}}.
    P10/P90 ancak günün var olan tüm saatleri doluysa (tire ilkesinin toplam hâli).

    Paket 7 (T-10): hangi günün yazılacağına satır sayısı tek başına karar vermez; ortak kapsam yardımcısı (`gun_kapsami`) verir.
    Eskiden 20–23 saatlik gün, eksik saat öğlen olsa bile olağan gün gibi yazılıyor (tek ipucu `saat`), yalnız gece saatleri
    eksik gün (<20 satır) ise düşüyordu. Yeni kural:
      - gündüz kapsaması TAM gün her zaman yazılır (eksik yalnız geceyse gün tamdır);
      - gündüzü KISMİ gün ancak eski taban (`min_saat`, değeri değişmedi) sağlanıyorsa yazılır ve `kismi: true` ile işaretlenir;
      - gündüz verisi OLMAYAN gün yazılmaz (gece satırlarının 0'ı toplam sayılmaz).
    Koordinat verilmezse gündüz belirlenemez; günün bütün takvim saatleri beklenir (eksik saati olan gün kısmi işaretlenir).

    YH-006 (27.12.2026): `p10_kwh` / `p90_kwh` saatlik kantillerin TOPLAMIDIR, günlük aralık değildir; geriye dönük uyumluluk için aynen kalır.
    `aralik=True` ise yazılan her güne `aralik_p10_kwh` / `aralik_p90_kwh` (günlük olası aralık; Tahminler ve Yarının riski ile AYNI işlev:
    `gunluk_aralik.gunluk_olasi_araliklar`, `tavan_kw` = kurulu güç) eklenir; aralık hesaplanamayan günde ikisi de None.
    Varsayılan çağrıda (dış bildirim, portföy özeti) bu iki alan YOKTUR: o sözleşmeler değişmez."""
    if df is None or df.empty:
        return {}
    ix = pd.DatetimeIndex(df.index)
    if ix.tz is None:
        ix = ix.tz_localize("UTC")
    yerel = ix.tz_convert(tz)
    kap = _gk.gun_kapsami(df, tz, lat, lon)
    out: dict[str, dict] = {}
    for gun, g in df.groupby(yerel.date):
        k = kap.get(gun)
        if k is None or k.kapsam == _gk.VERI_YOK:
            continue
        if not k.tam and len(g) < min_saat:
            continue
        r = {"p50_kwh": round(float(g["p50_kw"].sum()), 1), "saat": int(len(g)), "kapsam": k.kapsam, "kismi": not k.tam,
             "gecerli_gunduz_saat": k.gecerli_gunduz_saat, "beklenen_gunduz_saat": k.beklenen_gunduz_saat}
        for q in ("p10", "p90"):
            col = g[f"{q}_kw"] if f"{q}_kw" in g else None
            r[f"{q}_kwh"] = round(float(col.sum()), 1) if col is not None and col.notna().all() else None
        out[gun.isoformat()] = r
    if aralik and out:
        from pvquant.services import gunluk_aralik as _ga
        ar = {g.isoformat(): a for g, a in _ga.gunluk_olasi_araliklar(df, tz, tavan_kw).items()}
        for g, r in out.items():
            a = ar.get(g)
            r["aralik_p10_kwh"] = a["p10_kwh"] if a else None; r["aralik_p90_kwh"] = a["p90_kwh"] if a else None
    return out


def _son_kosu_gunleri(s, plant_id: str, tz: str, lat=None, lon=None) -> dict[str, dict]:
    from sqlalchemy import text
    run = s.execute(text(
        "SELECT id FROM forecast_runs WHERE plant_id=:p AND EXISTS (SELECT 1 FROM forecast_values v WHERE v.run_id=forecast_runs.id) "
        f"AND {_yayin_sql('forecast_runs')} ORDER BY run_at DESC LIMIT 1"), {"p": plant_id}).first()
    if not run:
        return {}
    df = pd.read_sql(text("SELECT ts_utc, p50_kw, p10_kw, p90_kw FROM forecast_values WHERE run_id=:r ORDER BY ts_utc"),
                     s.connection(), params={"r": run.id}, index_col="ts_utc", parse_dates=["ts_utc"])
    return gunluk_toplamlar(df, tz, lat=lat, lon=lon)


def _program_durumu(tenant_id, p: dict, yarin: date, bildirim=None) -> dict:
    """Yarının programı: segment KGÜP yükümlü mü, kaynak koşu var mı (kgup_service kesim kuralı), teslim penceresi.
    29.10 (v2.503 tamamlayıcı): `bildirim` = müşterinin yarın için panele yüklediği (TPYS'ye bildirdiğini beyan ettiği) KGÜP dosyasının
    kayıt zamanı (kgup_surum.kaynak='musteri') → «bildirildi» rozeti; beyan kaydıdır, TPYS kabulü doğrulanmaz."""
    from pvquant.ext.turkiye import kgup as kg
    from pvquant.services import dengesizlik_service, kgup_service
    seg = dengesizlik_service.segment_bilgisi(p.get("params_json"))
    teslim = kg.teslim_durumu()
    b = {"bildirilen": bildirim is not None, "bildirim_zamani": (bildirim.isoformat() if hasattr(bildirim, "isoformat") else bildirim) if bildirim is not None else None}
    if not seg["segment"]:
        return {"yukumlu": None, "hazir": None, "run_at": None, "teslim": teslim, "not": "segment seçilmedi", **b}
    if not seg["kgup_yukumlu"]:
        return {"yukumlu": False, "hazir": None, "run_at": None, "teslim": teslim, "not": f"program yükümlülüğü yok ({seg['dengesizlik_sahibi']})", **b}
    try:
        _, kosu = kgup_service.kaynak_kosu_df(tenant_id, str(p["id"]), yarin)
    except Exception:   # noqa: BLE001 — portföy özeti düşmez; durum bilinmiyor
        return {"yukumlu": True, "hazir": None, "run_at": None, "teslim": teslim, "not": "kontrol edilemedi", **b}
    return {"yukumlu": True, "hazir": kosu is not None, "run_at": (kosu or {}).get("run_at"), "teslim": teslim,
            "not": None if kosu else "15:30 kesimi öncesinde verilmiş tahmin yok", **b}


def _baglanti(pj) -> dict | None:
    """SAF. params_json.veri_yolu beyanından hedef kaynak ve bağlantı durumu (veri_yolu_service.baglanti_durumu; canlı etkin satırı olmadan).
    Portföy sayfasında toplayıcı/GTŞ birden çok santralın bağlantı durumunu tek bakışta görür; ayrıntı Santralim'de."""
    if not isinstance(pj, dict):
        return None
    vy = pj.get("veri_yolu") if isinstance(pj.get("veri_yolu"), dict) else None
    if not vy or not vy.get("tur"):
        return None
    from pvquant.services import veri_yolu_service as vys
    d = vys.baglanti_durumu(vy, [])
    kisa = vys.VERI_YOLLARI.get(vy["tur"], {}).get("kisa", vy["tur"])
    return {"tur": vy["tur"], "tur_kisa": kisa, "kod": d["kod"], "etiket": d["etiket"], "saglayici": vy.get("saglayici"),
            "cekis_acik": bool(vy.get("ornekleme_acik") or (vy.get("bulut_kimlik") or {}).get("cekis_acik")), "n_cihaz": 1 + len(((vy.get("baglanti") or {}).get("cihazlar")) or [])}


def ozet(tenant_id) -> dict:
    from sqlalchemy import text

    from pvquant.db import tenant_baglami
    with tenant_baglami(tenant_id) as s:
        santraller = [dict(r._mapping) for r in s.execute(text(
            "SELECT id, name, capacity_kwp, tz, lat, lon, params_json FROM plants WHERE NOT archived ORDER BY name"))]
        if not santraller:
            return {"santraller": [], "toplam": None, "gun": date.today().isoformat()}
        ids = [str(p["id"]) for p in santraller]
        _son = list(s.execute(text(   # Paket 6 (F-15): ileri tarihli satır son ölçümü değiştirmez; sayısı ayrıca taşınır
            f"SELECT plant_id, {_ks.son_olcum_sql()} AS son, {_ks.ileri_tarihli_sql()} AS ileri FROM scada_hourly WHERE {_ks.sql_kosulu('tazelik')} GROUP BY plant_id")))
        son_scada = {str(r.plant_id): r.son for r in _son}
        ileri_tarihli = {str(r.plant_id): int(r.ileri or 0) for r in _son}
        wmape = {str(r.plant_id): (float(r.w) if r.w is not None else None) for r in s.execute(text(
            "SELECT plant_id, avg(mape) AS w FROM skill_daily WHERE horizon_bucket='0-24' "
            "AND date >= current_date - 30 GROUP BY plant_id"))}
        # v2.264: bugün/yarın SON KOŞUDAN (forecast_daily yalnız kapanmış günlerin arşividir — canlı kontrolde tire kaldı);
        # 'bugün' santralin yerel günü (İstanbul), sunucunun UTC takvimi değil (v2.262 dersi).
        bugun = pd.Timestamp.now(tz=santraller[0].get("tz") or PIYASA_TZ).date(); yarin = bugun + timedelta(days=1)
        bek = {str(p["id"]): _son_kosu_gunleri(s, str(p["id"]), p.get("tz") or "UTC", p.get("lat"), p.get("lon")) for p in santraller}
        alarm = {str(r.plant_id): int(r.n) for r in s.execute(text(
            "SELECT plant_id, count(*) AS n FROM alerts WHERE created_at >= now() - interval '7 days' AND acked_by IS NULL GROUP BY plant_id"))}
        kosu = {str(r.plant_id): r.son for r in s.execute(text(
            f"SELECT plant_id, max(run_at) AS son FROM forecast_runs r WHERE EXISTS (SELECT 1 FROM forecast_values v WHERE v.run_id=r.id) AND {_yayin_sql('r')} GROUP BY plant_id"))}
        # 29.10: yarın için müşterinin yüklediği (bildirdiğini beyan ettiği) KGÜP dosyası — «bildirildi» rozeti; tek sorgu, santral başına son kayıt
        bildirim = {str(r.plant_id): r.son for r in s.execute(text(
            "SELECT plant_id, max(olusturma) AS son FROM kgup_surum WHERE kaynak='musteri' AND teslim_gunu=:g GROUP BY plant_id"), {"g": yarin})}
    satirlar = []
    for p in santraller:
        pid = str(p["id"]); pj = p.get("params_json") or {}
        satirlar.append({
            "id": pid, "ad": p["name"], "kapasite_kwp": float(p["capacity_kwp"]), "tz": p["tz"],
            "segment": (pj.get("segment") if isinstance(pj, dict) else None),
            "sinif": _ds.sinif_ozeti(pj),   # YH-013: santral sınıfı işareti (tek sözlük); toplamlar ve filtreler değişmez
            "son_olcum": son_scada.get(pid).isoformat() if son_scada.get(pid) else None,
            "kesinti_gun": (int((pd.Timestamp.now(tz="UTC") - pd.Timestamp(son_scada[pid])).days) if son_scada.get(pid) else None),
            "veri_durumu": _ks.tazelik_durumu(son_scada.get(pid), ileri_tarihli=ileri_tarihli.get(pid)),   # v2.598 (F4-C): tazelik rozeti ortak sözlükten {kod, nitelik, etiket, yas_saat}
            "wmape_30g": (round(wmape[pid], 2) if wmape.get(pid) is not None else None),
            "bugun_kwh": (bek.get(pid, {}).get(bugun.isoformat()) or {}).get("p50_kwh"),
            "yarin_kwh": (bek.get(pid, {}).get(yarin.isoformat()) or {}).get("p50_kwh"),
            # Paket 7 (T-10): günün kapsamı (tam | kismi; gün yazılmadıysa None) ve gündüz saati sayımı — kısmi toplam tam gibi okunmasın
            "bugun_kapsam": _kapsam_alani(bek.get(pid, {}).get(bugun.isoformat())),
            "yarin_kapsam": _kapsam_alani(bek.get(pid, {}).get(yarin.isoformat())),
            "acik_alarm": alarm.get(pid, 0),
            "son_kosu": kosu.get(pid).isoformat() if kosu.get(pid) else None,
            "program": _program_durumu(tenant_id, p, yarin, bildirim.get(pid)),   # 29.10
            "baglanti": _baglanti(pj),   # v2.563 (V3-b): toplayıcı portföyünde santral başına hedef bağlantı ve durumu (beyan aynasından, DB'siz)
        })
    P = pf.Portfoy({r["id"]: pf.SantralKaydi(r["id"], r["ad"], r["kapasite_kwp"] / 1000.0, "", r["segment"] or "") for r in satirlar})
    karneler = {r["id"]: {"wmape": r["wmape_30g"]} for r in satirlar if r["wmape_30g"] is not None}
    kpi = pf.agirlikli_kpi(karneler, P, alanlar=("wmape",)) if karneler else None
    toplam = {
        "santral": len(satirlar), "kapasite_kwp": float(sum(r["kapasite_kwp"] for r in satirlar)),
        "bugun_kwh": _toplam([r["bugun_kwh"] for r in satirlar]), "yarin_kwh": _toplam([r["yarin_kwh"] for r in satirlar]),
        # Paket 7: toplamın kapsamı — bir santral bile kısmi ise «kismi» (toplam tam gösterilmez), biri yoksa None (toplam da None)
        "bugun_kapsam": _gk.birlesik_kapsam((r["bugun_kapsam"] or {}).get("kapsam") for r in satirlar),
        "yarin_kapsam": _gk.birlesik_kapsam((r["yarin_kapsam"] or {}).get("kapsam") for r in satirlar),
        "bugun_kismi_santral": int(sum(1 for r in satirlar if (r["bugun_kapsam"] or {}).get("kapsam") == _gk.KISMI)),
        "yarin_kismi_santral": int(sum(1 for r in satirlar if (r["yarin_kapsam"] or {}).get("kapsam") == _gk.KISMI)),
        "wmape_agirlikli": (round(float(kpi["wmape"]), 2) if kpi is not None and not np.isnan(kpi["wmape"]) else None),
        "wmape_kapsanan_kwp": (float(kpi["kapsanan_kapasite_mw"]) * 1000.0 if kpi is not None else 0.0),
        "acik_alarm": int(sum(r["acik_alarm"] for r in satirlar)),
        "veri_gecikmis": int(sum(1 for r in satirlar if r["kesinti_gun"] is None or r["kesinti_gun"] > 2)),
        # 29.10: program durumu özeti — yalnız yükümlü santraller sayılır
        "program_yukumlu": int(sum(1 for r in satirlar if r["program"]["yukumlu"])),
        "program_hazir": int(sum(1 for r in satirlar if r["program"]["hazir"])),
        "program_segment_yok": int(sum(1 for r in satirlar if r["program"]["yukumlu"] is None)),
        "program_bildirilen": int(sum(1 for r in satirlar if r["program"].get("bildirilen"))),   # 29.10: müşteri dosyası yüklenmiş santral
    }
    return {"santraller": satirlar, "toplam": toplam, "gun": bugun.isoformat()}
