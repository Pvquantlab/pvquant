"""Paket 8 (D10) — GERÇEK TimescaleDB + API: portföy finans yolundaki hızlandırmalar SONUCU, yetkiyi ve kiracı bağlamını değiştirmez.

İki sentetik kuruluş (A: 3 santral, B: 1 santral); santral başına 65 gün saatlik ölçüm ve günde bir program koşusu (yalnız sentetik veri).
Karşılaştırma tabanı aynı kodun KAPATMA ANAHTARLARIYLA çalışan eski yoludur (PVQ_ISTEK_ONBELLEK=0, PVQ_OKUMA_KAPSAMI=0: istek içi tekilleme,
ortak katman, toplu ön okuma, üst küme penceresi ve ortak okuma oturumu yok). Karşılaştırmadan yalnız `hesap_zamani` (hesabın yapıldığı an) çıkarılır.

Kapsam:
  - çıktı eşitliği (tutarlar, eksikler, uyarılar, santral sırası) — seyrek tablolar boşken VE doluyken (olay, müşteri KGÜP'ü, EPİAŞ bildirimi, sayaç);
  - sorgu sayısı gerçekten azalır; santral başına ≤ 10 sorgu (seyrek tablolar boş); eşdeğer saatlik hesap aynı istekte ≤ 2 kez;
  - RLS: ortak okuma oturumu yalnız kendi kiracısına verilir; SQL hatası/geri alma/commit sonrasında bağlam yeniden kurulur; başka kiracının
    santralı listede olsa da verisi görünmez; toplu ön okuma başka kiracının satırını saymaz;
  - üst küme penceresi dar pencerenin kendi sorgusuyla aynı çerçeveyi verir (bütünüyle boş sütun, boş santral dâhil);
  - istekler arası taşıma yok: yeni veri bir sonraki istekte görünür."""
from __future__ import annotations

import copy
import datetime as dt
import hashlib
import json
import uuid
from collections import Counter

import numpy as np
import pandas as pd
import pytest
from sqlalchemy import event, text

import apps.api.main as api_main
from pvquant import db as pvq_db
from pvquant.db import bakim_baglami, engine, okuma_kapsami, sistem_baglami, tenant_baglami
from pvquant.services import dengesizlik_service as ds
from pvquant.services import finansal_etki_service as fe
from pvquant.services import istek_onbellegi as io_
from pvquant.services import kgup_arsiv_service as ka
from pvquant.services import yanit_onbellegi

TZ = "Europe/Istanbul"
GUN = 65
KAPALI = {"PVQ_ISTEK_ONBELLEK": "0", "PVQ_OKUMA_KAPSAMI": "0"}


def _santral_yaz(s, tid: str, ad: str, kat: float, kosu: bool = True, olcum: bool = True, params: dict | None = None) -> str:
    pid = str(uuid.uuid4())
    s.execute(text("INSERT INTO plants(id, tenant_id, name, capacity_kwp, ac_limit_kw, lat, lon, tz, params_json) VALUES(:p, :t, :ad, 1000, 900, 37.9, 32.5, :tz, CAST(:pj AS jsonb))"),
              {"p": pid, "t": tid, "ad": ad, "tz": TZ, "pj": json.dumps(params or {})})
    bit = pd.Timestamp.now(tz=TZ).normalize()
    ix = pd.date_range(bit - pd.Timedelta(days=GUN), bit, freq="h", inclusive="left").tz_convert("UTC")
    yerel = ix.tz_convert(TZ)
    sek = np.clip(np.sin(np.pi * (yerel.hour.values - 7) / 11.0), 0, None)
    gunf = 0.55 + 0.45 * np.abs(np.sin(yerel.day_of_year.values * 1.3))
    kw = np.round(650.0 * sek * gunf * kat, 1)
    if olcum:
        s.execute(text("INSERT INTO scada_hourly(tenant_id, plant_id, ts_utc, power_kw, flag, kapsama_dk, alinma_zamani, aralik_dk, kaynak) "
                       "VALUES(:t, :p, :ts, :v, 'valid', 60, now(), 60, 'scada_dosya')"),
                  [{"t": tid, "p": pid, "ts": ts.to_pydatetime(), "v": float(v)} for ts, v in zip(ix, kw)])
    if kosu:
        runs, vals = [], []
        for g in sorted(set(yerel.normalize())):
            rid = str(uuid.uuid4()); m = yerel.normalize() == g
            runs.append({"i": rid, "t": tid, "p": pid, "r": (g - pd.Timedelta(hours=12)).tz_convert("UTC").to_pydatetime()})
            vals += [{"t": tid, "r": rid, "p": pid, "ts": ts.to_pydatetime(), "a": float(v) * 1.07, "b": float(v) * 0.85, "c": float(v) * 1.3} for ts, v in zip(ix[m], kw[m])]
        s.execute(text("INSERT INTO forecast_runs(id, tenant_id, plant_id, run_at, mode, model, meteo_source) VALUES(:i, :t, :p, :r, 'A', 'fizik', 'sentetik-test')"), runs)
        s.execute(text("INSERT INTO forecast_values(tenant_id, run_id, plant_id, ts_utc, p50_kw, p10_kw, p90_kw) VALUES(:t, :r, :p, :ts, :a, :b, :c)"), vals)
    return pid


