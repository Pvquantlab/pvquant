"""P6 6.6 — portföy bildirimleri. KT-601…604 (kabul testleri) ve 01_KABUL 6.6: payda 0/eksik, tam %5, eşik aşımı, tarihli son saat, eksik sınav ayrımı,
tekilleme, ilk/son görülme, kanıtlı düzelme, iki kuruluş, panel ve SAHTE e-posta alıcısı. Veriler SENTETİKTİR; gerçek e-posta gönderilmez."""
from __future__ import annotations

import json
import uuid
from datetime import date, datetime, timedelta

import pytest
from sqlalchemy import text

from pvquant.ext.platform import p6_bildirim as pb
from pvquant.ext.platform import p6_saatler as ps

TESLIM = date(2027, 1, 11)
SIMDI = datetime(2027, 1, 10, 14, 0, tzinfo=ps.IST)


def _an(s: str) -> datetime:
    return datetime.fromisoformat(s).replace(tzinfo=ps.IST)


def _kiyas(mutlak, payda, durum="ok"):
    return {"durum": durum, "birimler": [{"uevcb": "001", "durum": "ok", "mutlak_fark_mwh": mutlak, "hesaplanan_mwh": payda}],
            "calisma": {"kayit_id": str(uuid.uuid4()), "surum": 1, "durum": "taslak"}, "bildirilen": {"kayit_id": str(uuid.uuid4()), "surum": 1}}


# ------------------------------------------------------------------------------------------------ saf kurallar
def test_kt601_iki_saat_kala_tarihli_ayardan_okunur():
    p = pb.pencere(TESLIM, _an("2027-01-10T13:29"))
    assert p["son_saat"] == "15:30" and p["bas_tsi"].startswith("2027-01-10T13:30") and p["icinde"] is False and p["kaynak"] == "kural sicili"
    assert pb.pencere(TESLIM, _an("2027-01-10T13:30"))["icinde"] is True and pb.pencere(TESLIM, _an("2027-01-10T15:30"))["icinde"] is False
    assert pb.pencere(TESLIM, _an("2027-01-10T15:30"))["gecti"] is True
    ks = [{"ad": "kgup_son_saat", "deger": "15:00", "gecerli_bas": "2027-01-05", "kaynak": "sentetik test duyurusu", "portfoy_id": None, "olusturma_zamani": "2027-01-01T00:00:00"}]
    q = pb.pencere(TESLIM, _an("2027-01-10T13:00"), ks)
    assert q["son_saat"] == "15:00" and q["bas_tsi"].startswith("2027-01-10T13:00") and q["icinde"] is True and q["kaynak"] == "sentetik test duyurusu"
    assert pb.pencere(date(2027, 1, 4), _an("2027-01-03T13:00"), ks)["son_saat"] == "15:30"      # ayarın geçerlilik başından ÖNCEKİ gün değişmedi
    import inspect
    assert "15:30" not in inspect.getsource(pb) and "15, 30" not in inspect.getsource(pb)          # sabit saat koda gömülü değil


def test_kt602_gop_otelemesi_yalniz_gop_hatirlatmasini_kaydirir_106_reddedilir():
    ks = [{"ad": "gop_oteleme_dk", "deger": "60", "gecerli_bas": "2027-01-10", "kaynak": "sentetik öteleme duyurusu", "portfoy_id": None, "olusturma_zamani": "2027-01-10T09:00:00"}]
    h = pb.hatirlaticilar(TESLIM, ks)
    assert h["gop"]["oteleme_dk"] == 60 and "60 dakika ileri" in h["gop"]["not"] and h["kgup_eak"]["son_saat"] == "15:30" and h["kgup_eak"]["iki_saat_kala_tsi"].startswith("2027-01-10T13:30")
    assert pb.hatirlaticilar(TESLIM, [])["gop"]["oteleme_dk"] == 0
    assert ps.ayar_dogrula("gop_oteleme_dk", 105, date(2027, 1, 10)) == "105"
    with pytest.raises(ps.AyarHatasi):
        ps.ayar_dogrula("gop_oteleme_dk", 106, date(2027, 1, 10))


