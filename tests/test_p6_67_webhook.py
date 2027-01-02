"""P6 6.7 — portföy webhook'ları. KT-701…703 ve 01_KABUL 6.7: açık abonelik, asgari sürümlü gövde, olay kimliği, imza doğrulama, tekrar, zaman aşımı,
geçici/kalıcı hata, yetki kaybı, abonelik kapanması ve hizmet kesintisinde ana hesabın sürmesi. YALNIZ sahte HTTP taşıyıcı; ağa gerçek istek çıkmaz."""
from __future__ import annotations

import json
import uuid
from datetime import date, datetime, timedelta, timezone

import pytest
from sqlalchemy import text

from pvquant.ext.platform.api_anahtar import webhook_dogrula
from pvquant.services import p6_webhook_service as wh

BUGUN = date(2026, 12, 15)
T0 = datetime(2027, 1, 10, 11, 0, tzinfo=timezone.utc)
ALANLAR = {"surum", "olay_kimligi", "tur", "zaman", "portfoy_kimligi", "baglanti"}


class Tasiyici:
    """Sahte HTTP taşıyıcı: verilen sırayla durum kodu döner ya da hata fırlatır; istekleri saklar."""
    def __init__(self, *yanitlar):
        self.yanitlar = list(yanitlar) or [200]; self.istekler = []

    def __call__(self, url, b, h):
        self.istekler.append((url, b, dict(h)))
        y = self.yanitlar.pop(0) if len(self.yanitlar) > 1 else self.yanitlar[0]
        if isinstance(y, Exception):
            raise y
        return y


# ------------------------------------------------------------------------------------------------ saf
def test_kt701_kt703_asgari_govde_ve_baglanti():
    pid = str(uuid.uuid4()); kid = str(uuid.uuid4())
    g = wh.govde_kur("portfoy.uyari", kid, T0, pid)
    assert set(g) == ALANLAR and g["surum"] == 1 and g["olay_kimligi"] == kid and g["tur"] == "portfoy.uyari" and g["zaman"] == "2027-01-10T11:00:00+00:00"
    metin = json.dumps(g, ensure_ascii=False).lower()
    for yasak in ("mw", "santral", "uye", "üye", "sozlesme", "sözleşme", "tutar", "tl", "eposta", "secret", "token", "anahtar", "key", "imza"):
        assert yasak not in metin.replace(kid.lower(), "").replace(pid.lower(), "").replace("portfoy_kimligi", "").replace("olay_kimligi", ""), yasak
    assert g["baglanti"] == f"/portfoyler?portfoy={pid}" and "://" not in g["baglanti"]                 # KT-703: uygulama içi yol → oturum ister; anahtar yok
    with pytest.raises(wh.WebhookHatasi):
        wh.govde_kur("tahmin.yeni", kid, T0, pid)


def test_sonuc_siniflari_ve_sinirli_yeniden_deneme():
    assert [wh.sinifla(k) for k in (200, 204, 0, 408, 429, 500, 503, 301, 400, 401, 404, 410)] == ["teslim"] * 2 + ["gecici"] * 5 + ["kalici"] * 5
    assert wh.AZAMI_DENEME == 4 and wh.BEKLEME_DK == (1, 5, 30)
    from pvquant.services import webhook_service as ws
    assert not set(wh.OLAYLAR) & set(ws.OLAYLAR)                                                         # eski abonelik olay listesi portföy olayı içeremez


