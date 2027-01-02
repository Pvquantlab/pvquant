"""D13.2 (20.12.2026) — R8: OPS_EPOSTA_TESLIM açıkken SAĞLIK, D5 ve DAĞITIM bildirimlerinin posta çağrıları (YALNIZ TEST; ürün değişikliği yok).

D13.1'de `OPS_EPOSTA_TESLIM` bütün OPS mektuplarını etkiliyordu ama davranış testi yalnız `rapor.sh` ve doğrudan işlev çağrılarıyla
yapılmıştı; `saglik.sh`, `d5.sh` ve `dagit.sh` bayrak açıkken hiç koşturulmamıştı (R8). Burada üç betiğin GERÇEK dosyaları, deponun mevcut
sahte komut düzeneğinde (test_ops_f1 / test_ops_f4: docker, git, curl, openssl, flock, timeout, sleep, df SAHTE) koşar; yalnız
`docker compose exec … api python` çağrısı yerel yorumlayıcıya yönlendirilir (GERÇEK satır içi Python parçası + GERÇEK `posta_service`
kapısı) ve SMTP sunucusu 127.0.0.1 üzerinde SAHTEDİR (d13_arac.SahteSMTP).

Dış etki YOK: gerçek docker, gerçek git ağacı, GitHub, canlı site, gerçek SMTP ve gerçek alıcı kullanılmaz; dağıtım yapılmaz. `dagit.sh`
gerçek kipi (DAGITIM_KURU=0) de yalnız bu sahte düzenekte koşar: «dispatch» sahte curl'ün yazdığı bir günlük satırıdır. Ek güvence:
depo adı ve site adresi sahte değerlere çevrilir; ssh / scp / rsync / gh çağrılırsa test başarısız olur.

Kabul (dört teslim sonucu: kabul, kısmi ret, kesin ret, belirsiz):
- her mektup için TEK SMTP oturumu ve en çok TEK kabul: çift posta yok; kabul eden alıcıya ikinci mektup yok;
- teslim kaydı (durum/posta_teslim.jsonl) sonucu DOĞRU söyler; kabul dışı sonuç «posta ok» diye görünmez, durum/posta_hata.log'a düşer;
- kayıt adres taşımaz; işin kendi sonucu (hüküm, çıkış kodu) teslim sonucundan ETKİLENMEZ.
BULGULAR (ürün değişikliği gerekir; bu pakette yama YOK, yalnız belgelenir — R8-A ve R8-B testleri bugünkü davranışı sabitler):
- R8-A `saglik.sh`: «bildirildi» durumu ve tekilleme saati mektup GÖNDERİLMEDEN önce yazılır → reddedilen ya da belirsiz kalan KRİTİK
  sağlık mektubu TEKILLEME_SAAT boyunca yeniden denenmez; düzelince «sağlık düzeldi» yine gider.
- R8-B `dagit.sh`: tekilleme imzası mektuptan ÖNCE yazılır → reddedilen «DUR» / «KURU PROVA» mektubu aynı onay için bir daha gönderilmez."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

import d13_arac as a

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_ops_f4 as f4   # noqa: E402
from test_d13_1_10_ops_teslim import _posta_ortami   # noqa: E402
from test_ops_f1 import SHA, _ortam, _shim   # noqa: E402

KOK = Path(__file__).resolve().parents[1]
OPS = KOK / "ops"
ALICI_1, ALICI_2 = "birinci@alici.ornek.invalid", "ikinci@alici.ornek.invalid"
ALICILAR = f"{ALICI_1}, {ALICI_2}"

# beklenen: (SMTP senaryosu, teslim kaydındaki durum, sunucunun kabul ettiği mektup sayısı (mektup başına), posta_hata.log'daki iz)
SONUCLAR = {
    "kabul": ({}, "kabul", 1, None),
    "kismi_ret": ({"alici_red": {ALICI_2}}, "kismi", 1, "KISMİ teslim"),
    "kismi_gecici_ret": ({"alici_gecici_red": {ALICI_2}}, "kismi", 1, "KISMİ teslim"),
    "kesin_ret": ({"alici_red": {ALICI_1, ALICI_2}}, "red", 0, "posta gönderilemedi"),
    "belirsiz": ({"govde": "KOP"}, "belirsiz", 0, "BELİRSİZ"),
}
SONUC = pytest.mark.parametrize("sonuc", list(SONUCLAR))

# test_ops_f4 düzeneğinin sahte docker'ı + «api python» çağrısının yerel yorumlayıcıya yönlendirilmesi (yama 10 testlerindeki yöntem)
DOCKER = r'''
a="$*"
case "$a" in
  *"api python"*)
    while [ $# -gt 0 ]; do
      case "$1" in
        -e) export "$2"; shift 2;;
        python) shift; say=$(( $(cat "$SAHTE_SAYAC" 2>/dev/null || echo 0) + 1 )); echo "$say" > "$SAHTE_SAYAC"; exec "$SAHTE_PYTHON" "$@";;
        *) shift;;
      esac
    done;;
  *" ps "*) printf "api running healthy\ncaddy running \ndb running healthy\nweb running \nworker running \n";;
  *"exec -T db psql"*) sql="$(cat)"; case "$sql" in *alembic_version*) echo v2683_faz9_guvenlik;; *) printf "kosan_is=0\nnabiz_yas_dk=3\n";; esac;;
  *"exec -T api env"*|*"exec -T worker env"*) printf "PVQUANT_MOD_C_MUSTERI=kapali\n";;
  *" logs "*) :;;
  *" cp "*) exit 0;;
  *"exec -T db sh -c"*) echo 103;;
  "tag "*) echo "$a" >> "$SAHTE_TAG_LOG"; exit 0;;
  "image inspect "*) exit 0;;
  *"up -d --no-build"*) echo "$a" >> "$SAHTE_TAG_LOG"; exit 0;;
esac
'''
# test_ops_f1 düzeneğinin sahte docker'ı (D5: bayrak değerleri + sır UZUNLUKLARI) + aynı «api python» yönlendirmesi
DOCKER_D5 = r'''
a="$*"
case "$a" in
  *"api python"*)
    while [ $# -gt 0 ]; do
      case "$1" in
        -e) export "$2"; shift 2;;
        python) shift; say=$(( $(cat "$SAHTE_SAYAC" 2>/dev/null || echo 0) + 1 )); echo "$say" > "$SAHTE_SAYAC"; exec "$SAHTE_PYTHON" "$@";;
        *) shift;;
      esac
    done;;
  *" ps "*) printf "api running healthy\ncaddy running \ndb running healthy\nweb running \nworker running \n";;
  *"exec -T db psql"*) cat >/dev/null; cat "$SAHTE_SQL";;
  *"exec -T api env"*|*"exec -T worker env"*) printf "PVQUANT_MOD_C_MUSTERI=kapali\nPVQUANT_GOLGE_ETKIN=acik\nPVQUANT_MOD_C_GOLGE=acik\nPVQUANT_CAMS_EMAIL=aaaaaaaaaaaaaaaaaaaaaa\nPVQ_SENTRY_DSN=%s\nPVQUANT_CDS_KEY=%s\n" "$(printf 'x%.0s' $(seq 96))" "$(printf 'y%.0s' $(seq 36))";;
  *" logs "*) i=0; while [ "$i" -lt "$SAHTE_HATA" ]; do echo "ERROR sahte"; i=$((i+1)); done;;
esac
'''
SAHTE_HEDEF = "GITHUB_REPO=sahte-ornek/yok\nSITE=https://sahte.invalid\nAI_ETKIN=0\nAI_OLAY_ETKIN=0\n"   # sahte komutlar bir gün devre dışı kalsa bile gerçek hedef YOK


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


def _dis_komut_yasak(tmp: Path, env: dict) -> dict:
    for ad in ("ssh", "scp", "rsync", "gh"):
        _shim(tmp / "shim", ad, 'echo "$0 $*" >> "$SAHTE_DIS_KOMUT"; exit 97\n')
    env["SAHTE_DIS_KOMUT"] = str(tmp / "dis_komut.log")
    return env


def _kayitlar(tmp: Path):
    durum = tmp / "kok" / "durum"
    kayit = [json.loads(x) for x in (durum / "posta_teslim.jsonl").read_text().splitlines()] if (durum / "posta_teslim.jsonl").exists() else []
    hata = (durum / "posta_hata.log").read_text() if (durum / "posta_hata.log").exists() else ""
    return kayit, hata


def _kos(betik: str, env: dict, tmp: Path):
    (tmp / "kok" / "kilit" / (betik.split(".")[0] + ".lock")).unlink(missing_ok=True)
    return subprocess.run(["bash", str(OPS / "kontrol" / betik)], env=env, capture_output=True, text=True)


def _dogrula(tmp: Path, s: a.SahteSMTP, sonuc: str, mektup: int, cikti: str, konular: list[str]):
    """Ortak kabul: mektup başına tek SMTP oturumu, en çok tek kabul, doğru teslim kaydı, sahte başarı yok, adres yok, dış komut yok."""
    _, durum, kabul, iz = SONUCLAR[sonuc]
    kayit, hata = _kayitlar(tmp)
    assert [k["durum"] for k in kayit] == [durum] * mektup and [k["bicim"] for k in kayit] == ["duz"] * mektup, (kayit, cikti)
    for k, konu in zip(kayit, konular):
        assert konu in k["konu"], (k["konu"], konu)
    assert s.baglanti == mektup and len(s.kabul) == kabul * mektup, (s.baglanti, len(s.kabul))            # çift posta yok, yeniden deneme yok
    assert int((tmp / "python_cagri.say").read_text()) == mektup                                            # mektup başına TEK posta çağrısı
    assert "posta ok" not in cikti                                                                          # eski kapının sahte başarı satırı yok
    assert (iz is None and hata == "") or (iz is not None and hata.count(iz) == mektup), hata
    if sonuc.startswith("kismi"):
        assert all(k["alici"] == 2 and k["reddedilen"] == 1 for k in kayit) and all(len(m["alicilar"]) == 1 for m in s.kabul)
    ham = json.dumps(kayit, ensure_ascii=False) + hata
    assert ALICI_1 not in ham and ALICI_2 not in ham and "@" not in ham                                     # kayıt kişisel veri taşımaz
    assert not (tmp / "dis_komut.log").exists()                                                             # ssh / scp / rsync / gh çağrılmadı


# ============================================================================================ sağlık (saglik.sh)
def _saglik_ortami(tmp: Path, s: a.SahteSMTP, *, bayrak: bool = True) -> dict:
    env = _posta_ortami(_ortam(tmp, sql_metin="sql.nabiz_yas_dk=5\n"), tmp, s, ALICILAR, bayrak=bayrak)
    (tmp / "ops.env").write_text((tmp / "ops.env").read_text() + SAHTE_HEDEF)
    _shim(tmp / "shim", "df", 'printf "Filesystem 1024-blocks Used Available Capacity Mounted\\n/dev/x 100 96 4 96%% /\\n"\n')   # disk %96 → FAIL
    return _dis_komut_yasak(tmp, env)


@SONUC
def test_r80_saglik_kritik_mektubu_dort_teslim_sonucu(tmp_path, smtp, sonuc):
    """İki ardışık FAIL → tek «[PVQuant KRİTİK] sağlık FAIL» mektubu. Teslim sonucu ne olursa olsun betik hükmü (FAIL, çıkış 1) aynıdır."""
    s = smtp(**SONUCLAR[sonuc][0])
    env = _saglik_ortami(tmp_path, s)
    p1 = _kos("saglik.sh", env, tmp_path)
    assert p1.returncode == 1 and "gonder=False" in p1.stdout and s.baglanti == 0, p1.stdout + p1.stderr   # 1. FAIL: sessiz
    p2 = _kos("saglik.sh", env, tmp_path)
    assert p2.returncode == 1 and "FAIL gonder=True" in p2.stdout, p2.stdout + p2.stderr
    _dogrula(tmp_path, s, sonuc, 1, p1.stdout + p2.stdout, ["[PVQuant KRİTİK] sağlık FAIL: disk"])


@pytest.mark.parametrize("sonuc", ["kabul", "kismi_ret"])
def test_r81_saglik_duzeldi_mektubu_ve_tekilleme(tmp_path, smtp, sonuc):
    """FAIL bildirildi → üçüncü FAIL turunda (tekilleme süresi içinde) yeni mektup yok → düzelince tek «sağlık düzeldi». Toplam iki mektup,
    her biri tek SMTP oturumu."""
    s = smtp(**SONUCLAR[sonuc][0])
    env = _saglik_ortami(tmp_path, s)
    cikti = "".join(_kos("saglik.sh", env, tmp_path).stdout for _ in range(3))
    assert s.baglanti == 1 and cikti.count("gonder=True") == 1
    _shim(tmp_path / "shim", "df", 'printf "Filesystem 1024-blocks Used Available Capacity Mounted\\n/dev/x 100 40 60 40%% /\\n"\n')
    p = _kos("saglik.sh", env, tmp_path)
    assert p.returncode == 0 and "PASS gonder=True" in p.stdout, p.stdout + p.stderr
    _dogrula(tmp_path, s, sonuc, 2, cikti + p.stdout, ["sağlık FAIL", "[PVQuant OPS] sağlık düzeldi"])


@pytest.mark.parametrize("sonuc", ["kesin_ret", "belirsiz"])
def test_r82_BULGU_R8A_saglik_bildirildi_durumu_teslimden_once_yazilir(tmp_path, smtp, sonuc):
    """BULGU R8-A (taban davranışı; bayraktan bağımsız; bu pakette DÜZELTİLMEDİ). `degerlendir.py saglik` «bildirildi» işaretini ve tekilleme
    saatini karar anında, mektup gönderilmeden ÖNCE yazar; `saglik.sh` gönderim sonucunu okumaz. Sonuç: reddedilen (ya da belirsiz kalan)
    KRİTİK sağlık mektubu sonraki FAIL turlarında yeniden DENENMEZ; durum dosyası «bildirildi» der; düzelince «sağlık düzeldi» mektubu,
    hiç ulaşmamış bir uyarının ardından gider. Bayrak açıkken tek kazanç: ret teslim kaydında ve posta_hata.log'da GÖRÜNÜR."""
    s = smtp(**SONUCLAR[sonuc][0])
    env = _saglik_ortami(tmp_path, s)
    cikti = "".join(_kos("saglik.sh", env, tmp_path).stdout for _ in range(4))                              # dört ardışık FAIL turu
    durum = json.loads((tmp_path / "kok" / "durum" / "saglik.durum.json").read_text())
    assert cikti.count("gonder=True") == 1 and s.baglanti == 1 and len(s.kabul) == 0                        # tek deneme; hiçbir alıcıya ulaşmadı
    assert durum["bildirildi"] is True and durum["son_gonderim"]                                            # durum yine de «bildirildi»
    _dogrula(tmp_path, s, sonuc, 1, cikti, ["sağlık FAIL"])                                                 # teslim kaydı DOĞRU: red / belirsiz
    s.senaryo.clear()                                                                                       # posta düzeldi, disk de düzeldi
    _shim(tmp_path / "shim", "df", 'printf "Filesystem 1024-blocks Used Available Capacity Mounted\\n/dev/x 100 40 60 40%% /\\n"\n')
    p = _kos("saglik.sh", env, tmp_path)
    son = _kayitlar(tmp_path)[0][-1]
    assert "PASS gonder=True" in p.stdout and len(s.kabul) == 1 and son["durum"] == "kabul" and "sağlık düzeldi" in son["konu"]   # ulaşmayan uyarının «düzeldi»si


