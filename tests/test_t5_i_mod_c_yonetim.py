"""T5-I — Mod C yönetim servisi (SAF kısım): ön kontrol, çalışma zamanı ön hükmü ve kullanıcı onayı AYRI; 30 gün tek başına izin vermez;
B'ye dönüş provası yazmaz; çıktıda dosya yolu, sır ya da ham model dökümü yoktur."""
from __future__ import annotations

import copy
import json

import pandas as pd
import pytest

from pvquant.services import mod_c_bekcisi as mb
from pvquant.services import mod_c_yonetim_service as my

SIMDI = pd.Timestamp("2026-12-21T09:00:00Z")
ESIK = {"wmape_tavan": 25.0, "picp80_alt": 75.0, "picp80_ust": 85.0, "sapma_tavan": 5.0}
SHA = "a1b2c3d4e5f60718"


def _gunler(n: int, atla=()) -> list[str]:
    son = SIMDI.tz_convert("Europe/Istanbul").normalize() - pd.Timedelta(days=1)          # dün (yerel): tamamlanmış son gün
    g = [(son - pd.Timedelta(days=i)).date().isoformat() for i in range(30) if i not in atla]
    return sorted(g)[-n:] if n < len(g) else sorted(g)


def _kiyas(gun: int, c_wmape=12.0, c_sapma=1.5, c_picp=80.0, modlar=("A", "B", "C"), tekrar=0, celiskili=()):
    uclu = ({"modlar": list(modlar), "n": gun * 9, "gun": gun, "kapsam_pct": 96.0,
             "mod": {"A": {"wmape_pct": 21.0, "sapma_pct": -6.0, "nmae_pct": 4.1, "fark_pt": 6.0}, "B": {"wmape_pct": 15.0, "sapma_pct": 2.0, "nmae_pct": 3.0, "fark_pt": None},
                     "C": {"wmape_pct": c_wmape, "sapma_pct": c_sapma, "nmae_pct": 2.4, "fark_pt": (None if c_wmape is None else c_wmape - 15.0)}},
             "bant": {"n_bant": gun * 9, "mod": {"A": {"picp80_pct": 70.0, "genislik_kw": 300.0}, "B": {"picp80_pct": 79.0, "genislik_kw": 240.0},
                                                 "C": {"picp80_pct": c_picp, "genislik_kw": 200.0}}}}
            if len(modlar) == 3 and gun else {"durum": "yok", "neden": "C için seçilmiş tahmin yok; ikili sonuçlar üçlü sonuç değildir"})
    return {"kovalar": {"00-24": {"mevcut_modlar": list(modlar), "uclu": uclu}},
            "secim": {"tekrar_grubu": tekrar, "celiskili": list(celiskili), "gercek_celiskili_saat": []}}


def girdi(gun: int = 30, **kw) -> dict:
    atla = kw.pop("atla", ())
    g = {"simdi": SIMDI, "plant": {"id": "11111111-1111-1111-1111-111111111111", "name": "Sentetik GES", "capacity_kwp": 1000.0, "tz": "Europe/Istanbul"},
         "pencere": dict(zip(("bas", "bit"), my.kanit_penceresi(SIMDI, "Europe/Istanbul"), strict=True)),
         "yayin": {"run_at": SIMDI - pd.Timedelta(hours=3), "mode": "B", "geri_dusus": mb.GERI_DUSUS_KAPALI},
         "golge_meta": {"durum": "var", "son_kosu": (SIMDI - pd.Timedelta(hours=2)).isoformat(), "modlar": ["A", "B", "C"], "pencere": {"gun": 30, "hedef_gun": 30}, "listede": True},
         "son_olcum": SIMDI - pd.Timedelta(hours=1), "kiyas": _kiyas(gun, **{k: kw.pop(k) for k in list(kw) if k in ("c_wmape", "c_sapma", "c_picp", "modlar", "tekrar", "celiskili")}),
         "kiyas_hata": None, "eslesmis_gunler": _gunler(gun, atla), "maliyet_hata": None,
         "maliyet": {"uclu": {"saat": 250, "gun": gun, "mod": {"A": {"tl": 5200.0}, "B": {"tl": 4100.0}, "C": {"tl": 3650.0}}}, "kupst": "uygulanir",
                     "uyari": "Resmî uzlaştırma değildir.", "karar": {"durum": "degerlendirilebilir"}},
         "artefaktlar": [{"id": "m1", "surum": "hr-3", "artefakt_sha16": SHA, "active": True, "onay_durumu": "sampiyon", "created_at": (SIMDI - pd.Timedelta(days=20)).isoformat(),
                          "kalibrasyon_id": "kal-1", "artifact_path": "/srv/gizli/model.pkl", "holdout_json": {"ham": "döküm"}}],
         "son_onay": {"durum": "acik", "artefakt_sha16": SHA, "created_at": (SIMDI - pd.Timedelta(days=5)).isoformat(), "onaylayan": "Gizli Kişi", "gerekce": "iç not"},
         "aktif_kalibrasyon_id": "kal-1", "aktivasyon": {"etkin": True, "onayli": frozenset()}, "golge_aktivasyon": {"etkin": True, "onayli": frozenset()}, "esikler": dict(ESIK)}
    g.update(kw)
    return g


