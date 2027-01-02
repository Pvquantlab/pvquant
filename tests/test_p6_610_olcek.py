"""P6 6.10 — ölçek ve önbellek: toplu okumanın tek tek okumayla eşdeğerliği, ucuz veri sürümü, dönem riski önbelleğinin geçmiş okumasından önce çalışması,
kuruluşlar arası üyede hızlı yolun KAPALI olması, KT-1001/1002 (UEVÇB başına dosya adları, toplamlar) ve durum ucu. Veriler SENTETİKTİR.
1–500 santral süre ölçümleri test değildir: `scripts/p6_olcek_olc.py` ile ayrı yapılır."""
from __future__ import annotations

import io
import zipfile
from datetime import date, timedelta

import pandas as pd
import pytest
from sqlalchemy import text

BUGUN = date(2026, 12, 14)
TZ = "Europe/Istanbul"


def _utc(g):
    return pd.Timestamp(g, tz=TZ).tz_convert("UTC").to_pydatetime()


@pytest.fixture(scope="module")
def ortam():
    from pvquant.db import sistem_baglami
    from pvquant.services import karne_kurali as kk
    from pvquant.services import portfoy_varlik_service as pv
    from tests import p6_ortak as o
    o.sema_kur()
    with sistem_baglami() as s:
        k = o.kurulus_kur(s, "Örnek Ölçek Kuruluşu 610", {"admin1": "admin", "admin2": "admin", "editor": "editor", "viewer": "viewer"})
        dis = o.kurulus_kur(s, "İlgisiz Kuruluş 610", {"admin": "admin"})
        k["plant"] = {}
        for i in range(1, 31):                                                         # KT-1001: 30 UEVÇB
            ad = f"GES {i:02d}"; kap = 500.0 + 20.0 * i
            pid = o.santral_kur(s, k["tid"], ad, kap, {"segment": "lisansli_serbest", "uevcb": f"U{i:03d}"}, ac_kw=kap); k["plant"][ad] = pid
            o.veri_yaz(s, k["tid"], pid, kap, date(2026, 11, 20), date(2026, 12, 17), olcum_son_haric=BUGUN, tohum=600 + i, carpan=1.0 + 0.005 * i)
        # seçim kuralını sınayan ek koşular (GES 01): geriye bakışlı model, elle etiket ve aynı saat için DAHA YENİ bir yayın
        p1 = k["plant"]["GES 01"]; saat = _utc(date(2026, 12, 10)) + timedelta(hours=12)
        for model, etiket, ra, p50 in (("backtest", None, "2026-12-12T00:00:00+00", 1.0), ("barhdadi_bennis", kk.ETIKET_ELLE, "2026-12-12T01:00:00+00", 2.0),
                                       ("barhdadi_bennis", None, "2026-12-09T20:00:00+00", 333.0)):
            sutun, deger = (", etiket", ", :e") if etiket else ("", "")
            rid = s.execute(text(f"INSERT INTO forecast_runs(tenant_id, plant_id, run_at, mode, model, meteo_source, meteo_ozet_json{sutun}) "
                                 f"VALUES(CAST(:t AS uuid), :p, :ra, 'B', :m, 'acik-nwp', '{{}}'{deger}) RETURNING id"),
                            {"t": k["tid"], "p": p1, "ra": ra, "m": model, **({"e": etiket} if etiket else {})}).scalar()
            s.execute(text("INSERT INTO forecast_values(tenant_id, run_id, plant_id, ts_utc, p50_kw, p10_kw, p90_kw) VALUES(:t, :r, :p, :ts, :v, :v, :v)"),
                      {"t": k["tid"], "r": rid, "p": p1, "ts": saat, "v": p50})
        k["ozel_saat"] = saat
    a1 = {"sub": k["kullanici"]["admin1"], "role": "admin"}; a2 = {"sub": k["kullanici"]["admin2"], "role": "admin"}
    k["pf"] = pv.portfoy_ekle(k["tid"], "610 otuz üyeli", "ozel", "2026-01-01", aktor=a1)
    for pid in k["plant"].values():
        pv.uyelik_karar(k["tid"], pv.uyelik_ekle(k["tid"], k["pf"], pid, "2026-08-01", aktor=a1, bugun=BUGUN), "onaylandi", a2, bugun=BUGUN)
    yield k, dis
    o.temizle([k["tid"], dis["tid"]])


def _akt(k, kim="admin1"):
    return {"sub": k["kullanici"][kim], "role": "admin" if kim.startswith("admin") else kim, "tenant_id": k["tid"]}


