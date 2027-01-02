"""T5-A — Mod A / B / C karşılaştırma altyapısı (SAF çekirdek + salt okunur DB yükleyici).

Girdi: `secim.kosu_sec` çıktısı (saat × kova × mod başına tek, belirleyici satır). Ana kıyas A∩B∩C kesişiminde, ikili kıyaslar her
çiftin KENDİ kesişiminde ayrı ayrı hesaplanır; C eksikse A/B tanısı kaybolmaz ve A/B sonucu «üçlü» diye sunulmaz. Metrikler ortak
GÜNDÜZ saatlerinde (gerçekleşen > GUNDUZ_ORAN × kurulu güç, kesin büyük; karne_kurali ile tek sabit): WMAPE, MAE, RMSE, nMAE (% kWp),
işaretli sapma (tahmin − gerçekleşen), referans moda göre beceri. Bant kıyası, her modelin geçerli alt VE üst ucu olan AYRI ortak
kümede yapılır. Payda sıfırsa oran boş; eksik ölçüm/tahminden sıfır, başarı ya da kazanan üretilmez. Yuvarlama yalnız sunumda."""
from __future__ import annotations

import csv
import io
from itertools import combinations

import pandas as pd

from pvquant.services.degerlendirme import secim as sc
from pvquant.services.degerlendirme.ortak import bant_metrikleri, nokta_metrikleri, yuvarla
from pvquant.services.karne_kurali import GUNDUZ_ORAN
from pvquant.zaman import PIYASA_TZ

ASGARI_KARAR_GUN = 30   # gölge protokolünün mevcut asgari gözlem süresi (golge_meta_service.GOLGE_META_PENCERE_GUN ile aynı; yeni eşik değil)
CSV_KOLONLARI = ["kural", "kova", "kume", "mod", "n", "gun", "gercek_kwh", "wmape_pct", "mae_kw", "rmse_kw", "nmae_pct", "sapma_pct",
                 "beceri_pct", "n_bant", "picp80_pct", "genislik_kw"]


def _pivot(k: pd.DataFrame, modlar) -> dict:
    gecerli = k[~k["celiskili"]]
    tablo = {ad: gecerli.pivot(index="ts_utc", columns="mode", values=ad).reindex(columns=list(modlar)) for ad in ("p50_kw", "p10_kw", "p90_kw")}
    saatler = pd.DatetimeIndex(sorted(k["ts_utc"].unique()))
    for ad in tablo:
        tablo[ad] = tablo[ad].reindex(saatler)
    g = k.groupby("ts_utc")["gercek_kw"].first().reindex(saatler)
    g_cel = k.groupby("ts_utc")["gercek_celiskili"].any().reindex(saatler).fillna(False).astype(bool)
    return {"saatler": saatler, "gercek": g.where(~g_cel), "gercek_celiskili": g_cel, **tablo}


def _donemler(idx: pd.DatetimeIndex, tz: str) -> dict:
    """Ortak saatleri bölünmüş dönemlere ayırır: kronolojik iki yarı + yerel takvim ayı (örneklem tek dönemden gelmesin diye gösterilir)."""
    if len(idx) == 0:
        return {}
    orta = len(idx) // 2
    out = {"ilk_yari": idx[:orta], "son_yari": idx[orta:]}
    ay = idx.tz_convert(tz).strftime("%Y-%m")
    for a in sorted(set(ay)):
        out[f"ay_{a}"] = idx[ay == a]
    return out


