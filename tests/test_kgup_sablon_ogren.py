"""29.10 (v2.506) — dışa aktarma biçimi müşterinin EPYS/TPYS dosyasından öğrenilir: CSV ve Excel ayrıştırma, sıra/ayraç/ondalık/tarih,
csv_metni'nin öğrenilen sırayı uygulaması (varsayılan çıktı bayt bayt aynı), geri okuma (csv_oku) uyumu, API kapıları."""
import io

import pandas as pd
import pytest
from fastapi.testclient import TestClient

import apps.api.main as api_main
from apps.api.deps import gecerli_kullanici
from pvquant.ext.turkiye import kgup as kg


def _tablo():
    return pd.DataFrame({"tarih": ["2026-10-30"] * 24, "saat": range(24), "uevcb": ["UEVCB-1"] * 24,
                         "kgup_mwh": [1.25] * 24, "eak_mw": [9.0] * 24, "ceyrek": [None] * 24})


def test_csv_ogren_sira_ayrac_ondalik_ve_eslesmeyen():
    r = kg.sablon_ogren("Saat;KGÜP (MWh);Açıklama;EAK (MW);UEVÇB\n0;1,250;x;9,000;UEVCB-1\n".encode("utf-8-sig"), "epys.csv")
    s = r["sablon"]
    assert s["sira"] == "saat,kgup,eak,uevcb" and s["ayrac"] == ";" and s["ondalik"] == "," and s["kgup"] == "KGÜP (MWh)" and s["uevcb"] == "UEVÇB"
    assert r["eslesmeyen"] == ["Açıklama"] and r["bicim"] == "csv" and "tarih" not in s
    r2 = kg.sablon_ogren(b"Date,Hour,Plan MWh\n2026-10-30,0,1.25\n", "x.csv")
    assert r2["sablon"]["ayrac"] == "," and r2["sablon"]["ondalik"] == "." and r2["sablon"]["tarih_bicim"] == "%Y-%m-%d" and r2["sablon"]["sira"] == "tarih,saat,kgup"
    with pytest.raises(ValueError):
        kg.sablon_ogren(b"A;B\n1;2\n")
    with pytest.raises(ValueError):
        kg.sablon_ogren(b"")


def test_xlsx_ogren():
    from openpyxl import Workbook
    wb = Workbook(); ws = wb.active; ws.append(["Tarih", "Saat", "UEVÇB", "KGÜP", "EAK"]); ws.append(["30.10.2026", 0, "U1", 1.25, 9])
    b = io.BytesIO(); wb.save(b)
    r = kg.sablon_ogren(b.getvalue(), "sablon.xlsx")
    assert r["bicim"] == "xlsx" and r["sablon"]["sira"] == "tarih,saat,uevcb,kgup,eak" and r["sablon"]["tarih_bicim"] == "%d.%m.%Y" and r["uyarilar"]


def test_csv_metni_ogrenilen_sira_ve_varsayilan_degismez():
    t = _tablo()
    varsayilan = kg.csv_metni(t)
    assert varsayilan.splitlines()[:2] == ["Saat,Miktar", "00:00,1.25"]            # v2.512: varsayılan = TPYS KGUP.csv
    ogr = kg.sablon_ogren("Saat;KGÜP (MWh);EAK (MW);UEVÇB\n0;1,250;9,000;UEVCB-1\n".encode("utf-8-sig"))["sablon"]
    sab = kg.Sablon.params_json_dan({"kgup_sablon": ogr})
    m = kg.csv_metni(t, sab)
    assert m.splitlines()[0] == "Saat;KGÜP (MWh);EAK (MW);UEVÇB" and m.splitlines()[1] == "0;1,250;9,000;UEVCB-1"
    # geri okuma: kendi ürettiğimiz dosya aynı şablonla okunur
    from pvquant.services import kgup_arsiv_service as ka
    df = ka.csv_oku(kg.csv_baytlari(t, sab), sab)
    assert len(df) == 24 and abs(float(df["kgup_mwh"].sum()) - 30.0) < 1e-6
    # ingilizce/virgül şablon
    ing = kg.Sablon.params_json_dan({"kgup_sablon": kg.sablon_ogren(b"Date,Hour,Plan MWh\n2026-10-30,0,1.25\n")["sablon"]})
    m2 = kg.csv_metni(t, ing)
    assert m2.splitlines()[0] == "Date,Hour,Plan MWh" and m2.splitlines()[1] == "2026-10-30,0,1.250"


