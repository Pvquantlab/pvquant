"""P6 V2 — uçtan uca sentetik gösterim ve olumsuz yetki matrisi (02_TESLIM «P için beklenen uygulama»).

Bir sentetik toplayıcı ile İKİ AYRI santral sahibi: toplu aktarım (önizle → hatayı düzelt → onayla) → üyelik doğrulaması → erişim talebi ve sahip onayı →
kuruluşlar arası veriyle dönem riski, portföy KGÜP/EAK (kaydet + kurum dosyaları) ve aylık rapor → sonra BİR erişimin iptali: veri ucu, önbellek, yeni hesap ve
rapor yolları o üye için kapanır; eski sonuç önbellekten dönmez. Ayrıca rol × kuruluş × uç olumsuz yetki matrisi (yetkisiz hiçbir istek veri döndürmez).
Bütün veriler SENTETİKTİR; ağa istek çıkmaz. Ekran (arayüz) bu testin konusu değildir."""
from __future__ import annotations

import io
import json
import zipfile
from datetime import date

import pytest

BUGUN = date(2026, 12, 14)
GUN = "2026-12-15"
BASLIK = "kurulus,portfoy,katilimci,santral,uevcb,ac_mw,baslangic,bitis_haric\n"
HATALI = (BASLIK + "K01,P-E2E,KA,S01,001,1.00,2026-12-01,2027-03-01\nK01,P-E2E,KB,S02,002,-0.80,2026-12-01,2027-03-01\nK99,P-E2E,KC,S03,003,0.50,2026-12-01,2027-03-01\n").encode()
DUZELTILMIS = (BASLIK + "K01,P-E2E,KA,S01,001,1.00,2026-12-01,2027-03-01\nK01,P-E2E,KB,S02,002,0.80,2026-12-01,2027-03-01\n").encode()


@pytest.fixture(scope="module")
def dunya():
    from pvquant.db import sistem_baglami
    from pvquant.services import portfoy_varlik_service as pv
    from tests import p6_ortak as o
    o.sema_kur()
    with sistem_baglami() as s:
        top = o.kurulus_kur(s, "Örnek Toplayıcı E2E", {"admin1": "admin", "admin2": "admin", "editor": "editor", "viewer": "viewer"})
        sah_a = o.kurulus_kur(s, "Santral Sahibi A E2E", {"admin": "admin", "viewer": "viewer"})
        sah_b = o.kurulus_kur(s, "Santral Sahibi B E2E", {"admin": "admin"})
        dis = o.kurulus_kur(s, "İlgisiz Kuruluş E2E", {"admin": "admin"})
        # sahiplerin GERÇEK santralleri (veri onlarda); toplayıcıda yalnız üye kayıtları (veri yok)
        sah_a["plant"] = o.santral_kur(s, sah_a["tid"], "Sahip A GES", 1000.0, ac_kw=1000.0); sah_b["plant"] = o.santral_kur(s, sah_b["tid"], "Sahip B GES", 800.0, ac_kw=800.0)
        for i, (sah, kap) in enumerate(((sah_a, 1000.0), (sah_b, 800.0))):
            o.veri_yaz(s, sah["tid"], sah["plant"], kap, date(2026, 10, 1), date(2026, 12, 22), olcum_son_haric=BUGUN, tohum=70 + i, carpan=1.0 + 0.03 * i)
        top["uye"] = {kod: o.santral_kur(s, top["tid"], ad, kwp, {"segment": "lisansli_serbest", "uevcb": uev, "piyasa_katilimcisi": kat}, ac_kw=kwp)
                      for kod, ad, kwp, uev, kat in (("S01", "Üye kaydı A", 1000.0, "001", "KA"), ("S02", "Üye kaydı B", 800.0, "002", "KB"))}
    a1 = {"sub": top["kullanici"]["admin1"], "role": "admin"}
    pv.kurulus_ekle(top["tid"], "Örnek Katılımcı E2E", "sahip", epias_kodu="K01", aktor=a1)
    top["pf"] = pv.portfoy_ekle(top["tid"], "P-E2E", "toplayici", "2026-01-01", aktor=a1)
    top["bos"] = pv.portfoy_ekle(top["tid"], "E2E boş", "ozel", "2026-01-01", aktor=a1)
    yield top, sah_a, sah_b, dis
    o.temizle([top["tid"], sah_a["tid"], sah_b["tid"], dis["tid"]])


