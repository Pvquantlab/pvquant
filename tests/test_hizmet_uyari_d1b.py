"""13.12.2026 D-1b: ilk bildirim «yeni», tekrar «hatırlatma (ilk: …)». İlk bildirim zamanı `ilk` durumunda tekilleme kaydıyla birlikte tutulur
ve birlikte düşer; kayıt yoksa (D-1b öncesi durum) uydurulmaz. Kadans (2/6 s), tekilleme, düzelme ve K-3 bilinmeyen-durum davranışı aynı."""
from __future__ import annotations

import datetime as dt
import json
from contextlib import contextmanager

import pytest

from pvquant.services import hizmet_uyari_service as h

T0 = dt.datetime(2026, 12, 13, 6, 55, tzinfo=dt.timezone.utc)
P8 = "5405d559"
KAP = f"mod_c_izleme|{P8}|kapsama"


def _izleme(*kodlar):
    return json.dumps({"durum": "uyari" if kodlar else "ok", "uyarilar": [
        {"imza": f"mod_c_izleme|{P8}|{k}", "plant": P8, "zaman": "2026-12-13T06:45:00+00:00", "seviye": "dikkat", "metin": f"Karapınar: {k}"} for k in kodlar]})


class _Oturum:
    def __init__(self, izleme=None, onceki=None, hatalar=()):
        self.izleme, self.onceki, self.hatalar = izleme, onceki, list(hatalar)

    def execute(self, sql, params=None):
        o, metin = self, str(sql)

        class R:
            def mappings(self):
                class M:
                    def all(self):
                        return o.hatalar
                return M()

            def scalar(self):
                return o.izleme if "mod_c_izleme" in metin else (json.dumps(o.onceki) if o.onceki is not None else None)
        return R()


def _b(**k):
    @contextmanager
    def b():
        yield _Oturum(**k)
    return b


def _durum(r):
    return {"aktif": r["aktif"], "gonderim": r["gonderim"], "ilk": r["ilk"], "izleme_aktif": r["izleme_aktif"]}


@pytest.fixture
def kanal(monkeypatch):
    monkeypatch.setenv("PVQ_SMTP_HOST", "smtp.ornek")
    monkeypatch.setenv("PVQ_ALARM_TO", "ops@ornek.test")
    kutu = []
    return kutu, (lambda kime, konu, govde, html=None: kutu.append((konu, govde)) or True)


def _satir(govde, kod):
    return next(x for x in govde.splitlines() if x.startswith("- mod_c_izleme") and f"Karapınar: {kod}" in x)


def test_ilk_uyari_yeni_ve_ilk_zaman_kaydi(kanal):
    kutu, gonder = kanal
    r = h.calistir(T0, gonder=gonder, baglam=_b(izleme=_izleme("kapsama")))
    assert _satir(kutu[0][1], "kapsama").endswith(" | yeni") and "hatırlatma" not in kutu[0][1]
    assert r["ilk"] == {KAP: T0.isoformat()} and r["gonderim"] == {KAP: T0.isoformat()}


def test_hatirlatma_ilk_zamani_korur_ve_kadans_ayni(kanal):
    kutu, gonder = kanal
    r0 = h.calistir(T0, gonder=gonder, baglam=_b(izleme=_izleme("kapsama")))
    r1 = h.calistir(T0 + dt.timedelta(hours=1), gonder=gonder, baglam=_b(izleme=_izleme("kapsama"), onceki=_durum(r0)))
    assert r1["gonderilen"] == 0 and len(kutu) == 1                                         # cooldown aynı
    r6 = h.calistir(T0 + dt.timedelta(hours=6), gonder=gonder, baglam=_b(izleme=_izleme("kapsama"), onceki=_durum(r1)))
    assert r6["gonderilen"] == 1 and _satir(kutu[1][1], "kapsama").endswith(" | hatırlatma (ilk: 13.12 06:55 UTC)")
    assert r6["ilk"] == {KAP: T0.isoformat()} and r6["gonderim"][KAP] == (T0 + dt.timedelta(hours=6)).isoformat()
    r12 = h.calistir(T0 + dt.timedelta(hours=12), gonder=gonder, baglam=_b(izleme=_izleme("kapsama"), onceki=_durum(r6)))
    assert "(ilk: 13.12 06:55 UTC)" in kutu[2][1] and r12["ilk"][KAP] == T0.isoformat()      # ikinci hatırlatmada da ilk zaman aynı


def test_karisik_yeni_ve_hatirlatma_ayni_mektupta(kanal):
    kutu, gonder = kanal
    r0 = h.calistir(T0, gonder=gonder, baglam=_b(izleme=_izleme("kapsama")))
    h.calistir(T0 + dt.timedelta(hours=6), gonder=gonder, baglam=_b(izleme=_izleme("kapsama", "bozulma"), onceki=_durum(r0)))
    g = kutu[1][1]
    assert _satir(g, "kapsama").endswith("hatırlatma (ilk: 13.12 06:55 UTC)") and _satir(g, "bozulma").endswith(" | yeni")