def _adim(d, kod):
    return next(a for a in d["on_kontrol"]["adimlar"] if a["kod"] == kod)


# ---- her şey yerindeyken bile izin yok ------------------------------------------------------------------------------------------------------
def test_tum_on_kosullar_tamam_olsa_da_izin_verilmez_ve_uc_karar_ayri():
    d = my.durum_saf(girdi(30))
    ok = d["on_kontrol"]
    assert ok["sonuc"] == "on_kosullar_tamam" and ok["kalan"] == [] and ok["bilinmeyen"] == [] and len(ok["adimlar"]) == 8
    assert ok["izin"] is False and ok["yazma"] == "yok" and d["aktivasyon"] == {"bu_ekrandan": False, "izin": False, "not": my.AKTIVASYON_NOTU}
    assert set(ok["ayrim"]) == {"on_kontrol", "calisma_zamani", "kullanici_onayi"} and "tek başına izin değildir" in ok["not"]
    assert d["bekci_on_hukmu"]["mod"] == "C" and d["bekci_on_hukmu"]["geri_donus"] is None and "tahmin anında" in d["bekci_on_hukmu"]["not"]
    assert d["engeller"] == [] and "tek başına izin vermez" in _adim(d, "kanit_gun")["aciklama"]
    assert d["sunulan"]["mod"] == "B"                                      # ön hüküm C olsa da SUNULAN, son yayımlanmış tahminden okunur (B)


def test_29_gun_kalir_30_gun_gecer_ama_tek_basina_yetmez():
    d29, d30 = my.durum_saf(girdi(29, atla=(29,))), my.durum_saf(girdi(30))
    assert _adim(d29, "kanit_gun")["durum"] == "kaldi" and _adim(d29, "kanit_gun")["deger"] == "29 / 30" and d29["on_kontrol"]["sonuc"] == "engel_var"
    assert d29["kanit"]["gecerli_gun"] == 29 and len(d29["kanit"]["eksik_gunler"]) == 1 and _adim(d29, "eksik_gozlem")["durum"] == "kaldi"
    assert _adim(d30, "kanit_gun")["durum"] == "gecti" and _adim(d30, "kanit_gun")["deger"] == "30 / 30"
    yalniz_gun = my.durum_saf(girdi(30, aktivasyon={"etkin": False, "onayli": frozenset()}, son_onay=None))
    assert _adim(yalniz_gun, "kanit_gun")["durum"] == "gecti" and yalniz_gun["on_kontrol"]["sonuc"] == "engel_var" and yalniz_gun["on_kontrol"]["izin"] is False
    assert yalniz_gun["bekci_on_hukmu"]["mod"] == "B"


def test_yinelenen_gun_bir_kez_sayilir_ve_celiskili_kayit_engeldir():
    g = girdi(30, tekrar=4)
    g["eslesmis_gunler"] = g["eslesmis_gunler"] + g["eslesmis_gunler"][:5]            # aynı günler ikinci kez gelse de
    d = my.durum_saf(g)
    assert d["kanit"]["gecerli_gun"] == 30 and d["kanit"]["yinelenen"]["tekrar_grubu"] == 4 and _adim(d, "yinelenen_gun")["durum"] == "gecti"
    c = my.durum_saf(girdi(30, tekrar=2, celiskili=["2026-12-10T09:00:00+00:00", "2026-12-10T10:00:00+00:00"]))
    assert _adim(c, "yinelenen_gun")["durum"] == "kaldi" and "2 saatte" in _adim(c, "yinelenen_gun")["aciklama"] and "yinelenen_gun" in c["on_kontrol"]["kalan"]


