"""Operasyon Ajanı F1 (09.12.2026) — deterministik D5/sağlık betikleri: değerlendirme çekirdeği, tekilleme, sahte
docker/curl/git/openssl ile uçtan uca betik koşusu, kurucu kuru koşu, systemd/SQL dosya sözleşmeleri. DB ve ağ yok."""
from __future__ import annotations

import json
import os
import stat
import subprocess
import sys
from pathlib import Path

import pytest

KOK = Path(__file__).resolve().parents[1]
OPS = KOK / "ops"
DEGERLENDIR = OPS / "kontrol" / "degerlendir.py"
SHA = "68f2dc5"

SQL_PASS = """sql.alembic=v2683_faz9_guvenlik
sql.yayin_kosu=3
sql.yayin_kunye_eski=0
sql.yayin_c=0
sql.musteri_c_toplam=0
sql.artefaktli_musteri=0
sql.aktivasyon=0
sql.aktif_sampiyon=0
sql.konformal_qhat=Karapınar RT-2579:-0.7%kWp;Kıvanç 2 GES:0.5%kWp
sql.santral_yayin=1
sql.golge_ab=2
sql.golge_c=1
sql.golge_job=1
sql.golge_c_sebep=
sql.golge_ilk=2026-12-09 02:00:00+00
sql.politika=53
sql.kosu_toplam=950|2026-12-09 02:00:00+00
sql.nabiz_yas_dk=3
"""
ORTAK_PASS = f"""sha={SHA}
dal=faz2-bagimsiz-yayin
http_kod=200
kunye=fable5-baslangic-518-g{SHA}
konteyner=api running healthy
konteyner=caddy running
konteyner=db running healthy
konteyner=web running
konteyner=worker running
hata_api=0
hata_worker=0
"""
ENV_PASS = "".join(f"env_{s}_PVQUANT_MOD_C_MUSTERI=kapali\nenv_{s}_PVQUANT_GOLGE_ETKIN=acik\nsir_{s}_PVQUANT_CAMS_EMAIL=22\nsir_{s}_PVQ_SENTRY_DSN=96\nsir_{s}_PVQUANT_CDS_KEY=36\n" for s in ("api", "worker"))


def _calistir(kip: str, olcum: str, tmp: Path, simdi: str | None = None, env: dict | None = None) -> tuple[int, dict, str]:
    (tmp / "o").write_text(olcum)
    cmd = [sys.executable, str(DEGERLENDIR), kip, "--olcum", str(tmp / "o"), "--bulgu", str(tmp / "b.json"),
           "--rapor", str(tmp / "r.md"), "--durum", str(tmp / "durum")]
    if simdi:
        cmd += ["--simdi", simdi]
    p = subprocess.run(cmd, capture_output=True, text=True, env={**os.environ, **(env or {})})
    return p.returncode, json.loads(p.stdout), (tmp / "r.md").read_text()


def test_d5_pass(tmp_path):
    kod, karar, rapor = _calistir("d5", ORTAK_PASS + ENV_PASS + SQL_PASS, tmp_path)
    assert kod == 0 and karar == {"hukum": "PASS", "fails": []}
    b = json.loads((tmp_path / "b.json").read_text())
    assert b["hukum"] == "PASS" and {x["kontrol"] for x in b["bulgular"]} >= {"kunye", "alembic", "yayin_mode_c", "mod_c_aktivasyon", "golge_ab", "env_api_musteri_kapali"}
    assert "# PVQuant OPS D5 — PASS" in rapor and "golge_ilk_kosu" in rapor
    kq = next(x for x in b["bulgular"] if x["kontrol"] == "konformal_qhat")   # G2-04: tanı satırı BİLGİ, kapı değil
    assert kq["hukum"] == "BILGI" and "Karapınar RT-2579:-0.7%kWp" in kq["deger"] and "kapı değil" in kq["beklenen"]


