"""P6 V2 P22 — bağımsız denetimde (Neon, 23.12.2026) bulunan yedi maddenin testleri. Veriler SENTETİKTİR.

1. 6.4: 2027 kuralından etkilenen dönemde eski ya da eksik kural kimlikli kayıttan dağılım ve belge üretilmez; teyitsiz dönemde etiket zorunlu olarak ön hesaptır,
   nitelik senaryodur (sözleşme doğrulanmış olsa bile) ve belge üye kuruluşa yayımlanmaz.
2. 6.10: dönem riski önbelleği, bugün yayımlanan ve hedef dönemi değiştiren yeni tahminden sonra eski merkez beklentiyi döndürmez.
3. 6.9: 2026 ve öncesinde hesap kaydının kural kimliği taşıması yeter; güncel sicil eşleşmesi yalnız 2027 kuralından etkilenen dönemde zorunludur.
4. XLSX okuyucuları açılmış boyutu ve dosya sayısını sınırlar, çalışma kitabını kapatır.
5. 6.3: belge künyesi, belge listesinin gerçek anahtarlarıyla dolar.
7. Dış bildirimde izin günü teslim anından; izleyici indirmesi «indirildi» durumu üretmez; çalışma dosyasında metin formüle ya da bağlantıya dönüşmez.
(6. madde web testindedir: web/test/panel/p22-neon.test.ts)"""
from __future__ import annotations

import io
import zipfile
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace

import pandas as pd
import pytest
from sqlalchemy import text

from pvquant.ext.platform import p6_belge as pb
from pvquant.ext.platform import p6_dagilim as pd_
from pvquant.ext.platform import p6_k1
from pvquant.ext.platform import p6_program as pp

BUGUN = date(2026, 12, 14)          # pazartesi; «gelecek hafta» = 21–28 Aralık 2026
TZ = "Europe/Istanbul"


def _utc(g):
    return pd.Timestamp(g, tz=TZ).tz_convert("UTC").to_pydatetime()


# ================================================================================================ 1 — 6.4 (saf çekirdek)
def _uyeler():
    return [{"plant_id": "pl-1", "ad": "Üye Bir", "edt_bireysel_tl": -20.0, "kupst_tl": -2.0, "ucret_tl": -5.0, "grup_payi_mwh": 1.0, "uretim_mwh": 10.0},
            {"plant_id": "pl-2", "ad": "Üye İki", "edt_bireysel_tl": 10.0, "kupst_tl": -3.0, "ucret_tl": -5.0, "grup_payi_mwh": 1.0, "uretim_mwh": 10.0}]


SOZLESME = {"id": "s-1", "dogrulama": "dogrulandi", "belge_adi": "sozlesme.pdf", "onay_durumu": "onaylandi", "gecerli_bas": "2026-01-01", "gecerli_bit": None}


def test_dagilim_dogrulanmis_sozlesme_teyitsiz_donemde_on_hesap_etiketi_ve_senaryo_niteligi():
    kesin = pd_.dagilim_kur(-1000.0, _uyeler(), "esit", {}, SOZLESME, "dsg", True, "2026-11", "D-1", None)
    assert kesin["durum"] == "ok" and kesin["etiket"] == "Sözleşmeye dayalı dağılım" and kesin["nitelik"] == "hesaplanan" and kesin["k1"] is None     # 2026: eski davranış aynen
    d = pd_.dagilim_kur(-1000.0, _uyeler(), "esit", {}, SOZLESME, "dsg", True, "2027-02", "D-1", p6_k1.ETIKET)
    assert d["durum"] == "ok" and d["etiket"] == p6_k1.ETIKET and d["nitelik"] == "senaryo" and d["k1"] == p6_k1.ETIKET
    assert "Sözleşmeye dayalı" not in d["etiket"] and d["etiket_notu"].startswith(p6_k1.KULLANIM_NOTU) and d["notlar"][0] == d["etiket_notu"]
    assert [u["grup_payi_tl"] for u in d["uyeler"]] == [u["grup_payi_tl"] for u in kesin["uyeler"]]                                                     # hesap aynı; yalnız niteleme değişir
    b = pd_.uye_belgesi(d, "pl-1")
    assert b["etiket"] == p6_k1.ETIKET and b["nitelik"] == "senaryo" and b["k1"] == p6_k1.ETIKET and p6_k1.ETIKET in pd_.belge_json(b, "TASLAK (yayımlanmadı)").decode("utf-8")
    varsayimsal = pd_.dagilim_kur(-1000.0, _uyeler(), "esit", {}, None, "dsg", True, "2027-02", "D-1", p6_k1.ETIKET)                                    # sözleşme yokken de etiket ön hesap
    assert varsayimsal["etiket"] == p6_k1.ETIKET and varsayimsal["nitelik"] == "senaryo" and "varsayımsal" in varsayimsal["etiket_notu"]


