"""P6 6.3 — portföy aylık raporu. KT-301…303, dönem sınırları, eksik veri, K-1, yetki süzgeci, 1.5.0 şeması ve üç biçimin tutarlılığı.
Saf testler DB'siz; `test_db_*` gerçek ürün yolunu (servis + API + RLS) sınar. Veriler SENTETİKTİR."""
from __future__ import annotations

import io
import json
from datetime import date

import pytest

from pvquant.ext.platform import p6_k1
from pvquant.ext.platform import p6_rapor as pr

BUGUN = date(2026, 12, 14)


# ------------------------------------------------------------------------------------------------ saf: dönem
def test_donem_tek_ay_aralik_ocak_ve_artik_yil_subati():
    d = pr.donem_coz("2026-11", BUGUN)
    assert (d["kod"], d["bas"], d["bit"], d["gun"], d["durum"], d["tamamlandi"], d["kapsanan_gun"]) == ("2026-11", date(2026, 11, 1), date(2026, 12, 1), 30, "tamamlandi", True, 30)
    a = pr.donem_coz("2026-12", date(2027, 2, 3), "2027-01")                      # aralık → ocak: yıl geçişi
    assert (a["kod"], a["bas"], a["bit"], a["gun"], a["ay_sayisi"], a["ad"]) == ("2026-12_2027-01", date(2026, 12, 1), date(2027, 2, 1), 62, 2, "Aralık 2026 – Ocak 2027")
    o = pr.donem_coz("2027-01", date(2027, 3, 1))
    assert (o["bas"], o["bit"], o["gun"]) == (date(2027, 1, 1), date(2027, 2, 1), 31)
    assert pr.donem_coz("2028-02", date(2028, 4, 1))["gun"] == 29 and pr.donem_coz("2028-02", date(2028, 4, 1))["subat_gunu"] == 29     # artık yıl
    assert pr.donem_coz("2027-02", date(2027, 4, 1))["gun"] == 28
    assert [pr.donem_coz(k, date(2029, 1, 1))["gun"] * 24 for k in ("2027-02", "2028-02", "2027-04", "2027-01")] == [672, 696, 720, 744]   # KT-1003 saat sayıları


def test_donem_suren_baslamamis_ve_gecersiz_girdiler():
    s = pr.donem_coz("2026-12", BUGUN)
    assert (s["durum"], s["tamamlandi"], s["kapsanan_bit"], s["kapsanan_gun"], s["gun"]) == ("devam_ediyor", False, BUGUN, 13, 31)
    b = pr.donem_coz("2027-03", BUGUN)
    assert (b["durum"], b["kapsanan_gun"], b["kapsanan_bit"]) == ("baslamadi", 0, date(2027, 3, 1))
    for bozuk in ("2026", "2026-13", "11-2026", "", None, "2026-1a"):
        with pytest.raises(pr.RaporHatasi):
            pr.donem_coz(bozuk, BUGUN)
    with pytest.raises(pr.RaporHatasi):
        pr.donem_coz("2026-11", BUGUN, "2026-10")                                 # ters aralık
    with pytest.raises(pr.RaporHatasi):
        pr.donem_coz("2026-01", date(2027, 6, 1), "2027-01")                      # 13 ay
    assert pr.donem_coz("2026-01", date(2027, 6, 1), "2026-12")["ay_sayisi"] == 12


# ------------------------------------------------------------------------------------------------ saf: sahiplik ve kural dipnotları
def _uyelik(uid, pid, ad, bas, bit=None, onay="onaylandi", kap=1000.0):
    return {"id": uid, "plant_id": pid, "santral": ad, "gecerli_bas": bas, "gecerli_bit": bit, "onay_durumu": onay, "capacity_kwp": kap, "segment": "lisansli_serbest",
            "kaynak": "beyan", "dogrulama": "beyan"}


def test_kt303_ay_ortasi_sahiplik_degisimi_iki_dilim_cakismaz():
    bas, bit = date(2027, 3, 1), date(2027, 4, 1)
    u = [_uyelik("u1", "p1", "GES A", "2026-08-01", "2027-03-18"), _uyelik("u2", "p1", "GES A", "2027-03-18"), _uyelik("u3", "p2", "GES B", "2026-08-01"),
         _uyelik("u4", "p3", "GES C", "2027-03-01", onay="bekliyor"), _uyelik("u5", "p4", "GES D", "2027-04-01")]
    d = pr.sahiplik_dilimleri(u, bas, bit)
    assert [(x["uye"], x["bas"], x["bit"], x["gun"], x["donem_icinde_basladi"], x["donem_icinde_bitti"]) for x in d] == [
        ("GES A", date(2027, 3, 1), date(2027, 3, 18), 17, False, True), ("GES A", date(2027, 3, 18), date(2027, 4, 1), 14, True, False),
        ("GES B", date(2027, 3, 1), date(2027, 4, 1), 31, False, False)]
    a = [x for x in d if x["uye"] == "GES A"]
    assert a[0]["bit"] == a[1]["bas"] and sum(x["gun"] for x in a) == 31                                   # dilimler çakışmaz ve ayı tam kapsar: üretim iki kez sayılmaz
    assert not [x for x in d if x["uye"] in ("GES C", "GES D")]                                             # onay bekleyen ve dönem dışı üyelik rapora girmez