# ------------------------------------------------------------------------------------------------ DB
@pytest.fixture(scope="module")
def dunya():
    from pvquant.db import sistem_baglami
    from pvquant.services import portfoy_varlik_service as pv
    from pvquant.services import webhook_service as ws
    from tests import p6_ortak as o
    o.sema_kur()
    with sistem_baglami() as s:
        top = o.kurulus_kur(s, "Örnek Toplayıcı 67", {"admin1": "admin", "admin2": "admin", "editor": "editor", "viewer": "viewer"})
        sah = o.kurulus_kur(s, "Güneş Tarım 67", {"admin": "admin"})
        dis = o.kurulus_kur(s, "Örnek Toplayıcı 67", {"admin1": "admin"})
        sah["plant"] = o.santral_kur(s, sah["tid"], "GES A", 1000.0)
        top["yerel"] = o.santral_kur(s, top["tid"], "Üye kaydı", 900.0)
    a1 = {"sub": top["kullanici"]["admin1"], "role": "admin"}; a2 = {"sub": top["kullanici"]["admin2"], "role": "admin"}
    top["pf"] = pv.portfoy_ekle(top["tid"], "P-AGG", "toplayici", "2026-01-01", aktor=a1)
    top["pf2"] = pv.portfoy_ekle(top["tid"], "P-İKİ", "ozel", "2026-01-01", aktor=a1)
    uid = pv.uyelik_ekle(top["tid"], top["pf"], top["yerel"], "2026-12-01", aktor=a1, bugun=BUGUN)
    pv.uyelik_karar(top["tid"], uid, "onaylandi", a2, bugun=BUGUN)
    top["kanca"] = ws.ekle(top["tid"], "https://alici.ornek-sentetik.invalid/kanca", None, ["tahmin.yeni"])
    top["kanca2"] = ws.ekle(top["tid"], "https://ikinci.ornek-sentetik.invalid/kanca", None, ["tahmin.yeni"])
    dis["kanca"] = ws.ekle(dis["tid"], "https://dis.ornek-sentetik.invalid/kanca", None, ["tahmin.yeni"])
    dis["pf"] = pv.portfoy_ekle(dis["tid"], "P-AGG", "toplayici", "2026-01-01", aktor={"sub": dis["kullanici"]["admin1"], "role": "admin"})
    yield {"top": top, "sah": sah, "dis": dis}
    o.temizle([top["tid"], sah["tid"], dis["tid"]])


def _akt(k, kim):
    return {"sub": k["kullanici"][kim], "role": {"admin1": "admin", "admin2": "admin", "admin": "admin", "editor": "editor", "viewer": "viewer"}[kim], "tenant_id": k["tid"]}


def _teslim(tid, olay_kimligi=None):
    from pvquant.db import bakim_baglami
    with bakim_baglami() as s:
        rows = s.execute(text("SELECT * FROM p6_webhook_teslim WHERE tenant_id = CAST(:t AS uuid) AND (CAST(:k AS text) IS NULL OR olay_kimligi = :k) ORDER BY olusturma_zamani, id"),
                         {"t": tid, "k": olay_kimligi}).fetchall()
    return [dict(r._mapping) for r in rows]


def test_db_acik_abonelik_olmadan_portfoy_olayi_gitmez_ve_yetki(dunya):
    from pvquant.services import webhook_service as ws
    t, dis = dunya["top"], dunya["dis"]
    # eski genel abonelik (tahmin.yeni) var; portföy aboneliği yok → kuyruk boş, eski yol da portföy olayı göndermez
    assert wh.kuyrukla(t["tid"], t["pf"], "portfoy.uyari", str(uuid.uuid4()), T0) == 0 and _teslim(t["tid"]) == []
    tas = Tasiyici(200)
    assert ws.gonder(t["tid"], "portfoy.uyari", {"x": 1}, post=tas) == [] and tas.istekler == []
    with pytest.raises(wh.WebhookYetki):
        wh.abone_ol(t["tid"], _akt(t, "editor"), t["pf"], t["kanca"]["id"], ["portfoy.uyari"])
    with pytest.raises(wh.WebhookHatasi):
        wh.abone_ol(t["tid"], _akt(t, "admin1"), t["pf"], t["kanca"]["id"], ["tahmin.yeni"])
    with pytest.raises(wh.WebhookHatasi):
        wh.abone_ol(t["tid"], _akt(t, "admin1"), t["pf"], t["kanca"]["id"], [])
    with pytest.raises(wh.WebhookYok):
        wh.abone_ol(t["tid"], _akt(t, "admin1"), t["pf"], dis["kanca"]["id"], ["portfoy.uyari"])           # başka kuruluşun hedefi «yok»
    a = wh.abone_ol(t["tid"], _akt(t, "admin1"), t["pf"], t["kanca"]["id"], ["portfoy.uyari", "portfoy.sonuc"])
    assert a["aktif"] and a["olaylar"] == ["portfoy.sonuc", "portfoy.uyari"] and "secret" not in json.dumps(a)
    assert wh.kuyrukla(t["tid"], t["pf2"], "portfoy.uyari", str(uuid.uuid4()), T0) == 0                    # abonelik portföye özeldir
    t["abonelik"] = a


