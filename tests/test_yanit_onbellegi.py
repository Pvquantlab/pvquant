"""16.11.2026 gezinme hızı — yanıt önbelleği: isabet/ıska, damga ile geçersizleşme, kiracı yalıtımı, varsayılan kapalı, uç sarmalı."""
import re

import pytest
from fastapi.testclient import TestClient

import apps.api.main as api_main
from apps.api.deps import gecerli_kullanici
from pvquant.services import damga_service, plant_service, saglik_service, yanit_onbellegi

PLANT = "33333333-3333-3333-3333-333333333333"


@pytest.fixture()
def etkin(monkeypatch, tmp_path):
    monkeypatch.setenv("PVQ_YANIT_ONBELLEK", "1")
    monkeypatch.setenv("PVQ_YANIT_ONBELLEK_DIZIN", str(tmp_path))
    yanit_onbellegi.temizle()
    damga = {"son_scada": "2026-11-16T00:00:00"}
    monkeypatch.setattr(damga_service, "hesapla", lambda t, p: dict(damga))
    yield damga
    yanit_onbellegi.temizle()


def test_isabet_iska_kiraci_ve_damga(etkin):
    say = {"n": 0}
    def uret():
        say["n"] += 1
        return {"n": say["n"]}
    assert yanit_onbellegi.getir("t", PLANT, "x", uret) == {"n": 1}
    assert yanit_onbellegi.getir("t", PLANT, "x", uret) == {"n": 1}            # isabet: üretici koşmadı
    assert yanit_onbellegi.getir("t", PLANT, "x?gun=30", uret) == {"n": 2}     # başka parametre → ayrı kayıt
    assert yanit_onbellegi.getir("t2", PLANT, "x", uret) == {"n": 3}           # başka kiracı, aynı santral kimliği → paylaşılmaz
    etkin["son_scada"] = "2026-11-17T00:00:00"
    yanit_onbellegi._DAMGA.clear()  # veri değişti (damga)
    assert yanit_onbellegi.getir("t", PLANT, "x", uret) == {"n": 1}            # 18.11 bayat-önce: son bilinen anında, taze arka planda
    yanit_onbellegi.ucustakileri_bekle()
    assert yanit_onbellegi.getir("t", PLANT, "x", uret) == {"n": 4}            # taze (arka planda üretildi), bellekten
    assert yanit_onbellegi.SAYAC["isabet"] == 2 and yanit_onbellegi.SAYAC["iska"] == 4 and yanit_onbellegi.SAYAC["bayat"] == 1


def test_dosya_katmani_isciler_arasi(etkin):
    """16.11 canlı dersi: 4 uvicorn işçisi = 4 süreç. Süreç içi bellek boşalsa da (başka işçi) dosyadan isabet; datetime/numpy
    değerler HTTP yanıtıyla aynı JSON biçimine çevrilmiş olarak saklanır."""
    import datetime as dt
    import os
    say = {"n": 0}
    def uret():
        say["n"] += 1
        return {"n": say["n"], "zaman": dt.datetime(2026, 11, 16, 20, 0), "liste": [1.5, None]}
    ilk = yanit_onbellegi.getir("t", PLANT, "x", uret)
    assert ilk == {"n": 1, "zaman": "2026-11-16T20:00:00", "liste": [1.5, None]}   # jsonable_encoder: datetime → ISO
    assert len([a for a in os.listdir(os.environ["PVQ_YANIT_ONBELLEK_DIZIN"]) if a.endswith(".json")]) == 2   # 18.11: etag'li dosya + «son bilinen»
    yanit_onbellegi._KAYIT.clear()                                                   # «başka işçi»: süreç belleği boş
    assert yanit_onbellegi.getir("t", PLANT, "x", uret) == ilk and say["n"] == 1    # dosyadan isabet, üretici koşmadı
    assert yanit_onbellegi.SAYAC["dosya_isabet"] == 1
    yanit_onbellegi._KAYIT.clear()
    assert yanit_onbellegi.getir("t2", PLANT, "x", uret)["n"] == 2                  # başka kiracı: dosya da paylaşılmaz


