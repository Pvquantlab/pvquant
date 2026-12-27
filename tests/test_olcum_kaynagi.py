"""YH-003 (kapsamlı ürün denetimi G7-B03, G8-B02, X1-Y08, V2-Y02) — gerçekleşen üretim serisinin FİİLÎ kaynağı tek sözlükten.

Sorun: santral ayarının adı («SCADA ölçümü», params_json.uzlastirma_girdi = scada) fiilî kaynak gibi dönüyordu; ölçüm satırları EPİAŞ
Şeffaflık'tan geldiğinde de ekranlar «SCADA» yazıyordu. Kural: fiilî kaynak (kaynak_kod / kaynak_ad / kaynak_etiket) ölçüm satırlarından
çözülür ve santral ayarından (secim / ayar_ad) AYRI alanlarda taşınır. Mevcut alanlar silinmez, yeniden adlandırılmaz."""
from __future__ import annotations

import inspect
import pathlib

import pytest

from pvquant.services import dengesizlik_service as ds
from pvquant.services import olcum_uygunluk_service as ou

# «Kaldırılması riskli» P0 dürüstlük beyanı — Finansal etki'nin yanıtındaki metin; bayt bayt korunur
BEYAN_EPIAS = "EPİAŞ Şeffaflık gerçekleşen üretim (kamuya açık; uzlaştırmaya esas; SCADA değil)"


def test_sozluk_adlar_ve_beyan():
    assert ou.OLCUM_KAYNAGI["epias"] == ("EPİAŞ Şeffaflık", BEYAN_EPIAS)
    assert ou.OLCUM_KAYNAGI["scada"] == ("SCADA", "SCADA (tesis ölçümü; uzlaştırmaya esas sayaç değil)")
    assert ou.OLCUM_KAYNAGI["sayac"] == ("sayaç dosyası", "sayaç dosyası (yüklenen; uzlaştırmaya esas UEVM ile aynı olduğu doğrulanmaz)")
    assert ou.OLCUM_KAYNAGI["yok"] == ("ölçüm yok", "ölçüm yok")
    # ölçüm sınırı sözlüğü (G1) dokunulmadan duruyor
    assert ou.SINIR["epias"] == ("settlement_gross", "EPİAŞ Şeffaflık gerçekleşen üretim (kamuya açık; uzlaştırmaya esas, SCADA değil)")


@pytest.mark.parametrize("veri,sayac_saat,olcum_saat,olcum_var,kod", [
    ("epias", 0, 686, True, "epias"),
    ("scada", 0, 686, True, "scada"),
    ("scada", 120, 566, True, "karisik"),
    ("epias", 120, 566, True, "karisik"),
    ("scada", 686, 0, True, "sayac"),
    ("epias", 0, 0, False, "epias"),      # finansal etki kuralı: satırların kaynağı epias ise ölçüm saatine bakılmaz
    ("scada", 0, 0, False, "yok"),
    ("yok", 0, 0, False, "yok"),
    (None, 0, 0, False, "yok"),
    (None, 0, 12, True, "scada"),         # kaynak sütunu bilinmiyor ama ölçüm var: eski davranış (tesis ölçümü)
])
def test_kaynak_kodu(veri, sayac_saat, olcum_saat, olcum_var, kod):
    assert ou.kaynak_kodu(veri, sayac_saat, olcum_saat, olcum_var) == kod


