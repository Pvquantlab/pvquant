"""Rapor Faz 0 (29.12.2026): iki bozuk PDF'in kapatılması (karar R1), izleyiciye tek TL kapısı (karar R4), panel ↔ e-posta eşitliği,
dönem raporu ve Excel doğruluk yamaları, PDF kitaplığı sürüm sabitlemesi. Veritabanı gerekmez (servis çağrıları taklit edilir).
Dayanak: ~/Desktop/PVQuant_Yeni_Rapor_Mimarisi_Arastirmasi.md §0 ve §5 «Faz 0»."""
import pytest
from fastapi.testclient import TestClient

from apps.api import main as api_main
from apps.api.deps import gecerli_kullanici
from pvquant.services import plant_service, report_service

PLANT = "11111111-1111-1111-1111-111111111111"
SATIR = {"id": PLANT, "name": "Örnek GES", "capacity_kwp": 1000.0, "ac_limit_kw": 800.0, "tz": "Europe/Istanbul", "lat": 37.77, "lon": 33.57, "params_json": {}}


@pytest.fixture()
def istemci(monkeypatch):
    monkeypatch.setattr(plant_service, "getir", lambda t, p: dict(SATIR))

    def _rol(rol, **ek):
        api_main.app.dependency_overrides[gecerli_kullanici] = lambda: {"sub": "u1", "tenant_id": "t", "role": rol, "exp": 0, **ek}
        return TestClient(api_main.app)
    yield _rol
    api_main.app.dependency_overrides.pop(gecerli_kullanici, None)


# ---------------------------------------------------------------- (a) R1: iki PDF ucu kapalı
def test_r1_iki_pdf_ucu_kapali_excel_ve_json_acik(istemci, monkeypatch):
    cagri = []
    monkeypatch.setattr(report_service, "uret", lambda t, row, fmt, **k: cagri.append(fmt) or (b"icerik", f"PVQuant_x.{fmt}", None))
    for rol in ("viewer", "editor", "admin"):
        c = istemci(rol)
        for fmt in ("pdf", "pdf16"):
            r = c.get(f"/v1/plants/{PLANT}/report?fmt={fmt}")
            assert r.status_code == 410, (rol, fmt, r.status_code)
            assert r.json()["detail"] == api_main.RAPOR_PDF_KAPALI == "Bu PDF raporu kullanımdan kaldırıldı. Dönem raporunu ya da Excel dosyasını kullanın."
    assert cagri == [], "kapalı biçim için rapor üretimi HİÇ çağrılmaz (bozuk içerik hiçbir yoldan çıkmaz)"
    c = istemci("editor")
    for fmt in ("xlsx", "json"):
        r = c.get(f"/v1/plants/{PLANT}/report?fmt={fmt}")
        assert r.status_code == 200 and r.content == b"icerik", (fmt, r.status_code)
    assert cagri == ["xlsx", "json"]
    assert c.get(f"/v1/plants/{PLANT}/report?fmt=docx").status_code == 422          # bilinmeyen biçim eskisi gibi 422
    assert sorted(api_main._RAPOR_KAPALI) == ["pdf", "pdf16"]


# ---------------------------------------------------------------- (b) R4: tek TL kapısı
def test_r4_finansal_etki_uclari_izleyiciye_kapali(istemci, monkeypatch):
    from apps.api import deps
    from pvquant import yetki
    assert yetki.TL_ROLLERI == ("editor", "admin") and deps.TL_ROLLERI is yetki.TL_ROLLERI          # rol listesi tek yerde
    assert deps.tl_gorur({"role": "admin"}) and deps.tl_gorur({"role": "editor"}) and not deps.tl_gorur({"role": "viewer"}) and not deps.tl_gorur(None)
    uclar = (f"/v1/plants/{PLANT}/finansal-etki", f"/v1/plants/{PLANT}/finansal-etki?taze=1", f"/v1/plants/{PLANT}/finansal-etki/gecmis",
             f"/v1/plants/{PLANT}/finansal-etki/senaryo", f"/v1/plants/{PLANT}/finansal-etki/{PLANT}/yeniden-uretim")
    for claims in ({}, {"temsil": "p1"}):                                                           # izleyici ve platformun görüntüleme oturumu
        c = istemci("viewer", **claims)
        for u in uclar:
            r = c.get(u)
            assert r.status_code == 403 and r.json()["detail"] == "finansal tutarlar için Editör ya da Yönetici rolü gerekir", (u, r.status_code)
    monkeypatch.setattr(api_main, "_finansal_etki_uret", lambda **k: {"toplam": {"tutar_tl": 1.0}})
    for rol in ("editor", "admin"):
        assert istemci(rol).get(f"/v1/plants/{PLANT}/finansal-etki?taze=1").json() == {"toplam": {"tutar_tl": 1.0}}
    # ısıtıcı üretici yardımcılarını DOĞRUDAN çağırır (izleyici rolüyle); kapı rotadadır, yardımcıda değil — önbellek ısınmaya devam eder
    import inspect
    assert "tl_yetkisi" not in inspect.getsource(api_main._finansal_etki_uret).split('"""')[0]
    for ad in ("finansal_etki", "finansal_etki_yeniden_uretim", "finansal_etki_gecmis", "finansal_etki_senaryo"):
        assert "claims=Depends(tl_yetkisi())" in inspect.getsource(getattr(api_main, ad)).split('"""')[0], ad