def test_dosya_dizini_yazilamazsa_surec_ici_katman(etkin, monkeypatch):
    monkeypatch.setenv("PVQ_YANIT_ONBELLEK_DIZIN", "/nonexistent/pvq-yanit-yok")
    say = {"n": 0}
    def uret():
        say["n"] += 1
        return say["n"]
    assert yanit_onbellegi.getir("t", PLANT, "x", uret) == 1 and yanit_onbellegi.getir("t", PLANT, "x", uret) == 1
    yanit_onbellegi._KAYIT.clear()
    assert yanit_onbellegi.getir("t", PLANT, "x", uret) == 2                        # dosya yok → yeniden üretildi


def test_varsayilan_kapali_ve_damgasiz_onbelleksiz(monkeypatch, tmp_path):
    monkeypatch.setenv("PVQ_YANIT_ONBELLEK_DIZIN", str(tmp_path))
    monkeypatch.delenv("PVQ_YANIT_ONBELLEK", raising=False)
    yanit_onbellegi.temizle()
    say = {"n": 0}
    def uret():
        say["n"] += 1
        return say["n"]
    assert [yanit_onbellegi.getir("t", PLANT, "x", uret) for _ in range(2)] == [1, 2]
    monkeypatch.setenv("PVQ_YANIT_ONBELLEK", "1")
    def patlar(t, p): raise RuntimeError("DB yok")
    monkeypatch.setattr(damga_service, "hesapla", patlar)
    assert [yanit_onbellegi.getir("t", PLANT, "x", uret) for _ in range(2)] == [3, 4]   # damga okunamadı → her çağrı üretir
    def hata(): raise ValueError("üretici düştü")
    with pytest.raises(ValueError):
        yanit_onbellegi.getir("t", PLANT, "y", hata)


def test_saglik_ucu_tek_hesap_ve_sure_basligi(etkin, monkeypatch):
    api_main.app.dependency_overrides[gecerli_kullanici] = lambda: {"sub": "u", "tenant_id": "t", "role": "viewer", "exp": 0}
    monkeypatch.setattr(plant_service, "getir", lambda t, p: {"id": PLANT, "capacity_kwp": 1000.0})
    say = {"n": 0}
    def sahte(t, st, gun=800):
        say["n"] += 1
        return {"gun": gun, "hesap": say["n"]}
    monkeypatch.setattr(saglik_service, "saglik", sahte)
    try:
        c = TestClient(api_main.app)
        r1 = c.get(f"/v1/plants/{PLANT}/saglik")
        r2 = c.get(f"/v1/plants/{PLANT}/saglik")
        r3 = c.get(f"/v1/plants/{PLANT}/saglik?gun=400")
        assert r1.status_code == 200 and r1.json() == r2.json() == {"gun": 800, "hesap": 1}
        assert r3.json() == {"gun": 400, "hesap": 2}
        assert re.fullmatch(r"\d+", r1.headers["x-sure-ms"])
    finally:
        api_main.app.dependency_overrides.clear()


