"""P6 6.5 — toplu santral ve üyelik yükleme. KT-501…509 ve girdiler/02_uyelik_karisik.csv (tests/data/p6; SENTETİK).
Saf testler DB'siz; `test_db_*` gerçek ürün yolunu sınar: önizleme yazmaz, onay atomiktir, aynı dosya bir kez işlenir, eşzamanlı onay çoğaltmaz."""
from __future__ import annotations

import io
import json
import threading
import zipfile
from datetime import date
from pathlib import Path

import pytest
from sqlalchemy import text

from pvquant.ext.platform import p6_toplu as pt

VERI = Path(__file__).parent / "data" / "p6"
KARISIK = (VERI / "02_uyelik_karisik.csv").read_bytes()
BEKLENEN = json.loads((VERI / "00_beklenen.json").read_text(encoding="utf-8"))["uyelik"]
BUGUN = date(2026, 11, 20)
BASLIK = "kurulus,portfoy,katilimci,santral,uevcb,ac_mw,baslangic,bitis_haric\n"
DUZELTILMIS = (BASLIK + "K01,P-AGG,KA,S01,001,1.00,2026-12-01,2027-02-01\nK01,P-AGG,KB,S02,002,0.80,2026-12-01,2027-02-01\n").encode()


def _baglam(tur="toplayici", **kw):
    b = {"portfoy": {"id": "pf", "ad": "P-AGG", "tur": tur, "gecerli_bas": date(2026, 1, 1), "gecerli_bit": None},
         "kuruluslar": [{"id": "k-1", "ad": "Örnek Katılımcı", "tur": "sahip", "epias_kodu": "K01"}],
         "santraller": [{"id": "11111111-1111-4111-8111-111111111111", "ad": "GES A", "uevcb": "001", "katilimci": "KA", "mw": 1.0},
                        {"id": "22222222-2222-4222-8222-222222222222", "ad": "GES A", "uevcb": "002", "katilimci": "KB", "mw": 0.8},
                        {"id": "33333333-3333-4333-8333-333333333333", "ad": "GES C", "uevcb": "003", "katilimci": "KC", "mw": 0.6}],
         "santral_esleme": {}, "yeni_kayit": [], "uyelikler": []}
    b.update(kw)
    return b


def _dogrula(icerik: bytes, baglam=None, esleme=None):
    o = pt.dosya_oku(icerik, "d.csv"); es = pt.esleme_kur(o["basliklar"], esleme)
    assert es["tamam"], es
    return pt.dogrula(pt.satirlari_cozumle(o, es), baglam or _baglam())


# ------------------------------------------------------------------------------------------------ saf
def test_ornek_karisik_dosya_hata_satirlari_beklenenle_ayni():
    s = _dogrula(KARISIK)
    oz = pt.ozet(s)
    assert oz["hata_satirlari"] == BEKLENEN["hata_satirlari_baslik_haric"] == [3, 4, 5] and oz["gecerli"] == 2 and oz["yazilabilir"] is False
    assert "tekrar ediyor (satır 1)" in " ".join(s[2]["hatalar"])
    assert "sıfırdan büyük" in " ".join(s[3]["hatalar"]) and "-0.60" in " ".join(s[3]["hatalar"])      # eksi sayı SAYI olarak okundu
    assert "kuruluş kimliği bilinmiyor" in " ".join(s[4]["hatalar"]) and "K99" in " ".join(s[4]["hatalar"])
    assert all(x["durum"] in ("gecerli", "hatali") for x in s)                                              # belirsiz satır sessizce atlanmaz
    assert [x["eslesme"] for x in s[:2]] == ["uevcb", "uevcb"] and s[0]["plant_id"].startswith("1111")


def test_kt501_bastaki_sifirlar_metin_olarak_korunur():
    s = _dogrula((BASLIK + "K01,P-AGG,0012345678,S01,001,1.00,2026-12-01,2027-02-01\n").encode(),
                 _baglam(santraller=[{"id": "11111111-1111-4111-8111-111111111111", "ad": "GES A", "uevcb": "001", "katilimci": "0012345678", "mw": 1.0}]))
    assert s[0]["ham"]["katilimci"] == "0012345678" and s[0]["ham"]["uevcb"] == "001" and s[0]["degerler"]["uevcb"] == "001" and s[0]["durum"] == "gecerli"
    o = pt.dosya_oku("tesisat;vergi\n000451;0012345678\n".encode(), "x.csv")
    assert o["satirlar"] == [["000451", "0012345678"]]


