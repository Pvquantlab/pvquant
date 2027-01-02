"""P6 6.8 — toplayıcı ↔ santral sahibi erişim izni. KT-801…805 ve girdiler/05_erisim.csv karar tablosu.
Saf karar testleri DB'siz; `test_db_*` gerçek ürün yolunu (servis + API + RLS + tetikleyici) iki ayrı sahip kuruluş ve bir toplayıcıyla sınar.
Doğrudan iddia edilen role güvenilmez: farklı kullanıcılar ve düşük yetkili uygulama rolü (pvq_app, RLS açık) kullanılır."""
from __future__ import annotations

from datetime import date, timedelta

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from pvquant.ext.platform import p6_erisim as pe

BUGUN = date(2026, 12, 14)
IZIN = {"id": "i1", "tenant_id": "T", "kaynak_tenant_id": "S", "hedef_portfoy_id": "P", "hedef_plant_id": "Y", "kaynak_plant_id": "K", "durum": "onaylandi",
        "alanlar": ["olcum"], "gecerli_bas": date(2026, 12, 1), "gecerli_bit": date(2027, 2, 1), "veri_bas": date(2026, 10, 1), "amac": "Portföy programı",
        "santral_tanimi": "GES A", "surum": 2, "kurum_kaydi": "gorulmedi"}
ORTAK = dict(alan="olcum", gun=BUGUN, kiraci="T", rol="viewer", kuruluslar_arasi=True, uyelik_gecerli=True)


def _k(izin=IZIN, **kw):
    return pe.karar(izin, **{**ORTAK, **kw})


# ------------------------------------------------------------------------------------------------ saf karar
def test_izin_ancak_butun_kosullar_birlikteyse():
    assert _k()["izin"] is True and _k()["veri_bas"] == date(2026, 10, 1) and _k()["veri_bit"] == date(2027, 2, 1)


@pytest.mark.parametrize("degisiklik, neden", [
    (dict(kuruluslar_arasi=False), "kuruluslar_arasi_kapali"),          # varsayılan kapalı
    (dict(uyelik_gecerli=False), "uyelik_yok"),                         # onay var, üyelik yok
    (dict(alan="tahmin"), "kapsam_disi"),                               # yalnız ölçüm izni
    (dict(alan="sozlesme"), "alan_tanimsiz"),                           # 05_erisim: toplayici, yalniz_olcum, sozlesme_indir → ret
    (dict(alan="fatura"), "alan_tanimsiz"),
    (dict(kiraci="X"), "taraf_degil"),
    (dict(kiraci="S"), "taraf_degil"),                                  # sahip, kendi verisini bu yoldan okumaz
    (dict(rol="misafir"), "rol_yetersiz"),
    (dict(gun=date(2026, 11, 30)), "henuz_baslamadi"),
    (dict(gun=date(2027, 2, 1)), "suresi_doldu"),                       # bitiş günü hariç
    (dict(dis_anahtar=True), "dis_anahtar"),
    (dict(veri_bas=date(2027, 3, 1), veri_bit=date(2027, 3, 2)), "veri_araligi_disi"),
])
def test_tek_kosul_eksikse_ret(degisiklik, neden):
    k = _k(**degisiklik)
    assert k["izin"] is False and k["neden"] == neden and k["metin"] and k["veri_bas"] is None


@pytest.mark.parametrize("durum, neden", [("bekliyor", "talep_bekliyor"), ("reddedildi", "reddedildi"), ("geri_cekildi", "geri_cekildi"), ("iptal", "iptal")])
def test_onaysiz_ya_da_kapanmis_izin_okutmaz(durum, neden):
    """KT-801 ve 05_erisim satır 1: aktif üyelik olsa da sahip onayı yoksa santral verisi okunamaz."""
    k = _k({**IZIN, "durum": durum})
    assert k["izin"] is False and k["neden"] == neden


def test_izin_yok_ve_kaynak_baglanmamis():
    assert _k(None)["neden"] == "izin_yok"
    assert _k({**IZIN, "kaynak_plant_id": None})["neden"] == "kaynak_santral_yok"
    assert _k({**IZIN, "kaynak_tenant_id": None})["neden"] == "kaynak_santral_yok"


def test_son_gun_dahil_bitis_gunu_haric():
    assert _k(gun=date(2027, 1, 31))["izin"] is True and _k(gun=date(2027, 2, 1))["izin"] is False and _k(gun=date(2026, 12, 1))["izin"] is True


def test_veri_araligi_sahibin_sectigi_gunden_oncesini_vermez():
    k = _k(veri_bas=date(2026, 8, 1), veri_bit=date(2026, 12, 10))
    assert k["izin"] and k["veri_bas"] == date(2026, 10, 1) and k["veri_bit"] == date(2026, 12, 10)
    k2 = _k({**IZIN, "veri_bas": None})
    assert k2["veri_bas"] == date(2026, 12, 1)          # seçilmediyse iznin başlangıcı


def test_talep_dogrulama_ve_maske():
    v = pe.talep_dogrula(amac="  Portföy programı için  ", alanlar=["tahmin", "olcum", "olcum"], gecerli_bas="2026-12-01", gecerli_bit="2027-02-01", santral_tanimi="GES A", bugun=BUGUN)
    assert v["amac"] == "Portföy programı için" and v["alanlar"] == ["olcum", "tahmin"] and v["gecerli_bit"] == date(2027, 2, 1)
    for kw in (dict(amac="kısa"), dict(alanlar=[]), dict(alanlar=["sozlesme"]), dict(alanlar=["olcum", "diger_uyeler"]), dict(gecerli_bit=""), dict(gecerli_bit=None),
               dict(gecerli_bit="2026-12-01"), dict(gecerli_bit="2026-12-10"), dict(gecerli_bit="2028-01-01"), dict(santral_tanimi=" ")):
        with pytest.raises(pe.TalepHatasi):
            pe.talep_dogrula(**{**dict(amac="Portföy programı", alanlar=["olcum"], gecerli_bas="2026-12-01", gecerli_bit="2027-02-01", santral_tanimi="GES A", bugun=BUGUN), **kw})
    assert pe.eposta_maske("Yonetici@Ornek.invalid") == "y***@ornek.invalid"
    for kotu in ("", "yok", "a@b", "a b@c.de"):
        with pytest.raises(pe.TalepHatasi):
            pe.eposta_maske(kotu)


