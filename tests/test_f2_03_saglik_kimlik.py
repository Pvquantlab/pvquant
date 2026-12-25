"""F2_03 (24.12.2026) — `ops/kontrol/saglik.sh` commit kimliği: tam (40 hane) yazım, uzunluktan bağımsız karşılaştırma, geçersiz kimliğin ayrı bildirimi.

İki katman: (1) saf çekirdek `saglik_kimlik.karar`; (2) betiğin uçtan uca koşusu — sahte docker / curl / git / openssl ile (ağ ve veritabanı yok;
`test_ops_f1.py` ile aynı yöntem, düzenek burada yeniden kurulur: test dosyaları birbirini içe aktarmaz). Değerlendirme çekirdeği (`degerlendir.py`,
B01'in dosyası) bu yamada DEĞİŞMEZ; testler onun değişmeyen künye koşuluyla birlikte doğru hükmü üretildiğini sınar."""
from __future__ import annotations

import importlib.util
import json
import os
import stat
import subprocess
from pathlib import Path

import pytest

KOK = Path(__file__).resolve().parents[1]
OPS = KOK / "ops"
TAM = "d00321f40efb03d0710f423c688be254e68caded"     # 40 hane (sentetik örnek: herhangi bir commit kimliği)
BASKA = "4a2bf87c19e0d5a6b7c8d9e0f1a2b3c4d5e6f708"

_spec = importlib.util.spec_from_file_location("saglik_kimlik", OPS / "kontrol" / "saglik_kimlik.py")
sk = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(sk)


# ---------- saf çekirdek ----------
@pytest.mark.parametrize("head,kunye,durum,sha", [
    (TAM, f"v2.694-3-g{TAM}", "esit", TAM),                       # iki kimlik de tam: birebir eşitlik
    (TAM, f"v2.694-3-g{TAM[:7]}", "onek", TAM[:7]),               # künye 7 hane
    (TAM, f"v2.694-3-g{TAM[:8]}", "onek", TAM[:8]),               # künye 8 hane (kısaltma uzunluğu ayrışmış — eski FAIL)
    (TAM, f"v2.694-3-g{TAM[:12]}", "onek", TAM[:12]),
    (TAM[:7], f"v2.694-3-g{TAM[:10]}", "onek", TAM[:10]),         # sunucu kısa, künye uzun: ortak 7 hane
    (TAM.upper(), f"v2.694-3-g{TAM[:7]}", "onek", TAM[:7]),       # büyük harf ve boşluk kimliği değiştirmez
    (f"  {TAM}\n", f"surum-g{TAM[:9].upper()}", "onek", TAM[:9]),
    (TAM, f"v2.694-3-g{BASKA[:7]}", "farkli", TAM[:7]),           # gerçek uyuşmazlık: aynı uzunlukta yan yana
    (TAM, f"v2.694-3-g{BASKA}", "farkli", TAM),
    (TAM, f"v2.694-3-g{TAM[:6]}0{TAM[7:10]}", "farkli", TAM[:10]),   # yedinci hanede fark
])
def test_karar_gecerli_kimlikler(head, kunye, durum, sha):
    k = sk.karar(head, kunye)
    assert (k["kimlik_durum"], k["sha"]) == (durum, sha)
    assert k["sha_tam"] == sk.sha_temiz(head)
    # değişmeyen değerlendirme koşulu (`kunye.endswith("g" + sha)`) yalnız aynı commit'te geçer
    assert (bool(k["sha"]) and kunye.strip().lower().endswith("g" + k["sha"])) is (durum in ("esit", "onek"))


@pytest.mark.parametrize("head", ["", None, "HEAD", "fatal: not a git repository", TAM[:6], TAM + "0", "g" + TAM[:7], "zzzzzzz"])
def test_gecersiz_head_farkli_sayilmaz(head):
    k = sk.karar(head, f"v2.694-3-g{TAM[:7]}")
    assert k == {"sha_tam": "", "kunye_sha": TAM[:7], "kimlik_durum": "head_gecersiz", "sha": ""}
    assert "sürüm farkı bulgusu değildir" in sk.not_satiri(k) and "FARKLI" not in sk.not_satiri(k)


