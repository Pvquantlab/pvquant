"""D13.1 yama 10 (20.12.2026) — D13-13: OPS e-postasında KISMİ ALICI REDDİ ve teslim durumu (OPS_EPOSTA_TESLIM=1; varsayılan KAPALI).

Bağımsız incelemenin 4. maddesi (kaynak okuması) burada DAVRANIŞ testiyle yeniden üretildi: `ops/kontrol/ortak.sh` içindeki GERÇEK
`posta_gonder` / `posta_gonder_html` kabuk işlevleri, api konteynerinde koşan GERÇEK satır içi Python parçası ve GERÇEK
`posta_service` kapısı; yalnız `docker compose exec … api python` çağrısı yerel yorumlayıcıya yönlendirilir ve SMTP sunucusu bu
makinede 127.0.0.1 üzerinde SAHTEDİR (d13_arac.SahteSMTP). Gerçek SMTP, gerçek alıcı, dış ağ YOK.

Kusur (bayrak kapalı = bugünkü davranış): iki alıcıdan biri reddedilince betik «posta ok» yazar, çıkış kodu 0'dır, ret hiçbir kayıtta
görünmez — düz metin, HTML ve geri dönüş yolunun üçünde de. PVQ_UYARI_TESLIM_DURUMU (kritik yol adayı) OPS yolunu ETKİLEMEZ.

Bayrak açıkken (kabul):
- dört sonuç ayrılır: kabul (0) · kısmi (5) · kesin ret (3) · belirsiz (6); yük okunamadı / gönderim hiç denenmedi (4) aynen;
- geçici (4xx) ve kalıcı (5xx) ret ayrı sayılır; otomatik yeniden gönderim YOKTUR (politika genişlemez);
- kabul eden alıcılara ikinci gönderim yapılmaz; belirsiz sonuçta körlemesine ikinci mektup gönderilmez;
- kayıt kişisel veri taşımaz (adres yok; yalnız sayılar ve sınıf): durum/posta_teslim.jsonl + durum/posta_hata.log + betiğin son satırı;
- işin sağlığı (rapor üretildi, betik 0 ile bitti) ile teslim durumu AYRI gösterilir."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

import d13_arac as a

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_ops_f2f3 as f23   # noqa: E402
from test_ops_f1 import _ortam, _shim   # noqa: E402

KOK = Path(__file__).resolve().parents[1]
OPS = KOK / "ops"
ALICI_1, ALICI_2, ALICI_3 = "birinci@alici.ornek.invalid", "ikinci@alici.ornek.invalid", "ucuncu@alici.ornek.invalid"
KONU = "[PVQuant OPS] Günlük rapor 2026-12-20: PASS (AI özeti yok)"

# `docker compose … exec -T -e KONU=… api python -c <kod>` → aynı kod yerel yorumlayıcıda (depo src ile); öteki alt komutlar deponun sahte düzeneği
DOCKER = r'''
a="$*"
case "$a" in
  *"api python"*)
    say=0; while [ $# -gt 0 ]; do
      case "$1" in
        -e) export "$2"; shift 2;;
        python) shift; say=$(( $(cat "$SAHTE_SAYAC" 2>/dev/null || echo 0) + 1 )); echo "$say" > "$SAHTE_SAYAC"; exec "$SAHTE_PYTHON" "$@";;
        *) shift;;
      esac
    done;;
  *" ps "*) printf "api running healthy\ncaddy running \ndb running healthy\nweb running \nworker running \n";;
  *"exec -T db psql"*) cat >/dev/null; cat "$SAHTE_SQL";;
  *"exec -T api env"*|*"exec -T worker env"*) printf "PVQUANT_MOD_C_MUSTERI=kapali\nPVQUANT_GOLGE_ETKIN=acik\nPVQUANT_MOD_C_GOLGE=acik\n";;
esac
'''


def _posta_ortami(env: dict, tmp: Path, smtp: a.SahteSMTP, alicilar: str, *, bayrak: bool, pythonpath: str | None = None) -> dict:
    _shim(tmp / "shim", "docker", DOCKER)
    env.update({"SAHTE_PYTHON": sys.executable, "SAHTE_SAYAC": str(tmp / "python_cagri.say"), "PYTHONPATH": pythonpath or str(KOK / "src"),
                "PVQ_SMTP_HOST": "127.0.0.1", "PVQ_SMTP_PORT": str(smtp.port), "PVQ_SMTP_TLS": "0", "PVQ_SMTP_FROM": "pvquant@gonderen.ornek.invalid",
                "PVQ_ALARM_TO": alicilar})
    env.pop("PVQ_SMTP_USER", None)
    if bayrak:
        (tmp / "ops.env").write_text((tmp / "ops.env").read_text() + "OPS_EPOSTA_TESLIM=1\n")
    return env


def _gonder(tmp_path, smtp, *, bicim="duz", bayrak=True, alicilar=f"{ALICI_1}, {ALICI_2}", pythonpath=None):
    """ortak.sh'deki GERÇEK kabuk işlevini çağırır. Döner: (çıkış kodu, stdout, kayıt satırları, posta_hata.log metni)."""
    env = _posta_ortami(_ortam(tmp_path), tmp_path, smtp, alicilar, bayrak=bayrak, pythonpath=pythonpath)
    (tmp_path / "govde.txt").write_text("Genel hüküm: PASS (geçti).\nİletişim: kisi@ornek.com görülmemeli.\n", encoding="utf-8")
    (tmp_path / "govde.html").write_text("<html><body><p>Genel hüküm: PASS (geçti).</p></body></html>", encoding="utf-8")
    komut = (f'posta_gonder_html "$KONU_T" "{tmp_path}/govde.txt" "{tmp_path}/govde.html"' if bicim == "html"
             else f'posta_gonder "$KONU_T" < "{tmp_path}/govde.txt"')
    p = subprocess.run(["bash", "-c", f'. "{OPS}/kontrol/ortak.sh"; set +e; {komut}; echo "rc=$? teslim=${{OPS_SON_TESLIM:-}}"'],
                       env={**env, "KONU_T": KONU}, capture_output=True, text=True)
    durum = tmp_path / "kok" / "durum"
    kayit = [json.loads(x) for x in (durum / "posta_teslim.jsonl").read_text().splitlines()] if (durum / "posta_teslim.jsonl").exists() else []
    hata = (durum / "posta_hata.log").read_text() if (durum / "posta_hata.log").exists() else ""
    son = [x for x in p.stdout.splitlines() if x.startswith("rc=")][-1]
    return int(son.split()[0][3:]), p.stdout + p.stderr, kayit, hata, son.split("teslim=", 1)[1]


