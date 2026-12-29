"""v2.525 (P8/P10 — raporlama) — Dönem raporu ve zamanlanmış gönderim.

Dönem seçici: «YYYY-MM» (ay), «YYYY-QN» (çeyrek), «YYYY» (yıl); geçmiş herhangi bir dönem yeniden üretilebilir (IH-096, IH-105, IH-107; B14/B17).
İçerik (mevcut servislerden, yeni formül yok): günlük/aylık üretim (SCADA, geçerli saatler), gün başında verilmiş beklenti (forecast_daily P50/P10/P90),
sapma; olay kaydı (tür, süre, devre dışı güç) ve olay kaydına göre kapasite ağırlıklı kullanılabilirlik; ölçülen düzlem ışınımı varsa IEC 61724-1
temel PR (sıcaklık düzeltmesiz; yoksa yazılır); ay dönemi için PVQuant uzlaştırma kalemleri (mutabakat_service.pvquant_kalemleri — Doğruluk ile aynı
hesap) ve yüklü EPİAŞ bildirimi; sayaç kapsamı. Yıl/çeyrek döneminde aylık tablo (uzlaştırma yeniden hesabı yalnız ay döneminde).

Zamanlanmış gönderim (params_json.rapor_gonderim): aktif, ayın günü (1–28), alıcılar (boşsa alarm alıcıları); worker her gün 05:10 UTC bakar,
o ayın gününde önceki ayın raporunu HTML e-posta gövdesi olarak gönderir (posta_service; SMTP yoksa gönderilmez ve «yapılandırılmadı» yazılır);
son gönderim ve durumu params_json'a yazılır, denetim izine düşer. Dürüstlük: EPİAŞ uzlaştırması değildir; tutarlar yeniden hesaptır; kazanç/kayıp iddiası yok.
"""
from __future__ import annotations

import calendar
import re
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pandas as pd
from sqlalchemy import text

from pvquant.db import tenant_baglami
from pvquant.ext.platform import rapor_sablon as rs
from pvquant.services import kalite_sozlugu as _ks  # v2.598 (F4-C): flag süzgeci tek sözlükten
from pvquant.zaman import PIYASA_TZ

IST = ZoneInfo(PIYASA_TZ)
IST_AD = PIYASA_TZ   # v2.599


def _tz(plant: dict) -> str:
    """v2.571 (Faz 0 onay paketi 3, VZ-06): rapor günü SANTRALIN yerel günüdür (`plants.tz`); eskiden sabit İstanbul'du.
    Türkiye santrallerinde sonuç aynı; yabancı santralde gün bölünmesi ve «beklenen yerel gün, gerçekleşen İstanbul günü» kayması kalkar."""
    return plant.get("tz") or IST_AD
AYLAR = ("Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık")
_AY_RE = re.compile(r"^(20\d{2})-(0[1-9]|1[0-2])$"); _CEYREK_RE = re.compile(r"^(20\d{2})-Q([1-4])$"); _YIL_RE = re.compile(r"^(20\d{2})$")
GONDERIM_VARSAYILAN = {"aktif": False, "gun": 3, "alicilar": []}
GONDERIM_DENEME = 3   # başarısız gönderim için en çok yeniden deneme (günde bir)


# ---------------- dönem ----------------
def donem_cozumle(s: str | None, bugun: date | None = None, tz: str = IST_AD) -> dict:
    """'YYYY-MM' | 'YYYY-QN' | 'YYYY' → {tur, bas, bit (hariç), etiket, kod, …}; verilmezse son tam ay. Gelecek dönem ValueError; süren dönem
    bugüne kırpılır. `tz`: santral saat dilimi (v2.571). v2.599 (F4-D): tek çözümleyici ext/platform/finans.donem_cozumle'ye devreder; rapor
    yalnız ay/çeyrek/yıl kabul eder (gün/hafta kodları finansal etki içindir)."""
    from pvquant.ext.platform import finans as fn
    if s and not any(r.match(str(s).strip().upper()) for r in (_AY_RE, _CEYREK_RE, _YIL_RE)):
        raise ValueError("donem YYYY-MM, YYYY-QN ya da YYYY olmalı")
    try:
        return fn.donem_cozumle(s, bugun, tz=tz)
    except ValueError as e:
        if "gelecek dönem" in str(e):
            raise ValueError("gelecek dönem için rapor üretilmez") from None
        raise

def _utc(d: date, tz: str = IST_AD) -> datetime:
    """Yerel günün başı (santral dilimi) → UTC."""
    return datetime.combine(d, datetime.min.time(), tzinfo=ZoneInfo(tz)).astimezone(timezone.utc)


# ---------------- T4.5-Ek (21.12.2026): gün kapsamı ve karşılaştırma özeti ----------------
def gun_kapsami(ts_listesi, bas: date, bit: date, tz: str, lat, lon) -> pd.DataFrame:
    """Her yerel gün [bas, bit) için: toplam ölçülü saat, gündüz saat başı sayısı, ölçülü gündüz saati ve «tam» hükmü. SAF (DB yok).

    Kural (ürün sahibi, 21.12.2026): kısmi gün tam gün gibi değerlendirilmez. Bir gün TAMdır ancak gündüz saat başlarının (saat ortasında güneş
    yüksekliği > 0°) HEPSİ geçerli ölçülmüşse; gece saatlerinin eksikliği günü kısmi yapmaz (gece üretim yoktur). Konum (lat/lon) yoksa gündüz
    ayrımı yapılamaz: günün bütün saatleri gerekir. Yaz saati geçişleri yerel gün sınırlarından (23/25 saat) çıkar."""
    from pvquant.io.ingestion import validate as _vd
    dilim = ZoneInfo(tz)
    gunler = pd.date_range(bas, bit - timedelta(days=1), freq="D").date
    olculen = set()
    for t in ts_listesi or ():
        t = pd.Timestamp(t)
        t = t.tz_localize("UTC") if t.tzinfo is None else t.tz_convert("UTC")
        olculen.add(t.floor("h"))
    satirlar = []
    izgara = []
    for g in gunler:
        b0 = datetime.combine(g, datetime.min.time(), tzinfo=dilim); b1 = datetime.combine(g + timedelta(days=1), datetime.min.time(), tzinfo=dilim)
        grid = pd.date_range(b0.astimezone(timezone.utc), b1.astimezone(timezone.utc), freq="h", inclusive="left")
        izgara.append((g, grid))
    tum = pd.DatetimeIndex([t for _, grid in izgara for t in grid])
    if lat is not None and lon is not None and len(tum):
        try:
            yuk = pd.Series(_vd._solar_elevation(tum + pd.Timedelta(minutes=30), float(lat), float(lon)).values, index=tum)
            gunduz_mask = yuk > 0.0
        except Exception:   # noqa: BLE001 — konum çözülemezse bütün saatler gerekir
            gunduz_mask = pd.Series(True, index=tum)
    else:
        gunduz_mask = pd.Series(True, index=tum)
    for g, grid in izgara:
        gm = gunduz_mask.reindex(grid).fillna(True)
        gunduz = int(gm.sum()); olc = sum(1 for t in grid if t in olculen); gunduz_olc = sum(1 for t in grid if bool(gm[t]) and t in olculen)
        tam = (gunduz_olc >= gunduz) if gunduz > 0 else (olc >= len(grid))
        satirlar.append({"gun": g, "saat": olc, "gun_saati": int(len(grid)), "gunduz_saat": gunduz, "gunduz_olculen": gunduz_olc, "tam": bool(tam)})
    return pd.DataFrame(satirlar, columns=["gun", "saat", "gun_saati", "gunduz_saat", "gunduz_olculen", "tam"])


