"""P6 6.2 — portföy KGÜP/EAK. PT-201…211 (teknik/06), KT-201…217 (kabul testleri) ve girdiler/01_program.csv beklentileri.
Saf testler DB'siz; `test_db_*` gerçek ürün yolunu (servis + API + RLS + yalnız ekleme) sınar. Veriler SENTETİKTİR. Tek santral üretim dosyaları değişmez."""
from __future__ import annotations

import csv
import io
import json
import zipfile
from datetime import date, datetime
from pathlib import Path

import pandas as pd
import pytest

from pvquant.ext.platform import p6_program as pp
from pvquant.ext.platform import p6_saatler as ps
from pvquant.ext.turkiye import kgup as kg

G = date(2026, 12, 15)
VERI = Path(__file__).parent / "data" / "p6"
BEKLENEN = json.loads((VERI / "00_beklenen.json").read_text(encoding="utf-8"))["program"]


def uye(ad="S1", uevcb="001", kgup=None, saat12=None, eak=7.0, kaynak="eak_alani", kap=10.0, ac=10.0, **kw):
    k = list(kgup) if kgup is not None else [0.0] * 24
    if saat12 is not None:
        k[12] = saat12
    return {"plant_id": kw.pop("plant_id", ad), "ad": ad, "uevcb": uevcb, "uevcb_dogrulama": kw.pop("dogrulama", "dogrulandi"), "kurulu_guc_mw": kap, "ac_mw": ac,
            "eak": {"eak_mw": eak, "kaynak": kaynak}, "kgup_mw": k, "veri": {"tur": "yerel", "neden": None}, "uyelik_onay": "onaylandi", **kw}


def kodlar(s, i=0):
    return [e["kod"] for e in s["uyeler"][i]["engeller"]]


# ------------------------------------------------------------------------------------------------ PT-201…211
def test_pt201_pt206_kt207_kgup_eak_asimi_engellenir_kirpma_yok():
    s = pp.sonuc_kur([uye(saat12=8.0)], G)
    u = s["uyeler"][0]
    assert s["durum"] == "engelli" and u["ihlaller"] == [{"saat": 12, "kgup_mw": 8.0, "eak_mw": 7.0, "fark_mw": 1.0}] and kodlar(s) == ["kgup_eak_asimi"]
    assert u["saatler"][12] == {"saat": 12, "kgup_mw": 8.0, "eak_mw": 7.0}                       # değer sessizce 7'ye inmedi
    assert s["birimler"][0]["dosyalar"] is None and s["birimler"][0]["saatler"] is None and s["uzlasma"]["portfoy_toplami_mwh"] is None
    assert "12:00" in u["engeller"][0]["metin"] and "fark 1 MW" in u["engeller"][0]["metin"] and "kendiliğinden düşürülmez" in u["engeller"][0]["metin"]
    with pytest.raises(pp.ProgramEngeli):
        pp.zip_yaz(s)
    with pytest.raises(pp.ProgramEngeli):
        pp.zip_yaz(s, kismi=True)                                                                 # tamamlanan birim de yok
    # K-3: sınırla/kırp eylemi yok; sonuç yalnız «beklemede» der
    assert s["k3"]["durum"] == "beklemede" and not [ad for ad in dir(pp) if "kirp" in ad.lower() or "sinirla" in ad.lower()]
    assert "sinirla" not in json.dumps(s, ensure_ascii=False) and "revizyon oluşturulmaz" in s["k3"]["not"]


@pytest.mark.parametrize("kaynak", ["kurulu_guc", "kurulu_guc+olay"])
def test_pt202_kt206_eak_kaynagi_kurulu_guc_ise_eksik(kaynak):
    s = pp.sonuc_kur([uye(saat12=5.0, eak=10.0, kaynak=kaynak, ac=None)], G)
    u = s["uyeler"][0]
    assert s["durum"] == "engelli" and "eak_kaynagi_eksik" in kodlar(s) and u["eak"]["gecerli"] is False and u["eak"]["kok"] == "kurulu_guc"
    assert all(r["eak_mw"] is None for r in u["saatler"]) and s["birimler"][0]["dosyalar"] is None            # EAK 10 MW YAPILMADI
    assert "EAK kaynağı eksik" in u["engeller"][0]["metin"] and "EAK yerine yazılmaz" in u["engeller"][0]["metin"]


@pytest.mark.parametrize("kaynak", ["gecici", "eak_alani", "ac_tavani", "eak_alani+olay", "gecici+olay"])
def test_kabul_edilen_eak_kokleri(kaynak):
    s = pp.sonuc_kur([uye(saat12=5.0, kaynak=kaynak)], G)
    assert s["durum"] == "tamam" and s["uyeler"][0]["eak"]["gecerli"] is True and s["uyeler"][0]["eak"]["kaynak"] == kaynak


def test_pt203_bos_eak_saati_kurulu_gucle_doldurulmaz():
    e = [7.0] * 24; e[12] = None
    s = pp.sonuc_kur([uye(saat12=5.0, eak_saatlik_mw=e)], G)
    u = s["uyeler"][0]
    assert s["durum"] == "engelli" and u["eksik_eak_saatleri"] == [12] and u["saatler"][12]["eak_mw"] is None and kodlar(s) == ["eksik_eak"]
    assert "12:00" in u["engeller"][0]["metin"] and "doldurulmaz" in u["engeller"][0]["metin"]


def test_pt204_pt205_uc_haneye_yuvarlayip_karsilastirma():
    gecer = pp.sonuc_kur([uye(saat12=7.0004)], G)
    assert gecer["durum"] == "tamam" and gecer["birimler"][0]["saatler"][12] == {"saat": 12, "kgup_mw": 7.0, "eak_mw": 7.0}
    assert "12:00,7\n" in gecer["birimler"][0]["dosyalar"]["kgup"]["icerik"]
    kalir = pp.sonuc_kur([uye(saat12=7.0006)], G)
    assert kalir["durum"] == "engelli" and kalir["uyeler"][0]["ihlaller"] == [{"saat": 12, "kgup_mw": 7.001, "eak_mw": 7.0, "fark_mw": 0.001}]


def test_pt207_ac_sinirinin_ustunde_eak_uyari_ve_dc_notu():
    s = pp.sonuc_kur([uye(saat12=5.0, eak=11.0, kap=12.0, ac=10.0)], G)
    assert s["durum"] == "tamam" and any("EAK, AC sınırının üstünde" in w and "EAK 11 MW" in w and "AC sınırı 10 MW" in w for w in s["uyeler"][0]["uyarilar"])
    assert s["uyeler"][0]["kapasite"]["kaynak"] == "AC sınırı" and s["birimler"][0]["saatler"][12]["eak_mw"] == 11.0          # uyarı; değer değişmedi
    dc = pp.sonuc_kur([uye(saat12=5.0, ac=None)], G)
    assert dc["uyeler"][0]["kapasite"]["kaynak"] == "DC güç" and any("Kapasite kaynağı DC güç" in w for w in dc["uyeler"][0]["uyarilar"])
    # program güce göre kırpılmaz: kurulu gücün üstündeki program engeldir, değer olduğu gibi listelenir
    ust = pp.sonuc_kur([uye(saat12=12.5, eak=20.0, kap=10.0, eak_saatlik_mw=[20.0] * 24)], G)
    assert ust["durum"] == "engelli" and "kapasite_asimi" in kodlar(ust) and ust["uyeler"][0]["saatler"][12]["kgup_mw"] == 12.5


def test_pt208_pt209_kt204_kt205_eksik_uye_eksik_saat_ve_gercek_sifir():
    bos = uye("S2", "002"); bos["kgup_mw"] = [None] * 24
    s = pp.sonuc_kur([uye(saat12=5.0), bos], G)
    uz = s["uzlasma"]
    assert s["durum"] == "kismi" and uz["kapsam"] == "1/2" and uz["portfoy_toplami_mwh"] is None and uz["birim_toplami_mwh"] is None and uz["kismi_toplam_mwh"] == 5.0
    assert "0 sayılmadı" in uz["kismi_not"] and s["uyeler"][1]["toplam_mwh"] is None and s["uyeler"][1]["saatler"][12]["kgup_mw"] is None
    with pytest.raises(pp.ProgramEngeli):
        pp.zip_yaz(s)
    # KT-204: 13:00 için tahmin yok → dosya yok, 0 yazılmaz, saat listelenir
    k = [0.0] * 24; k[12] = 4.0; k[13] = None
    e13 = pp.sonuc_kur([uye(kgup=k)], G)
    assert e13["durum"] == "engelli" and e13["uyeler"][0]["eksik_program_saatleri"] == [13] and "13:00" in e13["uyeler"][0]["engeller"][0]["metin"]
    assert "0 yazılmaz" in e13["uyeler"][0]["engeller"][0]["metin"] and e13["uyeler"][0]["saatler"][13]["kgup_mw"] is None and e13["birimler"][0]["dosyalar"] is None
    # PT-209 / KT-205: gece gerçek 0 yazılır, eksik sayılmaz, satır atlanmaz
    tam = pp.sonuc_kur([uye(saat12=5.0)], G)
    assert tam["durum"] == "tamam" and tam["uyeler"][0]["eksik_program_saatleri"] == [] and tam["uyeler"][0]["saatler"][0]["kgup_mw"] == 0.0
    hatlar = tam["birimler"][0]["dosyalar"]["kgup"]["icerik"].splitlines()
    assert hatlar[1] == "00:00,0" and len(hatlar) == 25 and tam["uzlasma"]["kapsam"] == "1/1" and tam["uzlasma"]["portfoy_toplami_mwh"] == 5.0


def test_pt211_olayin_dusurdugu_eak_ayni_denetime_girer():
    olay = {12: {"toplam_mw": 2.0, "gerekce": {"dissal": 2.0}}}
    s = pp.sonuc_kur([uye(saat12=8.0, eak=9.0, kaynak="eak_alani", olay=olay)], G)
    u = s["uyeler"][0]
    assert u["eak"]["kaynak"] == "eak_alani+olay" and u["eak"]["gecerli"] is True and u["saatler"][12]["eak_mw"] == 7.0 and u["saatler"][11]["eak_mw"] == 9.0
    assert s["durum"] == "engelli" and u["ihlaller"] == [{"saat": 12, "kgup_mw": 8.0, "eak_mw": 7.0, "fark_mw": 1.0}]
    gecer = pp.sonuc_kur([uye(saat12=7.0, eak=9.0, kaynak="eak_alani", olay=olay)], G)
    satir12 = gecer["birimler"][0]["dosyalar"]["eak"]["icerik"].split("\r\n")[13].split(",")
    assert gecer["durum"] == "tamam" and satir12[0] == "12" and satir12[1] == "7" and satir12[kg.EAK_KOLONLAR.index("dissal")] == "2"     # olay gerekçesi kendi sütununda