# ================================================================================================ 3 — 6.9 kıyas (servis kararı; veritabanı yok)
def _kiyas_ortami(monkeypatch, donem: str, sha: str | None):
    from pvquant.services import p6_belge_service as bs
    ic = {"kural_donemi": donem, "grup": "D-1", "birim": "TL", "uye_kirilimi": False, "uye_tutarlari": [],
          "toplamlar": {"grup_edt_tl": "-1005.01", "bilinmeyen_tl": "0.00", "tum_kalemler_net_tl": "-1005.01"}}
    monkeypatch.setattr(bs, "getir", lambda *a, **kw: {"belge_id": "b-1", "fatura_donemi": donem, "satirlar": None, "inceleme_listesi": None, "uye_tutarlari": None, "_icerik": ic})
    monkeypatch.setattr(bs, "hesap_kaydi", lambda *a, **kw: {"grup_edt_tl": Decimal("-1000.01"), "donem": donem, "grup": "D-1", "birim": "TL", "kural_sicili_sha": sha,
                                                              "kayit_id": "k-1", "hesap_zamani": "2026-12-01 10:00:00", "kaynak": "portföy DSG dönem kaydı"})
    return bs


def test_kiyas_2026_doneminde_eski_sicilli_hesap_kaydi_kiyaslanir(monkeypatch):
    bs = _kiyas_ortami(monkeypatch, "2026-11", "eski-sicil-ozeti")          # mevzuat yayını sicil özetini değiştirdi; 2026 kaydı eski özetle duruyor
    o = bs.kiyasla("t", {"role": "editor"}, "p", "b-1")
    assert o["durum"] == "ok" and o["belge_eksi_hesap_tl"] == "-5.00" and o["k1"] is None and o["hesaplanan"]["grup_edt_tl"] == "-1000.01"


def test_kiyas_2026_doneminde_kural_kimligi_olmayan_kayit_yine_kiyaslanamaz(monkeypatch):
    bs = _kiyas_ortami(monkeypatch, "2026-11", None)
    o = bs.kiyasla("t", {"role": "editor"}, "p", "b-1")
    assert o["durum"] == "kiyaslanamaz" and any("kural kimliği yok" in n for n in o["nedenler"]) and "belge_eksi_hesap_tl" not in o


def test_kiyas_2027_doneminde_guncel_sicil_zorunlu_ve_on_hesap_etiketli(monkeypatch):
    from pvquant.ext.turkiye import kurallar as kr
    bs = _kiyas_ortami(monkeypatch, "2027-02", "eski-sicil-ozeti")
    o = bs.kiyasla("t", {"role": "editor"}, "p", "b-1")
    assert o["durum"] == "kiyaslanamaz" and any("kural sicili farklı" in n for n in o["nedenler"])                                                      # 2027: koruma aynen sürer
    bs = _kiyas_ortami(monkeypatch, "2027-02", kr.kural(date(2027, 2, 1)).sicil_sha16)
    o = bs.kiyasla("t", {"role": "editor"}, "p", "b-1")
    assert o["durum"] == "ok" and o["k1"] == p6_k1.ETIKET and o["hesaplanan"]["on_hesap"] == p6_k1.ETIKET


# ================================================================================================ 4 — XLSX açılmış boyut koruması
def _xlsx(satirlar: list[list], dolgu_bayt: int = 0, ek_dosya: int = 0) -> bytes:
    from openpyxl import Workbook
    wb = Workbook(); ws = wb.active
    for r in satirlar:
        ws.append(r)
    t = io.BytesIO(); wb.save(t)
    if dolgu_bayt or ek_dosya:
        with zipfile.ZipFile(t, "a", zipfile.ZIP_DEFLATED) as z:
            if dolgu_bayt:
                z.writestr("xl/media/dolgu.bin", b"\0" * dolgu_bayt)                     # sıkışmış hâli birkaç on kB; açılmış hâli sınırın üstünde
            for i in range(ek_dosya):
                z.writestr(f"xl/media/e{i}.bin", b"")
    return t.getvalue()