def karsilastirma_ozeti(df: pd.DataFrame) -> dict:
    """SAF. Günlük çerçeveden (kwh, p50_kwh, tam) karşılaştırma özeti: yalnız iki değerin de bulunduğu ve TAM günler toplanır; kısmi günler
    (iki değer var ama gündüz ölçümü eksik) ve tek taraflı günler ayrı sayılır. Ortak gün yoksa toplamlar ve sapma None (sıfır uydurulmaz)."""
    kwh = pd.to_numeric(df["kwh"], errors="coerce"); p50 = pd.to_numeric(df["p50_kwh"], errors="coerce")
    tam = df["tam"].astype(bool) if "tam" in df.columns else pd.Series(True, index=df.index)
    iki = kwh.notna() & p50.notna()
    ortak = iki & tam; kismi = iki & ~tam
    n = int(ortak.sum())
    u = float(kwh[ortak].sum()) if n else None; b = float(p50[ortak].sum()) if n else None
    return {"uretim_kwh": (round(u, 1) if u is not None else None), "beklenen_kwh": (round(b, 1) if b is not None else None), "ortak_gun": n,
            "kismi_gun": int(kismi.sum()), "yalniz_beklenen_gun": int((p50.notna() & kwh.isna()).sum()), "yalniz_uretim_gun": int((kwh.notna() & p50.isna()).sum()),
            "sapma_pct": (round((u - b) / b * 100, 1) if n and b and b > 0 else None)}


# ---------------- veri ----------------
def gunluk(tenant_id, plant: dict, bas: date, bit: date) -> pd.DataFrame:
    """Günlük (santral günü, `plants.tz`) gerçekleşen kWh (geçerli SCADA; energy_kwh yoksa power_kw × 1 sa), saat sayısı, POA toplamı (Wh/m² → kWh/m²),
    beklenen P50/P10/P90 (forecast_daily.gun zaten santral yerel günüdür — v2.571'den beri iki taraf aynı gün tanımında)."""
    tz = _tz(plant)
    with tenant_baglami(tenant_id) as s:
        g = pd.read_sql(text(
            "SELECT (ts_utc AT TIME ZONE :tz)::date AS gun, sum(COALESCE(energy_kwh, power_kw)) AS kwh, count(*) AS saat, "
            "sum(poa_wm2) / 1000.0 AS poa_kwh_m2, count(poa_wm2) AS poa_saat FROM scada_hourly "
            f"WHERE plant_id = CAST(:p AS uuid) AND {_ks.sql_kosulu('rapor')} AND ts_utc >= :a AND ts_utc < :b GROUP BY 1 ORDER BY 1"),
            s.connection(), params={"p": plant["id"], "a": _utc(bas, tz), "b": _utc(bit, tz), "tz": tz})
        f = pd.read_sql(text("SELECT gun, p50_kwh, p10_kwh, p90_kwh FROM forecast_daily WHERE plant_id = CAST(:p AS uuid) AND gun >= :a AND gun < :b ORDER BY gun"),
                        s.connection(), params={"p": plant["id"], "a": bas, "b": bit})
        # T4.5-Ek: gün kapsamı (tam/kısmi) için geçerli ölçümlerin saat damgaları (aynı süzgeç)
        ts_rows = s.execute(text(f"SELECT ts_utc FROM scada_hourly WHERE plant_id = CAST(:p AS uuid) AND {_ks.sql_kosulu('rapor')} AND ts_utc >= :a AND ts_utc < :b"),
                            {"p": plant["id"], "a": _utc(bas, tz), "b": _utc(bit, tz)}).scalars().all()
    kapsam = gun_kapsami(ts_rows, bas, bit, tz, plant.get("lat", plant.get("latitude")), plant.get("lon", plant.get("longitude")))
    gunler = pd.DataFrame({"gun": pd.date_range(bas, bit - timedelta(days=1), freq="D").date})
    g["gun"] = pd.to_datetime(g["gun"]).dt.date if not g.empty else g.get("gun")
    f["gun"] = pd.to_datetime(f["gun"]).dt.date if not f.empty else f.get("gun")
    df = gunler.merge(g, on="gun", how="left").merge(f, on="gun", how="left")
    for c in ("kwh", "saat", "poa_kwh_m2", "poa_saat", "p50_kwh", "p10_kwh", "p90_kwh"):
        if c not in df.columns:
            df[c] = None
    df["saat"] = df["saat"].fillna(0).astype(int); df["poa_saat"] = df["poa_saat"].fillna(0).astype(int)
    df = df.merge(kapsam[["gun", "gun_saati", "gunduz_saat", "gunduz_olculen", "tam"]], on="gun", how="left")
    df["tam"] = df["tam"].fillna(False).astype(bool)
    df["sapma_pct"] = ((df["kwh"] - df["p50_kwh"]) / df["p50_kwh"] * 100).where((df["p50_kwh"] > 0) & df["kwh"].notna())
    return df


def olaylar(tenant_id, plant: dict, bas: date, bit: date) -> list[dict]:
    from pvquant.services import olay_service
    kap = float(plant.get("ac_limit_kw") or plant.get("capacity_kwp") or 0.0)
    tz = ZoneInfo(_tz(plant))
    a, b = _utc(bas, _tz(plant)), _utc(bit, _tz(plant))
    out = []
    for o in olay_service.aralik(tenant_id, plant["id"], a, b):
        s0 = max(o["baslangic"], a); s1 = min(o["bitis"] or b, b)
        sure = max(0.0, (s1 - s0).total_seconds() / 3600)
        kw = float(o["etkilenen_kw"]) if o.get("etkilenen_kw") else kap
        out.append({"tur": o["tur"], "etiket": olay_service.TUR_ETIKET.get(o["tur"], o["tur"]), "baslangic": o["baslangic"].astimezone(tz).isoformat(timespec="minutes"),
                    "bitis": o["bitis"].astimezone(tz).isoformat(timespec="minutes") if o.get("bitis") else None, "sure_saat": round(sure, 1), "etkilenen_kw": kw,
                    "donem_icinde_saat": round(sure, 1), "neden": o.get("neden"), "istisna": bool(olay_service.TUR_KURAL.get(o["tur"], {}).get("istisna")),
                    "ariza": o["tur"] in ("ariza", "hasar")})
    return out


OLAY_KAYDI_GIRILMEDI = "Olay kaydı girilmedi"   # Rapor Faz 0 (d): dönemde hiç olay kaydı yokken kullanılabilirlik yerine yazılan metin


def kullanilabilirlik_metni(k: dict | None) -> str:
    """Özet satırı: oran varsa «%98,5», olay kaydı hiç girilmemişse «Olay kaydı girilmedi», hesap yapılamıyorsa «—»."""
    if not k:
        return "—"
    return OLAY_KAYDI_GIRILMEDI if k.get("oran") is None else f"%{k['oran'] * 100:.1f}".replace(".", ",")


def kullanilabilirlik_olay(olaylar_: list[dict], kap_kw: float, saat: int) -> dict | None:
    """Olay kaydına göre, kapasite ağırlıklı zaman kullanılabilirliği: 1 − Σ(arıza/hasar süresi × devre dışı güç / kapasite) / dönem saati; planlı
    bakım, talimat, acil kesme ve şebeke kesintisi istisnadır (santralın elinde değil). SCADA tabanlı kullanılabilirlik Doğruluk sayfasındadır."""
    if not kap_kw or not saat:
        return None
    if not olaylar_:   # Rapor Faz 0 (d): kayıt yoksa «%100» OLMAYAN bir bilgidir (arıza olmadığı değil, yazılmadığı biliniyor) — oran verilmez
        return {"oran": None, "durum": "olay_kaydi_girilmedi", "ariza_esdeger_saat": None, "istisna_esdeger_saat": None, "saat": saat, "not": OLAY_KAYDI_GIRILMEDI}
    ariza = sum(o["sure_saat"] * min(1.0, o["etkilenen_kw"] / kap_kw) for o in olaylar_ if o["ariza"])
    istisna = sum(o["sure_saat"] * min(1.0, o["etkilenen_kw"] / kap_kw) for o in olaylar_ if o["istisna"])
    return {"oran": round(1 - ariza / saat, 4), "ariza_esdeger_saat": round(ariza, 1), "istisna_esdeger_saat": round(istisna, 1), "saat": saat,
            "not": "olay kaydına göre (arıza ve hasar); planlı bakım, talimat, acil kesme ve şebeke kesintisi istisna; devre dışı güç girilmemişse tesisin tamamı"}


