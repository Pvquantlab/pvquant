"""Şablon raporlar — kapasite testi (ASTM E2848), beklenen-gerçekleşen, fatura, kullanılabilirlik.

Her şablon: veri → yapılandırılmış sonuç (dict/DataFrame) → `markdown()` / `html()` (çatı-bağımsız, jinja yok).
Mevcut 16 sayfalık PDF'e ek sayfalar ya da ayrı kısa raporlar olarak kullanılır. Yöntem adları (E2848 regresyonu vb.)
rapor gövdesinde geçmez; yalnız 'kapasite testi' gibi ürün dili (Gizlilik Anayasası).
"""
from __future__ import annotations

from pvquant.zaman import PIYASA_TZ

from dataclasses import dataclass

import numpy as np
import pandas as pd


@dataclass
class Rapor:
    baslik: str; donem: str; santral: str; bolumler: list[tuple[str, pd.DataFrame | str]]; kunye: str = ""
    # T4.5-D (D08-02): `bos` verilmişse tablolardaki hesaplanamayan (NaN) hücre bu metinle basılır; verilmemişse eski çıktı aynen korunur (öteki
    # şablonların görünümü değişmez). `ozet`: aynı raporun makinece okunur özeti (tablo ile aynı sayılar; sınama ve kıyas içindir).
    bos: str | None = None; ozet: dict | None = None

    def _md_tablo(self, govde: pd.DataFrame) -> str:
        if self.bos is None:
            return govde.to_markdown(floatfmt=".2f")
        return govde.astype(object).where(govde.notna(), None).to_markdown(floatfmt=".2f", missingval=self.bos)

    def markdown(self) -> str:
        p = [f"# {self.baslik}", f"**Santral:** {self.santral}  ·  **Dönem:** {self.donem}", ""]
        for ad, govde in self.bolumler:
            p.append(f"## {ad}")
            p.append(self._md_tablo(govde) if isinstance(govde, pd.DataFrame) else str(govde)); p.append("")
        if self.kunye:
            p += ["---", self.kunye]
        return "\n".join(p)

    def html(self) -> str:
        p = [f"<h1>{self.baslik}</h1><p><b>Santral:</b> {self.santral} · <b>Dönem:</b> {self.donem}</p>"]
        ek = {} if self.bos is None else {"na_rep": self.bos}
        for ad, govde in self.bolumler:
            p.append(f"<h2>{ad}</h2>")
            p.append(govde.to_html(float_format=lambda x: f"{x:,.2f}", border=0, **ek) if isinstance(govde, pd.DataFrame) else f"<p>{govde}</p>")
        if self.kunye:
            p.append(f"<hr><small>{self.kunye}</small>")
        return "\n".join(p)


def kapasite_testi(guc_ac_kw: pd.Series, poa: pd.Series, temp_air: pd.Series, wind: pd.Series, p_hedef_kw: float | None = None,
                   poa_min: float = 400.0, rtc: dict | None = None, santral: str = "", donem: str = "", beklenen_fn=None) -> tuple[Rapor, dict]:
    """ASTM E2848: P = E·(a1 + a2·E + a3·T_a + a4·v) regresyonu; raporlama koşulunda (RC) ölçülen kapasite vs BEKLENEN.
    Hedef anma gücü DEĞİL, aynı RC'deki beklenen güçtür: `beklenen_fn(rc) -> kW` (kalibre model/veri sayfası) ya da doğrudan p_hedef_kw.
    rtc: raporlama koşulları {'E':..,'T':..,'v':..}; verilmezse test verisinin ışınım-ağırlıklı ortalaması."""
    idx = guc_ac_kw.dropna().index.intersection(poa.dropna().index).intersection(temp_air.index).intersection(wind.index)
    m = poa.loc[idx] >= poa_min
    E, T, V, P = poa.loc[idx][m].values, temp_air.loc[idx][m].values, wind.loc[idx][m].values, guc_ac_kw.loc[idx][m].values
    if len(E) < 50:
        raise ValueError("kapasite testi için ≥50 uygun saat gerekir")
    X = np.c_[E, E * E, E * T, E * V]
    kat, *_ = np.linalg.lstsq(X, P, rcond=None)
    rtc = rtc or {"E": float(np.average(E, weights=E)), "T": float(np.average(T, weights=E)), "v": float(np.average(V, weights=E))}
    p_rc = float(rtc["E"] * (kat[0] + kat[1] * rtc["E"] + kat[2] * rtc["T"] + kat[3] * rtc["v"]))
    if beklenen_fn is not None:
        p_hedef_kw = float(beklenen_fn(rtc))
    if p_hedef_kw is None:
        raise ValueError("p_hedef_kw ya da beklenen_fn gerekir")
    tahmin = X @ kat; r2 = 1 - np.sum((P - tahmin) ** 2) / np.sum((P - P.mean()) ** 2)
    oran = p_rc / p_hedef_kw
    sonuc = {"olculen_kapasite_kw": p_rc, "hedef_kw": p_hedef_kw, "oran": oran, "r2": float(r2), "n": int(len(E)), "rc": rtc, "gecti": bool(oran >= 0.95)}
    tablo = pd.DataFrame([{"Ölçülen kapasite (kW)": p_rc, "Hedef (kW)": p_hedef_kw, "Oran": oran, "Uyum (R²)": r2, "Saat sayısı": len(E)}])
    rc = pd.DataFrame([{"Işınım (W/m²)": rtc["E"], "Sıcaklık (°C)": rtc["T"], "Rüzgar (m/s)": rtc["v"]}])
    karar = "GEÇTİ (≥ %95)" if sonuc["gecti"] else "KALDI (< %95)"
    return Rapor("Kapasite testi", donem, santral, [("Sonuç", tablo), ("Raporlama koşulları", rc), ("Karar", karar)]), sonuc