@pytest.fixture()
def istemci(monkeypatch):
    api_main.app.dependency_overrides[gecerli_kullanici] = lambda: {"sub": "u", "tenant_id": "t", "role": "editor", "exp": 0}
    from pvquant.services import plant_service
    depo = {"params_json": {}}
    monkeypatch.setattr(plant_service, "getir", lambda t, p: {"id": p, "capacity_kwp": 1000.0, **depo})
    def birlestir(t, p, **k):
        depo["params_json"] = {kk: v for kk, v in {**depo["params_json"], **k}.items() if v is not None}; return depo["params_json"]
    monkeypatch.setattr(plant_service, "params_birlestir", birlestir)
    yield TestClient(api_main.app), depo
    api_main.app.dependency_overrides.clear()


def test_sablon_kapilari(istemci):
    c, depo = istemci
    j = c.post("/v1/plants/p1/kgup/sablon", files={"dosya": ("epys.csv", "Saat;KGÜP (MWh);EAK (MW);UEVÇB\n0;1,250;9,000;U1\n".encode("utf-8-sig"), "text/csv")}).json()
    assert j["sablon"]["kolonlar"] == ["Saat", "KGÜP (MWh)", "EAK (MW)", "UEVÇB"] and j["sablon"]["kaynak"]["dosya"] == "epys.csv" and "öğrenildi" in j["sablon"]["durum"]
    assert depo["params_json"]["kgup_sablon"]["sira"] == "saat,kgup,eak,uevcb"
    assert c.post("/v1/plants/p1/kgup/sablon", files={"dosya": ("k.csv", b"A;B\n1;2\n", "text/csv")}).status_code == 422
    s = c.delete("/v1/plants/p1/kgup/sablon").json()["sablon"]
    assert s["kaynak"] is None and s["kolonlar"] == ["Saat", "Miktar"] and s["eak_kolonlar"][:3] == ["Saat", "Miktar", "ic_tuketim"] and "kgup_sablon" not in depo["params_json"]


def test_epys_disa_aktarimi_uyarisi():
    """v2.510 (04 #5): EPYS «KGÜP Listeleme» dışa aktarımı (Tarih/Versiyon/Bölge/Santral/UEVÇB/Miktar) yükleme şablonu değildir → uyarı."""
    from pvquant.ext.turkiye import kgup
    b = "Tarih;Versiyon;Bölge;Santral;UEVÇB;Saat;Miktar KGUP MWh\n01.11.2026;1;TR1;Edikli GES;40X;0;0,000\n".encode("utf-8-sig")
    r = kgup.sablon_ogren(b, "epys.csv")
    assert any("EPYS" in u and "TPYS" in u for u in r["uyarilar"]), r["uyarilar"]
    b2 = "Tarih;Saat;UEVCB;KGUP_MWh;EAK_MW\n01.11.2026;0;40X;0,000;12\n".encode("utf-8-sig")
    assert not any("EPYS" in u for u in kgup.sablon_ogren(b2, "tpys.csv")["uyarilar"])
    assert "TPYS" in kgup.SABLON_DURUMU and "EPYS'den" not in kgup.SABLON_DURUMU


# ---------------------------------------------------------------- v2.512: resmî TPYS şablonları (kullanıcı 30.10.2026'da indirdi) ------
from pathlib import Path
TPYS = Path(__file__).parent / "data" / "tpys"