def test_sarilan_uclar_kaynakta():
    from pathlib import Path
    kaynak = Path(api_main.__file__).read_text(encoding="utf-8")
    for uc in ["summary", "genel-bakis", "saglik", "dengesizlik", "backtest", "hijyen", "guvenilirlik", "hata-dagilimi", "saat-profili", "skill", "monthly",
               "p-degerleri", "kullanilabilirlik", "dogrulama/bagimsiz", "performans", "saat-ay-matrisi", "gunes-yolu", "kayip-ayrisimi",   # canlı ölçüm (16.11, Karapınar): 0,3–2,8 s
               "finansal-etki", "finansal-etki/senaryo", "mutabakat", "mutabakat/saatlik", "kgup", "kgup/revizyon",   # piyasa/finans: finansal-etki 6,1 s, mutabakat 1,1 s
               "sayac",   # operasyon: sayac 0,3 s (pandas), TTL 5 dk
               "kayma", "kalibrasyon"]:   # 18.11 gezinme Parti B #5: Kalibrasyon — kayma 460–600 ms (Open-Meteo), kalibrasyon 404 önbelleğe girmez
        assert (f'plant_id, f"{uc}' in kaynak or f'plant_id, "{uc}"' in kaynak) and f'@app.get("/v1/plants/{{plant_id}}/{uc}")' in kaynak, uc
    assert kaynak.count("yanit_onbellegi.getir(") == 32   # F2 (02.12): + finans/risk (damga + 30 dk);  17.11 Santralim: + forecast, pr, runs, kirlenme; 18.11 Parti B: + kayma, kalibrasyon
    assert kaynak.count("ttl_sn=300") == 11   # Faz 3 tur 2 (04.12): + portfoy/program (kesim saate bağlı);   # 18.11 Parti B: + portfoy, portfoy/tahmin (kiraci); sayac («bugün» geri sayımı) + 17.11 Santralim: forecast, pr, runs (koşu damgasına bağlı, 5 dk) + 17.11 KGUP: revizyon girdisi + 18.11 portfoy: tahmin, risk, revizyon-hazir
    assert kaynak.count("yanit_onbellegi.getir_portfoy(") == 11   # Faz 3 tur 2 (04.12): + genel, program, netlesme, uyelik, dis/portfoy/finansal-etki (görünürlük sınıfı anahtarda);   # 18.11 DSG/portfoy: tahmin, sapma, risk, dsg, revizyon-hazir, finansal-etki (portfoy damgasi)
    # 18.11 gezinme Parti B #3: Portföy (GENEL BAKIŞ) beş ucu kiracı damgasıyla; gün anahtarda (bugün/yarın beklenen, pencere, varsayılan ay)
    assert kaynak.count("yanit_onbellegi.getir_kiraci(") == 5
    for uc in ('f"portfoy?bugun={_pf_gun(None)}"', 'f"portfoy/tahmin?gun={gun}&bugun={_pf_gun(None)}"', 'f"portfoy/dsg?gun={gun}&anahtar={anahtar}&grup={grup}&bugun={_pf_gun(None)}"',
               'f"portfoy/kupst?gun={gun}&anahtar={anahtar}&bugun={_pf_gun(None)}"', 'f"portfoy/finansal-etki?donem={donem}&uretim={ur}&bugun={_pf_gun(None)}"'):
        assert uc in kaynak, uc
    assert 'f"kayma?gun={gun}&bugun={_pf_gun(None)}"' in kaynak and 'plant_id, "kalibrasyon", lambda: _kalibrasyon_uret(' in kaynak
    for uc in ("portfoy/tahmin?gun={gun}&kural={kural}&bugun={_pf_gun(bugun)}", "portfoy/sapma?donem={donem}&uretim={ur}&bugun={_pf_gun(bugun)}", "portfoy/risk?gun={gun}&kural={kural}&bugun={_pf_gun(bugun)}",
               "portfoy/dsg?donem={donem}&uretim={ur}&anahtar={anahtar}&bugun={_pf_gun(bugun)}", "portfoy/revizyon-hazir?hedef={hedef}&bugun=", "portfoy/finansal-etki?donem={donem}&uretim={ur}&bugun={_pf_gun(bugun)}"):
        assert f'f"{uc}' in kaynak, uc
    assert 'return {k: v for k, v in d.items() if k != "saatlik"} if ozet else d' in kaynak   # ozet=1: 744 satirlik saatlik liste yanita girmez
    assert kaynak.count("if taze:") == 4   # F2 (02.12): + finans/risk taze yolu;   # bağımsız doğrulama ve finansal etki + 18.11 portfoy finansal etkisi: taze=1 önbelleğe girmez
    assert kaynak.count('if fmt != "json":') == 2   # kgup CSV eki (arşive yazar) ve mutabakat/saatlik CSV indirme önbelleğe girmez
    assert kaynak.count("ttl_sn=60)") == 0   # 17.11 KGUP hiz turu: zamana bagli alanlar sarmaldan ayrildi (kgup: teslim her istekte; revizyon: girdi onbellekte, pencere her istekte) -> kisa TTL kalmadi
    assert kaynak.count("ttl_sn=600)") == 4   # hakkinda ve kurallar (genel 10 dk) + 17.11 kirlenme (ölçüm damgasına bağlı) + 17.11 kgup govdesi (cozulmus gun anahtarda)
    assert 'f"kgup?gun={g}&kantil={kantil}&fmt=json"' in kaynak and 'return {**govde, "teslim": _kg.teslim_durumu()}' in kaynak   # gun anahtara cozulmus; teslim taze
    assert 'f"kgup/revizyon-girdi?gun={t.date().isoformat()}"' in kaynak and "revizyon_service.oner(claims[\"tenant_id\"], row, t, girdi=girdi)" in kaynak
    assert 'yanit.headers["X-Sure-ms"]' in kaynak


