"""Platform mini (27.12.2026): yedek «atlandı» yanlış pozitifi.

Her dağıtımda işçi yeniden başlar; `acilis_yedek` son yedek tazeyse ATLANIR (jobs_log.status = 'atlandi'). Eskiden son yedek denemesi
durum ayırmadan okunduğu için bu satır «son deneme başarısız» sayılıyor, hizmet sağlığında veritabanı DİKKAT'e düşüyor ve yedek
doğrulaması «doğrulanamadı» oluyordu. Son deneme artık yedek almaya gerçekten girişilen son koşudur; gerçek hata aynen görünür.
Sorgu sqlite üzerinde koşturulur (veritabanı gerekmez); sınıflama `sinifla` ile sınanır.
"""
import sqlite3

from pvquant.services import sistem_service as ss


def _son_deneme(satirlar):
    b = sqlite3.connect(":memory:")
    b.row_factory = sqlite3.Row
    b.execute("CREATE TABLE jobs_log (job TEXT, started TEXT, status TEXT, detail TEXT, sonuc_json TEXT)")
    b.executemany("INSERT INTO jobs_log VALUES (?, ?, ?, ?, ?)", satirlar)
    r = b.execute(ss.YEDEK_SON_DENEME_SQL).fetchone()
    return None if r is None else dict(r)


GECE_OK = ("gece_yedek", "2026-12-27T00:10:00", "ok", "pvquant_20261227.dump", '{"dogrulama": {"gz_ok": true}}')
ACILIS_ATLANDI = ("acilis_yedek", "2026-12-27T20:12:40", "atlandi", "son yedek taze (<24 sa)", None)


def test_atlanan_acilis_yedegi_son_deneme_sayilmaz():
    r = _son_deneme([GECE_OK, ACILIS_ATLANDI])
    assert r["started"] == GECE_OK[1] and r["status"] == "ok"   # gece yedeği; atlanan açılış kaydı değil
    # doğrulama sinyali de son GERÇEK denemeden okunur (atlanan satırda sonuc_json yok)
    assert ss._yedek_dogrulama_al(r) == {"gz_ok": True}


def test_gercek_hata_aynen_son_deneme_olur():
    hata = ("gece_yedek", "2026-12-28T00:10:00", "error", "pg_dump: bağlantı reddedildi", None)
    r = _son_deneme([GECE_OK, ACILIS_ATLANDI, hata])
    assert r["status"] == "error" and r["detail"].startswith("pg_dump")
    # hatadan SONRA atlanan açılış yedeği hatayı örtmez
    r2 = _son_deneme([GECE_OK, hata, ("acilis_yedek", "2026-12-28T09:00:00", "atlandi", "son yedek taze (<24 sa)", None)])
    assert r2["status"] == "error"


def test_yalniz_atlanan_kayit_varsa_deneme_yok_ve_baska_isler_karismaz():
    assert _son_deneme([ACILIS_ATLANDI]) is None
    assert _son_deneme([("gece_kur", "2026-12-28T01:00:00", "error", "x", None), GECE_OK])["started"] == GECE_OK[1]


def test_sorgu_ozet_icinde_tek_yerden_kullanilir():
    import inspect
    kaynak = inspect.getsource(ss)
    assert "AND status <> 'atlandi' ORDER BY started DESC LIMIT 1" in ss.YEDEK_SON_DENEME_SQL
    assert kaynak.count("s.execute(text(YEDEK_SON_DENEME_SQL))") == 1
    # son BAŞARILI yedek sorgusu değişmedi (yaş ve bayatlık aynı kaynaktan)
    assert "SELECT max(started) FROM jobs_log WHERE job IN ('gece_yedek','acilis_yedek') AND status = 'ok'" in kaynak


def test_siniflama_son_gercek_deneme_basariliysa_saglikli_hataysa_dikkat():
    from tests.test_sistem_sagligi_v2608 import ISLER_OK, SIMDI, _ozet
    y = ss.sinifla(_ozet(), ISLER_OK, SIMDI)["bilesenler"]["veritabani"]["yedek"]
    assert y["durum"] == "saglikli" and y["son_deneme"]["tamam"] is True
    y2 = ss.sinifla(_ozet(**{"yedek.son_deneme": {"zaman": "2026-11-20T00:10:00+00:00", "tamam": False, "ayrinti": "pg_dump hata"}}), ISLER_OK, SIMDI)
    y2 = y2["bilesenler"]["veritabani"]["yedek"]
    assert y2["durum"] == "dikkat" and "son deneme başarısız: pg_dump hata" in y2["neden"]