@pytest.fixture()
def acik(monkeypatch):
    from pvquant.services import p6_erisim_service as es
    from pvquant.services import p6_onbellek
    monkeypatch.setenv("PVQ_P6_KURULUSLAR_ARASI", "1")
    monkeypatch.setattr(es, "bugun", lambda gun=None: gun or BUGUN)
    p6_onbellek.temizle()
    yield
    p6_onbellek.temizle()


def _istemciler(dunya):
    from tests import p6_ortak as o
    top, sah_a, sah_b, dis = dunya
    app = o.uygulama()
    return {"admin1": o.Istemci(app, top["tid"], "admin", top["kullanici"]["admin1"]), "admin2": o.Istemci(app, top["tid"], "admin", top["kullanici"]["admin2"]),
            "editor": o.Istemci(app, top["tid"], "editor", top["kullanici"]["editor"]), "viewer": o.Istemci(app, top["tid"], "viewer", top["kullanici"]["viewer"]),
            "sahip_a": o.Istemci(app, sah_a["tid"], "admin", sah_a["kullanici"]["admin"]), "sahip_a_izleyici": o.Istemci(app, sah_a["tid"], "viewer", sah_a["kullanici"]["viewer"]),
            "sahip_b": o.Istemci(app, sah_b["tid"], "admin", sah_b["kullanici"]["admin"]), "ilgisiz": o.Istemci(app, dis["tid"], "admin", dis["kullanici"]["admin"])}


