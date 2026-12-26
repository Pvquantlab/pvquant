"""M1 (P6-20261222-V2) — `surum_tam` DSG oranını kayıpsız taşır (MT-101…MT-104).

Taban (130d573): `int(round(esik * 100))` 0,05 ile 0,049'u aynı `dsg5` kimliğine indiriyordu. Girdi sentetik; DB/ağ yok.
`Kural.surum` (geçmiş kayıtlarda saklanan alan) değişmez ve DSG oranını hiç taşımaz."""
import hashlib
from dataclasses import replace
from datetime import date, timedelta

import pytest

from pvquant.ext.turkiye import kurallar as kr


def _kural(esik):
    return replace(kr.kural(date(2026, 12, 31), "lisansli_serbest"), dsg_esik=esik)


def test_mt101_005_ve_0049_ayri_kimlik():
    a, b = _kural(0.05), _kural(0.049)
    assert a.surum_tam.endswith("+dsg5") and b.surum_tam.endswith("+dsg4_9")
    assert a.surum_tam != b.surum_tam
    assert a.surum == b.surum == "edt-2026-V100-edta_ayrik+kupst-14907"   # eski alan oran taşımaz, değişmedi


@pytest.mark.parametrize("esik, etiket", [(0.10, "dsg10"), (0.05, "dsg5"), (None, "dsg-yok"), (1.00, "dsg100"), (float("nan"), "dsg-yok")])
def test_mt102_bilinen_etiketler_ayni(esik, etiket):
    assert kr.dsg_etiketi(esik) == etiket
    if esik is None or esik == esik:
        assert _kural(esik).surum_tam.endswith("+" + etiket)


@pytest.mark.parametrize("esik, etiket", [(0.0495, "dsg4_95"), (0.048, "dsg4_8"), (0.049, "dsg4_9"), (0.07, "dsg7"), (0.0501, "dsg5_01")])
def test_mt103_ondalik_oran_kayipsiz(esik, etiket):
    e = kr.dsg_etiketi(esik)
    assert e == etiket
    assert not any(c in e for c in "+. ")   # kimlik ayırıcılarıyla çakışmaz


def test_etiket_tersine_cevrilebilir():
    """Kayıpsızlık: etiketten oran geri okunur (kimlik iki farklı oranı aynı metne indirmez)."""
    for esik in (0.10, 0.05, 0.049, 0.0495, 0.048, 1.0, 0.001, 0.33):
        geri = float(kr.dsg_etiketi(esik)[3:].replace("_", ".")) / 100
        assert geri == pytest.approx(esik, abs=1e-12)
    oranlar = [i / 10000 for i in range(1, 1001)]   # %0,01 … %10
    assert len({kr.dsg_etiketi(o) for o in oranlar}) == len(oranlar)


def test_mt104_gecmis_kimlik_ozeti_tabanla_ayni():
    """01.01.2023–31.12.2026, altı segment: 8.766 kimliğin özeti taban (130d573) ile aynı — teknik/08 §1."""
    seg = ("lisansli_serbest", "lisansli_yekdem", "yeka", "lisanssiz_iletim", "lisanssiz_dagitim", None)
    satirlar = []; g = date(2023, 1, 1)
    while g <= date(2026, 12, 31):
        for s in seg:
            r = kr.kural(g, s); satirlar.append(f"{g}|{s}|{r.surum}|{r.surum_tam}")
        g += timedelta(days=1)
    assert len(satirlar) == 8766
    assert hashlib.sha256("\n".join(satirlar).encode("utf-8")).hexdigest() == "9dbe85a068ebb434191e00174bd26bcf1207a63dc48b9f617650f3dcb28ae805"


@pytest.mark.parametrize("esik, metin", [(0.10, "%10"), (0.05, "%5"), (0.049, "%4,9"), (0.0495, "%4,95"), (1.0, "%100"), (None, None)])
def test_esik_gosterimi_yuvarlamaz(esik, metin):
    assert kr.esik_yuzde_metni(esik) == metin