@pytest.fixture
def smtp():
    sunucular = []

    def ac(**senaryo):
        s = a.SahteSMTP(**senaryo)
        sunucular.append(s)
        return s
    yield ac
    for s in sunucular:
        s.kapat()


# ============================================================================================ yeniden üretim (bayrak KAPALI)
@pytest.mark.parametrize("bicim", ["duz", "html"])
def test_o01_KUSUR_bayrak_kapaliyken_kismi_alici_reddi_gorunmez(tmp_path, smtp, bicim):
    """D13-13 OPS yolunda doğrulandı: iki alıcıdan biri reddedildi; betik «posta ok» dedi, çıkış 0, hiçbir kayıt yok."""
    s = smtp(alici_red={ALICI_2})
    rc, cikti, kayit, hata, teslim = _gonder(tmp_path, s, bicim=bicim, bayrak=False)
    assert rc == 0 and "posta ok" in cikti and kayit == [] and hata == "" and teslim == ""
    assert [m["alicilar"] for m in s.kabul] == [[ALICI_1]] and s.komutlar.count("RCPT") == 2            # sunucu ikinci alıcıyı reddetti; kimse fark etmedi


def test_o02_KUSUR_kritik_yol_bayragi_ops_yolunu_etkilemez(tmp_path, smtp, monkeypatch):
    """İncelemenin tespiti: PVQ_UYARI_TESLIM_DURUMU (yama 06 adayı) açık olsa da OPS mektubu eski kapıdan gider."""
    monkeypatch.setenv("PVQ_UYARI_TESLIM_DURUMU", "acik")
    s = smtp(alici_red={ALICI_2})
    rc, cikti, kayit, hata, _ = _gonder(tmp_path, s, bayrak=False)
    assert rc == 0 and "posta ok" in cikti and kayit == [] and hata == ""


