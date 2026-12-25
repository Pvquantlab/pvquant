"""F2_01 (24.12.2026) — GERÇEK TimescaleDB: Portföy Genel bakış (`portfoy_alan_service.genel`) santral başına yinelenen okumaları tek ifadede yapar;
SONUÇ, kiracı yalıtımı (RLS) ve 2027 «Ön hesap» alanları değişmez, sorgu adedi santral sayısından bağımsızdır.

Kurgu (yalnız sentetik veri): A kuruluşunda yirmi santral —
  A01 olay (arıza) satırlı · A02 EPİAŞ bildirimi + müşteri KGÜP'ü + saatlik uzlaştırma detayı · A03 sayaç girdili (uzlastirma_girdi = sayac) ·
  A04 ölçümsüz · A05 tahminsiz, farklı segment · A06 arşivli (üye ama hesap dışı) · A07 iç bant sütunları dolu · A08–A20 düz santraller;
B kuruluşunda bir santral (A'nın isteğine hiçbir yoldan sızmamalı).
Karşılaştırma tabanı aynı kodun kapatma anahtarıyla (`PVQ_TOPLU_SORGU=0`) çalışan ESKİ yoludur: okuyan her fonksiyon kendi tek santral sorgusunu
çalıştırır (yamadan önceki davranış). Karşılaştırmadan yalnız `hesap_zamani` çıkarılır.

F2_04 (25.12.2026): dosya boyunca duvar saati sabittir (`_sabit_saat`): iki çağrıyı birebir kıyaslayan testler koşunun saatine bağlı kalmaz.
F2_05 (25.12.2026): toplu okuma satır sırası varsaymaz (kimliğe göre gruplar) ve eski yola düşerse uyarı yazar; bkz. bölüm 3b."""
from __future__ import annotations

import datetime as dt
import json
import logging
import os
import uuid
from collections import Counter

import numpy as np
import pandas as pd
import pytest
from sqlalchemy import create_engine, event, text

from pvquant.db import bakim_baglami, engine, sistem_baglami, tenant_baglami
from pvquant.services import bagimsiz_dogrulama_service as bd
from pvquant.services import dengesizlik_service as ds
from pvquant.services import finansal_etki_service as fe
from pvquant.services import istek_onbellegi as io_
from pvquant.services import kgup_arsiv_service as ka
from pvquant.services import mutabakat_service as mut
from pvquant.services import olay_service
from pvquant.services import olcum_uygunluk_service as ou
from pvquant.services import portfoy_alan_service as pa
from pvquant.services import portfoy_varlik_service as pv
from pvquant.services import saatlik_detay_service as sdet
from pvquant.services import sayac_service
from pvquant.services import yanit_onbellegi

TZ = "Europe/Istanbul"
GUN = 45
SABIT_SAAT = 12   # F2_04: bu dosyanın gördüğü «şimdi» = koşunun günü, 12:00 TSİ (bkz. _sabit_saat)
SIL = ("portfoy_sonuc", "ticari_sozlesme", "portfoy_uyelik", "dsg_grubu", "toplayici_kapsami", "portfoy", "kurulus", "denetim_izi", "finansal_etki_sonuc",
       "uzlastirma_saatlik", "uzlastirma_bildirimi", "sayac_saatlik", "sayac_yukleme", "kgup_surum", "olay", "forecast_values", "forecast_runs", "scada_hourly",
       "plants", "users")


def _santral_yaz(s, tid: str, ad: str, kat: float, kosu: bool = True, olcum: bool = True, params: dict | None = None, ic_bant: bool = False) -> str:
    pid = str(uuid.uuid4())
    s.execute(text("INSERT INTO plants(id, tenant_id, name, capacity_kwp, ac_limit_kw, lat, lon, tz, params_json) VALUES(:p, :t, :ad, 1000, 900, 37.9, 32.5, :tz, CAST(:pj AS jsonb))"),
              {"p": pid, "t": tid, "ad": ad, "tz": TZ, "pj": json.dumps(params or {})})
    bit = pd.Timestamp.now(tz=TZ).normalize()
    ix = pd.date_range(bit - pd.Timedelta(days=GUN), bit + pd.Timedelta(days=2), freq="h", inclusive="left").tz_convert("UTC")
    yerel = ix.tz_convert(TZ)
    sek = np.clip(np.sin(np.pi * (yerel.hour.values - 7) / 11.0), 0, None)
    gunf = 0.55 + 0.45 * np.abs(np.sin(yerel.day_of_year.values * 1.3))
    kw = np.round(650.0 * sek * gunf * kat, 1)
    gecmis = ix < bit.tz_convert("UTC")
    if olcum:
        s.execute(text("INSERT INTO scada_hourly(tenant_id, plant_id, ts_utc, power_kw, flag, kapsama_dk, alinma_zamani, aralik_dk, kaynak) "
                       "VALUES(:t, :p, :ts, :v, 'valid', 60, now(), 60, 'scada_dosya')"),
                  [{"t": tid, "p": pid, "ts": ts.to_pydatetime(), "v": float(v)} for ts, v in zip(ix[gecmis], kw[gecmis], strict=True)])
    if kosu:
        runs, vals = [], []
        for g in sorted(set(yerel.normalize())):
            rid = str(uuid.uuid4()); m = yerel.normalize() == g
            runs.append({"i": rid, "t": tid, "p": pid, "r": (g - pd.Timedelta(hours=12)).tz_convert("UTC").to_pydatetime()})
            vals += [{"t": tid, "r": rid, "p": pid, "ts": ts.to_pydatetime(), "a": float(v) * 1.07, "b": float(v) * 0.85, "c": float(v) * 1.3,
                      "d": (float(v) * 0.95 if ic_bant else None), "e": (float(v) * 1.15 if ic_bant else None)} for ts, v in zip(ix[m], kw[m], strict=True)]
        s.execute(text("INSERT INTO forecast_runs(id, tenant_id, plant_id, run_at, mode, model, meteo_source) VALUES(:i, :t, :p, :r, 'A', 'fizik', 'sentetik-test')"), runs)
        s.execute(text("INSERT INTO forecast_values(tenant_id, run_id, plant_id, ts_utc, p50_kw, p10_kw, p90_kw, p25_kw, p75_kw) VALUES(:t, :r, :p, :ts, :a, :b, :c, :d, :e)"), vals)
    return pid


