"""T5-A — Mod A/B/C karşılaştırma altyapısı (SAF; DB yok). Kabul örnekleri tests/data/t5/kabul (sentetik).

Beklenen sayılar 04_beklenen.json'dan (bağımsız elle hesap) okunur; uygulamanın kendi çıktısından kopyalanmaz."""
from __future__ import annotations

import csv
import io
import json

import numpy as np
import pandas as pd
import pytest

from pvquant.services.degerlendirme import model_kiyas as mk
from pvquant.services.degerlendirme import secim as sc
from pvquant.services.degerlendirme import sentetik as sn

KABUL = sn.kabul_dizini()
BEKLENEN = json.loads((KABUL / "04_beklenen.json").read_text(encoding="utf-8"))
KAPSAM = {"tenant_id": "K1", "plant_id": "S1"}


def _asli():
    return sn.kabul_satirlari()


def _ek():
    return sn.kabul_satirlari(ek=True)


def _kiyas(df, kural="golge_kova", **kw):
    sec, rapor = sc.kosu_sec(df, kural, **{**KAPSAM, **kw})
    return mk.kiyasla(sec, 1000.0, tz="UTC", secim_raporu=rapor), sec, rapor


def _esit(gercek: dict, beklenen: dict):
    assert gercek["n"] == beklenen["n"]
    assert gercek["gercek_kw_toplami"] == pytest.approx(beklenen["gercek_kw_toplami"], abs=1e-9)
    for a in ("wmape_pct", "sapma_pct", "rmse_kw"):
        assert gercek[a] == pytest.approx(beklenen[a], abs=5e-7), a


@pytest.mark.parametrize("kural,kova", [("golge_kova", "00-24"), ("ana_karne", "0-24")])
def test_kabul_verisi_uclu_ortak_saatler_ve_beklenen_degerler(kural, kova):
    r, _sec, _ = _kiyas(_asli(), kural)
    u = r["kovalar"][kova]["uclu"]
    assert u["tur"] == "uclu" and u["modlar"] == ["A", "B", "C"] and u["n"] == 3   # 07, 08, 10 UTC
    assert (u["bas"], u["bit"]) == ("2026-12-12T07:00:00+00:00", "2026-12-12T10:00:00+00:00")
    for m in "ABC":
        _esit(u["mod"][m], BEKLENEN[m])
        assert u["mod"][m]["mutlak_hata_kw_toplami"] == pytest.approx({"A": 70.0, "B": 20.0, "C": 30.0}[m])
    # bant kümesi AYRI: 08 UTC'de C'nin üst ucu yok → yalnız 07 ve 10
    assert u["bant"]["n_bant"] == 2 and u["bant"]["dislanan_bant_eksik"] == 1
    for m in "ABC":
        assert u["bant"]["mod"][m]["picp80_pct"] == pytest.approx(BEKLENEN[m]["picp80_pct"])
        assert u["bant"]["mod"][m]["genislik_kw"] == pytest.approx(BEKLENEN[m]["genislik_kw"])
    assert r["kural"] == kural and r["secim"]["kural_aciklamasi"]


def test_gunduz_kesin_buyuk_gercek_20_sifir_ve_eksik_metrige_girmez():
    r, _, _ = _kiyas(_asli())
    u = r["kovalar"]["00-24"]["uclu"]
    assert r["esik"]["gunduz_kw"] == pytest.approx(20.0)
    # 11 UTC (20 kW = eşik, kesin büyük değil) ve 12 UTC (gerçek 0) gündüz dışı; 13 UTC ölçüm yok
    assert u["dislanan"]["gunduz_disi"] == 2 and u["dislanan"]["olcum_eksik"] == 1
    assert u["dislanan"]["tahmin_eksik"] == {"A": 0, "B": 0, "C": 1}   # 09 UTC'de C yok
    assert u["gunduz_saat"] == 4 and u["kapsam_pct"] == pytest.approx(75.0)


