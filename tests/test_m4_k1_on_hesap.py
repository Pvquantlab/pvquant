"""K-1 (P6-20261222-V2, M4b) — «Ön hesap — kurum teyidi bekliyor»: teyitsiz 2027 enerji dengesizlik tutarının sunum ve kullanım kuralı (ON-01…ON-06; saf).

Mevcut sayısal yöntem korunur (aynı çekirdek, aynı saatlik tutar); 2027 teslim saatlerinin tutarı etiketle ve makinece okunur durumla AYRI taşınır,
kesin toplama / kapanışa / uyarı eşiğine girmez. Bu testler formül SEÇMEZ. Veri sentetiktir; DB gerekmez (DB ve HTTP: tests/test_db_m4_k1.py)."""
from __future__ import annotations

import inspect
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from pvquant.ext.platform import finans as fn
from pvquant.ext.platform import portfoy_finans as pf
from pvquant.ext.turkiye import dengesizlik as d
from pvquant.ext.turkiye import kurallar as kr
from pvquant.ext.turkiye import on_hesap as oh
from pvquant.services import alarm_service
from pvquant.services import dengesizlik_service as ds
from pvquant.services import finansal_etki_service as fe
from pvquant.services import finansal_risk_service as frs
from pvquant.services import portfoy_dsg_service as sd
from pvquant.services import portfoy_finans_service as pfs
from pvquant.services import portfoy_varlik_service as pv

KOK = Path(__file__).resolve().parents[1]
TZ = "Europe/Istanbul"
ETIKET = "Ön hesap — kurum teyidi bekliyor"


def _idx(bas: str, saat: int) -> pd.DatetimeIndex:
    return pd.date_range(pd.Timestamp(bas, tz=TZ), periods=saat, freq="h").tz_convert("UTC")


def _df(idx, carpan=0.93, sapmasiz=False):
    h = np.arange(len(idx)) % 24
    k = 10.0 + (h % 5)
    g = k.copy() if sapmasiz else k * carpan + ((h % 3) - 1) * 0.4
    return pd.DataFrame({"ts_utc": idx, "gercek_kw": g * 1000.0, "kgup_kw": k * 1000.0, "naif_kw": np.nan})


def _fiyat(idx, yon="acik"):
    return pd.DataFrame({"ptf": 2500.0, "smf": 2650.0, "yon": yon, "kaynak": "epias"}, index=idx)


def _g(idx, **ek):
    return {"df": _df(idx, **{k: v for k, v in ek.items() if k in ("carpan", "sapmasiz")}).set_index("ts_utc"), "fiyat": ek.get("fiyat", _fiyat(idx)), "kat": d.Katsayilar(),
            "segment": "lisansli_serbest", "ariza_sayisi": 0, "luy_istisna": False, "bildirilen": None, "pozisyon": None}


def _uz(idx, bit: date, **ek):
    pv_, fo = fe.saatlik(_g(idx, **ek))
    return pv_, fo, fe.uzlastirma_bilesenleri_saf({"bit": bit, "tz": TZ}, idx, pv_, fo, {"segment": "lisansli_serbest", "santral_tasir": True}, d.Katsayilar(), False)


def _kod(uz):
    return {b["kod"]: b for b in uz["bilesenler"]}


# ------------------------------------------------------------------------------------------------------------ sözleşme
def test_etiket_ve_durum_sozlesmesi():
    assert oh.ETIKET == ETIKET and oh.DURUM == "on_hesap" and ETIKET in oh.AD_BILESEN
    s = oh.durum(date(2027, 1, 1), date(2027, 1, 3), 72, tutar_tl=-5.0)
    assert s["durum"] == "on_hesap" and s["etiket"] == ETIKET and s["kesin_kullanim"] is False and s["belirsiz_2027"] is True
    assert s["donem"] == {"bas": "2027-01-01", "bit": "2027-01-03"} and s["saat"] == 72 and s["tutar_tl"] == -5.0
    assert "2026 dengesizlik formülü" in s["formul_dayanagi"] and "DUY m.110" in s["formul_dayanagi"] and "kurum teyidi" in s["formul_dayanagi"]
    assert oh.donem_araligi(date(2026, 12, 28), date(2027, 1, 4)) == (date(2027, 1, 1), date(2027, 1, 3))   # yalnız ilgili alt dönem (ON-04)
    assert oh.donem_araligi(date(2026, 12, 1), date(2027, 1, 1)) is None and oh.donem_durumu(date(2026, 1, 1), date(2026, 12, 31)) is None
    assert oh.donem_araligi(date(2027, 2, 1), date(2027, 3, 1)) == (date(2027, 2, 1), date(2027, 2, 28))
    # modül formül seçmez / hesaplamaz: karşılaştırma modülünü ve dengesizlik çekirdeğini içe aktarmaz
    kaynak = inspect.getsource(oh)
    assert "edt_2027_karsilastirma" not in kaynak.split('"""', 2)[2] and "import dengesizlik" not in kaynak and "dengesizlik as" not in kaynak