@pytest.mark.parametrize("degisiklik, beklenen_fail", [
    (("kunye=fable5-baslangic-518-g" + SHA, "kunye=fable5-baslangic-517-g4a2bf87"), "kunye"),
    (("sql.yayin_c=0", "sql.yayin_c=1"), "yayin_mode_c"),
    (("sql.aktivasyon=0", "sql.aktivasyon=1"), "mod_c_aktivasyon"),
    (("sql.alembic=v2683_faz9_guvenlik", "sql.alembic=v2681_birlesme_modc_faz3"), "alembic"),
    (("env_api_PVQUANT_MOD_C_MUSTERI=kapali", "env_api_PVQUANT_MOD_C_MUSTERI=acik"), "env_api_musteri_kapali"),
    (("sql.golge_ab=2", "sql.golge_ab=1"), "golge_ab"),
    (("sql.golge_job=1", "sql.golge_job=0"), "golge_job"),
    (("sql.yayin_kosu=3", "sql.yayin_kosu=0"), "yayin_kosusu"),
    (("konteyner=api running healthy", "konteyner=api running unhealthy"), "konteyner_api"),
    (("sql.nabiz_yas_dk=3", "sql.nabiz_yas_dk=45"), "worker_nabzi_dk"),
])
def test_d5_fail_durumlari(tmp_path, degisiklik, beklenen_fail):
    olcum = (ORTAK_PASS + ENV_PASS + SQL_PASS).replace(*degisiklik)
    kod, karar, _ = _calistir("d5", olcum, tmp_path)
    assert kod == 1 and karar["hukum"] == "FAIL" and beklenen_fail in karar["fails"]


def test_d5_golge_c_yoksa_bulgu_fail_degil(tmp_path):
    olcum = (ORTAK_PASS + ENV_PASS + SQL_PASS).replace("sql.golge_c=1", "sql.golge_c=0").replace("sql.golge_c_sebep=", "sql.golge_c_sebep=hibrit_artefakt_onaysiz")
    kod, karar, rapor = _calistir("d5", olcum, tmp_path)
    assert kod == 0 and karar["hukum"] == "BULGU" and "hibrit_artefakt_onaysiz" in rapor


def test_d5_sql_hatasi_fail(tmp_path):
    kod, karar, _ = _calistir("d5", ORTAK_PASS + ENV_PASS + "sql_hata=psql başarısız\n", tmp_path)
    assert kod == 1 and "sql" in karar["fails"] and "alembic" in karar["fails"]


def test_sanitize_sir_sizmaz(tmp_path):
    kirli = (ORTAK_PASS + ENV_PASS + SQL_PASS).replace("sql.golge_c=1", "sql.golge_c=0") + "kunye=sk-ant-api03-GIZLI123\ndal=kisi@ornek.com\nsql.golge_c_sebep=https://abc:def@o1.ingest.sentry.io/1\n"
    _, _, rapor = _calistir("d5", kirli, tmp_path)
    b = (tmp_path / "b.json").read_text()
    for s in ("sk-ant", "GIZLI123", "ingest.sentry", "kisi@ornek"):
        assert s not in rapor and s not in b
    assert "<anahtar>" in b and "<url>" in b and "<eposta>" in rapor


SAGLIK_PASS = ORTAK_PASS + "disk_yuzde=52\nsert_gun=70\nsql.nabiz_yas_dk=4\n"


def test_saglik_pass_ve_esikler(tmp_path):
    kod, karar, _ = _calistir("saglik", SAGLIK_PASS, tmp_path, simdi="2026-12-09T06:00:00+00:00")
    assert kod == 0 and karar["hukum"] == "PASS" and karar["gonder"] is False
    for degisiklik, fail in [(("disk_yuzde=52", "disk_yuzde=91"), "disk"), (("sert_gun=70", "sert_gun=5"), "sertifika_gun"),
                             (("http_kod=200", "http_kod=000"), "https"), (("konteyner=worker running", "konteyner=worker exited"), "konteyner_worker")]:
        d = tmp_path / fail
        d.mkdir()
        kod, karar, _ = _calistir("saglik", SAGLIK_PASS.replace(*degisiklik), d, simdi="2026-12-09T06:00:00+00:00")
        assert kod == 1 and fail in karar["fails"]


