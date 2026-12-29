"""T4.6 D (DB + HTTP) — portföyde görünürlük ve iki kişi onayı; gerçek TimescaleDB, gerçek RLS (bağlantı rolü pvq_api, kiracı bağlamı pvq_app),
gerçek gece işi kayıtları, uygulamanın kendi test istemcisi. Ağ yok; kullanıcılar sentetik oturum kimlikleridir (kullanıcı oluşturma / rol yükseltme yok).

D1 · AT-33  Kayıt geçmişi ve kayıt ayrıntısı yanıtları, uygulamanın MEVCUT sözleşme okuma iznini (editor/admin) taşır. Kayıtlar gerçek üreticiyle
            (apps.worker.main.gece_portfoy) yazılır; yetkisiz görünümde iç içe sözleşme, ücret parametresi, pay tablosu ve belge bilgisi yoktur; yetkili
            görünüm kaynağın aynısıdır; kaynak kayıt ve öbür rolün yanıtı değişmez.
D2 · AT-34  İki sentetik kuruluş (kiracı), AYNI görünen adlı ayrı santraller ve portföyler: her rolün liste, toplam, sayaç, sayfalama ve önbellek
            çıktıları yalnız kendi kayıtlarından; RLS düşük yetkili rolle doğrudan da sınanır.
D3 · AT-35  Dış API'nin tanımlı kapsam sözleşmesi: tam (kısıtsız ya da bütün üyeleri kapsayan), kısmi, üyeleri hiç kapsamayan anahtar ve üyesiz portföy.
D4 · AS-1   İki ayrı kişi şartı: kaydı açan yönetici onaylayamaz (403, gerekçe ve yapılacak iş yanıtta), editör onaylayamaz, ikinci yönetici onaylar;
            bekleyen kayıtla dağılım «varsayımsal» etiketlidir; veritabanı kısıtı aynı kişiyi ayrıca reddeder.
"""
from __future__ import annotations

import hashlib
import json
import os
import uuid
from datetime import date

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

import apps.api.main as api_main
from apps.api.deps import gecerli_kullanici
from pvquant.db import bakim_baglami, sistem_baglami, tenant_baglami
from pvquant.services import api_anahtar_service as ak
from pvquant.services import portfoy_varlik_service as pv
from pvquant.services import tl_dusum
from pvquant.services import yanit_onbellegi as yo
from pvquant.yetki import tl_rolu

TZ = "Europe/Istanbul"
BUGUN = date(2026, 9, 11)
KAPS = {"A": 1000.0, "B": 600.0, "C": 800.0}
BELGE_ADI = "t46-gizli-sozlesme.pdf"
BELGE_SHA = "ab" * 32
YONETIM_UCRETI = 317.25
PAYLAR = {"A": 0.5, "B": 0.3, "C": 0.2}
# Yetkisiz (viewer) görünümde hiçbir derinlikte bulunmaması gereken anahtarlar: mevcut kuralın gizlediği küme (apps/api/main._GIZLI_ANAHTARLAR)
YASAK_ANAHTARLAR = {"parametreler_json", "parametreler", "belge_sha256", "ucret_paylari", "paylar", "yonetim_ucreti_tl", "ucret_tl_mwh"}
# Sözleşme sözlüğünde (anahtarı «sozlesme» / «sozlesme_anlik») viewer'a açık alanlar (apps/api/main._SOZLESME_ACIK_ALANLAR; `onay_durumu` üyelik ucunun süzgecinden)
SOZLESME_ACIK = {"id", "tur", "gecerli_bas", "gecerli_bit", "dagilim_etiketi", "dogrulama_ad", "dogrulama", "onay_durumu"}
KULLANICI = {"viewer": "00000000-0000-4000-8000-0000000d0001", "editor": "00000000-0000-4000-8000-0000000d0002",
             "admin": "00000000-0000-4000-8000-0000000d0003", "admin2": "00000000-0000-4000-8000-0000000d0004"}
TEMIZLIK = ("dogrulama_sonuc", "finansal_etki_sonuc", "portfoy_sonuc", "ticari_sozlesme", "portfoy_uyelik", "dsg_grubu", "toplayici_kapsami", "portfoy", "kurulus",
            "denetim_izi", "api_keys", "forecast_values", "forecast_runs", "scada_hourly", "plants")


def _profil(kap, idx):
    h = idx.tz_convert(TZ).hour.values
    return 0.85 * kap * np.clip(np.sin((h - 6) / 12 * np.pi), 0, None) * ((h >= 6) & (h <= 18))


class _Rol:
    """dependency_overrides süreç genelidir: her istekte oturumu yeniden kurar. Kullanıcı kimliği role göre SABİT (D4 için aynı kişi ↔ başka kişi ayrımı)."""
    def __init__(self, tid, rol, sub=None):
        self.tid, self.rol, self.sub, self.c = tid, ("admin" if rol == "admin2" else rol), sub or KULLANICI[rol], TestClient(api_main.app)

    def _kur(self):
        api_main.app.dependency_overrides[gecerli_kullanici] = lambda: {"sub": self.sub, "tenant_id": self.tid, "role": self.rol, "exp": 0}

    def get(self, url):
        self._kur(); return self.c.get(url)

    def post(self, url, json=None):
        self._kur(); return self.c.post(url, json=json)


