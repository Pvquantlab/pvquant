"""D13 paket D (20.12.2026) — çift gönderim: başlangıç, yeniden tarama, tekrar deneme ve İKİ EŞZAMANLI ÇALIŞAN; sentetik saat + yerel PostgreSQL.

Bu dosya GERÇEK veritabanında koşar (CI'daki TimescaleDB; yerelde DB yoksa atlanır). `jobs_log` tablosunun gerçek şemasının bir kopyası
(LIKE public.jobs_log INCLUDING ALL) teste özel geçici bir şemada açılır; ürün kodu tabloyu ADSIZ şemayla sorguladığı için hiçbir satır
gerçek `public.jobs_log`'a yazılmaz ve başka testlerin satırları sentetik saati kirletmez. Test bitince şema düşürülür.

Bulgular (durum bugünkü kodda, bayraklar KAPALI): iki çalışan aynı turu aynı anda yürütürse aynı mektup İKİ kez gider (D13-08).
Aday (PVQ_UYARI_KILIT=acik, şema değişikliği YOK): tur oturum düzeyi danışma kilidi altında koşar → tek mektup, tek durum satırı.
Kalan sınır (belgelenir, gizlenmez): «gönderdi ama durum satırını yazamadan öldü» → bir sonraki tur yeniden gönderir; Message-ID yalnız
İZLEME içindir, alıcı tarafında tekilleme GARANTİSİ vermez."""
from __future__ import annotations

import json
import os
import threading
from contextlib import contextmanager
from pathlib import Path

import pytest

import d13_arac as a
from d13_arac import anlik, h, ozetler, z

KOK = Path(__file__).resolve().parents[1]
SEMA = f"d13t_{os.getpid()}"


def _url() -> str:
    from pvquant import db
    return os.environ.get("PVQ_BAKIM_DB_URL") or db.DB_URL   # şema açmak için sahip rol (CI: bakım DSN'i); kilit rolden bağımsızdır


def _db_var() -> bool:
    try:
        from sqlalchemy import create_engine, text
        m = create_engine(_url())
        with m.connect() as c:
            c.execute(text("SELECT 1"))
        m.dispose()
        return True
    except Exception:
        return False


pytestmark = pytest.mark.skipif(not _db_var(), reason="test DB yok (CI'da koşar)")


class Vt:
    """Geçici şemadaki gerçek jobs_log kopyası üzerinde Defter arayüzü (d13_arac.Defter ile aynı: ekle, baglam, satirlar)."""

    def __init__(self):
        from sqlalchemy import create_engine, text
        from sqlalchemy.orm import sessionmaker
        self.text = text
        kur = create_engine(_url())
        with kur.begin() as c:
            c.execute(text(f'DROP SCHEMA IF EXISTS "{SEMA}" CASCADE'))
            c.execute(text(f'CREATE SCHEMA "{SEMA}"'))
            c.execute(text(f'CREATE TABLE "{SEMA}".jobs_log (LIKE public.jobs_log INCLUDING ALL)'))
        kur.dispose()
        self.motor = create_engine(_url(), connect_args={"options": f"-csearch_path={SEMA},public"}, pool_size=6)
        self.Oturum = sessionmaker(bind=self.motor, expire_on_commit=False)

    @contextmanager
    def baglam(self):
        s = self.Oturum()
        try:
            yield s
            s.commit()
        except Exception:
            s.rollback()
            raise
        finally:
            s.close()

    def ekle(self, job, started, status="ok", sonuc=None, detail="", plant_id=None):
        with self.baglam() as s:   # apps/worker/main.py::_logla_tek ile AYNI INSERT; yalnız `started` sentetik saattir
            s.execute(self.text("INSERT INTO jobs_log(job,tenant_id,plant_id,started, finished,status,detail,sonuc_json) "
                                "VALUES(:j,NULL,:p,:b,now(),:s,:d,CAST(:sj AS jsonb))"),
                      {"j": job, "p": plant_id, "b": started, "s": status, "d": str(detail)[:500],
                       "sj": None if sonuc is None else json.dumps(sonuc, default=str)})

    @property
    def satirlar(self) -> list[dict]:
        with self.baglam() as s:
            return [dict(r) for r in s.execute(self.text("SELECT job, started, status, detail, sonuc_json FROM jobs_log ORDER BY started, finished")).mappings()]

    def uyari_satirlari(self) -> list[dict]:
        return [r for r in self.satirlar if r["job"] == "hizmet_uyari"]

    def kapat(self):
        from sqlalchemy import create_engine, text
        self.motor.dispose()
        kur = create_engine(_url())
        with kur.begin() as c:
            c.execute(text(f'DROP SCHEMA IF EXISTS "{SEMA}" CASCADE'))
        kur.dispose()