# ------------------------------------------------------------------------------------------------------------ ON-01
def test_on01_yil_siniri_saat_saat():
    """TSİ 31.12.2026 23.00 ve 01.01.2027 00.00: ilk saatin tutarı ve etiketi (kesin) korunur; ikinci saatte mevcut EDT yöntemi korunur, yalnız ön hesap diye ayrılır."""
    idx = _idx("2026-12-31 22:00", 4)   # 22, 23 | 00, 01
    g = _g(idx)
    ham, _, _, _ = ds.saatlik_hesap(g["df"].rename_axis("ts_utc").reset_index(), g["fiyat"], g["kat"], g["segment"], 0, False, None, None)
    ayri, fo = fe.saatlik(g)
    son26, ilk27 = idx[1], idx[2]
    assert ayri.loc[son26, "edt_net"] == ham.loc[son26, "edt_net"] and not bool(ayri.loc[son26, "on_hesap"])          # 23.00: kesin, tutar aynı
    assert np.isnan(ayri.loc[ilk27, "edt_net"]) and bool(ayri.loc[ilk27, "on_hesap"])                                 # 00.00: kesin sütunda YOK (0 değil)
    assert ayri.loc[ilk27, "edt_net_on_hesap"] == ham.loc[ilk27, "edt_net"]                                           # mevcut yöntemin tutarı aynen, ayrı sütunda
    for s in oh.EDT_SUTUNLARI:
        assert ayri.loc[ilk27, s + "_on_hesap"] == ham.loc[ilk27, s] and np.isnan(ayri.loc[son26, s + "_on_hesap"])
    for s in ("kupst", "kupsm", "ptf", "smf", "p_neg", "p_poz", "sapma", "kural_surumu", "kural_surumu_tam", "durum"):   # KÜPST, fiyat, miktar, kimlik: dokunulmaz
        assert list(ayri[s].astype(str)) == list(ham[s].astype(str))
    assert fo["on_hesap"]["donem"] == {"bas": "2027-01-01", "bit": "2027-01-01"} and fo["on_hesap"]["saat"] == 2 and fo["kapsam"]["on_hesap"] == 2
    # eşik ile formülün teyit durumu AYRI: 2027 DSG eşiği teyitli (%4,9, Karar 15046), formül teyitsiz
    k27 = kr.kural(date(2027, 1, 1))
    assert k27.dsg_esik == 0.049 and "15046" in k27.dsg_dayanak and k27.belirsiz_2027 is True
    from pvquant.services import portfoy_alan_service as pa
    sat = pa._kural_satirlari({"esik": 0.049, "esik_kaynak": k27.dsg_dayanak, "belirsiz_2027": True}, "dsg", {})
    assert [(x["kod"], x["belirsiz_2027"]) for x in sat] == [("dsg.esik", False), ("edt.formul_2027", True)]


def test_on01_2027_saati_yoksa_cerceve_aynen():
    idx = _idx("2026-12-30", 24)
    g = _g(idx)
    ham, _, _, _ = ds.saatlik_hesap(g["df"].rename_axis("ts_utc").reset_index(), g["fiyat"], g["kat"], g["segment"], 0, False, None, None)
    ayri, fo = fe.saatlik(g)
    assert list(ayri.columns) == list(ham.columns) and "on_hesap" not in ayri.columns and "on_hesap" not in fo and "on_hesap" not in fo["kapsam"]
    pd.testing.assert_frame_equal(ayri, ham)


# ------------------------------------------------------------------------------------------------------------ ON-02 / ON-03 / ON-04 (tek santral)
def test_on02_on04_karisik_donem_ayrik_bilesen_etiket_ve_durum():
    idx = _idx("2026-12-31", 48)
    pv_, fo, uz = _uz(idx, date(2027, 1, 2))
    k = _kod(uz)
    on = k["dengesizlik_on_hesap"]
    assert ETIKET in on["ad"] and on["toplanir"] is False and on["nitelik"] == "senaryo" and on["tutar_tl"] is not None      # tutarın yanında etiket; toplanmaz
    assert on["kapsam_saat"] == 24 and on["gereken_saat"] == 24 and any("kullanılmaz" in n for n in on["notlar"])
    edt = k["dengesizlik"]
    assert edt["kapsam_saat"] == 24 and edt["kismi"] is True and edt["eksik_saat"]["on_hesap"] == 24                         # kesin satır: yalnız 2026 saatleri
    assert any(ETIKET in n for n in edt["notlar"])
    s = uz["on_hesap"]
    assert s["durum"] == "on_hesap" and s["etiket"] == ETIKET and s["donem"] == {"bas": "2027-01-01", "bit": "2027-01-01"} and s["saat"] == 24   # yalnız ilgili dönem
    assert s["tutar_tl"] == on["tutar_tl"] and s["formul_dayanagi"] and s["kesin_kullanim"] is False and s["belirsiz_2027"] is True
    # mevcut sayısal yöntem korunur: kesin + ön hesap = ayrılmamış hesabın EDT'si (aynı çekirdek)
    g = _g(idx)
    ham, fo_h, _, _ = ds.saatlik_hesap(g["df"].rename_axis("ts_utc").reset_index(), g["fiyat"], g["kat"], g["segment"], 0, False, None, None)
    tek = fe.uzlastirma_bilesenleri_saf({"bit": date(2027, 1, 2), "tz": TZ}, idx, ham, dict(fo_h), {"segment": "lisansli_serbest", "santral_tasir": True}, d.Katsayilar(), False)
    assert _kod(tek)["dengesizlik"]["tutar_tl"] == pytest.approx(edt["tutar_tl"] + on["tutar_tl"], abs=0.01)
    assert _kod(tek)["kupst"]["tutar_tl"] == k["kupst"]["tutar_tl"]                                                          # KÜPST bu kararın konusu değil
    # ON-03: toplam ön hesabı İÇERMEZ ve kesin değildir (eksik toplam tam gibi sunulmaz)
    assert uz["toplam"]["tutar_tl"] == pytest.approx(edt["tutar_tl"] + k["kupst"]["tutar_tl"], abs=0.01)
    assert "dengesizlik_on_hesap" not in uz["toplam"]["giren"] and uz["toplam"]["kismi"] == ["dengesizlik"] and uz["toplam"]["nitelik"] == "senaryo"
    assert oh.NOT_TOPLAM in uz["notlar"]


