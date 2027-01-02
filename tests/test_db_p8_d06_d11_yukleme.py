"""Paket 5 (D06-01, D06-02, D11-01, D11-02) — veri yükleme, GERÇEK API + TimescaleDB. Yalnız sentetik veri.

Kaynak: KANIT/D06_12/06_Olcum (DB05, DB07, Y02–Y04) ve 11_Ilk_Musteri (d11_yuru.py, d11_tarih_saat.py). Beklenenler girdiden ve pandas
ile ayrıca hesaplanır; ürün çıktısından kopyalanmaz. Her test kendi kuruluşunu kurar ve siler; başka kuruluşun satırına dokunmaz."""
from __future__ import annotations

import io
import uuid

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

import apps.api.main as api_main
from apps.api.deps import gecerli_kullanici
from pvquant.db import bakim_baglami, sistem_baglami
from pvquant.services import damga_service, ingest_service
from pvquant.services import yanit_onbellegi as yo

TZ = "Europe/Istanbul"
SAATLER_UTC = ["2026-06-30 07:00", "2026-06-30 08:00", "2026-06-30 09:00", "2026-06-30 10:00", "2026-06-30 11:00", "2026-06-30 12:00"]
A = [100, 200, 0, 400, 300, 100]
C = [100, 200, 0, 450, 300, 100]


def _csv(guc, zaman=SAATLER_UTC):
    return ("ts_utc,power_kw\n" + "".join(f"{t},{g}\n" for t, g in zip(zaman, guc))).encode()


class _Ortam:
    """İki kuruluş, birer santral (+ birinci kuruluşta ikinci santral ve bir portföy). Kimlik, bağımlılık geçersiz kılma ile değiştirilir."""

    def __init__(self):
        self.t1, self.t2 = str(uuid.uuid4()), str(uuid.uuid4())
        self.p1, self.p1b, self.p2 = str(uuid.uuid4()), str(uuid.uuid4()), str(uuid.uuid4())
        self.kim = {"sub": str(uuid.uuid4()), "tenant_id": self.t1, "role": "admin", "exp": 0}
        with sistem_baglami() as s:
            for t, ad in ((self.t1, "p8-d06-bir"), (self.t2, "p8-d06-iki")):
                s.execute(text("INSERT INTO tenants(id, name, status) VALUES(:t, :a, 'active')"), {"t": t, "a": ad})
            for p, t, ad in ((self.p1, self.t1, "Yükleme GES"), (self.p1b, self.t1, "Yükleme GES 2"), (self.p2, self.t2, "Öteki GES")):
                s.execute(text("INSERT INTO plants(id, tenant_id, name, capacity_kwp, ac_limit_kw, lat, lon, tz, params_json) "
                               "VALUES(:p, :t, :a, 1000, 1000, 37.87, 32.49, :tz, '{}'::jsonb)"), {"p": p, "t": t, "a": ad, "tz": TZ})
        api_main.app.dependency_overrides[gecerli_kullanici] = lambda: dict(self.kim)
        self.c = TestClient(api_main.app, raise_server_exceptions=False)

    def kurulus(self, t):
        self.kim["tenant_id"] = t

    def yukle(self, pid, govde, ad="o.csv", uc="scada", **alan):
        return self.c.post(f"/v1/plants/{pid}/{uc}", files={"dosya": (ad, govde, "text/csv")}, data={"source_timezone": "UTC", **alan})

    def satirlar(self, pid):
        with sistem_baglami() as s:
            return pd.read_sql(text("SELECT ts_utc, power_kw, energy_kwh, poa_wm2, flag, batch_id FROM scada_hourly WHERE plant_id=:p ORDER BY 1"),
                               s.connection(), params={"p": pid}, parse_dates=["ts_utc"])

    def parti(self, pid):
        with sistem_baglami() as s:
            return int(s.execute(text("SELECT count(*) FROM ingestion_batches WHERE plant_id=:p"), {"p": pid}).scalar())

    def kapat(self):
        api_main.app.dependency_overrides.pop(gecerli_kullanici, None)
        with bakim_baglami() as s:
            var = {r[0] for r in s.execute(text("SELECT table_name FROM information_schema.columns WHERE column_name='tenant_id' AND table_schema='public'"))}
            for tablo in ("denetim_kaydi", "audit_log", "scada_hourly", "ingestion_batches", "portfoy_uyelik", "portfoy", "plants"):
                if tablo in var:
                    s.execute(text(f"DELETE FROM {tablo} WHERE tenant_id IN (:a, :b)"), {"a": self.t1, "b": self.t2})
            s.execute(text("DELETE FROM tenants WHERE id IN (:a, :b)"), {"a": self.t1, "b": self.t2})


