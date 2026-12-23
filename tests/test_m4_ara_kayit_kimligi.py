"""M4 (P6-20261222-V2) — ara kayıt kimlik koruması (MT-405 / PT-1001; saf + sahte okuyucu, DB gerekmez).

2027 kuralından etkilenen dönemde (son teslim günü ≥ 01.01.2027) eski ya da boş kural sicili kimlikli, 30 saatten yeni ara kayıt üç okuma yolunun
hiçbirinde kullanılmaz ve yeniden hesaplanır: (1) `portfoy_finans_service.ara_kaydi`, (2) `portfoy_alan_service._ara_kayit`, (3) portföyün `fe.son` kullanımı
(`portfoy_finans_service.donem`). Geçerli damgalı kayıt okunur (önbellek isabeti); 2027 öncesi dönem ve kapanış kaydı eskisi gibi; tek santralin
`fe.son` yolu değişmez; yeniden hesaplanamıyorsa eski sayı dönmez, açık hata durumu döner."""
from __future__ import annotations

import datetime as dt
import inspect
from pathlib import Path

import pytest

from pvquant.ext.turkiye import kural_sicili as ks
from pvquant.services import finansal_etki_service as fe
from pvquant.services import kural_sicili_service as kss
from pvquant.services import portfoy_alan_service as pa
from pvquant.services import portfoy_finans_service as pfs
from pvquant.services import portfoy_varlik_service as pv

KOK = Path(__file__).resolve().parents[1]
T, P = "t", "11111111-1111-1111-1111-111111111111"
ESKI = "5d38266c1be520fa"   # taban (130d573) sicil özeti — M öncesi yazılmış kaydın damgası
SIMDI = dt.datetime.now(dt.timezone.utc)


def _guncel() -> str:
    return ks.sicil_sha16()


def _finans(sha, bit="2027-01-04", **ek):
    meta = {"gorunum": "santraller", **({"kural_sicili_sha": sha} if sha is not None else {})}
    return {"id": "k1", "hesap_zamani": SIMDI.isoformat(), "revizyon_no": 1, "neden": None, "donem_bas": "2026-12-28", "donem_bit": bit, "meta_json": meta,
            "sonuc_json": {"durum": "ok", "toplam": {"tutar_tl": 100.0, "nitelik": "senaryo"}, "meta": meta, **ek}}


# ------------------------------------------------------------------------------------------------------------ tek tanım
def test_kimlik_tanimi_tek_yerde_ve_sinir_01_01_2027():
    assert kss.KIMLIK_SINIRI == dt.date(2027, 1, 1) and ESKI != _guncel()
    assert not kss.kimlik_gerekir(dt.date(2026, 12, 31)) and kss.kimlik_gerekir(dt.date(2027, 1, 1))
    assert kss.kimlik_gerekir(None, "2027-01-01T00:00:00+03:00") and not kss.kimlik_gerekir(None, "", "bozuk")
    assert kss.ara_kayit_reddi({}, "2027-01-01") == kss.RED_KIMLIK_YOK
    assert kss.ara_kayit_reddi({"kural_sicili_sha": ESKI}, "2027-01-01") == kss.RED_SICIL_ESKI
    assert kss.ara_kayit_reddi({"kural_sicili_sha": _guncel()}, "2027-01-01") is None
    assert kss.ara_kayit_reddi({}, "2026-12-31") is None and kss.ara_kayit_reddi(None, "2026-12-31") is None   # 2027 öncesi: denetim yok
    assert kss.meta_damgasi()["kural_sicili_sha"] == _guncel()                                                  # yazıcı aynı kimliği yazar