def test_duzelme_sonra_tekrar_ortaya_cikma(kanal):
    """Düzelme mektubu aynı; tekilleme süresi geçtikten sonra yeniden ortaya çıkan uyarı «yeni» ve yeni ilk zaman alır.
    Süre dolmadan geri dönerse sessiz kalır (mevcut tekilleme) ve sonraki hatırlatma özgün ilk zamanı gösterir."""
    kutu, gonder = kanal
    r0 = h.calistir(T0, gonder=gonder, baglam=_b(izleme=_izleme("kapsama")))
    r1 = h.calistir(T0 + dt.timedelta(hours=1), gonder=gonder, baglam=_b(izleme=_izleme(), onceki=_durum(r0)))
    assert r1["durum"] == "duzeldi" and "düzeldi" in kutu[1][0] and r1["ilk"] == {KAP: T0.isoformat()}   # 6 s dolmadı → kayıt sürer
    r2 = h.calistir(T0 + dt.timedelta(hours=2), gonder=gonder, baglam=_b(izleme=_izleme("kapsama"), onceki=_durum(r1)))
    assert r2["gonderilen"] == 0 and len(kutu) == 2                                            # süre içinde geri döndü → sus
    r3 = h.calistir(T0 + dt.timedelta(hours=6), gonder=gonder, baglam=_b(izleme=_izleme("kapsama"), onceki=_durum(r2)))
    assert "hatırlatma (ilk: 13.12 06:55 UTC)" in kutu[2][1] and r3["ilk"][KAP] == T0.isoformat()
    r4 = h.calistir(T0 + dt.timedelta(hours=7), gonder=gonder, baglam=_b(izleme=_izleme(), onceki=_durum(r3)))
    r5 = h.calistir(T0 + dt.timedelta(hours=14), gonder=gonder, baglam=_b(izleme=_izleme(), onceki=_durum(r4)))
    assert r5["gonderim"] == {} and r5["ilk"] == {}                                           # düzeldi + 6 s → kayıtlar birlikte düştü
    yeni = T0 + dt.timedelta(hours=20)
    r6 = h.calistir(yeni, gonder=gonder, baglam=_b(izleme=_izleme("kapsama"), onceki=_durum(r5)))
    assert _satir(kutu[-1][1], "kapsama").endswith(" | yeni") and r6["ilk"] == {KAP: yeni.isoformat()}


def test_eksik_ilk_zaman_uydurulmaz(kanal):
    """D-1b öncesi durum: gonderim var, ilk yok → «ilk bildirim zamanı kayıtlı değil; önceki: …», ilk durumu boş kalır."""
    kutu, gonder = kanal
    onceki = {"aktif": [KAP], "gonderim": {KAP: (T0 - dt.timedelta(hours=7)).isoformat()}}
    r = h.calistir(T0, gonder=gonder, baglam=_b(izleme=_izleme("kapsama"), onceki=onceki))
    assert _satir(kutu[0][1], "kapsama").endswith(" | hatırlatma (ilk bildirim zamanı kayıtlı değil; önceki: 12.12 23:55 UTC)")
    assert r["ilk"] == {} and r["gonderim"][KAP] == T0.isoformat()


def test_k3_bilinmeyen_durumda_ilk_zaman_korunur(kanal):
    kutu, gonder = kanal
    r0 = h.calistir(T0, gonder=gonder, baglam=_b(izleme=_izleme("kapsama")))
    r1 = h.calistir(T0 + dt.timedelta(hours=8), gonder=gonder, baglam=_b(izleme=None, onceki=_durum(r0)))
    assert r1["izleme_durumu"] == "bilinmiyor" and r1["gonderilen"] == 0 and r1["aktif"] == [KAP] and r1["ilk"] == {KAP: T0.isoformat()}
    r2 = h.calistir(T0 + dt.timedelta(hours=9), gonder=gonder, baglam=_b(izleme=_izleme("kapsama"), onceki=_durum(r1)))
    assert "hatırlatma (ilk: 13.12 06:55 UTC)" in kutu[-1][1] and r2["gonderilen"] == 1


def test_basarisiz_is_de_etiketlenir(kanal):
    kutu, gonder = kanal
    hata = {"job": "gece_meteo", "plant_id": None, "started": T0 - dt.timedelta(minutes=5), "detail": "OperationalError: x"}
    r = h.calistir(T0, gonder=gonder, baglam=_b(izleme=_izleme(), hatalar=[hata]))
    assert next(x for x in kutu[0][1].splitlines() if x.startswith("- gece_meteo")).endswith(" | yeni") and r["ilk"]