@pytest.fixture
def ortam():
    o = _Ortam()
    try:
        yield o
    finally:
        o.kapat()


@pytest.fixture
def onbellek(tmp_path, monkeypatch):
    monkeypatch.setenv("PVQ_YANIT_ONBELLEK", "1")
    monkeypatch.setenv("PVQ_YANIT_ONBELLEK_DIZIN", str(tmp_path / "onb"))
    yo.temizle()
    yield
    yo.temizle()


def _detay(y):
    d = y.json().get("detail")
    return d if isinstance(d, str) else str(d)


# ------------------------------------------------------------------ D11-02 / D06-01: açıklamalı 422, sıfır yazım
@pytest.mark.parametrize("ad,govde,beklenen", [
    ("bos.csv", b"", "Dosya boş"),
    ("yalniz_baslik.csv", b"zaman,guc\n", "yalnız başlık satırı var"),
    ("yalniz_baslik_urun.csv", b"ts_utc,power_kw\n", "yalnız başlık satırı var"),
    ("hepsi_isaretli.csv", _csv([5000, 5100, 5200, 5300, 5400, 5500]), "hiçbiri kullanılabilir ölçüm değil"),
    ("gece_uretimi.csv", _csv([300, 300, 310, 320, 300, 310], zaman=[f"2026-06-30 {h:02d}:00" for h in (21, 22, 23)] + [f"2026-07-01 {h:02d}:00" for h in (0, 1, 2)]), "hiçbiri kullanılabilir ölçüm değil"),
])
def test_db_gecersiz_dosya_turkce_422_ve_sifir_yazim(ortam, ad, govde, beklenen):
    """Eski: yalnız başlık → önizleme 200, kayıt 500 «Internal Server Error» (KANIT/11); hepsi işaretli dosya 200 ve işaretli satırlar yazılırdı."""
    y = ortam.yukle(ortam.p1, govde, ad=ad)
    assert y.status_code == 422, (y.status_code, y.text[:300])
    assert beklenen in _detay(y) and "Internal Server Error" not in y.text and "Traceback" not in y.text
    assert len(ortam.satirlar(ortam.p1)) == 0 and ortam.parti(ortam.p1) == 0, "tek satır ve parti kaydı yazılmadı"
    if ad in ("bos.csv", "yalniz_baslik.csv", "yalniz_baslik_urun.csv"):
        pv = ortam.yukle(ortam.p1, govde, ad=ad, uc="scada/preview")
        assert pv.status_code == 422 and beklenen in _detay(pv), "önizleme ile kayıt aynı şeyi söyler"


def test_db_eslenemeyen_zaman_sutunu_sihirbaz_secimiyle_422_ve_sifir_yazim(ortam):
    govde = ("zaman,guc\n" + "".join(f"saat {i},{10 * i}\n" for i in range(1, 7))).encode()
    y0 = ortam.yukle(ortam.p1, govde)
    assert y0.status_code == 422 and "esleme kurulamadi" in _detay(y0)                                    # otomatik eşleme: mevcut ret (değişmedi)
    y = ortam.yukle(ortam.p1, govde, map_timestamp="zaman", map_power="guc")                               # sihirbazda kullanıcı o sütunu seçti
    assert y.status_code == 422 and "hiçbir değer tarih ve saat olarak okunamadı" in _detay(y) and "«zaman»" in _detay(y)
    assert len(ortam.satirlar(ortam.p1)) == 0 and ortam.parti(ortam.p1) == 0