# ============================================================================================ D5 (d5.sh)
def _d5_ortami(tmp: Path, s: a.SahteSMTP, *, bayrak: bool = True, **ortam) -> dict:
    env = _posta_ortami(_ortam(tmp, **ortam), tmp, s, ALICILAR, bayrak=bayrak)
    _shim(tmp / "shim", "docker", DOCKER_D5)
    (tmp / "ops.env").write_text((tmp / "ops.env").read_text() + SAHTE_HEDEF)
    return _dis_komut_yasak(tmp, env)


@SONUC
def test_r83_d5_mektubu_dort_teslim_sonucu(tmp_path, smtp, sonuc):
    """D5 her koşuda tek mektup gönderir. Teslim sonucu hükmü (PASS, çıkış 0) ve yetkili kaydı (bulgu/, rapor/) etkilemez; ikinci gönderim yok."""
    s = smtp(**SONUCLAR[sonuc][0])
    env = _d5_ortami(tmp_path, s)
    p = _kos("d5.sh", env, tmp_path)
    assert p.returncode == 0 and p.stdout.strip().splitlines()[-1].endswith(" PASS"), p.stdout + p.stderr
    _dogrula(tmp_path, s, sonuc, 1, p.stdout, ["[PVQuant OPS] D5 "])
    gun = next((tmp_path / "kok" / "bulgu").iterdir())
    assert json.loads((gun / "d5.json").read_text())["hukum"] == "PASS" and f"PASS ({SHA})" in _kayitlar(tmp_path)[0][0]["konu"]