SIL = ("finansal_etki_sonuc", "uzlastirma_saatlik", "uzlastirma_bildirimi", "sayac_saatlik", "sayac_yukleme", "kgup_surum", "olay",
       "forecast_values", "forecast_runs", "scada_hourly", "plants")


@pytest.fixture(scope="module")
def iki_kurulus():
    a, b = str(uuid.uuid4()), str(uuid.uuid4())
    with sistem_baglami() as s:
        s.execute(text("INSERT INTO tenants(id, name, status) VALUES(:t, 'p8-d10-A', 'active')"), {"t": a})
        s.execute(text("INSERT INTO tenants(id, name, status) VALUES(:t, 'p8-d10-B', 'active')"), {"t": b})
        pa = [_santral_yaz(s, a, f"D10 A{i + 1}", 0.9 + 0.05 * i) for i in range(3)]
        pb = [_santral_yaz(s, b, "D10 B1", 1.2)]
    yanit_onbellegi.temizle()
    try:
        yield {"a": a, "b": b, "pa": pa, "pb": pb}
    finally:
        yanit_onbellegi.temizle()
        with bakim_baglami() as s:
            for t in (a, b):
                for tablo in SIL:
                    s.execute(text(f"DELETE FROM {tablo} WHERE tenant_id=:t"), {"t": t})
                s.execute(text("DELETE FROM tenants WHERE id=:t"), {"t": t})


class _Sayac:
    """Motor üstünde SQL sayacı (oturum kurulum ifadeleri ayrı sayılır)."""

    def __enter__(self):
        self.n = 0; self.oturum = 0; self.ifade = Counter()

        def _say(conn, cur, st, par, ctx, many):
            self.n += 1; self.ifade[" ".join(st.split())[:60]] += 1
            if st.startswith("SET LOCAL ROLE"):
                self.oturum += 1
        self._say = _say
        event.listen(engine, "after_cursor_execute", _say)
        return self

    def __exit__(self, *a):
        event.remove(engine, "after_cursor_execute", self._say)


def _zamansiz(o):
    """Karşılaştırma için: yalnız `hesap_zamani` çıkarılır (her hesapta «şimdi»)."""
    if isinstance(o, dict):
        return {k: _zamansiz(v) for k, v in o.items() if k != "hesap_zamani"}
    if isinstance(o, list):
        return [_zamansiz(x) for x in o]
    return o


def _portfoy(tid):
    return api_main._portfoy_finansal_etki_uret(tid, None, None)


def _plants(tid):
    with tenant_baglami(tid) as s:
        return [dict(r._mapping) for r in s.execute(text("SELECT id, name, capacity_kwp, tz, lat, lon, params_json, archived FROM plants WHERE NOT archived ORDER BY name"))]


def _eski_yol(monkeypatch, f):
    with monkeypatch.context() as m:
        for k, v in KAPALI.items():
            m.setenv(k, v)
        return f()