def test_saglik_tekilleme_ardisik_ve_duzelme(tmp_path):
    fail = SAGLIK_PASS.replace("disk_yuzde=52", "disk_yuzde=95")
    adimlar = [(fail, "2026-12-09T06:00:00+00:00", False, ""),          # 1. FAIL: henüz gönderme (ARDISIK=2)
               (fail, "2026-12-09T06:15:00+00:00", True, "KRİTİK"),      # 2. ardışık FAIL: gönder
               (fail, "2026-12-09T07:15:00+00:00", False, ""),          # 6 saat dolmadı: sus
               (fail, "2026-12-09T12:30:00+00:00", True, "KRİTİK"),      # 6 saat sonra tekrar
               (SAGLIK_PASS, "2026-12-09T12:45:00+00:00", True, "düzeldi"),  # düzelme: tek mektup
               (SAGLIK_PASS, "2026-12-09T13:00:00+00:00", False, "")]   # sessiz
    for olcum, simdi, gonder, konu in adimlar:
        _, karar, _ = _calistir("saglik", olcum, tmp_path, simdi=simdi)
        assert karar["gonder"] is gonder, (simdi, karar)
        assert konu in karar["konu"]
    assert len((tmp_path / "b.json").read_text().splitlines()) == 6   # JSONL her koşuda bir satır
    durum = json.loads((tmp_path / "durum" / "saglik.durum.json").read_text())
    assert durum["ardisik"] == 0 and durum["bildirildi"] is False


# ---------- uçtan uca: sahte docker/curl/git/openssl ile betikler ----------
def _shim(d: Path, ad: str, govde: str) -> None:
    p = d / ad
    p.write_text("#!/usr/bin/env bash\n" + govde)
    p.chmod(p.stat().st_mode | stat.S_IEXEC)


def _ortam(tmp: Path, sql_metin: str = SQL_PASS, hata: int = 0) -> dict:
    shim = tmp / "shim"
    shim.mkdir()
    (tmp / "pvq").mkdir()
    (tmp / "pvq" / "docker-compose.yml").write_text("services: {}\n")
    (tmp / "sql.txt").write_text(sql_metin)
    _shim(shim, "flock", "exit 0\n")
    _shim(shim, "timeout", 'shift; exec "$@"\n')
    _shim(shim, "git", f'case "$*" in *rev-parse*) echo {SHA};; *branch*) echo faz2-bagimsiz-yayin;; esac\n')
    _shim(shim, "curl", 'case "$*" in *-o*) printf 200;; *-sI*) printf "HTTP/2 200\\r\\nx-pvq-yazilim: fable5-baslangic-518-g%s\\r\\n" "$SAHTE_SHA";; esac\n')
    _shim(shim, "openssl", 'case "$1" in s_client) exit 0;; x509) echo "notAfter=Mar  9 00:00:00 2027 GMT";; esac\n')
    _shim(shim, "docker", r'''
a="$*"
case "$a" in
  *" ps "*) printf "api running healthy\ncaddy running \ndb running healthy\nweb running \nworker running \n";;
  *"exec -T db psql"*) cat >/dev/null; cat "$SAHTE_SQL";;
  *"exec -T api env"*|*"exec -T worker env"*) printf "PVQUANT_MOD_C_MUSTERI=kapali\nPVQUANT_GOLGE_ETKIN=acik\nPVQUANT_MOD_C_GOLGE=acik\nPVQUANT_CAMS_EMAIL=aaaaaaaaaaaaaaaaaaaaaa\nPVQ_SENTRY_DSN=%s\nPVQUANT_CDS_KEY=%s\n" "$(printf 'x%.0s' $(seq 96))" "$(printf 'y%.0s' $(seq 36))";;
  *"api python"*) { echo "KONU=$(printf '%s\n' "$a" | grep -oE 'KONU=[^ ]+.*' | sed 's/ api python.*//')"; cat; echo "---"; } >> "$SAHTE_POSTA"; echo "posta ok";;
  *" logs "*) i=0; while [ "$i" -lt "$SAHTE_HATA" ]; do echo "ERROR sahte"; i=$((i+1)); done;;
esac
''')
    env = {**os.environ, "PATH": f"{shim}:{os.environ['PATH']}", "OPS_KOD": str(OPS), "OPS_KOK": str(tmp / "kok"),
           "OPS_CONF": str(tmp / "ops.env"), "PVQ_DIZIN": str(tmp / "pvq"), "SAHTE_SQL": str(tmp / "sql.txt"),
           "SAHTE_POSTA": str(tmp / "posta.log"), "SAHTE_SHA": SHA, "SAHTE_HATA": str(hata), "D5_BASLANGIC": "2026-12-09 01:50:00+00"}
    (tmp / "ops.env").write_text((OPS / "ops.env.ornek").read_text())
    return env


