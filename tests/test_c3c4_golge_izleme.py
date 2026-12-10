"""C3+C4 (01.12.2026): gölge pilotu hazırlığı (ayar şablonu, fail-closed kontrol listesi, haftalık kanıt özeti/işi, sağlık satırı) ve Mod C
işletme izlemesi (servis modu, artefakt yaşı, bozulma, kapsama, geri düşüş, yürütme hatası, devre kesici → hizmet_uyari aynı kanal, çift uyarı yok).
DB'siz; gölge ve Mod C KAPALI kalır (hiçbir test ayar açmaz)."""
from __future__ import annotations

import datetime as dt
from contextlib import contextmanager
from types import SimpleNamespace

from pvquant.services import golge_service as gs
from pvquant.services import hizmet_uyari_service as h
from pvquant.services import mod_c_izleme_service as iz
from pvquant.services import sistem_service as ss
from pvquant.services.durum_sozlugu import Durum

SIMDI = dt.datetime(2026, 12, 8, 6, 45, tzinfo=dt.timezone.utc)
P1, P2 = "11111111-1111-4111-8111-111111111111", "22222222-2222-4222-8222-222222222222"


def _ayar(**k):
    d = {"golge_etkin": "kapali", "golge_santraller": "", "golge_modlar": "A,B", "mod_c_golge": "kapali", "mod_c_musteri": "kapali", "golge_ardisik_hata_sinir": 3}
    d.update(k)
    return SimpleNamespace(**d)


# ───────────────────────────────────────────── C3
def test_golge_ayar_sablonu_ve_hazirlik_kontrolu():
    sab = gs.golge_ayar_sablonu([P1, P2])
    assert sab["PVQ_GOLGE_ETKIN"] == "acik" and sab["PVQ_GOLGE_MODLAR"] == "A,B" and sab["PVQ_MOD_C_GOLGE"] == "kapali" and P1 in sab["PVQ_GOLGE_SANTRALLER"]
    assert "mod_c_musteri" in sab["not"]
    k0 = gs.golge_hazirlik_kontrolu(_ayar(), [P1, P2])
    assert not k0["hazir"] and any("golge_etkin kapalı" in s for s in k0["sorunlar"]) and any("boş" in s for s in k0["sorunlar"])
    k1 = gs.golge_hazirlik_kontrolu(_ayar(golge_etkin="acik", golge_santraller=f"{P1},{P2}"), [P1, P2])
    assert k1["hazir"] and k1["ozet"] == {"etkin": True, "santral": 2, "modlar": ["A", "B"], "hata_sinir": 3, "mod_c_golge": False}
    k2 = gs.golge_hazirlik_kontrolu(_ayar(golge_etkin="acik", golge_santraller=f"{P1},deadbeef-0000-4000-8000-000000000000", golge_modlar="A,B,C"), [P1])
    assert not k2["hazir"] and any("bilinmeyen santral" in s for s in k2["sorunlar"]) and any("mod_c_golge kapalı" in s for s in k2["sorunlar"])
    k3 = gs.golge_hazirlik_kontrolu(_ayar(golge_etkin="acik", golge_santraller=P1, golge_modlar="A,B,C", mod_c_golge="acik"), [P1])
    assert not k3["hazir"] and any("onaylı artefakt sha16 yok" in s for s in k3["sorunlar"])
    assert gs.golge_hazirlik_kontrolu(_ayar(golge_etkin="acik", golge_santraller=P1, golge_modlar="A,B,C", mod_c_golge="acik"), [P1], onayli_sha16=frozenset({"abc"}))["hazir"]
    k4 = gs.golge_hazirlik_kontrolu(_ayar(golge_etkin="acik", golge_santraller=P1, mod_c_musteri="acik"), [P1])
    assert not k4["hazir"] and any("mod_c_musteri açık" in s for s in k4["sorunlar"])
    assert not gs.golge_hazirlik_kontrolu(_ayar(golge_etkin="acik", golge_santraller=P1), [P1], goc_var=False)["hazir"]