def test_db_kt701_imzali_teslim_olay_kimligi_tekilleme_ve_kayit(dunya):
    t = dunya["top"]; kid = str(uuid.uuid4())
    assert wh.kuyrukla(t["tid"], t["pf"], "portfoy.uyari", kid, T0) == 1
    assert wh.kuyrukla(t["tid"], t["pf"], "portfoy.uyari", kid, T0 + timedelta(minutes=1)) == 0             # aynı olay kimliği ikinci kez kuyruklanmaz
    tas = Tasiyici(200)
    r = wh.teslim_et(t["tid"], T0, tas)
    assert r["islenen"] == 1 and r["sonuc"] == {"teslim_edildi": 1} and len(tas.istekler) == 1
    url, b, h = tas.istekler[0]
    govde = json.loads(b)
    assert url == "https://alici.ornek-sentetik.invalid/kanca" and set(govde) == ALANLAR and govde["olay_kimligi"] == kid and h["X-PVQ-Event"] == "portfoy.uyari"
    assert webhook_dogrula(t["kanca"]["secret"], b, h, simdi=int(T0.timestamp())) is True                    # alıcı imzayı doğrular
    assert webhook_dogrula("whsec_yanlis", b, h, simdi=int(T0.timestamp())) is False
    assert webhook_dogrula(t["kanca"]["secret"], b + b" ", h, simdi=int(T0.timestamp())) is False
    k = _teslim(t["tid"], kid)[0]
    assert k["durum"] == "teslim_edildi" and k["deneme"] == 1 and k["son_durum_kodu"] == 200 and k["govde_surumu"] == 1
    assert t["kanca"]["secret"] not in json.dumps(k, default=str) and "whsec_" not in json.dumps(k, default=str)   # sır teslim kaydında yok
    assert wh.teslim_et(t["tid"], T0 + timedelta(hours=1), tas)["islenen"] == 0 and len(tas.istekler) == 1  # teslim edilen yeniden gönderilmez
    g = wh.gorunum(t["tid"], t["pf"])
    assert g["teslimler"][0]["durum_adi"] == "teslim edildi" and g["tasiyici_acik"] is False and set(g["govde_ornegi"]) == ALANLAR


def test_db_gecici_hata_zaman_asimi_sinirli_tekrar_ve_kalici_hata(dunya):
    t = dunya["top"]; kid = str(uuid.uuid4())
    wh.kuyrukla(t["tid"], t["pf"], "portfoy.sonuc", kid, T0)
    tas = Tasiyici(503, 0, TimeoutError("sentetik zaman aşımı"), 500)
    assert wh.teslim_et(t["tid"], T0, tas)["sonuc"] == {"yeniden_denenecek": 1}
    k = _teslim(t["tid"], kid)[0]
    assert k["deneme"] == 1 and k["son_durum_kodu"] == 503 and k["sonraki_deneme"] == T0 + timedelta(minutes=1)
    assert wh.teslim_et(t["tid"], T0 + timedelta(seconds=30), tas)["islenen"] == 0                           # bekleme dolmadan denenmez
    assert wh.teslim_et(t["tid"], T0 + timedelta(minutes=1), tas)["sonuc"] == {"yeniden_denenecek": 1}       # ulaşılamadı (0)
    assert _teslim(t["tid"], kid)[0]["sonraki_deneme"] == T0 + timedelta(minutes=6)
    assert wh.teslim_et(t["tid"], T0 + timedelta(minutes=6), tas)["sonuc"] == {"yeniden_denenecek": 1}       # zaman aşımı (taşıyıcı hata fırlattı)
    k3 = _teslim(t["tid"], kid)[0]
    assert k3["deneme"] == 3 and k3["son_durum_kodu"] == 0 and k3["sonraki_deneme"] == T0 + timedelta(minutes=36)
    assert wh.teslim_et(t["tid"], T0 + timedelta(minutes=36), tas)["sonuc"] == {"kalici_hata": 1}            # dördüncü deneme: sınır
    k4 = _teslim(t["tid"], kid)[0]
    assert k4["durum"] == "kalici_hata" and k4["deneme"] == 4 and len(tas.istekler) == 4
    assert wh.teslim_et(t["tid"], T0 + timedelta(days=1), tas)["islenen"] == 0 and len(tas.istekler) == 4    # sınırdan sonra yeniden deneme yok
    kid2 = str(uuid.uuid4()); wh.kuyrukla(t["tid"], t["pf"], "portfoy.sonuc", kid2, T0)
    tas2 = Tasiyici(410)
    assert wh.teslim_et(t["tid"], T0, tas2)["sonuc"] == {"kalici_hata": 1} and _teslim(t["tid"], kid2)[0]["deneme"] == 1   # kalıcı hata tek denemede biter


