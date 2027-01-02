"""D13.3 yama 13 (20.12.2026) — R8-A / R8-B: sağlık ve dağıtım DUR / KURU PROVA posta İŞARETLERİ gönderim sonucuna bağlanır.

Koruma: OPS_EPOSTA_ISARET_TESLIM=1 (varsayılan KAPALI) ve yalnız OPS_EPOSTA_TESLIM=1 ile birlikte etkilidir. Kabul:
- «bildirildi» TAM kabulden önce yazılmaz; işin sonucu (hüküm / sicil / çıkış kodu), gönderim denemesi ve SMTP kabulü AYRI kayıtlardır;
- yalnız KESİN GEÇİCİ rette (hiçbir alıcı kabul edilmedi, bütün retler 4xx) ve yalnız aynı güncel olay için, sonraki doğal kontrolde EN ÇOK
  BİR ek posta denemesi; kısmi, kalıcı, belirsiz sonuçta, sonucu yazılamamış denemede ve kayıt kaybında toplu tekrar YOK; eksik teslim görünür;
- dağıtım işlemi ya da onayı posta için ASLA yinelenmez; ana iş çıkışı ve dağıtım mantığı değişmez;
- iki çalışan, yeniden başlama, kabul sonrası kayıt kaybı ve eskimiş karar sınanır.

Dış etki YOK (yama 10 / D13.2 R8 düzeneği): docker, git, curl, openssl, timeout, sleep, df SAHTE; `api python` çağrısı yerel yorumlayıcıya
yönlenir (GERÇEK satır içi Python + GERÇEK posta_service); SMTP 127.0.0.1 üzerinde SAHTE; depo adı ve site sahte; ssh / scp / rsync / gh
çağrılırsa test başarısız. `dagit.sh` gerçek kipi yalnız bu sahte düzenekte koşar («dispatch» sahte curl'ün günlük satırıdır).
İki çalışan sınaması GERÇEK `flock` ister; yoksa o test atlanır (engelli sayılır, geçti sayılmaz)."""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_ops_f4 as f4   # noqa: E402
from test_d13_2_r8_ops_posta_cagrilari import (ALICI_1, ALICI_2, OPS, _dagit_ortami, _kayitlar, _kos, _saglik_ortami, smtp)   # noqa: E402, F401
from test_ops_f1 import _shim   # noqa: E402

IKISI = {ALICI_1, ALICI_2}
DF_FAIL = 'printf "Filesystem 1024-blocks Used Available Capacity Mounted\\n/dev/x 100 96 4 96%% /\\n"\n'
DF_PASS = 'printf "Filesystem 1024-blocks Used Available Capacity Mounted\\n/dev/x 100 40 60 40%% /\\n"\n'
# teslim sonucu → (SMTP senaryosu, teslim kaydındaki durum, sunucunun kabul ettiği mektup sayısı)
KESIN = {
    "kismi_kalici": ({"alici_red": {ALICI_2}}, "kismi", 1),
    "kismi_gecici": ({"alici_gecici_red": {ALICI_2}}, "kismi", 1),
    "kalici_ret": ({"alici_red": IKISI}, "red", 0),
    "karisik_ret": ({"alici_red": {ALICI_1}, "alici_gecici_red": {ALICI_2}}, "red", 0),
    "belirsiz": ({"govde": "KOP"}, "belirsiz", 0),
}
GECICI = {"alici_gecici_red": IKISI}   # KESİN GEÇİCİ ret: hiçbir alıcı kabul edilmedi, bütün retler 450


def _koruma(tmp: Path, deger: str = "1"):
    (tmp / "ops.env").write_text((tmp / "ops.env").read_text() + f"OPS_EPOSTA_ISARET_TESLIM={deger}\n")


def _durum(tmp: Path) -> dict:
    return json.loads((tmp / "kok" / "durum" / "saglik.durum.json").read_text())


def _imza(tmp: Path) -> dict:
    return json.loads((tmp / "kok" / "durum" / "dagit.imza.json").read_text())


def _saglik(tmp, s, *, koruma="1", teslim=True):
    env = _saglik_ortami(tmp, s, bayrak=teslim)
    if koruma is not None:
        _koruma(tmp, koruma)
    return env


def _dagit(tmp, s, *, kuru="1", conf_ek="", koruma=True, **kw):
    env = _dagit_ortami(tmp, s, kuru=kuru, conf_ek=conf_ek, **kw)
    if koruma:
        _koruma(tmp)
    return env


def _dagit_kos(env, tmp):
    (tmp / "kok" / "kilit" / "dagit.lock").unlink(missing_ok=True)
    return f4._dagit(env)