def test_ikili_kiyas_kendi_kesisiminde_ab_dort_saat_ve_uclu_diye_sunulmaz():
    r, _, _ = _kiyas(_asli())
    ab = r["kovalar"]["00-24"]["ikili"]["A-B"]
    assert ab["tur"] == "ikili" and ab["n"] == 4 and ab["modlar"] == ["A", "B"]
    # elle: A |hata| 10+20+60+40 = 130, B 0+20+30+0 = 50, gerçek 1000
    assert ab["mod"]["A"]["wmape_pct"] == pytest.approx(13.0) and ab["mod"]["B"]["wmape_pct"] == pytest.approx(5.0)
    assert ab["mod"]["A"]["fark_pt"] == pytest.approx(8.0) and ab["mod"]["B"]["fark_pt"] is None
    assert r["kovalar"]["00-24"]["ikili"]["A-C"]["n"] == 3 and r["kovalar"]["00-24"]["ikili"]["B-C"]["n"] == 3


def test_ek_satirlar_basa_sona_ve_karisik_sirada_ana_sonucu_degistirmez():
    asli, ek = _asli(), _ek()
    temel, sec0, _ = _kiyas(asli)
    rng = np.random.default_rng(20261221)
    diziler = [pd.concat([ek, asli]), pd.concat([asli, ek]), pd.concat([asli.iloc[:7], ek.iloc[:2], asli.iloc[7:], ek.iloc[2:]])]
    diziler += [pd.concat([asli, ek]).iloc[rng.permutation(len(asli) + len(ek))] for _ in range(20)]
    for d in diziler:
        r, sec, rapor = _kiyas(d.reset_index(drop=True))
        assert r["kovalar"] == temel["kovalar"]
        assert sec[["ts_utc", "kova", "mode", "run_id"]].values.tolist() == sec0[["ts_utc", "kova", "mode", "run_id"]].values.tolist()
        assert rapor["dislanan"]["baska_kurulus"] == 1           # K2 satırı sayıldı, karışmadı
        assert rapor["kanal_satir"]["gun_ici"] == 1 and rapor["kanal_satir"]["geriye_donuk"] == 1
    # RC8 gözlemi (03_rc8_gozlem.json): eski işlev aynı satırla %10,0 ↔ %15,71 veriyordu; yeni seçim her iki sırada %10
    g = json.loads((KABUL / "03_rc8_gozlem.json").read_text(encoding="utf-8"))
    assert g["asli_sonra_gec_A_yuzde"] != g["gec_sonra_asli_A_yuzde"]
    assert temel["kovalar"]["00-24"]["uclu"]["mod"]["A"]["wmape_pct"] == pytest.approx(10.0)


def test_gec_kosu_ayri_yayin_ana_kuralda_en_erken_dongu_secilir():
    d = pd.concat([_ek().iloc[[0]], _asli()])
    sec, rapor = sc.kosu_sec(d, "ana_karne", **KAPSAM)
    a07 = sec[(sec["mode"] == "A") & (sec["ts_utc"] == pd.Timestamp("2026-12-12T07:00Z"))]
    assert a07["run_id"].tolist() == ["asli-A"] and a07["p50_kw"].tolist() == [90.0]
    assert rapor["tekrar_grubu"] == 0 and rapor["celiskili"] == []   # farklı döngü tekrar/çelişki değildir


def test_farkli_kurulus_kapsamsiz_girdide_reddedilir_kapsamla_sayilip_atilir():
    d = pd.concat([_asli(), _ek()])
    with pytest.raises(ValueError, match="tek kapsamda"):
        sc.kosu_sec(d, "golge_kova")
    sec, rapor = sc.kosu_sec(d, "golge_kova", tenant_id="K2", plant_id="S1")
    assert sec["run_id"].tolist() == ["k2-B"] and rapor["dislanan"]["baska_kurulus"] == len(d) - 1
    r = mk.kiyasla(sec, 1000.0, tz="UTC", secim_raporu=rapor)
    assert r["kovalar"]["00-24"]["uclu"]["durum"] == "yok" and r["kovalar"]["00-24"]["mevcut_modlar"] == ["B"]