def beklenen_gerceklesen(beklenen_kwh: pd.Series, gercek_kwh: pd.Series, santral: str = "", donem: str = "", tz: str = PIYASA_TZ, birim: str = "gün",
                         kismi_gun: int | None = None) -> tuple[Rapor, pd.DataFrame]:
    """Beklenen – gerçekleşen karşılaştırması; yalnız İKİ değerin de bulunduğu noktalar (günlük seride: ortak günler) toplanır.

    T4.5-D (D08-02) kuralları:
      • Eksik değer (NaN/boş) sıfır DEĞİLDİR: o nokta o tarafta «yok» sayılır, toplamlara girmez; tek taraflı noktalar ayrı sayılır ve gösterilir.
      • Gerçek sıfır (0,0) veridir: ortak noktadaysa toplama ve orana girer.
      • Ay satırı yalnız ortak noktası olan aylar için üretilir (arada veri olmayan aya 0/0/0 satırı uydurulmaz).
      • Beklenen toplamı sıfırsa ya da ortak nokta yoksa oran hesaplanmaz (NaN; çıktıda «—»), sıfır/sonsuz yazılmaz.
      • T4.5-Ek (21.12.2026): `kismi_gun` verilirse (çağıran, gündüz ölçümü eksik günleri KARŞILAŞTIRMA DIŞI bırakıp sayısını geçirir) Kapsam
        tablosuna ve özete «Kısmi gün» satırı eklenir; verilmezse çıktı eskisiyle bayt bayt aynıdır.
    Döner: (Rapor, ay tablosu). Tablo sayısaldır; «Toplam» satırı sondadır. Ortak nokta yoksa tablo boştur. `rapor.ozet` aynı sayıların sözlüğüdür."""
    b = pd.to_numeric(beklenen_kwh, errors="coerce").replace([np.inf, -np.inf], np.nan).dropna()
    g = pd.to_numeric(gercek_kwh, errors="coerce").replace([np.inf, -np.inf], np.nan).dropna()
    ortak = b.index.intersection(g.index)
    n_yalniz_b = int(len(b.index.difference(g.index))); n_yalniz_g = int(len(g.index.difference(b.index)))
    b = b.loc[ortak].tz_convert(tz); g = g.loc[ortak].tz_convert(tz)
    kolonlar = ["Beklenen (kWh)", "Gerçekleşen (kWh)", "Fark (kWh)", "Fark (%)", f"Ortak {birim}"]
    n_ortak = int(len(ortak)); n_sifir = int((g == 0).sum())
    top_b = float(b.sum()) if n_ortak else None; top_g = float(g.sum()) if n_ortak else None
    oran = ((top_g - top_b) / top_b * 100.0) if (n_ortak and top_b and top_b > 0) else None
    ozet = {"ortak": n_ortak, "yalniz_beklenen": n_yalniz_b, "yalniz_gerceklesen": n_yalniz_g, "ortakta_sifir_gerceklesen": n_sifir,
            "beklenen_kwh": top_b, "gerceklesen_kwh": top_g, "fark_kwh": (top_g - top_b) if n_ortak else None, "fark_pct": oran, "birim": birim}
    sayilar = [n_ortak, n_yalniz_b, n_yalniz_g, n_sifir]
    satir_adlari = [f"Karşılaştırılan {birim} (iki değer de var)", f"Yalnız beklentisi olan {birim} (ölçüm yok)",
                    f"Yalnız ölçümü olan {birim} (beklenti yok)", f"Karşılaştırılanlar içinde ölçümü sıfır olan {birim}"]
    kapsam_notu = ("Toplamlar ve fark yalnız iki değerin de bulunduğu kayıtlardan hesaplanır; tek taraflı kayıtlar toplamlara girmez. "
                   "Eksik ölçüm sıfır sayılmaz; ölçülen sıfır üretim sıfır olarak hesaba girer.")
    if kismi_gun is not None:   # T4.5-Ek
        sayilar.append(int(kismi_gun)); satir_adlari.append("Kısmi gün (gündüz ölçümü eksik; karşılaştırma dışı)")
        ozet["kismi_gun"] = int(kismi_gun)
        kapsam_notu += " Gündüz saatlerinin tamamı ölçülmemiş (kısmi) günler tam gün gibi değerlendirilmez; sayıları ayrıca gösterilir."
    kapsam = pd.DataFrame({"Sayı": sayilar}, index=satir_adlari)
    if n_ortak == 0:
        ay = pd.DataFrame(columns=kolonlar)
        metin = f"Karşılaştırılabilir {birim} yok: beklenen ve gerçekleşen değerin birlikte bulunduğu {birim} olmadığı için toplam, fark ve oran hesaplanmadı."
        return Rapor("Beklenen – gerçekleşen", donem, santral, [("Aylık", metin), ("Kapsam", kapsam), ("Kapsam notu", kapsam_notu)], bos="—", ozet=ozet), ay
    anahtar = b.index.strftime("%Y-%m")
    ay = pd.DataFrame({"Beklenen (kWh)": b.groupby(anahtar).sum(), "Gerçekleşen (kWh)": g.groupby(anahtar).sum()}).sort_index()
    ay["Fark (kWh)"] = ay["Gerçekleşen (kWh)"] - ay["Beklenen (kWh)"]
    ay["Fark (%)"] = (ay["Fark (kWh)"] / ay["Beklenen (kWh)"].where(ay["Beklenen (kWh)"] > 0) * 100).astype(float)
    ay[kolonlar[4]] = b.groupby(anahtar).size().reindex(ay.index).astype(int)
    en_kotu = ay.dropna(subset=["Fark (%)"]).sort_values("Fark (%)").head(3).index.tolist()
    ay.loc["Toplam"] = [top_b, top_g, top_g - top_b, (np.nan if oran is None else oran), n_ortak]
    ay[kolonlar[4]] = ay[kolonlar[4]].astype(int)
    bolumler: list[tuple[str, pd.DataFrame | str]] = [("Aylık", ay), ("Kapsam", kapsam), ("Kapsam notu", kapsam_notu)]
    notlar = []
    if en_kotu:
        notlar.append(f"En zayıf aylar: {', '.join(en_kotu)}")
    if ay["Fark (%)"].isna().any():
        notlar.append("Beklenen toplamı sıfır olan satırda oran hesaplanmaz («—»).")
    if notlar:
        bolumler.append(("Not", " ".join(notlar)))
    return Rapor("Beklenen – gerçekleşen", donem, santral, bolumler, bos="—", ozet=ozet), ay