def test_r4_tl_tasiyan_sablonlar_izleyiciye_kapali(istemci, monkeypatch):
    from pvquant.services import sablon_rapor_service
    monkeypatch.setattr(sablon_rapor_service, "uret", lambda t, row, ad, fmt="html", **k: (b"<html></html>", f"{ad}.html"))
    monkeypatch.setattr(api_main, "_fe_donem", lambda row, donem: "2026-11")
    monkeypatch.setattr(api_main, "_fe_uretim", lambda u: None)
    v, e = istemci("viewer"), None
    for ad in ("fatura", "finansal-etki"):
        r = v.get(f"/v1/plants/{PLANT}/rapor-sablon/{ad}")
        assert r.status_code == 403 and r.json()["detail"] == "finansal tutarlar için Editör ya da Yönetici rolü gerekir", ad
    for ad in ("kullanilabilirlik", "kapasite-testi", "beklenen-gerceklesen"):                       # TL taşımayan şablonlar izleyiciye açık
        assert v.get(f"/v1/plants/{PLANT}/rapor-sablon/{ad}").status_code == 200, ad
    e = istemci("editor")
    for ad in ("fatura", "finansal-etki"):
        assert e.get(f"/v1/plants/{PLANT}/rapor-sablon/{ad}").status_code == 200, ad
    assert api_main.SABLON_TL == ("fatura", "finansal-etki")


def test_r4_donem_raporu_ve_excel_json_izleyicide_tl_siz(istemci, monkeypatch):
    from pvquant.services import aylik_rapor_service as ar
    gorulen = []
    monkeypatch.setattr(ar, "veri", lambda t, plant, donem=None, bugun=None, **k: gorulen.append(("veri", k.get("tl"), plant)) or {"donem": {"kod": "2026-11"}})
    monkeypatch.setattr(report_service, "uret", lambda t, row, fmt, **k: gorulen.append((fmt, k.get("tl"), None)) or (b"x", f"a.{fmt}", None))
    for rol, tl in (("viewer", False), ("editor", True), ("admin", True)):
        c = istemci(rol); gorulen.clear()
        assert c.get(f"/v1/plants/{PLANT}/rapor-donem?fmt=json").status_code == 200
        assert c.get(f"/v1/plants/{PLANT}/report?fmt=xlsx").status_code == 200 and c.get(f"/v1/plants/{PLANT}/report?fmt=json").status_code == 200
        assert [(g[0], g[1]) for g in gorulen] == [("veri", tl), ("xlsx", tl), ("json", tl)], (rol, gorulen)


def _gunluk_df(ay=(2026, 10), olculu=True):
    import calendar
    from datetime import date

    import pandas as pd
    n = calendar.monthrange(*ay)[1]
    return pd.DataFrame({"gun": [date(ay[0], ay[1], g) for g in range(1, n + 1)], "kwh": [1000.0 if olculu else None] * n, "saat": [24 if olculu else 0] * n,
                         "poa_kwh_m2": [None] * n, "poa_saat": [0] * n, "p50_kwh": [1100.0] * n, "p10_kwh": [900.0] * n, "p90_kwh": [1300.0] * n,
                         "gun_saati": [24] * n, "gunduz_saat": [10] * n, "gunduz_olculen": [10 if olculu else 0] * n, "tam": [olculu] * n,
                         "sapma_pct": [(-9.1 if olculu else None)] * n})


@pytest.fixture()
def servis(monkeypatch):
    """Dönem raporu servisini veritabanısız koşturur; hangi bölümün hangi parametreyle hesaplandığını sayar."""
    from pvquant.services import aylik_rapor_service as ar
    from pvquant.services import kaynak_secim_service, olcum_uygunluk_service
    cagri = {"uzlastirma": 0, "finansal": [], "performans": [], "olaylar": [], "kaynak": "scada"}
    monkeypatch.setattr(ar, "gunluk", lambda t, plant, bas, bit: _gunluk_df((bas.year, bas.month)))
    monkeypatch.setattr(ar, "olaylar", lambda t, plant, bas, bit: list(cagri["olaylar"]))
    monkeypatch.setattr(ar, "performans", lambda t, plant, d, bugun=None: cagri["performans"].append(bugun) or None)
    monkeypatch.setattr(ar, "uzlastirma", lambda t, plant, d: cagri.__setitem__("uzlastirma", cagri["uzlastirma"] + 1) or {"satirlar": [], "nedenler": []})
    monkeypatch.setattr(ar, "finansal", lambda t, plant, d, bugun=None: cagri["finansal"].append(bugun) or {"hata": "taklit"})
    monkeypatch.setattr(kaynak_secim_service, "nitelik_ozeti", lambda *a, **k: None)
    monkeypatch.setattr(olcum_uygunluk_service, "fiili_kaynak", lambda t, p, bas=None, bit=None: cagri["kaynak"])
    return ar, cagri


def test_r4_servis_tl_siz_uretimde_tutar_hesaplanmaz(servis):
    ar, cagri = servis
    v = ar.veri("t", dict(SATIR), "2026-10", tl=False)
    assert v["uzlastirma"] is None and v["finansal"] is None and v["tl_gizli"] is True
    assert cagri["uzlastirma"] == 0 and cagri["finansal"] == [], "TL'siz üretimde tutar HESAPLANMAZ (yalnız gizlenmez)"
    r, _ = ar.rapor("t", dict(SATIR), "2026-10", tl=False)
    metin = r.markdown()
    assert ar.TL_GIZLI_NOTU in metin and "TL)" not in metin and "Uzlaştırma kalemleri (yeniden hesap" not in metin
    v2 = ar.veri("t", dict(SATIR), "2026-10")                                                      # varsayılan: TL'li (eski çağrılar aynen)
    assert v2["tl_gizli"] is False and cagri["uzlastirma"] == 1 and len(cagri["finansal"]) == 1