def test_kaynak_bilgisi_metinleri_finansal_etkiyle_birebir():
    """Finansal etki'nin YH-003 öncesi ürettiği beş metin (services/finansal_etki_service.py) aynen çıkar."""
    assert ou.kaynak_bilgisi("epias", 0, 686, True) == {"kaynak_kod": "epias", "kaynak_ad": "EPİAŞ Şeffaflık", "kaynak_etiket": BEYAN_EPIAS}
    assert ou.kaynak_bilgisi("scada", 0, 686, True) == {"kaynak_kod": "scada", "kaynak_ad": "SCADA",
                                                       "kaynak_etiket": "SCADA (tesis ölçümü; uzlaştırmaya esas sayaç değil)"}
    assert ou.kaynak_bilgisi("scada", 686, 0, True)["kaynak_etiket"] == "sayaç dosyası (yüklenen; uzlaştırmaya esas UEVM ile aynı olduğu doğrulanmaz)"
    assert ou.kaynak_bilgisi("epias", 120, 566, True) == {"kaynak_kod": "karisik", "kaynak_ad": "sayaç dosyası + EPİAŞ Şeffaflık",
                                                         "kaynak_etiket": "sayaç dosyası (120 saat) + EPİAŞ Şeffaflık (566 saat)"}
    assert ou.kaynak_bilgisi("scada", 120, 566, True)["kaynak_etiket"] == "sayaç dosyası (120 saat) + SCADA (566 saat)"
    assert ou.kaynak_bilgisi("scada", 0, 0, False) == {"kaynak_kod": "yok", "kaynak_ad": "ölçüm yok", "kaynak_etiket": "ölçüm yok"}


def test_epias_kaynakli_santralde_ad_scada_demez():
    """Kabul kriteri: fiilî kaynağı SCADA olmayan seride ad «SCADA» değildir; «SCADA» yalnız beyandaki «SCADA değil» ifadesinde geçer."""
    b = ou.kaynak_bilgisi("epias", 0, 686, True)
    assert "SCADA" not in b["kaynak_ad"]
    assert b["kaynak_etiket"].count("SCADA") == 1 and "SCADA değil" in b["kaynak_etiket"]


@pytest.mark.parametrize("n,nn,e,beklenen", [(0, 0, 0, "yok"), (720, 720, 720, "epias"), (720, 700, 700, "epias"), (720, 720, 10, "scada"),
                                               (720, 0, 0, "scada"), (5, 5, 0, "scada")])
def test_satir_sayimindan_kaynak(n, nn, e, beklenen):
    """`veri_kaynagi` ile aynı kural: kaynağı yazılı satırların TAMAMI 'epias' ise epias; satır yoksa yok; aksi hâlde scada (tesis ölçümü)."""
    assert ou.sayimdan_veri_kaynagi(n, nn, e) == beklenen


def test_ayar_adi_kaynaktan_bagimsiz():
    """Ürün sahibi kararı (27.12.2026): santral ayarının ekrandaki adı «tesis ölçümü»; rapor etiketleri (URETIM_SECENEKLERI) aynen kalır."""
    assert ds.AYAR_ADI == {"scada": "tesis ölçümü", "sayac": "sayaç verisi (yüklü saatlerde; kalan saatlerde tesis ölçümü)"}
    assert all("SCADA" not in v for v in ds.AYAR_ADI.values())
    assert ds.URETIM_SECENEKLERI == {"scada": "SCADA ölçümü", "sayac": "sayaç verisi (yüklü saatlerde; kalan saatler SCADA)"}, \
        "aylık PDF raporu ve şablon rapor bu etiketi basar; bu işte değişmez (rapor özeti kalkanı)"
    assert set(ds.AYAR_ADI) == set(ds.URETIM_SECENEKLERI)


def test_uretim_kunyesi_geriye_uyumlu_ve_yeni_alanlar():
    eski = {"secim": "scada", "etiket": "SCADA ölçümü", "sayac_olculmus_saat": 0, "sayac_tahmini_saat": 0, "scada_saat": 3}
    assert ds.uretim_kunyesi("scada", ["scada", "scada", "scada"]) == eski, "kaynak verilmeyince künye eski biçimiyle (hesap yolu, kayıtlı sonuçlar)"
    k = ds.fiili_kaynak_ekle(dict(eski), None)
    assert {a: k[a] for a in eski} == eski, "mevcut alanlar aynen"
    assert k["ayar_ad"] == "tesis ölçümü" and k["olcum_saat"] == 3
    assert "kaynak_kod" not in k, "satırların kaynağı bilinmiyorsa fiilî kaynak UYDURULMAZ (web «ölçüm» yazar)"
    e = ds.uretim_kunyesi("scada", ["scada"] * 686, "epias")
    assert {a: e[a] for a in ("secim", "etiket", "scada_saat")} == {"secim": "scada", "etiket": "SCADA ölçümü", "scada_saat": 686}
    assert (e["kaynak_kod"], e["kaynak_ad"], e["kaynak_etiket"]) == ("epias", "EPİAŞ Şeffaflık", BEYAN_EPIAS)
    s = ds.uretim_kunyesi("sayac", ["sayac_olculmus"] * 100 + ["sayac_tahmini"] * 20 + ["scada"] * 566, "epias")
    assert (s["kaynak_kod"], s["kaynak_etiket"]) == ("karisik", "sayaç dosyası (120 saat) + EPİAŞ Şeffaflık (566 saat)")
    assert s["ayar_ad"].startswith("sayaç verisi")
    assert ds.uretim_kunyesi("scada", None, "yok")["kaynak_kod"] == "yok"


