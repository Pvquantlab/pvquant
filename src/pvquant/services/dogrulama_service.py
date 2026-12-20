"""v2.294 — S4: müşteriye açık doğrulama yayını (rakip araştırması bulgusu: sektörde kimse
güç tahmini karnesini kamuya açmıyor — açan için tasarım değil GÜVEN ürünü).

Yayın kapısı operatör elindedir: params_json.dogrulama_yayini == "acik" olan santral(lar)
"referans santral" olarak yayınlanır. Kamuya YALNIZ toplulaştırılmış karne çıkar:
ad/konum/koordinat/kimlik yayınlanmaz; etiket kurulu güç sınıfı + bölge genelidir.
Sayı politikası vitrinle aynı: ölçüm varsa sayı, yoksa dürüst "kapalı" — uydurma yok.
"""
from __future__ import annotations

import pandas as pd

PENCERE_GUN = 90
EN_AZ_GUN = 30          # yayına çıkmak için asgari sınav günü — cılız örneklem yayınlanmaz


def _yuvarla(x, n=1):
    return None if x is None else round(float(x), n)


# T-03: dönem becerisi de model ile referansı AYNI gün ve saatlerde karşılaştırır. skill_daily satırı referans WMAPE'sini (ortak saatlerde) ve
# beceriyi saklar; modelin aynı saatlerdeki WMAPE'si bu ikisinden türetilir: model(ortak) = referans × (1 − beceri / 100). Yalnız beceri puanı
# OLAN günler girer (referansı olmayan ya da becerisi tanımsız gün iki ortalamaya da girmez). Şema değişmez; eski satırlar yeniden yazılmaz.
# Eskiden pay avg(mape) (bütün günler, bütün saatler), payda avg(referans WMAPE) (yalnız referanslı günler) idi.
_BECERI_SQL = ("avg({ref} * (1 - {skill} / 100.0)) FILTER (WHERE {skill} IS NOT NULL AND {ref} IS NOT NULL) AS {ad}_model_ortak, "
               "avg({ref}) FILTER (WHERE {skill} IS NOT NULL AND {ref} IS NOT NULL) AS {ad}_ref_ortak")


def donem_becerisi(model_ortak, ref_ortak) -> float | None:
    """SAF (T-03). 100 × (1 − ort. model WMAPE(ortak) / ort. referans WMAPE(ortak)); girdi yoksa ya da referans ortalaması 0 ise None."""
    if model_ortak is None or ref_ortak is None or float(ref_ortak) <= 0:
        return None
    return _yuvarla((1 - float(model_ortak) / float(ref_ortak)) * 100, 0)


def santral_karne_ozeti(s, plant_id, gun: int = PENCERE_GUN) -> dict | None:
    """v2.348 — TEK santralın son `gun` günlük doğruluk özeti (0-24 kovası).

    Excel raporunun Ozet sayfası buradan beslenir: hesap `ozet()` ile AYNI
    (avg over skill_daily) — "üç yüzey aynı sayıyı söyler" ilkesi; kopya SQL
    yaşamasın diye vitrin sorgusunun santral-parametreli eşi. `s` çağıranın
    oturumudur (rapor üretimi tenant bağlamında koşar, RLS orada kurulur).
    Ölçülü gün yoksa None — sayı uydurulmaz, blok hiç basılmaz (K-C2)."""
    from sqlalchemy import text
    k = s.execute(text(
        "SELECT count(*) AS gun, max(date) AS son,"
        " avg(mape) AS wmape, avg(naive_wmape) AS naif,"
        " avg(nmae) AS nmae, avg(picp80) AS picp, avg(picp50) AS picp50, "
        f"{_BECERI_SQL.format(ref='naive_wmape', skill='skill_vs_naive', ad='naif')} "
        "FROM skill_daily WHERE plant_id=:p AND horizon_bucket='0-24' "
        "AND date >= current_date - :g"), {"p": plant_id, "g": gun}
    ).mappings().first()
    if not k or not k["gun"] or k["wmape"] is None:
        return None
    beceri = donem_becerisi(k["naif_model_ortak"], k["naif_ref_ortak"])
    return {
        "gun": int(k["gun"]), "son_gun": k["son"].isoformat(),
        "wmape_pct": _yuvarla(k["wmape"]), "naif_wmape_pct": _yuvarla(k["naif"]),
        "nmae_pct": _yuvarla(k["nmae"]), "beceri_naif_pct": beceri,
        "bant_kapsama_pct": (_yuvarla(float(k["picp"]) * 100)
                             if k["picp"] is not None else None),
        "bant_hedef_pct": 80.0,
        "ic_bant_kapsama_pct": (_yuvarla(float(k["picp50"]) * 100) if k.get("picp50") is not None else None),   # B5: iç bant yoksa None (A/B)
        "ic_bant_hedef_pct": 50.0,
    }