# ------------------------------------------------------------------------------------------------ KT-201…217
def test_kt201_kt202_kurum_dosyalari_tek_santral_bicimiyle_ayni():
    k = [0.0] * 6 + [0.5, 1.2, 2.5, 3.75, 4.0, 4.5, 5.0, 4.5, 4.0, 3.0, 2.0, 1.0] + [0.0] * 6
    s = pp.sonuc_kur([uye(kgup=k)], G)
    d = s["birimler"][0]["dosyalar"]; kgup = d["kgup"]["icerik"].encode(); eak = d["eak"]["icerik"].encode()
    hat = kgup.decode().split("\n")
    assert hat[0] == "Saat,Miktar" and len(hat) == 26 and hat[-1] == "" and hat[1].startswith("00:00,") and hat[24].startswith("23:00,")
    assert b"\r" not in kgup and not kgup.startswith(b"\xef\xbb\xbf")
    eh = eak.decode().split("\r\n")
    assert eh[0] == "Saat,Miktar,ic_tuketim,kaynak_yetersizligi,iklim_verim,mucbir,dissal,guvenlik" and len(eh) == 26 and eh[-1] == ""
    assert [x.split(",")[0] for x in eh[1:25]] == [str(h) for h in range(24)] and all(len(x.split(",")) == 8 for x in eh[1:25]) and not eak.startswith(b"\xef\xbb\xbf")
    # aynı girdiyle tek santral üretim işlevlerinin baytları (mevcut kod; değişmedi)
    son = kg.program_uret(pd.Series(k, index=kg.piyasa_gunu(G.isoformat())), G.isoformat(), "001", 10.0, eak_mw=7.0)
    assert kgup == kg.csv_baytlari(son.tablo, kg.Sablon()) and eak == kg.eak_csv_metni(son.tablo, 10.0).encode()
    assert d["kgup"]["etiket"] == d["eak"]["etiket"] == "Resmî şablona uygun, TPYS kabulü denenmedi" and d["kgup"]["yol"] == "UEVCB_001/KGUP.csv"
    # depodaki TPYS örnekleriyle aynı başlık ve satır sonu
    ornek = (Path(__file__).parent / "data" / "tpys" / "KGUP.csv").read_bytes(); ornek_eak = (Path(__file__).parent / "data" / "tpys" / "EAK.csv").read_bytes()
    assert kgup.split(b"\n")[0] == ornek.split(b"\n")[0] and eak.split(b"\r\n")[0] == ornek_eak.split(b"\r\n")[0]
    # 01.01.2027 — gece kuralı portföyde tek santral yoluyla AYNI hesap: üyenin gece saatlerinde (konumundan) EAK 0, kurulu gücün tamamı kaynak
    # yetersizliği; programı 0'dan büyük saat gece sayılmaz (06:00 astronomik gece ama programı 0,5 MW), program ve KGÜP dosyası değişmez
    gece = kg.gece_saatleri(G, 37.0, 32.0)
    assert gece == [0, 1, 2, 3, 4, 5, 6, 18, 19, 20, 21, 22, 23]
    sg = pp.sonuc_kur([uye(kgup=k, gece_saatleri=gece)], G)
    ug, bg = sg["uyeler"][0], sg["birimler"][0]
    assert sg["durum"] == "tamam" and [x["eak_mw"] for x in ug["saatler"]] == [0.0] * 6 + [7.0] * 12 + [0.0] * 6 and ug["engeller"] == []
    assert [x["kgup_mw"] for x in ug["saatler"]] == [x["kgup_mw"] for x in s["uyeler"][0]["saatler"]] and bg["dosyalar"]["kgup"]["icerik"].encode() == kgup
    son_g = kg.program_uret(pd.Series(k, index=kg.piyasa_gunu(G.isoformat())), G.isoformat(), "001", 10.0, eak_mw=7.0, gece_saatleri=gece)
    assert bg["dosyalar"]["eak"]["icerik"] == kg.eak_csv_metni(son_g.tablo, 10.0) != eak.decode()                 # tek santral dosyasıyla bayt düzeyinde aynı
    eg = bg["dosyalar"]["eak"]["icerik"].split("\r\n")
    assert eg[1] == "0,0,,10,,,," and eg[7] == "6,7,,3,,,," and eg[13] == "12,7,,3,,,," and eg[19] == "18,0,,10,,,," and eg[24] == "23,0,,10,,,,"
    assert (s["birimler"][0]["eak_mw_saat_toplami"], bg["eak_mw_saat_toplami"], bg["toplam_mwh"]) == (168.0, 84.0, s["birimler"][0]["toplam_mwh"])
    assert kg.EAK_GECE_KONUM_YOK_NOTU not in ug["uyarilar"] and not any("toplamı kurulu güce" in w for w in bg["uyarilar"])
    # geri düşüm: konum okunamadı (anahtar var, değer None) → gece ayrımı yok, dosya eskisi gibi ve üye uyarısında yazılı; anahtar hiç yoksa uyarı da yok
    sn = pp.sonuc_kur([uye(kgup=k, gece_saatleri=None)], G)
    assert sn["birimler"][0]["dosyalar"]["eak"]["icerik"].encode() == eak and kg.EAK_GECE_KONUM_YOK_NOTU in sn["uyeler"][0]["uyarilar"]
    assert kg.EAK_GECE_KONUM_YOK_NOTU not in s["uyeler"][0]["uyarilar"] and sn["durum"] == "tamam"
    # açık saatlik EAK serisi çağıranın beyanıdır: gece kuralı uygulanmaz
    sa = pp.sonuc_kur([uye(kgup=k, eak_saatlik_mw=[7.0] * 24, gece_saatleri=gece)], G)
    assert [x["eak_mw"] for x in sa["uyeler"][0]["saatler"]] == [7.0] * 24


def test_kt203_iki_uevcb_dort_dosya_kontrol_listesi_ve_calisma_etiketi():
    s = pp.sonuc_kur([uye("A santrali", "UEVCB-A", saat12=3.0), uye("B santrali", "UEVCB-B", saat12=4.0)], G, portfoy={"ad": "Sentetik"})
    z = pp.zip_yaz(s)
    with zipfile.ZipFile(io.BytesIO(z)) as zf:
        adlar = zf.namelist(); kontrol = zf.read("KONTROL.txt").decode()
        assert adlar == ["UEVCB_UEVCB-A/KGUP.csv", "UEVCB_UEVCB-A/EAK.csv", "UEVCB_UEVCB-B/KGUP.csv", "UEVCB_UEVCB-B/EAK.csv", "KONTROL.txt"]
        assert zf.read("UEVCB_UEVCB-A/KGUP.csv") != zf.read("UEVCB_UEVCB-B/KGUP.csv")                     # aynı adlı dosyalar ayrı birim dizininde
    assert "Resmî şablona uygun, TPYS kabulü denenmedi" in kontrol and "önce UEVÇB'yi ve geçerlilik tarihini seçin" in kontrol and "Portföy toplamı: 7 MWh" in kontrol
    assert all(s["birimler"][i]["dosyalar"][t]["sha256"] in kontrol for i in (0, 1) for t in ("kgup", "eak")) and "iletmez" in kontrol
    assert z == pp.zip_yaz(s)                                                                             # aynı kayıt → aynı baytlar
    c = pp.calisma_csv(s).decode("utf-8-sig")
    assert c.startswith("# PVQuant çalışma dosyası, TPYS'ye yüklenmez\n") and "UEVCB-A;A santrali;12:00;3;7;tamam" in c and "calisma" not in "".join(adlar).lower()
    x = pp.calisma_xlsx(s)
    from openpyxl import load_workbook
    wb = load_workbook(io.BytesIO(x))
    assert wb.sheetnames == ["Çalışma", "Birimler", "Eksikler"] and all(ws.sheet_state == "visible" for ws in wb.worksheets)
    assert wb["Çalışma"]["A1"].value == "PVQuant çalışma dosyası, TPYS'ye yüklenmez"


def test_kt208_eksik_kapasite_gerekcesi_ve_toplam_uyarisi():
    s = pp.sonuc_kur([uye(saat12=5.0, eak=8.0, kap=10.0)], G)
    eak = s["birimler"][0]["dosyalar"]["eak"]["icerik"]
    r12 = dict(zip(kg.EAK_KOLONLAR, eak.split("\r\n")[13].split(","), strict=True))
    assert r12["Miktar"] == "8" and r12["kaynak_yetersizligi"] == "2" and r12["ic_tuketim"] == "" and r12["dissal"] == ""
    assert pp.eak_gerekce_denetimi(eak, 10.0) == [] and not [w for w in s["birimler"][0]["uyarilar"] if "eşit değil" in w]
    bozuk = eak.replace("12,8,,2,", "12,8,,1,")
    uy = pp.eak_gerekce_denetimi(bozuk, 10.0)
    assert len(uy) == 1 and "12:00" in uy[0] and "eşit değil" in uy[0]                                     # uyarı; engel değil


