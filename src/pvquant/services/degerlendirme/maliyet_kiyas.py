"""T5-B — F4b finansal model kıyası: aynı dönemde her modelin ÖNERDİĞİ program uygulansaydı doğacak maliyet, MEVCUT ürün motoruyla
(`dengesizlik_service.saatlik_hesap` → `ext/turkiye/dengesizlik.saatlik`). Formül, işaret, birim ve toplam tanımı motorundur; burada
yeniden yazılmaz ve değiştirilmez: saatlik gider = motorun `dengesizlik_maliyeti` (EDT kaybı) + `kupst` sütunları, bir kez.

İzolasyon: model başına YALNIZ programa bağlı girdi (`kgup_kw`) değişir; ölçüm (sayaç/SCADA seçimi), fiyat, yön, rejim, segment,
pozisyon, arıza sayısı, istisna ve kural sürümü sabittir. Model senaryosunda bildirilen KGÜP motora VERİLMEZ (verilseydi üç modelin
programı aynı olur, yapay eşitlik doğardı); gerçek bildirilen program AYRI referanstır (0 MWh geçerli bildirimdir).

Finansal ortak saatler program teslim kesiminden seçilmiş koşulardan (secim.kosu_sec kural=program) gelir; A paketinin GÜNDÜZ
filtresi buraya taşınmaz — gece ve geçerli sıfır saatleri motorun kuralıyla hesaba girer. Eksik fiyat, eksik yön, bilinmeyen kural
ve eksik program sebepleriyle AYRI sayılır; kuralı olmayan yıl (belirsiz_2027) önceki yılla doldurulmaz, kıyas dışında kalır.

Gösterim: gider pozitif. B'ye göre fark = B maliyeti − aday maliyeti; pozitif = adayın senaryo maliyeti daha düşük. Sonuçlar
varsayımsal senaryodur — resmî uzlaştırma ya da kesin kazanım DEĞİLDİR."""
from __future__ import annotations

from itertools import combinations

import numpy as np
import pandas as pd

from pvquant.services.degerlendirme.ortak import oran_pct, sayi
from pvquant.zaman import PIYASA_TZ

ASGARI_KARAR_GUN = 30   # model_kiyas.ASGARI_KARAR_GUN ile aynı (mevcut gölge protokolü; yeni eşik değil)
UYARI = ("Varsayımsal senaryo: her modelin önerdiği program uygulansaydı mevcut kural motorunun hesapladığı dengesizlik (EDT) kaybı ve KÜPST. "
         "Resmî uzlaştırma, fatura ya da kesin kazanım değildir.")
FARK_TANIMI = "B'ye göre fark = B maliyeti − aday maliyeti (gider pozitif); pozitif = adayın senaryo maliyeti daha düşük"
DISLAMA_NEDENLERI = ("olcum_eksik", "program_eksik", "fiyat_eksik", "yon_eksik", "kural_bilinmiyor")


def _kume_toplami(tablo: pd.DataFrame, kume: tuple, referans: str, gerceklesen_mwh: pd.Series | None) -> dict:
    ortak = tablo[list(kume)].notna().all(axis=1)
    alt = tablo.loc[ortak, list(kume)]
    mwh = None if gerceklesen_mwh is None else float(pd.to_numeric(gerceklesen_mwh.reindex(alt.index), errors="coerce").sum())
    out = {"modlar": list(kume), "saat": len(alt), "karsilastirilabilir_mwh": mwh, "mod": {}, "bas": alt.index.min().isoformat() if len(alt) else None,
           "bit": alt.index.max().isoformat() if len(alt) else None}
    ref = float(alt[referans].sum()) if (referans in kume and len(alt)) else None
    for m in kume:
        t = float(alt[m].sum()) if len(alt) else None
        out["mod"][m] = {"tl": t, "tl_mwh": (None if t is None or not mwh else t / mwh),
                         "fark_tl": (None if (ref is None or t is None or m == referans) else ref - t)}
    out["referans_mod"] = referans if referans in kume else None
    return out


