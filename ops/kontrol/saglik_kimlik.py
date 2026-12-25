#!/usr/bin/env python3
"""F2_03 (24.12.2026) — sağlık betiğinin (`saglik.sh`) commit kimliği denetimi. SAF çekirdek + iki küçük komut; ağ, veritabanı, yapay zekâ yok.

Sorun: `saglik.sh` sunucu kimliğini `git rev-parse --short HEAD` ile yazıyor, değerlendirme ise künyenin (X-PVQ-Yazilim; imaj kurulurken
`git describe --always`) bu kısaltmayla BİTMESİNİ arıyordu (`kunye.endswith("g" + sha)`). İki kısaltma farklı anda, farklı git ayarı ya da
depo büyüklüğüyle üretilir: uzunlukları ayrışırsa (ör. 7 ve 8 hane) AYNI commit için sağlık raporu FAIL veriyordu. Boş ya da bozuk kimlik de
«künye farklı» bulgusunun içinde kayboluyordu.

Çözüm (B01 disipliniyle aynı kural, `ci.sh` / `degerlendir.py` dosyalarına DOKUNMADAN):
  - sunucu kimliği TAM okunur (`git rev-parse HEAD`) ve ölçüme `sha_tam` olarak yazılır;
  - karşılaştırma burada yapılır: iki kimlik de 40 haneyse tam eşitlik, biri kısaysa ortak uzunlukta (en az 7 hane) önek eşitliği;
  - geçersiz ya da boş kimlik «farklı» sayılmaz: `kimlik_durum` ayrı bir değer alır ve rapora ayrı bir satır düşer;
  - `degerlendir.py` değişmediği için onun okuduğu `sha` ölçümü künyeyle AYNI uzunlukta yazılır: kimlikler aynı commit'i gösteriyorsa
    künyenin kendi kısaltması (koşul geçer), farklıysa HEAD'in aynı uzunluktaki kısaltması (koşul kalır, iki değer yan yana okunur),
    HEAD geçersizse boş (koşul kalır; rapordaki kimlik satırı nedenini söyler).

Komutlar:
  saglik_kimlik.py olc --head <ham> --olcum <dosya>   → ölçüm satırlarını (sha_tam, kimlik_durum, kunye_sha, sha) standart çıktıya yazar
  saglik_kimlik.py not --olcum <dosya>                → rapora eklenecek «Kimlik denetimi» satırını yazar
Dağıtım: bu dosya imajla değil `ops/kur.sh` ile gider (kontrol/*.py kopyalanır)."""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

_SHA = re.compile(r"^[0-9a-f]{7,40}$")
_KUNYE_SONU = re.compile(r"(?:^|-)g([0-9a-fA-F]{7,40})$")   # git describe: <etiket>-<n>-g<kısaltma>
ASGARI_HANE = 7

DURUM_METNI = {
    "esit": "sunucu HEAD ile künye aynı commit (iki kimlik de tam, birebir eşit)",
    "onek": "sunucu HEAD ile künye aynı commit (ortak uzunlukta önek eşit)",
    "farkli": "sunucu HEAD ile künye FARKLI commit",
    "head_gecersiz": "sunucu HEAD kimliği okunamadı ya da geçersiz; künye ile karşılaştırılamadı (bu bir sürüm farkı bulgusu değildir)",
    "kunye_gecersiz": "künyede commit kimliği yok ya da geçersiz; sunucu HEAD ile karşılaştırılamadı (bu bir sürüm farkı bulgusu değildir)",
    "kunye_yok": "künye okunamadı (site yanıt vermedi ya da başlık yok); kimlik karşılaştırılamadı",
}


def sha_temiz(v) -> str | None:
    """Commit kimliği: boşluklar atılır, küçük harfe çevrilir; 7–40 haneli onaltılık değilse None (boş, «HEAD», hata metni, 7 haneden kısa)."""
    s = str(v or "").strip().lower()
    return s if _SHA.match(s) else None


def kunye_sha(kunye) -> str | None:
    """Künyenin sonundaki commit kimliği (`…-g<kısaltma>`); yoksa ya da onaltılık değilse None. Etiketsiz künye (yalnız kısaltma) kimlik sayılmaz:
    değerlendirme künyede `g` önekini arar, o biçim zaten geçemez."""
    m = _KUNYE_SONU.search(str(kunye or "").strip())
    return m.group(1).lower() if m else None


def karar(head_ham, kunye) -> dict:
    """SAF. {"sha_tam", "kunye_sha", "kimlik_durum", "sha"} — `sha` değişmeyen değerlendirmenin künye koşuluna verilen değerdir (modül açıklaması)."""
    head = sha_temiz(head_ham)
    k = kunye_sha(kunye)
    kunye_var = bool(str(kunye or "").strip())
    if head is None:
        return {"sha_tam": "", "kunye_sha": k or "", "kimlik_durum": "head_gecersiz", "sha": ""}
    if k is None:
        return {"sha_tam": head, "kunye_sha": "", "kimlik_durum": "kunye_gecersiz" if kunye_var else "kunye_yok", "sha": head[:ASGARI_HANE]}
    n = min(len(head), len(k))
    if head[:n] == k[:n]:
        return {"sha_tam": head, "kunye_sha": k, "kimlik_durum": "esit" if len(head) == len(k) == 40 else "onek", "sha": k}
    return {"sha_tam": head, "kunye_sha": k, "kimlik_durum": "farkli", "sha": head[:len(k)]}


def _olcum(yol: str) -> dict[str, str]:
    d: dict[str, str] = {}
    p = Path(yol)
    if p.is_file():
        for satir in p.read_text(encoding="utf-8", errors="replace").splitlines():
            if "=" in satir:
                a, v = satir.split("=", 1)
                d[a.strip()] = v.strip()   # son değer geçerli (değerlendirme de son değeri okur)
    return d


def not_satiri(o: dict[str, str]) -> str:
    """Rapora eklenen tek satır: tam kimlik, künyedeki kimlik ve karşılaştırmanın sonucu. Kimlik sır değildir; başka ölçüm yazılmaz."""
    durum = o.get("kimlik_durum", "")
    return (f"Kimlik denetimi: {DURUM_METNI.get(durum, 'kimlik denetimi çalışmadı')}. "
            f"Sunucu HEAD: {o.get('sha_tam') or 'yok'}; künyedeki kimlik: {o.get('kunye_sha') or 'yok'}.")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="saglik.sh commit kimliği denetimi")
    alt = ap.add_subparsers(dest="komut", required=True)
    a = alt.add_parser("olc"); a.add_argument("--head", default=""); a.add_argument("--olcum", required=True)
    b = alt.add_parser("not"); b.add_argument("--olcum", required=True)
    p = ap.parse_args(argv)
    o = _olcum(p.olcum)
    if p.komut == "olc":
        k = karar(p.head, o.get("kunye", ""))
        for ad in ("sha_tam", "kunye_sha", "kimlik_durum", "sha"):
            print(f"{ad}={k[ad]}")
    else:
        print(not_satiri(o))
    return 0


if __name__ == "__main__":
    sys.exit(main())