def test_r84_d5_fail_mektubu_kismi_ret(tmp_path, smtp):
    """FAIL hükmünde de aynı: tek mektup, kısmi ret kayıtta; betik hükmü FAIL (çıkış 1) olarak kalır."""
    from test_ops_f1 import SQL_PASS
    s = smtp(alici_red={ALICI_2})
    env = _d5_ortami(tmp_path, s, sql_metin=SQL_PASS.replace("sql.yayin_c=0", "sql.yayin_c=2"))
    p = _kos("d5.sh", env, tmp_path)
    assert p.returncode == 1 and "FAIL" in p.stdout
    _dogrula(tmp_path, s, "kismi_ret", 1, p.stdout, ["FAIL ("])


# ============================================================================================ dağıtım bildirimleri (dagit.sh)
def _dagit_ortami(tmp: Path, s: a.SahteSMTP, *, kuru: str, onaylar=None, conf_ek: str = "", bayrak: bool = True) -> dict:
    env = f4._f4_ortam(tmp, onaylar if onaylar is not None else [f4._pencere_simdi()], kuru=kuru, conf_ek=f4._korunan_disi_conf() + SAHTE_HEDEF + conf_ek)
    env = _posta_ortami(env, tmp, s, ALICILAR, bayrak=bayrak)
    _shim(tmp / "shim", "docker", DOCKER)
    return _dis_komut_yasak(tmp, env)