def ozet() -> dict:
    """Kimliksiz uç için toplulaştırılmış karne. Sistem bağlamı; yalnız yayın bayraklı santral."""
    from sqlalchemy import text
    from pvquant.db import sistem_baglami
    with sistem_baglami() as s:
        st = s.execute(text(
            "SELECT id, capacity_kwp FROM plants "
            "WHERE params_json->>'dogrulama_yayini' = 'acik' AND NOT archived "
            "ORDER BY capacity_kwp DESC LIMIT 1")).first()
        if st is None:
            return {"durum": "kapali"}
        k = s.execute(text(
            "SELECT count(*) AS gun, max(date) AS son,"
            " avg(mape) AS wmape, avg(naive_wmape) AS naif, avg(cliper_wmape) AS siki,"
            " avg(nmae) AS nmae, avg(picp80) AS picp, avg(picp50) AS picp50, "
            f"{_BECERI_SQL.format(ref='naive_wmape', skill='skill_vs_naive', ad='naif')}, "
            f"{_BECERI_SQL.format(ref='cliper_wmape', skill='skill_vs_cliper', ad='siki')} "
            "FROM skill_daily WHERE plant_id=:p AND horizon_bucket='0-24' "
            "AND date >= current_date - :g"), {"p": st.id, "g": PENCERE_GUN}).mappings().first()
        aylar = s.execute(text(
            "SELECT to_char(date_trunc('month', date), 'YYYY-MM') AS ay, count(*) AS gun,"
            " avg(mape) AS wmape, avg(naive_wmape) AS naif, avg(picp80) AS picp "
            "FROM skill_daily WHERE plant_id=:p AND horizon_bucket='0-24' "
            "AND date >= current_date - 120 GROUP BY 1 ORDER BY 1 DESC LIMIT 3"),
            {"p": st.id}).mappings().all()
    if not k or (k["gun"] or 0) < EN_AZ_GUN or k["wmape"] is None:
        return {"durum": "kapali"}   # örneklem cılızsa da dürüstçe kapalı
    kwp = float(st.capacity_kwp)
    sinif = "10 MW üzeri" if kwp >= 10000 else "1–10 MW" if kwp >= 1000 else "1 MW altı"
    return {
        "durum": "acik",
        "santral_etiketi": f"Referans santral · {sinif} · İç Anadolu",
        "pencere_gun": int(k["gun"]), "son_gun": k["son"].isoformat(),
        "wmape_pct": _yuvarla(k["wmape"]), "naif_wmape_pct": _yuvarla(k["naif"]),
        "siki_referans_wmape_pct": _yuvarla(k["siki"]), "nmae_pct": _yuvarla(k["nmae"]),
        "beceri_naif_pct": donem_becerisi(k["naif_model_ortak"], k["naif_ref_ortak"]),
        "beceri_siki_pct": donem_becerisi(k["siki_model_ortak"], k["siki_ref_ortak"]),
        "bant_kapsama_pct": _yuvarla(float(k["picp"]) * 100) if k["picp"] is not None else None,
        "bant_hedef_pct": 80.0,
        "aylar": [{"ay": a["ay"], "gun": int(a["gun"]), "wmape_pct": _yuvarla(a["wmape"]),
                   "naif_wmape_pct": _yuvarla(a["naif"]),
                   "bant_kapsama_pct": _yuvarla(float(a["picp"]) * 100) if a["picp"] is not None else None}
                  for a in aylar],
        "not": "0–24 saat ufku, saatlik karşılaştırma; her gece otomatik hesaplanır, geçmiş değiştirilmez.",
    }