# ---------------------------------------------------------------------------------------------------------------------
# 1) çıktı eşitliği + sorgu sayısı
# ---------------------------------------------------------------------------------------------------------------------
def test_portfoy_finans_ciktisi_eski_yolla_ayni_ve_sorgu_azalir(iki_kurulus, monkeypatch):
    a = iki_kurulus["a"]
    with _Sayac() as eski_s:
        eski = _eski_yol(monkeypatch, lambda: _portfoy(a))
    with _Sayac() as yeni_s:
        yeni = _portfoy(a)
    assert [s["ad"] for s in yeni["santraller"]] == ["D10 A1", "D10 A2", "D10 A3"] == [s["ad"] for s in eski["santraller"]], "santral sırası korunur"
    assert not any(s.get("hata") for s in yeni["santraller"]), yeni["santraller"]
    assert yeni["toplam"]["tutar_tl"] is not None and yeni["toplam"]["toplanan_santral"] == 3, "kurgu gerçekten hesaplanıyor (boş karşılaştırma değil)"
    assert _zamansiz(yeni) == _zamansiz(eski)
    assert json.dumps(_zamansiz(yeni), sort_keys=True, default=str) == json.dumps(_zamansiz(eski), sort_keys=True, default=str)
    # sorgu sayısı: santral başına ≤ 10 (seyrek tablolar boş) ve eski yolun yarısından az
    n = len(yeni["santraller"])
    assert yeni_s.n <= 10 * n + 8, (yeni_s.n, yeni_s.ifade.most_common(20))
    assert yeni_s.n * 2 < eski_s.n, (yeni_s.n, eski_s.n)
    assert yeni_s.oturum <= n + 3 and yeni_s.oturum * 4 < eski_s.oturum, (yeni_s.oturum, eski_s.oturum)
    assert not any(k.upper().startswith(("INSERT", "UPDATE", "DELETE")) for k in list(yeni_s.ifade) + list(eski_s.ifade)), "portföy finans yolu salt okumadır"


def test_tek_santral_finansinda_esdeger_saatlik_hesap_en_fazla_iki_kez(iki_kurulus, monkeypatch):
    a, pid = iki_kurulus["a"], iki_kurulus["pa"][0]
    plant = next(p for p in _plants(a) if str(p["id"]) == pid)
    govde = ds.saatlik_hesap.__wrapped__
    cagri = Counter()

    def _ozet(x):
        if isinstance(x, (pd.DataFrame, pd.Series)):
            return hashlib.sha1(pd.util.hash_pandas_object(x, index=True).values.tobytes()).hexdigest() + repr(x.shape)
        return repr(x)

    def _sayan(*args, **kw):   # ürünün anahtar işlevinden BAĞIMSIZ eşdeğerlik: bütün girdilerin içerik özeti
        cagri[(tuple(_ozet(x) for x in args), tuple(sorted((k, _ozet(v)) for k, v in kw.items())))] += 1
        return govde(*args, **kw)

    monkeypatch.setattr(ds, "saatlik_hesap", io_.tekille("ds.saatlik_hesap", ds._saatlik_hesap_anahtari)(_sayan))
    with _Sayac() as yeni_s:
        yeni = fe.ozet(a, plant, None)
    assert cagri and max(cagri.values()) <= 2, dict(Counter(cagri.values()))
    yeni_azami = max(cagri.values()); cagri.clear()
    monkeypatch.setattr(ds, "saatlik_hesap", _sayan)      # eski yol: tekilleme yok, her çağrı gövdeyi çalıştırır
    with _Sayac() as eski_s:
        eski = _eski_yol(monkeypatch, lambda: fe.ozet(a, plant, None))
    assert max(cagri.values()) > yeni_azami, "eski yolda aynı girdili saatlik hesap yineleniyordu (ölçülen kusur)"
    assert _zamansiz(yeni) == _zamansiz(eski)
    assert yeni["toplam"]["tutar_tl"] is not None
    assert yeni_s.n * 2 < eski_s.n, (yeni_s.n, eski_s.n)
    assert not any(k.upper().startswith(("INSERT", "UPDATE", "DELETE")) for k in list(yeni_s.ifade) + list(eski_s.ifade)), "tam özet de salt okumadır (ortak oturumda bekleyen yazma kalmaz)"