def fatura(uretim_mwh: pd.Series, gelir_tl: pd.Series, dengesizlik_tl: pd.Series | None = None, kdv: float = 0.20,
           santral: str = "", donem: str = "", ek_kalemler: dict[str, float] | None = None) -> tuple[Rapor, pd.DataFrame]:
    kalem = [{"Kalem": "Enerji satışı", "Miktar (MWh)": float(uretim_mwh.sum()), "Tutar (TL)": float(gelir_tl.sum())}]
    if dengesizlik_tl is not None:
        kalem.append({"Kalem": "Dengesizlik (−)", "Miktar (MWh)": np.nan, "Tutar (TL)": -float(dengesizlik_tl.sum())})
    for ad, tutar in (ek_kalemler or {}).items():
        kalem.append({"Kalem": ad, "Miktar (MWh)": np.nan, "Tutar (TL)": float(tutar)})
    df = pd.DataFrame(kalem); ara = df["Tutar (TL)"].sum()
    df = pd.concat([df, pd.DataFrame([{"Kalem": "Ara toplam", "Tutar (TL)": ara}, {"Kalem": f"KDV (%{kdv*100:.0f})", "Tutar (TL)": ara * kdv},
                                      {"Kalem": "Genel toplam", "Tutar (TL)": ara * (1 + kdv)}])], ignore_index=True)
    return Rapor("Tahmini fatura ve dengesizlik özeti (simülasyon — EPİAŞ uzlaştırması değildir)", donem, santral, [("Kalemler", df), ("Not", "e-Fatura (UBL-TR) için muhasebe entegrasyonu ayrı; KDV genel oran, lisanssız ya da mükellef olmayan üreticide uygulanmayabilir; bu özet bilgilendirme amaçlıdır.")]), df


def kullanilabilirlik_raporu(zaman: dict, enerji: dict, birim: pd.DataFrame | None, sozlesme: dict | None, santral: str = "", donem: str = "") -> Rapor:
    ozet = pd.DataFrame([{"Zaman tabanlı (%)": zaman.get("A_t", np.nan) * 100, "Enerji tabanlı (%)": enerji.get("A_e", np.nan) * 100,
                          "Arıza saati": zaman.get("saat_ariza"), "Hariç saat": zaman.get("saat_haric"), "Arıza kaybı (kWh)": enerji.get("E_kayip_ariza_kwh")}])
    bol = [("Özet", ozet)]
    if birim is not None:
        bol.append(("Birim bazında", birim[["birim", "kapasite", "A_t"]].assign(A_t=lambda d: d["A_t"] * 100).rename(columns={"A_t": "A_t (%)"})))
    if sozlesme:
        bol.append(("Sözleşme", pd.DataFrame([sozlesme])))
    return Rapor("Kullanılabilirlik", donem, santral, bol)