def test_db_e2e_toplu_aktarim_erisim_risk_program_rapor_ve_iptal_sonrasi_kapanis(dunya, acik):
    from sqlalchemy import text

    from pvquant.db import tenant_baglami
    from pvquant.services import portfoy_varlik_service as pv
    top, sah_a, sah_b, dis = dunya
    c = _istemciler(dunya); kok = f"/v1/portfoyler/{top['pf']}"

    # ---- 1. toplu aktarım: hatalı dosya önizlenir, onaylanamaz; düzeltilmiş dosya bir kez işlenir
    def say():
        with tenant_baglami(top["tid"]) as s:
            return s.execute(text("SELECT count(*) FROM portfoy_uyelik WHERE portfoy_id = CAST(:p AS uuid)"), {"p": top["pf"]}).scalar()
    on = c["editor"].post(f"{kok}/toplu-yukleme/onizle", files={"dosya": ("hatali.csv", HATALI, "text/csv")})
    assert on.status_code == 200 and on.json()["durum"] != "hazir" and on.json()["ozet"]["hatali"] == 2 and say() == 0                # önizleme yazmaz
    assert c["editor"].post(f"{kok}/toplu-yukleme/onayla", files={"dosya": ("hatali.csv", HATALI, "text/csv")}, data={"kapsam_ozeti": on.json()["kapsam_ozeti"]}).status_code in (409, 422)
    assert say() == 0                                                                                                              # hatalı dosya: kalıcı kayıt 0
    on2 = c["editor"].post(f"{kok}/toplu-yukleme/onizle", files={"dosya": ("duzeltilmis.csv", DUZELTILMIS, "text/csv")})
    assert on2.status_code == 200 and on2.json()["durum"] == "hazir" and on2.json()["ozet"]["gecerli"] == 2
    assert c["viewer"].post(f"{kok}/toplu-yukleme/onayla", files={"dosya": ("d.csv", DUZELTILMIS, "text/csv")}, data={"kapsam_ozeti": on2.json()["kapsam_ozeti"]}).status_code == 403
    onay = c["editor"].post(f"{kok}/toplu-yukleme/onayla", files={"dosya": ("duzeltilmis.csv", DUZELTILMIS, "text/csv")}, data={"kapsam_ozeti": on2.json()["kapsam_ozeti"]})
    assert onay.status_code == 200 and onay.json()["yazildi"] == 2 and say() == 2
    tekrar = c["editor"].post(f"{kok}/toplu-yukleme/onizle", files={"dosya": ("duzeltilmis.csv", DUZELTILMIS, "text/csv")}).json()
    assert tekrar["durum"] != "hazir" and say() == 2                                                                              # aynı dosya ikinci kez işlenmez

    # ---- 2. üyelik doğrulaması: toplu aktarım «bekliyor» açar; ikinci yönetici onaylar (tek yönetici kendi kaydını doğrulayamaz kuralı mevcut üründe)
    uyelikler = pv.uyeler(top["tid"], top["pf"], None)
    assert {u["onay_durumu"] for u in uyelikler} == {"bekliyor"}
    for u in uyelikler:
        pv.uyelik_karar(top["tid"], u["id"], "onaylandi", {"sub": top["kullanici"]["admin2"], "role": "admin"}, bugun=BUGUN)

    # ---- 3. KT-801: üyelik tek başına hak yaratmaz — erişim izni yokken üyeler «eksik», değerleri 0 değil
    r0 = c["admin1"].get(f"{kok}/donem-riski", params={"tur": "hafta", "bugun": BUGUN.isoformat()}).json()
    assert r0["durum"] == "yetersiz_veri" and r0["kapsam"]["hesaba_giren"] == 0 and r0["kapsam"]["eksik"] == 2

    # ---- 4. erişim talebi (toplayıcı) ve sahip onayı (iki ayrı kuruluş)
    izin = {}
    for kod, sah, anahtar in (("S01", sah_a, "sahip_a"), ("S02", sah_b, "sahip_b")):
        t = c["editor"].post(f"{kok}/erisim/talepler", json={"kaynak_eposta": sah["eposta"]["admin"], "santral_tanimi": f"{kod} santrali", "amac": "Portföy programı, risk ve aylık rapor",
                                                            "alanlar": ["olcum", "tahmin", "kunye"], "gecerli_bas": "2026-12-01", "gecerli_bit": "2027-03-01", "hedef_plant_id": top["uye"][kod]})
        assert t.status_code == 200, t.text
        iid = t.json()["id"]; izin[kod] = iid
        assert c[anahtar].get("/v1/erisim/gelen").status_code == 200 and iid in json.dumps(c[anahtar].get("/v1/erisim/gelen").json())
        assert c["admin1"].get(f"/v1/erisim/{iid}/veri?alan=olcum").status_code == 403                                             # onaydan önce okunamaz
        assert c["admin1"].post(f"/v1/erisim/{iid}/karar", json={"karar": "onaylandi", "kaynak_plant_id": top["uye"][kod]}).status_code == 403   # talep eden kendi talebini onaylayamaz
        k = c[anahtar].post(f"/v1/erisim/{iid}/karar", json={"karar": "onaylandi", "kaynak_plant_id": sah["plant"], "veri_bas": "2026-10-01"})
        assert k.status_code == 200 and k.json()["durum"] == "onaylandi", k.text
    assert c["sahip_b"].post(f"/v1/erisim/{izin['S01']}/iptal").status_code in (403, 404)                                            # B, A'nın iznini iptal edemez

    # ---- 5. kuruluşlar arası veriyle dönem riski (6.1) — her üyenin kaynağı «erişim izni»
    r1 = c["admin1"].get(f"{kok}/donem-riski", params={"tur": "hafta", "bugun": BUGUN.isoformat()}).json()
    assert r1["durum"] == "ok" and r1["kapsam"]["tam"] is True and {x["tur"] for x in r1["uye_kaynaklari"]} == {"erisim_izni"} and r1["onbellek"] == "iska"
    assert all(r1["sonuclar"][x]["durum"] == "ok" for x in ("tahmini", "tam_bagimli", "bagimsiz"))
    r1b = c["admin1"].get(f"{kok}/donem-riski", params={"tur": "hafta", "bugun": BUGUN.isoformat()}).json()
    assert r1b["sonuclar"] == r1["sonuclar"] and r1b["onbellek"] == "isabet"

    # ---- 6. portföy KGÜP/EAK (6.2): hazırla → kaydet → UEVÇB başına kurum dosyaları
    g = c["viewer"].get(f"{kok}/kgup-eak", params={"gun": GUN})
    assert g.status_code == 200 and g.json()["uzlasma"]["kapsam"] == "2/2", g.text[:300]
    kayit = c["editor"].post(f"{kok}/kgup-eak", json={"gun": GUN})
    assert kayit.status_code == 200 and kayit.json()["durum"] == "tamam", kayit.text[:300]
    kid = kayit.json()["kayit_id"]
    z = c["viewer"].get(f"{kok}/kgup-eak/kayitlar/{kid}/dosya", params={"tur": "zip"})
    adlar = zipfile.ZipFile(io.BytesIO(z.content)).namelist()
    assert z.status_code == 200 and sum(a.endswith("KGUP.csv") for a in adlar) == 2 and sum(a.endswith("EAK.csv") for a in adlar) == 2 and len(adlar) == len(set(adlar))

    # ---- 7. aylık rapor (6.3): kuruluşlar arası üyeler erişim izniyle okunur; sahiplerin kimliği ve santral adı rapora sızmaz
    rp = c["admin1"].get(f"{kok}/aylik-rapor", params={"donem": "2026-12", "bugun": BUGUN.isoformat()})
    assert rp.status_code == 200, rp.text[:300]
    b = rp.json()["portfolio"]
    assert [m["data_source"] for m in b["membership_timeline"]] == ["erisim_izni", "erisim_izni"] and b["production"]["actual_mwh"] is not None and b["production"]["measured_hours"] == 2 * 13 * 24
    assert b["deviation"]["common_hours"] == 2 * 13 * 24 and b["deviation"]["mwh"] is not None
    for sizinti in (sah_a["tid"], sah_b["tid"], sah_a["plant"], sah_b["plant"], "Sahip A GES", "Sahip B GES", sah_a["eposta"]["admin"]):
        assert sizinti not in rp.text and sizinti not in json.dumps(r1, ensure_ascii=False) and sizinti not in g.text
    pdf = c["admin1"].get(f"{kok}/aylik-rapor/dosya", params={"donem": "2026-12", "bugun": BUGUN.isoformat(), "fmt": "pdf", "icerik_sha256": rp.json()["content_sha256"]})
    assert pdf.status_code == 200 and pdf.content[:5] == b"%PDF-"

    # ---- 8. BİR erişimin iptali (sahip A): veri ucu, önbellek, yeni hesap ve rapor yolları A için kapanır; B etkilenmez
    assert c["sahip_a"].post(f"/v1/erisim/{izin['S01']}/iptal").json()["durum"] == "iptal"
    v = c["admin1"].get(f"/v1/erisim/{izin['S01']}/veri?alan=olcum")
    assert v.status_code == 403 and "satirlar" not in v.text                                                                        # veri ucu kapandı
    assert c["admin1"].get(f"/v1/erisim/{izin['S01']}/veri?alan=olcum&fmt=csv").status_code == 403                                   # aynı adresten dosya da yok
    assert c["admin1"].get(f"/v1/erisim/{izin['S02']}/veri?alan=olcum&bas=2026-12-10&bit=2026-12-12").status_code == 200             # B'nin izni yerinde
    r2 = c["admin1"].get(f"{kok}/donem-riski", params={"tur": "hafta", "bugun": BUGUN.isoformat()}).json()
    assert r2["onbellek"] != "isabet" and r2["kapsam"]["eksik"] == 1 and r2["kapsam"]["tam"] is False and r2["durum"] == "kismi"     # eski tam sonuç önbellekten DÖNMEDİ
    assert [x["ad"] for x in r2["kapsam"]["eksik_uyeler"]] == ["Üye kaydı A"] and r2["sonuclar"] != r1["sonuclar"]
    g2 = c["viewer"].get(f"{kok}/kgup-eak", params={"gun": GUN}).json()
    assert g2["uzlasma"]["kapsam"] == "1/2" and g2["uzlasma"]["portfoy_toplami_mwh"] is None                                         # eksik üyeyle toplam tamamlanmış gösterilmez
    yeni = c["editor"].post(f"{kok}/kgup-eak", json={"gun": GUN})
    assert yeni.status_code != 200 or yeni.json()["durum"] != "tamam"                                                               # iptalden sonra tamamlanmış program kaydı oluşmaz
    rp2 = c["admin1"].get(f"{kok}/aylik-rapor", params={"donem": "2026-12", "bugun": BUGUN.isoformat()}).json()["portfolio"]
    a_satiri = next(m for m in rp2["membership_timeline"] if m["member"] == "Üye kaydı A"); b_satiri = next(m for m in rp2["membership_timeline"] if m["member"] == "Üye kaydı B")
    assert a_satiri["actual_mwh"] is None and b_satiri["actual_mwh"] is not None and rp2["production"]["actual_mwh"] is None          # A'nın değeri boş (0 değil); toplam yazılmaz
    assert any(m["field"] == "production.actual_mwh" and m["member"] == "Üye kaydı A" for m in rp2["missing"])
    eski_ozetle = c["admin1"].get(f"{kok}/aylik-rapor/dosya", params={"donem": "2026-12", "bugun": BUGUN.isoformat(), "fmt": "pdf", "icerik_sha256": rp.json()["content_sha256"]})
    assert eski_ozetle.status_code == 409                                                                                          # iptal öncesi önizlemenin özetiyle dosya indirilemez
    gecmis = c["sahip_a"].get(f"/v1/erisim/{izin['S01']}/gecmis").json()
    assert "iptal" in json.dumps(gecmis, ensure_ascii=False)                                                                        # denetim izi sahibin elinde


