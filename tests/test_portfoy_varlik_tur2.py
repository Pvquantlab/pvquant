"""Faz 3 tur 2 P2 (04.12.2026, DB) — portföy varlık servisi mevzuat uyumu, onay ve tarihsel geçerlilik (03 §3.2 D-1…D-9, §3.3; 02 §6 M-03…M-06).

Ay ortası tarih 422 ve DSG kapatma `gecerli_bit = 2027-01-01`; aynı katılımcı farklı DSG sıralı → 422 (servis) ve eşzamanlı iki bağlantı → ExclusionViolation (DB);
aynı katılımcının biri DSG'ye diğeri toplayıcıya eşzamanlı → yalnız biri (danışma kilidi); toplayıcı ↔ DSG aynı santral eşzamanlı → yalnız biri (DB dışlama → 409);
Ekim 2026 geçmiş düzeltme → `revizyon_no = 2`, eski revizyon okunur; oluşturan = karar veren → 403 + DB CHECK ihlali; gövdede `karar_veren_id` yok sayılır;
`onaylandi` → `bekliyor` reddi (409); geri çekme dışlamayı serbest bırakır; DELETE reddi; aynı katılımcının iki santrali birlikte kapanır (yalnız biri → 422);
toplayıcı 120 MW lisanslı 422 + koşul uyarıları; segment PUT 409; onay bekleyen kayıt `dsg_uyelik_kodlari`de beyan; sözleşme payları `plant_id` anahtarlı (D-3)."""
from __future__ import annotations

import json
import threading
import time
import uuid
from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, ProgrammingError

import apps.api.main as api_main
from apps.api.deps import gecerli_kullanici
from pvquant.db import bakim_baglami, sistem_baglami, tenant_baglami
from pvquant.services import portfoy_varlik_service as pv

ACAN = {"sub": str(uuid.uuid4()), "email": "acan@ornek.local", "role": "admin"}
ONAYCI = {"sub": str(uuid.uuid4()), "email": "onayci@ornek.local", "role": "admin"}
EDITOR = {"sub": str(uuid.uuid4()), "email": "editor@ornek.local", "role": "editor"}
BUGUN = date(2026, 12, 4)
DB_URL_55433 = "55433"


def _pj(**k):
    return json.dumps(k, ensure_ascii=False)


@pytest.fixture()
def kiraci():
    tid, tid2 = str(uuid.uuid4()), str(uuid.uuid4())
    pl = {ad: str(uuid.uuid4()) for ad in ("A", "B", "C", "D", "E", "F", "G")}
    tanim = {   # (params_json, capacity_kwp)
        "A": (_pj(segment="lisansli_serbest", piyasa_katilimcisi="KAT-1"), 1000),
        "B": (_pj(segment="lisansli_serbest", piyasa_katilimcisi="KAT-1"), 1000),
        "C": (_pj(segment="lisansli_yekdem", piyasa_katilimcisi="KAT-2"), 1000),
        "D": (_pj(segment="lisansli_serbest"), 120_000),                        # 120 MW lisanslı → toplayıcıya giremez
        "E": (_pj(segment="lisanssiz_dagitim"), 900),                            # lisanssız, tarih yok → uyarılar
        "F": (_pj(segment="lisansli_serbest"), 1000),                            # katılımcısız lisanslı
        "G": (_pj(segment="lisansli_serbest", isletmeye_giris="2027-06-01"), 1000),   # işletmede değil
    }
    with sistem_baglami() as s:
        s.execute(text("INSERT INTO tenants(id, name, status) VALUES(:t, 'pv2-test', 'active'), (:t2, 'pv2-test-2', 'active')"), {"t": tid, "t2": tid2})
        for ad, pid in pl.items():
            s.execute(text("INSERT INTO plants(id, tenant_id, name, capacity_kwp, lat, lon, tz, params_json) VALUES(:p, :t, :ad, :kap, 37.0, 32.0, 'Europe/Istanbul', CAST(:pj AS jsonb))"),
                      {"p": pid, "t": tid, "ad": f"GES {ad}", "pj": tanim[ad][0], "kap": tanim[ad][1]})
    yield tid, tid2, pl
    with bakim_baglami() as s:   # v2.602: denetim_izi DELETE yalnız bakım (sahip) bağlamında; D-8 silme tetikleyicisi bakım bağlamını serbest bırakır
        for t in ("portfoy_sonuc", "ticari_sozlesme", "portfoy_uyelik", "dsg_grubu", "toplayici_kapsami", "portfoy", "kurulus", "denetim_izi", "plants"):
            s.execute(text(f"DELETE FROM {t} WHERE tenant_id IN (:t, :t2)"), {"t": tid, "t2": tid2})
        s.execute(text("DELETE FROM tenants WHERE id IN (:t, :t2)"), {"t": tid, "t2": tid2})


def _dsg(tid, ad, bas="2026-01-01"):
    return pv.portfoy_ekle(tid, ad, "dsg", bas, dsg={"dsg_kodu": ad}, aktor=ACAN)


def _izler(tid, eylem=None):
    with sistem_baglami() as s:
        q = "SELECT eylem, aktor_id, ayrinti FROM denetim_izi WHERE tenant_id = CAST(:t AS uuid)" + (" AND eylem = :e" if eylem else "") + " ORDER BY zaman"
        return [dict(r._mapping) for r in s.execute(text(q), {"t": tid, "e": eylem})]