def test_kt302_ekim_kasim_2026_kural_dipnotlari_v_ve_kupst_ayri():
    d = pr.kural_dipnotlari(date(2026, 10, 1), date(2026, 12, 1), ["lisansli_serbest"])
    assert d[0]["bas"] == date(2026, 10, 1) and d[-1]["bit"] == date(2026, 12, 1) and all(d[i]["bit"] == d[i + 1]["bas"] for i in range(len(d) - 1))   # boşluksuz, çakışmasız
    ekim = [x for x in d if x["bit"] <= date(2026, 11, 1)]; kasim = [x for x in d if x["bas"] >= date(2026, 11, 1)]
    assert {x["v"] for x in ekim} == {150} and {x["v"] for x in kasim} == {100}
    assert all(any("14029" in k for k in x["kupst_surumleri"]) for x in ekim) and all(any("14907" in k for k in x["kupst_surumleri"]) for x in kasim)
    assert kasim[0]["bas"] == date(2026, 11, 1) and not any(x["on_hesap"] for x in d)
    o = pr.kural_dipnotlari(date(2026, 12, 1), date(2027, 2, 1))
    sinir = [x for x in o if x["bas"] == date(2027, 1, 1)]
    assert len(sinir) == 1 and sinir[0]["on_hesap"] is True and not any(x["on_hesap"] for x in o if x["bit"] <= date(2027, 1, 1))     # 2027 dilimi ayrı ve ön hesap


# ------------------------------------------------------------------------------------------------ saf: rapor kurma
def _girdi(donem="2026-11", bugun=date(2026, 12, 20), finans="var", rol="admin", **ek):
    dn = pr.donem_coz(donem, bugun)
    dil = pr.sahiplik_dilimleri([_uyelik("u1", "p1", "GES A", "2026-08-01"), _uyelik("u2", "p2", "GES B", "2026-08-01", kap=800.0)], dn["bas"], dn["bit"])
    saat = dn["gun"] * 24
    for x, (u, t) in zip(dil, ((120.5, 118.25), (80.25, 84.0)), strict=True):
        x.update({"uretim_mwh": u, "tahmin_mwh": t, "olcum_saat": saat, "beklenen_saat": saat, "ortak_saat": saat, "ortak_uretim_mwh": u, "ortak_tahmin_mwh": t,
                  "veri": {"tur": "yerel", "neden": None, "tahmin_nedeni": None}})
    f = None if finans != "var" else {"edt_grup_tl": -1000.01, "edt_bireysel_tl": -50.0, "netlesme_farki_tl": 120.0, "kupst_uye_tl": -30.0, "sozlesme": None, "yontem_ad": "sapma payı",
                                     "fiyat": {"epias_saat": 720, "senaryo_saat": 0}, "hesap_durumu": "tam", "revizyon_no": 1, "neden": None, "hesap_zamani": "2026-12-02T03:00:00",
                                     "kayit_id": "k-1"}
    g = {"portfoy": {"id": "pf-1", "ad": "Sentetik DSG", "tur": "dsg"}, "donem": dn, "dilimler": dil, "gunluk": [], "finans": f, "finans_nedeni": None if f else "Hesap kaydı yok.",
         "kesinlik": {"kod": "nihai_gunu_gecti", "ad": "Kesin değil: nihai bildirim günü geçti"}, "takvim": None, "risk": None, "kapsama": None, "belgeler": [], "bildirilen_gun": 0,
         "bildirilen_mwh": None, "dipnotlar": pr.kural_dipnotlari(dn["bas"], dn["bit"]), "bugun": bugun, "uretim_zamani": "2026-12-20T09:00:00+00:00", **ek}
    return pr.yetki_suz(g, rol)