@pytest.fixture
def vt(monkeypatch):
    for ad in ("PVQ_IZLEME_GUNLUK_OZET", "PVQ_UYARI_KILIT", "PVQ_UYARI_IS_DUZELME_KANITI"):
        monkeypatch.delenv(ad, raising=False)
    monkeypatch.setenv("PVQ_SMTP_HOST", "smtp.ornek.invalid")   # yalnız «yapılandırıldı» denetimi; gönderim sahte kutuya gider, ağ YOK
    v = Vt()
    yield v
    v.kapat()


class Yaris:
    """İki çalışanı gönderim anında buluşturur: ilk varan, diğeri de gönderime varana YA DA turu bitirene kadar bekler (belirlenimci yarış)."""

    def __init__(self):
        self.kosul, self.varan, self.biten = threading.Condition(), 0, 0

    def gonderimde(self):
        with self.kosul:
            self.varan += 1
            self.kosul.notify_all()
            assert self.kosul.wait_for(lambda: self.varan + self.biten >= 2, timeout=20), "yarış kurulamadı"

    def bitti(self):
        with self.kosul:
            self.biten += 1
            self.kosul.notify_all()


class YarisKutu(a.Kutu):
    def __init__(self, yaris):
        super().__init__()
        self.yaris = yaris

    def gonder(self, kime, konu, govde, html=None):
        self.yaris.gonderimde()
        return super().gonder(kime, konu, govde, html)

    def gonder_ozet(self, kime, konu, govde, html=None, mesaj_kimligi=None):
        self.yaris.gonderimde()
        return super().gonder_ozet(kime, konu, govde, html, mesaj_kimligi)


def calisan(vt: Vt, kutu, simdi, *, yaz=True, **ek):
    """Bir çalışanın bir turu: worker'daki `hizmet_uyari_service.tekil(_logla_tek("hizmet_uyari", calistir))` bileşiminin modeli.
    yaz=False → «gönderdi ama durum satırını yazamadan öldü» (süreç çöküşü)."""
    def ic():
        kutu.simdi = simdi
        try:
            r = h.calistir(simdi, gonder=kutu.gonder, gonder_ozet=kutu.gonder_ozet, kime=a.KIME, baglam=vt.baglam, **ek)
        except Exception as e:   # noqa: BLE001 — _logla_tek: istisna → status='error', sonuc_json NULL
            if yaz:
                vt.ekle("hizmet_uyari", simdi, "error", None, f"{type(e).__name__}: {e}")
            return "error"
        if yaz:
            vt.ekle("hizmet_uyari", simdi, "atlandi" if r.get("durum") == "atlandi" else "ok", r, str(r))
        return r
    return h.tekil(ic, motor=vt.motor)


def iki_calisan(vt: Vt, simdi, **ek):
    yaris = Yaris()
    kutu, sonuc = YarisKutu(yaris), {}

    def kos(ad):
        try:
            sonuc[ad] = calisan(vt, kutu, simdi, **ek)()
        finally:
            yaris.bitti()
    isler = [threading.Thread(target=kos, args=(ad,)) for ad in ("calisan_1", "calisan_2")]
    [t.start() for t in isler]
    [t.join(60) for t in isler]
    assert not any(t.is_alive() for t in isler)
    return kutu, sonuc


def _gun(vt, kutu, gun, saatler, **ek):
    for s in saatler:
        calisan(vt, kutu, z(gun, s, 55), **ek)()


def _oz(m):
    return [(x["zaman"], x["tur"], x["konu"], x["kimlik"]) for x in m]