def pr_temel(df: pd.DataFrame, kwp: float) -> dict | None:
    """IEC 61724-1 temel performans oranı: PR = (E_ac / P_stc) / (H_poa / G_stc); sıcaklık düzeltmesi yok. POA ölçümü olan günlerle (≥ 10 gün)."""
    m = df["poa_saat"] > 0
    if int(m.sum()) < 10 or not kwp:
        return None
    e = float(df.loc[m, "kwh"].fillna(0).sum()); h = float(df.loc[m, "poa_kwh_m2"].sum())
    if h <= 0:
        return None
    return {"pr": round((e / kwp) / h, 3), "gun": int(m.sum()), "e_kwh": round(e, 1), "h_kwh_m2": round(h, 1),
            "not": "IEC 61724-1 temel PR (sıcaklık düzeltmesiz; kırpma dışlanmadı); ölçülen düzlem ışınımı olan günler"}


def performans(tenant_id, plant: dict, d: dict, bugun: date | None = None) -> dict | None:
    """v2.542 (P8b-2): dönemin ölçülen havayla beklenen üretimi ve EPI'si (performans_service.donem); referans PR ve ışınım endeksi notuyla.
    Hesap alınamazsa None (rapor düşmez); beklenen yazılamayan aylar tire."""
    try:
        from pvquant.services import performans_service as ps
        r = ps.donem(tenant_id, plant, d["bas"], d["bit"] - timedelta(days=1), bugun)   # donem_cozumle bit HARİÇ; ps.donem bit DÂHİL
    except Exception as e:   # noqa: BLE001
        return {"durum": "hata", "hata": f"{type(e).__name__}: {e}"}
    if r.get("durum") != "ok":
        return {"durum": r.get("durum"), "not": r.get("not"), "sensor": r.get("sensorler", {}).get("etiket")}
    tp = r["toplam"]
    return {"durum": "ok", "referans": r["referans"]["etiket"], "sicaklik": r["sicaklik"]["etiket"], "sensor": r["sensorler"]["etiket"],
            "epi": tp["epi"], "uretim_kwh": tp["uretim_kwh"], "beklenen_kwh": tp["beklenen_kwh"], "ay_ok": tp["ay_ok"], "ay": tp["ay"],
            "isinim": {"durum": r["isinim"]["durum"], "yil": r["isinim"]["yil"], "not": r["isinim"]["not"]},
            "aylar": [{"ay": a["ay"], "uretim_kwh": a["uretim_kwh"], "beklenen_kwh": a["beklenen_kwh"], "epi": a["epi"], "epi_temiz": a["epi_temiz"],
                       "isinim_endeksi": a.get("isinim_endeksi"), "poa_kapsam": a["poa_kapsam"]} for a in r["aylar"]],
            "not": r["not"]}


def uzlastirma(tenant_id, plant: dict, d: dict) -> dict | None:
    """Ay döneminde PVQuant uzlaştırma kalemleri (yeniden hesap) + yüklü EPİAŞ bildirimi; öbür dönemlerde None (not yazılır)."""
    if d["tur"] != "ay":
        return None
    from pvquant.services import mutabakat_service
    try:
        pv = mutabakat_service.pvquant_kalemleri(tenant_id, plant, d["bas"])
        bil = mutabakat_service.bildirim(tenant_id, plant["id"], d["bas"])
    except Exception as e:   # noqa: BLE001
        return {"hata": str(e)[:160]}
    kal = pv.get("kalemler") or {}
    from pvquant.ext.turkiye import on_hesap as _oh
    satirlar = []
    for kod, etiket in (("imbalance", "Enerji dengesizlik tutarı"), ("kupst", "KGÜP sapma tutarı (KÜPST)"), ("res", "YEK alacağı (kaba)")):
        if kod in kal:
            # Rapor Faz 0 (d): 2027 ayında dengesizlik tutarı ÖN HESAPtır (K-1; kurum teyidi bekliyor) — işaret satırla birlikte taşınır;
            # eskiden burada düşüyor, tablo tutarı kesinmiş gibi gösteriyordu (finansal etki notu ise «ön hesap» diyordu).
            on = bool(kal[kod].get("on_hesap"))
            satirlar.append({"kalem": etiket, "pvquant_alacak_tl": kal[kod].get("alacak_tl"), "pvquant_borc_tl": kal[kod].get("borc_tl"),
                             "epias_alacak_tl": None, "epias_borc_tl": None, **({"on_hesap": True, "on_hesap_etiket": _oh.ETIKET} if on else {})})
    if bil:
        for r in bil["kalemler"]:
            for s_ in satirlar:
                if (r["kod"] == "imbalance" and s_["kalem"].startswith("Enerji")) or (r["kod"] == "kupst" and "KÜPST" in s_["kalem"]) or (r["kod"] == "res" and s_["kalem"].startswith("YEK")):
                    s_["epias_alacak_tl" if r["yon"] == "alacak" else "epias_borc_tl"] = r["tutar_tl"]
    return {"satirlar": satirlar, "saat": pv.get("saat", 0), "beklenen_saat": pv.get("beklenen_saat"), "guvenilirlik": (pv.get("guvenilirlik") or {}).get("etiket"),
            "nedenler": (pv.get("guvenilirlik") or {}).get("nedenler", []), "bildirim": ({"surum": bil["surum_etiket"], "zaman": bil["zaman"]} if bil else None),
            "sayac": pv.get("sayac"), "kural_surumu": pv.get("kural_surumu"), "hata": pv.get("hata"),
            "uretim_kaynak": (pv.get("uretim_kaynak") or {}).get("etiket"), "kupst_kaynak": pv.get("kupst_kaynak"),
            "on_hesap": ({"etiket": _oh.ETIKET, "not": _oh.NOT_KULLANIM} if any(x.get("on_hesap") for x in satirlar) else None)}   # v2.541 (EK-2 DK-367): gerçekleşen kaynağı ve katsayı kaynağı raporda


# ---------------- rapor ----------------
def santral_sozlugu(row: dict) -> dict:
    """Rapor Faz 0 (c): API uçları servise santralı zamanlanmış gönderimle (worker) AYNI alanlarla geçirir — bütün satır: saat dilimi (`tz`) ve konum
    (`lat`, `lon`) dâhil. Eskiden uçlar yalnız ad, güç ve ayarları geçiriyordu: gün sınırı piyasa dilimine düşüyor, «tam gün» ayrımı konumsuz
    yapılıyordu; aynı ay panelde ve e-postada farklı sapma verebiliyordu."""
    return {**row, "id": str(row["id"])}


