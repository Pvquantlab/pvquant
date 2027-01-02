"""v2.519 (P7a) — alarm: kural bazlı sıklık, alıcı/kanal, yeni kurallar (takvim son tarihi, PTF düşük saat, arıza sayacı, teminat/avans
hatırlatması), kgup_teslim_gecikti «bildirildi» beyanı, webhook alarm.yeni; API alıcı alanı. DB'siz (saf fonksiyonlar + monkeypatch)."""
from datetime import date

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from pvquant.services import alarm_service as al
from pvquant.services import webhook_service


def _p(kurallar, esik=None, **pj):
    return {"id": "p1", "tenant_id": "t", "name": "Edikli GES", "params_json": {"alarm_kurallari": kurallar, "alarm_esik": esik or {}, **pj}}


def test_yeni_kurallar_secilebilir_ve_esikler():
    for k in ("takvim_son_tarih", "ptf_dusuk_saat", "ariza_sayaci_yaklasti", "teminat_hatirlatma", "avans_hatirlatma"):
        assert k in al.EK_KURALLAR and k in al.KURAL_ETIKET
    e = al.esikler(_p([], {"takvim_gun_once": 5}))
    assert e["takvim_gun_once"] == 5 and e["ptf_esik_tl_mwh"] == 0.0 and e["ariza_esik"] == 25