# ============================================================================================ R8-A: sağlık
def test_s01_bildirildi_tam_kabulden_once_yazilmaz(tmp_path, smtp):
    """Karar anında (mektup gitmeden) «bildirildi» YAZILMAZ; sunucu bütün alıcılar için kabul edince yazılır. Hüküm ve çıkış kodu aynı."""
    s = smtp()
    env = _saglik(tmp_path, s)
    p1 = _kos("saglik.sh", env, tmp_path)
    assert p1.returncode == 1 and "FAIL gonder=False" in p1.stdout and _durum(tmp_path)["bildirildi"] is False and "teslim" not in _durum(tmp_path)
    p2 = _kos("saglik.sh", env, tmp_path)
    d = _durum(tmp_path)
    assert p2.returncode == 1 and "FAIL gonder=True teslim=kabul" in p2.stdout, p2.stdout + p2.stderr
    assert d["bildirildi"] is True and d["denendi"] is True and d["teslim"]["sonuc"] == "kabul" and d["teslim"]["tur"] == "fail" and d["son_gonderim"]
    assert s.baglanti == 1 and len(s.kabul) == 1
    # karar dosyası: işin sonucu ayrı (hüküm), gönderim denemesi ayrı (gonder), SMTP kabulü ayrı (saglik.teslim.json)
    karar = json.loads((tmp_path / "kok" / "durum" / "saglik.karar.json").read_text())
    teslim = json.loads((tmp_path / "kok" / "durum" / "saglik.teslim.json").read_text())
    assert karar["hukum"] == "FAIL" and karar["gonder"] is True and teslim == {"yazildi": True, "sonuc": "kabul", "sinif": None, "tur": "fail", "bildirildi": True, "ek_deneme": 0}


@pytest.mark.parametrize("sonuc", list(KESIN))
def test_s02_kismi_kalici_karisik_belirsiz_sonucta_tekrar_yok_eksik_teslim_gorunur(tmp_path, smtp, sonuc):
    """Dört ardışık FAIL turu: TEK gönderim denemesi (yeniden deneme yok). «bildirildi» yazılmaz; sonuç durum dosyasında, betiğin son satırında
    ve posta_hata.log'da görünür. Kabul eden alıcıya ikinci mektup gitmez."""
    senaryo, durum, kabul = KESIN[sonuc]
    s = smtp(**senaryo)
    env = _saglik(tmp_path, s)
    cikti = [_kos("saglik.sh", env, tmp_path) for _ in range(4)]
    d = _durum(tmp_path)
    assert [p.returncode for p in cikti] == [1, 1, 1, 1] and sum("gonder=True" in p.stdout for p in cikti) == 1
    assert s.baglanti == 1 and len(s.kabul) == kabul
    assert d["bildirildi"] is False and d["denendi"] is True and d["teslim"]["sonuc"] == durum and d["teslim"]["ek_deneme"] == 0
    assert f"gonder=True teslim={durum}" in cikti[1].stdout
    kayit, hata = _kayitlar(tmp_path)
    assert [k["durum"] for k in kayit] == [durum] and hata.strip() != "" and "@" not in json.dumps(kayit) + hata + json.dumps(d)


def test_s03_kesin_gecici_rette_sonraki_kontrolde_tek_ek_deneme(tmp_path, smtp):
    """KESİN GEÇİCİ ret (iki alıcı da 450): sonraki doğal kontrolde olay sürüyorsa BİR ek deneme; o da reddedilirse başka deneme yok."""
    s = smtp(**GECICI)
    env = _saglik(tmp_path, s)
    cikti = [_kos("saglik.sh", env, tmp_path) for _ in range(6)]
    d = _durum(tmp_path)
    assert [("gonder=True" in p.stdout) for p in cikti] == [False, True, True, False, False, False]
    assert s.baglanti == 2 and len(s.kabul) == 0 and d["bildirildi"] is False and d["teslim"] == {**d["teslim"], "sonuc": "red", "sinif": "gecici", "ek_deneme": 1}
    assert "teslim=red (gecici)" in cikti[1].stdout and "teslim=red (gecici)" in cikti[2].stdout
    assert all(p.returncode == 1 for p in cikti) and _kayitlar(tmp_path)[1].count("posta gönderilemedi") == 2


def test_s04_ek_deneme_kabul_edilince_bildirildi_yazilir_ve_durur(tmp_path, smtp):
    """Geçici ret → posta düzeldi → ek deneme KABUL: «bildirildi» artık yazılır; sonraki turlarda mektup yok. Tekilleme saati ilk denemeden sayılır."""
    s = smtp(**GECICI)
    env = _saglik(tmp_path, s)
    _kos("saglik.sh", env, tmp_path); _kos("saglik.sh", env, tmp_path)
    ilk = _durum(tmp_path)["son_gonderim"]
    s.senaryo.clear()
    p = [_kos("saglik.sh", env, tmp_path) for _ in range(3)]
    d = _durum(tmp_path)
    assert [("gonder=True" in x.stdout) for x in p] == [True, False, False] and "teslim=kabul" in p[0].stdout
    assert s.baglanti == 2 and len(s.kabul) == 1 and d["bildirildi"] is True and d["son_gonderim"] == ilk and d["teslim"]["ek_deneme"] == 1