BELGE_SATIRLARI = [["grup", "donem", "kalem", "tutar"], ["D-1", "2026-11", "GRUP_EDT", "-1005,01"]]
PROGRAM_SATIRLARI = [["uevcb", "saat", "miktar"], ["U001", "00:00", "1,5"]]


def test_xlsx_acilmis_boyut_ve_dosya_sayisi_siniri_belge_ve_program_okuyucusunda():
    buyuk = 26 * 1024 * 1024
    for satirlar, oku, hata in ((BELGE_SATIRLARI, pb.belge_oku, pb.BelgeHatasi), (PROGRAM_SATIRLARI, pp._tablo_oku, pp.ProgramHatasi)):
        sisik = _xlsx(satirlar, dolgu_bayt=buyuk)
        assert len(sisik) < 2 * 1024 * 1024                                                # yükleme sınırının (2 MB) altında kalır; koruma açılmış boyuta bakmalı
        with pytest.raises(hata, match="açılmış içeriği sınırı aşıyor"):
            oku(sisik)
        with pytest.raises(hata, match="açılmış içeriği sınırı aşıyor"):
            oku(_xlsx(satirlar, ek_dosya=2001))
        with pytest.raises(hata, match="okunamadı"):
            oku(b"PK\x03\x04bozuk-arsiv")
    assert pb.AZAMI_ACIK_BAYT == pp.AZAMI_ACIK_BAYT == 25 * 1024 * 1024 and pb.AZAMI_ZIP_DOSYA == pp.AZAMI_ZIP_DOSYA == 2000
    assert pb.belge_oku(_xlsx(BELGE_SATIRLARI))["bicim"] == "xlsx" and pp._tablo_oku(_xlsx(PROGRAM_SATIRLARI))[2] == "xlsx"      # olağan dosya eskisi gibi okunur


def test_xlsx_okuyuculari_calisma_kitabini_kapatir(monkeypatch):
    import openpyxl
    asil = openpyxl.load_workbook; kapanan = []

    def sayan(*a, **kw):
        wb = asil(*a, **kw); kapat = wb.close
        wb.close = lambda: (kapanan.append(1), kapat())[1]
        return wb
    monkeypatch.setattr(openpyxl, "load_workbook", sayan)
    pb.belge_oku(_xlsx(BELGE_SATIRLARI)); assert len(kapanan) == 1
    pp._tablo_oku(_xlsx(PROGRAM_SATIRLARI)); assert len(kapanan) == 2
    with pytest.raises(pp.ProgramHatasi):                                                   # hata yolunda da kapanır
        pp._tablo_oku(_xlsx([["yalnız başlık"]]))
    assert len(kapanan) == 3


# ================================================================================================ 5 — 6.3 belge künyesi
def test_rapor_belge_kunyesi_belge_listesinin_anahtarlariyla_dolar(monkeypatch):
    from pvquant.services import p6_belge_service as bs
    from pvquant.services import p6_rapor_service as rs
    satir = SimpleNamespace(id="11111111-1111-4111-8111-111111111111", fatura_donemi="2026-11", versiyon_donemi="2026-12", belge_turu="grup_toplami", kaynak_turu="kurum_bildirimi",
                            revizyon="R1", surum=2, dosya_sha256="a" * 64, dosya_adi="belge.csv", yukleyen_rol="editor", yukleme_zamani=datetime(2026, 12, 20, 9, 30, tzinfo=timezone.utc),
                            icerik_json={"toplamlar": {"grup_edt_tl": "-1005.01"}, "satirlar": [{"x": 1}]})
    ozet = bs._ozet(satir)
    monkeypatch.setattr(bs, "liste", lambda tenant_id, portfoy_id, donem=None, n=50: [ozet] if donem == "2026-11" else [])
    k = rs._belgeler("t", {"tur": "dsg", "id": "p"}, ["2026-10", "2026-11"])
    assert k == [{"belge_id": "11111111-1111-4111-8111-111111111111", "fatura_donemi": "2026-11", "versiyon_donemi": "2026-12", "belge_turu": "grup_toplami",
                  "belge_turu_adi": "Grup toplamı", "kaynak_turu": "kurum_bildirimi", "kaynak_adi": "Kurum bildirimi (beyan)", "surum": 2, "revizyon": "R1",
                  "dosya_sha256": "a" * 64, "yukleme_zamani": "2026-12-20T09:30:00+00:00"}]
    assert "toplamlar" not in k[0] and "satir_sayisi" not in k[0]                           # içerik ve tutar taşınmaz (belge ile hesap ayrı alanlardır)
    assert rs._belgeler("t", {"tur": "ozel", "id": "p"}, ["2026-11"]) == []
    assert set(rs.BELGE_KUNYE_ALANLARI) <= set(ozet)                                        # künye yalnız listede GERÇEKTEN bulunan anahtarları ister


