"""v2.328 — vitrin başvuru hattı: "Karneni başlat" formu → tablo → panelde yönetici.

Kamuya açık uç olduğundan koruma katmanları: uçtaki hız sınırı (main.py'deki
limiter — giriş ucuyla aynı idiom), alan uzunluk tavanları ve bal küpü alanı
(dolduran bot sayılır, sessizce yutulur).

v2.334: e-posta katmanı bağlandı (posta_service) — başvurana teyit, sahibe
(PVQ_BILDIRIM_EPOSTA) bildirim gider. SMTP yapılandırılmamışsa ikisi de
sessizce atlanır ve başvuru ESKİSİ GİBİ yalnız panele düşer; teyit alanı
istemciye dürüstçe False döner (gönderilmemiş mektup "gönderildi" denmez).
"""
from __future__ import annotations

import os
import re

from sqlalchemy import text

from pvquant.db import sistem_baglami, tenant_baglami
from pvquant.services import posta_service, yetki_service

_EPOSTA = re.compile(r"^[^@\s]{1,64}@[^@\s]{1,190}\.[^@\s]{2,24}$")

# MKT01 (24.12.2026): vitrin formundaki rol seçenekleri — kod → görünen ad (arayüzdeki sözlükle aynı: web/src/features/vitrin/basvuruAlan.ts)
ROLLER = {"toplayici": "Toplayıcı", "dsg": "DSG", "santral_sahibi": "Santral sahibi"}
AZAMI_SANTRAL = 100_000   # akıl dışı santral adedi yok sayılır (kurulu güçteki 5 GW tavanıyla aynı yaklaşım)
# 30.12.2026: fiyatlandırma sayfasından taşınan seçim — kod → görünen ad (arayüzdeki sözlükle aynı: web/src/features/vitrin/paket.ts)
PAKETLER = {"izleme": "İzleme ve Tahmin", "program": "Program ve Uzlaştırma", "kurumsal": "Çoklu Santral ve Kurumsal",
            "pilot": "Pilot", "finansman": "Finansman ön değerlendirmesi"}
# sütuna yazılan kısa etiket: 120 karakterlik tavanda seçim kırpılmasın diye uzun ad değil bu yazılır
PAKET_KISA = {"izleme": "İzleme", "program": "Program", "kurumsal": "Kurumsal", "pilot": "Pilot", "finansman": "Finansman"}
SANTRAL_TURLERI = {"lisansli": "Lisanslı", "lisanssiz": "Lisanssız"}
BASVURU_KAYNAKLARI = ("vitrin", "fiyatlandirma")   # kamuya açık formun yazabildiği kaynaklar (yükseltme / Sanayi GES yalnız panelden)
SUTUN_TAVANI = 120


def secim_etiketi(paket: str | None = None, santral_turu: str | None = None, api_ihtiyaci: bool | None = None) -> str | None:
    """SAF. Seçimin sütuna yazılan kısa özeti: «Paket: Program + API · Lisanslı». Sözlükte olmayan değer metne sızmaz;
    seçim yoksa None. En uzun çıktı 33 karakterdir (sütun tavanının çok altında)."""
    bas = PAKET_KISA.get(paket or "")
    parca = [p for p in (f"Paket: {bas}" if bas else None, "API" if api_ihtiyaci else None) if p]
    govde = " + ".join(parca) if bas else ("Eklenti: API" if api_ihtiyaci else "")
    tur = SANTRAL_TURLERI.get(santral_turu or "")
    return " · ".join(p for p in (govde, tur) if p) or None


