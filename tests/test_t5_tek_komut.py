"""T5 — tek komutluk değerlendirme (scripts/t5_degerlendir.py): A–H sonuç üretir, çıktı belirleyicidir, değişken alanlar ayrı dosyadadır.
DB yok, ağ yok. Sonuçlar sentetik / kabul verisidir ve öyle etiketlenir."""
from __future__ import annotations

import importlib.util
import json
import re
from pathlib import Path

import pytest

KOK = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("t5_degerlendir", KOK / "scripts" / "t5_degerlendir.py")
td = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(td)


@pytest.fixture(scope="module")
def iki_calisma(tmp_path_factory):
    a, b = tmp_path_factory.mktemp("t5a"), tmp_path_factory.mktemp("t5b")
    return (a, td.calistir(a)), (b, td.calistir(b))


def test_sekiz_paket_sonuc_uretir_ve_cikis_kodu_sifir(iki_calisma):
    (a, kod), _ = iki_calisma
    d = json.loads((a / "t5_degerlendirme.json").read_text(encoding="utf-8"))
    assert kod == 0 and list(d["paketler"]) == list("ABCDEFGH")
    assert all(p["durum"] == "tamam" and p["ad"] == td.PAKET_ADI[h] and "veri" in p for h, p in d["paketler"].items())
    assert sorted(x.name for x in a.iterdir()) == [*(f"paket_{h}.json" for h in "ABCDEFGH"), "t5_calisma.json", "t5_degerlendirme.json", "t5_degerlendirme.sha256"]
    for h in "ABCDEFGH":
        assert json.loads((a / f"paket_{h}.json").read_text(encoding="utf-8")) == d["paketler"][h]


def test_cikti_belirleyici_degisken_alanlar_ayri(iki_calisma):
    (a, _), (b, _) = iki_calisma
    ham_a, ham_b = (a / "t5_degerlendirme.json").read_bytes(), (b / "t5_degerlendirme.json").read_bytes()
    assert ham_a == ham_b, "aynı kod + aynı girdi → bayt bayt aynı sonuç"
    assert (a / "t5_degerlendirme.sha256").read_text() == (b / "t5_degerlendirme.sha256").read_text()
    c = json.loads((a / "t5_calisma.json").read_text(encoding="utf-8"))
    assert {"baslangic_utc", "toplam_sure_sn", "paket_sure_sn", "surumler", "sonuc_sha256", "paket_sha256", "komut"} <= set(c)
    assert c["sonuc_sha256"] == (a / "t5_degerlendirme.sha256").read_text().split()[0]
    metin = ham_a.decode("utf-8")
    for degisken in ("toplam_sure_sn", "baslangic_utc", "platform", "/tmp/", "/home/"):
        assert degisken not in metin, f"değişken alan sonuç dosyasında: {degisken}"
    assert not re.search(r"\bNaN\b|Infinity", metin)


def test_sonuclar_veri_turunu_tasir_ve_kabul_verisi_tutar(iki_calisma):
    (a, _), _ = iki_calisma
    p = json.loads((a / "t5_degerlendirme.json").read_text(encoding="utf-8"))["paketler"]
    assert p["A"]["kabul_tutuyor"] is True and p["A"]["kabul_yalniz_asli"]["karar"]["durum"] == "beklemede"     # tek gün: karar beklemede
    assert set(p["A"]["kurallar"]) == {"ana_karne", "golge_kova", "program"}
    assert p["B"]["sonuc"]["uclu"]["mod"]["C"]["tl"] < p["B"]["sonuc"]["uclu"]["mod"]["A"]["tl"]
    assert p["C"]["senaryolar"]["hatasiz"]["nedenler"][0]["hata_kwh"] == pytest.approx(0.0, abs=1e-6)
    assert p["C"]["senaryolar"]["isinim_yuzde15_fazla"]["nedenler"][0]["neden"] == "isinim_ve_hava_tahmini"
    assert p["D"]["tarihce_gun"]["0"]["onerilen_mod"] == "A" and p["D"]["tarihce_gun"]["90"]["onerilen_mod"] == "B"
    assert p["E"]["tur"]["kanit_turu"] == "tarihsel_kaynak_degerlendirmesi"
    assert p["F"]["e_turu_baglandi"] is True and p["F"]["v1_1_dosyalari"] == [] and p["F"]["degerlendirme"]["surum_yukseltme"] is not None
    assert len(p["F"]["degerlendirme"]["hucreler"]) == 21
    assert set(p["G"]["senaryo_kiyasi"]["senaryolar"]) >= {"kapali", "yalniz_kar", "yalniz_kirlenme", "birlikte"}
    assert p["H"]["ileri_degerlendirme"]["karar"]["sonuc"] in ("fark_yok", "aday_daha_iyi", "mevcut_daha_iyi", "yalniz_genisleme", "kanit_yetersiz")
    kunyeler = [p["B"]["sonuc"]["kunye"], p["E"]["tur"]["kunye"], p["G"]["senaryo_kiyasi"]["kunye"], p["H"]["ileri_degerlendirme"]["kunye"]]
    assert all(k["veri_turu"] == "sentetik" for k in kunyeler), "sentetik sonuç gerçek saha kanıtı gibi etiketlenmez"


def test_paket_secimi_ve_hatali_arguman(tmp_path, capsys):
    assert td.main(["--cikti", str(tmp_path), "--paket", "a,f"]) == 0
    d = json.loads((tmp_path / "t5_degerlendirme.json").read_text(encoding="utf-8"))
    assert list(d["paketler"]) == ["A", "F"] and d["paketler"]["F"]["e_turu_baglandi"] is True      # F tek başına istenirse E turunu kendisi üretir
    with pytest.raises(SystemExit):
        td.main(["--cikti", str(tmp_path), "--paket", "Z"])
    with pytest.raises(SystemExit):
        td.main(["--cikti", str(tmp_path), "--kurulus", "x"])                                       # saha kipi dört alanı birlikte ister
    capsys.readouterr()


def test_bir_paket_duserse_cikis_kodu_bir_ve_otekiler_yine_yazilir(tmp_path, monkeypatch):
    def patla():
        raise RuntimeError("deneme hatası")
    monkeypatch.setattr(td, "paket_b", patla)
    assert td.calistir(tmp_path, ("A", "B")) == 1
    d = json.loads((tmp_path / "t5_degerlendirme.json").read_text(encoding="utf-8"))["paketler"]
    assert d["A"]["durum"] == "tamam" and d["B"] == {"ad": td.PAKET_ADI["B"], "durum": "hata", "hata": "RuntimeError: deneme hatası"}