def _kume(p: dict, kume: tuple, kapasite: float, referans_mod: str, tz: str, aralik_dk: int) -> dict:
    g = p["gercek"]
    olcum_var = g.notna()
    gunduz = olcum_var & (g > GUNDUZ_ORAN * float(kapasite))
    tahmin_var = p["p50_kw"][list(kume)].notna()
    ortak = gunduz & tahmin_var.all(axis=1)
    idx = p["saatler"][ortak.values]
    gun = int(pd.Index(idx.tz_convert(tz).date).nunique()) if len(idx) else 0
    out = {"modlar": list(kume), "n": len(idx), "gun": gun, "gunduz_saat": int(gunduz.sum()),
           "kapsam_pct": (None if not int(gunduz.sum()) else len(idx) / float(gunduz.sum()) * 100.0),
           "bas": idx.min().isoformat() if len(idx) else None, "bit": idx.max().isoformat() if len(idx) else None,
           "dislanan": {"olcum_eksik": int((~olcum_var & ~p["gercek_celiskili"]).sum()), "olcum_celiskili": int(p["gercek_celiskili"].sum()),
                        "gunduz_disi": int((olcum_var & ~gunduz).sum()),
                        "tahmin_eksik": {m: int((gunduz & ~tahmin_var[m]).sum()) for m in kume}},
           "mod": {}, "bant": {"n_bant": 0, "mod": {}}, "donemler": {}, "en_dusuk_wmape": None}
    gi = g[ortak.values]
    for m in kume:
        out["mod"][m] = nokta_metrikleri(gi, p["p50_kw"][m][ortak.values], kapasite, aralik_dk)
    ref = (out["mod"].get(referans_mod) or {}).get("wmape_pct")
    for m in kume:
        w = out["mod"][m]["wmape_pct"]
        out["mod"][m]["beceri_pct"] = None if (m == referans_mod or w is None or not ref) else (1.0 - w / ref) * 100.0
        out["mod"][m]["fark_pt"] = None if (m == referans_mod or w is None or ref is None) else w - ref
    out["referans_mod"] = referans_mod if referans_mod in kume else None
    # bant: her modelin alt VE üst ucu dolu olan AYRI ortak küme
    bant_var = (p["p10_kw"][list(kume)].notna() & p["p90_kw"][list(kume)].notna()).all(axis=1)
    b_ortak = ortak & bant_var
    out["bant"]["n_bant"] = int(b_ortak.sum())
    out["bant"]["dislanan_bant_eksik"] = int((ortak & ~bant_var).sum())
    if b_ortak.any():
        gb = g[b_ortak.values]
        for m in kume:
            out["bant"]["mod"][m] = bant_metrikleri(gb, p["p10_kw"][m][b_ortak.values], p["p90_kw"][m][b_ortak.values], p["p50_kw"][m][b_ortak.values])
    for ad, di in _donemler(idx, tz).items():
        if len(di) == 0:
            continue
        out["donemler"][ad] = {"n": len(di), "mod": {m: {a: nokta_metrikleri(g.loc[di], p["p50_kw"][m].loc[di], kapasite, aralik_dk)[a]
                                                           for a in ("wmape_pct", "sapma_pct", "mae_kw")} for m in kume}}
    w = {m: out["mod"][m]["wmape_pct"] for m in kume}
    if len(kume) >= 2 and len(idx) > 0 and all(v is not None for v in w.values()):
        en = min(w.values())
        out["en_dusuk_wmape"] = sorted(m for m, v in w.items() if abs(v - en) <= 1e-12)
    return out


def eslesmis_gunler(secim: pd.DataFrame, kapasite_kwp: float, kova: str, *, modlar: tuple = sc.MODLAR, tz: str = PIYASA_TZ) -> list[str]:
    """T5-I: bir kovada TÜM modların tahmini ve gündüz ölçümü bulunan saatlerin yerel GÜNLERİ (YYYY-AA-GG, tekil, sıralı). `_kume` ile
    AYNI maske (gündüz eşiği, çelişkili ölçüm dışı); yinelenen satır günü ikinci kez saymaz."""
    if secim is None or len(secim) == 0:
        return []
    k = secim[secim["kova"] == kova]
    if k.empty:
        return []
    p = _pivot(k, modlar)
    g = p["gercek"]
    ortak = g.notna() & (g > GUNDUZ_ORAN * float(kapasite_kwp)) & p["p50_kw"][list(modlar)].notna().all(axis=1)
    idx = p["saatler"][ortak.values]
    return sorted({d.isoformat() for d in idx.tz_convert(tz).date}) if len(idx) else []