def test_haftalik_golge_ozeti():
    assert gs.haftalik_golge_ozeti([], "a", "b")["durum"] == "atlandi"
    sat = [{"mod": "yayin", "kova": "24-48", "n": 100, "wmape": 22.0, "picp80": 80.0, "sapma_pct": 1.0, "esik": {}},
           {"mod": "golge_A", "kova": "24-48", "n": 100, "wmape": 25.5, "picp80": 78.0, "sapma_pct": 4.0, "esik": {}},
           {"mod": "golge_B", "kova": "24-48", "n": 100, "wmape": 20.0, "picp80": None, "sapma_pct": -1.0, "esik": {}},
           {"mod": "golge_C", "kova": "24-48", "n": 0}, {"mod": "yayin", "kova": "00-24", "n": 100, "wmape": 18.0}]
    o = gs.haftalik_golge_ozeti(sat, "2026-12-01", "2026-12-08")
    assert o["durum"] == "ok" and o["kova"] == "24-48" and o["yayin"]["wmape"] == 22.0
    assert o["golge"]["golge_A"]["fark_pt"] == 3.5 and o["golge"]["golge_B"]["fark_pt"] == -2.0 and "golge_C" not in o["golge"]   # n=0 satır yok
    assert "kabul kararı değil" in o["not"]


def test_haftalik_golge_raporu_isi(monkeypatch):
    import apps.worker.main as w

    class _S:
        def __init__(self, n):
            self.n = n

        def execute(self, sql, params=None):
            o = self

            class R:
                def scalar(self):
                    return o.n
            return R()

    def _b(n):
        @contextmanager
        def b(t):
            yield _S(n)
        return b
    plant = {"id": P1, "tenant_id": "t", "name": "X", "capacity_kwp": 1000.0}
    monkeypatch.setattr(w, "tenant_baglami", _b(0))
    r = w.haftalik_golge_raporu(plant)
    assert r["durum"] == "atlandi" and w._is_durumu(r, str(r)) == "atlandi"
    monkeypatch.setattr(w, "tenant_baglami", _b(14))
    monkeypatch.setattr(w.golge_service, "golge_degerlendir", lambda t, p, a, b: [{"mod": "yayin", "kova": "24-48", "n": 50, "wmape": 20.0},
                                                                                 {"mod": "golge_B", "kova": "24-48", "n": 50, "wmape": 19.0}])
    r2 = w.haftalik_golge_raporu(plant)
    assert r2["durum"] == "ok" and r2["golge"]["golge_B"]["fark_pt"] == -1.0 and "2 satır" in r2["mesaj"] and w._is_durumu(r2, str(r2)) == "ok"


def test_golge_ve_mod_c_sinifla():
    def k(d, neden, **ek):
        return {"durum": d, "neden": neden, **ek}
    assert ss._golge_sinifla({"etkin": False, "santral_sayisi": 0, "modlar": [], "kosu_7g": 0, "son_is": None}, k, Durum)["durum"] == Durum.UYGULANMIYOR
    assert ss._golge_sinifla({"etkin": True, "santral_sayisi": 2, "modlar": ["A", "B"], "kosu_7g": 0, "son_is": None}, k, Durum)["durum"] == Durum.DIKKAT
    assert ss._golge_sinifla({"etkin": True, "santral_sayisi": 2, "modlar": ["A", "B"], "kosu_7g": 28, "son_is": {"status": "ok"}}, k, Durum)["durum"] == Durum.SAGLIKLI
    assert ss._golge_sinifla({"hata": "X"}, k, Durum)["durum"] == Durum.DOGRULANAMADI
    assert ss._mod_c_sinifla({"kosmadi": True}, k, Durum)["durum"] == Durum.DOGRULANAMADI
    assert ss._mod_c_sinifla({"kosmadi": False, "yas_saat": 40.0, "kritik": 0, "dikkat": 0}, k, Durum)["durum"] == Durum.DIKKAT
    assert ss._mod_c_sinifla({"kosmadi": False, "yas_saat": 1.0, "kritik": 1, "dikkat": 0, "uyarilar": [{"metin": "m"}]}, k, Durum)["durum"] == Durum.KRITIK
    assert ss._mod_c_sinifla({"kosmadi": False, "yas_saat": 1.0, "kritik": 0, "dikkat": 2, "uyarilar": [{"metin": "m"}]}, k, Durum)["durum"] == Durum.DIKKAT
    assert ss._mod_c_sinifla({"kosmadi": False, "yas_saat": 1.0, "kritik": 0, "dikkat": 0, "santral_sayisi": 4}, k, Durum)["durum"] == Durum.SAGLIKLI