@pytest.fixture(scope="module", autouse=True)
def _sabit_saat():
    """F2_04 (25.12.2026) — bu dosya boyunca `pd.Timestamp.now` SABİT bir an döndürür: koşunun günü, 12:00 TSİ. Ürün kodu değişmez.

    Neden: testler aynı hesabı iki kez (yeni yol / eski yol) çağırıp çıktıyı birebir kıyaslar; çıktı ise «şimdi»ye bağlı cümleler taşır:
    bildirim penceresi eyleminin `dakika_kaldi` sayısı (14:00–15:30 arasında her portföyde; gece yarısından sonra, son ölçüm henüz tazeyken düz
    portföylerde) ve «Son ölçüm N saat önce» notu (saatte bir değişir). İki çağrı arasında dakika değişince ürün kodu doğruyken test kalıyordu:
    25.12.2026 00:20–00:45 TSİ arasındaki yedi koşunun altısında en az bir test. Saat 00:29'dan ya da 14:39'dan başlatılıp hızlandırıldığında
    yamasız dosyada 3 ve 7 test kalır; bu sabitlemeyle kalan olmaz.
    Kalıp depodaki emsalle aynı (test_t45_c_donem_takvim.py, test_m3_takvim_ve_aktivasyon.py). Gün gerçek gündür: kurgu ve ürün kodu aynı
    «bugün»ü görür. Sabitlenmeyenler: veritabanının `now()`u ve `datetime.now`; karşılaştırılan çıktıya girdikleri görülmedi, gece yarısı
    geçişi ayrıca sınanmadı."""
    an = pd.Timestamp.now(tz=TZ).normalize() + pd.Timedelta(hours=SABIT_SAAT)
    mp = pytest.MonkeyPatch()
    mp.setattr(pd.Timestamp, "now", classmethod(lambda cls, tz=None, _a=an: _a.tz_convert(tz) if tz else _a.tz_localize(None)))
    try:
        yield an
    finally:
        mp.undo()


@pytest.fixture(scope="module")
def kurgu(_sabit_saat):
    a, b = str(uuid.uuid4()), str(uuid.uuid4())
    bugun = pd.Timestamp.now(tz=TZ).normalize()
    donem = (bugun.replace(day=1) - pd.Timedelta(days=1)).replace(day=1).date()     # geçen ay
    with sistem_baglami() as s:
        s.execute(text("INSERT INTO tenants(id, name, status) VALUES(:t, 'f2-01-A', 'active')"), {"t": a})
        s.execute(text("INSERT INTO tenants(id, name, status) VALUES(:t, 'f2-01-B', 'active')"), {"t": b})
        kul = []
        for i in (1, 2):
            uid = str(uuid.uuid4())
            s.execute(text("INSERT INTO users(id, tenant_id, email, pw_hash, role) VALUES(:i, :t, :e, 'x', 'admin')"), {"i": uid, "t": a, "e": f"f2-{i}-{a[:8]}@ornek-sentetik.invalid"})
            kul.append(uid)
        p = {
            "A01": _santral_yaz(s, a, "F2 A01", 0.90), "A02": _santral_yaz(s, a, "F2 A02", 0.95), "A03": _santral_yaz(s, a, "F2 A03", 1.00),
            "A04": _santral_yaz(s, a, "F2 A04", 1.05, olcum=False), "A05": _santral_yaz(s, a, "F2 A05", 1.10, kosu=False, params={"segment": "lisanssiz_dagitim"}),
            "A06": _santral_yaz(s, a, "F2 A06", 1.15), "A07": _santral_yaz(s, a, "F2 A07", 0.85, ic_bant=True),
            **{f"A{i:02d}": _santral_yaz(s, a, f"F2 A{i:02d}", 1.2 - 0.04 * i) for i in range(8, 21)},   # düz santraller (seyrek tablolarda satırı yok); A18–A20 yalnız DSG testinde üye
        }
        pb = _santral_yaz(s, b, "F2 B01", 1.2)
        gecen_ay_ici = bugun.replace(day=1) - pd.Timedelta(days=10)
        s.execute(text("INSERT INTO olay(tenant_id, plant_id, tur, baslangic, bitis, etkilenen_kw, neden, durum) VALUES(:t, :p, 'ariza', :b, :e, 300, 'sentetik', 'kapali')"),
                  [{"t": a, "p": p["A01"], "b": (g + pd.Timedelta(hours=10)).to_pydatetime(), "e": (g + pd.Timedelta(hours=15)).to_pydatetime()}
                   for g in (gecen_ay_ici, bugun - pd.Timedelta(days=2))])
        yid = str(uuid.uuid4())
        s.execute(text("INSERT INTO uzlastirma_bildirimi(tenant_id, plant_id, donem, surum, yukleme_id, kalem, kalem_ad, yon, tutar_tl, dosya_adi) "
                       "VALUES(:t, :p, :d, 'on', :y, :k, :ka, 'borc', :tl, 'sentetik.csv')"),
                  [{"t": a, "p": p["A02"], "d": donem, "y": yid, "k": k, "ka": ka_, "tl": tl}
                   for k, ka_, tl in (("edt", "Enerji dengesizlik tutarı", 1234.5), ("kupst", "KGÜP sapma tutarı", 321.0))])
        did = str(uuid.uuid4())
        s.execute(text("INSERT INTO uzlastirma_saatlik(tenant_id, plant_id, donem, yukleme_id, ts_utc, versiyon, kaynak_ekran, ptf, smf, uevm_mwh, dosya_adi, sha256) "
                       "SELECT tenant_id, plant_id, CAST(:d AS date), CAST(:y AS uuid), ts_utc, 'ilk', 'detay', 2500, 2600, power_kw / 1000.0, 'sentetik-detay.csv', 'x' "
                       "FROM scada_hourly WHERE plant_id = :p AND ts_utc >= :b1 AND ts_utc < :b2"),
                  {"p": p["A02"], "d": donem, "y": did, "b1": gecen_ay_ici.to_pydatetime(), "b2": (gecen_ay_ici + pd.Timedelta(days=3)).to_pydatetime()})
        s.execute(text("INSERT INTO sayac_saatlik(tenant_id, plant_id, ts_utc, kaynak, veris_kwh, cekis_kwh, nitelik) "
                       "SELECT tenant_id, plant_id, ts_utc, 'osos', power_kw * 0.98, 0, 'olculmus' FROM scada_hourly WHERE plant_id = :p AND ts_utc >= :b"),
                  {"p": p["A03"], "b": (bugun - pd.Timedelta(days=40)).to_pydatetime()})
        s.execute(text("UPDATE plants SET params_json = params_json || CAST(:pj AS jsonb) WHERE id = :p"), {"p": p["A03"], "pj": json.dumps({"uzlastirma_girdi": "sayac"})})
    csv_ = ("Saat;KGUP (MWh)\n" + "\n".join(f"{h};{(0.35 if 8 <= h <= 16 else 0.0):.2f}".replace(".", ",") for h in range(24)) + "\n").encode()
    for yas in (0, 3, 40):
        ka.musteri_kaydet(a, p["A02"], (bugun - pd.Timedelta(days=yas)).date(), csv_, f"tpys_{yas}.csv")
    a1, a2 = {"sub": kul[0], "role": "admin"}, {"sub": kul[1], "role": "admin"}
    pf = {}
    for ad, uyeler in (("kucuk", ("A01", "A02")), ("karisik7", tuple(f"A{i:02d}" for i in range(1, 8))), ("buyuk", tuple(f"A{i:02d}" for i in range(1, 11))),
                       ("duz2", ("A08", "A09")), ("duz10", tuple(f"A{i:02d}" for i in range(8, 18)))):
        pf[ad] = pv.portfoy_ekle(a, f"F2 {ad}", "ozel", "2026-01-01", aktor=a1)
        for u in uyeler:
            uid = pv.uyelik_ekle(a, pf[ad], p[u], "2026-08-01", aktor=a1, bugun=bugun.date())
            pv.uyelik_karar(a, uid, "onaylandi", a2, bugun=bugun.date())
    with sistem_baglami() as s:
        s.execute(text("UPDATE plants SET archived = true WHERE id = :p"), {"p": p["A06"]})   # üyelik sürerken arşivlendi
    yanit_onbellegi.temizle()
    try:
        yield {"a": a, "b": b, "p": p, "pb": pb, "pf": pf, "bugun": bugun.date(), "gecen_ay": donem.strftime("%Y-%m")}
    finally:
        yanit_onbellegi.temizle()
        with bakim_baglami() as s:
            for t in (a, b):
                for tablo in SIL:
                    if s.execute(text("SELECT to_regclass(:n) IS NOT NULL"), {"n": tablo}).scalar():
                        s.execute(text(f"DELETE FROM {tablo} WHERE tenant_id = :t"), {"t": t})
                s.execute(text("DELETE FROM tenants WHERE id = :t"), {"t": t})