def test_db_kt702_yetki_kaybi_kuyruktaki_icerigi_gondermez(dunya, monkeypatch):
    from pvquant.services import p6_erisim_service as es
    t, sah = dunya["top"], dunya["sah"]
    monkeypatch.setenv("PVQ_P6_KURULUSLAR_ARASI", "1")
    izin = es.talep_ac(t["tid"], _akt(t, "editor"), t["pf"], kaynak_eposta=sah["eposta"]["admin"], santral_tanimi="GES A", amac="Portföy programı ve aylık inceleme",
                       alanlar=["olcum", "tahmin"], gecerli_bas="2026-12-01", gecerli_bit="2027-02-01", hedef_plant_id=t["yerel"], gun=BUGUN)
    es.karar_ver(sah["tid"], _akt(sah, "admin"), izin["id"], "onaylandi", kaynak_plant_id=sah["plant"], veri_bas="2026-12-08")
    monkeypatch.setattr(es, "bugun", lambda gun=None: gun or BUGUN)
    k1, k2, k3 = (str(uuid.uuid4()) for _ in range(3))
    wh.kuyrukla(t["tid"], t["pf"], "portfoy.sonuc", k1, T0, [izin["id"]])
    tas = Tasiyici(200)
    assert wh.teslim_et(t["tid"], T0, tas)["sonuc"] == {"teslim_edildi": 1}                                  # izin geçerliyken gider
    wh.kuyrukla(t["tid"], t["pf"], "portfoy.sonuc", k2, T0, [izin["id"]])
    wh.kuyrukla(t["tid"], t["pf"], "portfoy.uyari", k3, T0)                                                 # izne dayanmayan olay
    es.iptal_et(sah["tid"], _akt(sah, "admin"), izin["id"])                                                 # olay kuyruktayken izin geri çekildi
    r = wh.teslim_et(t["tid"], T0, tas)
    assert r["sonuc"] == {"yetki_sona_erdi": 1, "teslim_edildi": 1} and len(tas.istekler) == 2
    assert _teslim(t["tid"], k2)[0]["durum"] == "yetki_sona_erdi" and _teslim(t["tid"], k2)[0]["deneme"] == 0
    assert all(json.loads(b)["olay_kimligi"] != k2 for _, b, _ in tas.istekler)                             # içerik gönderilmedi
    assert next(x for x in wh.teslimler(t["tid"], t["pf"]) if x["olay_kimligi"] == k2)["durum_adi"] == "yetki sona erdi"
    # kuruluşlar arası ayar kapanırsa izne dayanan teslim de durur
    k4 = str(uuid.uuid4()); wh.kuyrukla(t["tid"], t["pf"], "portfoy.sonuc", k4, T0, [str(uuid.uuid4())])
    monkeypatch.delenv("PVQ_P6_KURULUSLAR_ARASI")
    assert wh.teslim_et(t["tid"], T0, tas)["sonuc"] == {"yetki_sona_erdi": 1}