def test_servisler_tek_sozlukten_okur():
    """Kaynak düzeyi iğneler: beyan metni yalnız sözlükte; yanıtlar fiilî kaynağı taşır."""
    from pvquant.services import finansal_etki_service as fe
    from pvquant.services import mutabakat_service as ms
    from pvquant.services import sayac_service as ss

    fe_k = inspect.getsource(fe)
    assert BEYAN_EPIAS not in fe_k and "SCADA (tesis ölçümü" not in fe_k, "finansal etki metni satır içinde yazmaz"
    assert "_ou.kaynak_bilgisi(" in fe_k
    assert '"kaynak_kod": kaynak_kod, "kaynak_etiket": kaynak_etiket' in fe_k, "yanıt alanları aynı adlarla"
    # hesap yoluna sorgu eklenmez (portföy sorgu sayısı): fiilî kaynak yalnız ekran yanıtının sınırında çözülür
    for hesap in (ds.dokum, ds.simulasyon, ds.program_df, ms.pvquant_kalemleri, ms.mutabakat):
        assert "fiili_kaynak" not in inspect.getsource(hesap)
    assert "_fiili_kaynak_ekle(tenant_id, plant, m)" in inspect.getsource(ms.ozet)
    assert "fiili_kaynak_guvenli(" in inspect.getsource(ms._fiili_kaynak_ekle)
    assert '"olcum_kaynagi": olcum_kaynagi' in inspect.getsource(ss.fark)
    api = (pathlib.Path(__file__).resolve().parents[1] / "apps" / "api" / "main.py").read_text(encoding="utf-8")
    assert '"olcum_kaynagi": _olcum_kaynagi(claims["tenant_id"], plant_id)' in api and '"son_scada": _tarih(o.son_scada_tarihi)' in api
    for kaynak in (inspect.getsource(ms), inspect.getsource(ss)):
        assert '{"kod": k, "etiket": v, "ad": dengesizlik_service.AYAR_ADI[k]}' in kaynak, "ayar seçeneklerinde ekrandaki ad"