def test_kt804_yetki_formunda_kurum_sifresi_alani_yok():
    from apps.api.p6 import erisim as uc
    alanlar = set(pe.TALEP_ALANLARI) | set(uc.ErisimTalebi.model_fields) | set(uc.ErisimKarari.model_fields) | set(uc.KurumKaydi.model_fields) | set(uc.ErisimDaraltma.model_fields)
    for a in alanlar:
        for yasak in ("sifre", "şifre", "parola", "password", "epys_kullanici", "tpys_kullanici", "token", "anahtar"):
            assert yasak not in a.lower(), a
    assert set(uc.ErisimTalebi.model_fields) == set(pe.TALEP_ALANLARI)


def test_islem_karari_taraf_ve_rol():
    bek = {**IZIN, "durum": "bekliyor"}
    assert pe.islem_karari(bek, islem="onay", kiraci="S", rol="admin")["izin"]                          # 05_erisim: sahip_yonetici → izin
    assert pe.islem_karari(bek, islem="onay", kiraci="S", rol="editor")["neden"] == "rol_yetersiz"
    assert pe.islem_karari(bek, islem="onay", kiraci="T", rol="admin")["neden"] == "taraf_degil"        # talep eden kendi talebini onaylayamaz
    assert pe.islem_karari(bek, islem="onay", kiraci="X", rol="admin")["neden"] == "taraf_degil"
    assert pe.islem_karari(IZIN, islem="onay", kiraci="S", rol="admin")["neden"] == "durum"
    assert pe.islem_karari(bek, islem="geri_cek", kiraci="T", rol="editor")["izin"] and pe.islem_karari(bek, islem="geri_cek", kiraci="S", rol="admin")["neden"] == "taraf_degil"
    assert pe.islem_karari(IZIN, islem="iptal", kiraci="S", rol="admin")["izin"] and pe.islem_karari(IZIN, islem="iptal", kiraci="T", rol="admin")["izin"]
    assert pe.islem_karari(IZIN, islem="iptal", kiraci="T", rol="editor")["neden"] == "rol_yetersiz"
    assert pe.islem_karari(IZIN, islem="daralt", kiraci="T", rol="admin")["neden"] == "taraf_degil"
    assert pe.islem_karari({**IZIN, "durum": "iptal"}, islem="daralt", kiraci="S", rol="admin")["neden"] == "durum"


def test_kt802_gorunum_iki_durumu_ayri_tasir_ve_karsi_tarafin_kimligini_gizler():
    h = pe.gorunum({**IZIN, "talep_zamani": None}, "T", BUGUN); s = pe.gorunum({**IZIN, "talep_zamani": None}, "S", BUGUN)
    assert h["durum"] == "onaylandi" and h["kurum_kaydi"] == "gorulmedi" and h["kurum_kaydi_ad"] == "Kurum kaydı görülmedi"
    assert "EPYS'te yetkili" not in str(h) and "yerini tutmaz" in h["not"]
    assert "kaynak_plant_id" not in h and "kaynak_tenant_id" not in h and h["taraf"] == "hedef"
    assert "hedef_plant_id" not in s and s["kaynak_plant_id"] == "K" and s["taraf"] == "kaynak"
    assert pe.gorunum({**IZIN, "talep_zamani": None}, "S", date(2027, 3, 1))["etkin_durum"] == "suresi_doldu"


# ------------------------------------------------------------------------------------------------ DB: gerçek ürün yolu
@pytest.fixture(scope="module")
def dunya():
    """Bir toplayıcı (TOP) + AYNI ADLI iki sahip kuruluş (SAH1, SAH2), her sahipte AYNI ADLI birer santral («GES A»). Sentetik."""
    from tests import p6_ortak as o
    from pvquant.db import sistem_baglami
    from pvquant.services import portfoy_varlik_service as pv
    o.sema_kur()
    with sistem_baglami() as s:
        top = o.kurulus_kur(s, "Örnek Toplayıcı", {"admin1": "admin", "admin2": "admin", "editor": "editor", "viewer": "viewer"})
        sah1 = o.kurulus_kur(s, "Güneş Tarım", {"admin": "admin", "editor": "editor"})
        sah2 = o.kurulus_kur(s, "Güneş Tarım", {"admin": "admin"})
        dis = o.kurulus_kur(s, "İlgisiz Kuruluş", {"admin": "admin"})
        sah1["plant"] = o.santral_kur(s, sah1["tid"], "GES A", 1000.0); sah2["plant"] = o.santral_kur(s, sah2["tid"], "GES A", 800.0)
        o.veri_yaz(s, sah1["tid"], sah1["plant"], 1000.0, date(2026, 12, 8), date(2026, 12, 16), olcum_son_haric=BUGUN, tohum=1)
        o.veri_yaz(s, sah2["tid"], sah2["plant"], 800.0, date(2026, 12, 8), date(2026, 12, 16), olcum_son_haric=BUGUN, tohum=2)
        top["yerel"] = [o.santral_kur(s, top["tid"], f"Üye kaydı {i}", 900.0) for i in range(1, 41)]
    a1 = {"sub": top["kullanici"]["admin1"], "role": "admin"}
    top["portfoy"] = pv.portfoy_ekle(top["tid"], "P-AGG", "toplayici", "2026-01-01", aktor=a1)
    top["analitik"] = pv.portfoy_ekle(top["tid"], "İzleme", "ozel", "2026-01-01", aktor=a1)
    top["sira"] = iter(top["yerel"])
    yield {"top": top, "sah1": sah1, "sah2": sah2, "dis": dis}
    o.temizle([top["tid"], sah1["tid"], sah2["tid"], dis["tid"]])