def test_r4_eposta_tl_yalniz_editor_ve_yonetici_adresine(servis, monkeypatch):
    from pvquant.services import alarm_service, denetim_service, plant_service, posta_service
    ar, _ = servis
    istek = []
    monkeypatch.setattr(alarm_service, "kullanicilar", lambda t, yalniz_aktif=False: istek.append(yalniz_aktif) or [
        {"id": "1", "email": "Yonetici@Firma.com", "rol": "admin"}, {"id": "2", "email": "editor@firma.com", "rol": "editor"}, {"id": "3", "email": "izleyici@firma.com", "rol": "viewer"}])
    kime = ["yonetici@firma.com", "izleyici@firma.com", "dis@danisman.com", "EDITOR@firma.com"]
    assert ar.tl_alicilari("t", kime) == (["yonetici@firma.com", "EDITOR@firma.com"], ["izleyici@firma.com", "dis@danisman.com"])
    assert istek == [True], "TL alıcı ayrımı yalnız AKTİF kullanıcıları ister (Duet R4-2)"
    monkeypatch.setattr(ar, "alicilar", lambda plant: list(kime))
    monkeypatch.setattr(posta_service, "yapilandirildi", lambda: True)
    giden = []
    monkeypatch.setattr(posta_service, "gonder", lambda kime_, konu, govde, html=None: giden.append((kime_, govde)) or True)
    monkeypatch.setattr(plant_service, "params_birlestir", lambda *a, **k: {})
    monkeypatch.setattr(denetim_service, "kaydet", lambda *a, **k: None)
    sonuc = ar.gonder("t", dict(SATIR), "2026-10")
    assert sonuc["durum"] == "gonderildi" and sonuc["alici"] == 4 and sonuc["tl_alici"] == 2
    assert [g[0] for g in giden] == ["yonetici@firma.com, EDITOR@firma.com", "izleyici@firma.com, dis@danisman.com"]
    assert ar.TL_GIZLI_NOTU not in giden[0][1] and ar.TL_GIZLI_NOTU in giden[1][1], "TL'li gövde yalnız Editör / Yönetici adreslerine"
    # kullanıcı listesi okunamazsa kimse TL almaz (güvenli taraf)
    monkeypatch.setattr(alarm_service, "kullanicilar", lambda t, yalniz_aktif=False: (_ for _ in ()).throw(RuntimeError("db")))
    assert ar.tl_alicilari("t", kime) == ([], kime)
    giden.clear(); s2 = ar.gonder("t", dict(SATIR), "2026-10")
    assert s2["tl_alici"] == 0 and len(giden) == 1 and ar.TL_GIZLI_NOTU in giden[0][1]


def test_r4_excel_izleyicide_gelir_ve_finansal_etki_yok(monkeypatch):
    class _Ctx:
        mode = "A"; gelir = None; tarife = None; finansal = "x"; bagimsiz = None; report_id = None
    hesap = []
    monkeypatch.setattr(report_service, "rapor_baglami", lambda t, plant: _Ctx())
    monkeypatch.setattr(report_service, "rapor_id_uret", lambda t, plant, mode: "PVQ-1")
    monkeypatch.setattr(report_service, "_excel_zenginlestir", lambda t, plant, ctx: (setattr(ctx, "gelir", {"toplam_tl": 5}), setattr(ctx, "tarife", {"tip": "ptf"})))
    monkeypatch.setattr(report_service, "_bagimsiz_dogrulama", lambda t, plant: None)
    monkeypatch.setattr(report_service, "_finansal_etki", lambda t, plant, donem=None: hesap.append(1) or {"toplam": 1})
    gorulen = {}
    monkeypatch.setattr(report_service, "build_excel", lambda ctx: gorulen.update(gelir=ctx.gelir, tarife=ctx.tarife, finansal=ctx.finansal) or b"xlsx")
    report_service.uret("t", {"id": PLANT, "name": "Örnek GES"}, "xlsx", tl=False)
    assert gorulen == {"gelir": None, "tarife": None, "finansal": None} and hesap == [], "izleyici dosyasında tutar yok ve finansal etki hesaplanmaz"
    report_service.uret("t", {"id": PLANT, "name": "Örnek GES"}, "xlsx")
    assert gorulen["gelir"] == {"toplam_tl": 5} and gorulen["finansal"] == {"toplam": 1} and hesap == [1]


