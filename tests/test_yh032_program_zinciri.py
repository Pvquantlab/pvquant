"""YH-032 (29.12.2026): program zinciri iki sayfada tek kaynaktan; bildirim saati geçince eylem gün içi revizyona yönlenir.

Kararlar (ürün sahibi): [b] «Program dosyası» adımı «dosya indirildi (sürüm N)» demektir, sağlık hükmü DEĞİŞMEZ; [a] 15:30 sonrası yalnız
eylem cümlesi değişir, düzey «Kritik» kalır. Genel bakışın «Yarın programı» sayısı KGÜP önizlemesiyle aynı gövdeden gelir. Veritabanı gerekmez.
"""
import datetime as dt
import inspect
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from apps.api import main as api_main
from apps.api.deps import gecerli_kullanici
from pvquant.services import durum_sozlugu as ds
from pvquant.services import genel_bakis_service as gb
from pvquant.services import kgup_service, revizyon_service

KOSU = "2026-12-28T10:00:00+00:00"
PENCERELER = ("erken", "pencere_acik", "gecikti")


def _kg(surum=None, bildirilen=None, pencere="erken", yukumlu=True, kosu=KOSU):
    return ds.kgup_durumu(yukumlu, kosu, surum, bildirilen, {"durum": pencere})


def test_hazirlik_adimi_dosya_indirildi_der_durum_kodlari_degismez():
    # sözcük: «üretildi / üretilmedi» yok — adım dosyanın İNDİRİLDİĞİNİ söyler
    for p in PENCERELER:
        a = _kg(pencere=p)["adimlar"]["hazirlik"]
        assert a["neden"] == "program dosyası henüz indirilmedi" and "üretil" not in a["neden"]
        assert _kg(surum=3, pencere=p)["adimlar"]["hazirlik"]["neden"] == "dosya indirildi (sürüm 3)"
        assert _kg(surum=3, pencere=p)["adimlar"]["hazirlik"]["surum"] == 3
    # karar [b] + [a]: durum kodları ve hüküm YH-032 öncesiyle aynı (tablo elle yazıldı; düzey değişirse bu test kırılır)
    beklenen = {  # (sürüm, beyan, pencere) → (hazırlık, bildirim, genel)
        (None, None, "erken"): ("veri_bekleniyor", "veri_bekleniyor", "veri_bekleniyor"),
        (None, None, "pencere_acik"): ("veri_bekleniyor", "veri_bekleniyor", "veri_bekleniyor"),
        (None, None, "gecikti"): ("dikkat", "kritik", "kritik"),
        (2, None, "erken"): ("saglikli", "veri_bekleniyor", "veri_bekleniyor"),
        (2, None, "gecikti"): ("saglikli", "kritik", "kritik"),
        (2, KOSU, "gecikti"): ("saglikli", "saglikli", "saglikli"),
        (None, KOSU, "gecikti"): ("dikkat", "saglikli", "dikkat"),
    }
    for (surum, beyan, p), (h, b, genel) in beklenen.items():
        k = _kg(surum=surum, bildirilen=beyan, pencere=p)
        assert (k["adimlar"]["hazirlik"]["durum"], k["adimlar"]["bildirim"]["durum"], k["durum"]) == (h, b, genel), (surum, beyan, p)
        assert k["adimlar"]["kabul"]["durum"] == "dogrulanamadi"