@pytest.fixture()
def acik(monkeypatch):
    monkeypatch.setenv("PVQ_P6_KURULUSLAR_ARASI", "1")


def _akt(k, etiket):
    rol = {"admin1": "admin", "admin2": "admin", "admin": "admin", "editor": "editor", "viewer": "viewer"}[etiket]
    return {"sub": k["kullanici"][etiket], "role": rol, "tenant_id": k["tid"]}


def _uyelik(d, yerel, onayla=True):
    """Üyeliği admin1 açar; onay ikinci yöneticiden (tek yönetici kendi kaydını doğrulayamaz)."""
    from pvquant.services import portfoy_varlik_service as pv
    t = d["top"]
    uid = pv.uyelik_ekle(t["tid"], t["portfoy"], yerel, "2026-12-01", aktor=_akt(t, "admin1"), bugun=BUGUN)
    if onayla:
        pv.uyelik_karar(t["tid"], uid, "onaylandi", _akt(t, "admin2"), bugun=BUGUN)
    return uid


def _talep(d, sahip="sah1", yerel=None, alanlar=("olcum", "tahmin"), **kw):
    from pvquant.services import p6_erisim_service as es
    t = d["top"]; yerel = yerel or next(t["sira"])
    prm = dict(kaynak_eposta=d[sahip]["eposta"]["admin"], santral_tanimi="GES A", amac="Portföy programı ve aylık inceleme", alanlar=list(alanlar),
               gecerli_bas="2026-12-01", gecerli_bit="2027-02-01", hedef_plant_id=yerel, gun=BUGUN)
    prm.update(kw)
    return es.talep_ac(t["tid"], _akt(t, "editor"), t["portfoy"], **prm), yerel


def _onayli(d, sahip="sah1", alanlar=("olcum", "tahmin"), uyelik=True, veri_bas="2026-12-08"):
    from pvquant.services import p6_erisim_service as es
    izin, yerel = _talep(d, sahip, alanlar=alanlar)
    if uyelik:
        _uyelik(d, yerel)
    es.karar_ver(d[sahip]["tid"], _akt(d[sahip], "admin"), izin["id"], "onaylandi", kaynak_plant_id=d[sahip]["plant"], veri_bas=veri_bas)
    return izin["id"], yerel


def test_db_varsayilan_kapali_talep_acilamaz_ve_onayli_izin_okutmaz(dunya, monkeypatch):
    from pvquant.services import p6_erisim_service as es
    monkeypatch.delenv("PVQ_P6_KURULUSLAR_ARASI", raising=False)
    with pytest.raises(es.ErisimReddi) as e:
        _talep(dunya)
    assert e.value.neden == "kuruluslar_arasi_kapali"
    monkeypatch.setenv("PVQ_P6_KURULUSLAR_ARASI", "1")
    iid, _ = _onayli(dunya)
    assert es.oku(dunya["top"]["tid"], _akt(dunya["top"], "viewer"), iid, "olcum", gun=BUGUN)["satir"] > 0
    monkeypatch.delenv("PVQ_P6_KURULUSLAR_ARASI")
    with pytest.raises(es.ErisimReddi) as e2:
        es.oku(dunya["top"]["tid"], _akt(dunya["top"], "viewer"), iid, "olcum", gun=BUGUN)
    assert e2.value.neden == "kuruluslar_arasi_kapali"


def test_db_kt801_uyelik_hak_yaratmaz_onay_olmadan_okunamaz(dunya, acik):
    """05_erisim: toplayici, talep_bekliyor, sahip_verisi → ret. Üyelik onaylı, sahip onayı yok."""
    from pvquant.services import p6_erisim_service as es
    t = dunya["top"]
    izin, yerel = _talep(dunya)
    _uyelik(dunya, yerel)
    for alan in pe.ALANLAR:
        with pytest.raises(es.ErisimReddi) as e:
            es.oku(t["tid"], _akt(t, "admin1"), izin["id"], alan, gun=BUGUN)
        assert e.value.neden == "talep_bekliyor"
    # salt üyelik: hiç talep yokken de sahip verisine giden yol yok (uydurma kimlik → izin_yok)
    with pytest.raises(es.ErisimReddi) as e:
        es.oku(t["tid"], _akt(t, "admin1"), "00000000-0000-4000-8000-000000000001", "olcum", gun=BUGUN)
    assert e.value.neden == "izin_yok"