# ───────────────────────────────────────────── C4
def _skill(pid, mode, gunler, mape, picp80=0.8, picp50=None):
    return [{"plant_id": pid, "date": (SIMDI - dt.timedelta(days=g)).date(), "mode": mode, "mape": mape, "picp80": picp80, "picp50": picp50} for g in gunler]


def test_izleme_hesapla_temiz_ve_uyarilar():
    santraller = [{"id": P1, "name": "A GES", "kalib_mode": "B"}, {"id": P2, "name": "C GES", "kalib_mode": "C"}]
    kosular = [{"plant_id": P1, "mode": "B", "geri_dusus": None, "run_at": SIMDI}] * 10 + \
              [{"plant_id": P2, "mode": "B", "geri_dusus": "mod_c_kapali", "run_at": SIMDI}] * 8
    art = {P2: {"created_at": SIMDI - dt.timedelta(days=100), "onay_durumu": "sampiyon", "sha16": "abc"}}
    skill = _skill(P1, "B", range(1, 8), 20.0) + _skill(P1, "B", range(8, 38), 20.5) + _skill(P2, "B", range(1, 8), 30.0, picp80=0.6) + _skill(P2, "B", range(8, 38), 22.0)
    r = iz.hesapla(SIMDI, santraller, kosular, art, {}, skill, [], {P2: 3}, hata_sinir=3)
    assert r["durum"] == "uyari" and r["santral_sayisi"] == 2
    s1, s2 = r["santraller"]
    assert s1["servis_modlari_7g"] == {"B": 10} and s1["bozulma_pt"] is not None and abs(s1["bozulma_pt"] + 0.5) < 1e-9 and s1["kapsama"]["picp80_durum"] == "hedefte"
    assert s2["artefakt"]["yas_gun"] == 100 and s2["geri_dusus_7g"] == {"mod_c_kapali": 8} and s2["bozulma_pt"] == 8.0
    kodlar = sorted(u["imza"].split("|")[-1] for u in r["uyarilar"])
    assert kodlar == ["artefakt_yasi", "bozulma", "c_servis_edilmiyor", "devre_kesici", "kapsama"]
    assert all(u["imza"].startswith(f"mod_c_izleme|{P2[:8]}|") for u in r["uyarilar"])
    bilgi = [u for u in r["uyarilar"] if u["seviye"] == "bilgi"]
    assert len(bilgi) == 1 and "kalibrasyon C, servis" in bilgi[0]["metin"]
    # temiz santral: hiç uyarı
    r0 = iz.hesapla(SIMDI, santraller[:1], kosular[:10], {}, {}, skill[:37], [], {}, hata_sinir=3)
    assert r0["durum"] == "ok" and r0["uyarilar"] == [] and r0["santraller"][0]["artefakt"] is None and r0["santraller"][0]["kapsama"]["picp50_durum"] == "olculemedi"


def test_izleme_kritik_onaysiz_c_servisi_ve_hatalar():
    santraller = [{"id": P2, "name": "C GES", "kalib_mode": "C"}]
    kosular = [{"plant_id": P2, "mode": "C", "geri_dusus": None, "run_at": SIMDI}] * 3
    r = iz.hesapla(SIMDI, santraller, kosular, {P2: {"created_at": SIMDI, "onay_durumu": "sampiyon", "sha16": "abc"}}, {P2: {"durum": "kapali"}}, [],
                   [{"job": "golge_tahmin", "plant_id": P2, "n": 2}, {"job": "aylik_kalibrasyon", "plant_id": P2, "n": 1}], {}, hata_sinir=3)
    kodlar = {u["imza"].split("|")[-1]: u for u in r["uyarilar"]}
    assert kodlar["c_onaysiz_servis"]["seviye"] == "kritik" and kodlar["hata_golge_tahmin"]["metin"].endswith("2 hata") and "hata_aylik_kalibrasyon" in kodlar
    r2 = iz.hesapla(SIMDI, santraller, kosular, {}, {P2: {"durum": "acik", "artefakt_sha16": "abc"}}, [], [], {}, hata_sinir=3)
    assert "c_onaysiz_servis" not in {u["imza"].split("|")[-1] for u in r2["uyarilar"]}
    assert iz.ARTEFAKT_YAS_UYARI_GUN == ss.KALIBRASYON_YAS_UYARI_GUN == 90 and iz.BOZULMA_PT == gs.GOLGE_ESIKLER["sapma_tavan"]