def test_db_toplu_okuma_tek_tek_okumayla_ayni(ortam):
    from pvquant.services import p6_erisim_service as es
    from pvquant.services import p6_rapor_service as rs
    from pvquant.services import p6_uye_veri as uv
    k, dis = ortam
    b, e = _utc(date(2026, 12, 1)), _utc(BUGUN)
    idler = list(k["plant"].values())
    ty = uv.olcum_toplu(k["tid"], idler, b, e); tf = uv.son_yayin_toplu(k["tid"], idler, b, e)
    assert set(ty) == set(tf) == set(idler)
    for pid in idler:
        tek_y = rs._olcum_yerel(k["tid"], pid, b, e)
        pd.testing.assert_series_equal(ty[pid].rename(None), tek_y.rename(None), check_names=False, check_freq=False)
        tek_f, tek_yayin = es.son_yayin_tahmini(k["tid"], pid, b, e)
        pd.testing.assert_frame_equal(tf[pid][0].rename_axis(None), tek_f.rename_axis(None), check_freq=False)
        assert tf[pid][1] == tek_yayin
    p1 = k["plant"]["GES 01"]
    assert tf[p1][0].loc[pd.Timestamp(k["ozel_saat"]), "p50"] == 333.0                                                         # geriye bakışlı ve elle koşu dışarıda; en yeni yayın seçildi
    assert uv.olcum_toplu(dis["tid"], idler, b, e) == {} and uv.son_yayin_toplu(dis["tid"], idler, b, e) == {}                 # başka kuruluş: RLS, satır yok
    assert uv.olcum_toplu(k["tid"], [], b, e) == {} and uv.hizli_veri_surumu(k["tid"], [], b, e) is None


def test_db_rapor_toplu_yol_ile_tek_tek_yol_ayni_icerik(ortam, monkeypatch):
    from pvquant.services import p6_rapor_service as rs
    from pvquant.services import p6_uye_veri as uv
    k, _ = ortam
    toplu = rs.rapor(k["tid"], _akt(k), k["pf"], "2026-12", bugun=BUGUN)
    sayac = {"toplu": 0}
    asil = uv.olcum_toplu
    monkeypatch.setattr(uv, "olcum_toplu", lambda *a, **kw: (sayac.__setitem__("toplu", sayac["toplu"] + 1), asil(*a, **kw))[1])
    assert rs.rapor(k["tid"], _akt(k), k["pf"], "2026-12", bugun=BUGUN)["content_sha256"] == toplu["content_sha256"] and sayac["toplu"] == 1
    monkeypatch.setattr(rs, "PIYASA_TZ", "Europe/Istanbul-yok")                                                               # toplu yolu kapat: bütün üyeler eski yoldan tek tek okunur
    monkeypatch.setattr(rs, "_utc", lambda gun, tz: pd.Timestamp(gun, tz=TZ).tz_convert("UTC").to_pydatetime())
    monkeypatch.setattr(rs, "_saat_sayisi", lambda bas, bit, tz: int(len(pd.date_range(pd.Timestamp(bas, tz=TZ), pd.Timestamp(bit, tz=TZ), freq="h", inclusive="left"))) if bit > bas else 0)
    monkeypatch.setattr(rs, "_gunluk", (lambda f: lambda ser, bas, bit, tz: f(ser, bas, bit, TZ))(rs._gunluk))
    tek = rs.rapor(k["tid"], _akt(k), k["pf"], "2026-12", bugun=BUGUN)
    assert sayac["toplu"] == 1                                                                                                # bu kez toplu okuma çağrılmadı
    assert tek["portfolio"]["production"] == toplu["portfolio"]["production"] and tek["portfolio"]["deviation"] == toplu["portfolio"]["deviation"]
    assert tek["portfolio"]["membership_timeline"] == toplu["portfolio"]["membership_timeline"] and tek["portfolio"]["daily"] == toplu["portfolio"]["daily"]
    assert toplu["portfolio"]["capacity"]["member_count"] == 30 and toplu["portfolio"]["production"]["measured_hours"] == 30 * 13 * 24