def maliyet_topla(saatlik_tl: pd.DataFrame, referans: str = "B", gerceklesen_mwh: pd.Series | None = None) -> dict:
    """SAF toplama katmanı. `saatlik_tl`: indeks hedef saat (UTC), sütun mod, hücre pozitif gider (TL); boş hücre = hesaplanamadı.
    Üçlü küme tüm modların dolu olduğu saatlerde, ikili kümeler her çiftin KENDİ dolu saatlerinde. Sıfır geçerlidir (boş değildir)."""
    t = saatlik_tl.apply(pd.to_numeric, errors="coerce").astype(float).sort_index()
    modlar = [m for m in t.columns]
    var = [m for m in modlar if t[m].notna().any()]
    out = {"fark_tanimi": FARK_TANIMI, "mevcut_modlar": var, "ikili": {}, "uclu": None}
    if len(var) == len(modlar) and len(modlar) >= 3:
        out["uclu"] = {**_kume_toplami(t, tuple(modlar), referans, gerceklesen_mwh), "tur": "uclu"}
    else:
        out["uclu"] = {"durum": "yok", "tur": "uclu", "neden": (f"{', '.join(m for m in modlar if m not in var)} için maliyet hesaplanamadı; ikili sonuçlar üçlü değildir"
                                                              if len(modlar) >= 3 else "üçten az model")}
    for a, b in combinations(modlar, 2):
        ad = f"{a}-{b}"
        if a in var and b in var:
            out["ikili"][ad] = {**_kume_toplami(t, (a, b), referans if referans in (a, b) else a, gerceklesen_mwh), "tur": "ikili"}
        else:
            out["ikili"][ad] = {"durum": "yok", "tur": "ikili", "neden": f"{', '.join(m for m in (a, b) if m not in var)} için maliyet hesaplanamadı"}
    return out


def _motor(program_kw: pd.Series | None, gercek_kw: pd.Series, fiyat: pd.DataFrame, ortam: dict, bildirilen_mwh: pd.Series | None = None):
    """Tek senaryo için ürün motoru çağrısı; yalnız program değişir. Döner (pv | None)."""
    from pvquant.services import dengesizlik_service as ds
    idx = gercek_kw.index
    df = pd.DataFrame({"ts_utc": idx, "gercek_kw": gercek_kw.values,
                       "kgup_kw": (program_kw.reindex(idx).values if program_kw is not None else np.full(len(idx), np.nan)), "naif_kw": np.nan})
    if ortam.get("cekis_kw") is not None:
        df["cekis_kw"] = pd.Series(ortam["cekis_kw"]).reindex(idx).values
    pv, _fo, _x, _an = ds.saatlik_hesap(df, fiyat, ortam.get("kat"), ortam.get("segment"), int(ortam.get("ariza_sayisi") or 0), bool(ortam.get("luy_istisna")),
                                        bildirilen_mwh, ortam.get("pozisyon"))
    return pv


def _saatlik_gider(pv: pd.DataFrame | None, idx: pd.DatetimeIndex, kupst_uygulanir: bool) -> tuple[pd.Series, pd.Series, pd.Series, pd.Series]:
    """Motor çıktısından saatlik (toplam, edt, kupst) gider ve durum. Toplam = motorun iki kalemi, bir kez; KÜPST segmentte uygulanmıyorsa 0.
    belirsiz_2027 saatleri «kural bilinmiyor» sayılır (önceki yılın kuralı gelecek yıla taşınmaz)."""
    bos = pd.Series(np.nan, index=idx)
    if pv is None or pv.empty:
        return bos, bos.copy(), bos.copy(), pd.Series("program_eksik", index=idx, dtype=object)
    p = pv.reindex(idx)
    edt = pd.to_numeric(p["dengesizlik_maliyeti"], errors="coerce").astype(float)
    kupst = pd.to_numeric(p["kupst"], errors="coerce").astype(float) if kupst_uygulanir else pd.Series(0.0, index=idx).where(edt.notna())
    durum = p["durum"].astype(object).where(p["durum"].notna(), "program_eksik")
    belirsiz = p["belirsiz_2027"].fillna(False).astype(bool)
    durum = durum.where(~belirsiz, "kural_bilinmiyor")
    durum = durum.where(~((durum == "kupst_hesaplanamaz") & kupst_uygulanir), "kural_bilinmiyor")
    durum = durum.where(~((durum == "kupst_hesaplanamaz") & (not kupst_uygulanir)), "ok")
    toplam = (edt + kupst).where(durum == "ok")
    return toplam, edt.where(durum == "ok"), kupst.where(durum == "ok"), durum