@SONUC
def test_r85_dagit_kuru_prova_mektubu_dort_teslim_sonucu(tmp_path, smtp, sonuc):
    """Varsayılan KURU kip (hiçbir eylem yok): tek «KURU PROVA» mektubu. Onay tüketilmez, dispatch ve etiket YOK; teslim sonucu kayıtta."""
    s = smtp(**SONUCLAR[sonuc][0])
    env = _dagit_ortami(tmp_path, s, kuru="1")
    p = f4._dagit(env)
    assert p.returncode == 0 and "KURU: DEVAM edilecekti" in p.stdout, p.stdout + p.stderr
    _dogrula(tmp_path, s, sonuc, 1, p.stdout, ["dağıtım KURU PROVA: DEVAM edilecekti"])
    assert (tmp_path / "etc" / "onay" / "onay0.onay.json").exists() and not (tmp_path / "dispatch.log").exists() and not (tmp_path / "tag.log").exists()


@SONUC
def test_r86_dagit_dur_mektubu_dort_teslim_sonucu(tmp_path, smtp, sonuc):
    """Ön kapı DUR (korunan saat): tek «dağıtım DUR» mektubu; betik 1 ile biter; hiçbir eylem yok."""
    s = smtp(**SONUCLAR[sonuc][0])
    env = _dagit_ortami(tmp_path, s, kuru="1", conf_ek="KORUNAN_SAATLER=00:00-23:59\n")
    p = f4._dagit(env)
    assert p.returncode == 1 and "dagit DUR: korunan_saat_disi" in p.stdout, p.stdout + p.stderr
    _dogrula(tmp_path, s, sonuc, 1, p.stdout, ["dağıtım DUR (KURU)"])
    assert not (tmp_path / "dispatch.log").exists() and not (tmp_path / "tag.log").exists()