# Rapor Faz 0 (d): üretim notu ve kaynak satırı ölçümün GERÇEK kaynağından (olcum_uygunluk_service.OLCUM_KAYNAGI). Eskiden her rapora sabit
# «Üretim SCADA ölçümüdür» yazılıyordu; EPİAŞ Şeffaflık verisiyle çalışan santralda yanlıştı. SCADA cümleleri bayt bayt eskisiyle aynıdır.
_URETIM_NOTU = {
    "scada": "Üretim SCADA ölçümüdür (geçerli saatler); EPİAŞ uzlaştırmaya esas sayaç verisi değildir.",
    "epias": "Üretim EPİAŞ Şeffaflık gerçekleşen üretim verisidir (kamuya açık; geçerli saatler); tesis ölçümü değildir.",
    "yok": "Dönemde geçerli üretim ölçümü yok.",
}
_URETIM_KAYNAK_SATIRI = {
    "scada": "Üretim: SCADA saatlik ölçümü (geçerli saatler)",
    "epias": "Üretim: EPİAŞ Şeffaflık gerçekleşen üretim, saatlik (geçerli saatler)",
    "yok": "Üretim: dönemde geçerli ölçüm yok",
}


# Duet D-1 (29.12.2026): raporda kalan iki sabit «SCADA» satırı (uzlaştırma notu, künye) da aynı kaynaktan. EPİAŞ Şeffaflık verili santralda
# «tesis ölçümü değildir» ile «santral SCADA'sı» aynı raporda yazılıyordu. SCADA metinleri bayt bayt eskisiyle aynıdır.
_KARNE_VERISI = {"scada": "SCADA tabanlı", "epias": "EPİAŞ Şeffaflık verisine dayanan"}
_KUNYE_GERCEKLESME = {"scada": "santral SCADA'sı", "epias": "EPİAŞ Şeffaflık gerçekleşen üretim verisi", "yok": "dönemde geçerli ölçüm yok"}


def karne_ayrim_notu(kod: str | None) -> str:
    """Uzlaştırma notunun son cümlesi: yeniden hesabın doğruluk karnesiyle aynı veri olmadığı (v2.541, DK-367). Karnenin verisi ölçüm kaynağıdır."""
    return f" Bu bölümdeki yeniden hesap, {_KARNE_VERISI.get(kod or '', 'ölçüme dayanan')} doğruluk karnesiyle aynı veri değildir; uzlaştırma EPİAŞ sayacına (UEVM) dayanır."


def kunye_gerceklesme(kod: str | None) -> str:
    """Rapor künyesindeki «Gerçekleşme: …» ifadesi; kaynak okunamadıysa uydurulmaz."""
    return _KUNYE_GERCEKLESME.get(kod or "", "ölçüm (kaynak belirlenemedi)")


def uretim_notu(kod: str | None) -> str:
    return _URETIM_NOTU.get(kod or "", "Üretim ölçülen değerdir (geçerli saatler); ölçüm kaynağı belirlenemedi.")


def uretim_kaynak_satiri(kod: str | None) -> str:
    return _URETIM_KAYNAK_SATIRI.get(kod or "", "Üretim: saatlik ölçüm (geçerli saatler); kaynak belirlenemedi")


def olcum_kaynagi(tenant_id, plant: dict, d: dict, olculu_saat: int) -> dict:
    """Dönemin ölçüm satırlarının fiilî kaynağı (epias | scada | yok; sorgu düşerse kod None — kaynak UYDURULMAZ)."""
    from pvquant.services import olcum_uygunluk_service as uo
    veri_k = uo.fiili_kaynak_guvenli(tenant_id, plant["id"], _utc(d["bas"], _tz(plant)), _utc(d["bit"], _tz(plant)))
    if veri_k is None:
        return {"kaynak_kod": None, "kaynak_ad": "ölçüm", "kaynak_etiket": "ölçüm (kaynak belirlenemedi)"}
    return uo.kaynak_bilgisi(veri_k, olcum_var=olculu_saat > 0)


TL_GIZLI_NOTU = "Finansal tutarlar bu görünümde yer almaz; uzlaştırma kalemlerini ve finansal etki özetini Editör ya da Yönetici rolü görür."