def test_eylem_bildirim_saati_gecince_gun_ici_revizyona_yonlendirir():
    z = lambda **k: gb.program_zinciri({"boyutlar": {"kgup": _kg(**k)}})  # noqa: E731
    # saat geçmeden: dosya indirilmemişse «indirin» (eski «üretin» yok); indirilmiş, pencere açık ve beyan yoksa «beyanı yükleyin»
    assert z(pencere="erken")[1] == gb.EYLEM_INDIR == "KGÜP sayfasından program dosyasını indirin"
    assert z(pencere="pencere_acik")[1] == gb.EYLEM_INDIR
    assert z(surum=2, pencere="erken")[1] is None                     # pencere açılmadan beyan istenmez
    assert z(surum=2, pencere="pencere_acik")[1] == gb.EYLEM_BEYAN
    # saat geçtikten sonra: «üretin / indirin» DENMEZ; tek cümle gün içi revizyona yönlendirir. Düzey Kritik kalır.
    for surum in (None, 2):
        kg, eylem = z(surum=surum, pencere="gecikti")
        assert eylem == gb.EYLEM_SAAT_GECTI and "gün içi revizyon" in eylem and "üretin" not in eylem and "indirin" not in eylem
        assert kg["durum"] == "kritik"
    # #171-2: beyan ZATEN yüklü, yalnız dosya indirilmemiş → «beyan olarak yükleyin» DENMEZ; kalan iş kıyas için indirmedir. Hüküm «Dikkat» kalır.
    kg, eylem = z(surum=None, bildirilen=KOSU, pencere="gecikti")
    assert eylem == gb.EYLEM_KIYAS_ICIN_INDIR == "bildirim beyanı yüklü; öneriyle saat saat kıyas için KGÜP sayfasından program dosyasını indirin"
    assert "yükleyin" not in eylem and "gün içi revizyon" not in eylem
    assert kg["durum"] == "dikkat" and kg["adimlar"]["bildirim"]["durum"] == "saglikli" and kg["adimlar"]["hazirlik"]["durum"] == "dikkat"
    assert z(surum=2, bildirilen=KOSU, pencere="gecikti")[1] is None                         # ikisi de tamam: eylem yok
    # öncelik: segment ve tahmin eksikleri saatten önce gelir; yükümlülük yoksa eylem yok
    assert z(kosu=None, pencere="gecikti")[1] == gb.EYLEM_TAHMIN
    assert gb.program_zinciri({"boyutlar": {"kgup": ds.kgup_durumu(None, None, None, None, {"durum": "gecikti"})}})[1] == gb.EYLEM_SEGMENT
    assert gb.program_zinciri({"boyutlar": {"kgup": ds.kgup_durumu(False, None, None, None, {"durum": "gecikti"})}})[1] is None
    assert gb.program_zinciri(None)[0]["adimlar"] is None             # sağlık verisi yoksa: segment bilinmiyor
    # beyan sağlıklıysa kart kopyasında sözcük «Müşteri beyanı var»; paylaşılan sözlük sonucu değişmez
    ortak = _kg(surum=2, bildirilen=KOSU)
    kg, _ = gb.program_zinciri({"boyutlar": {"kgup": ortak}})
    assert kg["adimlar"]["bildirim"]["etiket"] == gb.BEYAN_ETIKET and ortak["adimlar"]["bildirim"]["etiket"] != gb.BEYAN_ETIKET


def test_yarin_karti_program_toplami_kgup_onizlemesinin_govdesinden():
    yarin = dt.date(2026, 12, 29); tz = ZoneInfo("Europe/Istanbul"); simdi = dt.datetime(2026, 12, 28, 9, tzinfo=dt.timezone.utc)
    hs = {"boyutlar": {"kgup": _kg(surum=2)}}
    onizleme = {"gun": "2026-12-29", "kantil": "p50", "toplam_mwh": 280.9123, "kosu": {"run_at": KOSU}}
    y = gb._yarin_karti(None, yarin, tz, hs, simdi, {}, onizleme)
    assert y["program_mwh"] == 280.912 and y["program_kosu"] == KOSU and y["beklenen_kwh"] is None    # tahmin tablosu yoksa da program sayısı yazılır
    assert y["eylem"] is None and y["program"]["adimlar"]["hazirlik"]["neden"] == "dosya indirildi (sürüm 2)"
    # önizleme yok / başka gün / toplam yok → None (sayı uydurulmaz; Genel bakış «yarın beklenen»e döner)
    for o in (None, {}, {**onizleme, "gun": "2026-12-30"}, {**onizleme, "toplam_mwh": None}):
        k = gb._yarin_karti(None, yarin, tz, hs, simdi, {}, o)
        assert k["program_mwh"] is None and k["program_kosu"] is None
    # program yükümlüsü olmayan santralde program sayısı yazılmaz (önizleme gelse de)
    hs_yok = {"boyutlar": {"kgup": ds.kgup_durumu(False, None, None, None, {"durum": "erken"})}}
    assert gb._yarin_karti(None, yarin, tz, hs_yok, simdi, {}, onizleme)["program_mwh"] is None
    assert gb._yarin_karti(None, yarin, tz, hs, simdi, {})["program_mwh"] is None                       # eski çağrı (önizlemesiz) aynen çalışır