def test_db_onay_yalniz_sahibin_yoneticisinden(dunya, acik):
    """05_erisim: sahip_yonetici, kendi_santrali, erisim_onayi → izin. Editör, talep eden taraf ve ilgisiz kuruluş onaylayamaz."""
    from pvquant.services import p6_erisim_service as es
    t, s1, s2, dis = dunya["top"], dunya["sah1"], dunya["sah2"], dunya["dis"]
    izin, yerel = _talep(dunya)
    with pytest.raises(es.ErisimReddi) as e:
        es.karar_ver(s1["tid"], _akt(s1, "editor"), izin["id"], "onaylandi", kaynak_plant_id=s1["plant"])
    assert e.value.neden == "rol_yetersiz"
    with pytest.raises(es.ErisimReddi) as e:
        es.karar_ver(t["tid"], _akt(t, "admin1"), izin["id"], "onaylandi", kaynak_plant_id=yerel)
    assert e.value.neden == "taraf_degil"
    for baska in (s2, dis):                                  # aynı adlı diğer sahip ve ilgisiz kuruluş satırı görmez
        with pytest.raises(es.ErisimYok):
            es.karar_ver(baska["tid"], _akt(baska, "admin"), izin["id"], "onaylandi", kaynak_plant_id=s2["plant"])
    with pytest.raises(es.ErisimHatasi):                     # santral seçmeden onay yok
        es.karar_ver(s1["tid"], _akt(s1, "admin"), izin["id"], "onaylandi")
    with pytest.raises(es.ErisimHatasi):                     # başka kuruluşun santrali bağlanamaz (tetikleyici)
        es.karar_ver(s1["tid"], _akt(s1, "admin"), izin["id"], "onaylandi", kaynak_plant_id=s2["plant"])
    o = es.karar_ver(s1["tid"], _akt(s1, "admin"), izin["id"], "onaylandi", kaynak_plant_id=s1["plant"], veri_bas="2026-12-08")
    assert o["durum"] == "onaylandi" and o["taraf"] == "kaynak" and o["veri_bas"] == "2026-12-08" and o["surum"] == 2
    with pytest.raises(es.ErisimDurumHatasi):                # karar bir kez verilir
        es.karar_ver(s1["tid"], _akt(s1, "admin"), izin["id"], "reddedildi")


def test_db_onay_ve_uyelik_birlikte_okutur_kapsam_ve_alan_sinirli(dunya, acik):
    """05_erisim: toplayici, yalniz_olcum, sozlesme_indir → ret. Aynı adlı iki santral karışmaz."""
    from pvquant.services import p6_erisim_service as es
    t, s1, s2 = dunya["top"], dunya["sah1"], dunya["sah2"]
    i1, _ = _onayli(dunya, "sah1", alanlar=("olcum",))
    i2, _ = _onayli(dunya, "sah2", alanlar=("olcum", "tahmin", "kunye"))
    v1 = es.oku(t["tid"], _akt(t, "viewer"), i1, "olcum", gun=BUGUN); v2 = es.oku(t["tid"], _akt(t, "viewer"), i2, "olcum", gun=BUGUN)
    assert v1["satir"] == 6 * 24 and v2["satir"] == 6 * 24 and v1["birim"] == "kWh"          # 8–13 Aralık ölçümü; 14'ü yok (0 yazılmaz)
    assert max(r["enerji_kwh"] for r in v1["satirlar"]) > max(r["enerji_kwh"] for r in v2["satirlar"])   # 1000 kWp ≠ 800 kWp: doğru santral
    assert s1["tid"] not in str(v1) and s1["plant"] not in str(v1) and "kaynak_tenant" not in str(v1)
    for alan, neden in (("tahmin", "kapsam_disi"), ("kunye", "kapsam_disi"), ("sozlesme", "alan_tanimsiz"), ("fatura", "alan_tanimsiz")):
        with pytest.raises(es.ErisimReddi) as e:
            es.oku(t["tid"], _akt(t, "admin1"), i1, alan, gun=BUGUN)
        assert e.value.neden == neden
    th = es.oku(t["tid"], _akt(t, "viewer"), i2, "tahmin", bas="2026-12-14", bit="2026-12-16", gun=BUGUN)
    assert th["satir"] == 48 and th["birim"] == "kW" and th["yayin_zamani"]
    ku = es.oku(t["tid"], _akt(t, "viewer"), i2, "kunye", gun=BUGUN)
    assert ku["kunye"]["kurulu_guc_kwp"] == 800.0 and "ad" not in ku["kunye"]
    # veri başlangıcından öncesi istenirse aralık sahibin seçtiği güne kırpılır
    assert es.oku(t["tid"], _akt(t, "viewer"), i1, "olcum", bas="2026-11-01", gun=BUGUN)["veri_bas"] == "2026-12-08"


def test_db_onay_var_uyelik_onaysiz_ya_da_yoksa_okunamaz(dunya, acik):
    """Bekleyen üyelik doğrulanmış sayılmaz; izin üyelikle kesişir."""
    from pvquant.services import p6_erisim_service as es
    from pvquant.services import portfoy_varlik_service as pv
    t, s1 = dunya["top"], dunya["sah1"]
    izin, yerel = _talep(dunya)
    es.karar_ver(s1["tid"], _akt(s1, "admin"), izin["id"], "onaylandi", kaynak_plant_id=s1["plant"])
    with pytest.raises(es.ErisimReddi) as e:
        es.oku(t["tid"], _akt(t, "admin1"), izin["id"], "olcum", gun=BUGUN)
    assert e.value.neden == "uyelik_yok"
    uid = _uyelik(dunya, yerel, onayla=False)                 # üyelik açıldı ama ikinci yönetici onaylamadı
    with pytest.raises(es.ErisimReddi) as e:
        es.oku(t["tid"], _akt(t, "admin1"), izin["id"], "olcum", gun=BUGUN)
    assert e.value.neden == "uyelik_yok"
    pv.uyelik_karar(t["tid"], uid, "onaylandi", _akt(t, "admin2"), bugun=BUGUN)
    assert es.oku(t["tid"], _akt(t, "admin1"), izin["id"], "olcum", gun=BUGUN)["satir"] > 0
    with pytest.raises(es.ErisimReddi) as e:                  # üyelik başlamadan önceki gün
        es.oku(t["tid"], _akt(t, "admin1"), izin["id"], "olcum", gun=date(2026, 11, 30))
    assert e.value.neden == "henuz_baslamadi"