def test_rapor_toplamlar_sapma_ortak_saatlerden_ve_sema():
    r = pr.rapor_kur(_girdi())
    pr.sema_dogrula(r)
    b = r["portfolio"]
    assert r["schema_version"] == "1.5.0" and r["kind"] == "portfolio_monthly" and len(r["content_sha256"]) == 64
    assert b["production"]["actual_mwh"] == 200.75 and b["program"]["forecast_mwh"] == 202.25 and b["production"]["complete"] is True and b["production"]["measurement_coverage_pct"] == 100.0
    assert b["deviation"]["mwh"] == -1.5 and b["deviation"]["pct"] == -0.74 and b["deviation"]["common_hours"] == 1440
    s = b["settlement"]
    assert s["label"] == "hesaplanan" and s["items"] == {"netting_group_tl": -1000.01, "individual_imbalance_tl": -50.0, "netting_difference_tl": 120.0, "charges_kupst_tl": -30.0}
    assert s["totals"]["amount_tl"] == -1050.01 and s["preliminary"] is None and s["finality"] == "nihai_gunu_gecti"            # KÜPST ayrı kalem: toplama katılmaz
    assert b["capacity"] == {"installed_kwp_at_start": 1800.0, "installed_kwp_at_end": 1800.0, "member_count": 2}
    r2 = pr.rapor_kur({**_girdi(), "uretim_zamani": "2027-01-01T00:00:00+00:00"})
    assert r2["content_sha256"] == r["content_sha256"] and r2["generated_at"] != r["generated_at"]                            # özet içerikten; üretim zamanı özeti değiştirmez
    with pytest.raises(Exception):
        pr.sema_dogrula({**r, "portfolio": {**b, "fazladan_alan": 1}})                                                         # sözleşme dışı alan reddedilir


def test_sapma_farkli_saat_kumelerini_kiyaslamaz_ve_eksik_sifir_olmaz():
    g = _girdi()
    a, b_ = g["dilimler"]
    # GES A: 720 saat ölçüm, tahmin yalnız 360 saatte. Ortak 360 saat: ölçüm 60, tahmin 59. Eski toplam farkı (120,5 − 59) yanıltıcı olurdu.
    a.update({"tahmin_mwh": 59.0, "ortak_saat": 360, "ortak_uretim_mwh": 60.0, "ortak_tahmin_mwh": 59.0})
    r = pr.rapor_kur(g)
    assert r["portfolio"]["deviation"]["mwh"] == pytest.approx(60.0 + 80.25 - 59.0 - 84.0) and r["portfolio"]["deviation"]["common_hours"] == 360 + 720
    # GES B'nin ölçümü hiç yok: üretim toplamı ve sapma BOŞ; 0 değil. Nedeni eksikler listesinde.
    b_.update({"uretim_mwh": None, "olcum_saat": 0, "ortak_saat": 0, "ortak_uretim_mwh": None, "ortak_tahmin_mwh": None, "veri": {"tur": "yerel", "neden": "dönemde geçerli ölçüm yok", "tahmin_nedeni": None}})
    r = pr.rapor_kur(g); b = r["portfolio"]
    pr.sema_dogrula(r)
    assert b["production"]["actual_mwh"] is None and b["deviation"]["mwh"] is None and b["deviation"]["pct"] is None and b["production"]["complete"] is False
    assert {"field": "production.actual_mwh", "member": "GES B", "reason": "dönemde geçerli ölçüm yok"} in b["missing"]
    assert [m["actual_mwh"] for m in b["membership_timeline"]] == [120.5, None]
    # kısmi ölçüm: değer yazılır ama «tamamlandı» denmez ve not düşülür
    g2 = _girdi(); g2["dilimler"][0].update({"olcum_saat": 700})
    b2 = pr.rapor_kur(g2)["portfolio"]
    assert b2["production"]["complete"] is False and b2["production"]["measurement_coverage_pct"] == pytest.approx(98.6) and any("yalnız ölçülen saatlerin toplamıdır" in n for n in b2["notes"])


def test_finans_kaydi_yoksa_bolum_bos_ve_eksik_kalem_toplanmaz():
    b = pr.rapor_kur(_girdi(finans="yok"))["portfolio"]
    assert b["settlement"] is None and {"field": "settlement", "member": None, "reason": "Hesap kaydı yok."} in b["missing"]
    g = _girdi(); g["finans"]["edt_bireysel_tl"] = None
    s = pr.rapor_kur(g)["portfolio"]["settlement"]
    assert s["items"]["individual_imbalance_tl"] is None and s["totals"]["amount_tl"] is None                                   # KT-301: eksik kalem 0 değil boş; kısmi toplam yazılmaz


def test_k1_2027_donemi_on_hesap_etiketi_toplama_girmez():
    r = pr.rapor_kur(_girdi(donem="2027-01", bugun=date(2027, 3, 1)))
    pr.sema_dogrula(r)
    s = r["portfolio"]["settlement"]
    assert s["label"] == p6_k1.ETIKET == "Ön hesap — kurum teyidi bekliyor" and s["items"] == {} and s["totals"]["amount_tl"] is None
    assert s["preliminary"]["label"] == p6_k1.ETIKET and s["preliminary"]["items"]["netting_group_tl"] == -1000.01 and s["preliminary"]["period"] == {"bas": "2027-01-01", "bit": "2027-01-31"}
    assert "katılmaz" in s["totals"]["note"] and all(f["preliminary"] for f in r["portfolio"]["rule_footnotes"])
    eski = pr.rapor_kur(_girdi(donem="2026-12", bugun=date(2027, 3, 1)))["portfolio"]["settlement"]
    assert eski["preliminary"] is None and eski["totals"]["amount_tl"] == -1050.01                                              # 31.12.2026 ve öncesi etkilenmez