def veri(tenant_id, plant: dict, donem: str | None = None, bugun: date | None = None, *, tl: bool = True, canli: bool | None = None) -> dict:
    """Rapor Faz 0, karar R4 (29.12.2026): `tl=False` (izleyici, TL görmeyen e-posta alıcısı) — uzlaştırma kalemleri ve finansal etki özeti
    HESAPLANMAZ ve yanıtta yer almaz (`uzlastirma` / `finansal` None, `tl_gizli` True); üretim, olay, kullanılabilirlik ve performans aynıdır.
    `canli` (Rapor Faz 0 (c), tek hesap anı): gerçek zamanda üretim mi? Varsayılan `bugun is None` (panel). Zamanlanmış gönderim `bugun`'u yalnız
    HANGİ AYIN raporlanacağını seçmek için verir ve `canli=True` geçer: finansal özet panelle AYNI kayıttan (gece kaydı, yoksa anlık hesap) gelir.
    `canli=False` (sınama, geçmiş tarihli üretim) eski davranıştır: `bugun` hesap anıdır."""
    canli = (bugun is None) if canli is None else bool(canli)
    d = donem_cozumle(donem, bugun, _tz(plant))
    df = gunluk(tenant_id, plant, d["bas"], d["bit"])
    kap = float(plant.get("ac_limit_kw") or plant.get("capacity_kwp") or 0.0); kwp = float(plant.get("capacity_kwp") or 0.0)
    ol = olaylar(tenant_id, plant, d["bas"], d["bit"])
    uretim = float(df["kwh"].fillna(0).sum()); beklenen = float(df["p50_kwh"].fillna(0).sum())
    saat_t = int(df["saat"].sum()); p50_var = bool(df["p50_kwh"].notna().any())
    # T4.5-C (F-12): süren dönemde henüz yaşanmamış saat EKSİK ölçüm değildir. Gerçek zamanda (bugun verilmeden) beklenen saat = şimdiye kadar
    # tamamlanan saatler (ölçülü saat daha fazlaysa o: içinde bulunulan saatin ölçümü gelmiş olabilir). `bugun` verilmişse (sınama, geçmiş
    # tarihli üretim) saat içi an bilinmez → pencere saati (eski davranış). Kapanmış dönemde değişiklik yok.
    from pvquant.ext.platform import finans as _fn
    beklenen_saat = d["saat"]
    if canli and d.get("suruyor"):
        beklenen_saat = min(d["saat"], max(_fn.tamamlanan_saat(d), saat_t))
    # T4.5-Ek (21.12.2026): karşılaştırma yalnız iki değeri de bulunan TAM günlerden; kısmi günler (gündüz ölçümü eksik) tam gün gibi değerlendirilmez.
    # `uretim_kwh` / `beklenen_kwh` BÜTÜN dönemin toplamıdır (dış API sözleşmesi, değişmedi); karşılaştırılan toplamlar `karsilastirma` altındadır.
    kars = karsilastirma_ozeti(df)
    ortak = df["kwh"].notna() & df["p50_kwh"].notna() & df["tam"]
    # 02.11 inceleme (veri bütünlüğü): ölçüm hiç yoksa üretim 0 değil «yok» (None); beklenen de arşivde gün başı tahmini yoksa None.
    ozet = {"uretim_kwh": (round(uretim, 1) if saat_t > 0 else None), "beklenen_kwh": (round(beklenen, 1) if p50_var else None), "ortak_gun": kars["ortak_gun"], "sapma_pct": kars["sapma_pct"],
            "kismi_gun": kars["kismi_gun"], "karsilastirma": kars,
            "gun_sayisi": int(len(df)), "veri_gun": int((df["saat"] > 0).sum()), "saat": int(df["saat"].sum()), "beklenen_saat": beklenen_saat,
            "kapsam_pct": round(float(df["saat"].sum()) / beklenen_saat * 100, 1) if beklenen_saat else None,
            "olay": len(ol), "ariza": sum(1 for o in ol if o["ariza"]), "en_iyi_gun": None, "en_dusuk_gun": None}
    # veri durumu: tam (ölçülü saat ≥ %99,5) | kismi | yok — önizleme, HTML ve JSON aynı sınıfı taşır; eksik saat tahminle doldurulmaz
    kp = ozet["kapsam_pct"] or 0.0
    ozet["veri_durumu"] = "yok" if saat_t == 0 else ("tam" if kp >= 99.5 else "kismi")
    ozet["veri_durumu_metni"] = {"yok": f"Veri yok: dönemde geçerli üretim ölçümü yok; üretim, sapma ve performans oranı verilmez ({beklenen_saat} saat beklenirdi).",
                                 "tam": f"Tam: dönemin {beklenen_saat} saatinin {saat_t}'i ölçülü.",
                                 "kismi": f"Kısmi: {saat_t}/{beklenen_saat} saat ölçülü (%{kp:.0f}); toplamlar yalnız ölçülü saatleri kapsar, eksik saatler tahminle doldurulmaz."}[ozet["veri_durumu"]]
    if d.get("suruyor", d.get("kirpildi")):   # T4.5-C (F-02): dönemin son gününde de süren dönemdir (eski koşul yalnız kırpılmış pencereye bakıyordu)
        ozet["veri_durumu_metni"] += " Süren dönem; bugüne kadar."
        if beklenen_saat < d["saat"]:
            ozet["veri_durumu_metni"] += f" Bugünün henüz tamamlanmamış {d['saat'] - beklenen_saat} saati eksik sayılmadı."
    if (df["saat"] > 0).any():
        v = df[df["saat"] > 0]; ozet["en_iyi_gun"] = {"gun": str(v.loc[v["kwh"].idxmax(), "gun"]), "kwh": round(float(v["kwh"].max()), 1)}
        ozet["en_dusuk_gun"] = {"gun": str(v.loc[v["kwh"].idxmin(), "gun"]), "kwh": round(float(v["kwh"].min()), 1)}
    aylik = None
    if d["tur"] != "ay":
        x = df.copy(); x["ay"] = pd.to_datetime(x["gun"]).dt.strftime("%Y-%m")
        a = x.groupby("ay").agg(uretim_kwh=("kwh", lambda s: float(s.fillna(0).sum())), beklenen_kwh=("p50_kwh", lambda s: float(s.fillna(0).sum())), saat=("saat", "sum"), gun=("gun", "count")).reset_index()
        # T4.5-D (D08-02): ay satırının sapması da özetle AYNI kuralla — yalnız iki değerin de bulunduğu günlerden — hesaplanır (raporun kendi notu:
        # «sapma yalnız iki değerin de bulunduğu günlerde»). Eskiden satırdaki iki toplamdan bölünüyordu; ölçümü ya da beklentisi eksik günü olan ayda
        # sapma yapay büyüyordu. Satırdaki üretim/beklenen toplamları ve alan adları değişmez; ortak günü olmayan ya da beklentisi sıfır ayda sapma boş.
        o = x[ortak.values].groupby("ay").agg(_u=("kwh", "sum"), _b=("p50_kwh", "sum"), ortak_gun=("gun", "count"))
        kismi_m = (df["kwh"].notna() & df["p50_kwh"].notna() & ~df["tam"]).values
        km = x[kismi_m].groupby("ay").agg(kismi_gun=("gun", "count"))
        a = a.merge(o, left_on="ay", right_index=True, how="left").merge(km, left_on="ay", right_index=True, how="left")
        a["ortak_gun"] = a["ortak_gun"].fillna(0).astype(int); a["kismi_gun"] = a["kismi_gun"].fillna(0).astype(int)
        a["sapma_pct"] = ((a["_u"] - a["_b"]) / a["_b"] * 100).where(a["_b"] > 0)
        # T4.5-Ek: karşılaştırılan toplamlar (ortak+tam günler) ayrı alanda; `uretim_kwh`/`beklenen_kwh` ayın bütün günleri (değişmedi)
        a["uretim_ortak_kwh"] = a["_u"].where(a["ortak_gun"] > 0); a["beklenen_ortak_kwh"] = a["_b"].where(a["ortak_gun"] > 0)
        a = a.drop(columns=["_u", "_b"])
        aylik = [{k: (None if pd.isna(v) else (round(float(v), 1) if isinstance(v, float) else int(v) if not isinstance(v, str) else v)) for k, v in r.items()} for r in a.to_dict("records")]
    gun_satirlari = [{"gun": str(r["gun"]), "kwh": (None if pd.isna(r["kwh"]) else round(float(r["kwh"]), 1)), "saat": int(r["saat"]),
                      "p50_kwh": (None if pd.isna(r["p50_kwh"]) else round(float(r["p50_kwh"]), 1)), "p10_kwh": (None if pd.isna(r["p10_kwh"]) else round(float(r["p10_kwh"]), 1)),
                      "p90_kwh": (None if pd.isna(r["p90_kwh"]) else round(float(r["p90_kwh"]), 1)), "sapma_pct": (None if pd.isna(r["sapma_pct"]) else round(float(r["sapma_pct"]), 1))}
                     for r in df.to_dict("records")]
    try:   # v2.559 (V4): veri kaynağı niteliği (kaynak / nitelik / revizyon) — izlenebilir doğruluk
        from pvquant.services import kaynak_secim_service as _ks
        nitelik = _ks.nitelik_ozeti(tenant_id, plant, _utc(d["bas"], _tz(plant)), _utc(d["bit"], _tz(plant)))   # Faz 0 (10.11.2026): `bit` HARİÇ sınırdır; +1 gün tabloyu 24 saat şişiriyordu (744 saatlik ayda 768)
    except Exception:   # noqa: BLE001
        nitelik = None
    olcum = olcum_kaynagi(tenant_id, plant, d, saat_t)
    return {"donem": {k: (v.isoformat() if isinstance(v, date) else v) for k, v in d.items()}, "santral": plant.get("name"), "kapasite_kwp": kwp, "ac_kw": plant.get("ac_limit_kw"),
            "ozet": ozet, "gunler": gun_satirlari if d["tur"] == "ay" else [], "aylar": aylik, "olaylar": ol, "kaynak_niteligi": nitelik,
            "kullanilabilirlik": kullanilabilirlik_olay(ol, kap, d["saat"]), "pr": pr_temel(df, kwp), "uzlastirma": (uzlastirma(tenant_id, plant, d) if tl else None), "tl_gizli": (not tl),
            "performans": performans(tenant_id, plant, d, None if canli else bugun),   # v2.542 (P8b-2): ölçülen havayla beklenen üretim, EPI, ışınım endeksi
            "finansal": (finansal(tenant_id, plant, d, None if canli else bugun) if tl else None),   # v2.585 (Faz 2 F2-G): Finansal Etki Merkezi özeti (ay döneminde; gece kaydı varsa o)
            "notlar": ["Beklenen = gün başlamadan verilmiş tahminin günlük P50 toplamı (arşiv; geriye dönük değişmez); sapma yalnız iki değerin de bulunduğu günlerde.",
                       uretim_notu(olcum["kaynak_kod"]),
                       "Uzlaştırma kalemleri PVQuant'ın yürürlükteki kuralla yeniden hesabıdır; EPİAŞ bildirimi esastır." if d["tur"] == "ay" else
                       "Uzlaştırma kalemlerinin yeniden hesabı yalnız ay döneminde verilir; çeyrek ve yıl için Mutabakat sayfasına bakın."],
            "olcum_kaynagi": olcum,   # Rapor Faz 0 (d): kaynak_kod / kaynak_ad / kaynak_etiket — notlar ve kaynak satırı bundan yazılır
            "kaynaklar": [(uretim_kaynak_satiri(olcum["kaynak_kod"]) + ". " + nitelik["metin"]) if nitelik else uretim_kaynak_satiri(olcum["kaynak_kod"]), "Beklenen: tahmin arşivi, gün başı P50 (forecast_daily; geriye dönük değişmez)",
                          "Olaylar ve kullanılabilirlik: olay kaydı", "Uzlaştırma: PVQuant yeniden hesabı + yüklü EPİAŞ bildirimi (Mutabakat)" if d["tur"] == "ay" else "Uzlaştırma: yalnız ay döneminde",
                          "PR: SCADA düzlem ışınımı (POA) ölçümü" if pr_temel(df, kwp) else "PR: ölçülen düzlem ışınımı yok"],
            "uretim_zamani": datetime.now(IST).isoformat(timespec="minutes")}