def test_kt209_kt210_topluluk_alt_birim_toplami_ve_sira():
    a = uye("A", "ALT-1", saat12=1.234); b = uye("B", "ALT-2", saat12=2.345)
    s = pp.sonuc_kur([a, b], G, topluluk={"kod": "TOP-1", "alt": ["ALT-1", "ALT-2"]})
    t = s["topluluk"]
    assert s["durum"] == "tamam" and t["durum"] == "tamam" and t["saatler"][12]["kgup_mw"] == 3.579 and t["saatler"][12]["eak_mw"] == 14.0
    assert "12:00,3.579\n" in t["dosyalar"]["kgup"]["icerik"] and "elle değiştirilemez" in t["not"] and "önce alt birimler" in t["not"]
    with zipfile.ZipFile(io.BytesIO(pp.zip_yaz(s))) as zf:
        assert zf.namelist()[-3:] == ["TOPLULUK_TOP-1/KGUP.csv", "TOPLULUK_TOP-1/EAK.csv", "KONTROL.txt"]      # önce alt birimler, sonra topluluk
    # topluluk değeri alt dosyalara YAZILAN (yuvarlanmış) değerlerin toplamıdır
    y = pp.sonuc_kur([uye("A", "ALT-1", saat12=1.2344), uye("B", "ALT-2", saat12=2.3454)], G, topluluk={"kod": "TOP-1", "alt": ["ALT-1", "ALT-2"]})
    assert y["topluluk"]["saatler"][12]["kgup_mw"] == 3.579
    # KT-210: bir alt birim eksik → topluluk dosyası yok, eksik sayısı yazılır
    eksik = uye("B", "ALT-2"); eksik["kgup_mw"] = [None] * 24
    e = pp.sonuc_kur([a, eksik], G, topluluk={"kod": "TOP-1", "alt": ["ALT-1", "ALT-2"]})
    assert e["topluluk"]["durum"] == "engelli" and e["topluluk"]["dosyalar"] is None and e["topluluk"]["eksik_alt"] == ["ALT-2"]
    assert "1 alt UEVÇB'nin verisi eksik" in e["topluluk"]["engeller"][0]["metin"] and e["durum"] == "kismi"
    with zipfile.ZipFile(io.BytesIO(pp.zip_yaz(e, kismi=True))) as zf:
        assert zf.namelist() == ["UEVCB_ALT-1/KGUP.csv", "UEVCB_ALT-1/EAK.csv", "KONTROL.txt"] and "KISMİ İNDİRME" in zf.read("KONTROL.txt").decode()
    tanimsiz = pp.sonuc_kur([a], G, topluluk={"kod": "TOP-1", "alt": ["ALT-1", "ALT-9"]})
    assert tanimsiz["topluluk"]["eksik_alt"] == ["ALT-9"] and tanimsiz["durum"] == "kismi"                   # alt birim tamam ama topluluk eksik → portföy tamam değil
    for bozuk in ({"kod": "", "alt": ["ALT-1"]}, {"kod": "T", "alt": []}, {"kod": "T", "alt": ["ALT-1", "ALT-1"]}, {"kod": "ALT-1", "alt": ["ALT-1"]}):
        with pytest.raises(pp.ProgramHatasi):
            pp.sonuc_kur([a], G, topluluk=bozuk)


def test_kt211_kt212_son_saatler_tarihli_ayardan():
    assert ps.son_saat(G, "tpys")["saat"] == "15:30" and ps.son_saat(G, "tpys")["an_tsi"] == "2026-12-14T15:30+03:00" and ps.son_saat(G, "tpys")["kaynak"] == "kural sicili"
    assert ps.son_saat(G, "bytm")["saat"] == "14:30" and ps.son_saat(G, "bytm")["an_tsi"] == "2026-12-14T14:30+03:00"
    assert ps.son_saat(date(2024, 6, 1), "tpys")["saat"] == "16:00"                                          # tarihli: 2025 öncesi teslim günü
    kayit = [{"ad": "byt_son_saat", "deger": "14:00", "gecerli_bas": "2027-03-01", "kaynak": "sentetik duyuru", "portfoy_id": None, "olusturma_zamani": "1"},
             {"ad": "profil", "deger": "bytm", "gecerli_bas": "2027-01-01", "kaynak": "sentetik", "portfoy_id": "P1", "olusturma_zamani": "2"}]
    assert ps.son_saat(date(2027, 2, 28), "bytm", kayit)["saat"] == "14:30" and ps.son_saat(date(2027, 3, 1), "bytm", kayit)["saat"] == "14:00"
    assert ps.son_saat(date(2027, 3, 1), "bytm", kayit)["varsayilan"] is False and ps.son_saat(date(2027, 3, 1), None, kayit, "P1")["profil"] == "bytm"
    assert ps.son_saat(date(2027, 3, 1), None, kayit, "P2")["profil"] == "tpys"                              # başka portföye özel kayıt taşınmaz
    assert ps.gun_ici_son_an(datetime(2026, 12, 15, 12, 0))["saat"] == "11:30"                               # KT-212
    assert ps.gun_ici_son_an(datetime(2026, 12, 15, 0, 0))["son_an_tsi"] == "2026-12-14T23:30+03:00"
    # D-25: GÖP ötelemesi 0–105 dk, 2027'den itibaren; KGÜP/EAK son saatini kaydırmaz
    assert ps.ayar_dogrula("gop_oteleme_dk", "105", date(2027, 1, 5)) == "105"
    for d, g in (("106", date(2027, 1, 5)), ("-1", date(2027, 1, 5)), ("30", date(2026, 12, 20)), ("10.5", date(2027, 1, 5))):
        with pytest.raises(ps.AyarHatasi):
            ps.ayar_dogrula("gop_oteleme_dk", d, g)
    ot = [{"ad": "gop_oteleme_dk", "deger": "45", "gecerli_bas": "2027-01-09", "kaynak": "sentetik duyuru", "portfoy_id": None, "olusturma_zamani": "1"}]
    assert ps.gop_oteleme(date(2027, 1, 10), ot)["dakika"] == 45 and "son saati ötelenmedi" in ps.gop_oteleme(date(2027, 1, 10), ot)["not"]
    assert ps.gop_oteleme(date(2027, 1, 11), ot)["dakika"] == 0 and ps.son_saat(date(2027, 1, 10), "tpys", ot)["saat"] == "15:30"
    for ad, d in (("kgup_son_saat", "25:00"), ("profil", "faks"), ("fark_esigi_pct", "0"), ("bitis_uyari_gun", "0"), ("bilinmeyen", "1")):
        with pytest.raises(ps.AyarHatasi):
            ps.ayar_dogrula(ad, d)


def test_kt213_15_dakikalik_ic_hazirlik_enerjiyi_korur_tpys_dosyasi_degil():
    assert pp.enerji_mwh(80, 60) == 80 and pp.enerji_mwh(80, 15) == 20 and sum(pp.enerji_mwh(80, 15) for _ in range(4)) == 80
    s = pp.sonuc_kur([uye(saat12=5.0, kap=100.0, ac=100.0, eak=90.0, kgup=[0.0] * 11 + [80.0, 80.0] + [0.0] * 11)], date(2027, 6, 1))
    satir = pp.ceyrek_satirlari(s)
    assert len(satir) == 96 and satir[48]["baslangic_tsi"] == "2027-06-01T12:00:00+03:00" and satir[48]["sure_dk"] == 15 and satir[48]["kgup_mw"] == 5.0
    assert [r["kgup_mwh"] for r in satir[44:48]] == [20.0] * 4 and abs(sum(r["kgup_mwh"] for r in satir) - s["uzlasma"]["portfoy_toplami_mwh"]) < 1e-9
    c = pp.ceyrek_csv(s).decode("utf-8-sig")
    assert c.startswith("# 15 dakikalık iç hazırlık verisi; TPYS dosyası değildir\n# PVQuant çalışma dosyası, TPYS'ye yüklenmez\n") and c.count("\n") == 4 + 1 + 96
    with zipfile.ZipFile(io.BytesIO(pp.zip_yaz(s))) as zf:                                                  # kurum ZIP'inde 96 satırlı dosya yok
        assert all(zf.read(ad).decode().count("\n") == 25 for ad in zf.namelist() if ad.endswith(".csv"))


def test_kt214_isaret_uretimde_eksi_ve_tuketim_birimi_reddedilir():
    s = pp.sonuc_kur([uye(saat12=-1.0)], G)
    assert s["durum"] == "engelli" and "isaret" in kodlar(s) and "0'dan küçük olamaz" in s["uyeler"][0]["engeller"][0]["metin"]
    t = pp.sonuc_kur([uye(saat12=1.0, yon="tuketim")], G)
    assert t["durum"] == "engelli" and "yon_desteklenmiyor" in kodlar(t) and t["birimler"][0]["dosyalar"] is None


def test_kt215_dagitimdan_bagli_lisanssiz_santral_adina_dosya_uretilmez():
    ls = uye("Çatı GES", "U-9", saat12=0.4, kap=1.0, ac=1.0, eak=1.0, kaynak="ac_tavani", segment="lisanssiz_dagitim", tpys=False, sorumlu="Örnek Görevli Tedarik A.Ş.")
    s = pp.sonuc_kur([uye(saat12=5.0), ls], G)
    u = next(x for x in s["uyeler"] if x["ad"] == "Çatı GES")
    assert u["durum"] == "kapsam_disi" and [b["uevcb"] for b in s["birimler"]] == ["001"] and s["durum"] == "tamam" and s["uzlasma"]["kapsam"] == "1/1"
    assert s["uzlasma"]["kapsam_disi_uye"] == 1 and s["uzlasma"]["portfoy_toplami_mwh"] == 5.0
    e = next(x for x in s["eksikler"] if x["kod"] == "kapsam_disi")
    assert "Santral adına TPYS dosyası üretilmez" in e["metin"] and "Örnek Görevli Tedarik A.Ş." in e["metin"]
    with zipfile.ZipFile(io.BytesIO(pp.zip_yaz(s))) as zf:
        assert not [ad for ad in zf.namelist() if "U-9" in ad]
    yalniz = pp.sonuc_kur([ls], G)
    assert yalniz["durum"] == "bos" and yalniz["birimler"] == []


def test_kt217_durum_indirildi_kabul_ifadesi_yok():
    s = pp.sonuc_kur([uye(saat12=5.0)], G)
    metin = (json.dumps(s, ensure_ascii=False) + pp.kontrol_listesi(s) + pp.calisma_csv(s).decode("utf-8-sig")).lower()
    assert pp.DURUM_INDIRILDI == "indirildi" and "kabul etti" not in metin and "teslim edildi" not in metin and "durum en çok «indirildi» olur" in metin
    assert s["etiket"] == "Taslak (hesaplanan); bildirilen program değildir"


