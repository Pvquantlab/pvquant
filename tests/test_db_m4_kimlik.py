"""M4 (P6-20261222-V2, DB) — tam kimlik gerçek servis sonuçlarında ve ara kayıt koruması gerçek kayıtla (MT-401, MT-403, MT-404, MT-405 / PT-1001).

Sentetik iki üyeli DSG (M2 testinin tohumu) + iki üyeli toplayıcı. Müşteri verisi yok; kayıtlar test kiracısına yazılır ve silinir."""
from __future__ import annotations

import json
import uuid

import numpy as np
import pandas as pd
from sqlalchemy import text

from pvquant.db import sistem_baglami, tenant_baglami
from pvquant.ext.turkiye import kural_sicili as ks
from pvquant.services import finansal_etki_service as fe
from pvquant.services import portfoy_dsg_service as sd
from pvquant.services import portfoy_finans_service as pfs
from pvquant.services import portfoy_tahmin_service as pt
from pvquant.services import portfoy_varlik_service as pv
from test_db_m2_esik_ekrana import BUGUN, TZ, _profil, dsg_yil_siniri  # noqa: F401 — sentetik tohum (fixture)

ESKI = "5d38266c1be520fa"   # taban sicil özeti
TAM5 = "edt-2026-V100-edta_ayrik+kupst-14907+afl4500+dsg5"


def _santral(tid, pid):
    return next(p for p in pt.santraller(tid, pid, BUGUN) if p["name"])


def _plant(p):
    return {"id": p["id"], "name": p["name"], "capacity_kwp": p["capacity_kwp"], "tz": p["tz"], "lat": p.get("lat"), "lon": p.get("lon"), "params_json": p.get("params_json") or {}, "archived": False}


def test_db_mt401_tek_santral_ozeti_tam_kimlik_ve_kayit(dsg_yil_siniri):
    tid, pid, tp, pl = dsg_yil_siniri
    plant = _plant(_santral(tid, pid))
    o = fe.ozet(tid, plant, "2026-12-30", bugun=BUGUN)
    m = o["meta"]
    assert m["kural_surumu_tam"] == TAM5 and o["uzlastirma"]["kural_surumu_tam"] == TAM5     # tabanda None
    assert m["kural_surumu"] == "edt-2026-V100-edta_ayrik+kupst-14907" and m["kural_sicili_sha"] == ks.sicil_sha16()
    sid = fe.kaydet(tid, o, plant["id"])
    s = fe.son(tid, plant["id"], "2026-12-30", plant=plant)
    assert s["id"] == sid and s["meta"]["kural_surumu_tam"] == TAM5                           # kimlik kayıtla taşınır ve geri okunur
    assert s["toplam"] == o["toplam"]
    y = fe.ozet(tid, plant, "2026-W53", bugun=BUGUN)                                         # yıl sınırı: iki kimlik, sıralı
    assert y["meta"]["kural_surumu_tam"] == TAM5 + " | edt-2026-V100-edta_ayrik+kupst-14907+afl7500+dsg4_9"


def test_db_mt403_eski_null_kayit_okunur_ve_degismez(dsg_yil_siniri):
    tid, pid, tp, pl = dsg_yil_siniri
    plant = _plant(_santral(tid, pid))
    o = fe.ozet(tid, plant, "2026-12-30", bugun=BUGUN)
    o["meta"]["kural_surumu_tam"] = None; o["meta"]["kural_sicili_sha"] = ESKI               # M öncesi kaydın biçimi (alan null, eski sicil)
    sid = fe.kaydet(tid, o, plant["id"])
    with tenant_baglami(tid) as s:
        once = s.execute(text("SELECT md5(CAST(meta_json AS text) || CAST(toplam_json AS text) || CAST(uzlastirma_json AS text)), hesap_zamani FROM finansal_etki_sonuc WHERE id = CAST(:i AS uuid)"), {"i": sid}).first()
    k = fe.son(tid, plant["id"], "2026-12-30", plant=plant)
    assert k is not None and k["id"] == sid                                                    # eski kayıt okunur (tek santral yolu kimliğe bakmaz)
    assert k["meta"]["kural_surumu_tam"] is None and k["meta"]["kural_surumu"] == "edt-2026-V100-edta_ayrik+kupst-14907"   # ekranın yedeği dolu
    assert k["uzlastirma"]["kural_surumu"] == "edt-2026-V100-edta_ayrik+kupst-14907"
    with tenant_baglami(tid) as s:
        sonra = s.execute(text("SELECT md5(CAST(meta_json AS text) || CAST(toplam_json AS text) || CAST(uzlastirma_json AS text)), hesap_zamani FROM finansal_etki_sonuc WHERE id = CAST(:i AS uuid)"), {"i": sid}).first()
        adet = s.execute(text("SELECT count(*) FROM finansal_etki_sonuc WHERE plant_id = CAST(:p AS uuid)"), {"p": plant["id"]}).scalar()
    assert tuple(once) == tuple(sonra) and adet == 1                                           # okuma kaydı değiştirmedi, yeni satır yazmadı