def test_db_beklenmeyen_okuma_hatasi_500_degil_aciklamali_422(ortam, monkeypatch):
    """Okuma/dönüştürme aşamasında öngörülmeyen bir hata (burada yapay TypeError) müşteriye 500 olarak çıkmaz; kayıt aşaması bu kapsamda değildir."""
    def bozuk(*a, **k):
        raise TypeError("yapay: beklenmeyen biçim")
    monkeypatch.setattr("pvquant.io.ingestion.pipeline.transform_to_canonical", bozuk)
    y = ortam.yukle(ortam.p1, _csv(A))
    assert y.status_code == 422 and "Dosya okunamadı" in _detay(y) and "Hiçbir şey kaydedilmedi" in _detay(y) and "yapay" not in y.text
    assert len(ortam.satirlar(ortam.p1)) == 0 and ortam.parti(ortam.p1) == 0


# ------------------------------------------------------------------ D06-01: Z ekli damga ve dışa aktarım → geri yükleme
def test_db_Z_ekli_dosya_formda_yerel_dilim_secili_olsa_da_dogru_ana_yazilir(ortam):
    """KANIT DB07 / d11_yuru «z_ekli.csv»: eski sonuç önizleme 200, yükleme 500."""
    govde = ("ts_utc,power_kw\n" + "".join(f"{pd.Timestamp(t).strftime('%Y-%m-%dT%H:%M:%SZ')},{g}\n" for t, g in zip(SAATLER_UTC, A))).encode()
    assert ortam.yukle(ortam.p1, govde, uc="scada/preview").status_code == 200
    y = ortam.yukle(ortam.p1, govde, source_timezone=TZ)
    assert y.status_code == 200, y.text[:300]
    d = ortam.satirlar(ortam.p1)
    assert [t.strftime("%Y-%m-%d %H:%M") for t in d["ts_utc"]] == SAATLER_UTC and list(d["power_kw"]) == [float(x) for x in A]
    assert y.json()["transform"]["dilim_ekli_satir"] == 6 and y.json()["report"]["warnings"] == []


