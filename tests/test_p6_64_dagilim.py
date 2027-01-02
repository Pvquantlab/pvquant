"""P6 6.4 — üye bazlı finansal dağılım belgeleri. KT-412…416, KT-803, KT-805 ve girdiler/03_dagilim.csv beklentileri. Saf testler DB'siz; `test_db_*` gerçek
ürün yolunu (servis + API + RLS + tetikleyici) sınar. Veriler SENTETİKTİR."""
from __future__ import annotations

import csv
import io
import json
import zipfile
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from pvquant.ext.platform import p6_dagilim as pd_

VERI = Path(__file__).parent / "data" / "p6"
BEKLENEN = json.loads((VERI / "00_beklenen.json").read_text(encoding="utf-8"))["dagilim"]


def uyeler(n=3, **kw):
    return [{"plant_id": f"p{i}", "ad": f"U{i}", "edt_bireysel_tl": 0, "kupst_tl": None, "ucret_tl": 0, **kw} for i in range(1, n + 1)]


def test_kt413_kt414_kurus_artigi_sabit_siradaki_ilk_uyeye():
    for toplam, beklenen in (("100.00", ["33.34", "33.33", "33.33"]), ("-100.00", ["-33.34", "-33.33", "-33.33"]), ("0.02", ["0.01", "0.01", "0.00"]), ("0.00", ["0.00"] * 3)):
        d = pd_.dagilim_kur(toplam, uyeler(), "esit")
        assert [u["grup_payi_tl"] for u in d["uyeler"]] == beklenen and d["toplamlar"]["grup_paylari_toplami_tl"] == pd_.tl(toplam) and d["kontrol"]["grup_paylari_esit"] is True
    d = pd_.dagilim_kur("100.00", uyeler(), "esit")
    assert d["kontrol"]["kurus_kapatma"]["artik_kurus"] == 1 and d["kontrol"]["kurus_kapatma"]["verilen"] == ["p1"] and d["uyeler"][0]["kurus_artigi_aldi"] == 1
    # tekrar hesapta ve girdi sırası değişince aynı sonuç: sıra ada, sonra kimliğe göre sabittir
    ters = pd_.dagilim_kur("100.00", list(reversed(uyeler())), "esit")
    assert [(u["ad"], u["grup_payi_tl"]) for u in ters["uyeler"]] == [(u["ad"], u["grup_payi_tl"]) for u in d["uyeler"]] == [("U1", "33.34"), ("U2", "33.33"), ("U3", "33.33")]
    ayni_ad = pd_.dagilim_kur("0.01", [{"plant_id": "b", "ad": "Aynı", "ucret_tl": 0}, {"plant_id": "a", "ad": "Aynı", "ucret_tl": 0}], "esit")
    assert [(u["plant_id"], u["grup_payi_tl"]) for u in ayni_ad["uyeler"]] == [("a", "0.01"), ("b", "0.00")]
    kapali, iz = pd_.kurus_kapat("-0.05", [("a", Decimal("-0.0125")), ("b", Decimal("-0.0125")), ("c", Decimal("-0.025"))])
    assert kapali == {"a": Decimal("-0.02"), "b": Decimal("-0.01"), "c": Decimal("-0.02")} and iz["artik_kurus"] == -1 and iz["verilen"] == ["a"]      # kesilen −0,01 / −0,01 / −0,02; artan 1 kuruş ilk üyeye
    cok, iz2 = pd_.kurus_kapat("0.05", [("a", Decimal("0.0166")), ("b", Decimal("0.0166")), ("c", Decimal("0.0166"))])
    assert cok == {"a": Decimal("0.02"), "b": Decimal("0.02"), "c": Decimal("0.01")} and iz2["verilen"] == ["a", "b"]
    with pytest.raises(pd_.DagilimHatasi):
        pd_.dagilim_kur("1.00", [{"plant_id": "a", "ad": "A"}, {"plant_id": "a", "ad": "B"}], "esit")


def _ornek():
    satir = list(csv.DictReader((VERI / "03_dagilim.csv").open(encoding="utf-8")))
    uy = [{"plant_id": f"pl-{r['uye']}", "ad": r["uye"], "edt_bireysel_tl": r["bireysel_edt_tl"], "kupst_tl": r["kupst_tl"], "ucret_tl": r["ucret_tl"]} for r in satir]
    return uy, {f"pl-{r['uye']}": float(r["pay"]) for r in satir}