# ---------------------------------------------------------------- (c) panel ↔ e-posta eşitliği
def test_c_uclar_servise_santrali_saat_dilimi_ve_konumla_gecirir(istemci, monkeypatch):
    import inspect

    from pvquant.services import aylik_rapor_service as ar
    gorulen = []
    monkeypatch.setattr(ar, "veri", lambda t, plant, donem=None, bugun=None, **k: gorulen.append(plant) or {"donem": {"kod": "2026-11"}})
    monkeypatch.setattr(ar, "gonder", lambda t, plant, donem=None, bugun=None, kaynak="zamanlanmis", **k: gorulen.append(plant) or {"durum": "alici_yok"})
    assert istemci("viewer").get(f"/v1/plants/{PLANT}/rapor-donem?fmt=json").status_code == 200
    assert istemci("editor").post(f"/v1/plants/{PLANT}/rapor-gonderim/dene").status_code == 200
    for plant in gorulen:
        assert (plant["tz"], plant["lat"], plant["lon"], plant["id"]) == ("Europe/Istanbul", 37.77, 33.57, PLANT), "saat dilimi ve konum servise ulaşır"
    assert len(gorulen) == 2
    assert ar.santral_sozlugu({"id": 7, "tz": "Europe/Berlin", "lat": 1.0}) == {"id": "7", "tz": "Europe/Berlin", "lat": 1.0}
    for uc in (api_main.rapor_donem, api_main.rapor_gonderim_dene, api_main.dis_rapor_donem):          # üç uç da aynı yardımcıdan
        assert "plant = aylik_rapor_service.santral_sozlugu(row)" in inspect.getsource(uc), uc.__name__


def test_c_zamanlanmis_gonderim_panelle_ayni_hesap_anindan(servis, monkeypatch):
    from datetime import date
    ar, cagri = servis
    bugun = date(2026, 11, 3)
    ar.veri("t", dict(SATIR), "2026-10")                                    # panel: gerçek zaman → finansal özet «şimdi»den (gece kaydı, yoksa anlık)
    ar.veri("t", dict(SATIR), None, bugun, canli=True)                       # zamanlanmış gönderim: bugun yalnız AYI seçer, hesap anı panelle aynı
    ar.veri("t", dict(SATIR), None, bugun)                                   # sınama / geçmiş tarihli üretim: eski davranış (bugun hesap anıdır)
    assert cagri["finansal"] == [None, None, bugun] and cagri["performans"] == [None, None, bugun]
    # worker `canli=True` geçer
    import apps.worker.main as worker
    gorulen = {}
    monkeypatch.setattr(ar, "gonderilmeli_mi", lambda pj, b: True)
    monkeypatch.setattr(ar, "gonder", lambda t, plant, donem=None, bugun=None, kaynak="zamanlanmis", **k: gorulen.update(k, bugun=bugun) or {"donem": "2026-10", "durum": "gonderildi", "alici": 1})
    worker.rapor_gonderimi({"id": PLANT, "tenant_id": "t", "params_json": {}})
    assert gorulen["canli"] is True and gorulen["bugun"] is not None


# ---------------------------------------------------------------- (d) dönem raporu ve Excel doğruluk yamaları
def test_d_olay_kaydi_bosken_yuzde_yuz_degil_girilmedi(servis):
    ar, _cagri = servis
    k = ar.kullanilabilirlik_olay([], 800.0, 744)
    assert k["oran"] is None and k["durum"] == "olay_kaydi_girilmedi" and ar.kullanilabilirlik_metni(k) == "Olay kaydı girilmedi"
    r, v = ar.rapor("t", dict(SATIR), "2026-10")
    assert v["kullanilabilirlik"]["oran"] is None and "Olay kaydı girilmedi" in r.markdown() and "%100,0" not in r.markdown()
    # kayıt varsa hesap eskisi gibi (arızasız kayıt → %100; arızalı → düşer)
    bakim = {"sure_saat": 10.0, "etkilenen_kw": 800.0, "ariza": False, "istisna": True}
    assert ar.kullanilabilirlik_olay([bakim], 800.0, 744)["oran"] == 1.0 and ar.kullanilabilirlik_metni(ar.kullanilabilirlik_olay([bakim], 800.0, 744)) == "%100,0"
    assert ar.kullanilabilirlik_olay([{**bakim, "ariza": True, "istisna": False, "sure_saat": 74.4}], 800.0, 744)["oran"] == 0.9
    assert ar.kullanilabilirlik_olay([], 0.0, 744) is None and ar.kullanilabilirlik_metni(None) == "—"


def test_d_uzlastirma_tablosunda_2027_on_hesap_etiketi(monkeypatch):
    from datetime import date

    from pvquant.ext.turkiye import on_hesap as oh
    from pvquant.services import aylik_rapor_service as ar
    from pvquant.services import mutabakat_service

    def _kalem(on):
        return {"kalemler": {"imbalance": {"alacak_tl": 10.0, "borc_tl": 4.0, **({"on_hesap": True} if on else {})}, "kupst": {"alacak_tl": 0.0, "borc_tl": 2.0}},
                "saat": 744, "beklenen_saat": 744, "guvenilirlik": {"etiket": "tam", "nedenler": []}}
    monkeypatch.setattr(mutabakat_service, "bildirim", lambda t, p, bas: None)
    monkeypatch.setattr(mutabakat_service, "pvquant_kalemleri", lambda t, plant, bas: _kalem(bas.year >= 2027))
    u27 = ar.uzlastirma("t", dict(SATIR), {"tur": "ay", "bas": date(2027, 1, 1)})
    edt = next(s for s in u27["satirlar"] if s["kalem"] == "Enerji dengesizlik tutarı")
    assert edt["on_hesap"] is True and edt["on_hesap_etiket"] == oh.ETIKET == "Ön hesap — kurum teyidi bekliyor"
    assert u27["on_hesap"] == {"etiket": oh.ETIKET, "not": oh.NOT_KULLANIM}
    assert "on_hesap" not in next(s for s in u27["satirlar"] if "KÜPST" in s["kalem"])                # yalnız dengesizlik kalemi ön hesaptır
    u26 = ar.uzlastirma("t", dict(SATIR), {"tur": "ay", "bas": date(2026, 12, 1)})
    assert u26["on_hesap"] is None and all("on_hesap" not in s for s in u26["satirlar"])