def test_eksik_gozlem_gunleri_listelenir_ve_basari_sayilmaz():
    d = my.durum_saf(girdi(27, atla=(3, 4, 10)))
    assert d["kanit"]["gecerli_gun"] == 27 and len(d["kanit"]["eksik_gunler"]) == 3 and all(len(x) == 10 for x in d["kanit"]["eksik_gunler"])
    assert _adim(d, "eksik_gozlem")["durum"] == "kaldi" and "başarı sayılmaz" in _adim(d, "eksik_gozlem")["aciklama"]
    assert d["kanit"]["pencere"]["gun"] == 30 and set(d["kanit"]["eksik_gunler"]).isdisjoint(girdi(27, atla=(3, 4, 10))["eslesmis_gunler"])


@pytest.mark.parametrize(("kw", "parca"), [({"c_wmape": 31.0}, "hata %31,0, sınır %25"), ({"c_sapma": -7.5}, "sapma \u2212%7,5, sınır ±%5"), ({"c_picp": 62.0}, "aralık içinde kalan %62, hedef %75–%85"),
                                          ({"c_picp": None}, "kapsaması ölçülemedi")])
def test_basarisiz_metrik_mevcut_esiklerle(kw, parca):
    d = my.durum_saf(girdi(30, **kw))
    a = _adim(d, "metrik")
    assert a["durum"] == "kaldi" and parca in a["aciklama"] and d["on_kontrol"]["sonuc"] == "engel_var" and "metrik" in d["on_kontrol"]["kalan"]


def test_olculmemis_metrik_gecti_sayilmaz():
    d = my.durum_saf(girdi(30, modlar=("A", "B")))                                  # gölgede C yok
    assert _adim(d, "metrik")["durum"] == "bilinmiyor" and d["kanit"]["uc_mod_var"] is False and d["kanit"]["eksik_mod"] == ["C"]
    assert "üç mod sonucu sayılmaz" in d["kanit"]["neden"] and d["metrikler"]["kovalar"]["00-24"]["durum"] == "yok"
    h = my.durum_saf(girdi(30, kiyas=None, kiyas_hata="OperationalError", eslesmis_gunler=[]))
    assert h["kanit"]["durum"] == "hesaplanamadi" and _adim(h, "kanit_gun")["durum"] == "bilinmiyor" and h["metrikler"]["durum"] == "hesaplanamadi"
    assert "OperationalError" not in json.dumps(h, ensure_ascii=False, default=str)   # iç hata adı ekrana çıkmaz
    assert h["on_kontrol"]["sonuc"] in ("belirsiz", "engel_var") and h["on_kontrol"]["bilinmeyen"]


def test_guncel_olmayan_model_ve_model_yok():
    eski = girdi(30)
    eski["artefaktlar"][0]["created_at"] = (SIMDI - pd.Timedelta(days=120)).isoformat()
    d = my.durum_saf(eski)
    assert _adim(d, "model")["durum"] == "kaldi" and "120 günlük" in _adim(d, "model")["aciklama"] and d["model"]["guncel"] is False and d["model"]["yas_siniri_gun"] == 90
    yok = my.durum_saf(girdi(30, artefaktlar=[]))
    assert _adim(yok, "model")["durum"] == "kaldi" and yok["model"]["var"] is False and yok["bekci_on_hukmu"]["geri_donus"]["kod"] == mb.GERI_DUSUS_YOK
    aday = girdi(30)
    aday["artefaktlar"][0].update(active=False, onay_durumu="aday")
    da = my.durum_saf(aday)
    assert da["model"]["etkin"] is False and da["model"]["bekleyen_aday"] == 1 and _adim(da, "model")["durum"] == "kaldi" and da["bekci_on_hukmu"]["mod"] == "B"