def test_ornek_dagilim_sabit_pay_kalemler_ayri_ve_beklenen_toplamlar():
    uy, paylar = _ornek()
    d = pd_.dagilim_kur(BEKLENEN["grup_edt_tl"], uy, "sabit_pay", {"paylar": paylar}, donem="2026-11", grup="D-01")
    t = d["toplamlar"]
    assert d["durum"] == "ok" and [u["grup_payi_tl"] for u in d["uyeler"]] == ["-500.01", "-300.00", "-200.00"] and t["grup_paylari_toplami_tl"] == t["grup_edt_tl"] == BEKLENEN["grup_edt_tl"]
    assert t["bireysel_edt_tl"] == BEKLENEN["bireysel_edt_tl"] and t["kupst_tl"] == BEKLENEN["kupst_tl"] and t["ucret_tl"] == BEKLENEN["ucret_tl"] and t["uyeler_net_tl"] == BEKLENEN["uyeler_net_tl"]
    u1 = d["uyeler"][0]
    assert (u1["bireysel_edt_tl"], u1["kupst_tl"], u1["ucret_tl"], u1["net_tl"], u1["dsg_ici_tl"]) == ("-20.00", "-2.00", "-5.00", "-527.01", "-520.01")     # ücret bir kez
    assert d["uyeler"][1]["bireysel_edt_tl"] == "10.00" and d["uyeler"][1]["net_tl"] == "-298.00"                                                  # artı üye lehine
    assert Decimal(t["uyeler_net_tl"]) == Decimal(t["grup_edt_tl"]) + Decimal(t["bireysel_edt_tl"]) + Decimal(t["kupst_tl"]) + Decimal(t["ucret_tl"])  # grup ve bireysel iki kez sayılmadı
    assert d["etiket"] == "Varsayımsal maliyet dağılımı" and d["fatura_notu"].startswith("Bu belge fatura değildir")


def test_anahtarlar_sifir_payda_gecersiz_pay_ve_negatif_tutar():
    temel = [{"plant_id": "a", "ad": "A", "grup_payi_mwh": 6.0, "uretim_mwh": 100.0, "sapma_mwh": 6.0}, {"plant_id": "b", "ad": "B", "grup_payi_mwh": 2.0, "uretim_mwh": 300.0, "sapma_mwh": -2.0}]
    assert [u["grup_payi_tl"] for u in pd_.dagilim_kur("-800.00", temel, "sapma")["uyeler"]] == ["-600.00", "-200.00"]
    assert [u["grup_payi_tl"] for u in pd_.dagilim_kur("-800.00", temel, "uretim")["uyeler"]] == ["-200.00", "-600.00"]
    assert [u["grup_payi_tl"] for u in pd_.dagilim_kur("800.00", temel, "esit")["uyeler"]] == ["400.00", "400.00"]
    assert [u["grup_payi_tl"] for u in pd_.dagilim_kur("-10.00", temel, "ozel", {"paylar": {"a": 0.7, "b": 0.3}})["uyeler"]] == ["-7.00", "-3.00"]
    # KT-416: sapma anahtarı, bütün üyelerde sapma 0 → hesaplanamadı; eşit paya geçilmez
    sifir = [{**u, "grup_payi_mwh": 0.0, "sapma_mwh": 0.0} for u in temel]
    h = pd_.dagilim_kur("-800.00", sifir, "sapma")
    assert h["durum"] == "hesaplanamadi" and h["uyeler"] == [] and h["dagitilamayan_tl"] == "-800.00" and "Eşit paya geçilmedi" in h["neden"]
    with pytest.raises(pd_.DagilimHatasi):
        pd_.uye_belgesi(h, "a")
    assert pd_.dagilim_kur("0.00", sifir, "sapma")["durum"] == "ok"                                              # dağıtılacak tutar yok: 0 / 0
    for bozuk in ({"paylar": {"a": 0.5, "b": 0.3}}, {"paylar": {"a": 1.0}}, {}):
        assert pd_.dagilim_kur("-10.00", temel, "sabit_pay", bozuk)["durum"] == "hesaplanamadi"                  # geçersiz pay toplamı / eksik üye / pay tablosu yok
    assert pd_.dagilim_kur(None, temel, "esit")["durum"] == "hesaplanamadi" and pd_.dagilim_kur("1.00", [], "esit")["durum"] == "hesaplanamadi"