def test_db_abonelik_kapanmasi_tasiyici_kapali_ve_kesintide_ana_hesap_surer(dunya, monkeypatch):
    t = dunya["top"]
    monkeypatch.delenv("PVQ_P6_WEBHOOK_TESLIM", raising=False)
    k1 = str(uuid.uuid4()); wh.kuyrukla(t["tid"], t["pf"], "portfoy.uyari", k1, T0)
    assert wh.teslim_et(t["tid"], T0)["sonuc"] == {"tasiyici_kapali": 1} and wh.teslim_et(t["tid"], T0)["tasiyici"] == "kapalı"   # ayar kapalı: ağa istek yok
    k2 = str(uuid.uuid4()); wh.kuyrukla(t["tid"], t["pf"], "portfoy.uyari", k2, T0)
    with pytest.raises(wh.WebhookYetki):
        wh.kapat(t["tid"], _akt(t, "editor"), t["pf"], t["abonelik"]["id"])
    assert wh.kapat(t["tid"], _akt(t, "admin2"), t["pf"], t["abonelik"]["id"])["aktif"] is False
    tas = Tasiyici(200)
    assert wh.teslim_et(t["tid"], T0, tas)["sonuc"] == {"abonelik_kapali": 1} and tas.istekler == []          # kapanan aboneliğin kuyruğu gönderilmez
    assert wh.kuyrukla(t["tid"], t["pf"], "portfoy.uyari", str(uuid.uuid4()), T0) == 0
    # hizmet kesintisi: kuyruklama hatası çağırana çıkmaz
    monkeypatch.setattr(wh, "_kuyrukla", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("sentetik kesinti")))
    assert wh.kuyrukla(t["tid"], t["pf"], "portfoy.uyari", str(uuid.uuid4()), T0) == 0


def test_db_bildirim_taramasi_webhook_kesintisinde_surer_ve_olay_basina_bir_kayit(dunya, monkeypatch):
    """6.6 → 6.7 bağı: yeni bildirim başına bir olay; yeniden tarama yeni olay üretmez; webhook kesintisi taramayı düşürmez; gövde uyarı ayrıntısı taşımaz."""
    from pvquant.db import sistem_baglami
    from pvquant.services import p6_bildirim_service as bs
    from pvquant.services import p6_program_service as prs
    t = dunya["top"]
    monkeypatch.setenv("PVQ_P6_SENTETIK_PROFIL", "1")
    simdi = datetime(2027, 1, 10, 11, 0, tzinfo=timezone.utc)                                               # 14:00 TSİ
    monkeypatch.setattr(prs, "karsilastirma", lambda *a, **k: {"durum": "ok", "birimler": [{"uevcb": "001", "durum": "ok", "mutlak_fark_mwh": 9.0, "hesaplanan_mwh": 100.0}]})
    with sistem_baglami() as s:
        s.execute(text("INSERT INTO olay(tenant_id, plant_id, tur, baslangic, etkilenen_kw, neden, durum) VALUES(CAST(:t AS uuid), CAST(:p AS uuid), 'ariza', :b, 31000, 'sentetik', 'acik')"),
                  {"t": t["tid"], "p": t["yerel"], "b": simdi - timedelta(minutes=20)})
    wh.abone_ol(t["tid"], _akt(t, "admin1"), t["pf"], t["kanca2"]["id"], ["portfoy.uyari"])
    once = len(_teslim(t["tid"]))
    gercek = wh._kuyrukla
    monkeypatch.setattr(wh, "_kuyrukla", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("sentetik kesinti")))
    r0 = bs.tara(t["tid"], t["pf2"], simdi)                                                                  # kesinti sırasında tarama: hesap sürer
    assert r0["etkin"] and r0["yeni"] == 1 and len(_teslim(t["tid"])) == once
    monkeypatch.setattr(wh, "_kuyrukla", gercek)
    r = bs.tara(t["tid"], t["pf"], simdi)
    assert r["yeni"] == 2 and len(_teslim(t["tid"])) == once + 2                                            # program farkı + dâhilî bilgi
    assert bs.tara(t["tid"], t["pf"], simdi + timedelta(minutes=5))["suren"] == 2 and len(_teslim(t["tid"])) == once + 2
    tas = Tasiyici(200)
    assert wh.teslim_et(t["tid"], simdi, tas)["sonuc"] == {"teslim_edildi": 2}
    for url, b, _ in tas.istekler:
        g = json.loads(b)
        assert url.startswith("https://ikinci.") and set(g) == ALANLAR and g["tur"] == "portfoy.uyari"
        assert "31" not in b.decode().replace(g["olay_kimligi"], "").replace(g["portfoy_kimligi"], "").replace(g["zaman"], "") and "Üye kaydı" not in b.decode()   # KT-701