def test_eksik_santral_onayi_kapali_onay_ve_baska_modele_ait_onay():
    yok = my.durum_saf(girdi(30, son_onay=None))
    assert _adim(yok, "santral_onayi")["durum"] == "kaldi" and yok["santral_onayi"]["durum"] == "yok" and yok["bekci_on_hukmu"]["geri_donus"]["kod"] == mb.GERI_DUSUS_SANTRAL_ONAYSIZ
    assert "bu ekrandan verilemez" in _adim(yok, "santral_onayi")["aciklama"]
    kapali = my.durum_saf(girdi(30, son_onay={"durum": "kapali", "artefakt_sha16": None, "created_at": SIMDI.isoformat()}))
    assert kapali["santral_onayi"]["durum"] == "kapali" and kapali["bekci_on_hukmu"]["mod"] == "B"
    baska = my.durum_saf(girdi(30, son_onay={"durum": "acik", "artefakt_sha16": "ffffffffffffffff", "created_at": SIMDI.isoformat()}))
    assert _adim(baska, "santral_onayi")["deger"] == "başka modele ait" and baska["santral_onayi"]["model_eslesiyor"] is False
    assert baska["bekci_on_hukmu"]["geri_donus"]["kod"] == mb.GERI_DUSUS_ONAYSIZ


def test_yanlis_kalibrasyon_bagi_ve_etkin_kalibrasyon_yok():
    d = my.durum_saf(girdi(30, aktif_kalibrasyon_id="kal-2"))
    assert _adim(d, "kalibrasyon_bagi")["durum"] == "kaldi" and d["kalibrasyon"] == {"etkin_var": True, "bag_uyumlu": False}
    assert d["bekci_on_hukmu"]["geri_donus"]["kod"] == mb.GERI_DUSUS_KALIBRASYON_UYUMSUZ
    y = my.durum_saf(girdi(30, aktif_kalibrasyon_id=None))
    assert _adim(y, "kalibrasyon_bagi")["durum"] == "kaldi" and y["kalibrasyon"]["etkin_var"] is False and y["bekci_on_hukmu"]["mod"] == "B"
    bagsiz = girdi(30)
    bagsiz["artefaktlar"][0]["kalibrasyon_id"] = None                              # eski model: bağ kaydı yok → uyumlu SAYILMAZ
    assert my.durum_saf(bagsiz)["kalibrasyon"]["bag_uyumlu"] is False


def test_kapali_genel_anahtar_her_seyin_ustunde():
    d = my.durum_saf(girdi(30, aktivasyon={"etkin": False, "onayli": frozenset()}))
    a = _adim(d, "genel_anahtar")
    assert a["durum"] == "kaldi" and a["deger"] == "kapalı" and "bu ekrandan değiştirilemez" in a["aciklama"]
    assert d["bekci_on_hukmu"] == {"mod": "B", "geri_donus": {"kod": mb.GERI_DUSUS_KAPALI, "metin": "Mod C genel anahtarı kapalı"}, "not": d["bekci_on_hukmu"]["not"]}
    assert d["engeller"] == [{"kod": "genel_anahtar", "tur": "anahtar", "metin": a["aciklama"]}] and d["geri_donus_gerekcesi"]["kod"] == mb.GERI_DUSUS_KAPALI


def test_kanit_penceresi_tamamlanmis_son_otuz_yerel_gun():
    bas, bit = my.kanit_penceresi(SIMDI, "Europe/Istanbul")
    assert bit.isoformat() == "2026-12-20T21:00:00+00:00" and bas.isoformat() == "2026-11-20T21:00:00+00:00"      # bugün (yarım gün) pencerede değil
    assert my.kanit_penceresi(pd.Timestamp("2026-12-20T21:30:00Z"), "Europe/Istanbul")[1].isoformat() == "2026-12-20T21:00:00+00:00"
    assert my.kanit_penceresi(pd.Timestamp("2026-12-20T20:59:00Z"), "Europe/Istanbul")[1].isoformat() == "2026-12-19T21:00:00+00:00"
    d = my.durum_saf(girdi(30))
    assert d["kanit"]["pencere"]["gun"] == 30 and d["kanit"]["eksik_gunler"] == []