@pytest.mark.parametrize("sonuc", ["kabul", "kismi_ret", "belirsiz"])
def test_r87_dagit_gercek_kip_sahte_duzenekte_iki_mektup(tmp_path, smtp, sonuc):
    """DAGITIM_KURU=0, TAMAMEN sahte düzenekte (dağıtım YAPILMAZ: dispatch sahte curl'ün günlük satırıdır, docker/git/curl sahtedir).
    İki bildirim gider: «BAŞLADI» ve «TAMAM + D4 PASS»; her biri tek SMTP oturumu. Teslim sonucu dağıtım akışını ve sicili DEĞİŞTİRMEZ."""
    s = smtp(**SONUCLAR[sonuc][0])
    env = _dagit_ortami(tmp_path, s, kuru="0")
    p = f4._dagit(env)
    assert p.returncode == 0 and "başarılı" in p.stdout, p.stdout + p.stderr
    _dogrula(tmp_path, s, sonuc, 2, p.stdout, ["dağıtım BAŞLADI", "dağıtım TAMAM + D4 PASS"])
    sicil = [json.loads(x)["durum"] for x in (tmp_path / "kok" / "durum" / "dagitim.sicil.jsonl").read_text().splitlines()]
    assert sicil == ["tuketildi", "basarili"] and (tmp_path / "dispatch.log").read_text().count("dispatches") == 1
    assert "sahte-ornek/yok" in (tmp_path / "dispatch.log").read_text() and "Pvquantlab" not in (tmp_path / "dispatch.log").read_text()