# ================================================================================================ 7a — dış bildirim: izin günü teslim anından
def test_webhook_tesliminde_izin_gunu_teslim_aninin_piyasa_gunudur(monkeypatch):
    from pvquant.services import p6_webhook_service as m
    satir = SimpleNamespace(id=1, olay_turu="portfoy.sonuc", govde_json={}, dayanak_izinler=["izin-1"], deneme=0, durum="kuyrukta", aktif=True, olaylar=["portfoy.sonuc"],
                            wid="w-1", url="https://ornek-sentetik.invalid/kanca", active=True, secret=None, secret_zarf=None)
    yazilan = []

    class Oturum:
        def execute(self, sorgu, prm=None):
            if str(sorgu).lstrip().upper().startswith("UPDATE"):
                yazilan.append(prm["d"])
            return SimpleNamespace(first=lambda: satir)

    @contextmanager
    def baglam(*a, **kw):
        yield Oturum()
    gorulen = []
    monkeypatch.setattr(m, "tenant_baglami", baglam)
    monkeypatch.setattr(m.ws, "url_gecerli", lambda u: True)
    monkeypatch.setattr(m.es, "bugun", lambda *a, **kw: date(2000, 1, 1))                    # süreç saatine bağlı ayrı «bugün» okuması artık kullanılmamalı
    monkeypatch.setattr(m, "_izinler_gecerli", lambda s, tenant_id, izinler, gun: (gorulen.append(gun), False)[1])
    an = datetime(2026, 12, 31, 21, 30, tzinfo=timezone.utc)                                # TSİ 01.01.2027 00:30 — yıl ve gün sınırı
    assert m._tek_teslim("t", 1, an, None) == "yetki_sona_erdi" and yazilan == ["yetki_sona_erdi"]
    assert gorulen == [date(2027, 1, 1)]
    gorulen.clear()
    m._tek_teslim("t", 1, datetime(2026, 12, 31, 20, 59, tzinfo=timezone.utc), None)
    assert gorulen == [date(2026, 12, 31)]


# ================================================================================================ 7c — çalışma dosyası: metin formül ya da bağlantı olmaz
def test_calisma_xlsx_ust_bilgi_metni_formule_ya_da_baglantiya_donusmez(monkeypatch):
    from openpyxl import load_workbook
    tehlikeli = ["=1+1", "+TOPLA(A1:A9)", "-2+3", "@komut", "https://ornek-sentetik.invalid/x", "Portföy: =A1"]
    monkeypatch.setattr(pp, "_ust_bilgi", lambda s: list(tehlikeli))
    s = {"gun": "2026-12-15", "durum": "tamam", "uyeler": [{"uevcb": "=U1", "ad": "=GES", "durum": "tamam", "eak": {"kaynak": "=k"}, "veri": {"tur": "=v"},
                                                             "saatler": [{"saat": 0, "kgup_mw": 1.5, "eak_mw": None}]}], "birimler": [], "eksikler": [], "topluluk": None}
    ws = load_workbook(io.BytesIO(pp.calisma_xlsx(s)))["Çalışma"]
    for i, metin in enumerate(tehlikeli, start=1):
        h = ws.cell(row=i, column=1)
        assert h.data_type == "s" and h.value == metin and h.hyperlink is None, (metin, h.data_type, h.value)
    veri = ws.cell(row=len(tehlikeli) + 3, column=1)
    assert veri.data_type == "s" and veri.value == "=U1" and ws.cell(row=len(tehlikeli) + 3, column=4).value == 1.5