def test_xlsx_kod_hucresi_sayi_ise_hata_metin_ise_korunur_formul_reddedilir():
    import openpyxl
    wb = openpyxl.Workbook(); ws = wb.active
    ws.append(["kurulus", "portfoy", "katilimci", "santral", "uevcb", "ac_mw", "baslangic", "bitis_haric"])
    ws.append(["K01", "P-AGG", "KA", "S01", "001", 1.0, "2026-12-01", "2027-02-01"])          # metin kod: korunur; sayı güç: sayı
    ws.append(["K01", "P-AGG", "KB", "S02", 2, 0.8, "2026-12-01", "2027-02-01"])              # sayı biçimli kod: baştaki sıfır kaybı
    ws.append(["K01", "P-AGG", "KC", "S03", "003", "=1+1", "2026-12-01", "2027-02-01"])       # formül
    f = io.BytesIO(); wb.save(f)
    o = pt.dosya_oku(f.getvalue(), "d.xlsx"); assert o["bicim"] == "xlsx"
    s = pt.dogrula(pt.satirlari_cozumle(o, pt.esleme_kur(o["basliklar"])), _baglam())
    assert s[0]["durum"] == "gecerli" and s[0]["ham"]["uevcb"] == "001" and s[0]["degerler"]["ac_mw"] == "1"
    assert s[1]["durum"] == "hatali" and "baştaki sıfırlar kaybolmuş olabilir" in " ".join(s[1]["hatalar"])
    assert s[2]["durum"] == "hatali" and "formül" in " ".join(s[2]["hatalar"])


def test_csv_formul_gibi_hucre_reddedilir_eksi_sayi_sayi_kalir():
    assert pt._formul_mu("=SUM(A1)") and pt._formul_mu("@cmd") and pt._formul_mu("+cmd|x") and pt._formul_mu("-2+3")
    assert not pt._formul_mu("-0.60") and not pt._formul_mu("−0,60") and not pt._formul_mu("+1,5") and not pt._formul_mu("001")
    assert pt.sayi_coz("-0.60") == pt.sayi_coz("-0,60") and str(pt.sayi_coz("-0.60")) == "-0.60"
    assert pt.sayi_coz("1.234,5") is None and pt.sayi_coz("1 000") is not None and pt.sayi_coz("abc") is None and pt.sayi_coz("") is None
    s = _dogrula((BASLIK + "K01,P-AGG,KA,=HYPERLINK(1),001,1.00,2026-12-01,2027-02-01\n").encode())
    assert s[0]["durum"] == "hatali" and "formül" in " ".join(s[0]["hatalar"])
    d = pt.duzeltme_csv(pt.dosya_oku(KARISIK, "d.csv"), _dogrula(KARISIK))
    satirlar = d.splitlines()
    assert satirlar[0].endswith("satir_no,durum,hata,uyari") and ",-0.60," in satirlar[4] and "'-0.60" not in d       # eksi sayı metne çevrilmedi
    assert satirlar[1].endswith(",1,gecerli,,") and ",3,hatali," in satirlar[3] and "kuruluş kimliği bilinmiyor" in satirlar[5]
    assert pt._guvenli_hucre("=1+1") == "'=1+1" and pt._guvenli_hucre("-5") == "-5" and pt._guvenli_hucre("@x") == "'@x"