def test_d_2027_etiketi_rapor_tablosuna_ve_notuna_yazilir(servis, monkeypatch):
    from pvquant.ext.turkiye import on_hesap as oh
    ar, _ = servis
    satir = {"kalem": "Enerji dengesizlik tutarı", "pvquant_alacak_tl": 10.0, "pvquant_borc_tl": 4.0, "epias_alacak_tl": None, "epias_borc_tl": None, "on_hesap": True, "on_hesap_etiket": oh.ETIKET}
    monkeypatch.setattr(ar, "uzlastirma", lambda t, plant, d: {"satirlar": [satir], "nedenler": [], "guvenilirlik": "tam", "bildirim": None, "on_hesap": {"etiket": oh.ETIKET, "not": oh.NOT_KULLANIM}})
    r, _v = ar.rapor("t", dict(SATIR), "2026-10")
    metin = r.markdown()
    assert f"Enerji dengesizlik tutarı ({oh.ETIKET})" in metin and oh.NOT_KULLANIM in metin


def test_d_varsayim_fiyatli_saat_tutarin_yaninda(servis, monkeypatch):
    import pandas as pd

    from pvquant.reporting import excel
    ar, _ = servis
    assert ar.varsayim_fiyat_notu(12) == ", 12 saat varsayım (senaryo) fiyatıyla" and ar.varsayim_fiyat_notu(0) == "" and ar.varsayim_fiyat_notu(None) == ""
    fi = {"durum": "Kısmi hesap", "toplam_tl": 1234.5, "nitelik": "senaryo", "nitelik_ad": "senaryo", "isaret": "artı = alacak", "satirlar": [{"kod": "x", "ad": "Satış", "tutar_tl": 1.0, "nitelik": "senaryo", "toplanir": True}],
          "planlanan_mwh": 1.0, "gerceklesen_mwh": 1.0, "sapma_pct": None, "oneriler": [], "kayitli": False, "hesap_zamani": None, "on_hesap": None, "varsayim_fiyat_saat": 12}
    monkeypatch.setattr(ar, "finansal", lambda t, plant, d, bugun=None: dict(fi))
    metin = ar.rapor("t", dict(SATIR), "2026-10")[0].markdown()
    assert "toplam 1.234,50 net, 12 saat varsayım (senaryo) fiyatıyla (senaryo; artı = alacak)" in metin, "saat sayısı tutarın HEMEN yanında"
    monkeypatch.setattr(ar, "finansal", lambda t, plant, d, bugun=None: {**fi, "varsayim_fiyat_saat": 0})
    assert "toplam 1.234,50 net (senaryo; artı = alacak)" in ar.rapor("t", dict(SATIR), "2026-10")[0].markdown()
    # Excel: sayım kuralı Finansal etki ile aynı (kaynak == «senaryo»); kutu işareti kaynak kodunda
    assert report_service.varsayim_fiyat_saati(pd.DataFrame({"kaynak": ["epias", "senaryo", "epias-kesin", "senaryo"]})) == 2
    assert report_service.varsayim_fiyat_saati(None) == 0 and report_service.varsayim_fiyat_saati(pd.DataFrame({"ptf": [1.0]})) == 0
    import inspect
    k = inspect.getsource(excel)
    assert 'f" · {gelir[\'varsayim_fiyat_saat\']} saat varsayım fiyatı" if gelir.get("varsayim_fiyat_saat") else ""' in k
    assert '"varsayim_fiyat_saat": varsayim_fiyat_saati(fy), "saat": int(len(idx))' in inspect.getsource(report_service._excel_zenginlestir)


def test_d_uretim_notu_gercek_olcum_kaynagindan(servis):
    ar, cagri = servis
    v = ar.veri("t", dict(SATIR), "2026-10")
    assert v["olcum_kaynagi"]["kaynak_kod"] == "scada" and v["notlar"][1] == "Üretim SCADA ölçümüdür (geçerli saatler); EPİAŞ uzlaştırmaya esas sayaç verisi değildir."
    assert v["kaynaklar"][0] == "Üretim: SCADA saatlik ölçümü (geçerli saatler)"                    # SCADA santralında metin bayt bayt eskisi
    cagri["kaynak"] = "epias"
    v = ar.veri("t", dict(SATIR), "2026-10")
    assert v["olcum_kaynagi"]["kaynak_kod"] == "epias" and v["olcum_kaynagi"]["kaynak_ad"] == "EPİAŞ Şeffaflık"
    assert v["notlar"][1] == "Üretim EPİAŞ Şeffaflık gerçekleşen üretim verisidir (kamuya açık; geçerli saatler); tesis ölçümü değildir."
    assert v["kaynaklar"][0].startswith("Üretim: EPİAŞ Şeffaflık gerçekleşen üretim")
    assert "SCADA ölçümüdür" not in " ".join(v["notlar"]) and "SCADA saatlik" not in v["kaynaklar"][0], "EPİAŞ verili santralda «SCADA» yazmaz"
    assert "Üretim EPİAŞ Şeffaflık" in ar.rapor("t", dict(SATIR), "2026-10")[0].markdown()
    # kaynak okunamazsa uydurulmaz
    cagri["kaynak"] = None
    v = ar.veri("t", dict(SATIR), "2026-10")
    assert v["olcum_kaynagi"]["kaynak_kod"] is None and "belirlenemedi" in v["notlar"][1] and "SCADA" not in v["notlar"][1]