# ================================================================================================ gerçek ürün yolu (veritabanı)
@pytest.fixture(scope="module")
def dsg():
    """Üç DSG portföyü, aynı üç üye: 2027-02 dönem kaydı güncel sicille / eski sicille / kimliksiz. «eski» portföyünde ayrıca 2026-11 kaydı (eski sicille)."""
    from pvquant.db import sistem_baglami
    from pvquant.ext.turkiye import kurallar as kr
    from pvquant.services import portfoy_varlik_service as pv
    from tests import p6_ortak as o
    o.sema_kur()
    with sistem_baglami() as s:
        k = o.kurulus_kur(s, "Örnek DSG Yöneticisi P22", {"admin1": "admin", "admin2": "admin", "editor": "editor", "viewer": "viewer"})
        k["plant"] = {ad: o.santral_kur(s, k["tid"], ad, 1000.0) for ad in ("Üye Bir", "Üye İki", "Üye Üç")}
    a1 = {"sub": k["kullanici"]["admin1"], "role": "admin"}
    satir = [{"santral": ad, "edt_bireysel_tl": b, "kupst_tl": kp, "ucret_tl": -5.0, "edt_tek_tl": None, "uretim_mwh": 10.0, "grup_payi_mwh": 1.0}
             for ad, b, kp in (("Üye Bir", -20.0, -2.0), ("Üye İki", 10.0, -3.0), ("Üye Üç", 0.0, -1.0))]
    anlik = [{"plant_id": pid, "santral": ad, "onay_durumu": "onaylandi"} for ad, pid in k["plant"].items()]
    sonuc = {"dsg": {"edt_grup_tl": -1000.01}, "yontem": "esit", "perspektifler": {"sozlesmesel": {"satirlar": satir}, "bagimsiz": {"satirlar": []}}}
    subat = {"kod": "2027-02", "bas": date(2027, 2, 1), "bit": date(2027, 3, 1)}
    guncel = kr.kural(date(2027, 2, 1)).sicil_sha16
    for ad, kod, meta in (("guncel", "D-221", {"uyelik_anlik": anlik, "kural_sicili_sha": guncel}), ("eski", "D-222", {"uyelik_anlik": anlik, "kural_sicili_sha": "eski-sicil-ozeti"}),
                          ("kimliksiz", "D-223", {"uyelik_anlik": anlik})):
        k[ad] = pv.portfoy_ekle(k["tid"], f"P22 {ad}", "dsg", "2026-01-01", dsg={"dsg_kodu": kod}, aktor=a1)
        pv.sonuc_kaydet(k["tid"], k[ad], "dsg", subat, {**sonuc, "portfoy": {"dsg_kodu": kod}}, meta)
    pv.sonuc_kaydet(k["tid"], k["eski"], "dsg", {"kod": "2026-11", "bas": date(2026, 11, 1), "bit": date(2026, 12, 1)}, {**sonuc, "portfoy": {"dsg_kodu": "D-222"}},
                    {"uyelik_anlik": anlik, "kural_sicili_sha": "eski-sicil-ozeti"})
    yield k
    o.temizle([k["tid"]])


def _belge_sayisi(k, portfoy_id) -> int:
    from pvquant.db import tenant_baglami
    with tenant_baglami(k["tid"]) as s:
        return int(s.execute(text("SELECT count(*) FROM p6_uye_belgesi WHERE portfoy_id = CAST(:p AS uuid)"), {"p": str(portfoy_id)}).scalar())


def test_db_dagilim_2027_doneminde_eski_ya_da_eksik_kural_kimlikli_kayittan_uretilmez(dsg):
    from pvquant.services import p6_dagilim_service as ds
    from tests import p6_ortak as o
    k = dsg
    assert p6_k1.donem_durumu(date(2027, 2, 1), date(2027, 3, 1)) is not None                # ön koşul: Şubat 2027 formülü teyitsiz dönemdir
    a1 = {"sub": k["kullanici"]["admin1"], "role": "admin"}
    for ad, neden in (("eski", "başka bir kural sicili sürümüyle hesaplanmış"), ("kimliksiz", "kural sicili kimliği taşımıyor")):
        with pytest.raises(pd_.DagilimHatasi, match=neden):
            ds.hesapla(k["tid"], a1, k[ad], "2027-02")
        with pytest.raises(pd_.DagilimHatasi, match="güncel kural kimliğiyle hesaplanmamış"):
            ds.uret(k["tid"], a1, k[ad], "2027-02")
    app = o.uygulama()
    editor = o.Istemci(app, k["tid"], "editor", k["kullanici"]["editor"]); admin1 = o.Istemci(app, k["tid"], "admin", k["kullanici"]["admin1"])
    for ad in ("eski", "kimliksiz"):
        kok = f"/v1/portfoyler/{k[ad]}"
        r = editor.get(f"{kok}/uye-dagilimi", params={"donem": "2027-02"})
        assert r.status_code == 422 and "yeniden hesaplanmadan" in r.json()["detail"]
        assert admin1.post(f"{kok}/uye-belgeleri", json={"donem": "2027-02"}).status_code == 422 and admin1.get(f"{kok}/uye-belgeleri/toplu", params={"donem": "2027-02"}).status_code == 422
        assert _belge_sayisi(k, k[ad]) == 0                                                  # hiçbir belge yazılmadı
    # 2026 dönemi bu denetimin dışındadır: eski sicille hesaplanmış kayıt eskisi gibi kullanılır
    d26 = ds.hesapla(k["tid"], a1, k["eski"], "2026-11")
    assert d26["durum"] == "ok" and d26["k1"] is None and d26["etiket"] == "Varsayımsal maliyet dağılımı" and d26["toplamlar"]["uyeler_net_tl"] == "-1031.01"