def varsayim_fiyat_notu(saat: int | None) -> str:
    """Rapor Faz 0 (d): tutarın HEMEN yanına yazılan işaret — «, 12 saat varsayım (senaryo) fiyatıyla». Saat yoksa boş (işaret uydurulmaz)."""
    return f", {int(saat)} saat varsayım (senaryo) fiyatıyla" if saat else ""


def _tl(v) -> str:
    return "—" if v is None else f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _kwh(v) -> str:
    return "—" if v is None else f"{v:,.0f}".replace(",", ".")


def finansal(tenant_id, plant: dict, d: dict, bugun: date | None = None) -> dict | None:
    """v2.585 (Faz 2 F2-G): dönem raporuna Finansal Etki Merkezi özeti — gün/hafta/ay/çeyrek/yıl kodları aynı; gece kaydı (≤36 sa) varsa o, yoksa anında hesap.
    Hata raporu düşürmez (None + hata)."""
    try:
        from pvquant.services import finansal_etki_service as fe
        from pvquant.services.sablon_rapor_service import FINANS_NITELIK_AD, finansal_durum
        kod = d["kod"]
        s = (fe.son_etiketli(tenant_id, plant["id"], kod, donem_bit=d["bit"], plant=plant) if bugun is None else None) or fe.ozet(tenant_id, plant, kod, bugun=bugun)   # v2.587
        kodlar = {b["kod"]: b for b in s.get("bilesenler") or []}
        top = s.get("toplam") or {}; durum, _ = finansal_durum(s)
        return {"durum": durum, "toplam_tl": top.get("tutar_tl"), "nitelik": top.get("nitelik"), "nitelik_ad": FINANS_NITELIK_AD.get(top.get("nitelik"), top.get("nitelik")),
                "satirlar": [{"kod": k, "ad": b["ad"], "tutar_tl": b.get("tutar_tl"), "nitelik": FINANS_NITELIK_AD.get(b.get("nitelik"), b.get("nitelik")), "toplanir": b.get("toplanir")}
                             for k, b in kodlar.items()],
                "planlanan_mwh": (s.get("uretim") or {}).get("planlanan", {}).get("mwh"), "gerceklesen_mwh": (s.get("uretim") or {}).get("gerceklesen", {}).get("mwh"),
                "sapma_pct": (s.get("uretim") or {}).get("sapma", {}).get("pct"), "oneriler": [x["metin"] for x in (s.get("oneriler") or [])][:5],
                "kayitli": bool(s.get("kayitli")), "hesap_zamani": s.get("hesap_zamani") or (s.get("meta") or {}).get("hesap_zamani"), "isaret": (s.get("meta") or {}).get("isaret"),
                "varsayim_fiyat_saat": int(((s.get("meta") or {}).get("fiyat") or {}).get("senaryo_saat") or 0),   # Rapor Faz 0 (d): EPİAŞ fiyatı olmayan saat
                "on_hesap": s.get("on_hesap")}   # K-1 (M4b): toplam ön hesap HARİÇ; ön hesap satırı ayrı (etiket adında) + makinece okunur durum
    except Exception as e:   # noqa: BLE001
        return {"hata": f"{type(e).__name__}: {e}"}