class _Sayac:
    """Motor üstünde SQL sayacı (oturum kurulum ifadeleri ayrı sayılır)."""

    def __enter__(self):
        self.n = 0; self.oturum = 0; self.ifade = Counter()

        def _say(conn, cur, st, par, ctx, many):
            st1 = " ".join(st.split())
            self.n += 1; self.ifade[("TOPLU " + st1.split("CROSS JOIN LATERAL (", 1)[1][:100]) if "pvq_toplu_kimlik" in st1 else st1[:70]] += 1
            if st.startswith("SET LOCAL ROLE"):
                self.oturum += 1
        self._say = _say
        event.listen(engine, "after_cursor_execute", _say)
        return self

    def __exit__(self, *a):
        event.remove(engine, "after_cursor_execute", self._say)


def _zamansiz(o):
    if isinstance(o, dict):
        return {k: _zamansiz(v) for k, v in o.items() if k != "hesap_zamani"}
    if isinstance(o, list):
        return [_zamansiz(x) for x in o]
    return o


def _eski_yol(monkeypatch, f):
    """Yamadan önceki davranış: toplu sorgu kapalı — her okuyan kendi tek santral sorgusunu çalıştırır."""
    with monkeypatch.context() as m:
        m.setenv("PVQ_TOPLU_SORGU", "0")
        return f()


def _ayni(yeni, eski):
    assert _zamansiz(yeni) == _zamansiz(eski)
    assert json.dumps(_zamansiz(yeni), sort_keys=True, default=str, ensure_ascii=False) == json.dumps(_zamansiz(eski), sort_keys=True, default=str, ensure_ascii=False)


# ---------------------------------------------------------------------------------------------------------------------
# 1) çıktı eşdeğerliği
# ---------------------------------------------------------------------------------------------------------------------
def test_genel_ciktisi_eski_yolla_alan_alan_ayni_karisik_portfoy(kurgu, monkeypatch):
    a, pf, bugun = kurgu["a"], kurgu["pf"]["buyuk"], kurgu["bugun"]
    yeni = pa.genel(a, pf, None, "nakit", bugun)
    eski = _eski_yol(monkeypatch, lambda: pa.genel(a, pf, None, "nakit", bugun))
    _ayni(yeni, eski)
    # kurgu gerçekten hesaplanıyor (boş karşılaştırma değil) ve karışık durumlar yanıtta görünüyor
    assert yeni["durum"] == "ok" and yeni["finans_durumu"] == "ok" and yeni["sapma_durumu"] == "ok"
    satir = {x["ad"]: x for x in yeni["santraller"]}
    assert list(satir) == [f"F2 A{i:02d}" for i in range(1, 11)] == [x["ad"] for x in eski["santraller"]], "santral sırası korunur"
    assert yeni["kpi"]["santral"] == 10 and satir["F2 A01"]["tek_basina_tl"] is not None and satir["F2 A08"]["gerceklesen_mwh"] is not None
    assert satir["F2 A04"]["gerceklesen_mwh"] is None or satir["F2 A04"]["olculen_saat"] in (0, None), "ölçümsüz santral sıfırla doldurulmaz"
    assert satir["F2 A06"]["net_tl"] is None and satir["F2 A06"]["rejim"] is None, "arşivli üye hesaplanmaz"
    assert satir["F2 A05"]["segment"] == "lisanssiz_dagitim"
    assert len(yeni["gunluk"]) > 0 and yeni["kpi"]["yarin"] is not None
    assert io_.SAYAC["toplu:hata"] == 0, "toplu okuma sessizce eski yola düşmemeli"