def test_bir_model_tumuyle_yokken_uclu_yok_kazanan_yok_ab_tanisi_korunur():
    d = _asli()
    r, _, rapor = _kiyas(d[d["mode"] != "C"])
    b = r["kovalar"]["00-24"]
    assert b["uclu"]["durum"] == "yok" and "C" in b["uclu"]["neden"] and "en_dusuk_wmape" not in b["uclu"]
    assert b["ikili"]["A-C"]["durum"] == "yok" and b["ikili"]["B-C"]["durum"] == "yok"
    assert b["ikili"]["A-B"]["n"] == 4 and b["ikili"]["A-B"]["en_dusuk_wmape"] == ["B"]
    assert rapor["eksik_mod_saat"]["C"] == 7
    assert r["karar"]["durum"] == "beklemede" and r["karar"]["eslesmis_gun"] == 0
    assert not any(s["kume"] == "uclu" for s in mk.duz_satirlar(r))


def test_basarisiz_geri_dusus_c_talebi_b_sayilir_c_diye_sayilmaz():
    d = _asli()
    c = d[d["mode"] == "C"].copy()
    c["mode"], c["model"], c["geri_dusus"], c["mod_istenen"] = "B", "barhdadi_bennis", "hibrit_artefakt_yok", "C"
    c["p50_kw"] = c["p50_kw"] * 0.0 + 1.0   # düşüş satırı mükemmele yakın olsa da C'ye yazılamaz
    r, sec, rapor = _kiyas(pd.concat([c, d[d["mode"] != "C"]]))
    b = r["kovalar"]["00-24"]
    assert b["mevcut_modlar"] == ["A", "B"] and b["uclu"]["durum"] == "yok"
    assert rapor["c_talebi_b_dususu_satir"] == len(c)
    # aynı döngüde gerçek B koşusu varken düşüş satırı B'nin yerine geçmez (düşüşsüz satır öncelikli) ve çelişki olarak işaretlenir
    b_sec = sec[sec["mode"] == "B"]
    assert set(b_sec["run_id"]) == {"asli-B"} and not b_sec["dusus"].any()
    assert len(rapor["celiskili"]) == int(b_sec["celiskili"].sum()) > 0


def test_tekrarli_satir_ayni_degerse_sonuc_ayni_farkliysa_isaretlenir_ve_kiyasa_girmez():
    d = _asli()
    temel, _, _ = _kiyas(d)
    kopya = d[(d["mode"] == "A")].copy()
    kopya["run_id"] = "kopya-A"
    r, _, rapor = _kiyas(pd.concat([kopya, d]))
    assert r["kovalar"] == temel["kovalar"] and rapor["tekrar_grubu"] == len(kopya) and rapor["celiskili"] == []
    kopya["p50_kw"] = kopya["p50_kw"] + 500.0   # aynı sıralama anahtarında çelişkili değer
    for sira in ([kopya, d], [d, kopya]):
        r2, _, rapor2 = _kiyas(pd.concat(sira))
        assert len(rapor2["celiskili"]) == len(kopya) and {c["mod"] for c in rapor2["celiskili"]} == {"A"}
        b = r2["kovalar"]["00-24"]
        assert b["mevcut_modlar"] == ["B", "C"] and b["uclu"]["durum"] == "yok"   # çelişkili A hiçbir üstünlük üretmez
        assert b["ikili"]["B-C"]["n"] == 3


def test_gerceklesen_celiskisi_saatini_kiyastan_cikarir():
    d = _asli()
    d.loc[(d["mode"] == "A") & (d["ts_utc"] == pd.Timestamp("2026-12-12T07:00Z")), "gercek_kw"] = 999.0
    r, _, rapor = _kiyas(d)
    assert rapor["gercek_celiskili_saat"] == ["2026-12-12T07:00:00+00:00"]
    u = r["kovalar"]["00-24"]["uclu"]
    assert u["n"] == 2 and u["dislanan"]["olcum_celiskili"] == 1