def test_s05_eskimis_karar_olay_bitince_fail_mektubu_yeniden_denenmez(tmp_path, smtp):
    """Geçici ret sonrası durum DÜZELİR: FAIL mektubunun ek denemesi yapılmaz (olay artık güncel değil). «Sağlık düzeldi» mektubu gider ve FAIL
    bildiriminin teslim edilemediğini AÇIKÇA söyler."""
    s = smtp(**GECICI)
    env = _saglik(tmp_path, s)
    _kos("saglik.sh", env, tmp_path); _kos("saglik.sh", env, tmp_path)
    s.senaryo.clear()
    _shim(tmp_path / "shim", "df", DF_PASS)
    p = _kos("saglik.sh", env, tmp_path)
    assert p.returncode == 0 and "PASS gonder=True teslim=kabul" in p.stdout, p.stdout + p.stderr
    assert s.baglanti == 2 and len(s.kabul) == 1
    ham = s.kabul[0]["ham"]
    assert b"FAIL bildirimi" in _coz(ham) and b"teslim edilemedi" in _coz(ham) and b"red" in _coz(ham)
    kayit = _kayitlar(tmp_path)[0]
    assert [k["durum"] for k in kayit] == ["red", "kabul"] and "sağlık düzeldi" in kayit[-1]["konu"]
    d = _durum(tmp_path)
    assert d["bildirildi"] is False and d["denendi"] is False and d["teslim"]["tur"] == "duzeldi" and d["teslim"]["sonuc"] == "kabul"
    p = _kos("saglik.sh", env, tmp_path)
    assert "PASS gonder=False" in p.stdout and s.baglanti == 2


def _coz(ham: bytes) -> bytes:
    """Sahte SMTP'nin aldığı ham ileti (base64 gövde) → çözülmüş bayt."""
    import email
    m = email.message_from_bytes(ham)
    return b"\n".join(p.get_payload(decode=True) or b"" for p in m.walk() if not p.is_multipart())


def test_s06_kabulden_sonra_duzelme_mektubu_olagan(tmp_path, smtp):
    """Tam kabul edilmiş FAIL bildiriminden sonra düzelme: tek «sağlık düzeldi», teslim notu YOK (bugünkü metin)."""
    s = smtp()
    env = _saglik(tmp_path, s)
    _kos("saglik.sh", env, tmp_path); _kos("saglik.sh", env, tmp_path)
    _shim(tmp_path / "shim", "df", DF_PASS)
    p = _kos("saglik.sh", env, tmp_path)
    assert "PASS gonder=True teslim=kabul" in p.stdout and len(s.kabul) == 2 and b"teslim edilemedi" not in _coz(s.kabul[1]["ham"])


def test_s07_yeniden_baslama_sonucu_yazilamayan_deneme_tekrarlanmaz(tmp_path, smtp):
    """Yeniden başlama benzetimi: mektup gönderildi ama süreç sonucu yazamadan öldü (durumda `teslim.sonuc` = «bekliyor» kaldı). Sunucu kabul
    etmiş olabilir → sonraki turlarda toplu tekrar YOK; durum «bekliyor» olarak görünür kalır; «bildirildi» yazılmaz."""
    s = smtp()
    env = _saglik(tmp_path, s)
    _kos("saglik.sh", env, tmp_path); _kos("saglik.sh", env, tmp_path)
    yol = tmp_path / "kok" / "durum" / "saglik.durum.json"
    d = json.loads(yol.read_text())
    d["bildirildi"], d["teslim"] = False, {"tur": "fail", "deneme": d["teslim"]["deneme"], "sonuc": "bekliyor", "ek_deneme": 0}   # sonuç adımı hiç koşmadı
    yol.write_text(json.dumps(d))
    p = [_kos("saglik.sh", env, tmp_path) for _ in range(3)]
    assert all("gonder=False" in x.stdout for x in p) and s.baglanti == 1
    assert _durum(tmp_path)["teslim"]["sonuc"] == "bekliyor" and _durum(tmp_path)["bildirildi"] is False