def test_r88_dagit_coklu_onay_ve_suresi_gecen_onay_mektuplari_kismi_ret(tmp_path, smtp):
    """Öteki iki bildirim yolu («birden çok onay», «onayı süresi geçti») da ayrıntılı kapıdan geçer: kısmi ret kayıtta, tek oturum."""
    s = smtp(alici_red={ALICI_2})
    env = _dagit_ortami(tmp_path, s, kuru="1", onaylar=[f4._pencere_simdi(), {**f4._pencere_simdi(), "onay_id": "ikinci-onay-9999"}])
    p = f4._dagit(env)
    assert p.returncode == 1 and "birden çok onay" in p.stdout
    _dogrula(tmp_path, s, "kismi_ret", 1, p.stdout, ["dağıtım DUR: birden çok onay"])
    s2 = smtp(alici_red={ALICI_2})
    gecmis = {**f4.ONAY, "pencere_bas": "2026-12-01T09:00:00+03:00", "pencere_bit": "2026-12-01T12:00:00+03:00"}
    env = _dagit_ortami(tmp_path / "eski", s2, kuru="1", onaylar=[gecmis])
    p = f4._dagit(env)
    assert p.returncode == 0 and "süresi geçti" in p.stdout
    _dogrula(tmp_path / "eski", s2, "kismi_ret", 1, p.stdout, ["dağıtım onayı süresi geçti"])