def test_kgup_teslim_gecikti_bildirildi_beyani(monkeypatch):
    p = _p(["kgup_teslim_gecikti"])
    kritik = al.ek_alarmlar(p, {"kgup_gecikti": True})
    assert kritik[0][1] == "kritik" and "15:30" in kritik[0][2] and "koşu" not in kritik[0][2]
    uyari = al.ek_alarmlar(p, {"kgup_gecikti": False, "kgup_bildirildi": False})
    assert uyari[0][1] == "uyari" and "PVQuant'a yüklenmedi" in uyari[0][2] and "beyanınız" in uyari[0][2]
    assert al.ek_alarmlar(p, {"kgup_gecikti": False, "kgup_bildirildi": True}) == []
    assert al.ek_alarmlar(p, {"kgup_gecikti": False}) == []          # beyan bilgisi yoksa (kontrol saatinden önce) sessiz

    # ── 01.01.2027: kontrol bildirim saati (15:30 TSİ) kapanmadan ÖNCE koşar — eski 15:35 kontrolü kapanıştan sonraydı ──
    from pvquant.ext.turkiye import kgup as kg
    from pvquant.services import kgup_arsiv_service, kgup_service
    assert al.KGUP_KONTROL_TSI == (15, 0) and al.KGUP_KONTROL_UTC == (12, 0)                       # Türkiye UTC+3 sabit
    assert kg.TESLIM_BAS <= al.KGUP_KONTROL_TSI < kg.TESLIM_SON == (15, 30)                        # pencere içinde, kapanıştan önce (iletideki «15:30» bu sabittir)
    # ileti: saat kapanmadıysa «kapandı» değil «kapanıyor (N dk kaldı)»; saat kapandıysa (gecikmiş koşu) eski metin aynen
    once_k = al.ek_alarmlar(p, {"kgup_gecikti": True, "kgup_kalan_dk": 30})
    assert once_k[0][1] == "kritik" and "15:30'da kapanıyor (30 dk kaldı)" in once_k[0][2] and "kapandı" not in once_k[0][2] and "koşu" not in once_k[0][2]
    once_u = al.ek_alarmlar(p, {"kgup_gecikti": False, "kgup_bildirildi": False, "kgup_kalan_dk": 30})
    assert once_u[0][1] == "uyari" and "15:30'da kapanıyor (30 dk kaldı)" in once_u[0][2] and "15:30'a kadar bildirin" in once_u[0][2]
    assert "PVQuant'a henüz yüklenmedi" in once_u[0][2] and "beyanınız" in once_u[0][2]
    assert "1 dakikadan az kaldı" in al.ek_alarmlar(p, {"kgup_gecikti": True, "kgup_kalan_dk": 0})[0][2]
    assert al.ek_alarmlar(p, {"kgup_gecikti": True, "kgup_kalan_dk": None}) == kritik
    assert al.ek_alarmlar(p, {"kgup_gecikti": False, "kgup_bildirildi": False, "kgup_kalan_dk": None}) == uyari
    assert al.ek_alarmlar(p, {"kgup_gecikti": False, "kgup_bildirildi": True, "kgup_kalan_dk": 30}) == []
    # bağlam: saat kapısı 15:30 değil kontrol saati (15:00) — 15:30'dan ÖNCE tetiklenir; pencere ext.turkiye.kgup.teslim_durumu'ndan
    sorgu = []
    kosu = {"var": None}
    arsiv = {"satir": []}
    monkeypatch.setattr(kgup_service, "kaynak_kosu_df", lambda tid, pid, gun: (sorgu.append(gun) or None, kosu["var"]))
    monkeypatch.setattr(kgup_arsiv_service, "listele", lambda tid, pid, gun: arsiv["satir"])
    yuk = _p(["kgup_teslim_gecikti"], segment="lisansli_serbest")

    def an(saat: str) -> pd.Timestamp:
        return pd.Timestamp(f"2027-01-04 {saat}", tz="Europe/Istanbul")

    assert al.kgup_teslim_baglam("t", yuk, an("14:59")) == {"kgup_gecikti": False} and sorgu == []          # kontrol saatinden önce sessiz, sorgu yok
    assert al.kgup_teslim_baglam("t", yuk, an("15:00")) == {"kgup_gecikti": True, "kgup_kalan_dk": 30}       # tahmin yok → kritik, 30 dk var
    assert sorgu == [date(2027, 1, 5)]                                                                        # yarının programı
    assert al.kgup_teslim_baglam("t", yuk, pd.Timestamp("2027-01-04 12:00", tz="UTC")) == {"kgup_gecikti": True, "kgup_kalan_dk": 30}   # işçi saati UTC
    assert al.kgup_teslim_baglam("t", yuk, an("15:29"))["kgup_kalan_dk"] == 1
    assert al.kgup_teslim_baglam("t", yuk, an("15:35")) == {"kgup_gecikti": True, "kgup_kalan_dk": None}     # gecikmiş koşu: saat kapandı
    kosu["var"] = {"run_id": "r1"}
    assert al.kgup_teslim_baglam("t", yuk, an("15:00")) == {"kgup_gecikti": False, "kgup_kalan_dk": 30, "kgup_bildirildi": False}
    arsiv["satir"] = [{"kaynak": "oneri"}, {"kaynak": "musteri"}]
    assert al.kgup_teslim_baglam("t", yuk, an("15:00")) == {"kgup_gecikti": False, "kgup_kalan_dk": 30, "kgup_bildirildi": True}
    n = len(sorgu)
    for seg in ("lisanssiz_dagitim", None):                                                                  # program yükümlülüğü yok / segment seçilmedi → sessiz
        assert al.kgup_teslim_baglam("t", _p(["kgup_teslim_gecikti"], segment=seg), an("15:00")) == {"kgup_gecikti": False}
    assert len(sorgu) == n
    # uçtan uca: zamanlayıcı işi (kgup_kontrol) 15:00 bağlamıyla «kapanıyor» iletisini yazar; bağlam okunamazsa alarm düşmez

    class _Oturum:
        def __enter__(self): return self
        def __exit__(self, *a): return False

    yazilan = []
    monkeypatch.setattr(al, "tenant_baglami", lambda tid: _Oturum())
    monkeypatch.setattr(al, "_kaydet_ve_gonder", lambda s, tid, pid, rule, msg, severity="warning", plant=None: yazilan.append((rule, severity, msg)))
    arsiv["satir"] = []
    monkeypatch.setattr(al, "kgup_teslim_baglam", lambda tid, pl, _asil=al.kgup_teslim_baglam: _asil(tid, pl, an("15:00")))
    assert al.kgup_kontrol(yuk) == {"durum": "ok", "kural": "kgup_teslim_gecikti", "tetiklenen": ["kgup_teslim_gecikti"]}
    assert yazilan == [("kgup_teslim_gecikti", "warning", once_u[0][2])]
    monkeypatch.setattr(al, "kgup_teslim_baglam", lambda tid, pl: (_ for _ in ()).throw(RuntimeError("db")))
    assert al._baglam("t", yuk, ["kgup_teslim_gecikti"]) == {"kgup_gecikti": False} and al.kgup_kontrol(yuk)["tetiklenen"] == []