# ------------------------------------------------------------------------------------------------------------ yol 1: pfs.ara_kaydi
@pytest.mark.parametrize("sha, okunur", [("GUNCEL", True), (ESKI, False), (None, False), ("", False)])
def test_yol1_finans_ara_kaydi_2027_doneminde_kimlige_bakar(monkeypatch, sha, okunur):
    monkeypatch.setattr(pv, "son_sonuc", lambda *a, **k: _finans(_guncel() if sha == "GUNCEL" else sha))
    a = pfs.ara_kaydi(T, P, "2026-W53")
    assert (a is not None) is okunur
    if okunur:
        assert a["ara"] is True and a["kesin"] is False and a["kayitli"] is True and a["toplam"]["tutar_tl"] == 100.0   # önbellek isabeti


@pytest.mark.parametrize("sha", [ESKI, None])
def test_yol1_2027_oncesi_donemde_eski_kimlik_eskisi_gibi_okunur(monkeypatch, sha):
    monkeypatch.setattr(pv, "son_sonuc", lambda *a, **k: _finans(sha, bit="2026-12-01"))
    a = pfs.ara_kaydi(T, P, "2026-11")
    assert a is not None and a["ara"] is True                                         # 2027 öncesi dönem: davranış değişmedi


def test_yol1_kayit_2026da_yazilmis_ama_istenen_donem_2027ye_degiyor(monkeypatch):
    """Kayıt yıl bitmeden yazıldı (`donem_bit` 31.12.2026) ama dönem kodu 2027 saatini içeriyor → kodun takvim son gününe de bakılır (duvar saatinden bağımsız)."""
    monkeypatch.setattr(pv, "son_sonuc", lambda *a, **k: _finans(ESKI, bit="2026-12-31"))
    assert pfs.ara_kaydi(T, P, "2026-W53") is None                                    # 2026-W53 takvimde 03.01.2027'de biter
    monkeypatch.setattr(pv, "son_sonuc", lambda *a, **k: _finans(_guncel(), bit="2026-12-31"))
    assert pfs.ara_kaydi(T, P, "2026-W53") is not None


def test_yol1_pfs_donem_eski_kimlikte_yeniden_hesaplar(monkeypatch):
    class _Hesap(Exception):
        pass
    monkeypatch.setattr(pv, "portfoy", lambda t, p, g: {"ad": "x", "tur": "ozel", "uyeler": []})
    monkeypatch.setattr(pfs.pt, "santraller", lambda *a, **k: (_ for _ in ()).throw(_Hesap()))
    monkeypatch.setattr(pfs, "kapanis_kaydi", lambda t, p, kod: None)
    bugun = dt.date(2027, 1, 4)
    monkeypatch.setattr(pv, "son_sonuc", lambda *a, **k: _finans(_guncel()))
    assert pfs.donem(T, P, "2026-W53", bugun=bugun)["ara"] is True                    # geçerli damga → kayıt
    monkeypatch.setattr(pv, "son_sonuc", lambda *a, **k: _finans(ESKI))
    with pytest.raises(_Hesap):
        pfs.donem(T, P, "2026-W53", bugun=bugun)                                      # eski damga → anında hesap yolu


def test_kapanis_kaydi_kimlikten_bagimsiz_okunur(monkeypatch):
    monkeypatch.setattr(pv, "son_sonuc", lambda *a, **k: _finans(ESKI, bit="2027-02-01"))
    k = pfs.kapanis_kaydi(T, P, "2027-01")
    assert k is not None and k["kayitli"] is True and k["kayit"]["tur"] == "kapanis" and k["toplam"]["tutar_tl"] == 100.0   # kapanmış kayıt kimlik yüzünden reddedilmez / değiştirilmez
    assert "ara_kayit_reddi" not in inspect.getsource(pfs.kapanis_kaydi)


# ------------------------------------------------------------------------------------------------------------ yol 2: pa._ara_kayit
def _yayin(sha, bit, damga="D1"):
    meta = {"yayin_damgasi": damga, **({"kural_sicili_sha": sha} if sha is not None else {})}
    return {"id": "k2", "hesap_zamani": SIMDI.isoformat(), "donem_bas": "2026-12-31", "donem_bit": bit, "meta_json": meta, "sonuc_json": {"durum": "ok", "oneriler": []}}