def kayit_adi(santral_adi: str | None, kurulus_adi: str | None = None, rol: str | None = None,
              santral_sayisi: int | None = None, *, paket: str | None = None, santral_turu: str | None = None,
              api_ihtiyaci: bool | None = None) -> str | None:
    """SAF (MKT01). Başvurunun `santral_adi` sütununa yazılacak metin. Şema değişmez (göç yok): kurumsal alanlar bu sütuna
    «Kuruluş · Santral · Rol · N santral» olarak işlenir (`talep_kaydet` ile aynı idiom; platform Başvurular'da aynen görünür).
    Yeni alanların hiçbiri yoksa çıktı eski davranışla birebir aynıdır (kırpılmış santral adı ya da None). 120 karakter tavanı sütunla aynı.
    30.12.2026: seçim (paket / API / santral türü) EN BAŞA yazılır ve hiç kırpılmaz; tavan aşılırsa önce serbest metin (santral adı,
    sonra kuruluş adı) kısalır, rol ve santral adedi korunur. Seçim yokken birleştirme ve kırpma eskisiyle aynıdır."""
    ad = (santral_adi or "").strip()[:SUTUN_TAVANI] or None
    kurulus = (kurulus_adi or "").strip()[:80] or None
    rol_adi = ROLLER.get(rol or "")
    adet = f"{santral_sayisi} santral" if santral_sayisi else None
    secim = secim_etiketi(paket, santral_turu, api_ihtiyaci)
    if secim is None:
        parca = [p for p in (kurulus, ad, rol_adi, adet) if p]
        return " · ".join(parca)[:SUTUN_TAVANI] or None
    ayrac = " · "
    sabit = [p for p in (secim, rol_adi, adet) if p]          # kırpılmayan parçalar
    serbest = [p for p in (kurulus, ad) if p]                 # kırpılabilen parçalar (kuruluş önce yazılır, santral adı önce kısalır)
    pay = SUTUN_TAVANI - len(ayrac.join(sabit)) - len(ayrac) * len(serbest)
    kisa: list[str] = []
    for p in serbest:                                         # kuruluş kalan payı önce alır, santral adına artan düşer
        k = p[:max(0, pay)]
        pay -= len(k)
        if k.strip():
            kisa.append(k.strip())
    return ayrac.join([secim, *kisa, *[p for p in (rol_adi, adet) if p]])[:SUTUN_TAVANI]


