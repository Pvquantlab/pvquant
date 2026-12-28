"""YH-037 (28.12.2026): olay kaydında güvenli varsayılanlar — sunucu tarafı.

«Devre dışı güç boş = tesisin tamamı» kuralı API'de aynen kalır (geriye uyum); ama boş güçle kayıt artık sessiz geçmez: yanıtın `uyari`
alanı ne sayıldığını söyler. Tür → gerekçe eşlemesi ve hesap değişmedi; açıklama metni «siz seçersiniz» ve «teyit bekliyor» der.
Veritabanı gerekmez (doğrulama ve metin işlevleri saf).
"""
import inspect

from pvquant.services import olay_service as os_


def test_bos_guc_hala_tesisin_tamami_ve_varsayilan_gerekce_api_de_ayni():
    # geriye uyum: dış istemci gücü ve gerekçeyi göndermezse kayıt eskisi gibi doğrulanır
    v = os_.dogrula({"tur": "ariza", "baslangic": "2026-11-02T09:30"}, 40000)
    assert v["etkilenen_kw"] is None and v["eak_gerekcesi"] == "kaynak_yetersizligi"
    v2 = os_.dogrula({"tur": "sebeke_kesintisi", "baslangic": "2026-11-02T09:30", "etkilenen_kw": ""}, 40000)
    assert v2["etkilenen_kw"] is None and v2["eak_gerekcesi"] == "dissal"
    # eşleme tablosu aynı (bu PR dokunmaz)
    assert {t: k["gerekce"] for t, k in os_.TUR_KURAL.items()} == {
        "planli_bakim": "kaynak_yetersizligi", "ariza": "kaynak_yetersizligi", "talimat_yat": None, "talimat_yal": None,
        "acil_kesme": "dissal", "sebeke_kesintisi": "dissal", "hasar": "kaynak_yetersizligi", "uzaktan_acma": None}


def test_bos_gucle_kayit_uyari_uretir():
    v = os_.dogrula({"tur": "ariza", "baslangic": "2026-11-02T09:30"}, 200000)
    u = os_.tam_tesis_uyarisi(v, 200000)
    assert u.startswith("Devre dışı güç girilmedi: tesisin tamamı devre dışı sayıldı")
    assert "üst sınır 200.000 kW (200 MW)" in u and "program tavanı ve EAK tümüyle düşer" in u and "geçersiz sayıp" in u
    # sınır bilinmiyorsa sayı uydurulmaz
    u2 = os_.tam_tesis_uyarisi(v, None)
    assert u2 and "üst sınır" not in u2 and "kW" not in u2


def test_guc_girildiyse_ya_da_kapasiteyi_dusurmeyen_turde_uyari_yok():
    kismi = os_.dogrula({"tur": "ariza", "baslangic": "2026-11-02T09:30", "etkilenen_kw": 1500}, 40000)
    assert os_.tam_tesis_uyarisi(kismi, 40000) is None
    for tur in ("talimat_yat", "talimat_yal", "uzaktan_acma"):   # EAK'yi düşürmez: boş güç kapasiteyi etkilemez
        assert os_.tam_tesis_uyarisi(os_.dogrula({"tur": tur, "baslangic": "2026-11-02T09:30"}, 40000), 40000) is None
    for tur in ("planli_bakim", "ariza", "acil_kesme", "sebeke_kesintisi", "hasar"):
        assert os_.tam_tesis_uyarisi(os_.dogrula({"tur": tur, "baslangic": "2026-11-02T09:30"}, 40000), 40000)


def test_kw_mw_bicimi_turkce():
    assert os_._kw_mw(200000) == "200.000 kW (200 MW)"
    assert os_._kw_mw(40000) == "40.000 kW (40 MW)"
    assert os_._kw_mw(1500) == "1.500 kW (1,5 MW)"
    assert os_._kw_mw(12500.4) == "12.500 kW (12,5 MW)"   # MW, yazılan kW'tan türetilir
    assert os_._kw_mw(999.6) == "1.000 kW (1 MW)"
    assert os_._kw_mw(2.4) == "2 kW (0,002 MW)"
    assert os_._kw_mw(1234567) == "1.234.567 kW (1.234,567 MW)"


def test_aciklama_metni_secimi_kullaniciya_birakir_ve_teyit_notu_tasir():
    assert "gerekçeyi siz seçersiniz" in os_.GEREKCE_ACIKLAMA and os_.GEREKCE_TEYIT_NOTU in os_.GEREKCE_ACIKLAMA
    assert os_.GEREKCE_TEYIT_NOTU == "Önerilen eşleme resmî TPYS EAK şablonuyla teyit bekliyor"
    assert "varsayılan önerilir, kayıt girilirken değiştirilebilir" not in inspect.getsource(os_)
    assert "hasar tek başına mücbir sebep değildir" in os_.GEREKCE_ACIKLAMA   # eski uyarı korunur


def test_ekle_uyarilari_birlestirir_ve_hesap_isleri_dokunulmadi():
    kaynak = inspect.getsource(os_.ekle)
    assert "tam_tesis_uyarisi(v, _sinir_kw(plant))" in kaynak and 'out["uyari"] = " ".join(uyarilar)' in kaynak
    assert "Aynı saatlerde" in kaynak   # çakışma uyarısı yerinde
    # hesap: boş güç = günün EAK tabanı; gerekçe yoksa türün gerekçesi (değişmedi)
    etki = inspect.getsource(os_.saatlik_etki)
    assert 'kw = float(o["etkilenen_kw"]) if o["etkilenen_kw"] is not None else taban_kw' in etki
    assert 'ger = o["eak_gerekcesi"] or TUR_KURAL[o["tur"]]["gerekce"] or "kaynak_yetersizligi"' in etki