def rapor(tenant_id, plant: dict, donem: str | None = None, bugun: date | None = None, *, tl: bool = True, canli: bool | None = None) -> tuple[rs.Rapor, dict]:
    v = veri(tenant_id, plant, donem, bugun, tl=tl, canli=canli); oz = v["ozet"]; d = v["donem"]
    bol: list = []
    kr = oz.get("karsilastirma") or {}
    ozet_df = pd.DataFrame([{"Veri durumu": oz["veri_durumu_metni"],
                             "Üretim, karşılaştırılan günler (kWh)": _kwh(kr.get("uretim_kwh")), "Beklenen P50, karşılaştırılan günler (kWh)": _kwh(kr.get("beklenen_kwh")),
                             "Sapma (karşılaştırılan günler)": ("—" if oz["sapma_pct"] is None else f"%{oz['sapma_pct']:+.1f}".replace(".", ",")),
                             "Karşılaştırılan / kısmi gün": f"{kr.get('ortak_gun', oz['ortak_gun'])} / {kr.get('kismi_gun', 0)} (kısmi gün: gündüz ölçümü eksik, karşılaştırma dışı)",
                             "Üretim, bütün dönem (kWh)": _kwh(oz["uretim_kwh"]), "Beklenen P50, bütün dönem (kWh)": _kwh(oz["beklenen_kwh"]),
                             "Veri kapsamı": f"{oz['saat']}/{oz['beklenen_saat']} saat (%{oz['kapsam_pct'] or 0:.0f})", "Olay": f"{oz['olay']} ({oz['ariza']} arıza/hasar)",
                             "Kullanılabilirlik (olay kaydı)": kullanilabilirlik_metni(v["kullanilabilirlik"]),
                             "PR (temel)": ("ölçülen düzlem ışınımı yok" if not v["pr"] else f"{v['pr']['pr']:.3f}".replace(".", ",")),
                             "EPI (ölçülen hava)": (f"%{v['performans']['epi'] * 100:.1f}".replace(".", ",") if v.get("performans") and v["performans"].get("durum") == "ok" and v["performans"].get("epi") is not None else "—")}]).T.rename(columns={0: "Değer"})   # v2.542
    bol.append(("Özet", ozet_df))
    if v["gunler"]:
        g = pd.DataFrame(v["gunler"]).rename(columns={"gun": "Gün", "kwh": "Üretim (kWh)", "saat": "Saat", "p50_kwh": "Beklenen P50 (kWh)", "p10_kwh": "P10", "p90_kwh": "P90", "sapma_pct": "Sapma %"})
        bol.append(("Günlük üretim ve beklenti", g))
    if v["aylar"]:
        a = pd.DataFrame(v["aylar"]).rename(columns={"ay": "Ay", "uretim_kwh": "Üretim, bütün ay (kWh)", "beklenen_kwh": "Beklenen P50, bütün ay (kWh)", "saat": "Saat", "gun": "Gün",
                                                      "uretim_ortak_kwh": "Üretim, karşılaştırılan günler (kWh)", "beklenen_ortak_kwh": "Beklenen P50, karşılaştırılan günler (kWh)",
                                                      "ortak_gun": "Karşılaştırılan gün", "kismi_gun": "Kısmi gün", "sapma_pct": "Sapma % (karşılaştırılan günler)"})
        bol.append(("Aylık üretim ve beklenti", a))
    if v.get("kaynak_niteligi"):   # v2.559 (V4): veri kaynağı niteliği tablosu
        kn = v["kaynak_niteligi"]; satirlar = [{"Kaynak": x["etiket"], "Nitelik": "üretim serisi (geçerli)", "Saat": x["saat"]} for x in kn["uretim_serisi"]]
        satirlar += [{"Kaynak": x["etiket"], "Nitelik": f"kaynak kıyası · {x['tamlik_etiketi']}", "Saat": x["saat"]} for x in (kn.get("golge") or {}).get("kaynaklar", [])]
        if satirlar:
            bol.append(("Veri kaynağı niteliği", pd.DataFrame(satirlar)))
    if v["olaylar"]:
        o = pd.DataFrame([{"Tür": x["etiket"], "Başlangıç": x["baslangic"], "Bitiş": x["bitis"] or "açık", "Süre (sa)": x["sure_saat"], "Devre dışı güç (kW)": x["etkilenen_kw"],
                           "Not": x["neden"] or ""} for x in v["olaylar"]])
        bol.append(("Olay kaydı", o))
    else:
        bol.append(("Olay kaydı", f"{OLAY_KAYDI_GIRILMEDI}: dönemde kayıt yok; kullanılabilirlik hesaplanmadı (kayıt girilmemesi arıza olmadığını göstermez)."))
    u = v["uzlastirma"]
    if u and u.get("satirlar"):
        t = pd.DataFrame([{"Kalem": s["kalem"] + (f" ({s['on_hesap_etiket']})" if s.get("on_hesap") else ""), "PVQuant alacak (TL)": _tl(s["pvquant_alacak_tl"]), "PVQuant borç (TL)": _tl(s["pvquant_borc_tl"]),
                           "EPİAŞ alacak (TL)": _tl(s["epias_alacak_tl"]), "EPİAŞ borç (TL)": _tl(s["epias_borc_tl"])} for s in u["satirlar"]])
        bol.append(("Uzlaştırma kalemleri (yeniden hesap ↔ EPİAŞ bildirimi)", t))
        bol.append(("Uzlaştırma notu", f"{u['guvenilirlik'] or ''}: {'; '.join(u['nedenler'])}. " + (f"EPİAŞ bildirimi: {u['bildirim']['surum']}, yükleme {u['bildirim']['zaman']}." if u["bildirim"] else "EPİAŞ bildirimi yüklenmedi (Mutabakat sayfası).")
                     + (f" Sayaç: {u['sayac']['yuklu']}/{u['sayac']['toplam_saat']} saat." if u.get("sayac") and u["sayac"].get("yuklu") else "")
                     + (f" Gerçekleşen üretim kaynağı: {u['uretim_kaynak']}." if u.get("uretim_kaynak") else "")
                     + (f" KÜPST katsayı kaynağı: {u['kupst_kaynak']}." if u.get("kupst_kaynak") else "")
                     + (f" {u['on_hesap']['not']}" if u.get("on_hesap") else "")
                     + karne_ayrim_notu(v["olcum_kaynagi"]["kaynak_kod"])))   # v2.541 (DK-367); Duet D-1: karnenin verisi gerçek ölçüm kaynağından
    elif u and u.get("hata"):
        bol.append(("Uzlaştırma kalemleri", f"Hesap alınamadı: {u['hata']}"))
    fi = v.get("finansal")   # v2.585 (Faz 2 F2-G)
    if fi and not fi.get("hata") and fi.get("satirlar"):
        ft = pd.DataFrame([{"Bileşen": x["ad"], "Net (TL)": _tl(x["tutar_tl"]), "Nitelik": x["nitelik"], "Toplama girer": "evet" if x["toplanir"] else "hayır"} for x in fi["satirlar"]])
        bol.append(("Finansal etki özeti (Finansal Etki Merkezi)", ft))
        bol.append(("Finansal etki notu", f"{fi['durum']}: toplam {_tl(fi['toplam_tl'])} net{varsayim_fiyat_notu(fi.get('varsayim_fiyat_saat'))} ({fi['nitelik_ad']}; {fi['isaret']}). Planlanan {fi['planlanan_mwh']} MWh, gerçekleşen {fi['gerceklesen_mwh']} MWh"
                    + (f", fark %{fi['sapma_pct']}" if fi.get("sapma_pct") is not None else "") + ". " + (f"Gece kaydı {fi['hesap_zamani']}." if fi.get("kayitli") else "Anlık hesap.")
                    + (" Gözlemler: " + " ".join(fi["oneriler"]) if fi.get("oneriler") else "")
                    + (f" {fi['on_hesap']['etiket']}: {fi['on_hesap']['donem']['bas']}–{fi['on_hesap']['donem']['bit']} teslim günlerinin enerji dengesizlik tutarı "
                       f"({_tl(fi['on_hesap'].get('tutar_tl'))}) rapor toplamına KATILMADI; toplam bu yüzden kesin değildir." if fi.get("on_hesap") else "")
                    + " Resmî uzlaştırma belgesi değildir; ayrıntı Finansal etki sayfası ve şablon raporunda."))
    elif fi and fi.get("hata"):
        bol.append(("Finansal etki özeti", f"Hesap alınamadı: {fi['hata']}"))
    if v.get("tl_gizli"):   # R4
        bol.append(("Finansal tutarlar", TL_GIZLI_NOTU))
    if v["pr"]:
        bol.append(("Performans oranı", f"PR {v['pr']['pr']:.3f} — {v['pr']['gun']} gün; E {_kwh(v['pr']['e_kwh'])} kWh, H {v['pr']['h_kwh_m2']} kWh/m². {v['pr']['not']}."))
    pf = v.get("performans")   # v2.542 (P8b-2): ölçülen havayla beklenen üretim ve EPI
    if pf and pf.get("durum") == "ok":
        e = pd.DataFrame([{"Ay": x["ay"], "Üretim (kWh)": _kwh(x["uretim_kwh"]), "Beklenen, ölçülen hava (kWh)": ("—" if x["beklenen_kwh"] is None else _kwh(x["beklenen_kwh"])),
                           "EPI": ("—" if x["epi"] is None else f"%{x['epi'] * 100:.1f}".replace(".", ",")),
                           "EPI (kırpma/kısıntı dışı)": ("—" if x["epi_temiz"] is None else f"%{x['epi_temiz'] * 100:.1f}".replace(".", ",")),
                           "Işınım endeksi": ("—" if x["isinim_endeksi"] is None else f"{x['isinim_endeksi']:.2f}".replace(".", ",")),
                           "Işınım ölçüm kapsamı": f"%{x['poa_kapsam'] * 100:.0f}"} for x in pf["aylar"]])
        bol.append(("Beklenen üretim (ölçülen hava) ve EPI", e))
        bol.append(("Beklenen üretim notu", f"Referans PR: {pf['referans']}. Hücre sıcaklığı: {pf['sicaklik']}. Işınım sensörü: {pf['sensor']}. {pf['isinim']['not']} {pf['not']}"))
    elif pf and pf.get("durum") not in (None, "hata"):
        bol.append(("Beklenen üretim (ölçülen hava)", pf.get("not") or "Hesaplanamadı."))
    bol.append(("Notlar", " ".join(v["notlar"]) + " Kaynaklar: " + "; ".join(v["kaynaklar"]) + "."))
    r = rs.Rapor(baslik=f"PVQuant dönem raporu — {plant.get('name', '')}", donem=d["etiket"], santral=plant.get("name", ""), bolumler=bol)
    try:
        from pvquant.services.kaynak_service import rapor_kunye_satiri
        r.kunye = rapor_kunye_satiri(kunye_gerceklesme(v["olcum_kaynagi"]["kaynak_kod"])) + f" Üretim zamanı {v['uretim_zamani']}."   # Duet D-1
    except Exception:   # noqa: BLE001
        r.kunye = f"Veriler PVQuant tarafından işlenmiştir. Üretim zamanı {v['uretim_zamani']}."
    return r, v


def html(r: rs.Rapor) -> str:
    from pvquant.services.sablon_rapor_service import html_sar
    return html_sar(r)


# ---------------- zamanlanmış gönderim ----------------
def gonderim_ayari(pj: dict | None) -> dict:
    g = dict(GONDERIM_VARSAYILAN); g.update({k: v for k, v in ((pj or {}).get("rapor_gonderim") or {}).items() if k in ("aktif", "gun", "alicilar", "son_gonderim", "son_durum", "son_donem", "deneme")})
    g["aktif"] = bool(g.get("aktif")); g["gun"] = int(g.get("gun") or 3); g["alicilar"] = [x for x in (g.get("alicilar") or []) if isinstance(x, str) and x.strip()]
    return g


