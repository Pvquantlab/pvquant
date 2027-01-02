"""K-1 (P6-20261222-V2, M4b; DB + HTTP) — «Ön hesap — kurum teyidi bekliyor» gerçek servis yollarında (ON-02…ON-06).

Sentetik iki üyeli DSG (M2 testinin tohumu; müşteri verisi yok). Tek santral özeti → kayıt → kayıttan okuma → şablon raporu / JSON / Excel; portföy uçları (HTTP);
gece işi kapanış denemesi; eski (etiketsiz) kayıt. PVQ_K1_KANIT_DIZINI verilirse örnek yanıtlar o dizine yazılır (teslim kanıtı; test sonucu buna bağlı değildir)."""
from __future__ import annotations

import json
import os
import uuid
from datetime import date
from io import BytesIO
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

import apps.api.main as api_main
from apps.api.deps import gecerli_kullanici
from pvquant.db import tenant_baglami
from pvquant.ext.turkiye import on_hesap as oh
from pvquant.services import aylik_rapor_service as ar
from pvquant.services import finansal_etki_service as fe
from pvquant.services import portfoy_dsg_service as sd
from pvquant.services import portfoy_finans_service as pfs
from pvquant.services import portfoy_tahmin_service as pt
from pvquant.services import portfoy_varlik_service as pv
from test_db_m2_esik_ekrana import BUGUN, dsg_yil_siniri  # noqa: F401 — sentetik tohum (fixture)

ETIKET = "Ön hesap — kurum teyidi bekliyor"
KANIT = os.environ.get("PVQ_K1_KANIT_DIZINI")


def _kanit(ad: str, veri, tid: str = "", pid: str = "") -> None:
    if not KANIT:
        return
    Path(KANIT).mkdir(parents=True, exist_ok=True)
    m = json.dumps(veri, ensure_ascii=False, indent=1, sort_keys=True, default=str)
    for eski, yeni in ((tid, "00000000-0000-4000-8000-0000000k1000"), (pid, "00000000-0000-4000-8000-0000000k1001")):
        if eski:
            m = m.replace(eski, yeni)
    (Path(KANIT) / ad).write_text(m + "\n", encoding="utf-8")


def _plant(tid, pid, ad="Sentetik A"):
    p = next(x for x in pt.santraller(tid, pid, BUGUN) if x["name"] == ad)
    return {"id": p["id"], "name": p["name"], "capacity_kwp": p["capacity_kwp"], "tz": p["tz"], "lat": p.get("lat"), "lon": p.get("lon"), "params_json": p.get("params_json") or {}, "archived": False}


def _get(tid, url, rol="admin", durum=200):
    api_main.app.dependency_overrides[gecerli_kullanici] = lambda: {"sub": str(uuid.uuid4()), "tenant_id": tid, "role": rol, "exp": 0}
    r = TestClient(api_main.app).get(url)
    assert r.status_code == durum, r.text[:400]
    return r.json() if durum == 200 else None


def _kod(o):
    return {b["kod"]: b for b in o["bilesenler"]}