def test_getir_genel_kiracidan_bagimsiz_ve_ttl(etkin, monkeypatch):
    """16.11 yönetim: /hakkinda ve /kurallar — kiracı/santral/damga yok, yalnız TTL; dosya katmanı da çalışır."""
    say = {"n": 0}
    def uret():
        say["n"] += 1
        return {"n": say["n"]}
    assert yanit_onbellegi.getir_genel("hakkinda", uret, ttl_sn=600) == {"n": 1}
    assert yanit_onbellegi.getir_genel("hakkinda", uret, ttl_sn=600) == {"n": 1}
    yanit_onbellegi._KAYIT.clear()
    assert yanit_onbellegi.getir_genel("hakkinda", uret, ttl_sn=600) == {"n": 1}      # dosyadan
    assert yanit_onbellegi.getir_genel("hakkinda", uret, ttl_sn=0) == {"n": 2}        # süresi dolmuş → üretildi
    assert yanit_onbellegi.getir_genel("kurallar?x", uret, ttl_sn=600) == {"n": 3}


def test_acilis_on_yuklemesi_ve_genel_uclar():
    from pathlib import Path
    kaynak = Path(api_main.__file__).read_text(encoding="utf-8")
    assert '@app.on_event("startup")' in kaynak and "def _servisleri_on_yukle" in kaynak
    for ad in ("iki_adim_service", "kaynak_service", "finansal_etki_service", "dengesizlik_service"):
        assert f'"{ad}"' in kaynak, ad
    assert 'yanit_onbellegi.getir_genel("hakkinda", kaynak_service.hakkinda, ttl_sn=600)' in kaynak
    assert 'yanit_onbellegi.getir_genel(f"kurallar?tarih={tarih}&segment={segment}&gun={_bugun}"' in kaynak
    api_main._servisleri_on_yukle()   # çalışır, istisna atmaz


def test_getir_portfoy_portfoy_damgasiyla_ve_santraldan_ayri(etkin, monkeypatch):
    """18.11 DSG/portfoy hiz turu: portfoy anahtari portfoy damgasina bagli; santral damgasi degisse de portfoy kaydi kalir, portfoy damgasi
    degisince (uyelik/sozlesme/uye olcumu) yeniden uretilir; kiraci ve portfoy yalitimi."""
    from pvquant.services import damga_service
    pf = {"son_scada": "2026-11-17T20:00:00", "uyelik_guncelleme": "2026-11-01T00:00:00"}
    monkeypatch.setattr(damga_service, "portfoy_hesapla", lambda t, p: dict(pf))
    yanit_onbellegi._DAMGA.clear()
    say = {"n": 0}
    def uret():
        say["n"] += 1
        return {"n": say["n"]}
    assert yanit_onbellegi.getir_portfoy("t1", "pf1", "portfoy/sapma?donem=2026-10", uret) == {"n": 1}
    assert yanit_onbellegi.getir_portfoy("t1", "pf1", "portfoy/sapma?donem=2026-10", uret) == {"n": 1}      # isabet
    assert yanit_onbellegi.getir_portfoy("t1", "pf2", "portfoy/sapma?donem=2026-10", uret) == {"n": 2}      # baska portfoy
    assert yanit_onbellegi.getir_portfoy("t2", "pf1", "portfoy/sapma?donem=2026-10", uret) == {"n": 3}      # baska kiraci
    assert yanit_onbellegi.getir("t1", "pf1", "portfoy/sapma?donem=2026-10", uret) == {"n": 4}              # santral anahtari ayri («pf:» on eki)
    pf["uyelik_guncelleme"] = "2026-11-18T09:00:00"; yanit_onbellegi._DAMGA.clear()
    assert yanit_onbellegi.getir_portfoy("t1", "pf1", "portfoy/sapma?donem=2026-10", uret) == {"n": 1}      # damga degisti -> son bilinen (bayat), taze arka planda
    yanit_onbellegi.ucustakileri_bekle()
    assert yanit_onbellegi.getir_portfoy("t1", "pf1", "portfoy/sapma?donem=2026-10", uret) == {"n": 5}      # taze
    def patlar():
        raise LookupError("portfoy yok")
    with pytest.raises(LookupError):
        yanit_onbellegi.getir_portfoy("t1", "pf1", "portfoy/risk?gun=2", patlar)
    assert yanit_onbellegi.getir_portfoy("t1", "pf1", "portfoy/risk?gun=2", uret) == {"n": 6}              # hata saklanmadi