def test_kt412_kupst_uyeler_arasinda_netlenmez_ve_kt415_etiket():
    uy = [{"plant_id": "a", "ad": "A", "kupst_tl": 120.0, "ucret_tl": 0}, {"plant_id": "b", "ad": "B", "kupst_tl": 0.0, "ucret_tl": 0, "edt_bireysel_tl": 50.0}]
    d = pd_.dagilim_kur("0.00", uy, "esit")
    assert d["toplamlar"]["kupst_tl"] == "-120.00" and [u["kupst_tl"] for u in d["uyeler"]] == ["-120.00", "0.00"] and d["uyeler"][0]["net_tl"] == "-120.00"   # B'nin fazlası A'nın KÜPST'ünü düşürmez
    assert d["etiket"] == "Varsayımsal maliyet dağılımı" and d["nitelik"] == "senaryo"
    soz = {"id": "s1", "dogrulama": "dogrulandi", "belge_adi": "sozlesme.pdf", "onay_durumu": "onaylandi"}
    assert pd_.dagilim_kur("0.00", uy, "esit", sozlesme=soz, uyelikler_onayli=True)["etiket"] == "Sözleşmeye dayalı dağılım"
    assert pd_.dagilim_kur("0.00", uy, "esit", sozlesme=soz, uyelikler_onayli=False)["etiket"] == "Varsayımsal maliyet dağılımı"       # en zayıf kazanır
    assert pd_.dagilim_kur("0.00", uy, "esit", sozlesme={**soz, "belge_adi": None})["etiket"] == "Varsayımsal maliyet dağılımı"


def test_kt805_uye_belgesinde_diger_uyeler_ve_grup_toplami_yok():
    uy, paylar = _ornek()
    uy[0]["edt_tek_tl"] = -540.0
    d = pd_.dagilim_kur(BEKLENEN["grup_edt_tl"], uy, "sabit_pay", {"paylar": paylar}, donem="2026-11", grup="D-01", k1_etiketi=None)
    b = pd_.uye_belgesi(d, "pl-U1", revizyon=2)
    metin = json.dumps(b, ensure_ascii=False)
    for sizinti in ("U2", "U3", "pl-U2", "pl-U3", "-300.00", "-200.00", "-298.00", "-1000.01", "-1031.01", "0.5", "0.3", '"pay"', "uye_sayisi", "kurus"):
        assert sizinti not in metin, sizinti
    assert b["uye"] == {"plant_id": "pl-U1", "ad": "U1"} and b["net_tl"] == "-527.01" and b["revizyon"] == 2 and b["etiket"] == "Varsayımsal maliyet dağılımı"
    assert [(k["kod"], k["tutar_tl"]) for k in b["kalemler"]] == [("grup_payi", "-500.01"), ("bireysel_edt", "-20.00"), ("kupst", "-2.00"), ("ucret", "-5.00")]
    assert b["perspektifler"]["bagimsiz"]["tutar_tl"] == "-540.00" and b["perspektifler"]["dsg_ici"]["tutar_tl"] == "-520.01" and b["perspektifler"]["sozlesmeye_gore"]["tutar_tl"] == "-500.01"
    assert b["anahtar"]["ad"] == "sözleşmedeki sabit paylarla" and "fatura değildir" in b["fatura_notu"] and pd_.icerik_ozeti(b) == pd_.icerik_ozeti(pd_.uye_belgesi(d, "pl-U1", 2))
    with pytest.raises(pd_.DagilimHatasi):
        pd_.uye_belgesi(d, "pl-yok")
    from openpyxl import load_workbook
    wb = load_workbook(io.BytesIO(pd_.belge_xlsx(b, "Yayımlandı")))
    hucreler = " ".join(str(c.value) for ws in wb.worksheets for row in ws.iter_rows() for c in row if c.value is not None)
    assert wb.sheetnames == ["Üye belgesi"] and wb.worksheets[0].sheet_state == "visible" and len(wb.defined_names) == 0
    assert "U1" in hucreler and "-500.01" in hucreler and "Varsayımsal maliyet dağılımı" in hucreler and not [x for x in ("U2", "U3", "-300", "-200", "-1000.01", "-1031.01") if x in hucreler]
    pdf = pd_.belge_pdf(b, "Yayımlandı")
    assert pdf[:5] == b"%PDF-" and len(pdf) > 3000 and json.loads(pd_.belge_json(b, "Yayımlandı"))["belge_durumu"] == "Yayımlandı"