def test_db_hizli_veri_surumu_degisiklikleri_yakalar(ortam):
    from pvquant.db import bakim_baglami as sistem_baglami      # düzeltme ve silme sahip bağlantısıyla (tahmin koşuları uygulama rolü için yalnız eklemelidir)
    from pvquant.services import p6_uye_veri as uv
    k, _ = ortam
    idler = list(k["plant"].values()); b, e = _utc(date(2026, 11, 25)), _utc(BUGUN); p2 = k["plant"]["GES 02"]
    ilk = uv.hizli_veri_surumu(k["tid"], idler, b, e)
    assert ilk and uv.hizli_veri_surumu(k["tid"], idler, b, e) == ilk and uv.hizli_veri_surumu(k["tid"], list(reversed(idler)), b, e) == ilk       # belirleyici, sıra bağımsız
    assert uv.hizli_veri_surumu(k["tid"], idler[:-1], b, e) != ilk                                                           # üye kümesi değişti
    ts = _utc(date(2026, 12, 5)) + timedelta(hours=11)

    def sql(q, **prm):
        with sistem_baglami() as s:
            s.execute(text(q), {"p": p2, "ts": ts, **prm})
    sql("UPDATE scada_hourly SET energy_kwh = energy_kwh + 1.5 WHERE plant_id = :p AND ts_utc = :ts")                         # ölçüm düzeltmesi (satır sayısı aynı)
    duzeltme = uv.hizli_veri_surumu(k["tid"], idler, b, e)
    sql("UPDATE scada_hourly SET flag = 'anomali' WHERE plant_id = :p AND ts_utc = :ts")                                       # nitelik değişimi
    nitelik = uv.hizli_veri_surumu(k["tid"], idler, b, e)
    sql("UPDATE scada_hourly SET flag = 'valid', energy_kwh = energy_kwh - 1.5 WHERE plant_id = :p AND ts_utc = :ts")
    assert len({ilk, duzeltme, nitelik}) == 3 and uv.hizli_veri_surumu(k["tid"], idler, b, e) == ilk                          # geri alınınca ilk parmak izi
    with sistem_baglami() as s:
        rid = s.execute(text("INSERT INTO forecast_runs(tenant_id, plant_id, run_at, mode, model, meteo_source, meteo_ozet_json) VALUES(CAST(:t AS uuid), :p, '2026-12-13T09:00:00+00', 'B', "
                             "'barhdadi_bennis', 'acik-nwp', '{}') RETURNING id"), {"t": k["tid"], "p": p2}).scalar()
    yeni_yayin = uv.hizli_veri_surumu(k["tid"], idler, b, e)
    sql("UPDATE forecast_runs SET etiket = 'golge' WHERE id = :r", r=rid)
    etiketli = uv.hizli_veri_surumu(k["tid"], idler, b, e)
    sql("DELETE FROM forecast_runs WHERE id = :r", r=rid)
    assert len({ilk, yeni_yayin, etiketli}) == 3 and uv.hizli_veri_surumu(k["tid"], idler, b, e) == ilk


def test_db_donem_riski_onbellek_gecmis_okumadan_once_ve_kuruluslar_arasi_uyede_kapali(ortam, monkeypatch):
    from pvquant.db import bakim_baglami as sistem_baglami
    from pvquant.services import p6_onbellek
    from pvquant.services import p6_risk_service as rs
    from pvquant.services import p6_uye_veri as uv
    k, _ = ortam
    p6_onbellek.temizle()
    okuma = {"n": 0}; asil = uv.saatlik_gecmis
    monkeypatch.setattr(uv, "saatlik_gecmis", lambda *a, **kw: (okuma.__setitem__("n", okuma["n"] + 1), asil(*a, **kw))[1])
    o1 = rs.donem_riski(k["tid"], _akt(k), k["pf"], "hafta", bugun=BUGUN, kaydet=False)
    assert o1["onbellek"] == "iska" and okuma["n"] == 1 and o1["kapsam"]["uye"] == 30
    o2 = rs.donem_riski(k["tid"], _akt(k), k["pf"], "hafta", bugun=BUGUN, kaydet=False)
    assert o2["onbellek"] == "isabet" and okuma["n"] == 1 and o2["sonuclar"] == o1["sonuclar"] and o2["meta"]["veri_surumu"] == o1["meta"]["veri_surumu"]   # isabette geçmiş OKUNMADI
    assert rs.donem_riski(k["tid"], {**_akt(k), "role": "viewer"}, k["pf"], "hafta", bugun=BUGUN, kaydet=False)["onbellek"] == "iska" and okuma["n"] == 2       # rol anahtarın parçası
    kapali = rs.donem_riski(k["tid"], _akt(k), k["pf"], "hafta", bugun=BUGUN, kaydet=False, onbellek=False)
    assert kapali["onbellek"] == "kapali" and okuma["n"] == 3 and kapali["sonuclar"] == o1["sonuclar"]                          # önbelleksiz sonuç aynı (eşdeğerlik)
    ts = _utc(date(2026, 12, 6)) + timedelta(hours=10)
    with sistem_baglami() as s:                                                                                                # revizyon: bir ölçüm düzeltildi → eski sonuç DÖNMEZ
        s.execute(text("UPDATE scada_hourly SET energy_kwh = energy_kwh + 250 WHERE plant_id = :p AND ts_utc = :ts"), {"p": k["plant"]["GES 03"], "ts": ts})
    o3 = rs.donem_riski(k["tid"], _akt(k), k["pf"], "hafta", bugun=BUGUN, kaydet=False)
    assert o3["onbellek"] == "iska" and okuma["n"] == 4 and o3["meta"]["veri_surumu"] != o1["meta"]["veri_surumu"]
    with sistem_baglami() as s:
        s.execute(text("UPDATE scada_hourly SET energy_kwh = energy_kwh - 250 WHERE plant_id = :p AND ts_utc = :ts"), {"p": k["plant"]["GES 03"], "ts": ts})
    # kuruluşlar arası üye varsa hızlı yol KAPALI: geçmiş (ve izin kapısı) her çağrıda yeniden işler
    p6_onbellek.temizle(); okuma["n"] = 0
    monkeypatch.setattr(uv, "izin_haritasi", lambda *a, **kw: {"baska-santral-kaydi": {"id": "izin", "alanlar": ["olcum", "tahmin"], "surum": 1}})
    rs.donem_riski(k["tid"], _akt(k), k["pf"], "hafta", bugun=BUGUN, kaydet=False); rs.donem_riski(k["tid"], _akt(k), k["pf"], "hafta", bugun=BUGUN, kaydet=False)
    assert okuma["n"] == 2