def test_izleyicide_para_alanlari_uretilmez():
    r = pr.rapor_kur(_girdi(rol="viewer"))
    pr.sema_dogrula(r)
    b = r["portfolio"]; metin = json.dumps(r, ensure_ascii=False)
    assert b["settlement"] is None and b["visibility"] == {"rol": "viewer", "para_alanlari": False} and b["production"]["actual_mwh"] == 200.75
    for sizinti in ("-1000.01", "-1050.01", "-50.0", "120.0", "-30.0", "sapma payı", "netting_group_tl"):
        assert sizinti not in metin, sizinti
    assert any(m["field"] == "settlement" and "görmez" in m["reason"] for m in b["missing"])
    for rol in (None, "", "bilinmeyen"):
        assert pr.rapor_kur(_girdi(rol=rol))["portfolio"]["settlement"] is None                                                # tanınmayan rol para görmez (kapalı varsayılan)
    assert pr.rapor_kur(_girdi(rol="editor"))["portfolio"]["settlement"] is not None


def test_uc_bicim_ayni_sozlukten_ayni_toplamlar_ve_turkce_karakter():
    from openpyxl import load_workbook
    from pypdf import PdfReader
    g = _girdi(); g["portfoy"]["ad"] = "Çağrı Şırnak Öğütücü İğdır DSG"
    g["gunluk"] = [{"day": "2026-11-01", "actual_mwh": 6.5, "forecast_mwh": 6.75, "deviation_mwh": -0.25, "measured_hours": 48, "expected_hours": 48, "members": 2}]
    r = pr.rapor_kur(g)
    j = json.loads(pr.rapor_json(r).decode("utf-8"))
    assert j == json.loads(json.dumps(r, default=str)) and j["portfolio"]["name"] == "Çağrı Şırnak Öğütücü İğdır DSG"
    wb = load_workbook(io.BytesIO(pr.rapor_xlsx(r)))
    assert wb.sheetnames == ["Özet", "Üyelik zaman çizgisi", "Kural dipnotları", "Netleşme ve masraf", "Günlük", "Eksikler"]
    assert all(ws.sheet_state == "visible" for ws in wb.worksheets) and len(wb.defined_names) == 0                              # gizli sayfa ya da tanımlı ad yok
    hucre = {(ws.title, c.value) for ws in wb.worksheets for row in ws.iter_rows() for c in row if c.value is not None}
    sayilar = {v for _, v in hucre if isinstance(v, (int, float))}
    assert {200.75, 202.25, -1.5, -1000.01, -1050.01, -30.0, 120.5, 80.25} <= sayilar
    assert ("Özet", "Portföy: Çağrı Şırnak Öğütücü İğdır DSG") in hucre
    pdf = pr.rapor_pdf(r)
    assert pdf[:5] == b"%PDF-"
    yazi = " ".join((s.extract_text() or "") for s in PdfReader(io.BytesIO(pdf)).pages)
    duz = " ".join(yazi.split())
    for beklenen in ("Çağrı Şırnak Öğütücü İğdır DSG", "200,750", "202,250", "-1.000,01", "-1.050,01", "Kasım 2026", "Eksikler"):
        assert beklenen in duz, beklenen
    assert len(PdfReader(io.BytesIO(pdf)).pages) >= 1
    # uzun tablo sayfa taşmadan bölünür: 31 günlük günlük tablo + 40 üyeli zaman çizgisi
    g3 = _girdi(); temel = g3["dilimler"][0]
    g3["dilimler"] = [{**temel, "uye": f"Çok Uzun Adlı Sentetik Güneş Enerjisi Santrali {i:02d}", "plant_id": f"p{i}"} for i in range(40)]
    g3["gunluk"] = [{"day": f"2026-11-{i:02d}", "actual_mwh": 1.0, "forecast_mwh": 1.0, "deviation_mwh": 0.0, "measured_hours": 24, "expected_hours": 24, "members": 1} for i in range(1, 31)]
    uzun = PdfReader(io.BytesIO(pr.rapor_pdf(pr.rapor_kur(g3))))
    assert len(uzun.pages) >= 2 and "Santrali 39" in " ".join((s.extract_text() or "") for s in uzun.pages)


def test_tek_santral_rapor_sozlesmesi_degismedi():
    from pvquant.reporting import contracts
    assert contracts.SCHEMA_VERSION == "1.4.0" and pr.SEMA_SURUMU == "1.5.0"
    import pvquant.reporting.schemas as sch
    assert "p6_rapor" not in open(sch.__file__, encoding="utf-8").read()                                                       # tek santral şeması portföy bloğunu içe aktarmaz


