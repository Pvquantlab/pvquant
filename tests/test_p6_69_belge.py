"""P6 6.9 — DSG uzlaştırma belgesi. KT-901…910 ve girdiler/04_belge.csv beklentileri. Saf testler DB'siz; `test_db_*` gerçek ürün yolunu sınar.
Veriler SENTETİKTİR (KT-906 tutarları EPİAŞ'ın 2022 kılavuz ekranındaki yayımlanmış örnektir). Gerçek resmî belge örneği yoktur."""
from __future__ import annotations

import json
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from pvquant.ext.platform import p6_belge as pb

VERI = Path(__file__).parent / "data" / "p6"
BEKLENEN = json.loads((VERI / "00_beklenen.json").read_text(encoding="utf-8"))["belge"]
ORNEK = (VERI / "04_belge.csv").read_bytes()
UYELER = [{"kod": "K-100", "ad": "Güneş Enerji A.Ş.", "plant_id": "p1"}, {"kod": "K-200", "ad": "Güneş Enerji A.Ş.", "plant_id": "p2"}, {"kod": "K-300", "ad": "Bozkır GES", "plant_id": "p3"}]


def onizle(icerik: bytes, donem="2026-11", grup="D-01", uyeler=None, **kw):
    return pb.belge_dogrula(pb.belge_oku(icerik, "belge.csv"), donem, grup, UYELER if uyeler is None else uyeler, **kw)


def csv_(satirlar, baslik="grup;donem;revizyon;kalem;yon;tutar_tl"):
    return (baslik + "\n" + "\n".join(satirlar) + "\n").encode("utf-8")


def test_turkce_sayi_bicimi_ve_kt908_belirsiz_sayi_tahmin_edilmez():
    assert pb.sayi_coz("1.005,01") == Decimal("1005.01") and pb.sayi_coz("7,50") == Decimal("7.50") and pb.sayi_coz("1,005.01") == Decimal("1005.01")
    assert pb.sayi_coz("25.199.855,46") == Decimal("25199855.46") and pb.sayi_coz("1.234.567") == Decimal("1234567") and pb.sayi_coz("1234") == Decimal("1234")
    assert pb.sayi_coz("(500,00)") == Decimal("-500.00") and pb.sayi_coz("−500") == Decimal("-500") and pb.sayi_coz("-0,5 TL") == Decimal("-0.5")
    for belirsiz in ("1.234", "1,234", "-12.500"):
        with pytest.raises(pb.BelirsizSayi):
            pb.sayi_coz(belirsiz)
    assert pb.sayi_coz("1.234", ",") == Decimal("1234") and pb.sayi_coz("1.234", ".") == Decimal("1.234") and pb.sayi_coz("1,234", ",") == Decimal("1.234")
    for bozuk in ("", "12a", "1.23.4", "1,2,3", "12.3456,7", "=1+1"):
        with pytest.raises(pb.BelgeHatasi):
            pb.sayi_coz(bozuk)
    assert pb.tl(Decimal("-1005.005")) == "-1005.01" and pb.tr_tl("-1005.01") == "−1.005,01" and pb.tr_tl("7.5") == "7,50" and pb.tr_tl("1234567.8") == "1.234.567,80"
    o = onizle(csv_(["D-01;2026-11;1;GRUP_EDT;borc;1.234"]))
    assert o["durum"] == "hatali" and o["hatalar"][0]["kod"] == "belirsiz_sayi" and "ondalık ayırıcıyı onaylayın" in o["hatalar"][0]["metin"]
    assert onizle(csv_(["D-01;2026-11;1;GRUP_EDT;borc;1.234"]), ondalik=",")["icerik"]["toplamlar"]["grup_edt_tl"] == "-1234.00"
    assert onizle(csv_(["D-01;2026-11;1;GRUP_EDT;borc;1.234"]), ondalik=".")["icerik"]["toplamlar"]["grup_edt_tl"] == "-1.23"


