#!/usr/bin/env python3
"""PVQuant Operasyon Ajanı — deterministik değerlendirme çekirdeği (F1, 09.12.2026). Yalnız stdlib (sunucu Python 3.10).

Girdi: `anahtar=deger` satırlı ölçüm dosyası (betikler yazar; aynı anahtar birden çok kez olabilir, örn. konteyner).
Çıktı: bulgu JSON (kontrol, hukum PASS|FAIL|BULGU|BILGI, deger, beklenen, zaman), Markdown rapor ve stdout'a karar JSON'u.
Sağlık kipinde ayrıca tekilleme/ardışıklık durumu (durum/saglik.durum.json) yönetilir. Sır değeri hiçbir yere yazılmaz:
ölçüm değerleri sanitize edilir (anahtar/DSN/e-posta desenleri). Yapay zekâ yok.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

REDAKSIYON = [
    (re.compile(r"sk-ant-[A-Za-z0-9_-]+"), "<anahtar>"),
    (re.compile(r"(?:https?|postgres(?:ql)?(?:\+psycopg)?)://[^\s\"']+"), "<url>"),
    (re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"), "<eposta>"),
]
ESIK_VARSAYILAN = {
    "BEKLENEN_ALEMBIC": "v2682_meteo_deneyleri", "GOLGE_SART": "1", "POLITIKA_ASGARI": "50",
    "NABIZ_ESIK_DK": "20", "DISK_ESIK": "85", "SERT_GUN": "14", "ARDISIK": "2", "TEKILLEME_SAAT": "6",
    "HATA_ESIK_D5": "0",
}


def sanitize(s: str) -> str:
    for r, y in REDAKSIYON:
        s = r.sub(y, s)
    return s


def olcum_oku(yol: str) -> dict[str, list[str]]:
    d: dict[str, list[str]] = {}
    for satir in Path(yol).read_text(encoding="utf-8", errors="replace").splitlines():
        if "=" not in satir:
            continue
        k, v = satir.split("=", 1)
        d.setdefault(k.strip(), []).append(sanitize(v.strip()))
    return d


def tek(o: dict, k: str, vars_: str = "") -> str:
    v = o.get(k)
    return v[-1] if v else vars_


def sayi(o: dict, k: str):
    try:
        return int(float(tek(o, k)))
    except ValueError:
        return None


def esik(ad: str) -> str:
    return os.environ.get(ad, ESIK_VARSAYILAN[ad])


class Bulgular:
    def __init__(self, zaman: str):
        self.z = zaman
        self.l: list[dict] = []

    def ekle(self, kontrol: str, hukum: str, deger, beklenen=""):
        self.l.append({"kontrol": kontrol, "hukum": hukum, "deger": str(deger), "beklenen": str(beklenen), "zaman": self.z})

    def kosul(self, kontrol: str, ok: bool, deger, beklenen, zayif: bool = False):
        self.ekle(kontrol, "PASS" if ok else ("BULGU" if zayif else "FAIL"), deger, beklenen)

    @property
    def hukum(self) -> str:
        h = {b["hukum"] for b in self.l}
        return "FAIL" if "FAIL" in h else ("BULGU" if "BULGU" in h else "PASS")


def ortak_kontroller(o: dict, b: Bulgular, hata_esik: int | None) -> None:
    sha = tek(o, "sha")
    b.kosul("https", tek(o, "http_kod") == "200", tek(o, "http_kod", "yok"), "200")
    kunye = tek(o, "kunye")
    b.kosul("kunye", bool(sha) and kunye.endswith("g" + sha), kunye or "yok", f"…g{sha}")
    kont = o.get("konteyner", [])
    durum = {}
    for satir in kont:
        p = satir.split()
        if p:
            durum[p[0]] = (p[1] if len(p) > 1 else "", p[2] if len(p) > 2 else "")
    for s in ("db", "api", "worker", "web", "caddy"):
        st, h = durum.get(s, ("yok", ""))
        ok = st == "running" and (h in ("", "healthy"))
        b.kosul(f"konteyner_{s}", ok, f"{st} {h}".strip(), "running (healthy)")
    nab = sayi(o, "sql.nabiz_yas_dk")
    b.kosul("worker_nabzi_dk", nab is not None and nab <= int(esik("NABIZ_ESIK_DK")), nab if nab is not None else "yok", f"≤ {esik('NABIZ_ESIK_DK')}")
    if "sql_hata" in o:
        b.ekle("sql", "FAIL", tek(o, "sql_hata"), "psql çalışır")
    if hata_esik is not None:
        for s in ("api", "worker"):
            n = sayi(o, f"hata_{s}")
            b.kosul(f"gunluk_hata_{s}", n is not None and n <= hata_esik, n if n is not None else "yok", f"≤ {hata_esik}", zayif=True)


def d5_degerlendir(o: dict, b: Bulgular) -> None:
    ortak_kontroller(o, b, int(esik("HATA_ESIK_D5")))
    b.kosul("alembic", tek(o, "sql.alembic") == esik("BEKLENEN_ALEMBIC"), tek(o, "sql.alembic", "yok"), esik("BEKLENEN_ALEMBIC"))
    yk = sayi(o, "sql.yayin_kosu")
    b.kosul("yayin_kosusu", (yk or 0) > 0, yk if yk is not None else "yok", "> 0 (02:00 UTC koşusu)")
    b.kosul("yayin_kunye_eski", sayi(o, "sql.yayin_kunye_eski") == 0, tek(o, "sql.yayin_kunye_eski", "yok"), "0")
    b.kosul("yayin_mode_c", sayi(o, "sql.yayin_c") == 0, tek(o, "sql.yayin_c", "yok"), "0")
    b.kosul("musteri_c_toplam", sayi(o, "sql.musteri_c_toplam") == 0, tek(o, "sql.musteri_c_toplam", "yok"), "0")
    b.kosul("artefaktli_musteri", sayi(o, "sql.artefaktli_musteri") == 0, tek(o, "sql.artefaktli_musteri", "yok"), "0")
    b.kosul("mod_c_aktivasyon", sayi(o, "sql.aktivasyon") == 0, tek(o, "sql.aktivasyon", "yok"), "0")
    b.ekle("aktif_sampiyon", "BILGI", tek(o, "sql.aktif_sampiyon", "yok"), "değişim izlenir")
    pol = sayi(o, "sql.politika")
    b.kosul("politika_sayisi", pol is not None and pol >= int(esik("POLITIKA_ASGARI")), pol if pol is not None else "yok", f"≥ {esik('POLITIKA_ASGARI')}")
    b.ekle("kosu_toplam", "BILGI", tek(o, "sql.kosu_toplam", "yok"), "artmalı")
    for s in ("api", "worker"):
        b.kosul(f"env_{s}_musteri_kapali", tek(o, f"env_{s}_PVQUANT_MOD_C_MUSTERI") == "kapali", tek(o, f"env_{s}_PVQUANT_MOD_C_MUSTERI", "yok"), "kapali")
        b.kosul(f"env_{s}_golge_acik", tek(o, f"env_{s}_PVQUANT_GOLGE_ETKIN") == "acik", tek(o, f"env_{s}_PVQUANT_GOLGE_ETKIN", "yok"), "acik", zayif=True)
        for k in ("PVQUANT_CAMS_EMAIL", "PVQ_SENTRY_DSN", "PVQUANT_CDS_KEY"):
            n = sayi(o, f"sir_{s}_{k}")
            b.kosul(f"sir_{s}_{k}_tanimli", (n or 0) > 1, f"{n if n is not None else 0} karakter", "> 1 (değer yazılmaz)", zayif=True)
    if esik("GOLGE_SART") == "1":
        b.kosul("golge_santral_yayin", (sayi(o, "sql.santral_yayin") or 0) > 0, tek(o, "sql.santral_yayin", "yok"), "> 0")
        b.kosul("golge_job", (sayi(o, "sql.golge_job") or 0) > 0, tek(o, "sql.golge_job", "yok"), "> 0 (golge_tahmin)")
        b.kosul("golge_ab", sayi(o, "sql.golge_ab") == 2, tek(o, "sql.golge_ab", "yok"), "2 (A ve B)")
        gc = sayi(o, "sql.golge_c") or 0
        b.kosul("golge_c", gc > 0, gc if gc else f"0 (sebep: {tek(o, 'sql.golge_c_sebep', '?')})", "> 0 (yoksa BULGU, FAIL değil)", zayif=True)
        b.ekle("golge_ilk_kosu", "BILGI", tek(o, "sql.golge_ilk", "henüz yok"), "30 g penceresi başlangıcı")


def saglik_degerlendir(o: dict, b: Bulgular) -> None:
    ortak_kontroller(o, b, 0)
    disk = sayi(o, "disk_yuzde")
    b.kosul("disk", disk is not None and disk < int(esik("DISK_ESIK")), f"%{disk}" if disk is not None else "yok", f"< %{esik('DISK_ESIK')}")
    sg = sayi(o, "sert_gun")
    b.kosul("sertifika_gun", sg is not None and sg >= int(esik("SERT_GUN")), sg if sg is not None else "yok", f"≥ {esik('SERT_GUN')}")


def rapor_md(baslik: str, b: Bulgular, o: dict) -> str:
    s = [f"# {baslik} — {b.hukum}", "", f"Zaman: {b.z} · sunucu HEAD: {tek(o, 'sha', '?')} · dal: {tek(o, 'dal', '-')}", "",
         "| Kontrol | Hüküm | Değer | Beklenen |", "|---|---|---|---|"]
    sira = {"FAIL": 0, "BULGU": 1, "PASS": 2, "BILGI": 3}
    for x in sorted(b.l, key=lambda r: sira[r["hukum"]]):
        s.append(f"| {x['kontrol']} | {x['hukum']} | {x['deger']} | {x['beklenen']} |")
    s += ["", "Salt-okunur kontrol; hiçbir düzeltme yapılmadı. FAIL'de yalnız dur ve raporla (geri dönüş ayrı yetki).", ""]
    return sanitize("\n".join(s))


def saglik_karar(b: Bulgular, durum_yolu: Path, simdi: datetime) -> dict:
    """Tekilleme: ARDISIK ardışık FAIL → gönder; sonra TEKILLEME_SAAT'te bir; düzelmede tek mektup."""
    d = json.loads(durum_yolu.read_text()) if durum_yolu.exists() else {"ardisik": 0, "son_gonderim": None, "bildirildi": False}
    hukum = b.hukum
    gonder, konu = False, ""
    fails = [x["kontrol"] for x in b.l if x["hukum"] == "FAIL"]
    if hukum == "FAIL":
        d["ardisik"] = int(d.get("ardisik", 0)) + 1
        son = datetime.fromisoformat(d["son_gonderim"]) if d.get("son_gonderim") else None
        if d["ardisik"] >= int(esik("ARDISIK")) and (son is None or simdi - son >= timedelta(hours=float(esik("TEKILLEME_SAAT")))):
            gonder, konu = True, f"[PVQuant KRİTİK] sağlık FAIL: {', '.join(fails)[:120]}"
            d["son_gonderim"], d["bildirildi"] = simdi.isoformat(), True
    else:
        if d.get("bildirildi"):
            gonder, konu = True, "[PVQuant OPS] sağlık düzeldi"
        d.update({"ardisik": 0, "son_gonderim": None, "bildirildi": False})
    d["son_hukum"], d["son_zaman"] = hukum, simdi.isoformat()
    durum_yolu.parent.mkdir(parents=True, exist_ok=True)
    durum_yolu.write_text(json.dumps(d, ensure_ascii=False))
    return {"gonder": gonder, "hukum": hukum, "konu": konu, "ardisik": d["ardisik"], "fails": fails}


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("kip", choices=["d5", "saglik"])
    p.add_argument("--olcum", required=True)
    p.add_argument("--bulgu", required=True, help="JSON (d5) ya da JSONL eki (saglik)")
    p.add_argument("--rapor", required=True)
    p.add_argument("--durum", required=True, help="durum dizini (saglik tekilleme)")
    p.add_argument("--simdi", help="ISO zaman (test); varsayılan now UTC")
    a = p.parse_args()
    simdi = datetime.fromisoformat(a.simdi) if a.simdi else datetime.now(timezone.utc)
    if simdi.tzinfo is None:
        simdi = simdi.replace(tzinfo=timezone.utc)
    o = olcum_oku(a.olcum)
    b = Bulgular(simdi.isoformat(timespec="seconds"))
    Path(a.rapor).parent.mkdir(parents=True, exist_ok=True)
    Path(a.bulgu).parent.mkdir(parents=True, exist_ok=True)
    if a.kip == "d5":
        d5_degerlendir(o, b)
        Path(a.bulgu).write_text(json.dumps({"hukum": b.hukum, "bulgular": b.l}, ensure_ascii=False, indent=1))
        Path(a.rapor).write_text(rapor_md("PVQuant OPS D5", b, o))
        karar = {"hukum": b.hukum, "fails": [x["kontrol"] for x in b.l if x["hukum"] == "FAIL"]}
    else:
        saglik_degerlendir(o, b)
        with Path(a.bulgu).open("a") as f:
            f.write(json.dumps({"hukum": b.hukum, "zaman": b.z, "fails": [x["kontrol"] for x in b.l if x["hukum"] != "PASS"]}, ensure_ascii=False) + "\n")
        Path(a.rapor).write_text(rapor_md("PVQuant OPS sağlık", b, o))
        karar = saglik_karar(b, Path(a.durum) / "saglik.durum.json", simdi)
    print(json.dumps(karar, ensure_ascii=False))
    return 0 if b.hukum != "FAIL" else 1


if __name__ == "__main__":
    sys.exit(main())