def test_seyrek_tablolar_doluyken_de_cikti_ayni(iki_kurulus, monkeypatch):
    """Toplu ön okuma «satır yok» demediğinde okuma yapılır: olay, müşteri KGÜP'ü, EPİAŞ bildirimi ve sayaç satırı olan santrallerde sonuç eski yolla aynı."""
    a, (p1, p2, p3) = iki_kurulus["a"], iki_kurulus["pa"]
    bugun = pd.Timestamp.now(tz=TZ).normalize()
    gecen_ay_ici = (bugun.replace(day=1) - pd.Timedelta(days=10))
    donem = (bugun.replace(day=1) - pd.Timedelta(days=1)).replace(day=1).date()
    csv_ = ("Saat;KGUP (MWh)\n" + "\n".join(f"{h};{(0.35 if 8 <= h <= 16 else 0.0):.2f}".replace(".", ",") for h in range(24)) + "\n").encode()
    yid = str(uuid.uuid4())
    try:
        with sistem_baglami() as s:
            s.execute(text("INSERT INTO olay(tenant_id, plant_id, tur, baslangic, bitis, etkilenen_kw, neden, durum) VALUES(:t, :p, 'ariza', :b, :e, 300, 'sentetik', 'kapali')"),
                      {"t": a, "p": p1, "b": (gecen_ay_ici + pd.Timedelta(hours=10)).to_pydatetime(), "e": (gecen_ay_ici + pd.Timedelta(hours=15)).to_pydatetime()})
            s.execute(text("INSERT INTO uzlastirma_bildirimi(tenant_id, plant_id, donem, surum, yukleme_id, kalem, kalem_ad, yon, tutar_tl, dosya_adi) "
                           "VALUES(:t, :p, :d, 'on', :y, 'edt', 'Enerji dengesizlik tutarı', 'borc', 1234.5, 'sentetik.csv')"), {"t": a, "p": p2, "d": donem, "y": yid})
            s.execute(text("INSERT INTO sayac_saatlik(tenant_id, plant_id, ts_utc, kaynak, veris_kwh, cekis_kwh, nitelik) "
                           "SELECT tenant_id, plant_id, ts_utc, 'osos', power_kw * 0.98, 0, 'olculmus' FROM scada_hourly WHERE plant_id = :p AND ts_utc >= :b"),
                      {"p": p3, "b": (bugun - pd.Timedelta(days=50)).to_pydatetime()})
            s.execute(text("UPDATE plants SET params_json = params_json || CAST(:pj AS jsonb) WHERE id = :p"), {"p": p3, "pj": json.dumps({"uzlastirma_girdi": "sayac"})})
        for yas in (0, 3, 40, 100):
            ka.musteri_kaydet(a, p2, (bugun - pd.Timedelta(days=yas)).date(), csv_, f"tpys_{yas}.csv")
        yeni = _portfoy(a)
        eski = _eski_yol(monkeypatch, lambda: _portfoy(a))
        assert not any(s.get("hata") for s in yeni["santraller"]), yeni["santraller"]
        assert _zamansiz(yeni) == _zamansiz(eski)
        # tek santral özeti (tam; üretim düşüklüğü ve ileri maruziyet dâhil) — üç santral de
        for p in _plants(a):
            y1 = fe.ozet(a, p, None)
            e1 = _eski_yol(monkeypatch, lambda p=p: fe.ozet(a, p, None))
            assert _zamansiz(y1) == _zamansiz(e1), p["name"]
        # ön okuma gerçekten «dolu» diyor ve dolu tabloda sorgu ATLANMIYOR
        with io_.ortak_kapsam():
            assert fe.toplu_on_okuma(a, _plants(a), None)
            assert io_.on_okuma_satiri(a, p1)["olay"] is True and io_.on_okuma_satiri(a, p2)["olay"] is False
            assert io_.on_okuma_satiri(a, p2)["kgup_musteri"] is True and io_.on_okuma_satiri(a, p2)["uzl_bildirim"] is True
            assert io_.on_okuma_satiri(a, p3)["sayac"] is True and io_.on_okuma_satiri(a, p1)["sayac"] is False
            assert not io_.tabloda_yok("olay", a, p1) and io_.tabloda_yok("olay", a, p2)
            # müşteri KGÜP'ü üst kümesi: dar gün isteği kendi sorgusuyla aynı satırlar
            with io_.kapsam():
                ds.program_penceresi_ipucu(a, p2, 120)
                for g in (5, 120, 1, 60):
                    ust = [(r.teslim_gunu, bytes(r.dosya)) for r in ds._bildirilen_satirlari(a, p2, g)]
                    with tenant_baglami(a) as s:
                        duz = [(r.teslim_gunu, bytes(r.dosya)) for r in s.execute(text(
                            "SELECT DISTINCT ON (teslim_gunu) teslim_gunu, dosya FROM kgup_surum WHERE plant_id=:p AND kaynak='musteri' "
                            "AND teslim_gunu >= (CURRENT_DATE - (:g * INTERVAL '1 day')) ORDER BY teslim_gunu, surum DESC"), {"p": p2, "g": g})]
                    assert ust == duz, g
                assert len(ds._bildirilen_satirlari(a, p2, 120)) == 4 and len(ds._bildirilen_satirlari(a, p2, 5)) == 2
    finally:
        with bakim_baglami() as s:
            for tablo in ("olay", "uzlastirma_bildirimi", "sayac_saatlik", "kgup_surum"):
                s.execute(text(f"DELETE FROM {tablo} WHERE tenant_id = :t"), {"t": a})
            s.execute(text("UPDATE plants SET params_json = params_json - 'uzlastirma_girdi' WHERE id = :p"), {"p": p3})