# ============================================================================================ bayrak AÇIK: dört sonuç, iki biçim
@pytest.mark.parametrize("bicim", ["duz", "html"])
def test_o10_kabul(tmp_path, smtp, bicim):
    s = smtp()
    rc, cikti, kayit, hata, teslim = _gonder(tmp_path, s, bicim=bicim)
    assert rc == 0 and hata == "" and teslim == "kabul"
    assert len(kayit) == 1 and kayit[0]["durum"] == "kabul" and kayit[0]["alici"] == 2 and kayit[0]["reddedilen"] == 0 and kayit[0]["bicim"] == bicim
    assert [sorted(m["alicilar"]) for m in s.kabul] == [[ALICI_1, ALICI_2]]
    ham = s.kabul[0]["ham"].decode()
    assert ("multipart/alternative" in ham) is (bicim == "html") and "Date:" in ham


@pytest.mark.parametrize("bicim", ["duz", "html"])
def test_o11_kismi_alici_reddi_ayri_kaydedilir_ikinci_gonderim_yok(tmp_path, smtp, bicim):
    s = smtp(alici_red={ALICI_2})
    rc, cikti, kayit, hata, teslim = _gonder(tmp_path, s, bicim=bicim)
    assert rc == 5 and teslim == "kismi (1/2 alıcı reddedildi)"
    assert len(kayit) == 1 and kayit[0] | {"zaman": "", "konu": ""} == {
        "zaman": "", "konu": "", "bicim": bicim, "cikis": 5, "durum": "kismi", "asama": "kabul", "alici": 2, "reddedilen": 1, "reddedilen_kalici": 1,
        "reddedilen_gecici": 0, "sinif": "kalici"}
    assert "posta KISMİ teslim (1/2 alıcı reddedildi; 1 kalıcı, 0 geçici; kabul eden alıcılara yeniden gönderilmedi)" in hata and hata.count("\n") == 1
    assert len(s.kabul) == 1 and s.kabul[0]["alicilar"] == [ALICI_1] and s.baglanti == 1                 # kabul edene İKİNCİ mektup yok, yeniden bağlanma yok


@pytest.mark.parametrize("bicim", ["duz", "html"])
def test_o12_kesin_ret_butun_alicilar(tmp_path, smtp, bicim):
    s = smtp(alici_red={ALICI_1, ALICI_2})
    rc, cikti, kayit, hata, teslim = _gonder(tmp_path, s, bicim=bicim)
    assert rc == 3 and teslim == "red (kalici)" and s.kabul == [] and s.baglanti == 1
    assert kayit[0]["durum"] == "red" and kayit[0]["sinif"] == "kalici" and kayit[0]["reddedilen"] == 2 and kayit[0]["reddedilen_kalici"] == 2
    assert "posta gönderilemedi (kod 3; ret sınıfı: kalici)" in hata


@pytest.mark.parametrize("bicim", ["duz", "html"])
def test_o13_belirsiz_sonucta_korlemesine_ikinci_mektup_yok(tmp_path, smtp, bicim):
    """Gövde aktarıldı, sunucu yanıt vermeden koptu: teslim edilmiş de olabilir, edilmemiş de. Başarılı gösterilmez, yeniden gönderilmez."""
    s = smtp(govde="KOP")
    rc, cikti, kayit, hata, teslim = _gonder(tmp_path, s, bicim=bicim)
    assert rc == 6 and teslim == "belirsiz" and kayit[0]["durum"] == "belirsiz" and kayit[0]["asama"] == "govde"
    assert "posta teslimi BELİRSİZ (gövde aktarıldı, sunucu yanıtı alınamadı; yeniden gönderilmedi)" in hata
    assert s.baglanti == 1 and s.belirsiz is not None and s.kabul == []