@pytest.mark.parametrize("kunye,durum", [("", "kunye_yok"), (None, "kunye_yok"), ("   ", "kunye_yok"), ("v2.694", "kunye_gecersiz"),
                                         ("v2.694-3-gXYZ1234", "kunye_gecersiz"), (f"v2.694-3-g{TAM[:6]}", "kunye_gecersiz"),
                                         (TAM[:7], "kunye_gecersiz"), (f"v2.694-3-g{TAM[:7]}-dirty", "kunye_gecersiz")])
def test_kunye_yok_ya_da_gecersiz_ayri_durum(kunye, durum):
    k = sk.karar(TAM, kunye)
    assert k["kimlik_durum"] == durum and k["sha_tam"] == TAM and k["kunye_sha"] == "" and k["sha"] == TAM[:7]
    assert not str(kunye or "").strip().lower().endswith("g" + k["sha"])   # koşul kalır (künye doğrulanamadı), ama neden «farklı» değildir


def test_not_satiri_tam_kimligi_yazar_ve_ham_girdiyi_yazmaz():
    assert sk.not_satiri(sk.karar(TAM, f"x-g{TAM[:8]}")) == (
        f"Kimlik denetimi: sunucu HEAD ile künye aynı commit (ortak uzunlukta önek eşit). Sunucu HEAD: {TAM}; künyedeki kimlik: {TAM[:8]}.")
    assert "FARKLI commit" in sk.not_satiri(sk.karar(TAM, f"x-g{BASKA[:7]}"))
    kotu = sk.not_satiri(sk.karar("fatal: gizli/yol/.git bulunamadı", "x-g1234567"))
    assert "gizli" not in kotu and "Sunucu HEAD: yok" in kotu          # hata metni rapora taşınmaz
    assert "çalışmadı" in sk.not_satiri({})                             # ölçüm yoksa uydurma durum yazılmaz


# ---------- uçtan uca: sahte komutlarla saglik.sh ----------
def _shim(d: Path, ad: str, govde: str) -> None:
    p = d / ad
    p.write_text("#!/usr/bin/env bash\n" + govde)
    p.chmod(p.stat().st_mode | stat.S_IEXEC)