def test_payda_sifir_ise_oran_bos_sayi_uydurulmaz():
    d = _asli()
    d["gercek_kw"] = 0.0
    r, _, _ = _kiyas(d)
    u = r["kovalar"]["00-24"]["uclu"]
    assert u["n"] == 0 and u["kapsam_pct"] is None and u["en_dusuk_wmape"] is None
    assert all(u["mod"][m]["wmape_pct"] is None and u["mod"][m]["sapma_pct"] is None for m in "ABC")
    d["gercek_kw"] = np.nan
    r, _, _ = _kiyas(d)
    assert r["kovalar"]["00-24"]["uclu"]["n"] == 0 and r["kovalar"]["00-24"]["uclu"]["dislanan"]["olcum_eksik"] == 7


def test_secim_gerceklesene_bakmaz_gelecek_olcumu_secimi_degistirmez():
    d = pd.concat([_asli(), _ek()]).reset_index(drop=True)
    sec0, _ = sc.kosu_sec(d, "ana_karne", **KAPSAM)
    d2 = d.copy()
    d2["gercek_kw"] = d2["p50_kw"].where(d2["run_id"] == "gec-A", 0.0)   # ölçüm geç koşuyu «haklı» çıkarsa da seçim değişmez
    sec1, _ = sc.kosu_sec(d2, "ana_karne", **KAPSAM)
    assert sec0[["ts_utc", "kova", "mode", "run_id", "p50_kw"]].equals(sec1[["ts_utc", "kova", "mode", "run_id", "p50_kw"]])


def _program_verisi():
    """Teslim günü 15.12.2026 (İstanbul): kesim 14.12 15:30 TSİ = 12:30 UTC. Üç döngü: 13.12 18Z (erken), 14.12 06Z (kesimden önceki son),
    14.12 12Z (koşu 13:00 UTC = kesimden sonra)."""
    sat = []
    for dongu, run_at, kimlik, ek in (("2026-12-13T18:00Z", "2026-12-13T20:00Z", "erken", 50.0), ("2026-12-14T06:00Z", "2026-12-14T08:00Z", "son", 10.0),
                                      ("2026-12-14T12:00Z", "2026-12-14T13:00Z", "gec", 0.0)):
        for mod, kayma in (("A", 30.0), ("B", 0.0), ("C", -10.0)):
            for h in (7, 8, 9):
                sat.append({"tenant_id": "K1", "plant_id": "S1", "ts_utc": f"2026-12-15T{h:02d}:00Z", "run_at": run_at, "run_id": f"{kimlik}-{mod}",
                            "mode": mod, "etiket": "golge", "model": "m", "meteo_source": "acik-nwp", "nwp_kosu_zamani": dongu,
                            "p50_kw": 300.0 + ek + kayma, "p10_kw": 250.0, "p90_kw": 380.0, "gercek_kw": 300.0})
    return pd.DataFrame(sat)


def test_uc_kural_birbirine_karismaz_program_kesimden_onceki_son_ana_en_erken():
    d = _program_verisi()
    prog, rp = sc.kosu_sec(d, "program", **KAPSAM)
    assert set(prog["run_id"]) == {"son-A", "son-B", "son-C"} and set(prog["kova"]) == {"program"} and rp["dislanan"]["kesimden_sonra"] == 9
    def _k(sec, kova):
        return {(t.hour, r) for t, r in zip(sec[sec["kova"] == kova]["ts_utc"], sec[sec["kova"] == kova]["run_id"])}
    uc = lambda ad, saatler: {(h, f"{ad}-{m}") for h in saatler for m in "ABC"}   # noqa: E731
    ana, _ = sc.kosu_sec(d, "ana_karne", **KAPSAM)
    # karne kovaları sağ kapalı: «son» döngüsünün 07/08 UTC ufku 23/24 sa → 0-24; 09 UTC 25 sa → 24-72 (orada en erken döngü «erken»)
    assert _k(ana, "24-72") == uc("erken", (7, 8, 9)) and _k(ana, "0-24") == uc("son", (7, 8)) | uc("gec", (9,))
    golge, rg = sc.kosu_sec(d, "golge_kova", **KAPSAM)
    # gölge kovaları sol kapalı: «son» 07 UTC 23 sa → 00-24; 08/09 UTC 24/25 sa → 24-48 (orada en erken döngü «erken»)
    assert rg["kural"] == "golge_kova" and _k(golge, "24-48") == uc("erken", (7, 8, 9))
    assert _k(golge, "00-24") == uc("son", (7,)) | uc("gec", (8, 9))
    r = mk.kiyasla(prog, 1000.0, tz="Europe/Istanbul", secim_raporu=rp)
    assert r["kural"] == "program" and r["kovalar"]["program"]["uclu"]["mod"]["B"]["wmape_pct"] == pytest.approx(10.0 / 300.0 * 100.0)
    # kabul verisinin koşusu (11.12 14:00 UTC) teslim günü kesiminden (12:30 UTC) sonradır → program kuralında satır yok, sayı uydurulmaz
    bos, rb = sc.kosu_sec(_asli(), "program", **KAPSAM)
    assert bos.empty and rb["dislanan"]["kesimden_sonra"] == 20
    assert mk.kiyasla(bos, 1000.0, secim_raporu=rb)["kovalar"] == {}