def test_onizleme_notu_ve_revizyon_kaynak_kodu():
    assert kgup_service.PROGRAM_HAZIR_NOTU.startswith("Program hazır; dosya indirildiğinde sürüm olarak kaydedilir.")
    assert "üretildi" not in kgup_service.PROGRAM_HAZIR_NOTU and "teslim edilmiş sayılmaz" in kgup_service.PROGRAM_HAZIR_NOTU
    assert '"bildirim": PROGRAM_HAZIR_NOTU}' in inspect.getsource(kgup_service.uret)
    k = revizyon_service.program_kaynak_kodu
    assert [k("bildirilen dosya (sürüm 1)"), k("indirilen öneri (sürüm 2)"), k("15:30 öncesi tahmin (P50)"), k(None), k(""), k("başka")] == ["bildirilen", "indirilen", "tahmin", None, None, None]
    # etiketler `_program_bugun` ile aynı yerden doğar: üç etiketin üçü de koda çevrilir
    kaynak = inspect.getsource(revizyon_service._program_bugun)
    assert '("musteri", "bildirilen dosya"), ("pvquant", "indirilen öneri")' in kaynak and 'return s, "15:30 öncesi tahmin (P50)"' in kaynak
    assert inspect.getsource(revizyon_service.oner).count('"program_kaynak_kodu"') == 4      # dört dönüşün dördü de kodu taşır


@pytest.fixture()
def istemci(monkeypatch):
    from pvquant.services import genel_bakis_service, plant_service, yanit_isitici
    cagri = {"ozet": []}
    monkeypatch.setattr(plant_service, "getir", lambda t, p: {"id": p, "name": "GES", "capacity_kwp": 1000.0, "ac_limit_kw": None, "params_json": {}})
    monkeypatch.setattr(yanit_isitici, "gunler", lambda: {"bugun": "2026-12-28", "yarin": "2026-12-29"})
    monkeypatch.setattr(api_main.yanit_onbellegi, "getir", lambda t, p, anahtar, uret, ttl_sn=None, bayat_olur=True: uret())      # önbelleksiz: üretici her istekte
    monkeypatch.setattr(genel_bakis_service, "ozet", lambda t, plant, simdi=None, program_onizleme=None: cagri["ozet"].append(program_onizleme) or
                        {"yarin": {"program_mwh": (program_onizleme or {}).get("toplam_mwh")}})
    api_main.app.dependency_overrides[gecerli_kullanici] = lambda: {"sub": "u1", "tenant_id": "t", "role": "viewer", "exp": 0}
    yield TestClient(api_main.app), cagri, monkeypatch
    api_main.app.dependency_overrides.pop(gecerli_kullanici, None)