def test_getir_kiraci_kiraciya_ozel_ve_damgali(etkin, monkeypatch):
    """18.11 gezinme Parti B #3: kiracı düzeyi önbellek — anahtar (kiracı, «k:», uç, kiracı damgası); damga değişince yeniden üretir; kiracılar ayrı."""
    from pvquant.services import damga_service
    d = {"son_scada": "2026-11-18T10:00:00", "alarm_ozu": "0:"}
    monkeypatch.setattr(damga_service, "kiraci_hesapla", lambda t: dict(d))
    yanit_onbellegi._DAMGA.clear(); yanit_onbellegi._KAYIT.clear()
    say = {"n": 0}
    def uret():
        say["n"] += 1
        return {"n": say["n"]}
    assert yanit_onbellegi.getir_kiraci("t1", "portfoy?bugun=2026-11-18", uret, ttl_sn=300) == {"n": 1}
    assert yanit_onbellegi.getir_kiraci("t1", "portfoy?bugun=2026-11-18", uret, ttl_sn=300) == {"n": 1}   # isabet
    assert yanit_onbellegi.getir_kiraci("t2", "portfoy?bugun=2026-11-18", uret, ttl_sn=300) == {"n": 2}   # başka kiracı: ayrı
    d["alarm_ozu"] = "1:2026-11-18T11:00:00"; yanit_onbellegi._DAMGA.clear()   # alarm gelince damga değişir (5 s hatırlama sıfırlandı)
    assert yanit_onbellegi.getir_kiraci("t1", "portfoy?bugun=2026-11-18", uret, ttl_sn=300) == {"n": 1}   # bayat-önce: son bilinen
    yanit_onbellegi.ucustakileri_bekle()
    assert yanit_onbellegi.getir_kiraci("t1", "portfoy?bugun=2026-11-18", uret, ttl_sn=300) == {"n": 3}
    assert ("t1", "k:", "portfoy?bugun=2026-11-18", yanit_onbellegi._kiraci_etag("t1")) in yanit_onbellegi._KAYIT


def test_getir_genel_taze_yeniden_uretir(etkin):
    """18.11 gezinme Parti 1: taze=True bellek/dosyayi atlar, uretir ve saklar; sonraki normal cagri yeni degeri bulur."""
    say = {"n": 0}
    def uret():
        say["n"] += 1
        return {"n": say["n"]}
    yanit_onbellegi._KAYIT.clear()
    assert yanit_onbellegi.getir_genel("hakkinda", uret, ttl_sn=600) == {"n": 1}
    assert yanit_onbellegi.getir_genel("hakkinda", uret, ttl_sn=600, taze=True) == {"n": 2}
    assert yanit_onbellegi.getir_genel("hakkinda", uret, ttl_sn=600) == {"n": 2} and say["n"] == 2


# 18.11 canlı teşhis — BAYAT-ÖNCE: damga değişince ya da TTL dolunca son bilinen yanıt anında ve bayrakla; taze üretim arka planda tek uçuş;
# ısıtıcı yolu (bayat_olur=False) senkron üretir; çok eski son bilinen (BAYAT_EN_COK_SN) kullanılmaz; middleware X-Bayat başlığı.
def test_bayat_once_bayrak_tek_ucus_ve_yas_siniri(etkin, monkeypatch):
    import os
    import time
    say = {"n": 0}
    def uret():
        say["n"] += 1
        time.sleep(0.05)
        return {"n": say["n"]}
    assert yanit_onbellegi.getir("t", PLANT, "x", uret) == {"n": 1}
    etkin["son_scada"] = "2026-11-18T00:00:00"; yanit_onbellegi._DAMGA.clear()
    b = yanit_onbellegi.istek_bayragi_kur()
    assert yanit_onbellegi.getir("t", PLANT, "x", uret) == {"n": 1} and b["bayat"] is True and b["yas_sn"] >= 0   # bayat + bayrak
    assert yanit_onbellegi.getir("t", PLANT, "x", uret) == {"n": 1}                                          # ikinci istek: tek uçuş, yeni üretim başlamaz
    yanit_onbellegi.ucustakileri_bekle()
    assert say["n"] == 2                                                                                      # arka planda TEK üretim
    b2 = yanit_onbellegi.istek_bayragi_kur()
    assert yanit_onbellegi.getir("t", PLANT, "x", uret) == {"n": 2} and b2["bayat"] is False                 # taze, bayrak yok
    # ısıtıcı yolu: damga yine değişsin → bayat_olur=False senkron üretir, bayrak kalkmaz
    etkin["son_scada"] = "2026-11-19T00:00:00"; yanit_onbellegi._DAMGA.clear()
    b3 = yanit_onbellegi.istek_bayragi_kur()
    assert yanit_onbellegi.getir("t", PLANT, "x", uret, bayat_olur=False) == {"n": 3} and b3["bayat"] is False and say["n"] == 3
    # çok eski son bilinen kullanılmaz: damga değişsin, SON dosyası 7 saat yaşlansın → senkron üretim
    etkin["son_scada"] = "2026-11-20T00:00:00"; yanit_onbellegi._DAMGA.clear()
    d = os.environ["PVQ_YANIT_ONBELLEK_DIZIN"]
    son = yanit_onbellegi._son_yolu(d, ("t", PLANT, "x", "x"))
    eski = time.time() - 7 * 3600; os.utime(son, (eski, eski))
    b4 = yanit_onbellegi.istek_bayragi_kur()
    assert yanit_onbellegi.getir("t", PLANT, "x", uret) == {"n": 4} and b4["bayat"] is False
    # hiç üretilmemiş uç: son bilinen yok → senkron
    assert yanit_onbellegi.getir("t", PLANT, "y", uret) == {"n": 5}


