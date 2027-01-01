"""M5 (P6-20261222-V2) — 2027 EDT formül adaylarının yalıtılmış karşılaştırması (MT-501…MT-506).

Girdi sentetik (tests/data/p6v2_mevzuat_vektorler.json, S1–S5); DB/ağ yok. Karşılaştırma modülü üretim yolundan AYRIKTIR:
hiçbir üretim modülü onu içe aktarmaz, hiçbir ortam değişkeni / santral ayarı / tarih onu varsayılan yapmaz."""
import ast
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pandas as pd
import pytest

from pvquant.ext.turkiye import dengesizlik as dz
from pvquant.ext.turkiye import edt_2027_karsilastirma as ek
from pvquant.ext.turkiye import kural_sicili as ks

KOK = Path(__file__).resolve().parents[1]
# Görev paketinin bağımsız betiğiyle (beklenen_hesapla.py) üretilen vektörler; M5 başka yamaya bağlı kalmasın diye burada da yazılıdır. S1 tavan saati 31.12.2026'da
# Karar 15201 limitleriyle (PTF 7.500, SMF 6.000) elle yeniden hesaplandı: 10 × 7.500 × 1,05 × 1,06 = 83.475 ve 10 × 7.500 × 1,06 = 79.500 TL.
# (M2 ile gelen tests/data/p6v2_mevzuat_vektorler.json varsa aynı olduğu ayrıca denetlenir).
V = {"ortak": {"V": 100, "B": 100, "AFL": 7500, "kl": {"acik": {"k": 0.06, "l": 0.03}, "fazla": {"k": 0.03, "l": 0.06}, "dengede": {"k": 0.03, "l": 0.03}}},
     "edt": [{"id": "S1", "edm": -10, "nptf": 7500, "smf": 6000, "yon": "acik", "devam_2026": -83475.0, "metin_2027": -79500.0, "ayrisir": True},
             {"id": "S2", "edm": 10, "nptf": 50, "smf": 0, "yon": "fazla", "devam_2026": -1060.0, "metin_2027": 0.0, "ayrisir": True},
             {"id": "S3", "edm": 10, "nptf": 2000, "smf": 1500, "yon": "fazla", "devam_2026": 14100.0, "metin_2027": 14100.0, "ayrisir": False},
             {"id": "S4", "edm": -10, "nptf": 50, "smf": 20, "yon": "fazla", "devam_2026": -1030.0, "metin_2027": -515.0, "ayrisir": True},
             {"id": "S5", "edm": -10, "nptf": 2000, "smf": 2400, "yon": "acik", "devam_2026": -25440.0, "metin_2027": -25440.0, "ayrisir": False}],
     "edt_toplam": {"devam_2026": {"alacak": 14100.0, "borc": 111005.0, "net": -96905.0}, "metin_2027": {"alacak": 14100.0, "borc": 105455.0, "net": -91355.0},
                    "fark_net": 5550.0, "ayrisan_saat": 3}}
VEKTOR_DOSYASI = KOK / "tests/data/p6v2_mevzuat_vektorler.json"
SAATLER = [{"id": s["id"], "edm": s["edm"], "nptf": s["nptf"], "smf": s["smf"], "yon": s["yon"]} for s in V["edt"]]
MODUL = "edt_2027_karsilastirma"
TOL = 0.01


@pytest.mark.parametrize("s", V["edt"], ids=lambda s: s["id"])
def test_mt501_s1_s5_iki_aday_vektordeki_gibi(s):
    o = ek.karsilastir([{"id": s["id"], "edm": s["edm"], "nptf": s["nptf"], "smf": s["smf"], "yon": s["yon"]}])
    (r,) = o["saatlik"]
    assert r["edt_2026_devam_tl"] == pytest.approx(s["devam_2026"], abs=TOL)
    assert r["edt_2027_metin_tl"] == pytest.approx(s["metin_2027"], abs=TOL)
    assert r["ayrisir"] is s["ayrisir"]
    assert r["fark_tl"] == pytest.approx(s["metin_2027"] - s["devam_2026"], abs=TOL)


def test_mt501_vektorler_paket_dosyasiyla_ayni():
    if not VEKTOR_DOSYASI.is_file():
        pytest.skip("tests/data/p6v2_mevzuat_vektorler.json bu kurulumda yok (M2 uygulanmamış); gömülü vektörler kullanıldı")
    d = json.loads(VEKTOR_DOSYASI.read_text(encoding="utf-8"))
    assert d["edt"] == V["edt"] and d["edt_toplam"] == V["edt_toplam"] and d["ortak"] == V["ortak"]