def kiyasla(secim: pd.DataFrame, kapasite_kwp: float, *, modlar: tuple = sc.MODLAR, referans_mod: str = "B", tz: str = PIYASA_TZ,
            aralik_dk: int = 60, secim_raporu: dict | None = None, kunye: dict | None = None) -> dict:
    """SAF. Seçilmiş satırlardan kova başına: üçlü (tüm modlar) kesişim, her çiftin kendi kesişimi ve mod başına tekil küme.
    Bir mod kovada tümüyle yoksa üçlü küme «yok» döner (sebebiyle) ve hiçbir «en düşük» alanı üretilmez; ikili kümeler ayrı kalır."""
    if secim is None:
        secim = pd.DataFrame(columns=sc.SECIM_KOLONLARI)
    out = {"kunye": kunye, "secim": secim_raporu, "kural": (secim_raporu or {}).get("kural"),
           "esik": {"gunduz_kw": GUNDUZ_ORAN * float(kapasite_kwp), "gunduz_kurali": f"gerçekleşen > %{GUNDUZ_ORAN * 100:g} kurulu güç (kesin büyük)"},
           "kapasite_kwp": float(kapasite_kwp), "referans_mod": referans_mod, "kovalar": {},
           "uyari": "Ölçümdür; üstünlük, kabul ya da aktivasyon kararı değildir. Eksik veri sıfır/başarı sayılmaz."}
    for kova in sorted(secim["kova"].unique().tolist()) if len(secim) else []:
        k = secim[secim["kova"] == kova]
        p = _pivot(k, modlar)
        var = [m for m in modlar if p["p50_kw"][m].notna().any()]
        blok = {"mevcut_modlar": var, "saat": len(p["saatler"]), "tekil": {m: _kume(p, (m,), kapasite_kwp, referans_mod, tz, aralik_dk) for m in var},
                "ikili": {}, "uclu": None}
        for a, b in combinations(modlar, 2):
            ad = f"{a}-{b}"
            if a in var and b in var:
                blok["ikili"][ad] = _kume(p, (a, b), kapasite_kwp, referans_mod if referans_mod in (a, b) else a, tz, aralik_dk)
                blok["ikili"][ad]["tur"] = "ikili"
            else:
                blok["ikili"][ad] = {"durum": "yok", "neden": f"{', '.join(m for m in (a, b) if m not in var)} için seçilmiş tahmin yok", "tur": "ikili"}
        if len(var) == len(modlar):
            blok["uclu"] = _kume(p, tuple(modlar), kapasite_kwp, referans_mod, tz, aralik_dk)
            blok["uclu"]["tur"] = "uclu"
        else:
            blok["uclu"] = {"durum": "yok", "tur": "uclu", "neden": f"{', '.join(m for m in modlar if m not in var)} için seçilmiş tahmin yok; "
                            "ikili sonuçlar üçlü sonuç değildir"}
        out["kovalar"][kova] = blok
    gunler = [b["uclu"].get("gun", 0) for b in out["kovalar"].values() if b["uclu"].get("durum") != "yok"]
    en_cok = max(gunler) if gunler else 0
    out["karar"] = {"durum": "beklemede" if en_cok < ASGARI_KARAR_GUN else "degerlendirilebilir", "eslesmis_gun": en_cok, "asgari_gun": ASGARI_KARAR_GUN,
                    "not": "Eşleşmiş üçlü gözlem 30 günden azsa model kararı beklemede kalır; 30 gün tek başına karar ya da izin değildir."}
    return out


def duz_satirlar(sonuc: dict) -> list[dict]:
    """Sonucu düz satırlara indirger — dışa aktarım (CSV) ve web görünümü AYNI satırları okur (sayılar tek kaynaktan)."""
    sat: list[dict] = []
    for kova, blok in (sonuc.get("kovalar") or {}).items():
        kumeler = [("uclu", blok.get("uclu"))] + [(ad, v) for ad, v in (blok.get("ikili") or {}).items()]
        for kume_adi, k in kumeler:
            if not k or k.get("durum") == "yok":
                continue
            for m in k["modlar"]:
                mm, bb = k["mod"][m], (k["bant"]["mod"].get(m) or {})
                sat.append({"kural": sonuc.get("kural"), "kova": kova, "kume": kume_adi, "mod": m, "n": k["n"], "gun": k["gun"],
                            "gercek_kwh": mm["gercek_kwh"], "wmape_pct": mm["wmape_pct"], "mae_kw": mm["mae_kw"], "rmse_kw": mm["rmse_kw"],
                            "nmae_pct": mm["nmae_pct"], "sapma_pct": mm["sapma_pct"], "beceri_pct": mm.get("beceri_pct"),
                            "n_bant": k["bant"]["n_bant"], "picp80_pct": bb.get("picp80_pct"), "genislik_kw": bb.get("genislik_kw")})
    return sat


def csv_disa_aktar(sonuc: dict, hane: int = 4) -> str:
    """Düz satırların CSV'si (nokta ondalık, boş hücre = hesaplanamadı). Yuvarlama burada (sunum)."""
    tampon = io.StringIO()
    y = csv.DictWriter(tampon, fieldnames=CSV_KOLONLARI, lineterminator="\n")
    y.writeheader()
    for s in duz_satirlar(sonuc):
        y.writerow({k: ("" if v is None else v) for k, v in yuvarla(s, hane).items()})
    return tampon.getvalue()