def test_db_dagilim_2027_on_hesap_etiketli_taslak_uretilir_ama_uye_kurulusa_yayimlanmaz(dsg):
    from pvquant.db import tenant_baglami
    from tests import p6_ortak as o
    k = dsg
    app = o.uygulama()
    editor = o.Istemci(app, k["tid"], "editor", k["kullanici"]["editor"])
    admin1 = o.Istemci(app, k["tid"], "admin", k["kullanici"]["admin1"]); admin2 = o.Istemci(app, k["tid"], "admin", k["kullanici"]["admin2"])
    kok = f"/v1/portfoyler/{k['guncel']}"
    d = editor.get(f"{kok}/uye-dagilimi", params={"donem": "2027-02"}).json()["dagilim"]
    assert d["durum"] == "ok" and d["k1"] == p6_k1.ETIKET and d["etiket"] == p6_k1.ETIKET and d["nitelik"] == "senaryo" and d["toplamlar"]["uyeler_net_tl"] == "-1031.01"
    u = admin1.post(f"{kok}/uye-belgeleri", json={"donem": "2027-02"})
    assert u.status_code == 200 and len(u.json()["uretilen"]) == 3                           # taslak üretimi serbest: yetkili kendi ön hesabını görür
    belgeler = editor.get(f"{kok}/uye-dagilimi", params={"donem": "2027-02"}).json()["belgeler"]
    assert {b["durum"] for b in belgeler} == {"taslak"} and {b["etiket"] for b in belgeler} == {p6_k1.ETIKET}
    bir = belgeler[0]["belge_id"]
    for istemci in (admin2, admin1):                                                         # ikinci yönetici de üreten de yayımlayamaz
        y = istemci.post(f"{kok}/uye-belgeleri/{bir}/yayimla")
        assert y.status_code == 409 and p6_k1.ETIKET in y.json()["detail"] and "kurum teyidi bekleniyor" in y.json()["detail"] and "yayımlanmaz" in y.json()["detail"]
    with tenant_baglami(k["tid"]) as s:
        assert {r[0] for r in s.execute(text("SELECT durum FROM p6_uye_belgesi WHERE portfoy_id = CAST(:p AS uuid)"), {"p": str(k["guncel"])})} == {"taslak"}
    assert editor.get(f"{kok}/uye-belgeleri/{bir}/dosya", params={"fmt": "json"}).json()["etiket"] == p6_k1.ETIKET          # taslak indirilebilir; etiketi ön hesap


def _yayin_yaz(s, tid: str, pid: str, yayin_ani: str, ilk_gun: date, son_gun_haric: date, kap: float | None = None) -> None:
    """Tek bir tahmin koşusu: [ilk_gun, son_gun_haric) saatleri. `kap` verilirse güneş profili, verilmezse sabit 100 kW (profilden açıkça farklı)."""
    from tests import p6_ortak as o
    saatler = pd.date_range(pd.Timestamp(ilk_gun, tz=TZ), pd.Timestamp(son_gun_haric, tz=TZ), freq="h", inclusive="left").tz_convert("UTC")
    p50 = o._profil(kap, saatler) if kap else [100.0] * len(saatler)
    rid = s.execute(text("INSERT INTO forecast_runs(tenant_id, plant_id, run_at, mode, model, meteo_source, meteo_ozet_json) VALUES(CAST(:t AS uuid), :p, CAST(:ra AS timestamptz), 'B', "
                         "'barhdadi_bennis', 'acik-nwp', '{}') RETURNING id"), {"t": tid, "p": pid, "ra": yayin_ani}).scalar()
    s.execute(text("INSERT INTO forecast_values(tenant_id, run_id, plant_id, ts_utc, p50_kw, p10_kw, p90_kw) VALUES(:t, :r, :p, :ts, :v, :a, :u)"),
              [{"t": tid, "r": rid, "p": pid, "ts": t.to_pydatetime(), "v": float(v), "a": float(v) * 0.8, "u": float(v) * 1.2} for t, v in zip(saatler, p50, strict=True)])