@pytest.mark.parametrize("sonuc", ["kabul", "kismi_kalici", "belirsiz"])
def test_s08_kabul_sonrasi_kayit_kaybinda_toplu_tekrar_yok(tmp_path, smtp, sonuc):
    """Sunucu mektubu aldıktan (ya da almış olabileceği belirsiz sonuçtan) sonra durum dosyası KAYBOLUR. Eski kodda iki FAIL turu sonra aynı
    mektup yeniden giderdi. Koruma açıkken teslim kaydına (durum/posta_teslim.jsonl) bakılır: tekilleme süresi içinde yeniden gönderilmez."""
    s = smtp(**(KESIN[sonuc][0] if sonuc != "kabul" else {}))
    env = _saglik(tmp_path, s)
    _kos("saglik.sh", env, tmp_path); _kos("saglik.sh", env, tmp_path)
    (tmp_path / "kok" / "durum" / "saglik.durum.json").unlink()
    p = [_kos("saglik.sh", env, tmp_path) for _ in range(4)]
    d = _durum(tmp_path)
    assert all("gonder=False" in x.stdout for x in p) and s.baglanti == 1
    assert d["denendi"] is True and d["bildirildi"] is (sonuc == "kabul") and d["teslim"]["kaynak"] == "teslim_kaydi"


def test_s09_kesin_ret_sonrasi_kayit_kaybi_eski_dogal_kural(tmp_path, smtp):
    """Kesin kalıcı ret (hiçbir alıcıya ulaşmadı) + durum dosyası kaybı: kayıt sıfırdan başlar; ARDISIK koşulu yeniden dolunca OLAĞAN ilk
    bildirim (tek mektup) gider. Bu bir toplu tekrar değildir; reddedilen mektubun kendisi için ek deneme yapılmamıştır."""
    s = smtp(alici_red=IKISI)
    env = _saglik(tmp_path, s)
    _kos("saglik.sh", env, tmp_path); _kos("saglik.sh", env, tmp_path); _kos("saglik.sh", env, tmp_path)
    assert s.baglanti == 1
    (tmp_path / "kok" / "durum" / "saglik.durum.json").unlink()
    p = [_kos("saglik.sh", env, tmp_path) for _ in range(3)]
    assert [("gonder=True" in x.stdout) for x in p] == [False, True, False] and s.baglanti == 2


def test_s09b_kapanmis_olayin_teslim_kaydi_yeni_olayi_susturmaz(tmp_path, smtp):
    """Kayıt kaybı korumasının sınırı: FAIL bildirildi, düzeldi («sağlık düzeldi» gitti), durum dosyası kayboldu, YENİ bir FAIL olayı başladı.
    Eski olayın kabul kaydı yeni olayın kritik mektubunu SUSTURMAZ: ARDISIK dolunca olağan bildirim gider."""
    s = smtp()
    env = _saglik(tmp_path, s)
    _kos("saglik.sh", env, tmp_path); _kos("saglik.sh", env, tmp_path)
    _shim(tmp_path / "shim", "df", DF_PASS)
    _kos("saglik.sh", env, tmp_path)
    assert len(s.kabul) == 2
    (tmp_path / "kok" / "durum" / "saglik.durum.json").unlink()
    _shim(tmp_path / "shim", "df", DF_FAIL)
    p = [_kos("saglik.sh", env, tmp_path) for _ in range(2)]
    assert [("gonder=True" in x.stdout) for x in p] == [False, True] and len(s.kabul) == 3 and "kaynak" not in _durum(tmp_path)["teslim"]


@pytest.mark.skipif(shutil.which("flock") is None, reason="ENGELLİ: gerçek flock yok — iki çalışan sınaması bu ortamda yapılamadı")
def test_s10_ayni_anda_iki_calisan_tek_mektup(tmp_path, smtp):
    """İki `saglik.sh` aynı anda (GERÇEK flock): biri kilidi alır ve tek mektubu gönderir; öteki «zaten çalışıyor» deyip çıkar. Tek SMTP oturumu."""
    s = smtp()
    env = _saglik(tmp_path, s)
    _kos("saglik.sh", env, tmp_path)                                                    # 1. FAIL (sessiz)
    _shim(tmp_path / "shim", "flock", f'exec {shutil.which("flock")} "$@"\n')
    _shim(tmp_path / "shim", "df", f'{sys.executable} -c "import time; time.sleep(1.5)"\n' + DF_FAIL)   # kilit tutulurken ikinci çalışan gelsin
    (tmp_path / "kok" / "kilit" / "saglik.lock").unlink(missing_ok=True)
    surecler = [subprocess.Popen(["bash", str(OPS / "kontrol" / "saglik.sh")], env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) for _ in range(2)]
    cikti = [x.communicate(timeout=120)[0] for x in surecler]
    assert sum("zaten çalışıyor" in c for c in cikti) == 1 and sum("gonder=True teslim=kabul" in c for c in cikti) == 1, cikti
    assert s.baglanti == 1 and len(s.kabul) == 1 and _durum(tmp_path)["bildirildi"] is True