def test_on03_tumu_2027_kesin_edt_bos_toplam_eksik():
    idx = _idx("2027-01-01", 24)
    pv_, fo, uz = _uz(idx, date(2027, 1, 2))
    k = _kod(uz)
    assert k["dengesizlik"]["tutar_tl"] is None and k["dengesizlik"]["nitelik"] == "eksik" and ETIKET in k["dengesizlik"]["notlar"][0]   # 0 DEĞİL, boş
    assert k["dengesizlik_on_hesap"]["tutar_tl"] is not None and k["dengesizlik_on_hesap"]["toplanir"] is False
    assert uz["toplam"]["eksik"] == ["dengesizlik"] and uz["toplam"]["nitelik"] == "senaryo"
    assert uz["toplam"]["tutar_tl"] == k["kupst"]["tutar_tl"]                                                                  # türetilen toplam ön hesabı içermez
    assert oh.kesin_engeli({"on_hesap": uz["on_hesap"]}) and oh.kesin_engeli({"meta": {"on_hesap": uz["on_hesap"]}})
    assert oh.kesin_engeli({"on_hesap": None}) is None and oh.kesin_engeli({}) is None and oh.kesin_engeli(None) is None


def test_on02_2026_donemi_degismez():
    idx = _idx("2026-12-30", 24)
    pv_, fo, uz = _uz(idx, date(2026, 12, 31))
    assert uz["on_hesap"] is None and "dengesizlik_on_hesap" not in _kod(uz) and oh.NOT_TOPLAM not in uz["notlar"]
    assert _kod(uz)["dengesizlik"]["kismi"] is False and "on_hesap" not in (_kod(uz)["dengesizlik"]["eksik_saat"] or {})
    assert uz["toplam"]["nitelik"] == "hesaplanan" and uz["toplam"]["kismi"] == [] and uz["toplam"]["eksik"] == []


# ------------------------------------------------------------------------------------------------------------ ON-05
def test_on05_veri_eksik_0_olmaz_gercek_sifir_korunur():
    idx = _idx("2027-01-01", 24)
    yonsuz = _fiyat(idx); yonsuz["yon"] = None                                    # sistem yönü yok → EDT hesaplanamaz
    _, _, uz = _uz(idx, date(2027, 1, 2), fiyat=yonsuz)
    on = _kod(uz)["dengesizlik_on_hesap"]
    assert on["tutar_tl"] is None and on["nitelik"] == "eksik" and uz["on_hesap"]["tutar_tl"] is None and uz["on_hesap"]["hesaplanan_saat"] == 0   # eksik 0 olmaz
    _, _, sifir = _uz(idx, date(2027, 1, 2), sapmasiz=True)                       # sapma 0 MWh: hesaplanabilen GERÇEK sıfır
    on0 = _kod(sifir)["dengesizlik_on_hesap"]
    assert on0["tutar_tl"] == 0.0 and on0["nitelik"] != "eksik" and sifir["on_hesap"]["tutar_tl"] == 0.0 and sifir["on_hesap"]["hesaplanan_saat"] == 24
    assert _kod(sifir)["dengesizlik"]["tutar_tl"] is None                          # kesin satır yine boş (ön hesap kesinleşmez)


def test_on05_etiket_yeni_erisim_saglamaz_fd13_ve_program_degismedi():
    """K-1 hiçbir görünürlük / kapı koşuluna dokunmaz: portföy program servisi (FD-13 kapısı) ve yetki katmanı M4b'de değişmedi."""
    import subprocess
    r = subprocess.run(["git", "diff", "--quiet", "130d573b5885a8a2a0bb98e85688e8cf409d5073", "--", "src/pvquant/services/portfoy_program_service.py"], cwd=KOK, capture_output=True)
    if r.returncode not in (0, 1):
        pytest.skip("taban commit'i bu kopyada yok (git geçmişi olmadan kopyalanmış ağaç)")
    fark = subprocess.run(["git", "diff", "130d573b5885a8a2a0bb98e85688e8cf409d5073", "--", "src/pvquant/services/portfoy_program_service.py"], cwd=KOK, capture_output=True, text=True).stdout
    eklenen = [x for x in fark.splitlines() if x.startswith("+") and not x.startswith("+++")]
    assert all("def kapi" not in x and "acik" not in x for x in eklenen), eklenen          # kapı koşulu aynı
    from pvquant.services import portfoy_program_service as pp
    k = pp.kapi("program", 1, None, None, None, None)
    assert k["acik"] is False                                                               # sınav yokken TL kapısı kapalı (etiket açmaz)