# ---- sunulan / gölge / veri zamanı ----------------------------------------------------------------------------------------------------------
def test_sunulan_mod_yayindan_golge_ayri_ve_eksikler_acik():
    d = my.durum_saf(girdi(30))
    assert d["sunulan"]["durum"] == "var" and d["sunulan"]["geri_donus"]["metin"] == "Mod C genel anahtarı kapalı" and d["golge"]["modlar"] == ["A", "B", "C"]
    assert d["veri"]["son_olcum"] == "2026-12-21T08:00:00+00:00" and d["veri"]["son_basarili_golge"] == "2026-12-21T07:00:00+00:00"
    eski = my.durum_saf(girdi(30, yayin={"run_at": SIMDI - pd.Timedelta(hours=50), "mode": "B", "geri_dusus": None}))
    assert eski["sunulan"]["durum"] == "eski" and eski["sunulan"]["geri_donus"] is None
    yok = my.durum_saf(girdi(0, yayin=None, golge_meta=None, son_olcum=None, kiyas={"kovalar": {}, "secim": {}}, eslesmis_gunler=[], maliyet=None))
    assert yok["sunulan"] == {"mod": None, "kosu_zamani": None, "durum": "yok", "geri_donus": None} and yok["golge"]["durum"] == "yok" and yok["veri"]["son_olcum"] is None
    assert yok["kanit"]["gecerli_gun"] == 0 and len(yok["kanit"]["eksik_gunler"]) == 30 and yok["kanit"]["neden"] == "Bu dönemde paralel tahmin kaydı yok"
    assert yok["metrikler"]["durum"] == "yok" and yok["maliyet"]["durum"] == "yok" and yok["on_kontrol"]["sonuc"] == "engel_var"
    bilinmeyen = my.durum_saf(girdi(30, yayin={"run_at": SIMDI, "mode": "X", "geri_dusus": "yeni_bir_neden"}))
    assert bilinmeyen["sunulan"]["mod"] is None and bilinmeyen["sunulan"]["geri_donus"]["metin"] == "Kayıtlı geri dönüş nedeni: yeni bir neden"


def test_metrik_ve_f4b_farki_ortak_saatlerden():
    d = my.durum_saf(girdi(30))
    k = d["metrikler"]["kovalar"]["00-24"]
    assert d["metrikler"]["durum"] == "var" and k["n"] == 270 and k["mod"]["C"] == {"wmape_pct": 12.0, "sapma_pct": 1.5, "nmae_pct": 2.4, "fark_pt": -3.0}
    assert k["bant"]["mod"]["B"] == {"picp80_pct": 79.0, "genislik_kw": 240.0} and "aktivasyon kararı değildir" in d["metrikler"]["uyari"]
    m = d["maliyet"]
    assert m["durum"] == "var" and m["mod_tl"] == {"A": 5200.0, "B": 4100.0, "C": 3650.0} and m["fark_tl"] == {"B-A": -1100.0, "B-C": 450.0} and m["saat"] == 250
    eksik = girdi(30)
    eksik["maliyet"]["uclu"]["mod"]["C"]["tl"] = None
    assert my.durum_saf(eksik)["maliyet"]["fark_tl"]["B-C"] is None                 # eksikten fark (0 ya da kazanç) üretilmez
    assert my.durum_saf(girdi(30, maliyet=None, maliyet_hata="ValueError"))["maliyet"] == {"durum": "hesaplanamadi", "neden": "Dengesizlik maliyeti karşılaştırması hesaplanamadı"}


# ---- B'ye dönüş provası ----------------------------------------------------------------------------------------------------------------------
def test_donus_provasi_her_yol_b_ye_doner_ve_yazmaz():
    g = girdi(30)
    once = copy.deepcopy({k: v for k, v in g.items() if k not in ("simdi", "pencere", "son_olcum", "yayin")})
    d = my.durum_saf(g)
    p = my.donus_provasi_saf(d, g)
    assert p["prova"] is True and p["yazma"] == "yok" and p["simdiki_on_hukum"] == "C" and p["hepsi_b_ye_doner"] is True and len(p["yollar"]) == 4
    kod = {y["kod"]: y["geri_donus"]["kod"] for y in p["yollar"]}
    assert kod == {"santral_onayi_kapat": mb.GERI_DUSUS_SANTRAL_ONAYSIZ, "genel_anahtar_kapat": mb.GERI_DUSUS_KAPALI,
                   "kalibrasyon_degisirse": mb.GERI_DUSUS_KALIBRASYON_UYUMSUZ, "model_kaydi_yoksa": mb.GERI_DUSUS_YOK}
    assert all(y["sonuc_modu"] == "B" and y["geri_donus"]["metin"] for y in p["yollar"]) and p["b_hazir"]["durum"] is True and "hiçbir kayıt yazılmadı" in p["not"]
    assert {k: v for k, v in g.items() if k not in ("simdi", "pencere", "son_olcum", "yayin")} == once       # girdi (onay, anahtar, model) değişmedi
    kalsiz = girdi(30, aktif_kalibrasyon_id=None)
    pk = my.donus_provasi_saf(my.durum_saf(kalsiz), kalsiz)
    assert pk["b_hazir"]["etkin_kalibrasyon_var"] is False and "Etkin kalibrasyon yok" in pk["b_hazir"]["aciklama"]