def test_o14_gecici_ve_kalici_ret_ayri_sayilir_otomatik_yeniden_gonderim_yok(tmp_path, smtp):
    s = smtp(alici_gecici_red={ALICI_2}, alici_red={ALICI_3})
    rc, cikti, kayit, hata, teslim = _gonder(tmp_path, s, alicilar=f"{ALICI_1}, {ALICI_2}, {ALICI_3}")
    assert rc == 5 and kayit[0]["reddedilen"] == 2 and kayit[0]["reddedilen_gecici"] == 1 and kayit[0]["reddedilen_kalici"] == 1 and kayit[0]["sinif"] == "karisik"
    assert "2/3 alıcı reddedildi; 1 kalıcı, 1 geçici" in hata and s.baglanti == 1
    (tmp_path / "ikinci").mkdir()
    s2 = smtp(alici_gecici_red={ALICI_1, ALICI_2})                                                       # BÜTÜN alıcılar geçici reddedildi (gri liste)
    rc, cikti, kayit, hata, teslim = _gonder(tmp_path / "ikinci", s2)
    assert rc == 3 and teslim == "red (gecici)" and kayit[0]["sinif"] == "gecici" and kayit[0]["reddedilen_gecici"] == 2
    assert s2.baglanti == 1 and s2.kabul == []                                                           # geçici rette de kendiliğinden yeniden deneme YOK


def test_o15_baglanti_ve_gonderici_reddi_siniflari(tmp_path, smtp):
    s = smtp(gonderici_red=True)
    rc, _, kayit, hata, teslim = _gonder(tmp_path, s)
    assert rc == 3 and kayit[0]["durum"] == "red" and kayit[0]["sinif"] == "kalici" and kayit[0]["neden"] == "SMTPSenderRefused"
    (tmp_path / "kapali").mkdir()
    s2 = smtp(); s2.kapat()                                                                              # sunucuya hiç ulaşılamadı
    rc, _, kayit, hata, teslim = _gonder(tmp_path / "kapali", s2)
    assert rc == 3 and teslim == "red (baglanti)" and kayit[0]["sinif"] == "baglanti" and kayit[0]["asama"] == "baglanti"


def test_o16_kapanis_hatasi_kabulu_bozmaz(tmp_path, smtp):
    s = smtp(quit="KOP")
    rc, _, kayit, hata, teslim = _gonder(tmp_path, s)
    assert rc == 0 and teslim == "kabul" and hata == "" and len(s.kabul) == 1


@pytest.mark.parametrize("senaryo", [{"alici_red": {ALICI_2}}, {"govde": "KOP"}, {"alici_red": {ALICI_1, ALICI_2}}, {}])
def test_o17_kayit_kisisel_veri_tasimaz(tmp_path, smtp, senaryo):
    """Ret SAYISI kaydedilir; alıcı adresi, gönderici adresi ve gövdedeki e-posta hiçbir kayda, günlüğe ya da betik çıktısına yazılmaz."""
    rc, cikti, kayit, hata, teslim = _gonder(tmp_path, smtp(**senaryo))
    ham_kayit = (tmp_path / "kok" / "durum" / "posta_teslim.jsonl").read_text()
    for metin in (cikti, ham_kayit, hata, teslim):
        for yasak in (ALICI_1, ALICI_2, "alici.ornek.invalid", "gonderen.ornek.invalid", "kisi@ornek.com"):
            assert yasak not in metin, yasak
    assert set(kayit[0]) <= {"zaman", "konu", "bicim", "cikis", "durum", "asama", "neden", "sinif", "alici", "reddedilen", "reddedilen_gecici", "reddedilen_kalici"}
    assert kayit[0]["konu"] == KONU and kayit[0]["zaman"].endswith("Z")


def test_o18_alici_tanimsizsa_gonderim_denenmez_ve_kayda_duser(tmp_path, smtp):
    s = smtp()
    rc, _, kayit, hata, teslim = _gonder(tmp_path, s, alicilar="")
    assert rc == 3 and kayit[0]["durum"] == "red" and kayit[0]["asama"] == "yapilandirma" and s.baglanti == 0