def test_bayat_once_http_basligi(etkin, monkeypatch):
    """Middleware: bayat servis edilen yanıt X-Bayat: 1 ve X-Bayat-Yas-sn taşır; taze yanıtta başlık yok (kaynak pini + canlı istek)."""
    from pathlib import Path
    kaynak = Path(api_main.__file__).read_text(encoding="utf-8")
    assert 'bayrak = yanit_onbellegi.istek_bayragi_kur()' in kaynak and 'yanit.headers["X-Bayat"] = "1"' in kaynak and '"X-Bayat-Yas-sn"' in kaynak
    assert 'expose_headers=["Content-Disposition", "X-Sure-ms", "X-Bayat", "X-Bayat-Yas-sn", "X-PVQ-Yazilim"]' in kaynak   # 19.11 Bulgu 7: yazilim surumu de expose
    say = {"n": 0}
    def uret(*a, **k):
        say["n"] += 1
        return {"n": say["n"]}
    monkeypatch.setattr(api_main, "_saglik_uret", uret)
    api_main.app.dependency_overrides[gecerli_kullanici] = lambda: {"tenant_id": "t", "sub": "u", "role": "viewer"}
    try:
        c = TestClient(api_main.app)
        r1 = c.get(f"/v1/plants/{PLANT}/saglik"); assert r1.status_code == 200 and "X-Bayat" not in r1.headers
        etkin["son_scada"] = "2026-11-18T00:00:00"; yanit_onbellegi._DAMGA.clear()
        r2 = c.get(f"/v1/plants/{PLANT}/saglik")
        assert r2.status_code == 200 and r2.headers.get("X-Bayat") == "1" and r2.headers.get("X-Bayat-Yas-sn") is not None and r2.json() == r1.json()
        yanit_onbellegi.ucustakileri_bekle()
        r3 = c.get(f"/v1/plants/{PLANT}/saglik"); assert "X-Bayat" not in r3.headers and r3.json()["n"] == 2
    finally:
        api_main.app.dependency_overrides.pop(gecerli_kullanici, None)


def test_damga_disi_isler_kaynakta():
    """18.11: denetim/hatırlatma işleri damgayı değiştirmez (sorgu NOT IN; veri yazan işler listede değil)."""
    from pathlib import Path

    from pvquant.services import damga_service
    kaynak = Path(damga_service.__file__).read_text(encoding="utf-8")
    assert "AND job NOT IN :haric) AS son_is" in kaynak and 'bindparam("haric", expanding=True)' in kaynak
    assert "iletisim_kontrol" in damga_service.DAMGA_DISI_ISLER and "kgup_revizyon_kontrol" in damga_service.DAMGA_DISI_ISLER
    for veri_yazan in ("sabah_tahmin", "gun_ici_tahmin", "gece_finansal_etki", "gece_skill", "gece_bagimsiz_dogrulama", "gunluk_beklenti", "acilis_yakalama", "gece_kur"):
        assert veri_yazan not in damga_service.DAMGA_DISI_ISLER
