"""P6 V2 6.10 — BÜYÜK PORTFÖY ÖLÇEK ÖLÇÜMÜ (yalnız İZOLE, SENTETİK test veritabanı). Ürün yolu DEĞİLDİR; hiçbir servis, uç ya da zamanlanmış iş bu betiği çağırmaz.

Her santral sayısı (1, 10, 50, 100, 250, 500) için ayrı sentetik kuruluş kurar: 60 günlük saatlik ölçüm + gün öncesi tahmin (yarın dâhil), onaylı üyelikli bir
portföy ve N üyeli sentetik bir DSG dönem kaydı. Sonra gerçek P6 uçlarını (TestClient; RLS'li uygulama rolü) ayrı ayrı ölçer:
  genel bakış (mevcut ürün yolu) · saatlik geçmiş okuma (DB) · korelasyon ve dönem riski (saf hesap) · dönem riski ucu (soğuk / önbellek isabeti) ·
  portföy KGÜP/EAK (hazırla, kaydet, ZIP) · aylık rapor (JSON, XLSX, PDF) · üye dağılımı ve üye belgeleri · toplu yükleme önizlemesi.
Ölçülenler: ilk çağrı süresi (soğuk), tekrar çağrıları (n, p50, p95), SQL adedi, yanıt boyutu, tepe bellek (tracemalloc; ayrı çağrıda), hata adedi, sayısal fark.

GÜVENLİK: betik yalnız `PVQ_P6_OLCEK_SENTETIK_DB=1` verilirse çalışır ve yalnız kendi kurduğu «P6 ÖLÇEK SENTETİK» kuruluşlarını yazar/siler. Gerçek veritabanına
karşı ÇALIŞTIRILMAZ. Ağ isteği yoktur. Sentetik veriyi test altyapısı yazar (`tests/p6_ortak.veri_yaz_toplu`); bu betik tahmin tablosuna yazan kod içermez
(çekirdek sınırı: tahmin değerlerini yazan tek üretim yolu `forecast_service`tir).

Kullanım (izole kapsayıcıda, deponun kökünden):
  PVQ_P6_OLCEK_SENTETIK_DB=1 PVQ_P6=1 PYTHONPATH=src:. python scripts/p6_olcek_olc.py --cikti /tmp/olcek [--olcek 1,10,50] [--tekrar 5] [--genel-bakis-azami 100]
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import os
import statistics
import sys
import time
import tracemalloc
import zipfile
from datetime import date, timedelta
from pathlib import Path

KOK = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(KOK / "src"), str(KOK)]

TOHUM = 6221226
GECMIS_GUN = 60
AD_ONEKI = "P6 ÖLÇEK SENTETİK"
SQL = {"n": 0}


def _sql_sayaci() -> None:
    from sqlalchemy import event
    from sqlalchemy.engine import Engine

    @event.listens_for(Engine, "before_cursor_execute")
    def _say(*_a, **_k):   # noqa: ANN002
        SQL["n"] += 1


def kur(n: int, bugun: date) -> dict:
    """N santralli sentetik kuruluş: santraller, veri, onaylı üyelikli «ozel» portföy, toplayıcı portföyü (toplu yükleme önizlemesi için), DSG portföyü + dönem kaydı."""
    from pvquant.db import sistem_baglami
    from pvquant.services import portfoy_varlik_service as pv
    from tests import p6_ortak as o
    o.sema_kur()
    t0 = time.perf_counter()
    with sistem_baglami() as s:
        k = o.kurulus_kur(s, f"{AD_ONEKI} {n}", {"admin1": "admin", "admin2": "admin", "editor": "editor", "viewer": "viewer"})
        k["plant"] = {}
        for i in range(1, n + 1):
            kap = 500.0 + 25.0 * (i % 40)
            ad = f"Sentetik GES {i:04d}"
            k["plant"][ad] = o.santral_kur(s, k["tid"], ad, kap, {"segment": "lisansli_serbest", "uevcb": f"U{i:04d}", "piyasa_katilimcisi": f"K{i:04d}"}, ac_kw=kap)
        k["veri"] = o.veri_yaz_toplu(s, k["tid"], TOHUM, bugun - timedelta(days=GECMIS_GUN), bugun, bugun + timedelta(days=2))
    a1 = {"sub": k["kullanici"]["admin1"], "role": "admin"}; a2 = {"sub": k["kullanici"]["admin2"], "role": "admin"}
    k["pf"] = pv.portfoy_ekle(k["tid"], "Ölçek portföyü", "ozel", "2026-01-01", aktor=a1)
    for pid in k["plant"].values():
        uid = pv.uyelik_ekle(k["tid"], k["pf"], pid, "2026-08-01", aktor=a1, bugun=bugun)
        pv.uyelik_karar(k["tid"], uid, "onaylandi", a2, bugun=bugun)
    pv.kurulus_ekle(k["tid"], "Sentetik Katılımcı", "sahip", epias_kodu="K01", aktor=a1)
    k["toplayici"] = pv.portfoy_ekle(k["tid"], "P-OLCEK", "toplayici", "2026-01-01", aktor=a1)
    k["dsg"] = pv.portfoy_ekle(k["tid"], "Ölçek DSG", "dsg", "2026-01-01", dsg={"dsg_kodu": f"D-OLCEK-{n}"}, aktor=a1)
    ay = (bugun.replace(day=1) - timedelta(days=1)).replace(day=1)
    satir = [{"santral": ad, "edt_bireysel_tl": -1.0 * (i % 7), "kupst_tl": -0.5 * (i % 3), "ucret_tl": -5.0, "edt_tek_tl": None, "uretim_mwh": 10.0 + i, "grup_payi_mwh": 1.0 + (i % 5)}
             for i, ad in enumerate(k["plant"], 1)]
    pv.sonuc_kaydet(k["tid"], k["dsg"], "dsg", {"kod": ay.strftime("%Y-%m"), "bas": ay, "bit": bugun.replace(day=1)},
                    {"dsg": {"edt_grup_tl": -1000.01 * n, "edt_bireysel_tl": float(sum(x["edt_bireysel_tl"] for x in satir)), "netlesme_farki_tl": 120.0 * n, "kupst_uye_tl": None},
                     "yontem": "esit", "portfoy": {"dsg_kodu": f"D-OLCEK-{n}"}, "perspektifler": {"sozlesmesel": {"satirlar": satir}, "bagimsiz": {"satirlar": []}}},
                    {"uyelik_anlik": [{"plant_id": pid, "santral": ad, "onay_durumu": "onaylandi"} for ad, pid in k["plant"].items()], "kural_sicili_sha": "sentetik"})
    k["onceki_ay"] = ay.strftime("%Y-%m"); k["n"] = n; k["kurulum_sn"] = round(time.perf_counter() - t0, 2)
    return k


def olc(ad: str, fn, tekrar: int, ozet=None, bellek: bool = True) -> dict:
    """fn() → (yanıt baytı, karşılaştırma değeri). İlk çağrı soğuk; sonra `tekrar` çağrı; en sonda tracemalloc ile bir çağrı (süre sayılmaz)."""
    sat = {"olcum": ad, "hata_adedi": 0, "hata": None}
    sureler, degerler, sqller, bayt = [], [], [], None
    for i in range(1 + tekrar):
        SQL["n"] = 0; t0 = time.perf_counter()
        try:
            b, d = fn()
        except Exception as e:  # noqa: BLE001 — ölçüm aracı: hata sayılır ve yazılır, gizlenmez
            sat["hata_adedi"] += 1; sat["hata"] = f"{type(e).__name__}: {str(e)[:200]}"
            if i == 0:
                break
            continue
        sureler.append((time.perf_counter() - t0) * 1000.0); sqller.append(SQL["n"]); degerler.append(d); bayt = b
    if not sureler:
        return {**sat, "soguk_ms": None, "n": 0}
    sicak = sureler[1:]
    sat.update({"soguk_ms": round(sureler[0], 1), "soguk_sql": sqller[0], "n": len(sicak), "sicak_p50_ms": (round(statistics.median(sicak), 1) if sicak else None),
                "sicak_p95_ms": (round(sorted(sicak)[max(0, int(round(0.95 * len(sicak))) - 1)], 1) if sicak else None), "sicak_sql": (sqller[-1] if sicak else None),
                "yanit_bayt": bayt, "sayisal_fark": (0 if all(x == degerler[0] for x in degerler) else "FARK"),
                "p95_notu": (f"n = {len(sicak)}: p95 en büyük değere eşittir; dağılım ölçüsü değildir" if 0 < len(sicak) < 20 else None)})
    if sat["sayisal_fark"] == "FARK" and all(isinstance(x, dict) for x in degerler):   # hangi üst alanların çağrıdan çağrıya değiştiği (yalnız alan özeti veren ölçümlerde)
        sat["fark_alanlari"] = ", ".join(sorted({a for x in degerler[1:] for a in set(x) | set(degerler[0]) if x.get(a) != degerler[0].get(a)})[:12])
    if ozet:
        sat["ozet"] = ozet(degerler[0])
    if bellek:
        tracemalloc.start()
        try:
            fn()
            sat["tepe_bellek_mib"] = round(tracemalloc.get_traced_memory()[1] / 1048576.0, 1)
        except Exception:  # noqa: BLE001
            sat["tepe_bellek_mib"] = None
        finally:
            tracemalloc.stop()
    return sat


def _json(r):
    if r.status_code != 200:
        raise RuntimeError(f"HTTP {r.status_code}: {r.text[:160]}")
    return r


def _sade(v, atla=("generated_at", "uretim_zamani", "uretildi", "okuma_zamani", "hesap_zamani", "onbellek", "kayit_id", "simdi_tsi", "son_saat_gecti", "uyari")):
    """Karşılaştırma için: zaman damgaları ve önbellek etiketi dışındaki içerik özeti."""
    def yuru(x):
        if isinstance(x, dict):
            return {k: yuru(y) for k, y in sorted(x.items()) if k not in atla}
        if isinstance(x, list):
            return [yuru(y) for y in x]
        return x
    return hashlib.sha256(json.dumps(yuru(v), ensure_ascii=False, sort_keys=True, default=str).encode()).hexdigest()[:16]


def _alanlar(v):
    """Üst düzey alan başına içerik özeti: tekrar çağrıda içerik değişirse HANGİ alanın değiştiği yazılabilsin."""
    return {str(a): _sade(x) for a, x in v.items()} if isinstance(v, dict) else _sade(v)


def olcumler(k: dict, bugun: date, tekrar: int, genel_bakis_azami: int) -> list[dict]:
    import pandas as pd

    from pvquant.ext.platform import p6_donem_riski as dr
    from pvquant.services import p6_onbellek, p6_uye_veri
    from pvquant.services import portfoy_tahmin_service as pt
    from tests import p6_ortak as o
    app = o.uygulama()
    admin = o.Istemci(app, k["tid"], "admin", k["kullanici"]["admin1"]); editor = o.Istemci(app, k["tid"], "editor", k["kullanici"]["editor"])
    admin2 = o.Istemci(app, k["tid"], "admin", k["kullanici"]["admin2"])
    kok = f"/v1/portfoyler/{k['pf']}"; yarin = (bugun + timedelta(days=1)).isoformat(); n = k["n"]
    akt = {"sub": k["kullanici"]["admin1"], "role": "admin", "tenant_id": k["tid"]}
    out: list[dict] = []

    def ekle(s: dict, katman: str) -> None:
        out.append({"santral": n, "katman": katman, **s})

    # ---- mevcut ürün yolu (P'den önce de var): portföy genel bakışı. Büyük ölçekte uzun sürebilir; sınırın üstünde ÖLÇÜLMEZ (ölçülmedi yazılır).
    if n <= genel_bakis_azami:
        from pvquant.services import portfoy_alan_service as pa
        ekle(olc("genel_bakis (mevcut ürün yolu)", lambda: (None, _alanlar(pa.genel(k["tid"], k["pf"], None, "nakit", bugun))), min(tekrar, 2), bellek=False), "db+hesap")
    else:
        ekle({"olcum": "genel_bakis (mevcut ürün yolu)", "soguk_ms": None, "n": 0, "hata_adedi": 0, "hata": None, "not": f"ölçülmedi: {genel_bakis_azami} santral sınırının üstü"}, "db+hesap")

    # ---- saatlik geçmiş (DB) ve saf hesap AYRI
    plants = pt.santraller(k["tid"], k["pf"], bugun)
    kutu = {}

    def gecmis():
        kutu["g"] = p6_uye_veri.saatlik_gecmis(k["tid"], akt, k["pf"], plants, bugun - timedelta(days=GECMIS_GUN), bugun, bugun)
        return None, (len(kutu["g"]["cerceve"]), len(kutu["g"]["eksik"]))
    ekle(olc("saatlik_gecmis (60 gün okuma)", gecmis, min(tekrar, 2), ozet=lambda d: {"hesaba_giren": d[0], "eksik": d[1]}), "db")
    portfoy_gun, uye_artik = p6_uye_veri.gunluk_cerceve(kutu["g"])
    ekle(olc("korelasyon (saf hesap)", lambda: (None, _sade(dr.korelasyon_ozeti(uye_artik))), tekrar), "saf")
    ekle(olc("uc_sonuc: 7 günlük dönem bandı (saf hesap)", lambda: (None, _sade(dr.uc_sonuc(uye_artik, 7, reps=dr.REPS, tohum=0, eksik_uyeler=[]))), min(tekrar, 3)), "saf")

    # ---- dönem riski ucu: soğuk (önbellek boş) ve isabet
    def risk_soguk():
        p6_onbellek.temizle()
        r = _json(admin.get(f"{kok}/donem-riski", params={"tur": "hafta", "bugun": bugun.isoformat()}))
        return len(r.content), _sade(r.json())
    ekle(olc("donem_riski ucu — önbellek boş", risk_soguk, min(tekrar, 2), bellek=False), "api")
    p6_onbellek.temizle(); _json(admin.get(f"{kok}/donem-riski", params={"tur": "hafta", "bugun": bugun.isoformat()}))

    def risk_sicak():
        r = _json(admin.get(f"{kok}/donem-riski", params={"tur": "hafta", "bugun": bugun.isoformat()}))
        j = r.json()
        if j.get("onbellek") != "isabet":
            raise RuntimeError(f"önbellek isabeti beklenirdi: {j.get('onbellek')}")
        return len(r.content), _sade(j)
    ekle(olc("donem_riski ucu — önbellek isabeti", risk_sicak, tekrar, bellek=False), "api")

    # ---- portföy KGÜP/EAK
    ekle(olc("kgup_eak hazırla (yarın)", lambda: (lambda r: (len(r.content), _sade(r.json())))(_json(admin.get(f"{kok}/kgup-eak", params={"gun": yarin}))), min(tekrar, 3),
             ozet=None), "api")
    kay = editor.post(f"{kok}/kgup-eak", json={"gun": yarin})
    if kay.status_code == 200 and kay.json().get("kayit_id"):
        kid = kay.json()["kayit_id"]

        def zipi():
            r = admin.get(f"{kok}/kgup-eak/kayitlar/{kid}/dosya", params={"tur": "zip", "kismi": 1})
            _json(r)
            adlar = zipfile.ZipFile(io.BytesIO(r.content)).namelist()
            return len(r.content), (len(adlar), len(set(adlar)), sum(1 for a in adlar if a.endswith("KGUP.csv")), sum(1 for a in adlar if a.endswith("EAK.csv")))
        ekle(olc("kgup_eak ZIP (UEVÇB başına kurum dosyaları)", zipi, min(tekrar, 3),
                 ozet=lambda d: {"dosya": d[0], "benzersiz_ad": d[1], "kgup_csv": d[2], "eak_csv": d[3], "durum": kay.json().get("durum")}), "api")
    else:
        ekle({"olcum": "kgup_eak ZIP (UEVÇB başına kurum dosyaları)", "soguk_ms": None, "n": 0, "hata_adedi": 1, "hata": f"kayıt oluşmadı: HTTP {kay.status_code} {kay.text[:160]}"}, "api")

    # ---- aylık rapor (6.3): üç biçim
    prm = {"donem": k["onceki_ay"], "bugun": bugun.isoformat()}
    ekle(olc("aylik_rapor JSON (önceki ay)", lambda: (lambda r: (len(r.content), r.json()["content_sha256"]))(_json(admin.get(f"{kok}/aylik-rapor", params=prm))), min(tekrar, 3)), "api")
    ekle(olc("aylik_rapor XLSX", lambda: (lambda r: (len(r.content), r.headers["x-pvq-icerik-sha256"]))(_json(admin.get(f"{kok}/aylik-rapor/dosya", params={**prm, "fmt": "xlsx"}))),
             min(tekrar, 2), bellek=False), "api")
    ekle(olc("aylik_rapor PDF", lambda: (lambda r: (len(r.content), r.headers["x-pvq-icerik-sha256"]))(_json(admin.get(f"{kok}/aylik-rapor/dosya", params={**prm, "fmt": "pdf"}))),
             min(tekrar, 1), bellek=False), "api")

    # ---- üye dağılımı ve üye belgeleri (6.4; sentetik DSG dönem kaydı)
    dkok = f"/v1/portfoyler/{k['dsg']}"
    ekle(olc("uye_dagilimi (toplu görünüm)", lambda: (lambda r: (len(r.content), _sade(r.json()["dagilim"])))(_json(editor.get(f"{dkok}/uye-dagilimi", params={"donem": k["onceki_ay"]}))),
             min(tekrar, 3)), "api")
    t0 = time.perf_counter(); SQL["n"] = 0
    u = admin.post(f"{dkok}/uye-belgeleri", json={"donem": k["onceki_ay"]})
    ekle({"olcum": "uye_belgeleri üretimi (taslak; tek çağrı)", "soguk_ms": round((time.perf_counter() - t0) * 1000.0, 1), "soguk_sql": SQL["n"], "n": 0, "hata_adedi": int(u.status_code != 200),
          "hata": None if u.status_code == 200 else f"HTTP {u.status_code}: {u.text[:160]}", "yanit_bayt": len(u.content)}, "api")
    if u.status_code == 200:
        ekle(olc("uye_belgeleri toplu indirme (taslaklar)", lambda: (lambda r: (len(r.content), None))(_json(admin2.get(f"{dkok}/uye-belgeleri/toplu", params={"donem": k["onceki_ay"]}))),
                 min(tekrar, 1), bellek=False), "api")

    # ---- toplu yükleme önizlemesi (6.5): N satır; önizleme YAZMAZ
    tampon = io.StringIO(); w = csv.writer(tampon)
    w.writerow(["kurulus", "portfoy", "katilimci", "santral", "uevcb", "ac_mw", "baslangic", "bitis_haric"])
    for i, ad in enumerate(k["plant"], 1):
        w.writerow(["K01", "P-OLCEK", f"K{i:04d}", f"S{i:04d}", f"U{i:04d}", f"{(500.0 + 25.0 * (i % 40)) / 1000.0:.3f}", "2027-02-01", "2027-04-01"])
    icerik = tampon.getvalue().encode("utf-8")

    def onizle():
        r = _json(editor.post(f"/v1/portfoyler/{k['toplayici']}/toplu-yukleme/onizle", files={"dosya": ("olcek.csv", icerik, "text/csv")}))
        j = r.json()
        return len(r.content), (j.get("durum"), (j.get("ozet") or {}).get("gecerli"), (j.get("ozet") or {}).get("hatali"), (j.get("ozet") or {}).get("satir"))
    ekle(olc("toplu_yukleme önizleme (N satır; yazmaz)", onizle, min(tekrar, 3), ozet=lambda d: {"durum": d[0], "gecerli": d[1], "hatali": d[2], "satir": d[3]}), "api")
    del pd
    return out


def portfoysuz_kontrol(bugun: date) -> list[dict]:
    """P6'nın tek santral ve portföysüz kuruluşa etkisi: aynı tek santral okuması P6 kapalı ve açık uygulamada (mevcut ürün ucu; P6 uçları bu yola dokunmaz)."""
    from pvquant.db import sistem_baglami
    from pvquant.services import p6_erisim_service as es
    from tests import p6_ortak as o
    with sistem_baglami() as s:
        k = o.kurulus_kur(s, f"{AD_ONEKI} portföysüz", {"admin1": "admin"})
        pid = o.santral_kur(s, k["tid"], "Tek GES", 1000.0, ac_kw=1000.0)
        o.veri_yaz_toplu(s, k["tid"], TOHUM, bugun - timedelta(days=GECMIS_GUN), bugun, bugun + timedelta(days=2))
    import pandas as pd
    b = pd.Timestamp(bugun - timedelta(days=30), tz="Europe/Istanbul").tz_convert("UTC").to_pydatetime(); e = pd.Timestamp(bugun, tz="Europe/Istanbul").tz_convert("UTC").to_pydatetime()
    out = []
    for etiket, deger in (("P6 kapalı", None), ("P6 açık", "1")):
        if deger is None:
            os.environ.pop("PVQ_P6", None)
        else:
            os.environ["PVQ_P6"] = deger
        s = olc(f"tek santral son yayın tahmini okuması — {etiket}", lambda: (None, len(es.son_yayin_tahmini(k["tid"], pid, b, e)[0])), 5)
        out.append({"santral": 1, "katman": "portföysüz kontrol", **s})
    os.environ["PVQ_P6"] = "1"
    o.temizle([k["tid"]])
    return out


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--cikti", required=True)
    p.add_argument("--olcek", default="1,10,50,100,250,500")
    p.add_argument("--tekrar", type=int, default=5)
    p.add_argument("--bugun", default=None)
    p.add_argument("--genel-bakis-azami", type=int, default=100)
    a = p.parse_args()
    if os.environ.get("PVQ_P6_OLCEK_SENTETIK_DB") != "1":
        print("DURDU: bu betik yalnız izole sentetik test veritabanında çalışır (PVQ_P6_OLCEK_SENTETIK_DB=1 gerekli).", file=sys.stderr)
        return 2
    os.environ["PVQ_P6"] = "1"
    from tests import p6_ortak as o
    # Varsayılan gün İKİ GÜN ÖNCESİDİR: «yarın»ın programı için tahminin yayımlanmış olması gerekir; bugünü esas alınca sonuç koşunun saatine bağlı kalıyordu
    # (sentetik yayın 13:00 TSİ; ondan önce koşulan ölçümde kurum dosyası adımı «üretilebilen birim yok» veriyordu). Geçmiş gün saatten bağımsızdır.
    bugun = date.fromisoformat(a.bugun) if a.bugun else date.today() - timedelta(days=2)
    cikti = Path(a.cikti); cikti.mkdir(parents=True, exist_ok=True)
    _sql_sayaci()
    satirlar: list[dict] = []; kurulum: list[dict] = []
    for n in [int(x) for x in a.olcek.split(",") if x.strip()]:
        t0 = time.perf_counter()
        try:
            k = kur(n, bugun)
        except Exception as e:  # noqa: BLE001
            kurulum.append({"santral": n, "durum": "KURULAMADI", "hata": f"{type(e).__name__}: {str(e)[:300]}"})
            print(f"[{n}] kurulamadı: {e}", flush=True)
            continue
        try:
            s = olcumler(k, bugun, a.tekrar, a.genel_bakis_azami)
            satirlar += s
            kurulum.append({"santral": n, "durum": "ok", "kurulum_sn": k["kurulum_sn"], **k["veri"], "olcum_sn": round(time.perf_counter() - t0 - k["kurulum_sn"], 1)})
            print(f"[{n}] kurulum {k['kurulum_sn']} sn, ölçüm {kurulum[-1]['olcum_sn']} sn, satır {len(s)}, hata {sum(x.get('hata_adedi') or 0 for x in s)}", flush=True)
        finally:
            o.temizle([k["tid"]])
        (cikti / "olcek_sonuclari.json").write_text(json.dumps({"tohum": TOHUM, "bugun": bugun.isoformat(), "gecmis_gun": GECMIS_GUN, "ileri_saat": 24, "kurulum": kurulum, "olcumler": satirlar},
                                                              ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    satirlar += portfoysuz_kontrol(bugun)
    alanlar = ["santral", "katman", "olcum", "soguk_ms", "soguk_sql", "n", "sicak_p50_ms", "sicak_p95_ms", "sicak_sql", "yanit_bayt", "tepe_bellek_mib", "sayisal_fark", "fark_alanlari", "hata_adedi", "hata",
               "ozet", "p95_notu", "not"]
    with (cikti / "olcek_sonuclari.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=alanlar, delimiter=";", extrasaction="ignore")
        w.writeheader()
        for s in satirlar:
            w.writerow({**s, "ozet": json.dumps(s.get("ozet"), ensure_ascii=False) if s.get("ozet") is not None else ""})
    (cikti / "olcek_sonuclari.json").write_text(json.dumps({"tohum": TOHUM, "bugun": bugun.isoformat(), "gecmis_gun": GECMIS_GUN, "ileri_saat": 24, "kurulum": kurulum, "olcumler": satirlar},
                                                          ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print(f"bitti: {len(satirlar)} ölçüm satırı; hata {sum(x.get('hata_adedi') or 0 for x in satirlar)}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