def _kurulus_kur(etiket: str, olcek: float, uretim_carpani: dict) -> dict:
    """Bir sentetik kuruluş: üç santral (adları iki kuruluşta AYNI), 1–10 Eylül ölçümü, günlük tahmin koşuları, onaylı DSG portföyü ve belgeli sözleşme."""
    tid = str(uuid.uuid4()); pl = {ad: str(uuid.uuid4()) for ad in KAPS}
    rng = np.random.default_rng(46)
    idx = pd.date_range(pd.Timestamp("2026-09-01", tz=TZ), pd.Timestamp("2026-09-12", tz=TZ), freq="h", inclusive="left").tz_convert("UTC")
    olcum_kwh = {}
    with sistem_baglami() as s:
        s.execute(text("INSERT INTO tenants(id, name, status) VALUES(:t, :n, 'active')"), {"t": tid, "n": f"t46-d-{etiket}"})
        for ad, pid in pl.items():
            kap = KAPS[ad] * olcek
            s.execute(text("INSERT INTO plants(id, tenant_id, name, capacity_kwp, lat, lon, tz, params_json) VALUES(:p, :t, :ad, :kap, 37.0, 32.0, :tz, '{\"segment\": \"lisansli_serbest\"}')"),
                      {"p": pid, "t": tid, "ad": f"GES {ad}", "kap": kap, "tz": TZ})
            p50 = _profil(kap, idx)
            y = np.clip(p50 * uretim_carpani[ad] + rng.normal(0, 0.03 * kap, len(idx)) * (p50 > 0), 0, None)
            satirlar = [{"t": tid, "p": pid, "ts": t.to_pydatetime(), "kw": float(v)} for t, v in zip(idx, y, strict=True) if t < pd.Timestamp(BUGUN, tz=TZ)]
            olcum_kwh[ad] = sum(x["kw"] for x in satirlar if pd.Timestamp("2026-09-10", tz=TZ) <= pd.Timestamp(x["ts"]) < pd.Timestamp("2026-09-11", tz=TZ))
            s.execute(text("INSERT INTO scada_hourly(tenant_id, plant_id, ts_utc, power_kw, energy_kwh, flag, kapsama_dk) VALUES(:t, :p, :ts, :kw, :kw, 'valid', 60)"), satirlar)
            for g in pd.DatetimeIndex(idx.tz_convert(TZ).normalize().unique()):
                ra = (g - pd.Timedelta(days=1)).tz_convert("UTC").normalize() + pd.Timedelta(hours=10)
                rid = s.execute(text("INSERT INTO forecast_runs(tenant_id, plant_id, run_at, mode, model, meteo_source, meteo_ozet_json) VALUES(CAST(:t AS uuid), :p, :ra, 'B', 'barhdadi_bennis', 'acik-nwp', '{}') RETURNING id"),
                                {"t": tid, "p": pid, "ra": ra.to_pydatetime()}).scalar()
                m = (idx >= g.tz_convert("UTC")) & (idx < (g + pd.Timedelta(days=1)).tz_convert("UTC"))
                s.execute(text("INSERT INTO forecast_values(tenant_id, run_id, plant_id, ts_utc, p50_kw, p10_kw, p90_kw) VALUES(:t, :r, :p, :ts, :p50, :p10, :p90)"),
                          [{"t": tid, "r": rid, "p": pid, "ts": t.to_pydatetime(), "p50": float(a), "p10": float(a * 0.8), "p90": float(min(a * 1.2, kap))} for t, a in zip(idx[m], p50[m], strict=True)])
    k = pv.kurulus_ekle(tid, "DSG Yöneticisi", "dsg_yoneticisi")
    pid = pv.portfoy_ekle(tid, "DSG Ortak", "dsg", "2026-01-01", dsg={"dsg_kodu": "DSG-T46", "yonetici_kurulus_id": k})
    bos = pv.portfoy_ekle(tid, "Üyesiz", "isletme", "2026-01-01")
    for ad in KAPS:
        pv.uyelik_ekle(tid, pid, pl[ad], "2026-01-01", dogrulama="dogrulandi", belge_adi=f"uyelik-{ad}.pdf")
    sid = pv.sozlesme_ekle(tid, "dsg_uyelik", "2026-01-01", portfoy_id=pid, taraf_a_kurulus_id=k, dagitim_yontemi="sabit_pay",
                           parametreler={"paylar": {pl[a]: v for a, v in PAYLAR.items()}, "yonetim_ucreti_tl": YONETIM_UCRETI},
                           dogrulama="dogrulandi", belge_adi=BELGE_ADI, belge_sha256=BELGE_SHA)
    with tenant_baglami(tid, KULLANICI["admin2"]) as s:   # ikinci yönetici onayı (D-8)
        s.execute(text("UPDATE portfoy_uyelik SET onay_durumu = 'onaylandi'")); s.execute(text("UPDATE ticari_sozlesme SET onay_durumu = 'onaylandi'"))
    return {"tid": tid, "pl": pl, "pid": pid, "bos": bos, "sid": str(sid), "kurulus": k, "olcek": olcek, "olcum_mwh_10_eylul": sum(olcum_kwh.values()) / 1000.0,
            "kurulu_mw": sum(KAPS.values()) * olcek / 1000.0}


def _temizle(*tenantlar):
    try:
        with bakim_baglami() as s:
            for t in tenantlar:
                s.execute(text("DELETE FROM kullanim_sayac WHERE tenant_id = CAST(:t AS uuid)"), {"t": t})
    except Exception:   # noqa: BLE001 — sayaç tablosu yoksa ana temizlik bozulmasın
        pass
    with bakim_baglami() as s:
        for tb in TEMIZLIK:
            for t in tenantlar:
                s.execute(text(f"DELETE FROM {tb} WHERE tenant_id = CAST(:t AS uuid)"), {"t": t})
        for t in tenantlar:
            s.execute(text("DELETE FROM tenants WHERE id = CAST(:t AS uuid)"), {"t": t})


@pytest.fixture(scope="module")
def iki_kurulus():
    """X ve Y: aynı santral ve portföy adları, farklı ölçek (Y = 2 × X) ve farklı üretim sapması; gerçek gece işi her ikisi için kayıt yazar."""
    x = _kurulus_kur("x", 1.0, {"A": 1.08, "B": 0.92, "C": 1.0})
    y = _kurulus_kur("y", 2.0, {"A": 0.90, "B": 1.10, "C": 1.05})
    from apps.worker.main import gece_portfoy
    try:
        gunluk = gece_portfoy(bugun=BUGUN)
        assert "HATA" not in gunluk and gunluk.count("Sözleşmeye dayalı dağılım") >= 2, gunluk
        yield {"x": x, "y": y, "gunluk": gunluk}
    finally:
        api_main.app.dependency_overrides.clear()
        _temizle(x["tid"], y["tid"])


def _kayitlar_db(tid, pid) -> dict:
    with tenant_baglami(tid) as s:
        return {str(r.id): {"tur": r.tur, "donem_kodu": r.donem_kodu, "sonuc": r.sonuc_json, "meta": r.meta_json,
                            "ozet": hashlib.sha256(json.dumps([r.sonuc_json, r.meta_json], sort_keys=True, default=str).encode()).hexdigest()}
                for r in s.execute(text("SELECT id, tur, donem_kodu, sonuc_json, meta_json FROM portfoy_sonuc WHERE portfoy_id = CAST(:p AS uuid)"), {"p": pid})}