# ---------------------------------------------------------------- D-2 ay başı, §3.3 madde 5 kapatma
def test_ay_basi_ve_kapatma_kurallari(kiraci):
    tid, _, pl = kiraci
    d1 = _dsg(tid, "DSG-1")
    with pytest.raises(pv.PortfoyHatasi, match="ay başında"):
        pv.uyelik_ekle(tid, d1, pl["F"], "2026-01-15", aktor=ACAN)                       # ay ortası başlangıç
    with pytest.raises(pv.PortfoyHatasi, match="ay başında"):
        pv.uyelik_ekle(tid, d1, pl["F"], "2026-01-01", "2026-06-30", aktor=ACAN)         # ay ortası bitiş (30 Haziran sonu = 2026-07-01 olmalı)
    with pytest.raises(pv.PortfoyHatasi, match="başlangıçtan sonra"):
        pv.uyelik_ekle(tid, d1, pl["F"], "2026-01-01", "2026-01-01", aktor=ACAN)         # hariç sınır: bitiş = başlangıç boş aralık
    r = pv.uyelik_ekle(tid, d1, pl["A"], "2026-01-01", aktor=ACAN, bugun=BUGUN, ayrinti=True)
    assert r["onay_durumu"] == "bekliyor" and r["gecmis_duzeltme"] is None
    assert any("GES B" in u and "DSG üyesi değil" in u for u in r["uyarilar"]), r["uyarilar"]   # kardeş santral DSG dışında → uyarı (M-03)
    u = r["id"]
    with pytest.raises(pv.PortfoyHatasi, match="ay başında"):
        pv.uyelik_kapat(tid, u, "2026-12-15", aktor=ACAN, bugun=BUGUN)
    with pytest.raises(pv.PortfoyHatasi, match="kaynak değiştirilemez"):
        pv.uyelik_guncelle(tid, u, aktor=ACAN, kaynak="belge")
    k = pv.uyelik_kapat(tid, u, "2027-01-01", aktor=ACAN, bugun=BUGUN)                      # izleyen fatura döneminin başı: geçer
    assert k["gecerli_bit"] == "2027-01-01" and k["birlikte_kapanan"] == [] and k["gecmis_duzeltme"] is None
    # devir kaynaklı kayıtta gün serbest (m.34(5))
    assert pv.uyelik_ekle(tid, d1, pl["F"], "2026-03-06", kaynak="devir", aktor=ACAN)
    # analitik portföyde ay başı kuralı yok
    an = pv.portfoy_ekle(tid, "Analitik", "ozel", "2026-01-01", aktor=ACAN)
    assert pv.uyelik_ekle(tid, an, pl["E"], "2026-01-15", aktor=ACAN)
    assert pv.uyeler(tid, d1, date(2026, 6, 1))[0]["onay_durumu"] == "bekliyor"


# ---------------------------------------------------------------- M-03 katılımcı tutarlılığı
def test_katilimci_farkli_dsg_sirali_422_ve_ayni_portfoy_gecer(kiraci):
    tid, _, pl = kiraci
    d1, d2 = _dsg(tid, "DSG-1"), _dsg(tid, "DSG-2")
    pv.uyelik_ekle(tid, d1, pl["A"], "2026-01-01", aktor=ACAN)
    with pytest.raises(pv.PortfoyHatasi, match="katılımcı tutarsızlığı.*GES A.*DSG-1"):
        pv.uyelik_ekle(tid, d2, pl["B"], "2026-03-01", aktor=ACAN)        # kardeş başka DSG'de → 422, santral adıyla
    tp = pv.portfoy_ekle(tid, "Toplayıcı", "toplayici", "2026-01-01", aktor=ACAN)
    with pytest.raises(pv.PortfoyHatasi, match="katılımcı tutarsızlığı.*GES A.*DSG"):
        pv.uyelik_ekle(tid, tp, pl["B"], "2026-03-01", aktor=ACAN)        # kardeş DSG'de iken toplayıcıya → 422
    rb = pv.uyelik_ekle(tid, d1, pl["B"], "2026-03-01", aktor=ACAN, ayrinti=True)   # aynı DSG → geçer, uyarı yok
    assert not any("DSG üyesi değil" in u for u in rb["uyarilar"]), rb["uyarilar"]
    # katılımcı kodu olmayan santral: denetim atlanır (uyarı), ekleme geçer
    rf = pv.uyelik_ekle(tid, d2, pl["F"], "2026-01-01", aktor=ACAN, ayrinti=True)
    assert any("kodu girilmedi" in u for u in rf["uyarilar"])
    # çakışmayan tarih: B'nin DSG-1 üyeliği bitince (2027-01-01) KAT-1 başka DSG'ye geçebilir — A ile birlikte
    pv.uyelik_kapat(tid, rb["id"], "2027-01-01", aktor=ACAN, birlikte=True)
    assert pv.uyelik_ekle(tid, d2, pl["A"], "2027-01-01", aktor=ACAN)


def _kosu(hedef, args, sonuclar, anahtar, bariyer=None):
    def _ic():
        try:
            if bariyer is not None:
                bariyer.wait(timeout=10)
            sonuclar[anahtar] = ("ok", hedef(*args))
        except Exception as e:   # noqa: BLE001 — test: hata türü sonuçta
            sonuclar[anahtar] = ("hata", e)
    return threading.Thread(target=_ic)


def test_katilimci_biri_dsg_digeri_toplayici_eszamanli_yalniz_biri(kiraci):
    """Danışma kilidi: aynı katılımcının A → DSG ve B → toplayıcı istekleri aynı anda; DB'de bu çifti yakalayan kısıt yok, kilit sıraya sokar → ikinci 422."""
    tid, _, pl = kiraci
    d1 = _dsg(tid, "DSG-1"); tp = pv.portfoy_ekle(tid, "Toplayıcı", "toplayici", "2026-01-01", aktor=ACAN)
    for _ in range(2):   # iki tur: kazanan hangisi olsun yalnız biri geçer
        sonuclar: dict = {}; b = threading.Barrier(2)
        t1 = _kosu(pv.uyelik_ekle, (tid, d1, pl["A"], "2026-02-01"), sonuclar, "dsg", b); t1.daemon = True
        t2 = _kosu(pv.uyelik_ekle, (tid, tp, pl["B"], "2026-02-01"), sonuclar, "top", b); t2.daemon = True
        t1.start(); t2.start(); t1.join(30); t2.join(30)
        durumlar = sorted(v[0] for v in sonuclar.values())
        assert durumlar == ["hata", "ok"], sonuclar
        hata = next(v[1] for v in sonuclar.values() if v[0] == "hata")
        assert isinstance(hata, pv.PortfoyHatasi) and "katılımcı tutarsızlığı" in str(hata), hata
        kazanan = next(k for k, v in sonuclar.items() if v[0] == "ok")
        with bakim_baglami() as s:   # tur sıfırlama (bakım bağlamı: tetikleyici serbest)
            s.execute(text("DELETE FROM portfoy_uyelik WHERE tenant_id = CAST(:t AS uuid)"), {"t": tid})
        assert kazanan in ("dsg", "top")