@pytest.mark.parametrize("gorunum,parca,donem", [("performans", None, None), ("nakit", "hafif", None), ("nakit", "ek", None), ("nakit", None, "gecen_ay"),
                                                ("performans", "hafif", "gecen_ay")])
def test_genel_butun_gorunum_parca_ve_donemlerde_ayni(kurgu, monkeypatch, gorunum, parca, donem):
    a, pf, bugun = kurgu["a"], kurgu["pf"]["buyuk"], kurgu["bugun"]
    kod = kurgu["gecen_ay"] if donem == "gecen_ay" else None
    yeni = pa.genel(a, pf, kod, gorunum, bugun, parca=parca)
    eski = _eski_yol(monkeypatch, lambda: pa.genel(a, pf, kod, gorunum, bugun, parca=parca))
    _ayni(yeni, eski)
    assert yeni["durum"] == "ok" and (parca == "ek" or len(yeni["santraller"]) == 10)


def test_on_hesap_ve_kural_alanlari_ayni(kurgu, monkeypatch):
    """2027 K-1: dönem 1 Ocak 2027 sonrasına uzanıyorsa (bugün 2027'de varsayılır) ön hesap durumu, etiket ve kural alanları iki yolda aynı."""
    a, pf = kurgu["a"], kurgu["pf"]["kucuk"]
    for bugun, kod in ((dt.date(2027, 1, 3), "2027-01"), (kurgu["bugun"], None)):
        yeni = pa.genel(a, pf, kod, "nakit", bugun)
        eski = _eski_yol(monkeypatch, lambda bugun=bugun, kod=kod: pa.genel(a, pf, kod, "nakit", bugun))
        _ayni(yeni, eski)
        for alan in ("on_hesap", "kural_durumu", "belirsiz_gerekce"):
            assert alan in yeni and yeni[alan] == eski[alan]
        assert (yeni["finans"] or {}).get("on_hesap") == (eski["finans"] or {}).get("on_hesap")
        assert yeni["kpi"]["dengesizlik"] == eski["kpi"]["dengesizlik"]
    assert pa.genel(a, pf, "2027-01", "nakit", dt.date(2027, 1, 3))["kural_durumu"] == "belirsiz_2027"


def test_dsg_portfoyunde_de_ayni(kurgu, monkeypatch):
    """DSG türü portföy: netleşme perspektifleri de aynı okumaları kullanır; çıktı iki yolda aynı."""
    a, p, bugun = kurgu["a"], kurgu["p"], kurgu["bugun"]
    with sistem_baglami() as s:
        kul = [str(r[0]) for r in s.execute(text("SELECT id FROM users WHERE tenant_id = :t ORDER BY email"), {"t": a})]
    a1, a2 = {"sub": kul[0], "role": "admin"}, {"sub": kul[1], "role": "admin"}
    try:
        pf = pv.portfoy_ekle(a, "F2 dsg", "dsg", "2026-01-01", dsg={"dsg_kodu": f"D-F2-{a[:6]}"}, aktor=a1)
        for u in ("A18", "A19", "A20"):   # düz portföylerin (duz2 / duz10) üyesi OLMAYAN santraller: DSG üyeliği o portföylerin okuma türlerini değiştirmesin
            uid = pv.uyelik_ekle(a, pf, p[u], "2026-08-01", aktor=a1, bugun=bugun)
            pv.uyelik_karar(a, uid, "onaylandi", a2, bugun=bugun)
    except Exception as ex:   # noqa: BLE001 — DSG üyelik ön koşulları bu kurguda sağlanamıyorsa test atlanır (uydurma geçiş yok)
        pytest.skip(f"DSG portföyü kurulamadı: {type(ex).__name__}: {ex}")
    yeni = pa.genel(a, pf, kurgu["gecen_ay"], "nakit", bugun)
    eski = _eski_yol(monkeypatch, lambda: pa.genel(a, pf, kurgu["gecen_ay"], "nakit", bugun))
    _ayni(yeni, eski)
    assert yeni["durum"] == "ok" and yeni["portfoy"]["tur"] == "dsg" and len(yeni["santraller"]) == 3


# ---------------------------------------------------------------------------------------------------------------------
# 2) N+1 geri dönüş bekçisi
# ---------------------------------------------------------------------------------------------------------------------
def _say(f):
    with _Sayac() as c:
        r = f()
    return c, r


def test_sorgu_adedi_santral_sayisindan_bagimsiz(kurgu, monkeypatch):
    """Üye sayısı 2 → 10 (aynı türden santraller): yeni yolda sorgu ve oturum adedi AYNI kalır; eski yolda santral başına onlarca sorgu artar
    (ölçülen kusur). Karışık portföye düz santral eklemek de sorgu eklemez (7 → 10)."""
    a, bugun, pf = kurgu["a"], kurgu["bugun"], kurgu["pf"]
    for ad in ("duz2", "duz10", "karisik7", "buyuk"):
        pa.genel(a, pf[ad], None, "nakit", bugun)   # ısınma: süreç geneli ilk okumalar (şema keşfi vb.) sayıma girmesin
    y2, r2 = _say(lambda: pa.genel(a, pf["duz2"], None, "nakit", bugun))
    y10, r10 = _say(lambda: pa.genel(a, pf["duz10"], None, "nakit", bugun))
    e2, o2 = _say(lambda: _eski_yol(monkeypatch, lambda: pa.genel(a, pf["duz2"], None, "nakit", bugun)))
    e10, o10 = _say(lambda: _eski_yol(monkeypatch, lambda: pa.genel(a, pf["duz10"], None, "nakit", bugun)))
    _ayni(r2, o2); _ayni(r10, o10)
    assert (len(r2["santraller"]), len(r10["santraller"])) == (2, 10)
    assert y10.n == y2.n, f"sorgu adedi santral sayısıyla büyüyor: 2 santral {y2.n}, 10 santral {y10.n}; artanlar {(y10.ifade - y2.ifade).most_common(12)}"
    assert y10.oturum == y2.oturum, (y2.oturum, y10.oturum)
    assert y10.ifade == y2.ifade, "ifade kümesi de aynı: santral eklemek yeni sorgu türü doğurmaz"
    assert e10.n - e2.n >= 30 * 8, f"eski yol artık N+1 değil mi? 2 santral {e2.n}, 10 santral {e10.n}"
    assert y10.n * 3 < e10.n, (y10.n, e10.n)
    # karışık portföy (olay, bildirim, müşteri KGÜP'ü, saatlik detay, sayaç girdisi, ölçümsüz, tahminsiz, arşivli, iç bantlı) + üç düz santral
    y7, _ = _say(lambda: pa.genel(a, pf["karisik7"], None, "nakit", bugun))
    yb, _ = _say(lambda: pa.genel(a, pf["buyuk"], None, "nakit", bugun))
    assert yb.n == y7.n and yb.oturum == y7.oturum, f"7 karışık {y7.n}, 10 (7 karışık + 3 düz) {yb.n}; artanlar {(yb.ifade - y7.ifade).most_common(12)}"
    for s in (y2, y10, e2, e10, y7, yb):
        assert not any(k.upper().startswith(("INSERT", "UPDATE", "DELETE")) for k in s.ifade), "Genel bakış salt okumadır"
    assert io_.SAYAC["toplu:hata"] == 0


