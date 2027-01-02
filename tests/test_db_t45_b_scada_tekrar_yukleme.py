"""T4.5-B (D06-03, D06-04) — SCADA yeniden yükleme, GERÇEK API + TimescaleDB. Yalnız sentetik veri (01_KABUL.md A–E dosyaları).

Her B–E denemesinden önce veri A ile kurulur. Beklenenler girdiden elle hesaplanır. Karşılaştırma: scada_hourly alanları (önce/sonra),
yükleme yanıtındaki karar, önizlemedeki karar ve API'den yeniden okuma (özet, dışa aktarım). Her test kendi kuruluşunu kurar ve siler."""
from __future__ import annotations

import uuid

import pandas as pd
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

import apps.api.main as api_main
from apps.api.deps import gecerli_kullanici
from pvquant.db import bakim_baglami, sistem_baglami
from pvquant.services import damga_service
from pvquant.services import yanit_onbellegi as yo

TZ = "Europe/Istanbul"
T7, T8, T9 = (pd.Timestamp(f"2026-06-30 0{h}:00", tz="UTC") for h in (7, 8, 9))
A_ILK = b"ts_utc,power_kw,poa_wm2\n2026-06-30T07:00:00Z,100,450\n2026-06-30T08:00:00Z,200,650\n2026-06-30T09:00:00Z,300,800\n"
B_BOS = b"ts_utc,power_kw,poa_wm2\n2026-06-30T07:00:00Z,100,450\n2026-06-30T08:00:00Z,,650\n2026-06-30T09:00:00Z,300,800\n"
C_REVIZE = b"ts_utc,power_kw\n2026-06-30T07:00:00Z,100\n2026-06-30T08:00:00Z,250\n2026-06-30T09:00:00Z,300\n"
D_SIFIR = b"ts_utc,power_kw,poa_wm2\n2026-06-30T07:00:00Z,100,450\n2026-06-30T08:00:00Z,0,650\n2026-06-30T09:00:00Z,300,800\n"
E_BOZUK = b"ts_utc,power_kw,poa_wm2\n2026-06-30T07:00:00Z,100,450\n2026-06-30T08:00:00Z,gecersiz,650\n2026-06-30T09:00:00Z,300,800\n"
ALANLAR = ["ts_utc", "power_kw", "energy_kwh", "poa_wm2", "t_air", "t_module", "wind_ms", "flag", "kapsama_dk", "kaynak", "batch_id", "alinma_zamani"]
SAYIM = ("satir", "yazilan", "eklenen", "degisen", "ayni", "korunan", "reddedilen")