def test_ayni_santral_toplayici_ve_dsg_eszamanli_db_dislama(kiraci):
    """Katılımcısız santral (kilit yok) aynı anda DSG ve toplayıcıya: servis denetimleri ikisini de geçer, DB dışlaması (D-1) ikinciyi COMMIT öncesi INSERT'te reddeder → CakismaHatasi (409)."""
    tid, _, pl = kiraci
    d1 = _dsg(tid, "DSG-1"); tp = pv.portfoy_ekle(tid, "Toplayıcı", "toplayici", "2026-01-01", aktor=ACAN)
    sonuclar: dict = {}; b = threading.Barrier(2)
    t1 = _kosu(pv.uyelik_ekle, (tid, d1, pl["F"], "2026-02-01"), sonuclar, "dsg", b)
    t2 = _kosu(pv.uyelik_ekle, (tid, tp, pl["F"], "2026-02-01"), sonuclar, "top", b)
    t1.start(); t2.start(); t1.join(30); t2.join(30)
    assert sorted(v[0] for v in sonuclar.values()) == ["hata", "ok"], sonuclar
    hata = next(v[1] for v in sonuclar.values() if v[0] == "hata")
    assert isinstance(hata, (pv.CakismaHatasi, pv.PortfoyHatasi)), hata   # yarışı kaybeden: DB dışlaması (409) ya da kazananı görmüş servis denetimi (422)
    assert len(pv.santralin_portfoyleri(tid, pl["F"], date(2026, 3, 1))) == 1


def test_eszamanli_iki_baglanti_ayni_katilimci_farkli_dsg_exclusion(kiraci):
    """D-7 DB kısıtı doğrudan: iki oturum, aynı katılımcının iki santrali farklı DSG'lere; ikinci INSERT ilkinin COMMIT'ini bekler, sonra ExclusionViolation."""
    tid, _, pl = kiraci
    d1, d2 = _dsg(tid, "DSG-1"), _dsg(tid, "DSG-2")
    ins = text("INSERT INTO portfoy_uyelik(tenant_id, portfoy_id, plant_id, gecerli_bas, kaynak, dogrulama, uzlastirma_turu, katilimci_kodu, olusturan_id) "
               "VALUES(CAST(:t AS uuid), CAST(:p AS uuid), CAST(:pl AS uuid), DATE '2026-02-01', 'beyan', 'beyan', 'dsg', 'KAT-1', CAST(:o AS uuid))")
    cm = tenant_baglami(tid, ACAN["sub"]); s1 = cm.__enter__()
    s1.execute(ins, {"t": tid, "p": d1, "pl": pl["A"], "o": ACAN["sub"]})   # açık işlem, COMMIT yok
    sonuc: dict = {}

    def ikinci():
        try:
            with tenant_baglami(tid, ONAYCI["sub"]) as s2:
                s2.execute(ins, {"t": tid, "p": d2, "pl": pl["B"], "o": ONAYCI["sub"]})   # kilitte bekler
            sonuc["r"] = "ok"
        except IntegrityError as e:
            sonuc["r"] = e
    th = threading.Thread(target=ikinci, daemon=True); th.start(); time.sleep(0.8)
    assert th.is_alive(), "ikinci INSERT ilk işlemin COMMIT'ini beklemeli"
    cm.__exit__(None, None, None)   # COMMIT → ikinci uyanır ve dışlamaya takılır
    th.join(30)
    assert isinstance(sonuc.get("r"), IntegrityError) and type(sonuc["r"].orig).__name__ == "ExclusionViolation", sonuc
    assert isinstance(pv._db_hatasi(sonuc["r"]), pv.CakismaHatasi)
    assert [x["ad"] for x in pv.santralin_portfoyleri(tid, pl["B"])] == []