@pytest.mark.parametrize("sonuc", ["kabul", "kismi_ret"])
def test_r89_dagit_ayni_sonuc_icin_ikinci_mektup_yok(tmp_path, smtp, sonuc):
    """Tekilleme: aynı onay + aynı sonuç ikinci turda mektup üretmez (kabul ve kısmi teslimde doğru davranış: kabul edene yinelenmez)."""
    s = smtp(**SONUCLAR[sonuc][0])
    env = _dagit_ortami(tmp_path, s, kuru="1")
    p1, p2 = f4._dagit(env), None
    (tmp_path / "kok" / "kilit" / "dagit.lock").unlink(missing_ok=True)
    p2 = f4._dagit(env)
    assert p1.returncode == 0 and p2.returncode == 0
    _dogrula(tmp_path, s, sonuc, 1, p1.stdout + p2.stdout, ["KURU PROVA"])


@pytest.mark.parametrize("sonuc", ["kesin_ret", "belirsiz"])
def test_r8a_BULGU_R8B_dagit_tekilleme_imzasi_teslimden_once_yazilir(tmp_path, smtp, sonuc):
    """BULGU R8-B (taban davranışı; bayraktan bağımsız; bu pakette DÜZELTİLMEDİ). `dagit.sh` tekilleme imzasını (`durum/dagit.imza`) mektubu
    göndermeden ÖNCE yazar ve gönderim sonucunu okumaz. Sonuç: reddedilen «KURU PROVA» (aynı biçimde «DUR») mektubu, posta düzelse bile aynı
    onay için bir daha GÖNDERİLMEZ. Çift posta yoktur; ama bildirim kaybolur. Bayrak açıkken ret teslim kaydında görünür."""
    s = smtp(**SONUCLAR[sonuc][0])
    env = _dagit_ortami(tmp_path, s, kuru="1")
    p1 = f4._dagit(env)
    assert (tmp_path / "kok" / "durum" / "dagit.imza").exists() and len(s.kabul) == 0                       # imza yazıldı, mektup ulaşmadı
    s.senaryo.clear()                                                                                       # posta düzeldi
    (tmp_path / "kok" / "kilit" / "dagit.lock").unlink(missing_ok=True)
    p2 = f4._dagit(env)
    assert p2.returncode == 0 and s.baglanti == 1 and len(s.kabul) == 0                                     # ikinci turda yeniden DENENMEDİ
    _dogrula(tmp_path, s, sonuc, 1, p1.stdout + p2.stdout, ["KURU PROVA"])


# ============================================================================================ bayrak KAPALI: bugünkü davranış aynen
@pytest.mark.parametrize("betik", ["saglik", "d5", "dagit"])
def test_r8b_bayrak_kapaliyken_uc_betik_eski_kapiyi_kullanir(tmp_path, smtp, betik):
    """OPS_EPOSTA_TESLIM yokken (varsayılan) üç betik de eski kapıdan gönderir: «posta ok», teslim kaydı YOK, kısmi ret görünmez (D13-13
    kusurunun aynısı; yama 10 ve bu paket kapalı durumu DEĞİŞTİRMEZ). Yine tek SMTP oturumu."""
    s = smtp(alici_red={ALICI_2})
    if betik == "dagit":
        env = _dagit_ortami(tmp_path, s, kuru="1", bayrak=False)
        cikti = f4._dagit(env).stdout
    elif betik == "d5":
        cikti = _kos("d5.sh", _d5_ortami(tmp_path, s, bayrak=False), tmp_path).stdout
    else:
        env = _saglik_ortami(tmp_path, s, bayrak=False)
        cikti = "".join(_kos("saglik.sh", env, tmp_path).stdout for _ in range(2))
    kayit, hata = _kayitlar(tmp_path)
    assert "posta ok" in cikti and kayit == [] and hata == "" and s.baglanti == 1 and len(s.kabul) == 1 and s.kabul[0]["alicilar"] == [ALICI_1]