def gonderim_dogrula(g: dict) -> dict:
    out: dict = {}
    if "aktif" in g:
        if not isinstance(g["aktif"], bool):
            raise ValueError("aktif")
        out["aktif"] = g["aktif"]
    if "gun" in g:
        try:
            n = int(g["gun"])
        except (TypeError, ValueError):
            raise ValueError("gun")
        if not (1 <= n <= 28):
            raise ValueError("gun")
        out["gun"] = n
    if "alicilar" in g:
        al = g["alicilar"] or []
        if not isinstance(al, list) or any(not isinstance(x, str) or "@" not in x or len(x) > 120 for x in al) or len(al) > 10:
            raise ValueError("alicilar")
        out["alicilar"] = [x.strip() for x in al if x.strip()]
    return out


def alicilar(plant: dict) -> list[str]:
    from pvquant.services import alarm_service
    g = gonderim_ayari(alarm_service._pj(plant))
    return g["alicilar"] or alarm_service.alicilar(plant)


def tl_alicilari(tenant_id, kime: list[str]) -> tuple[list[str], list[str]]:
    """Rapor Faz 0, karar R4: alıcıları (TL gören, TL görmeyen) diye ayırır. TL'li raporu yalnız bu kuruluşun Editör ya da Yönetici rolündeki
    AKTİF kullanıcılarının adresleri alır; kuruluş dışı adres, İzleyici adresi ve pasife alınmış kullanıcının adresi (Duet R4-2) TL'siz raporu
    alır. Kullanıcı listesi okunamazsa kimse TL almaz (güvenli taraf). Adres eşleşmesi büyük / küçük harfe duyarsızdır."""
    from pvquant.yetki import tl_rolu
    try:
        from pvquant.services import alarm_service
        yetkili = {str(u["email"]).strip().lower() for u in alarm_service.kullanicilar(tenant_id, yalniz_aktif=True) if u.get("email") and tl_rolu(u.get("rol"))}
    except Exception as e:   # noqa: BLE001
        print("[rapor_gonderim][tl_alicilari]", type(e).__name__, e)
        yetkili = set()
    tl = [x for x in kime if x.strip().lower() in yetkili]
    return tl, [x for x in kime if x.strip().lower() not in yetkili]


def gonder(tenant_id, plant: dict, donem: str | None = None, bugun: date | None = None, kaynak: str = "zamanlanmis", canli: bool | None = None) -> dict:
    """Dönem raporunu HTML gövdeli e-postayla alıcılara gönderir; sonucu params_json.rapor_gonderim'e ve denetim izine yazar. SMTP yoksa gönderilmez.
    Rapor Faz 0: TL'li gövde yalnız `tl_alicilari`nın ilk grubuna gider (karar R4); `canli=True` ile finansal özet panelle aynı hesap anından (c)."""
    from pvquant.services import denetim_service, plant_service, posta_service
    kime = alicilar(plant)
    tl_kime, sade_kime = tl_alicilari(tenant_id, kime)
    try:
        r, v = rapor(tenant_id, plant, donem, bugun, tl=bool(tl_kime), canli=canli)
    except Exception as e:   # noqa: BLE001 — 02.11 inceleme: rapor üretim hatası, e-posta hatasından ayrı tutulur ve kayda düşer
        print("[rapor_gonderim][rapor]", type(e).__name__, e)
        d = donem_cozumle(donem, bugun, _tz(plant))
        r, v, durum = None, {"donem": {k: (x.isoformat() if isinstance(x, date) else x) for k, x in d.items()}}, "rapor_hatasi"
    if r is None:
        pass
    elif not kime:
        durum = "alici_yok"
    elif not posta_service.yapilandirildi():
        durum = "posta_yapilandirilmadi"
    else:
        konu = f"[PVQuant] Dönem raporu — {plant.get('name', '')} — {v['donem']['etiket']}"
        ok = True
        if tl_kime:   # TL'li gövde: yalnız Editör / Yönetici kullanıcı adresleri
            ok = bool(posta_service.gonder(", ".join(tl_kime), konu, r.markdown(), html=html(r))) and ok
        if sade_kime:   # TL'siz gövde: kuruluş dışı adresler ve İzleyiciler (TL'li alıcı yoksa `r` zaten TL'sizdir)
            try:
                r_sade = r if not tl_kime else rapor(tenant_id, plant, v["donem"]["kod"], bugun, tl=False, canli=canli)[0]
                ok = bool(posta_service.gonder(", ".join(sade_kime), konu, r_sade.markdown(), html=html(r_sade))) and ok
            except Exception as e:   # noqa: BLE001 — TL'siz gövde üretilemezse TL'li gövde bu alıcılara GÖNDERİLMEZ
                print("[rapor_gonderim][sade]", type(e).__name__, e)
                ok = False
        durum = "gonderildi" if ok else "gonderim_hatasi"
    g = gonderim_ayari(plant.get("params_json") if isinstance(plant.get("params_json"), dict) else None)
    # deneme sayacı: aynı dönem için başarısız denemeler sayılır (yeniden deneme kuralı için); başarıda ya da yeni dönemde sıfırlanır
    deneme = (int(g.get("deneme") or 0) + 1) if (durum != "gonderildi" and g.get("son_donem") == v["donem"]["kod"]) else (0 if durum == "gonderildi" else 1)
    g.update({"son_gonderim": datetime.now(IST).isoformat(timespec="minutes"), "son_durum": durum, "son_donem": v["donem"]["kod"], "deneme": deneme})
    try:
        plant_service.params_birlestir(tenant_id, plant["id"], rapor_gonderim={k: g[k] for k in ("aktif", "gun", "alicilar", "son_gonderim", "son_durum", "son_donem", "deneme")})
        denetim_service.kaydet("musteri", "rapor_gonderim", aktor_id=None, tenant_id=tenant_id, nesne_tur="plant", nesne_id=plant["id"],
                               ayrinti={"donem": v["donem"]["kod"], "durum": durum, "alici": len(kime), "tl_alici": len(tl_kime), "kaynak": kaynak})
    except Exception as e:   # noqa: BLE001 — kayıt düşse de gönderim sonucu döner
        print("[rapor_gonderim][kayit]", type(e).__name__, e)
    return {"durum": durum, "donem": v["donem"]["kod"], "etiket": v["donem"]["etiket"], "alici": len(kime), "tl_alici": len(tl_kime), "zaman": g["son_gonderim"]}


def gonderilmeli_mi(pj: dict | None, bugun: date) -> bool:
    """Worker: aktif, bugün ayın gönderim günü (ya da geçmişse ve bu ay henüz gönderilmemişse) ve bu ayın dönemi daha gönderilmemişse.
    02.11 inceleme: başarısız deneme (e-posta/rapor hatası, SMTP yok, alıcı yok) dönemi «bitti» saymaz — en çok GONDERIM_DENEME kez,
    günde bir yeniden denenir; başarı (gonderildi) dönemi kapatır. Elle «Şimdi gönder» de aynı sayaçla kaydedilir, yineleme olmaz."""
    g = gonderim_ayari(pj)
    if not g["aktif"] or bugun.day < g["gun"]:
        return False
    hedef = (bugun.replace(day=1) - timedelta(days=1)).strftime("%Y-%m")   # önceki ay
    if g.get("son_donem") != hedef:
        return True
    if g.get("son_durum") in (None, "", "gonderildi"):   # gönderildi (ya da durumu yazılmamış eski kayıt) → dönem kapalı
        return False
    if g.get("son_gonderim", "")[:10] == bugun.isoformat():   # bugün denendi
        return False
    return int(g.get("deneme") or 0) < GONDERIM_DENEME