# ---------------------------------------------------------------------------------------------------------------------
# 3) okuyucu düzeyi: toplu sonuç = tek santral sorgusu (tür ve boş durum dâhil), RLS, güvenlik ağı
# ---------------------------------------------------------------------------------------------------------------------
def _pencere(gun: int = 20):
    bit = pd.Timestamp.now(tz=TZ).normalize()
    return (bit - pd.Timedelta(days=gun)).tz_convert("UTC").to_pydatetime(), (bit + pd.Timedelta(days=1)).tz_convert("UTC").to_pydatetime()


def test_cerceve_okuyuculari_tek_santral_okumasiyla_birebir(kurgu):
    """Toplu çerçeve, `pd.read_sql`in tek santral için verdiğiyle aynı: değerler, sütun türleri, dizin. Bir santralın bütünüyle NULL sütunu (iç bant),
    başka santralın dolu sütunundan tür devralmaz; hiç satırı olmayan santral aynı boş çerçeveyi verir."""
    a, p = kurgu["a"], kurgu["p"]
    bas, bit = _pencere()
    idler = [p[k] for k in ("A01", "A03", "A04", "A05", "A07")]

    def _tek(f):
        return f()

    def _karsilastir(ad, f):
        tek = {i: _tek(lambda i=i: f(i)) for i in idler}                        # kapsam yok → eski yol
        with io_.toplu_kapsam(a, idler):
            toplu = {i: f(i) for i in idler}
        for i in idler:
            t, y = tek[i], toplu[i]
            for parca_t, parca_y in zip(t if isinstance(t, tuple) else (t,), y if isinstance(y, tuple) else (y,), strict=True):
                if isinstance(parca_t, pd.Series):
                    pd.testing.assert_series_equal(parca_y, parca_t, check_dtype=True, check_index_type=True, obj=f"{ad}:{i[:6]}")
                else:
                    pd.testing.assert_frame_equal(parca_y, parca_t, check_dtype=True, check_index_type=True, check_column_type=True, obj=f"{ad}:{i[:6]}")

    oku0 = io_.SAYAC["toplu:oku"]
    _karsilastir("tahmin_oku", lambda i: bd.tahmin_oku.__wrapped__(a, i, bas, bit))
    _karsilastir("gecmis_olcum_oku", lambda i: bd.gecmis_olcum_oku(a, i, bas, bit, geriye_gun=30))
    _karsilastir("sayac_oku", lambda i: sayac_service.sayac_oku(a, i, bas, bit))
    _karsilastir("scada_oku", lambda i: sayac_service.scada_oku(a, i, bas, bit))
    _karsilastir("program_ham", lambda i: ds._program_ham(a, i, 30))
    _karsilastir("saat_durumlari", lambda i: ou.saat_durumlari(a, {"id": i, "tz": TZ, "capacity_kwp": 1000.0, "params_json": {}}, bas, bit, ayir=False)[0])
    assert io_.SAYAC["toplu:oku"] - oku0 >= 7 and io_.SAYAC["toplu:hata"] == 0
    # iç bant: A07'de dolu, ötekilerde bütünüyle NULL — tür santral başına belirlenir
    with io_.toplu_kapsam(a, idler):
        dolu, bos = bd.tahmin_oku.__wrapped__(a, p["A07"], bas, bit)[0], bd.tahmin_oku.__wrapped__(a, p["A01"], bas, bit)[0]
    assert dolu["p25_kw"].notna().all() and bos["p25_kw"].isna().all() and len(dolu) > 0 and len(bos) > 0


def test_satir_okuyuculari_tek_santral_okumasiyla_birebir(kurgu):
    a, p, donem = kurgu["a"], kurgu["p"], dt.date.fromisoformat(kurgu["gecen_ay"] + "-01")
    bas, bit = _pencere(40)
    idler = [p[k] for k in ("A01", "A02", "A03", "A04", "A08")]
    plant = {i: {"id": i, "tz": TZ, "capacity_kwp": 1000.0, "params_json": {}} for i in idler}
    izgara = pd.date_range(bas, bit, freq="h", inclusive="left")
    okuyucu = {
        "olay.aralik": lambda i: olay_service.aralik.__wrapped__(a, i, bas, bit),
        "olay.aralik(tur)": lambda i: olay_service.aralik.__wrapped__(a, i, bas, bit, ("ariza",)),
        "olay.ariza_sayisi": lambda i: olay_service.ariza_sayisi.__wrapped__(a, i, donem),
        "ds.bildirilen": lambda i: [tuple(r) for r in ds._bildirilen_satirlari(a, i, 45)],
        "mutabakat.bildirim": lambda i: mut.bildirim.__wrapped__(a, i, donem),
        "saatlik_detay.oku": lambda i: (lambda df, kul: (df.to_json(date_format="iso"), [(str(c), str(t)) for c, t in df.dtypes.items()], kul))(*sdet.oku(a, i, donem)),
        "fe.son_olcum_zamani": lambda i: fe.son_olcum_zamani(a, i),
        "fe.olcum_kunyesi": lambda i: fe._olcum_kunyesi(a, i, izgara),
        "fe.olcum_kunyesi(sayac)": lambda i: fe._olcum_kunyesi(a, i, izgara, "sayac"),
        "fe.son": lambda i: fe.son(a, i, kurgu["gecen_ay"], plant=plant[i]),
    }
    for ad, f in okuyucu.items():
        tek = {i: f(i) for i in idler}
        with io_.toplu_kapsam(a, idler):
            toplu = {i: f(i) for i in idler}
        assert toplu == tek, ad
    # kurgu boş değil: her seyrek tablonun dolu olduğu santral gerçekten satır döndürüyor
    assert len(olay_service.aralik.__wrapped__(a, p["A01"], bas, bit)) == 2 and mut.bildirim.__wrapped__(a, p["A02"], donem)["kalemler"][0]["kod"] == "edt"
    assert len(ds._bildirilen_satirlari(a, p["A02"], 45)) == 3 and len(sdet.oku(a, p["A02"], donem)[0]) > 0
    assert fe._olcum_kunyesi(a, p["A03"], izgara, "sayac")["sayac"]["saat"] > 0 and fe.son_olcum_zamani(a, p["A04"]) is None
    assert io_.SAYAC["toplu:hata"] == 0