def test_ornek_belge_kt901_grup_toplami_bilinmeyen_kalem_ve_kiyas():
    o = onizle(ORNEK)
    ic = o["icerik"]; t = ic["toplamlar"]
    assert o["durum"] == "gecerli" and ic["belge_turu"] == "grup_toplami" and ic["uye_kirilimi"] is BEKLENEN["uye_kirilimi"] and ic["uye_tutarlari"] == []
    assert t["grup_edt_tl"] == BEKLENEN["grup_edt_tl"] and t["bilinmeyen_tl"] == BEKLENEN["bilinmeyen_tl"] and t["tum_kalemler_net_tl"] == BEKLENEN["tum_kalemler_net_tl"]
    assert ic["bilinmeyen_kalemler"] == ["EK_BILINMEYEN"] and o["onay_gerekli"] == ["bilinmeyen_kalem"] and ic["revizyon"] == "1"
    assert ic["inceleme_listesi"] == [{"no": 2, "kalem_ham": "EK_BILINMEYEN", "yon": "alacak", "tutar": "7.50", "neden": "bilinmeyen kalem"}]            # bilinmeyen satır kaybolmadı
    assert ic["satirlar"][0] == {"no": 1, "kalem": "GRUP_EDT", "kalem_ham": "GRUP_EDT", "bilinen": True, "yon": "borc", "tutar": "1005.01", "isaretli": "-1005.01",
                                 "uye_kodu": None, "uye_adi": None, "uye_plant_id": None, "cati": False, "diger": {}}
    assert any("üye payı üretilmez" in w for w in o["uyarilar"]) and "beyanıdır" in o["kaynak_notu"] and "gerçek örnekle sınanmadı" in o["sablon_notu"]
    hesap = {"grup_edt_tl": Decimal("-1000.01"), "donem": "2026-11", "grup": "D-01", "birim": "TL", "kural_sicili_sha": "abc", "kayit_id": "k1", "kaynak": "sentetik"}
    k = pb.kiyas(ic, hesap, "abc")
    assert k["durum"] == "ok" and k["belge_eksi_hesap_tl"] == BEKLENEN["belge_eksi_hesap_tl"] and k["fark_tanimi"] == "belge − hesap" and k["fark_yonu"] == "belge, hesaptan 5,00 TL daha borçlu"
    assert k["belgedeki"]["grup_edt_tl"] == "-1005.01" and k["hesaplanan"]["grup_edt_tl"] == "-1000.01" and k["sozlesmeyle_dagitilan"]["tutar_tl"] is None      # üç tutar ayrı
    assert k["uye_kiyasi"] is None and "üye düzeyinde resmî kıyas üretilmez" in k["uye_notu"] and "Bilinmeyen kalemler farka katılmadı" in k["not"]
    assert pb.kiyas(ic, {**hesap, "grup_edt_tl": Decimal("-1010.01")}, "abc")["fark_yonu"] == "belge, hesaptan 5,00 TL daha alacaklı"
    for bozuk, neden in ((None, "hesap kaydı yok"), ({**hesap, "donem": "2026-10"}, "dönem farklı"), ({**hesap, "grup": "D-02"}, "kapsam farklı"), ({**hesap, "birim": "USD"}, "birim farklı"),
                         ({**hesap, "kural_sicili_sha": "xyz"}, "kural sicili farklı"), ({**hesap, "kural_sicili_sha": None}, "kural kimliği yok"), ({**hesap, "grup_edt_tl": None}, "grup tutarı yok")):
        kk = pb.kiyas(ic, bozuk, "abc")
        assert kk["durum"] == "kiyaslanamaz" and any(neden in n for n in kk["nedenler"]) and "belge_eksi_hesap_tl" not in kk
    on = pb.kiyas(ic, hesap, "abc", "Ön hesap — kurum teyidi bekliyor")
    assert on["k1"] == "Ön hesap — kurum teyidi bekliyor" and on["hesaplanan"]["on_hesap"] == "Ön hesap — kurum teyidi bekliyor" and "fark kesin sayılmaz" in on["not"]