def test_fark_payda_sifir_eksik_tam_esik_ve_asim_ayri():
    assert pb.fark_degerlendir(_kiyas(5.0, 100.0), "5")["durum"] == "esik_ici"                     # TAM %5 aşım değildir
    a = pb.fark_degerlendir(_kiyas(5.01, 100.0), "5")
    assert a["durum"] == "asim" and a["oran_pct"] == 5.01 and a["payda_adi"] == "hesaplanan günlük toplam (MWh)" and a["payda_mwh"] == 100.0
    assert pb.fark_degerlendir(_kiyas(4.99, 100.0), "5")["durum"] == "esik_ici"
    s = pb.fark_degerlendir(_kiyas(3.0, 0.0), "5")
    assert s["durum"] == "degerlendirilemedi" and s["oran_pct"] is None and "Payda" in s["neden"] and s["mutlak_fark_mwh"] == 3.0   # payda 0: oran yok, fark 0 sayılmadı
    for eksik in (None, {"durum": "eksik", "neden": "bildirilen program yok", "birimler": []}, {**_kiyas(9.0, 100.0), "durum": "kismi"}):
        e = pb.fark_degerlendir(eksik, "5")
        assert e["durum"] == "degerlendirilemedi" and e["oran_pct"] is None
    assert pb.fark_degerlendir(_kiyas(7.0, 100.0), "7.5")["durum"] == "esik_ici"                   # eşik tarihli ayardan gelir


def test_bant_eksik_sinav_performans_dususu_gibi_sunulmaz():
    tam = {"acik": True, "kosul": {"kural_ufuk": True}}
    az = {"acik": False, "kosul": {"kural_ufuk": True}, "sinav_saatlik": {"pct": 80.0, "gun": 29}, "sinav_gunluk": {"pct": 80.0, "gun": 40}}
    dis = {"acik": False, "kosul": {"kural_ufuk": True}, "sinav_saatlik": {"pct": 69.9, "gun": 40}, "sinav_gunluk": {"pct": 80.0, "gun": 40}}
    yok = {"acik": False, "kosul": {"kural_ufuk": False}, "sinav_saatlik": None, "sinav_gunluk": None}
    assert pb.bant_degerlendir(True, tam)["durum"] == "dogrulanmis"
    e = pb.bant_degerlendir(True, az)
    assert e == {"durum": "kayip", "sinif": "eksik", "metin": e["metin"]} and "göstermez" in e["metin"] and "düştü" not in e["metin"].replace("düştüğünü göstermez", "")
    assert pb.bant_degerlendir(True, yok)["sinif"] == "eksik"
    k = pb.bant_degerlendir(True, dis)
    assert k["sinif"] == "kapsama_disi" and "kabul bandının dışına" in k["metin"]
    assert pb.bant_degerlendir(False, az)["durum"] == "dogrulanmamis"                              # hiç doğrulanmamış bant statü kaybetmez


def test_kt603_kt604_dahili_bilgi_esigi_ve_geri_sayim():
    olay = {"tur": "ariza", "baslangic": _an("2027-01-10T13:30"), "etkilenen_kw": 30000.0, "durum": "acik"}
    u = pb.dahili_degerlendir(olay, 40000.0, SIMDI)
    assert u["sinif"] == "esik_ustu" and u["sure_dk"] == 60 and u["kalan_dk"] == 30 and u["son_an_tsi"].startswith("2027-01-10T14:30") and "kullanıcıdadır" in u["metin"]
    a = pb.dahili_degerlendir({**olay, "etkilenen_kw": 29000.0}, 40000.0, SIMDI)
    assert a["sinif"] == "degerlendirme_gerekli" and a["son_an_tsi"] is None and "kendiliğinden kapatılmaz" in a["metin"]
    assert pb.dahili_degerlendir({**olay, "etkilenen_kw": None}, 30000.0, SIMDI)["sinif"] == "esik_ustu"        # etkilenen güç boşsa kurulu güç
    assert pb.dahili_degerlendir({**olay, "baslangic": _an("2026-12-31T23:00")}, 40000.0, SIMDI) is None          # yürürlük 1.1.2027
    assert pb.dahili_degerlendir({**olay, "tur": "talimat_yat"}, 40000.0, SIMDI) is None
    assert pb.dahili_degerlendir({**olay, "durum": "iptal"}, 40000.0, SIMDI) is None