def test_db_iptal_sure_ve_daraltma_sonrasi_dosya_onbellek_ve_ayni_adres_kapanir(dunya, acik):
    """05_erisim: toplayici, iptal, onceki_dosya_indir → ret; toplayici, suresi_dolmus, onbellekten_olcum → ret."""
    from tests import p6_ortak as o
    from pvquant.services import p6_erisim_service as es
    from pvquant.services import p6_onbellek
    t, s1 = dunya["top"], dunya["sah1"]
    iid, _ = _onayli(dunya)
    app = o.uygulama(); c = o.Istemci(app, t["tid"], "viewer", t["kullanici"]["viewer"])
    adres = f"/v1/erisim/{iid}/veri?alan=olcum&fmt=csv"
    r = c.get(adres)
    assert r.status_code == 200 and r.headers["cache-control"] == "no-store" and r.text.count("\n") > 100 and "enerji_kwh" in r.text
    # önbellek: kapıdan geçtikten sonra, yetki özetiyle anahtarlanır
    p6_onbellek.temizle(); sayac = {"n": 0}

    def onbellekli(gun=BUGUN):
        es.kapi(t["tid"], _akt(t, "viewer"), iid, "olcum", "onbellek", gun=gun)                # HER isabetten önce
        parca = {"kurulus": t["tid"], "yetki": es.yetki_ozeti(t["tid"], t["portfoy"], "viewer", gun), "uyelik": "u", "zaman": "2026-12", "surum_tam": "s", "sicil_sha16": "h",
                 "k1": "kesin", "veri_surumu": "v"}

        def uret():
            sayac["n"] += 1
            return es.oku(t["tid"], _akt(t, "viewer"), iid, "olcum", gun=gun)["satir"]
        return p6_onbellek.getir("erisim-olcum", parca, uret)
    assert onbellekli()[1] == "iska" and onbellekli()[1] == "isabet" and sayac["n"] == 1
    # süre: bitişten sonraki gün önbellek sıcak olsa da ret
    with pytest.raises(es.ErisimReddi) as e:
        onbellekli(gun=date(2027, 2, 1))
    assert e.value.neden == "suresi_doldu" and sayac["n"] == 1
    # daraltma: sahip tahmini çıkarır → tahmin okunamaz, ölçüm sürer; genişletme reddedilir
    es.daralt(s1["tid"], _akt(s1, "admin"), iid, alanlar=["olcum"])
    with pytest.raises(es.ErisimReddi) as e:
        es.oku(t["tid"], _akt(t, "viewer"), iid, "tahmin", gun=BUGUN)
    assert e.value.neden == "kapsam_disi"
    with pytest.raises((es.ErisimHatasi, es.ErisimReddi)):
        es.daralt(s1["tid"], _akt(s1, "admin"), iid, alanlar=["olcum", "tahmin", "kunye"])
    with pytest.raises((es.ErisimHatasi, es.ErisimReddi)):
        es.daralt(s1["tid"], _akt(s1, "admin"), iid, gecerli_bit="2027-06-01")
    assert onbellekli()[1] == "iska"                           # izin sürümü değişti → eski kayıt eşleşmedi
    # iptal: aynı indirme adresi, önbellek ve doğrudan okuma kapanır
    es.iptal_et(s1["tid"], _akt(s1, "admin"), iid)
    r2 = c.get(adres)
    assert r2.status_code == 403 and r2.json()["detail"]["kod"] == "iptal" and "enerji_kwh" not in r2.text
    n_once = sayac["n"]
    with pytest.raises(es.ErisimReddi) as e:
        onbellekli()
    assert e.value.neden == "iptal" and sayac["n"] == n_once
    with pytest.raises(es.ErisimDurumHatasi):                  # iptal edilmiş izin yeniden açılamaz
        es.iptal_et(s1["tid"], _akt(s1, "admin"), iid)
    g = es.gecmis(s1["tid"], iid)
    eylemler = [x["eylem"] for x in g]
    assert {"talep", "onay", "daraltma", "iptal", "okuma", "indirme", "onbellek"} <= set(eylemler)
    assert any(x["sonuc"] == "ret" and x["neden"] == "iptal" for x in g) and all(x["aktor_id"] is None for x in g if x["taraf"] == "karsi_taraf")
    assert "enerji" not in str(g) and "@" not in str(g)        # denetim izinde içerik ve adres yok