class _Ortam:
    def __init__(self):
        self.t1, self.t2 = str(uuid.uuid4()), str(uuid.uuid4())
        self.p1, self.p2 = str(uuid.uuid4()), str(uuid.uuid4())
        self.kim = {"sub": str(uuid.uuid4()), "tenant_id": self.t1, "role": "admin", "exp": 0}
        with sistem_baglami() as s:
            for t, ad in ((self.t1, "t45-b-bir"), (self.t2, "t45-b-iki")):
                s.execute(text("INSERT INTO tenants(id, name, status) VALUES(:t, :a, 'active')"), {"t": t, "a": ad})
            for p, t, ad in ((self.p1, self.t1, "Tekrar Yükleme GES"), (self.p2, self.t2, "Öteki GES")):
                s.execute(text("INSERT INTO plants(id, tenant_id, name, capacity_kwp, ac_limit_kw, lat, lon, tz, params_json) "
                               "VALUES(:p, :t, :a, 1000, 1000, 37.87, 32.49, :tz, '{}'::jsonb)"), {"p": p, "t": t, "a": ad, "tz": TZ})
        api_main.app.dependency_overrides[gecerli_kullanici] = lambda: dict(self.kim)
        self.c = TestClient(api_main.app, raise_server_exceptions=False)

    def kurulus(self, t):
        self.kim["tenant_id"] = t

    def yukle(self, govde, pid=None, ad="o.csv", uc="scada", **alan):
        y = self.c.post(f"/v1/plants/{pid or self.p1}/{uc}", files={"dosya": (ad, govde, "text/csv")}, data={"source_timezone": "UTC", **alan})
        assert y.status_code == 200, (y.status_code, y.text[:400])
        return y.json()

    def onizle(self, govde, **alan):
        return self.yukle(govde, uc="scada/preview", **alan)

    def satirlar(self, pid=None):
        with sistem_baglami() as s:
            return pd.read_sql(text(f"SELECT {', '.join(ALANLAR)} FROM scada_hourly WHERE plant_id=:p ORDER BY 1"),
                               s.connection(), params={"p": pid or self.p1}, parse_dates=["ts_utc"]).set_index("ts_utc")

    def parti(self, pid=None):
        with sistem_baglami() as s:
            return int(s.execute(text("SELECT count(*) FROM ingestion_batches WHERE plant_id=:p"), {"p": pid or self.p1}).scalar())

    def haziran_mwh(self):
        y = self.c.get(f"/v1/plants/{self.p1}/summary")
        assert y.status_code == 200, y.text[:300]
        return {a["ay"]: a["mwh"] for a in y.json()["aylik"]}.get("2026-06")

    def disa(self):
        y = self.c.get(f"/v1/plants/{self.p1}/scada/disa")
        assert y.status_code == 200
        return y.text.strip().splitlines()

    def kapat(self):
        api_main.app.dependency_overrides.pop(gecerli_kullanici, None)
        with bakim_baglami() as s:
            var = {r[0] for r in s.execute(text("SELECT table_name FROM information_schema.columns WHERE column_name='tenant_id' AND table_schema='public'"))}
            for tablo in ("denetim_kaydi", "audit_log", "scada_hourly", "ingestion_batches", "plants"):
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


def _say(karar):
    return tuple(karar[k] for k in SAYIM)


def _ayni_satir(a: pd.Series, b: pd.Series) -> bool:
    return all((pd.isna(a[k]) and pd.isna(b[k])) or a[k] == b[k] for k in a.index)


def _onizle_sonra_yukle(o, govde):
    """Önizleme veriyi değiştirmez; uygulanan karar önizlemede gösterilen kararla aynıdır."""
    once, parti0 = o.satirlar(), o.parti()
    pv = o.onizle(govde)
    ara = o.satirlar()
    assert ara.equals(once) and o.parti() == parti0, "önizleme tek satır yazmadı, parti açmadı"
    assert pv["karar"] is not None and pv["karar_notu"] is None
    y = o.yukle(govde)
    assert _say(y["karar"]) == _say(pv["karar"]) and y["karar"]["ornek"] == pv["karar"]["ornek"], "uygulanan sonuç gösterilen kararla tutarlı"
    assert y["karar"]["korunan_alan"] == pv["karar"]["korunan_alan"] and y["karar"]["ret_nedeni"] == pv["karar"]["ret_nedeni"]
    assert y["n_satir"] == y["karar"]["yazilan"]
    return once, y, o.satirlar()


# ------------------------------------------------------------------ kabul tablosu (01_KABUL.md)
def test_db_A_ilk_yukleme_600_kwh_orta_saat_isinim_650(ortam):
    pv = ortam.onizle(A_ILK)
    assert _say(pv["karar"]) == (3, 3, 3, 0, 0, 0, 0) and len(ortam.satirlar()) == 0
    y = ortam.yukle(A_ILK)
    d = ortam.satirlar()
    assert _say(y["karar"]) == (3, 3, 3, 0, 0, 0, 0) and list(d["power_kw"]) == [100.0, 200.0, 300.0] and d["power_kw"].sum() == 600.0
    assert d.loc[T8, "poa_wm2"] == 650.0 and set(d["flag"]) == {"valid"} and ortam.haziran_mwh() == 0.6
    assert y["karar"]["aciklama"][0] == "Dosyadaki 3 saatten 3 saat eklendi, 0 saat değişti, 0 saat aynı kaldı, 0 saat alınmadı."