def test_eposta_metni_dahili_bilgide_ayrinti_tasimaz_ve_rol_gorunurlugu():
    konu, govde = pb.eposta_metni("dahili_bilgi", "P-AGG", "Eşik üstü olay: 30 MW «GES 30»")
    assert "MW" not in konu + govde and "GES 30" not in konu + govde and "oturum açın" in govde and "PVQuant açıklama yapmaz" in govde
    assert "fark %6" in pb.eposta_metni("program_farki", "P-AGG", "fark %6")[1]
    assert pb.gorur("admin", "admin") and not pb.gorur("editor", "admin") and pb.gorur("editor", "editor") and not pb.gorur("viewer", "editor") and not pb.gorur(None, "viewer")
    assert pb.HEDEF_ROL["dahili_bilgi"] == "admin"


def test_bitis_adaylari_30_gun_siniri():
    b = date(2027, 1, 10)
    uy = [{"id": "u30", "plant_id": "p", "gecerli_bit": date(2027, 2, 9)}, {"id": "u31", "plant_id": "p", "gecerli_bit": date(2027, 2, 10)},
          {"id": "u0", "plant_id": "p", "gecerli_bit": None}, {"id": "ugecmis", "plant_id": "p", "gecerli_bit": date(2027, 1, 9)}]
    a = pb.bitis_adaylari(uy, [{"id": "i1", "hedef_plant_id": "p", "gecerli_bit": "2027-02-01"}], b, 30)
    assert [(x["tur"], x["kimlik"], x["kalan_gun"]) for x in a] == [("izin", "i1", 22), ("uyelik", "u30", 30)]


def test_d13_yoluna_dokunulmaz_ve_zamanlanmis_is_yok():
    import inspect

    from pvquant.services import p6_bildirim_service as bs
    kaynak = inspect.getsource(bs) + inspect.getsource(pb)
    for yasak in ("alarm_service", "izleme", "uyari_service", "posta_service", "zamanlayici", "import smtplib"):
        assert yasak not in kaynak.replace("D13 izleme/uyarı yolu", "").replace("D13 izleme/uyarı yoluna", ""), yasak
    assert bs.TASIYICI is None                                                                      # gerçek e-posta taşıyıcısı ürün tarafında bağlı değil


# ------------------------------------------------------------------------------------------------ DB: gerçek ürün yolu
def _kur_kurulus(o, pv, s_ac, ad):
    from pvquant.services import portfoy_tahmin_service as pt
    with s_ac() as s:
        k = o.kurulus_kur(s, ad, {"admin1": "admin", "admin2": "admin", "editor": "editor", "viewer": "viewer"})
        k["plant"] = {n: o.santral_kur(s, k["tid"], n, kap) for n, kap in (("GES 30", 40000.0), ("GES 29", 40000.0), ("GES Onaysız", 40000.0))}
    a1 = {"sub": k["kullanici"]["admin1"], "role": "admin"}; a2 = {"sub": k["kullanici"]["admin2"], "role": "admin"}
    k["pf"] = pv.portfoy_ekle(k["tid"], "Ortak Portföy", "toplayici", "2026-01-01", aktor=a1)
    k["pf_onaysiz"] = pv.portfoy_ekle(k["tid"], "Onaysız Portföy", "toplayici", "2026-01-01", aktor=a1)
    k["uyelik"] = {}
    for n, bit in (("GES 30", "2027-02-01"), ("GES 29", None)):
        uid = pv.uyelik_ekle(k["tid"], k["pf"], k["plant"][n], "2026-08-01", gecerli_bit=bit, aktor=a1, bugun=date(2026, 12, 14))
        pv.uyelik_karar(k["tid"], uid, "onaylandi", a2, bugun=date(2026, 12, 14)); k["uyelik"][n] = uid
    pv.uyelik_ekle(k["tid"], k["pf_onaysiz"], k["plant"]["GES Onaysız"], "2026-08-01", aktor=a1, bugun=date(2026, 12, 14))           # onay bekliyor
    with s_ac() as s:
        for n, kw, bas in (("GES 30", 30000.0, "2027-01-10T13:30:00+03:00"), ("GES 29", 29000.0, "2027-01-10T13:40:00+03:00"), ("GES Onaysız", 35000.0, "2027-01-10T13:30:00+03:00")):
            s.execute(text("INSERT INTO olay(tenant_id, plant_id, tur, baslangic, etkilenen_kw, neden, durum) VALUES(CAST(:t AS uuid), CAST(:p AS uuid), 'ariza', :b, :kw, 'sentetik arıza', 'acik')"),
                      {"t": k["tid"], "p": k["plant"][n], "b": datetime.fromisoformat(bas), "kw": kw})
        k["sinav"] = [_sinav_yaz(s, pt, k["tid"], k["pf"], SIMDI - timedelta(hours=30), 40), _sinav_yaz(s, pt, k["tid"], k["pf"], SIMDI - timedelta(hours=1), 20)]
    return k