# ------------------------------------------------------------------------------------------------------------ ON-03: kesin kullanım kapıları
def test_on03_kapanis_yazilamaz_dogrudan_cagrida_da(monkeypatch):
    def _db(*a, **k):
        raise AssertionError("veritabanına gidilmemeliydi")
    monkeypatch.setattr(pv, "tenant_baglami", _db)
    on = oh.durum(date(2027, 1, 1), date(2027, 1, 31), 744, tutar_tl=-1.0)
    for sonuc in ({"durum": "ok", "on_hesap": on}, {"durum": "ok", "meta": {"on_hesap": on}}):
        with pytest.raises(pv.PortfoyHatasi, match="kapanış kaydı yazılmaz"):
            pv.sonuc_kaydet("t", "p", "kapanis", {"kod": "2027-01", "bas": "2027-01-01", "bit": "2027-02-01"}, sonuc, {})
    with pytest.raises(AssertionError):   # ön hesapsız sonuç kapıdan geçer (yazmaya gider)
        pv.sonuc_kaydet("t", "p", "kapanis", {"kod": "2026-12", "bas": "2026-12-01", "bit": "2027-01-01"}, {"durum": "ok", "on_hesap": None}, {})
    with pytest.raises(AssertionError):   # ara (finans) kaydı ön hesapla da yazılır — kesin değildir
        pv.sonuc_kaydet("t", "p", "finans", {"kod": "2027-01", "bas": "2027-01-01", "bit": "2027-02-01"}, {"durum": "ok", "on_hesap": on}, {})
    w = (KOK / "apps/worker/main.py").read_text(encoding="utf-8")
    assert "_oh.kesin_engeli(fk)" in w and 'parca.append(f"kapanis {onceki}: yazılmadı ({_oh.ETIKET})")' in w
    assert "_oh.kesin_engeli(sonuc)" in inspect.getsource(pv.gecmis_duzeltme_uygula)


def test_on03_uyari_esigi_on_hesabi_saymaz(monkeypatch):
    from pvquant.services import dengesizlik_service as dsm
    plant = {"id": "p", "name": "S", "params_json": {}}
    on = oh.durum(date(2027, 1, 1), date(2027, 1, 10), 240, kesin={"pvquant_tl": 100.0, "referans_gelir_tl": 10000.0, "gelir_oran_pct": 1.0}, kesin_saat=480)
    monkeypatch.setattr(dsm, "simulasyon", lambda *a, **k: {"toplam": {"gelir_oran_pct": 9.0}, "on_hesap": on})
    b = alarm_service._baglam("t", plant, ["dengesizlik_asimi"])
    assert b["dengesizlik_gelir_orani_ay"] == pytest.approx(0.01)                 # %9 (ön hesap dâhil) DEĞİL; yalnız teyitli saatlerin oranı
    on_bos = oh.durum(date(2027, 1, 1), date(2027, 1, 30), 720, kesin=None, kesin_saat=0)
    monkeypatch.setattr(dsm, "simulasyon", lambda *a, **k: {"toplam": {"gelir_oran_pct": 9.0}, "on_hesap": on_bos})
    b2 = alarm_service._baglam("t", plant, ["dengesizlik_asimi"])
    assert b2["dengesizlik_gelir_orani_ay"] is None                               # teyitli saat yok → oran yok → uyarı üretilmez
    from pvquant.ext.platform import alarm as al
    assert al.KUTUPHANE["dengesizlik_asimi"].kosul({**b2, "dengesizlik_esik": 0.03}) is False
    monkeypatch.setattr(dsm, "simulasyon", lambda *a, **k: {"toplam": {"gelir_oran_pct": 9.0}, "on_hesap": None})
    assert alarm_service._baglam("t", plant, ["dengesizlik_asimi"])["dengesizlik_gelir_orani_ay"] == pytest.approx(0.09)   # 2027 saati yoksa eskisi gibi


def test_on03_simulasyon_isareti_ve_kesin_kisim():
    idx = _idx("2026-12-30", 96)   # 30, 31 Aralık | 1, 2 Ocak
    r = ds.hesapla_df(_df(idx), _fiyat(idx), d.Katsayilar(), segment="lisansli_serbest")
    assert [a["ay"] for a in r["aylar"]] == ["2026-12", "2027-01"]
    assert "on_hesap" not in r["aylar"][0] and r["aylar"][1]["on_hesap"] is True and r["aylar"][1]["on_hesap_etiket"] == ETIKET and r["aylar"][1]["on_hesap_saat"] == 48
    s = r["on_hesap"]
    assert s["etiket"] == ETIKET and s["donem"] == {"bas": "2027-01-01", "bit": "2027-01-02"} and s["saat"] == 48 and s["kesin_saat"] == 48
    assert s["kesin"]["pvquant_tl"] == r["aylar"][0]["pvquant_tl"] and s["kesin"]["gelir_oran_pct"] == r["aylar"][0]["gelir_oran_pct"]
    assert r["toplam"]["pvquant_tl"] == pytest.approx(r["aylar"][0]["pvquant_tl"] + r["aylar"][1]["pvquant_tl"], abs=1.0)   # mevcut sayısal yöntem: toplam değişmedi
    r26 = ds.hesapla_df(_df(_idx("2026-12-01", 48)), _fiyat(_idx("2026-12-01", 48)), d.Katsayilar(), segment="lisansli_serbest")
    assert r26["on_hesap"] is None and all("on_hesap" not in a for a in r26["aylar"])


