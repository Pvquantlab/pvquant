#!/usr/bin/env python3
"""PVQuant Operasyon Ajanı — F4 dağıtım yürütücüsünün DETERMİNİSTİK kapıları (stdlib; sunucu Python 3.10).

Girdi: insan yazımı tek kullanımlık onay dosyası (JSON), betiğin topladığı ölçümler (`anahtar=deger`), GitHub REST
yanıtları (JSON dosyaları), sicil (JSONL). Çıktı: kapı listesi (PASS/DUR/BILGI) ve karar DEVAM|DUR. Yapay zekâ girdisi
YOKTUR; model çıktısı bu modülü hiçbir yoldan besleyemez. Belirsiz her durum DUR'dur.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

TSI = ZoneInfo("Europe/Istanbul")
SHA40 = re.compile(r"^[0-9a-f]{40}$")
SHA7 = re.compile(r"^[0-9a-f]{7,40}$")
IMAJLAR = {"api", "worker", "web"}
ZORUNLU = ("onay_id", "pr", "sha", "dal", "imajlar", "goc", "beklenen_canli_sha", "pencere_bas", "pencere_bit", "geri_donus_izni", "yetki_metni")


class Kapilar:
    def __init__(self):
        self.l: list[dict] = []

    def ekle(self, ad: str, ok: bool | None, deger, beklenen=""):
        self.l.append({"kapi": ad, "hukum": "BILGI" if ok is None else ("PASS" if ok else "DUR"), "deger": str(deger), "beklenen": str(beklenen)})
        return bool(ok)

    @property
    def karar(self) -> str:
        return "DUR" if any(k["hukum"] == "DUR" for k in self.l) else "DEVAM"

    def dur_sebepleri(self) -> list[str]:
        return [k["kapi"] for k in self.l if k["hukum"] == "DUR"]


def olcum_oku(yol: str | None) -> dict[str, list[str]]:
    d: dict[str, list[str]] = {}
    if yol and Path(yol).is_file():
        for satir in Path(yol).read_text(encoding="utf-8", errors="replace").splitlines():
            if "=" in satir:
                k, v = satir.split("=", 1)
                d.setdefault(k.strip(), []).append(v.strip())
    return d


def tek(o: dict, k: str, vars_: str = "") -> str:
    v = o.get(k)
    return v[-1] if v else vars_


def sayi(o: dict, k: str):
    try:
        return int(float(tek(o, k)))
    except ValueError:
        return None


def zaman(iso: str) -> datetime | None:
    try:
        d = datetime.fromisoformat(iso.replace("Z", "+00:00"))
        return d if d.tzinfo else None   # saat dilimsiz onay = belirsiz = geçersiz
    except (ValueError, AttributeError):
        return None


def onay_oku(yol: Path) -> tuple[dict | None, str]:
    try:
        d = json.loads(yol.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        return None, f"okunamadı: {type(e).__name__}"
    if not isinstance(d, dict):
        return None, "nesne değil"
    eksik = [k for k in ZORUNLU if k not in d]
    return (d, "") if not eksik else (None, "eksik alan: " + ",".join(eksik))


def korunan_saatte(simdi_tsi: datetime, araliklar: str) -> str | None:
    """'03:00-08:30,12:00-12:30' → içindeyse eşleşen aralık, değilse None. Gece yarısını aşan aralık desteklenir."""
    hm = simdi_tsi.hour * 60 + simdi_tsi.minute
    for a in [x.strip() for x in araliklar.split(",") if x.strip()]:
        b, s = a.split("-")
        bb = int(b[:2]) * 60 + int(b[3:5])
        ss = int(s[:2]) * 60 + int(s[3:5])
        if (bb <= hm <= ss) if bb <= ss else (hm >= bb or hm <= ss):
            return a
    return None


def sicil_oku(yol: Path) -> list[dict]:
    if not yol.is_file():
        return []
    return [json.loads(x) for x in yol.read_text().splitlines() if x.strip()]


def on_kapilar(onay: dict, o: dict, gh: dict, sicil: list[dict], simdi: datetime, conf: dict, kuru: bool) -> Kapilar:
    k = Kapilar()
    # 1. onay biçimi ve kapsamı
    k.ekle("onay_id", isinstance(onay.get("onay_id"), str) and len(onay["onay_id"]) >= 8, onay.get("onay_id"), "≥ 8 karakter, benzersiz")
    sha = str(onay.get("sha", ""))
    k.ekle("onay_sha40", bool(SHA40.match(sha)), sha[:12] + "…" if sha else "yok", "40 hex")
    k.ekle("onay_pr", isinstance(onay.get("pr"), int) and onay["pr"] > 0, onay.get("pr"), "PR numarası")
    imajlar = str(onay.get("imajlar", "")).split()
    k.ekle("onay_imajlar", bool(imajlar) and set(imajlar) <= IMAJLAR, " ".join(imajlar) or "yok", "api/worker/web alt kümesi")
    k.ekle("onay_goc_yok", onay.get("goc") is False, onay.get("goc"), "false (göçlü dağıtım F4 kapsamı DIŞI; insan yürütür)")
    k.ekle("onay_yetki_metni", isinstance(onay.get("yetki_metni"), str) and len(onay["yetki_metni"]) >= 20, len(str(onay.get("yetki_metni", ""))), "≥ 20 karakter (insan yazımı)")
    k.ekle("onay_geri_donus_alani", isinstance(onay.get("geri_donus_izni"), bool), onay.get("geri_donus_izni"), "true/false")
    k.ekle("onay_dal", onay.get("dal") == conf.get("YAYIN_DALI", "faz2-bagimsiz-yayin"), onay.get("dal"), conf.get("YAYIN_DALI", "faz2-bagimsiz-yayin"))
    # 2. tek kullanım / yeniden oynatma
    kullanilan = {s.get("onay_id") for s in sicil if s.get("durum") in ("basarili", "basarisiz", "geri_donuldu", "tuketildi")}
    k.ekle("onay_tek_kullanim", onay.get("onay_id") not in kullanilan, "kullanılmış" if onay.get("onay_id") in kullanilan else "yeni", "sicilde yok")
    dagitilmis = {s.get("sha") for s in sicil if s.get("durum") in ("basarili",)}
    k.ekle("sha_daha_once_dagitilmadi", sha not in dagitilmis, "dağıtılmış" if sha in dagitilmis else "yeni", "sicilde başarılı yok")
    # 3. pencere ve korunan saatler
    bas, bit = zaman(str(onay.get("pencere_bas"))), zaman(str(onay.get("pencere_bit")))
    azami = float(conf.get("DAGITIM_PENCERE_AZAMI_SAAT", "6"))
    k.ekle("pencere_bicimi", bas is not None and bit is not None and bit > bas and (bit - bas) <= timedelta(hours=azami), f"{onay.get('pencere_bas')} → {onay.get('pencere_bit')}", f"saat dilimli ISO, ≤ {azami:g} sa")
    if bas and bit:
        k.ekle("pencere_icinde", bas <= simdi <= bit, simdi.astimezone(TSI).strftime("%d.%m %H:%M TSİ"), "pencere içinde" if simdi <= bit else "SÜRESİ GEÇTİ")
    kor = korunan_saatte(simdi.astimezone(TSI), conf.get("KORUNAN_SAATLER", "03:00-08:30"))
    k.ekle("korunan_saat_disi", kor is None, kor or simdi.astimezone(TSI).strftime("%H:%M"), f"dışında: {conf.get('KORUNAN_SAATLER', '03:00-08:30')} TSİ")
    # 4. sunucu durumu
    sunucu = tek(o, "sunucu_sha")
    bek = str(onay.get("beklenen_canli_sha", ""))
    k.ekle("sunucu_beklenen_surum", bool(SHA7.match(bek)) and bool(sunucu) and sunucu.startswith(bek), sunucu[:7] or "yok", bek[:7])
    k.ekle("sunucu_dal", tek(o, "sunucu_dal") == onay.get("dal"), tek(o, "sunucu_dal", "yok"), onay.get("dal"))
    k.ekle("sunucu_sha_onay_farkli", bool(sunucu) and sunucu != sha, "farklı" if sunucu != sha else "AYNI (zaten dağıtılmış?)", "onay SHA ≠ canlı")
    kun = tek(o, "kunye")
    k.ekle("kunye_sunucu_uyumlu", bool(sunucu) and kun.endswith("g" + sunucu[:7]), kun or "yok", f"…g{sunucu[:7]}")
    k.ekle("https_200", tek(o, "http_kod") == "200", tek(o, "http_kod", "yok"), "200")
    kosan = sayi(o, "kosan_is")
    k.ekle("kosan_is_yok", kosan == 0, kosan if kosan is not None else "ölçüm yok", "0 (jobs_log başlamış-bitmemiş)")
    nab = sayi(o, "nabiz_yas_dk")
    k.ekle("worker_nabzi", nab is not None and nab <= int(conf.get("NABIZ_ESIK_DK", "20")), nab if nab is not None else "yok", f"≤ {conf.get('NABIZ_ESIK_DK', '20')} dk")
    k.ekle("son_saglik_pass", tek(o, "son_saglik") == "PASS", tek(o, "son_saglik", "yok"), "PASS")
    goc = sayi(o, "goc_dosya")
    k.ekle("goc_dosyasi_yok", goc == 0, goc if goc is not None else "ölçüm yok (git fetch/diff başarısız)", "0 (alembic/versions değişmemiş)")
    disk = sayi(o, "disk_bos_gb")
    k.ekle("disk_yeterli", disk is not None and disk >= int(conf.get("DISK_ASGARI_GB", "5")), f"{disk} GB" if disk is not None else "yok", f"≥ {conf.get('DISK_ASGARI_GB', '5')} GB")
    # 5. GitHub: CI yeşil, yayın dalı = SHA, koşan dağıtım yok
    cr = gh.get("checkruns") or {}
    son: dict[str, str] = {}
    for c in sorted(cr.get("check_runs", []), key=lambda x: x.get("completed_at") or x.get("started_at") or ""):
        if c.get("name") in ("test", "web"):
            son[c["name"]] = c.get("conclusion") or c.get("status") or "?"
    k.ekle("ci_test_web_yesil", son.get("test") == "success" and son.get("web") == "success", ",".join(f"{a}={b}" for a, b in sorted(son.items())) or "koşu yok", "test=success,web=success")
    dal = gh.get("dal") or {}
    dal_sha = ((dal.get("commit") or {}).get("sha")) or ""
    k.ekle("yayin_dali_sha_esit", dal_sha == sha, dal_sha[:7] or "yok", sha[:7] + " (insan FF etmiş olmalı)")
    runs = (gh.get("runs") or {}).get("workflow_runs", [])
    kosan_dagitim = [r for r in runs if str(r.get("name", "")).lower().startswith(("dağıtım", "dagitim")) and r.get("status") in ("queued", "in_progress", "waiting", "pending")]
    k.ekle("dagitim_kosmuyor", not kosan_dagitim, ", ".join(str(r.get("id")) for r in kosan_dagitim) or "yok", "koşan Dağıtım yok")
    # 6. yürütme için jeton (kuru koşuda yalnız BILGI)
    jeton = tek(o, "dispatch_jeton")   # "izin|uzunluk"
    izin, uzun = [*jeton.split("|"), "", ""][:2] if jeton else ("", "")
    jeton_ok = izin in ("600", "400") and uzun.isdigit() and int(uzun) > 20
    k.ekle("dispatch_jetonu", None if kuru else jeton_ok, f"izin {izin or '-'} / {uzun or 0} karakter" if jeton else "yok", "600, > 20 karakter (yalnız root; değer yazılmaz)")
    k.ekle("kip", None, "KURU PROVA (hiçbir eylem yok)" if kuru else "GERÇEK YÜRÜTME", "DAGITIM_KURU")
    return k


def yedek_kapilari(o: dict, conf: dict) -> Kapilar:
    k = Kapilar()
    bayt = sayi(o, "yedek_bayt")
    k.ekle("yedek_boyut", bayt is not None and bayt >= int(conf.get("YEDEK_ASGARI_MB", "1")) * 1_000_000, f"{(bayt or 0) / 1e6:.1f} MB", f"≥ {conf.get('YEDEK_ASGARI_MB', '1')} MB")
    k.ekle("yedek_sha256", tek(o, "yedek_sha256_ok") == "1", tek(o, "yedek_sha256_ok", "yok"), "1 (sha256sum -c)")
    tablo = sayi(o, "yedek_tablo")
    k.ekle("yedek_pg_restore_liste", tablo is not None and tablo >= int(conf.get("YEDEK_TABLO_ASGARI", "90")), tablo if tablo is not None else "yok", f"≥ {conf.get('YEDEK_TABLO_ASGARI', '90')} TABLE DATA")
    etik = {x.split("|")[0]: x.split("|")[1] for x in o.get("etiket", []) if "|" in x}
    k.ekle("geri_donus_etiketleri", all(etik.get(s) == "1" for s in ("api", "worker", "web")), ",".join(f"{a}={b}" for a, b in sorted(etik.items())) or "yok", "api/worker/web :canli-<önceki> mevcut")
    return k


def d4_kapilari(o: dict, sha: str, conf: dict) -> Kapilar:
    k = Kapilar()
    k.ekle("d4_head", tek(o, "sunucu_sha") == sha, tek(o, "sunucu_sha", "yok")[:7], sha[:7])
    k.ekle("d4_kunye", tek(o, "kunye").endswith("g" + sha[:7]), tek(o, "kunye", "yok"), f"…g{sha[:7]}")
    k.ekle("d4_https", tek(o, "http_kod") == "200", tek(o, "http_kod", "yok"), "200")
    durum = {}
    for satir in o.get("konteyner", []):
        p = satir.split()
        if p:
            durum[p[0]] = (p[1] if len(p) > 1 else "", p[2] if len(p) > 2 else "")
    for s in ("db", "api", "worker", "web", "caddy"):
        st, h = durum.get(s, ("yok", ""))
        k.ekle(f"d4_konteyner_{s}", st == "running" and h in ("", "healthy"), f"{st} {h}".strip(), "running (healthy)")
    for s in ("api", "worker"):
        n = sayi(o, f"hata_{s}")
        k.ekle(f"d4_hata_{s}", n == 0, n if n is not None else "yok", "0")
    k.ekle("d4_alembic", tek(o, "alembic") == conf.get("BEKLENEN_ALEMBIC", ""), tek(o, "alembic", "yok"), conf.get("BEKLENEN_ALEMBIC", ""))
    k.ekle("d4_musteri_kapali", tek(o, "musteri") == "kapali", tek(o, "musteri", "yok"), "kapali")
    return k


def onay_ozeti(onay: dict) -> str:
    return hashlib.sha256(json.dumps(onay, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]


def rapor_md(baslik: str, kap: Kapilar, onay: dict | None, ek: list[str] | None = None) -> str:
    s = [f"# {baslik} — {kap.karar}", ""]
    if onay:
        s += [f"Onay: `{onay.get('onay_id')}` · PR #{onay.get('pr')} · SHA `{str(onay.get('sha', ''))[:7]}` · imajlar {onay.get('imajlar')} · pencere {onay.get('pencere_bas')} → {onay.get('pencere_bit')} · geri dönüş izni {onay.get('geri_donus_izni')}", ""]
    s += ["| Kapı | Hüküm | Değer | Beklenen |", "|---|---|---|---|"]
    sira = {"DUR": 0, "PASS": 1, "BILGI": 2}
    s += [f"| {x['kapi']} | {x['hukum']} | {x['deger']} | {x['beklenen']} |" for x in sorted(kap.l, key=lambda r: sira[r["hukum"]])]
    s += [""] + (ek or []) + ["", "Deterministik kapılar; yapay zekâ girdisi yok. DUR'da hiçbir eylem yapılmaz.", ""]
    return "\n".join(s)


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("asama", choices=["on", "yedek", "d4"])
    p.add_argument("--onay", required=True)
    p.add_argument("--olcum")
    p.add_argument("--github-dizin", help="runs.json, checkruns.json, dal.json")
    p.add_argument("--sicil")
    p.add_argument("--conf", help="ops.env (KEY=VAL)")
    p.add_argument("--kuru", default="1")
    p.add_argument("--simdi")
    p.add_argument("--rapor")
    a = p.parse_args()
    conf = {}
    if a.conf and Path(a.conf).is_file():
        for satir in Path(a.conf).read_text().splitlines():
            if "=" in satir and not satir.lstrip().startswith("#"):
                kk, vv = satir.split("=", 1)
                conf[kk.strip()] = vv.strip()
    simdi = datetime.fromisoformat(a.simdi) if a.simdi else datetime.now(timezone.utc)
    if simdi.tzinfo is None:
        simdi = simdi.replace(tzinfo=timezone.utc)
    onay, hata = onay_oku(Path(a.onay))
    o = olcum_oku(a.olcum)
    if onay is None:
        kap = Kapilar()
        kap.ekle("onay_dosyasi", False, hata, "geçerli JSON, zorunlu alanlar")
    elif a.asama == "on":
        gh = {}
        if a.github_dizin:
            for ad in ("runs", "checkruns", "dal"):
                f = Path(a.github_dizin) / f"{ad}.json"
                try:
                    gh[ad] = json.loads(f.read_text()) if f.is_file() else None
                except json.JSONDecodeError:
                    gh[ad] = None
        kap = on_kapilar(onay, o, gh, sicil_oku(Path(a.sicil)) if a.sicil else [], simdi, conf, a.kuru == "1")
    elif a.asama == "yedek":
        kap = yedek_kapilari(o, conf)
    else:
        kap = d4_kapilari(o, str(onay.get("sha", "")), conf)
    if a.rapor:
        Path(a.rapor).write_text(rapor_md(f"PVQuant OPS dağıtım kapıları ({a.asama})", kap, onay))
    print(json.dumps({"karar": kap.karar, "dur": kap.dur_sebepleri(), "kapilar": kap.l, "onay_id": onay.get("onay_id") if onay else None, "sha": onay.get("sha") if onay else None, "ozet": onay_ozeti(onay) if onay else None}, ensure_ascii=False))
    return 0 if kap.karar == "DEVAM" else 1


if __name__ == "__main__":
    sys.exit(main())