def _toplayiciya_iki_uye(tid, tp):
    """Toplayıcıya iki yeni sentetik santral (DSG üyeleri aynı anda iki portföyde olamaz)."""
    idx = pd.date_range(pd.Timestamp("2027-01-02", tz=TZ), pd.Timestamp("2027-01-03", tz=TZ), freq="h", inclusive="left").tz_convert("UTC")
    yeni = []
    with sistem_baglami() as s:
        for ad, kap, carpan in (("T1", 800.0, 1.08), ("T2", 500.0, 0.91)):
            p = str(uuid.uuid4()); p50 = _profil(kap, idx); yeni.append((ad, p))
            s.execute(text("INSERT INTO plants(id, tenant_id, name, capacity_kwp, lat, lon, tz, params_json) VALUES(:p, :t, :ad, :kap, 37.0, 32.0, :tz, '{\"segment\": \"lisansli_serbest\"}')"),
                      {"p": p, "t": tid, "ad": f"Sentetik {ad}", "kap": kap, "tz": TZ})
            s.execute(text("INSERT INTO scada_hourly(tenant_id, plant_id, ts_utc, power_kw, energy_kwh, flag, kapsama_dk) VALUES(:t, :p, :ts, :kw, :kw, 'valid', 60)"),
                      [{"t": tid, "p": p, "ts": t.to_pydatetime(), "kw": float(v)} for t, v in zip(idx, np.clip(p50 * carpan, 0, None), strict=True)])
            ra = (pd.Timestamp("2027-01-01", tz=TZ)).tz_convert("UTC").normalize() + pd.Timedelta(hours=10)
            rid = s.execute(text("INSERT INTO forecast_runs(tenant_id, plant_id, run_at, mode, model, meteo_source, meteo_ozet_json) VALUES(CAST(:t AS uuid), :p, :ra, 'B', 'barhdadi_bennis', 'acik-nwp', '{}') RETURNING id"),
                            {"t": tid, "p": p, "ra": ra.to_pydatetime()}).scalar()
            s.execute(text("INSERT INTO forecast_values(tenant_id, run_id, plant_id, ts_utc, p50_kw, p10_kw, p90_kw) VALUES(:t, :r, :p, :ts, :p50, :p10, :p90)"),
                      [{"t": tid, "r": rid, "p": p, "ts": t.to_pydatetime(), "p50": float(a), "p10": float(a * 0.8), "p90": float(min(a * 1.2, kap))} for t, a in zip(idx, p50, strict=True)])
    for ad, p in yeni:
        pv.uyelik_ekle(tid, tp, p, "2025-01-01", dogrulama="dogrulandi", belge_adi=f"{ad}.pdf")
    with tenant_baglami(tid, "00000000-0000-4000-8000-0000000000b1") as s:
        s.execute(text("UPDATE portfoy_uyelik SET onay_durumu = 'onaylandi'"))


def test_db_mt404_portfoy_dsg_donemi_kimligi_dsg_ve_toplayici(dsg_yil_siniri):
    tid, pid, tp, pl = dsg_yil_siniri
    o = sd.donem(tid, pid, "2026-W53", bugun=BUGUN)
    assert o["durum"] == "ok"
    tam = o["dsg"]["kural_surumu_tam"]
    assert tam == o["meta"]["kural_surumu_tam"] and tam.split(" | ") == sorted(tam.split(" | "))
    assert [x.rsplit("+", 1)[1] for x in tam.split(" | ")] == ["dsg5", "dsg4_9"]            # MT-402: yıl sınırında iki oran (sıra dizgiden: afl4500 < afl7500)
    assert o["dsg"]["kural_surumu"] == o["meta"]["kural_surumu"] and "dsg" not in o["dsg"]["kural_surumu"]   # eski alan aynen
    assert o["meta"]["kural_sicili_sha"] == ks.sicil_sha16()
    g = sd.donem(tid, pid, "2026-12-30", bugun=BUGUN)
    assert g["dsg"]["kural_surumu_tam"].endswith("+dsg5") and " | " not in g["dsg"]["kural_surumu_tam"]
    _toplayiciya_iki_uye(tid, tp)
    t = sd.donem(tid, tp, "2027-01-02", bugun=BUGUN, tur_motoru="toplayici")
    assert t["durum"] == "ok" and t["dsg"]["n_saat"] == 24
    assert t["dsg"]["kural_surumu_tam"].endswith("+dsg-yok") and t["meta"]["kural_surumu_tam"] == t["dsg"]["kural_surumu_tam"]   # toplayıcı: eşik yok
    assert "dsg4_9" not in t["dsg"]["kural_surumu_tam"] and t["kural"]["esik"] is None
    # kayıt: gece işinin yazdığı biçimde saklanır ve kimlik kayıtta okunur
    sid = pv.sonuc_kaydet(tid, pid, "dsg", {"kod": "2026-W53", "bas": o["donem"]["bas"], "bit": o["donem"]["bit"]}, o, o["meta"])
    r = pv.son_sonuc(tid, pid, "dsg", "2026-W53")
    assert r["id"] == sid and r["meta_json"]["kural_surumu_tam"] == tam and r["sonuc_json"]["dsg"]["kural_surumu_tam"] == tam