def test_mt501_parametreler_vektorun_ortak_blogu_ile_ayni():
    p, o = ek.Parametreler(), V["ortak"]
    assert (float(p.V), float(p.B), float(p.AFL)) == (o["V"], o["B"], o["AFL"])
    for yon in ek.YONLER:
        k, l = p.kl(yon)
        assert (float(k), float(l)) == (o["kl"][yon]["k"], o["kl"][yon]["l"])


def test_mt502_bes_saatin_toplami():
    o = ek.karsilastir(SAATLER); t = V["edt_toplam"]
    for aday, anahtar in ((ek.ADAY_DEVAM, "devam_2026"), (ek.ADAY_METIN, "metin_2027")):
        a = o["adaylar"][aday]
        assert a["alacak_tl"] == pytest.approx(t[anahtar]["alacak"], abs=TOL)
        assert a["borc_tl"] == pytest.approx(t[anahtar]["borc"], abs=TOL)
        assert a["net_tl"] == pytest.approx(t[anahtar]["net"], abs=TOL)
    assert o["adaylar"][ek.ADAY_DEVAM]["net_tl"] == -96905.00 and o["adaylar"][ek.ADAY_METIN]["net_tl"] == -91355.00
    assert o["fark_net_tl"] == 5550.00 == t["fark_net"]
    assert o["ayrisan_saat"] == 3 == t["ayrisan_saat"] and o["ayrisan"] == ["S1", "S2", "S4"]
    assert o["hesaplanan_saat"] == 5 and o["eksik_saat"] == 0


def test_mt502_smf_n_ve_smf_p_ayri_verilebilir():
    """SMF_N yalnız P(−)'ye, SMF_P yalnız P(+)'ya girer (ortak `smf` ikisinin de yerine geçer)."""
    a = ek.karsilastir([{"id": 1, "edm": -10, "nptf": 2000, "smf_n": 2400, "smf_p": 1500, "yon": "acik"},
                        {"id": 2, "edm": 10, "nptf": 2000, "smf_n": 2400, "smf_p": 1500, "yon": "fazla"}])
    assert a["saatlik"][0]["edt_2027_metin_tl"] == pytest.approx(-10 * 2400 * 1.06, abs=TOL)
    assert a["saatlik"][1]["edt_2027_metin_tl"] == pytest.approx(10 * 1500 * 0.94, abs=TOL)


def _py_dosyalari():
    for kok in ("src", "apps", "scripts", "alembic"):
        d = KOK / kok
        if d.is_dir():
            yield from (p for p in d.rglob("*.py") if "__pycache__" not in p.parts)


def test_mt503_hicbir_uretim_modulu_ice_aktarmaz_kaynak_agaci():
    kendisi = KOK / "src/pvquant/ext/turkiye" / f"{MODUL}.py"
    assert kendisi.is_file()
    anan = [str(p.relative_to(KOK)) for p in _py_dosyalari() if p != kendisi and MODUL in p.read_text(encoding="utf-8")]
    assert anan == [], f"üretim kaynağı karşılaştırma modülünü anıyor: {anan}"
    # paket başlatıcıları da dışa açmaz
    for p in (KOK / "src/pvquant/ext/turkiye/__init__.py", KOK / "src/pvquant/ext/__init__.py", KOK / "src/pvquant/__init__.py"):
        if p.is_file():
            assert MODUL not in p.read_text(encoding="utf-8")


def test_mt503_modul_yalniz_standart_kutuphane_ice_aktarir_ayar_okumaz():
    kaynak = (KOK / "src/pvquant/ext/turkiye" / f"{MODUL}.py").read_text(encoding="utf-8")
    agac = ast.parse(kaynak)
    adlar = set()
    for n in ast.walk(agac):
        if isinstance(n, ast.Import):
            adlar |= {a.name.split(".")[0] for a in n.names}
        elif isinstance(n, ast.ImportFrom):
            assert n.level == 0, "göreli içe aktarma yok"
            adlar.add((n.module or "").split(".")[0])
    assert adlar <= {"__future__", "dataclasses", "decimal", "typing"}, adlar
    kod = "\n".join(s for s in kaynak.split('"""') [2:])   # modül belge dizgisi dışı
    assert not re.search(r"environ|getenv|settings|ayar_oku|datetime|date\(|open\(|requests|sqlalchemy", kod)