# ------------------------------------------------------------------------------------------------ gerçek ürün yolu (DB)
@pytest.fixture(scope="module")
def ortam():
    from pvquant.db import sistem_baglami
    from pvquant.services import portfoy_varlik_service as pv
    from tests import p6_ortak as o
    o.sema_kur()
    with sistem_baglami() as s:
        k = o.kurulus_kur(s, "Örnek Portföy Yöneticisi 63", {"admin1": "admin", "admin2": "admin", "editor": "editor", "viewer": "viewer"})
        dis = o.kurulus_kur(s, "İlgisiz Kuruluş 63", {"admin": "admin"})
        k["plant"] = {}
        for i, (ad, kap) in enumerate((("GES A", 1000.0), ("GES B", 800.0), ("GES C", 600.0))):
            pid = o.santral_kur(s, k["tid"], ad, kap); k["plant"][ad] = pid
            if ad != "GES C":                                                           # C'nin ölçümü ve tahmini yok: eksik üye
                o.veri_yaz(s, k["tid"], pid, kap, date(2026, 10, 1), date(2026, 12, 22), olcum_son_haric=BUGUN, tohum=30 + i, carpan=1.0 + 0.02 * i)
    a1 = {"sub": k["kullanici"]["admin1"], "role": "admin"}; a2 = {"sub": k["kullanici"]["admin2"], "role": "admin"}
    k["pf"] = {}
    for ad, tur, uyeler in (("tam", "ozel", (("GES A", "2026-08-01", None), ("GES B", "2026-08-01", None))), ("eksikli", "ozel", (("GES A", "2026-08-01", None), ("GES C", "2026-08-01", None))),
                            ("degisim", "ozel", (("GES A", "2026-08-01", "2026-11-18"), ("GES B", "2026-08-01", None))), ("bos", "ozel", ()), ("onaysiz", "ozel", (("GES A", "2026-08-01", None),))):
        pf = pv.portfoy_ekle(k["tid"], f"63 {ad}", tur, "2026-01-01", aktor=a1); k["pf"][ad] = pf
        for u, bas, bit in uyeler:
            uid = pv.uyelik_ekle(k["tid"], pf, k["plant"][u], bas, bit, aktor=a1, bugun=BUGUN)
            if ad != "onaysiz":
                pv.uyelik_karar(k["tid"], uid, "onaylandi", a2, bugun=BUGUN)
    k["pf"]["dsg"] = pv.portfoy_ekle(k["tid"], "63 DSG", "dsg", "2026-01-01", dsg={"dsg_kodu": "D-63"}, aktor=a1)
    yield k, dis
    o.temizle([k["tid"], dis["tid"]])


def _akt(k, kim):
    return {"sub": k["kullanici"][kim], "role": {"admin1": "admin", "admin2": "admin", "editor": "editor", "viewer": "viewer"}[kim]}


def test_db_tamamlanmis_ay_uretim_tahmin_ve_gunluk_tutarli(ortam):
    from sqlalchemy import text

    from pvquant.db import tenant_baglami
    from pvquant.services import p6_rapor_service as rs
    k, _ = ortam
    r = rs.rapor(k["tid"], _akt(k, "admin1"), k["pf"]["tam"], "2026-11", bugun=BUGUN)
    b = r["portfolio"]
    with tenant_baglami(k["tid"]) as s:                                                # bağımsız toplam: ürün işlevi çağrılmadan, doğrudan ölçüm tablosundan
        beklenen = s.execute(text("SELECT sum(energy_kwh) / 1000.0, count(*) FROM scada_hourly WHERE plant_id = ANY(CAST(:p AS uuid[])) AND ts_utc >= '2026-10-31T21:00:00+00' "
                                  "AND ts_utc < '2026-11-30T21:00:00+00' AND flag = 'valid'"), {"p": [k["plant"]["GES A"], k["plant"]["GES B"]]}).first()
    assert b["period"]["complete"] is True and b["period"]["days"] == 30 and b["production"]["measured_hours"] == b["production"]["expected_hours"] == int(beklenen[1]) == 1440
    assert b["production"]["actual_mwh"] == pytest.approx(float(beklenen[0]), abs=0.001) and b["production"]["complete"] is True
    assert b["program"]["forecast_mwh"] is not None and b["deviation"]["common_hours"] == 1440
    assert b["deviation"]["mwh"] == pytest.approx(b["production"]["actual_mwh"] - b["program"]["forecast_mwh"], abs=0.002)
    assert len(b["daily"]) == 30 and b["daily"][0]["day"] == "2026-11-01" and b["daily"][-1]["day"] == "2026-11-30" and all(x["members"] == 2 and x["measured_hours"] == 48 for x in b["daily"])
    assert sum(x["actual_mwh"] for x in b["daily"]) == pytest.approx(b["production"]["actual_mwh"], abs=0.02)                  # günlük toplam = dönem toplamı (yuvarlama payı)
    assert [m["member"] for m in b["membership_timeline"]] == ["GES A", "GES B"] and b["capacity"]["member_count"] == 2
    assert b["settlement"] is None and any(m["field"] == "settlement" and "DSG" in m["reason"] for m in b["missing"])             # DSG olmayan portföyde netleşme bölümü yok
    assert b["rule_footnotes"][0]["v"] == 100 and b["missing"] and not any(m["field"].startswith("production") for m in b["missing"])