def _sinav_yaz(s, pt, tid, pid, zaman, gun, pct=80.0):
    return str(s.execute(text("INSERT INTO dogrulama_sonuc(tenant_id, plant_id, hesap_zamani, donem_bas, donem_bit, kural, sozluk_surumu, metrik_json, meta_json) "
                              "VALUES(CAST(:t AS uuid), NULL, :z, :b, :e, :k, 'sentetik', CAST(:m AS jsonb), CAST(:j AS jsonb)) RETURNING id"),
                         {"t": tid, "z": zaman, "b": date(2026, 11, 1), "e": date(2026, 12, 31), "k": pt.kapsama_kurali("gun_oncesi"),
                          "m": json.dumps({"picp80": pct, "n_gun": gun}),
                          "j": json.dumps({"portfoy_id": str(pid), "secim_kurali": "gun_oncesi", "ufuk_gun": 1, "gunluk_sinav": {"picp80": 80.0, "n_gun": 40}})}).scalar())


@pytest.fixture(scope="module")
def dunya():
    from pvquant.db import sistem_baglami
    from pvquant.services import portfoy_varlik_service as pv
    from tests import p6_ortak as o
    o.sema_kur()
    a = _kur_kurulus(o, pv, sistem_baglami, "Örnek Toplayıcı 66")
    b = _kur_kurulus(o, pv, sistem_baglami, "Örnek Toplayıcı 66")                                  # AYNI ADLI ikinci kuruluş, aynı adlı portföy ve santraller
    yield a, b
    o.temizle([a["tid"], b["tid"]])


@pytest.fixture()
def profil(monkeypatch):
    monkeypatch.setenv("PVQ_P6_SENTETIK_PROFIL", "1")


class Alici:
    """Sahte e-posta alıcısı: hiçbir ağ işlemi yok; yalnız listeye yazar."""
    def __init__(self):
        self.kutu = []

    def __call__(self, kime, konu, govde):
        self.kutu.append((kime, konu, govde)); return True


def _akt(k, kim):
    return {"sub": k["kullanici"][kim], "role": {"admin1": "admin", "admin2": "admin", "editor": "editor", "viewer": "viewer"}[kim], "tenant_id": k["tid"]}


def _satirlar(tid, pid=None):
    from pvquant.db import bakim_baglami
    with bakim_baglami() as s:
        return [dict(r._mapping) for r in s.execute(text("SELECT * FROM p6_bildirim WHERE tenant_id = CAST(:t AS uuid) AND (CAST(:p AS uuid) IS NULL OR portfoy_id = CAST(:p AS uuid)) "
                                                         "ORDER BY kural, anahtar"), {"t": tid, "p": pid}).fetchall()]