# ----------------------------------------------------------------------------------------------------------------- ortam
def test_d01_gercek_sema_kopyasi_ve_timescaledb(vt):
    with vt.baglam() as s:
        kolon = lambda sema: [tuple(r) for r in s.execute(vt.text(   # noqa: E731
            "SELECT column_name, data_type, is_nullable FROM information_schema.columns WHERE table_schema = :s AND table_name = 'jobs_log' "
            "ORDER BY ordinal_position"), {"s": sema})]
        assert kolon(SEMA) == kolon("public") and ("sonuc_json", "jsonb", "YES") in kolon(SEMA)
        assert s.execute(vt.text("SELECT n.nspname FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
                                 "WHERE c.oid = 'jobs_log'::regclass")).scalar() == SEMA   # ürünün şemasız `jobs_log` sorguları kopyaya gider
        assert s.execute(vt.text("SELECT extversion FROM pg_extension WHERE extname = 'timescaledb'")).scalar()   # gerçek TimescaleDB örneği
        gercek_once = s.execute(vt.text("SELECT count(*) FROM public.jobs_log WHERE job = 'hizmet_uyari' AND started >= :a"), {"a": z(19, 0)}).scalar()
    a.izleme_kos(vt, z(19, 6, 45))
    calisan(vt, a.Kutu(), z(19, 6, 55))()
    with vt.baglam() as s:
        assert s.execute(vt.text("SELECT count(*) FROM public.jobs_log WHERE job = 'hizmet_uyari' AND started >= :a"), {"a": z(19, 0)}).scalar() == gercek_once


# ----------------------------------------------------------------------------------------------------------------- bellek içi model = gerçek DB
@pytest.mark.parametrize("ozet", ["kapali", "acik"])
def test_d02_baslangic_ve_yeniden_tarama_gercek_db_ile_bellek_modeli_ayni(vt, monkeypatch, ozet):
    """Başlangıç (boş jobs_log, durum yok) + aynı hesabın 18 kez yeniden taranması + ertesi günün hesabı. Aynı senaryo bellek içi defterde
    ve gerçek PostgreSQL'de (jsonb gidiş-dönüşü, timestamptz sıralaması) AYNI mektupları ve AYNI son durumu üretir."""
    monkeypatch.setenv("PVQ_IZLEME_GUNLUK_OZET", ozet)
    d, k1, k2 = a.Defter(), a.Kutu(), a.Kutu()
    for defter, kutu, kos in ((d, k1, None), (vt, k2, "db")):
        for gun in (19, 20):
            a.izleme_kos(defter, z(gun, 6, 45), **({} if gun == 19 else {"skill": a.a_duzelir()}))
            if kos:
                _gun(vt, kutu, gun, range(6, 24))
            else:
                a.gun_kos(defter, kutu, gun, range(6, 24))
    assert _oz(k1.mektup) == _oz(k2.mektup) and len(k2.mektup) >= 2
    son_bellek = json.loads([r for r in d.satirlar if r["job"] == "hizmet_uyari"][-1]["sonuc_json"])
    assert vt.uyari_satirlari()[-1]["sonuc_json"] == son_bellek
    if ozet == "acik":   # gün başına TEK özet; aynı hesabın 17 yeniden taraması ek mesaj üretmez
        assert [m["zaman"] for m in ozetler(k2)] == [z(19, 6, 55), z(20, 6, 55)] and not anlik(k2)
    else:                # bugünkü davranış: imza başına 6 saatlik hatırlatma (jitter yokken günde 3 mektup)
        assert [m["zaman"] for m in k2.mektup if m["zaman"].day == 19] == [z(19, 6, 55), z(19, 12, 55), z(19, 18, 55)]


@pytest.mark.parametrize("ozet", ["kapali", "acik"])
def test_d03_surec_yeniden_baslasa_da_durum_veritabanindadir(vt, monkeypatch, ozet):
    """Başlangıç/yeniden başlatma: çalışan bellekte durum tutmaz. Gönderimden sonra süreç kapanıp YENİ bağlantı havuzuyla açılırsa aynı
    hesap için ikinci mektup gitmez (worker açılışta hizmet_uyari'yi ayrıca koşturmaz; ilk tur sıradaki :55'tir)."""
    monkeypatch.setenv("PVQ_IZLEME_GUNLUK_OZET", ozet)
    k = a.Kutu()
    a.izleme_kos(vt, z(19, 6, 45))
    calisan(vt, k, z(19, 6, 55))()
    vt.motor.dispose()   # «süreç yeniden başladı»: bütün bağlantılar kapanır, havuz baştan kurulur
    calisan(vt, k, z(19, 7, 55))()
    calisan(vt, k, z(19, 8, 55))()
    assert len(k.mektup) == 1