# ---------------------------------------------------------------- D-8 onay akışı
def test_onay_akisi_dort_goz_durum_ve_db_check(kiraci, monkeypatch):
    tid, _, pl = kiraci
    d1 = _dsg(tid, "DSG-1")
    u = pv.uyelik_ekle(tid, d1, pl["A"], "2026-01-01", dogrulama="dogrulandi", belge_adi="a.pdf", aktor=ACAN)
    # onay bekleyen kayıt hesapta beyan: etkin değer beyan, ham değer dogrulandi; DOGRULAMA_ONAYA_BAGLI ile alanın kendisi düşer
    k = pv.dsg_uyelik_kodlari(tid, date(2026, 6, 1))[pl["A"]]
    assert k["onay_durumu"] == "bekliyor" and k["dogrulama_etkin"] == "beyan" and k["dogrulama_kayit"] == "dogrulandi" and k["dogrulama"] == "dogrulandi"
    monkeypatch.setattr(pv, "DOGRULAMA_ONAYA_BAGLI", True)
    assert pv.dsg_uyelik_kodlari(tid, date(2026, 6, 1))[pl["A"]]["dogrulama"] == "beyan"
    assert pv.uyelik_anlik(tid, d1, date(2026, 6, 1))[0]["dogrulama"] == "beyan" and pv.uyeler(tid, d1, date(2026, 6, 1))[0]["dogrulama_ad"] == "Beyan"
    monkeypatch.setattr(pv, "DOGRULAMA_ONAYA_BAGLI", False)
    # yetki: açan onaylayamaz (403), editor onaylayamaz, geri çekmeyi yalnız açan yapar, sistem aktörü karar veremez
    with pytest.raises(pv.YetkiHatasi, match="dört göz"):
        pv.uyelik_karar(tid, u, "onaylandi", ACAN)
    with pytest.raises(pv.YetkiHatasi, match="admin"):
        pv.uyelik_karar(tid, u, "onaylandi", EDITOR)
    with pytest.raises(pv.YetkiHatasi, match="yalnız açan"):
        pv.uyelik_karar(tid, u, "geri_cekildi", ONAYCI)
    with pytest.raises(pv.YetkiHatasi, match="oturum kimliği"):
        pv.uyelik_karar(tid, u, "onaylandi", None)
    with pytest.raises(pv.PortfoyHatasi, match="karar şu değerlerden"):
        pv.uyelik_karar(tid, u, "iptal", ONAYCI)
    # DB CHECK: açan kendi kaydını doğrudan UPDATE ile onaylamaya kalkarsa karar_tutarli ihlali (oturum kimliği = oluşturan)
    with pytest.raises(IntegrityError) as ei, tenant_baglami(tid, ACAN["sub"]) as s:
        s.execute(text("UPDATE portfoy_uyelik SET onay_durumu = 'onaylandi' WHERE id = CAST(:u AS uuid)"), {"u": u})
    assert type(ei.value.orig).__name__ == "CheckViolation" and "karar tutarsız" in str(pv._db_hatasi(ei.value))
    # gövdeden karar_veren_id yok sayılır: tetikleyici oturumdan yazar
    sahte = str(uuid.uuid4())
    with tenant_baglami(tid, ONAYCI["sub"]) as s:
        s.execute(text("UPDATE portfoy_uyelik SET onay_durumu = 'onaylandi', karar_veren_id = CAST(:k AS uuid), karar_zamani = '2000-01-01' WHERE id = CAST(:u AS uuid)"), {"k": sahte, "u": u})
    k = pv.dsg_uyelik_kodlari(tid, date(2026, 6, 1))[pl["A"]]
    assert k["onay_durumu"] == "onaylandi" and k["karar_veren_id"] == ONAYCI["sub"] and k["karar_zamani"] > "2026" and k["dogrulama_etkin"] == "dogrulandi"
    # son durum değişmez: onaylandi → bekliyor/reddedildi (servis 409, DB tetikleyici 422)
    with pytest.raises(pv.DurumHatasi, match="zaten"):
        pv.uyelik_karar(tid, u, "reddedildi", ONAYCI)
    with pytest.raises(IntegrityError) as ei2, tenant_baglami(tid, ONAYCI["sub"]) as s:
        s.execute(text("UPDATE portfoy_uyelik SET onay_durumu = 'bekliyor' WHERE id = CAST(:u AS uuid)"), {"u": u})
    assert "son durum" in str(pv._db_hatasi(ei2.value))
    # oluşturan değişmez
    with pytest.raises(IntegrityError) as ei3, tenant_baglami(tid, ONAYCI["sub"]) as s:
        s.execute(text("UPDATE portfoy_uyelik SET olusturan_id = CAST(:k AS uuid) WHERE id = CAST(:u AS uuid)"), {"k": sahte, "u": u})
    assert "oluşturan" in str(pv._db_hatasi(ei3.value))
    # servis yoluyla ret + iz iki aktörle; not kayda eklenir
    u2 = pv.uyelik_ekle(tid, d1, pl["B"], "2026-01-01", aktor=ACAN)
    r = pv.uyelik_karar(tid, u2, "reddedildi", ONAYCI, not_="belge eksik")
    assert r["onay_durumu"] == "reddedildi" and r["karar_veren_id"] == ONAYCI["sub"] and "[reddedildi] belge eksik" in r["notlar"] and r["gecmis_duzeltme"] is None
    iz = _izler(tid, "uyelik_ret")
    assert len(iz) == 1 and str(iz[0]["aktor_id"]) == ONAYCI["sub"] and iz[0]["ayrinti"]["olusturan_id"] == ACAN["sub"] and iz[0]["ayrinti"]["karar_veren_id"] == ONAYCI["sub"]
    assert pl["B"] not in pv.dsg_uyelik_kodlari(tid, date(2026, 6, 1)) and [x["santral"] for x in pv.uyeler(tid, d1, date(2026, 6, 1))] == ["GES A"]
    assert len(pv.uyeler(tid, d1)) == 2   # geçmiş görünümünde reddedilen kayıt da durur (silinmez)
    with pytest.raises(pv.DurumHatasi):
        pv.uyelik_guncelle(tid, u2, aktor=ACAN, notlar="x")   # reddedilen kayıt değiştirilemez
    # sistem aktörüyle açılan kaydı (gece işi/test) başka yönetici onaylayabilir
    u3 = pv.uyelik_ekle(tid, d1, pl["F"], "2026-01-01")
    assert pv.uyelik_karar(tid, u3, "onaylandi", ONAYCI)["olusturan_id"] == pv.SISTEM_KULLANICISI


def test_geri_cekme_dislamayi_serbest_birakir_ve_delete_reddi(kiraci):
    tid, _, pl = kiraci
    d1, d2 = _dsg(tid, "DSG-1"), _dsg(tid, "DSG-2")
    u = pv.uyelik_ekle(tid, d1, pl["F"], "2026-01-01", aktor=ACAN)
    with pytest.raises(pv.PortfoyHatasi, match="başka bir DSG"):
        pv.uyelik_ekle(tid, d2, pl["F"], "2026-01-01", aktor=ACAN)
    g = pv.uyelik_karar(tid, u, "geri_cekildi", ACAN)
    assert g["onay_durumu"] == "geri_cekildi" and g["karar_veren_id"] == ACAN["sub"] and _izler(tid, "uyelik_geri_cekme")
    u2 = pv.uyelik_ekle(tid, d2, pl["F"], "2026-01-01", aktor=ACAN)   # servis ve DB dışlaması serbest
    assert [x["uyelik_id"] for x in pv.santralin_portfoyleri(tid, pl["F"], date(2026, 3, 1))] == [u2]
    assert len(pv.santralin_portfoyleri(tid, pl["F"])) == 2 and pv.portfoyler(tid, date(2026, 3, 1))[0]["uye_sayisi"] == 0   # DSG-1: geri çekilen sayılmaz
    # DELETE: uygulama rolü (pvq_app) silemez — yetki yok; ana veri bitiş tarihiyle kapatılır
    for tablo in ("portfoy_uyelik", "ticari_sozlesme"):
        with pytest.raises((ProgrammingError, IntegrityError)), tenant_baglami(tid, ACAN["sub"]) as s:
            s.execute(text(f"DELETE FROM {tablo} WHERE tenant_id = CAST(:t AS uuid)"), {"t": tid})
    with sistem_baglami() as s:   # tetikleyici (bakım bağlamı dışında, DELETE yetkili ama süper olmayan rolü taklit etmek için SET ROLE yok) — kayıt duruyor
        assert s.execute(text("SELECT count(*) FROM portfoy_uyelik WHERE tenant_id = CAST(:t AS uuid)"), {"t": tid}).scalar() == 2