def _kos(tmp: Path, head_cikti: str, kunye: str | None, git_kod: int = 0) -> tuple[subprocess.CompletedProcess, dict, str, list[dict]]:
    shim = tmp / "shim"; shim.mkdir()
    (tmp / "pvq").mkdir(); (tmp / "pvq" / "docker-compose.yml").write_text("services: {}\n")
    (tmp / "sql.txt").write_text("sql.nabiz_yas_dk=5\n")
    (tmp / "head.txt").write_text(head_cikti)
    _shim(shim, "flock", "exit 0\n")
    _shim(shim, "timeout", 'shift; exec "$@"\n')
    # yalnız TAM kimlik istenir: `--short` çağrısı (eski davranış) ayrı işaretlenir
    _shim(shim, "git", f'case "$*" in *--short*) echo KISA_CAGRI;; *rev-parse*) cat "{tmp}/head.txt"; exit {git_kod};; *branch*) echo faz2-bagimsiz-yayin;; esac\n')
    baslik = "" if kunye is None else f'x-pvq-yazilim: {kunye}\\r\\n'
    _shim(shim, "curl", f'case "$*" in *-o*) printf 200;; *-sI*) printf "HTTP/2 200\\r\\n{baslik}";; esac\n')
    _shim(shim, "openssl", 'case "$1" in s_client) exit 0;; x509) echo "notAfter=Mar  9 00:00:00 2027 GMT";; esac\n')
    _shim(shim, "docker", r'''
a="$*"
case "$a" in
  *" ps "*) printf "api running healthy\ncaddy running \ndb running healthy\nweb running \nworker running \n";;
  *"exec -T db psql"*) cat >/dev/null; cat "$SAHTE_SQL";;
  *"api python"*) { cat; echo "---"; } >> "$SAHTE_POSTA"; echo "posta ok";;
  *" logs "*) :;;
esac
''')
    env = {**os.environ, "PATH": f"{shim}:{os.environ['PATH']}", "OPS_KOD": str(OPS), "OPS_KOK": str(tmp / "kok"), "OPS_CONF": str(tmp / "ops.env"),
           "PVQ_DIZIN": str(tmp / "pvq"), "SAHTE_SQL": str(tmp / "sql.txt"), "SAHTE_POSTA": str(tmp / "posta.log")}
    (tmp / "ops.env").write_text((OPS / "ops.env.ornek").read_text())
    p = subprocess.run(["bash", str(OPS / "kontrol" / "saglik.sh")], env=env, capture_output=True, text=True)
    gun = next((tmp / "kok" / "bulgu").iterdir())
    olcum = dict(s.split("=", 1) for s in (gun / "saglik.olcum").read_text().splitlines() if "=" in s and not s.startswith("konteyner="))
    rapor = next((tmp / "kok" / "rapor").glob("*-saglik-son.md")).read_text()
    # sağlık bulgusu JSONL'de yalnız geçmeyen kontrol adlarını taşır; değer ve beklenen rapor tablosundadır (| Kontrol | Hüküm | Değer | Beklenen |)
    satirlar = [[h.strip() for h in s.strip().strip("|").split("|")] for s in rapor.splitlines() if s.startswith("| ")]
    bulgular = [{"kontrol": h[0], "hukum": h[1], "deger": h[2], "beklenen": h[3]} for h in satirlar if len(h) == 4 and h[1] in ("PASS", "FAIL", "BULGU", "BILGI")]
    gecmeyen = json.loads((gun / "saglik.jsonl").read_text().splitlines()[-1])["fails"]
    assert sorted(b["kontrol"] for b in bulgular if b["hukum"] in ("FAIL", "BULGU")) == sorted(gecmeyen)
    return p, olcum, rapor, bulgular


def _kunye_bulgusu(bulgular: list[dict]) -> dict:
    return next(b for b in bulgular if b["kontrol"] == "kunye")


LINUX = os.uname().sysname == "Linux"
pytestmark_e2e = pytest.mark.skipif(not LINUX, reason="saglik.sh GNU date ister (sertifika günü); uçtan uca koşu yalnız Linux'ta")


@pytestmark_e2e
@pytest.mark.parametrize("hane", [7, 8, 10, 12, 40])
def test_saglik_sh_ayni_commit_kisaltma_uzunlugundan_bagimsiz_pass(tmp_path, hane):
    """Künyedeki kısaltma kaç hane olursa olsun aynı commit PASS; ölçümde tam kimlik yazılı. Eski betikte 7 dışındaki uzunluklar FAIL veriyordu."""
    p, olcum, rapor, bulgular = _kos(tmp_path, TAM + "\n", f"fable5-baslangic-518-g{TAM[:hane]}")
    assert p.returncode == 0, p.stdout + p.stderr
    assert " PASS " in p.stdout and "gonder=False" in p.stdout
    assert olcum["sha_tam"] == TAM and olcum["kimlik_durum"] == ("esit" if hane == 40 else "onek") and olcum["sha"] == TAM[:hane]
    assert "KISA_CAGRI" not in json.dumps(olcum), "kimlik `--short` ile okunmamalı"
    assert _kunye_bulgusu(bulgular)["hukum"] == "PASS"
    assert f"Sunucu HEAD: {TAM}" in rapor and "aynı commit" in rapor