def test_cok_santralli_birim_yalniz_dogrulanmis_eslemeyle_ve_kod_metindir():
    a = uye("GES Bir", "007", saat12=1.111, plant_id="p1"); b = uye("GES İki", "007", saat12=2.222, plant_id="p2")
    s = pp.sonuc_kur([a, b], G)
    birim = s["birimler"][0]
    assert len(s["birimler"]) == 1 and birim["esleme"] == "doğrulanmış birleşim" and birim["uyeler"] == ["p1", "p2"] and birim["saatler"][12] == {"saat": 12, "kgup_mw": 3.333, "eak_mw": 14.0}
    assert birim["kurulu_guc_mw"] == 20.0 and s["uzlasma"]["tutarli"] is True and s["uzlasma"]["birim_eksi_uye_mwh"] == 0.0 and s["uzlasma"]["portfoy_toplami_mwh"] == 3.333
    assert "12,14,,6," in birim["dosyalar"]["eak"]["icerik"]                                                 # birim EAK'si ve gerekçe farkı birim kurulu gücüne göre
    beyan = pp.sonuc_kur([a, {**b, "uevcb_dogrulama": "beyan"}], G)
    assert beyan["durum"] == "engelli" and beyan["birimler"][0]["engeller"][0]["kod"] == "esleme_dogrulanmadi" and beyan["birimler"][0]["dosyalar"] is None
    # «007» ile «7» ayrı birimdir; aynı adlı iki santral ayrı kodla ayrı birimdir
    ayri = pp.sonuc_kur([uye("Aynı Ad", "007", saat12=1.0, plant_id="p1"), uye("Aynı Ad", "7", saat12=2.0, plant_id="p2")], G)
    assert [x["uevcb"] for x in ayri["birimler"]] == ["007", "7"] and [x["dizin"] for x in ayri["birimler"]] == ["UEVCB_007", "UEVCB_7"]
    assert pp.dizin_adi("UEVCB", "A/B") != pp.dizin_adi("UEVCB", "A_B") and "/" not in pp.dizin_adi("UEVCB", "A/B")[6:]
    kimliksiz = pp.sonuc_kur([uye("Kodsuz", None, saat12=1.0)], G)
    assert kimliksiz["durum"] == "engelli" and kodlar(kimliksiz) == ["kimlik_eksik"] and kimliksiz["birimler"] == []
    onaysiz = pp.sonuc_kur([uye(saat12=1.0, uyelik_onay="bekliyor")], G)
    assert onaysiz["durum"] == "engelli" and "uyelik_onaysiz" in kodlar(onaysiz)
    yetkisiz = uye(saat12=1.0); yetkisiz["veri"] = {"tur": "yok", "neden": "izin_iptal"}
    y = pp.sonuc_kur([yetkisiz], G)
    assert y["durum"] == "engelli" and kodlar(y) == ["veri_yok"] and all(r["kgup_mw"] is None for r in y["uyeler"][0]["saatler"])


# ------------------------------------------------------------------------------------------------ girdiler/01_program.csv
def _program_csv():
    satirlar = list(csv.DictReader((VERI / "01_program.csv").open(encoding="utf-8")))
    uyeler: dict[str, dict] = {}
    for r in satirlar:
        u = uyeler.setdefault(r["santral"], {"uevcb": r["uevcb"], "kgup": [None] * 24, "eak": [None] * 24})
        h = int(r["baslangic_tsi"][11:13]); u["kgup"][h] = float(r["kgup_mw"]); u["eak"][h] = float(r["eak_mw"])
    return satirlar, uyeler


def _program_uyeleri(uyeler, **kw):
    return [uye(ad, u["uevcb"], kgup=u["kgup"], kap=max(u["eak"]), ac=max(u["eak"]), eak=max(u["eak"]), kaynak="ac_tavani", eak_saatlik_mw=u["eak"], dogrulama="belgeli", **kw)
            for ad, u in uyeler.items()]


def test_program_csv_beklenen_toplamlar_ceyrek_ve_kismi():
    satirlar, uyeler = _program_csv()
    assert len(satirlar) == BEKLENEN["satir"] and {u["uevcb"] for u in uyeler.values()} == {"001", "002", "003"}      # kodlar metin, baştaki sıfır korunur
    s = pp.sonuc_kur(_program_uyeleri(uyeler), G)
    assert s["durum"] == "tamam" and {b["uevcb"]: f"{b['toplam_mwh']:.3f}" for b in s["birimler"]} == BEKLENEN["uevcb_mwh"]
    assert f"{s['uzlasma']['portfoy_toplami_mwh']:.3f}" == BEKLENEN["kgup_mwh"] and f"{sum(b['eak_mw_saat_toplami'] for b in s['birimler']):.3f}" == BEKLENEN["eak_mw_saat_toplami"]
    assert s["uzlasma"]["uye_toplami_mwh"] == s["uzlasma"]["birim_toplami_mwh"] == s["uzlasma"]["portfoy_toplami_mwh"] and s["uzlasma"]["kapsam"] == "3/3"
    assert s["birimler"][1]["saatler"][12] == {"saat": 12, "kgup_mw": 0.5, "eak_mw": 0.5}                             # 002: EAK kısıntısı
    c = pp.ceyrek_satirlari(s)
    assert len(c) == BEKLENEN["ceyrek_satir"]
    for kod, beklenen in BEKLENEN["uevcb_mwh"].items():                                                              # 15 dk çıktıda saatlik enerji korunur
        assert abs(sum(r["kgup_mwh"] for r in c if r["uevcb"] == kod) - float(beklenen)) < 1e-9
    # bir saat silinince kısmi; eksik KGÜP için 0 kullanılmaz
    uyeler["S03"]["kgup"][12] = None
    k = pp.sonuc_kur(_program_uyeleri(uyeler), G)
    assert k["durum"] == "kismi" and k["uzlasma"]["kapsam"] == "2/3" and k["uzlasma"]["portfoy_toplami_mwh"] is None and k["uzlasma"]["kismi_toplam_mwh"] == 9.68
    assert k["uyeler"][2]["saatler"][12]["kgup_mw"] is None and k["birimler"][2]["dosyalar"] is None and [b["durum"] for b in k["birimler"]] == ["tamam", "tamam", "engelli"]
    assert pp.icerik_ozeti(s) != pp.icerik_ozeti(k) and pp.icerik_ozeti(s) == pp.icerik_ozeti(pp.sonuc_kur(_program_uyeleri(_program_csv()[1]), G))


# ------------------------------------------------------------------------------------------------ bildirilen programı içeri alma
BIRIMLER = {"001": ["S01"], "002": ["S02"], "003": ["S03"]}


def _onizle(icerik: bytes, gun=G, birimler=None, **kw):
    return pp.bildirilen_dogrula(pp.bildirilen_oku(icerik, "program.csv"), gun, birimler if birimler is not None else BIRIMLER, **kw)


def _csv(satirlar, baslik="portfoy,santral,uevcb,baslangic_tsi,sure_dk,kgup_mw,eak_mw"):
    return (baslik + "\n" + "\n".join(satirlar) + "\n").encode("utf-8")


def _gun_satirlari(kod="001", ad="S01", mw=1.0, sure=60, gun="2026-12-15"):
    n = 24 * 60 // sure
    return [f"P,{ad},{kod},{gun}T{(i * sure) // 60:02d}:{(i * sure) % 60:02d}:00+03:00,{sure},{mw:.3f},2.000" for i in range(n)]


def test_bildirilen_pvquant_bicimi_onizleme_toplamlar_ve_kapsam():
    o = _onizle((VERI / "01_program.csv").read_bytes())
    assert o["durum"] == "gecerli" and o["dosya"]["tur"] == "pvquant" and o["birim_onayi_gerekli"] is False and o["satir_sayisi"] == 72 and o["gecerli_satir"] == 72
    ic = o["icerik"]
    assert {b["uevcb"]: f"{b['toplam_mwh']:.3f}" for b in ic["birimler"]} == BEKLENEN["uevcb_mwh"] and f"{ic['toplam_mwh']:.3f}" == BEKLENEN["kgup_mwh"]
    assert f"{ic['eak_mw_saat_toplami']:.3f}" == BEKLENEN["eak_mw_saat_toplami"] and ic["tam_kapsam"] is True and o["etiket"].startswith("Bildirilen")
    assert ic["birimler"][0]["saatlik"][0]["baslangic_tsi"] == "2026-12-15T00:00+03:00" and len(ic["birimler"][0]["saatlik"]) == 24
    assert o["kapsam_ozeti"] == _onizle((VERI / "01_program.csv").read_bytes())["kapsam_ozeti"] != _onizle((VERI / "01_program.csv").read_bytes(), birimler={**BIRIMLER, "004": ["S04"]})["kapsam_ozeti"]
    eksik_birim = _onizle((VERI / "01_program.csv").read_bytes(), birimler={**BIRIMLER, "004": ["S04"]})
    assert eksik_birim["durum"] == "gecerli" and eksik_birim["icerik"]["tam_kapsam"] is False and eksik_birim["icerik"]["eksik_birimler"] == ["004"]
    assert any("tamamlanmış sayılmaz" in w for w in eksik_birim["uyarilar"])


def test_bildirilen_24_ve_96_kayit_enerji_esitligi():
    saatlik = _gun_satirlari(mw=80.0); ceyrek = _gun_satirlari(mw=80.0, sure=15)
    o = _onizle(_csv(saatlik + ceyrek), birimler={"001": ["S01"]})
    b = o["icerik"]["birimler"][0]
    assert o["durum"] == "gecerli" and len(b["saatlik"]) == 24 and len(b["ceyrek"]) == 96 and b["toplam_mwh"] == 1920.0 and b["ceyrek_toplam_mwh"] == 1920.0 and b["ic_hazirlik"] is True
    assert any("yalnız iç hazırlık" in w for w in o["uyarilar"])
    yalniz_ceyrek = _onizle(_csv(ceyrek), birimler={"001": ["S01"]})
    assert yalniz_ceyrek["durum"] == "gecerli" and yalniz_ceyrek["icerik"]["birimler"][0]["toplam_mwh"] == 1920.0 and yalniz_ceyrek["icerik"]["birimler"][0]["saatlik"] is None
    bozuk = list(ceyrek); bozuk[48] = bozuk[48].replace(",80.000,", ",81.000,")
    e = _onizle(_csv(saatlik + bozuk), birimler={"001": ["S01"]})
    assert e["durum"] == "hatali" and [h["kod"] for h in e["hatalar"]] == ["enerji_esitligi"] and "Σ MW × saat eşit değil" in e["hatalar"][0]["metin"]
    eksik95 = _onizle(_csv(ceyrek[:-1]), birimler={"001": ["S01"]})
    assert eksik95["durum"] == "hatali" and eksik95["hatalar"][0]["kod"] == "eksik_donem" and "96 dönemden 1 dönem eksik (ilk: 23:45)" in eksik95["hatalar"][0]["metin"]