# ---- sızıntı yok; özet üretilebilir ----------------------------------------------------------------------------------------------------------
def test_cikti_dosya_yolu_sir_ham_dokum_ve_kisi_adi_tasimaz():
    g = girdi(30)
    d = my.durum_saf(g)
    d["donus_provasi"] = my.donus_provasi_saf(d, g)
    d["ozet_metni"] = my.ozet_metni(d)
    metin = json.dumps(d, ensure_ascii=False, default=str)
    for yasak in ("/srv/gizli", "model.pkl", "artifact_path", "holdout_json", "döküm", "Gizli Kişi", "iç not", SHA, "kal-1", "onaylayan", '"gerekce"'):
        assert yasak not in metin, yasak
    assert d["model"]["kimlik"] == SHA[:8] and not [k for k in d["model"] if k.startswith("_")]
    assert json.loads(metin)["salt_okunur"] is True


def test_degerlendirme_ozeti_ekran_alanlarindan_kurulur():
    d = my.durum_saf(girdi(29, atla=(29,), c_wmape=31.0))
    o = my.ozet_metni(d)
    assert "Mod C değerlendirme özeti: Sentetik GES" in o and "Eşleşmiş gözlem günü: 29 / 30 (eksik 1 gün)" in o and "Mod C: hata %31,0, sapma +%1,5" in o
    assert "Dengesizlik maliyeti farkı (Mod B eksi Mod C; artı = C ucuz): +450 TL, 250 ortak saat (varsayımsal)" in o and "Ön kontrol: açık engel var" in o
    assert "- Mod C ölçütleri: karşılanmadı" in o and "- Genel anahtar: karşılandı (açık)" in o and o.endswith("30 gün gözlem tek başına izin vermez.")
    assert my.ozet_metni(my.durum_saf(girdi(30))).count("karşılandı") == 9          # sekiz adım + sonuç satırı


def test_gorunur_metinlerde_ekip_ici_terim_yok():
    """Sunucunun ekrana giden cümleleri (açıklama, neden, not, özet) panel dil kuralına uyar: «koşu», «künye», «kıyas», «gölge eşiği», «bekçi»,
    «artefakt», «tasarruf», «ceza», «garanti» gibi iç ya da vaat terimleri yok. Anahtar adları (tanımlayıcı) kapsam dışıdır."""
    import re

    def metinler(x):
        if isinstance(x, dict):
            for v in x.values():
                yield from metinler(v)
        elif isinstance(x, list):
            for v in x:
                yield from metinler(v)
        elif isinstance(x, str):
            yield x
    yasak = re.compile(r"koşu|künye|kıyas|bekçi|artefakt|tasarruf|\bceza|garanti|\bNWP\b|D-1\b|zarf|EDT kaybı|gölge eşi|fail-closed|sha", re.IGNORECASE)
    durumlar = [girdi(30), girdi(29, atla=(29,)), girdi(0, modlar=("A", "B")), girdi(30, c_wmape=31.0, c_picp=60.0), girdi(30, maliyet=None, maliyet_hata="ValueError"),
                girdi(30, kiyas=None, kiyas_hata="KeyError"), girdi(30, artefaktlar=[], son_onay=None, aktif_kalibrasyon_id=None, aktivasyon={"etkin": False, "onayli": frozenset()})]
    for g in durumlar:
        d = my.durum_saf(g)
        d["donus_provasi"] = my.donus_provasi_saf(d, g)
        d["ozet_metni"] = my.ozet_metni(d)
        for t in metinler(d):
            if re.fullmatch(r"[a-z0-9_\-]+", t):      # kod / tanımlayıcı değerleri (ör. mod_c_kapali) görünür metin değildir
                continue
            assert not yasak.search(t), t