@pytest.mark.parametrize("sha, bit, okunur", [("GUNCEL", "2027-01-01", True), (ESKI, "2027-01-01", False), (None, "2027-01-01", False),
                                              (ESKI, "2026-12-31", True), (None, "2026-12-31", True)])
def test_yol2_yayin_sonrasi_ara_kayit(monkeypatch, sha, bit, okunur):
    monkeypatch.setattr(pv, "son_sonuc", lambda *a, **k: _yayin(_guncel() if sha == "GUNCEL" else sha, bit))
    o = pa._ara_kayit(T, P, "tahmin", "2026-12-31|program", "D1")
    assert (o is not None) is okunur
    assert pa._ara_kayit(T, P, "tahmin", "2026-12-31|program", "D2") is None           # yayın damgası koşulu aynen (kimlik onun yerine geçmez)


def test_yol2_yazici_ayni_kimligi_yazar(monkeypatch):
    yazilan = []
    monkeypatch.setattr(pa, "yayin_damgasi", lambda *a, **k: "D1")
    monkeypatch.setattr(pa.pt, "saatlik", lambda *a, **k: {"durum": "ok", "pencere": {"n_saat": 24}})
    monkeypatch.setattr(pv, "uyelik_anlik", lambda *a, **k: {})
    monkeypatch.setattr(pv, "sonuc_kaydet", lambda t, p, tur, donem, sonuc, meta, neden=None: yazilan.append((tur, donem, meta)) or "id")
    from pvquant.services import portfoy_revizyon_service as rv
    monkeypatch.setattr(rv, "oneriler", lambda *a, **k: {"durum": "ok", "gun": "2027-01-01", "oneriler": []})
    r = pa.yayin_sonrasi_ara_yaz(T, P, dt.date(2026, 12, 31))
    assert r["tahmin"] == "yazıldı" and r["revizyon"] == "yazıldı" and [x[0] for x in yazilan] == ["tahmin", "revizyon"]
    for tur, donem, meta in yazilan:
        assert meta["kural_sicili_sha"] == _guncel() and meta["kural_sicili_surumu"] == ks.SURUM and meta["yayin_damgasi"] == "D1"
        # yazılan kayıt, aynı kimlikle okuyucudan geçer (yazan ve okuyan taraf aynı tanım)
        assert kss.ara_kayit_reddi(meta, donem["bit"]) is None


# ------------------------------------------------------------------------------------------------------------ yol 3: portföyün fe.son kullanımı
def _kur_donem(monkeypatch, kayit_sha, ozet_cagri, ozet_hata=False):
    plants = [{"id": "p1", "name": "S1", "capacity_kwp": 1000.0, "tz": "Europe/Istanbul", "params_json": {}}]
    monkeypatch.setattr(pv, "portfoy", lambda t, p, g: {"ad": "x", "tur": "ozel", "uyeler": []})
    monkeypatch.setattr(pfs.pt, "santraller", lambda *a, **k: plants)
    monkeypatch.setattr(pv, "uyelik_anlik", lambda *a, **k: {})
    monkeypatch.setattr(pv, "sozlesme_anlik", lambda *a, **k: {})
    kayitli = {"id": "fe1", "kayitli": True, "toplam": {"tutar_tl": 111.0, "nitelik": "hesaplanan"}, "bilesenler": [],
               "meta": {"cikti_surumu": "1.2", "hesap_durumu": "tam", "kural_surumu_tam": "X+dsg5", **({"kural_sicili_sha": kayit_sha} if kayit_sha is not None else {})},
               "mercekler": {"nakit": {"bilesenler": [], "toplam": {"tutar_tl": 111.0}}}}
    monkeypatch.setattr(fe, "son", lambda *a, **k: dict(kayitli))

    def _ozet(tid, plant, kod, uretim=None, bugun=None, hafif=False, **k):
        ozet_cagri.append((plant["name"], kod, hafif))
        if ozet_hata:
            raise RuntimeError("girdi okunamadı")
        return {"toplam": {"tutar_tl": 222.0, "nitelik": "hesaplanan"}, "bilesenler": [], "kayitli": False,
                "meta": {"cikti_surumu": "1.2", "hesap_durumu": "tam", "kural_surumu_tam": "Y+dsg4_9", **kss.meta_damgasi()},
                "mercekler": {"nakit": {"bilesenler": [], "toplam": {"tutar_tl": 222.0}}}}
    monkeypatch.setattr(fe, "ozet", _ozet)