# ---------------------------------------------------------------- salt okunur DB yükleyici
YUKLE_SQL = (
    "SELECT r.tenant_id, r.plant_id, v.ts_utc, r.run_at, r.id AS run_id, r.mode, r.etiket, r.model, r.meteo_source, r.nwp_kosu_zamani, "
    " r.meteo_ozet_json->>'geri_dusus' AS geri_dusus, r.kalibrasyon_id, r.ml_model_id, r.artefakt_sha16, r.yazilim_surumu, r.cozunurluk_dk, "
    " v.p50_kw, v.p10_kw, v.p90_kw, v.p10_ham_kw, v.p90_ham_kw, COALESCE(h.energy_kwh, h.power_kw) AS gercek_kw "
    "FROM forecast_runs r JOIN forecast_values v ON v.run_id = r.id "
    "LEFT JOIN scada_hourly h ON h.plant_id = r.plant_id AND h.ts_utc = v.ts_utc AND {kalite} "
    "WHERE r.plant_id = :p AND v.ts_utc >= :a AND v.ts_utc < :b ORDER BY v.ts_utc, r.run_at, r.id")


def yukle(tenant_id, plant_id, bas, bit) -> pd.DataFrame:
    """DB (salt okunur, kiracı bağlamı — RLS): [bas, bit) hedef saatlerinin TÜM koşu satırları + gerçekleşen (karne kalite süzgeci).
    Gerçekleşeni olmayan satır da döner: seçim ölçüme bakmadan yapılır (gelecek ölçümü seçime giremez)."""
    from sqlalchemy import text

    from pvquant.db import tenant_baglami
    from pvquant.services import kalite_sozlugu as ks
    with tenant_baglami(tenant_id) as s:
        return pd.read_sql(text(YUKLE_SQL.format(kalite=ks.sql_kosulu("karne", "h"))), s.connection(),
                           params={"p": plant_id, "a": pd.Timestamp(bas).to_pydatetime(), "b": pd.Timestamp(bit).to_pydatetime()},
                           parse_dates=["ts_utc", "run_at", "nwp_kosu_zamani"])


def model_kiyas(tenant_id, plant: dict, bas, bit, *, kural: str = "golge_kova", kanal: str = "golge", veri_turu: str = "ileriye_donuk") -> dict:
    """DB (salt okunur): santralın arşivlenmiş koşularından A/B/C kıyası. Yazma yok; bayrak/ayar okunmaz, değişmez."""
    from pvquant.services.degerlendirme.ortak import kunye as _kunye
    from pvquant.zaman import santral_tz
    ham = yukle(tenant_id, plant["id"], bas, bit)
    sec, rapor = sc.kosu_sec(ham, kural, kanal=kanal, tenant_id=tenant_id, plant_id=plant["id"])
    tz = santral_tz(plant)
    k = _kunye(tenant_id=tenant_id, plant_id=plant["id"], veri_turu=veri_turu, hedef_bas=bas, hedef_bit=bit, saat_dilimi=tz,
               kaynak="forecast_runs + forecast_values + scada_hourly (karne kalite süzgeci)",
               ek={"kimlikler": _kimlikler(ham, sec)})
    return kiyasla(sec, float(plant["capacity_kwp"]), tz=tz, secim_raporu=rapor, kunye=k)


def _kimlikler(ham: pd.DataFrame, sec: pd.DataFrame) -> dict:
    """Seçilen koşuların mod başına model künyesi (model adı, kalibrasyon, artefakt, sürüm) — izlenebilirlik; ham döküm değil."""
    if ham is None or ham.empty or sec is None or sec.empty:
        return {}
    ids = set(sec["run_id"].astype(str))
    h = ham[ham["run_id"].astype(str).isin(ids)].drop_duplicates("run_id")
    out: dict = {}
    for m, g in h.groupby("mode"):
        out[str(m)] = {"kosu": len(g), "model": sorted({str(x) for x in g["model"].dropna()}),
                       "kalibrasyon_id": sorted({str(x) for x in g["kalibrasyon_id"].dropna()}),
                       "artefakt_sha16": sorted({str(x) for x in g["artefakt_sha16"].dropna()}),
                       "yazilim_surumu": sorted({str(x) for x in g["yazilim_surumu"].dropna()})}
    return out