def _sifir():
    idx = pd.date_range("2026-10-25", periods=24, freq="h", tz="Europe/Istanbul")
    return pd.DataFrame({"tarih": idx.date, "saat": idx.hour, "uevcb": "U", "kgup_mwh": [0.0] * 24, "eak_mw": [0.0] * 24})


def test_varsayilan_kgup_tpys_sablonuyla_bayt_bayt():
    """KGUP.csv (TPYS ek 146797): «Saat,Miktar», 24 satır «HH:00,0», virgül, LF, BOM yok — varsayılan çıktı bayt bayt aynı."""
    assert kg.csv_baytlari(_sifir()) == (TPYS / "KGUP.csv").read_bytes()
    m = kg.csv_metni(_sifir().assign(kgup_mwh=[1.25] * 24))
    assert m.splitlines()[1] == "00:00,1.25" and m.splitlines()[-1] == "23:00,1.25" and not m.startswith("\ufeff")


def test_eak_dosyasi_tpys_sablonu():
    """EAK.csv (TPYS ek 146796): 8 kolon, saat 0–23 tam sayı, boş hücre = yok, CRLF. Kurulu güç − EAK − iç tüketim → kaynak_yetersizligi."""
    ref = (TPYS / "EAK.csv").read_bytes().decode()
    t = _sifir().assign(eak_mw=[600.0] * 23 + [590.0])
    e = kg.eak_csv_metni(t, 605.0, ic_tuketim_mw=5.0)
    assert e.splitlines()[0] == ref.splitlines()[0] == ",".join(kg.EAK_KOLONLAR) and "\r\n" in e and len(e.splitlines()) == 25
    assert e.splitlines()[1] == "0,600,5,,,,," and e.splitlines()[24] == "23,590,5,10,,,,"
    gece = kg.eak_csv_metni(_sifir(), 12.5)
    assert gece.splitlines()[1] == "0,0,,12.5,,,," and gece.splitlines()[0].startswith("Saat,Miktar")   # GES gece: EAK 0, kurulu gücün tamamı kaynak yetersizliği
    with pytest.raises(ValueError):
        kg.eak_csv_metni(_sifir(), 1.0, gerekce="x")
    # EAK şablonu KGÜP şablonu olarak öğretilemez
    with pytest.raises(ValueError):
        kg.sablon_ogren((TPYS / "EAK.csv").read_bytes(), "EAK.csv")

    # ── 01.01.2027 — gece kuralı: gece saatlerinde EAK 0, gündüz saatlerinde günün EAK değeri ──────────────────────────────────────────────
    # Eskiden gün boyu TEK EAK değeri geldiği için dosya gece satırlarına da o değeri yazıyordu. Gece = güneşin saat BOYUNCA ufkun altında
    # kaldığı saat; santralin enlem ve boylamından astronomik gün doğumu ve batımı (Türkiye saati). Tahmine ve hava durumuna bağlı değil.
    konya, edirne, hakkari = (37.87, 32.48), (41.68, 26.56), (37.57, 43.74)
    yaz, kis, ekinoks = "2027-06-21", "2027-12-21", "2027-03-20"
    assert kg.gece_saatleri(yaz, *konya) == [0, 1, 2, 3, 4, 21, 22, 23]                                   # yaz gündönümü: doğuş 05:28, batış 20:15
    assert kg.gece_saatleri(kis, *konya) == [0, 1, 2, 3, 4, 5, 6, 7, 18, 19, 20, 21, 22, 23]              # kış gündönümü: doğuş 08:01, batış 17:34
    assert kg.gece_saatleri(ekinoks, *konya) == [0, 1, 2, 3, 4, 5, 20, 21, 22, 23]                        # ekinoks: doğuş 06:54, batış 19:01
    # sınır saatleri: gün doğumunu ya da batımını İÇEREN saat gündüzdür (yaz 05:00 ve 20:00; kış 17:00), tümüyle karanlık komşusu gecedir
    assert 5 not in kg.gece_saatleri(yaz, *konya) and 20 not in kg.gece_saatleri(yaz, *konya) and 17 not in kg.gece_saatleri(kis, *konya)
    assert 7 in kg.gece_saatleri(kis, *konya) and 8 not in kg.gece_saatleri(kis, *konya)                  # 08:01 doğuş: 07:00 saati tümüyle karanlık
    # enlem ve boylam: aynı gün doğuda (Hakkâri) sabah bir saat erken açılır, akşam bir saat erken kapanır; batıda (Edirne) yaz akşamı uzundur
    assert kg.gece_saatleri(kis, *hakkari) == [0, 1, 2, 3, 4, 5, 6, 17, 18, 19, 20, 21, 22, 23]
    assert kg.gece_saatleri(kis, *edirne) == [0, 1, 2, 3, 4, 5, 6, 7, 18, 19, 20, 21, 22, 23]
    assert kg.gece_saatleri(yaz, *hakkari) == [0, 1, 2, 3, 20, 21, 22, 23] and kg.gece_saatleri(yaz, *edirne) == [0, 1, 2, 3, 4, 21, 22, 23]
    # gün Türkiye saatiyle (UTC+3 sabit) okunur: tarih, metin ve saat dilimli damga aynı listeyi verir; sonuç deterministiktir
    from datetime import date as _date
    ayni = [kg.gece_saatleri(g, *konya) for g in (_date(2027, 12, 21), pd.Timestamp(kis), pd.Timestamp("2027-12-21 09:00", tz="UTC"),
                                                  pd.Timestamp("2027-12-21 00:00", tz="Europe/Istanbul"), pd.Timestamp("2027-12-20 21:00", tz="UTC"))]
    assert all(x == kg.gece_saatleri(kis, *konya) for x in ayni) and kg.gece_saatleri(kis, "37.87", "32.48") == kg.gece_saatleri(kis, *konya)
    # geri düşüm: konum yok / sayı değil / aralık dışı / doğuş-batış tanımsız (kutup günü ve gecesi) → None («bilinmiyor»; boş liste DEĞİL)
    for lat, lon in ((None, 32.48), (37.87, None), (None, None), ("x", 32.48), (float("nan"), 32.48), (37.87, float("inf")), (95.0, 32.48), (37.87, 200.0)):
        assert kg.gece_saatleri(kis, lat, lon) is None, (lat, lon)
    assert kg.gece_saatleri(yaz, 80.0, 20.0) is None and kg.gece_saatleri(kis, 80.0, 20.0) is None and kg.gece_saatleri("tarih-degil", *konya) is None
    # depodaki güneş yardımcısıyla (gunes_service; tahmin grafiğindeki gün doğumu ve batımı) aynı sonuç: saat, doğuşta ya da daha önce bitiyorsa
    # ya da batışta ya da daha sonra başlıyorsa gecedir
    from pvquant.services.gunes_service import _dogus_batis_hesapla
    for (lat, lon), g in (((la, lo), g) for la, lo in (konya, edirne, hakkari, (36.2, 36.16), (42.03, 35.15)) for g in (yaz, kis, ekinoks, "2027-02-28", "2027-09-01")):
        db = _dogus_batis_hesapla(lat, lon, "Europe/Istanbul", [g])[0]
        dogus, batis = (pd.Timestamp(db[a]).tz_convert("Europe/Istanbul") for a in ("dogus_utc", "batis_utc"))
        g0 = pd.Timestamp(g, tz="Europe/Istanbul")
        beklenen = [h for h in range(24) if g0 + pd.Timedelta(hours=h + 1) <= dogus or g0 + pd.Timedelta(hours=h) >= batis]
        assert kg.gece_saatleri(g, lat, lon) == beklenen and 6 <= len(beklenen) <= 15, (lat, lon, g)
    # program_uret: gündüz EAK değeri, gece 0; `gece_saatleri=None` eski davranış (gün boyu tek değer)
    gun_idx = pd.date_range("2027-12-21", periods=24, freq="h", tz="Europe/Istanbul")
    tahmin = pd.Series([0.0] * 8 + [1, 3, 5, 6, 7, 6, 5, 3, 1, 0.4] + [0.0] * 6, index=gun_idx)                 # 08:00–17:00 üretim
    eski = kg.program_uret(tahmin, kis, "U", 12.0, eak_mw=10.0)
    yeni = kg.program_uret(tahmin, kis, "U", 12.0, eak_mw=10.0, gece_saatleri=kg.gece_saatleri(kis, *konya))
    assert eski.tablo["eak_mw"].tolist() == [10.0] * 24 and eski.gece_saatleri == []                            # eski: 24 saate aynı değer
    assert yeni.tablo["eak_mw"].tolist() == [0.0] * 8 + [10.0] * 10 + [0.0] * 6 and yeni.gece_saatleri == kg.gece_saatleri(kis, *konya)
    assert yeni.tablo["kgup_mwh"].tolist() == eski.tablo["kgup_mwh"].tolist() and kg.csv_baytlari(yeni.tablo) == kg.csv_baytlari(eski.tablo)   # KGÜP dosyası aynı
    assert (yeni.uyarilar, yeni.sicrama_saatleri, yeni.eksik_saatler, yeni.kirpmalar) == (eski.uyarilar, eski.sicrama_saatleri, eski.eksik_saatler, eski.kirpmalar)
    # müşteri şablonunda EAK sütunu varsa (varsayılan TPYS şablonunda yok) KGÜP dosyasındaki o sütun da aynı saatlik EAK'yi taşır: gece 0; saat ve program aynı
    sab = kg.Sablon(sira="saat,kgup,eak")
    m_yeni, m_eski = kg.csv_metni(yeni.tablo, sab).splitlines(), kg.csv_metni(eski.tablo, sab).splitlines()
    assert m_yeni[0] == m_eski[0] == "Saat,Miktar,EAK_MW" and (m_yeni[1], m_eski[1]) == ("00:00,0,0", "00:00,0,10") and m_yeni[13] == m_eski[13] == "12:00,7,10"
    assert [x.split(",")[:2] for x in m_yeni] == [x.split(",")[:2] for x in m_eski]
    assert kg.dogrula(yeni, 12.0) == [] and (yeni.tablo["kgup_mwh"] <= yeni.tablo["eak_mw"]).all()
    dosya = kg.eak_csv_metni(yeni.tablo, 12.0).splitlines()
    eski_dosya = kg.eak_csv_metni(eski.tablo, 12.0).splitlines()
    assert eski_dosya[1:] == [f"{h},10,,2,,,," for h in range(24)]                                              # eski dosya: gece de EAK 10
    assert dosya[1:9] == [f"{h},0,,12,,,," for h in range(8)] and dosya[19:] == [f"{h},0,,12,,,," for h in range(18, 24)]   # gece: EAK 0, kurulu gücün tamamı kaynak yetersizliği
    assert dosya[9:19] == eski_dosya[9:19] == [f"{h},10,,2,,,," for h in range(8, 18)] and len(dosya) == 25       # gündüz satırları eskisiyle aynı
    assert all(sum(float(x or 0) for x in s.split(",")[1:]) == 12.0 for s in dosya[1:])                         # her saatte EAK + gerekçeler = kurulu güç
    # koruma: astronomik gece saatinde programı 0'dan büyük olan saat gece SAYILMAZ (KGÜP hiçbir zaman düşmez); üç hanede 0'a yuvarlanan program gecedir
    alaca = tahmin.copy()
    alaca.iloc[7] = 0.6
    alaca.iloc[18] = 0.0004
    k = kg.program_uret(alaca, kis, "U", 12.0, eak_mw=10.0, gece_saatleri=kg.gece_saatleri(kis, *konya))
    assert k.gece_saatleri == [0, 1, 2, 3, 4, 5, 6, 18, 19, 20, 21, 22, 23] and k.tablo["eak_mw"].iloc[7] == 10.0 and k.tablo["kgup_mwh"].iloc[7] == 0.6
    assert k.tablo["eak_mw"].iloc[18] == 0.0 and k.tablo["kgup_mwh"].iloc[18] == 0.0 and k.kirpmalar == [] and kg.dogrula(k, 12.0) == []
    assert kg.csv_baytlari(k.tablo) == kg.csv_baytlari(kg.program_uret(alaca, kis, "U", 12.0, eak_mw=10.0).tablo)
    # olayın düşürdüğü saatlik EAK serisiyle: gündüz düşüm korunur, gece 0; liste dışı saat numaraları yok sayılır; boş liste hiçbir saati sıfırlamaz
    seri = pd.Series([10.0] * 12 + [8.0] + [10.0] * 11, index=gun_idx)
    o = kg.program_uret(tahmin, kis, "U", 12.0, eak_mw=seri, gece_saatleri=[-1, 0, 23, 24, 99])
    assert o.tablo["eak_mw"].tolist() == [0.0] + [10.0] * 11 + [8.0] + [10.0] * 10 + [0.0] and o.gece_saatleri == [0, 23]
    assert kg.program_uret(tahmin, kis, "U", 12.0, eak_mw=10.0, gece_saatleri=[]).tablo.equals(eski.tablo)
    # kurum teyidi: gece kuralı ürün varsayılanıdır; TEİAŞ teyidi alınana kadar not durur ve geri düşüm notu dosyanın hâlini açıkça söyler
    assert "TEİAŞ teyidi yok" in kg.EAK_GECE_NOTU and "ürün varsayılanı" in kg.EAK_GECE_NOTU and "kaynak yetersizliği" in kg.EAK_GECE_NOTU
    assert "24 saatin hepsinde aynı EAK değeri" in kg.EAK_GECE_KONUM_YOK_NOTU and "0 yazılmadı" in kg.EAK_GECE_KONUM_YOK_NOTU
    assert "TEİAŞ teyidi yok" in kg.eak_csv_metni.__doc__ and "TEİAŞ teyidi yok" in kg.__doc__


