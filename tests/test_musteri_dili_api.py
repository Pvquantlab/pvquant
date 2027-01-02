"""§63 (18.12.2026) — API müşteri metinleri dil kontrolü: pilot hazırlığı / devreye alma çıktılarında müşteri yüzüne giden alanlar (kaynak, not, mesaj,
kabul_satiri, etiket, celiski) iç teknik tanımlayıcı taşımaz (params_json, santral_kunye, plants., *_json, API yolu, §, snake_case kodlar); teknik kaynak
`teknik_kaynak` alanında korunur (bilgi kaybı yok); «Eksik eksik» / çıplak «yok» kalıpları yok. web/test/panel/dil.test.ts'in API tarafı karşılığı."""
from __future__ import annotations

import re

import pytest

from pvquant.services import pilot_hazirlik_service as ph, santral_kunye_service as sk

YASAK = [re.compile(p) for p in (r"params_json", r"santral_kunye", r"\bplants\.", r"_json\b", r"/v1/", r"\bPUT\b", r"\bGET\b", r"§", r"\bAPI\b",
                                 r"\b[a-z]+_[a-z_]+\b(?<!olcum_siniri)",   # snake_case kod (deger_etiketi dışında metinde görünmemeli)
                                 r"^yok$", r"\bEksik eksik\b")]
MUSTERI_ALANLARI = ("kaynak", "not", "mesaj", "kabul_satiri", "etiket")


def _metinler(d, yol=""):
    if isinstance(d, dict):
        for k, v in d.items():
            if k in MUSTERI_ALANLARI and isinstance(v, str):
                yield f"{yol}.{k}", v
            elif k == "celiski" and isinstance(v, list):
                for i, c in enumerate(v):
                    yield f"{yol}.celiski[{i}]", str(c)
            elif k not in ("teknik_kaynak", "kanit", "yazilabilir", "onay"):
                yield from _metinler(v, f"{yol}.{k}")
    elif isinstance(d, list):
        for i, x in enumerate(d):
            yield from _metinler(x, f"{yol}[{i}]")


def _plant(**k):
    p = {"id": "p1", "name": "T", "capacity_kwp": 1000.0, "lat": 37.7, "lon": 33.5, "tz": "Europe/Istanbul", "tilt": None, "azimuth": None, "panel_tech": "bifacial", "ac_limit_kw": None, "params_json": {}}
    p.update(k); return p


SENARYOLAR = {
    "eski_kayit_bos": (_plant(), None, None),
    "varsayilan_panel": (_plant(params_json={"panel_tech_kaynak": "varsayilan"}), None, None),
    "degersiz_onaylar": (_plant(params_json={"kunye_onay": {"ac_siniri_kw": {"onay": True, "deger": None}, "izleyici": {"onay": True}, "panel_tipi": {"onay": True}}}), None, None),
    "eski_onay": (_plant(panel_tech="monofacial", params_json={"kunye_onay": {"panel_tipi": {"onay": True, "deger": "bifacial"}, "bifasiyal": {"onay": True, "deger": True}}}), None, None),
    "belgeli_tarihli": (_plant(params_json={"isletmeye_giris": "2025-02-01", "izleyici": "tek_eksen"}),
                        {"ac_kw": 800.0, "olcum_siniri": "settlement", "dogrulama": "belgeli", "devreye_alma_tarihi": "2025-03-01", "gecerli_bas": "2025-12-17"}, None),
    "eski_alan_devreye": (_plant(params_json={"isletmeye_giris": "2025-02-01", "devreye_alma_tarihi": "2025-01-15"}), None, None),
    "ara_anahtar": (_plant(params_json={"devreye_alma_tarihi": "2025-01-15"}), None, None),
}