def test_db_disa_aktarim_geri_yuklenir_anlar_gun_sinirlari_birimler_ve_toplamlar_ayni(ortam):
    """Yerel saatli, MW birimli, ışınımlı ve ay sonunu (30 Haz → 1 Tem TSİ) aşan dosya yüklenir; ürünün KENDİ dışa aktarımı ikinci santrale geri
    yüklenir. İki santralin satırları birebir aynı olmalı. Eski: dışa aktarım «…Z» yazar, geri yükleme TypeError (KANIT Z06)."""
    ix = pd.date_range("2026-06-29 00:00", "2026-07-02 00:00", freq="h", tz=TZ, inclusive="left")          # 72 yerel saat, ay sınırını aşar
    s = ix.hour.values
    kw = np.round(800 * np.clip(np.sin(np.pi * (s - 6) / 13.0), 0, None) * ((s >= 7) & (s <= 18)), 1)
    poa = np.round(kw * 1.1, 1)
    govde = ("zaman;güç (MW);poa_wm2\n" + "".join(f"{t:%d.%m.%Y %H:%M};{str(v / 1000).replace('.', ',')};{str(p).replace('.', ',')}\n" for t, v, p in zip(ix, kw, poa))).encode()
    y = ortam.yukle(ortam.p1, govde, source_timezone=TZ)
    assert y.status_code == 200 and y.json()["transform"]["power_unit"] == "MW", y.text[:300]
    ilk = ortam.satirlar(ortam.p1)
    assert len(ilk) == 72 and list(ilk["ts_utc"]) == list(ix.tz_convert("UTC")) and float(ilk["power_kw"].sum()) == pytest.approx(float(kw.sum()))
    disa = ortam.c.get(f"/v1/plants/{ortam.p1}/scada/disa")
    assert disa.status_code == 200 and "2026-06-28T21:00:00Z" in disa.text and disa.text.splitlines()[0].startswith("ts_utc,power_kw,energy_kwh,poa_wm2")
    y2 = ortam.yukle(ortam.p1b, disa.content, ad="disa.csv", source_timezone=TZ)                           # formda yerel dilim seçili: ek önce gelir
    assert y2.status_code == 200, y2.text[:300]
    assert y2.json()["transform"]["power_unit"] == "kW" and y2.json()["transform"]["dilim_ekli_satir"] == 72 and y2.json()["n_satir"] == 72
    geri = ortam.satirlar(ortam.p1b)
    assert list(geri["ts_utc"]) == list(ilk["ts_utc"]), "UTC anları aynı"
    for kolon in ("power_kw", "poa_wm2"):
        assert np.allclose(geri[kolon].to_numpy(float), ilk[kolon].to_numpy(float), equal_nan=True), kolon + " (birim) aynı"
    assert list(geri["flag"]) == list(ilk["flag"])

    def gunluk(d):
        return d.set_index("ts_utc")["power_kw"].groupby(lambda t: t.tz_convert(TZ).date()).sum().round(3).to_dict()
    beklenen_gun = {g.date(): round(float(kw[(ix.normalize() == g)].sum()), 3) for g in ix.normalize().unique()}
    assert gunluk(geri) == gunluk(ilk) == beklenen_gun and len(beklenen_gun) == 3, "yerel gün sınırları ve günlük toplamlar aynı (ay sonu dâhil)"
    # ikinci tur: dışa aktarım → geri yükleme → dışa aktarım aynı metni verir (kayıpsız gidiş-dönüş)
    assert ortam.c.get(f"/v1/plants/{ortam.p1b}/scada/disa").text == disa.text


# ------------------------------------------------------------------ D11-01: ayrı tarih ve saat sütunu
def test_db_tarih_saat_ayri_sutun_72_gecerli_satir_72_ayri_saat(ortam):
    """KANIT/11 d11_tarih_saat.py: «Tarih;Saat;Aktif Güç (kW)» 72 satır. Eski: 422 «cihaz bazlı»; 'sum' ile 3 satır (3.402,8 kW kapasite üstü, geçerli 0)."""
    bit = pd.Timestamp.now(tz=TZ).normalize()
    ix = pd.date_range(bit - pd.Timedelta(days=3), bit, freq="h", inclusive="left")
    s = ix.hour.values
    guc = np.round(600 * np.clip(np.sin(np.pi * (s - 8) / 9.0), 0, None) * ((s >= 9) & (s <= 16)), 1)
    govde = ("Tarih;Saat;Aktif Güç (kW)\n" + "".join(f"{t:%d.%m.%Y};{t:%H:%M};{str(v).replace('.', ',')}\n" for t, v in zip(ix, guc))).encode()
    pv = ortam.yukle(ortam.p1, govde, uc="scada/preview")
    assert pv.status_code == 200 and pv.json()["mapping"]["timestamp"] == "timestamp" and any("birleştirildi" in n for n in pv.json()["notes"])
    y = ortam.yukle(ortam.p1, govde, source_timezone=TZ)
    assert y.status_code == 200, y.text[:300]
    d = ortam.satirlar(ortam.p1)
    assert len(d) == 72 and d["ts_utc"].is_unique and list(d["ts_utc"]) == list(ix.tz_convert("UTC")) and set(d["flag"]) == {"valid"}
    assert y.json()["report"]["n_rows_valid"] == 72 and float(d["power_kw"].max()) == pytest.approx(float(guc.max())) and float(d["power_kw"].max()) <= 600.0
    gunluk = d.set_index("ts_utc")["power_kw"].groupby(lambda t: t.tz_convert(TZ).date()).sum()
    assert [round(float(v), 1) for v in gunluk] == [round(float(guc[i * 24:(i + 1) * 24].sum()), 1) for i in range(3)]