def program_maliyetleri(programlar: dict, gercek_kw: pd.Series, fiyat: pd.DataFrame, *, kat=None, segment: str | None = None, ariza_sayisi: int = 0,
                        luy_istisna: bool = False, pozisyon: dict | None = None, cekis_kw: pd.Series | None = None,
                        bildirilen_mwh: pd.Series | None = None, referans: str = "B", tz: str = PIYASA_TZ, kunye: dict | None = None) -> dict:
    """Her modelin programı için mevcut motorla saatlik gider + ortak saatlerde toplama. `programlar`: {mod: kW serisi (UTC saat indeksli)};
    `gercek_kw`: uzlaştırmaya esas üretim (kW; 1 saatlik aralık = kWh). Gündüz filtresi YOK: gece ve geçerli sıfırlar motorun kuralıyla."""
    from pvquant.services import finansal_etki_service as fe
    g = pd.to_numeric(gercek_kw, errors="coerce").astype(float).sort_index()
    idx = pd.DatetimeIndex(g.index)
    ortam = {"kat": kat, "segment": segment, "ariza_sayisi": ariza_sayisi, "luy_istisna": luy_istisna, "pozisyon": pozisyon, "cekis_kw": cekis_kw}
    kupst_var = fe.kupst_uygulanir(segment)
    f = fiyat.reindex(idx)
    fiyat_eksik = f["ptf"].isna() | f["smf"].isna()
    modlar = list(programlar)
    toplam, edt, kupst, neden = {}, {}, {}, {}
    for m in modlar:
        prog = pd.to_numeric(pd.Series(programlar[m]), errors="coerce").astype(float)
        pv = _motor(prog, g, fiyat, ortam)
        toplam[m], edt[m], kupst[m], durum = _saatlik_gider(pv, idx, kupst_var)
        n = pd.Series("ok", index=idx, dtype=object)
        n[durum == "kural_bilinmiyor"] = "kural_bilinmiyor"
        n[durum == "yon_eksik"] = "yon_eksik"
        n[fiyat_eksik.values] = "fiyat_eksik"
        n[prog.reindex(idx).isna().values] = "program_eksik"
        n[g.isna().values] = "olcum_eksik"
        n[(n == "ok") & toplam[m].isna()] = "program_eksik"
        neden[m] = n
        toplam[m] = toplam[m].where(n == "ok")
    tablo = pd.DataFrame(toplam, index=idx)
    mwh = g / 1000.0
    ozet = maliyet_topla(tablo, referans, mwh)
    for kume in [ozet["uclu"], *ozet["ikili"].values()]:
        if kume.get("durum") == "yok":
            continue
        ort = tablo[kume["modlar"]].notna().all(axis=1)
        gunler = pd.Index(idx[ort.values].tz_convert(tz).date).nunique() if ort.any() else 0
        kume["gun"] = int(gunler)
        for m in kume["modlar"]:
            kume["mod"][m].update(edt_tl=float(edt[m][ort.values].sum()), kupst_tl=float(kupst[m][ort.values].sum()),
                                  program_mwh=float(pd.to_numeric(pd.Series(programlar[m]), errors="coerce").reindex(idx)[ort.values].sum() / 1000.0),
                                  mutlak_sapma_mwh=float((pd.to_numeric(pd.Series(programlar[m]), errors="coerce").reindex(idx)[ort.values] - g[ort.values]).abs().sum() / 1000.0))
            kume["mod"][m]["wmape_pct"] = oran_pct(kume["mod"][m]["mutlak_sapma_mwh"], kume["karsilastirilabilir_mwh"])
    ozet["dislanan"] = {m: {k: int((neden[m] == k).sum()) for k in DISLAMA_NEDENLERI} for m in modlar}
    ozet["kupst"] = "uygulanir" if kupst_var else "bu segmentte uygulanmaz (0)"
    ozet["saat"] = len(idx)
    # gerçek bildirilen program: AYRI referans (model senaryosuna karışmaz); 0 MWh geçerli bildirimdir
    ozet["bildirilen_referans"] = None
    if bildirilen_mwh is not None and len(bildirilen_mwh):
        b = pd.to_numeric(bildirilen_mwh, errors="coerce").astype(float)
        pv_b = _motor(None, g, fiyat, ortam, bildirilen_mwh=b)
        tb, eb, kb, _d = _saatlik_gider(pv_b, idx, kupst_var)
        dolu = tb.notna() & b.reindex(idx).notna().values
        u = ozet["uclu"] if ozet["uclu"].get("durum") != "yok" else None
        ort = (tablo[u["modlar"]].notna().all(axis=1) & dolu) if u else None
        ozet["bildirilen_referans"] = {
            "saat": int(dolu.sum()), "sifir_bildirim_saat": int((b.reindex(idx)[dolu.values] == 0).sum()), "tl": sayi(tb[dolu.values].sum()) if dolu.any() else None,
            "edt_tl": sayi(eb[dolu.values].sum()) if dolu.any() else None, "kupst_tl": sayi(kb[dolu.values].sum()) if dolu.any() else None,
            "mwh": sayi(mwh[dolu.values].sum()) if dolu.any() else None,
            "ortak_saat_modellerle": (None if ort is None else int(ort.sum())),
            "ortak_saatte_tl": (None if ort is None or not ort.any() else {"bildirilen": float(tb[ort.values].sum()), **{m: float(tablo[m][ort.values].sum()) for m in u["modlar"]}}),
            "not": "gerçekte bildirilen KGÜP'ün aynı motorla hesabı; model senaryolarından ayrı referanstır"}
    # T5-Ek1 (21.12.2026, bağımsız inceleme): karar gün sayısı bütün kümelerin EN ÇOĞU değil, ÜÇLÜ kümenin (A, B ve C'nin fiyatı, programı,
    # ölçümü ve kuralı ortak geçerli saatlerinin ait olduğu günler) kendi sayısıdır. Eski ifade A/B 30 günken üçlü 0 günde bile «değerlendirilebilir»
    # diyordu. Üçlü yoksa 0 gün ve beklemede. Her küme (ikililer dâhil) kendi süresiyle ayrıca karar taşır; A/B tanısı korunur.
    for kume in [ozet["uclu"], *ozet["ikili"].values()]:
        if kume.get("durum") != "yok":
            kume["karar"] = {"durum": "beklemede" if int(kume.get("gun") or 0) < ASGARI_KARAR_GUN else "degerlendirilebilir",
                             "gun": int(kume.get("gun") or 0), "asgari_gun": ASGARI_KARAR_GUN}
    uclu_gun = int(ozet["uclu"].get("gun") or 0) if ozet["uclu"].get("durum") != "yok" else 0
    ozet["karar"] = {"durum": "beklemede" if uclu_gun < ASGARI_KARAR_GUN else "degerlendirilebilir", "eslesmis_gun": uclu_gun, "asgari_gun": ASGARI_KARAR_GUN,
                     "kapsam": "uclu", "ikili_gun": {ad: int(k.get("gun") or 0) for ad, k in ozet["ikili"].items() if k.get("durum") != "yok"},
                     "not": "Karar yalnız üç modun ortak geçerli saatlerinin günlerini sayar; ikili kümeler kendi gün sayısıyla ayrı raporlanır. "
                            "Gerçek eşleşmiş gölge gözlemi 30 günden azsa karar beklemede kalır; 30 gün tek başına izin vermez."}
    ozet["uyari"] = UYARI
    ozet["kunye"] = kunye
    ozet["saatlik_tl"] = tablo
    return ozet