def test_o19_eski_api_imajinda_ayrintili_kapi_yoksa_eski_kapi_kullanilir(tmp_path, smtp):
    """OPS betikleri api imajından AYRI kurulur. Bayrak açılmış ama konteynerdeki posta_service eskiyse (gonder_teslim yok) betik çökmez:
    eski bool kapıdan gönderir ve kayda «ayrintisiz» düşer (kısmi ret bu durumda yine görünmez — kayıt bunu açıkça söyler)."""
    eski = tmp_path / "eski_api" / "pvquant" / "services"
    eski.mkdir(parents=True)
    (eski.parent / "__init__.py").write_text("")
    (eski / "__init__.py").write_text("")
    taban = (KOK / "src" / "pvquant" / "services" / "posta_service.py").read_text().split("# ---------------------------------------------------------------- D13 (20.12.2026)")[0]
    assert "def gonder(" in taban and "gonder_ayrintili" not in taban
    (eski / "posta_service.py").write_text(taban)
    s = smtp(alici_red={ALICI_2})
    rc, _, kayit, hata, teslim = _gonder(tmp_path, s, pythonpath=str(tmp_path / "eski_api"))
    assert rc == 0 and teslim == "kabul (ayrıntısız: eski posta kapısı)" and kayit[0] | {"zaman": "", "konu": ""} == {
        "zaman": "", "konu": "", "bicim": "duz", "cikis": 0, "durum": "kabul", "asama": "ayrintisiz"}


# ============================================================================================ posta_service: sınıflandırılmış teslim
def test_o30_gonder_teslim_siniflari_ve_gonder_ayrintili_degismedi(monkeypatch, smtp):
    from pvquant.services import posta_service as p
    s = smtp(alici_gecici_red={ALICI_2})
    s.ortam(monkeypatch)
    r = p.gonder_teslim(f"{ALICI_1}, {ALICI_2}", "konu", "gövde")
    assert r == {"durum": "kismi", "asama": "kabul", "neden": "", "alici": 2, "reddedilen": 1, "reddedilen_gecici": 1, "reddedilen_kalici": 0, "sinif": "gecici"}
    assert p.gonder_ayrintili(f"{ALICI_1}, {ALICI_2}", "konu", "gövde") == {"durum": "kismi", "asama": "kabul", "neden": "", "alici": 2, "reddedilen": 1}   # yama 02 sözleşmesi AYNEN
    assert p.gonder(f"{ALICI_1}, {ALICI_2}", "konu", "gövde") is True                                   # eski kapı AYNEN (bool; kısmi ret = True)
    assert p.gonder_teslim(ALICI_1, "konu", "gövde") == {"durum": "kabul", "asama": "kabul", "neden": "", "alici": 1, "reddedilen": 0,
                                                         "reddedilen_gecici": 0, "reddedilen_kalici": 0, "sinif": None}
    monkeypatch.delenv("PVQ_SMTP_HOST")
    assert p.gonder_teslim(ALICI_1, "konu", "gövde")["durum"] == "red" and p.gonder_teslim(ALICI_1, "konu", "gövde")["sinif"] == "yapilandirma"


# ============================================================================================ rapor.sh uçtan uca: iş sağlığı ≠ teslim durumu
def _rapor(tmp_path, smtp_sunucu, *, teslim_bayrak: bool, sablon: str | None, alicilar=f"{ALICI_1}, {ALICI_2}", ortam_ek: dict | None = None):
    s = f23._Sahte([(200, f23._mesaj("Durum: tüm bölümler beklenen aralıkta."), 0)])
    env = f23._f2_ortam(tmp_path, s.url, sql_metin=f23.GOLGE_PASS)
    env = _posta_ortami(env, tmp_path, smtp_sunucu, alicilar, bayrak=teslim_bayrak)
    env.update(ortam_ek or {})
    if sablon is not None:
        (tmp_path / "ops.env").write_text((tmp_path / "ops.env").read_text() + f"OPS_EPOSTA_SABLON={sablon}\n")
    try:
        for b in ("golge.sh", "ci.sh"):
            subprocess.run(["bash", str(env.get("OPS_KOD", OPS)) + f"/kontrol/{b}"], env=env, capture_output=True, text=True)
        p = subprocess.run(["bash", str(env.get("OPS_KOD", OPS)) + "/kontrol/rapor.sh"], env=env, capture_output=True, text=True)
    finally:
        s.kapat()
    durum = tmp_path / "kok" / "durum"
    kayit = [json.loads(x) for x in (durum / "posta_teslim.jsonl").read_text().splitlines()] if (durum / "posta_teslim.jsonl").exists() else []
    hata = (durum / "posta_hata.log").read_text() if (durum / "posta_hata.log").exists() else ""
    return p, kayit, hata