def test_db_suren_ay_bos_ay_eksik_uye_ve_onaysiz_uyelik(ortam):
    from pvquant.services import p6_rapor_service as rs
    k, _ = ortam
    s = rs.rapor(k["tid"], _akt(k, "editor"), k["pf"]["tam"], "2026-12", bugun=BUGUN)["portfolio"]
    assert s["period"]["status"] == "devam_ediyor" and s["period"]["complete"] is False and s["period"]["covered_days"] == 13 and s["production"]["expected_hours"] == 13 * 24 * 2
    assert s["production"]["measured_hours"] == 13 * 24 * 2 and s["production"]["complete"] is False and len(s["daily"]) == 13 and any("Dönem sürüyor" in n for n in s["notes"])
    g = rs.rapor(k["tid"], _akt(k, "editor"), k["pf"]["tam"], "2027-03", bugun=BUGUN)["portfolio"]                               # başlamamış ay
    assert g["period"]["status"] == "baslamadi" and g["production"]["actual_mwh"] is None and g["daily"] == [] and g["production"]["expected_hours"] == 0
    e = rs.rapor(k["tid"], _akt(k, "admin1"), k["pf"]["eksikli"], "2026-11", bugun=BUGUN)["portfolio"]
    assert e["production"]["actual_mwh"] is None and e["deviation"]["mwh"] is None and [m["actual_mwh"] is None for m in e["membership_timeline"]] == [False, True]
    assert {"field": "production.actual_mwh", "member": "GES C", "reason": "dönemde geçerli ölçüm yok"} in e["missing"] and all(x["actual_mwh"] is None for x in e["daily"])
    bos = rs.rapor(k["tid"], _akt(k, "admin1"), k["pf"]["bos"], "2026-11", bugun=BUGUN)["portfolio"]                             # üyesiz portföy, boş ay
    assert bos["membership_timeline"] == [] and bos["production"]["actual_mwh"] is None and bos["capacity"]["member_count"] == 0 and bos["daily"] == []
    on = rs.rapor(k["tid"], _akt(k, "admin1"), k["pf"]["onaysiz"], "2026-11", bugun=BUGUN)["portfolio"]
    assert on["membership_timeline"] == [] and any(m["field"] == "membership_timeline" and "onay" in m["reason"] for m in on["missing"])   # bekleyen üyelik sessizce yok sayılmaz


def test_db_kt303_ay_ortasi_uyelik_bitisi_toplam_uretim_degismez(ortam):
    from pvquant.services import p6_rapor_service as rs
    k, _ = ortam
    d = rs.rapor(k["tid"], _akt(k, "admin1"), k["pf"]["degisim"], "2026-11", bugun=BUGUN)["portfolio"]
    t = rs.rapor(k["tid"], _akt(k, "admin1"), k["pf"]["tam"], "2026-11", bugun=BUGUN)["portfolio"]
    a = [m for m in d["membership_timeline"] if m["member"] == "GES A"]
    assert [(m["start"], m["end_exclusive"], m["days"], m["ended_in_period"]) for m in a] == [("2026-11-01", "2026-11-18", 17, True)]
    a_tam = next(m for m in t["membership_timeline"] if m["member"] == "GES A")
    ilk17 = sum(x["actual_mwh"] for x in rs.rapor(k["tid"], _akt(k, "admin1"), k["pf"]["degisim"], "2026-11", bugun=BUGUN)["portfolio"]["daily"][:17])
    assert a[0]["actual_mwh"] < a_tam["actual_mwh"] and a[0]["measured_hours"] == 17 * 24
    assert d["capacity"] == {"installed_kwp_at_start": 1800.0, "installed_kwp_at_end": 800.0, "member_count": 2}
    assert [x["members"] for x in d["daily"]] == [2] * 17 + [1] * 13 and ilk17 > 0
    b_degisim = next(m for m in d["membership_timeline"] if m["member"] == "GES B"); b_tam = next(m for m in t["membership_timeline"] if m["member"] == "GES B")
    assert b_degisim["actual_mwh"] == b_tam["actual_mwh"]                                                                     # öbür üyenin üretimi sahiplik değişiminden etkilenmez