# ---------------------------------------------------------------- §3.3 madde 5: katılımcı bazlı kapatma
def test_ayni_katilimcinin_iki_santrali_birlikte_kapanir(kiraci):
    tid, _, pl = kiraci
    d1 = _dsg(tid, "DSG-1")
    ua = pv.uyelik_ekle(tid, d1, pl["A"], "2026-01-01", aktor=ACAN); ub = pv.uyelik_ekle(tid, d1, pl["B"], "2026-03-01", aktor=ACAN)
    with pytest.raises(pv.PortfoyHatasi, match="katılımcı bazında.*GES B"):
        pv.uyelik_kapat(tid, ua, "2027-01-01", aktor=ACAN, bugun=BUGUN)                    # yalnız biri → 422
    r = pv.uyelik_kapat(tid, ua, "2027-01-01", aktor=ACAN, bugun=BUGUN, birlikte=True)
    assert r["gecerli_bit"] == "2027-01-01" and r["birlikte_kapanan"] == [ub]
    assert {x["id"]: x["gecerli_bit"] for x in pv.uyeler(tid, d1)} == {ua: "2027-01-01", ub: "2027-01-01"}
    assert len(_izler(tid, "uyelik_guncelle")) == 2
    # katilimci_kapat: yeni dönem üyelikleri tek çağrıyla
    d2 = _dsg(tid, "DSG-2")
    va = pv.uyelik_ekle(tid, d2, pl["A"], "2027-01-01", aktor=ACAN); vb = pv.uyelik_ekle(tid, d2, pl["B"], "2027-01-01", aktor=ACAN)
    with pytest.raises(pv.PortfoyHatasi, match="bulunamadı"):
        pv.katilimci_kapat(tid, d2, "KAT-9", "2027-04-01", aktor=ACAN, bugun=BUGUN)
    k = pv.katilimci_kapat(tid, d2, "KAT-1", "2027-04-01", aktor=ACAN, bugun=BUGUN)
    assert sorted([k["id"], *k["birlikte_kapanan"]]) == sorted([va, vb]) and all(x["gecerli_bit"] == "2027-04-01" for x in pv.uyeler(tid, d2))
    # kardeş, kapanış tarihinden sonra başlıyorsa kapatılamaz
    d3 = _dsg(tid, "DSG-3")
    wa = pv.uyelik_ekle(tid, d3, pl["A"], "2027-05-01", aktor=ACAN); pv.uyelik_ekle(tid, d3, pl["B"], "2027-07-01", aktor=ACAN)
    with pytest.raises(pv.PortfoyHatasi, match="kapatılamaz"):
        pv.uyelik_kapat(tid, wa, "2027-06-01", aktor=ACAN, bugun=BUGUN, birlikte=True)