# ------------------------------------------------------------------ D06-02: düzeltme yüklemesi ve önbellek
def _haziran_mwh(c, pid):
    y = c.get(f"/v1/plants/{pid}/summary")
    assert y.status_code == 200, y.text[:300]
    ay = {a["ay"]: a["mwh"] for a in y.json()["aylik"]}
    return ay.get("2026-06"), y.headers.get("x-bayat")


def test_db_ayni_saati_duzelten_yukleme_sonraki_okumada_yeni_deger(ortam, onbellek):
    """A yüklenir (1.100 kWh) → özet 1,10 MWh (önbelleğe girer). C yüklenir: AYNI altı saat, biri 400 → 450. Son zaman damgası değişmez.
    Eski: damga aynı kaldığı için özet 15 dakikaya kadar 1,10 gösterirdi (KANIT Y02). Yeni: bir sonraki okuma 1,15; yinelenen satır yok."""
    assert ortam.yukle(ortam.p1, _csv(A)).status_code == 200
    assert _haziran_mwh(ortam.c, ortam.p1) == (1.1, None)
    d0 = damga_service.hesapla(ortam.t1, ortam.p1); k0 = damga_service.kiraci_hesapla(ortam.t1)
    once = ortam.satirlar(ortam.p1)
    y = ortam.yukle(ortam.p1, _csv(C))
    assert y.status_code == 200 and y.json()["n_satir"] == 6
    sonra = ortam.satirlar(ortam.p1)
    assert len(sonra) == len(once) == 6 and sonra["ts_utc"].is_unique and list(sonra["ts_utc"]) == list(once["ts_utc"]), "yinelenen kayıt yok; aynı altı saat güncellendi"
    assert list(sonra["power_kw"]) == [float(x) for x in C] and ortam.parti(ortam.p1) == 2
    d1 = damga_service.hesapla(ortam.t1, ortam.p1); k1 = damga_service.kiraci_hesapla(ortam.t1)
    assert d1["son_scada"] == d0["son_scada"], "son zaman damgası değişmedi (kusurun koşulu)"
    assert d1["son_scada_yukleme"] != d0["son_scada_yukleme"] and damga_service.etag_uret(d1) != damga_service.etag_uret(d0), "santral damgası değişti"
    assert k1["son_scada"] == k0["son_scada"] and damga_service.etag_uret(k1) != damga_service.etag_uret(k0), "kuruluş (portföy uçları) damgası değişti"
    assert _haziran_mwh(ortam.c, ortam.p1) == (1.15, None), "hemen sonraki okuma yeni değeri verir; bayat yanıt değil"
    # istemcinin yokladığı damga ucu da değişti (web yeni veriyi buradan öğrenir)
    e = ortam.c.get(f"/v1/plants/{ortam.p1}/damga").headers["etag"]
    assert e == damga_service.etag_uret(d1) and ortam.c.get(f"/v1/plants/{ortam.p1}/damga", headers={"If-None-Match": damga_service.etag_uret(d0)}).status_code == 200