@pytest.mark.parametrize("sablon", [None, "1"])
def test_o40_rapor_is_sagligi_ile_teslim_durumu_ayri_gorunur(tmp_path, smtp, sablon):
    """Rapor üretildi ve betik 0 ile bitti (iş sağlığı); ama mektup alıcıların yarısına ulaşmadı (teslim durumu). İkisi AYRI görünür:
    betiğin son satırı (journalctl -u pvq-rapor), durum/posta_teslim.jsonl ve — ertesi günkü raporun notuna giren — durum/posta_hata.log."""
    s = smtp(alici_red={ALICI_2})
    p, kayit, hata = _rapor(tmp_path, s, teslim_bayrak=True, sablon=sablon)
    son = p.stdout.strip().splitlines()[-1]
    assert p.returncode == 0 and son.startswith("rapor ") and son.endswith(" teslim=kismi (1/2 alıcı reddedildi)"), p.stdout + p.stderr
    assert [k["durum"] for k in kayit] == ["kismi"] and kayit[0]["bicim"] == ("html" if sablon else "duz") and "KISMİ teslim" in hata
    assert len(s.kabul) == 1 and s.baglanti == 1                                                         # şablon yolunda da eski biçimle İKİNCİ gönderim yok
    assert list((tmp_path / "kok" / "rapor").glob("*-gunluk.md"))                                        # yetkili kayıt yazıldı


def test_o41_rapor_bayrak_kapaliyken_cikti_ve_davranis_aynen(tmp_path, smtp):
    s = smtp(alici_red={ALICI_2})
    p, kayit, hata = _rapor(tmp_path, s, teslim_bayrak=False, sablon=None)
    son = p.stdout.strip().splitlines()[-1]
    assert p.returncode == 0 and "teslim=" not in p.stdout and son.startswith("rapor ") and son.endswith("ai=var") and kayit == [] and hata == ""


def test_o42_rapor_belirsiz_ve_kesin_rette_ikinci_mektup_yok(tmp_path, smtp):
    for ad, senaryo, beklenen in (("belirsiz", {"govde": "KOP"}, "teslim=belirsiz"), ("red", {"alici_red": {ALICI_1, ALICI_2}}, "teslim=red (kalici)")):
        d = tmp_path / ad
        d.mkdir()
        s = smtp(**senaryo)
        p, kayit, hata = _rapor(d, s, teslim_bayrak=True, sablon="1")
        assert p.returncode == 0 and p.stdout.strip().splitlines()[-1].endswith(beklenen), ad
        assert s.baglanti == 1 and len(kayit) == 1 and s.kabul == [], ad                                 # şablon yolu denedi; eski biçimle yeniden GÖNDERMEDİ


def test_o43_geri_donus_yolu_sablon_uretilemezse_tek_eski_bicim_teslimi_kaydedilir(tmp_path, smtp):
    kod = tmp_path / "kod"
    subprocess.run(["cp", "-r", str(OPS), str(kod)], check=True)
    (kod / "kontrol" / "eposta_sablon.py").write_text("import sys\nsys.exit(7)\n")
    s = smtp(alici_red={ALICI_2})
    p, kayit, hata = _rapor(tmp_path, s, teslim_bayrak=True, sablon="1", ortam_ek={"OPS_KOD": str(kod)})
    assert p.returncode == 0 and [(k["bicim"], k["durum"], k["reddedilen"]) for k in kayit] == [("duz", "kismi", 1)]
    assert len(s.kabul) == 1 and b"multipart" not in s.kabul[0]["ham"] and p.stdout.strip().splitlines()[-1].endswith("teslim=kismi (1/2 alıcı reddedildi)")