@pytest.mark.parametrize("govde,neden,soz", [(B_BOS, "guc_bos", "güç değeri boş"), (E_BOZUK, "guc_okunamadi", "güç değeri okunamadı")])
def test_db_B_ve_E_bos_ya_da_bozuk_guc_200_kw_i_silmez_reddedildigi_acikca_gorunur(ortam, govde, neden, soz):
    """Eski (taban 6caa704f): orta saat güç NULL, bayrak `unparseable` olur, 200 kW geri getirilemez; yanıt yalnız «3 satır» derdi."""
    ortam.yukle(A_ILK)
    once, y, sonra = _onizle_sonra_yukle(ortam, govde)
    assert sonra.loc[T8, "power_kw"] == 200.0 and sonra.loc[T8, "flag"] == "valid", "200 kW silinmedi, 0'a ya da NULL'a dönmedi"
    assert _ayni_satir(once.loc[T8], sonra.loc[T8]), "reddedilen saatin kayıtlı satırı aynen duruyor: güç, enerji, bayrak, kaynak, parti, alınma zamanı"
    assert list(sonra["power_kw"]) == [100.0, 200.0, 300.0] and list(sonra["poa_wm2"]) == [450.0, 650.0, 800.0], "komşu saatler bozulmadı"
    assert _say(y["karar"]) == (3, 2, 0, 0, 2, 0, 1) and y["karar"]["ret_nedeni"] == {neden: 1}
    assert y["karar"]["ornek"]["reddedilen"] == [{"ts_utc": "2026-06-30T08:00:00Z", "neden": neden, "korunan_guc_kw": 200.0, "korunan_isaret": "valid"}]
    assert any(soz in m and "alınmadı" in m and "korundu" in m for m in y["karar"]["aciklama"]), y["karar"]["aciklama"]
    assert sonra.loc[T7, "batch_id"] == sonra.loc[T9, "batch_id"] == uuid.UUID(y["batch_id"]) != sonra.loc[T8, "batch_id"], "yazılan saatler yeni partide, korunan saat kendi partisinde"
    assert ortam.haziran_mwh() == 0.6 and ortam.disa()[2] == "2026-06-30T08:00:00Z,200.0,,650.0,,,,valid,False", "API yeniden okundu: 600 kWh, orta saat 200 kW"
    with sistem_baglami() as s:
        iz = s.execute(text("SELECT quality_json->'yazim_karari'->>'reddedilen' FROM ingestion_batches WHERE id = CAST(:b AS uuid)"), {"b": y["batch_id"]}).scalar()
    assert iz == "1", "karar dökümü parti kaydında kalıcı"


def test_db_C_isinimsiz_revizyon_isinimi_korur_toplam_650_ikinci_yukleme_net_degisiklik_yapmaz(ortam, onbellek):
    """Eski: üç saatin kayıtlı ışınımı (450/650/800) uyarısız NULL olurdu."""
    ortam.yukle(A_ILK)
    assert ortam.haziran_mwh() == 0.6
    d0 = damga_service.hesapla(ortam.t1, ortam.p1)
    once, y, sonra = _onizle_sonra_yukle(ortam, C_REVIZE)
    assert list(sonra["power_kw"]) == [100.0, 250.0, 300.0] and sonra["power_kw"].sum() == 650.0
    assert list(sonra["poa_wm2"]) == [450.0, 650.0, 800.0], "eski ışınım korundu"
    assert _say(y["karar"]) == (3, 3, 0, 1, 2, 3, 0) and y["karar"]["korunan_alan"] == {"poa_wm2": 3}
    assert y["karar"]["ornek"]["degisen"] == [{"ts_utc": "2026-06-30T08:00:00Z", "alanlar": {"power_kw": [200.0, 250.0]}}]
    assert any("ışınım: 3 saat" in m and "korundu" in m for m in y["karar"]["aciklama"])
    assert ortam.haziran_mwh() == 0.65, "önbellek yenilendi: hemen sonraki okuma yeni toplamı verir"
    assert damga_service.etag_uret(damga_service.hesapla(ortam.t1, ortam.p1)) != damga_service.etag_uret(d0)
    y2 = ortam.yukle(C_REVIZE)
    ikinci = ortam.satirlar()
    assert _say(y2["karar"]) == (3, 3, 0, 0, 3, 3, 0) and y2["karar"]["ornek"]["degisen"] == []
    olcum = ["power_kw", "energy_kwh", "poa_wm2", "t_air", "t_module", "wind_ms", "flag", "kapsama_dk", "kaynak"]
    assert ikinci[olcum].equals(sonra[olcum]) and len(ikinci) == 3 and ortam.haziran_mwh() == 0.65, "aynı dosyanın ikinci yüklemesi net değişiklik yapmadı"