# ---------------------------------------------------------------------------------------------------------------------
# 2) RLS, kiracı bağlamı, yetki
# ---------------------------------------------------------------------------------------------------------------------
def _gorunen(s) -> tuple[str, str, int]:
    return (s.execute(text("SELECT current_user")).scalar(), s.execute(text("SELECT current_setting('app.tenant_id', true)")).scalar(),
            int(s.execute(text("SELECT count(*) FROM plants")).scalar()))


def test_ortak_okuma_oturumu_yalniz_kendi_kiracisina_verilir(iki_kurulus):
    a, b = iki_kurulus["a"], iki_kurulus["b"]
    with okuma_kapsami(a):
        with tenant_baglami(a) as s1:
            assert _gorunen(s1) == ("pvq_app", a, 3)
            with tenant_baglami(a) as s2:
                assert s2 is s1, "aynı kiracının iç içe okuması aynı oturumu kullanır"
        with tenant_baglami(b) as sb:       # başka kiracı: AYRI oturum, kendi bağlamı
            assert sb is not s1 and _gorunen(sb) == ("pvq_app", b, 1)
        with tenant_baglami(a, kullanici_id=str(uuid.uuid4())) as sk:   # kullanıcı bağlamlı çağrı ortak oturumu kullanmaz
            assert sk is not s1
        with okuma_kapsami(b):              # iç içe başka kiracı kapsamı açılmaz; dıştaki sahiptir
            with tenant_baglami(b) as sb2:
                assert sb2 is not s1 and _gorunen(sb2) == ("pvq_app", b, 1)
            with tenant_baglami(a) as s3:
                assert s3 is s1 and _gorunen(s3) == ("pvq_app", a, 3)
    assert pvq_db._OKUMA_KAPSAMI.get() is None
    with tenant_baglami(a) as s4:           # kapsam kapandı: eski davranış (çağrı başına oturum)
        assert s4 is not s1 and _gorunen(s4) == ("pvq_app", a, 3)


def test_ortak_oturumda_hata_geri_alma_ve_commit_sonrasi_rls_yeniden_kurulur(iki_kurulus):
    a = iki_kurulus["a"]
    with okuma_kapsami(a):
        with pytest.raises(Exception):
            with tenant_baglami(a) as s:
                s.execute(text("SELECT 1/0"))
        with tenant_baglami(a) as s:        # hata → geri alma → yeni işlem: bağlam yeniden kurulmuş olmalı
            assert _gorunen(s) == ("pvq_app", a, 3)
            s.commit()                      # açık commit → sonraki ifade yeni işlem
            assert _gorunen(s) == ("pvq_app", a, 3)
            s.rollback()
            assert _gorunen(s) == ("pvq_app", a, 3)
        with tenant_baglami(a) as s:        # blok hatayı KENDİ İÇİNDE yutarsa (eski davranışta blok sonu oturumu kapatırdı) sonraki blok temiz başlar
            try:
                s.execute(text("SELECT 1/0"))
            except Exception:   # noqa: BLE001
                pass
        with tenant_baglami(a) as s:
            assert _gorunen(s) == ("pvq_app", a, 3)
            assert s.execute(text("SELECT count(*) FROM scada_hourly WHERE tenant_id <> CAST(:t AS uuid)"), {"t": a}).scalar() == 0, "başka kiracının satırı görünmez"


def test_kapatma_anahtariyla_ortak_oturum_acilmaz(iki_kurulus, monkeypatch):
    a = iki_kurulus["a"]
    monkeypatch.setenv("PVQ_OKUMA_KAPSAMI", "0")
    with okuma_kapsami(a):
        assert pvq_db._OKUMA_KAPSAMI.get() is None
        with tenant_baglami(a) as s1, tenant_baglami(a) as s2:
            assert s1 is not s2


def test_baska_kiracinin_santrali_listede_olsa_da_verisi_gorunmez(iki_kurulus, monkeypatch):
    """Yetki: A bağlamında B'nin santralı için hesap istenirse (liste dışarıdan gelse bile) RLS B'nin ölçümünü göstermez; hızlandırılmış yol eski yolla aynı."""
    a, b = iki_kurulus["a"], iki_kurulus["b"]
    karisik = _plants(a) + _plants(b)
    yeni = fe.portfoy(a, copy.deepcopy(karisik), None)
    eski = _eski_yol(monkeypatch, lambda: fe.portfoy(a, copy.deepcopy(karisik), None))
    assert _zamansiz(yeni) == _zamansiz(eski)
    yabanci = yeni["santraller"][-1]
    assert yabanci["ad"] == "D10 B1" and yabanci.get("gerceklesen_mwh") in (None, 0, 0.0) and (yabanci.get("kapsam_saat") or 0) == 0, yabanci
    kendi = fe.portfoy(b, _plants(b), None)["santraller"][0]
    assert kendi["gerceklesen_mwh"] and kendi["kapsam_saat"] > 0, "aynı santral kendi kuruluşunda hesaplanır (kurgu boş değil)"
    # toplu ön okuma başka kiracının satırını saymaz
    with io_.ortak_kapsam():
        assert fe.toplu_on_okuma(a, karisik, None)
        assert io_.on_okuma_satiri(a, iki_kurulus["pb"][0])["son_olcum"] is None
        assert io_.on_okuma_satiri(a, iki_kurulus["pa"][0])["son_olcum"] is not None
        assert io_.on_okuma_satiri(b, iki_kurulus["pa"][0]) is None, "ön okuma kiracı anahtarıyla tutulur"


