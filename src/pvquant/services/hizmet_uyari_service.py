"""v2.670 adayı (28.11.2026) — SERVİS HATASI UYARISI (işletme kanalı): jobs_log'daki başarısız işleri (status='error') saatlik tarar,
MEVCUT kanaldan (posta_service + PVQ_ALARM_TO) e-posta atar. Yeni bağımlılık/ücretli servis yok; Sentry DSN gerekmez.

Sözleşme:
- Tespit: son PENCERE_SAAT içinde `status='error'` işler (kendisi hariç). İmza = iş|santral|hata türü (detail'in ':' öncesi).
- Tekilleme: aynı imza TEKRAR_SAAT içinde yeniden gönderilmez; durum bu işin son jobs_log.sonuc_json'unda (yeni tablo/göç YOK).
- Düzelme: önceki koşuda aktif imza vardı, şimdi yok → tek «düzeldi» mektubu.
- Hata görünürlüğü: gönderim başarısızsa RuntimeError → iş 'error' (jobs_log / hizmet sağlığı / bu işin kendisi bir sonraki turda görünür);
  alıcı ya da SMTP yoksa durum 'atlandi' (sessiz başarı yanılsaması yok).
- Sır/müşteri verisi: gövdeye yalnız iş adı, santral kimliğinin ilk 8 hanesi, hata türü ve süzülmüş kısa metin girer; `://kullanıcı:parola@`
  kalıpları maskelenir; müşteri adı/e-postası yazılmaz.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re

from sqlalchemy import text

PENCERE_SAAT = 2
TEKRAR_SAAT = 6
KONU_ONEK = "[PVQuant uyarı]"
JOB_ADI = "hizmet_uyari"
_SIR = re.compile(r"://[^/\s@]+@")


def _suz(metin: str, n: int = 160) -> str:
    return _SIR.sub("://***@", str(metin or ""))[:n]


def imza(satir: dict) -> str:
    """İş|santral(8)|hata türü — tekilleme anahtarı."""
    det = str(satir.get("detail") or "")
    tur = det.split(":", 1)[0].strip()[:40] if det else "hata"
    pid = str(satir.get("plant_id") or "-")[:8]
    return f"{satir['job']}|{pid}|{tur}"


def izleme_sinyalleri(s, simdi: dt.datetime, pencere_saat: int = 26) -> list[dict]:
    """C4: son `mod_c_izleme` koşusunun (pencere içinde) yapılı uyarıları → aynı sinyal biçimi (imza hazır: mod_c_izleme|santral8|kod).
    Sonuç okunamaz / alan yoksa boş (sessiz değil: izleme işi kendi satırını yazar). Tekilleme `karar` içinde (TEKRAR_SAAT) — çift uyarı yok."""
    return _izleme_oku(s, simdi, pencere_saat) or []


def _izleme_oku(s, simdi: dt.datetime, pencere_saat: int = 26) -> list[dict] | None:
    """13.12 K-3: None = izleme sonucu BİLİNMİYOR (son satır `_logla_tek` istisna satırı → sonuc_json NULL, pencerede satır yok ya da okunamadı);
    [] = başarılı koşu, uyarı yok. Bilinmeyen durum «uyarılar çözüldü» sayılmaz (bkz. karar)."""
    try:
        r = s.execute(text("SELECT sonuc_json FROM jobs_log WHERE job = 'mod_c_izleme' AND started >= :s - (:h * interval '1 hour') "
                           "ORDER BY started DESC LIMIT 1"), {"s": simdi, "h": pencere_saat}).scalar()
    except Exception:
        return None
    if not r:
        return None
    try:
        d = r if isinstance(r, dict) else (json.loads(r) if isinstance(r, str) else None)
    except ValueError:
        return None
    if not isinstance(d, dict):
        return None
    out = []
    for u in (d.get("uyarilar") or []) if isinstance(d, dict) else []:
        if not isinstance(u, dict) or not u.get("imza") or u.get("seviye") == "bilgi":   # bilgi düzeyi e-posta üretmez (günlükte kalır)
            continue
        out.append({"imza": str(u["imza"]), "job": "mod_c_izleme", "tur": "izleme", "plant": str(u.get("plant") or "-")[:8], "zaman": u.get("zaman"),
                    "metin": _suz(f"[{u.get('seviye')}] {u.get('metin')}")})   # 12.12 D-1: «tur» — job adı ayırt etmez (izleme işinin kendi error satırı da mod_c_izleme)
    return out


def sinyaller(s, simdi: dt.datetime, pencere_saat: int = PENCERE_SAAT, durum: dict | None = None) -> list[dict]:
    """Son pencere içindeki başarısız işler (kendisi hariç); imza başına tek satır (en yeni). C4: + mod_c_izleme uyarıları (aynı tekilleme).
    `durum` verilirse `durum['izleme_bilinen']` yazılır (K-3)."""
    rows = s.execute(text(
        "SELECT job, plant_id, started, detail FROM jobs_log WHERE status = 'error' AND job <> :kendi "
        "AND started >= :s - (:h * interval '1 hour') ORDER BY started DESC"), {"kendi": JOB_ADI, "s": simdi, "h": pencere_saat}).mappings().all()
    out: dict[str, dict] = {}
    for r in rows:
        k = imza(r)
        if k not in out:
            out[k] = {"imza": k, "job": r["job"], "tur": "hata", "plant": str(r["plant_id"] or "-")[:8],
                      "zaman": r["started"].isoformat() if r["started"] else None, "metin": _suz(r["detail"])}
    izl = _izleme_oku(s, simdi)
    if durum is not None:
        durum["izleme_bilinen"] = izl is not None
    for g in izl or []:
        out.setdefault(g["imza"], g)
    return list(out.values())


def onceki_durum(s) -> dict:
    """Son DURUM TAŞIYAN koşu (12.12 D-2): `_logla_tek` istisnada sonuc_json=NULL yazar; o satır okunursa tekilleme sıfırlanır (imzalar erken
    yeniden gider, «düzeldi» mektubu kaybolur). NULL satırlar atlanır; 'atlandi' satırları aktif/gonderim taşıdığı için okunmaya devam eder."""
    r = s.execute(text("SELECT sonuc_json FROM jobs_log WHERE job = :j AND sonuc_json IS NOT NULL ORDER BY started DESC LIMIT 1"),
                  {"j": JOB_ADI}).scalar()
    if not r:
        return {"aktif": [], "gonderim": {}}
    d = r if isinstance(r, dict) else json.loads(r)
    out = {"aktif": list(d.get("aktif") or []), "gonderim": dict(d.get("gonderim") or {}), "ilk": dict(d.get("ilk") or {})}
    if "izleme_aktif" in d:   # 13.12 K-3: yoksa karar biçimden türetir (göç öncesi durum)
        out["izleme_aktif"] = list(d.get("izleme_aktif") or [])
    return out


def _izleme_imzasi_mi(imza: str) -> bool:
    """Göç öncesi durumda (izleme_aktif yok) türetme: izleme uyarısı `mod_c_izleme|<santral8>|<kod>`; izleme işinin kendi hata satırı
    santralsiz (`mod_c_izleme|-|<hata türü>`) — o bir başarısız iştir, taşınmaz."""
    p = str(imza).split("|")
    return len(p) == 3 and p[0] == "mod_c_izleme" and p[1] != "-"


def karar(sinyal: list[dict], onceki: dict, simdi: dt.datetime, tekrar_saat: int = TEKRAR_SAAT, izleme_bilinen: bool = True) -> dict:
    """SAF. Döner: gonderilecek (yeni/tekrar süresi dolmuş imzalar), duzeldi (bool), yeni durum.
    13.12 K-3: izleme sonucu bilinmiyorsa önceki izleme imzaları aktif TAŞINIR (gönderilmez; metinleri yok) → sahte «düzeldi» yok;
    tekilleme zamanları korunur. Gerçek düzelme yalnız başarılı izleme koşusu uyarısız dönünce."""
    gonderim = dict(onceki.get("gonderim") or {})
    ilk_once = dict(onceki.get("ilk") or {})
    gonderilecek = []
    for sg in sinyal:
        son = gonderim.get(sg["imza"])
        try:
            son_z = dt.datetime.fromisoformat(son) if son else None
        except ValueError:
            son_z = None
        if son_z is None or (simdi - son_z) >= dt.timedelta(hours=tekrar_saat):
            # 13.12 D-1b: tekilleme kaydı varsa bu bir HATIRLATMA; ilk bildirim zamanı yalnız kayıtlıysa yazılır (uydurulmaz)
            gonderilecek.append({**sg, "hatirlatma": son is not None, "onceki_gonderim": son, "ilk_gonderim": ilk_once.get(sg["imza"])})
    aktif = [sg["imza"] for sg in sinyal]
    izleme_aktif = [sg["imza"] for sg in sinyal if sg.get("tur") == "izleme"]
    if not izleme_bilinen:
        once = onceki.get("izleme_aktif")
        once = list(once) if once is not None else [i for i in (onceki.get("aktif") or []) if _izleme_imzasi_mi(i)]
        for i in once:
            if i not in aktif:
                aktif.append(i); izleme_aktif.append(i)
    duzeldi = bool(onceki.get("aktif")) and not aktif
    # tekilleme sözlüğü: aktif olmayan ve tekrar süresi geçmiş kayıtlar düşer (sınırsız büyümesin)
    for k in list(gonderim):
        try:
            if k not in aktif and (simdi - dt.datetime.fromisoformat(gonderim[k])) >= dt.timedelta(hours=tekrar_saat):
                del gonderim[k]
        except ValueError:
            del gonderim[k]
    ilk = {k: v for k, v in ilk_once.items() if k in gonderim}   # D-1b: ilk bildirim zamanı tekilleme kaydıyla birlikte yaşar, birlikte düşer
    return {"gonderilecek": gonderilecek, "duzeldi": duzeldi, "aktif": aktif, "izleme_aktif": izleme_aktif, "gonderim": gonderim, "ilk": ilk}


def _utc(iso: str | None) -> str | None:
    try:
        return dt.datetime.fromisoformat(iso).astimezone(dt.timezone.utc).strftime("%d.%m %H:%M UTC") if iso else None
    except (TypeError, ValueError):
        return None


def _etiket(g: dict) -> str:
    """13.12 D-1b: ilk bildirim «yeni»; tekrar «hatırlatma (ilk: …)». İlk zaman kayıtlı değilse (D-1b öncesi durum) uydurulmaz:
    yalnız doğrulanmış önceki gönderim zamanı yazılır."""
    if "hatirlatma" not in g:
        return ""
    if not g["hatirlatma"]:
        return " | yeni"
    ilk, onc = _utc(g.get("ilk_gonderim")), _utc(g.get("onceki_gonderim"))
    if ilk:
        return f" | hatırlatma (ilk: {ilk})"
    return f" | hatırlatma (ilk bildirim zamanı kayıtlı değil; önceki: {onc})" if onc else " | hatırlatma (ilk bildirim zamanı kayıtlı değil)"


def _satir(g: dict) -> str:
    return f"- {g['job']} | santral {g['plant']} | {g['zaman']} | {g['metin']}{_etiket(g)}"


def _govde(gonderilecek: list[dict], simdi: dt.datetime) -> tuple[str, str]:
    """12.12 D-1: başarısız işler ile izleme uyarıları AYRI sayılır ve ayrı bölümde yazılır (eski metin izleme uyarılarını da «son 2 saatte
    başarısız iş» diye etiketliyordu). Sıfır olan parça konuya yazılmaz; satır biçimi ve sır süzgeci aynı."""
    izleme = [g for g in gonderilecek if g.get("tur") == "izleme"]
    hata = [g for g in gonderilecek if g.get("tur") != "izleme"]
    parca = ([f"{len(hata)} başarısız iş"] if hata else []) + ([f"{len(izleme)} izleme uyarısı"] if izleme else [])
    konu = f"{KONU_ONEK} {' + '.join(parca)} ({simdi.astimezone(dt.timezone.utc).strftime('%d.%m %H:%M')} UTC)"
    bolum = []
    if hata:
        bolum.append(f"Başarısız işler (son {PENCERE_SAAT} saat, jobs_log status='error'):\n" + "\n".join(_satir(g) for g in hata))
    if izleme:
        bolum.append("İzleme uyarıları (son mod_c_izleme koşusu; günde bir kez 06:45 UTC yenilenir, koşul sürdükçe "
                     f"{TEKRAR_SAAT} saatte bir hatırlatılır; zaman = izleme koşusunun anı):\n" + "\n".join(_satir(g) for g in izleme))
    govde = ("PVQuant worker uyarısı. Ayrıntı: jobs_log / Hizmet sağlığı sayfası.\n\n" + "\n\n".join(bolum)
             + f"\n\nAynı uyarı {TEKRAR_SAAT} saat boyunca yeniden bildirilmez; tümü düzelince tek «düzeldi» mektubu gelir.")
    return konu, govde


def calistir(simdi: dt.datetime | None = None, *, gonder=None, kime: str | None = None, baglam=None) -> dict:
    """İş gövdesi (_logla_tek ile sarılır). Döner: yapılı sonuç (jobs_log.sonuc_json = tekilleme durumu)."""
    from pvquant.db import sistem_baglami
    from pvquant.services import posta_service
    simdi = simdi or dt.datetime.now(dt.timezone.utc)
    gonder = gonder or posta_service.gonder
    kime = (kime if kime is not None else os.environ.get("PVQ_ALARM_TO", "")).strip()
    baglam = baglam or sistem_baglami
    izl: dict = {}
    with baglam() as s:
        sg = sinyaller(s, simdi, durum=izl)
        onceki = onceki_durum(s)
    k = karar(sg, onceki, simdi, izleme_bilinen=izl.get("izleme_bilinen", True))
    sonuc = {"durum": "ok", "aktif": k["aktif"], "izleme_aktif": k["izleme_aktif"], "gonderim": k["gonderim"], "ilk": k["ilk"], "gonderilen": 0, "sinyal": len(sg),
             "izleme_durumu": "ok" if izl.get("izleme_bilinen", True) else "bilinmiyor"}
    if not kime or not posta_service.yapilandirildi():
        sonuc["durum"] = "atlandi"
        sonuc["neden"] = "PVQ_ALARM_TO ya da PVQ_SMTP_HOST tanımsız — uyarı kanalı yok"
        return sonuc
    if k["gonderilecek"]:
        konu, govde = _govde(k["gonderilecek"], simdi)
        if not gonder(kime, konu, govde):
            raise RuntimeError(f"uyarı e-postası gönderilemedi ({len(k['gonderilecek'])} imza) — SMTP/alıcı kontrol edin")
        zaman = simdi.isoformat()
        for g in k["gonderilecek"]:
            sonuc["gonderim"][g["imza"]] = zaman
            if not g.get("hatirlatma"):
                sonuc["ilk"][g["imza"]] = zaman   # D-1b: yalnız gerçekten ilk gönderimde yazılır
        sonuc["gonderilen"] = len(k["gonderilecek"])
        sonuc["durum"] = "uyari_gonderildi"
    elif k["duzeldi"]:
        if not gonder(kime, f"{KONU_ONEK} düzeldi — aktif uyarı kalmadı",
                      "PVQuant worker: önceki turdaki başarısız işler ve izleme uyarıları artık aktif değil."):   # 12.12 D-1
            raise RuntimeError("düzelme e-postası gönderilemedi")
        sonuc["gonderilen"] = 1
        sonuc["durum"] = "duzeldi"
    return sonuc