def test_s11_duzelme_mektubu_kesin_gecici_rette_tek_ek_deneme(tmp_path, smtp):
    """«Sağlık düzeldi» mektubu kesin geçici ret alırsa, durum hâlâ PASS iken sonraki kontrolde BİR ek deneme; sonra durur."""
    s = smtp()
    env = _saglik(tmp_path, s)
    _kos("saglik.sh", env, tmp_path); _kos("saglik.sh", env, tmp_path)
    s.senaryo.update(GECICI)
    _shim(tmp_path / "shim", "df", DF_PASS)
    p = [_kos("saglik.sh", env, tmp_path) for _ in range(4)]
    assert [("gonder=True" in x.stdout) for x in p] == [True, True, False, False] and s.baglanti == 3 and len(s.kabul) == 1
    assert all(x.returncode == 0 for x in p) and _durum(tmp_path)["teslim"] == {**_durum(tmp_path)["teslim"], "tur": "duzeldi", "sonuc": "red", "ek_deneme": 1}


@pytest.mark.parametrize("teslim,koruma", [(False, "1"), (True, "0"), (True, None)])
def test_s12_bagimlilik_ve_varsayilan_kapali(tmp_path, smtp, teslim, koruma):
    """Koruma yalnız İKİ bayrak da açıkken etkilidir. OPS_EPOSTA_TESLIM kapalıyken (ya da koruma kapalı / tanımsızken) eski davranış AYNEN:
    «bildirildi» karar anında yazılır (R8-A kusuru sürer), durum dosyasına yeni alan eklenmez, kesin geçici rette ek deneme YOK."""
    s = smtp(**GECICI)
    env = _saglik(tmp_path, s, koruma=koruma, teslim=teslim)
    cikti = "".join(_kos("saglik.sh", env, tmp_path).stdout for _ in range(4))
    d = _durum(tmp_path)
    assert cikti.count("gonder=True") == 1 and s.baglanti == 1 and d["bildirildi"] is True
    assert set(d) == {"ardisik", "son_gonderim", "bildirildi", "son_hukum", "son_zaman"} and "teslim=" not in cikti.split("gonder=True")[1].splitlines()[0]
    assert not (tmp_path / "kok" / "durum" / "saglik.teslim.json").exists()


def test_s13_eski_posta_kapisi_ayrintisiz_kabul_ve_ret(tmp_path, smtp, monkeypatch):
    """Eski api imajı uyumu (ayrıntılı kapı yok → `asama: ayrintisiz`): kabulde işaret yazılır; rette sınıf bilinmediği için ek deneme YAPILMAZ."""
    eski = tmp_path / "eski_src" / "pvquant" / "services"
    eski.mkdir(parents=True)
    (eski.parent / "__init__.py").write_text("")
    (eski / "__init__.py").write_text("")
    (eski / "posta_service.py").write_text(
        "import os, smtplib\nfrom email.mime.text import MIMEText\n"
        "def gonder(kime, konu, govde, html=None):\n"
        "    try:\n"
        "        m = MIMEText(govde, 'plain', 'utf-8'); m['Subject'] = konu; m['From'] = os.environ['PVQ_SMTP_FROM']; m['To'] = kime\n"
        "        srv = smtplib.SMTP(os.environ['PVQ_SMTP_HOST'], int(os.environ['PVQ_SMTP_PORT']), timeout=15); srv.send_message(m); srv.quit(); return True\n"
        "    except Exception:\n        return False\n")
    s = smtp(**GECICI)
    env = _saglik(tmp_path, s)
    env["PYTHONPATH"] = str(tmp_path / "eski_src")
    p = [_kos("saglik.sh", env, tmp_path) for _ in range(4)]
    assert [("gonder=True" in x.stdout) for x in p] == [False, True, False, False] and s.baglanti == 1      # sınıfsız ret: ek deneme yok
    assert _durum(tmp_path)["bildirildi"] is False and _durum(tmp_path)["teslim"]["sonuc"] == "red" and "sinif" not in _durum(tmp_path)["teslim"]
    s2 = smtp()
    (tmp_path / "b").mkdir()
    env = _saglik(tmp_path / "b", s2)
    env["PYTHONPATH"] = str(tmp_path / "eski_src")
    _kos("saglik.sh", env, tmp_path / "b"); p = _kos("saglik.sh", env, tmp_path / "b")
    assert "teslim=kabul (ayrıntısız: eski posta kapısı)" in p.stdout and _durum(tmp_path / "b")["bildirildi"] is True