# ---------------------------------------------------------------- D-9 geçmiş düzeltme ve kapanış revizyonu
def test_ekim_2026_gecmis_duzeltme_revizyon(kiraci):
    tid, _, pl = kiraci
    d1 = _dsg(tid, "DSG-1")
    ua = pv.uyelik_ekle(tid, d1, pl["A"], "2026-01-01", aktor=ACAN, bugun=BUGUN); pv.uyelik_karar(tid, ua, "onaylandi", ONAYCI)
    donem = {"kod": "2026-10", "bas": "2026-10-01", "bit": "2026-11-01"}
    ilk = pv.sonuc_kaydet(tid, d1, "kapanis", donem, {"durum": "ok", "net_tl": 100.0}, {"uyelik_anlik": pv.uyelik_anlik(tid, d1, date(2026, 10, 31))})
    # Ekim 2026'ya dokunan yeni üyelik (C, KAT-2): neden ve belge zorunlu
    with pytest.raises(pv.PortfoyHatasi, match="2026-10.*neden zorunlu"):
        pv.uyelik_ekle(tid, d1, pl["C"], "2026-10-01", aktor=ACAN, bugun=BUGUN)
    with pytest.raises(pv.PortfoyHatasi, match="belge zorunlu"):
        pv.uyelik_ekle(tid, d1, pl["C"], "2026-10-01", aktor=ACAN, bugun=BUGUN, neden="EPİAŞ kaydı geç geldi")
    r = pv.uyelik_ekle(tid, d1, pl["C"], "2026-10-01", aktor=ACAN, bugun=BUGUN, neden="EPİAŞ kaydı geç geldi", dogrulama="belgeli", belge_adi="dsg-c.pdf", ayrinti=True)
    assert r["gecmis_duzeltme"] == {"neden": "EPİAŞ kaydı geç geldi", "donemler": ["2026-10"]}
    assert pv.son_sonuc(tid, d1, "kapanis", "2026-10", azami_yas_saat=None)["revizyon_no"] == 1   # onay öncesi revizyon yok
    # kapanmış aya dokunmayan tarih serbest (bugün 4 Aralık → Aralık başı ve öncesi geçmiş; Ocak 2027 değil)
    assert pv.uyelik_ekle(tid, d1, pl["F"], "2027-01-01", aktor=ACAN, bugun=BUGUN, ayrinti=True)["gecmis_duzeltme"] is None
    # onay → hesapla (monkeypatch) → revizyon 2; eski revizyon okunur
    cagrilar = []

    def hesapla(t, p, k):
        cagrilar.append((t, p, k)); return {"durum": "ok", "net_tl": 120.0, "donem": {"kod": k}}
    o = pv.uyelik_karar(tid, r["id"], "onaylandi", ONAYCI, not_="belge görüldü", bugun=BUGUN, hesapla=hesapla)
    assert cagrilar == [(tid, d1, "2026-10")] and o["gecmis_duzeltme"][0]["revizyon_no"] == 2 and o["gecmis_duzeltme"][0]["onceki_id"] == ilk and o["gecmis_duzeltme"][0]["durum"] == "ok"
    son = pv.son_sonuc(tid, d1, "kapanis", "2026-10", azami_yas_saat=None)
    assert son["revizyon_no"] == 2 and son["onceki_id"] == ilk and son["sonuc_json"]["net_tl"] == 120.0 and "belge görüldü" in son["neden"]
    assert son["meta_json"]["gecmis_duzeltme"] is True and son["meta_json"]["hata"] is None and len(son["meta_json"]["uyelik_anlik"]) == 2   # A + C (31 Ekim)
    gecmis = pv.sonuc_gecmisi(tid, d1, "kapanis", "2026-10")
    assert len(gecmis) == 2 and {g["id"] for g in gecmis} == {ilk, son["id"]}
    with tenant_baglami(tid) as s:
        assert s.execute(text("SELECT sonuc_json->>'net_tl' FROM portfoy_sonuc WHERE id = CAST(:i AS uuid)"), {"i": ilk}).scalar() == "100.0"   # eski revizyon yerinde
    # hesap hatası kaydı durdurmaz: revizyon 3, durum hata, meta.hata
    def patlak(t, p, k):
        raise RuntimeError("fiyat yok")
    h = pv.gecmis_duzeltme_uygula(tid, d1, ["2026-10", "2026-09"], "yeniden deneme", ONAYCI, hesapla=patlak)
    assert h[0]["revizyon_no"] == 3 and h[0]["durum"] == "hata" and "RuntimeError" in h[0]["hata"] and h[1]["durum"] == "kapanis_yok"
    assert pv.son_sonuc(tid, d1, "kapanis", "2026-10", azami_yas_saat=None)["meta_json"]["hata"].startswith("RuntimeError")
    with pytest.raises(pv.PortfoyHatasi, match="neden zorunlu"):
        pv.gecmis_duzeltme_uygula(tid, d1, ["2026-10"], "", ONAYCI, hesapla=hesapla)
    # onaylı kaydın kapanmış aya çekilen kapatması: neden + belge zorunlu, revizyon hemen (kayıt zaten onaylı)
    with pytest.raises(pv.PortfoyHatasi, match="neden zorunlu"):
        pv.uyelik_kapat(tid, ua, "2026-10-01", aktor=ACAN, bugun=BUGUN)
    k = pv.uyelik_kapat(tid, ua, "2026-10-01", aktor=ACAN, bugun=BUGUN, neden="A Ekim'de ayrıldı", dogrulama="belgeli", belge_adi="a-cikis.pdf")
    assert k["gecerli_bit"] == "2026-10-01" and k["gecmis_duzeltme"]["donemler"] == ["2026-10"] and k["gecmis_duzeltme"]["revizyonlar"][0]["revizyon_no"] == 4
    assert any("A Ekim" in (x["ayrinti"].get("gecmis_duzeltme") or {}).get("neden", "") for x in _izler(tid, "uyelik_guncelle"))
    assert len(_izler(tid, "gecmis_duzeltme")) == 3


# ---------------------------------------------------------------- M-06 toplayıcı giriş koşulları
def _u(r):
    """Koşul uyarıları (katılımcı kodu eksikliği uyarısı hariç)."""
    return [u for u in r["uyarilar"] if "kodu girilmedi" not in u]


