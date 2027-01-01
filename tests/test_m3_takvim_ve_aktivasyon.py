"""M3 (P6-20261222-V2) — Geçici m.39 bitişi 01.01.2029, Geçici m.40 (15 dk DGP) en erken 01.01.2028; otomatik %100 istisna ya da 15 dakikalık geçiş YOK
(MT-301…MT-306). Dayanak: RG 05.12.2026-33451 Md.4 ve Md.5. Girdi sentetik; DB/ağ yok."""
import ast
import json
from datetime import date
from pathlib import Path

import pandas as pd
import pytest

from pvquant.ext.turkiye import dengesizlik as d
from pvquant.ext.turkiye import depolama as dp
from pvquant.ext.turkiye import kunye
from pvquant.ext.turkiye import kural_sicili as ks
from pvquant.ext.turkiye import kurallar as kr
from pvquant.ext.turkiye import takvim as tk
from pvquant.services import kaynak_service

KOK = Path(__file__).resolve().parents[1]


def test_mt301_gecici_m39_notu_2029a_kadar():
    assert kr.gecici_m39_notu(date(2027, 1, 1)) is not None and kr.gecici_m39_notu(date(2028, 12, 31)) is not None
    assert kr.gecici_m39_notu(date(2029, 1, 1)) is None
    assert kr.GECICI_M39_BITIS == date(2029, 1, 1)
    for metin in (kr.GECICI_M39_NOT, kr.GECICI_M39_DIPNOT):
        assert "1.1.2029" in metin and "1.1.2027" not in metin
    assert "33451" in kr.GECICI_M39_NOT


def test_mt302_m39_notu_gorunen_dsgde_esik_kendiliginden_yuz_olmaz():
    """Not görünür (dağıtım/GTŞ DSG'si olabilir) ama motor DSG türünü bilmez: uygulanan eşik genel oran (0,049) kalır."""
    i = pd.DatetimeIndex([pd.Timestamp("2027-06-15 12:00", tz="Europe/Istanbul")]).tz_convert("UTC")
    r = d.dsg_saatlik({"a": pd.Series([100.0], index=i), "b": pd.Series([100.0], index=i)}, {"a": pd.Series([92.0], index=i), "b": pd.Series([108.0], index=i)},
                      pd.Series([2000.0], index=i), pd.Series([2400.0], index=i), yon="acik", segmentler={"a": "lisansli_serbest", "b": "lisansli_serbest"})
    assert kr.gecici_m39_notu(date(2027, 6, 15)) is not None
    assert r["saatlik"].iloc[0]["esik"] == 0.049 and r["uyeler"]["a"].iloc[0]["bireysel"] == pytest.approx(-3.1)   # %100 olsaydı bireysel 0 olurdu
    from pvquant.services import dengesizlik_service as ds
    o = ds.dsg_hesapla_df({a: pd.DataFrame({"ts_utc": i, "gercek_kw": g * 1000.0, "kgup_kw": 100000.0}) for a, g in (("a", 92.0), ("b", 108.0))},
                          pd.DataFrame({"ptf": 2000.0, "smf": 2400.0, "yon": "acik", "kaynak": "epias"}, index=i), segmentler={"a": "lisansli_serbest", "b": "lisansli_serbest"})
    assert o["esik"] == 0.049 and o["gecici_m39"] == kr.GECICI_M39_NOT


def test_mt303_urun_metinlerinde_15dk_icin_2027_kalmadi():
    k = next(x for x in ks.SICIL if x.surum == "dgp-15dk-belirsiz")
    assert k.yururluk_bas == date(2028, 1, 1) and k.dogrulama == "belirsiz" and k.deger is None
    assert "1.1.2028 tarihinden önce başlatılmaz; bu tarih başlangıç ilanı değildir" in k.gerekce
    assert dp.SMF_COZUNURLUK["gecis_hukuki"] == "2028-01-01" and dp.SMF_COZUNURLUK["kesinlik"] == "belirsiz" and "en erken 1.1.2028" in dp.SMF_COZUNURLUK["etiket"]
    m40 = next(x for x in kaynak_service.MEVZUAT if x["ad"] == "DUY geçici m.40")
    assert "en erken 1.1.2028" in m40["kunye"] and "1.1.2028 tarihinden önce başlatılmaz" in m40["not"] and "1.1.2027" not in m40["kunye"] + m40["not"]
    assert "1.1.2028'den önce başlatılmaz" in ks.BELIRSIZ_2027_GEREKCE
    # kaynak ağacı: 15 dakikalık DGP/uzlaştırma ile aynı cümlede «1.1.2027» / «1/1/2027» kalmadı
    kalan = []
    for p in sorted((KOK / "src/pvquant").rglob("*.py")) + sorted((KOK / "web/src").rglob("*.ts*")):
        for no, satir in enumerate(p.read_text(encoding="utf-8").split("\n"), 1):
            for cumle in satir.replace(";", ".").split(". "):
                if ("15 dak" in cumle or "15 dk" in cumle) and ("DGP" in cumle or "uzlaştırma" in cumle) and any(t in cumle for t in ("1.1.2027", "1/1/2027", "2027-01-01", "1 Ocak 2027")):
                    if "m.110" in cumle and "KÜPST 15 dk" in cumle:   # RG 32789 Md.13'ün 1.1.2027 metninin TARİFİ (KÜPST «ç» bazı) — 15 dk DGP başlangıç tarihi değil
                        continue
                    kalan.append(f"{p.relative_to(KOK)}:{no}: {cumle.strip()[:160]}")
    assert not kalan, "\n".join(kalan)