def _gez(o, ust=None):
    """(üst anahtar, sözlük) çiftlerini bütün derinliklerde verir."""
    if isinstance(o, dict):
        yield ust, o
        for k, v in o.items():
            yield from _gez(v, k)
    elif isinstance(o, list):
        for v in o:
            yield from _gez(v, ust)


def _yetkisiz_gorunum_temiz(govde, metin: str) -> None:
    for ust, d in _gez(govde):
        assert not (set(d) & YASAK_ANAHTARLAR), (ust, sorted(set(d) & YASAK_ANAHTARLAR))
        if ust in ("sozlesme", "sozlesme_anlik"):
            assert set(d) <= SOZLESME_ACIK, (ust, sorted(set(d) - SOZLESME_ACIK))
    assert BELGE_ADI not in metin and BELGE_SHA not in metin and str(YONETIM_UCRETI) not in metin


# ================================================================ D1 · AT-33
def test_db_d1_gercek_ureticinin_yazdigi_alanlar(iki_kurulus):
    """Önce gerçek kayıt üreticisinin sentetik veride NE yazdığı belirlenir (süzgecin sınanacağı biçim varsayım değil, ölçüm)."""
    x = iki_kurulus["x"]
    kayit = _kayitlar_db(x["tid"], x["pid"])
    turler = {k["tur"] for k in kayit.values()}
    assert {"sapma", "dsg", "finans", "tahmin"} <= turler, turler
    dsg = next(k for k in kayit.values() if k["tur"] == "dsg" and k["donem_kodu"] == "2026-09-10")
    anlik = dsg["meta"]["sozlesme_anlik"][0]
    assert {"dagitim_yontemi", "belge_sha256", "olusturan_id", "karar_veren_id", "dengesizlik_sorumlusu"} <= set(anlik) and anlik["belge_sha256"] == BELGE_SHA
    assert dsg["sonuc"]["sozlesme"]["belge_adi"] == BELGE_ADI and dsg["sonuc"]["sozlesme"]["dagitim_yontemi"] == "sabit_pay"
    assert dsg["sonuc"]["perspektifler"]["sozlesmesel"]["sozlesme"]["belge_adi"] == BELGE_ADI            # iç içe ikinci kopya (işaret anahtarı taşımaz)
    assert dsg["sonuc"]["perspektifler"]["sozlesmesel"]["toplam"]["yonetim_ucreti_tl"] == YONETIM_UCRETI
    fin = next(k for k in kayit.values() if k["tur"] == "finans" and k["donem_kodu"] == "2026-09-10")
    assert fin["sonuc"]["dsg"]["sozlesme"]["belge_adi"] == BELGE_ADI and fin["meta"]["sozlesme_anlik"][0]["belge_sha256"] == BELGE_SHA
    for k in kayit.values():
        assert "uyelik_anlik" in k["meta"], k["tur"]


@pytest.mark.parametrize("rol", ["viewer"])
def test_db_d1_yetkisiz_gorunumde_gecmis_ve_ayrinti_sozlesme_tasimaz(iki_kurulus, rol):
    x = iki_kurulus["x"]; once = _kayitlar_db(x["tid"], x["pid"])
    v = _Rol(x["tid"], rol)
    try:
        r = v.get(f"/v1/portfoyler/{x['pid']}/gecmis?n=100"); assert r.status_code == 200, r.text[:300]
        liste = r.json()["kayitlar"]
        assert {k["id"] for k in liste} == set(once) and len(liste) == len(once)
        _yetkisiz_gorunum_temiz(liste, r.text)
        for k in liste:   # açık alanlar çalışır: künye ve üyelik anlık görüntüsü
            assert {"id", "hesap_zamani", "tur", "donem_kodu", "donem_bas", "donem_bit", "meta_json"} <= set(k) and k["meta_json"]["uyelik_anlik"]
        for kid, kay in once.items():
            d = v.get(f"/v1/portfoyler/{x['pid']}/gecmis/{kid}"); assert d.status_code == 200, d.text[:300]
            j = d.json()
            _yetkisiz_gorunum_temiz(j, d.text)
            assert j["kayitli"] is True and j["tur"] == kay["tur"] and j["donem_kodu"] == kay["donem_kodu"] and j["id"] == kid
            assert j["tl_gizli"] is True and len(j["meta"]["uyelik_anlik"]) == len(kay["meta"]["uyelik_anlik"])   # R4: izleyici kopyası
            if kay["tur"] in tl_dusum.PORTFOY_TAMAMI_TUTAR_KAYIT_TURLERI:   # gövdesinin tamamı tutar olan kayıt: izleyicide sonuç boş, kimlik açık
                assert j["sonuc"] is None
                continue
            assert j["sonuc"].get("durum") == kay["sonuc"].get("durum")
            if kay["tur"] == "dsg":   # dağılım etiketi ve sözleşmenin varlığı açık; teknik sonuçlar duruyor, tutarlar izleyicide boş (R4)
                assert j["sonuc"]["perspektifler"]["sozlesmesel"]["etiket"] == "Sözleşmeye dayalı dağılım" and j["sonuc"]["dsg"] == tl_dusum._portfoy(kay["sonuc"]["dsg"])
                assert j["sonuc"]["dsg"] != kay["sonuc"]["dsg"], "kaynak kayıtta tutar var, izleyici kopyasında yok"
                assert j["sonuc"]["sozlesme"]["id"] == x["sid"] and set(j["sonuc"]["perspektifler"]["sozlesmesel"]["sozlesme"]) == {"id", "dogrulama", "gecerli_bas", "gecerli_bit"}
                assert j["meta"]["sozlesme_anlik"][0]["id"] == x["sid"]
    finally:
        api_main.app.dependency_overrides.clear()
    assert {k: v_["ozet"] for k, v_ in _kayitlar_db(x["tid"], x["pid"]).items()} == {k: v_["ozet"] for k, v_ in once.items()}   # kaynak kayıt değişmedi