def test_db_rls_dusuk_yetkili_baglantiyla_dogrudan_okuma_ve_yazma_kapali(dunya, acik):
    """Kuruluşlar arası genel tablo okuma yok: uygulama rolü (pvq_app) + hedef kuruluş bağlamı sahibin satırlarını GÖRMEZ; izin satırını yalnız taraflar görür;
    taraf dışı geçiş, silme ve denetim izini değiştirme DB'de reddedilir."""
    from pvquant.db import tenant_baglami
    t, s1, s2, dis = dunya["top"], dunya["sah1"], dunya["sah2"], dunya["dis"]
    iid, _ = _onayli(dunya)
    with tenant_baglami(t["tid"]) as s:
        assert s.execute(text("SELECT current_user")).scalar() == "pvq_app"
        for tablo in ("scada_hourly", "forecast_values", "forecast_runs"):
            assert s.execute(text(f"SELECT count(*) FROM {tablo} WHERE plant_id = CAST(:p AS uuid)"), {"p": s1["plant"]}).scalar() == 0, tablo
        assert s.execute(text("SELECT count(*) FROM plants WHERE id = CAST(:p AS uuid)"), {"p": s1["plant"]}).scalar() == 0
        assert s.execute(text("SELECT count(*) FROM users WHERE tenant_id = CAST(:t AS uuid)"), {"t": s1["tid"]}).scalar() == 0
        assert s.execute(text("SELECT count(*) FROM p6_erisim_izni WHERE id = CAST(:i AS uuid)"), {"i": iid}).scalar() == 1
    for baska in (s2, dis):
        with tenant_baglami(baska["tid"]) as s:
            assert s.execute(text("SELECT count(*) FROM p6_erisim_izni WHERE id = CAST(:i AS uuid)"), {"i": iid}).scalar() == 0          # taraf olmayan görmez
            assert s.execute(text("SELECT count(*) FROM p6_erisim_denetim WHERE izin_id = CAST(:i AS uuid)"), {"i": iid}).scalar() == 0
    with tenant_baglami(dis["tid"]) as s:                                                                                                # ilgisiz kuruluş: hiçbir satır
        assert s.execute(text("SELECT count(*) FROM p6_erisim_izni")).scalar() == 0 and s.execute(text("SELECT count(*) FROM p6_erisim_denetim")).scalar() == 0
    with tenant_baglami(s1["tid"]) as s:
        assert s.execute(text("SELECT count(*) FROM p6_erisim_izni WHERE id = CAST(:i AS uuid)"), {"i": iid}).scalar() == 1
        assert s.execute(text("SELECT count(*) FROM portfoy")).scalar() == 0 and s.execute(text("SELECT count(*) FROM portfoy_uyelik")).scalar() == 0   # sahip, diğer üyeleri göremez
    # talep eden taraf, bekleyen talebi DB'den doğrudan onaylayamaz
    bek, _ = _talep(dunya)
    with pytest.raises(DBAPIError):
        with tenant_baglami(t["tid"], t["kullanici"]["admin1"]) as s:
            s.execute(text("UPDATE p6_erisim_izni SET durum = 'onaylandi', kaynak_plant_id = CAST(:p AS uuid) WHERE id = CAST(:i AS uuid)"), {"p": s1["plant"], "i": bek["id"]})
    # başka kuruluş adına talep eklenemez (RESTRICTIVE ekleme politikası)
    with pytest.raises(DBAPIError):
        with tenant_baglami(s1["tid"], s1["kullanici"]["admin"]) as s:
            s.execute(text("INSERT INTO p6_erisim_izni(tenant_id, kaynak_tenant_id, hedef_portfoy_id, kaynak_iletisim_maske, hedef_kurulus_adi, hedef_portfoy_adi, santral_tanimi, amac, "
                           "alanlar, gecerli_bas, gecerli_bit, talep_eden_id) VALUES(CAST(:t AS uuid), CAST(:k AS uuid), CAST(:p AS uuid), 'x', 'x', 'x', 'GES', 'sahte talep', "
                           "ARRAY['olcum'], '2026-12-01', '2027-01-01', CAST(:u AS uuid))"), {"t": t["tid"], "k": s1["tid"], "p": t["portfoy"], "u": s1["kullanici"]["admin"]})
    for sql in ("DELETE FROM p6_erisim_izni WHERE id = CAST(:i AS uuid)", "DELETE FROM p6_erisim_denetim WHERE izin_id = CAST(:i AS uuid)",
                "UPDATE p6_erisim_denetim SET sonuc = 'izin' WHERE izin_id = CAST(:i AS uuid)", "UPDATE p6_erisim_izni SET amac = 'başka amaç' WHERE id = CAST(:i AS uuid)",
                "UPDATE p6_erisim_izni SET gecerli_bit = DATE '2029-01-01' WHERE id = CAST(:i AS uuid)", "UPDATE p6_erisim_izni SET alanlar = ARRAY['olcum','tahmin','kunye'] WHERE id = CAST(:i AS uuid)",
                "UPDATE p6_erisim_izni SET durum = 'bekliyor' WHERE id = CAST(:i AS uuid)"):
        with pytest.raises(DBAPIError):
            with tenant_baglami(s1["tid"], s1["kullanici"]["admin"]) as s:
                s.execute(text(sql), {"i": iid})


def test_db_talep_cogalmaz_bilinmeyen_adres_ayni_yaniti_verir_ve_geri_cekme(dunya, acik):
    from pvquant.db import tenant_baglami
    from pvquant.services import p6_erisim_service as es
    t, s1 = dunya["top"], dunya["sah1"]
    a, yerel = _talep(dunya)
    b, _ = _talep(dunya, yerel=yerel)
    assert a["mevcut"] is False and b["mevcut"] is True and a["id"] == b["id"]
    with tenant_baglami(t["tid"]) as s:
        assert s.execute(text("SELECT count(*) FROM p6_erisim_izni WHERE hedef_plant_id = CAST(:p AS uuid)"), {"p": yerel}).scalar() == 1
    # bilinmeyen adres: yanıt biçimi aynı; kuruluş adı ya da «bulunamadı» sızmaz; kimse onaylayamaz
    c, _ = _talep(dunya, kaynak_eposta="kimse@yok-boyle-bir-alan.invalid")
    assert set(c) == set(a) and c["durum"] == "bekliyor" and "Güneş" not in str(c) and c["kaynak_iletisim_maske"] == "k***@yok-boyle-bir-alan.invalid"
    with pytest.raises(es.ErisimYok):
        es.karar_ver(s1["tid"], _akt(s1, "admin"), c["id"], "onaylandi", kaynak_plant_id=s1["plant"])
    assert a["id"] in {x["id"] for x in es.gelen(s1["tid"], BUGUN)} and c["id"] not in {x["id"] for x in es.gelen(s1["tid"], BUGUN)}
    assert all(x["taraf"] == "kaynak" and x["hedef_kurulus_adi"] == "Örnek Toplayıcı" and x["hedef_kurulus_kisa_kimlik"] == t["tid"][:8] for x in es.gelen(s1["tid"], BUGUN))
    assert es.gelen(dunya["sah2"]["tid"], BUGUN) == [] or all(x["id"] != a["id"] for x in es.gelen(dunya["sah2"]["tid"], BUGUN))   # aynı adlı diğer kuruluşa düşmez
    # geri çekme: yalnız talep eden; viewer çekemez; sahip çekemez
    with pytest.raises(es.ErisimReddi):
        es.geri_cek(t["tid"], _akt(t, "viewer"), a["id"])
    with pytest.raises(es.ErisimReddi):
        es.geri_cek(s1["tid"], _akt(s1, "admin"), a["id"])
    assert es.geri_cek(t["tid"], _akt(t, "editor"), a["id"])["durum"] == "geri_cekildi"
    with pytest.raises(es.ErisimDurumHatasi):
        es.karar_ver(s1["tid"], _akt(s1, "admin"), a["id"], "onaylandi", kaynak_plant_id=s1["plant"])
    # analitik portföyde, yabancı santral kaydıyla, kendi adresine ve viewer rolüyle talep açılamaz
    with pytest.raises(es.ErisimHatasi):
        es.talep_ac(t["tid"], _akt(t, "editor"), t["analitik"], kaynak_eposta=s1["eposta"]["admin"], santral_tanimi="GES A", amac="Portföy programı", alanlar=["olcum"],
                    gecerli_bas="2026-12-01", gecerli_bit="2027-02-01", hedef_plant_id=next(t["sira"]), gun=BUGUN)
    with pytest.raises(es.ErisimHatasi):
        _talep(dunya, yerel=s1["plant"])
    with pytest.raises(es.ErisimHatasi):
        _talep(dunya, kaynak_eposta=t["eposta"]["admin1"])
    with pytest.raises(es.ErisimReddi):
        es.talep_ac(t["tid"], _akt(t, "viewer"), t["portfoy"], kaynak_eposta=s1["eposta"]["admin"], santral_tanimi="GES A", amac="Portföy programı", alanlar=["olcum"],
                    gecerli_bas="2026-12-01", gecerli_bit="2027-02-01", hedef_plant_id=next(t["sira"]), gun=BUGUN)