def test_db_portfoy_damgasi_uye_santralin_duzeltmesiyle_degisir(ortam):
    with sistem_baglami() as s:
        kolon = {r[0] for r in s.execute(text("SELECT column_name FROM information_schema.columns WHERE table_name='portfoy_uyelik'"))}
    if not kolon:
        pytest.skip("portfoy tablosu bu şemada yok")
    pf = str(uuid.uuid4())
    with sistem_baglami() as s:
        s.execute(text("INSERT INTO portfoy(id, tenant_id, ad, tur, gecerli_bas) VALUES(:i, :t, 'p8-d06 portföy', 'ozel', DATE '2026-01-01')"), {"i": pf, "t": ortam.t1})
        s.execute(text("SELECT set_config('app.user_id', '00000000-0000-4000-8000-0000000000c9', true)"))   # üyelik tetikleyicisi oturum kimliği ister
        s.execute(text("INSERT INTO portfoy_uyelik(tenant_id, portfoy_id, plant_id, gecerli_bas) VALUES(:t, :i, :p, DATE '2026-01-01')"), {"t": ortam.t1, "i": pf, "p": ortam.p1})
    assert ortam.yukle(ortam.p1, _csv(A)).status_code == 200
    e0 = damga_service.portfoy_hesapla(ortam.t1, pf)
    assert ortam.yukle(ortam.p1b, _csv(A)).status_code == 200                                              # üye OLMAYAN santral: portföy damgası oynamaz
    assert damga_service.portfoy_hesapla(ortam.t1, pf) == e0
    assert ortam.yukle(ortam.p1, _csv(C)).status_code == 200                                               # üye santralde düzeltme
    e1 = damga_service.portfoy_hesapla(ortam.t1, pf)
    assert e1["son_scada"] == e0["son_scada"] and e1["son_scada_yukleme"] != e0["son_scada_yukleme"]


def test_db_basarisiz_yukleme_geri_alinir_damga_ve_onbellek_oynamaz(ortam, onbellek, monkeypatch):
    """Yazma sırasında hata (burada: izin verilmeyen bayrak → CHECK kısıtı) işlemi geri alır: satırlar ve parti kaydı yazılmaz, damga değişmez,
    önbellekteki yanıt (hâlâ doğru olan eski değer) yerinde kalır; geçersizlik işareti konmaz."""
    assert ortam.yukle(ortam.p1, _csv(A)).status_code == 200
    assert _haziran_mwh(ortam.c, ortam.p1) == (1.1, None)
    d0 = damga_service.hesapla(ortam.t1, ortam.p1); isaret0 = yo._isaret_zamani(ortam.t1)
    from pvquant.io.ingestion import pipeline as _hat
    gercek = _hat.validate

    def bozuk_bayrak(*a, **k):
        df, rapor = gercek(*a, **k)
        # T4.5-Ek (21.12.2026): kayıtlı GEÇERLİ saate geçersiz işaretli satır artık yazım kararında reddedilir (CHECK'e ulaşmaz);
        # yazma aşaması hatası için bozuk bayrak kayıtsız YENİ bir saate (son saat + 1) konur → eklenecek satır → CHECK kısıtı → 500.
        ek = df.iloc[[-1]].copy(); ek.index = [df.index[-1] + pd.Timedelta(hours=1)]
        df = pd.concat([df, ek]); df.iloc[-1, df.columns.get_loc("flag")] = "tanimsiz_bayrak"
        return df, rapor
    monkeypatch.setattr(_hat, "validate", bozuk_bayrak)
    y = ortam.yukle(ortam.p1, _csv(C))
    assert y.status_code == 500, "kayıt aşamasının hatası gerçek sunucu hatasıdır (422'ye çevrilmez)"
    monkeypatch.undo()
    d = ortam.satirlar(ortam.p1)
    assert list(d["power_kw"]) == [float(x) for x in A] and ortam.parti(ortam.p1) == 1, "kısmi yazım yok: hiçbir satır değişmedi"
    assert damga_service.hesapla(ortam.t1, ortam.p1) == d0 and yo._isaret_zamani(ortam.t1) == isaret0, "damga ve geçersizlik işareti oynamadı"
    assert _haziran_mwh(ortam.c, ortam.p1) == (1.1, None)