def test_o44_geri_donus_yolu_yuk_okunamazsa_gonderim_denenmedi_sonra_tek_eski_bicim(tmp_path, smtp):
    """HTML yükü konteynere bozuk ulaşırsa (kod 4) hiçbir SMTP bağlantısı açılmaz; rapor eski biçimle TEK kez gider ve iki adım da kayda düşer."""
    kod = tmp_path / "kod"
    subprocess.run(["cp", "-r", str(OPS), str(kod)], check=True)
    # şablon «başarıyla» biter ama boş bir govde.html üretir → konteynerdeki yük doğrulaması 4 döner (gönderim denenmez)
    (kod / "kontrol" / "eposta_sablon.py").write_text(
        "import json,sys,pathlib\na=sys.argv; c=pathlib.Path(a[a.index('--cikti')+1]); c.mkdir(parents=True, exist_ok=True)\n"
        "(c/'konu.txt').write_text('[PVQuant OPS] Günlük rapor X: PASS · sorun yok'); (c/'govde.txt').write_text('metin'); (c/'govde.html').write_text('   ')\n"
        "print(json.dumps({'durum':'ok'}))\n")
    s = smtp()
    p, kayit, hata = _rapor(tmp_path, s, teslim_bayrak=True, sablon="1", ortam_ek={"OPS_KOD": str(kod)})
    assert p.returncode == 0 and [(k["bicim"], k["durum"]) for k in kayit] == [("html", "denenmedi"), ("duz", "kabul")]
    assert s.baglanti == 1 and len(s.kabul) == 1 and p.stdout.strip().splitlines()[-1].endswith("teslim=kabul")
    assert "gönderim DENENMEDİ" in hata


# ============================================================================================ operatöre görünürlük ve varsayılan
def test_o50_kismi_teslim_ertesi_gunun_raporunda_not_olur(tmp_path, smtp):
    """durum/posta_hata.log → degerlendir.py gunluk özeti → rapor e-postasının NOTLAR bölümü (şablon). Adres yok, yalnız olgu."""
    import importlib.util
    s = smtp(alici_red={ALICI_2})
    _gonder(tmp_path, s)
    spec = importlib.util.spec_from_file_location("degerlendir", OPS / "kontrol" / "degerlendir.py")
    deg = importlib.util.module_from_spec(spec); spec.loader.exec_module(deg)
    (tmp_path / "bulgu" / "2026-12-21").mkdir(parents=True)
    ozet, _ = deg.gunluk_ozet(tmp_path / "bulgu", "2026-12-21", tmp_path / "kok" / "durum")
    assert any("KISMİ teslim (1/2 alıcı reddedildi" in x for x in ozet["bolumler"]["posta_hata.log"])
    spec = importlib.util.spec_from_file_location("eposta_sablon", OPS / "kontrol" / "eposta_sablon.py")
    sab = importlib.util.module_from_spec(spec); spec.loader.exec_module(sab)
    from test_d13_b_ops_eposta import ops_ozet
    o = ops_ozet()
    o["bolumler"]["posta_hata.log"] = ozet["bolumler"]["posta_hata.log"]
    e = sab.eposta(o, None)
    assert "Sunucuda posta gönderim hatası kaydı var (son 1 satır)." in e["metin"]
    assert "Kayıtlara göre en az bir OPS e-postası alıcıların bir kısmına ulaşmadı; alıcı adreslerini kontrol edin." in e["metin"]
    assert ALICI_2 not in e["metin"] and ALICI_2 not in e["html"]
    o["bolumler"]["posta_hata.log"] = ["2026-12-20T06:00:00Z posta gönderilemedi: [PVQuant OPS] D5"]   # eski tür satır: ek not YOK (bayrak kapalı çıktısı aynen)
    assert "alıcıların bir kısmına ulaşmadı" not in sab.eposta(o, None)["metin"]


def test_o51_varsayilan_kapali_ve_ornek_yapilandirma():
    ornek = (OPS / "ops.env.ornek").read_text()
    assert "# OPS_EPOSTA_TESLIM=1" in ornek and "\nOPS_EPOSTA_TESLIM=1" not in ornek                    # örnekte yorum satırı: varsayılan KAPALI
    ortak = (OPS / "kontrol" / "ortak.sh").read_text()
    assert '[ "${OPS_EPOSTA_TESLIM:-0}" = 1 ]' in ortak
    assert subprocess.run(["bash", "-n", str(OPS / "kontrol" / "ortak.sh")]).returncode == 0 and subprocess.run(["bash", "-n", str(OPS / "kontrol" / "rapor.sh")]).returncode == 0