def test_dosya_sinirlari_ve_bozuk_icerik():
    for icerik, parca in ((b"", "boş"), (b"x" * (pt.AZAMI_BAYT + 1), "MB"), (b"\xff\xfe\x00a", "UTF-8"), (BASLIK.encode(), "veri satırı yok"),
                          ((BASLIK + "K01,P,KA,S,001,1,2026-12-01,2027-02-01\n" * (pt.AZAMI_SATIR + 1)).encode(), "satır okunur"),
                          ((",".join(f"s{i}" for i in range(pt.AZAMI_SUTUN + 1)) + "\n1\n").encode(), "sütun")):
        with pytest.raises(pt.DosyaHatasi) as e:
            pt.dosya_oku(icerik, "d.csv")
        assert parca in str(e.value)
    f = io.BytesIO()                                              # açılınca sınırı aşan arşiv (sıkıştırılmış hâli küçük)
    with zipfile.ZipFile(f, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("xl/worksheets/sheet1.xml", b"0" * (pt.AZAMI_ACIK_BAYT + 1024))
    assert len(f.getvalue()) < pt.AZAMI_BAYT
    with pytest.raises(pt.DosyaHatasi) as e:
        pt.dosya_oku(f.getvalue(), "bomba.xlsx")
    assert "açılmış içeriği" in str(e.value)
    with pytest.raises(pt.DosyaHatasi):
        pt.dosya_oku(b"PK\x03\x04bozuk", "bozuk.xlsx")


def test_sutun_esleme_takma_adlar_acik_esleme_ve_eksik():
    es = pt.esleme_kur(["Kuruluş", "Portföy", "Katılımcı", "Tesis", "UEVÇB", "guc_mw", "Başlangıç", "bitis", "not"])
    assert es["tamam"] and es["taninmayan"] == ["not"] and es["esleme"]["santral"] == "Tesis"
    es2 = pt.esleme_kur(["org", "portfoy", "katilimci", "santral", "uevcb", "ac_mw", "baslangic", "bitis_haric"])
    assert not es2["tamam"] and es2["eksik"] == ["kurulus"] and es2["eksik_adlari"] == ["Kuruluş kodu"]
    es3 = pt.esleme_kur(["org", "portfoy", "katilimci", "santral", "uevcb", "ac_mw", "baslangic", "bitis_haric"], {"kurulus": "org"})
    assert es3["tamam"]
    assert pt.esleme_kur(["kurulus"], {"kurulus": "yok"})["hatalar"] and pt.esleme_kur(["a"], {"bilinmeyen": "a"})["hatalar"]
    assert not pt.esleme_kur(["santral", "tesis", "kurulus", "portfoy", "katilimci", "uevcb", "ac_mw", "baslangic", "bitis_haric"])["tamam"]      # iki aday sütun


def test_kt502_adla_birlestirme_yok_ayni_adli_santral_baglanmaz():
    """Aynı adlı iki santral var; dosyada kod ve UEVÇB eşleşmiyorsa ad üzerinden bağlanmaz, yeni kayıt da kendiliğinden açılmaz."""
    s = _dogrula((BASLIK + "K01,P-AGG,KA,GES A,009,1.00,2026-12-01,2027-02-01\n").encode())
    assert s[0]["durum"] == "hatali" and s[0]["plant_id"] is None and "ad ile birleştirme yapılmaz" in " ".join(s[0]["hatalar"])
    # açık eşleme ve PVQuant kimliği bağlar
    s2 = _dogrula((BASLIK + "K01,P-AGG,KC,S03,003,0.60,2026-12-01,2027-02-01\n").encode(), _baglam(santral_esleme={"S03": "33333333-3333-4333-8333-333333333333"}))
    assert s2[0]["eslesme"] == "acik" and s2[0]["durum"] == "gecerli"
    s3 = _dogrula((BASLIK + "K01,P-AGG,KC,33333333-3333-4333-8333-333333333333,003,0.60,2026-12-01,2027-02-01\n").encode())
    assert s3[0]["eslesme"] == "kimlik" and s3[0]["durum"] == "gecerli"
    # aynı UEVÇB kodu iki kayıtta → seçim istenir
    b = _baglam(); b["santraller"][1]["uevcb"] = "001"
    s4 = _dogrula((BASLIK + "K01,P-AGG,KA,S01,001,1.00,2026-12-01,2027-02-01\n").encode(), b)
    assert s4[0]["durum"] == "hatali" and "birden çok santral kaydında" in " ".join(s4[0]["hatalar"])
    # kayıttaki UEVÇB ve katılımcı kodu dosyadakiyle tutmuyorsa hata; güç farkı uyarı
    s5 = _dogrula((BASLIK + "K01,P-AGG,KX,S01,005,2.00,2026-12-01,2027-02-01\n").encode(), _baglam(santral_esleme={"S01": "11111111-1111-4111-8111-111111111111"}))
    assert "UEVÇB kodu santral kaydındakinden farklı" in " ".join(s5[0]["hatalar"]) and "katılımcı kodu santral kaydındakinden farklı" in " ".join(s5[0]["hatalar"])
    assert "kurulu güç santral kaydından farklı" in " ".join(s5[0]["uyarilar"])


def test_tarih_ay_basi_portfoy_ve_onceki_kayit_denetimleri():
    kotu = (BASLIK + "K01,P-AGG,KA,S01,001,1.00,2026-12-15,2027-02-01\n" "K01,BASKA,KB,S02,002,0.80,2026-12-01,2027-02-01\n"
            "K01,P-AGG,KC,S03,003,0.60,2027-02-01,2026-12-01\n" ",P-AGG,KC,S03,003,0.60,01.12.2026,\n").encode()
    s = _dogrula(kotu)
    assert "ayın 1'inde" in " ".join(s[0]["hatalar"]) and "başka portföye ait" in " ".join(s[1]["hatalar"]) and "bitiş, başlangıçtan sonra" in " ".join(s[2]["hatalar"])
    assert {"Kuruluş kodu boş", "başlangıç YYYY-AA-GG biçiminde değil"} <= set(s[3]["hatalar"]) and any("bitiş" in h and "boş" in h for h in s[3]["hatalar"])
    # analitik portföyde ay ortası serbest
    assert _dogrula((BASLIK + "K01,P-AGG,KA,S01,001,1.00,2026-12-15,2027-01-20\n").encode(), _baglam(tur="ozel"))[0]["durum"] == "gecerli"
    # portföyde çakışan önceki üyelik
    onceki = _baglam(uyelikler=[{"plant_id": "11111111-1111-4111-8111-111111111111", "gecerli_bas": date(2026, 11, 1), "gecerli_bit": date(2027, 1, 1)}])
    assert "çakışan bir üyeliği zaten var" in " ".join(_dogrula(DUZELTILMIS, onceki)[0]["hatalar"]) and _dogrula(DUZELTILMIS, onceki)[1]["durum"] == "gecerli"


def test_kt503_kt504_dsg_sirket_bazi_ve_toplayici_kurulus():
    b = _baglam(tur="dsg"); b["santraller"][1]["katilimci"] = "KA"          # KA'nın iki santrali var
    s = _dogrula((BASLIK + "K01,P-AGG,KA,S01,001,1.00,2026-12-01,2027-02-01\n").encode(), b)
    assert s[0]["durum"] == "hatali" and "DSG üyeliği şirket bazındadır" in " ".join(s[0]["hatalar"])
    ikisi = (BASLIK + "K01,P-AGG,KA,S01,001,1.00,2026-12-01,2027-02-01\nK01,P-AGG,KA,S02,002,0.80,2026-12-01,2027-02-01\n").encode()
    assert [x["durum"] for x in _dogrula(ikisi, b)] == ["gecerli", "gecerli"]
    assert _dogrula((BASLIK + "K01,P-AGG,KA,S01,001,1.00,2026-12-01,2027-02-01\n").encode(), _baglam())[0]["durum"] == "gecerli"      # toplayıcı üyeliği santral bazında
    bt = _baglam(tur="dsg"); bt["kuruluslar"][0]["tur"] = "toplayici"
    assert "toplayıcı kuruluş DSG üyesi ya da tarafı olamaz" in " ".join(_dogrula(DUZELTILMIS, bt)[0]["hatalar"])


def test_kt505_kt506_kt509_gecerlilik_onerileri():
    a = pt.gecerlilik_onerisi("lisansli", date(2027, 1, 29)); b = pt.gecerlilik_onerisi("lisansli", date(2027, 1, 30))
    assert a["gecerli_bas"] == "2027-02-01" and a["kesinlik"] == "kural" and a["son_gun"] == "2027-01-29"
    assert b["kesinlik"] == "tahmini" and b["gecerli_bas"] == "2027-03-01"
    assert pt.gecerlilik_onerisi("lisanssiz", date(2027, 1, 20))["gecerli_bas"] == "2027-02-01" and pt.gecerlilik_onerisi("lisanssiz", date(2027, 1, 21))["gecerli_bas"] == "2027-03-01"
    d = pt.gecerlilik_onerisi("dsg", date(2027, 1, 31))
    assert d["kesinlik"] == "belirsiz" and "EPYS'teki son saati kontrol edin" in d["not"] and "hükmü vermez" in d["not"]
    assert pt.gecerlilik_onerisi("dsg", date(2027, 1, 15))["kesinlik"] == "kural"
    assert pt.gecerlilik_onerisi("lisansli", date(2028, 2, 27))["son_gun"] == "2028-02-27"      # artık yıl şubatı: 29 − 2
    with pytest.raises(ValueError):
        pt.gecerlilik_onerisi("baska", date(2027, 1, 1))


def test_kt508_topluluk_sinirlari_sinir_degeri_gecer_disi_uyari():
    lis = lambda mw: pt.topluluk_denetimi("lisansli", mw)      # noqa: E731
    assert lis([10.0] * 30) == [] and any("30 birim" in u for u in lis([10.0] * 31))
    assert lis([5.0, 5.0]) == [] and any("en az 10 MW" in u for u in lis([5.0, 4.9]))
    assert lis([100.0] * 5) == [] and any("500 MW" in u for u in lis([100.0] * 5 + [0.1]))
    assert any("tesis başına" in u for u in lis([100.1, 20.0])) and not any("tesis başına" in u for u in lis([100.0, 20.0]))
    assert any("tek birimli" in u for u in lis([50.0]))
    siz = lambda mw: pt.topluluk_denetimi("lisanssiz", mw)     # noqa: E731
    assert siz([2.0] * 100) == [] and any("100 birim" in u for u in siz([1.0] * 101))
    assert siz([5.0, 5.0]) == [] and any("en az 10 MW" in u for u in siz([5.0, 4.9])) and any("200 MW" in u for u in siz([100.0, 100.1])) and siz([100.0, 100.0]) == []


def test_kapsam_ozeti_dosya_esleme_ve_veri_surumuyle_degisir():
    t = pt.kapsam_ozeti("d1", "pf", {"kurulus": "kurulus"}, {}, [], "v1")
    assert t == pt.kapsam_ozeti("d1", "pf", {"kurulus": "kurulus"}, {}, [], "v1")
    for fark in (("d2", "pf", {"kurulus": "kurulus"}, {}, [], "v1"), ("d1", "pf2", {"kurulus": "kurulus"}, {}, [], "v1"), ("d1", "pf", {"kurulus": "org"}, {}, [], "v1"),
                 ("d1", "pf", {"kurulus": "kurulus"}, {"S01": "x"}, [], "v1"), ("d1", "pf", {"kurulus": "kurulus"}, {}, ["S09"], "v1"), ("d1", "pf", {"kurulus": "kurulus"}, {}, [], "v2")):
        assert pt.kapsam_ozeti(*fark) != t


# ------------------------------------------------------------------------------------------------ DB
@pytest.fixture()
def ortam():
    from tests import p6_ortak as o
    from pvquant.db import sistem_baglami
    from pvquant.services import portfoy_varlik_service as pv
    o.sema_kur()
    with sistem_baglami() as s:
        k = o.kurulus_kur(s, "Örnek Toplayıcı", {"admin1": "admin", "admin2": "admin", "editor": "editor", "viewer": "viewer"})
        dis = o.kurulus_kur(s, "İlgisiz Kuruluş", {"admin": "admin"})
        k["plant"] = {kod: o.santral_kur(s, k["tid"], ad, kwp, {"segment": "lisansli_serbest", "uevcb": uev, "piyasa_katilimcisi": kat}, ac_kw=kwp)
                      for kod, ad, kwp, uev, kat in (("S01", "GES A", 1000.0, "001", "KA"), ("S02", "GES B", 800.0, "002", "KB"), ("S03", "GES C", 600.0, "003", "KC"))}
    a1 = {"sub": k["kullanici"]["admin1"], "role": "admin"}
    pv.kurulus_ekle(k["tid"], "Örnek Katılımcı", "sahip", epias_kodu="K01", aktor=a1)
    k["portfoy"] = pv.portfoy_ekle(k["tid"], "P-AGG", "toplayici", "2026-01-01", aktor=a1)
    yield k, dis
    o.temizle([k["tid"], dis["tid"]])


def _ed(k):
    return {"sub": k["kullanici"]["editor"], "role": "editor", "tenant_id": k["tid"]}


def _say(k):
    from pvquant.db import tenant_baglami
    with tenant_baglami(k["tid"]) as s:
        return (s.execute(text("SELECT count(*) FROM portfoy_uyelik")).scalar(), s.execute(text("SELECT count(*) FROM p6_aktarim")).scalar(),
                s.execute(text("SELECT count(*) FROM plants")).scalar())


def test_db_ornek_dosya_onizleme_yazmaz_hatali_onay_sifir_duzeltilmis_bir_kez_islenir(ortam):
    """girdiler/02: hatalı dosyayı onaylayınca kalıcı kayıt 0; düzeltilmiş dosya → 2 üyelik, doğrulama bekliyor; tekrar yüklenince yine 2."""
    from pvquant.services import p6_toplu_service as ts
    from pvquant.services import portfoy_varlik_service as pv
    k, _ = ortam
    once = _say(k)
    o = ts.onizle(k["tid"], _ed(k), k["portfoy"], KARISIK, "02_uyelik_karisik.csv", bugun=BUGUN)
    assert o["durum"] == "hatali" and o["ozet"]["hata_satirlari"] == [3, 4, 5] and o["yazildi"] == 0 and "hiçbir kayıt yazmadı" in o["not"] and _say(k) == once
    with pytest.raises(ts.TopluHata) as e:
        ts.onayla(k["tid"], _ed(k), k["portfoy"], KARISIK, o["kapsam_ozeti"], bugun=BUGUN)
    assert "hiçbir kayıt yazılmadı" in str(e.value) and _say(k) == once == (BEKLENEN["ilk_yazilan"], 0, 3)
    d = ts.duzeltme_dosyasi(k["tid"], _ed(k), k["portfoy"], KARISIK, bugun=BUGUN)
    assert d.count("\n") == 6 and ",5,hatali," in d and _say(k) == once
    o2 = ts.onizle(k["tid"], _ed(k), k["portfoy"], DUZELTILMIS, "duzeltilmis.csv", bugun=BUGUN)
    assert o2["durum"] == "hazir" and o2["ozet"]["yazilabilir"] and _say(k) == once
    assert any("işletmede olduğu doğrulanamadı" in u for s in o2["satirlar"] for u in s["uyarilar"])       # mevcut servisin toplayıcı giriş uyarısı önizlemede
    r = ts.onayla(k["tid"], _ed(k), k["portfoy"], DUZELTILMIS, o2["kapsam_ozeti"], "duzeltilmis.csv", bugun=BUGUN)
    assert r["yazildi"] == 2 and _say(k) == (BEKLENEN["duzeltilmis_tekrar_sonrasi"], 1, 3)
    uy = pv.uyeler(k["tid"], k["portfoy"], date(2026, 12, 15))
    assert len(uy) == 2 and {u["onay_durumu"] for u in uy} == {"bekliyor"} and {str(u["plant_id"]) for u in uy} == {k["plant"]["S01"], k["plant"]["S02"]}
    assert all(u["dogrulama_etkin"] == "beyan" for u in uy)                                                   # bekleyen kayıt doğrulanmış sayılmaz
    # aynı dosya yeniden: eski önizleme özeti → «yeni önizleme»; yeni önizleme → çakışma hatası; hiçbir durumda üçüncü kayıt yok
    with pytest.raises(ts.TopluCakisma):
        ts.onayla(k["tid"], _ed(k), k["portfoy"], DUZELTILMIS, o2["kapsam_ozeti"], bugun=BUGUN)
    o3 = ts.onizle(k["tid"], _ed(k), k["portfoy"], DUZELTILMIS, bugun=BUGUN)
    assert o3["durum"] == "hatali" and all("çakışan bir üyeliği zaten var" in " ".join(s["hatalar"]) for s in o3["satirlar"])
    with pytest.raises(ts.TopluHata):
        ts.onayla(k["tid"], _ed(k), k["portfoy"], DUZELTILMIS, o3["kapsam_ozeti"], bugun=BUGUN)
    assert _say(k) == (2, 1, 3) and ts.gecmis(k["tid"], k["portfoy"])[0]["yazilan_uyelik"] == 2


def test_db_onizleme_eskirse_yeni_onizleme_istenir(ortam):
    from pvquant.services import p6_toplu_service as ts
    from pvquant.services import portfoy_varlik_service as pv
    k, _ = ortam
    o = ts.onizle(k["tid"], _ed(k), k["portfoy"], DUZELTILMIS, bugun=BUGUN)
    pv.uyelik_ekle(k["tid"], k["portfoy"], k["plant"]["S03"], "2026-12-01", aktor={"sub": k["kullanici"]["admin1"], "role": "admin"}, bugun=BUGUN)     # veri sürümü değişti
    with pytest.raises(ts.TopluCakisma) as e:
        ts.onayla(k["tid"], _ed(k), k["portfoy"], DUZELTILMIS, o["kapsam_ozeti"], bugun=BUGUN)
    assert "yeni önizleme" in str(e.value) and _say(k)[0] == 1
    with pytest.raises(ts.TopluCakisma):                                                                       # başka dosyanın özetiyle onay
        ts.onayla(k["tid"], _ed(k), k["portfoy"], DUZELTILMIS, "0" * 64, bugun=BUGUN)
    # sütun eşleme değişirse de özet değişir
    o2 = ts.onizle(k["tid"], _ed(k), k["portfoy"], DUZELTILMIS, bugun=BUGUN)
    with pytest.raises(ts.TopluCakisma):
        ts.onayla(k["tid"], _ed(k), k["portfoy"], DUZELTILMIS, o2["kapsam_ozeti"], santral_esleme={"S01": k["plant"]["S01"]}, bugun=BUGUN)
    assert _say(k)[0] == 1


def test_db_yazim_ortasinda_hata_hepsini_geri_alir(ortam, monkeypatch):
    """Atomik aktarım: ikinci satırda servis hatası → birinci satır da yazılmaz, aktarım kaydı oluşmaz."""
    from pvquant.services import p6_toplu_service as ts
    from pvquant.services import portfoy_varlik_service as pv
    k, _ = ortam
    o = ts.onizle(k["tid"], _ed(k), k["portfoy"], DUZELTILMIS, bugun=BUGUN)
    asil = ts._satir_yaz; sayac = {"n": 0}

    def bozuk(s, tenant_id, portfoy_id, satir, aktor, g):
        sayac["n"] += 1
        r = asil(s, tenant_id, portfoy_id, satir, aktor, g)
        if sayac["n"] == 4:                       # önizleme 2 satır (geri alınır) + onayın ilk satırı yazıldıktan SONRA ikinci satır
            raise pv.PortfoyHatasi("sentetik hata: ikinci satır")
        return r
    monkeypatch.setattr(ts, "_satir_yaz", bozuk)
    with pytest.raises(ts.TopluHata) as e:
        ts.onayla(k["tid"], _ed(k), k["portfoy"], DUZELTILMIS, o["kapsam_ozeti"], bugun=BUGUN)
    assert "hiçbir kayıt yazılmadı" in str(e.value) and sayac["n"] == 4 and _say(k) == (0, 0, 3)
    monkeypatch.setattr(ts, "_satir_yaz", asil)
    assert ts.onayla(k["tid"], _ed(k), k["portfoy"], DUZELTILMIS, o["kapsam_ozeti"], bugun=BUGUN)["yazildi"] == 2 and _say(k) == (2, 1, 3)


def test_db_eszamanli_onay_cogaltmaz(ortam):
    from pvquant.services import p6_toplu_service as ts
    k, _ = ortam
    o = ts.onizle(k["tid"], _ed(k), k["portfoy"], DUZELTILMIS, bugun=BUGUN)
    sonuc = []

    def kos():
        try:
            sonuc.append(("ok", ts.onayla(k["tid"], _ed(k), k["portfoy"], DUZELTILMIS, o["kapsam_ozeti"], bugun=BUGUN)["yazildi"]))
        except (ts.TopluCakisma, ts.TopluHata) as e:
            sonuc.append(("ret", type(e).__name__))
    is_parcalari = [threading.Thread(target=kos) for _ in range(4)]
    [t.start() for t in is_parcalari]; [t.join(60) for t in is_parcalari]
    assert sorted(x[0] for x in sonuc) == ["ok", "ret", "ret", "ret"] and _say(k) == (2, 1, 3)


def test_db_yeni_santral_kaydi_yalniz_acikca_istenirse(ortam):
    from pvquant.db import tenant_baglami
    from pvquant.services import p6_toplu_service as ts
    k, _ = ortam
    dosya = (BASLIK.strip() + ",enlem,boylam,santral_adi,dc_kwp\nK01,P-AGG,0KD,S09,009,0.70,2026-12-01,2027-02-01,37.5,32.5,GES Yeni,840\n").encode()
    o = ts.onizle(k["tid"], _ed(k), k["portfoy"], dosya, bugun=BUGUN)
    assert o["durum"] == "hatali" and "yeni kayıt açmayı açıkça seçin" in " ".join(o["satirlar"][0]["hatalar"]) and _say(k) == (0, 0, 3)
    o2 = ts.onizle(k["tid"], _ed(k), k["portfoy"], dosya, yeni_kayit=["S09"], bugun=BUGUN)
    assert o2["durum"] == "hazir" and o2["satirlar"][0]["islem"] == "yeni_santral_ve_uyelik" and o2["ozet"]["yeni_santral"] == 1 and _say(k) == (0, 0, 3)      # önizleme santral de açmaz
    eksik = dosya.replace(b",840", b",")
    assert "kWp, DC" in " ".join(ts.onizle(k["tid"], _ed(k), k["portfoy"], eksik, yeni_kayit=["S09"], bugun=BUGUN)["satirlar"][0]["hatalar"])
    r = ts.onayla(k["tid"], _ed(k), k["portfoy"], dosya, o2["kapsam_ozeti"], yeni_kayit=["S09"], bugun=BUGUN)
    assert r["yeni_santral"] == 1 and _say(k) == (1, 1, 4)
    with tenant_baglami(k["tid"]) as s:
        pl = s.execute(text("SELECT name, capacity_kwp, ac_limit_kw, params_json FROM plants WHERE name = 'GES Yeni'")).first()
        assert pl.capacity_kwp == 840.0 and pl.ac_limit_kw == 700.0 and pl.params_json["uevcb"] == "009" and pl.params_json["piyasa_katilimcisi"] == "0KD"     # baştaki sıfır korunur
        assert s.execute(text("SELECT count(*) FROM santral_kunye k JOIN plants p ON p.id = k.plant_id WHERE p.name = 'GES Yeni'")).scalar() == 1


def test_db_api_rol_sablon_xlsx_ve_baska_kurulus(ortam, monkeypatch):
    import openpyxl
    from tests import p6_ortak as o
    k, dis = ortam
    monkeypatch.setattr("pvquant.services.p6_toplu_service._bugun", lambda g=None: BUGUN)
    app = o.uygulama(); pid = k["portfoy"]
    ed = o.Istemci(app, k["tid"], "editor", k["kullanici"]["editor"]); vi = o.Istemci(app, k["tid"], "viewer", k["kullanici"]["viewer"])
    yb = o.Istemci(app, dis["tid"], "admin", dis["kullanici"]["admin"])
    sab = vi.get(f"/v1/portfoyler/{pid}/toplu-yukleme/sablon")
    assert sab.status_code == 200 and sab.text.startswith("kurulus,portfoy,katilimci,santral,uevcb,ac_mw,baslangic,bitis_haric") and pt.esleme_kur(sab.text.splitlines()[0].split(","))["tamam"]
    g = vi.get(f"/v1/portfoyler/{pid}/toplu-yukleme").json()
    assert g["gecmis"] == [] and g["sinirlar"]["satir"] == pt.AZAMI_SATIR and "ad ile eşlenmez" in g["not"]
    dosya = {"dosya": ("d.csv", KARISIK, "text/csv")}
    assert vi.post(f"/v1/portfoyler/{pid}/toplu-yukleme/onizle", files=dosya).status_code == 403
    assert yb.post(f"/v1/portfoyler/{pid}/toplu-yukleme/onizle", files=dosya).status_code == 404 and yb.get(f"/v1/portfoyler/{pid}/toplu-yukleme").status_code == 404
    r = ed.post(f"/v1/portfoyler/{pid}/toplu-yukleme/onizle", files=dosya); assert r.status_code == 200, r.text
    assert r.json()["ozet"]["hata_satirlari"] == [3, 4, 5]
    dz = ed.post(f"/v1/portfoyler/{pid}/toplu-yukleme/onizle", files=dosya, data={"duzeltme": "1"})
    assert dz.status_code == 200 and dz.headers["content-type"].startswith("text/csv") and "hata" in dz.text.splitlines()[0]
    assert ed.post(f"/v1/portfoyler/{pid}/toplu-yukleme/onayla", files=dosya, data={"kapsam_ozeti": r.json()["kapsam_ozeti"]}).status_code == 422
    assert ed.post(f"/v1/portfoyler/{pid}/toplu-yukleme/onizle", files={"dosya": ("d.csv", b"\xff\xfe\x00", "text/csv")}).status_code == 422
    assert ed.post(f"/v1/portfoyler/{pid}/toplu-yukleme/onizle", files={"dosya": ("d.csv", b"x" * (pt.AZAMI_BAYT + 5), "text/csv")}).status_code == 413
    assert ed.post(f"/v1/portfoyler/{pid}/toplu-yukleme/onizle", files=dosya, data={"esleme": "{bozuk"}).status_code == 422
    es = ed.post(f"/v1/portfoyler/{pid}/toplu-yukleme/onizle", files={"dosya": ("d.csv", DUZELTILMIS.replace(b"kurulus,", b"org,"), "text/csv")}).json()
    assert es["durum"] == "esleme_gerekli" and es["eksik_alanlar"] == ["kurulus"] and es["satirlar"] == []
    wb = openpyxl.Workbook(); ws = wb.active
    for satir in DUZELTILMIS.decode().strip().splitlines():
        ws.append(satir.split(","))                                                    # bütün hücreler metin: kodlar korunur
    f = io.BytesIO(); wb.save(f)
    x = {"dosya": ("d.xlsx", f.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")}
    ox = ed.post(f"/v1/portfoyler/{pid}/toplu-yukleme/onizle", files=x).json()
    assert ox["durum"] == "hazir" and ox["bicim"] == "xlsx"
    ok = ed.post(f"/v1/portfoyler/{pid}/toplu-yukleme/onayla", files=x, data={"kapsam_ozeti": ox["kapsam_ozeti"]})
    assert ok.status_code == 200 and ok.json()["yazildi"] == 2
    assert ed.post(f"/v1/portfoyler/{pid}/toplu-yukleme/onayla", files=x, data={"kapsam_ozeti": ox["kapsam_ozeti"]}).status_code == 409
    assert vi.get(f"/v1/portfoyler/{pid}/toplu-yukleme").json()["gecmis"][0]["yazilan_uyelik"] == 2 and _say(k) == (2, 1, 3)