@pytest.mark.parametrize("sha, kod, bugun, yeniden", [
    ("GUNCEL", "2027-01-02", dt.date(2027, 1, 4), False),    # geçerli damga → kayıtlı sonuç toplanır
    (ESKI, "2027-01-02", dt.date(2027, 1, 4), True),         # eski damga → hafif yeniden hesap
    (None, "2027-01-02", dt.date(2027, 1, 4), True),         # boş kimlik → hafif yeniden hesap
    (ESKI, "2026-W53", dt.date(2027, 1, 4), True),           # yıl sınırını geçen hafta da etkilenir
    (ESKI, "2026-12-30", dt.date(2027, 1, 4), False),        # 2027 öncesi dönem: eski kayıt eskisi gibi toplanır
    (None, "2026-12", dt.date(2026, 12, 31), False)])
def test_yol3_portfoy_fe_son_kullanimi(monkeypatch, sha, kod, bugun, yeniden):
    cagri: list = []
    _kur_donem(monkeypatch, _guncel() if sha == "GUNCEL" else sha, cagri)
    r = pfs.donem(T, P, kod, bugun=bugun, kapanis_oku=False)
    assert r["durum"] == "ok"
    assert bool(cagri) is yeniden and r["kaynaklar"]["S1"] == ("anında" if yeniden else "kayıtlı")
    assert r["meta"]["kimlik_reddi"] == (["S1"] if yeniden else [])
    assert r["meta"]["kural_surumu_tam"] == ("Y+dsg4_9" if yeniden else "X+dsg5")     # sonuç, toplanan hesabın kimliğini taşır
    if yeniden:
        assert cagri == [("S1", r["donem"]["kod"], True)]


def test_yol3_yeniden_hesaplanamazsa_eski_sayi_donmez_acik_hata(monkeypatch):
    cagri: list = []
    _kur_donem(monkeypatch, ESKI, cagri, ozet_hata=True)
    r = pfs.donem(T, P, "2027-01-02", bugun=dt.date(2027, 1, 4), kapanis_oku=False)
    assert r["kaynaklar"]["S1"] == "hata" and r["meta"]["hesap_durumu"] == "hesaplanamadi"
    assert r["toplam"]["tutar_tl"] is None and r["toplama_girmeyen"] == ["S1"]         # eski kaydın 111 TL'si servis edilmedi; eksik 0 sayılmadı
    assert "RuntimeError" in next(s for s in r["santraller"] if s["ad"] == "S1")["hata"]


def test_tek_santral_fe_son_yolu_degismedi():
    """PT-1001: koruma portföy servisindedir; `fe.son` ve tek santral uçları kimliğe bakmaz (davranış aynı)."""
    kaynak = inspect.getsource(fe.son)
    assert "ara_kayit_reddi" not in kaynak and "kimlik_gerekir" not in kaynak and "kural_sicili_sha" not in kaynak
    fe_tam = (KOK / "src/pvquant/services/finansal_etki_service.py").read_text(encoding="utf-8")
    assert "ara_kayit_reddi" not in fe_tam
    pfs_kaynak = inspect.getsource(pfs.donem)
    assert pfs_kaynak.count("_kss.ara_kayit_reddi(") == 1 and "fe.son(" in pfs_kaynak