def test_db_D_gercek_sifir_korunur_ham_enerji_400(ortam):
    ortam.yukle(A_ILK)
    once, y, sonra = _onizle_sonra_yukle(ortam, D_SIFIR)
    # T4.5-Ek (21.12.2026, ürün sahibi kararı): 'sifir_gunduz' (ŞÜPHELİ) işaretli yeni satır kayıtlı GEÇERLİ 200 kW'ı ezmez → reddedilir;
    # kayıtlı değer ve işaret korunur. (Eski beklenti: 0 yazılır, toplam 400.) Kalite kuralı değişmedi: dosya raporu hâlâ şüpheli sıfırı sayar.
    assert sonra.loc[T8, "power_kw"] == 200.0 and sonra.loc[T8, "flag"] == "valid" and sonra["power_kw"].sum() == 600.0
    assert _say(y["karar"]) == (3, 2, 0, 0, 2, 0, 1) and y["karar"]["ret_nedeni"] == {"isaretli:sifir_gunduz": 1}
    assert y["karar"]["ornek"]["degisen"] == [] and y["karar"]["ornek"]["reddedilen"][0]["ts_utc"] == "2026-06-30T08:00:00Z"
    assert y["karar"]["ornek"]["reddedilen"][0]["yeni_isaret"] == "sifir_gunduz" and y["karar"]["ornek"]["reddedilen"][0]["korunan_guc_kw"] == 200.0
    assert ortam.disa()[2].startswith("2026-06-30T08:00:00Z,200.0,,650.0,") and ",valid," in ortam.disa()[2], "dışa aktarımda kayıtlı geçerli 200 korundu"
    assert y["report"]["flag_counts"] == {"valid": 2, "sifir_gunduz": 1}
    # kayıt yoksa gerçek sıfır işaretiyle yazılır (D06-03 R02 korunur)
    ortam.c.delete(f"/v1/plants/{ortam.p1}/scada?baslangic=2026-06-30&bitis=2026-06-30")
    y2 = ortam.yukle(D_SIFIR); d2 = ortam.satirlar()
    assert d2.loc[T8, "power_kw"] == 0.0 and d2.loc[T8, "flag"] == "sifir_gunduz" and d2["power_kw"].sum() == 400.0 and y2["karar"]["eklenen"] == 3


# ------------------------------------------------------------------ ilk yükleme, düzeltme, silme, tutarlılık
def test_db_ilk_yuklemede_bos_ve_bozuk_guc_isaretiyle_yazilir_sifir_olmaz(ortam):
    y = ortam.yukle(B_BOS)
    d = ortam.satirlar()
    assert _say(y["karar"]) == (3, 3, 3, 0, 0, 0, 0) and pd.isna(d.loc[T8, "power_kw"]) and d.loc[T8, "flag"] == "eksik"
    assert list(d.loc[[T7, T9], "power_kw"]) == [100.0, 300.0] and ortam.haziran_mwh() == 0.4, "boş saat toplamda 0 sayılmaz, dışarıda kalır"
    ortam.c.delete(f"/v1/plants/{ortam.p1}/scada?baslangic=2026-06-30&bitis=2026-06-30")
    y = ortam.yukle(E_BOZUK)
    d = ortam.satirlar()
    assert pd.isna(d.loc[T8, "power_kw"]) and d.loc[T8, "flag"] == "unparseable" and y["report"]["flag_counts"] == {"valid": 2, "unparseable": 1}


