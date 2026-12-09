"""Operasyon Ajanı F4 (09.12.2026): ön-onaylı dağıtım yürütücüsü — deterministik kapılar (biçim, tek kullanım/yeniden oynatma,
pencere, korunan saat, sunucu/CI/yayın dalı/koşan dağıtım), yedek ve D4 kapıları; sahte komutlarla dagit.sh KURU (varsayılan),
DUR tekillemesi, süresi geçen onay, çoklu onay belirsizliği, GERÇEK kip uçtan uca (sahte yedek/sha256/pg_restore/dispatch/D4),
D4 DUR → tek geri dönüş, başarı sonrası yeniden oynatma reddi, yapay zekâ izolasyonu. Gerçek GitHub/DB/docker yok."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_ops_f1 import _shim

KOK = Path(__file__).resolve().parents[1]
OPS = KOK / "ops"
KAPI = OPS / "kontrol" / "dagitim_kapilari.py"
ESKI = "4a2bf8792dea200b674ac2a1d589b1dd0f75b05d"
YENI = "68f2dc5aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
SIMDI = "2026-12-09T07:00:00+00:00"   # 10:00 TSİ (korunan saat dışı, pencere içi)
ONAY = {"onay_id": "2026-12-09-pr81-a1", "pr": 81, "sha": YENI, "dal": "faz2-bagimsiz-yayin", "imajlar": "api worker web", "goc": False,
        "beklenen_canli_sha": "4a2bf87", "pencere_bas": "2026-12-09T08:31:00+03:00", "pencere_bit": "2026-12-09T12:00:00+03:00",
        "geri_donus_izni": True, "yetki_metni": "Ürün sahibi: PR #81 68f2dc5 dağıtımı APPROVED (yalnız imaj; göç yok)."}
OLCUM = (f"sunucu_sha={ESKI}\nsunucu_dal=faz2-bagimsiz-yayin\nhttp_kod=200\nkunye=fable5-baslangic-517-g4a2bf87\nkosan_is=0\nnabiz_yas_dk=3\n"
         "son_saglik=PASS\ngoc_dosya=0\ndisk_bos_gb=95\ndispatch_jeton=600|93\n")
RUNS = {"workflow_runs": [{"id": 1, "name": "Dağıtım", "status": "completed", "conclusion": "success", "head_sha": ESKI, "head_branch": "faz2-bagimsiz-yayin", "created_at": "2026-12-08T23:35:01Z", "event": "workflow_dispatch"},
                          {"id": 2, "name": "CI", "status": "completed", "conclusion": "success", "head_sha": YENI, "head_branch": "faz2-bagimsiz-yayin", "created_at": "2026-12-09T00:03:18Z", "event": "pull_request"}]}
CHECKRUNS = {"check_runs": [{"name": "test", "status": "completed", "conclusion": "success", "completed_at": "2026-12-09T00:16:00Z"}, {"name": "web", "status": "completed", "conclusion": "success", "completed_at": "2026-12-09T00:06:00Z"}]}
DAL = {"name": "faz2-bagimsiz-yayin", "commit": {"sha": YENI}}
CONF = "YAYIN_DALI=faz2-bagimsiz-yayin\nKORUNAN_SAATLER=03:00-08:30\nDAGITIM_PENCERE_AZAMI_SAAT=6\nBEKLENEN_ALEMBIC=v2682_meteo_deneyleri\nYEDEK_TABLO_ASGARI=90\n"


def _kapi(tmp: Path, asama="on", onay=ONAY, olcum=OLCUM, runs=RUNS, checkruns=CHECKRUNS, dal=DAL, sicil=None, kuru="1", simdi=SIMDI, conf=CONF):
    (tmp / "onay.json").write_text(json.dumps(onay) if isinstance(onay, dict) else onay)
    (tmp / "olcum").write_text(olcum)
    gh = tmp / "gh"
    gh.mkdir(exist_ok=True)
    for ad, v in (("runs", runs), ("checkruns", checkruns), ("dal", dal)):
        (gh / f"{ad}.json").write_text(json.dumps(v) if v is not None else "")
    (tmp / "sicil.jsonl").write_text("".join(json.dumps(s) + "\n" for s in (sicil or [])))
    (tmp / "ops.env").write_text(conf)
    p = subprocess.run([sys.executable, str(KAPI), asama, "--onay", str(tmp / "onay.json"), "--olcum", str(tmp / "olcum"), "--github-dizin", str(gh),
                        "--sicil", str(tmp / "sicil.jsonl"), "--conf", str(tmp / "ops.env"), "--kuru", kuru, "--simdi", simdi, "--rapor", str(tmp / "r.md")],
                       capture_output=True, text=True)
    d = json.loads(p.stdout)
    return p.returncode, d["karar"], d["dur"], {k["kapi"]: k for k in d["kapilar"]}, (tmp / "r.md").read_text()


def test_on_kapilar_devam_kuru_ve_gercek(tmp_path):
    rc, karar, dur, k, md = _kapi(tmp_path)
    assert rc == 0 and karar == "DEVAM" and dur == [] and k["dispatch_jetonu"]["hukum"] == "BILGI" and "KURU PROVA" in k["kip"]["deger"]
    assert "PR #81" in md and "68f2dc5" in md and "DEVAM" in md
    rc, karar, _, k, _ = _kapi(tmp_path, kuru="0")
    assert karar == "DEVAM" and k["dispatch_jetonu"]["hukum"] == "PASS" and "GERÇEK" in k["kip"]["deger"]
    _, karar, dur, _, _ = _kapi(tmp_path, kuru="0", olcum=OLCUM.replace("dispatch_jeton=600|93\n", ""))
    assert karar == "DUR" and dur == ["dispatch_jetonu"]
    _, _, dur, _, _ = _kapi(tmp_path, kuru="0", olcum=OLCUM.replace("dispatch_jeton=600|93", "dispatch_jeton=644|93"))
    assert dur == ["dispatch_jetonu"]


@pytest.mark.parametrize("degisiklik, kapi", [
    ({"sha": "68f2dc5"}, "onay_sha40"),
    ({"goc": True}, "onay_goc_yok"),
    ({"imajlar": "api db"}, "onay_imajlar"),
    ({"dal": "main"}, "onay_dal"),
    ({"yetki_metni": "ok"}, "onay_yetki_metni"),
    ({"onay_id": "kisa"}, "onay_id"),
    ({"geri_donus_izni": "evet"}, "onay_geri_donus_alani"),
    ({"pencere_bit": "2026-12-09T20:00:00+03:00"}, "pencere_bicimi"),          # > 6 sa
    ({"pencere_bas": "2026-12-09T08:31:00"}, "pencere_bicimi"),                # saat dilimsiz = belirsiz
    ({"pencere_bas": "2026-12-09T11:00:00+03:00"}, "pencere_icinde"),          # henüz başlamadı
    ({"beklenen_canli_sha": "b693a16"}, "sunucu_beklenen_surum"),
    ({"sha": ESKI, "beklenen_canli_sha": "4a2bf87"}, "sunucu_sha_onay_farkli"),
])
def test_on_kapilar_onay_hatalari(tmp_path, degisiklik, kapi):
    rc, karar, dur, _, _ = _kapi(tmp_path, onay={**ONAY, **degisiklik})
    assert rc == 1 and karar == "DUR" and kapi in dur, dur


@pytest.mark.parametrize("olcum_degisiklik, kapi", [
    (("kosan_is=0", "kosan_is=1"), "kosan_is_yok"),
    (("nabiz_yas_dk=3", "nabiz_yas_dk=45"), "worker_nabzi"),
    (("son_saglik=PASS", "son_saglik=FAIL"), "son_saglik_pass"),
    (("goc_dosya=0", "goc_dosya=1"), "goc_dosyasi_yok"),
    (("goc_dosya=0", "goc_dosya="), "goc_dosyasi_yok"),
    (("disk_bos_gb=95", "disk_bos_gb=2"), "disk_yeterli"),
    (("http_kod=200", "http_kod=502"), "https_200"),
    (("kunye=fable5-baslangic-517-g4a2bf87", "kunye=fable5-baslangic-516-gb693a16"), "kunye_sunucu_uyumlu"),
    (("sunucu_dal=faz2-bagimsiz-yayin", "sunucu_dal=main"), "sunucu_dal"),
])
def test_on_kapilar_sunucu_olcumleri(tmp_path, olcum_degisiklik, kapi):
    _, karar, dur, _, _ = _kapi(tmp_path, olcum=OLCUM.replace(*olcum_degisiklik))
    assert karar == "DUR" and kapi in dur, dur


def test_on_kapilar_github(tmp_path):
    cr = {"check_runs": [{"name": "test", "status": "completed", "conclusion": "failure", "completed_at": "2026-12-09T00:16:00Z"}, {"name": "web", "status": "completed", "conclusion": "success", "completed_at": "2026-12-09T00:06:00Z"}]}
    _, _, dur, _, _ = _kapi(tmp_path, checkruns=cr)
    assert "ci_test_web_yesil" in dur
    _, _, dur, _, _ = _kapi(tmp_path, checkruns={"check_runs": []})
    assert "ci_test_web_yesil" in dur
    _, _, dur, _, _ = _kapi(tmp_path, dal={"commit": {"sha": ESKI}})
    assert "yayin_dali_sha_esit" in dur
    _, _, dur, _, _ = _kapi(tmp_path, dal=None)
    assert "yayin_dali_sha_esit" in dur
    runs = {"workflow_runs": [{"id": 9, "name": "Dağıtım", "status": "in_progress", "conclusion": None, "head_sha": ESKI, "head_branch": "faz2-bagimsiz-yayin", "created_at": "2026-12-09T06:55:00Z", "event": "workflow_dispatch"}]}
    _, _, dur, k, _ = _kapi(tmp_path, runs=runs)
    assert "dagitim_kosmuyor" in dur and k["dagitim_kosmuyor"]["deger"] == "9"


def test_on_kapilar_korunan_saat_ve_pencere_suresi(tmp_path):
    _, _, dur, k, _ = _kapi(tmp_path, simdi="2026-12-09T05:00:00+00:00")   # 08:00 TSİ
    assert "korunan_saat_disi" in dur and k["korunan_saat_disi"]["deger"] == "03:00-08:30"
    _, _, dur, _, md = _kapi(tmp_path, simdi="2026-12-09T09:30:00+00:00")   # 12:30 TSİ: pencere bitti
    assert "pencere_icinde" in dur and "SÜRESİ GEÇTİ" in md
    _, _, dur, _, _ = _kapi(tmp_path, simdi="2026-12-09T22:30:00+00:00", conf=CONF.replace("03:00-08:30", "23:00-06:00"))   # 01:30 TSİ, gece yarısını aşan aralık
    assert "korunan_saat_disi" in dur


def test_on_kapilar_tek_kullanim_ve_yeniden_oynatma(tmp_path):
    sicil = [{"onay_id": ONAY["onay_id"], "sha": YENI, "durum": "tuketildi"}]
    _, _, dur, _, _ = _kapi(tmp_path, sicil=sicil)
    assert "onay_tek_kullanim" in dur
    sicil = [{"onay_id": "baska-id-123", "sha": YENI, "durum": "basarili"}]
    _, _, dur, _, _ = _kapi(tmp_path, sicil=sicil)
    assert "sha_daha_once_dagitilmadi" in dur
    sicil = [{"onay_id": ONAY["onay_id"], "sha": YENI, "durum": "durdu"}, {"onay_id": ONAY["onay_id"], "sha": YENI, "durum": "kuru"}]   # DUR/kuru tüketmez
    _, karar, _, _, _ = _kapi(tmp_path, sicil=sicil)
    assert karar == "DEVAM"


def test_onay_dosyasi_bozuk_veya_eksik(tmp_path):
    _, karar, dur, k, _ = _kapi(tmp_path, onay="{bozuk")
    assert karar == "DUR" and dur == ["onay_dosyasi"] and "JSONDecodeError" in k["onay_dosyasi"]["deger"]
    eksik = {kk: v for kk, v in ONAY.items() if kk != "yetki_metni"}
    _, _, dur, k, _ = _kapi(tmp_path, onay=eksik)
    assert dur == ["onay_dosyasi"] and "yetki_metni" in k["onay_dosyasi"]["deger"]


def test_yedek_ve_d4_kapilari(tmp_path):
    yedek = "yedek_bayt=52000000\nyedek_sha256_ok=1\nyedek_tablo=103\netiket=api|1\netiket=worker|1\netiket=web|1\n"
    _, karar, _, _, _ = _kapi(tmp_path, asama="yedek", olcum=yedek)
    assert karar == "DEVAM"
    for deg, kapi in ((("yedek_tablo=103", "yedek_tablo=12"), "yedek_pg_restore_liste"), (("yedek_sha256_ok=1", "yedek_sha256_ok=0"), "yedek_sha256"),
                      (("yedek_bayt=52000000", "yedek_bayt=1200"), "yedek_boyut"), (("etiket=web|1", "etiket=web|0"), "geri_donus_etiketleri")):
        _, karar, dur, _, _ = _kapi(tmp_path, asama="yedek", olcum=yedek.replace(*deg))
        assert karar == "DUR" and dur == [kapi]
    d4 = (f"sunucu_sha={YENI}\nkunye=fable5-baslangic-520-g68f2dc5\nhttp_kod=200\nkonteyner=api running healthy\nkonteyner=caddy running\nkonteyner=db running healthy\n"
          "konteyner=web running\nkonteyner=worker running\nhata_api=0\nhata_worker=0\nalembic=v2682_meteo_deneyleri\nmusteri=kapali\n")
    _, karar, _, _, _ = _kapi(tmp_path, asama="d4", olcum=d4)
    assert karar == "DEVAM"
    for deg, kapi in ((("kunye=fable5-baslangic-520-g68f2dc5", "kunye=fable5-baslangic-517-g4a2bf87"), "d4_kunye"), (("hata_worker=0", "hata_worker=3"), "d4_hata_worker"),
                      (("musteri=kapali", "musteri=acik"), "d4_musteri_kapali"), (("alembic=v2682_meteo_deneyleri", "alembic=v2683_x"), "d4_alembic"),
                      (("konteyner=worker running", "konteyner=worker restarting"), "d4_konteyner_worker")):
        _, karar, dur, _, _ = _kapi(tmp_path, asama="d4", olcum=d4.replace(*deg))
        assert karar == "DUR" and kapi in dur


# ---------- uçtan uca dagit.sh (sahte komutlar) ----------
def _f4_ortam(tmp: Path, onaylar: list[dict] | None = None, kuru="1", conf_ek="", sahte_sha_yeni=YENI) -> dict:
    shim = tmp / "shim"
    shim.mkdir(parents=True)
    pvq = tmp / "pvq"
    (pvq / "scripts").mkdir(parents=True)
    (pvq / "yedekler").mkdir()
    (pvq / "docker-compose.yml").write_text("services: {}\n")
    etc = tmp / "etc"
    (etc / "onay").mkdir(parents=True)
    (etc / "github-dispatch.token").write_text("ghp_sahte_dispatch_jetonu_0123456789abcdef\n")
    (etc / "github-dispatch.token").chmod(0o600)
    for i, o in enumerate(onaylar or []):
        (etc / "onay" / f"onay{i}.onay.json").write_text(json.dumps(o))
    _shim(shim, "flock", "exit 0\n")
    _shim(shim, "timeout", 'shift; exec "$@"\n')
    _shim(shim, "sleep", "exit 0\n")
    _shim(shim, "git", f'''
case "$*" in
  *"rev-parse HEAD"*) if [ -f "$SAHTE_DAGITILDI" ]; then echo {sahte_sha_yeni}; else echo {ESKI}; fi;;
  *"rev-parse --short HEAD"*) if [ -f "$SAHTE_DAGITILDI" ]; then echo {sahte_sha_yeni[:7]}; else echo {ESKI[:7]}; fi;;
  *branch*) echo faz2-bagimsiz-yayin;;
  *fetch*) exit 0;;
  *"diff --name-only"*) [ -n "$SAHTE_GOC" ] && echo alembic/versions/v2683_x.py; exit 0;;
  *cat-file*) exit 0;;
esac
''')
    _shim(shim, "df", 'printf "Filesystem 1G-blocks Used Available Use%% Mounted\\n/dev/x 200G 100G 95G 52%% /\\n"\n')
    _shim(shim, "stat", '/usr/bin/stat "$@"\n')
    _shim(shim, "sha256sum", f'exec {sys.executable} -c \'\nimport hashlib,sys\nargs=sys.argv[1:]\nif args and args[0]=="-c":\n    for l in open(args[1]):\n        h,f=l.split()\n        f=f.lstrip("*")\n        ok=hashlib.sha256(open(f,"rb").read()).hexdigest()==h\n        print(f+": "+("OK" if ok else "FAILED"))\n        sys.exit(0 if ok else 1)\nif not args:\n    print(hashlib.sha256(sys.stdin.buffer.read()).hexdigest()+"  -"); sys.exit(0)\nfor f in args:\n    print(hashlib.sha256(open(f,"rb").read()).hexdigest()+"  "+f)\n\' "$@"\n')
    _shim(shim, "curl", f'''
a="$*"
case "$a" in
  *"-X POST"*"dispatches"*) echo "$a" >> "$SAHTE_DISPATCH_LOG"; touch "$SAHTE_DAGITILDI"; printf 204;;
  *"actions/runs?event=workflow_dispatch"*) printf '%s' '{{"workflow_runs":[{{"id":777,"name":"Dağıtım","status":"completed","conclusion":"'"${{SAHTE_RUN_SONUC:-success}}"'","head_sha":"{sahte_sha_yeni}","head_branch":"faz2-bagimsiz-yayin","created_at":"2099-01-01T00:00:00Z","event":"workflow_dispatch"}}]}}';;
  *"actions/runs"*) printf '%s' '{json.dumps(RUNS, ensure_ascii=False)}';;
  *"check-runs"*) printf '%s' '{json.dumps(CHECKRUNS)}';;
  *"branches/"*) printf '%s' '{json.dumps(DAL)}';;
  *-o*) printf 200;;
  *-sI*) if [ -f "$SAHTE_DAGITILDI" ] && [ -z "$SAHTE_KUNYE_ESKI" ]; then printf "HTTP/2 200\\r\\nx-pvq-yazilim: fable5-baslangic-520-g{sahte_sha_yeni[:7]}\\r\\n"; else printf "HTTP/2 200\\r\\nx-pvq-yazilim: fable5-baslangic-517-g{ESKI[:7]}\\r\\n"; fi;;
esac
''')
    _shim(shim, "docker", r'''
a="$*"
case "$a" in
  *" ps "*) printf "api running healthy\ncaddy running \ndb running healthy\nweb running \nworker running \n";;
  *"exec -T db psql"*) sql="$(cat)"; case "$sql" in *alembic_version*) echo v2682_meteo_deneyleri;; *) printf "kosan_is=0\nnabiz_yas_dk=3\n";; esac;;
  *"exec -T api env"*|*"exec -T worker env"*) printf "PVQUANT_MOD_C_MUSTERI=kapali\n";;
  *"api python"*) { echo "KONU=$(printf '%s\n' "$a" | grep -oE 'KONU=[^ ]+.*' | sed 's/ api python.*//')"; cat; echo "---"; } >> "$SAHTE_POSTA"; echo "posta ok";;
  *" logs "*) :;;
  *" cp "*) exit 0;;
  *"exec -T db sh -c"*) echo 103;;
  "tag "*) echo "$a" >> "$SAHTE_TAG_LOG"; exit 0;;
  "image inspect "*) exit 0;;
  *"up -d --no-build"*) echo "$a" >> "$SAHTE_TAG_LOG"; exit 0;;
esac
''')
    (pvq / "scripts" / "yedek_al.sh").write_text('#!/usr/bin/env bash\ncd "$(dirname "$0")/.."\nD=$(date +%Y%m%d_%H%M%S); head -c 2000000 /dev/zero > yedekler/pvquant_$D.dump; echo "YEDEK TAMAM: $D"\n')
    (pvq / "scripts" / "yedek_al.sh").chmod(0o755)
    conf = (OPS / "ops.env.ornek").read_text().replace("/etc/pvquant-ops/", str(etc) + "/").replace("DAGITIM_KURU=1", f"DAGITIM_KURU={kuru}") + "DAGITIM_BEKLEME_SN=1\nDAGITIM_AZAMI_BEKLEME_DK=1\nD4_BEKLEME_SN=0\n" + conf_ek
    (tmp / "ops.env").write_text(conf)
    env = {k: v for k, v in os.environ.items() if not k.startswith(("AI_", "DAGITIM_", "SAHTE_"))}
    env.update({"PATH": f"{shim}:{os.environ['PATH']}", "OPS_KOD": str(OPS), "OPS_KOK": str(tmp / "kok"), "OPS_CONF": str(tmp / "ops.env"), "PVQ_DIZIN": str(pvq),
                "SAHTE_POSTA": str(tmp / "posta.log"), "SAHTE_DAGITILDI": str(tmp / "dagitildi"), "SAHTE_DISPATCH_LOG": str(tmp / "dispatch.log"), "SAHTE_TAG_LOG": str(tmp / "tag.log"),
                "SAHTE_GOC": "", "SAHTE_KUNYE_ESKI": "", "OPS_KULLANICI": os.environ.get("USER", "nobody"), "TZ": "UTC"})
    (tmp / "kok" / "durum").mkdir(parents=True)
    (tmp / "kok" / "durum" / "saglik.durum.json").write_text(json.dumps({"son_hukum": "PASS"}))
    return env


def _dagit(env: dict):
    return subprocess.run(["bash", str(OPS / "kontrol" / "dagit.sh")], env=env, capture_output=True, text=True)


def _pencere_simdi() -> dict:
    """Testin koştuğu ana göre pencere içi, geniş bir onay (korunan saat testleri ayrı)."""
    from datetime import datetime, timedelta, timezone
    s = datetime.now(timezone.utc)
    return {**ONAY, "pencere_bas": (s - timedelta(hours=1)).isoformat(timespec="seconds"), "pencere_bit": (s + timedelta(hours=4)).isoformat(timespec="seconds")}


def _korunan_disi_conf() -> str:
    return "KORUNAN_SAATLER=00:00-00:01\n"   # test saatine bağlı olmasın: yalnız gece yarısı korunur


def test_dagit_onay_yok_sessiz(tmp_path):
    env = _f4_ortam(tmp_path, [])
    p = _dagit(env)
    assert p.returncode == 0 and "onay yok" in p.stdout and not (tmp_path / "posta.log").exists()


def test_dagit_kuru_devam_ve_tekilleme(tmp_path):
    env = _f4_ortam(tmp_path, [_pencere_simdi()], conf_ek=_korunan_disi_conf())
    p = _dagit(env)
    assert p.returncode == 0 and "KURU: DEVAM edilecekti" in p.stdout, p.stderr + p.stdout
    posta = (tmp_path / "posta.log").read_text()
    assert "dağıtım KURU PROVA: DEVAM edilecekti" in posta and "Hiçbir eylem yapılmadı; onay tüketilmedi" in posta and ":canli-4a2bf87" in posta
    assert (tmp_path / "etc" / "onay" / "onay0.onay.json").exists() and not (tmp_path / "dispatch.log").exists() and not (tmp_path / "tag.log").exists()
    sicil = [json.loads(x) for x in (tmp_path / "kok" / "durum" / "dagitim.sicil.jsonl").read_text().splitlines()]
    assert sicil[-1]["durum"] == "kuru" and sicil[-1]["kuru"] is True and sicil[-1]["sha"] == YENI
    (tmp_path / "kok" / "kilit" / "dagit.lock").unlink()
    p2 = _dagit(env)
    assert p2.returncode == 0 and (tmp_path / "posta.log").read_text() == posta   # aynı sonuç → ikinci mektup yok


def test_dagit_kuru_dur_ve_sebep(tmp_path):
    env = _f4_ortam(tmp_path, [_pencere_simdi()], conf_ek="KORUNAN_SAATLER=00:00-23:59\n")
    p = _dagit(env)
    assert p.returncode == 1 and "dagit DUR: korunan_saat_disi" in p.stdout
    posta = (tmp_path / "posta.log").read_text()
    assert "dağıtım DUR (KURU)" in posta and "korunan_saat_disi" in posta
    env2 = _f4_ortam(tmp_path / "goc", [_pencere_simdi()], conf_ek=_korunan_disi_conf())
    env2["SAHTE_GOC"] = "1"
    p = _dagit(env2)
    assert p.returncode == 1 and "goc_dosyasi_yok" in p.stdout


def test_dagit_coklu_onay_belirsiz_ve_suresi_gecti(tmp_path):
    env = _f4_ortam(tmp_path, [_pencere_simdi(), {**_pencere_simdi(), "onay_id": "ikinci-onay-9999"}], conf_ek=_korunan_disi_conf())
    p = _dagit(env)
    assert p.returncode == 1 and "birden çok onay" in p.stdout and "birden çok onay" in (tmp_path / "posta.log").read_text()
    gecmis = {**ONAY, "pencere_bas": "2026-12-01T09:00:00+03:00", "pencere_bit": "2026-12-01T12:00:00+03:00"}
    env = _f4_ortam(tmp_path / "eski", [gecmis], conf_ek=_korunan_disi_conf())   # pencere kesin geçmişte
    p = _dagit(env)
    assert p.returncode == 0 and "süresi geçti" in p.stdout
    assert not (tmp_path / "eski" / "etc" / "onay" / "onay0.onay.json").exists() and (tmp_path / "eski" / "etc" / "onay" / "suresi-gecti" / "onay0.onay.json").exists()
    assert "süresi geçti" in (tmp_path / "eski" / "posta.log").read_text()


def test_dagit_gercek_uctan_uca_basari_ve_yeniden_oynatma(tmp_path):
    env = _f4_ortam(tmp_path, [_pencere_simdi()], kuru="0", conf_ek=_korunan_disi_conf())
    p = _dagit(env)
    assert p.returncode == 0 and "başarılı" in p.stdout, p.stderr + p.stdout
    posta = (tmp_path / "posta.log").read_text()
    for s in ("dağıtım BAŞLADI", "dağıtım TAMAM + D4 PASS", "d4_kunye | PASS", "geri_donus_etiketleri"):
        assert s in posta or s in (tmp_path / "kok" / "rapor").joinpath(sorted(os.listdir(tmp_path / "kok" / "rapor"))[-1]).read_text(), s
    disp = (tmp_path / "dispatch.log").read_text()
    assert f'\\"onayli_sha\\":\\"{YENI}\\"' in disp.replace('"', '\\"') or f'"onayli_sha":"{YENI}"' in disp
    assert "dagitim.yml/dispatches" in disp and "Authorization: Bearer" in disp and "ghp_sahte" not in posta
    tag = (tmp_path / "tag.log").read_text()
    assert f"tag pvquant-api:latest pvquant-api:canli-{ESKI[:7]}" in tag and "up -d" not in tag   # geri dönüş çağrılmadı
    assert not (tmp_path / "etc" / "onay" / "onay0.onay.json").exists() and list((tmp_path / "etc" / "onay" / "kullanildi").glob("onay0.*.onay.json"))
    sicil = [json.loads(x) for x in (tmp_path / "kok" / "durum" / "dagitim.sicil.jsonl").read_text().splitlines()]
    assert [s["durum"] for s in sicil] == ["tuketildi", "basarili"] and sicil[-1]["run"] == "777"
    son = json.loads((tmp_path / "kok" / "durum" / "dagitim.son.json").read_text())
    assert son["sha"] == YENI and son["onceki"] == ESKI[:7]
    yedek = list((tmp_path / "pvq" / "yedekler").glob("*.dump.sha256"))
    assert yedek, "sha256 dosyası yazılmalı"
    # yeniden oynatma: aynı onay_id → DUR; yeni id aynı sha → DUR (sicil + canlı=onay)
    (tmp_path / "kok" / "kilit" / "dagit.lock").unlink()
    (tmp_path / "etc" / "onay" / "tekrar.onay.json").write_text(json.dumps({**_pencere_simdi(), "beklenen_canli_sha": YENI[:7]}))
    p = _dagit(env)
    assert p.returncode == 1 and "onay_tek_kullanim" in p.stdout and "sha_daha_once_dagitilmadi" in p.stdout and "sunucu_sha_onay_farkli" in p.stdout
    assert not (tmp_path / "dispatch.log").read_text().count("dispatches") > 1


def test_dagit_gercek_d4_dur_geri_donus(tmp_path):
    env = _f4_ortam(tmp_path, [_pencere_simdi()], kuru="0", conf_ek=_korunan_disi_conf())
    env["SAHTE_KUNYE_ESKI"] = "1"   # dağıtım sonrası künye eski kalır → D4 DUR
    p = _dagit(env)
    assert p.returncode == 1
    posta = (tmp_path / "posta.log").read_text()
    assert "D4 DUR → GERİ DÖNÜLDÜ" in posta and "d4_kunye | DUR" in posta
    tag = (tmp_path / "tag.log").read_text()
    assert f"tag pvquant-api:canli-{ESKI[:7]} pvquant-api:latest" in tag and "up -d --no-build api worker web" in tag
    sicil = [json.loads(x) for x in (tmp_path / "kok" / "durum" / "dagitim.sicil.jsonl").read_text().splitlines()]
    assert sicil[-1]["durum"] == "geri_donuldu" and not (tmp_path / "kok" / "durum" / "dagitim.son.json").exists()
    env2 = _f4_ortam(tmp_path / "izinsiz", [{**_pencere_simdi(), "geri_donus_izni": False}], kuru="0", conf_ek=_korunan_disi_conf())
    env2["SAHTE_KUNYE_ESKI"] = "1"
    p = _dagit(env2)
    assert p.returncode == 1 and "İNSAN GEREKİR" in (tmp_path / "izinsiz" / "posta.log").read_text() and not (tmp_path / "izinsiz" / "tag.log").read_text().count("up -d")


def test_dagit_gercek_dispatch_basarisiz_kosu(tmp_path):
    env = _f4_ortam(tmp_path, [_pencere_simdi()], kuru="0", conf_ek=_korunan_disi_conf())
    env["SAHTE_RUN_SONUC"] = "failure"
    p = _dagit(env)
    assert p.returncode == 1
    posta = (tmp_path / "posta.log").read_text()
    assert "dağıtım BAŞARISIZ" in posta and "otomatik geri dönüş YAPILMADI" in posta
    sicil = [json.loads(x) for x in (tmp_path / "kok" / "durum" / "dagitim.sicil.jsonl").read_text().splitlines()]
    assert sicil[-1]["durum"] == "basarisiz" and list((tmp_path / "etc" / "onay" / "kullanildi").iterdir())   # onay tüketildi


def test_geri_don_kuru_ve_etiket_yoksa_dur(tmp_path):
    shim = tmp_path / "shim"
    shim.mkdir()
    _shim(shim, "docker", 'case "$*" in "image inspect pvquant-web:canli-abc1234"*) exit 1;; "image inspect "*) exit 0;; *) echo "$*";; esac\n')
    _shim(shim, "flock", "exit 0\n")
    env = {**os.environ, "PATH": f"{shim}:{os.environ['PATH']}", "OPS_KOK": str(tmp_path / "kok"), "OPS_CONF": str(tmp_path / "yok"), "PVQ_DIZIN": str(tmp_path)}
    p = subprocess.run(["bash", str(OPS / "kontrol" / "geri_don.sh"), "4a2bf87", "--kuru"], env=env, capture_output=True, text=True)
    assert p.returncode == 0 and "[kuru] docker tag" in p.stdout
    p = subprocess.run(["bash", str(OPS / "kontrol" / "geri_don.sh"), "abc1234", "--kuru"], env=env, capture_output=True, text=True)
    assert p.returncode == 1 and "geri dönüş DUR: pvquant-web:canli-abc1234 yok" in p.stdout


def test_f4_ai_izolasyonu_ve_sozlesmeler():
    d = (OPS / "kontrol" / "dagit.sh").read_text()
    assert "unset -f ai_kopru olay_acikla" in d
    govde = d.replace("unset -f ai_kopru olay_acikla", "")
    assert "rapor_yaz" not in govde and "$OPS_KOK/ai" not in govde and "ai_kopru rapor" not in govde and "ai_kopru olay" not in govde and "olay_acikla saglik" not in govde and "olay_acikla d5" not in govde
    k = (OPS / "kontrol" / "dagitim_kapilari.py").read_text()
    assert "urllib" not in k and "subprocess" not in k   # kapılar saf: ağ/komut yok
    kur = (OPS / "kur.sh").read_text()
    assert 'install -d -m 700 "$OPS_CONF_DIZIN/onay"' in kur and "pvq-dagit.timer" in kur
    s = (OPS / "systemd" / "pvq-dagit.service").read_text()
    assert "TimeoutStartSec=2700" in s and "User=" not in s and "NoNewPrivileges=yes" in s
    assert "OnCalendar=*:05/15" in (OPS / "systemd" / "pvq-dagit.timer").read_text()
    conf = (OPS / "ops.env.ornek").read_text()
    assert "DAGITIM_KURU=1" in conf and "KORUNAN_SAATLER=03:00-08:30" in conf and "DAGITIM_PENCERE_AZAMI_SAAT=6" in conf
    ornek = json.loads((OPS / "onay.ornek.json").read_text())
    assert ornek["goc"] is False and set(ornek) >= {"onay_id", "pr", "sha", "pencere_bas", "pencere_bit", "geri_donus_izni", "yetki_metni"}
    assert subprocess.run(["bash", "-n", str(OPS / "kontrol" / "dagit.sh")]).returncode == 0
