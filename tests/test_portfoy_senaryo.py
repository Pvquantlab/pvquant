"""Faz 3 tur 2 P5 (AT-16, AT-17, 02 §7.3 ÖR-7) — portföy senaryo motoru (saf): ρ kenar durumları (izdüşüm, tekil), marjinal tutarlılık, DSG Σ kapanışı,
aynı tohum bit bit aynı, güçlü tercih yok dili, 50 × 24 × 600 ≤ 2 sn."""
from __future__ import annotations

import math
import time

import numpy as np
import pandas as pd
import pytest

from pvquant.ext.platform import portfoy_senaryo as ps
from pvquant.ext.platform import risk_motoru as rm

H_YARI = np.array([10.0, 8.0, 6.0])


def _esit(r, n=3):
    R = np.full((n, n), float(r)); np.fill_diagonal(R, 1.0); return R


def _sigma(R, h=H_YARI):
    return math.sqrt(max(float(h @ R @ h), 0.0))


# ---------------------------------------------------------------- AT-16 / ÖR-7: korelasyon kenar durumları (analitik σp)
@pytest.mark.parametrize("r,sigma,bayrak", [(1.0, 24.0, False), (0.0, math.sqrt(200), False), (-0.3, math.sqrt(200 + 376 * -0.3), False), (-0.5, math.sqrt(12), False), (-0.6, math.sqrt(12), True)])
def test_or7_esit_rho(r, sigma, bayrak):
    R, b, _ = ps.psd_izdusum(_esit(r))
    assert b is bayrak
    assert _sigma(R) == pytest.approx(sigma, abs=1e-6)
    if bayrak:
        assert R[0, 1] == pytest.approx(-0.5, abs=1e-6) and np.allclose(np.diag(R), 1.0) and np.linalg.eigvalsh(R).min() >= -1e-9
    L, yontem = ps.guvenli_ayrisim(R)
    assert np.allclose(L @ L.T, R, atol=1e-8)
    if r == -0.5:
        assert yontem == "ozdeger"   # tekil: Cholesky hatası yok


def test_or7_karisik_isaretli():
    k = np.array([[1, 0.8, -0.4], [0.8, 1, 0.1], [-0.4, 0.1, 1]])
    R, b, _ = ps.psd_izdusum(k)
    assert b is False and _sigma(R) == pytest.approx(17.02, abs=0.01)
    bozuk = np.array([[1, 0.9, 0.9], [0.9, 1, -0.5], [0.9, -0.5, 1]])
    R2, b2, _ = ps.psd_izdusum(bozuk)
    assert b2 is True and np.allclose(np.diag(R2), 1.0) and np.allclose(R2, R2.T) and np.linalg.eigvalsh(R2).min() >= -1e-9
    assert R2[0, 1] == pytest.approx(0.596, abs=0.002) and R2[0, 2] == pytest.approx(0.596, abs=0.002) and R2[1, 2] == pytest.approx(-0.290, abs=0.002)


# ---------------------------------------------------------------- marjinal tutarlılık: Monte Carlo σ ↔ analitik σp (ρ = 0 ve ρ = 1)
def _kantiller(h, p50=50.0):
    return {"p10": np.full(1, p50 - h), "p50": np.full(1, p50), "p90": np.full(1, p50 + h)}


def _yari(t):
    return (np.quantile(t, 0.9) - np.quantile(t, 0.1)) / 2.0