def test_baska_kiracinin_santrali_toplu_okumada_gorunmez(kurgu):
    """RLS: A'nın toplu kümesine B'nin santral kimliği karışsa bile (yanlış bildirim) B'nin satırı okunmaz; A'nın kümesi B'nin isteğinde kullanılmaz."""
    a, b, pa1, pb = kurgu["a"], kurgu["b"], kurgu["p"]["A01"], kurgu["pb"]
    bas, bit = _pencere()
    with tenant_baglami(b) as s:
        assert s.execute(text("SELECT count(*) FROM forecast_values WHERE plant_id = :p"), {"p": pb}).scalar() > 0   # B'nin verisi var
    with io_.toplu_kapsam(a, [pa1, pb]):
        kendi, _ = bd.tahmin_oku.__wrapped__(a, pa1, bas, bit)
        yabanci, kosu = bd.tahmin_oku.__wrapped__(a, pb, bas, bit)
        assert len(kendi) > 0 and len(yabanci) == 0 and len(kosu) == 0, "başka kuruluşun tahmini A bağlamında görünmemeli"
        assert fe.son_olcum_zamani(a, pb) is None and bd.gecmis_olcum_oku(a, pb, bas, bit, geriye_gun=5).empty
        assert olay_service.aralik.__wrapped__(a, pb, bas, bit) == []
        # aynı kapsam açıkken B kendi isteğini yaparsa A'nın toplu kümesi kullanılmaz: B kendi bağlamında kendi satırını görür
        oku0 = io_.SAYAC["toplu.tahmin_oku.deger:isabet"]
        b_kendi, _ = bd.tahmin_oku.__wrapped__(b, pb, bas, bit)
        assert len(b_kendi) > 0 and io_.SAYAC["toplu.tahmin_oku.deger:isabet"] == oku0
    tek, _ = bd.tahmin_oku.__wrapped__(a, pb, bas, bit)
    assert len(tek) == 0   # eski yol da aynı: RLS


def test_kapatma_anahtari_tek_santral_ve_hata_guvenlik_agi(kurgu, monkeypatch):
    a, p = kurgu["a"], kurgu["p"]
    bas, bit = _pencere()
    beklenen = bd.tahmin_oku.__wrapped__(a, p["A01"], bas, bit)[0]
    # tek santral: toplu kapsam açılmaz
    with io_.kapsam():
        assert io_.toplu_bildir(a, [p["A01"]]) is False and not io_.toplu_etkin(a, p["A01"])
    # kapatma anahtarı
    with monkeypatch.context() as m:
        m.setenv("PVQ_TOPLU_SORGU", "0")
        with io_.kapsam():
            assert io_.toplu_bildir(a, [p["A01"], p["A02"]]) is False
    # kapsam dışında bildirim etkisiz; kapsam kapanınca toplu küme de biter
    assert io_.toplu_bildir(a, [p["A01"], p["A02"]]) is False
    with io_.toplu_kapsam(a, [p["A01"], p["A02"]]):
        assert io_.toplu_etkin(a, p["A01"]) and not io_.toplu_etkin(a, p["A08"]) and not io_.toplu_etkin(kurgu["b"], p["A01"])
    assert not io_.toplu_etkin(a, p["A01"])
    # toplu ifade hata verirse okuyan eski yoldan AYNI sonucu verir; hata sayılır ve o anahtar yeniden denenmez
    hata0, cagri = io_.SAYAC["toplu:hata"], Counter()

    def _patla(*x, **k):
        cagri["n"] += 1
        raise RuntimeError("sentetik toplu sorgu hatası")
    monkeypatch.setattr(io_, "_toplu_yukle", _patla)
    with io_.toplu_kapsam(a, [p["A01"], p["A02"]]):
        d1 = bd.tahmin_oku.__wrapped__(a, p["A01"], bas, bit)[0]
        d2 = bd.tahmin_oku.__wrapped__(a, p["A02"], bas, bit)[0]
    pd.testing.assert_frame_equal(d1, beklenen)
    assert len(d2) > 0 and cagri["n"] == 1 and io_.SAYAC["toplu:hata"] == hata0 + 1


# ---------------------------------------------------------------------------------------------------------------------
# 3b) F2_05: satır sırası varsayımı yok — kimlikler akışta dönüşümlü gelse de toplu okuma eski yola düşmez; düşerse sessiz kalmaz
# ---------------------------------------------------------------------------------------------------------------------
def _obek_sayisi(kimlikler) -> int:
    """Ardışık aynı kimlik öbeklerinin adedi: bitişik akışta kimlik adedine eşittir, dönüşümlü akışta ondan büyüktür."""
    return sum(1 for i, k in enumerate(kimlikler) if i == 0 or k != kimlikler[i - 1])


def _run_id_sirali(df: pd.DataFrame) -> pd.DataFrame:
    return df.sort_values("run_id", key=lambda x: x.astype(str)).reset_index(drop=True)