# ------------------------------------------------------------------------------------------------------------ tek santral: özet → kayıt → çıktılar
def test_db_on02_on04_tek_santral_ozet_kayit_ve_ciktilar(dsg_yil_siniri):
    from openpyxl import load_workbook
    from test_reporting import _sentetik_calibration, _sentetik_forecast

    from pvquant.reporting import build_excel, build_json, from_results
    from pvquant.services import sablon_rapor_service as srs
    tid, pid, tp, pl = dsg_yil_siniri
    plant = _plant(tid, pid)
    o = fe.ozet(tid, plant, "2026-W53", bugun=BUGUN)                                # 28.12.2026–03.01.2027: 96 saat 2026, 72 saat 2027
    on = o["on_hesap"]; k = _kod(o); top = o["toplam"]
    assert on["durum"] == "on_hesap" and on["etiket"] == ETIKET and on["donem"] == {"bas": "2027-01-01", "bit": "2027-01-03"} and on["saat"] == 72   # yalnız ilgili dönem
    assert on["kesin_kullanim"] is False and on["belirsiz_2027"] is True and "DUY m.110" in on["formul_dayanagi"]
    assert o["meta"]["k1"] == oh.SURUM and o["meta"]["on_hesap"] == on and o["uzlastirma"]["on_hesap"]["tutar_tl"] == on["tutar_tl"]
    b_on = k["dengesizlik_on_hesap"]
    assert ETIKET in b_on["ad"] and b_on["toplanir"] is False and b_on["tutar_tl"] == on["tutar_tl"] and b_on["nitelik"] == "senaryo"
    assert k["dengesizlik"]["kismi"] is True and k["dengesizlik"]["eksik_saat"]["on_hesap"] > 0                               # kesin satır yalnız 2026 saatleri
    assert top["on_hesap_haric"] is True and "dengesizlik_on_hesap" not in top["giren"] and "dengesizlik" in top["kismi"] and top["nitelik"] == "senaryo"
    assert o["mercekler"]["nakit"]["toplam"]["on_hesap_haric"] is True and o["mercekler"]["nakit"]["toplam"]["nitelik"] == "senaryo"
    assert on["toplam_haric_tl"] == top["tutar_tl"] and on["toplam_dahil_tl"] == pytest.approx(top["tutar_tl"] + on["tutar_tl"], abs=0.01)   # türetilen tutar ayrı alanda, kesin değil
    # mevcut sayısal yöntem korunur: 2026 günü + 2027 günü ayrı ayrı hesaplandığında aynı parçalar
    g26 = fe.ozet(tid, plant, "2026-12-31", bugun=BUGUN); g27 = fe.ozet(tid, plant, "2027-01-01", bugun=BUGUN)
    assert g26["on_hesap"] is None and "dengesizlik_on_hesap" not in _kod(g26) and "on_hesap_haric" not in g26["toplam"] and g26["meta"]["k1"] == oh.SURUM
    assert _kod(g27)["dengesizlik"]["tutar_tl"] is None and _kod(g27)["dengesizlik"]["nitelik"] == "eksik" and g27["toplam"]["eksik"] == ["dengesizlik"]
    assert g27["on_hesap"]["donem"] == {"bas": "2027-01-01", "bit": "2027-01-01"} and g27["on_hesap"]["tutar_tl"] is not None
    # --- kayıt ve kayıttan okuma (ON-06): durum kayıtla taşınır
    sid = fe.kaydet(tid, o, plant["id"])
    s = fe.son_etiketli(tid, plant["id"], "2026-W53", plant=plant)
    assert s["id"] == sid and s["on_hesap"] == json.loads(json.dumps(on)) and s["meta"]["k1"] == oh.SURUM and s["toplam"]["on_hesap_haric"] is True
    assert _kod(s)["dengesizlik_on_hesap"]["tutar_tl"] == on["tutar_tl"] and ETIKET in _kod(s)["dengesizlik_on_hesap"]["ad"]
    # --- şablon raporu (HTML/Markdown → PDF kaynağı): tutarın yanında etiket; toplam ön hesap hariç
    r = srs.finansal_etki(tid, plant, sonuc=s); md = r.markdown()
    assert ETIKET in md and "toplama KATILMADI" in md and "2027-01-01 – 2027-01-03" in md and oh.AD_BILESEN in md
    assert ETIKET in r.html()
    # --- aylık rapor finans bölümü: rapor toplamı = FEM toplamı (ön hesap hariç) + durum
    fi = ar.finansal(tid, plant, {"kod": "2026-W53", "bit": date(2027, 1, 4)}, bugun=BUGUN)
    assert fi["toplam_tl"] == top["tutar_tl"] and fi["on_hesap"]["etiket"] == ETIKET and any(ETIKET in x["ad"] and x["toplanir"] is False for x in fi["satirlar"])
    # --- yapılandırılmış JSON
    ctx = from_results(_sentetik_forecast(), _sentetik_calibration(), plant_name="Test"); ctx.finansal = s
    fj = json.loads(build_json(ctx))["financial_impact"]
    p = fj["provisional"]
    assert p["durum"] == "on_hesap" and p["etiket"] == ETIKET and p["donem"] == {"bas": "2027-01-01", "bit": "2027-01-03"} and p["formul_dayanagi"] and p["kesin_kullanim"] is False
    assert p["tutar_tl"] == on["tutar_tl"] and fj["total_net_tl"] == top["tutar_tl"] and "dengesizlik_on_hesap" not in fj["total_included"]
    j_on = next(c for c in fj["components"] if c["code"] == "dengesizlik_on_hesap")
    assert j_on["included_in_total"] is False and ETIKET in j_on["name"]
    # --- Excel
    ws = load_workbook(BytesIO(build_excel(ctx)))["Financial-Impact"]
    hucre = {ws.cell(i, 1).value: ws.cell(i, 2).value for i in range(1, 120)}
    assert hucre["on_hesap_etiket"] == ETIKET and hucre["on_hesap_durum"] == "on_hesap" and hucre["on_hesap_donem_bas"] == "2027-01-01" and hucre["on_hesap_donem_bit"] == "2027-01-03"
    assert hucre["on_hesap_tutar_tl"] == pytest.approx(on["tutar_tl"]) and hucre["on_hesap_toplama_girer"] == "hayır" and hucre["on_hesap_formul_dayanagi"]
    satir = next(i for i in range(1, 120) if ws.cell(i, 2).value == "dengesizlik_on_hesap")
    assert ETIKET in ws.cell(satir, 1).value and ws.cell(satir, 7).value == "hayır"                                         # bileşen satırı: etiket adında, toplama girmez
    # --- 2026 çıktısı değişmez: anahtar ve satır yok
    ctx26 = from_results(_sentetik_forecast(), _sentetik_calibration(), plant_name="Test"); ctx26.finansal = g26
    assert "provisional" not in json.loads(build_json(ctx26))["financial_impact"]
    ws26 = load_workbook(BytesIO(build_excel(ctx26)))["Financial-Impact"]
    assert "on_hesap_etiket" not in {ws26.cell(i, 1).value for i in range(1, 120)} and ETIKET not in srs.finansal_etki(tid, plant, sonuc=g26).markdown()
    _kanit("fem_ozet_2026-W53.json", {kk: o[kk] for kk in ("donem", "bilesenler", "toplam", "on_hesap")}, tid, pid)
    _kanit("fem_rapor_json_financial_impact_2026-W53.json", fj, tid, pid)
    if KANIT:
        (Path(KANIT) / "fem_sablon_raporu_2026-W53.md").write_text(md + "\n", encoding="utf-8")
        (Path(KANIT) / "fem_excel_on_hesap_satirlari_2026-W53.json").write_text(json.dumps({a: v for a, v in hucre.items() if a and str(a).startswith("on_hesap")}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


# ------------------------------------------------------------------------------------------------------------ portföy uçları (HTTP)
def test_db_on02_on03_portfoy_uclari(dsg_yil_siniri):
    tid, pid, tp, pl = dsg_yil_siniri
    n = _get(tid, f"/v1/portfoyler/{pid}/netlesme?donem=2027-01-02&bugun={BUGUN.isoformat()}")
    on = n["on_hesap"]
    assert on["etiket"] == ETIKET and on["donem"] == {"bas": "2027-01-02", "bit": "2027-01-02"} and on["kesin_tutarlar"] is None and on["tutarlar"]["edt_dsg_tl"] is not None
    assert n["dagilim"]["etiket"] == ETIKET and n["dagilim"]["nitelik"] == "senaryo" and n["kural_durumu"] == "belirsiz_2027"       # kesin üye payı yok; belirsiz_2027 korunur
    assert n["nedenler"] if "nedenler" in n else n["dagilim"]["nedenler"][0].startswith("Ön hesap")
    assert n["meta"]["k1"] == oh.SURUM and n["meta"]["on_hesap"]["etiket"] == ETIKET
    h = _get(tid, f"/v1/portfoyler/{pid}/netlesme?donem=2026-W53&bugun={BUGUN.isoformat()}")                                    # yılı aşan pencere
    oh_h = h["on_hesap"]
    assert oh_h["donem"] == {"bas": "2027-01-01", "bit": "2027-01-03"} and oh_h["saat"] == 72 and oh_h["kesin_saat"] == 96        # yalnız ilgili dönem işaretli
    assert oh_h["kesin_tutarlar"]["edt_dsg_tl"] + oh_h["tutarlar"]["edt_dsg_tl"] == pytest.approx(sd.donem(tid, pid, "2026-W53", bugun=BUGUN)["dsg"]["edt_dsg_tl"], abs=1.0)
    e = _get(tid, f"/v1/portfoyler/{pid}/netlesme?donem=2026-12-30&bugun={BUGUN.isoformat()}")
    assert e["on_hesap"] is None and e["dagilim"]["etiket"] != ETIKET and e["kural_durumu"] == "gecerli"                         # 2026: etiket yok, sözleşme etiketi aynen
    g = _get(tid, f"/v1/portfoyler/{pid}/genel?donem=2027-01-02&bugun={BUGUN.isoformat()}&parca=hafif")
    assert g["on_hesap"]["etiket"] == ETIKET and g["finans"]["on_hesap"]["santral_sayisi"] == 2 and g["finans"]["kesin"] is False
    assert ETIKET in g["kpi"]["dengesizlik"]["etiket"] and g["kpi"]["dengesizlik"]["on_hesap"] is True
    kal = {x["kod"]: x for x in g["finans"]["kalemler"]}
    assert kal["dengesizlik_on_hesap_dsg"]["toplanir"] is False and ETIKET in kal["dengesizlik_on_hesap_dsg"]["ad"]                # DSG tutarı etiketli, toplanmaz
    assert kal["dengesizlik_on_hesap"]["toplanir"] is False and ETIKET in kal["dengesizlik_on_hesap"]["ad"]                        # santral toplamı etiketli, toplanmaz
    f = pfs.donem(tid, pid, "2027-01-02", bugun=BUGUN, kapanis_oku=False)
    assert f["net"]["on_hesap_haric"] is True and "dengesizlik_dsg" in f["net"]["eksik"] and f["toplam"]["on_hesap_haric"] is True and f["kesin"] is False
    satis = next(b for b in f["bilesenler"] if b["kod"] == "satis_geliri")["tutar_tl"]; kupst = next(b for b in f["bilesenler"] if b["kod"] == "kupst")["tutar_tl"]
    assert f["net"]["tutar_tl"] == pytest.approx(satis + kupst + sum(b["tutar_tl"] for b in f["bilesenler"] if b["kod"] == "yonetim_ucreti" and b["toplanir"]), abs=0.05)   # net = satış + KÜPST (+ücret); ön hesap YOK
    g26 = _get(tid, f"/v1/portfoyler/{pid}/genel?donem=2026-12-30&bugun={BUGUN.isoformat()}&parca=hafif")
    assert g26["on_hesap"] is None and ETIKET not in g26["kpi"]["dengesizlik"]["etiket"] and not [x for x in g26["finans"]["kalemler"] if "on_hesap" in x["kod"]]
    _kanit("api_netlesme_2027-01-02.json", n, tid, pid); _kanit("api_netlesme_2026-W53_on_hesap.json", oh_h, tid, pid); _kanit("api_genel_2027-01-02.json", g, tid, pid)


def test_db_on05_etiket_erisim_acmaz(dsg_yil_siniri):
    tid, pid, tp, pl = dsg_yil_siniri
    baska = str(uuid.uuid4())                                                         # başka kiracı: portföy 2027 döneminde de görünmez
    _get(baska, f"/v1/portfoyler/{pid}/netlesme?donem=2027-01-02&bugun={BUGUN.isoformat()}", durum=404)
    _get(baska, f"/v1/portfoyler/{pid}/genel?donem=2027-01-02&bugun={BUGUN.isoformat()}&parca=hafif", durum=404)
    # sözleşme ayrıntısını görmeyen rol: 2027 yanıtında da aynı alanlar gizli; ön hesap durumu sözleşme alanı taşımaz
    v27 = _get(tid, f"/v1/portfoyler/{pid}/netlesme?donem=2027-01-02&bugun={BUGUN.isoformat()}", rol="viewer")
    v26 = _get(tid, f"/v1/portfoyler/{pid}/netlesme?donem=2026-12-30&bugun={BUGUN.isoformat()}", rol="viewer")
    assert set((v27.get("sozlesme") or {}).keys()) == set((v26.get("sozlesme") or {}).keys())
    metin = json.dumps(v27["on_hesap"], ensure_ascii=False)
    for gizli in api_main._GIZLI_ANAHTARLAR:
        assert f'"{gizli}"' not in metin


# ------------------------------------------------------------------------------------------------------------ gece işi: kapanış
def test_db_on03_gece_isi_2027_ayini_kapatmaz_2026_ayini_kapatir(dsg_yil_siniri):
    import apps.worker.main as w
    tid, pid, tp, pl = dsg_yil_siniri
    pf_ = {"id": pid, "ad": "DSG-M2", "tur": "dsg"}
    p1 = w._portfoy_isi(tid, pf_, date(2027, 1, 4))                                   # önceki ay = 2026-12 (yalnız 2026 saatleri)
    # test veritabanında EPİAŞ fiyatı yok → hesap durumu «senaryo»; 2026 ayı K-1 yüzünden DEĞİL, eski kural (hesap durumu) yüzünden kapanmaz — mesaj eskisi gibi
    assert any(x.startswith("kapanis 2026-12: hazır değil") for x in p1) and not any(ETIKET in x and x.startswith("kapanis") for x in p1), p1
    f26 = pfs.donem(tid, pid, "2026-12", bugun=date(2027, 1, 4), kapanis_oku=False)
    assert f26["on_hesap"] is None and oh.kesin_engeli(f26) is None
    k26 = pv.sonuc_kaydet(tid, pid, "kapanis", {"kod": "2026-12", "bas": f26["donem"]["bas"], "bit": f26["donem"]["bit"]}, f26, {**f26["meta"], "kapanis": True})
    assert pv.son_sonuc(tid, pid, "kapanis", "2026-12", azami_yas_saat=None)["id"] == k26                                        # 2026 ayı kapanış kapısından geçer
    p2 = w._portfoy_isi(tid, pf_, date(2027, 2, 2))                                   # önceki ay = 2027-01 (ön hesap)
    assert any(x == f"kapanis 2027-01: yazılmadı ({ETIKET})" for x in p2), p2
    assert pv.son_sonuc(tid, pid, "kapanis", "2027-01", azami_yas_saat=None) is None                                             # kesin kayıt YOK
    ara = pv.son_sonuc(tid, pid, "finans", "2027-01")
    assert ara is not None and ara["sonuc_json"]["on_hesap"]["etiket"] == ETIKET and ara["meta_json"]["k1"] == oh.SURUM            # ara kayıt etiketiyle yazıldı
    f = pfs.donem(tid, pid, "2027-01", bugun=date(2027, 2, 2))
    assert f.get("ara") is True and f["kesin"] is False and f["on_hesap"]["etiket"] == ETIKET                                       # okuma: ara, kesin değil, etiketli
    # doğrudan çağrıyla da yazılamaz; geçmiş düzeltme yolu da yazmaz
    with pytest.raises(pv.PortfoyHatasi, match="kapanış kaydı yazılmaz"):
        pv.sonuc_kaydet(tid, pid, "kapanis", {"kod": "2027-01", "bas": "2027-01-01", "bit": "2027-02-01"}, ara["sonuc_json"], ara["meta_json"])
    with tenant_baglami(tid) as s:
        assert s.execute(text("SELECT count(*) FROM portfoy_sonuc WHERE portfoy_id = CAST(:p AS uuid) AND tur = 'kapanis' AND donem_kodu = '2027-01'"), {"p": pid}).scalar() == 0


# ------------------------------------------------------------------------------------------------------------ kalan gösterim yüzeyleri
def test_db_on02_on03_dsg_uye_satiri_fatura_ve_mutabakat(dsg_yil_siniri, monkeypatch):
    """Tek santral sonucundaki «DSG içinde» üye satırı, fatura raporu ve resmî bildirim kıyası: tutar etiketli; faturaya ve uyum hükmüne GİRMEZ."""
    import pandas as pd

    from pvquant.services import dengesizlik_service as dsm
    from pvquant.services import mutabakat_service as mut
    from pvquant.services import sablon_rapor_service as srs
    from pvquant.services import tarife_service
    tid, pid, tp, pl = dsg_yil_siniri
    plant = _plant(tid, pid)
    # --- tek santral sonucundaki DSG içi üye satırı (toplanmayan satır): 2027'de etiketli, 2026'da adı aynen
    u27 = _kod(fe.ozet(tid, plant, "2027-01-02", bugun=BUGUN)).get(fe.KOD_DSG); u26 = _kod(fe.ozet(tid, plant, "2026-12-30", bugun=BUGUN)).get(fe.KOD_DSG)
    assert u27 is not None and u26 is not None, "DSG içi satır üretilmedi (sentetik iki üyeli DSG)"
    assert ETIKET in u27["ad"] and u27["toplanir"] is False and u27["nitelik"] == "senaryo" and any(oh.NOT_KULLANIM == n for n in u27["notlar"])
    assert u26["ad"] == "DSG içinde enerji dengesizlik tutarı" and all(ETIKET not in n for n in u26["notlar"])
    # --- fatura raporu: ön hesaplı ayın dengesizlik kalemi kalemlere, ara toplama, KDV'ye ve genel toplama girmez
    monkeypatch.setattr(tarife_service, "tarife_getir", lambda plant: {"tip": "sabit"})
    monkeypatch.setattr(tarife_service, "gelir_df", lambda seri, t, ptf=None, plant=None: pd.DataFrame(
        {"uretim_mwh": seri.values / 1000.0, "gelir_tl": seri.values * 2.5, "fiyat_tl_mwh": 2500.0}, index=seri.index))
    ay27 = {"ay": "2027-01", "pvquant_tl": 4321.0, "on_hesap": True, "on_hesap_etiket": ETIKET, "on_hesap_saat": 72}
    monkeypatch.setattr(dsm, "simulasyon", lambda *a, **k: {"aylar": [{"ay": "2026-12", "pvquant_tl": 1234.0}, ay27]})
    f27 = srs.fatura(tid, plant, "2027-01"); f26 = srs.fatura(tid, plant, "2026-12")
    k27 = dict(f27.bolumler)["Kalemler"]; k26 = dict(f26.bolumler)["Kalemler"]
    assert "Dengesizlik (−)" not in set(k27["Kalem"]) and "Dengesizlik (−)" in set(k26["Kalem"])                                 # 2026 faturası eskisi gibi
    satis = float(k27.loc[k27["Kalem"] == "Enerji satışı", "Tutar (TL)"].iloc[0])
    assert float(k27.loc[k27["Kalem"] == "Ara toplam", "Tutar (TL)"].iloc[0]) == pytest.approx(satis)                           # ara toplam = yalnız enerji satışı
    assert float(k27.loc[k27["Kalem"] == "Genel toplam", "Tutar (TL)"].iloc[0]) == pytest.approx(satis * 1.2)
    not27 = dict(f27.bolumler)[ETIKET]
    assert "KATILMADI" in not27 and "4" in not27 and ETIKET in not27 and ETIKET not in dict(f26.bolumler)
    _kanit("fatura_raporu_2027-01.md", {"markdown": f27.markdown()}, tid, pid)
    # --- resmî bildirim kıyası: PVQuant dengesizlik kalemi etiketli; uyum/fark hükmü verilmez
    def bildirim(*a, **k):
        return {"kalemler": [{"kod": "imbalance", "kalem_ad": "Enerji Dengesizlik Tutarı", "yon": "borc", "tutar_tl": 1000.0}], "surum_dogrulama": None}

    def kalemler(on):
        return lambda *a, **k: {"kalemler": {"imbalance": {"alacak_tl": 0.0, "borc_tl": 5000.0, "not": ((ETIKET + ". ") if on else "") + "EDTA/EDTB", **({"on_hesap": True} if on else {})}},
                                "saat": 72, "beklenen_saat": 72, "guvenilirlik": {"durum": "tam", "etiket": "tam", "nedenler": []}}
    monkeypatch.setattr(mut, "bildirim", bildirim); monkeypatch.setattr(mut.saatlik_detay_service if hasattr(mut, "saatlik_detay_service") else __import__("pvquant.services.saatlik_detay_service", fromlist=["x"]), "ozet_kisa", lambda *a, **k: None)
    monkeypatch.setattr(mut, "pvquant_kalemleri", kalemler(True))
    m27 = mut.mutabakat(tid, plant, "2027-01", bugun=date(2027, 2, 2)); s27 = next(x for x in m27["satirlar"] if x["kod"] == "imbalance")
    assert s27["durum"] == "senaryo" and s27["on_hesap"] is True and s27["pvquant_not"].startswith(ETIKET) and m27["ozet"]["farkli"] == 0
    assert "uyum hükmüne katılmadı" in m27["eylem"] and "Fark var" not in m27["eylem"]
    monkeypatch.setattr(mut, "pvquant_kalemleri", kalemler(False))
    m26 = mut.mutabakat(tid, plant, "2026-12", bugun=date(2027, 1, 4)); s26 = next(x for x in m26["satirlar"] if x["kod"] == "imbalance")
    assert s26["durum"] == "fark" and "on_hesap" not in s26 and m26["ozet"]["farkli"] == 1 and m26["eylem"].startswith("Fark var")   # 2026 hükmü eskisi gibi
    monkeypatch.undo()
    # gerçek PVQuant kalemi: 2027 ayında etiket, 2026 ayında yok
    g27 = mut.pvquant_kalemleri(tid, plant, date(2027, 1, 1), bugun=BUGUN); g26 = mut.pvquant_kalemleri(tid, plant, date(2026, 12, 1), bugun=BUGUN)
    assert g27["kalemler"]["imbalance"]["on_hesap"] is True and g27["kalemler"]["imbalance"]["not"].startswith(ETIKET)
    assert "on_hesap" not in g26["kalemler"]["imbalance"] and ETIKET not in (g26["kalemler"]["imbalance"]["not"] or "")


# ------------------------------------------------------------------------------------------------------------ ON-06: eski kayıt
def test_db_on06_etiketsiz_eski_kayit_okunur_ama_servis_edilmez(dsg_yil_siniri):
    tid, pid, tp, pl = dsg_yil_siniri
    plant = _plant(tid, pid)
    o = fe.ozet(tid, plant, "2027-01-02", bugun=BUGUN)
    eski = json.loads(json.dumps(o, default=str))                                    # M4b öncesi biçim: K-1 damgası ve durum yok, EDT toplamda «kesin» gibi
    eski["meta"].pop("k1"); eski["meta"].pop("on_hesap"); eski.pop("on_hesap"); eski["toplam"] = {**eski["toplam"], "tutar_tl": 424242.0}; eski["toplam"].pop("on_hesap_haric", None)
    sid = fe.kaydet(tid, eski, plant["id"])
    with tenant_baglami(tid) as s:
        once = s.execute(text("SELECT md5(CAST(meta_json AS text) || CAST(toplam_json AS text)) FROM finansal_etki_sonuc WHERE id = CAST(:i AS uuid)"), {"i": sid}).scalar()
    ham = fe.son(tid, plant["id"], "2027-01-02", plant=plant)
    assert ham is not None and ham["id"] == sid and ham["toplam"]["tutar_tl"] == 424242.0                                         # geçmiş yazılmadan OKUNUR (fe.son değişmedi)
    assert fe.son_etiketli(tid, plant["id"], "2027-01-02", plant=plant) is None                                                   # ama etiketsiz teyitsiz tutar servis edilmez
    f = pfs.donem(tid, pid, "2027-01-02", bugun=BUGUN, kapanis_oku=False)
    assert f["kaynaklar"][plant["name"]] == "anında" and all((x.get("toplam") or {}).get("tutar_tl") != 424242.0 for x in f["santraller"])   # portföy de toplamadı
    with tenant_baglami(tid) as s:
        sonra = s.execute(text("SELECT md5(CAST(meta_json AS text) || CAST(toplam_json AS text)) FROM finansal_etki_sonuc WHERE id = CAST(:i AS uuid)"), {"i": sid}).scalar()
        adet = s.execute(text("SELECT count(*) FROM finansal_etki_sonuc WHERE plant_id = CAST(:p AS uuid) AND donem_kodu = '2027-01-02'"), {"p": plant["id"]}).scalar()
    assert once == sonra and adet == 1                                                                                            # kayıt değişmedi, üzerine yazılmadı
    # 2026 kaydı (damgasız) eskisi gibi servis edilir
    o26 = json.loads(json.dumps(fe.ozet(tid, plant, "2026-12-30", bugun=BUGUN), default=str)); o26["meta"].pop("k1")
    sid26 = fe.kaydet(tid, o26, plant["id"])
    assert fe.son_etiketli(tid, plant["id"], "2026-12-30", plant=plant)["id"] == sid26