# ------------------------------------------------------------------------------------------------ gerçek ürün yolu (DB)
@pytest.fixture(scope="module")
def ortam():
    from pvquant.db import sistem_baglami
    from pvquant.ext.turkiye import kurallar as kr
    from pvquant.services import portfoy_varlik_service as pv
    from tests import p6_ortak as o
    o.sema_kur()
    with sistem_baglami() as s:
        k = o.kurulus_kur(s, "Örnek DSG Yöneticisi 64", {"admin1": "admin", "admin2": "admin", "editor": "editor", "viewer": "viewer"})
        sahip_a = o.kurulus_kur(s, "Santral Sahibi A 64", {"admin": "admin"}); sahip_b = o.kurulus_kur(s, "Santral Sahibi B 64", {"admin": "admin"})
        k["plant"] = {ad: o.santral_kur(s, k["tid"], ad, 1000.0) for ad in ("Üye Bir", "Üye İki", "Üye Üç")}
    a1 = {"sub": k["kullanici"]["admin1"], "role": "admin"}
    k["dsg"] = pv.portfoy_ekle(k["tid"], "64 DSG", "dsg", "2026-01-01", dsg={"dsg_kodu": "D-64"}, aktor=a1)
    k["bos"] = pv.portfoy_ekle(k["tid"], "64 kayıtsız", "dsg", "2026-01-01", dsg={"dsg_kodu": "D-65"}, aktor=a1)
    satir = [{"santral": ad, "edt_bireysel_tl": b, "kupst_tl": kp, "ucret_tl": -5.0, "edt_tek_tl": None, "uretim_mwh": 10.0, "grup_payi_mwh": 1.0}
             for ad, b, kp in (("Üye Bir", -20.0, -2.0), ("Üye İki", 10.0, -3.0), ("Üye Üç", 0.0, -1.0))]
    anlik = [{"plant_id": pid, "santral": ad, "onay_durumu": "onaylandi"} for ad, pid in k["plant"].items()]
    for donem, bas, bit in (("2026-11", date(2026, 11, 1), date(2026, 12, 1)), ("2027-02", date(2027, 2, 1), date(2027, 3, 1))):
        pv.sonuc_kaydet(k["tid"], k["dsg"], "dsg", {"kod": donem, "bas": bas, "bit": bit},
                        {"dsg": {"edt_grup_tl": -1000.01}, "yontem": "esit", "portfoy": {"dsg_kodu": "D-64"}, "perspektifler": {"sozlesmesel": {"satirlar": satir}, "bagimsiz": {"satirlar": []}}},
                        # P22 (bağımsız denetim): 2027 dönem kaydı GÜNCEL sicil özetiyle yazılır; eski ya da eksik kimlikli 2027 kaydından dağılım artık üretilmez
                        {"uyelik_anlik": anlik, "kural_sicili_sha": "sentetik" if bas.year < 2027 else kr.kural(bas).sicil_sha16})
    yield k, sahip_a, sahip_b
    o.temizle([k["tid"], sahip_a["tid"], sahip_b["tid"]])