@pytest.mark.parametrize("rol", ["editor", "admin"])
def test_db_d1_yetkili_gorunum_kaynagin_aynisi_ve_sira_bagimsiz(iki_kurulus, rol):
    x = iki_kurulus["x"]; once = _kayitlar_db(x["tid"], x["pid"])
    y = _Rol(x["tid"], rol); v = _Rol(x["tid"], "viewer")
    try:
        kid = next(k for k, d in once.items() if d["tur"] == "dsg" and d["donem_kodu"] == "2026-09-10")
        v1 = v.get(f"/v1/portfoyler/{x['pid']}/gecmis/{kid}").json()        # önce yetkisiz …
        tam = y.get(f"/v1/portfoyler/{x['pid']}/gecmis/{kid}").json()       # … sonra yetkili: öncekinin süzülmüş biçimi yetkiliye taşmaz
        v2 = v.get(f"/v1/portfoyler/{x['pid']}/gecmis/{kid}").json()        # … yeniden yetkisiz: yetkilinin tam biçimi yetkisize taşmaz
        assert tam["sonuc"] == once[kid]["sonuc"] and tam["meta"] == once[kid]["meta"] and v1 == v2
        assert tam["sonuc"]["sozlesme"]["belge_adi"] == BELGE_ADI and tam["meta"]["sozlesme_anlik"][0]["belge_sha256"] == BELGE_SHA
        assert tam["sonuc"]["perspektifler"]["sozlesmesel"]["toplam"]["yonetim_ucreti_tl"] == YONETIM_UCRETI
        liste = y.get(f"/v1/portfoyler/{x['pid']}/gecmis?n=100").json()["kayitlar"]
        assert {k["id"]: k["meta_json"] for k in liste} == {k: d["meta"] for k, d in once.items()}
    finally:
        api_main.app.dependency_overrides.clear()


def test_db_d1_canli_uc_ile_gecmis_ayni_kurali_uygular(iki_kurulus):
    """Aynı sonucun canlı ucu (/dsg) ve kayıtlı hâli yetkisiz görünümde aynı alan kümesini verir (iki ayrı politika yok)."""
    x = iki_kurulus["x"]; v = _Rol(x["tid"], "viewer")
    try:
        canli = v.get(f"/v1/portfoyler/{x['pid']}/dsg?donem=2026-09-10&bugun=2026-09-11"); assert canli.status_code == 200
        _yetkisiz_gorunum_temiz(canli.json(), canli.text)
        kid = next(k for k, d in _kayitlar_db(x["tid"], x["pid"]).items() if d["tur"] == "dsg" and d["donem_kodu"] == "2026-09-10")
        kayitli = v.get(f"/v1/portfoyler/{x['pid']}/gecmis/{kid}").json()["sonuc"]
        assert set(canli.json()["sozlesme"]) == set(kayitli["sozlesme"]) and set(canli.json()["perspektifler"]["sozlesmesel"]["sozlesme"]) == set(kayitli["perspektifler"]["sozlesmesel"]["sozlesme"])
    finally:
        api_main.app.dependency_overrides.clear()


def test_db_d1_bulunmayan_ve_baska_kurulusun_kaydi(iki_kurulus):
    x, y = iki_kurulus["x"], iki_kurulus["y"]
    y_kid = next(iter(_kayitlar_db(y["tid"], y["pid"])))
    try:
        for rol in ("viewer", "editor", "admin"):
            c = _Rol(x["tid"], rol)
            assert c.get(f"/v1/portfoyler/{x['pid']}/gecmis/{uuid.uuid4()}").status_code == 404
            assert c.get(f"/v1/portfoyler/{x['pid']}/gecmis/{y_kid}").status_code == 404          # kendi portföy yolu + başka kuruluşun kayıt kimliği
            assert c.get(f"/v1/portfoyler/{y['pid']}/gecmis").status_code == 404 and c.get(f"/v1/portfoyler/{y['pid']}/gecmis/{y_kid}").status_code == 404
    finally:
        api_main.app.dependency_overrides.clear()


# ================================================================ D2 · AT-34
def test_db_d2_rls_dusuk_yetkili_rolle_dogrudan(iki_kurulus):
    x, y = iki_kurulus["x"], iki_kurulus["y"]
    with tenant_baglami(x["tid"]) as s:
        kim = s.execute(text("SELECT current_user, session_user, (SELECT rolbypassrls FROM pg_roles WHERE rolname = current_user), (SELECT rolsuper FROM pg_roles WHERE rolname = current_user)")).first()
        assert kim[0] == "pvq_app" and kim[2] is False and kim[3] is False                       # sorgular RLS'yi ATLAMAYAN rolle koşar
        if "pvq_api" in os.environ.get("PVQ_DB_URL", ""):
            assert kim[1] == "pvq_api"                                                              # bağlantı düşük yetkili uygulama rolü (süper kullanıcı değil)
        for tablo in ("plants", "portfoy", "portfoy_uyelik", "ticari_sozlesme", "portfoy_sonuc", "scada_hourly", "forecast_runs"):
            assert s.execute(text(f"SELECT count(*) FROM {tablo} WHERE tenant_id = CAST(:y AS uuid)"), {"y": y["tid"]}).scalar() == 0, tablo   # açık süzgeçle bile görünmez
            assert s.execute(text(f"SELECT count(DISTINCT tenant_id) FROM {tablo}")).scalar() == 1, tablo
        assert [r[0] for r in s.execute(text("SELECT name FROM plants ORDER BY name"))] == ["GES A", "GES B", "GES C"]          # aynı adlar, yalnız kendi üçü
        assert {str(r[0]) for r in s.execute(text("SELECT id FROM plants"))} == set(x["pl"].values())
    with pytest.raises(DBAPIError):   # başka kuruluş adına yazma RLS'ye çarpar
        with tenant_baglami(x["tid"]) as s:
            s.execute(text("INSERT INTO plants(id, tenant_id, name, capacity_kwp, lat, lon, tz, params_json) VALUES(:p, CAST(:t AS uuid), 'GES A', 1, 37, 32, :tz, '{}')"),
                      {"p": str(uuid.uuid4()), "t": y["tid"], "tz": TZ})
    with tenant_baglami(y["tid"]) as s:
        assert s.execute(text("SELECT count(*) FROM plants WHERE name = 'GES A'")).scalar() == 1