def test_db_kt802_kurum_kaydi_pvquant_izninden_ayri(dunya, acik):
    from pvquant.services import p6_erisim_service as es
    t, s1 = dunya["top"], dunya["sah1"]
    iid, _ = _onayli(dunya)
    g = [x for x in es.giden(t["tid"], t["portfoy"], BUGUN) if x["id"] == iid][0]
    assert g["durum"] == "onaylandi" and g["kurum_kaydi"] == "gorulmedi" and "EPYS'te yetkili" not in str(g)
    y = es.kurum_kaydi_yaz(t["tid"], _akt(t, "editor"), iid, "beyan_edildi", "Sahip, EPYS kaydını yaptığını bildirdi")
    assert y["durum"] == "onaylandi" and y["kurum_kaydi"] == "beyan_edildi" and y["kurum_kaydi_ad"] == "Kurum kaydı beyan edildi"
    with pytest.raises(es.ErisimHatasi):
        es.kurum_kaydi_yaz(t["tid"], _akt(t, "editor"), iid, "epys_yetkili")
    with pytest.raises(es.ErisimReddi):
        es.kurum_kaydi_yaz(t["tid"], _akt(t, "viewer"), iid, "belge_goruldu")
    # kurum kaydı beyanı okuma hakkını değiştirmez: iptalden sonra beyan dursa da okunamaz
    es.iptal_et(t["tid"], _akt(t, "admin1"), iid)
    with pytest.raises(es.ErisimReddi):
        es.oku(t["tid"], _akt(t, "admin1"), iid, "olcum", gun=BUGUN)