def test_db_uye_belgeleri_uretim_ikinci_yonetici_yayim_uye_gorunumu_ve_gecersiz(ortam, monkeypatch):
    from sqlalchemy import text
    from sqlalchemy.exc import DBAPIError

    from pvquant.db import tenant_baglami
    from pvquant.services import p6_uye_veri
    from tests import p6_ortak as o
    k, sahip_a, sahip_b = ortam
    monkeypatch.setenv("PVQ_P6_KURULUSLAR_ARASI", "1")
    sahiplik = {k["plant"]["Üye Bir"]: {"kaynak_tenant_id": sahip_a["tid"]}, k["plant"]["Üye İki"]: {"kaynak_tenant_id": sahip_b["tid"]}}     # onaylı erişim izninden gelen eşleme (sentetik)
    monkeypatch.setattr(p6_uye_veri, "izin_haritasi", lambda *a, **kw: sahiplik)
    app = o.uygulama()
    viewer = o.Istemci(app, k["tid"], "viewer", k["kullanici"]["viewer"]); editor = o.Istemci(app, k["tid"], "editor", k["kullanici"]["editor"])
    admin1 = o.Istemci(app, k["tid"], "admin", k["kullanici"]["admin1"]); admin2 = o.Istemci(app, k["tid"], "admin", k["kullanici"]["admin2"])
    uye_a = o.Istemci(app, sahip_a["tid"], "admin", sahip_a["kullanici"]["admin"]); uye_b = o.Istemci(app, sahip_b["tid"], "viewer")
    kok = f"/v1/portfoyler/{k['dsg']}"
    assert viewer.get(f"{kok}/uye-dagilimi", params={"donem": "2026-11"}).status_code == 403 and uye_a.get(f"{kok}/uye-dagilimi", params={"donem": "2026-11"}).status_code == 404
    g = editor.get(f"{kok}/uye-dagilimi", params={"donem": "2026-11"}).json()
    d = g["dagilim"]
    assert d["durum"] == "ok" and [u["grup_payi_tl"] for u in d["uyeler"]] == ["-333.34", "-333.34", "-333.33"] and d["toplamlar"]["uyeler_net_tl"] == "-1031.01" and g["belgeler"] == []
    assert d["etiket"] == "Varsayımsal maliyet dağılımı" and d["kaynak"]["tur"] == "portföy DSG dönem kaydı" and d["k1"] is None
    assert editor.get(f"{kok}/uye-dagilimi", params={"donem": "2026-10"}).status_code == 422 and editor.get(f"{kok}/uye-dagilimi", params={"donem": "2026-1"}).status_code == 422
    assert editor.get(f"/v1/portfoyler/{k['bos']}/uye-dagilimi", params={"donem": "2026-11"}).status_code == 422                  # hesap kaydı yok
    assert editor.post(f"{kok}/uye-belgeleri", json={"donem": "2026-11"}).status_code == 403                                       # üretim yöneticide
    u1 = admin1.post(f"{kok}/uye-belgeleri", json={"donem": "2026-11"})
    assert u1.status_code == 200 and len(u1.json()["uretilen"]) == 3 and admin1.post(f"{kok}/uye-belgeleri", json={"donem": "2026-11"}).json() == {**u1.json(), "uretilen": [], "degismeyen": u1.json()["uretilen"]}
    belgeler = {b["uye_adi"]: b for b in editor.get(f"{kok}/uye-dagilimi", params={"donem": "2026-11"}).json()["belgeler"]}
    bir, iki, uc = belgeler["Üye Bir"]["belge_id"], belgeler["Üye İki"]["belge_id"], belgeler["Üye Üç"]["belge_id"]
    assert {b["durum"] for b in belgeler.values()} == {"taslak"} and belgeler["Üye Bir"]["net_tl"] == "-360.34"
    # üye kuruluş taslağı görmez
    assert uye_a.get("/v1/uye-belgelerim").json()["belgeler"] == [] and uye_a.get(f"/v1/uye-belgelerim/{bir}/dosya").status_code == 404
    # yayım: üreten kişi yapamaz (servis) — tetikleyici de reddeder (doğrudan SQL)
    assert admin1.post(f"{kok}/uye-belgeleri/{bir}/yayimla").status_code == 403 and editor.post(f"{kok}/uye-belgeleri/{bir}/yayimla").status_code == 403
    with pytest.raises(DBAPIError):
        with tenant_baglami(k["tid"], k["kullanici"]["admin1"]) as s:
            s.execute(text("UPDATE p6_uye_belgesi SET durum = 'yayimlandi' WHERE id = CAST(:b AS uuid)"), {"b": bir})
    with pytest.raises(DBAPIError):                                                                                               # içerik değiştirilemez
        with tenant_baglami(k["tid"], k["kullanici"]["admin2"]) as s:
            s.execute(text("UPDATE p6_uye_belgesi SET icerik_json = '{}'::jsonb WHERE id = CAST(:b AS uuid)"), {"b": bir})
    y = admin2.post(f"{kok}/uye-belgeleri/{bir}/yayimla")
    assert y.status_code == 200 and y.json()["durum"] == "yayimlandi" and admin2.post(f"{kok}/uye-belgeleri/{bir}/yayimla").status_code == 409
    assert admin2.post(f"{kok}/uye-belgeleri/{iki}/yayimla").status_code == 200 and admin2.post(f"{kok}/uye-belgeleri/00000000-0000-4000-8000-000000000000/yayimla").status_code == 404
    # üye A yalnız kendi yayımlanmış belgesini görür; B'ninkini, taslağı ve toplu görünümü göremez
    la = uye_a.get("/v1/uye-belgelerim").json()["belgeler"]
    assert [(x["belge_id"], x["uye_adi"], x["durum"], x["net_tl"]) for x in la] == [(bir, "Üye Bir", "yayimlandi", "-360.34")] and "portfoy_id" not in la[0]
    assert [x["belge_id"] for x in uye_b.get("/v1/uye-belgelerim").json()["belgeler"]] == [iki]
    assert uye_a.get(f"/v1/uye-belgelerim/{iki}/dosya").status_code == 404 and uye_a.get(f"/v1/uye-belgelerim/{uc}/dosya").status_code == 404
    ja = uye_a.get(f"/v1/uye-belgelerim/{bir}/dosya", params={"fmt": "json"})
    metin = ja.text
    assert ja.status_code == 200 and '"Üye Bir"' in metin and "-333.34" in metin and not [x for x in ("Üye İki", "Üye Üç", "-1000.01", "-1031.01", "-326.34", k["plant"]["Üye İki"]) if x in metin]
    assert uye_a.get(f"/v1/uye-belgelerim/{bir}/dosya", params={"fmt": "pdf"}).content[:5] == b"%PDF-" and uye_a.get(f"/v1/uye-belgelerim/{bir}/dosya", params={"fmt": "xlsx"}).content[:2] == b"PK"
    assert uye_a.get(f"/v1/uye-belgelerim/{bir}/dosya", params={"fmt": "docx"}).status_code == 422
    with tenant_baglami(sahip_a["tid"]) as s:                                                                                     # düşük yetkili bağlantı + RLS
        assert [str(r[0]) for r in s.execute(text("SELECT id FROM p6_uye_belgesi"))] == [bir]
    for sql in ("UPDATE p6_uye_belgesi SET durum = 'gecersiz', gecersiz_neden = 'deneme nedeni'", "DELETE FROM p6_uye_belgesi"):
        with pytest.raises(DBAPIError):
            with tenant_baglami(sahip_a["tid"], sahip_a["kullanici"]["admin"]) as s:
                assert s.execute(text(sql)).rowcount > 0 or (_ for _ in ()).throw(DBAPIError("x", {}, Exception("satır değişmedi")))
    # üreten kuruluşun indirmeleri: tek belge ve üyeye göre ayrılmış toplu indirme
    assert viewer.get(f"{kok}/uye-belgeleri/{bir}/dosya").status_code == 403 and editor.get(f"{kok}/uye-belgeleri/{uc}/dosya", params={"fmt": "json"}).json()["belge_durumu"] == "TASLAK (yayımlanmadı)"
    z = editor.get(f"{kok}/uye-belgeleri/toplu", params={"donem": "2026-11"})
    with zipfile.ZipFile(io.BytesIO(z.content)) as zf:
        adlar = zf.namelist()
        assert len(adlar) == 10 and adlar[-1] == "TOPLU_GORUNUM.json" and len({a.split("/")[0] for a in adlar[:-1]}) == 3
        for ad in adlar[:-1]:
            if ad.endswith(".json"):
                ic = zf.read(ad).decode()
                assert sum(1 for u in ("Üye Bir", "Üye İki", "Üye Üç") if u in ic) == 1 and "-1000.01" not in ic                     # her dizinde yalnız o üye
        assert json.loads(zf.read("TOPLU_GORUNUM.json"))["toplamlar"]["grup_edt_tl"] == "-1000.01"
    assert viewer.get(f"{kok}/uye-belgeleri/toplu", params={"donem": "2026-11"}).status_code == 403
    # KT-803: geçmişe dönük dağılma → dönemin belgeleri geçersiz; yeni belge onaysız yayımlanmaz
    assert editor.post(f"{kok}/uye-belgeleri/gecersiz", json={"donem": "2026-11", "neden": "grup geçmişe dönük dağıldı"}).status_code == 403
    assert admin1.post(f"{kok}/uye-belgeleri/gecersiz", json={"donem": "2026-11", "neden": "kısa"}).status_code == 422
    gk = admin1.post(f"{kok}/uye-belgeleri/gecersiz", json={"donem": "2026-11", "neden": "grup geçmişe dönük dağıldı (sentetik)"})
    assert gk.status_code == 200 and len(gk.json()["gecersiz_kilinan"]) == 3
    assert [(x["durum"], x["gecersiz_neden"]) for x in uye_a.get("/v1/uye-belgelerim").json()["belgeler"]] == [("gecersiz", "grup geçmişe dönük dağıldı (sentetik)")]
    assert json.loads(uye_a.get(f"/v1/uye-belgelerim/{bir}/dosya", params={"fmt": "json"}).content)["belge_durumu"] == "GEÇERSİZ"
    yeni = admin2.post(f"{kok}/uye-belgeleri", json={"donem": "2026-11"}).json()
    assert len(yeni["uretilen"]) == 3 and yeni["durum"] == "taslak"
    son = {b["uye_adi"]: b for b in editor.get(f"{kok}/uye-dagilimi", params={"donem": "2026-11"}).json()["belgeler"] if b["surum"] == 2}
    assert {b["durum"] for b in son.values()} == {"taslak"} and admin2.post(f"{kok}/uye-belgeleri/{son['Üye Bir']['belge_id']}/yayimla").status_code == 403    # bu kez üreten admin2
    assert [x["durum"] for x in uye_a.get("/v1/uye-belgelerim").json()["belgeler"]] == ["gecersiz"]                                                           # yeni taslak üyeye görünmedi
    assert admin1.post(f"{kok}/uye-belgeleri/{son['Üye Bir']['belge_id']}/yayimla").status_code == 200
    assert [(x["surum"], x["durum"]) for x in uye_a.get("/v1/uye-belgelerim").json()["belgeler"]] == [(2, "yayimlandi"), (1, "gecersiz")]
    # 2027 dönemi: ön hesap etiketi belgeye taşınır (K-1)
    d27 = editor.get(f"{kok}/uye-dagilimi", params={"donem": "2027-02"}).json()["dagilim"]
    assert d27["k1"] == "Ön hesap — kurum teyidi bekliyor"
    # ayar kapalıyken üye görünümü kapalıdır
    monkeypatch.setenv("PVQ_P6_KURULUSLAR_ARASI", "0")
    assert uye_a.get("/v1/uye-belgelerim").json()["belgeler"] == [] and uye_a.get(f"/v1/uye-belgelerim/{bir}/dosya").status_code == 404