@pytest.mark.parametrize("rol", ["viewer", "editor", "admin"])
def test_db_d2_her_rol_kendi_kurulusunun_liste_toplam_sayac_ve_sayfalarini_gorur(iki_kurulus, rol):
    sonuc = {}
    try:
        for ad in ("x", "y"):
            k = iki_kurulus[ad]; oteki = iki_kurulus["y" if ad == "x" else "x"]; c = _Rol(k["tid"], rol)
            pf = c.get("/v1/portfoyler?tarih=2026-09-10").json()["portfoyler"]
            assert {p["id"] for p in pf} == {k["pid"], k["bos"]} and sorted(p["ad"] for p in pf) == ["DSG Ortak", "Üyesiz"]                 # adlar iki kuruluşta aynı, kimlikler ayrı
            assert {p["id"]: p["uye_sayisi"] for p in pf} == {k["pid"]: 3, k["bos"]: 0}
            uy = c.get(f"/v1/portfoyler/{k['pid']}/uyeler?tarih=2026-09-10").json()["uyeler"]
            assert {u["plant_id"] for u in uy} == set(k["pl"].values()) and not ({u["plant_id"] for u in uy} & set(oteki["pl"].values())) and sorted(u["santral"] for u in uy) == ["GES A", "GES B", "GES C"]
            g = c.get(f"/v1/portfoyler/{k['pid']}/genel?donem=2026-09-10&bugun=2026-09-11"); assert g.status_code == 200, g.text[:300]
            gj = g.json()
            assert gj["kpi"]["santral"] == 3 and gj["kpi"]["kurulu_mw"] == pytest.approx(k["kurulu_mw"]) and {s["plant_id"] for s in gj["santraller"]} == set(k["pl"].values())
            sp = c.get(f"/v1/portfoyler/{k['pid']}/sapma?donem=2026-09-10&bugun=2026-09-11").json()
            assert sp["ozet"]["saat"] == 24 and sp["ozet"]["gerceklesen"]["mwh"] == pytest.approx(k["olcum_mwh_10_eylul"], abs=0.002)        # toplam = kendi ölçümlerinin toplamı
            ds_ = c.get(f"/v1/portfoyler/{k['pid']}/dsg?donem=2026-09-10&bugun=2026-09-11").json()
            dag = ds_["perspektifler"]["sozlesmesel"]
            assert ds_["santral"] == 3 and ds_["hesaba_giren"] == 3
            if tl_rolu(rol):   # R4 (kalan izleyici TL yüzeyleri): tutarlar yalnız Editör / Yöneticide; izleyicide dağılımın satırları durur, tutarı boştur
                assert sum(s["grup_payi_tl"] for s in dag["satirlar"]) == pytest.approx(ds_["dsg"]["edt_grup_tl"], abs=0.05) and "tl_gizli" not in ds_
            else:
                assert ds_["tl_gizli"] is True and ds_["dsg"]["edt_grup_tl"] is None and all(s["grup_payi_tl"] is None for s in dag["satirlar"])
            assert sorted(s["santral"] for s in dag["satirlar"]) == ["GES A", "GES B", "GES C"]
            # sayfalama: n=1, n=2 ve tümü — hep aynı kuruluşun kayıtları, en yeni önce, sayfalar birbirinin ön eki
            tum = c.get(f"/v1/portfoyler/{k['pid']}/gecmis?n=100").json()["kayitlar"]; db = _kayitlar_db(k["tid"], k["pid"])
            assert {r["id"] for r in tum} == set(db) and [r["hesap_zamani"] for r in tum] == sorted((r["hesap_zamani"] for r in tum), reverse=True)
            for n in (1, 2):
                sayfa = c.get(f"/v1/portfoyler/{k['pid']}/gecmis?n={n}").json()["kayitlar"]
                assert len(sayfa) == n and {r["id"] for r in sayfa} <= set(db)
            sapma = c.get(f"/v1/portfoyler/{k['pid']}/gecmis?tur=sapma&n=100").json()["kayitlar"]
            assert sapma and {r["tur"] for r in sapma} == {"sapma"} and len(sapma) == sum(1 for d in db.values() if d["tur"] == "sapma")
            assert c.get(f"/v1/portfoyler/{k['bos']}/gecmis").json()["kayitlar"] == []
            for yol in ("", "/uyeler", "/genel", "/sapma", "/dsg", "/gecmis", "/netlesme", "/uyelik"):   # öbür kuruluşun portföyü hiçbir rolde görünmez
                assert c.get(f"/v1/portfoyler/{oteki['pid']}{yol}").status_code == 404, (ad, rol, yol)
            sonuc[ad] = {"gerceklesen": sp["ozet"]["gerceklesen"]["mwh"], "edt": ds_["dsg"]["edt_grup_tl"], "kurulu": gj["kpi"]["kurulu_mw"]}
    finally:
        api_main.app.dependency_overrides.clear()
    assert sonuc["y"]["kurulu"] == pytest.approx(2 * sonuc["x"]["kurulu"]) and sonuc["x"]["gerceklesen"] != sonuc["y"]["gerceklesen"]
    assert (sonuc["x"]["edt"] != sonuc["y"]["edt"]) if tl_rolu(rol) else (sonuc["x"]["edt"] is None and sonuc["y"]["edt"] is None)   # R4: izleyicide iki kuruluşta da tutar yok