def test_yanlis_ay_yanlis_grup_ve_baska_gruba_ait_ornek():
    assert [h["kod"] for h in onizle(ORNEK, donem="2026-10")["hatalar"]] == ["yanlis_ay", "yanlis_ay"]
    yg = onizle(ORNEK, grup="D-02")
    assert yg["durum"] == "hatali" and yg["hatalar"][0]["kod"] == "yanlis_grup" and "«D-01» grubuna ait" in yg["hatalar"][0]["metin"] and yg["icerik"]["satirlar"] == []
    karisik = onizle(csv_(["D-01;2026-11;1;GRUP_EDT;borc;10,00", "D-09;2026-11;1;GRUP_EDT;borc;99,00"]))
    assert karisik["durum"] == "hatali" and karisik["hatalar"][0]["satir"] == 2 and karisik["icerik"]["toplamlar"]["grup_edt_tl"] == "-10.00"
    for bozuk in ("2026-13", "2026/11", "202611", ""):
        with pytest.raises(pb.BelgeHatasi):
            onizle(ORNEK, donem=bozuk)
    with pytest.raises(pb.BelgeHatasi):
        onizle(ORNEK, kaynak_turu="resmi")
    for dosya in (b"", b"grup;donem\n", b"a;a;b\n1;2;3\n", b"\xff\xfe"):
        with pytest.raises(pb.BelgeHatasi):
            pb.belge_oku(dosya)


def test_kt902_uye_detayi_ayri_alanda_ve_ayni_isimli_kurulus_adla_eslenmez():
    b = "grup;donem;kalem;yon;tutar_tl;organizasyon_kodu;organizasyon"
    o = onizle(csv_(["D-01;2026-11;GRUP_EDT;borc;600,00;K-100;Güneş Enerji A.Ş.", "D-01;2026-11;GRUP_EDT;borc;400,01;K-200;Güneş Enerji A.Ş.",
                     "D-01;2026-11;KUPST;borc;6,00;K-100;Güneş Enerji A.Ş."], b), kaynak_turu="epys_disa_aktarim")
    ic = o["icerik"]
    assert o["durum"] == "gecerli" and ic["belge_turu"] == "epys_uye_detayi" and ic["uye_kirilimi"] is True and ic["toplamlar"]["grup_edt_tl"] is None      # grup satırı yok: grup tutarı uydurulmaz
    assert [(u["uye_kodu"], u["belgedeki_net_tl"], u["kalemler"]) for u in ic["uye_tutarlari"]] == [("K-100", "-606.00", {"GRUP_EDT": "-600.00", "KUPST": "-6.00"}),
                                                                                                   ("K-200", "-400.01", {"GRUP_EDT": "-400.01"})]
    assert pb.kiyas(ic, {"grup_edt_tl": Decimal("-1000"), "donem": "2026-11", "grup": "D-01", "birim": "TL", "kural_sicili_sha": "a"}, "a")["durum"] == "kiyaslanamaz"
    adla = onizle(csv_(["D-01;2026-11;GRUP_EDT;borc;600,00;Güneş Enerji A.Ş."], "grup;donem;kalem;yon;tutar_tl;organizasyon"))
    assert adla["durum"] == "hatali" and adla["hatalar"][0]["kod"] == "uye_eslenemedi" and "2 üyede geçiyor; adla eşleme yapılmaz" in adla["hatalar"][0]["metin"]
    tek = onizle(csv_(["D-01;2026-11;GRUP_EDT;borc;600,00;Bozkır GES"], "grup;donem;kalem;yon;tutar_tl;organizasyon"))
    assert tek["durum"] == "gecerli" and tek["icerik"]["uye_tutarlari"][0]["uye_kodu"] == "K-300" and tek["icerik"]["belge_turu"] == "uye_detayi"
    assert onizle(csv_(["D-01;2026-11;GRUP_EDT;borc;1,00;K-999;Yabancı"], b))["hatalar"][0]["kod"] == "uye_eslenemedi"
    # belgedeki üye tutarı ile hesap ayrı: kıyas yalnız yan yana koyar
    karma = onizle(csv_(["D-01;2026-11;GRUP_EDT;borc;1.005,01;;", "D-01;2026-11;BIREYSEL_EDT;borc;10,00;K-300;Bozkır GES"], b))
    k = pb.kiyas(karma["icerik"], {"grup_edt_tl": Decimal("-1000.01"), "donem": "2026-11", "grup": "D-01", "birim": "TL", "kural_sicili_sha": "a", "uyeler": {"p3": "-12.00"}}, "a")
    assert k["uye_kiyasi"] == [{"uye_kodu": "K-300", "uye_adi": "Bozkır GES", "belgedeki_net_tl": "-10.00", "hesaplanan_net_tl": "-12.00", "belge_eksi_hesap_tl": "2.00"}]


