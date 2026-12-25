"""P6 V2 (22.12.2026) — portföy/toplayıcı paketi ayarları. Hepsi VARSAYILAN KAPALI; yalnız "1" açar (boş, "0", "true", "evet" kapalıdır).

PVQ_P6                    P6 uçları API'ye bağlanır (kapalıyken hiçbir P6 ucu yoktur; uç envanteri ve tek santral akışı tabandaki gibidir).
PVQ_P6_MODULLER           Virgüllü liste; boşsa bütün modüller. Bir modül ertelenecekse listeden çıkarılır (yama sökülmez).
PVQ_P6_KURULUSLAR_ARASI   Kuruluşlar arası erişim izni (6.8) — kapalıyken talep açılamaz, onaylı izinle bile başka kuruluşun verisi okunmaz.
PVQ_P6_SENTETIK_PROFIL    6.6 aday bildirim kuralları — yalnız sentetik test profilinde; kapalıyken tarama hiçbir bildirim üretmez.
PVQ_P6_WEBHOOK_TESLIM     6.7 gerçek HTTP taşıyıcı — kapalıyken kuyruk «taşıyıcı kapalı» diye işaretlenir, ağa istek çıkmaz.
"""
from __future__ import annotations

import os

P6 = "PVQ_P6"
MODUL_LISTESI = "PVQ_P6_MODULLER"
KURULUSLAR_ARASI = "PVQ_P6_KURULUSLAR_ARASI"
SENTETIK_PROFIL = "PVQ_P6_SENTETIK_PROFIL"
WEBHOOK_TESLIM = "PVQ_P6_WEBHOOK_TESLIM"
MODULLER = ("erisim", "toplu", "risk", "program", "belge", "rapor", "dagilim", "bildirim", "webhook", "olcek")
MODUL_AD = {"erisim": "Erişim izinleri", "toplu": "Toplu yükleme", "risk": "Dönem riski", "program": "Portföy KGÜP ve EAK", "belge": "Uzlaştırma belgesi",
            "rapor": "Portföy aylık raporu", "dagilim": "Üye dağılım belgeleri", "bildirim": "Portföy bildirimleri", "webhook": "Portföy webhook", "olcek": "Ölçek ve önbellek"}


def acik(ad: str) -> bool:
    return os.environ.get(ad, "") == "1"


def p6_acik() -> bool:
    return acik(P6)


def kuruluslar_arasi_acik() -> bool:
    return acik(KURULUSLAR_ARASI)


def sentetik_profil_acik() -> bool:
    return acik(SENTETIK_PROFIL)


def webhook_teslim_acik() -> bool:
    return acik(WEBHOOK_TESLIM)


def moduller() -> tuple[str, ...]:
    """Etkin modüller (sıra sabit). Bilinmeyen ad yok sayılır; liste boşsa hepsi."""
    ham = os.environ.get(MODUL_LISTESI, "").strip()
    if not ham:
        return MODULLER
    istenen = {x.strip() for x in ham.split(",") if x.strip()}
    return tuple(m for m in MODULLER if m in istenen)


def durum() -> dict:
    return {"p6": p6_acik(), "moduller": [{"kod": m, "ad": MODUL_AD[m]} for m in moduller()], "kuruluslar_arasi": kuruluslar_arasi_acik(),
            "sentetik_profil": sentetik_profil_acik(), "webhook_teslim": webhook_teslim_acik()}