def test_on02_saatlik_dokumde_2027_saatleri_isaretli_2026_dokumu_aynen():
    """Saatlik dışa aktarım (CSV/XLSX) bir GÖSTERİM yüzeyidir: 2027 saatleri «on_hesap = evet» ve not satırında etiket; tutarlar değişmez."""
    idx = _idx("2026-12-31", 48)   # 31 Aralık | 1 Ocak
    pvf, _, _, _ = ds.saatlik_hesap(_df(idx), _fiyat(idx), d.Katsayilar(), "lisansli_serbest", 0, False, None, None)
    ham = ds.dokum_df(pvf)
    df = ds.dokum_on_hesap_isaretle(ham, pvf)
    assert list(df.columns) == ds.DOKUM_KOLONLAR + ["on_hesap"] and list(ham.columns) == ds.DOKUM_KOLONLAR     # girdi çerçevesi değişmedi
    assert list(df["on_hesap"]) == [""] * 24 + ["evet"] * 24
    pd.testing.assert_frame_equal(df[ds.DOKUM_KOLONLAR], ham)                                                   # tutarlar aynen
    csv = ds.dokum_csv(df); ilk = csv.splitlines()[0]
    assert ETIKET in ilk and "kesin hesaba, kapanışa, rapor toplamına ve faturaya girmez" in ilk and ";on_hesap" in csv.splitlines()[1]
    assert len(ds.dokum_xlsx(df, "sentetik", [{"ay": "2026-12"}, {"ay": "2027-01", "on_hesap": True, "on_hesap_etiket": ETIKET, "on_hesap_saat": 24}])) > 1000
    i26 = _idx("2026-12-01", 48)
    p26, _, _, _ = ds.saatlik_hesap(_df(i26), _fiyat(i26), d.Katsayilar(), "lisansli_serbest", 0, False, None, None)
    h26 = ds.dokum_df(p26); d26 = ds.dokum_on_hesap_isaretle(h26, p26)
    assert d26 is h26 and ETIKET not in ds.dokum_csv(d26) and ds.dokum_notu(d26) == ds.DOKUM_NOTU                # 2026: sütun yok, not aynı, çıktı aynı
    assert ds.dokum_on_hesap_isaretle(ds.dokum_df(None), None).empty
    assert "dokum_on_hesap_isaretle(dokum_df(" in inspect.getsource(ds.dokum)                                   # gerçek döküm yolu işaretleyiciyi çağırır


def test_on02_geri_test_2027_ayini_isaretler_2026_ciktisi_aynen():
    from pvquant.services import backtest_service as bt
    idx = _idx("2026-12-30", 96)
    r = bt.maliyet_geri_test_df(_df(idx), _fiyat(idx), segment="lisansli_serbest")
    assert [a["ay"] for a in r["aylar"]] == ["2026-12", "2027-01"] and "on_hesap" not in r["aylar"][0]
    assert r["aylar"][1]["on_hesap"] is True and r["aylar"][1]["on_hesap_etiket"] == ETIKET and r["aylar"][1]["on_hesap_saat"] == 48
    assert r["on_hesap"]["etiket"] == ETIKET and r["on_hesap"]["saat"] == 48 and r["on_hesap"]["kesin_saat"] == 48 and ETIKET in r["baslik"]
    i26 = _idx("2026-12-01", 96); r26 = bt.maliyet_geri_test_df(_df(i26), _fiyat(i26), segment="lisansli_serbest")
    assert "on_hesap" not in r26 and all("on_hesap" not in a for a in r26["aylar"]) and ETIKET not in r26["baslik"]
    assert r26["baslik"] == "Geçmiş verinin varsayımsal yeniden hesabı (yürürlükteki kural saat bazında); EPİAŞ uzlaştırma sonucu değildir."


def test_on02_cerceve_durumu_ve_gosterim_notu():
    idx = _idx("2026-12-31", 48)
    pvf, _, _, _ = ds.saatlik_hesap(_df(idx), _fiyat(idx), d.Katsayilar(), "lisansli_serbest", 0, False, None, None)
    s = oh.cerceve_durumu(pvf)
    assert s["donem"] == {"bas": "2027-01-01", "bit": "2027-01-01"} and s["saat"] == 24 and s["kesin_saat"] == 24 and s["kesin_kullanim"] is False
    assert oh.cerceve_durumu(pvf.iloc[:24]) is None and oh.cerceve_durumu(None) is None
    assert f"«{ETIKET}»" in oh.NOT_GOSTERIM and "faturaya girmez" in oh.NOT_GOSTERIM