def kaydet(eposta: str, santral_adi: str | None, kurulu_guc_kwp: float | None,
           balkupu: str | None = None, *, kurulus_adi: str | None = None, rol: str | None = None,
           santral_sayisi: int | None = None, paket: str | None = None, santral_turu: str | None = None,
           api_ihtiyaci: bool | None = None, kaynak: str | None = None) -> dict:
    """dönen: {"tamam": bool, "neden": str|None}. Bot reddi de 'tamam' görünür —
    saldırgana sinyal verilmez; yalnız gerçek doğrulama hatası kullanıcıya söylenir.
    MKT01: `kurulus_adi`, `rol`, `santral_sayisi` isteğe bağlı (yalnız anahtar sözcükle); verilmezse davranış değişmez.
    30.12.2026: `paket`, `santral_turu`, `api_ihtiyaci`, `kaynak` isteğe bağlı ve kesin sözlükle doğrulanır (tanımsız değer 422,
    kayıt düşmez). Hiçbiri yoksa INSERT eskisiyle birebir aynıdır; `kaynak='fiyatlandirma'` yalnız o zaman sütuna yazılır."""
    if balkupu:                        # bal küpü dolduysa bot: sessizce yut
        return {"tamam": True}
    eposta = (eposta or "").strip().lower()[:255]
    if not _EPOSTA.match(eposta):
        return {"tamam": False, "neden": "Geçerli bir e-posta girin."}
    rol = (rol or "").strip() or None
    if rol is not None and rol not in ROLLER:
        return {"tamam": False, "neden": "Rol tanımsız."}
    paket = (paket or "").strip() or None
    if paket is not None and paket not in PAKETLER:
        return {"tamam": False, "neden": "Paket tanımsız."}
    santral_turu = (santral_turu or "").strip() or None
    if santral_turu is not None and santral_turu not in SANTRAL_TURLERI:
        return {"tamam": False, "neden": "Santral türü tanımsız."}
    kaynak = (kaynak or "").strip() or "vitrin"
    if kaynak not in BASVURU_KAYNAKLARI:
        return {"tamam": False, "neden": "Kaynak tanımsız."}
    api = api_ihtiyaci is True
    secim = secim_etiketi(paket, santral_turu, api)
    adet = None
    if santral_sayisi is not None:
        try:
            adet = int(santral_sayisi)
            if not (0 < adet <= AZAMI_SANTRAL):
                adet = None
        except (TypeError, ValueError):
            adet = None
    kurulus = (kurulus_adi or "").strip()[:80] or None
    ad = kayit_adi(santral_adi, kurulus, rol, adet, paket=paket, santral_turu=santral_turu, api_ihtiyaci=api)
    kwp = None
    if kurulu_guc_kwp is not None:
        try:
            kwp = float(kurulu_guc_kwp)
            if not (0 < kwp < 5_000_000):
                kwp = None
        except (TypeError, ValueError):
            kwp = None
    with sistem_baglami() as s:
        if kaynak == "vitrin":                 # eski yol: sütun ve parametre kümesi değişmedi (kaynak sütunu varsayılanını alır)
            s.execute(text(
                "INSERT INTO vitrin_basvurulari (eposta, santral_adi, kurulu_guc_kwp) "
                "VALUES (:e, :a, :k)"), {"e": eposta, "a": ad, "k": kwp})
        else:                                  # fiyatlandırma sayfasından gelen başvuru: kaynak sütunu açıkça yazılır (sütun v2.609'dan beri var)
            s.execute(text(
                "INSERT INTO vitrin_basvurulari (eposta, santral_adi, kurulu_guc_kwp, kaynak) "
                "VALUES (:e, :a, :k, :s)"), {"e": eposta, "a": ad, "k": kwp, "s": kaynak})
    secim_satiri = (f"Paket: {PAKETLER[paket]}\n" if paket else "") + ("API erişimi: istendi\n" if api else "") \
        + (f"Santral türü: {SANTRAL_TURLERI[santral_turu]}\n" if santral_turu else "")
    santral = (santral_adi or "").strip()[:120] or None
    teyit = posta_service.gonder(
        eposta, "PVQuant — başvurunuz alındı",
        "Merhaba,\n\n"
        "PVQuant başvurunuz bize ulaştı. Başvurunuz değerlendirilip teklifimiz "
        "bu e-posta adresinize iletilecektir.\n\n"
        + (f"Kuruluş: {kurulus}\n" if kurulus else "")
        + (f"Rol: {ROLLER[rol]}\n" if rol else "")
        + (f"Santral: {santral}\n" if santral else "")
        + (f"Santral sayısı: {adet}\n" if adet else "")
        + (f"Kurulu güç: {kwp/1000:.1f} MW\n" if kwp else "")
        + secim_satiri
        + "\nBu iletiye yanıt vermenize gerek yoktur.\n\nPVQuant")
    sahip = os.environ.get("PVQ_BILDIRIM_EPOSTA")
    if sahip:
        posta_service.gonder(
            sahip, "[PVQuant] Yeni vitrin başvurusu" + (f" — {secim}" if secim else ""),
            f"E-posta: {eposta}\n"
            f"Santral: {ad or '—'}\n"
            + (f"Rol: {ROLLER[rol]}\n" if rol else "")
            + (f"Santral sayısı: {adet}\n" if adet else "")
            + secim_satiri
            + (f"Kaynak: {KAYNAK_ETIKET[kaynak]}\n" if kaynak != "vitrin" else "")
            + f"Kurulu güç (kWp): {kwp if kwp is not None else '—'}\n\n"
            "Ayrıntı: pvquant.com/yonetim → Başvurular")
    return {"tamam": True, "teyit": teyit}