def test_api_her_kurulus_yalniz_kendi_santrallerini_gorur(iki_kurulus):
    from fastapi.testclient import TestClient

    from apps.api.deps import gecerli_kullanici
    c = TestClient(api_main.app, raise_server_exceptions=False)
    try:
        gorulen = {}
        for ad in ("a", "b"):
            tid = iki_kurulus[ad]
            api_main.app.dependency_overrides[gecerli_kullanici] = lambda tid=tid: {"sub": str(uuid.uuid4()), "tenant_id": tid, "role": "admin", "exp": 0}
            yanit_onbellegi.temizle()
            y = c.get("/v1/portfoy/finansal-etki")
            assert y.status_code == 200, y.text[:300]
            gorulen[ad] = sorted(s["plant_id"] for s in y.json()["santraller"])
        assert gorulen["a"] == sorted(iki_kurulus["pa"]) and gorulen["b"] == sorted(iki_kurulus["pb"])
        # A kullanıcısı B'nin santralını tekil uçtan isteyemez
        api_main.app.dependency_overrides[gecerli_kullanici] = lambda: {"sub": str(uuid.uuid4()), "tenant_id": iki_kurulus["a"], "role": "admin", "exp": 0}
        assert c.get(f"/v1/plants/{iki_kurulus['pb'][0]}/finansal-etki").status_code == 404
    finally:
        api_main.app.dependency_overrides.pop(gecerli_kullanici, None)
        yanit_onbellegi.temizle()


# ---------------------------------------------------------------------------------------------------------------------
# 3) toplu ön okuma ve üst küme penceresi
# ---------------------------------------------------------------------------------------------------------------------
def test_toplu_on_okuma_tekil_okumalarla_ayni_ve_kapsam_disinda_etkisiz(iki_kurulus, monkeypatch):
    a, pa = iki_kurulus["a"], iki_kurulus["pa"]
    tekil = {p: fe.son_olcum_zamani(a, p) for p in pa}
    assert all(v is not None for v in tekil.values())
    assert fe.toplu_on_okuma(a, _plants(a), None) is True and io_.on_okuma_satiri(a, pa[0]) is None, "ortak katman açık değilken hiçbir şey saklanmaz"
    santraller = _plants(a)
    with io_.ortak_kapsam():
        with _Sayac() as sy:
            assert fe.toplu_on_okuma(a, santraller, "2026-11")
        assert sy.n == 3, "tek veri sorgusu + oturum kurulumu"
        with _Sayac() as sy:
            assert {p: fe.son_olcum_zamani(a, p) for p in pa} == tekil
            assert fe.son(a, pa[0], "2026-11") is None
        assert sy.n == 0, "ön okunan değerler için yeniden sorgu yapılmaz"
        with _Sayac() as sy:
            fe.son(a, pa[0], "2026-10")      # ön okunmayan dönem kodu: kendi sorgusu
        assert sy.n >= 1
    assert io_.on_okuma_satiri(a, pa[0]) is None, "istek bitince ön okuma silinir"
    monkeypatch.setenv("PVQ_TOPLU_ON_OKUMA", "0")
    with io_.ortak_kapsam():
        assert fe.toplu_on_okuma(a, _plants(a), None) is False and io_.on_okuma_satiri(a, pa[0]) is None


def _duz_program(tid, pid, gun):
    with tenant_baglami(tid) as s:
        df = pd.read_sql(text(ds.PROGRAM_DF_SQL), s.connection(), params={"p": pid, "g": gun}, parse_dates=["ts_utc"])
    if not df.empty:
        df["ts_utc"] = pd.to_datetime(df["ts_utc"], utc=True)
    return df