def test_db_bos_saati_sonradan_gelen_gecerli_olcum_doldurur(ortam):
    ortam.yukle(B_BOS)
    y = ortam.yukle(A_ILK)
    d = ortam.satirlar()
    assert _say(y["karar"]) == (3, 3, 0, 1, 2, 0, 0) and list(d["power_kw"]) == [100.0, 200.0, 300.0] and set(d["flag"]) == {"valid"}
    assert y["karar"]["ornek"]["degisen"][0]["alanlar"]["power_kw"] == [None, 200.0]


def test_db_bilerek_silme_degismedi_silinen_saate_bos_guc_yeniden_yazilabilir(ortam, onbellek):
    ortam.yukle(A_ILK)
    assert ortam.haziran_mwh() == 0.6
    s = ortam.c.delete(f"/v1/plants/{ortam.p1}/scada?baslangic=2026-06-30&bitis=2026-06-30")
    assert s.status_code == 200 and s.json() == {"silinen_satir": 3} and len(ortam.satirlar()) == 0, "bilinçli silme korumanın dışında: üç saat de silindi"
    assert ortam.haziran_mwh() is None
    y = ortam.yukle(B_BOS)
    assert _say(y["karar"]) == (3, 3, 3, 0, 0, 0, 0) and pd.isna(ortam.satirlar().loc[T8, "power_kw"]), "silinmiş saatte korunacak ölçüm yok"


def test_db_enerji_cifti_guc_ayniysa_korunur_degistiyse_tasinmaz(ortam):
    ortam.yukle(b"ts_utc,power_kw,energy_kwh\n2026-06-30T07:00:00Z,100,95\n2026-06-30T08:00:00Z,200,190\n2026-06-30T09:00:00Z,300,285\n")
    assert list(ortam.satirlar()["energy_kwh"]) == [95.0, 190.0, 285.0] and ortam.haziran_mwh() == 0.57
    y = ortam.yukle(b"ts_utc,power_kw\n2026-06-30T07:00:00Z,100\n2026-06-30T08:00:00Z,200\n2026-06-30T09:00:00Z,300\n")
    assert _say(y["karar"]) == (3, 3, 0, 0, 3, 3, 0) and list(ortam.satirlar()["energy_kwh"]) == [95.0, 190.0, 285.0], "enerji sütunu olmayan aynı güç: enerji korundu"
    y = ortam.yukle(C_REVIZE)
    d = ortam.satirlar()
    # T4.5-Ek (21.12.2026, ürün sahibi kararı): güç değişti, dosyada enerji yok, kayıtlı 190 kWh kaybolacaktı → satır REDDEDİLİR,
    # kayıtlı güç ve enerji korunur (eski beklenti: 250 yazılır, enerji sessizce düşer).
    assert d.loc[T8, "power_kw"] == 200.0 and d.loc[T8, "energy_kwh"] == 190.0 and list(d.loc[[T7, T9], "energy_kwh"]) == [95.0, 285.0]
    assert _say(y["karar"]) == (3, 2, 0, 0, 2, 2, 1) and y["karar"]["ret_nedeni"] == {"enerji_dusecek": 1} and y["karar"]["eski_enerji_birakilan"] == 0
    assert y["karar"]["ornek"]["reddedilen"][0]["korunan_enerji_kwh"] == 190.0 and y["karar"]["ornek"]["reddedilen"][0]["yeni_guc_kw"] == 250.0
    assert any("enerji" in m and "alınmadı" in m for m in y["karar"]["aciklama"])
    assert ortam.haziran_mwh() == 0.57, "95 + 190 + 285 = 570 kWh: kayıtlı çift bozulmadı"