def test_db_ayni_dosya_yeniden_yuklenir_satir_cogalmaz_deger_ayni(ortam, onbellek):
    assert ortam.yukle(ortam.p1, _csv(C)).status_code == 200
    assert _haziran_mwh(ortam.c, ortam.p1) == (1.15, None)
    bir = ortam.satirlar(ortam.p1)
    assert ortam.yukle(ortam.p1, _csv(C)).status_code == 200
    iki = ortam.satirlar(ortam.p1)
    assert len(iki) == 6 and list(iki["ts_utc"]) == list(bir["ts_utc"]) and list(iki["power_kw"]) == list(bir["power_kw"]) and ortam.parti(ortam.p1) == 2
    assert set(iki["batch_id"]) != set(bir["batch_id"]) and iki["batch_id"].nunique() == 1, "satırlar son partiye bağlandı (iz)"
    assert _haziran_mwh(ortam.c, ortam.p1) == (1.15, None)
    # geri alma (düzeltmeyi geri çeviren yükleme): A yeniden yüklenir → sonraki okuma 1,10
    assert ortam.yukle(ortam.p1, _csv(A)).status_code == 200
    assert _haziran_mwh(ortam.c, ortam.p1) == (1.1, None) and len(ortam.satirlar(ortam.p1)) == 6


def test_db_kurulus_ayrimi_baska_kurulusun_onbellegi_ve_verisi_etkilenmez(ortam, onbellek, monkeypatch):
    """Bir kuruluşun yüklemesi başka kuruluşun önbelleğini temizlemez, damgasını yeniden okutmaz; başka kuruluşun santraline yazılamaz/okunamaz."""
    monkeypatch.setattr(yo, "DAMGA_SN", 3600.0)                                                            # damga hatırlaması test süresince geçerli
    ortam.kurulus(ortam.t2)
    assert ortam.yukle(ortam.p2, _csv([50, 60, 0, 70, 80, 90])).status_code == 200
    assert _haziran_mwh(ortam.c, ortam.p2) == (0.35, None)
    okuma = {"n": 0}
    gercek = damga_service.hesapla

    def sayan(t, p):
        okuma["n"] += 1 if str(t) == ortam.t2 else 0
        return gercek(t, p)
    monkeypatch.setattr(damga_service, "hesapla", sayan)
    ortam.kurulus(ortam.t1)
    assert ortam.yukle(ortam.p1, _csv(A)).status_code == 200 and ortam.yukle(ortam.p1, _csv(C)).status_code == 200
    assert ortam.yukle(ortam.p2, _csv(A)).status_code == 404 and ortam.c.get(f"/v1/plants/{ortam.p2}/summary").status_code == 404
    assert _haziran_mwh(ortam.c, ortam.p1) == (1.15, None)
    ortam.kurulus(ortam.t2)
    iska = yo.SAYAC["iska"]
    assert _haziran_mwh(ortam.c, ortam.p2) == (0.35, None)
    assert okuma["n"] == 0 and yo.SAYAC["iska"] == iska, "öteki kuruluş: damga yeniden okunmadı, yanıt yeniden üretilmedi"
    assert yo._isaret_zamani(ortam.t2) < yo._isaret_zamani(ortam.t1), "geçersizlik işareti kuruluş bazlı"
    assert list(ortam.satirlar(ortam.p2)["power_kw"]) == [50.0, 60.0, 0.0, 70.0, 80.0, 90.0]


def test_db_aralik_silme_onbellegi_gecersiz_kilar(ortam, onbellek):
    assert ortam.yukle(ortam.p1, _csv(A)).status_code == 200
    assert _haziran_mwh(ortam.c, ortam.p1) == (1.1, None)
    isaret = yo._isaret_zamani(ortam.t1)
    assert ingest_service.scada_sil(ortam.t1, ortam.p1, "2026-06-30", "2026-06-30") == 6
    assert yo._isaret_zamani(ortam.t1) > isaret and len(ortam.satirlar(ortam.p1)) == 0