def test_db_profil_kapaliyken_tarama_yazmaz_liste_bos(dunya, monkeypatch):
    from pvquant.services import p6_bildirim_service as bs
    from pvquant.services import p6_program_service as prs
    from tests import p6_ortak as o
    a, _ = dunya
    monkeypatch.delenv("PVQ_P6_SENTETIK_PROFIL", raising=False)
    monkeypatch.setattr(prs, "karsilastirma", lambda *x, **k: _kiyas(6.0, 100.0))
    al = Alici()
    r = bs.tara(a["tid"], a["pf"], SIMDI, al)
    assert r["etkin"] is False and r["yeni"] == 0 and "sentetik test profilinde" in r["neden"] and al.kutu == [] and _satirlar(a["tid"]) == []
    app = o.uygulama()
    y = o.Istemci(app, a["tid"], "admin", a["kullanici"]["admin1"]).get(f"/v1/portfoyler/{a['pf']}/bildirimler")
    assert y.status_code == 200 and y.json()["etkin"] is False and y.json()["bildirimler"] == []
    assert o.Istemci(app, a["tid"], "editor", a["kullanici"]["editor"]).post(f"/v1/portfoyler/{a['pf']}/bildirimler/tara").json()["etkin"] is False


def test_db_tarama_tekilleme_iki_kurulus_panel_ve_sahte_alici(dunya, profil, monkeypatch):
    from pvquant.services import p6_bildirim_service as bs
    from pvquant.services import p6_program_service as prs
    from tests import p6_ortak as o
    a, b = dunya
    monkeypatch.setattr(prs, "karsilastirma", lambda *x, **k: _kiyas(6.0, 100.0))
    al = Alici()
    r = bs.tara(a["tid"], a["pf"], SIMDI, al)
    assert (r["yeni"], r["suren"], r["yeniden"], r["duzelen"]) == (5, 0, 0, 0) and r["degerlendirilemeyen"] == []
    st = _satirlar(a["tid"], a["pf"])
    assert [x["kural"] for x in st] == ["bant_statusu", "dahili_bilgi", "dahili_bilgi", "program_farki", "uyelik_bitisi"]
    assert all(x["durum"] == "acik" and x["gorulme_sayisi"] == 1 and x["ileti_sayisi"] == 1 and x["ilk_gorulme"] == x["son_gorulme"] for x in st)
    # alıcılar: program farkı ve bant → editör + iki yönetici; bitiş ve dâhilî bilgi → yalnız iki yönetici. İzleyiciye ileti yok. Başka kuruluşa ileti yok.
    assert r["ileti"] == len(al.kutu) == 3 + 3 + 2 + 2 + 2
    assert {k for k, _, _ in al.kutu} == {a["eposta"]["admin1"], a["eposta"]["admin2"], a["eposta"]["editor"]}
    dahili = [g for _, konu, g in al.kutu if "Dâhilî bilgi" in konu]
    assert len(dahili) == 4 and all("MW" not in g and "GES" not in g for g in dahili)
    assert sorted({k for k, konu, _ in al.kutu if "Dâhilî bilgi" in konu}) == sorted([a["eposta"]["admin1"], a["eposta"]["admin2"]])
    fark = next(x for x in st if x["kural"] == "program_farki")
    assert "%6" in fark["baslik"] and "15:30" in fark["baslik"] and fark["kanit_json"]["payda_adi"] == "hesaplanan günlük toplam (MWh)" and fark["kanit_json"]["oran_pct"] == 6.0
    bant = next(x for x in st if x["kural"] == "bant_statusu")
    assert bant["onem"] == "bilgi" and bant["kanit_json"]["sinif"] == "eksik" and "göstermez" in bant["baslik"]                 # eksik sınav düşüş gibi sunulmadı
    bitis = next(x for x in st if x["kural"] == "uyelik_bitisi")
    assert "GES 30" in bitis["baslik"] and "01.02.2027" in bitis["baslik"] and bitis["kanit_json"]["kalan_gun"] == 22
    # aynı olayın yeniden taranması: yeni satır ve yeni ileti YOK; son görülme ve sayaç ilerler
    r2 = bs.tara(a["tid"], a["pf"], SIMDI + timedelta(minutes=10), al)
    assert (r2["yeni"], r2["suren"], r2["yeniden"], r2["ileti"]) == (0, 5, 0, 0) and len(al.kutu) == 12
    st2 = _satirlar(a["tid"], a["pf"])
    assert len(st2) == 5 and all(x["gorulme_sayisi"] == 2 and x["ileti_sayisi"] == 1 and x["son_gorulme"] > x["ilk_gorulme"] for x in st2)
    # onaysız üyelikli portföy: 35 MW olay olsa da dâhilî bilgi bildirimi yok (geçerli toplayıcı değil)
    r3 = bs.tara(a["tid"], a["pf_onaysiz"], SIMDI, al)
    assert [x["kural"] for x in _satirlar(a["tid"], a["pf_onaysiz"])] == ["program_farki"] and r3["yeni"] == 1
    # ikinci kuruluş: aynı adlar, ayrı kayıt; A'nın taraması B'ye satır ve ileti üretmedi
    assert _satirlar(b["tid"]) == []
    al_b = Alici()
    assert bs.tara(b["tid"], b["pf"], SIMDI, al_b)["yeni"] == 5
    assert {k for k, _, _ in al_b.kutu} == {b["eposta"]["admin1"], b["eposta"]["admin2"], b["eposta"]["editor"]} and len(al.kutu) == 12 + 3
    # panel: rol görünürlüğü ve kuruluş ayrımı (API)
    app = o.uygulama()
    yol = f"/v1/portfoyler/{a['pf']}/bildirimler"
    adm = o.Istemci(app, a["tid"], "admin", a["kullanici"]["admin1"]).get(yol).json()
    assert adm["etkin"] is True and len(adm["bildirimler"]) == 5 and adm["hatirlaticilar"]["kgup_eak"]["son_saat"] == "15:30" and adm["payda_adi"]
    assert sorted(x["kural"] for x in o.Istemci(app, a["tid"], "editor", a["kullanici"]["editor"]).get(yol).json()["bildirimler"]) == ["bant_statusu", "program_farki"]
    assert o.Istemci(app, a["tid"], "viewer", a["kullanici"]["viewer"]).get(yol).json()["bildirimler"] == []
    assert o.Istemci(app, b["tid"], "admin", b["kullanici"]["admin1"]).get(yol).status_code == 404                              # başka kuruluşun portföyü «yok»
    assert o.Istemci(app, a["tid"], "viewer", a["kullanici"]["viewer"]).post(yol + "/tara").status_code == 403
    assert o.Istemci(app, a["tid"], "admin", a["kullanici"]["admin1"]).get(yol + "?durum=baska").status_code == 422
    # KT-603: geri sayım 60 dakika; karar kullanıcıda
    ustu = next(x for x in bs.liste(a["tid"], _akt(a, "admin1"), a["pf"], None, SIMDI)["bildirimler"] if x["kanit"].get("sinif") == "esik_ustu")
    assert ustu["geri_sayim"] == {"son_an_tsi": ustu["kanit"]["son_an_tsi"], "kalan_dk": 30, "gecti": False, "sure_dk": 60} and ustu["kamuya_aciklandi_adi"] == "değerlendirilmedi"
    assert ustu["hedef_rol"] == "admin" and "kullanıcıdadır" in ustu["eylem"]