@pytestmark_e2e
def test_saglik_sh_gercek_uyusmazlik_fail(tmp_path):
    p, olcum, rapor, bulgular = _kos(tmp_path, TAM + "\n", f"fable5-baslangic-517-g{BASKA[:7]}")
    assert p.returncode == 1 and " FAIL " in p.stdout
    assert olcum["kimlik_durum"] == "farkli" and olcum["sha"] == TAM[:7] and olcum["sha_tam"] == TAM
    b = _kunye_bulgusu(bulgular)
    assert b["hukum"] == "FAIL" and b["deger"].endswith("g" + BASKA[:7]) and b["beklenen"] == "…g" + TAM[:7]   # iki kısaltma aynı uzunlukta, yan yana
    assert "FARKLI commit" in rapor and f"künyedeki kimlik: {BASKA[:7]}" in rapor


@pytestmark_e2e
@pytest.mark.parametrize("head_cikti,git_kod", [("", 128), ("fatal: not a git repository\n", 128), ("HEAD\n", 0), (TAM[:5] + "\n", 0)])
def test_saglik_sh_gecersiz_kimlik_ayri_bildirilir_farkli_denmez(tmp_path, head_cikti, git_kod):
    """Sunucu kimliği okunamıyorsa betik durmaz; hüküm FAIL kalır ama rapor nedenini «geçersiz kimlik» diye söyler, «farklı commit» demez."""
    p, olcum, rapor, bulgular = _kos(tmp_path, head_cikti, f"fable5-baslangic-518-g{TAM[:7]}", git_kod)
    assert p.returncode == 1 and " FAIL " in p.stdout and "betik hatası" not in p.stdout + p.stderr
    assert olcum["kimlik_durum"] == "head_gecersiz" and olcum["sha"] == "" and olcum["sha_tam"] == ""
    b = _kunye_bulgusu(bulgular)
    assert b["hukum"] == "FAIL" and b["beklenen"] == "…g"          # beklenen kimlik boş: uydurma kısaltma yazılmaz
    assert "okunamadı ya da geçersiz" in rapor and "FARKLI commit" not in rapor and "fatal" not in rapor
    assert not list((tmp_path / "kok" / "bulgu").glob("*/saglik.hata.jsonl")), "kimlik okunamaması betik hatası (ERR tuzağı) üretmemeli"


@pytestmark_e2e
def test_saglik_sh_kunye_yoksa_fail_ve_ayri_durum(tmp_path):
    p, olcum, rapor, bulgular = _kos(tmp_path, TAM + "\n", None)
    assert p.returncode == 1
    assert olcum["kimlik_durum"] == "kunye_yok" and olcum["sha_tam"] == TAM
    assert _kunye_bulgusu(bulgular)["hukum"] == "FAIL" and "künye okunamadı" in rapor


def test_b01_dosyalarina_dokunulmadi_ve_yardimci_kur_sh_ile_gider():
    """Yama `saglik.sh` ve kendi yardımcısıyla sınırlı: değerlendirmenin künye koşulu aynı; yardımcı `kur.sh`nin kopyaladığı kümede (kontrol/*.py)."""
    deg = (OPS / "kontrol" / "degerlendir.py").read_text(encoding="utf-8")
    assert 'b.kosul("kunye", bool(sha) and kunye.endswith("g" + sha), kunye or "yok", f"…g{sha}")' in deg
    saglik = (OPS / "kontrol" / "saglik.sh").read_text(encoding="utf-8")
    assert "rev-parse --short" not in saglik and 'rev-parse HEAD 2>/dev/null || true' in saglik
    assert 'saglik_kimlik.py" olc --head "$HEAD_HAM" --olcum "$OLCUM" >> "$OLCUM"' in saglik and 'saglik_kimlik.py" not --olcum "$OLCUM"' in saglik
    kur = (OPS / "kur.sh").read_text(encoding="utf-8")
    assert '"$KAYNAK"/kontrol/*.py' in kur
    assert subprocess.run(["bash", "-n", str(OPS / "kontrol" / "saglik.sh")]).returncode == 0