def test_bildirilen_gun_siniri_yineleme_eksik_bos_ve_bilinmeyen():
    s = _gun_satirlari()
    tasan = _onizle(_csv(s[:-1] + ["P,S01,001,2026-12-16T00:00:00+03:00,60,1.000,2.000"]), birimler={"001": ["S01"]})
    assert tasan["durum"] == "hatali" and {h["kod"] for h in tasan["hatalar"]} == {"gun_siniri", "eksik_donem"} and "16.12.2026 00:00" in tasan["hatalar"][0]["metin"]
    utc = _onizle(_csv([x.replace("+03:00", "Z").replace("2026-12-15T", "2026-12-14T") if i < 3 else x for i, x in enumerate(s)]), birimler={"001": ["S01"]})
    assert utc["durum"] == "hatali" and any(h["kod"] == "yineleme" or h["kod"] == "gun_siniri" for h in utc["hatalar"])        # 14 Ara 00:00Z = 15 Ara 03:00 TSİ → yineleme
    gece_utc = [f"P,S01,001,2026-12-14T{21 + i:02d}:00:00Z,60,1.000,2.000" for i in range(3)] + s[3:]
    assert _onizle(_csv(gece_utc), birimler={"001": ["S01"]})["durum"] == "gecerli"                                               # UTC yazılmış gün başı TSİ gününe düşer
    yin = _onizle(_csv(s + [s[5]]), birimler={"001": ["S01"]})
    assert yin["durum"] == "hatali" and yin["hatalar"][0]["kod"] == "yineleme" and "05:00" in yin["hatalar"][0]["metin"]
    eksik = _onizle(_csv(s[:13] + s[14:]), birimler={"001": ["S01"]})
    assert eksik["hatalar"][0]["kod"] == "eksik_donem" and "13:00" in eksik["hatalar"][0]["metin"] and "0 sayılmaz" in eksik["hatalar"][0]["metin"]
    bos = _onizle(_csv([x.replace(",1.000,2.000", ",,2.000") if i == 7 else x for i, x in enumerate(s)]), birimler={"001": ["S01"]})
    assert {h["kod"] for h in bos["hatalar"]} == {"bos_deger", "eksik_donem"} and bos["hatalar"][0]["satir"] == 8
    yabanci = _onizle(_csv(_gun_satirlari(kod="999")), birimler={"001": ["S01"]})
    assert yabanci["durum"] == "hatali" and yabanci["hatalar"][0]["kod"] == "bilinmeyen_birim"
    sifirsiz = _onizle(_csv(_gun_satirlari(kod="1")), birimler={"001": ["S01"]})
    assert sifirsiz["hatalar"][0]["kod"] == "bilinmeyen_birim"                                                                    # «1» ≠ «001»
    eksi = _onizle(_csv([x.replace(",1.000,", ",-1.000,") if i == 9 else x for i, x in enumerate(s)]), birimler={"001": ["S01"]})
    assert "isaret" in {h["kod"] for h in eksi["hatalar"]}
    tuketim = _onizle(_csv([x + ",tuketim" for x in s], baslik="portfoy,santral,uevcb,baslangic_tsi,sure_dk,kgup_mw,eak_mw,yon"), birimler={"001": ["S01"]})
    assert tuketim["durum"] == "hatali" and tuketim["hatalar"][0]["kod"] == "yon" and tuketim["gecerli_satir"] == 0
    dilimsiz = _onizle(_csv([x.replace("+03:00", "") for x in s]), birimler={"001": ["S01"]})
    assert dilimsiz["durum"] == "gecerli" and any("TSİ" in w and "24 satırda" in w for w in dilimsiz["uyarilar"])
    for bozuk in (b"", b"tek satir\n", b"\xff\xfe\x00"):
        with pytest.raises(pp.ProgramHatasi):
            pp.bildirilen_oku(bozuk)


def test_bildirilen_ayni_adli_uye_adla_eslenmez():
    iki = _csv(_gun_satirlari("A-1", "Güneş GES", 1.0) + _gun_satirlari("A-2", "Güneş GES", 2.0))
    o = _onizle(iki, birimler={"A-1": ["Güneş GES"], "A-2": ["Güneş GES"]})
    assert o["durum"] == "gecerli" and [b["toplam_mwh"] for b in o["icerik"]["birimler"]] == [24.0, 48.0] and any("eşleme adla değil UEVÇB koduyla" in w for w in o["uyarilar"])
    kodsuz = _onizle(_csv([x.replace(",A-1,", ",,") for x in _gun_satirlari("A-1", "Güneş GES")]), birimler={"A-1": ["Güneş GES"], "A-2": ["Güneş GES"]})
    assert kodsuz["durum"] == "hatali" and kodsuz["hatalar"][0]["kod"] == "uevcb_bos" and "adıyla eşleme yapılmaz" in kodsuz["hatalar"][0]["metin"]


def test_kt216_epys_listesi_en_gec_versiyon_onerilir_eskisi_kalir_birim_onayi():
    hat = []
    for kod, ad, carp in (("4001", "Santral A", 1.0), ("4002", "Santral B", 2.0)):
        for v, ek in (("2026-12-14T10:00:00+03:00", 0.0), ("2026-12-14T15:10:00+03:00", 0.5)):
            for h in range(24):
                hat.append(f"15.12.2026;{h:02d}:00;{v};Bölge-1;{ad};{kod};{ad} UEVÇB;{carp + ek:.2f}".replace(".", ",", 1) if False else f"15.12.2026;{h:02d}:00;{v};Bölge-1;{ad};{kod};{ad} UEVÇB;{str(carp + ek).replace('.', ',')}")
    dosya = ("Tarih;Saat;Versiyon;Bölge;Santral;UEVÇB ID;UEVÇB Adı;DPP\n" + "\n".join(hat) + "\n").encode("utf-8")
    okuma = pp.bildirilen_oku(dosya, "kgup_listesi.csv")
    assert okuma["tur"] == "epys_listesi" and okuma["esleme_onerisi"] == {"versiyon": "Versiyon", "uevcb": "UEVÇB ID", "santral": "Santral", "tarih": "Tarih", "saat": "Saat", "kgup": "DPP"}
    b = {"4001": ["Santral A"], "4002": ["Santral B"]}
    onaysiz = pp.bildirilen_dogrula(okuma, G, b)
    assert onaysiz["durum"] == "hatali" and [h["kod"] for h in onaysiz["hatalar"]] == ["birim_onayi"] and onaysiz["birim_onayi_gerekli"] is True
    assert any("TPYS yükleme dosyası değildir" in w for w in onaysiz["uyarilar"])
    o = pp.bildirilen_dogrula(okuma, G, b, birim="mw")
    assert o["durum"] == "gecerli" and o["dosya"]["tur_adi"] == "EPYS liste dışa aktarımı"
    b1 = o["icerik"]["birimler"][0]
    assert b1["onerilen_versiyon"] == b1["secilen_versiyon"] == "2026-12-14T15:10:00+03:00" and b1["toplam_mwh"] == 36.0 and [v["satir"] for v in b1["versiyonlar"]] == [24, 24]
    assert list(b1["diger_versiyonlar"]) == ["2026-12-14T10:00:00+03:00"] and len(b1["diger_versiyonlar"]["2026-12-14T10:00:00+03:00"]) == 24      # eski versiyon silinmedi
    assert b1["diger_versiyonlar"]["2026-12-14T10:00:00+03:00"][0]["kgup_mw"] == 1.0 and any("2 versiyon var" in w for w in o["uyarilar"])
    eski = pp.bildirilen_dogrula(okuma, G, b, birim="mw", versiyon="2026-12-14T10:00:00+03:00")
    assert eski["icerik"]["birimler"][0]["secilen_versiyon"] == "2026-12-14T10:00:00+03:00" and eski["icerik"]["birimler"][0]["toplam_mwh"] == 24.0
    assert eski["icerik"]["birimler"][0]["onerilen_versiyon"] == "2026-12-14T15:10:00+03:00" and eski["kapsam_ozeti"] != o["kapsam_ozeti"]
    with pytest.raises(pp.ProgramHatasi):
        pp.bildirilen_dogrula(okuma, G, b, birim="kw")
    with pytest.raises(pp.ProgramHatasi):
        pp.bildirilen_dogrula(okuma, G, b, birim="mw", esleme={"kgup": "Olmayan"})


def test_tpys_yukleme_sablonu_birim_secimi_ister_ve_eak_sablonu_ayri_taninir():
    s = pp.sonuc_kur([uye(saat12=5.0)], G)
    kgup = s["birimler"][0]["dosyalar"]["kgup"]["icerik"].encode(); eak = s["birimler"][0]["dosyalar"]["eak"]["icerik"].encode()
    secimsiz = _onizle(kgup, birimler={"001": ["S1"]})
    assert secimsiz["dosya"]["tur"] == "tpys_kgup" and secimsiz["durum"] == "hatali" and secimsiz["hatalar"][0]["kod"] == "uevcb_secilmedi"
    o = _onizle(kgup, birimler={"001": ["S1"]}, uevcb="001")
    assert o["durum"] == "gecerli" and o["icerik"]["birimler"][0]["toplam_mwh"] == 5.0 and any("seçtiğiniz UEVÇB ve teslim gününe bağlanır" in w for w in o["uyarilar"])
    e = _onizle(eak, birimler={"001": ["S1"]}, uevcb="001")
    assert e["dosya"]["tur"] == "tpys_eak" and e["durum"] == "gecerli" and e["icerik"]["birimler"][0]["eak_mw_saat_toplami"] == 168.0 and e["icerik"]["toplam_mwh"] is None


def test_karsilastirma_fark_payda_adiyla_ve_eksik_taraf_sifir_sayilmaz():
    s = pp.sonuc_kur([uye(saat12=5.0)], G)
    bild = _onizle(_csv([x.replace(",1.000,", ",0.000,") if i != 12 else x.replace(",1.000,", ",5.500,") for i, x in enumerate(_gun_satirlari())]), birimler={"001": ["S1"]})["icerik"]
    k = pp.karsilastir(s, bild)
    b = k["birimler"][0]
    assert k["durum"] == "ok" and b["hesaplanan_mwh"] == 5.0 and b["bildirilen_mwh"] == 5.5 and b["mutlak_fark_mwh"] == 0.5 and b["fark_orani_pct"] == 10.0
    assert b["payda"] == "hesaplanan günlük toplam (MWh)" and b["saatler"] == [{"saat": 12, "hesaplanan_mw": 5.0, "bildirilen_mw": 5.5, "fark_mw": 0.5}]
    assert pp.karsilastir(None, bild)["durum"] == "eksik" and pp.karsilastir(s, None)["birimler"] == []
    engelli = pp.sonuc_kur([uye(saat12=8.0)], G)
    assert pp.karsilastir(engelli, bild)["durum"] == "eksik" and pp.karsilastir(engelli, bild)["birimler"][0]["durum"] == "eksik"