def test_on02_genel_bakis_karti_on_hesapli_sonucu_hazir_gostermez(monkeypatch):
    """Ana sayfa finans kartı: ön hesaplı kayıtlı sonuç «Tahmini hesap hazır / sağlıklı» gösterilmez; `hesap_durumu` alanı (ölçüm/fiyat kapsamı) değişmez."""
    from datetime import datetime, timezone

    from pvquant.services import genel_bakis_service as gb
    from pvquant.services import mutabakat_service as ms
    monkeypatch.setattr(ms, "donemler", lambda *a, **k: [])
    simdi = datetime(2027, 1, 5, 6, 0, tzinfo=timezone.utc)

    def satir(meta):
        return {"toplam_json": {"tutar_tl": 100.0}, "meta_json": meta, "maruziyet_json": {}, "donem_kodu": "2027-01-02", "donem_bas": date(2027, 1, 2), "donem_bit": date(2027, 1, 3),
                "hesap_zamani": simdi}
    k = gb._finans_karti(satir({"hesap_durumu": "tam", "on_hesap": oh.durum(date(2027, 1, 2), date(2027, 1, 2), 24)}), "t", {"id": "p"}, None, simdi)
    assert k["durum"] == "dikkat" and k["etiket"] == gb.FEM_ETIKET["kismi"] and ETIKET in k["neden"] and "toplam dışı" in k["neden"]
    assert k["son_sonuc"]["on_hesap"]["etiket"] == ETIKET and k["son_sonuc"]["hesap_durumu"] == "tam" and k["son_sonuc"]["tutar_tl"] == 100.0
    k26 = gb._finans_karti(satir({"hesap_durumu": "tam"}), "t", {"id": "p"}, None, simdi)
    assert k26["durum"] == "saglikli" and k26["etiket"] == gb.FEM_ETIKET["tam"] and ETIKET not in k26["neden"] and "on_hesap" not in k26["son_sonuc"]   # ön hesap yoksa eskisi gibi


def test_on02_hesap_durumu_alani_on_hesapla_degismez_ve_ozet_istek_kapsaminda():
    """`meta.hesap_durumu` ölçüm/fiyat kapsamıdır; K-1 onu değiştirmez (kesin olmama ayrı alanlarda). `ozet` istek kapsamı dekoratörünü taşır (tekilleme)."""
    kaynak = inspect.getsource(fe)
    assert '"hesap_durumu": hesap_durumu(u, fo, senaryo)' in kaynak
    assert "@_okuma_istegi\ndef ozet(" in kaynak and "@_okuma_istegi\ndef _on_hesap_ozeti(" not in kaynak
    assert hasattr(fe.ozet, "__wrapped__")


def test_on02_ileri_risk_ciktisi_isaretlenir_tutar_degismez():
    # Bağımsız denetim düzeltmesi (23.12.2026): `ufuk.bit` gerçek çıktıda HARİÇ uçtur (3 gün: 31.12, 01.01, 02.01 → bit 03.01); örnek girdi buna göre düzeltildi
    ham = {"ufuk": {"bas": "2026-12-31", "bit": "2027-01-03", "gun": 3}, "gunler": [{"gun": "2026-12-31", "beklenen_tl": -1.0}, {"gun": "2027-01-01", "beklenen_tl": -2.0}, {"gun": "2027-01-02", "beklenen_tl": -3.0}],
           "notlar": ["x"], "nitelik": "senaryo"}
    import copy
    o = frs._k1_isaretle(copy.deepcopy(ham))
    assert o["on_hesap"]["etiket"] == ETIKET and o["on_hesap"]["donem"] == {"bas": "2027-01-01", "bit": "2027-01-02"}
    assert [g.get("on_hesap") for g in o["gunler"]] == [None, True, True] and [g["beklenen_tl"] for g in o["gunler"]] == [-1.0, -2.0, -3.0]
    assert ETIKET in o["notlar"][-1] and "uyarı eşiği" in o["notlar"][-1]
    eski = {"ufuk": {"bas": "2026-12-20", "bit": "2026-12-22", "gun": 3}, "gunler": [{"gun": "2026-12-20"}], "notlar": ["x"]}
    assert frs._k1_isaretle(copy.deepcopy(eski)) == eski                           # 2027 günü yoksa çıktı AYNEN (anahtar eklenmez)


# ------------------------------------------------------------------------------------------------------------ DSG ve portföy
def _dsg(idx, **ek):
    return ds.dsg_hesapla_df({"A": _df(idx, 1.10), "B": _df(idx, 0.88)}, _fiyat(idx), segmentler={"A": "lisansli_serbest", "B": "lisansli_serbest"}, **ek)