def test_db_kanitli_duzelme_yeniden_acilma_ve_degerlendirilemeyen(dunya, profil, monkeypatch):
    from pvquant.db import sistem_baglami
    from pvquant.services import p6_bildirim_service as bs
    from pvquant.services import p6_program_service as prs
    from pvquant.services import portfoy_tahmin_service as pt
    from pvquant.services import portfoy_varlik_service as pv
    a, _ = dunya
    al = Alici(); t1 = SIMDI + timedelta(minutes=20)
    # 1) taraflardan biri eksik: fark 0 sayılmaz, düzelme de yazılmaz; açık satır açık kalır
    monkeypatch.setattr(prs, "karsilastirma", lambda *x, **k: {"durum": "eksik", "neden": "bildirilen program yok", "birimler": []})
    r = bs.tara(a["tid"], a["pf"], t1, al)
    assert r["duzelen"] == 0 and r["degerlendirilemeyen"] == [{"kural": "program_farki", "neden": "bildirilen program yok", "teslim_gunu": "2027-01-11"}]
    assert next(x for x in _satirlar(a["tid"], a["pf"]) if x["kural"] == "program_farki")["durum"] == "acik"
    # 2) kanıt: yeni karşılaştırma eşik içinde + yeni doğrulanmış sınav + uzatılmış üyelik → üçü düzelir; dâhilî bilgi kararsız kapanmaz
    monkeypatch.setattr(prs, "karsilastirma", lambda *x, **k: _kiyas(5.0, 100.0))
    with sistem_baglami() as s:
        yeni_sinav = _sinav_yaz(s, pt, a["tid"], a["pf"], t1, 40)
    pv.uyelik_guncelle(a["tid"], a["uyelik"]["GES 30"], _akt(a, "admin1"), bugun=date(2027, 1, 10), gecerli_bit="2027-06-01")
    r2 = bs.tara(a["tid"], a["pf"], t1 + timedelta(minutes=5), al)
    st = {x["kural"] + ":" + str(x["kanit_json"].get("sinif")): x for x in _satirlar(a["tid"], a["pf"])}
    assert r2["duzelen"] == 3 and r2["yeni"] == 0
    f = st["program_farki:None"]
    assert f["durum"] == "duzeldi" and f["duzelme_kaniti_json"]["oran_pct"] == 5.0 and f["duzelme_kaniti_json"]["durum"] == "esik_ici" and f["duzelme_zamani"] is not None
    assert st["bant_statusu:eksik"]["durum"] == "duzeldi" and st["bant_statusu:eksik"]["duzelme_kaniti_json"]["sinav_id"] == yeni_sinav
    u = next(x for x in _satirlar(a["tid"], a["pf"]) if x["kural"] == "uyelik_bitisi")
    assert u["durum"] == "duzeldi" and u["duzelme_kaniti_json"] == {"yeni_bitis": "2027-06-01", "onceki_bitis": "2027-02-01"}
    assert st["dahili_bilgi:esik_ustu"]["durum"] == "acik" and st["dahili_bilgi:degerlendirme_gerekli"]["durum"] == "acik"        # KT-604: olay kapatılmadı
    n = len(al.kutu)
    # 3) aynı gün yeniden aşım: aynı satır yeniden açılır, yeni bir ileti gider (yeni olay)
    monkeypatch.setattr(prs, "karsilastirma", lambda *x, **k: _kiyas(8.0, 100.0))
    r3 = bs.tara(a["tid"], a["pf"], t1 + timedelta(minutes=30), al)
    f3 = next(x for x in _satirlar(a["tid"], a["pf"]) if x["kural"] == "program_farki")
    assert r3["yeniden"] == 1 and f3["durum"] == "acik" and f3["duzelme_zamani"] is None and f3["ileti_sayisi"] == 2 and len(al.kutu) == n + 3
    # 4) pencere dışında (son andan sonra) aşım yeni uyarı üretmez
    assert bs.tara(a["tid"], a["pf_onaysiz"], SIMDI + timedelta(hours=2), al)["yeni"] == 0