def sunum(ozet: dict) -> dict:
    """JSON'a uygun kopya: saatlik tablo ISO damgalı satır listesine çevrilir (boş = None)."""
    out = {k: v for k, v in ozet.items() if k != "saatlik_tl"}
    t = ozet.get("saatlik_tl")
    if t is not None:
        out["saatlik_tl"] = [{"ts_utc": ts.isoformat(), **{m: sayi(v) for m, v in r.items()}} for ts, r in t.iterrows()]
    return out


def maliyet_kiyas(tenant_id, plant: dict, bas, bit, *, kanal: str = "golge", veri_turu: str = "ileriye_donuk") -> dict:
    """DB (salt okunur): arşivlenmiş gölge koşularından program kuralıyla (D-1 kesimi öncesi son döngü) mod başına program; ölçüm, fiyat,
    katsayı, segment, pozisyon ürünün KENDİ girdi toplayıcısından (`dengesizlik_service._girdiler`) — üç modelde aynı. Yazma yok."""
    from pvquant.services import dengesizlik_service as ds
    from pvquant.services.degerlendirme import model_kiyas as mk
    from pvquant.services.degerlendirme import secim as sc
    from pvquant.services.degerlendirme.ortak import kunye as _kunye
    from pvquant.zaman import santral_tz
    from pvquant.zaman import utc
    bas, bit = utc(bas), utc(bit)
    ham = mk.yukle(tenant_id, plant["id"], bas, bit)
    sec, rapor = sc.kosu_sec(ham, "program", kanal=kanal, tenant_id=tenant_id, plant_id=plant["id"])
    programlar = {m: sec[sec["mode"] == m].set_index("ts_utc")["p50_kw"].sort_index() for m in sc.MODLAR}
    son = ds._program_ham(tenant_id, plant["id"], 1)
    gun = 1 if son.empty else max(int(np.ceil((utc(son["ts_utc"].max()) - bas).total_seconds() / 86400.0)) + 1, 1)
    g = ds._girdiler(tenant_id, plant, gun)
    df = g["df"].copy()
    df["ts_utc"] = pd.to_datetime(df["ts_utc"], utc=True)
    df = df[(df["ts_utc"] >= bas) & (df["ts_utc"] < bit)]
    gercek = df.set_index("ts_utc")["gercek_kw"].astype(float)
    cekis = df.set_index("ts_utc")["cekis_kw"] if "cekis_kw" in df.columns and df["cekis_kw"].notna().any() else None
    k = _kunye(tenant_id=tenant_id, plant_id=plant["id"], veri_turu=veri_turu, hedef_bas=bas, hedef_bit=bit, saat_dilimi=santral_tz(plant),
               kaynak="forecast_runs (gölge, program kuralı) + dengesizlik_service girdileri (ölçüm, fiyat, kural)",
               ek={"secim": rapor, "uretim_secimi": g["uretim"], "segment": g["segment"], "kesim_kurali": "D-1 KGÜP kesimi (pvquant.zaman.program_kesimi)"})
    out = program_maliyetleri(programlar, gercek, g["fiyat"], kat=g["kat"], segment=g["segment"], ariza_sayisi=g["ariza_sayisi"], luy_istisna=g["luy_istisna"],
                              pozisyon=g["pozisyon"], cekis_kw=cekis, bildirilen_mwh=g["bildirilen_mwh"], tz=PIYASA_TZ, kunye=k)
    return out