def test_ptf_dusuk_saat_mesaj_ve_baglam():
    p = _p(["ptf_dusuk_saat"])
    r = al.ek_alarmlar(p, {"ptf_dusuk_saatler": [11, 12, 13], "ptf_esik_kullanilan": 0.0, "ptf_yarin": "2026-11-02"})
    assert r[0][1] == "uyari" and "3 saatte" in r[0][2] and "PTF ≤ 0" in r[0][2] and "11:00, 12:00, 13:00" in r[0][2]
    assert "yarın (2 Kas 2026 Pzt)" in r[0][2]                                       # tarih müşteri biçiminde, ISO değil
    assert al.ek_alarmlar(p, {"ptf_dusuk_saatler": []}) == []
    # bağlam: sahte fiyat — 24 saat, 10–13 arası PTF 0, 14 senaryo (sayılmaz)
    def fiyatlar(idx):
        f = pd.DataFrame(index=idx, data={"ptf": 1500.0, "smf": float("nan"), "yon": None, "kaynak": "epias_gop"})
        saat = idx.tz_convert("Europe/Istanbul").hour
        f.loc[(saat >= 10) & (saat <= 13), "ptf"] = 0.0
        f.loc[saat == 14, ["ptf", "kaynak"]] = [-5.0, "senaryo"]
        return f
    b = al.ptf_baglam(p, bugun=date(2026, 11, 1), fiyatlar=fiyatlar)
    assert b["ptf_dusuk_saatler"] == [10, 11, 12, 13] and b["ptf_yarin"] == "2026-11-02" and b["ptf_veri_saat"] == 23 and not b["ptf_v_ile"]
    # YEKDEM'de eşik 0 → V = 10,8 ¢/kWh × 10 × 34 TL = 3672 TL/MWh; 1500 < V → 23 EPİAŞ saatinin hepsi
    py = _p(["ptf_dusuk_saat"], segment="lisansli_yekdem", tarife={"tip": "yekdem", "usd_cent_kwh": 10.8, "kur_tl_usd": 34.0})
    by = al.ptf_baglam(py, bugun=date(2026, 11, 1), fiyatlar=fiyatlar)
    assert by["ptf_v_ile"] and abs(by["ptf_esik_kullanilan"] - 3672.0) < 1e-6 and len(by["ptf_dusuk_saatler"]) == 23
    # kullanıcı eşiği (serbest): PTF < 100 → yalnız 0'lar
    bs = al.ptf_baglam(_p(["ptf_dusuk_saat"], {"ptf_esik_tl_mwh": 100}), bugun=date(2026, 11, 1), fiyatlar=fiyatlar)
    assert bs["ptf_dusuk_saatler"] == [10, 11, 12, 13] and "PTF < 100" in al.ek_alarmlar(_p(["ptf_dusuk_saat"]), bs)[0][2]


def test_sayac_eksik_saat_kurali():
    """v2.526 (P7b): vadesi gelen ama yüklenmemiş sayaç saati eşiği aşınca uyarı; eşik doğrulaması 1–744."""
    assert "sayac_eksik_saat" in al.EK_KURALLAR and al.ESIK_VARSAYILAN["sayac_eksik_esik_saat"] == 24 and al.KURAL_ETIKET["sayac_eksik_saat"] == "Sayaç verisi eksik"
    p = _p(["sayac_eksik_saat"], {"sayac_eksik_esik_saat": 12})
    r = al.ek_alarmlar(p, {"sayac_eksik_saat": 20, "sayac_vadesi_gelen": 100, "sayac_eksik_donem": "2026-11 (bu ay)"})
    assert r[0][0] == "sayac_eksik_saat" and r[0][1] == "uyari" and "100 sayaç saatinden 20 saat" in r[0][2] and "eşik 12" in r[0][2] and "2026-11" in r[0][2]
    assert al.ek_alarmlar(p, {"sayac_eksik_saat": 11}) == [] and al.ek_alarmlar(p, {"sayac_eksik_saat": None}) == [] and al.ek_alarmlar(p, {}) == []
    for kotu in ({"sayac_eksik_esik_saat": 0}, {"sayac_eksik_esik_saat": 745}):
        with pytest.raises(ValueError, match="sayac_eksik_esik_saat"):
            al.kural_ayarla("t", "p", ["sayac_eksik_saat"], kotu)