def test_db_kt603_kt604_dahili_bilgi_karari_yalniz_yonetici_ve_kanitla(dunya, profil, monkeypatch):
    from pvquant.services import p6_bildirim_service as bs
    from pvquant.services import p6_program_service as prs
    from tests import p6_ortak as o
    a, b = dunya
    monkeypatch.setattr(prs, "karsilastirma", lambda *x, **k: _kiyas(1.0, 100.0))
    lst = bs.liste(a["tid"], _akt(a, "admin1"), a["pf"], "acik", SIMDI)["bildirimler"]
    ustu = next(x for x in lst if x["kanit"].get("sinif") == "esik_ustu"); alti = next(x for x in lst if x["kanit"].get("sinif") == "degerlendirme_gerekli")
    app = o.uygulama(); yol = f"/v1/portfoyler/{a['pf']}/bildirimler"
    adm = o.Istemci(app, a["tid"], "admin", a["kullanici"]["admin1"])
    assert o.Istemci(app, a["tid"], "editor", a["kullanici"]["editor"]).post(f"{yol}/{ustu['id']}/karar", json={"karar": "degerlendiriliyor"}).status_code == 403
    assert o.Istemci(app, b["tid"], "admin", b["kullanici"]["admin1"]).post(f"{yol}/{ustu['id']}/karar", json={"karar": "degerlendiriliyor"}).status_code == 404
    assert adm.post(f"{yol}/{ustu['id']}/karar", json={"karar": "dahili_bilgi_degil"}).status_code == 422                       # eşik üstü «değil» diye kapatılamaz
    assert adm.post(f"{yol}/{ustu['id']}/karar", json={"karar": "aciklandi"}).status_code == 422                                # açıklama zamanı zorunlu
    assert adm.post(f"{yol}/{ustu['id']}/karar", json={"karar": "kapat"}).status_code == 422
    with pytest.raises(bs.BildirimYetki):
        bs.karar_yaz(a["tid"], _akt(a, "editor"), a["pf"], ustu["id"], "degerlendiriliyor", simdi=SIMDI)
    s1 = bs.karar_yaz(a["tid"], _akt(a, "admin1"), a["pf"], alti["id"], "degerlendiriliyor", not_="sentetik not", simdi=SIMDI)
    assert s1["durum"] == "acik" and s1["kamuya_aciklandi"] is False and s1["kamuya_aciklandi_adi"] == "hayır"                  # KT-604: not kalır, olay kapanmaz
    dbp = str(uuid.uuid4())
    s2 = bs.karar_yaz(a["tid"], _akt(a, "admin2"), a["pf"], ustu["id"], "aciklandi", aciklama_zamani="2027-01-10T14:10:00+03:00", dbp_bildirim_id=dbp, simdi=SIMDI + timedelta(minutes=15))
    assert s2["durum"] == "duzeldi" and s2["kamuya_aciklandi"] is True and s2["duzelme_kaniti"]["dbp_bildirim_id"] == dbp and s2["duzelme_kaniti"]["beyan"] is True
    assert s2["duzelme_kaniti"]["karar_veren_id"] == a["kullanici"]["admin2"] and "geri_sayim" not in s2
    with pytest.raises(bs.BildirimCakisma):
        bs.karar_yaz(a["tid"], _akt(a, "admin1"), a["pf"], ustu["id"], "degerlendiriliyor", simdi=SIMDI)
    # yeniden tarama kararla kapanan kaydı AÇMAZ; eşik altı kayıt açık kalır
    al = Alici()
    r = bs.tara(a["tid"], a["pf"], SIMDI + timedelta(minutes=40), al)
    st = {str(x["id"]): x for x in _satirlar(a["tid"], a["pf"])}
    assert st[ustu["id"]]["durum"] == "duzeldi" and st[alti["id"]]["durum"] == "acik" and r["yeniden"] <= 1 and not [1 for _, konu, _ in al.kutu if "Dâhilî" in konu]
    assert adm.post(f"{yol}/{alti['id']}/karar", json={"karar": "dahili_bilgi_degil", "not_": "sentetik değerlendirme"}).json()["durum"] == "duzeldi"


def test_db_rls_ve_silme_reddi(dunya, profil):
    from sqlalchemy.exc import DBAPIError

    from pvquant.db import tenant_baglami
    a, b = dunya
    with tenant_baglami(b["tid"]) as s:
        assert s.execute(text("SELECT count(*) FROM p6_bildirim WHERE tenant_id = CAST(:t AS uuid)"), {"t": a["tid"]}).scalar() == 0     # RLS: başka kuruluş görmez
    with pytest.raises(DBAPIError), tenant_baglami(a["tid"]) as s:
        s.execute(text("DELETE FROM p6_bildirim"))
    with pytest.raises(DBAPIError), tenant_baglami(b["tid"]) as s:
        s.execute(text("INSERT INTO p6_bildirim(tenant_id, portfoy_id, kural, anahtar, baslik) VALUES(CAST(:t AS uuid), CAST(:p AS uuid), 'program_farki', 'x', 'y')"),
                  {"t": a["tid"], "p": a["pf"]})