def test_on04_dsg_durumu_ayrik_tutarlar_toplam_degismez():
    r = _dsg(_idx("2026-12-31", 48))
    s = r["on_hesap"]
    assert s["etiket"] == ETIKET and s["donem"] == {"bas": "2027-01-01", "bit": "2027-01-01"} and s["saat"] == 24 and s["kesin_saat"] == 24
    for a in ("edt_tek_tl", "edt_dsg_tl", "edt_grup_tl", "edt_bireysel_tl", "netlesme_farki_tl"):
        assert r[a] == pytest.approx(s["tutarlar"][a] + s["kesin_tutarlar"][a], abs=1.0)        # dönem toplamı = kesin + ön hesap (mevcut yöntem)
    assert _dsg(_idx("2026-12-30", 24))["on_hesap"] is None
    tum = _dsg(_idx("2027-01-02", 24))["on_hesap"]
    assert tum["kesin_tutarlar"] is None and tum["kesin_saat"] == 0 and tum["tutarlar"]["edt_dsg_tl"] is not None   # teyitli saat yok → None (0 değil)


def test_on03_kesin_uye_payi_uretilmez():
    """2027 saati içeren dönemde dağılım «Sözleşmeye dayalı» (hesaplanan) diye sunulmaz: etiket ön hesap, nitelik en çok senaryo; tutarlar aynı."""
    dag = {"etiket": "Sözleşmeye dayalı dağılım", "nitelik": "hesaplanan", "notlar": ["n1", "n2"], "satirlar": [{"santral": "A", "grup_payi_tl": -10.0}], "toplam": {"toplam_tl": -10.0}}
    per = {"bagimsiz": {"nitelik": "hesaplanan"}, "dsg_ici": {"nitelik": "hesaplanan", "edt_dsg_tl": -10.0}, "ozet": {"nitelik": "hesaplanan", "etiket": "Sözleşmeye dayalı dağılım"}}
    on = oh.durum(date(2027, 1, 1), date(2027, 1, 2), 48)
    sd._on_hesap_isaretle(dag, per, on)
    assert dag["etiket"] == ETIKET and dag["etiket_sozlesme"] == "Sözleşmeye dayalı dağılım" and dag["nitelik"] == "senaryo" and dag["kesin"] is False
    assert dag["notlar"][0] == oh.NOT_KULLANIM and dag["satirlar"] == [{"santral": "A", "grup_payi_tl": -10.0}] and dag["toplam"] == {"toplam_tl": -10.0}
    assert all(per[k]["nitelik"] == "senaryo" for k in ("bagimsiz", "dsg_ici", "ozet")) and per["ozet"]["etiket"] == ETIKET and per["on_hesap"] is on
    eksik = {"etiket": "Varsayımsal maliyet dağılımı", "nitelik": "eksik", "notlar": []}
    sd._on_hesap_isaretle(eksik, {"bagimsiz": {"nitelik": "eksik"}, "dsg_ici": {"nitelik": "eksik"}, "ozet": {"nitelik": "eksik"}}, on)
    assert eksik["nitelik"] == "eksik"                                              # eksik, senaryoya «yükseltilmez»


def _ozet(tutar_edt, on_tutar=None):
    """Santral FEM özeti (birlestir girdisi) — K-1 uygulanmış biçimde."""
    bil = [fn.Bilesen("satis_geliri", "Enerji satışı", tutar_tl=1000.0, nitelik="hesaplanan", taban="pozisyon_ptf").sozluk(),
           (fn.Bilesen("dengesizlik", "EDT", tutar_tl=tutar_edt, nitelik="hesaplanan", taban="edt_brut") if tutar_edt is not None
            else fn.Bilesen.eksik("dengesizlik", "EDT", "kesin tutar yok")).sozluk(),
           fn.Bilesen("kupst", "KÜPST", tutar_tl=-5.0, nitelik="hesaplanan").sozluk()]
    on = None
    if on_tutar is not None:
        bil.append(fn.Bilesen(oh.KOD_BILESEN, oh.AD_BILESEN, tutar_tl=on_tutar, nitelik="senaryo", toplanir=False).sozluk())
        on = oh.durum(date(2027, 1, 1), date(2027, 1, 1), 24, tutar_tl=on_tutar)
    return {"bilesenler": bil, "toplam": {"tutar_tl": 1000.0 + (tutar_edt or 0.0) - 5.0, "nitelik": "hesaplanan"}, "on_hesap": on, "meta": {}}


def test_on03_portfoy_toplami_on_hesabi_icermez():
    r = pf.birlestir({"S1": _ozet(None, -40.0), "S2": _ozet(None, -60.0)}, None, {"S1": 1.0, "S2": 1.0}, "2027-01-01")
    k = {b["kod"]: b for b in r["bilesenler"]}
    assert k[oh.KOD_BILESEN]["tutar_tl"] == -100.0 and k[oh.KOD_BILESEN]["toplanir"] is False and ETIKET in k[oh.KOD_BILESEN]["ad"]
    assert r["toplam"]["tutar_tl"] == pytest.approx(2 * (1000.0 - 5.0)) and r["toplam"]["on_hesap_haric"] is True and "dengesizlik" in r["toplam"]["eksik"]
    assert oh.KOD_BILESEN not in r["toplam"]["giren"]
    r26 = pf.birlestir({"S1": _ozet(-40.0), "S2": _ozet(-60.0)}, None, {"S1": 1.0, "S2": 1.0}, "2026-12-30")
    assert oh.KOD_BILESEN not in {b["kod"] for b in r26["bilesenler"]} and "on_hesap_haric" not in r26["toplam"]            # 2026: satır da işaret de yok
    assert r26["toplam"]["tutar_tl"] == pytest.approx(2 * 995.0 - 100.0)