def test_d5_sh_uctan_uca_pass(tmp_path):
    env = _ortam(tmp_path)
    p = subprocess.run(["bash", str(OPS / "kontrol" / "d5.sh")], env=env, capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    gun = next((tmp_path / "kok" / "bulgu").iterdir())
    bulgu = json.loads((gun / "d5.json").read_text())
    assert bulgu["hukum"] == "PASS"
    olcum = (gun / "d5.olcum").read_text()
    assert f"sha={SHA}" in olcum and "sir_api_PVQ_SENTRY_DSN=96" in olcum and "xxxxx" not in olcum   # yalnız uzunluk
    posta = (tmp_path / "posta.log").read_text()
    assert "[PVQuant OPS] D5 " in posta and f"PASS ({SHA})" in posta and "# PVQuant OPS D5 — PASS" in posta
    assert (tmp_path / "kok" / "kilit" / "d5.lock").exists()


def test_d5_sh_uctan_uca_fail(tmp_path):
    env = _ortam(tmp_path, sql_metin=SQL_PASS.replace("sql.yayin_c=0", "sql.yayin_c=2"), hata=3)
    p = subprocess.run(["bash", str(OPS / "kontrol" / "d5.sh")], env=env, capture_output=True, text=True)
    assert p.returncode == 1 and "FAIL" in p.stdout
    assert "FAIL (" in (tmp_path / "posta.log").read_text()
    gun = next((tmp_path / "kok" / "bulgu").iterdir())
    b = json.loads((gun / "d5.json").read_text())
    assert any(x["kontrol"] == "yayin_mode_c" and x["hukum"] == "FAIL" for x in b["bulgular"])
    assert any(x["kontrol"] == "gunluk_hata_api" and x["hukum"] == "BULGU" and x["deger"] == "3" for x in b["bulgular"])


def test_saglik_sh_uctan_uca_pass_mektup_yok(tmp_path):
    env = _ortam(tmp_path, sql_metin="sql.nabiz_yas_dk=5\n")
    p = subprocess.run(["bash", str(OPS / "kontrol" / "saglik.sh")], env=env, capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    assert "gonder=False" in p.stdout and not (tmp_path / "posta.log").exists()
    assert json.loads((tmp_path / "kok" / "durum" / "saglik.durum.json").read_text())["son_hukum"] == "PASS"


def test_kur_sh_kuru_ve_gercek_prefix(tmp_path):
    shim = tmp_path / "shim"
    shim.mkdir()
    for ad in ("useradd", "systemctl", "systemd-analyze", "docker", "flock", "timeout", "openssl", "git", "runuser"):
        _shim(shim, ad, 'echo "[shim] $0 $*"\n')
    _shim(shim, "getent", "exit 2\n")   # kullanıcı yok → useradd çağrılır
    _shim(shim, "install", 'args=(); while [ $# -gt 0 ]; do case "$1" in -o|-g) shift 2;; *) args+=("$1"); shift;; esac; done; /usr/bin/install "${args[@]}"\n')
    (tmp_path / "pvq").mkdir()
    (tmp_path / "pvq" / "docker-compose.yml").write_text("services: {}\n")
    env = {**os.environ, "PATH": f"{shim}:{os.environ['PATH']}", "KUR_ROOT_KONTROL": "0", "KUR_SAAT_KONTROL": "0",
           "OPS_KOD": str(tmp_path / "opt"), "OPS_KOK": str(tmp_path / "var"), "OPS_CONF_DIZIN": str(tmp_path / "etc"),
           "SYSTEMD_DIZIN": str(tmp_path / "systemd"), "PVQ_DIZIN": str(tmp_path / "pvq")}
    kuru = subprocess.run(["bash", str(OPS / "kur.sh"), "--kuru", "--rol"], env=env, capture_output=True, text=True)
    assert kuru.returncode == 0, kuru.stderr
    assert "[kuru] useradd --system --no-create-home --shell /usr/sbin/nologin pvqops" in kuru.stdout and "[kuru] psql" in kuru.stdout
    assert not (tmp_path / "opt").exists()   # kuru koşu hiçbir şey yazmaz
    (tmp_path / "systemd").mkdir()
    gercek = subprocess.run(["bash", str(OPS / "kur.sh")], env=env, capture_output=True, text=True)
    assert gercek.returncode == 0, gercek.stderr + gercek.stdout
    assert (tmp_path / "opt" / "kontrol" / "d5.sh").exists() and (tmp_path / "etc" / "ops.env").exists()
    birimler = sorted(p.name for p in (tmp_path / "systemd").iterdir())
    assert len(birimler) == 14 and {"pvq-d5.service", "pvq-d5.timer", "pvq-saglik.service", "pvq-saglik.timer", "pvq-rapor.timer", "pvq-golge.timer", "pvq-ci.timer", "pvq-kimlik.timer", "pvq-dagit.timer"} <= set(birimler)
    assert (tmp_path / "opt" / "ai" / "rapor_yaz.py").exists() and (tmp_path / "etc" / "kimlik.json").exists() and "anthropic.key YOK" in gercek.stdout
    assert "DB rolü atlandı" in gercek.stdout and "enable --now pvq-d5.timer pvq-saglik.timer pvq-golge.timer pvq-ci.timer pvq-kimlik.timer pvq-rapor.timer" in gercek.stdout
    assert oct((tmp_path / "var" / "durum").stat().st_mode & 0o777) == "0o700"
    tekrar = subprocess.run(["bash", str(OPS / "kur.sh")], env=env, capture_output=True, text=True)   # idempotent
    assert tekrar.returncode == 0 and "var, korunuyor" in tekrar.stdout


def test_kur_sh_korunan_saatte_durur():
    # saat kontrolü gerçek saati okur; yalnız mantığı doğrula: kontrol satırı mevcut ve 0400–0830 aralığı
    metin = (OPS / "kur.sh").read_text()
    assert '-ge 0400' in metin and '-le 0830' in metin and "Europe/Istanbul" in metin


def test_systemd_birimleri_sozlesme():
    d5t = (OPS / "systemd" / "pvq-d5.timer").read_text()
    assert "OnCalendar=*-*-* 05:23:00 Europe/Istanbul" in d5t and "Persistent=true" in d5t
    sat = (OPS / "systemd" / "pvq-saglik.timer").read_text()
    assert "OnCalendar=*:00/15" in sat and "Persistent=false" in sat
    for ad, zaman in (("pvq-d5.service", "600"), ("pvq-saglik.service", "180")):
        s = (OPS / "systemd" / ad).read_text()
        assert "Type=oneshot" in s and f"TimeoutStartSec={zaman}" in s and "NoNewPrivileges=yes" in s and "After=docker.service" in s
        exe = next(satir.split("=", 1)[1] for satir in s.splitlines() if satir.startswith("ExecStart="))
        assert (OPS / "kontrol" / Path(exe).name).exists()


def test_sql_dosyalari_salt_okunur_ve_rol_sozlesmesi():
    for ad in ("d5.sql", "saglik.sql"):
        s = (OPS / "kontrol" / ad).read_text()
        govde = [satir for satir in s.splitlines() if satir.strip() and not satir.startswith("--")]
        assert govde[0] == "START TRANSACTION READ ONLY;" and govde[-1] == "ROLLBACK;"
        assert not any(k in s.upper().replace("INSERT INTO JOBS_LOG", "") for k in (" INSERT ", " UPDATE ", " DELETE ", " DROP ", " ALTER "))
    rol = (OPS / "sql" / "pvq_ops_rol.sql").read_text()
    assert "NOBYPASSRLS" in rol and "NOSUPERUSER" in rol and "PASSWORD" not in rol.upper()
    assert "GRANT SELECT ON alembic_version, forecast_runs, jobs_log, mod_c_aktivasyon, ml_models, sistem_nabiz TO pvq_ops" in rol
    assert not any(k in rol for k in ("GRANT INSERT", "GRANT UPDATE", "GRANT DELETE", "GRANT ALL", "BYPASSRLS TO"))
    assert "FOR SELECT TO pvq_ops USING (true)" in rol


def test_bash_sozdizimi_ve_ornek_conf():
    for f in [*(OPS / "kontrol").glob("*.sh"), OPS / "kur.sh"]:
        assert subprocess.run(["bash", "-n", str(f)]).returncode == 0, f
    conf = (OPS / "ops.env.ornek").read_text()
    for k in ("BEKLENEN_ALEMBIC=v2683_faz9_guvenlik", "POLITIKA_ASGARI=53", "ARDISIK=2", "TEKILLEME_SAAT=6"):
        assert k in conf
    assert "sk-ant" not in conf and "@" not in conf


# ---------- yalnız Linux (CI): gerçek flock / timeout / systemd-analyze ----------
LINUX = sys.platform.startswith("linux")


@pytest.mark.skipif(not LINUX, reason="gerçek flock yalnız Linux'ta")
def test_kilit_gercek_flock_ikinci_ornek_cikar(tmp_path):
    env = {**os.environ, "OPS_KOK": str(tmp_path / "kok"), "OPS_CONF": str(tmp_path / "yok.env"), "PVQ_DIZIN": str(tmp_path)}
    ortak = OPS / "kontrol" / "ortak.sh"
    tutan = subprocess.Popen(["bash", "-c", f'. "{ortak}"; kilit deneme; echo tutuyor; sleep 4'], env=env, stdout=subprocess.PIPE, text=True)
    assert tutan.stdout.readline().strip() == "tutuyor"
    ikinci = subprocess.run(["bash", "-c", f'. "{ortak}"; kilit deneme; echo ALINDI'], env=env, capture_output=True, text=True, timeout=10)
    tutan.terminate()
    tutan.wait(timeout=10)
    assert ikinci.returncode == 0 and "zaten çalışıyor" in ikinci.stdout and "ALINDI" not in ikinci.stdout
    ucuncu = subprocess.run(["bash", "-c", f'. "{ortak}"; kilit deneme; echo ALINDI'], env=env, capture_output=True, text=True, timeout=10)
    assert "ALINDI" in ucuncu.stdout   # kilit serbest kalınca alınır


@pytest.mark.skipif(not LINUX, reason="GNU timeout/date yalnız Linux'ta")
def test_gercek_timeout_ve_date_d():
    p = subprocess.run(["bash", "-c", "timeout 1 sleep 5; echo rc=$?"], capture_output=True, text=True, timeout=10)
    assert "rc=124" in p.stdout
    # saglik.sh sertifika hesabı GNU date -d ile çalışır (openssl notAfter biçimi)
    p = subprocess.run(["bash", "-c", "date -u -d 'Mar  9 00:00:00 2027 GMT' +%s"], capture_output=True, text=True)
    assert p.returncode == 0 and int(p.stdout) > 1_800_000_000


@pytest.mark.skipif(not LINUX or subprocess.run(["bash", "-c", "command -v systemd-analyze"], capture_output=True).returncode != 0,
                    reason="systemd-analyze yalnız Linux/systemd'de")
def test_systemd_analyze_verify(tmp_path):
    """Birimler gerçek systemd doğrulayıcısından geçer (ExecStart yolu repo kopyasına çevrilir; prefix kurulum gibi)."""
    for ad in ("pvq-d5.service", "pvq-saglik.service", "pvq-d5.timer", "pvq-saglik.timer"):
        metin = (OPS / "systemd" / ad).read_text().replace("/opt/pvquant-ops/kontrol", str(OPS / "kontrol"))
        (tmp_path / ad).write_text(metin)
    p = subprocess.run(["systemd-analyze", "verify", *(str(tmp_path / ad) for ad in ("pvq-d5.service", "pvq-saglik.service", "pvq-d5.timer", "pvq-saglik.timer"))],
                       capture_output=True, text=True, timeout=60)
    ciddi = [s for s in (p.stdout + p.stderr).splitlines() if "Failed" in s or "error" in s.lower() or "not executable" in s]
    assert p.returncode == 0 and not ciddi, p.stdout + p.stderr
    tak = subprocess.run(["systemd-analyze", "calendar", "--iterations=2", "*-*-* 05:23:00 Europe/Istanbul"], capture_output=True, text=True)
    assert tak.returncode == 0 and "05:23:00" in tak.stdout


def test_kaldir_sh_geri_donus(tmp_path):
    """kur.sh → kaldir.sh: birimler/kod/ayar gider, veri varsayılan kalır; --veri ile veri de gider; idempotent."""
    shim = tmp_path / "shim"
    shim.mkdir()
    for ad in ("useradd", "userdel", "systemctl", "systemd-analyze", "docker", "flock", "timeout", "openssl", "git", "runuser"):
        _shim(shim, ad, 'echo "[shim] $0 $*"\n')
    _shim(shim, "getent", "exit 2\n")
    _shim(shim, "install", 'args=(); while [ $# -gt 0 ]; do case "$1" in -o|-g) shift 2;; *) args+=("$1"); shift;; esac; done; /usr/bin/install "${args[@]}"\n')
    (tmp_path / "pvq").mkdir()
    (tmp_path / "pvq" / "docker-compose.yml").write_text("services: {}\n")
    (tmp_path / "systemd").mkdir()
    env = {**os.environ, "PATH": f"{shim}:{os.environ['PATH']}", "KUR_ROOT_KONTROL": "0", "KUR_SAAT_KONTROL": "0",
           "OPS_KOD": str(tmp_path / "opt"), "OPS_KOK": str(tmp_path / "var"), "OPS_CONF_DIZIN": str(tmp_path / "etc"),
           "SYSTEMD_DIZIN": str(tmp_path / "systemd"), "PVQ_DIZIN": str(tmp_path / "pvq")}
    assert subprocess.run(["bash", str(OPS / "kur.sh")], env=env, capture_output=True, text=True).returncode == 0
    (tmp_path / "var" / "rapor" / "x.md").write_text("veri")
    kuru = subprocess.run(["bash", str(OPS / "kaldir.sh"), "--kuru", "--rol"], env=env, capture_output=True, text=True)
    assert kuru.returncode == 0 and "[kuru] psql" in kuru.stdout and (tmp_path / "opt").exists()
    k = subprocess.run(["bash", str(OPS / "kaldir.sh")], env=env, capture_output=True, text=True)
    assert k.returncode == 0, k.stderr + k.stdout
    assert not (tmp_path / "opt").exists() and not (tmp_path / "etc").exists() and not list((tmp_path / "systemd").iterdir())
    assert (tmp_path / "var" / "rapor" / "x.md").exists() and "DB rolü korunuyor" in k.stdout
    k2 = subprocess.run(["bash", str(OPS / "kaldir.sh"), "--veri"], env=env, capture_output=True, text=True)
    assert k2.returncode == 0 and not (tmp_path / "var").exists()
    kaldir_sql = (OPS / "sql" / "pvq_ops_rol_kaldir.sql").read_text()
    assert "DROP POLICY IF EXISTS p_mod_c_aktivasyon_ops" in kaldir_sql and "DROP ROLE pvq_ops" in kaldir_sql
    assert not any(k in kaldir_sql.upper() for k in ("DROP TABLE", "TRUNCATE", "DELETE FROM"))