def test_toplayici_giris_kosullari(kiraci):
    tid, _, pl = kiraci
    tp = pv.portfoy_ekle(tid, "Toplayıcı", "toplayici", "2026-01-01", aktor=ACAN)
    with pytest.raises(pv.PortfoyHatasi, match="100 MW.*TFY m.8"):
        pv.uyelik_ekle(tid, tp, pl["D"], "2026-01-01", aktor=ACAN)                       # 120 MW lisanslı → 422
    with pytest.raises(pv.PortfoyHatasi, match="işletmede değil"):
        pv.uyelik_ekle(tid, tp, pl["G"], "2026-01-01", aktor=ACAN)                       # işletmeye giriş 2027-06 → 422
    assert _u(pv.uyelik_ekle(tid, tp, pl["G"], "2027-07-01", aktor=ACAN, ayrinti=True)) == []   # işletmeye girince geçer, koşul uyarısı yok
    rf = pv.uyelik_ekle(tid, tp, pl["F"], "2026-01-01", aktor=ACAN, ayrinti=True)
    assert any("işletmede olduğu doğrulanamadı" in u for u in rf["uyarilar"]) and not any("100 MW" in u for u in rf["uyarilar"])
    re_ = pv.uyelik_ekle(tid, tp, pl["E"], "2026-01-01", aktor=ACAN, ayrinti=True)      # lisanssız: 10 yıl doğrulanamadı + Ç-09 çelişki uyarısı
    assert any("10 yıllık" in u for u in re_["uyarilar"]) and any("Ç-09" in u for u in re_["uyarilar"])
    with sistem_baglami() as s:   # lisanssız, işletmeye giriş 2020 → 10 yıl 2030'da dolar → 422
        s.execute(text("UPDATE plants SET params_json = params_json || '{\"isletmeye_giris\": \"2020-05-01\"}' WHERE id = CAST(:p AS uuid)"), {"p": pl["E"]})
    tp2 = pv.portfoy_ekle(tid, "Toplayıcı-2", "toplayici", "2026-01-01", aktor=ACAN)
    with pytest.raises(pv.PortfoyHatasi, match="başka bir toplayıcı"):
        pv.uyelik_ekle(tid, tp2, pl["E"], "2026-01-01", aktor=ACAN)          # D-1: aynı tarihte iki toplayıcı yok (servis; DB dışlaması da var)
    pv.uyelik_kapat(tid, re_["id"], "2026-02-01", aktor=ACAN, bugun=BUGUN)   # E'nin ilk toplayıcı üyeliği kapanır (kapanış kaydı yok → serbest)
    with pytest.raises(pv.PortfoyHatasi, match="10 yıllık alım süresi dolmadan \\(2030-05-01\\)"):
        pv.uyelik_ekle(tid, tp2, pl["E"], "2026-03-01", aktor=ACAN)
    assert pv.uyelik_ekle(tid, tp2, pl["E"], "2030-06-01", aktor=ACAN)
    # toplam uyarıları (TFY m.10(1)): lisanslı 99 + 99 MW uyarısız; 1900 MW lisanssız (10 yılı dolmuş) tek tesis kuralına takılmaz → toplam > 2000 ve lisanssız > 500 uyarıları
    with sistem_baglami() as s:
        s.execute(text("INSERT INTO plants(id, tenant_id, name, capacity_kwp, lat, lon, tz, params_json) VALUES "
                       "(gen_random_uuid(), :t, 'GES H', 1900000, 37.0, 32.0, 'Europe/Istanbul', '{\"segment\": \"lisanssiz_iletim\", \"isletmeye_giris\": \"2010-01-01\"}'), "
                       "(gen_random_uuid(), :t, 'GES I', 99000, 37.0, 32.0, 'Europe/Istanbul', '{\"segment\": \"lisansli_serbest\", \"kabul_tarihi\": \"2020-01-01\"}'), "
                       "(gen_random_uuid(), :t, 'GES J', 99000, 37.0, 32.0, 'Europe/Istanbul', '{\"segment\": \"lisansli_serbest\", \"kabul_tarihi\": \"2020-01-01\"}')"), {"t": tid})
        ids = {r.name: str(r.id) for r in s.execute(text("SELECT id, name FROM plants WHERE tenant_id = CAST(:t AS uuid) AND name IN ('GES H','GES I','GES J')"), {"t": tid})}
    tp3 = pv.portfoy_ekle(tid, "Toplayıcı-3", "toplayici", "2026-01-01", aktor=ACAN)
    assert _u(pv.uyelik_ekle(tid, tp3, ids["GES I"], "2026-01-01", aktor=ACAN, ayrinti=True)) == []
    assert _u(pv.uyelik_ekle(tid, tp3, ids["GES J"], "2026-01-01", aktor=ACAN, ayrinti=True)) == []
    uy = pv.uyelik_ekle(tid, tp3, ids["GES H"], "2026-01-01", aktor=ACAN, ayrinti=True)["uyarilar"]
    assert any("2000 MW" in u and "2098" in u for u in uy) and any("500 MW" in u and "1900" in u for u in uy) and any("Ç-09" in u for u in uy), uy
    with sistem_baglami() as s:   # kurulu güç AC sınırıyla okunur: 120 MW DC, 95 MW AC → girer
        s.execute(text("UPDATE plants SET ac_limit_kw = 95000, params_json = params_json || '{\"kabul_tarihi\": \"2021-01-01\"}' WHERE id = CAST(:p AS uuid)"), {"p": pl["D"]})
    assert _u(pv.uyelik_ekle(tid, tp3, pl["D"], "2026-01-01", aktor=ACAN, ayrinti=True))[0].startswith("toplayıcı portföyünün toplam")


# ---------------------------------------------------------------- D-3 sözleşme payları ve sözleşme onayı
def test_sozlesme_paylari_plant_id_ve_onay(kiraci):
    tid, _, pl = kiraci
    d1 = _dsg(tid, "DSG-1")
    pv.uyelik_ekle(tid, d1, pl["A"], "2026-01-01", aktor=ACAN); pv.uyelik_ekle(tid, d1, pl["B"], "2026-01-01", aktor=ACAN)
    ekle = lambda paylar, **k: pv.sozlesme_ekle(tid, "dsg_uyelik", "2027-01-01", portfoy_id=d1, dagitim_yontemi="sabit_pay", parametreler={"paylar": paylar}, aktor=ACAN, **k)   # noqa: E731
    with pytest.raises(pv.PortfoyHatasi, match="santral kimliğiyle"):
        ekle({"Çumra GES": 0.5, pl["A"]: 0.5})
    with pytest.raises(pv.PortfoyHatasi, match="kapsamıyor: GES B"):
        ekle({pl["A"]: 1.0})
    with pytest.raises(pv.PortfoyHatasi, match="toplamı 1"):
        ekle({pl["A"]: 0.5, pl["B"]: 0.4})
    with pytest.raises(pv.PortfoyHatasi, match="üyesi olmayan"):
        ekle({pl["A"]: 0.5, pl["B"]: 0.3, pl["F"]: 0.2})
    z = ekle({pl["A"]: 0.6, pl["B"]: 0.4}, ayrinti=True)
    assert z["onay_durumu"] == "bekliyor" and z["gecmis_duzeltme"] is None
    assert ekle({"GES A": 0.5, "GES B": 0.5}) and ekle({pl["A"]: 1.0, "GES B": 0.0})   # geçiş: üye adı çözülür (okumada ad yedeği başka kolda)
    # güncelleme de aynı denetimden geçer
    with pytest.raises(pv.PortfoyHatasi, match="kapsamıyor"):
        pv.sozlesme_guncelle(tid, z["id"], aktor=ACAN, parametreler={"paylar": {pl["A"]: 1.0}})
    # sözleşme onayı: dört göz; etkin doğrulama ve etiket onaya bağlı (toggle)
    s1 = pv.sozlesme_ekle(tid, "dsg_uyelik", "2027-01-01", portfoy_id=d1, dogrulama="dogrulandi", belge_adi="s.pdf", aktor=ACAN)
    with pytest.raises(pv.YetkiHatasi):
        pv.sozlesme_karar(tid, s1, "onaylandi", ACAN)
    zs = {x["id"]: x for x in pv.sozlesmeler(tid, portfoy_id=d1, tarih=date(2027, 2, 1))}
    assert zs[s1]["dogrulama_etkin"] == "beyan" and zs[s1]["onay_durumu"] == "bekliyor"
    o = pv.sozlesme_karar(tid, s1, "onaylandi", ONAYCI)
    assert o["onay_durumu"] == "onaylandi" and o["karar_veren_id"] == ONAYCI["sub"] and o["gecmis_duzeltme"] is None
    zs = {x["id"]: x for x in pv.sozlesmeler(tid, portfoy_id=d1, tarih=date(2027, 2, 1))}
    assert zs[s1]["dogrulama_etkin"] == "dogrulandi" and zs[s1]["dagilim_etiketi"] == "Sözleşmeye dayalı dağılım"
    assert pv.sozlesme_anlik(tid, d1, date(2027, 2, 1))[0]["onay_durumu"] in ("onaylandi", "bekliyor")
    with pytest.raises(pv.DurumHatasi):
        pv.sozlesme_karar(tid, s1, "geri_cekildi", ACAN)
    r = pv.sozlesme_karar(tid, z["id"], "geri_cekildi", ACAN)
    assert r["onay_durumu"] == "geri_cekildi" and z["id"] not in {x["id"] for x in pv.sozlesmeler(tid, portfoy_id=d1, tarih=date(2027, 2, 1))}
    with pytest.raises(pv.DurumHatasi):
        pv.sozlesme_guncelle(tid, z["id"], aktor=ACAN, notlar="x")
    assert {"sozlesme_onay", "sozlesme_geri_cekme"} <= {x["eylem"] for x in _izler(tid)}