# ---------------------------------------------------------------- (e) PDF kitaplığı tek sürüme sabit
def test_e_pdf_kitapligi_tek_surume_sabit():
    import re
    from pathlib import Path

    import tomllib
    kok = Path(__file__).resolve().parents[1]
    kilit = re.search(r"^weasyprint==([0-9.]+)\s*$", (kok / "requirements-lock.txt").read_text(encoding="utf-8"), re.M)
    assert kilit, "kilit dosyasında weasyprint sabit sürümü"
    surum = kilit.group(1)
    bagimliliklar = tomllib.loads((kok / "pyproject.toml").read_text(encoding="utf-8"))["project"]["dependencies"]
    wp = [b for b in bagimliliklar if b.lower().startswith("weasyprint")]
    assert wp == [f"weasyprint=={surum}"], f"pyproject.toml tek sabit sürüm ister (kilit {surum}); aralık (>=) yok: {wp}"
    kanonik = [x for x in (kok / "reporting" / "html" / "gereksinimler.txt").read_text(encoding="utf-8").split() if x.lower().startswith("weasyprint")]
    assert kanonik == [f"weasyprint=={surum}"], kanonik
    # sunucu imajı bağımlılıkları pyproject.toml'dan kurar: ayrı (sabit olmayan) bir weasyprint kurulumu yok
    docker = (kok / "Dockerfile").read_text(encoding="utf-8")
    assert "d['project']['dependencies']" in docker and not re.search(r"pip install[^\n]*weasyprint", docker, re.I)


# ---------------------------------------------------------------- (b) R4, kalan yüzeyler: Mutabakat, dengesizlik, yarının riski, portföy, Genel bakış
def test_r4_kalan_tutar_uclari_izleyiciye_kapali(istemci, monkeypatch):
    import inspect
    uclar = (f"/v1/plants/{PLANT}/mutabakat", f"/v1/plants/{PLANT}/mutabakat/saatlik", f"/v1/plants/{PLANT}/mutabakat/saatlik?fmt=csv",
             f"/v1/plants/{PLANT}/dengesizlik/saatlik", f"/v1/plants/{PLANT}/dengesizlik/saatlik?fmt=csv", f"/v1/plants/{PLANT}/dengesizlik/geri-test",
             f"/v1/plants/{PLANT}/finans/risk", "/v1/portfoy/finansal-etki", f"/v1/portfoyler/{PLANT}/finansal-etki")
    for claims in ({}, {"temsil": "p1"}):
        c = istemci("viewer", **claims)
        for u in uclar:
            r = c.get(u)
            assert r.status_code == 403 and r.json()["detail"] == "finansal tutarlar için Editör ya da Yönetici rolü gerekir", (u, r.status_code, r.text[:80])
    # kapı rotadadır: üretici yardımcıları (ısıtıcının doğrudan çağırdıkları) değişmedi
    for ad in ("mutabakat_ozet", "mutabakat_saatlik", "dengesizlik_saatlik", "dengesizlik_geri_test", "finans_risk", "portfoy_finansal_etki", "portfoyler_finansal_etki"):
        assert "claims=Depends(tl_yetkisi())" in inspect.getsource(getattr(api_main, ad)).split('"""')[0], ad
    # Editör geçer (üretici taklit): mutabakat özeti ve yarının riski
    monkeypatch.setattr(api_main, "_mutabakat_ozet_uret", lambda **k: {"ok": 1})
    monkeypatch.setattr(api_main.yanit_onbellegi, "getir", lambda t, p, anahtar, uret, **k: uret())
    assert istemci("editor").get(f"/v1/plants/{PLANT}/mutabakat").json() == {"ok": 1}
    # yalnız yöneticiye açık gölge rapor zaten kapalıydı (değişmedi)
    assert istemci("viewer").get("/v1/finansal-etki/sorumlu-karsilastirma").status_code == 403


def test_r4_dengesizlik_izleyicide_yalniz_santral_ayari(istemci, monkeypatch):
    from pvquant.services import dengesizlik_service
    hesap = []
    monkeypatch.setattr(dengesizlik_service, "simulasyon", lambda t, plant, gun=90: hesap.append(gun) or {"toplam": {"dengesizlik_tl": 1234.0}, "segment": {"segment": "x"}})
    monkeypatch.setattr(dengesizlik_service, "segment_bilgisi", lambda pj: {"segment": "lisansli_serbest", "dengesizlik_sahibi": "santral", "uevcb": "U-1"})
    monkeypatch.setattr(plant_service, "getir", lambda t, p: {**SATIR, "params_json": {"luy_istisna": True}})
    monkeypatch.setattr(api_main.yanit_onbellegi, "getir", lambda t, p, anahtar, uret, **k: uret())
    r = istemci("viewer").get(f"/v1/plants/{PLANT}/dengesizlik?gun=14")
    assert r.status_code == 200
    g = r.json()
    assert g == {"tl_gizli": True, "neden": "finansal tutarlar için Editör ya da Yönetici rolü gerekir",
                 "segment": {"segment": "lisansli_serbest", "dengesizlik_sahibi": "santral", "uevcb": "U-1"}, "luy_istisna": True}
    assert hesap == [], "izleyicide tutar hesabı KOŞMAZ; Santralim ekranının okuduğu santral ayarı (segment) gelir"
    assert istemci("viewer").get(f"/v1/plants/{PLANT}/dengesizlik?gun=5").status_code == 422           # aralık kuralı aynı
    e = istemci("editor").get(f"/v1/plants/{PLANT}/dengesizlik?gun=14").json()
    assert e["toplam"]["dengesizlik_tl"] == 1234.0 and "tl_gizli" not in e and hesap == [14]