def test_db_api_yalniz_yonetici_ve_kurulus_ayrimi(dunya):
    from tests import p6_ortak as o
    t, dis = dunya["top"], dunya["dis"]
    app = o.uygulama(); yol = f"/v1/portfoyler/{t['pf']}/webhook"
    adm = o.Istemci(app, t["tid"], "admin", t["kullanici"]["admin1"])
    g = adm.get(yol)
    assert g.status_code == 200 and len(g.json()["abonelikler"]) == 2 and "secret" not in g.text and "whsec_" not in g.text
    assert o.Istemci(app, t["tid"], "editor", t["kullanici"]["editor"]).get(yol).status_code == 403
    assert o.Istemci(app, t["tid"], "viewer", t["kullanici"]["viewer"]).post(yol + "/teslim").status_code == 403
    assert o.Istemci(app, dis["tid"], "admin", dis["kullanici"]["admin1"]).get(yol).status_code == 404         # aynı adlı başka kuruluş
    assert adm.post(yol + "/abonelikler", json={"webhook_id": dis["kanca"]["id"], "olaylar": ["portfoy.uyari"]}).status_code == 404
    assert adm.post(yol + "/abonelikler", json={"webhook_id": t["kanca"]["id"], "olaylar": ["alarm.yeni"]}).status_code == 422
    y = adm.post(yol + "/abonelikler", json={"webhook_id": t["kanca"]["id"], "olaylar": ["portfoy.sonuc"]})
    assert y.status_code == 200 and y.json()["aktif"] is True and y.json()["olaylar"] == ["portfoy.sonuc"]
    assert adm.post(yol + "/teslim").json()["tasiyici"] == "kapalı"                                           # uçtan gerçek taşıyıcı varsayılan kapalı
    assert adm.post(f"{yol}/abonelikler/{y.json()['id']}/kapat").json()["aktif"] is False
    from pvquant.db import tenant_baglami
    with tenant_baglami(dis["tid"]) as s:
        assert s.execute(text("SELECT count(*) FROM p6_webhook_teslim")).scalar() == 0 and s.execute(text("SELECT count(*) FROM p6_webhook_abonelik")).scalar() == 0


def test_db_sonuc_olayi_program_kaydindan_bir_kez_kuyruklanir(dunya):
    """«portfoy.sonuc»: yeni sonuç kaydı başına bir olay (kayıt kimliğinden türetilir); aynı kayıt ikinci kez kuyruklanmaz; abonelik yoksa 0."""
    t = dunya["top"]
    a = wh.abone_ol(t["tid"], _akt(t, "admin1"), t["pf2"], t["kanca"]["id"], ["portfoy.sonuc"])
    kayit = str(uuid.uuid4())
    assert wh.sonuc_olayi(t["tid"], t["pf2"], kayit, T0) == 1 and wh.sonuc_olayi(t["tid"], t["pf2"], kayit, T0) == 0
    k = [x for x in _teslim(t["tid"]) if str(x["portfoy_id"]) == t["pf2"] and x["olay_turu"] == "portfoy.sonuc"]
    assert len(k) == 1 and k[0]["dayanak_izinler"] == [] and set(k[0]["govde_json"]) == ALANLAR and kayit not in json.dumps(k[0]["govde_json"])
    wh.kapat(t["tid"], _akt(t, "admin1"), t["pf2"], a["id"])
    assert wh.sonuc_olayi(t["tid"], t["pf2"], str(uuid.uuid4()), T0) == 0