def test_db_api_roller_bicimler_baska_kurulus_ve_icerik_ozeti(ortam):
    from openpyxl import load_workbook
    from tests import p6_ortak as o
    k, dis = ortam
    app = o.uygulama()
    admin = o.Istemci(app, k["tid"], "admin", k["kullanici"]["admin1"]); viewer = o.Istemci(app, k["tid"], "viewer", k["kullanici"]["viewer"])
    yabanci = o.Istemci(app, dis["tid"], "admin", dis["kullanici"]["admin"])
    kok = f"/v1/portfoyler/{k['pf']['tam']}/aylik-rapor"; prm = {"donem": "2026-11", "bugun": BUGUN.isoformat()}
    r = admin.get(kok, params=prm)
    assert r.status_code == 200 and r.json()["schema_version"] == "1.5.0" and r.json()["portfolio"]["visibility"]["para_alanlari"] is True
    ozet = r.json()["content_sha256"]; uretim = r.json()["portfolio"]["production"]["actual_mwh"]
    assert yabanci.get(kok, params=prm).status_code == 404 and yabanci.get(f"{kok}/dosya", params={**prm, "fmt": "json"}).status_code == 404     # başka kuruluş: portföy «yok»
    v = viewer.get(kok, params=prm).json()
    assert v["portfolio"]["visibility"]["para_alanlari"] is False and v["portfolio"]["settlement"] is None and v["portfolio"]["production"]["actual_mwh"] == uretim
    for bozuk in ({"donem": "2026-13"}, {"donem": "2026-11", "son_donem": "2026-10"}, {"donem": "2026-11", "bugun": "14.12.2026"}):
        assert admin.get(kok, params=bozuk).status_code == 422
    assert admin.get(f"{kok}/dosya", params={**prm, "fmt": "docx"}).status_code == 422
    j = admin.get(f"{kok}/dosya", params={**prm, "fmt": "json", "icerik_sha256": ozet})
    assert j.status_code == 200 and j.headers["x-pvq-icerik-sha256"] == ozet and j.headers["cache-control"] == "no-store" and j.json()["content_sha256"] == ozet
    assert "portfoy_aylik_raporu_2026-11.json" in j.headers["content-disposition"]
    x = admin.get(f"{kok}/dosya", params={**prm, "fmt": "xlsx", "icerik_sha256": ozet})
    sayilar = {c.value for ws in load_workbook(io.BytesIO(x.content)).worksheets for row in ws.iter_rows() for c in row if isinstance(c.value, (int, float))}
    assert x.status_code == 200 and uretim in sayilar
    p = admin.get(f"{kok}/dosya", params={**prm, "fmt": "pdf", "icerik_sha256": ozet})
    assert p.status_code == 200 and p.content[:5] == b"%PDF-" and p.headers["x-pvq-icerik-sha256"] == ozet
    assert admin.get(f"{kok}/dosya", params={**prm, "fmt": "pdf", "icerik_sha256": "0" * 64}).status_code == 409                # önizlenen içerik değiştiyse dosya verilmez
    assert viewer.get(f"{kok}/dosya", params={**prm, "fmt": "json", "icerik_sha256": ozet}).status_code == 409                   # yöneticinin özetiyle izleyiciye para alanlı dosya çıkmaz
    assert "netting_group_tl" not in viewer.get(f"{kok}/dosya", params={**prm, "fmt": "json"}).text
    aralik = admin.get(kok, params={"donem": "2026-10", "son_donem": "2026-11", "bugun": BUGUN.isoformat()}).json()["portfolio"]
    assert aralik["period"]["code"] == "2026-10_2026-11" and aralik["period"]["days"] == 61 and len(aralik["daily"]) == 61 and {f["v"] for f in aralik["rule_footnotes"]} == {150, 100}