def test_on03_portfoy_durumu_ve_kapanis_okuma(monkeypatch):
    dn = {"bas": date(2026, 12, 28), "bit": date(2027, 1, 4)}
    s = pfs._on_hesap_portfoy({"S1": _ozet(-1.0, -40.0), "S2": _ozet(-2.0, -60.0), "S3": {"hata": "x"}}, None, dn)
    assert s["etiket"] == ETIKET and s["donem"] == {"bas": "2027-01-01", "bit": "2027-01-03"} and s["santral_tutar_tl"] == -100.0 and s["santraller"] == ["S1", "S2"]
    assert pfs._on_hesap_portfoy({"S1": _ozet(-1.0)}, None, {"bas": date(2026, 12, 1), "bit": date(2026, 12, 31)}) is None
    # M öncesi yazılmış (K-1 damgasız) 2027 kapanışı: kayıt değişmez ama KESİN sunulmaz
    kayit = {"id": "k", "hesap_zamani": "2027-02-02T01:05:00+00:00", "revizyon_no": 1, "neden": None, "donem_bas": "2027-01-01", "donem_bit": "2027-02-01",
             "sonuc_json": {"durum": "ok", "toplam": {"tutar_tl": 5.0}, "meta": {"gorunum": "santraller"}}}
    monkeypatch.setattr(pv, "son_sonuc", lambda *a, **k: kayit)
    k = pfs.kapanis_kaydi("t", "p", "2027-01")
    assert k["kesin"] is False and k["on_hesap"]["etiket"] == ETIKET and k["on_hesap"]["eski_kayit"] is True and k["toplam"] == {"tutar_tl": 5.0}
    assert kayit["sonuc_json"] == {"durum": "ok", "toplam": {"tutar_tl": 5.0}, "meta": {"gorunum": "santraller"}}              # kayıt nesnesi değişmedi
    kayit26 = {**kayit, "donem_bas": "2026-11-01", "donem_bit": "2026-12-01"}
    monkeypatch.setattr(pv, "son_sonuc", lambda *a, **k: kayit26)
    k26 = pfs.kapanis_kaydi("t", "p", "2026-11")
    assert k26["kesin"] is True and "on_hesap" not in k26                                                                        # 2027 öncesi kapanış eskisi gibi kesin


# ------------------------------------------------------------------------------------------------------------ ON-06
def test_on06_etiketsiz_2027_kaydi_servis_edilmez(monkeypatch):
    eski27 = {"donem": {"bas": "2027-01-01", "bit": "2027-01-02"}, "meta": {"kural_sicili_sha": "x"}, "toplam": {"tutar_tl": 1.0}}
    yeni27 = {"donem": {"bas": "2027-01-01", "bit": "2027-01-02"}, "meta": {"k1": oh.SURUM}, "toplam": {"tutar_tl": 2.0}}
    eski26 = {"donem": {"bas": "2026-12-01", "bit": "2027-01-01"}, "meta": {}, "toplam": {"tutar_tl": 3.0}}
    karisik = {"donem": {"bas": "2026-12-28", "bit": "2027-01-04"}, "meta": {}, "toplam": {"tutar_tl": 4.0}}
    assert oh.etiketsiz_2027_kaydi(eski27) and oh.etiketsiz_2027_kaydi(karisik) and not oh.etiketsiz_2027_kaydi(yeni27) and not oh.etiketsiz_2027_kaydi(eski26)
    assert not oh.etiketsiz_2027_kaydi(None) and not oh.etiketsiz_2027_kaydi({"donem": {"bas": "?", "bit": "?"}})
    for kayit, beklenen in ((eski27, None), (karisik, None), (yeni27, yeni27), (eski26, eski26)):
        monkeypatch.setattr(fe, "son", lambda *a, _k=kayit, **k: _k)
        assert fe.son_etiketli("t", "p", "kod") is beklenen                       # önbellekten etiketsiz teyitsiz tutar dönmez; 2026 kaydı eskisi gibi
    # okuyucular etiketli okuyucuyu kullanır; `son()` değişmedi (PT-1001 ile aynı sınır)
    for yol, adet in (("apps/api/main.py", 1), ("src/pvquant/services/aylik_rapor_service.py", 1), ("src/pvquant/services/report_service.py", 1), ("src/pvquant/services/sablon_rapor_service.py", 1)):
        t = (KOK / yol).read_text(encoding="utf-8")
        assert t.count("fe.son_etiketli(") == adet and "fe.son(" not in t, yol
    assert "on_hesap" not in inspect.getsource(fe.son) and "_oh." not in inspect.getsource(fe.son)


def test_on06_kgup_ve_eak_ciktilari_m4bde_degismedi():
    """KGUP.csv / EAK.csv sözleşmesi: üretici modüller K-1'den etkilenmez (içe aktarmaz, alan eklemez)."""
    for yol in ("src/pvquant/services/kgup_service.py", "src/pvquant/ext/turkiye/kgup.py", "src/pvquant/services/toplayici_service.py"):
        t = (KOK / yol).read_text(encoding="utf-8")
        assert "on_hesap" not in t, yol