def test_db_kt1001_kt1002_otuz_uevcb_dosya_adlari_benzersiz_ve_toplamlar_tutar(ortam):
    from tests import p6_ortak as o
    k, dis = ortam
    app = o.uygulama()
    editor = o.Istemci(app, k["tid"], "editor", k["kullanici"]["editor"]); viewer = o.Istemci(app, k["tid"], "viewer", k["kullanici"]["viewer"])
    kok = f"/v1/portfoyler/{k['pf']}/kgup-eak"; gun = "2026-12-15"
    g = viewer.get(kok, params={"gun": gun})
    assert g.status_code == 200 and g.json()["uzlasma"]["kapsam"] == "30/30" and len(g.json()["birimler"]) == 30
    p = editor.post(kok, json={"gun": gun})
    assert p.status_code == 200 and p.json()["durum"] == "tamam"
    z = viewer.get(f"{kok}/kayitlar/{p.json()['kayit_id']}/dosya", params={"tur": "zip"})
    adlar = zipfile.ZipFile(io.BytesIO(z.content)).namelist()
    kgup = [a for a in adlar if a.endswith("KGUP.csv")]; eak = [a for a in adlar if a.endswith("EAK.csv")]
    assert z.status_code == 200 and len(kgup) == len(eak) == 30 and len(adlar) == len(set(adlar))                              # 60 kurum dosyası; aynı adlı dosyalar ayrı ünite dizininde
    assert len({a.rsplit("/", 1)[0] for a in kgup}) == 30
    zf = zipfile.ZipFile(io.BytesIO(z.content)); toplam = 0.0
    for a in kgup:
        satirlar = zf.read(a).decode("utf-8").strip().split("\n")
        assert satirlar[0] == "Saat,Miktar" and len(satirlar) == 25
        toplam += sum(float(x.split(",")[1]) for x in satirlar[1:])
    assert toplam == pytest.approx(g.json()["uzlasma"]["portfoy_toplami_mwh"], abs=0.05)                                         # Σ MW×saat = portföy toplamı (üç hane yuvarlama payı)
    assert o.Istemci(app, dis["tid"], "admin", dis["kullanici"]["admin"]).get(kok, params={"gun": gun}).status_code == 404


def test_olcek_durum_ucu_yalniz_yonetici_ve_veri_tasimaz(monkeypatch):
    from fastapi import FastAPI

    from apps.api import p6
    from pvquant.services import p6_onbellek
    from tests import p6_ortak as o
    app = o.uygulama()
    assert o.Istemci(app, "00000000-0000-4000-8000-000000000001", "viewer").get("/v1/p6/olcek").status_code == 403
    assert o.Istemci(app, "00000000-0000-4000-8000-000000000001", "editor").get("/v1/p6/olcek").status_code == 403
    p6_onbellek.temizle()
    p6_onbellek.getir("deneme", {z: "x" for z in p6_onbellek.ZORUNLU}, lambda: {"gizli": "sonuç"})
    r = o.Istemci(app, "00000000-0000-4000-8000-000000000001", "admin").get("/v1/p6/olcek")
    assert r.status_code == 200 and r.json()["onbellek"]["kayit"] == 1 and r.json()["onbellek"]["sayac"]["iska"] == 1 and "gizli" not in r.text and "sonuç" not in r.text.replace("sonuç saklanmaz", "")
    assert r.json()["onbellek"]["anahtar_parcalari"] == list(p6_onbellek.ZORUNLU)
    p6_onbellek.temizle()
    monkeypatch.setenv("PVQ_P6", "1"); monkeypatch.setenv("PVQ_P6_MODULLER", "risk")
    kapali = FastAPI(); p6.bagla(kapali)
    assert "/v1/p6/olcek" not in kapali.openapi()["paths"]                                                                    # modül listeden çıkarılınca uç yok
