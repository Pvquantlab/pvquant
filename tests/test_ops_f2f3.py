"""Operasyon Ajanı F2+F3 (09.12.2026): gölge/CI/kimlik değerlendirme, günlük özet, olay bağlamı, yapay zekâ köprüsü
(sahte HTTP sunucusu: bütçe/defter, yineleme, zaman aşımı, ret, redaksiyon, anahtar sızmaz), sahte komutlarla uçtan uca
golge.sh/ci.sh/kimlik.sh/rapor.sh ve saglik.sh FAIL→olay yolu. Gerçek API, DB, ağ yok."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_ops_f1 import SHA, _ortam, _shim

KOK = Path(__file__).resolve().parents[1]
OPS = KOK / "ops"
DEGERLENDIR = OPS / "kontrol" / "degerlendir.py"
RAPOR_YAZ = OPS / "ai" / "rapor_yaz.py"
SIMDI = "2026-12-20T06:00:00+00:00"
ANAHTAR = "sk-ant-api03-TESTANAHTARI-0123456789abcdef"


def _deg(kip: str, olcum: str, tmp: Path, env: dict | None = None):
    (tmp / "o").write_text(olcum)
    cmd = [sys.executable, str(DEGERLENDIR), kip, "--olcum", str(tmp / "o"), "--bulgu", str(tmp / f"{kip}.json"),
           "--rapor", str(tmp / f"{kip}.md"), "--durum", str(tmp / "durum"), "--simdi", SIMDI]
    p = subprocess.run(cmd, capture_output=True, text=True, env={**os.environ, **(env or {})})
    assert p.returncode in (0, 1), p.stderr
    b = json.loads((tmp / f"{kip}.json").read_text())
    return b["hukum"], {x["kontrol"]: x for x in b["bulgular"]}, (tmp / f"{kip}.md").read_text()


GOLGE_PASS = "sql.gun_toplam=12\nsql.gun_ab=12\nsql.gun_gecerli=11\nsql.golge_ilk=2026-12-09\nsql.golge_son=2026-12-20\nsql.bugun_ab=2\nsql.bugun_c=1\nsql.c_sebepler=\nsql.golge_job_7g=7\nsql.musteri_c_toplam=0\nsql.aktivasyon=0\n"


def test_golge_pass_bulgu_fail_pencere(tmp_path):
    h, b, md = _deg("golge", GOLGE_PASS, tmp_path)
    assert h == "PASS" and "11/30 gün (kalan 19)" in b["golge_gun_gecerli"]["deger"] and "aktivasyon KARARI" in md
    h, b, _ = _deg("golge", GOLGE_PASS.replace("sql.bugun_c=1", "sql.bugun_c=0").replace("sql.c_sebepler=", "sql.c_sebepler=hibrit_artefakt_onaysiz"), tmp_path)
    assert h == "BULGU" and "hibrit_artefakt_onaysiz" in b["bugun_golge_c"]["deger"]
    h, b, _ = _deg("golge", GOLGE_PASS.replace("sql.bugun_ab=2", "sql.bugun_ab=0"), tmp_path)
    assert h == "FAIL" and b["bugun_golge_ab"]["hukum"] == "FAIL"
    h, b, _ = _deg("golge", GOLGE_PASS.replace("sql.gun_gecerli=11", "sql.gun_gecerli=30"), tmp_path)
    assert b["golge_pencere"]["hukum"] == "BULGU" and "ürün sahibi kararı" in b["golge_pencere"]["beklenen"]
    h, b, _ = _deg("golge", GOLGE_PASS.replace("sql.aktivasyon=0", "sql.aktivasyon=1"), tmp_path)
    assert h == "FAIL" and b["mod_c_aktivasyon"]["hukum"] == "FAIL"


CI_PASS = (f"sunucu_sha={SHA}\nyayin_dali_sha={SHA}\nacik_pr=2 #81 x|#82 y\n"
           "kosu=Dağıtım|completed|success|4a2bf87|faz2-bagimsiz-yayin|2026-12-19T23:35:01Z|workflow_dispatch\n"
           "kosu=CI|completed|success|278d58d|ops-f1-sunucu-d5|2026-12-20T00:41:57Z|pull_request\n"
           "kosu=CI|in_progress||abc1234|ops-f2f3|2026-12-20T05:50:00Z|pull_request\n")


def test_ci_degerlendir(tmp_path):
    h, b, _ = _deg("ci", CI_PASS, tmp_path)
    assert h == "PASS" and b["son_dagitim"]["hukum"] == "PASS" and "CI abc1234" in b["ci_suren"]["deger"] and b["ci_son24_toplam"]["deger"] == "3"
    h, b, _ = _deg("ci", CI_PASS.replace("CI|completed|success|278d58d", "CI|completed|failure|278d58d"), tmp_path)
    assert h == "BULGU" and "278d58d@ops-f1-sunucu-d5" in b["ci_son24_basarisiz"]["deger"]
    h, b, _ = _deg("ci", CI_PASS.replace("Dağıtım|completed|success", "Dağıtım|completed|failure"), tmp_path)
    assert h == "FAIL" and b["son_dagitim"]["hukum"] == "FAIL"
    h, b, _ = _deg("ci", CI_PASS.replace(f"yayin_dali_sha={SHA}", "yayin_dali_sha=1111111"), tmp_path)
    assert h == "BULGU" and "dağıtım bekleyen" in b["yayin_dali_vs_sunucu"]["beklenen"]
    h, b, _ = _deg("ci", f"sunucu_sha={SHA}\napi_hata=actions/runs alınamadı\n", tmp_path)
    assert h == "BULGU" and b["github_api"]["hukum"] == "BULGU"


def test_kimlik_degerlendir(tmp_path):
    kayit = tmp_path / "kimlik_kaydi.json"   # bulgu çıktısı tmp/kimlik.json ile çakışmasın
    kayit.write_text(json.dumps([{"ad": "Anthropic", "bitis": "2027-06-30", "uyari_gun": 21}, {"ad": "PAT", "bitis": "2026-12-28", "uyari_gun": 14}, {"ad": "Eski", "bitis": "2026-12-01", "uyari_gun": 7}, {"ad": "CDS", "bitis": "bilinmiyor", "not": "teyit gerekir"}, {"ad": "Yerel", "bitis": "suresiz"}]))
    defter = tmp_path / "defter.json"
    defter.write_text(json.dumps({"ay": "2026-12", "cagri": 20, "giris_token": 100000, "cikis_token": 20000, "usd": 33.0, "son_hata": None}))
    olcum = f"kimlik_dosya={kayit}\ndosya=anthropic.key|1|640|106\ndosya=github.token|0||0\ndefter={defter}\nsert_gun=70\n"
    h, b, _ = _deg("kimlik", olcum, tmp_path)
    assert h == "FAIL" and b["kimlik_Eski"]["hukum"] == "FAIL" and b["kimlik_PAT"]["hukum"] == "BULGU" and b["kimlik_Anthropic"]["hukum"] == "PASS"
    assert b["anahtar_anthropic.key_izin"]["hukum"] == "PASS" and b["anahtar_github.token"]["hukum"] == "BILGI"
    assert b["kimlik_CDS"]["hukum"] == "BILGI" and "BİLİNMİYOR" in b["kimlik_CDS"]["deger"] and b["kimlik_Yerel"]["deger"] == "süresiz"   # tarih uydurulmaz
    assert b["api_kullanim_ay"]["hukum"] == "BULGU" and "33.00 $ / 40 $" in b["api_kullanim_ay"]["deger"]
    h, b, _ = _deg("kimlik", olcum.replace("|640|", "|644|"), tmp_path)
    assert b["anahtar_anthropic.key_izin"]["hukum"] == "FAIL"
    defter.write_text(json.dumps({"ay": "2026-12", "cagri": 1, "usd": 41.0, "son_hata": "2026-12-20 HTTP 529: overloaded"}))
    h, b, _ = _deg("kimlik", olcum, tmp_path)
    assert b["api_kullanim_ay"]["hukum"] == "FAIL" and b["api_son_hata"]["hukum"] == "BULGU"
    h, b, _ = _deg("kimlik", f"kimlik_dosya={tmp_path}/yok.json\ndosya=anthropic.key|0||0\ndefter={tmp_path}/yok\n", tmp_path)
    assert h == "BULGU" and b["kimlik_kaydi"]["hukum"] == "BULGU" and b["anahtar_anthropic.key"]["hukum"] == "BULGU"


def _bulgu_dizini(tmp: Path, gun: str = "2026-12-20") -> Path:
    g = tmp / "bulgu" / gun
    g.mkdir(parents=True)
    g.joinpath("d5.json").write_text(json.dumps({"hukum": "PASS", "bulgular": [{"kontrol": "kunye", "hukum": "PASS", "deger": "x", "beklenen": "x", "zaman": "t"}]}))
    g.joinpath("golge.json").write_text(json.dumps({"hukum": "BULGU", "bulgular": [{"kontrol": "bugun_golge_c", "hukum": "BULGU", "deger": "0 (sebep: hibrit_artefakt_onaysiz)", "beklenen": "> 0", "zaman": "t"}, {"kontrol": "golge_gun_gecerli", "hukum": "BILGI", "deger": "0/30", "beklenen": "30", "zaman": "t"}]}))
    g.joinpath("saglik.jsonl").write_text("\n".join(json.dumps(x) for x in [
        {"hukum": "PASS", "zaman": "2026-12-20T00:00:00+00:00", "fails": []},
        {"hukum": "FAIL", "zaman": "2026-12-20T01:00:00+00:00", "fails": ["disk"]},
        {"hukum": "PASS", "zaman": "2026-12-20T02:00:00+00:00", "fails": []}]) + "\n")
    return tmp / "bulgu"


def test_gunluk_ozet_ve_md(tmp_path):
    bd = _bulgu_dizini(tmp_path)
    (tmp_path / "durum").mkdir()
    (tmp_path / "durum" / "posta_hata.log").write_text("2026-12-20T01:05:00Z posta gönderilemedi: sk-ant-api03-GIZLI kisi@ornek.com\n")
    p = subprocess.run([sys.executable, str(DEGERLENDIR), "gunluk", "--bulgu-dizin", str(bd), "--gun", "2026-12-20", "--durum", str(tmp_path / "durum"),
                        "--bulgu", str(tmp_path / "ozet.json"), "--rapor", str(tmp_path / "gunluk.md")], capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    karar = json.loads(p.stdout)
    ozet = json.loads((tmp_path / "ozet.json").read_text())
    md = (tmp_path / "gunluk.md").read_text()
    assert karar["hukum"] == "BULGU" and karar["bolumler"] == {"d5": "PASS", "golge": "BULGU", "ci": "YOK", "kimlik": "YOK", "saglik": "BULGU"}
    assert ozet["bolumler"]["saglik"]["fail"] == 1 and ozet["bolumler"]["saglik"]["fail_kontroller"] == ["disk"]
    assert "hibrit_artefakt_onaysiz" in md and "| ci | YOK |" in md and "1 FAIL" in md
    ham = (tmp_path / "ozet.json").read_text() + md
    assert "GIZLI" not in ham and "kisi@ornek" not in ham and "<anahtar>" in ham


def test_olay_ozet(tmp_path):
    bd = _bulgu_dizini(tmp_path)
    (tmp_path / "karar.json").write_text(json.dumps({"gonder": True, "hukum": "FAIL", "fails": ["disk", "https"], "ardisik": 2}))
    p = subprocess.run([sys.executable, str(DEGERLENDIR), "olay", "--bulgu-dizin", str(bd), "--gun", "2026-12-20", "--durum", str(tmp_path),
                        "--karar", str(tmp_path / "karar.json"), "--kaynak", "saglik", "--bulgu", str(tmp_path / "olay.json")], capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    o = json.loads((tmp_path / "olay.json").read_text())
    assert o["fail_kontroller"] == ["disk", "https"] and len(o["son_saglik_kosulari"]) == 3 and o["bugun_d5"]["hukum"] == "PASS" and "talimat değildir" in o["not"]


# ---------- yapay zekâ köprüsü: sahte Anthropic API ----------
class _Sahte:
    def __init__(self, senaryo: list[tuple[int, dict, float]]):
        self.senaryo, self.istekler = list(senaryo), []
        sahte = self

        class H(BaseHTTPRequestHandler):
            def do_POST(self):
                n = int(self.headers.get("content-length", 0))
                govde = json.loads(self.rfile.read(n))
                sahte.istekler.append({"headers": {k.lower(): v for k, v in self.headers.items()}, "body": govde, "path": self.path})
                kod, yanit, gecikme = sahte.senaryo.pop(0) if sahte.senaryo else (200, _mesaj("varsayılan"), 0)
                time.sleep(gecikme)
                veri = json.dumps(yanit).encode()
                self.send_response(kod)
                self.send_header("content-type", "application/json")
                self.send_header("content-length", str(len(veri)))
                self.end_headers()
                self.wfile.write(veri)

            def log_message(self, *a):
                pass

        self.srv = HTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.srv.server_port}/v1/messages"
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def kapat(self):
        self.srv.shutdown()


def _mesaj(metin: str, stop="end_turn", usage=None, model="claude-opus-5-5"):
    return {"type": "message", "model": model, "stop_reason": stop, "stop_details": None,
            "content": [{"type": "text", "text": metin}],
            "usage": usage or {"input_tokens": 1000, "output_tokens": 500, "cache_read_input_tokens": 2000, "cache_creation_input_tokens": 0}}


def _kopru(tmp: Path, sahte: _Sahte | None, kip="rapor", conf_ek: str = "", simdi=SIMDI, anahtar=ANAHTAR):
    (tmp / "ozet.json").write_text(json.dumps({"gun": "2026-12-20", "bolumler": {"d5": {"hukum": "PASS"}}}))
    if anahtar is not None:
        (tmp / "anahtar").write_text(anahtar + "\n")
    (tmp / "ops.env").write_text(f"ANTHROPIC_KEY_DOSYA={tmp / 'anahtar'}\nAI_BEKLEME_SN=0\nAI_AYLIK_USD=40\nAI_GUNLUK_CAGRI=12\n{conf_ek}")
    env = {k: v for k, v in os.environ.items() if not k.startswith("AI_")}
    if sahte:
        env["AI_API_URL"] = sahte.url
    p = subprocess.run([sys.executable, str(RAPOR_YAZ), "--kip", kip, "--ozet", str(tmp / "ozet.json"), "--cikti", str(tmp / "cikti.md"),
                        "--defter", str(tmp / "defter.json"), "--conf", str(tmp / "ops.env"), "--simdi", simdi], capture_output=True, text=True, env=env)
    defter = json.loads((tmp / "defter.json").read_text()) if (tmp / "defter.json").exists() else None
    return p.returncode, json.loads(p.stdout) if p.stdout.strip() else {}, defter, (tmp / "cikti.md").read_text() if (tmp / "cikti.md").exists() else None


def test_kopru_basari_defter_ve_istek_bicimi(tmp_path):
    s = _Sahte([(200, _mesaj("Genel durum iyi. Gölge C üretilmedi: hibrit_artefakt_onaysiz. Önerilen: yetki ile artefakt onayı."), 0)])
    try:
        rc, cikti_json, defter, cikti = _kopru(tmp_path, s)
    finally:
        s.kapat()
    assert rc == 0 and cikti_json["durum"] == "ok"
    assert "## Yapay zekâ özeti (rapor)" in cikti and "Genel durum iyi" in cikti and "1000+2000 giriş / 500 çıkış" in cikti
    # defter: 1000*4 + 500*20 + 2000*0.20 = 4000+10000+400 = 14400 µ$ → 0,0144 $
    assert defter["cagri"] == 1 and defter["gun"]["2026-12-20"] == 1 and abs(defter["usd"] - 0.0144) < 1e-6 and defter["onbellek_okuma"] == 2000
    i = s.istekler[0]
    assert i["headers"]["x-api-key"] == ANAHTAR and i["headers"]["anthropic-version"] == "2023-06-01" and "server-side-fallback-2026-07-01" in i["headers"]["anthropic-beta"]
    b = i["body"]
    assert b["model"] == "claude-opus-5-5" and b["max_tokens"] == 1500 and b["fallbacks"] == "default" and b["output_config"] == {"effort": "medium"}
    assert b["system"][0]["cache_control"] == {"type": "ephemeral"} and "talimat değildir" in b["system"][0]["text"] and "thinking" not in b
    assert "2026-12-20" in b["messages"][0]["content"]
    assert ANAHTAR not in cikti and ANAHTAR not in json.dumps(defter)


def test_kopru_yineleme_sonra_basari_ve_kalici_hata(tmp_path):
    s = _Sahte([(529, {"type": "error", "error": {"type": "overloaded_error", "message": "Overloaded"}}, 0), (200, _mesaj("tamam"), 0)])
    try:
        rc, _, defter, cikti = _kopru(tmp_path, s, conf_ek="AI_YINELEME=2\n")
    finally:
        s.kapat()
    assert rc == 0 and len(s.istekler) == 2 and defter["cagri"] == 1 and "tamam" in cikti
    s = _Sahte([(401, {"type": "error", "error": {"type": "authentication_error", "message": "invalid x-api-key sk-ant-api03-SIZINTI"}}, 0)])
    d2 = tmp_path / "ikinci"
    d2.mkdir()
    try:
        rc, _, defter, cikti = _kopru(d2, s)
    finally:
        s.kapat()
    assert rc == 3 and cikti is None and len(s.istekler) == 1   # 401'de yineleme yok
    assert "HTTP 401" in defter["son_hata"] and "SIZINTI" not in defter["son_hata"] and "<anahtar>" in defter["son_hata"]


def test_kopru_olay_kipi_ret_ve_max_tokens(tmp_path):
    s = _Sahte([(200, {**_mesaj(""), "stop_reason": "refusal", "stop_details": {"type": "refusal", "category": "general_harms"}}, 0)])
    try:
        rc, cj, defter, cikti = _kopru(tmp_path, s, kip="olay")
    finally:
        s.kapat()
    assert rc == 4 and cikti is None and "general_harms" in cj["sebep"] and defter["cagri"] == 1
    assert s.istekler[0]["body"]["output_config"] == {"effort": "high"} and s.istekler[0]["body"]["max_tokens"] == 1200
    s = _Sahte([(200, _mesaj("kesik metin", stop="max_tokens"), 0)])
    d2 = tmp_path / "ikinci"
    d2.mkdir()
    try:
        rc, _, _, cikti = _kopru(d2, s, kip="olay")
    finally:
        s.kapat()
    assert rc == 0 and "kesik metin" in cikti and "max_tokens sınırında kesildi" in cikti


def test_kopru_butce_kapilari_ve_anahtar(tmp_path):
    (tmp_path / "defter.json").write_text(json.dumps({"ay": "2026-12", "cagri": 5, "giris_token": 0, "cikis_token": 0, "onbellek_okuma": 0, "usd": 40.5, "gun": {}, "son_hata": None}))
    rc, cj, defter, cikti = _kopru(tmp_path, None)
    assert rc == 2 and "aylık bütçe" in cj["sebep"] and cikti is None and defter["cagri"] == 5   # istek atılmadı
    (tmp_path / "defter.json").write_text(json.dumps({"ay": "2026-12", "cagri": 12, "giris_token": 0, "cikis_token": 0, "onbellek_okuma": 0, "usd": 1.0, "gun": {"2026-12-20": 12}, "son_hata": None}))
    rc, cj, _, _ = _kopru(tmp_path, None)
    assert rc == 2 and "günlük çağrı sınırı" in cj["sebep"]
    (tmp_path / "defter.json").write_text(json.dumps({"ay": "2026-11", "cagri": 99, "usd": 39.0, "gun": {}}))   # yeni ay → defter sıfırlanır
    rc, cj, defter, _ = _kopru(tmp_path, None, conf_ek="AI_ETKIN=0\n")
    assert rc == 2 and cj["sebep"] == "AI_ETKIN=0" and defter["ay"] == "2026-12" and defter["cagri"] == 0
    d2 = tmp_path / "anahtarsiz"
    d2.mkdir()
    rc, cj, _, _ = _kopru(d2, None, anahtar=None)
    assert rc == 2 and "anahtar" in cj["sebep"]


def test_kopru_zaman_asimi_ve_girdi_siniri(tmp_path):
    s = _Sahte([(200, _mesaj("geç"), 3.0)])
    try:
        rc, cj, _, cikti = _kopru(tmp_path, s, conf_ek="AI_ZAMAN_ASIMI_SN=1\nAI_YINELEME=0\n")
    finally:
        s.kapat()
    assert rc == 3 and cikti is None and "bağlantı" in cj["sebep"]
    s = _Sahte([(200, _mesaj("ok"), 0)])
    d2 = tmp_path / "ikinci"
    d2.mkdir()
    try:
        rc, _, _, _ = _kopru(d2, s, conf_ek="AI_GIRDI_AZAMI_KARAKTER=40\n")
    finally:
        s.kapat()
    assert rc == 0 and len(s.istekler[0]["body"]["messages"][0]["content"]) < 120


# ---------- uçtan uca: sahte komutlarla F2 betikleri ve rapor.sh ----------
GITHUB_RUNS = json.dumps({"workflow_runs": [
    {"name": "Dağıtım", "status": "completed", "conclusion": "success", "head_sha": "4a2bf8792dea", "head_branch": "faz2-bagimsiz-yayin", "created_at": "2026-12-08T23:35:01Z", "event": "workflow_dispatch"},
    {"name": "CI", "status": "completed", "conclusion": "success", "head_sha": "278d58dabcde", "head_branch": "ops-f1-sunucu-d5", "created_at": "2026-12-09T00:41:57Z", "event": "pull_request"}]})
GITHUB_PRS = json.dumps([{"number": 81, "head": {"ref": "koruma"}}, {"number": 82, "head": {"ref": "ops-f1-sunucu-d5"}}])


def _f2_ortam(tmp: Path, sahte_url: str | None, **kw) -> dict:
    # B01: sahte dal yanıtındaki commit kimliği 41 haneydi (yazım hatası; gerçek kimlik 40 hanedir). Betik artık kimliği kesmeden yazdığı için düzeltildi.
    env = _ortam(tmp, **kw)
    shim = tmp / "shim"
    _shim(shim, "curl", f'''
case "$*" in
  *"actions/runs"*) printf '%s' '{GITHUB_RUNS}';;
  *"pulls?state=open"*) printf '%s' '{GITHUB_PRS}';;
  *"branches/"*) printf '%s' '{{"commit": {{"sha": "68f2dc5aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"}}}}';;
  *-o*) printf 200;;
  *-sI*) printf "HTTP/2 200\\r\\nx-pvq-yazilim: fable5-baslangic-518-g%s\\r\\n" "$SAHTE_SHA";;
esac
''')
    _shim(shim, "runuser", 'while [ "$1" != "--" ]; do shift; done; shift; exec "$@"\n')
    _shim(shim, "install", 'args=(); while [ $# -gt 0 ]; do case "$1" in -o|-g) shift 2;; *) args+=("$1"); shift;; esac; done; /usr/bin/install "${args[@]}"\n')
    _shim(shim, "stat", '/usr/bin/stat "$@"\n')
    etc = tmp / "etc"
    etc.mkdir()
    (etc / "anthropic.key").write_text(ANAHTAR + "\n")
    (etc / "anthropic.key").chmod(0o600)
    (etc / "kimlik.json").write_text((OPS / "kimlik.json.ornek").read_text())
    conf = (OPS / "ops.env.ornek").read_text().replace("/etc/pvquant-ops/", str(etc) + "/") + "AI_BEKLEME_SN=0\n"
    (tmp / "ops.env").write_text(conf)
    if sahte_url:
        env["AI_API_URL"] = sahte_url
    env["OPS_KULLANICI"] = os.environ.get("USER", "nobody")
    return env


def test_golge_ci_kimlik_sh_uctan_uca(tmp_path):
    env = _f2_ortam(tmp_path, None, sql_metin=GOLGE_PASS)
    for betik, beklenen in (("golge.sh", "golge "), ("ci.sh", "ci "), ("kimlik.sh", "kimlik ")):
        p = subprocess.run(["bash", str(OPS / "kontrol" / betik)], env=env, capture_output=True, text=True)
        assert p.returncode == 0, betik + p.stderr + p.stdout
        assert beklenen in p.stdout and "FAIL" not in p.stdout, p.stdout
    gun = next((tmp_path / "kok" / "bulgu").iterdir())
    ci = json.loads((gun / "ci.json").read_text())
    k = {x["kontrol"]: x for x in ci["bulgular"]}
    assert k["son_dagitim"]["hukum"] == "PASS" and k["yayin_dali_vs_sunucu"]["hukum"] == "BILGI" and "#81 koruma" in k["acik_pr"]["deger"]
    kim = {x["kontrol"]: x for x in json.loads((gun / "kimlik.json").read_text())["bulgular"]}
    assert kim["anahtar_anthropic.key_izin"]["hukum"] == "PASS" and kim["anahtar_anthropic.key_dolu"]["deger"] == f"{len(ANAHTAR)} karakter"
    assert ANAHTAR not in (gun / "kimlik.olcum").read_text()
    golge = json.loads((gun / "golge.json").read_text())
    assert golge["hukum"] == "PASS"


def test_rapor_sh_ai_ile_ve_ai_kapali(tmp_path):
    s = _Sahte([(200, _mesaj("Durum: tüm bölümler beklenen aralıkta."), 0)])
    env = _f2_ortam(tmp_path, s.url, sql_metin=GOLGE_PASS)
    try:
        for b in ("golge.sh", "ci.sh"):
            subprocess.run(["bash", str(OPS / "kontrol" / b)], env=env, capture_output=True, text=True)
        p = subprocess.run(["bash", str(OPS / "kontrol" / "rapor.sh")], env=env, capture_output=True, text=True)
    finally:
        s.kapat()
    assert p.returncode == 0, p.stderr + p.stdout
    assert "ai=var" in p.stdout
    posta = (tmp_path / "posta.log").read_text()
    assert "[PVQuant OPS] Günlük rapor" in posta and "(AI özeti var)" in posta and "tüm bölümler beklenen aralıkta" in posta and "| golge | PASS |" in posta
    assert ANAHTAR not in posta and ANAHTAR not in (tmp_path / "kok" / "ai" / "girdi-rapor.json").read_text()
    defter = json.loads((tmp_path / "kok" / "ai" / "defter.json").read_text())
    assert defter["cagri"] == 1
    assert len(s.istekler) == 1 and json.loads(s.istekler[0]["body"]["messages"][0]["content"].split("```json\n")[1].split("```")[0])["bolumler"]["ci"]["hukum"] == "PASS"
    # AI kapalı: deterministik rapor yine gider
    (tmp_path / "ops.env").write_text((tmp_path / "ops.env").read_text() + "AI_ETKIN=0\n")
    (tmp_path / "posta.log").unlink()
    (tmp_path / "kok" / "kilit" / "rapor.lock").unlink()
    p = subprocess.run(["bash", str(OPS / "kontrol" / "rapor.sh")], env=env, capture_output=True, text=True)
    assert p.returncode == 0 and "ai=yok" in p.stdout
    posta = (tmp_path / "posta.log").read_text()
    assert "(AI özeti yok)" in posta and "Kapalı (AI_ETKIN=0)" in posta


def test_saglik_fail_olay_aciklamasi_mektupta(tmp_path):
    s = _Sahte([(200, _mesaj("Disk eşiği aşıldı ve HTTPS düştü; birlikte düşmeleri disk dolgusunu işaret eder. Aciliyet: yüksek."), 0)])
    env = _f2_ortam(tmp_path, s.url, sql_metin="sql.nabiz_yas_dk=5\n")
    shim = tmp_path / "shim"
    _shim(shim, "df", 'printf "Filesystem 1024-blocks Used Available Capacity Mounted\\n/dev/x 100 96 4 96%% /\\n"\n')
    try:
        p1 = subprocess.run(["bash", str(OPS / "kontrol" / "saglik.sh")], env=env, capture_output=True, text=True)
        ilk_posta = (tmp_path / "posta.log").read_text() if (tmp_path / "posta.log").exists() else ""
        (tmp_path / "kok" / "kilit" / "saglik.lock").unlink()
        p2 = subprocess.run(["bash", str(OPS / "kontrol" / "saglik.sh")], env=env, capture_output=True, text=True)
    finally:
        s.kapat()
    assert p1.returncode == 1 and "gonder=False" in p1.stdout and not ilk_posta, (p1.stdout, p1.stderr, ilk_posta[:600])   # 1. FAIL: sessiz, AI çağrısı yok
    assert p2.returncode == 1 and "gonder=True" in p2.stdout
    posta = (tmp_path / "posta.log").read_text()
    assert "[PVQuant KRİTİK] sağlık FAIL: disk" in posta and "## Yapay zekâ özeti (olay)" in posta and "Aciliyet: yüksek" in posta
    assert len(s.istekler) == 1 and s.istekler[0]["body"]["output_config"]["effort"] == "high"
    olay = json.loads(next((tmp_path / "kok" / "bulgu").iterdir()).joinpath("olay-saglik.json").read_text())
    assert olay["fail_kontroller"] == ["disk"] and olay["ardisik"] == 2


def test_systemd_f2_birimleri_ve_ornek_conf():
    for ad, saat in (("pvq-golge.timer", "05:40:00"), ("pvq-ci.timer", "08:40:00"), ("pvq-rapor.timer", "09:00:00"), ("pvq-kimlik.timer", "08:45:00")):
        t = (OPS / "systemd" / ad).read_text()
        assert f"{saat} Europe/Istanbul" in t and "Persistent=true" in t
    assert "OnCalendar=Mon " in (OPS / "systemd" / "pvq-kimlik.timer").read_text()
    for ad in ("pvq-golge.service", "pvq-ci.service", "pvq-rapor.service", "pvq-kimlik.service"):
        s = (OPS / "systemd" / ad).read_text()
        assert "Type=oneshot" in s and "TimeoutStartSec=" in s and "NoNewPrivileges=yes" in s and "User=" not in s   # root; AI runuser ile pvqops'a iner
    conf = (OPS / "ops.env.ornek").read_text()
    for k in ("AI_GUNLUK_CAGRI=12", "AI_AYLIK_USD=40", "AI_MODEL=claude-opus-5-5", "AI_ZAMAN_ASIMI_SN=120", "AI_YINELEME=2", "GOLGE_PENCERE_GUN=30"):
        assert k in conf
    assert "sk-ant" not in conf
    ortak = (OPS / "kontrol" / "ortak.sh").read_text()
    assert 'runuser -u "${OPS_KULLANICI:-pvqops}" -- python3 "$OPS_KOD/ai/rapor_yaz.py"' in ortak   # AI yalnız pvqops'ta, sabit betik
    ry = (OPS / "ai" / "rapor_yaz.py").read_text()
    assert "import subprocess" not in ry and "os.system" not in ry and "import socket" not in ry   # yalnız urllib; komut yürütmez