def test_db_isinimsiz_sifir_revizyonu_korunan_isinimla_supheli_kalir(ortam):
    """Eski (D06-03 R05): ışınımsız yeniden yükleme ışınımı silip şüpheli sıfırı «geçerli»ye çevirirdi."""
    ortam.yukle(D_SIFIR)
    assert ortam.satirlar().loc[T8, "flag"] == "sifir_gunduz"
    y = ortam.yukle(b"ts_utc,power_kw\n2026-06-30T07:00:00Z,100\n2026-06-30T08:00:00Z,0\n2026-06-30T09:00:00Z,300\n")
    d = ortam.satirlar()
    assert d.loc[T8, "poa_wm2"] == 650.0 and d.loc[T8, "flag"] == "sifir_gunduz" and d.loc[T8, "power_kw"] == 0.0
    assert _say(y["karar"]) == (3, 3, 0, 0, 3, 3, 0) and y["karar"]["isaret_yeniden_degerlendirilen"] == 1


def test_db_dosya_disi_kaynakli_saat_bos_gucle_ezilmez_kaynagi_degismez(ortam):
    ortam.yukle(A_ILK)
    with sistem_baglami() as s:
        s.execute(text("UPDATE scada_hourly SET kaynak='epias', flag='kisinti' WHERE plant_id=:p AND ts_utc=:t"), {"p": ortam.p1, "t": T8.to_pydatetime()})
    y = ortam.yukle(B_BOS)
    d = ortam.satirlar()
    assert d.loc[T8, "power_kw"] == 200.0 and d.loc[T8, "kaynak"] == "epias" and d.loc[T8, "flag"] == "kisinti" and y["karar"]["reddedilen"] == 1
    assert y["karar"]["ornek"]["reddedilen"][0]["korunan_isaret"] == "kisinti"


def test_db_kurulus_ayrimi_karar_yalniz_kendi_santralini_gorur(ortam):
    ortam.yukle(A_ILK)
    ortam.kurulus(ortam.t2)
    pv = ortam.c.post(f"/v1/plants/{ortam.p1}/scada/preview", files={"dosya": ("o.csv", C_REVIZE, "text/csv")})
    assert pv.status_code == 404, "başka kuruluşun santraline önizleme kararı verilmez"
    y = ortam.yukle(C_REVIZE, pid=ortam.p2)
    assert _say(y["karar"]) == (3, 3, 3, 0, 0, 0, 0), "öteki kuruluşta aynı saatler kayıtlı değil: hepsi eklenir"
    ortam.kurulus(ortam.t1)
    assert list(ortam.satirlar()["power_kw"]) == [100.0, 200.0, 300.0] and ortam.parti() == 1, "ilk kuruluşun verisi ve parti sayısı etkilenmedi"
    assert pd.isna(ortam.satirlar(ortam.p2)["poa_wm2"]).all(), "öteki kuruluşa ilk kuruluşun ışınımı taşınmadı"


def test_db_onizleme_karari_uretilemiyorsa_bozulmaz_nedeni_notta(ortam):
    ortam.yukle(A_ILK)
    cihaz = b"ts_utc,power_kw\n" + b"".join(f"2026-06-30T0{h}:00:00Z,{g}\n".encode() for h in (7, 8, 9) for g in (10, 20))
    pv = ortam.onizle(cihaz)
    assert pv["karar"] is None and "cihaz bazlı" in pv["karar_notu"] and list(ortam.satirlar()["power_kw"]) == [100.0, 200.0, 300.0]
    pv = ortam.onizle(cihaz, duplicate_policy="sum")
    assert _say(pv["karar"]) == (3, 3, 0, 3, 0, 3, 0), "birleştirme seçimiyle karar: 30 kW × 3 saat değişecek, ışınım korunacak"
    kotu = ortam.c.post(f"/v1/plants/{ortam.p1}/scada/preview", files={"dosya": ("o.csv", cihaz, "text/csv")}, data={"duplicate_policy": "carp"})
    assert kotu.status_code == 422
    hepsi_isaretli = b"ts_utc,power_kw\n" + b"".join(f"2026-06-30T0{h}:00:00Z,5000\n".encode() for h in (7, 8, 9))
    pv = ortam.onizle(hepsi_isaretli)
    assert pv["karar"] is None and "hiçbiri kullanılabilir ölçüm değil" in pv["karar_notu"]
    assert list(ortam.satirlar()["power_kw"]) == [100.0, 200.0, 300.0] and ortam.parti() == 1