# ----------------------------------------------------------------------------------------------------------------- tekrar deneme
def test_d04_smtp_reddinden_sonra_tekrar_deneme_tek_teslim(vt, monkeypatch):
    """Eski yol: SMTP reddi → iş 'error', sonuc_json NULL (gerçek jsonb NULL); sonraki tur NULL satırı atlayıp bir kez daha dener → TEK teslim."""
    k = a.Kutu()
    a.izleme_kos(vt, z(19, 6, 45))
    k.mod = "red"
    assert calisan(vt, k, z(19, 6, 55))() == "error"
    assert vt.uyari_satirlari()[-1]["status"] == "error" and vt.uyari_satirlari()[-1]["sonuc_json"] is None
    k.mod = "kabul"
    _gun(vt, k, 19, range(7, 12))
    assert [m["zaman"] for m in k.mektup] == [z(19, 7, 55)]


def test_d05_ozet_reddinden_sonra_tekrar_deneme_tek_ozet(vt, monkeypatch):
    monkeypatch.setenv("PVQ_IZLEME_GUNLUK_OZET", "acik")
    k = a.Kutu()
    a.izleme_kos(vt, z(19, 6, 45))
    k.mod = "red"
    calisan(vt, k, z(19, 6, 55))()
    k.mod = "kabul"
    _gun(vt, k, 19, range(7, 24))
    assert [m["zaman"] for m in ozetler(k)] == [z(19, 7, 55)] and len(k.mektup) == 1
    kap = vt.uyari_satirlari()[-1]["sonuc_json"]["ozet"]["kapsamlar"]["isletme"]
    assert kap["hesap"] == z(19, 6, 45).isoformat() and kap["teslim"] == "kabul"
    assert [r["status"] for r in vt.uyari_satirlari()][:2] == ["error", "ok"]   # ret turu durum İLERLETMEDİ; sonraki tur aynı hesabı bir kez daha denedi


@pytest.mark.parametrize("ozet", ["kapali", "acik"])
def test_d06_KALAN_SINIR_gonderdi_ama_durumu_yazamadan_oldu_ise_yeniden_gonderir(vt, monkeypatch, ozet):
    """Şemasız hiçbir aday bunu kapatamaz: teslim ile durum satırı aynı işlemde değildir. Message-ID iki kopyada AYNIDIR (izlenebilir),
    ama alıcı sunucusunun tekillemesi garanti değildir → kalıcı gönderim kaydı ayrı tasarım olarak belgelendi (01_Fable_Devir.md)."""
    monkeypatch.setenv("PVQ_IZLEME_GUNLUK_OZET", ozet)
    monkeypatch.setenv("PVQ_UYARI_KILIT", "acik")   # kilit açıkken de geçerli
    k = a.Kutu()
    a.izleme_kos(vt, z(19, 6, 45))
    calisan(vt, k, z(19, 6, 55), yaz=False)()   # mektup gitti, süreç durum satırını yazamadan öldü
    calisan(vt, k, z(19, 7, 55))()
    calisan(vt, k, z(19, 8, 55))()
    assert len(k.mektup) == 2 and [m["zaman"] for m in k.mektup] == [z(19, 6, 55), z(19, 7, 55)]
    assert k.mektup[0]["konu"].split(" (")[0] == k.mektup[1]["konu"].split(" (")[0]   # aynı içerik (eski konuda yalnız saat damgası farklı)
    if ozet == "acik":
        assert k.mektup[0]["kimlik"] == k.mektup[1]["kimlik"] and k.mektup[0]["kimlik"].startswith("<izleme-ozet.")


# ----------------------------------------------------------------------------------------------------------------- iki eşzamanlı çalışan
@pytest.mark.parametrize("ozet", ["kapali", "acik"])
def test_d07_BULGU_iki_calisan_kilitsiz_ayni_mektubu_iki_kez_gonderir(vt, monkeypatch, ozet):
    monkeypatch.setenv("PVQ_IZLEME_GUNLUK_OZET", ozet)
    a.izleme_kos(vt, z(19, 6, 45))
    kutu, sonuc = iki_calisan(vt, z(19, 6, 55))
    assert len(kutu.mektup) == 2 and kutu.mektup[0]["konu"] == kutu.mektup[1]["konu"] and kutu.mektup[0]["metin"] == kutu.mektup[1]["metin"]
    assert len(vt.uyari_satirlari()) == 2
    if ozet == "acik":   # Message-ID iki kopyada aynı: izlemeye yarar, tekrar önlemez
        assert kutu.mektup[0]["kimlik"] == kutu.mektup[1]["kimlik"]