def test_db_d2_onbellek_kurulus_ve_rol_sinifina_gore_ayrik_sira_bagimsiz(iki_kurulus, monkeypatch, tmp_path):
    x, y = iki_kurulus["x"], iki_kurulus["y"]
    monkeypatch.setenv("PVQ_YANIT_ONBELLEK_DIZIN", str(tmp_path)); yo.temizle()   # paylaşılan dosya katmanı bu teste özel dizinde
    monkeypatch.setattr(yo, "etkin", lambda: True)
    yol = "/netlesme?donem=2026-09-10&bugun=2026-09-11"

    def tur(sira):
        out = {}
        for ad, rol in sira:
            k = iki_kurulus[ad]
            r = _Rol(k["tid"], rol).get(f"/v1/portfoyler/{k['pid']}{yol}"); assert r.status_code == 200, r.text[:300]
            out[(ad, rol)] = r.json()
        return out
    try:
        a = tur([("x", "viewer"), ("y", "viewer"), ("x", "admin"), ("y", "admin"), ("x", "editor")])
        b = tur([("y", "admin"), ("x", "editor"), ("y", "viewer"), ("x", "admin"), ("x", "viewer")])   # ikinci tur önbellekten, ters sırayla
        assert a == b
        for ad in ("x", "y"):
            k = iki_kurulus[ad]
            assert a[(ad, "viewer")]["portfoy_id"] == k["pid"] and "belge_adi" not in (a[(ad, "viewer")].get("sozlesme") or {}) and a[(ad, "admin")]["sozlesme"]["belge_adi"] == BELGE_ADI
            assert a[(ad, "viewer")]["bakislar"] == tl_dusum._portfoy(a[(ad, "admin")]["bakislar"]) != a[(ad, "admin")]["bakislar"]   # R4: aynı bakışlar, izleyicide tutar boş
            assert a[(ad, "viewer")]["tl_gizli"] is True and "tl_gizli" not in a[(ad, "admin")]
            _yetkisiz_gorunum_temiz(a[(ad, "viewer")], json.dumps(a[(ad, "viewer")], ensure_ascii=False))
        assert a[("x", "admin")]["bakislar"] != a[("y", "admin")]["bakislar"] and a[("x", "editor")]["sozlesme"]["belge_adi"] == BELGE_ADI
        # önbellek anahtarı kuruluş + portföy + görünürlük sınıfı taşır: beş ayrı kayıt, her biri kendi kuruluşunun portföyüne bağlı; ikinci tur isabet
        kayit = [k for k in yo._KAYIT if "netlesme" in k[2]]
        assert sorted((k[0], k[1]) for k in kayit) == sorted([(x["tid"], "pf:" + x["pid"])] * 2 + [(y["tid"], "pf:" + y["pid"])] * 2), kayit   # s0 ve s1 sınıfı, kuruluş başına
        assert {k[2].rsplit("|", 1)[-1] for k in kayit} == {"s0:f1", "s1:f1"} and yo.SAYAC["isabet"] + yo.SAYAC["dosya_isabet"] >= 5
    finally:
        api_main.app.dependency_overrides.clear()
        yo.temizle()


# ================================================================ D3 · AT-35
@pytest.fixture()
def anahtarlar(iki_kurulus, monkeypatch, tmp_path):
    monkeypatch.setattr(ak, "_paylasimli_izin", lambda p, r, t: ak._kova_izin(p, r))   # hız penceresi DB'siz; doğrulama, kapsam ve santral denetimi gerçek DB
    monkeypatch.setenv("PVQ_YANIT_ONBELLEK_DIZIN", str(tmp_path)); yo.temizle()
    x, y = iki_kurulus["x"], iki_kurulus["y"]
    ek = str(uuid.uuid4())   # portföy üyesi OLMAYAN dördüncü santral
    with sistem_baglami() as s:
        s.execute(text("INSERT INTO plants(id, tenant_id, name, capacity_kwp, lat, lon, tz, params_json) VALUES(:p, :t, 'GES D', 500, 37.0, 32.0, :tz, '{\"segment\": \"lisansli_serbest\"}')"),
                  {"p": ek, "t": x["tid"], "tz": TZ})
    K = ["portfoy:oku", "finans:oku", "tahmin:oku"]; pl = x["pl"]
    a = {"tam": ak.uret(x["tid"], "tam", K)["anahtar"], "tam_kisitli": ak.uret(x["tid"], "tam-kisitli", K, plant_ids=[pl["A"], pl["B"], pl["C"]])["anahtar"],
         "kismi": ak.uret(x["tid"], "kismi", K, plant_ids=[pl["A"]])["anahtar"], "ayrik": ak.uret(x["tid"], "ayrik", K, plant_ids=[ek])["anahtar"],
         "bos_liste": ak.uret(x["tid"], "bos-liste", K, plant_ids=[])["anahtar"], "oteki_kurulus": ak.uret(y["tid"], "y-tam", K)["anahtar"], "ek": ek}
    yield a
    yo.temizle()
    with bakim_baglami() as s:
        for t in (x["tid"], y["tid"]):
            s.execute(text("DELETE FROM api_keys WHERE tenant_id = CAST(:t AS uuid)"), {"t": t})
        s.execute(text("DELETE FROM plants WHERE id = CAST(:p AS uuid)"), {"p": ek})


def test_db_d3_dis_api_tam_kismi_ve_bos_kapsam_sozlesmesi(iki_kurulus, anahtarlar, monkeypatch):
    x, y = iki_kurulus["x"], iki_kurulus["y"]; c = TestClient(api_main.app); pl = x["pl"]
    monkeypatch.setattr(yo, "etkin", lambda: True)
    H = lambda ad: {"X-API-Key": anahtarlar[ad]}   # noqa: E731
    fe = f"/v1/dis/portfoy/{x['pid']}/finansal-etki?donem=2026-09-10"
    # önbellek sırası: önce kısmi (403), sonra tam (200, önbelleğe yazar), sonra yine kısmi ve ayrık (403) — önbellek kapıdan SONRA
    r_k1 = c.get(fe, headers=H("kismi")); r_tam = c.get(fe, headers=H("tam")); r_k2 = c.get(fe, headers=H("kismi")); r_ay = c.get(fe, headers=H("ayrik"))
    r_tk = c.get(fe, headers=H("tam_kisitli")); r_bl = c.get(fe, headers=H("bos_liste")); r_tam2 = c.get(fe, headers=H("tam"))
    assert r_tam.status_code == 200, r_tam.text[:300]
    tam = r_tam.json()
    # tam kapsam: izin verilen satırlar ve toplam uyumlu
    assert tam["santral"] == 3 and {s["plant_id"] for s in tam["santraller"]} == set(pl.values()) and sorted(s["ad"] for s in tam["santraller"]) == ["GES A", "GES B", "GES C"]
    assert sum(s["toplam"]["tutar_tl"] for s in tam["santraller"]) == pytest.approx(tam["toplam"]["tutar_tl"], abs=0.05)
    # bütün üyeleri kapsayan kısıtlı anahtar ve boş santral listesi (tanım: boş/None = bütün santraller) tam kapsamdır — aynı gövde
    assert r_tk.status_code == 200 and r_tk.json() == tam and r_bl.status_code == 200 and r_bl.json() == tam and r_tam2.json() == tam
    # kısmi ve üyeleri hiç kapsamayan anahtar: 403; gövdede kapsam dışı içerik, sayı ya da ad yok
    for r in (r_k1, r_k2, r_ay):
        assert r.status_code == 403 and r.json()["kod"] == "portfoy_kapsam_disi" and set(r.json()) == {"detail", "kod", "schema_version"}, r.text[:200]
        assert "GES" not in r.text and "toplam" not in r.text and not any(p in r.text for p in pl.values()) and str(tam["toplam"]["tutar_tl"]) not in r.text
    # portföy listesi: kısmi/ayrık kapsamda türetilmiş sayı (üye sayısı) verilmez; üyesiz portföy her anahtarda tam
    for ad, beklenen in (("tam", (3, "tam")), ("tam_kisitli", (3, "tam")), ("bos_liste", (3, "tam")), ("kismi", (None, "kismi")), ("ayrik", (None, "kismi"))):
        j = c.get("/v1/dis/portfoyler?tarih=2026-09-10", headers=H(ad)); assert j.status_code == 200, j.text[:200]
        satir = {p["id"]: p for p in j.json()["portfoyler"]}
        assert set(satir) == {x["pid"], x["bos"]} and (satir[x["pid"]]["uye_sayisi"], satir[x["pid"]]["kapsam"]) == beklenen, ad
        assert (satir[x["bos"]]["uye_sayisi"], satir[x["bos"]]["kapsam"]) == (0, "tam") and "GES" not in j.text
    # santral listesi ve santral ucu: yalnız kapsamdaki santraller
    assert [s["id"] for s in c.get("/v1/dis/santraller", headers=H("kismi")).json()] == [pl["A"]]
    assert [s["id"] for s in c.get("/v1/dis/santraller", headers=H("ayrik")).json()] == [anahtarlar["ek"]]
    assert len(c.get("/v1/dis/santraller", headers=H("tam")).json()) == 4
    for yol in ("tahmin", "rapor-donem"):
        r = c.get(f"/v1/dis/santral/{pl['B']}/{yol}", headers=H("kismi"))
        assert r.status_code == 403 and r.json()["kod"] in ("santral_kapsam_disi", "kapsam_yetersiz") and "GES B" not in r.text, (yol, r.text[:200])
    # başka kuruluşun anahtarı: X'in portföyü yok; kendi portföyünü görür
    r = c.get(fe, headers=H("oteki_kurulus")); assert r.status_code == 404 and r.json()["kod"] == "portfoy_yok"
    oj = c.get("/v1/dis/portfoyler?tarih=2026-09-10", headers=H("oteki_kurulus")).json()
    assert {p["id"] for p in oj["portfoyler"]} == {y["pid"], y["bos"]}
    ry = c.get(f"/v1/dis/portfoy/{y['pid']}/finansal-etki?donem=2026-09-10", headers=H("oteki_kurulus")); assert ry.status_code == 200
    assert {s["plant_id"] for s in ry.json()["santraller"]} == set(y["pl"].values()) and ry.json()["toplam"]["tutar_tl"] != tam["toplam"]["tutar_tl"]