def test_ust_kume_penceresi_dar_pencerenin_kendi_sorgusuyla_ayni(iki_kurulus):
    a, pid = iki_kurulus["a"], iki_kurulus["pa"][1]
    for dar, ust in ((52, 120), (1, 120), (3, 10), (20, 400)):
        with io_.kapsam(), _Sayac() as sy:
            ds.program_penceresi_ipucu(a, pid, ust)
            okunan = {g: ds._program_ham(a, pid, g) for g in (dar, ust, max(1, dar - 1), 7 if 7 < ust else 1)}
        assert sy.ifade and sum(v for k, v in sy.ifade.items() if k.startswith("WITH g")) == 1, sy.ifade
        for g, df in okunan.items():
            pd.testing.assert_frame_equal(df, _duz_program(a, pid, g), check_dtype=True, obj=f"dar={dar} ust={ust} gun={g}")
    # kapsam ya da ipucu yokken sorgu metni eskisiyle aynıdır
    with _Sayac() as sy:
        pd.testing.assert_frame_equal(ds._program_ham(a, pid, 30), _duz_program(a, pid, 30))
    assert not any("oturum_tz" in k or "AS dar" in k for k in sy.ifade)
    with io_.kapsam():                       # ipucu isteğin kendi gününden küçükse üst küme okunmaz
        ds.program_penceresi_ipucu(a, pid, 10)
        pd.testing.assert_frame_equal(ds._program_ham(a, pid, 30), _duz_program(a, pid, 30))
        assert ("ds.program_ham", a, pid) not in io_.kapsam_sozlugu()


def test_ust_kume_bos_sutun_ve_bos_santralda_da_ayni(iki_kurulus):
    """Dar pencerede bütün programı NULL olan (son günlerde koşusu olmayan) ve hiç ölçümü olmayan santral: çerçeve ve sütun türleri birebir."""
    a = iki_kurulus["a"]
    with sistem_baglami() as s:
        kosusuz = _santral_yaz(s, a, "D10 Z kosusuz", 1.0, kosu=False)
        olcumsuz = _santral_yaz(s, a, "D10 Z olcumsuz", 1.0, kosu=False, olcum=False)
        yarim = _santral_yaz(s, a, "D10 Z yarim", 1.0)
    try:
        with bakim_baglami() as s:
            s.execute(text("DELETE FROM forecast_values WHERE plant_id = :p AND ts_utc >= now() - INTERVAL '12 days'"), {"p": yarim})
            s.execute(text("DELETE FROM scada_hourly WHERE plant_id = :p AND ts_utc < now() - INTERVAL '4 days' AND ts_utc >= now() - INTERVAL '6 days'"), {"p": yarim})
        for pid in (kosusuz, olcumsuz, yarim):
            for dar, ust in ((3, 120), (1, 30), (10, 11)):
                with io_.kapsam():
                    ds.program_penceresi_ipucu(a, pid, ust)
                    okunan = {g: ds._program_ham(a, pid, g) for g in (dar, ust, 2)}
                for g, df in okunan.items():
                    pd.testing.assert_frame_equal(df, _duz_program(a, pid, g), check_dtype=True, obj=f"{pid} dar={dar} ust={ust} gun={g}")
        # sayaç girdili program çerçevesi de (kaplama satır bazlıdır) üst kümeden aynı çıkar
        with sistem_baglami() as s:
            s.execute(text("INSERT INTO sayac_saatlik(tenant_id, plant_id, ts_utc, kaynak, veris_kwh, cekis_kwh, nitelik) "
                           "SELECT tenant_id, plant_id, ts_utc, 'osos', power_kw * 0.97, 1.5, 'olculmus' FROM scada_hourly WHERE plant_id = :p AND ts_utc >= now() - INTERVAL '20 days'"), {"p": yarim})
        duz = {g: ds.program_df.__wrapped__(a, yarim, g, "sayac") for g in (5, 40, 120)}
        with io_.kapsam():
            ds.program_penceresi_ipucu(a, yarim, 120)
            for g in (5, 40, 120):
                pd.testing.assert_frame_equal(ds.program_df(a, yarim, g, "sayac"), duz[g], check_dtype=True, obj=f"sayac gun={g}")
    finally:
        with bakim_baglami() as s:
            for pid in (kosusuz, olcumsuz, yarim):
                for tablo in ("sayac_saatlik", "forecast_values", "forecast_runs", "scada_hourly"):
                    s.execute(text(f"DELETE FROM {tablo} WHERE plant_id = :p"), {"p": pid})
                s.execute(text("DELETE FROM plants WHERE id = :p"), {"p": pid})