def test_ariza_sayaci_ve_hatirlatma_mesajlari():
    p = _p(["ariza_sayaci_yaklasti"], {"ariza_esik": 20})
    r = al.ek_alarmlar(p, {"ariza_sayisi_ay": 22})
    assert r[0][1] == "uyari" and "22" in r[0][2] and "eşiği 20" in r[0][2]
    assert al.ek_alarmlar(p, {"ariza_sayisi_ay": 19}) == [] and al.ek_alarmlar(p, {"ariza_sayisi_ay": None}) == []
    p2 = _p(["teminat_hatirlatma", "avans_hatirlatma"])
    assert al.ek_alarmlar(p2, {}) == []                                                     # zamanlayıcı tetiklemeden sessiz
    t = al.ek_alarmlar(p2, {"hatirlatma": "teminat_hatirlatma"})
    assert [x[0] for x in t] == ["teminat_hatirlatma"] and t[0][1] == "bilgi" and "10:30" in t[0][2] and "11:00" in t[0][2]
    a = al.ek_alarmlar(p2, {"hatirlatma": "avans_hatirlatma"})
    assert [x[0] for x in a] == ["avans_hatirlatma"] and "15:00" in a[0][2] and "17:00" in a[0][2]


def test_takvim_alarmlari_olay_basina(monkeypatch):
    p = _p(["takvim_son_tarih"], {"takvim_gun_once": 3}, segment="lisansli_serbest")
    r = al.takvim_alarmlari(p, bugun=date(2026, 11, 13))   # Cuma: 14.11 itiraz sonucu (1 gün), 16.11 nihai (3 gün), 23.11 fatura (10 gün → dışarıda)
    kod = {m.split(" — ")[1].split(";")[0]: s for _, s, m in r}
    assert any("EPİAŞ itirazları" in k for k in kod) and any("Nihai uzlaştırma" in k for k in kod)
    assert all("Fatura düzenleme" not in k for k in kod)
    uy = next(m for _, s, m in r if "EPİAŞ itirazları" in m); assert uy.startswith("Edikli GES: 14 Kas 2026 Cmt 16:00 — ")
    assert next(s for _, s, m in r if "EPİAŞ itirazları" in m) == "uyari" and next(s for _, s, m in r if "Nihai" in m) == "bilgi"
    assert all("dayanak: " in m for _, _, m in r)
    assert al.takvim_alarmlari(_p(["takvim_son_tarih"], {"takvim_gun_once": 1}, segment="lisansli_serbest"), bugun=date(2026, 11, 20)) == []
    assert al.takvim_alarmlari(_p(["takvim_son_tarih"], {"takvim_gun_once": 3}), bugun=date(2026, 11, 13)) == []   # segment seçili değil → alarm yok


def test_hatirlatma_is_gunu_ve_segment(monkeypatch):
    cagri = []
    monkeypatch.setattr(al, "_tek_kural", lambda plant, kural, ek=None: cagri.append((kural, ek)))
    p = _p(["teminat_hatirlatma"], segment="lisansli_serbest")
    al.hatirlatma(p, "teminat", bugun=date(2026, 11, 2)); assert cagri == [("teminat_hatirlatma", {"hatirlatma": "teminat_hatirlatma"})]   # Pazartesi
    al.hatirlatma(p, "teminat", bugun=date(2026, 11, 1)); assert len(cagri) == 1                                                        # Pazar
    al.hatirlatma(p, "teminat", bugun=date(2027, 1, 1)); assert len(cagri) == 1                                                         # yılbaşı
    al.hatirlatma(_p(["teminat_hatirlatma"], segment="lisanssiz_dagitim"), "teminat", bugun=date(2026, 11, 2)); assert len(cagri) == 1  # lisanssız
    al.hatirlatma(_p([], segment="lisansli_serbest"), "teminat", bugun=date(2026, 11, 2)); assert len(cagri) == 1                        # seçili değil