def test_mutabakat_kunyesine_fiili_kaynak_eklenir(monkeypatch):
    """E20: Mutabakat girdi satırı fiilî kaynağı gösterir. Dönem satırları Şeffaflık'tan → epias; sayım düşerse alan yazılmaz; alan silinmez."""
    from pvquant.services import mutabakat_service as ms

    istek = {}

    def sahte(tenant_id, plant_id, bas=None, bit=None):
        istek.update(plant=plant_id, bas=bas, bit=bit)
        return "epias"

    monkeypatch.setattr(ou, "fiili_kaynak_guvenli", sahte)
    eski = {"secim": "scada", "etiket": "SCADA ölçümü", "sayac_olculmus_saat": 0, "sayac_tahmini_saat": 0, "scada_saat": 686, "kiyas": None}
    m = {"donem": "2026-12", "pvquant": {"uretim_kaynak": dict(eski)}}
    ms._fiili_kaynak_ekle("k", {"id": "p1"}, m)
    uk = m["pvquant"]["uretim_kaynak"]
    assert {a: uk[a] for a in eski} == eski
    assert (uk["kaynak_kod"], uk["kaynak_ad"], uk["kaynak_etiket"], uk["ayar_ad"], uk["olcum_saat"]) == ("epias", "EPİAŞ Şeffaflık", BEYAN_EPIAS, "tesis ölçümü", 686)
    assert istek["plant"] == "p1" and istek["bas"].isoformat() == "2026-12-01T00:00:00+03:00" and istek["bit"].isoformat() == "2027-01-01T00:00:00+03:00"

    monkeypatch.setattr(ou, "fiili_kaynak_guvenli", lambda *a, **k: None)
    m2 = {"donem": "2026-12", "pvquant": {"uretim_kaynak": dict(eski)}}
    ms._fiili_kaynak_ekle("k", {"id": "p1"}, m2)
    assert "kaynak_kod" not in m2["pvquant"]["uretim_kaynak"] and m2["pvquant"]["uretim_kaynak"]["ayar_ad"] == "tesis ölçümü"

    hata = {"donem": "2026-12", "pvquant": {"uretim_kaynak": {"secim": "sayac"}}}   # hesap hatası yolu: yalnız seçim var
    ms._fiili_kaynak_ekle("k", {"id": "p1"}, hata)
    assert hata["pvquant"]["uretim_kaynak"] == {"secim": "sayac", "ayar_ad": ds.AYAR_ADI["sayac"]}
    bos = {"donem": "2026-12", "pvquant": {}}
    ms._fiili_kaynak_ekle("k", {"id": "p1"}, bos)
    assert bos["pvquant"] == {}


def test_fiili_kaynak_guvenli_sorgu_duserse_none(monkeypatch):
    def duser(*a, **k):
        raise RuntimeError("bağlantı yok")

    monkeypatch.setattr(ou, "fiili_kaynak", duser)
    assert ou.fiili_kaynak_guvenli("k", "p1") is None


def test_sayac_fark_aciklamasi_kaynaga_gore():
    """Sayaç kıyasının açıklaması seriyi fiilî adıyla anar; «SCADA/inverter brüt AC» cümlesi yalnız kaynak SCADA iken yazılır."""
    from pvquant.services import sayac_service as ss

    k = inspect.getsource(ss.fark)
    assert 'f"Fark = sayaç − {olcum_ad}, yalnız iki serinin de bulunduğu saatlerde; yüzde {olcum_ad} toplamına oranla. "' in k
    assert '("SCADA/inverter brüt AC üretimdir, sayaç " if olcum_kaynagi["kaynak_kod"] == "scada" else "Sayaç ")' in k
    assert "Fark = sayaç − SCADA" not in k


def test_mutabakat_genel_cumleleri_seriyi_scada_diye_anmaz():
    """Mutabakat ekranının her santralde basılan genel cümleleri (not, «ne yapmalı», saatlik detay açıklaması) kaynaktan bağımsızdır.
    Sayaç dosyası yüklü santralde üretilen güvenilirlik nedenleri aylık rapor metnine de girdiği için bu işte değişmedi (ayrı takip)."""
    from pvquant.services import mutabakat_service as ms
    from pvquant.services import saatlik_detay_service as sd

    assert "SCADA" not in ms.NOT and "tesis ölçümü ≠ UEVM" in ms.NOT
    assert "SCADA" not in sd.NEDEN_ACIKLAMA["uretim"] and "SCADA" not in sd.NOT
    eylem = inspect.getsource(ms.mutabakat)
    assert "eksik saatleri (ölçüm/sayaç)" in eylem and "sayaç (UEVM ≠ tesis ölçümü)" in eylem
    assert "SCADA/sayaç" not in eylem and "UEVM ≠ SCADA" not in eylem