def test_kt903_kt904_duzeltme_donemi_ve_ters_donem():
    o = onizle(csv_(["D-01;2026-10;2;GDDK;borc;500,00"]), donem="2026-10", versiyon_donemi="2027-02")
    ic = o["icerik"]
    assert o["durum"] == "gecerli" and ic["kural_donemi"] == "2026-10" and ic["nakit_donemi"] == "2027-02" and ic["versiyon_donemi"] == "2027-02"
    assert any("formül ve eşik 2026-10 dönemine, nakit etkisi 2027-02 dönemine" in w for w in o["uyarilar"])
    ters = onizle(csv_(["D-01;2026-10;1;GDDK;borc;500,00"]), donem="2026-10", versiyon_donemi="2026-09")
    assert ters["durum"] == "hatali" and ters["hatalar"][0]["kod"] == "ters_donem"
    sutunlu = onizle(csv_(["D-01;2026-10;2027-02;GDDK;borc;1,00", "D-01;2026-10;2027-03;GDDK;borc;1,00"], "grup;donem;versiyon_donemi;kalem;yon;tutar_tl"), donem="2026-10")
    assert sutunlu["hatalar"][-1]["kod"] == "karisik_versiyon"


def test_kt905_isaret_donusumu_iki_yazim_ayni_sonuc():
    isaretli = onizle(csv_(["D-01;2026-11;GDDK;-500,00"], "grup;donem;kalem;tutar_tl"))["icerik"]["satirlar"][0]
    yonlu = onizle(csv_(["D-01;2026-11;GDDK;Borç;500,00"], "grup;donem;kalem;yon;tutar_tl"))["icerik"]["satirlar"][0]
    assert (isaretli["yon"], isaretli["tutar"], isaretli["isaretli"]) == (yonlu["yon"], yonlu["tutar"], yonlu["isaretli"]) == ("borc", "500.00", "-500.00")
    assert onizle(csv_(["D-01;2026-11;GDDK;750,25"], "grup;donem;kalem;tutar_tl"))["icerik"]["satirlar"][0]["yon"] == "alacak"
    celiski = onizle(csv_(["D-01;2026-11;GDDK;borc;-500,00"], "grup;donem;kalem;yon;tutar_tl"))
    assert celiski["hatalar"][0]["kod"] == "isaret_yon_celiskisi" and onizle(csv_(["D-01;2026-11;GDDK;sol;5,00"], "grup;donem;kalem;yon;tutar_tl"))["hatalar"][0]["kod"] == "yon"