# ---------------------------------------------------------------------------------------------------------------------
# 4) istekler arası taşıma yok; paralel dal; kapsam sızıntısı
# ---------------------------------------------------------------------------------------------------------------------
def test_yeni_veri_bir_sonraki_istekte_gorunur_ve_kapsam_sizmaz(iki_kurulus):
    b, pid = iki_kurulus["b"], iki_kurulus["pb"][0]
    ilk = _portfoy(b)
    assert io_.kapsam_sozlugu() is None and pvq_db._OKUMA_KAPSAMI.get() is None and io_.on_okuma_satiri(b, pid) is None
    onceki_ay_ici = (pd.Timestamp.now(tz=TZ).normalize().replace(day=1) - pd.Timedelta(days=5) + pd.Timedelta(hours=12)).tz_convert("UTC")
    try:
        with sistem_baglami() as s:
            s.execute(text("UPDATE scada_hourly SET power_kw = power_kw + 250 WHERE plant_id = :p AND ts_utc = :ts"), {"p": pid, "ts": onceki_ay_ici.to_pydatetime()})
            s.execute(text("INSERT INTO olay(tenant_id, plant_id, tur, baslangic, bitis, neden, durum) VALUES(:t, :p, 'ariza', :b, :e, 'sentetik', 'kapali')"),
                      {"t": b, "p": pid, "b": onceki_ay_ici.to_pydatetime(), "e": (onceki_ay_ici + pd.Timedelta(hours=2)).to_pydatetime()})
        ikinci = _portfoy(b)
        assert ikinci["santraller"][0]["gerceklesen_mwh"] == pytest.approx(ilk["santraller"][0]["gerceklesen_mwh"] + 0.25, abs=0.002), "bayat değer kullanılmadı"
        with io_.ortak_kapsam():
            fe.toplu_on_okuma(b, _plants(b), None)
            assert io_.on_okuma_satiri(b, pid)["olay"] is True, "ön okuma her istekte yeniden yapılır"
    finally:
        with sistem_baglami() as s:
            s.execute(text("UPDATE scada_hourly SET power_kw = power_kw - 250 WHERE plant_id = :p AND ts_utc = :ts"), {"p": pid, "ts": onceki_ay_ici.to_pydatetime()})
            s.execute(text("DELETE FROM olay WHERE plant_id = :p"), {"p": pid})


def test_paralel_dal_sirali_dalla_ayni_sonucu_verir(iki_kurulus, monkeypatch):
    a = iki_kurulus["a"]
    with _Sayac() as ss:
        sirali = _portfoy(a)
    monkeypatch.setattr(fe, "PARALEL_SANTRAL", 3)
    with _Sayac() as sy:
        paralel = _portfoy(a)
    assert _zamansiz(paralel) == _zamansiz(sirali)
    assert [s["ad"] for s in paralel["santraller"]] == ["D10 A1", "D10 A2", "D10 A3"]
    fiyat = lambda c: sum(v for k, v in c.ifade.items() if "FROM piyasa_fiyat" in k)   # noqa: E731
    assert fiyat(sy) == fiyat(ss) <= 4, ("santraldan bağımsız fiyat okumaları iş parçacıklarınca paylaşılır (santral başına yinelenmez)", sy.ifade.most_common(30))
    assert sy.n == ss.n, "paralel dal sıralı dalla aynı sayıda sorgu yapar"


def test_bir_santralin_hatasi_portfoyu_dusurmez_ve_sonraki_santral_dogru_baglamda_hesaplanir(iki_kurulus, monkeypatch):
    a = iki_kurulus["a"]
    saglam = _portfoy(a)
    gercek = fe.girdiler
    ikinci = iki_kurulus["pa"][1]

    def _bozuk(tenant_id, plant, *args, **kw):
        if str(plant["id"]) == ikinci:
            with tenant_baglami(tenant_id) as s:     # ortak oturumda SQL hatası
                s.execute(text("SELECT 1/0"))
        return gercek(tenant_id, plant, *args, **kw)

    monkeypatch.setattr(fe, "girdiler", _bozuk)
    y = _portfoy(a)
    adlar = {s["ad"]: s for s in y["santraller"]}
    assert "hata" in adlar["D10 A2"] and "ZeroDivision" in adlar["D10 A2"]["hata"] or "division" in adlar["D10 A2"]["hata"].lower()
    for ad in ("D10 A1", "D10 A3"):
        assert _zamansiz(adlar[ad]) == _zamansiz(next(s for s in saglam["santraller"] if s["ad"] == ad)), ad
    assert y["toplam"]["toplanan_santral"] == 2 and "D10 A2" in y["toplam"]["toplama_girmeyen"]