@pytest.mark.parametrize("ozet", ["kapali", "acik"])
def test_d08_ADAY_iki_calisan_kilitle_tek_mektup_tek_durum_satiri(vt, monkeypatch, ozet):
    monkeypatch.setenv("PVQ_IZLEME_GUNLUK_OZET", ozet)
    monkeypatch.setenv("PVQ_UYARI_KILIT", "acik")
    a.izleme_kos(vt, z(19, 6, 45))
    vt.ekle("gece_skill", z(19, 6, 30), "error", None, "RuntimeError: karne yazılamadı")
    kutu, sonuc = iki_calisan(vt, z(19, 6, 55))
    assert sorted(v is None for v in sonuc.values()) == [False, True]            # biri turu yürüttü, diğeri kilidi alamayıp atladı
    assert len(vt.uyari_satirlari()) == 1                                         # atlayan çalışan satır YAZMADI
    assert len(anlik(kutu)) == 1 and len(ozetler(kutu)) == (1 if ozet == "acik" else 0)
    k2 = a.Kutu()                                                                 # kilit bırakıldı: sonraki tur normal koşar, durum okunur, mektup yinelenmez
    assert isinstance(calisan(vt, k2, z(19, 7, 55))(), dict) and k2.mektup == [] and len(vt.uyari_satirlari()) == 2
    with vt.baglam() as s:
        assert s.execute(vt.text("SELECT count(*) FROM pg_locks WHERE locktype = 'advisory' AND objsubid = 1 "
                                 "AND ((classid::bigint << 32) | objid::bigint) = :k"), {"k": h.KILIT_ANAHTARI}).scalar() == 0


def test_d09_ADAY_pes_pese_gelen_iki_calisan_ikincisi_durumu_okur(vt, monkeypatch):
    """Kilit işin TAMAMINI (oku → karar → gönder → durum satırı) kapsar: ikinci çalışan kilidi ilk çalışan bitince alırsa yeni durumu görür."""
    monkeypatch.setenv("PVQ_UYARI_KILIT", "acik")
    monkeypatch.setenv("PVQ_IZLEME_GUNLUK_OZET", "acik")
    a.izleme_kos(vt, z(19, 6, 45))
    k = a.Kutu()
    calisan(vt, k, z(19, 6, 55))()
    calisan(vt, k, z(19, 6, 55, 2))()   # 2 sn sonra başlayan ikinci çalışan
    assert len(k.mektup) == 1 and len(vt.uyari_satirlari()) == 2
    assert vt.uyari_satirlari()[-1]["sonuc_json"]["ozet_karar"] == {"isletme": "ayni_hesap"}


def test_d10_ADAY_kilit_baskasindayken_tur_atlanir_olen_calisanin_kilidi_kendiliginden_kalkar(vt, monkeypatch):
    monkeypatch.setenv("PVQ_UYARI_KILIT", "acik")
    a.izleme_kos(vt, z(19, 6, 45))
    k = a.Kutu()
    tutan = vt.motor.connect().execution_options(isolation_level="AUTOCOMMIT")
    assert tutan.execute(vt.text("SELECT pg_try_advisory_lock(:k)"), {"k": h.KILIT_ANAHTARI}).scalar() is True
    assert calisan(vt, k, z(19, 6, 55))() is None and k.mektup == [] and vt.uyari_satirlari() == []
    tutan.invalidate()   # kilidi tutan çalışan «öldü»: bağlantı koptu → PostgreSQL kilidi bıraktı
    tutan.close()
    assert isinstance(calisan(vt, k, z(19, 7, 55))(), dict) and len(k.mektup) == 1


def test_d11_ADAY_kilit_altyapisi_bozuksa_uyari_isi_durmaz(vt, monkeypatch, capsys):
    monkeypatch.setenv("PVQ_UYARI_KILIT", "acik")

    class BozukMotor:
        def connect(self):
            raise ConnectionError("kilit bağlantısı kurulamadı")
    a.izleme_kos(vt, z(19, 6, 45))
    k = a.Kutu()
    assert h.tekil(lambda: h.calistir(z(19, 6, 55), gonder=k.gonder, kime=a.KIME, baglam=vt.baglam), motor=BozukMotor())()["gonderilen"] == 4
    assert "[hizmet_uyari][kilit_hata]" in capsys.readouterr().out