# ============================================================================================ değerlendirme çekirdeği (birim)
def test_c01_teslim_coz_celiskide_bilinmiyor():
    sys.path.insert(0, str(OPS / "kontrol"))
    import degerlendir as dg
    assert dg.teslim_coz("kabul", 0) == ("kabul", None) and dg.teslim_coz("kabul (ayrıntısız: eski posta kapısı)", 0) == ("kabul", None)
    assert dg.teslim_coz("red (gecici)", 3) == ("red", "gecici") and dg.teslim_coz("red (sinif yok)", 3) == ("red", None)
    assert dg.teslim_coz("kismi (1/2 alıcı reddedildi)", 5) == ("kismi", None) and dg.teslim_coz("belirsiz", 6) == ("belirsiz", None)
    assert dg.teslim_coz("kabul", 3) == ("bilinmiyor", None) and dg.teslim_coz("red (gecici)", 0) == ("bilinmiyor", None)   # metin ile kod çelişiyor
    assert dg.teslim_coz("bilinmiyor", 3) == ("bilinmiyor", None) and dg.teslim_coz("", 125) == ("bilinmiyor", None)        # sınıfı bilinmeyen ret yeniden denenmez
    assert dg.teslim_coz("bilinmiyor", 0) == ("kabul", None) and dg.teslim_coz("", 4) == ("denenmedi", None)


# ============================================================================================ R8-B: dağıtım DUR / KURU PROVA
KORUNAN = "KORUNAN_SAATLER=00:00-23:59\n"


@pytest.mark.parametrize("yol", ["kuru_prova", "dur"])
def test_g01_kabulde_isaret_ve_tekilleme(tmp_path, smtp, yol):
    """Kabul: tek mektup; ayrıntılı işaret «bildirildi», eski işaret dosyası da yazılı; ikinci turda mektup yok. İş çıkışı aynı."""
    s = smtp()
    env = _dagit(tmp_path, s, conf_ek=KORUNAN if yol == "dur" else "")
    p1, p2 = _dagit_kos(env, tmp_path), _dagit_kos(env, tmp_path)
    kod = 1 if yol == "dur" else 0
    assert p1.returncode == kod and p2.returncode == kod and "dagit posta: gonder teslim=kabul" in p1.stdout and "dagit posta: atla" in p2.stdout
    j = _imza(tmp_path)
    assert j["bildirildi"] is True and j["teslim"] == "kabul" and (tmp_path / "kok" / "durum" / "dagit.imza").read_text().strip() == j["imza"]
    assert s.baglanti == 1 and len(s.kabul) == 1
    konu = _kayitlar(tmp_path)[0][0]["konu"]
    assert ("dağıtım DUR (KURU)" in konu) if yol == "dur" else ("dağıtım KURU PROVA: DEVAM edilecekti" in konu)
    if yol == "kuru_prova":
        assert b"KURU PROVA:" in _coz(s.kabul[0]["ham"]) and "Hiçbir eylem yapılmadı".encode() in _coz(s.kabul[0]["ham"])


@pytest.mark.parametrize("sonuc", list(KESIN))
@pytest.mark.parametrize("yol", ["kuru_prova", "dur"])
def test_g02_kismi_kalici_karisik_belirsiz_sonucta_tekrar_yok(tmp_path, smtp, sonuc, yol):
    """Üç tur: TEK gönderim denemesi. «bildirildi» yazılmaz; sonuç işaret kaydında ve posta_hata.log'da görünür."""
    senaryo, durum, kabul = KESIN[sonuc]
    s = smtp(**senaryo)
    env = _dagit(tmp_path, s, conf_ek=KORUNAN if yol == "dur" else "")
    p = [_dagit_kos(env, tmp_path) for _ in range(3)]
    j = _imza(tmp_path)
    assert s.baglanti == 1 and len(s.kabul) == kabul and j["bildirildi"] is False and j["teslim"] == durum and j["ek_deneme"] == 0
    assert "dagit posta: gonder teslim=" + durum in p[0].stdout and all("dagit posta: atla" in x.stdout for x in p[1:])
    assert _kayitlar(tmp_path)[1].strip() != "" and "@" not in json.dumps(j)