def test_db_api_uclari_rol_ve_durum_kodlari(dunya, acik):
    from tests import p6_ortak as o
    t, s1, dis = dunya["top"], dunya["sah1"], dunya["dis"]
    app = o.uygulama()
    ed = o.Istemci(app, t["tid"], "editor", t["kullanici"]["editor"]); vi = o.Istemci(app, t["tid"], "viewer", t["kullanici"]["viewer"])
    sa = o.Istemci(app, s1["tid"], "admin", s1["kullanici"]["admin"]); se = o.Istemci(app, s1["tid"], "editor", s1["kullanici"]["editor"])
    yb = o.Istemci(app, dis["tid"], "admin", dis["kullanici"]["admin"])
    d = vi.get("/v1/p6/durum").json()
    assert d["kuruluslar_arasi"] is True and "erisim" in [m["kod"] for m in d["moduller"]] and d["p6"] is False     # PVQ_P6 bu süreçte kapalı; küçük test uygulaması
    yerel = next(t["sira"]); _uyelik(dunya, yerel)
    govde = {"kaynak_eposta": s1["eposta"]["admin"], "santral_tanimi": "GES A", "amac": "Portföy programı ve aylık inceleme", "alanlar": ["olcum"],
             "gecerli_bas": "2026-12-01", "gecerli_bit": "2027-02-01", "hedef_plant_id": yerel}
    pid = t["portfoy"]
    assert vi.post(f"/v1/portfoyler/{pid}/erisim/talepler", json=govde).status_code == 403
    assert ed.post(f"/v1/portfoyler/{pid}/erisim/talepler", json={**govde, "alanlar": ["sozlesme"]}).status_code == 422
    assert ed.post(f"/v1/portfoyler/{pid}/erisim/talepler", json={**govde, "hedef_plant_id": "x"}).status_code == 422
    assert ed.post("/v1/portfoyler/abc/erisim/talepler", json=govde).status_code == 422
    assert yb.post(f"/v1/portfoyler/{pid}/erisim/talepler", json=govde).status_code == 404          # başka kuruluşun portföyü «yok»
    r = ed.post(f"/v1/portfoyler/{pid}/erisim/talepler", json=govde); assert r.status_code == 200, r.text
    iid = r.json()["id"]
    liste = vi.get(f"/v1/portfoyler/{pid}/erisim").json()
    assert iid in [x["id"] for x in liste["izinler"]] and liste["azami_gun"] == 366 and "Üyelik tek başına" in liste["not"]
    assert vi.get(f"/v1/erisim/{iid}/veri?alan=olcum").status_code == 403 and vi.get(f"/v1/erisim/{iid}/veri?alan=olcum").json()["detail"]["kod"] == "talep_bekliyor"
    assert se.post(f"/v1/erisim/{iid}/karar", json={"karar": "onaylandi", "kaynak_plant_id": s1["plant"]}).status_code == 403    # sahibin editörü
    assert ed.post(f"/v1/erisim/{iid}/karar", json={"karar": "onaylandi", "kaynak_plant_id": yerel}).status_code == 403          # talep eden taraf
    assert yb.post(f"/v1/erisim/{iid}/karar", json={"karar": "onaylandi", "kaynak_plant_id": s1["plant"]}).status_code == 404     # ilgisiz kuruluş
    assert sa.post(f"/v1/erisim/{iid}/karar", json={"karar": "belki"}).status_code == 422
    gelen = sa.get("/v1/erisim/gelen").json()
    assert iid in [x["id"] for x in gelen["izinler"]] and gelen["yonetici"] is True and yb.get("/v1/erisim/gelen").json()["izinler"] == []
    ok = sa.post(f"/v1/erisim/{iid}/karar", json={"karar": "onaylandi", "kaynak_plant_id": s1["plant"], "veri_bas": "2026-12-08", "karar_notu": "Aralık–Ocak için"})
    assert ok.status_code == 200 and ok.json()["durum"] == "onaylandi"
    assert sa.post(f"/v1/erisim/{iid}/karar", json={"karar": "reddedildi"}).status_code == 409
    v = vi.get(f"/v1/erisim/{iid}/veri?alan=olcum&bas=2026-12-10&bit=2026-12-12")
    assert v.status_code == 200 and v.json()["satir"] == 48
    assert vi.get(f"/v1/erisim/{iid}/veri?alan=tahmin").status_code == 403 and vi.get(f"/v1/erisim/{iid}/veri?alan=olcum&fmt=pdf").status_code == 422
    assert vi.get(f"/v1/erisim/{iid}/veri?alan=olcum&bas=dun").status_code == 422
    assert yb.get(f"/v1/erisim/{iid}/veri?alan=olcum").status_code == 403 and yb.get(f"/v1/erisim/{iid}/gecmis").status_code == 404
    assert sa.get(f"/v1/erisim/{iid}/veri?alan=olcum").status_code == 403                       # sahip bu yoldan okumaz (taraf_degil)
    assert ed.post(f"/v1/erisim/{iid}/iptal").status_code == 403                               # iptal yönetici ister
    assert ed.post(f"/v1/erisim/{iid}/geri-cek").status_code == 409                            # onaylı talep geri çekilmez
    assert sa.post(f"/v1/erisim/{iid}/daralt", json={"gecerli_bit": "2027-01-01"}).json()["gecerli_bit"] == "2027-01-01"
    assert sa.post(f"/v1/erisim/{iid}/daralt", json={}).status_code == 422
    assert ed.post(f"/v1/erisim/{iid}/kurum-kaydi", json={"kurum_kaydi": "belge_goruldu"}).json()["kurum_kaydi"] == "belge_goruldu"
    gec = sa.get(f"/v1/erisim/{iid}/gecmis").json()["kayitlar"]
    assert len(gec) >= 6 and gec[0]["zaman"] >= gec[-1]["zaman"]
    assert sa.post(f"/v1/erisim/{iid}/iptal").json()["durum"] == "iptal" and vi.get(f"/v1/erisim/{iid}/veri?alan=olcum").status_code == 403


def test_db_kurulus_ici_rol_satirlari_mevcut_urun_yolunda(dunya):
    """05_erisim: viewer sözleşme detayı ret; editor üyelik doğrula ret; admin_1 kendi açtığı ret; admin_2 izin; dış API kısmi → 403. Mevcut ürün yolları (taban)."""
    import apps.api.main as api_main
    from fastapi import HTTPException
    from pvquant.services import portfoy_alan_service as pa
    from pvquant.services import portfoy_varlik_service as pv
    t = dunya["top"]
    assert pa.sozlesme_gorur({"role": "viewer"}) is False and pa.sozlesme_gorur({"role": "admin"}) is True
    yerel = next(t["sira"])
    uid = pv.uyelik_ekle(t["tid"], t["portfoy"], yerel, "2026-12-01", aktor=_akt(t, "admin1"), bugun=BUGUN)
    with pytest.raises(pv.YetkiHatasi):
        pv.uyelik_karar(t["tid"], uid, "onaylandi", _akt(t, "editor"), bugun=BUGUN)
    with pytest.raises(pv.YetkiHatasi):
        pv.uyelik_karar(t["tid"], uid, "onaylandi", _akt(t, "admin1"), bugun=BUGUN)          # tek yönetici kendi kaydını doğrulayamaz
    assert [u for u in pv.uyeler(t["tid"], t["portfoy"], BUGUN) if u["id"] == uid][0]["onay_durumu"] == "bekliyor"      # bekleyen kayıt doğrulanmış olmaz
    pv.uyelik_karar(t["tid"], uid, "onaylandi", _akt(t, "admin2"), bugun=BUGUN)
    assert [u for u in pv.uyeler(t["tid"], t["portfoy"], BUGUN) if str(u["id"]) == str(uid)][0]["onay_durumu"] == "onaylandi"
    tam = {"tenant_id": t["tid"], "plant_ids": None}; kismi = {"tenant_id": t["tid"], "plant_ids": [yerel]}
    api_main._dis_portfoy_kapsam_kapisi(tam, t["portfoy"], BUGUN)
    with pytest.raises(HTTPException) as e:
        api_main._dis_portfoy_kapsam_kapisi(kismi, t["portfoy"], BUGUN)
    assert e.value.status_code == 403