def test_iki_uc_ayni_govde_ayni_mwh(istemci):
    c, cagri, mp = istemci
    govde = {"gun": "2026-12-29", "kantil": "p50", "toplam_mwh": 280.9, "kosu": {"run_at": KOSU}, "satirlar": [], "eak": None}
    istekler = []
    mp.setattr(api_main, "_kgup_dosyasi_uret", lambda plant_id, gun, kantil, fmt, claims: istekler.append((gun, kantil, fmt)) or dict(govde))
    k = c.get("/v1/plants/p1/kgup?fmt=json").json()
    g = c.get("/v1/plants/p1/genel-bakis").json()
    assert k["toplam_mwh"] == g["yarin"]["program_mwh"] == 280.9                       # iki sayfa aynı anda aynı MWh
    assert istekler == [("2026-12-29", "p50", "json"), ("2026-12-29", "p50", "json")]  # aynı gün, aynı seviye, aynı üretici
    assert cagri["ozet"][-1]["toplam_mwh"] == 280.9 and "teslim" in k and "teslim" not in cagri["ozet"][-1]
    # aynı önbellek anahtarı: iki uç tek yardımcıdan okur
    assert inspect.getsource(api_main.kgup_dosyasi).count("_kgup_onizleme_govdesi(") == 1
    assert '_kgup_onizleme_govdesi(plant_id, _isitici.gunler()["yarin"], "p50", claims, bayat_olur=False)' in inspect.getsource(api_main._genel_bakis_uret)


def test_program_yoksa_genel_bakis_dusmez(istemci):
    from fastapi import HTTPException
    c, cagri, mp = istemci

    def _yok(plant_id, gun, kantil, fmt, claims):
        raise HTTPException(409, "bu gün için teslim penceresi öncesinde verilmiş koşu yok")
    mp.setattr(api_main, "_kgup_dosyasi_uret", _yok)
    assert c.get("/v1/plants/p1/kgup?fmt=json").status_code == 409                    # KGÜP ucu eskisi gibi nedeni söyler
    g = c.get("/v1/plants/p1/genel-bakis")
    assert g.status_code == 200 and g.json()["yarin"]["program_mwh"] is None and cagri["ozet"][-1] is None


@pytest.fixture()
def onbellekli(monkeypatch, tmp_path):
    """Önbellek AÇIK (bellek + dosya katmanı), damga test içinde değiştirilebilir; KGÜP üreticisi o anki «toplam»ı döndürür."""
    from pvquant.services import (
        damga_service,
        genel_bakis_service,
        plant_service,
        yanit_isitici,
        yanit_onbellegi,
    )
    monkeypatch.setenv("PVQ_YANIT_ONBELLEK", "1")
    monkeypatch.setenv("PVQ_YANIT_ONBELLEK_DIZIN", str(tmp_path))
    yanit_onbellegi.temizle(); yanit_isitici._SON_ETAG.clear()
    durum = {"damga": {"son_kosu": "2026-12-28T10:00:00"}, "toplam": 100.0, "kgup_uretim": 0}
    monkeypatch.setattr(damga_service, "hesapla", lambda t, p: dict(durum["damga"]))
    monkeypatch.setattr(plant_service, "getir", lambda t, p: {"id": p, "name": "GES", "capacity_kwp": 1000.0, "ac_limit_kw": None, "params_json": {}})
    monkeypatch.setattr(yanit_isitici, "gunler", lambda: {"bugun": "2026-12-28", "yarin": "2026-12-29"})
    monkeypatch.setattr(genel_bakis_service, "ozet", lambda t, plant, simdi=None, program_onizleme=None: {"yarin": {"program_mwh": (program_onizleme or {}).get("toplam_mwh")}})

    def _kgup(plant_id, gun, kantil, fmt, claims):
        durum["kgup_uretim"] += 1
        return {"gun": gun, "kantil": kantil, "toplam_mwh": durum["toplam"], "kosu": {"run_at": KOSU}, "satirlar": [], "eak": None}
    monkeypatch.setattr(api_main, "_kgup_dosyasi_uret", _kgup)
    kayit = {}
    monkeypatch.setattr(yanit_isitici, "baslat", lambda k, *a, **kw: kayit.update(k))     # main.py'nin GERÇEK ısıtıcı kaydı (sıra dâhil)
    api_main._yanit_isiticisini_baslat()
    api_main.app.dependency_overrides[gecerli_kullanici] = lambda: {"sub": "u1", "tenant_id": "t", "role": "viewer", "exp": 0}

    def _degistir(toplam):
        durum["toplam"] = toplam; durum["damga"] = {"son_kosu": f"yeni-{toplam}"}; yanit_onbellegi._DAMGA.clear()
    yield TestClient(api_main.app), kayit, durum, _degistir
    api_main.app.dependency_overrides.pop(gecerli_kullanici, None)
    yanit_onbellegi.ucustakileri_bekle(); yanit_onbellegi.temizle(); yanit_isitici._SON_ETAG.clear()