TALEP_TURLERI = ("plan", "modul", "sanayi_ges", "diger")   # v2.609 (Faz 6 F6-D): müşteri paneli teklif / yükseltme talebi
TALEP_KAYNAK = {"plan": "yukseltme", "modul": "yukseltme", "sanayi_ges": "sanayi_ges", "diger": "yukseltme"}
KAYNAK_ETIKET = {"vitrin": "vitrin", "fiyatlandirma": "fiyatlandırma sayfası", "yukseltme": "yükseltme talebi", "sanayi_ges": "Sanayi GES talebi"}


def talep_kaydet(tenant_id, user_id, tur: str, hedef: str | None = None, mesaj: str | None = None) -> dict:
    """v2.609 (F6-D): kiracı yöneticisinin teklif / yükseltme talebi — aynı `vitrin_basvurulari` tablosuna (platform Başvurular'da görünür);
    e-posta kullanıcının kendi kayıtlı adresi (formdan alınmaz), santral_adi alanı «kuruluş · tür: hedef», kurulu güç kiracının etkin toplamı,
    kaynak `yukseltme` ya da `sanayi_ges` (00 §13/8–9). Mesaj denetim izinde (çağıran), tabloda kolon yok."""
    if tur not in TALEP_TURLERI:
        raise ValueError("talep türü: plan | modul | sanayi_ges | diger")
    hedef = (hedef or "").strip()[:64] or None
    if hedef and tur == "modul" and hedef not in yetki_service.MODULLER:          # F6-D öz incelemesi: hedef sözlükten (uç doğrudan çağrılabilir)
        raise ValueError("istenen özellik tanımsız")
    if hedef and tur == "plan":
        with sistem_baglami() as s:
            planlar = {r[0] for r in s.execute(text("SELECT ad FROM planlar"))}
        if hedef not in planlar:
            raise ValueError("istenen plan tanımsız")
    with tenant_baglami(tenant_id) as s:
        r = s.execute(text("SELECT u.email, t.name, (SELECT coalesce(sum(p.capacity_kwp), 0) FROM plants p WHERE p.tenant_id = t.id AND NOT p.archived) AS kwp "
                           "FROM users u JOIN tenants t ON t.id = u.tenant_id WHERE u.id = CAST(:u AS uuid) AND u.tenant_id = CAST(:t AS uuid)"),
                      {"u": str(user_id), "t": str(tenant_id)}).first()
    if r is None:
        raise LookupError("kullanıcı yok")
    etiket = {"plan": "plan", "modul": "modül", "sanayi_ges": "Sanayi GES", "diger": "talep"}[tur]
    santral_adi = f"{r.name} · {etiket}" + (f": {hedef}" if hedef else "")
    with sistem_baglami() as s:
        bid = s.execute(text("INSERT INTO vitrin_basvurulari(eposta, santral_adi, kurulu_guc_kwp, kaynak) VALUES (:e, :a, :k, :s) RETURNING id"),
                        {"e": r.email, "a": santral_adi[:120], "k": float(r.kwp) if r.kwp else None, "s": TALEP_KAYNAK[tur]}).scalar()
    return {"tamam": True, "id": str(bid), "kaynak": TALEP_KAYNAK[tur], "eposta": r.email}


def listele(n: int = 100) -> list[dict]:
    with sistem_baglami() as s:
        return [{"id": str(r.id), "eposta": r.eposta, "santral_adi": r.santral_adi,
                 "kurulu_guc_kwp": r.kurulu_guc_kwp, "okundu": r.okundu, "kaynak": r.kaynak, "kaynak_etiketi": KAYNAK_ETIKET.get(r.kaynak, r.kaynak),
                 "created_at": r.created_at.isoformat()} for r in s.execute(text(
            "SELECT id, eposta, santral_adi, kurulu_guc_kwp, okundu, kaynak, created_at "
            "FROM vitrin_basvurulari ORDER BY created_at DESC LIMIT :n"), {"n": min(int(n), 500)})]


def okundu_isaretle(basvuru_id: str) -> bool:
    with sistem_baglami() as s:
        r = s.execute(text(
            "UPDATE vitrin_basvurulari SET okundu = true WHERE id = :i"), {"i": basvuru_id})
        return r.rowcount > 0