def test_kt906_net_tutar_uyusmazligi_uyari_belge_degeri_degismez():
    a = pb.net_denetimi(pb.sayi_coz("25.199.855,46"), pb.sayi_coz("21.355.757,42"), pb.sayi_coz("3.844.098,04"))
    b = pb.net_denetimi(pb.sayi_coz("33.116.666,81"), pb.sayi_coz("28.063.928,83"), pb.sayi_coz("5.052.737,98"))
    assert a["hesaplanan_net"] == "3844098.04" and a["uyusuyor"] is True and b["hesaplanan_net"] == "5052737.98" and b["uyusuyor"] is True and a["uyari"] is None
    u = pb.net_denetimi("25199855.46", "21355757.42", "3844098.00")
    assert u["uyusuyor"] is False and u["belge_net"] == "3844098.00" and u["fark"] == "-0.04" and "belge değeri değiştirilmedi" in u["uyari"]
    o = onizle(csv_(["D-01;2026-11;PIU;alacak;25.199.855,46;21.355.757,42;3.844.098,00"], "grup;donem;kalem;yon;tutar_tl;kesinti;net"))
    assert o["durum"] == "gecerli" and o["icerik"]["satirlar"][0]["net"] == "3844098.00" and any("Satır 1" in w and "uyuşmuyor" in w for w in o["uyarilar"])
    toplamli = onizle(csv_(["D-01;2026-11;1;GRUP_EDT;borc;1.005,01", "D-01;2026-11;1;TOPLAM;borc;1.000,00"]))
    assert toplamli["durum"] == "gecerli" and toplamli["icerik"]["toplamlar"]["belge_toplam_satiri_tl"] == "-1000.00" and toplamli["icerik"]["toplamlar"]["tum_kalemler_net_tl"] == "-1005.01"
    assert any("toplam satırı (−1.000,00)" in w and "uyuşmuyor" in w for w in toplamli["uyarilar"]) and len(toplamli["icerik"]["satirlar"]) == 1


def test_kt907_bilinmeyen_sutun_ve_kalem_saklanir_hesaba_katilmaz():
    o = onizle(csv_(["D-01;2026-11;GRUP_EDT;borc;100,00;not A", "D-01;2026-11;XK-77;alacak;12,34;not B"], "grup;donem;kalem;yon;tutar_tl;Serbest Not"))
    ic = o["icerik"]
    assert o["durum"] == "gecerli" and o["onay_gerekli"] == ["bilinmeyen_kalem", "bilinmeyen_sutun"] and ic["bilinmeyen_sutunlar"] == ["Serbest Not"]
    assert ic["satirlar"][1]["diger"] == {"Serbest Not": "not B"} and ic["satirlar"][1]["bilinen"] is False and ic["satirlar"][1]["kalem"] is None
    assert ic["toplamlar"]["bilinen_net_tl"] == "-100.00" and ic["toplamlar"]["bilinmeyen_tl"] == "12.34" and ic["toplamlar"]["tum_kalemler_net_tl"] == "-87.66"
    eslenmis = onizle(csv_(["D-01;2026-11;XK-77;borc;12,34"], "grup;donem;kalem;yon;tutar_tl"), kalem_esleme={"XK-77": "KUPST"})
    assert eslenmis["onay_gerekli"] == [] and eslenmis["icerik"]["satirlar"][0]["kalem"] == "KUPST" and eslenmis["icerik"]["satirlar"][0]["kalem_ham"] == "XK-77"
    with pytest.raises(pb.BelgeHatasi):
        onizle(ORNEK, kalem_esleme={"EK_BILINMEYEN": "UYDURMA"})
    with pytest.raises(pb.BelgeHatasi):
        onizle(ORNEK, esleme={"tutar": "olmayan"})


def test_kt909_bildirim_takvimi():
    ekim = pb.bildirim_takvimi("2026-10"); ocak = pb.bildirim_takvimi("2027-01"); aralik = pb.bildirim_takvimi("2026-12")
    assert ekim["nihai"] == "2026-11-16" and ekim["nihai_kaydi"] is True and ekim["on_bildirim"] == "2026-11-11" and "tatil kayması yok" in ekim["on_bildirim_notu"]
    assert ocak["nihai"] == "2027-02-15" and ocak["nihai_kaydi"] is False and ocak["on_bildirim"] == "2027-02-11" and aralik["on_bildirim"] == "2027-01-11"
    assert date.fromisoformat(ekim["nihai"]).weekday() == 0