@pytest.mark.parametrize("yol", ["kuru_prova", "dur"])
def test_g03_kesin_gecici_rette_tek_ek_deneme(tmp_path, smtp, yol):
    """Kesin geçici ret: sonraki turda aynı onay + aynı sonuç sürüyorsa BİR ek deneme; reddedilirse başka deneme yok. Posta düzelirse ek deneme
    kabul edilir ve «bildirildi» yazılır."""
    s = smtp(**GECICI)
    env = _dagit(tmp_path, s, conf_ek=KORUNAN if yol == "dur" else "")
    p = [_dagit_kos(env, tmp_path) for _ in range(4)]
    assert s.baglanti == 2 and len(s.kabul) == 0 and _imza(tmp_path)["ek_deneme"] == 1 and _imza(tmp_path)["teslim"] == "red"
    assert "dagit posta: ek_deneme teslim=red (gecici)" in p[1].stdout and all("dagit posta: atla" in x.stdout for x in p[2:])
    s2 = smtp(**GECICI)
    (tmp_path / "b").mkdir()
    env = _dagit(tmp_path / "b", s2, conf_ek=KORUNAN if yol == "dur" else "")
    _dagit_kos(env, tmp_path / "b")
    s2.senaryo.clear()
    p = [_dagit_kos(env, tmp_path / "b") for _ in range(2)]
    assert s2.baglanti == 2 and len(s2.kabul) == 1 and _imza(tmp_path / "b")["bildirildi"] is True and "ek_deneme teslim=kabul" in p[0].stdout


def test_g04_eskimis_karar_sonuc_degisince_eski_mektup_yeniden_denenmez(tmp_path, smtp):
    """KURU PROVA mektubu geçici ret aldı; sonraki turda sonuç DEĞİŞTİ (korunan saat → DUR). Eski mektubun ek denemesi yapılmaz; yeni sonucun
    OLAĞAN tek mektubu gider."""
    s = smtp(**GECICI)
    env = _dagit(tmp_path, s)
    _dagit_kos(env, tmp_path)
    eski = _imza(tmp_path)["imza"]
    s.senaryo.clear()
    (tmp_path / "ops.env").write_text((tmp_path / "ops.env").read_text() + KORUNAN)
    p = _dagit_kos(env, tmp_path)
    j = _imza(tmp_path)
    assert p.returncode == 1 and "dagit posta: gonder teslim=kabul" in p.stdout and j["imza"] != eski and j["ek_deneme"] == 0 and j["bildirildi"] is True
    kayit = _kayitlar(tmp_path)[0]
    assert [k["durum"] for k in kayit] == ["red", "kabul"] and "KURU PROVA" in kayit[0]["konu"] and "dağıtım DUR" in kayit[1]["konu"]


def test_g05_yeniden_baslama_sonucu_yazilamayan_deneme_tekrarlanmaz(tmp_path, smtp):
    """Mektup gönderildi, süreç sonucu yazamadan öldü (işaret «bekliyor» kaldı) → toplu tekrar yok; kayıt «bekliyor» olarak görünür."""
    s = smtp()
    env = _dagit(tmp_path, s)
    _dagit_kos(env, tmp_path)
    yol = tmp_path / "kok" / "durum" / "dagit.imza.json"
    j = json.loads(yol.read_text())
    yol.write_text(json.dumps({**j, "teslim": "bekliyor", "bildirildi": False}))
    p = [_dagit_kos(env, tmp_path) for _ in range(2)]
    assert s.baglanti == 1 and all("dagit posta: atla" in x.stdout for x in p) and _imza(tmp_path)["teslim"] == "bekliyor"


@pytest.mark.parametrize("kayip", ["ayrintili", "eski", "ikisi"])
def test_g06_kabul_sonrasi_kayit_kaybinda_toplu_tekrar_yok(tmp_path, smtp, kayip):
    """Kabulden sonra işaret kayıtlarından biri ya da ikisi kaybolur → aynı mektup yeniden gönderilmez (eski işaret, yoksa teslim kaydı)."""
    s = smtp()
    env = _dagit(tmp_path, s)
    _dagit_kos(env, tmp_path)
    durum = tmp_path / "kok" / "durum"
    if kayip in ("ayrintili", "ikisi"):
        (durum / "dagit.imza.json").unlink()
    if kayip in ("eski", "ikisi"):
        (durum / "dagit.imza").unlink()
    p = [_dagit_kos(env, tmp_path) for _ in range(2)]
    assert s.baglanti == 1 and len(s.kabul) == 1 and all("dagit posta: atla" in x.stdout for x in p)
    if kayip == "ikisi":
        assert _imza(tmp_path)["kaynak"] == "teslim_kaydi" and _imza(tmp_path)["bildirildi"] is True