def test_guvenilirlik_nedenleri_rapor_yolunda_aynen_ekranda_kaynaktan_bagimsiz(monkeypatch):
    """Sayaç dosyası yüklü santralde üretilen güvenilirlik nedenleri: varsayılan çağrı (aylık rapor «Uzlaştırma notu», kayıtlı sonuçlar)
    metni AYNEN verir; müşteri ekranı (`ozet`) sayaç dışındaki seriyi «tesis ölçümü» diye anar. Hesap ve sayımlar aynıdır."""
    from datetime import date

    import pandas as pd

    from pvquant.services import mutabakat_service as ms

    z = pd.date_range("2026-10-10 00:00", periods=48, freq="h")
    df = pd.DataFrame({"zaman": [t.strftime("%Y-%m-%d %H:%M") for t in z], "program_kaynak": ["bildirilen"] * 48, "gerceklesen_mwh": 2.0,
                       "edt_borc_tl": 5460.0, "edt_alacak_tl": 3150.0, "kupst_tl": 300.0, "durum": "ok", "kural_surumu": "edt-2026"})
    suk = ["sayac_olculmus"] * 40 + ["sayac_tahmini"] * 4 + ["scada"] * 4

    def dokum(t, p, gun, uretim=None):
        return df.copy(), {"fiyat": {"senaryo_saat": 0}, "saat_uretim_kaynak": suk if uretim == "sayac" else ["scada"] * 48}

    monkeypatch.setattr(ds, "dokum", dokum)
    monkeypatch.setattr(ms, "_sayac_kapsami", lambda t, p, d: {"toplam_saat": 744, "yuklu": 60, "olculmus": 55, "tahmini": 5, "olc_fark_pct": -3.0})
    plant = {"id": "p1", "params_json": {}}
    kalem = lambda **k: ms.pvquant_kalemleri("k", plant, date(2026, 10, 1), bugun=date(2026, 11, 2), **k)   # noqa: E731

    rapor = kalem(); ekran = kalem(olcum_ad=ds.AYAR_ADI["scada"])
    assert any(n == "sayaç verisi 60/744 saat (55 ölçülmüş); ölçülmüş saatlerde sayaç − SCADA -3.0 %; hesap SCADA ile yapıldı "
               "(Sayaç › uzlaştırma girdisi ayarıyla sayaç seçilebilir), uzlaştırmaya esas sayaç (UEVM) değildir" for n in rapor["guvenilirlik"]["nedenler"]), "rapor metni aynen"
    assert any("sayaç − tesis ölçümü -3.0 %; hesap tesis ölçümü ile yapıldı (Sayaç › uzlaştırma girdisi" in n for n in ekran["guvenilirlik"]["nedenler"])
    assert all("SCADA" not in n for n in ekran["guvenilirlik"]["nedenler"])

    rapor_s = kalem(uretim="sayac"); ekran_s = kalem(uretim="sayac", olcum_ad=ds.AYAR_ADI["scada"])
    r, e = rapor_s["guvenilirlik"]["nedenler"], ekran_s["guvenilirlik"]["nedenler"]
    assert "yüklü 60 sayaç saatinden 16 saat hesaba girmedi (o saatte SCADA satırı yok; program ve fiyat satırı SCADA'dan kurulur)" in r
    assert "yüklü 60 sayaç saatinden 16 saat hesaba girmedi (o saatte tesis ölçümü satırı yok; program ve fiyat satırı tesis ölçümü satırından kurulur)" in e
    assert any(n.startswith("hesap 44 saatte sayaç verisiyle (40 ölçülmüş, 4 tahmini nitelikli), 4 saatte SCADA;") for n in r)
    assert any(n.startswith("hesap 44 saatte sayaç verisiyle (40 ölçülmüş, 4 tahmini nitelikli), 4 saatte tesis ölçümü;") for n in e)
    assert rapor_s["uretim_kaynak"]["kiyas"]["not"].startswith("sayaçla hesap − SCADA ile hesap (")
    assert ekran_s["uretim_kaynak"]["kiyas"]["not"].startswith("sayaçla hesap − tesis ölçümü ile hesap (")
    assert all("SCADA" not in n for n in e)
    for a in ("kalemler", "saat", "beklenen_saat"):
        assert rapor_s[a] == ekran_s[a] and rapor[a] == ekran[a], "ad dışında hiçbir şey değişmez"

    for f in (ms.pvquant_kalemleri, ms.mutabakat):
        assert inspect.signature(f).parameters["olcum_ad"].default == "SCADA", "rapor ve kayıt yolu varsayılanla aynen"
    assert 'olcum_ad=dengesizlik_service.AYAR_ADI["scada"]' in inspect.getsource(ms.ozet)