def test_alicilar_ve_bildir(monkeypatch):
    monkeypatch.setenv("PVQ_ALARM_TO", "ops@ornek.com")
    p = _p([], alarm_alicilar=["sahip@ornek.com", " ops@ornek.com "])
    assert al.alicilar(p) == ["sahip@ornek.com", "ops@ornek.com"]
    monkeypatch.delenv("PVQ_ALARM_TO"); assert al.alicilar(_p([])) == []
    from pvquant.services import posta_service
    gonderilen = []; olaylar = []
    monkeypatch.setattr(posta_service, "gonder", lambda kime, konu, govde: gonderilen.append((kime, konu)) or False)
    monkeypatch.setattr(webhook_service, "gonder", lambda tid, olay, govde, plant_id=None, **k: olaylar.append((tid, olay, govde, plant_id)) or [])
    al._bildir(p, "ptf_dusuk_saat", "Edikli GES: yarın …", "warning")
    assert [k for k, _ in gonderilen] == ["sahip@ornek.com", "ops@ornek.com"] and gonderilen[0][1] == "[PVQuant] Yarın düşük fiyat saati"
    assert olaylar and olaylar[0][1] == "alarm.yeni" and olaylar[0][3] == "p1" and olaylar[0][2]["kural_adi"] == "Yarın düşük fiyat saati"
    assert "alarm.yeni" in webhook_service.OLAYLAR
    monkeypatch.setattr(webhook_service, "gonder", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("ağ")))
    al._bildir(p, "veri_gelmedi", "x", "warning")   # webhook hatası yükselmez


def test_isci_isleri_kayitli():
    """Yeni zamanlayıcı işleri iş adı sözlüğünde (müşteri yüzü) ve platform izleme listesinde; _mail kalıntısı yok."""
    from pvquant.services import isler_service, sistem_service
    for ad in ("iletisim_kontrol", "teminat_hatirlatma", "ptf_kontrol", "avans_hatirlatma"):
        assert ad in isler_service.ISIM_TR and any(x[0] == ad for x in sistem_service.IZLENEN_ISLER), ad
    assert not hasattr(al, "_mail")
    # 01.01.2027 — program bildirimi kontrolü 15:30 TSİ'den ÖNCE: cron saati sabitten türetilir (eski sabit 12:35 UTC satırı yok); zamanlayıcının
    # gerçek tetik anı yaz-kış 15:00 TSİ; iş etiketi ve arayüzdeki kural açıklaması aynı saati söyler
    import datetime as dt
    from pathlib import Path

    from apscheduler.triggers.cron import CronTrigger

    from pvquant.ext.turkiye import kgup as kg
    kok = Path(__file__).resolve().parents[1]
    isci = (kok / "apps" / "worker" / "main.py").read_text(encoding="utf-8")
    assert 'sch.add_job(_logla("kgup_teslim_kontrol", alarm_kgup_kontrol), "cron", hour=KGUP_KONTROL_UTC[0], minute=KGUP_KONTROL_UTC[1])' in isci
    assert "hour=12, minute=35" not in isci and 'sch = BlockingScheduler(timezone="UTC"' in isci
    tetik = CronTrigger(hour=al.KGUP_KONTROL_UTC[0], minute=al.KGUP_KONTROL_UTC[1], timezone="UTC")
    for gun in (dt.datetime(2027, 1, 4, tzinfo=dt.timezone.utc), dt.datetime(2027, 7, 5, tzinfo=dt.timezone.utc)):
        yerel = tetik.get_next_fire_time(None, gun).astimezone(al.IST)
        assert (yerel.hour, yerel.minute) == al.KGUP_KONTROL_TSI and (yerel.hour, yerel.minute) < kg.TESLIM_SON
        pencere = kg.teslim_durumu(pd.Timestamp(yerel))
        assert pencere["durum"] == "pencere_acik" and pencere["dakika_kaldi"] == 30   # tetik anında bildirim saati açık, 30 dk var
    saat = f"{al.KGUP_KONTROL_TSI[0]:02d}:{al.KGUP_KONTROL_TSI[1]:02d}"
    assert isler_service.ISIM_TR["kgup_teslim_kontrol"] == f"Program bildirimi kontrolü ({saat})"
    assert any(x[0] == "kgup_teslim_kontrol" for x in sistem_service.IZLENEN_ISLER)
    tsx = kok / "web" / "src" / "features" / "santralim" / "Santralim.tsx"
    if tsx.is_file():   # yalnız arka uç kopyasında arayüz kaynağı yoktur
        satir = next(x for x in tsx.read_text(encoding="utf-8").splitlines() if x.lstrip().startswith("kgup_teslim_gecikti: () =>"))
        assert f"Kontrol: her gün {saat}" in satir and "15:35" not in satir and "15:30'da kapanmadan önce" in satir


