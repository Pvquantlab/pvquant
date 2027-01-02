"""P6 V2 çatı — varsayılan kapalı bağlama, ayarlar, K-1 yardımcıları, önbellek anahtarı ve v2695 göçünün yapısı (26.12.2026: ana zincirde).
Saf testler DB'siz; `test_db_*` aday göçü test veritabanına uygular (yalnız sentetik veritabanı)."""
from __future__ import annotations

import os
import subprocess
import sys
from datetime import date
from pathlib import Path

import pandas as pd
import pytest
from fastapi import FastAPI
from sqlalchemy import text

from pvquant.ext.platform import p6_k1
from pvquant.ext.turkiye import kurallar as kr
from pvquant.services import p6_ayar, p6_onbellek

KOK = Path(__file__).resolve().parents[1]
GOC = KOK / "alembic" / "versions" / "v2695_p6_portfoy_aday.py"   # 26.12.2026: aday dizininden ana zincire taşındı (içerik aynı)


# ---------------------------------------------------------------- ayarlar ve bağlama
def test_ayarlar_varsayilan_kapali_ve_yalniz_bir_acar(monkeypatch):
    for ad in (p6_ayar.P6, p6_ayar.KURULUSLAR_ARASI, p6_ayar.SENTETIK_PROFIL, p6_ayar.WEBHOOK_TESLIM):
        monkeypatch.delenv(ad, raising=False)
        assert p6_ayar.acik(ad) is False
        for deger in ("", "0", "true", "evet", "TRUE", " 1", "on"):
            monkeypatch.setenv(ad, deger)
            assert p6_ayar.acik(ad) is False, (ad, deger)
        monkeypatch.setenv(ad, "1")
        assert p6_ayar.acik(ad) is True


def test_modul_listesi_sira_sabit_bilinmeyen_yok_sayilir(monkeypatch):
    monkeypatch.delenv(p6_ayar.MODUL_LISTESI, raising=False)
    assert p6_ayar.moduller() == p6_ayar.MODULLER
    monkeypatch.setenv(p6_ayar.MODUL_LISTESI, "webhook, erisim ,yok_boyle")
    assert p6_ayar.moduller() == ("erisim", "webhook")


def test_p6_kapaliyken_hic_uc_eklenmez(monkeypatch):
    from apps.api import p6
    monkeypatch.delenv(p6_ayar.P6, raising=False)
    app = FastAPI(); once = len(app.routes)
    assert p6.bagla(app) is False and len(app.routes) == once
    monkeypatch.setenv(p6_ayar.P6, "1")
    assert p6.bagla(app) is True and len(app.routes) > once