def test_senaryo_toplami_marjinalle_tutarli():
    """Marjinal parçalı doğrusal kantil (Gauss değil; alt kuyruk 0'a uzar → sol çarpık). MC karşılaştırması:
    ρ=1 komonoton → toplamın kantili = Σ kantil → 10–90 yarı genişlik naif toplamla birebir (24); ortanca Σ P50.
    ρ=0 → Var(Σ) = Σ Var (örneklem σ'larıyla); ρ arttıkça σ(Σ) artar (Gauss kopula artı korelasyon). Yarı genişlik ρ=0'da naifin
    altına inmeyebilir: ağır sol kuyruklu üç bağımsız marjinalden birinin kuyruğa düşme olasılığı ~%27 → Σ'nın P10'u aşağı çekilir
    (marjinalin özelliği, motor hatası değil). Analitik σp = √(hᵀRh) eşitlikleri test_or7_* içinde birebir."""
    adlar = ["S1", "S2", "S3"]
    kant = {a: _kantiller(h) for a, h in zip(adlar, H_YARI, strict=True)}
    sd = {}; marj_var = None
    for r in (0.0, 0.5, 1.0):
        o = ps.senaryo_uret(kant, pd.DataFrame(_esit(r), index=adlar, columns=adlar), n=20000, tohum=3, rho_saat=0.0)
        t = o["toplam"][:, 0]
        assert abs(float(np.median(t)) - 150.0) < (0.6 if r == 1.0 else 3.5)
        sd[r] = float(np.std(t))
        if r == 0.0:
            marj_var = sum(float(np.var(o["senaryolar"][a][:, 0])) for a in adlar)
            assert np.abs(np.corrcoef(np.stack([o["senaryolar"][a][:, 0] for a in adlar])) - np.eye(3)).max() < 0.03
        if r == 1.0:
            # Komonoton = naif toplam: aynı u ile artmayan dönüşümlerde sıra istatistikleri hizalanır → Σ'nın ampirik kantili, marjinal ampirik
            # kantillerin toplamına BİREBİR eşittir (yuvarlama dışında). 06.12.2026: eski iddia «yarı genişlik = 24 ± 0,48» kuramsal P10/P90'a
            # bakıyordu; marjinal kantil fonksiyonu u = 0,1'de kırılmalıdır (alt segment 0→P10 eğimi h·40, orta segment h·2,5) → ampirik P10
            # kırılmanın solunda ~16 kat daha hassastır (asimetrik): u'nun %10 eşiğini aşan oranı 3·√(0,09/n) ≈ %0,64 sapınca P10 marjinal
            # başına ≤ 0,0064·40h aşağı iner; üçü aynı u'yu paylaşır → Σ P10 için ≤ 0,0064·40·Σh = 6,1. CI (Linux) ile yerel (macOS) farkı
            # tekil R'de özvektör işaretindendi (z = ∓ε, ikisi de geçerli örneklem); motor artık işareti sabitler (guvenli_ayrisim).
            for p in (0.1, 0.5, 0.9):
                assert float(np.quantile(t, p)) == pytest.approx(sum(float(np.quantile(o["senaryolar"][a][:, 0], p)) for a in adlar), abs=1e-6)
            assert 126.0 - 6.1 <= float(np.quantile(t, 0.1)) <= 126.0 + 0.6    # kuramsal Σ P10 = 126; sol sapma kırılma eğimiyle sınırlı (türetilmiş)
            assert float(np.quantile(t, 0.9)) == pytest.approx(174.0, abs=0.6)  # Σ P90 = 174: kırılma yok (eğim 2,5h iki yanda), 3σ ≈ 0,4
            assert 24.0 - 0.6 <= _yari(t) <= 24.0 + 3.1                          # yarı genişlik: kuramsal 24; P10'un sol sapması (≤ 6,1) yarı genişliği ≤ 3,05 BÜYÜTÜR, küçültmez
    assert sd[0.0] == pytest.approx(math.sqrt(marj_var), rel=0.03)         # bağımsız: Var(Σ) = Σ Var
    assert sd[0.0] < sd[0.5] < sd[1.0]                                       # yayılım ρ ile artar


def test_ayni_tohum_bit_bit_ayni_ve_meta():
    adlar = ["A", "B"]; kant = {a: {"p10": np.linspace(0, 5, 24), "p50": np.linspace(0, 10, 24), "p90": np.linspace(0, 12, 24)} for a in adlar}
    a = ps.senaryo_uret(kant, None, n=300, tohum=7); b = ps.senaryo_uret(kant, None, n=300, tohum=7)
    assert np.array_equal(a["toplam"], b["toplam"]) and a["meta"]["kaynak"].startswith("yetersiz veri") and a["meta"]["psd_izdusum"] is False
    c = ps.senaryo_uret(kant, None, n=300, tohum=8)
    assert not np.array_equal(a["toplam"], c["toplam"])