def test_kural_ayarla_dogrulama_db_dokunmadan():
    with pytest.raises(ValueError, match="takvim_gun_once"):
        al.kural_ayarla("t", "p", ["takvim_son_tarih"], {"takvim_gun_once": 45})
    with pytest.raises(ValueError, match="ariza_esik"):
        al.kural_ayarla("t", "p", [], {"ariza_esik": 0})
    with pytest.raises(ValueError, match="geçersiz"):
        al.kural_ayarla("t", "p", [], None, alicilar=["bozuk-adres"])
    with pytest.raises(ValueError, match="10"):
        al.kural_ayarla("t", "p", [], None, alicilar=[f"a{i}@x.com" for i in range(11)])
    d = al.kural_durumu({"params_json": {"alarm_alicilar": ["a@x.com", 3]}})
    assert d["alicilar"] == ["a@x.com"] and "ortam_alicisi" in d


@pytest.fixture()
def istemci(monkeypatch):
    import apps.api.main as api_main
    from apps.api.deps import gecerli_kullanici
    from pvquant.services import plant_service
    api_main.app.dependency_overrides[gecerli_kullanici] = lambda: {"sub": "u1", "tenant_id": "t", "role": "editor", "exp": 0}
    depo = {"params_json": {"alarm_kurallari": [], "alarm_alicilar": []}}
    monkeypatch.setattr(plant_service, "getir", lambda t, p: {"id": p, "name": "X", "params_json": depo["params_json"]})

    def birlestir(t, p, **a):
        depo["params_json"] = {**depo["params_json"], **a}; return depo["params_json"]
    monkeypatch.setattr(plant_service, "params_birlestir", birlestir)
    yield TestClient(api_main.app)
    api_main.app.dependency_overrides.clear()


def test_api_alicilar_ve_yeni_esikler(istemci):
    j = istemci.put("/v1/plants/p1/alarm-kurallari", json={"kurallar": ["takvim_son_tarih", "ptf_dusuk_saat"], "esik": {"takvim_gun_once": 5, "ptf_esik_tl_mwh": 250},
                                                            "alicilar": ["Sahip@Ornek.com"]}).json()
    assert j["secili"] == ["takvim_son_tarih", "ptf_dusuk_saat"] and j["esik"]["takvim_gun_once"] == 5 and j["esik"]["ptf_esik_tl_mwh"] == 250
    assert j["alicilar"] == ["sahip@ornek.com"]
    j2 = istemci.put("/v1/plants/p1/alarm-kurallari", json={"kurallar": ["takvim_son_tarih"], "esik": {}}).json()   # alicilar verilmedi → dokunulmaz
    assert j2["alicilar"] == ["sahip@ornek.com"] and j2["secili"] == ["takvim_son_tarih"]
    assert istemci.put("/v1/plants/p1/alarm-kurallari", json={"kurallar": [], "alicilar": ["x"]}).status_code == 422
    assert istemci.get("/v1/plants/p1/alarm-kurallari").json()["alicilar"] == ["sahip@ornek.com"]