class _Oturum:
    """hizmet_uyari için sahte DB: error satırları (mappings().all()), izleme sonucu + önceki durum (scalar: sırayla)."""
    def __init__(self, hatalar, izleme=None, onceki=None):
        self.hatalar, self.izleme, self.onceki = hatalar, izleme, onceki

    def execute(self, sql, params=None):
        o, metin = self, str(sql)

        class R:
            def mappings(self):
                class M:
                    def all(self):
                        return o.hatalar
                return M()

            def scalar(self):
                return o.izleme if "mod_c_izleme" in metin else o.onceki
        return R()


def test_hizmet_uyari_izleme_sinyallerini_birlestirir_cift_uyari_yok():
    izleme = {"uyarilar": [{"imza": f"mod_c_izleme|{P2[:8]}|artefakt_yasi", "plant": P2[:8], "zaman": SIMDI.isoformat(), "seviye": "dikkat", "metin": "C GES: 100 g"},
                           {"imza": f"mod_c_izleme|{P2[:8]}|c_servis_edilmiyor", "plant": P2[:8], "zaman": SIMDI.isoformat(), "seviye": "bilgi", "metin": "bilgi"}]}
    hata = [{"job": "gece_meteo", "plant_id": P1, "started": SIMDI, "detail": "OpenMeteoError: x"}]
    sg = h.sinyaller(_Oturum(hata, izleme=izleme), SIMDI)
    assert len(sg) == 2 and {x["job"] for x in sg} == {"gece_meteo", "mod_c_izleme"} and all("bilgi" not in x["metin"] for x in sg)
    k1 = h.karar(sg, {"aktif": [], "gonderim": {}}, SIMDI)
    assert len(k1["gonderilecek"]) == 2
    # aynı imza 6 sa içinde yeniden gönderilmez (tekilleme aynı sözlük)
    k2 = h.karar(sg, {"aktif": k1["aktif"], "gonderim": {g["imza"]: SIMDI.isoformat() for g in sg}}, SIMDI + dt.timedelta(hours=2))
    assert k2["gonderilecek"] == []
    assert h.sinyaller(_Oturum([], izleme=None), SIMDI) == [] and h.sinyaller(_Oturum([], izleme={"aktif": []}), SIMDI) == []
    assert h.izleme_sinyalleri(_Oturum([], izleme='{"uyarilar": [{"imza": "a|b|c", "seviye": "kritik", "metin": "m"}]}'), SIMDI)[0]["metin"].startswith("[kritik]")


def test_isler_ve_zamanlayici_pinleri():
    import re

    from pvquant.services import isler_service as js
    with open("apps/worker/main.py", encoding="utf-8") as f:
        src = f.read()
    assert {"mod_c_izleme", "haftalik_golge_raporu"} <= set(js.ISIM_TR)
    assert re.search(r'_logla_tek\("mod_c_izleme", mod_c_izleme_service\.calistir\), "cron", hour=6, minute=45', src)
    assert re.search(r'_logla\("haftalik_golge_raporu", haftalik_golge_raporu\), "cron", day_of_week="mon"', src)
    # gölge/Mod C hâlâ kapalı varsayılan
    from pvquant.config import Settings
    assert Settings().golge_etkin == "kapali" and Settings().mod_c_musteri == "kapali" and Settings().mod_c_golge == "kapali"