def test_d12_varsayilan_kapali_sarmal_baglanti_acmaz_ve_worker_baglantisi(vt, monkeypatch):
    class Patlayan:
        def connect(self):
            raise AssertionError("bayrak kapalıyken kilit bağlantısı açılmamalı")
    assert h.kilit_etkin() is False and h.tekil(lambda: "kostu", motor=Patlayan())() == "kostu"
    ana = (KOK / "apps" / "worker" / "main.py").read_text(encoding="utf-8")
    assert 'sch.add_job(hizmet_uyari_service.tekil(_logla_tek("hizmet_uyari", hizmet_uyari_service.calistir)), "cron", minute=55)' in ana
    worker = (KOK / "docker-compose.yml").read_text().split("\n  worker:")[1].split("\n  api:")[0]
    assert "PVQ_UYARI_KILIT: ${PVQ_UYARI_KILIT:-}" in worker
    monkeypatch.setenv("PVQ_UYARI_KILIT", "acik")   # uygulamanın KENDİ bağlantı havuzu ve rolüyle (CI: pvq_api) kilit alınıp bırakılabiliyor
    from pvquant.db import engine
    assert h.tekil(lambda: "kostu")() == "kostu"
    with engine.connect() as c:
        c = c.execution_options(isolation_level="AUTOCOMMIT")
        assert c.execute(vt.text("SELECT pg_try_advisory_lock(:k)"), {"k": h.KILIT_ANAHTARI}).scalar() is True   # bırakılmış olmalı
        assert h.tekil(lambda: "kostu")() is None                                                              # başkasındayken atlar
        c.execute(vt.text("SELECT pg_advisory_unlock(:k)"), {"k": h.KILIT_ANAHTARI})


# ----------------------------------------------------------------------------------------------------------------- durum ayrımı
def test_d13_durum_alici_kapsami_hesap_ve_tur_bazinda_ayridir(vt, monkeypatch):
    """İki alıcı kapsamı × aynı TSİ gününde iki hesap × iki tür (özet / anlık kritik). Her kapsamın kendi özet durumu (hesap, teslim, Message-ID),
    anlık yolun kendi tekilleme sözlüğü vardır; biri diğerini ne susturur ne yineletir. Gerçek jsonb üzerinde."""
    monkeypatch.setenv("PVQ_IZLEME_GUNLUK_OZET", "acik")
    kaps = [{"ad": "kiraci_a", "kime": "a@ornek.invalid", "secici": lambda s: s["id"] == a.A_ID},
            {"ad": "kiraci_b", "kime": "b@ornek.invalid", "secici": lambda s: s["id"] == a.B_ID}]
    k = a.Kutu()
    a.izleme_kos(vt, z(19, 6, 45))
    _gun(vt, k, 19, range(6, 9), kapsamlar=kaps)
    a.izleme_kos(vt, z(19, 9, 10), kosu_modu="C")   # aynı gün İKİNCİ hesap; ayrıca iki santralde kritik (onaysız Mod C) doğdu
    _gun(vt, k, 19, range(9, 16), kapsamlar=kaps)
    oz = ozetler(k)
    assert [(m["zaman"], m["kime"]) for m in oz] == [(z(19, 6, 55), "a@ornek.invalid"), (z(19, 6, 55), "b@ornek.invalid"),
                                                     (z(19, 9, 55), "a@ornek.invalid"), (z(19, 9, 55), "b@ornek.invalid")]
    assert len({m["kimlik"] for m in oz}) == 4                                    # kapsam × hesap başına ayrı Message-ID
    assert "GES B" not in oz[0]["metin"] and "GES A" not in oz[1]["metin"]        # kapsamlar birbirinin santralini görmez
    assert [m["zaman"] for m in anlik(k)] == [z(19, 9, 55), z(19, 15, 55)]        # kritik: anında + 6 saatte hatırlatma (özetten bağımsız)
    son = vt.uyari_satirlari()[-1]["sonuc_json"]
    kap = son["ozet"]["kapsamlar"]
    assert set(kap) == {"kiraci_a", "kiraci_b"} and {v["hesap"] for v in kap.values()} == {z(19, 9, 10).isoformat()}
    assert all(v["teslim"] == "kabul" and v["gun_sira"] == 2 for v in kap.values()) and kap["kiraci_a"]["mesaj_kimligi"] != kap["kiraci_b"]["mesaj_kimligi"]
    assert set(kap["kiraci_a"]["imzalar"]) <= {a.A_BOZ, a.A_KAP} and set(kap["kiraci_b"]["imzalar"]) <= {a.B_BOZ, a.B_KAP}
    assert len(son["gonderim"]) == 2 and set(son["gonderim"]).isdisjoint({a.A_BOZ, a.A_KAP, a.B_BOZ, a.B_KAP})   # anlık sözlükte yalnız iki kritik imza