@pytest.mark.parametrize("ad", list(SENARYOLAR))
def test_musteri_metinlerinde_ic_tanimlayici_yok(ad):
    plant, kunye, tarihce = SENARYOLAR[ad]
    t = ph.kunye_tamlik(plant, kunye, tarihce)
    ihlal = [(yol, m, p.pattern) for yol, m in _metinler(t) for p in YASAK if p.search(m)]
    assert not ihlal, ihlal
    for alan, a in t["alanlar"].items():
        assert a.get("teknik_kaynak") is None or isinstance(a["teknik_kaynak"], str)                   # teknik kaynak ayrı alanda
        assert a["kaynak"] is None or (a["kaynak"][0].isupper() and len(a["kaynak"]) > 6), (alan, a["kaynak"])   # insan dili, cümle başı büyük harf


def test_teknik_kaynak_korunur_bilgi_kaybi_yok():
    plant, kunye, _ = SENARYOLAR["belgeli_tarihli"]
    a = ph.kunye_tamlik(plant, kunye)["alanlar"]
    assert a["ac_siniri_kw"]["teknik_kaynak"] == "santral_kunye.ac_kw" and a["olcum_siniri"]["teknik_kaynak"] == "santral_kunye.olcum_siniri"
    assert a["panel_tipi"]["teknik_kaynak"] == "plants.panel_tech" and a["izleyici"]["teknik_kaynak"] == "params_json.izleyici"
    assert a["devreye_alma_tarihi"]["teknik_kaynak"] == "santral_kunye.devreye_alma_tarihi" and a["devreye_alma_tarihi"]["celiski"] == ["işletmeye giriş kaydı 2025-02-01"]
    assert a["olcum_siniri"]["deger"] == "settlement" and a["olcum_siniri"]["deger_etiketi"] == "uzlaştırma sayacı"   # kod korunur, etiket ayrı
    assert a["izleyici"]["deger"] == "tek_eksen" and a["izleyici"]["deger_etiketi"] == "tek eksenli izleyici"
    assert a["panel_tipi"]["deger"] == "bifacial" and a["panel_tipi"]["deger_etiketi"] == "çift yüzlü"
    assert a["ac_siniri_kw"]["durum"] == "dogrulandi" and "belgeli" in a["ac_siniri_kw"]["kaynak"]                     # doğrulama anlamı korunur
    d = sk.devreye_alma(SENARYOLAR["eski_alan_devreye"][0], None)
    assert d["teknik_kaynak"] == "params_json.isletmeye_giris" and d["celiski"] == ["önceki kayıt 2025-01-15"]
    bos = sk.devreye_alma({"params_json": {}}, None); assert bos["kaynak"] is None and bos["teknik_kaynak"] is None and "varsayılmaz" in bos["not"]


def test_eski_onay_mesaji_insan_dili():
    a = ph.kunye_tamlik(*SENARYOLAR["eski_onay"][:2])["alanlar"]
    assert a["panel_tipi"]["durum"] == "eski" and "«çift yüzlü»" in a["panel_tipi"]["not"] and "«tek yüzlü»" in a["panel_tipi"]["not"]
    assert a["bifasiyal"]["durum"] == "eski" and "«evet»" in a["bifasiyal"]["not"] and "«hayır»" in a["bifasiyal"]["not"]


def test_once_sonra_ornek_metinler():
    """§62 bulguları: önce «plants.panel_tech», «params_json.izleyici», «santral_kunye.olcum_siniri», kaynak «yok»; sonra insan dili."""
    a = ph.kunye_tamlik(_plant())["alanlar"]
    assert a["panel_tipi"]["kaynak"] == "Santral ayarları" and a["izleyici"]["kaynak"] == "Santral ayarları" and a["olcum_siniri"]["kaynak"] == "Tarihli santral bilgileri"
    assert a["devreye_alma_tarihi"]["kaynak"] is None and "varsayılmaz" in a["devreye_alma_tarihi"]["not"]
    r = ph.devreye_alma_rampasi(__import__("pandas").Series(dtype=float), 1000.0)
    assert r["mesaj"][0].isupper() and "Yalnız öneri" in r["not"]