# ================================================================ D4 · AS-1
@pytest.fixture()
def onay_ortami():
    """Tek kuruluş, DSG portföyü; üyelik ve sözleşme API'den açılır (bekliyor). Kullanıcı kaydı oluşturulmaz: oturum kimlikleri sentetiktir."""
    tid = str(uuid.uuid4()); pl = {ad: str(uuid.uuid4()) for ad in ("A", "B")}
    idx = pd.date_range(pd.Timestamp("2026-09-09", tz=TZ), pd.Timestamp("2026-09-11", tz=TZ), freq="h", inclusive="left").tz_convert("UTC")
    with sistem_baglami() as s:
        s.execute(text("INSERT INTO tenants(id, name, status) VALUES(:t, 't46-d4', 'active')"), {"t": tid})
        for ad, pid in pl.items():
            s.execute(text("INSERT INTO plants(id, tenant_id, name, capacity_kwp, lat, lon, tz, params_json) VALUES(:p, :t, :ad, 1000, 37.0, 32.0, :tz, '{\"segment\": \"lisansli_serbest\"}')"),
                      {"p": pid, "t": tid, "ad": f"GES {ad}", "tz": TZ})
            p50 = _profil(1000.0, idx)
            s.execute(text("INSERT INTO scada_hourly(tenant_id, plant_id, ts_utc, power_kw, energy_kwh, flag, kapsama_dk) VALUES(:t, :p, :ts, :kw, :kw, 'valid', 60)"),
                      [{"t": tid, "p": pid, "ts": t.to_pydatetime(), "kw": float(v * (1.05 if ad == "A" else 0.95))} for t, v in zip(idx, p50, strict=True)])
            rid = s.execute(text("INSERT INTO forecast_runs(tenant_id, plant_id, run_at, mode, model, meteo_source, meteo_ozet_json) VALUES(CAST(:t AS uuid), :p, :ra, 'B', 'barhdadi_bennis', 'acik-nwp', '{}') RETURNING id"),
                            {"t": tid, "p": pid, "ra": pd.Timestamp("2026-09-08T07:00:00Z").to_pydatetime()}).scalar()
            s.execute(text("INSERT INTO forecast_values(tenant_id, run_id, plant_id, ts_utc, p50_kw, p10_kw, p90_kw) VALUES(:t, :r, :p, :ts, :p50, :p10, :p90)"),
                      [{"t": tid, "r": rid, "p": pid, "ts": t.to_pydatetime(), "p50": float(a), "p10": float(a * 0.8), "p90": float(min(a * 1.2, 1000.0))} for t, a in zip(idx, p50, strict=True)])
    yield {"tid": tid, "pl": pl}
    api_main.app.dependency_overrides.clear()
    _temizle(tid)


def _etiket(c, pid) -> str:
    r = c.get(f"/v1/portfoyler/{pid}/dsg?donem=2026-09-10&bugun=2026-09-11"); assert r.status_code == 200, r.text[:300]
    return r.json()["perspektifler"]["sozlesmesel"]["etiket"]