def _toplu_dusmeden_ayni(kurgu, monkeypatch) -> tuple[int, int, int]:
    """Ortak hüküm: düz portföylerde (2 ve 10 santral) Genel bakış toplu okumadan DÜŞMEDEN hesaplanır — hata sayacı artmaz, sorgu adedi santral
    sayısından bağımsızdır (10 santral = 2 santral) ve sonuç eski yolla alan alan aynıdır. Döner: (2 santral, 10 santral, eski yol 10 santral)."""
    a, bugun, pf = kurgu["a"], kurgu["bugun"], kurgu["pf"]
    for ad in ("duz2", "duz10"):
        pa.genel(a, pf[ad], None, "nakit", bugun)   # ısınma
    hata0 = io_.SAYAC["toplu:hata"]
    y2, _ = _say(lambda: pa.genel(a, pf["duz2"], None, "nakit", bugun))
    y10, r10 = _say(lambda: pa.genel(a, pf["duz10"], None, "nakit", bugun))
    e10, o10 = _say(lambda: _eski_yol(monkeypatch, lambda: pa.genel(a, pf["duz10"], None, "nakit", bugun)))
    assert io_.SAYAC["toplu:hata"] == hata0, f"toplu okuma sessizce eski yola düştü ({io_.SAYAC['toplu:hata'] - hata0} kez); sorgu adedi 2 santral {y2.n}, 10 santral {y10.n}"
    assert y10.n == y2.n, f"sorgu adedi santral sayısıyla büyüyor: 2 santral {y2.n}, 10 santral {y10.n}; artanlar {(y10.ifade - y2.ifade).most_common(6)}"
    assert y10.n * 3 < e10.n, (y10.n, e10.n)
    _ayni(r10, o10)
    return y2.n, y10.n, e10.n


def test_donusumlu_akis_toplu_okumayi_dusurmez(kurgu, monkeypatch):
    """Plandan bağımsız kanıt: koşu künyesi sorgusunun toplu ifadesi satırları GECE GECE (run_at, sonra santral) döndürür; yani kimlikler akışta
    dönüşümlü gelir — PostgreSQL'in LATERAL'i düz birleştirmeye çevirip Hash Join + sıralı tarama seçtiğinde, satırları gece gece yazılmış tabloda
    olan şey. Okuyucu satırları kimliğe göre gruplar: hata yok, içerik tek santral okumasıyla aynı, sorgu adedi santral sayısından bağımsız."""
    a, p = kurgu["a"], kurgu["p"]
    bas, bit = _pencere()
    idler = [p[f"A{i:02d}"] for i in range(8, 18)]   # «duz10» portföyünün santralları
    asil = io_._toplu_ifade

    def donusumlu(sql, sutun, tur):
        ifade = asil(sql, sutun, tur)
        return ifade + " ORDER BY q.run_at, 1" if sql == bd._TAHMIN_KOSU_SQL else ifade
    monkeypatch.setattr(io_, "_toplu_ifade", donusumlu)
    with tenant_baglami(a) as s:   # koşul gerçekten kuruldu mu: akıştaki kimlik öbeği kimlik adedinden çok
        akis = [r[0] for r in s.execute(text(donusumlu(bd._TAHMIN_KOSU_SQL, "p", "uuid")), {"a": bas, "b": bit, "pvq_toplu_idler": idler})]
    assert len(set(akis)) == 10 and _obek_sayisi(akis) > 10 * 5, (len(akis), _obek_sayisi(akis))
    tek = {i: bd.tahmin_oku.__wrapped__(a, i, bas, bit) for i in idler}                      # kapsam yok → tek santral sorgusu
    hata0, isabet0 = io_.SAYAC["toplu:hata"], io_.SAYAC["toplu.tahmin_oku.kosu:isabet"]
    with io_.toplu_kapsam(a, idler):
        toplu = {i: bd.tahmin_oku.__wrapped__(a, i, bas, bit) for i in idler}
    assert io_.SAYAC["toplu:hata"] == hata0, "dönüşümlü akışta toplu okuma eski yola düştü"
    assert io_.SAYAC["toplu.tahmin_oku.kosu:isabet"] == isabet0 + 10
    for i in idler:
        pd.testing.assert_frame_equal(toplu[i][0], tek[i][0], check_dtype=True, check_index_type=True, check_column_type=True, obj=f"deger:{i[:6]}")
        # koşu künyesi sorgusunda ORDER BY yoktur: satır sırası iki yolda da tanımsızdır (tüketicileri sıraya bakmaz) → içerik sıradan bağımsız kıyaslanır
        pd.testing.assert_frame_equal(_run_id_sirali(toplu[i][1]), _run_id_sirali(tek[i][1]), check_dtype=True, check_column_type=True, obj=f"kosu:{i[:6]}")
        assert len(tek[i][1]) > 0
    _toplu_dusmeden_ayni(kurgu, monkeypatch)


def test_gece_gece_yazilmis_tabloda_toplu_okuma_dusmez(kurgu, monkeypatch):
    """Hatanın görüldüğü koşul: `forecast_runs` satırları canlıdaki doğal sırayla (her gece, her santral için bir koşu → santraller tabloda
    dönüşümlü) durur ve istatistik günceldir. Planlayıcı bu durumda Hash Join + sıralı tarama seçebiliyor (25.12.2026 ölçümü: sorgu adedi 120
    yerine 240–294); hangi planı seçerse seçsin toplu okuma düşmemeli. Değerler değişmez: her satır bakım bağlamında kendisiyle yeniden
    yazılır (`model = model`), yalnız tablodaki yeri değişir."""
    a = kurgu["a"]
    with bakim_baglami() as s:
        for k in [r[0] for r in s.execute(text("SELECT id FROM forecast_runs WHERE tenant_id = :t ORDER BY run_at, plant_id"), {"t": a})]:
            s.execute(text("UPDATE forecast_runs SET model = model WHERE id = :i"), {"i": k})
    sahip = create_engine(os.environ.get("PVQ_BAKIM_DB_URL") or engine.url, isolation_level="AUTOCOMMIT")   # VACUUM işlem içinde çalışmaz; tablo sahibi ister
    try:
        with sahip.connect() as c:
            c.execute(text("VACUUM ANALYZE forecast_runs"))
            fiziksel = [str(r[0]) for r in c.execute(text("SELECT plant_id FROM forecast_runs WHERE tenant_id = :t ORDER BY ctid"), {"t": a})]
    finally:
        sahip.dispose()
    assert _obek_sayisi(fiziksel) > len(set(fiziksel)) * 5, "kurgu tabloyu dönüşümlü yazamadı"
    _toplu_dusmeden_ayni(kurgu, monkeypatch)