def test_db_ayni_adli_uye_kaydinda_dagilim_uretilmez(ortam):
    from pvquant.services import p6_dagilim_service as ds
    from pvquant.services import portfoy_varlik_service as pv
    k, _, _ = ortam
    a = {"sub": k["kullanici"]["admin1"], "role": "admin"}
    anlik = [{"plant_id": k["plant"]["Üye Bir"], "santral": "Aynı Ad", "onay_durumu": "onaylandi"}, {"plant_id": k["plant"]["Üye İki"], "santral": "Aynı Ad", "onay_durumu": "onaylandi"}]
    pv.sonuc_kaydet(k["tid"], k["bos"], "dsg", {"kod": "2026-12", "bas": date(2026, 12, 1), "bit": date(2027, 1, 1)},
                    {"dsg": {"edt_grup_tl": -10.0}, "yontem": "esit", "perspektifler": {"sozlesmesel": {"satirlar": [{"santral": "Aynı Ad", "ucret_tl": 0}]}}}, {"uyelik_anlik": anlik})
    with pytest.raises(pd_.DagilimHatasi, match="Aynı adlı birden çok üye"):
        ds.hesapla(k["tid"], a, k["bos"], "2026-12")
    with pytest.raises(ds.DagilimYetki):
        ds.hesapla(k["tid"], {"sub": k["kullanici"]["viewer"], "role": "viewer"}, k["dsg"], "2026-11")