@pytest.mark.skipif(shutil.which("flock") is None, reason="ENGELLİ: gerçek flock yok — iki çalışan sınaması bu ortamda yapılamadı")
def test_g07_ayni_anda_iki_calisan_tek_mektup(tmp_path, smtp):
    s = smtp()
    env = _dagit(tmp_path, s)
    _shim(tmp_path / "shim", "flock", f'exec {shutil.which("flock")} "$@"\n')
    _shim(tmp_path / "shim", "df", f'{sys.executable} -c "import time; time.sleep(1.5)"\nprintf "Filesystem 1G-blocks Used Available Capacity Mounted\\n/dev/x 100G 40G 60G 40%% /\\n"\n')
    surecler = [subprocess.Popen(["bash", str(OPS / "kontrol" / "dagit.sh")], env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) for _ in range(2)]
    cikti = [x.communicate(timeout=120)[0] for x in surecler]
    assert sum("zaten çalışıyor" in c for c in cikti) == 1 and sum("dagit posta: gonder teslim=kabul" in c for c in cikti) == 1, cikti
    assert s.baglanti == 1 and len(s.kabul) == 1


def test_g08_dagitim_ve_onay_posta_icin_asla_yinelenmez(tmp_path, smtp):
    """GERÇEK kip, TAMAMEN sahte düzenek, koruma AÇIK, bütün mektuplar kesin geçici ret. Dağıtım akışı ve sicil DEĞİŞMEZ: tek dispatch, onay tek
    kez tüketilir, çıkış 0. «BAŞLADI» ve «TAMAM» mektupları birer kez denenir (imzalı işaret kapsamı dışı; ek deneme yok). Sonraki turda onay
    yok: ne dağıtım ne posta yinelenir."""
    s = smtp(**GECICI)
    env = _dagit(tmp_path, s, kuru="0")
    p = _dagit_kos(env, tmp_path)
    assert p.returncode == 0 and "başarılı" in p.stdout, p.stdout + p.stderr
    sicil = [json.loads(x)["durum"] for x in (tmp_path / "kok" / "durum" / "dagitim.sicil.jsonl").read_text().splitlines()]
    assert sicil == ["tuketildi", "basarili"] and (tmp_path / "dispatch.log").read_text().count("dispatches") == 1 and s.baglanti == 2
    p = _dagit_kos(env, tmp_path)
    assert "onay yok" in p.stdout and s.baglanti == 2 and (tmp_path / "dispatch.log").read_text().count("dispatches") == 1
    assert not (tmp_path / "kok" / "durum" / "dagit.imza.json").exists() and not (tmp_path / "dis_komut.log").exists()


def test_g09_kuru_provada_onay_tuketilmez_eylem_yok(tmp_path, smtp):
    """Koruma açıkken KURU PROVA: ek deneme dahil hiçbir turda onay tüketilmez, dispatch ve etiket yok, sicil satırları tur başına tek «kuru»."""
    s = smtp(**GECICI)
    env = _dagit(tmp_path, s)
    for _ in range(3):
        assert _dagit_kos(env, tmp_path).returncode == 0
    assert (tmp_path / "etc" / "onay" / "onay0.onay.json").exists() and not (tmp_path / "dispatch.log").exists() and not (tmp_path / "tag.log").exists()
    sicil = [json.loads(x)["durum"] for x in (tmp_path / "kok" / "durum" / "dagitim.sicil.jsonl").read_text().splitlines()]
    assert sicil == ["kuru", "kuru", "kuru"] and s.baglanti == 2


def test_g10_isaret_karari_verilemezse_eski_yol(tmp_path, smtp):
    """İşaret kaydı okunamıyorsa (burada: kayıt yolu bir dizin) koruma karar veremez → AYNEN eski satır çalışır: mektup kaybolmaz, eski
    tekilleme sürer (ikinci turda mektup yok)."""
    s = smtp()
    env = _dagit(tmp_path, s)
    (tmp_path / "kok" / "durum").mkdir(parents=True, exist_ok=True)
    (tmp_path / "kok" / "durum" / "dagit.imza.json").mkdir()
    p1, p2 = _dagit_kos(env, tmp_path), _dagit_kos(env, tmp_path)
    assert p1.returncode == 0 and "dagit posta:" not in p1.stdout and s.baglanti == 1 and len(s.kabul) == 1 and p2.returncode == 0


@pytest.mark.parametrize("teslim,koruma", [(False, True), (True, False)])
def test_g11_bagimlilik_ve_varsayilan_kapali(tmp_path, smtp, teslim, koruma):
    """İki bayraktan biri kapalıysa eski davranış AYNEN: imza mektuptan önce yazılır, ayrıntılı işaret dosyası YOK, geçici rette ek deneme yok."""
    s = smtp(**GECICI)
    env = _dagit(tmp_path, s, koruma=koruma, bayrak=teslim)
    p = [_dagit_kos(env, tmp_path) for _ in range(3)]
    assert s.baglanti == 1 and all("dagit posta:" not in x.stdout for x in p)
    assert (tmp_path / "kok" / "durum" / "dagit.imza").exists() and not (tmp_path / "kok" / "durum" / "dagit.imza.json").exists()
