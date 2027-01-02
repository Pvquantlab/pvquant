"""B01 — CI izleme raporunda yayın dalı ile sunucu commit kimliğinin karşılaştırılması.

Kusur: `ci.sh` sunucu kimliğini `git rev-parse --short` ile (uzunluğu depoya göre değişir: 7, 8 ya da daha uzun), yayın dalı kimliğini API yanıtından elle 7 haneye
keserek yazıyordu; `degerlendir.py` ikisini düz metin eşitliğiyle karşılaştırdığı için aynı commit «yayın dalı d00321f / sunucu d00321f4» diye sahte BULGU üretiyordu.
Gerçek ağ, GitHub ya da sunucu yok: değerlendirme alt süreçte, betik sahte komutlarla koşar."""
from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_ops_f1 import _shim
from test_ops_f2f3 import GOLGE_PASS, OPS, _deg, _f2_ortam

TAM = "d00321f40efb03d0710f423c688be254e68caded"
KOSU = "kosu=Dağıtım|completed|success|d00321f|faz2-bagimsiz-yayin|2026-12-19T23:35:01Z|workflow_dispatch\n"


def _ci(tmp_path, sunucu: str, yayin: str):
    return _deg("ci", f"sunucu_sha={sunucu}\nyayin_dali_sha={yayin}\nacik_pr=0 \n{KOSU}", tmp_path)


def _modul():
    spec = importlib.util.spec_from_file_location("ops_degerlendir_b01", OPS / "kontrol" / "degerlendir.py")
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    return m


@pytest.mark.parametrize("sunucu,yayin", [
    ("d00321f4", "d00321f"),            # 06:00Z raporundaki vaka: sunucu 8 hane, yayın dalı 7 hane
    ("d00321f", "d00321f4"),
    (TAM, "d00321f"), ("d00321f4", TAM), (TAM, TAM),
    ("D00321F4", "d00321f"),            # büyük harf
    (" d00321f4 ", "d00321f"),          # çevresinde boşluk
    (TAM[:12], TAM[:10]),
])
def test_ayni_commit_farkli_uzunlukta_yazilinca_bulgu_uretilmez(tmp_path, sunucu, yayin):
    h, b, _ = _ci(tmp_path, sunucu, yayin)
    k = b["yayin_dali_vs_sunucu"]
    assert h == "PASS" and k["hukum"] == "BILGI" and k["deger"] == "yayın dalı d00321f / sunucu d00321f" and "yayin_dali_sha_gecersiz" not in b


@pytest.mark.parametrize("sunucu,yayin", [
    ("d00321f4", "1111111"),            # ilk 7 hanede ayrılıyor
    ("d00321f4", "d00321f5"),           # ortak 8 hanenin sonuncusunda ayrılıyor: 7 haneye kesip «eşit» demek YANLIŞ olurdu
    (TAM, TAM[:39] + "e"),              # tam kimlikte yalnız son hane farklı
    (TAM, "d00321f5"),
])
def test_farkli_commit_yine_bulgu(tmp_path, sunucu, yayin):
    h, b, _ = _ci(tmp_path, sunucu, yayin)
    assert h == "BULGU" and b["yayin_dali_vs_sunucu"]["hukum"] == "BULGU" and "dağıtım bekleyen" in b["yayin_dali_vs_sunucu"]["beklenen"]


@pytest.mark.parametrize("sunucu,yayin", [
    ("", "d00321f"),                    # sunucu kimliği okunamadı (boş)
    ("HEAD", "d00321f"), ("d0032", "d00321f"),          # ad ya da 7 haneden kısa
    ("d00321f", "fatal: not a git repository"), ("d00321g", "d00321f"),      # hata metni; onaltılık olmayan hane
    (TAM + "0", TAM),                   # 40 haneden uzun
])
def test_bos_ya_da_gecersiz_kimlik_karsilastirilmaz_ayri_bulgu_olur(tmp_path, sunucu, yayin):
    h, b, _ = _ci(tmp_path, sunucu, yayin)
    assert "yayin_dali_vs_sunucu" not in b                                      # «farklı» denmez (nedeni o değil)…
    g = b["yayin_dali_sha_gecersiz"]
    assert h == "BULGU" and g["hukum"] == "BULGU" and "7–40 haneli" in g["beklenen"]       # …ama gizlenmez de


def test_yayin_dali_kimligi_yoksa_karsilastirma_satiri_hic_yazilmaz(tmp_path):
    h, b, _ = _deg("ci", f"sunucu_sha={TAM}\nacik_pr=0 \n{KOSU}", tmp_path)       # dal sorgusu yanıt vermedi: eski davranış aynen
    assert h == "PASS" and "yayin_dali_vs_sunucu" not in b and "yayin_dali_sha_gecersiz" not in b


def test_saf_yardimcilar():
    m = _modul()
    assert m.sha_ayni("d00321f", "d00321f4") is True and m.sha_ayni(TAM, TAM) is True and m.sha_ayni(TAM, TAM[:39] + "e") is False
    assert m.sha_ayni("d00321f4", "d00321f5") is False and m.sha_ayni("D00321F", TAM) is True
    for kotu in ("", None, "HEAD", "d0032", "zzzzzzz", TAM + "0", "d00321f g"):
        assert m.sha_temiz(kotu) is None and m.sha_ayni(kotu, TAM) is None and m.sha_ayni(TAM, kotu) is None
    assert m.sha_goster(TAM) == "d00321f" and m.sha_goster("d00321f4") == "d00321f" and m.sha_goster("") == "«boş»" and m.sha_goster("HEAD") == "«HEAD»"


def test_ci_sh_tam_kimlik_yazar_kisaltmayi_betikte_yapmaz():
    betik = (OPS / "kontrol" / "ci.sh").read_text(encoding="utf-8")
    assert 'olc sunucu_sha "$(git -C "$PVQ_DIZIN" rev-parse HEAD)"' in betik and "rev-parse --short" not in betik
    assert 'print(json.load(sys.stdin)["commit"]["sha"])' in betik and '["commit"]["sha"][:7]' not in betik


def test_ci_sh_uctan_uca_sunucu_sekiz_hane_verse_de_sahte_bulgu_yok(tmp_path):
    """Sahte git, kısaltma istenirse 8 hane verir (canlıdaki durum); yayın dalı yanıtı 40 hanedir ve aynı commit'tir."""
    env = _f2_ortam(tmp_path, None, sql_metin=GOLGE_PASS)
    _shim(tmp_path / "shim", "git", 'case "$*" in *rev-parse*--short*) echo 68f2dc5a;; *rev-parse*) echo 68f2dc5aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa;; *branch*) echo faz2-bagimsiz-yayin;; esac\n')
    p = subprocess.run(["bash", str(OPS / "kontrol" / "ci.sh")], env=env, capture_output=True, text=True)
    assert p.returncode == 0, p.stderr + p.stdout
    gun = next((tmp_path / "kok" / "bulgu").iterdir())
    k = {x["kontrol"]: x for x in json.loads((gun / "ci.json").read_text())["bulgular"]}
    assert k["yayin_dali_vs_sunucu"]["hukum"] == "BILGI" and k["yayin_dali_vs_sunucu"]["deger"] == "yayın dalı 68f2dc5 / sunucu 68f2dc5" and "yayin_dali_sha_gecersiz" not in k
    olcum = (gun / "ci.olcum").read_text()
    assert "sunucu_sha=68f2dc5aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa" in olcum and "yayin_dali_sha=68f2dc5aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa" in olcum