def test_nwp_yayini_kanitsiz_satirlar_ana_kiyasa_girmez_ayri_incelenir():
    d = _asli()
    d.loc[d["mode"] == "C", "nwp_kosu_zamani"] = pd.NaT
    r, _, rapor = _kiyas(d)
    assert rapor["nwp_kanitsiz"]["satir"] == 6 and rapor["nwp_kanitsiz"]["modlar"] == ["C"]
    assert r["kovalar"]["00-24"]["uclu"]["durum"] == "yok"
    ayri, ra = sc.kosu_sec_nwp_kanitsiz(d, "golge_kova", **KAPSAM)
    assert set(ayri["mode"]) == {"C"} and "kanıtsız" in ra["uyari"]


def test_disa_aktarim_ayni_sayilari_tasir_yuvarlama_yalniz_sunumda():
    r, _, _ = _kiyas(_asli())
    duz = mk.duz_satirlar(r)
    okunan = list(csv.DictReader(io.StringIO(mk.csv_disa_aktar(r, hane=7))))
    assert [s["kume"] for s in okunan] == [s["kume"] for s in duz] and list(okunan[0]) == mk.CSV_KOLONLARI
    for o, s in zip(okunan, duz):
        for a in ("wmape_pct", "sapma_pct", "rmse_kw", "picp80_pct"):
            assert float(o[a]) == pytest.approx(s[a], abs=5e-7)
    a_uclu = next(s for s in duz if s["kume"] == "uclu" and s["mod"] == "A")
    assert a_uclu["wmape_pct"] == pytest.approx(10.0) and a_uclu["wmape_pct"] != round(a_uclu["sapma_pct"], 2)
    # sunum yuvarlaması ham sonucu değiştirmez
    assert r["kovalar"]["00-24"]["uclu"]["mod"]["B"]["wmape_pct"] == pytest.approx(20.0 / 700.0 * 100.0, abs=1e-12)


def test_donemler_ve_gun_sayisi_santral_diliminden():
    d = _program_verisi()
    sec, rp = sc.kosu_sec(d, "program", **KAPSAM)
    r = mk.kiyasla(sec, 1000.0, tz="Europe/Istanbul", secim_raporu=rp)
    u = r["kovalar"]["program"]["uclu"]
    assert u["gun"] == 1 and set(u["donemler"]) == {"ilk_yari", "son_yari", "ay_2026-12"}
    assert u["donemler"]["ilk_yari"]["n"] + u["donemler"]["son_yari"]["n"] == u["n"] == 3


def test_sozlesme_sabitleri_mevcut_kurallarla_ayni():
    from pvquant.services import golge_service as gs
    from pvquant.services import karne_kurali as kk
    assert sc.GOLGE_KOVALAR == gs.GOLGE_KOVALAR and mk.GUNDUZ_ORAN == kk.GUNDUZ_ORAN == gs.GUNDUZ_ORAN
    from pvquant.services import golge_meta_service as gm
    assert mk.ASGARI_KARAR_GUN == gm.GOLGE_META_PENCERE_GUN
    with pytest.raises(ValueError):
        sc.kosu_sec(_asli(), "olmayan_kural", **KAPSAM)