# ------------------------------------------------------------------------------------------------ gerçek ürün yolu (DB)
OGLE = datetime(2026, 12, 14, 12, 0)          # teslim gününden bir önceki gün, son saatten önce (TSİ)


def _tahmin_yaz(s, tid, pid, kgup_mw):
    from sqlalchemy import text
    rid = s.execute(text("INSERT INTO forecast_runs(tenant_id, plant_id, run_at, mode, model, meteo_source, meteo_ozet_json) "
                         "VALUES(CAST(:t AS uuid), :p, '2026-12-14T07:00:00+00:00', 'B', 'barhdadi_bennis', 'acik-nwp', '{}') RETURNING id"), {"t": tid, "p": pid}).scalar()
    idx = pd.date_range(pd.Timestamp(G, tz="Europe/Istanbul"), periods=24, freq="h").tz_convert("UTC")
    s.execute(text("INSERT INTO forecast_values(tenant_id, run_id, plant_id, ts_utc, p50_kw, p10_kw, p90_kw) VALUES(:t, :r, :p, :ts, :v, :v, :v)"),
              [{"t": tid, "r": rid, "p": pid, "ts": ts.to_pydatetime(), "v": float(mw) * 1000.0} for ts, mw in zip(idx, kgup_mw, strict=True) if mw is not None])


@pytest.fixture(scope="module")
def ortam():
    from pvquant.db import sistem_baglami
    from pvquant.services import olay_service
    from pvquant.services import portfoy_varlik_service as pv
    from tests import p6_ortak as o
    o.sema_kur()
    _, uyeler = _program_csv()
    tanim = {"S01": (1000.0, 1000.0, {"segment": "lisansli_serbest", "uevcb": "001"}, uyeler["S01"]["kgup"]),
             "S02": (800.0, 800.0, {"segment": "lisansli_serbest", "uevcb": "002"}, uyeler["S02"]["kgup"]),
             "S03": (600.0, None, {"segment": "lisansli_serbest", "uevcb": "003", "eak_kw": 600}, uyeler["S03"]["kgup"]),
             "S04": (500.0, 500.0, {"segment": "lisansli_serbest", "uevcb": "004"}, None),                                  # tahmini yok
             "S05": (1000.0, 500.0, {"segment": "lisansli_serbest", "uevcb": "005"}, [0.0] * 12 + [0.9] + [0.0] * 11),      # 12:00 KGÜP 0,9 > EAK 0,5
             "Çatı GES": (400.0, 400.0, {"segment": "lisanssiz_dagitim", "uevcb": "U-9", "gts_toplayici_adi": "Örnek Görevli Tedarik A.Ş."}, [0.0] * 12 + [0.2] + [0.0] * 11)}
    with sistem_baglami() as s:
        k = o.kurulus_kur(s, "Örnek Toplayıcı 62", {"admin1": "admin", "admin2": "admin", "editor": "editor", "viewer": "viewer"})
        dis = o.kurulus_kur(s, "İlgisiz Kuruluş 62", {"admin": "admin"})
        k["plant"] = {}
        for ad, (kap, ac, pj, kgup) in tanim.items():
            pid = o.santral_kur(s, k["tid"], ad, kap, pj, ac); k["plant"][ad] = pid
            if kgup is not None:
                _tahmin_yaz(s, k["tid"], pid, kgup)
    olay_service.ekle(k["tid"], {"id": k["plant"]["S02"], "capacity_kwp": 800.0, "ac_limit_kw": 800.0, "params_json": tanim["S02"][2]},
                      {"tur": "planli_bakim", "baslangic": "2026-12-15T12:00:00+03:00", "bitis": "2026-12-15T13:00:00+03:00", "etkilenen_kw": 300, "neden": "sentetik bakım"},
                      olusturan=k["kullanici"]["admin1"])
    a1 = {"sub": k["kullanici"]["admin1"], "role": "admin"}; a2 = {"sub": k["kullanici"]["admin2"], "role": "admin"}
    k["pf"] = {}
    for ad, uye_adlari in (("ana", ("S01", "S02", "S03")), ("eksikli", ("S01", "S04")), ("asim", ("S05",)), ("cati", ("S01", "Çatı GES")), ("bos", ()), ("onaysiz", ("S01",))):
        pf = pv.portfoy_ekle(k["tid"], f"62 {ad}", "ozel", "2026-01-01", aktor=a1); k["pf"][ad] = pf
        for u in uye_adlari:
            uid = pv.uyelik_ekle(k["tid"], pf, k["plant"][u], "2026-08-01", aktor=a1, bugun=date(2026, 12, 14))
            if ad != "onaysiz":
                pv.uyelik_karar(k["tid"], uid, "onaylandi", a2, bugun=date(2026, 12, 14))
    yield k, dis
    o.temizle([k["tid"], dis["tid"]])


def _akt(k, kim):
    return {"sub": k["kullanici"][kim], "role": {"admin1": "admin", "admin2": "admin", "editor": "editor", "viewer": "viewer"}[kim]}


def test_db_urun_yolu_program_csv_tek_santral_girdileriyle(ortam):
    from pvquant.services import kgup_service
    from pvquant.services import p6_program_service as svc
    k, _ = ortam
    s = svc.hazirla(k["tid"], _akt(k, "viewer"), k["pf"]["ana"], G, simdi=OGLE)
    assert s["durum"] == "tamam" and {b["uevcb"]: f"{b['toplam_mwh']:.3f}" for b in s["birimler"]} == BEKLENEN["uevcb_mwh"]
    # 01.01.2027 — gece kuralı: santraller 37,0 K; 32,0 D konumunda, 15.12.2026'da 13 saat gece (00–06, 18–23) → üç üyenin EAK'si (1,0 + 0,8 + 0,6 MW)
    # o saatlerde 0; program toplamı aynı. Gece kuralından önce EAK saat toplamı 57,300 idi (24 saat × 2,4 − olayın düşürdüğü 0,3)
    gece = kg.gece_saatleri(G, 37.0, 32.0)
    assert gece == [0, 1, 2, 3, 4, 5, 6, 18, 19, 20, 21, 22, 23] and BEKLENEN["eak_mw_saat_toplami"] == "57.300"
    assert f"{s['uzlasma']['portfoy_toplami_mwh']:.3f}" == BEKLENEN["kgup_mwh"] and f"{sum(b['eak_mw_saat_toplami'] for b in s['birimler']):.3f}" == f"{57.3 - len(gece) * 2.4:.3f}" == "26.100"
    u = {x["ad"]: x for x in s["uyeler"]}
    assert [x["eak_mw"] for x in u["S01"]["saatler"]] == [0.0] * 7 + [1.0] * 11 + [0.0] * 6 and [x["eak_mw"] for x in u["S03"]["saatler"]] == [0.0] * 7 + [0.6] * 11 + [0.0] * 6
    assert all(x["kgup_mw"] <= x["eak_mw"] for a in ("S01", "S02", "S03") for x in u[a]["saatler"]) and not any(kg.EAK_GECE_KONUM_YOK_NOTU in u[a]["uyarilar"] for a in u)
    assert u["S01"]["eak"]["kaynak"] == "ac_tavani" and u["S02"]["eak"]["kaynak"] == "ac_tavani+olay" and u["S03"]["eak"]["kaynak"] == "eak_alani"
    assert u["S02"]["saatler"][12] == {"saat": 12, "kgup_mw": 0.5, "eak_mw": 0.5} and u["S02"]["saatler"][11]["eak_mw"] == 0.8      # olayın düşürdüğü EAK
    assert u["S03"]["kapasite"]["kaynak"] == "DC güç" and u["S01"]["kapasite"]["kaynak"] == "AC sınırı" and u["S01"]["veri"]["tur"] == "yerel"
    assert any("beyana dayanıyor" in w for w in u["S01"]["uyarilar"]) and u["S01"]["kosu"]["yayin_zamani"].startswith("2026-12-14T07:00")
    sa = s["baglam"]["saatler"]
    assert sa["secili"]["saat"] == "15:30" and sa["son_saat_gecti"] is False and sa["profiller"]["bytm"]["saat"] == "14:30" and sa["gun_ici_ornek"]["saat"] == "11:30"
    gec = svc.hazirla(k["tid"], _akt(k, "viewer"), k["pf"]["ana"], G, simdi=datetime(2026, 12, 14, 16, 0))
    assert gec["baglam"]["saatler"]["son_saat_gecti"] is True and "son saat geçti" in gec["baglam"]["saatler"]["uyari"] and gec["durum"] == "tamam"
    assert gec["icerik_ozeti"] == s["icerik_ozeti"]                                                                                  # saat geçince içerik değişmez
    # tek santral üretim yolunun dosyalarıyla bayt düzeyinde aynı (kırpma olmayan girdide); tek santral yolu değişmedi
    for ad, kap, ac, pj in (("S01", 1000.0, 1000.0, {"segment": "lisansli_serbest", "uevcb": "001"}), ("S02", 800.0, 800.0, {"segment": "lisansli_serbest", "uevcb": "002"})):
        tek = kgup_service.uret(k["tid"], {"id": k["plant"][ad], "capacity_kwp": kap, "ac_limit_kw": ac, "uevcb": pj["uevcb"], "params_json": pj, "lat": 37.0, "lon": 32.0}, G)
        birim = next(b for b in s["birimler"] if b["uevcb"] == pj["uevcb"])
        assert tek["csv"] == birim["dosyalar"]["kgup"]["icerik"] and tek["eak_csv"] == birim["dosyalar"]["eak"]["icerik"] and tek["eak"]["kaynak"] == u[ad]["eak"]["kaynak"]
        # gece kuralı iki yolda aynı saatleri sıfırlar: gece satırında EAK 0 ve kurulu gücün tamamı kaynak yetersizliği, gündüz satırında günün EAK'si
        mw, eh = f"{kap / 1000:g}", tek["eak_csv"].split("\r\n")
        assert tek["eak_gece"]["saatler"] == gece and eh[1] == f"0,0,,{mw},,,," and eh[24] == f"23,0,,{mw},,,," and eh[10] == f"9,{mw},,,,,,"
        assert [x["eak_mw"] for x in tek["satirlar"]] == [x["eak_mw"] for x in u[ad]["saatler"]]
        konumsuz = kgup_service.uret(k["tid"], {"id": k["plant"][ad], "capacity_kwp": kap, "ac_limit_kw": ac, "uevcb": pj["uevcb"], "params_json": pj}, G)
        assert konumsuz["csv"] == tek["csv"] and konumsuz["eak_csv"] != tek["eak_csv"] and konumsuz["eak_gece"]["neden"] == "konum_yok"   # geri düşüm: gece sıfırlanmaz
    assert svc.hazirla(k["tid"], _akt(k, "viewer"), k["pf"]["bos"], G, simdi=OGLE)["durum"] == "bos"
    with pytest.raises(svc.ProgramYok):
        svc.hazirla(ortam[1]["tid"], {"sub": ortam[1]["kullanici"]["admin"], "role": "admin"}, k["pf"]["ana"], G, simdi=OGLE)          # başka kuruluş portföyü göremez