@pytest.fixture(scope="module")
def ozel():
    """Kuruluşun KENDİ üç santralinden özel portföy. Ölçüm bugüne kadar; gün öncesi tahmin yarına kadar; 16–27 Aralık (hedef haftayı kapsar) DÜN yayımlanmış tek bir
    çok günlü koşudan gelir. Böylece gelecek günlerin tahmini bugünden önce yayımlanmıştır (gerçek akıştaki gibi) ve bugün gelen yeni koşu onların yerini alır."""
    from pvquant.db import sistem_baglami
    from pvquant.services import portfoy_varlik_service as pv
    from tests import p6_ortak as o
    o.sema_kur()
    with sistem_baglami() as s:
        k = o.kurulus_kur(s, "Örnek Kuruluş P22", {"admin1": "admin", "admin2": "admin", "editor": "editor", "viewer": "viewer"})
        k["plant"] = {}
        for i in range(1, 4):
            ad = f"P22 GES {i}"; kap = 600.0 + 50.0 * i
            pid = o.santral_kur(s, k["tid"], ad, kap, {"segment": "lisansli_serbest", "uevcb": f"P22U{i:02d}"}, ac_kw=kap); k["plant"][ad] = pid
            o.veri_yaz(s, k["tid"], pid, kap, date(2026, 11, 20), date(2026, 12, 16), olcum_son_haric=BUGUN, tohum=2200 + i, carpan=1.0 + 0.01 * i)
            _yayin_yaz(s, k["tid"], pid, "2026-12-13T10:00:00+00", date(2026, 12, 16), date(2026, 12, 28), kap=kap)
    a1 = {"sub": k["kullanici"]["admin1"], "role": "admin"}; a2 = {"sub": k["kullanici"]["admin2"], "role": "admin"}
    k["pf"] = pv.portfoy_ekle(k["tid"], "P22 üç üyeli", "ozel", "2026-01-01", aktor=a1)
    for pid in k["plant"].values():
        pv.uyelik_karar(k["tid"], pv.uyelik_ekle(k["tid"], k["pf"], pid, "2026-08-01", aktor=a1, bugun=BUGUN), "onaylandi", a2, bugun=BUGUN)
    yield k
    o.temizle([k["tid"]])


def test_db_donem_riski_onbellegi_bugun_yayimlanan_yeni_tahminden_sonra_bayat_merkez_dondurmez(ozel):
    from pvquant.db import sistem_baglami
    from pvquant.services import p6_onbellek
    from pvquant.services import p6_risk_service as rs
    k = ozel
    akt = {"sub": k["kullanici"]["admin1"], "role": "admin", "tenant_id": k["tid"]}
    p6_onbellek.temizle()
    o1 = rs.donem_riski(k["tid"], akt, k["pf"], "hafta", bugun=BUGUN, kaydet=False)
    assert o1["onbellek"] == "iska" and o1["donem"]["bas"] == "2026-12-21" and o1["donem"]["bit"] == "2026-12-28" and o1["merkez"]["p50_mwh"] is not None
    assert rs.donem_riski(k["tid"], akt, k["pf"], "hafta", bugun=BUGUN, kaydet=False)["onbellek"] == "isabet"
    # BUGÜN 11:00 TSİ'de yeni bir koşu yayımlandı: hedef haftanın bir gününü (22 Aralık) değiştiriyor. Yayın zamanı bugünün 00:00'ından SONRA, saatler ölçüm penceresinin DIŞINDA.
    with sistem_baglami() as s:
        _yayin_yaz(s, k["tid"], k["plant"]["P22 GES 1"], "2026-12-14T08:00:00+00", date(2026, 12, 22), date(2026, 12, 23))
    taze = rs.donem_riski(k["tid"], akt, k["pf"], "hafta", bugun=BUGUN, kaydet=False, onbellek=False)
    assert taze["merkez"]["p50_mwh"] != o1["merkez"]["p50_mwh"]                               # ön koşul: yeni yayın merkez beklentiyi gerçekten değiştirdi
    o3 = rs.donem_riski(k["tid"], akt, k["pf"], "hafta", bugun=BUGUN, kaydet=False)
    assert o3["onbellek"] == "iska" and o3["merkez"]["p50_mwh"] == taze["merkez"]["p50_mwh"]  # önbellek eski merkezi DÖNDÜRMEDİ
    assert rs.donem_riski(k["tid"], akt, k["pf"], "hafta", bugun=BUGUN, kaydet=False)["onbellek"] == "isabet"                 # veri değişmeyince yine isabet