def test_toplu_okuma_hatasi_gunluge_yazilir(kurgu, monkeypatch, caplog):
    """Toplu okuma hata verirse hesap eski yoldan sürer (sonuç aynı) ama artık SESSİZ değildir: okuyucunun adı ve hatanın kendisiyle bir uyarı
    yazılır; aynı istekte aynı okuma için yinelenmez."""
    a, p = kurgu["a"], kurgu["p"]
    bas, bit = _pencere()

    def _patla(*x, **k):
        raise RuntimeError("sentetik toplu sorgu hatası")
    monkeypatch.setattr(io_, "_toplu_yukle", _patla)
    with caplog.at_level(logging.WARNING, logger=io_.__name__), io_.toplu_kapsam(a, [p["A01"], p["A02"]]):
        d1 = bd.tahmin_oku.__wrapped__(a, p["A01"], bas, bit)[0]
        d2 = bd.tahmin_oku.__wrapped__(a, p["A02"], bas, bit)[0]
    assert len(d1) > 0 and len(d2) > 0
    uyari = [r.getMessage() for r in caplog.records if r.name == io_.__name__ and r.levelno == logging.WARNING]
    assert len(uyari) == 1, uyari
    assert "tahmin_oku.deger" in uyari[0] and "RuntimeError" in uyari[0] and "sentetik toplu sorgu hatası" in uyari[0] and "2 kimlik" in uyari[0]


# ---------------------------------------------------------------------------------------------------------------------
# 4) saf: toplu ifade kurulumu ve satır nesnesi (veritabanı gerekmez)
# ---------------------------------------------------------------------------------------------------------------------
def test_toplu_ifade_yalniz_kimlik_parametresini_degistirir():
    sql = "SELECT a::text, :prm, :p50 FROM t WHERE plant_id = CAST(:p AS uuid) AND x=:p AND ts >= :pa ORDER BY ts"
    ifade = io_._toplu_ifade(sql, "p", "uuid")
    assert ifade.startswith("SELECT CAST(pl.id AS text) AS pvq_toplu_kimlik, q.* FROM unnest(CAST(:pvq_toplu_idler AS uuid[])) AS pl(id) CROSS JOIN LATERAL (")
    assert "CAST(pl.id AS uuid) AND x=pl.id" in ifade and ":prm" in ifade and ":p50" in ifade and ":pa" in ifade and "a::text" in ifade
    with pytest.raises(ValueError):
        io_._toplu_ifade("SELECT 1 FROM t WHERE y = :y", "p", "uuid")


def test_kimlige_gore_gruplama_sira_varsaymaz():
    """F2_05: gruplama akışın sırasına bakmaz; kimlik içi sıra geliş sırasıdır. Büyük akışta tampon dolunca tamamlanan kimlikler kurulup bırakılır
    (bellek sınırlı kalır); bırakılmış bir kimlik yeniden gelirse sessizce eksik sonuç üretilmez, hata verilir (çağıran eski yola düşer)."""
    bitisik = [("a", 1), ("a", 2), ("b", 3), ("c", 4), ("c", 5)]
    donusumlu = [("a", 1), ("b", 3), ("c", 4), ("a", 2), ("c", 5)]
    for akis in (bitisik, donusumlu):
        out = io_._kimlige_gore_grupla(iter(akis), list, tampon=100)
        assert out == {"a": [1, 2], "b": [3], "c": [4, 5]} and list(out) == ["a", "b", "c"], "kimlik sırası = ilk görülme sırası"
    assert io_._kimlige_gore_grupla(iter([]), list, tampon=100) == {}
    kurulan: list[int] = []

    def kur(satirlar):
        kurulan.append(len(satirlar))
        return list(satirlar)
    buyuk = [(k, i) for k in "abcd" for i in range(5)]
    assert io_._kimlige_gore_grupla(iter(buyuk), kur, tampon=7) == {k: list(range(5)) for k in "abcd"} and kurulan == [5, 5, 5, 5]
    with pytest.raises(RuntimeError, match="bitişik değil"):
        io_._kimlige_gore_grupla(iter(buyuk + [("a", 99)]), list, tampon=7)
    assert io_.TOPLU_TAMPON_SATIR >= 10 * io_.TOPLU_AKIS_SATIR


def test_duvar_saati_bu_dosyada_sabit(_sabit_saat):
    """F2_04 bekçisi: sabitleme kalkarsa (ya da başka bir an döndürürse) testler yeniden saate bağlanır; bunu sessiz kararsızlık yerine bu test söyler."""
    from pvquant.ext.turkiye import kgup as kg
    assert pd.Timestamp.now(tz="UTC") == _sabit_saat == pd.Timestamp.now(tz=TZ)
    assert pd.Timestamp.now(tz=TZ).strftime("%H:%M:%S") == f"{SABIT_SAAT:02d}:00:00" and pd.Timestamp.now().tzinfo is None
    d1, d2 = kg.teslim_durumu(), kg.teslim_durumu()
    assert d1 == d2 and d1["durum"] == "erken" and d1["dakika_kaldi"] == 210, "geri sayım iki çağrıda aynı: 12:00 → 15:30"


def test_satir_nesnesi_row_gibi_okunur():
    sinif = type("Satir", (io_._Satir,), {"__slots__": (), "_alanlar": ("teslim_gunu", "dosya", "yas")})
    r = sinif((dt.date(2026, 12, 1), b"x", 3))
    assert r.yas == 3 and r[0] == dt.date(2026, 12, 1) and tuple(r) == (dt.date(2026, 12, 1), b"x", 3)
    assert r._mapping == {"teslim_gunu": dt.date(2026, 12, 1), "dosya": b"x", "yas": 3} and dict(r._mapping)["dosya"] == b"x"
    with pytest.raises(AttributeError):
        _ = r.olmayan