def test_db_kayit_surum_ayni_kayittan_dosya_ve_indirildi_durumu(ortam):
    from pvquant.services import p6_program_service as svc
    k, _ = ortam
    with pytest.raises(svc.ProgramYetki):
        svc.kaydet(k["tid"], _akt(k, "viewer"), k["pf"]["ana"], G, simdi=OGLE)
    r1 = svc.kaydet(k["tid"], _akt(k, "editor"), k["pf"]["ana"], G, simdi=OGLE)
    r2 = svc.kaydet(k["tid"], _akt(k, "admin1"), k["pf"]["ana"], G, simdi=datetime(2026, 12, 14, 13, 0))
    assert r1["surum"] == 1 and r1["tekrar"] is False and r1["durum"] == "tamam" and r2 == {**r1, "tekrar": True}                     # yinelenen istek yeni satır açmaz
    liste = svc.kayitlar(k["tid"], k["pf"]["ana"], G)
    assert len(liste) == 1 and liste[0]["dosya_durumu"] == "taslak" and liste[0]["indirme_sayisi"] == 0 and liste[0]["ozet"]["kapsam"] == "3/3"
    kayit = svc.kayit(k["tid"], k["pf"]["ana"], r1["kayit_id"])
    assert kayit["sonuc"]["baglam"]["kayit_surumu"] == 1 and kayit["sonuc"]["durum"] == "tamam"
    # P22 (bağımsız denetim): «indirildi» durumu yalnız düzenleyici ya da yöneticinin indirmesiyle oluşur; bu testteki beş indirme artık düzenleyici adınadır
    z = svc.dosya(k["tid"], _akt(k, "editor"), k["pf"]["ana"], r1["kayit_id"], "zip")
    assert z["icerik"] == pp.zip_yaz(kayit["sonuc"]) and z["durum"] == "indirildi" and z["ad"] == "PVQuant_KGUP_EAK_2026-12-15_s1.zip"
    with zipfile.ZipFile(io.BytesIO(z["icerik"])) as zf:
        assert zf.namelist() == ["UEVCB_001/KGUP.csv", "UEVCB_001/EAK.csv", "UEVCB_002/KGUP.csv", "UEVCB_002/EAK.csv", "UEVCB_003/KGUP.csv", "UEVCB_003/EAK.csv", "KONTROL.txt"]
        assert "Kayıt" not in zf.read("UEVCB_001/KGUP.csv").decode() and "12,0.5,,0.3,,,," in zf.read("UEVCB_002/EAK.csv").decode()      # olay: planlı bakım gerekçesi
    tek = svc.dosya(k["tid"], _akt(k, "editor"), k["pf"]["ana"], r1["kayit_id"], "kgup", uevcb="002")
    assert tek["icerik"].decode() == kayit["sonuc"]["birimler"][1]["dosyalar"]["kgup"]["icerik"] and tek["ad"] == "KGUP.csv" and tek["etiket"].startswith("Resmî şablona uygun")
    x = svc.dosya(k["tid"], _akt(k, "editor"), k["pf"]["ana"], r1["kayit_id"], "calisma_xlsx"); c = svc.dosya(k["tid"], _akt(k, "editor"), k["pf"]["ana"], r1["kayit_id"], "ceyrek_csv")
    assert x["icerik"][:2] == b"PK" and x["etiket"] == pp.ETIKET_CALISMA and c["icerik"].decode("utf-8-sig").count("\n") == 5 + BEKLENEN["ceyrek_satir"]
    assert "Kayıt sürümü: 1" in svc.dosya(k["tid"], _akt(k, "editor"), k["pf"]["ana"], r1["kayit_id"], "calisma_csv")["icerik"].decode("utf-8-sig")
    with pytest.raises(svc.ProgramYok):
        svc.dosya(k["tid"], _akt(k, "viewer"), k["pf"]["ana"], r1["kayit_id"], "kgup", uevcb="999")
    with pytest.raises(pp.ProgramHatasi):
        svc.dosya(k["tid"], _akt(k, "viewer"), k["pf"]["ana"], r1["kayit_id"], "pdf")
    with pytest.raises(svc.ProgramYok):
        svc.kayit(k["tid"], k["pf"]["eksikli"], r1["kayit_id"])                                                                       # kayıt başka portföyden okunmaz
    son = svc.kayitlar(k["tid"], k["pf"]["ana"], G)[0]
    assert son["dosya_durumu"] == "indirildi" and son["indirme_sayisi"] == 5 and son["son_indirme"] is not None
    assert "kabul" not in json.dumps(son, ensure_ascii=False).lower()


def test_db_eksik_uye_asim_onaysiz_ve_dagitim_lisanssiz(ortam):
    from pvquant.services import p6_program_service as svc
    k, _ = ortam
    e = svc.hazirla(k["tid"], _akt(k, "editor"), k["pf"]["eksikli"], G, simdi=OGLE)
    s04 = next(x for x in e["uyeler"] if x["ad"] == "S04")
    assert e["durum"] == "kismi" and e["uzlasma"]["kapsam"] == "1/2" and e["uzlasma"]["portfoy_toplami_mwh"] is None and e["uzlasma"]["kismi_toplam_mwh"] == 5.5
    assert s04["engeller"][0]["kod"] == "veri_yok" and "yayımlanmış tahmin yok" in s04["engeller"][0]["metin"] and all(r["kgup_mw"] is None for r in s04["saatler"])
    r = svc.kaydet(k["tid"], _akt(k, "editor"), k["pf"]["eksikli"], G, simdi=OGLE)
    assert r["durum"] == "kismi"
    with pytest.raises(pp.ProgramEngeli):
        svc.dosya(k["tid"], _akt(k, "editor"), k["pf"]["eksikli"], r["kayit_id"], "zip")
    with pytest.raises(pp.ProgramEngeli):
        svc.dosya(k["tid"], _akt(k, "editor"), k["pf"]["eksikli"], r["kayit_id"], "kgup", uevcb="004")
    kz = svc.dosya(k["tid"], _akt(k, "editor"), k["pf"]["eksikli"], r["kayit_id"], "zip", kismi=True)
    with zipfile.ZipFile(io.BytesIO(kz["icerik"])) as zf:
        assert zf.namelist() == ["UEVCB_001/KGUP.csv", "UEVCB_001/EAK.csv", "KONTROL.txt"] and "TAMAMLANMADI" in zf.read("KONTROL.txt").decode() and "_KISMI" in kz["ad"]
    cs = svc.dosya(k["tid"], _akt(k, "editor"), k["pf"]["eksikli"], r["kayit_id"], "calisma_csv")["icerik"].decode("utf-8-sig")
    assert "004;S04;12:00;;0,5;engelli" in cs                                                                                        # eksik program boş hücre; 0 değil
    # PT-206 ürün yolunda: aşım engellenir; kayıt engelli; kırpılmış değer ya da ikinci revizyon oluşmaz
    a = svc.kaydet(k["tid"], _akt(k, "editor"), k["pf"]["asim"], G, simdi=OGLE)
    kayit = svc.kayit(k["tid"], k["pf"]["asim"], a["kayit_id"])["sonuc"]
    assert a["durum"] == "engelli" and kayit["uyeler"][0]["ihlaller"] == [{"saat": 12, "kgup_mw": 0.9, "eak_mw": 0.5, "fark_mw": 0.4}] and kayit["uyeler"][0]["saatler"][12]["kgup_mw"] == 0.9
    for kismi in (False, True):
        with pytest.raises(pp.ProgramEngeli):
            svc.dosya(k["tid"], _akt(k, "editor"), k["pf"]["asim"], a["kayit_id"], "zip", kismi=kismi)
    assert svc.kaydet(k["tid"], _akt(k, "editor"), k["pf"]["asim"], G, simdi=OGLE)["tekrar"] is True and len(svc.kayitlar(k["tid"], k["pf"]["asim"], G)) == 1
    o = svc.hazirla(k["tid"], _akt(k, "editor"), k["pf"]["onaysiz"], G, simdi=OGLE)
    assert o["durum"] == "engelli" and o["uyeler"][0]["engeller"][0]["kod"] == "uyelik_onaysiz"
    c = svc.hazirla(k["tid"], _akt(k, "editor"), k["pf"]["cati"], G, simdi=OGLE)
    cati = next(x for x in c["uyeler"] if x["ad"] == "Çatı GES")
    assert c["durum"] == "tamam" and cati["durum"] == "kapsam_disi" and cati["sorumlu"] == "Örnek Görevli Tedarik A.Ş." and [b["uevcb"] for b in c["birimler"]] == ["001"]