def test_onbellek_acikken_damga_degisimi_ve_isitici_turu_sonrasi_iki_uc_ayni_yeni_mwh(onbellekli):
    """#171-1: damga değişince Genel bakış gövdesine ESKİ program toplamı yazılıp yeni damgayla 15 dk saklanmaz."""
    from pvquant.services import yanit_isitici, yanit_onbellegi
    c, kayit, durum, degistir = onbellekli
    anahtarlar = list(kayit)
    kg, gbk = "kgup?gun={yarin}&kantil=p50&fmt=json", "genel-bakis"
    assert anahtarlar.index(kg) < anahtarlar.index(gbk), "ısıtıcı KGÜP önizlemesini genel-bakis'ten ÖNCE ısıtır"
    isit = lambda: yanit_isitici.tur({k: v for k, v in kayit.items() if k in (kg, gbk)}, [("t", "p1")])   # noqa: E731 — sıra main.py'deki sıradır
    iki = lambda: (c.get("/v1/plants/p1/kgup?fmt=json").json()["toplam_mwh"], c.get("/v1/plants/p1/genel-bakis").json()["yarin"]["program_mwh"])   # noqa: E731

    assert isit()["isitilan"] == 2 and iki() == (100.0, 100.0) and durum["kgup_uretim"] == 1      # ilk tur: tek üretim, iki uç aynı gövde
    # damga değişti (yeni koşu) + ısıtıcı turu → iki uç AYNI YENİ toplamı döner; eski 100 hiçbir yerde kalmaz
    degistir(200.0)
    assert isit()["isitilan"] == 2
    assert iki() == (200.0, 200.0)
    yanit_onbellegi.ucustakileri_bekle()
    assert iki() == (200.0, 200.0) and durum["kgup_uretim"] == 2                                   # yeni damgada da tek üretim; arka plan kuyruğu dolmadı


def test_onbellek_acikken_isitici_olmadan_da_genel_bakisin_ic_okumasi_taze(onbellekli):
    """#171-1: ısıtıcı devrede değilken de (ya da ters sırada) Genel bakışın yeniden üretimi KGÜP gövdesini «son bilinen»den almaz."""
    from pvquant.services import yanit_onbellegi
    c, _kayit, _durum, degistir = onbellekli
    gb_al = lambda: c.get("/v1/plants/p1/genel-bakis").json()["yarin"]["program_mwh"]   # noqa: E731
    assert gb_al() == 100.0 and c.get("/v1/plants/p1/kgup?fmt=json").json()["toplam_mwh"] == 100.0
    degistir(300.0)
    ilk = gb_al()                                   # bayat-önce: ziyaretçi son bilineni (100) anında alabilir; taze üretim arka planda
    assert ilk in (100.0, 300.0)
    yanit_onbellegi.ucustakileri_bekle()
    assert gb_al() == 300.0, "yeni damga altında saklanan Genel bakış gövdesi yeni toplamı taşır (eski 100 değil)"
    assert c.get("/v1/plants/p1/kgup?fmt=json").json()["toplam_mwh"] == 300.0     # iç okuma KGÜP anahtarını da yeni damgayla üretti: isabet
    # iç okuma taze: bayat_olur=False açıkça geçer; KGÜP ucunun kendi okuması bayat-önce kalır
    kaynak = inspect.getsource(api_main)
    assert '_kgup_onizleme_govdesi(plant_id, _isitici.gunler()["yarin"], "p50", claims, bayat_olur=False)' in kaynak
    assert "govde = _kgup_onizleme_govdesi(plant_id, g, kantil, claims)\n" in inspect.getsource(api_main.kgup_dosyasi)