def test_mt503_uretim_paketleri_yuklenince_modul_bellekte_yok():
    """Ayrı süreç: API, işçi ve bütün servis/ext modülleri yüklenir; karşılaştırma modülü sys.modules'a girmez."""
    betik = (
        "import importlib, pkgutil, sys\n"
        "import pvquant\n"
        "yuklenen = 0\n"
        "for m in pkgutil.walk_packages(pvquant.__path__, 'pvquant.'):\n"
        f"    if m.name.endswith('.{MODUL}'): continue\n"
        "    try:\n"
        "        importlib.import_module(m.name); yuklenen += 1\n"
        "    except Exception: pass\n"
        "for ad in ('apps.api.main', 'apps.worker.main'):\n"
        "    try: importlib.import_module(ad); yuklenen += 1\n"
        "    except Exception: pass\n"
        f"kotu = [k for k in sys.modules if k.endswith('{MODUL}')]\n"
        "print('YUKLENEN', yuklenen, 'KOTU', kotu)\n"
        "sys.exit(1 if kotu or yuklenen < 50 else 0)\n")
    ortam = dict(os.environ, PYTHONPATH=os.pathsep.join([str(KOK / "src"), str(KOK)]), PYTHONDONTWRITEBYTECODE="1")
    r = subprocess.run([sys.executable, "-c", betik], cwd=KOK, env=ortam, capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stdout[-2000:] + r.stderr[-2000:]
    assert "KOTU []" in r.stdout


def _ortam_adlari():
    adlar = set()
    for p in _py_dosyalari():
        adlar |= set(re.findall(r"\b(?:PVQ|OPS|EPIAS|PVQUANT)_[A-Z0-9_]+\b", p.read_text(encoding="utf-8")))
    return sorted(a for a in adlar if not re.search(r"URL|DSN|DB_|SIFRE|PAROLA|SECRET|KEY|TOKEN", a))


SEGMENTLER = (None, "lisansli_serbest", "lisansli_yekdem", "lisanssiz_iletim", "lisanssiz_dagitim")


def _uretim_2027(segment):
    idx = pd.date_range("2027-01-04 09:00", periods=len(V["edt"]), freq="h", tz="Europe/Istanbul").tz_convert("UTC")
    ptf = pd.Series([float(s["nptf"]) for s in V["edt"]], index=idx)
    smf = pd.Series([float(s["smf"]) for s in V["edt"]], index=idx)
    yon = pd.Series([s["yon"] for s in V["edt"]], index=idx)
    return dz.birim_fiyatlar(ptf, smf, yon, segment=segment)


@pytest.mark.parametrize("segment", SEGMENTLER)
def test_mt504_hicbir_ortam_ya_da_santral_ayari_uretimi_karsilastirmaya_yoneltmez(monkeypatch, segment):
    """Bütün ortam değişkeni adları aday adına ayarlanır, karşılaştırma modülünün işlevleri «çağrılırsa patla» yapılır;
    2027 saatlerinde üretim birim fiyatı 2026 formülüyle (edt_2026_devam değerleri) AYNEN hesaplanır ve teyitsiz işaretlidir."""
    def patla(*a, **k):
        raise AssertionError("üretim yolu karşılaştırma modülünü çağırdı")
    for ad in ("karsilastir", "birim_fiyatlar"):
        monkeypatch.setattr(ek, ad, patla)
    try:
        taban = _uretim_2027(segment)
    except Exception as e:   # tanımsız segment adı: bu ortamda yok — atla (yanlış PASS yazma)
        pytest.skip(f"segment {segment!r} bu tabanda tanımlı değil: {e}")
    adlar = _ortam_adlari()
    assert len(adlar) >= 10
    for deger in (ek.ADAY_METIN, ek.ADAY_DEVAM, "1"):
        for ad in adlar:
            monkeypatch.setenv(ad, deger)
        monkeypatch.setenv("PVQ_EDT_2027_FORMUL", deger); monkeypatch.setenv("PVQ_EDT_2027", deger)
        f = _uretim_2027(segment)
        pd.testing.assert_frame_equal(f, taban)
    assert bool(taban["belirsiz_2027"].all())
    if segment in (None, "lisansli_serbest"):
        for s, (_, r) in zip(V["edt"], taban.iterrows()):
            tutar = s["edm"] * (r["p_neg"] if s["edm"] < 0 else r["p_poz"])
            assert tutar == pytest.approx(s["devam_2026"], abs=TOL), s["id"]


def test_mt504_islev_imzasi_tarih_santral_ya_da_ayar_almaz():
    import inspect
    imza = inspect.signature(ek.karsilastir)
    assert list(imza.parameters) == ["saatler", "parametreler"]
    assert not {"gun", "tarih", "santral", "plant_id", "segment", "ayar"} & set(imza.parameters)


def test_mt504_sicilde_hicbir_aday_2027_icin_dogrulanmis_degil():
    metin = json.dumps(ks.tablo(), ensure_ascii=False, default=str)
    assert len(ks.tablo()) >= 10
    assert ek.ADAY_METIN not in metin and ek.ADAY_DEVAM not in metin
    kaynak = (KOK / "src/pvquant/ext/turkiye/kural_sicili.py").read_text(encoding="utf-8")
    assert ek.ADAY_METIN not in kaynak and ek.ADAY_DEVAM not in kaynak and MODUL not in kaynak


def test_mt505_durum_kurum_teyidi_bekliyor_tek_sonuc_kesin_degil():
    o = ek.karsilastir(SAATLER)
    assert o["durum"] == "kurum teyidi bekliyor" and o["kesin"] is False and o["kesin_aday"] is None
    assert set(o["adaylar"]) == {ek.ADAY_DEVAM, ek.ADAY_METIN}          # tek sonuç yok: iki aday birlikte
    for a in o["adaylar"].values():
        assert a["durum"] == "kurum teyidi bekliyor" and a["kesin"] is False
    for anahtar in ("tutar_tl", "edt_tl", "sonuc_tl", "toplam_tl", "net_tl"):
        assert anahtar not in o                                           # üst düzeyde tek bir «sonuç» alanı yok
    duz = json.dumps(o, ensure_ascii=False).lower()
    assert not re.search(r"kazanç|kazanc|tasarruf|avantaj|getiri|kâr", duz)                # fark hiçbir yerde olumlu sonuç diye adlandırılmaz
    assert not [k for k in o if re.search(r"kazanc|tasarruf|avantaj|getiri", k)]
    assert "olumlu ya da olumsuz bir sonuç olarak adlandırılmaz" in o["fark_notu"]
    kaynak = (KOK / "src/pvquant/ext/turkiye" / f"{MODUL}.py").read_text(encoding="utf-8").lower()
    assert not re.search(r"kazanç|tasarruf|kurtar", kaynak)                                  # ürün dil kuralı (F-09) modül kaynağında da geçerli


@pytest.mark.parametrize("yon", [None, "", "bilinmiyor", float("nan")])
def test_mt506_sistem_yonu_eksik_saat_hesaplanmaz_sifir_yazilmaz(yon):
    saatler = SAATLER + [{"id": "E1", "edm": -10, "nptf": 2000, "smf": 2400, "yon": yon}]
    o = ek.karsilastir(saatler); tam = ek.karsilastir(SAATLER)
    assert o["eksik"] == [{"id": "E1", "neden": "sistem yönü yok"}] and o["eksik_saat"] == 1
    assert [r["id"] for r in o["saatlik"]] == ["S1", "S2", "S3", "S4", "S5"]      # E1 için 0'lı satır YOK
    assert o["adaylar"] == tam["adaylar"] and o["fark_net_tl"] == tam["fark_net_tl"] and o["hesaplanan_saat"] == 5


def test_mt506_fiyat_ya_da_miktar_eksik_saat_de_hesaplanmaz():
    o = ek.karsilastir([{"id": "F1", "edm": -10, "nptf": None, "smf": 2400, "yon": "acik"},
                        {"id": "F2", "edm": None, "nptf": 2000, "smf": 2400, "yon": "acik"},
                        {"id": "F3", "edm": -10, "nptf": 2000, "smf": float("nan"), "yon": "acik"}])
    assert [e["neden"] for e in o["eksik"]] == ["fiyat yok", "dengesizlik miktarı yok", "fiyat yok"]
    assert o["saatlik"] == [] and o["hesaplanan_saat"] == 0
    assert all(a["net_tl"] == 0.0 and a["kesin"] is False for a in o["adaylar"].values())


def test_sifir_dengesizlik_hesaplanir_ve_ayrismaz():
    (r,) = ek.karsilastir([{"id": "Z", "edm": 0, "nptf": 7500, "smf": 6000, "yon": "acik"}])["saatlik"]
    assert r["edt_2026_devam_tl"] == 0.0 and r["edt_2027_metin_tl"] == 0.0 and r["ayrisir"] is False


def test_bilinmeyen_aday_reddedilir():
    from decimal import Decimal as D
    with pytest.raises(ValueError):
        ek.birim_fiyatlar("edt_2027_kesin", D(1), D(1), D(1), "acik", ek.Parametreler())