def test_db_dsg_kaydi_kesinlik_kapanis_revizyonu_ve_k1(ortam):
    from pvquant.services import p6_rapor_service as rs
    from pvquant.services import portfoy_varlik_service as pv
    k, _ = ortam
    pf = k["pf"]["dsg"]
    yok = rs.rapor(k["tid"], _akt(k, "admin1"), pf, "2026-11", bugun=date(2026, 12, 12))["portfolio"]
    assert yok["settlement"] is None and any(m["field"] == "settlement" and "2026-11" in m["reason"] and "0 yazılmadı" in m["reason"] for m in yok["missing"])
    def kaydet(donem, bas, bit, grup, sha="sentetik"):
        return pv.sonuc_kaydet(k["tid"], pf, "dsg", {"kod": donem, "bas": bas, "bit": bit},
                               {"dsg": {"edt_grup_tl": grup, "edt_bireysel_tl": -50.0, "netlesme_farki_tl": 120.0, "kupst_uye_tl": None}, "yontem_ad": "sapma payı",
                                "fiyat": {"epias_saat": 720, "senaryo_saat": 0}}, {"uyelik_anlik": [], **({"kural_sicili_sha": sha} if sha else {}), "hesap_durumu": "tam"})
    kaydet("2026-11", date(2026, 11, 1), date(2026, 12, 1), -1000.0)
    on = rs.rapor(k["tid"], _akt(k, "admin1"), pf, "2026-11", bugun=date(2026, 12, 12))["portfolio"]["settlement"]              # KT-301: 11 Aralık ön bildirim, 15 Aralık nihai
    assert on["finality"] == "on_bildirim" and on["finality_label"].startswith("Kesin değil") and on["calendar"]["on_bildirim"] == "2026-12-11" and on["calendar"]["nihai"] == "2026-12-15"
    assert on["items"]["netting_group_tl"] == -1000.0 and on["items"]["charges_kupst_tl"] is None and on["totals"]["amount_tl"] == -1050.0   # eksik KÜPST kalemi boş; 0 değil
    assert rs.rapor(k["tid"], _akt(k, "admin1"), pf, "2026-11", bugun=date(2026, 12, 5))["portfolio"]["settlement"]["finality"] == "on_bildirim_oncesi"
    sonra = rs.rapor(k["tid"], _akt(k, "admin1"), pf, "2026-11", bugun=date(2026, 12, 20))["portfolio"]["settlement"]
    assert sonra["finality"] == "nihai_gunu_gecti" and sonra["finality_label"].startswith("Kesin değil") and sonra["label"] == "hesaplanan"
    ilk_kayit = sonra["revision"]["record_id"]
    kaydet("2026-11", date(2026, 11, 1), date(2026, 12, 1), -900.0)                                                            # yeni hesap kaydı: rapor en yeni kaydı gösterir, eskisi silinmez
    yeni = rs.rapor(k["tid"], _akt(k, "admin1"), pf, "2026-11", bugun=date(2026, 12, 20))["portfolio"]["settlement"]
    assert yeni["items"]["netting_group_tl"] == -900.0 and yeni["revision"]["record_id"] != ilk_kayit and len(pv.sonuc_gecmisi(k["tid"], pf, "dsg", "2026-11")) == 2
    # PT-1001 (portföy yüzeyi): 2027 kuralından etkilenen ayda eski ya da eksik kural kimlikli kayıt KULLANILMAZ; 2026 kaydı kimliğe bakılmadan okunur (yukarıda «sentetik»)
    guncel = p6_k1.kural_kimligi(date(2027, 1, 1))["sicil_sha16"]
    for sha, parca in (("eski-sicil-0000", "başka bir kural sicili"), (None, "kimliği taşımıyor")):
        kaydet("2027-01", date(2027, 1, 1), date(2027, 2, 1), -999.0, sha)
        red = rs.rapor(k["tid"], _akt(k, "admin1"), pf, "2027-01", bugun=date(2027, 3, 1))["portfolio"]
        assert red["settlement"] is None and any(m["field"] == "settlement" and parca in m["reason"] and "0 yazılmadı" in m["reason"] for m in red["missing"]), sha
        assert "-999" not in json.dumps(red)
    kaydet("2027-01", date(2027, 1, 1), date(2027, 2, 1), -700.0, guncel)
    k1 = rs.rapor(k["tid"], _akt(k, "admin1"), pf, "2027-01", bugun=date(2027, 3, 1))["portfolio"]["settlement"]
    assert k1["label"] == "Ön hesap — kurum teyidi bekliyor" and k1["items"] == {} and k1["totals"]["amount_tl"] is None and k1["preliminary"]["items"]["netting_group_tl"] == -700.0
    iki = rs.rapor(k["tid"], _akt(k, "admin1"), pf, "2026-11", "2026-12", bugun=date(2027, 3, 1))["portfolio"]                    # aralıkta bir ayın kaydı yoksa tutar üretilmez
    assert iki["settlement"] is None and any("2026-12" in m["reason"] for m in iki["missing"] if m["field"] == "settlement")
    assert rs.rapor(k["tid"], _akt(k, "viewer"), pf, "2026-11", bugun=date(2026, 12, 20))["portfolio"]["settlement"] is None


def test_p6_kapaliyken_rapor_ucu_yok_ve_modul_listeden_cikarilabilir(monkeypatch):
    from fastapi import FastAPI

    from apps.api import p6

    def yollar(app):
        return sorted(y for y in app.openapi()["paths"] if "aylik-rapor" in y)
    monkeypatch.delenv("PVQ_P6", raising=False)
    app = FastAPI()
    assert p6.bagla(app) is False and yollar(app) == []                                                                       # varsayılan kapalı: uç yok
    monkeypatch.setenv("PVQ_P6", "1"); monkeypatch.setenv("PVQ_P6_MODULLER", "risk,program")
    app2 = FastAPI()
    assert p6.bagla(app2) is True and yollar(app2) == []                                                                      # modül listeden çıkarılınca rapor ucu bağlanmaz
    monkeypatch.setenv("PVQ_P6_MODULLER", "")
    app3 = FastAPI(); p6.bagla(app3)
    assert yollar(app3) == ["/v1/portfoyler/{portfoy_id}/aylik-rapor", "/v1/portfoyler/{portfoy_id}/aylik-rapor/dosya"]
    assert all(set(app3.openapi()["paths"][y]) == {"get"} for y in yollar(app3))                                              # rapor uçları yalnız okur