def test_r4_genel_bakis_izleyicide_finans_tutari_yok(istemci, monkeypatch):
    from pvquant.services import genel_bakis_service as gb
    govde = {"santral": {"id": PLANT}, "bugun": {"beklenen_kwh": 1.0}, "yarin": {"program_mwh": 2.0},
             "finans": {"durum": "saglikli", "etiket": "Tahmini hesap hazır", "neden": "son kayıtlı dönem 2026-11, tam hesap", "eylem": "EPİAŞ bildirimini yükleyin", "hesaplanamiyor": None,
                        "son_sonuc": {"donem_kodu": "2026-11", "hesap_zamani": "2026-12-01T03:55", "tutar_tl": 27902687.0, "alacak_tl": 5100000.0, "borc_tl": 231700.0,
                                      "maruziyet": {"aralik_tl": {"p25": 1.0, "p50": 2.0, "p75": 3.0}}},
                        "epias": {"donem": "2026-11", "surum_etiket": "ön", "borc_tl": 9.0, "alacak_tl": 8.0, "net_tl": -1.0, "kalem": 3}, "not_": "Tahmini tutarlar…"}}
    monkeypatch.setattr(api_main.yanit_onbellegi, "getir", lambda t, p, anahtar, uret, **k: govde)      # önbellek roller arasında ORTAK gövdeyi döndürür
    v = istemci("viewer").get(f"/v1/plants/{PLANT}/genel-bakis").json()
    f = v["finans"]
    assert f["tl_gizli"] is True and f["epias"] is None and f["hesaplanamiyor"] == "izleyici rolünde gösterilmez" and f["not_"] == gb.TL_GIZLI_NOTU
    assert f["son_sonuc"] == {"donem_kodu": "2026-11", "hesap_zamani": "2026-12-01T03:55", "tutar_tl": None, "alacak_tl": None, "borc_tl": None, "maruziyet": None}
    assert (f["durum"], f["etiket"], f["eylem"]) == ("saglikli", "Tahmini hesap hazır", "EPİAŞ bildirimini yükleyin"), "durum ve eylem tutar değildir: kalır"
    import json
    assert not any(x in json.dumps(v, ensure_ascii=False) for x in ("27902687", "5100000", "231700")), "yanıtta hiçbir tutar yok"
    assert v["bugun"] == govde["bugun"] and v["yarin"] == govde["yarin"]                                # öteki kartlar aynen
    # ortak gövde DEĞİŞMEDİ: aynı önbellek kaydını okuyan Editör tutarı görür
    assert govde["finans"]["son_sonuc"]["tutar_tl"] == 27902687.0 and "tl_gizli" not in govde["finans"]
    e = istemci("editor").get(f"/v1/plants/{PLANT}/genel-bakis").json()
    assert e["finans"]["son_sonuc"]["tutar_tl"] == 27902687.0 and e["finans"]["epias"]["net_tl"] == -1.0
    # kayıtlı sonuç yoksa «kayıtlı sonuç yok» doğru bilgidir: uydurma neden yazılmaz
    bos = gb.tl_gizle({"finans": {"durum": "veri_bekleniyor", "son_sonuc": None, "epias": None, "hesaplanamiyor": "kayıtlı finansal sonuç yok"}})
    assert bos["finans"]["son_sonuc"] is None and bos["finans"]["hesaplanamiyor"] == "kayıtlı finansal sonuç yok" and bos["finans"]["tl_gizli"] is True
    assert gb.tl_gizle({"yarin": {}}) == {"yarin": {}}