def _alt_surec(ortam_ek: dict) -> str:
    kod = ("import apps.api.main as m\n"
           "y = sorted(m.app.openapi()['paths'])\n"
           "print(len(y), '/v1/p6/durum' in y, sum(1 for x in y if '/erisim' in x))\n")
    ortam = {k: v for k, v in os.environ.items() if not k.startswith("PVQ_P6")}
    ortam.update(ortam_ek); ortam["PYTHONPATH"] = f"{KOK / 'src'}{os.pathsep}{KOK}"
    r = subprocess.run([sys.executable, "-c", kod], cwd=str(KOK), env=ortam, capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stderr[-1500:]
    return r.stdout.strip().splitlines()[-1]


def test_ana_uygulama_p6_kapali_ve_acik_ayri_surecte():
    """Geriye uyumluluk: ayar yokken ana uygulamada tek bir P6 ucu yok; ayar açıkken durum ucu ve modül uçları var."""
    kapali = _alt_surec({}).split(); acik = _alt_surec({"PVQ_P6": "1"}).split()
    assert kapali[1] == "False" and kapali[2] == "0"
    assert acik[1] == "True" and int(acik[0]) > int(kapali[0])


# ---------------------------------------------------------------- K-1 ve kural kimliği
def test_kt101_kural_yerel_teslim_gununden_secilir_utc_gunuyle_degil():
    son_2026 = pd.Timestamp("2026-12-31 23:00", tz="Europe/Istanbul"); ilk_2027 = pd.Timestamp("2027-01-01 00:00", tz="Europe/Istanbul")
    assert ilk_2027.tz_convert("UTC").date() == date(2026, 12, 31)          # UTC günü hâlâ 2026
    assert p6_k1.teslim_gunu(son_2026) == date(2026, 12, 31) and p6_k1.teslim_gunu(ilk_2027) == date(2027, 1, 1)
    assert p6_k1.teslim_gunu(ilk_2027.tz_convert("UTC")) == date(2027, 1, 1)
    assert p6_k1.gun_on_hesap_mi(son_2026) is False and p6_k1.gun_on_hesap_mi(ilk_2027) is True
    a, b = p6_k1.kural_kimligi(son_2026), p6_k1.kural_kimligi(ilk_2027)
    assert a["belirsiz_2027"] is False and b["belirsiz_2027"] is True and a["sicil_sha16"] == b["sicil_sha16"] and a["surum_tam"] and b["surum_tam"]


def test_k1_yalniz_ilgili_alt_donem_isaretlenir():
    assert p6_k1.donem_durumu(date(2026, 11, 1), date(2026, 12, 1)) is None
    d = p6_k1.donem_durumu(date(2026, 12, 15), date(2027, 1, 15))
    assert d["durum"] == "on_hesap" and d["etiket"] == "Ön hesap — kurum teyidi bekliyor" and d["kesin_kullanim"] is False
    assert d["donem"] == {"bas": "2027-01-01", "bit": "2027-01-14"}
    assert p6_k1.k1_durumu_ozet(date(2026, 11, 1), date(2026, 12, 1)) == "kesin"
    assert p6_k1.k1_durumu_ozet(date(2027, 1, 1), date(2027, 2, 1)).startswith("on_hesap:2027-01-01:")


def test_dsg_esik_etiketi_m_yoksa_yuzde_bes_varsayimi():
    """M uygulanmamış tabanda 2027 eşiği yalnız «%5 varsayımı» diye adlandırılır; M uygulanmışsa sicildeki oran yazılır. 2026 her iki durumda %5."""
    assert p6_k1.dsg_esik_etiketi(date(2026, 6, 1)) == "%5"
    esik_2027 = kr.kural(date(2027, 1, 10)).dsg_esik
    etiket = p6_k1.dsg_esik_etiketi(date(2027, 1, 10))
    if abs(esik_2027 - 0.05) < 1e-12:
        assert etiket == "%5 varsayımı"
    else:
        assert etiket == "%4,9" and "varsay" not in etiket


# ---------------------------------------------------------------- önbellek anahtarı
TAM = {"kurulus": "k1", "yetki": "rol=admin;ka=1;aaaa:3:onaylandi", "uyelik": "u-1", "zaman": "2026-11", "surum_tam": "s+afl+dsg5", "sicil_sha16": "5d38", "k1": "kesin", "veri_surumu": "v1"}


def test_onbellek_anahtari_butun_parcalari_ister_ve_her_parca_ayirir():
    p6_onbellek.temizle()
    assert p6_onbellek.anahtar("risk", TAM)
    for eksik in p6_onbellek.ZORUNLU:
        for bos in (None, ""):
            assert p6_onbellek.anahtar("risk", {**TAM, eksik: bos}) is None, eksik
        assert p6_onbellek.anahtar("risk", {k: v for k, v in TAM.items() if k != eksik}) is None
        assert p6_onbellek.anahtar("risk", {**TAM, eksik: str(TAM[eksik]) + "x"}) != p6_onbellek.anahtar("risk", TAM), eksik
    assert p6_onbellek.anahtar("rapor", TAM) != p6_onbellek.anahtar("risk", TAM)


def test_onbellek_isabet_iska_ve_eksik_kimlikle_saklamama():
    p6_onbellek.temizle(); n = {"c": 0}

    def uret():
        n["c"] += 1
        return {"deger": n["c"]}
    assert p6_onbellek.getir("risk", TAM, uret, simdi=100.0) == ({"deger": 1}, "iska")
    assert p6_onbellek.getir("risk", TAM, uret, simdi=101.0) == ({"deger": 1}, "isabet")
    # izin iptali/daraltması yetki parçasını değiştirir → eski kayıt eşleşmez
    assert p6_onbellek.getir("risk", {**TAM, "yetki": "rol=admin;ka=1;aaaa:4:iptal"}, uret, simdi=102.0) == ({"deger": 2}, "iska")
    # sicil özeti ya da tam sürüm uyuşmuyorsa kullanılmaz
    assert p6_onbellek.getir("risk", {**TAM, "sicil_sha16": "ffff"}, uret, simdi=103.0)[1] == "iska"
    # eksik kimlik: üretilir ama saklanmaz
    onceki = p6_onbellek.boyut()
    assert p6_onbellek.getir("risk", {**TAM, "surum_tam": None}, uret, simdi=104.0)[1] == "atlandi" and p6_onbellek.boyut() == onceki
    # süre dolunca yeniden üretilir
    assert p6_onbellek.getir("risk", TAM, uret, ttl_sn=10.0, simdi=100.0 + p6_onbellek.VARSAYILAN_TTL_SN + 1)[1] == "iska"
    p6_onbellek.temizle()


# ---------------------------------------------------------------- v2695 göçü: yapı (ana zincir)
def test_goc_v2695_ana_zincirde_tek_bas_ve_eklemeli():
    from alembic.config import Config
    from alembic.script import ScriptDirectory
    y = GOC.read_text(encoding="utf-8")
    assert not (KOK / "alembic" / "p6_aday").exists() and not (KOK / "alembic_p6_aday.ini").exists()   # aday yolu kalktı
    assert 'revision = "v2695_p6_portfoy_aday"' in y and 'down_revision = "v2694_santral_kunye_devreye_alma"' in y
    # varsayılan yapılandırma göçü görür: ana zincirin tek başı v2695 (önceki baş v2694 onun atası)
    sd = ScriptDirectory.from_config(Config(str(KOK / "alembic.ini")))
    assert sd.get_heads() == ["v2696_kvkk_sira06"]   # 01.01.2027 Sıra 06: KVKK göçü P6 göçünün üstünde (P6 göçünün kendisi değişmedi)
    assert sd.get_revision("v2696_kvkk_sira06").down_revision == "v2695_p6_portfoy_aday"
    assert sd.get_revision("v2695_p6_portfoy_aday").down_revision == "v2694_santral_kunye_devreye_alma"
    # yalnız ekleme: mevcut tabloyu değiştiren ya da silen ifade yok
    ust = y.split("def downgrade")[0]
    for yasak in ("DROP TABLE", "DROP COLUMN", "ALTER TABLE portfoy", "ALTER TABLE plants", "ALTER TABLE webhooks", "ALTER TABLE tenants", "DELETE FROM", "UPDATE portfoy", "TRUNCATE"):
        assert yasak not in ust, yasak
    for satir in ust.splitlines():
        if "ALTER TABLE" in satir:
            assert "{tablo}" in satir, satir          # yalnız yeni p6_ tablolarında RLS açma
        if "CREATE TABLE" in satir:
            assert "p6_" in satir, satir


def test_db_aday_goc_rls_politika_yetki_ve_tetikleyiciler():
    from tests import p6_ortak as o
    from pvquant.db import bakim_baglami
    o.sema_kur()
    with bakim_baglami() as s:
        for t in o.P6_TABLOLAR:
            r = s.execute(text("SELECT relrowsecurity, relforcerowsecurity FROM pg_class WHERE relname = :t"), {"t": t}).first()
            assert r is not None and r.relrowsecurity and r.relforcerowsecurity, t
            assert s.execute(text("SELECT count(*) FROM pg_policies WHERE tablename = :t"), {"t": t}).scalar() >= 1, t
            y = {x[0] for x in s.execute(text("SELECT privilege_type FROM information_schema.role_table_grants WHERE table_name = :t AND grantee = 'pvq_app'"), {"t": t})}
            assert "SELECT" in y and "INSERT" in y and "DELETE" not in y and "TRUNCATE" not in y, (t, y)
        # mevcut tablolara politika/sütun eklenmedi
        assert s.execute(text("SELECT count(*) FROM pg_policies WHERE tablename IN ('plants','scada_hourly','forecast_values','portfoy','portfoy_uyelik') AND policyname LIKE '%p6%'")).scalar() == 0
        assert s.execute(text("SELECT count(*) FROM information_schema.columns WHERE table_name IN ('plants','portfoy','portfoy_uyelik','webhooks','tenants') AND column_name LIKE 'p6%'")).scalar() == 0
        idx = {x[0] for x in s.execute(text("SELECT indexname FROM pg_indexes WHERE tablename LIKE 'p6_%'"))}
        assert {"p6_erisim_izni_tek_acik", "p6_aktarim_tek_onay", "p6_program_kaydi_tek_dosya", "p6_webhook_teslim_kuyruk"} <= idx
        assert s.execute(text("SELECT version_num FROM alembic_version")).scalar() == "v2696_kvkk_sira06"   # 01.01.2027 Sıra 06: baş göç