def test_db_mt405_gercek_ara_kayit_gecerli_damga_okunur_eski_damga_yeniden_hesaplanir(dsg_yil_siniri):
    tid, pid, tp, pl = dsg_yil_siniri
    kod = "2027-01-02"
    f = pfs.donem(tid, pid, kod, bugun=BUGUN, kapanis_oku=False)                               # gece işinin hesabı
    assert f["durum"] == "ok" and f["meta"]["kural_sicili_sha"] == ks.sicil_sha16() and f["meta"]["kimlik_reddi"] == []
    assert f["meta"]["kural_surumu_tam"] and "dsg4_9" in f["meta"]["kural_surumu_tam"]         # portföy sonucu tam kimliği taşır
    sid = pv.sonuc_kaydet(tid, pid, "finans", {"kod": kod, "bas": f["donem"]["bas"], "bit": f["donem"]["bit"]}, f, f["meta"])
    a = pfs.donem(tid, pid, kod, bugun=BUGUN)
    assert a.get("ara") is True and a["kayit"]["id"] == sid and a["toplam"] == f["toplam"]     # geçerli damga → önbellek isabeti
    # daha yeni bir kayıt ESKİ sicille yazılmış olsun (M öncesi gece işi; tablo yalnız ekleme — kayıt değiştirilmez, yenisi eklenir)
    eski = json.loads(json.dumps(f, default=str)); eski["meta"]["kural_sicili_sha"] = ESKI; eski["toplam"] = {**eski["toplam"], "tutar_tl": 987654.0}
    pv.sonuc_kaydet(tid, pid, "finans", {"kod": kod, "bas": f["donem"]["bas"], "bit": f["donem"]["bit"]}, eski, eski["meta"])
    assert pfs.ara_kaydi(tid, pid, kod) is None
    y = pfs.donem(tid, pid, kod, bugun=BUGUN)
    assert y["durum"] == "ok" and not y.get("ara") and not y.get("kayitli")                    # eski damga → kullanılmadı, anında hesaplandı
    assert y["toplam"] == f["toplam"] and y["toplam"]["tutar_tl"] != 987654.0 and y["meta"]["kural_sicili_sha"] == ks.sicil_sha16()
    # boş kimlik de reddedilir
    bos = json.loads(json.dumps(eski)); bos["meta"].pop("kural_sicili_sha")
    pv.sonuc_kaydet(tid, pid, "finans", {"kod": kod, "bas": f["donem"]["bas"], "bit": f["donem"]["bit"]}, bos, bos["meta"])
    assert pfs.ara_kaydi(tid, pid, kod) is None
    # 2027 öncesi dönemde aynı eski damgalı kayıt eskisi gibi okunur
    g = pfs.donem(tid, pid, "2026-12-30", bugun=BUGUN, kapanis_oku=False)
    g = json.loads(json.dumps(g, default=str)); g["meta"]["kural_sicili_sha"] = ESKI
    gid = pv.sonuc_kaydet(tid, pid, "finans", {"kod": "2026-12-30", "bas": g["donem"]["bas"], "bit": g["donem"]["bit"]}, g, g["meta"])
    e = pfs.donem(tid, pid, "2026-12-30", bugun=BUGUN)
    assert e.get("ara") is True and e["kayit"]["id"] == gid


def test_db_mt405_portfoy_eski_damgali_santral_kaydini_toplamaz(dsg_yil_siniri):
    tid, pid, tp, pl = dsg_yil_siniri
    kod = "2027-01-02"
    for p in pt.santraller(tid, pid, BUGUN):
        plant = _plant(p); o = fe.ozet(tid, plant, kod, bugun=BUGUN)
        o["meta"]["kural_sicili_sha"] = ESKI; o["toplam"] = {**o["toplam"], "tutar_tl": 123456.0}   # eski sicille yazılmış, sayısı bugünkü hesaptan farklı kayıt
        fe.kaydet(tid, o, plant["id"])
        assert fe.son(tid, plant["id"], kod, donem_bit=pd.Timestamp("2027-01-03").date(), plant=plant) is not None   # tek santral yolu kaydı OKUR (değişmedi)
    r = pfs.donem(tid, pid, kod, bugun=BUGUN, kapanis_oku=False)
    assert sorted(r["meta"]["kimlik_reddi"]) == ["Sentetik A", "Sentetik B"] and set(r["kaynaklar"].values()) == {"anında"}
    assert all((s.get("toplam") or {}).get("tutar_tl") != 123456.0 for s in r["santraller"])   # eski kaydın sayısı toplanmadı