def test_db_d4_tek_yonetici_onaylayamaz_ikinci_yonetici_onaylar_bekleyen_kayit_varsayimsal(onay_ortami):
    tid, pl = onay_ortami["tid"], onay_ortami["pl"]
    a1 = _Rol(tid, "admin"); a2 = _Rol(tid, "admin2"); ed = _Rol(tid, "editor"); vw = _Rol(tid, "viewer")
    k = a1.post("/v1/kuruluslar", json={"ad": "DSG Yön.", "tur": "dsg_yoneticisi"}); assert k.status_code == 200, k.text
    d = a1.post("/v1/portfoyler", json={"ad": "DSG-D4", "tur": "dsg", "gecerli_bas": "2026-01-01", "dsg": {"dsg_kodu": "DSG-D4", "yonetici_kurulus_id": k.json()["id"]}}); assert d.status_code == 200, d.text
    pid = d.json()["id"]
    uy = {ad: a1.post(f"/v1/portfoyler/{pid}/uyeler", json={"plant_id": pl[ad], "gecerli_bas": "2026-01-01", "dogrulama": "dogrulandi", "belge_adi": f"u-{ad}.pdf"}) for ad in pl}
    assert all(r.status_code == 200 for r in uy.values()), {a: r.text for a, r in uy.items()}
    z = a1.post("/v1/sozlesmeler", json={"tur": "dsg_uyelik", "gecerli_bas": "2026-01-01", "portfoy_id": pid, "dagitim_yontemi": "sabit_pay",
                                         "parametreler": {"paylar": {pl["A"]: 0.6, pl["B"]: 0.4}}, "dogrulama": "dogrulandi", "belge_adi": "d4.pdf"}); assert z.status_code == 200, z.text
    sid = z.json()["id"]; uid = {ad: r.json()["id"] for ad, r in uy.items()}
    assert z.json()["onay_durumu"] == "bekliyor" and all(r.json()["onay_durumu"] == "bekliyor" for r in uy.values())

    def durumlar():
        with tenant_baglami(tid) as s:
            u = {str(r[0]): (r[1], str(r[2]) if r[2] else None, str(r[3]) if r[3] else None) for r in s.execute(text("SELECT id, onay_durumu, olusturan_id, karar_veren_id FROM portfoy_uyelik"))}
            so = s.execute(text("SELECT onay_durumu, olusturan_id, karar_veren_id FROM ticari_sozlesme WHERE id = CAST(:i AS uuid)"), {"i": sid}).first()
        return u, (so[0], str(so[1]), str(so[2]) if so[2] else None)

    # 1) bekleyen kayıtla dağılım VARSAYIMSAL etiketlidir (belgeli ve doğrulanmış olsa bile)
    assert _etiket(vw, pid) == "Varsayımsal maliyet dağılımı"
    # 2) tek yönetici (kaydı açan) onaylayamaz ve reddedemez: 403; yanıt nedeni ve yapılacak işi söyler; durum değişmez
    for yol in (f"/v1/portfoyler/{pid}/uyeler/{uid['A']}/karar", f"/v1/sozlesmeler/{sid}/karar"):
        for karar in ("onaylandi", "reddedildi"):
            r = a1.post(yol, json={"karar": karar})
            assert r.status_code == 403, (yol, karar, r.text)
            assert "kaydı açan kişi onaylayamaz" in r.json()["detail"] and "başka bir yönetici karar vermeli" in r.json()["detail"]
    u, so = durumlar()
    assert all(v[0] == "bekliyor" and v[1] == KULLANICI["admin"] and v[2] is None for v in u.values()) and so == ("bekliyor", KULLANICI["admin"], None)
    # 3) editör onaylayamaz (rol yükseltme yok); görüntüleyici yazamaz
    assert ed.post(f"/v1/sozlesmeler/{sid}/karar", json={"karar": "onaylandi"}).status_code == 403
    assert ed.post(f"/v1/portfoyler/{pid}/uyeler/{uid['A']}/karar", json={"karar": "onaylandi"}).status_code == 403
    assert vw.post(f"/v1/sozlesmeler/{sid}/karar", json={"karar": "onaylandi"}).status_code == 403
    # 4) veritabanı da aynı kişiyi reddeder (servis atlanırsa bile): karar veren ≠ oluşturan kısıtı
    with pytest.raises(DBAPIError):
        with tenant_baglami(tid, KULLANICI["admin"]) as s:
            s.execute(text("UPDATE ticari_sozlesme SET onay_durumu = 'onaylandi' WHERE id = CAST(:i AS uuid)"), {"i": sid})
    assert durumlar()[1] == ("bekliyor", KULLANICI["admin"], None) and _etiket(vw, pid) == "Varsayımsal maliyet dağılımı"
    # 5) ikinci, ayrı yönetici: önce üyelikler — sözleşme hâlâ bekliyor → etiket hâlâ varsayımsal
    for ad in pl:
        r = a2.post(f"/v1/portfoyler/{pid}/uyeler/{uid[ad]}/karar", json={"karar": "onaylandi"}); assert r.status_code == 200, r.text
        assert r.json()["onay_durumu"] == "onaylandi" and r.json()["karar_veren_id"] == KULLANICI["admin2"]
    assert _etiket(vw, pid) == "Varsayımsal maliyet dağılımı"
    r = a2.post(f"/v1/sozlesmeler/{sid}/karar", json={"karar": "onaylandi"}); assert r.status_code == 200, r.text
    u, so = durumlar()
    assert so == ("onaylandi", KULLANICI["admin"], KULLANICI["admin2"]) and all(v == ("onaylandi", KULLANICI["admin"], KULLANICI["admin2"]) for v in u.values())
    assert _etiket(vw, pid) == "Sözleşmeye dayalı dağılım"
    # 6) karara bağlanan kayıt yeniden karara bağlanamaz (409); açan da artık geri çekemez
    assert a2.post(f"/v1/sozlesmeler/{sid}/karar", json={"karar": "reddedildi"}).status_code == 409
    assert a1.post(f"/v1/sozlesmeler/{sid}/karar", json={"karar": "geri_cekildi"}).status_code == 409


def test_db_d4_acan_kisi_yalniz_geri_cekebilir_baskasi_geri_cekemez(onay_ortami):
    tid, pl = onay_ortami["tid"], onay_ortami["pl"]
    a1 = _Rol(tid, "admin"); a2 = _Rol(tid, "admin2")
    pid = a1.post("/v1/portfoyler", json={"ad": "Özel-D4", "tur": "ozel", "gecerli_bas": "2026-01-01"}).json()["id"]
    u = a1.post(f"/v1/portfoyler/{pid}/uyeler", json={"plant_id": pl["A"], "gecerli_bas": "2026-01-01"}); assert u.status_code == 200, u.text
    yol = f"/v1/portfoyler/{pid}/uyeler/{u.json()['id']}/karar"
    r = a2.post(yol, json={"karar": "geri_cekildi"}); assert r.status_code == 403 and "yalnız açan kişi geri çekebilir" in r.json()["detail"]
    r = a1.post(yol, json={"karar": "geri_cekildi"}); assert r.status_code == 200 and r.json()["onay_durumu"] == "geri_cekildi" and r.json()["karar_veren_id"] == KULLANICI["admin"]