def test_tpys_kgup_ogrenme_ve_geri_okuma():
    """Resmî KGUP.csv öğretilince varsayılanla aynı biçim çıkar; arşiv okuyucu «HH:00» saati ve eski «;» dosyasını da okur."""
    from pvquant.services import kgup_arsiv_service as ka
    s = kg.sablon_ogren((TPYS / "KGUP.csv").read_bytes(), "KGUP.csv")["sablon"]
    assert s["ayrac"] == "," and s["ondalik"] == "." and s["saat_bicim"] == "%H:00" and s["bom"] == "" and s["kesir"] == "3" and s["sira"] == "saat,kgup" and s["kgup"] == "Miktar"
    t = ka.csv_oku((TPYS / "KGUP.csv").read_bytes())
    assert t["saat"].tolist() == list(range(24)) and float(t["kgup_mwh"].sum()) == 0.0
    eski = ("Tarih;Saat;UEVCB;KGUP_MWh;EAK_MW\n" + "\n".join(f"25.10.2026;{h};U;1,250;9,000" for h in range(24)) + "\n").encode("utf-8-sig")
    t2 = ka.csv_oku(eski)
    assert abs(float(t2["kgup_mwh"].sum()) - 30.0) < 1e-6 and t2["eak_mw"][0] == 9.0
    # v2.506–v2.511 arasında öğrenilmiş şablon (saat_bicim/bom yok): tam sayı saat ve BOM korunur
    sab = kg.Sablon.params_json_dan({"kgup_sablon": {"ayrac": ";", "ondalik": ",", "sira": "saat,kgup", "kgup": "KGÜP (MWh)"}})
    b = kg.csv_baytlari(_sifir(), sab)
    assert b.startswith(b"\xef\xbb\xbf") and b.decode("utf-8-sig").splitlines()[1] == "0;0,000"