def test_db_olumsuz_yetki_matrisi_yetkisiz_istek_veri_dondurmez(dunya, acik):
    """Rol × kuruluş × uç. Beklenen: başka kuruluş → 404 (portföy «yok»); yetersiz rol → 403; hiçbirinde gövdede portföy verisi yok."""
    top, sah_a, sah_b, dis = dunya
    c = _istemciler(dunya); kok = f"/v1/portfoyler/{top['pf']}"
    okuma = [f"{kok}/erisim", f"{kok}/toplu-yukleme", f"{kok}/donem-riski?tur=hafta&bugun={BUGUN.isoformat()}", f"{kok}/donem-riski/kayitlar", f"{kok}/kgup-eak?gun={GUN}",
             f"{kok}/kgup-eak/kayitlar", f"{kok}/kgup-eak/bildirilen", f"{kok}/bildirim-saatleri", f"{kok}/aylik-rapor?donem=2026-12&bugun={BUGUN.isoformat()}",
             f"{kok}/aylik-rapor/dosya?donem=2026-12&fmt=json&bugun={BUGUN.isoformat()}", f"{kok}/uzlastirma-belgeleri", f"{kok}/bildirimler", f"{kok}/toplu-yukleme/sablon"]
    yalniz_yazan = [f"{kok}/uye-dagilimi?donem=2026-11", f"{kok}/uye-belgeleri/toplu?donem=2026-11"]
    yalniz_yonetici = [f"{kok}/webhook", "/v1/p6/olcek"]
    satirlar = []
    for kim in ("ilgisiz", "sahip_a", "sahip_b", "sahip_a_izleyici"):                                    # başka kuruluşlar: üye olsalar bile toplayıcının portföyünü göremezler
        for yol in okuma + yalniz_yazan + [yalniz_yonetici[0]]:
            r = c[kim].get(yol)
            satirlar.append((kim, "GET", yol.replace(kok, "…"), r.status_code))
            assert r.status_code in (403, 404), (kim, yol, r.status_code)
            assert "Üye kaydı" not in r.text and "P-E2E" not in r.text and top["uye"]["S01"] not in r.text, (kim, yol)
    for yol in yalniz_yazan + yalniz_yonetici:                                                           # kendi kuruluşunun izleyicisi: para ve yönetim uçları kapalı
        r = c["viewer"].get(yol); satirlar.append(("viewer", "GET", yol.replace(kok, "…"), r.status_code))
        assert r.status_code == 403, (yol, r.status_code)
    for yol in yalniz_yonetici:
        r = c["editor"].get(yol); satirlar.append(("editor", "GET", yol.replace(kok, "…"), r.status_code))
        assert r.status_code == 403, (yol, r.status_code)
    yazma = [("post", f"{kok}/erisim/talepler", {"json": {"kaynak_eposta": "x@ornek-sentetik.invalid", "santral_tanimi": "x", "amac": "x", "alanlar": ["olcum"], "gecerli_bas": "2026-12-01",
                                                          "gecerli_bit": "2027-01-01", "hedef_plant_id": top["uye"]["S01"]}}),
             ("post", f"{kok}/kgup-eak", {"json": {"gun": GUN}}), ("post", f"{kok}/bildirimler/tara", {}),
             ("post", f"{kok}/toplu-yukleme/onizle", {"files": {"dosya": ("d.csv", DUZELTILMIS, "text/csv")}}),
             ("post", f"{kok}/uye-belgeleri", {"json": {"donem": "2026-11"}}), ("post", f"{kok}/webhook/teslim", {})]
    for kim in ("viewer", "ilgisiz", "sahip_a"):
        for yontem, yol, kw in yazma:
            r = getattr(c[kim], yontem)(yol, **kw); satirlar.append((kim, "POST", yol.replace(kok, "…"), r.status_code))
            assert r.status_code in (403, 404), (kim, yol, r.status_code, r.text[:120])
    for yol in (f"{kok}/uye-belgeleri", f"{kok}/webhook/teslim"):                                         # düzenleyici yönetici işlemi yapamaz
        r = c["editor"].post(yol, json={"donem": "2026-11"}); satirlar.append(("editor", "POST", yol.replace(kok, "…"), r.status_code))
        assert r.status_code == 403
    # üyenin kendi yüzeyleri açık, ama yalnız kendi kayıtları: sahip B, A'ya gelen talebi göremez
    gelen_b = c["sahip_b"].get("/v1/erisim/gelen"); gelen_a = c["sahip_a"].get("/v1/erisim/gelen")
    assert gelen_b.status_code == 200 and gelen_a.status_code == 200
    assert "S01 santrali" not in gelen_b.text and "S02 santrali" not in gelen_a.text
    assert c["ilgisiz"].get("/v1/uye-belgelerim").json()["belgeler"] == []
    assert len(satirlar) >= 80 and {s[3] for s in satirlar} <= {403, 404}
    import os
    hedef = os.environ.get("PVQ_P6_KANIT_DIZINI")                                                        # isteğe bağlı kanıt çıktısı (yalnız verilirse yazar)
    if hedef:
        with open(os.path.join(hedef, "olumsuz_yetki_matrisi.csv"), "w", encoding="utf-8") as f:
            f.write("kim;yontem;uc;http\n" + "\n".join(f"{k};{y};{u};{h}" for k, y, u, h in satirlar) + "\n")