def test_db_api_roller_indirme_bildirilen_surumler_ve_saatler(ortam):
    from tests import p6_ortak as o
    k, dis = ortam
    app = o.uygulama()
    viewer = o.Istemci(app, k["tid"], "viewer", k["kullanici"]["viewer"]); editor = o.Istemci(app, k["tid"], "editor", k["kullanici"]["editor"])
    admin = o.Istemci(app, k["tid"], "admin", k["kullanici"]["admin1"]); yabanci = o.Istemci(app, dis["tid"], "admin", dis["kullanici"]["admin"])
    ana = k["pf"]["ana"]; kok = f"/v1/portfoyler/{ana}/kgup-eak"
    yollar = list(app.openapi()["paths"])
    assert not [y for y in yollar if "kirp" in y or "sinirla" in y or "ilet" in y or "gonder" in y]                                    # K-3: kırpma ucu yok; iletim ucu yok
    g = viewer.get(kok, params={"gun": "2026-12-15"})
    assert g.status_code == 200 and g.json()["uzlasma"]["kapsam"] == "3/3" and "icerik" not in g.json()["birimler"][0]["dosyalar"]["kgup"]
    assert g.json()["etiketler"]["calisma"] == "PVQuant çalışma dosyası, TPYS'ye yüklenmez" and g.json()["karsilastirma"]["durum"] == "eksik"
    assert yabanci.get(kok, params={"gun": "2026-12-15"}).status_code == 404 and viewer.get(kok, params={"gun": "15.12.2026"}).status_code == 422
    assert viewer.post(kok, json={"gun": "2026-12-15"}).status_code == 403 and yabanci.post(kok, json={"gun": "2026-12-15"}).status_code == 404
    p = editor.post(kok, json={"gun": "2026-12-15", "sinirla": True})                                                                  # bilinmeyen alan hiçbir şeyi kırpmaz
    assert p.status_code == 200 and p.json()["durum"] == "tamam"
    kid = p.json()["kayit_id"]
    # P22 (bağımsız denetim): durum başlığı düzenleyicinin indirmesinde «indirildi» olur (izleyici indirmesi tests/test_p6_p22_neon_duzeltme.py içinde sınanır)
    z = editor.get(f"{kok}/kayitlar/{kid}/dosya", params={"tur": "zip"})
    assert z.status_code == 200 and z.headers["content-type"] == "application/zip" and z.headers["x-pvq-dosya-durumu"] == "indirildi" and z.headers["cache-control"] == "no-store"
    assert yabanci.get(f"{kok}/kayitlar/{kid}/dosya").status_code == 404 and viewer.get(f"{kok}/kayitlar/{kid}/dosya", params={"tur": "exe"}).status_code == 422
    assert viewer.get(f"{kok}/kayitlar/yanlis").status_code == 422 and viewer.get(f"{kok}/kayitlar/00000000-0000-4000-8000-000000000000").status_code == 404
    assert viewer.get(f"{kok}/kayitlar", params={"gun": "2026-12-15"}).json()["kayitlar"][0]["dosya_durumu"] == "indirildi"
    eks = f"/v1/portfoyler/{k['pf']['eksikli']}/kgup-eak"
    ekid = editor.post(eks, json={"gun": "2026-12-15"}).json()["kayit_id"]
    assert viewer.get(f"{eks}/kayitlar/{ekid}/dosya").status_code == 409 and viewer.get(f"{eks}/kayitlar/{ekid}/dosya", params={"kismi": 1}).status_code == 200
    asim = editor.post(f"/v1/portfoyler/{k['pf']['asim']}/kgup-eak", json={"gun": "2026-12-15", "sinirla": True, "kirp": True})
    assert asim.status_code == 200 and asim.json()["durum"] == "engelli"
    top = editor.post(kok, json={"gun": "2026-12-15", "topluluk": {"kod": "TOP-9", "alt": ["001", "002"]}})
    assert top.status_code == 200 and top.json()["surum"] == 2 and viewer.get(f"{kok}/kayitlar/{top.json()['kayit_id']}").json()["sonuc"]["topluluk"]["toplam_mwh"] == 9.68
    assert editor.post(kok, json={"gun": "2026-12-15", "topluluk": {"kod": "001", "alt": ["001"]}}).status_code == 422
    # bildirilen program: önizleme → onay → sürüm; aynı dosya ikinci kez yazılmaz; yeni dosya yeni sürüm, eskisi değişmez
    dosya = (VERI / "01_program.csv").read_bytes()
    assert viewer.post(f"{kok}/bildirilen/onizle", files={"dosya": ("p.csv", dosya, "text/csv")}, data={"gun": "2026-12-15"}).status_code == 403
    on = editor.post(f"{kok}/bildirilen/onizle", files={"dosya": ("p.csv", dosya, "text/csv")}, data={"gun": "2026-12-15"})
    assert on.status_code == 200 and on.json()["durum"] == "gecerli" and on.json()["icerik"]["tam_kapsam"] is True
    assert editor.get(f"{kok}/bildirilen", params={"gun": "2026-12-15"}).json()["surumler"] == []                                      # önizleme yazmadı
    assert editor.post(f"{kok}/bildirilen/onayla", files={"dosya": ("p.csv", dosya, "text/csv")}, data={"gun": "2026-12-15", "kapsam_ozeti": "eski"}).status_code == 409
    prm = {"gun": "2026-12-15", "kapsam_ozeti": on.json()["kapsam_ozeti"]}
    assert viewer.post(f"{kok}/bildirilen/onayla", files={"dosya": ("p.csv", dosya, "text/csv")}, data=prm).status_code == 403
    b1 = editor.post(f"{kok}/bildirilen/onayla", files={"dosya": ("p.csv", dosya, "text/csv")}, data=prm)
    b1t = editor.post(f"{kok}/bildirilen/onayla", files={"dosya": ("p.csv", dosya, "text/csv")}, data=prm)
    assert b1.status_code == 200 and b1.json()["surum"] == 1 and b1.json()["tekrar"] is False and b1t.json()["surum"] == 1 and b1t.json()["tekrar"] is True
    yeni = dosya.replace(b"P-AGG,S01,001,2026-12-15T12:00:00+03:00,60,0.900,1.000", b"P-AGG,S01,001,2026-12-15T12:00:00+03:00,60,0.950,1.000")
    on2 = editor.post(f"{kok}/bildirilen/onizle", files={"dosya": ("p2.csv", yeni, "text/csv")}, data={"gun": "2026-12-15"}).json()
    b2 = editor.post(f"{kok}/bildirilen/onayla", files={"dosya": ("p2.csv", yeni, "text/csv")}, data={"gun": "2026-12-15", "kapsam_ozeti": on2["kapsam_ozeti"]})
    assert b2.status_code == 200 and b2.json()["surum"] == 2
    liste = viewer.get(f"{kok}/bildirilen", params={"gun": "2026-12-15"}).json()
    assert [(x["surum"], x["toplam_mwh"]) for x in liste["surumler"]] == [(2, 13.03), (1, 12.98)] and liste["surumler"][0]["etiket"].startswith("Bildirilen")
    kars = liste["karsilastirma"]
    assert kars["durum"] == "ok" and kars["bildirilen"]["surum"] == 2 and kars["birimler"][0]["saatler"] == [{"saat": 12, "hesaplanan_mw": 0.9, "bildirilen_mw": 0.95, "fark_mw": 0.05}]
    assert kars["birimler"][0]["fark_orani_pct"] == 0.91 and kars["birimler"][1]["mutlak_fark_mwh"] == 0.0
    hatali = dosya.replace(b"P-AGG,S02,002,2026-12-15T13:00:00+03:00,60,0.720,0.800\n", b"")
    oh = editor.post(f"{kok}/bildirilen/onizle", files={"dosya": ("h.csv", hatali, "text/csv")}, data={"gun": "2026-12-15"}).json()
    assert oh["durum"] == "hatali" and editor.post(f"{kok}/bildirilen/onayla", files={"dosya": ("h.csv", hatali, "text/csv")},
                                                    data={"gun": "2026-12-15", "kapsam_ozeti": oh["kapsam_ozeti"]}).status_code == 422
    assert len(viewer.get(f"{kok}/bildirilen", params={"gun": "2026-12-15"}).json()["surumler"]) == 2                                   # hatalı dosya hiçbir şey yazmadı
    assert editor.post(f"{kok}/bildirilen/onizle", files={"dosya": ("b.csv", b"x" * (pp.AZAMI_BAYT + 1), "text/csv")}, data={"gun": "2026-12-15"}).status_code == 413
    # tarihli bildirim saatleri: yalnız yönetici yazar, yalnız ekleme
    sa = f"/v1/portfoyler/{ana}/bildirim-saatleri"
    assert viewer.get(sa, params={"gun": "2027-03-02"}).json()["profiller"]["bytm"]["saat"] == "14:30"
    govde = {"ad": "byt_son_saat", "deger": "14:00", "gecerli_bas": "2027-03-01", "kaynak": "sentetik duyuru 01"}
    assert editor.post(sa, json=govde).status_code == 403 and admin.post(sa, json={**govde, "deger": "25:61"}).status_code == 422
    assert admin.post(sa, json={**govde, "kaynak": "https://ornek.invalid/duyuru"}).status_code == 422 and admin.post(sa, json=govde).status_code == 200
    assert viewer.get(sa, params={"gun": "2027-03-02"}).json()["profiller"]["bytm"]["saat"] == "14:00" and viewer.get(sa, params={"gun": "2027-02-28"}).json()["profiller"]["bytm"]["saat"] == "14:30"
    assert viewer.get(f"/v1/portfoyler/{k['pf']['bos']}/bildirim-saatleri", params={"gun": "2027-03-02"}).json()["profiller"]["bytm"]["saat"] == "14:30"   # portföye özel kayıt taşınmadı


def test_db_program_kaydi_yalniz_eklenir_ve_kuruluslar_ayri(ortam):
    from sqlalchemy import text
    from sqlalchemy.exc import DBAPIError

    from pvquant.db import tenant_baglami
    k, dis = ortam
    with tenant_baglami(k["tid"]) as s:
        n = s.execute(text("SELECT count(*) FROM p6_program_kaydi")).scalar()
        turler = {r[0] for r in s.execute(text("SELECT DISTINCT tur FROM p6_program_kaydi"))}
    assert n > 0 and turler == {"calisma", "bildirilen", "indirme"}
    with tenant_baglami(dis["tid"]) as s:
        assert s.execute(text("SELECT count(*) FROM p6_program_kaydi")).scalar() == 0                                                 # düşük yetkili bağlantı + RLS
    for sql in ("UPDATE p6_program_kaydi SET durum = 'tamam'", "DELETE FROM p6_program_kaydi"):
        with pytest.raises(DBAPIError):
            with tenant_baglami(k["tid"]) as s:
                s.execute(text(sql))
    with pytest.raises(DBAPIError):                                                                                                   # başka kuruluş adına satır eklenemez
        with tenant_baglami(dis["tid"]) as s:
            s.execute(text("INSERT INTO p6_program_kaydi(tenant_id, portfoy_id, gun, tur, surum, durum, icerik_json) VALUES(CAST(:t AS uuid), CAST(:p AS uuid), '2026-12-15', "
                           "'calisma', 99, 'tamam', '{}'::jsonb)"), {"t": k["tid"], "p": k["pf"]["ana"]})