# ---------------------------------------------------------------- tür kuralı: DSG Σ kapanışı, netleşme, toplayıcı
def _girdi(adlar, H=24, esik=0.05, n=600):
    idx = pd.date_range("2026-11-10", periods=H, freq="h", tz="UTC")
    ptf = pd.Series(2500.0, index=idx)
    fc = {a: rm.fiyat_cercevesi(idx, ptf, {"acik": 0.08, "fazla": 0.08}, None, "lisansli_serbest") for a in adlar}
    yon = np.zeros((n, H), dtype=int)   # hepsi «açık»
    return ps.TurGirdisi(fc=fc, yon=yon, esik=np.full(H, esik)), idx


def test_dsg_kurali_kapanis_ve_netlesme():
    adlar = ["S1", "S2", "S3"]
    H = 24; prog = {a: np.full(H, 10.0) for a in adlar}
    kant = {a: {"p10": np.full(H, 8.0), "p50": np.full(H, 10.0), "p90": np.full(H, 12.0)} for a in adlar}
    g, _ = _girdi(adlar, H)
    o = ps.senaryo_uret(kant, pd.DataFrame(_esit(0.0), index=adlar, columns=adlar), n=600, tohum=1)
    m_dsg = ps.tur_maliyeti("dsg", o["senaryolar"], prog, g); m_an = ps.tur_maliyeti("analitik", o["senaryolar"], prog, g)
    assert np.allclose(m_dsg["toplam"], m_dsg["grup"] + m_dsg["bireysel"] + m_dsg["kupst"], atol=1e-6)        # Σ kalem = toplam
    assert np.allclose(m_dsg["kupst"], m_an["kupst"], atol=1e-6)                                                 # KÜPST netleşmez (UEVÇB bazında aynı)
    assert float(np.mean(m_dsg["netlesme_farki"])) <= 0.0 + 1e-6                                                 # karşıt sapmalar grupta netleşir → kayıp azalır ya da aynı
    assert float(np.mean(m_dsg["toplam"])) <= float(np.mean(m_an["toplam"])) + 1e-6
    m_top = ps.tur_maliyeti("toplayici", o["senaryolar"], prog, g)
    assert float(np.mean(m_top["kayip"])) <= float(np.mean(m_an["kayip"])) + 1e-6                               # net sapma tek birimde
    with pytest.raises(ValueError):
        ps.tur_maliyeti("yok", o["senaryolar"], prog, g)


def test_secenekler_ve_guclu_tercih():
    adlar = ["S1", "S2"]; H = 24
    kant = {a: {"p10": np.full(H, 8.0), "p50": np.full(H, 10.0), "p90": np.full(H, 12.0)} for a in adlar}
    g, _ = _girdi(adlar, H, n=400)
    o = ps.senaryo_uret(kant, None, n=400, tohum=2)
    sec = ps.secenekler_kur(kant, {"S1": np.full(H, 10.0), "S2": np.full(H, 10.0)})
    assert set(sec) == {"taslak", "sapanlar", "ortanca", "temkinli"} and np.allclose(sec["sapanlar"]["S1"], sec["taslak"]["S1"])
    sonuc = ps.secenekleri_degerlendir("analitik", o["senaryolar"], sec, g)
    assert len(sonuc) == 4 and all(s["p10_tl"] <= s["p50_tl"] <= s["p90_tl"] for s in sonuc) and all(s["santral"][0]["degisen_saat"] >= 0 for s in sonuc)
    t = ps.tercih(sonuc)
    assert t["en_dusuk"] in sec and "kazanç vaadi değildir" in t["metin"]
    # taslak ≡ ortanca ≡ sapanlar (aynı program) → fark 0 → güçlü tercih yok
    assert ps.tercih([s for s in sonuc if s["kod"] in ("taslak", "ortanca")])["guclu"] is False
    assert "tasarruf" not in t["metin"] and "kazanç oranı" not in t["metin"]


def test_performans_50x24x600():
    adlar = [f"S{i}" for i in range(50)]; H = 24
    kant = {a: {"p10": np.full(H, 8.0), "p50": np.full(H, 10.0), "p90": np.full(H, 12.0)} for a in adlar}
    g, _ = _girdi(adlar, H)
    t0 = time.perf_counter()
    o = ps.senaryo_uret(kant, pd.DataFrame(_esit(0.3, 50), index=adlar, columns=adlar), n=600, tohum=0)
    sec = ps.secenekler_kur(kant, None)
    ps.secenekleri_degerlendir("dsg", o["senaryolar"], sec, g)
    assert time.perf_counter() - t0 < 2.0