# ---------------------------------------------------------------- Duet şartları (29.12.2026): D-1, R4-2
def test_d1_donem_raporunda_sabit_scada_satiri_kalmaz(servis, monkeypatch):
    """Duet D-1: uzlaştırma notu ve rapor künyesi de gerçek ölçüm kaynağından. EPİAŞ Şeffaflık verili santralda aynı raporda «tesis ölçümü
    değildir» ile «santral SCADA'sı» / «SCADA tabanlı doğruluk karnesi» birlikte yazılmaz; SCADA santralında iki metin bayt bayt eskisidir."""
    from pvquant.services import kaynak_service as ks
    ar, cagri = servis
    monkeypatch.setattr(ks, "kullanilan_kaynaklar", lambda: ["ecmwf", "epias"])
    satir = {"kalem": "Enerji dengesizlik tutarı", "pvquant_alacak_tl": 10.0, "pvquant_borc_tl": 4.0, "epias_alacak_tl": None, "epias_borc_tl": None}
    monkeypatch.setattr(ar, "uzlastirma", lambda t, plant, d: {"satirlar": [satir], "nedenler": ["sayaç yok"], "guvenilirlik": "kısmi", "bildirim": None})
    tum = lambda r: r.markdown() + ar.html(r)   # noqa: E731 — gövde + künye, iki biçimde

    r, v = ar.rapor("t", dict(SATIR), "2026-10")                                                    # SCADA santralı: eski metin aynen
    assert v["olcum_kaynagi"]["kaynak_kod"] == "scada"
    assert " Bu bölümdeki yeniden hesap, SCADA tabanlı doğruluk karnesiyle aynı veri değildir; uzlaştırma EPİAŞ sayacına (UEVM) dayanır." in r.markdown()
    assert " · Gerçekleşme: santral SCADA'sı · Fizik modeli: pvlib." in r.kunye and r.kunye.endswith(f" Üretim zamanı {v['uretim_zamani']}.")

    cagri["kaynak"] = "epias"                                                                       # EPİAŞ Şeffaflık verili santral
    r, v = ar.rapor("t", dict(SATIR), "2026-10")
    metin = tum(r)
    assert v["olcum_kaynagi"]["kaynak_kod"] == "epias" and "tesis ölçümü değildir" in metin
    assert "SCADA" not in metin, "EPİAŞ verili santralın dönem raporunda hiçbir yerde «SCADA» yazmaz"
    assert " Bu bölümdeki yeniden hesap, EPİAŞ Şeffaflık verisine dayanan doğruluk karnesiyle aynı veri değildir; uzlaştırma EPİAŞ sayacına (UEVM) dayanır." in r.markdown()
    assert " · Gerçekleşme: EPİAŞ Şeffaflık gerçekleşen üretim verisi · Fizik modeli: pvlib." in r.kunye

    cagri["kaynak"] = None                                                                          # kaynak okunamadı: uydurulmaz
    r, v = ar.rapor("t", dict(SATIR), "2026-10")
    assert v["olcum_kaynagi"]["kaynak_kod"] is None and "SCADA" not in tum(r)
    assert "ölçüme dayanan doğruluk karnesiyle aynı veri değildir" in r.markdown() and " · Gerçekleşme: ölçüm (kaynak belirlenemedi) · " in r.kunye

    monkeypatch.setattr(ar, "gunluk", lambda t, plant, bas, bit: _gunluk_df((bas.year, bas.month), olculu=False))   # dönemde ölçüm yok
    cagri["kaynak"] = "scada"
    r, v = ar.rapor("t", dict(SATIR), "2026-10")
    assert v["olcum_kaynagi"]["kaynak_kod"] == "yok" and " · Gerçekleşme: dönemde geçerli ölçüm yok · " in r.kunye and "santral SCADA'sı" not in r.kunye

    # künye satırı: öteki şablon raporların çağrısı (parametresiz) bayt bayt eskisi; dönem raporu kaynağı kendisi verir
    assert " · Gerçekleşme: santral SCADA'sı · Fizik modeli: pvlib." in ks.rapor_kunye_satiri()
    assert ks.rapor_kunye_satiri("X verisi") == ks.rapor_kunye_satiri().replace("santral SCADA'sı", "X verisi")
    import inspect
    k = inspect.getsource(ar.rapor)
    assert "SCADA tabanlı doğruluk karnesi" not in k and "rapor_kunye_satiri(kunye_gerceklesme(" in k and "karne_ayrim_notu(" in k


def test_r4_2_pasif_kullanici_adresi_tl_li_govde_almaz(servis, monkeypatch):
    """Duet R4-2: pasife alınmış Editör / Yönetici adresi alıcı listesinde kalsa da TL'li gövdeyi almaz. Ekip listesi ucunun yanıtı değişmez."""
    from contextlib import contextmanager
    from types import SimpleNamespace as S

    from pvquant.services import alarm_service
    ar, _ = servis
    satirlar = [S(id=1, email="aktif-editor@firma.com", role="editor", aktif=True), S(id=2, email="pasif-yonetici@firma.com", role="admin", aktif=False),
                S(id=3, email="bos-editor@firma.com", role="editor", aktif=None), S(id=4, email="izleyici@firma.com", role="viewer", aktif=True)]
    sorgu = []

    @contextmanager
    def _oturum(tenant_id):
        yield S(execute=lambda sql, p: sorgu.append((str(sql), p)) or S(fetchall=lambda: list(satirlar)))
    monkeypatch.setattr(alarm_service, "tenant_baglami", _oturum)

    hepsi = alarm_service.kullanicilar("t")                                                          # ekip / atama listesi: eskisi gibi herkes, aynı alanlar
    assert [u["email"] for u in hepsi] == [x.email for x in satirlar] and all(set(u) == {"id", "email", "rol"} for u in hepsi)
    aktif = alarm_service.kullanicilar("t", yalniz_aktif=True)
    assert [u["email"] for u in aktif] == ["aktif-editor@firma.com", "izleyici@firma.com"], "pasif ve durumu boş kullanıcı listede yok"
    assert "aktif" in sorgu[0][0] and "tenant_id=:t" in sorgu[0][0] and sorgu[0][1] == {"t": "t"}

    kime = ["aktif-editor@firma.com", "pasif-yonetici@firma.com", "bos-editor@firma.com", "izleyici@firma.com", "dis@danisman.com"]
    assert ar.tl_alicilari("t", kime) == (["aktif-editor@firma.com"], ["pasif-yonetici@firma.com", "bos-editor@firma.com", "izleyici@firma.com", "dis@danisman.com"])