def test_kt910_cati_uevcb_satiri_toplama_eklenmez():
    o = onizle(csv_(["D-01;2026-11;KUPST;borc;9,00;cati", "D-01;2026-11;KUPST;borc;4,00;tesis", "D-01;2026-11;KUPST;borc;5,00;tesis"], "grup;donem;kalem;yon;tutar_tl;satir_turu"))
    ic = o["icerik"]
    assert ic["toplamlar"]["kalemler"] == {"KUPST": "-9.00"} and ic["toplamlar"]["tum_kalemler_net_tl"] == "-9.00" and ic["satirlar"][0]["cati"] is True
    assert ic["inceleme_listesi"][0]["neden"] == "çatı UEVÇB satırı" and any("çatı UEVÇB satırı toplama eklenmedi" in w for w in o["uyarilar"])


# ------------------------------------------------------------------------------------------------ gerçek ürün yolu (DB)
@pytest.fixture(scope="module")
def ortam():
    from pvquant.db import sistem_baglami
    from pvquant.services import portfoy_varlik_service as pv
    from tests import p6_ortak as o
    o.sema_kur()
    with sistem_baglami() as s:
        k = o.kurulus_kur(s, "Örnek DSG Yöneticisi 69", {"admin": "admin", "editor": "editor", "viewer": "viewer"})
        dis = o.kurulus_kur(s, "İlgisiz Kuruluş 69", {"admin": "admin"})
    a = {"sub": k["kullanici"]["admin"], "role": "admin"}
    k["dsg"] = pv.portfoy_ekle(k["tid"], "69 DSG", "dsg", "2026-01-01", dsg={"dsg_kodu": "D-01"}, aktor=a)
    k["ozel"] = pv.portfoy_ekle(k["tid"], "69 özel", "ozel", "2026-01-01", aktor=a)
    yield k, dis
    o.temizle([k["tid"], dis["tid"]])


