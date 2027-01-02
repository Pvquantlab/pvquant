"""17.12.2026 — M4 ESIK bağımsız holdout kabul kapısı (FABLE_HANDOFF §40 bulgusu): aday yalnız doğrulama dilimiyle seçilir, holdout yalnız kabul;
reddedilen santral/plan paydalardan çıkar; fiilen aynı kaynak kümesi (duplike plan) kanıt üretmez; holdout kanıtı eksikse kapalı."""
from __future__ import annotations

from pvquant.services import kanit_service as ks
from tests.test_m4_kanit import _satir

ESKI = {k: v for k, v in ks.ESIK.items() if not k.startswith("holdout_")}


def _uclu(h_aday=None, h_oto=None, kabul_aday=True, kabul_oto=True, kaynak_aday=None):
    """3 santral; doğrulamada aday 2 puan iyi; holdout verilen değerlerle."""
    rows = []
    for i, s in enumerate("abc"):
        o = _satir(s, f"d{i}", "otomatik", 12.0, holdout=(h_oto if h_oto is not None else {"n": 300, "wmape_pct": 20.0}), kabul=kabul_oto)
        a = _satir(s, f"d{i}", "nasa_power", 10.0, holdout=(h_aday if h_aday is not None else {"n": 300, "wmape_pct": 19.0}), kabul=kabul_aday)
        if kaynak_aday is not None:
            a["kaynaklar"] = kaynak_aday
        rows += [o, a]
    return rows


def test_esik_eski_degerler_aynen_ve_yeni_anahtarlar():
    assert ESKI == {"asgari_santral": 3, "asgari_deney": 3, "asgari_kapsama": 0.9, "asgari_n_dogrulama": 72, "asgari_fark_pt": 1.0, "asgari_tutarlilik": 0.75, "azami_pencere_fark_gun": 120}
    assert ks.ESIK["holdout_asgari_fark_pt"] == 0.0 and ks.ESIK["holdout_asgari_tutarlilik"] == 0.75


def test_kabul_holdout_korunursa_oneri():
    r = ks.oneri_hesapla(_uclu())
    a = r["adaylar"]["nasa_power"]
    assert r["durum"] == "oneri" and r["aday"] == "nasa_power" and a["dogrulama_yeterli"] and a["holdout_yeterli"] and a["yeterli"]
    assert a["holdout_medyan_fark_pt"] == 1.0 and a["holdout_tutarlilik"] == 1.0 and "holdout bunu korudu" in r["mesaj"] and r["n_santral"] == 3


def test_tersine_donus_holdoutta_kotulesme_reddeder():
    """Tur 1b İç Anadolu kalıbı: doğrulama +2 puan (yeterli) ama holdout'ta aday daha kötü → eski kural öneri, yeni kural kanıt yetersiz."""
    r = ks.oneri_hesapla(_uclu(h_aday={"n": 300, "wmape_pct": 22.0}, h_oto={"n": 300, "wmape_pct": 20.0}))
    a = r["adaylar"]["nasa_power"]
    assert a["dogrulama_yeterli"] is True and a["holdout_yeterli"] is False and a["yeterli"] is False
    assert a["holdout_medyan_fark_pt"] == -2.0 and a["red_sebebi"] == "holdout'ta iyileşme korunmadı" and r["durum"] == "kanit_yetersiz"


def test_holdout_eksik_kapali():
    """Holdout alanı yok/boş/az saat → seçim yapılamaz (fail-closed); doğrulama istatistiği yine raporlanır."""
    rows = _uclu()
    for r_ in rows:
        r_["holdout"] = None
    r = ks.oneri_hesapla(rows)
    a = r["adaylar"]["nasa_power"]
    assert r["durum"] == "kanit_yetersiz" and a["dogrulama_yeterli"] and not a["holdout_yeterli"] and a["red_sebebi"] == "holdout kanıtı eksik"
    assert r["dislanan"]["holdout_eksik"] == 3
    rows = _uclu(h_aday={"n": 10, "wmape_pct": 9.0})                                # 72 saatin altı → eksik sayılır
    assert ks.oneri_hesapla(rows)["durum"] == "kanit_yetersiz"


def test_reddedilen_santral_ve_plan_paydadan_cikar():
    rows = _uclu()
    rows[0]["kabul"] = {"gecti": False, "sebep": "uydurma sonrası sapma %127 > %30"}   # a santralının otomatik planı reddedildi → santral dışı
    r = ks.oneri_hesapla(rows)
    assert r["n_santral"] == 2 and r["n_santral_toplam"] == 3 and r["dislanan"]["reddedilen_santral"] == 1
    assert r["adaylar"]["nasa_power"]["n_santral"] == 2 and r["durum"] == "kanit_yetersiz"      # 3 → 2: bağımsız santral eşiği altı
    rows = _uclu()
    rows[1]["kabul"] = {"gecti": False, "sebep": "holdout WMAPE %38 > %35"}            # yalnız aday planı reddedildi → çift dışı, santral kalır
    r = ks.oneri_hesapla(rows)
    assert r["n_santral"] == 3 and r["dislanan"]["reddedilen_plan"] == 1 and r["adaylar"]["nasa_power"]["n_santral"] == 2 and r["durum"] == "kanit_yetersiz"


def test_duplike_plan_kanit_uretmez():
    """Tur 1b: «otomatik» fiilen cams+era5'e çözüldüğünde «cams+era5» planı aynı kaynak kümesidir → aday sayılmaz."""
    rows = _uclu(kaynak_aday={"ghi": "cams", "temp": "era5", "wind": "era5"})
    r = ks.oneri_hesapla(rows)
    assert "nasa_power" not in r["adaylar"] and r["dislanan"]["duplike_plan"] == 3 and r["durum"] == "kanit_yetersiz"
    rows = _uclu(kaynak_aday={"ghi": "cams", "temp": "era5-cds", "wind": "era5-cds"})   # künye takma adı (motor «era5-cds») aynı kaynaktır
    assert ks.oneri_hesapla(rows)["dislanan"]["duplike_plan"] == 3


def test_secim_yalniz_dogrulamayla_holdout_siralamaz():
    """İki aday: X doğrulamada +2 (holdout +0,5), Y doğrulamada +1,2 (holdout +3). Seçim doğrulamaya göre X; holdout yalnız kabul."""
    rows = []
    for i, s in enumerate("abc"):
        rows.append(_satir(s, f"d{i}", "otomatik", 12.0, holdout={"n": 300, "wmape_pct": 20.0}))
        rows.append(_satir(s, f"d{i}", "nasa_power", 10.0, holdout={"n": 300, "wmape_pct": 19.5}))
        rows.append(_satir(s, f"d{i}", "era5_land", 10.8, holdout={"n": 300, "wmape_pct": 17.0}))
    r = ks.oneri_hesapla(rows)
    assert r["durum"] == "oneri" and r["aday"] == "nasa_power" and r["adaylar"]["era5_land"]["yeterli"]