def test_mt304_sistem_saati_2028e_gelince_hesap_degismez(monkeypatch):
    """Aynı girdi, sistem saati 31.12.2027 ve 01.01.2028: saat adımı, EDT ve KÜPST aynı; 15 dakikalık uzlaştırma çağrılmaz."""
    from pvquant.ext.tahmin import alt_saatlik
    cagri = []
    monkeypatch.setattr(alt_saatlik, "uzlastirma_15dk", lambda *a, **k: cagri.append(1) or (_ for _ in ()).throw(AssertionError("15 dk uzlaştırma üretim yolundan çağrıldı")))
    idx = pd.date_range(pd.Timestamp("2027-12-31 22:00", tz="Europe/Istanbul"), periods=4, freq="h").tz_convert("UTC")   # iki saat 2027, iki saat 2028
    K = pd.Series(10.0, index=idx); G = pd.Series([9.0, 11.0, 9.0, 11.0], index=idx); P = pd.Series(2000.0, index=idx); S = pd.Series(2400.0, index=idx)
    sonuclar = []
    for simdi in ("2027-12-31 12:00", "2028-01-01 12:00"):
        gercek = pd.Timestamp.now
        monkeypatch.setattr(pd.Timestamp, "now", classmethod(lambda cls, tz=None, _s=simdi: pd.Timestamp(_s, tz=tz or "UTC")))
        try:
            s = d.saatlik(K, G, P, S, yon="acik", segment="lisansli_serbest")
        finally:
            monkeypatch.setattr(pd.Timestamp, "now", gercek)
        sonuclar.append(s)
    a, b = sonuclar
    assert len(a) == len(b) == 4 and list(a.index) == list(b.index) == list(idx)   # saat adımı aynı (çeyreğe bölünme yok)
    for kol in ("edt_neg", "edt_poz", "kupst", "kupsm", "kural_surumu", "p_neg", "p_poz"):
        assert list(a[kol]) == list(b[kol]), kol
    # 2027 ve 2028 saatleri aynı kuralı alır: 2028 için ayrı (15 dk) kural yok
    assert a["kural_surumu"].nunique() == 1 and kr.kural(date(2027, 12, 31), "lisansli_serbest").surum_tam == kr.kural(date(2028, 1, 1), "lisansli_serbest").surum_tam
    assert not cagri


def test_mt304_uretim_yolu_15dk_uzlastirmayi_ice_aktarmaz():
    """`alt_saatlik.uzlastirma_15dk` çağıranları: hesap motoru, servisler ve zamanlanmış işler arasında yok (yalnız kendi modülü ve testler)."""
    cagiranlar = []
    for p in sorted((KOK / "src/pvquant").rglob("*.py")) + sorted((KOK / "apps").rglob("*.py")):
        if p.name == "alt_saatlik.py":
            continue
        for n in ast.walk(ast.parse(p.read_text(encoding="utf-8"))):
            if (isinstance(n, ast.Attribute) and n.attr == "uzlastirma_15dk") or (isinstance(n, ast.Name) and n.id == "uzlastirma_15dk") or (isinstance(n, ast.alias) and n.name == "uzlastirma_15dk"):
                cagiranlar.append(str(p.relative_to(KOK)))
    assert cagiranlar == [], cagiranlar


def test_mt305_takvim_olaylari():
    o = {x["kod"]: x for x in tk.sabit_tarihler(date(2026, 12, 22))}
    assert o["dsg_2027_orani"]["tarih"] == "2027-01-01" and "15046" in o["dsg_2027_orani"]["kaynak"] and "%4,9" in o["dsg_2027_orani"]["ad"]
    assert o["gecici_m39_bitis"]["tarih"] == "2029-01-01" == kr.GECICI_M39_BITIS.isoformat()
    assert o["m110_2027"]["tarih"] == "2027-01-01"
    m = o["m110_2027"]
    assert "15 dk DGP" not in m["ad"] and "DGP 15 dk" not in m["not"] and "en erken 1.1.2028" in m["not"]
    # geçmiş tarihli olay Yaklaşan listesinde görünmez: eski 1.12.2026 «son gün» olayı 22.12.2026'da artık yok, yerine 1.1.2027 yürürlük olayı var
    y = {x["kod"]: x for x in tk.yaklasan(date(2026, 12, 22), {}, "lisansli_serbest", 30)}
    assert y["dsg_2027_orani"]["tarih"] == "2027-01-01" and y["dsg_2027_orani"]["kalan_gun"] == 10 and "gecici_m39_bitis" not in y


def test_mt306_duy_kunyesi_ve_bloklar():
    assert "05.12.2026-33451" in kunye.kunye("DUY") and kunye.kunye("DUY").endswith("21.10.2026-33407, 05.12.2026-33451")
    env = json.loads((KOK / "tests/data/kunye_envanteri.json").read_text(encoding="utf-8"))
    assert env["33451"] == "05.12.2026" and "33451" in kunye.rg_sayilari()
    duy_bloklu = [p for p in (KOK / "src/pvquant").rglob("*.py") if "DAYANAK_KUNYELERI = (" in p.read_text(encoding="utf-8") and "Dengeleme ve Uzlaştırma Yönetmeliği" in p.read_text(encoding="utf-8")]
    assert len(duy_bloklu) >= 16
    for p in duy_bloklu:
        assert "21.10.2026-33407, 05.12.2026-33451" in p.read_text(encoding="utf-8"), p.name
    assert tk._olay("x", "X", date(2027, 1, 1), kaynak="DUY Geçici m.39", kaynak_turu="mevzuat")["dayanak"][0].endswith("05.12.2026-33451")


def test_mt601_m3_sicil_surumu():
    assert ks.SURUM == "2026-12-31-K15201" and ks.sicil_sha16() not in ("5d38266c1be520fa", "0d8f15d9073d99a9", "d00970ac9a65fe11") and len(ks.SICIL) == 72