def test_db_belge_onizleme_onay_surum_kiyas_ve_yetki(ortam):
    from sqlalchemy import text
    from sqlalchemy.exc import DBAPIError

    from pvquant.db import tenant_baglami
    from pvquant.ext.platform import p6_k1
    from pvquant.services import portfoy_varlik_service as pv
    from tests import p6_ortak as o
    k, dis = ortam
    app = o.uygulama()
    viewer = o.Istemci(app, k["tid"], "viewer", k["kullanici"]["viewer"]); editor = o.Istemci(app, k["tid"], "editor", k["kullanici"]["editor"])
    yabanci = o.Istemci(app, dis["tid"], "admin", dis["kullanici"]["admin"])
    kok = f"/v1/portfoyler/{k['dsg']}/uzlastirma-belgeleri"

    def dosya(b=ORNEK, ad="belge.csv"):
        return {"dosya": (ad, b, "text/csv")}
    g = viewer.get(kok, params={"donem": "2026-11"})
    assert g.status_code == 200 and g.json()["belgeler"] == [] and g.json()["takvim"]["nihai"] == "2026-12-15" and g.json()["portfoy"]["dsg_kodu"] == "D-01"
    assert yabanci.get(kok).status_code == 404 and viewer.get(f"/v1/portfoyler/{k['ozel']}/uzlastirma-belgeleri").status_code == 422 and viewer.get(kok, params={"donem": "2026-13"}).status_code == 422
    assert viewer.post(f"{kok}/onizle", files=dosya(), data={"fatura_donemi": "2026-11"}).status_code == 403
    on = editor.post(f"{kok}/onizle", files=dosya(), data={"fatura_donemi": "2026-11", "kaynak_turu": "kurum_bildirimi"})
    assert on.status_code == 200 and on.json()["durum"] == "gecerli" and on.json()["icerik"]["toplamlar"]["grup_edt_tl"] == "-1005.01" and viewer.get(kok).json()["belgeler"] == []
    prm = {"fatura_donemi": "2026-11", "kaynak_turu": "kurum_bildirimi", "kapsam_ozeti": on.json()["kapsam_ozeti"]}
    assert editor.post(f"{kok}/onayla", files=dosya(), data=prm).status_code == 422                                     # bilinmeyen kalem onaylanmadı
    assert editor.post(f"{kok}/onayla", files=dosya(), data={**prm, "bilinmeyen_onay": 1, "kapsam_ozeti": "eski"}).status_code == 409
    assert viewer.post(f"{kok}/onayla", files=dosya(), data={**prm, "bilinmeyen_onay": 1}).status_code == 403
    assert editor.post(f"/v1/portfoyler/{k['ozel']}/uzlastirma-belgeleri/onizle", files=dosya(), data={"fatura_donemi": "2026-11"}).status_code == 422
    b1 = editor.post(f"{kok}/onayla", files=dosya(), data={**prm, "bilinmeyen_onay": 1})
    b1t = editor.post(f"{kok}/onayla", files=dosya(), data={**prm, "bilinmeyen_onay": 1})
    assert b1.status_code == 200 and b1.json()["surum"] == 1 and b1.json()["tekrar"] is False and b1t.json() == {**b1t.json(), "belge_id": b1.json()["belge_id"], "surum": 1, "tekrar": True}
    v2 = ORNEK.replace(b"D-01;2026-11;1;", b"D-01;2026-11;2;").replace(b"1.005,01", b"1.010,01")
    on2 = editor.post(f"{kok}/onizle", files=dosya(v2, "v2.csv"), data={"fatura_donemi": "2026-11", "kaynak_turu": "kurum_bildirimi"}).json()
    b2 = editor.post(f"{kok}/onayla", files=dosya(v2, "v2.csv"), data={**prm, "kapsam_ozeti": on2["kapsam_ozeti"], "bilinmeyen_onay": 1})
    assert b2.status_code == 200 and b2.json()["surum"] == 2
    liste = viewer.get(kok, params={"donem": "2026-11"}).json()["belgeler"]
    assert [(x["surum"], x["revizyon"], x["toplamlar"]["grup_edt_tl"], x["yukleyen_rol"]) for x in liste] == [(2, "2", "-1010.01", "editor"), (1, "1", "-1005.01", "editor")]   # V1 ezilmedi
    assert liste[0]["kaynak_adi"] == "Kurum bildirimi (beyan)" and liste[0]["etiket"] == "Yüklenen belgedeki tutar" and "satirlar" not in liste[0]
    bid = b1.json()["belge_id"]
    gv = viewer.get(f"{kok}/{bid}").json(); ge = editor.get(f"{kok}/{bid}").json()
    assert gv["satirlar"] is None and gv["inceleme_listesi"] is None and "yalnız düzenleme yetkisi" in gv["satir_erisimi"] and gv["toplamlar"]["tum_kalemler_net_tl"] == "-997.51"
    assert len(ge["satirlar"]) == 2 and ge["inceleme_listesi"][0]["kalem_ham"] == "EK_BILINMEYEN" and "_icerik" not in ge
    assert yabanci.get(f"{kok}/{bid}").status_code == 404 and viewer.get(f"{kok}/yanlis").status_code == 422
    assert viewer.get(f"/v1/portfoyler/{k['ozel']}/uzlastirma-belgeleri/{bid}").status_code == 404                        # belge başka portföyden okunmaz
    # kıyas: hesap kaydı yokken kıyaslanamaz; kayıt gelince belge − hesap
    k0 = viewer.get(f"{kok}/{bid}/kiyas").json()
    assert k0["durum"] == "kiyaslanamaz" and "hesap kaydı yok" in k0["nedenler"][0] and k0["belgedeki"]["grup_edt_tl"] == "-1005.01"
    sicil = p6_k1.kural_kimligi(date(2026, 11, 1))["sicil_sha16"]
    pv.sonuc_kaydet(k["tid"], k["dsg"], "dsg", {"kod": "2026-11", "bas": date(2026, 11, 1), "bit": date(2026, 12, 1)},
                    {"dsg": {"edt_grup_tl": -1000.01}, "portfoy": {"dsg_kodu": "D-01"}}, {"kural_sicili_sha": sicil})
    k1 = viewer.get(f"{kok}/{bid}/kiyas").json()
    assert k1["durum"] == "ok" and k1["belge_eksi_hesap_tl"] == "-5.00" and k1["hesaplanan"]["grup_edt_tl"] == "-1000.01" and k1["k1"] is None and k1["uye_kiyasi"] is None
    assert viewer.get(f"{kok}/{b2.json()['belge_id']}/kiyas").json()["belge_eksi_hesap_tl"] == "-10.00"
    with tenant_baglami(k["tid"]) as s:                                                                                # belge hesabı değiştirmedi
        assert s.execute(text("SELECT sonuc_json->'dsg'->>'edt_grup_tl' FROM portfoy_sonuc WHERE portfoy_id = CAST(:p AS uuid) AND tur = 'dsg'"), {"p": k["dsg"]}).scalar() == "-1000.01"
        assert s.execute(text("SELECT count(*) FROM p6_belge")).scalar() == 2
    with tenant_baglami(dis["tid"]) as s:
        assert s.execute(text("SELECT count(*) FROM p6_belge")).scalar() == 0
    for sql in ("UPDATE p6_belge SET revizyon = '9'", "DELETE FROM p6_belge"):
        with pytest.raises(DBAPIError):
            with tenant_baglami(k["tid"]) as s:
                s.execute(text(sql))
    # 2027 dönemi: hesaplanan taraf ön hesaptır (K-1); yanlış ay ve ters dönem yazılmaz
    y27 = b"grup;donem;revizyon;kalem;yon;tutar_tl\nD-01;2027-02;1;GRUP_EDT;borc;200,00\n"
    o27 = editor.post(f"{kok}/onizle", files=dosya(y27), data={"fatura_donemi": "2027-02"}).json()
    id27 = editor.post(f"{kok}/onayla", files=dosya(y27), data={"fatura_donemi": "2027-02", "kapsam_ozeti": o27["kapsam_ozeti"]}).json()["belge_id"]
    pv.sonuc_kaydet(k["tid"], k["dsg"], "dsg", {"kod": "2027-02", "bas": date(2027, 2, 1), "bit": date(2027, 3, 1)},
                    {"dsg": {"edt_grup_tl": -190.0}, "portfoy": {"dsg_kodu": "D-01"}}, {"kural_sicili_sha": p6_k1.kural_kimligi(date(2027, 2, 1))["sicil_sha16"]})
    k27 = viewer.get(f"{kok}/{id27}/kiyas").json()
    assert k27["durum"] == "ok" and k27["k1"] == "Ön hesap — kurum teyidi bekliyor" and k27["hesaplanan"]["on_hesap"] == "Ön hesap — kurum teyidi bekliyor" and k27["belge_eksi_hesap_tl"] == "-10.00"
    yanlis_ay = editor.post(f"{kok}/onizle", files=dosya(), data={"fatura_donemi": "2026-10"}).json()
    assert yanlis_ay["durum"] == "hatali" and editor.post(f"{kok}/onayla", files=dosya(), data={"fatura_donemi": "2026-10", "kapsam_ozeti": yanlis_ay["kapsam_ozeti"], "bilinmeyen_onay": 1}).status_code == 422
    ters = editor.post(f"{kok}/onizle", files=dosya(), data={"fatura_donemi": "2026-11", "versiyon_donemi": "2026-10"}).json()
    assert ters["hatalar"][0]["kod"] == "ters_donem" and len(viewer.get(kok).json()["belgeler"]) == 3