# ---------------------------------------------------------------- API: segment PUT 409, karar/kapat uçları
def _istemci(tid, aktor):
    api_main.app.dependency_overrides[gecerli_kullanici] = lambda: {"sub": aktor["sub"], "email": aktor["email"], "tenant_id": tid, "role": aktor["role"], "exp": 0}
    return TestClient(api_main.app)


def test_api_segment_put_409_ve_karar_uclari(kiraci):
    tid, _, pl = kiraci
    d1 = _dsg(tid, "DSG-1")
    u = pv.uyelik_ekle(tid, d1, pl["A"], "2026-01-01", aktor=ACAN)
    try:
        c = _istemci(tid, ACAN)
        r = c.put(f"/v1/plants/{pl['A']}/segment", json={"segment": "lisansli_serbest", "toplayici_portfoyu": True})
        assert r.status_code == 409 and "DSG-1" in r.json()["detail"] and "toplayıcı" in r.json()["detail"], r.text
        r = c.put(f"/v1/plants/{pl['A']}/segment", json={"segment": "lisanssiz_dagitim"})
        assert r.status_code == 409 and "DSG-1" in r.json()["detail"], r.text
        assert c.put(f"/v1/plants/{pl['A']}/segment", json={"segment": "lisansli_serbest", "toplayici_portfoyu": False}).status_code == 200
        assert c.put(f"/v1/plants/{pl['F']}/segment", json={"segment": "lisanssiz_dagitim"}).status_code == 200   # üyeliksiz santral serbest
        # karar: açan onaylayamaz (403); gövdedeki karar_veren_id yok sayılır; onaylandi → tekrar 409
        r = c.post(f"/v1/portfoyler/{d1}/uyeler/{u}/karar", json={"karar": "onaylandi"})
        assert r.status_code == 403, r.text
        c = _istemci(tid, EDITOR)
        assert c.post(f"/v1/portfoyler/{d1}/uyeler/{u}/karar", json={"karar": "onaylandi"}).status_code == 403
        c = _istemci(tid, ONAYCI)
        r = c.post(f"/v1/portfoyler/{d1}/uyeler/{u}/karar", json={"karar": "onaylandi", "not": "görüldü", "karar_veren_id": str(uuid.uuid4())})
        assert r.status_code == 200 and r.json()["karar_veren_id"] == ONAYCI["sub"] and r.json()["onay_durumu"] == "onaylandi", r.text
        assert c.post(f"/v1/portfoyler/{d1}/uyeler/{u}/karar", json={"karar": "reddedildi"}).status_code == 409
        assert c.post(f"/v1/portfoyler/{d1}/uyeler/{uuid.uuid4()}/karar", json={"karar": "reddedildi"}).status_code == 404
        # kapat ucu: ay ortası 422, katılımcı kardeşi varsa birlikte
        ub = pv.uyelik_ekle(tid, d1, pl["B"], "2026-01-01", aktor=ACAN)
        assert c.post(f"/v1/portfoyler/{d1}/uyeler/{u}/kapat", json={"gecerli_bit": "2027-01-15"}).status_code == 422
        assert c.post(f"/v1/portfoyler/{d1}/uyeler/{u}/kapat", json={"gecerli_bit": "2027-02-01"}).status_code == 422   # yalnız biri
        r = c.post(f"/v1/portfoyler/{d1}/uyeler/{u}/kapat", json={"gecerli_bit": "2027-02-01", "birlikte": True})
        assert r.status_code == 200 and r.json()["birlikte_kapanan"] == [ub], r.text
        # geri çekme: açan (editor yetkisi yeter), başkası 403
        u2 = pv.uyelik_ekle(tid, d1, pl["C"], "2027-02-01", aktor=EDITOR)
        assert c.post(f"/v1/portfoyler/{d1}/uyeler/{u2}/karar", json={"karar": "geri_cekildi"}).status_code == 403
        c = _istemci(tid, EDITOR)
        assert c.post(f"/v1/portfoyler/{d1}/uyeler/{u2}/karar", json={"karar": "geri_cekildi"}).json()["onay_durumu"] == "geri_cekildi"
        # sözleşme karar ucu
        z = pv.sozlesme_ekle(tid, "dsg_uyelik", "2027-01-01", portfoy_id=d1, aktor=ACAN)
        c = _istemci(tid, ACAN)
        assert c.post(f"/v1/sozlesmeler/{z}/karar", json={"karar": "onaylandi"}).status_code == 403
        c = _istemci(tid, ONAYCI)
        assert c.post(f"/v1/sozlesmeler/{z}/karar", json={"karar": "reddedildi", "not": "eksik"}).json()["onay_durumu"] == "reddedildi"
        # PUT üyelik güncelleme: 409 eşlemesi (reddedilen kayıt) ve sözleşme PUT (geri çekilen)
        assert c.put(f"/v1/portfoyler/{d1}/uyeler/{u2}", json={"notlar": "x"}).status_code == 409
        assert c.put(f"/v1/sozlesmeler/{z}", json={"notlar": "x"}).status_code == 409
    finally:
        api_main.app.dependency_overrides.clear()