def test_db_hizli_veri_surumu_hedef_donemin_tahminini_ve_bugunku_yayini_kapsar(ozel):
    from pvquant.db import sistem_baglami
    from pvquant.services import p6_risk_service as rs
    from pvquant.services import p6_uye_veri as uv
    k = ozel
    idler = list(k["plant"].values())
    b, e, te = _utc(BUGUN - timedelta(days=rs.GECMIS_GUN)), _utc(BUGUN), _utc(date(2026, 12, 28))
    once = uv.hizli_veri_surumu(k["tid"], idler, b, e, tahmin_bit=te)
    assert once and once == uv.hizli_veri_surumu(k["tid"], idler, b, e, tahmin_bit=te) and once == uv.hizli_veri_surumu(k["tid"], list(reversed(idler)), b, e, tahmin_bit=te)
    assert uv.hizli_veri_surumu(k["tid"], idler, b, e) != once                                 # hedef dönemin saatleri parmak izine giriyor
    assert uv.hizli_veri_surumu(k["tid"], idler, b, e, tahmin_bit=b) == uv.hizli_veri_surumu(k["tid"], idler, b, e)       # tahmin sınırı ölçüm penceresinin gerisine çekilmez
    with sistem_baglami() as s:
        _yayin_yaz(s, k["tid"], k["plant"]["P22 GES 2"], "2026-12-14T09:00:00+00", date(2026, 12, 23), date(2026, 12, 24))
    assert uv.hizli_veri_surumu(k["tid"], idler, b, e, tahmin_bit=te) != once                 # bugün yayımlanan, hedef dönemi değiştiren koşu parmak izini değiştirdi


def test_db_izleyici_indirmesi_program_dosya_durumunu_indirildi_yapmaz(ozel):
    from pvquant.db import tenant_baglami
    from pvquant.services import p6_program_service as svc
    from tests import p6_ortak as o
    k = ozel
    app = o.uygulama()
    editor = o.Istemci(app, k["tid"], "editor", k["kullanici"]["editor"]); viewer = o.Istemci(app, k["tid"], "viewer", k["kullanici"]["viewer"])
    kok = f"/v1/portfoyler/{k['pf']}/kgup-eak"; gun = date(2026, 12, 15)
    p = editor.post(kok, json={"gun": gun.isoformat()})
    assert p.status_code == 200
    kid = p.json()["kayit_id"]

    def durum():
        x = next(r for r in svc.kayitlar(k["tid"], k["pf"], gun) if r["kayit_id"] == kid)
        return x["dosya_durumu"], x["indirme_sayisi"], x["son_indirme"] is not None
    assert durum() == ("taslak", 0, False)
    g = viewer.get(f"{kok}/kayitlar/{kid}/dosya", params={"tur": "calisma_csv"})
    assert g.status_code == 200 and g.headers["X-PVQ-Dosya-Durumu"] == "taslak" and durum() == ("taslak", 0, False)             # izleyici indirdi: durum ve sayaç DEĞİŞMEDİ
    liste = viewer.get(f"{kok}/kayitlar", params={"gun": gun.isoformat()}).json()["kayitlar"]
    assert next(r for r in liste if r["kayit_id"] == kid)["dosya_durumu"] == "taslak"
    e = editor.get(f"{kok}/kayitlar/{kid}/dosya", params={"tur": "calisma_csv"})
    assert e.status_code == 200 and e.headers["X-PVQ-Dosya-Durumu"] == "indirildi" and durum() == ("indirildi", 1, True)
    assert viewer.get(f"{kok}/kayitlar/{kid}/dosya", params={"tur": "kontrol"}).headers["X-PVQ-Dosya-Durumu"] == "indirildi" and durum() == ("indirildi", 1, True)
    with tenant_baglami(k["tid"]) as s:                                                     # iz yine tutulur: üç indirme satırı, kimin indirdiği yazılı
        roller = sorted(r[0] for r in s.execute(text("SELECT meta_json->>'indiren_rol' FROM p6_program_kaydi WHERE portfoy_id = CAST(:p AS uuid) AND tur = 'indirme' "
                                                     "AND meta_json->>'kayit_id' = :k"), {"p": str(k["pf"]), "k": kid}))
    assert roller == ["editor", "viewer", "viewer"]
