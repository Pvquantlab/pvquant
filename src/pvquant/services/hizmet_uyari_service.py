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
import hashlib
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


def _izleme_oku(s, simdi: dt.datetime, pencere_saat: int = 26, ham: dict | None = None) -> list[dict] | None:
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
    if ham is not None:   # D13-A: günlük özet yapılı alanları (santraller, hesap_zamani) AYNI satırdan okur — ek sorgu yok
        ham["sonuc"] = d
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
    ham: dict = {}
    izl = _izleme_oku(s, simdi, ham=ham)
    if durum is not None:
        durum["izleme_bilinen"] = izl is not None
        durum["izleme_ham"] = ham.get("sonuc")
        durum["hata_satirlari"] = [{"job": r["job"], "plant_id": r["plant_id"], "started": r["started"], "detail": r["detail"]} for r in rows]   # D13.1: tam kimlikli eşleme için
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
    if isinstance(d.get("ozet"), dict):   # D13-A: günlük özet durumu (yoksa bayrak ilk kez açılıyor demektir)
        out["ozet"] = dict(d["ozet"])
    if isinstance(d.get("bekleyen"), dict):   # D13-C adayı: başarı kanıtı bekleyen iş hataları
        out["bekleyen"] = dict(d["bekleyen"])
    if isinstance(d.get("olay"), dict):   # D13.1-08: yeni olay koruması (kapanış kanıtı, bildirilen düzey, iş hatası gözlemi)
        out["olay"] = dict(d["olay"])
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
    if g.get("olay"):   # D13.1-08 (yalnız PVQ_UYARI_YENI_OLAY açıkken üretilir): yeni olay hatırlatma DEĞİLDİR
        onc = _utc(g.get("onceki_gonderim"))
        if g["olay"] == "yeniden":
            return f" | yeniden oluştu (önceki bildirim: {onc}; arada kapandığı doğrulandı)" if onc else " | yeniden oluştu (arada kapandığı doğrulandı)"
        if g["olay"] == "yukseldi":
            return f" | önem düzeyi yükseldi (önceki bildirim: {onc})" if onc else " | önem düzeyi yükseldi"
        return " | yeni (aynı kısa kodu taşıyan başka bir santral)"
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
    onek = KONU_ONEK_KRITIK if kritik_konu_etkin() and any(str(g.get("metin", "")).startswith("[kritik]") for g in gonderilecek) else KONU_ONEK   # D13-09 adayı (kapalı)
    konu = f"{onek} {' + '.join(parca)} ({simdi.astimezone(dt.timezone.utc).strftime('%d.%m %H:%M')} UTC)"
    bolum = []
    if hata:
        bolum.append(f"Başarısız işler (son {PENCERE_SAAT} saat, jobs_log status='error'):\n" + "\n".join(_satir(g) for g in hata))
    if izleme:
        bolum.append("İzleme uyarıları (son mod_c_izleme koşusu; günde bir kez 06:45 UTC yenilenir, koşul sürdükçe "
                     f"{TEKRAR_SAAT} saatte bir hatırlatılır; zaman = izleme koşusunun anı):\n" + "\n".join(_satir(g) for g in izleme))
    govde = ("PVQuant worker uyarısı. Ayrıntı: jobs_log / Hizmet sağlığı sayfası.\n\n" + "\n\n".join(bolum)
             + f"\n\nAynı uyarı {TEKRAR_SAAT} saat boyunca yeniden bildirilmez; tümü düzelince tek «düzeldi» mektubu gelir."
             + (" Kapandığı doğrulanan bir uyarı yeniden oluşursa ya da kritik düzeye yükselirse beklemeden bildirilir."
                " Kritik izleme uyarısı, kapandığı doğrulanana kadar açık sayılır." if yeni_olay_etkin() else ""))
    return konu, govde


def calistir(simdi: dt.datetime | None = None, *, gonder=None, kime: str | None = None, baglam=None, gonder_ozet=None, kapsamlar=None) -> dict:
    """İş gövdesi (_logla_tek ile sarılır). Döner: yapılı sonuç (jobs_log.sonuc_json = tekilleme durumu).
    D13-A (yalnız PVQ_IZLEME_GUNLUK_OZET açıkken): `gonder_ozet(kime, konu, metin, html, mesaj_kimligi)` → 'kabul'|'kismi'|'red'|'belirsiz'
    (ya da `posta_service.gonder_ayrintili` sözlüğü); `kapsamlar` = [{"ad", "kime", "secici"}] alıcı kapsamları (varsayılan: tek kapsam,
    «isletme», PVQ_ALARM_TO, bütün santraller)."""
    from pvquant.db import sistem_baglami
    from pvquant.services import posta_service
    simdi = simdi or dt.datetime.now(dt.timezone.utc)
    ayrintili = teslim_durumu_etkin()   # D13-E ADAYI (varsayılan KAPALI): anlık yol teslim durumunu ayırt eder
    gonder = gonder or (posta_service.gonder_ayrintili if ayrintili else posta_service.gonder)
    kime = (kime if kime is not None else os.environ.get("PVQ_ALARM_TO", "")).strip()
    baglam = baglam or sistem_baglami
    izl: dict = {}
    with baglam() as s:
        sg = sinyaller(s, simdi, durum=izl)
        onceki = onceki_durum(s)
        bek = _bekleyen_is_hatalari(s, sg, onceki, simdi, izl.get("hata_satirlari")) if is_kaniti_etkin() else None   # D13-C adayı (varsayılan KAPALI)
        yo_hata = None
        yo_gecmis: dict = {}
        yo_bozuk = None   # D13.3-12 (R16): koruma hesabı ya da geçmiş okuması bu turda bozulduysa hata türü (güvenli taşıma devreye girer)
        if yeni_olay_etkin():   # D13.1-08 (varsayılan KAPALI). Koruma hesabı hata verirse iş DÜŞMEZ (D13.3-12: kritik durum korunur).
            try:
                yo_hata = _yeni_olay_is_hatalari(s, izl.get("hata_satirlari") or [], onceki)
                yo_gecmis = _izleme_gecmisi(s, sg, onceki, simdi)   # D13.2-11: koruma açılmadan önce bildirilmiş uyarının kaynak hesabı
            except Exception as e:   # noqa: BLE001
                print("[hizmet_uyari][yeni_olay_hata]", type(e).__name__, _suz(e))
                yo_hata, yo_bozuk = None, type(e).__name__
    bilinen = izl.get("izleme_bilinen", True)
    oz = None
    if ozet_etkin():   # D13-A — PVQ_IZLEME_GUNLUK_OZET; KAPALIYKEN bu blok çalışmaz ve aşağıdaki akış eski davranıştır
        oz = _ozet_hazirla(izl.get("izleme_ham") if bilinen else None, onceki, sg, kapsamlar if kapsamlar is not None else [{"ad": "isletme", "kime": kime}],
                           diger_acik=bool((bek or {}).get("tasinan")))
        if bilinen and not oz["bilinen"]:   # boş/eksik hesap «başarılı tam değerlendirme» değildir → K-3 taşıma kuralı devreye girer (D13-04b)
            bilinen = False
    k = karar(sg, onceki, simdi, izleme_bilinen=bilinen)
    yo = kn = None
    if yo_hata is not None:   # D13.1-08 — PVQ_UYARI_YENI_OLAY; KAPALIYKEN bu blok çalışmaz. Koruma hesabı hata verirse o tur eski davranış sürer.
        try:
            ham_yo = izl.get("izleme_ham") if izl.get("izleme_bilinen", True) else None
            kn = _izleme_kaniti(sg, onceki, simdi, ham_yo, yo_gecmis)   # D13.2-11: kapanış ve yeniden oluşma kararının ORTAK kanıtı
            yo = _yeni_olay(sg, onceki, simdi, k, ham_yo, bilinen, yo_hata, oz, kn)
        except Exception as e:   # noqa: BLE001 — koruma kritik yolu düşüremez
            print("[hizmet_uyari][yeni_olay_hata]", type(e).__name__, _suz(e))
            yo = kn = None
            yo_bozuk = type(e).__name__
            k = karar(sg, onceki, simdi, izleme_bilinen=bilinen)   # yarıda kalan koruma hesabının `k` üzerindeki izi silinir (SAF; yeniden kurulur)
    tam_gonderilecek = list(k["gonderilecek"])
    if oz is not None:
        k["gonderilecek"] = [g for g in k["gonderilecek"] if g["imza"] not in oz["bastir"]]   # özet sınıfı 6 saatlik hatırlatmaya girmez
        for i in oz["tasinan"]:   # «değerlendirilemedi» / hesaplanamayan özet → aktif kalır, «düzeldi» mektubu tetiklenmez
            if i not in k["aktif"]:
                k["aktif"].append(i); k["izleme_aktif"].append(i)
    if bek is not None:   # D13-C adayı: başarılı yeni koşusu görülmeyen iş hatası açık kalır (hatırlatma üretmez, yalnız «düzeldi» iddiasını engeller)
        for i in bek["tasinan"]:
            if i not in k["aktif"]:
                k["aktif"].append(i)
    if oz is not None or bek is not None:
        # takipten çıkarılan (değerlendirilemeyen / süresi dolan) kayıt düzelme DEĞİLDİR: o turda «düzeldi — aktif uyarı kalmadı» mektubu gitmez
        k["duzeldi"] = bool(onceki.get("aktif")) and not k["aktif"] and not (oz or {}).get("birakilan") and not (bek or {}).get("birakilan")
    if kn is not None and (kn["tasinan"] or kn["birakilan"]):
        # D13.2-11 — kapandığı DOĞRULANAMAYAN kritik izleme uyarısı açık kalır: «düzeldi — aktif uyarı kalmadı» mektubu gitmez (sonraki turlarda
        # başka bir olayın kapanması da onu tetikleyemez). Mektup ÜRETMEZ: sinyal yokken hatırlatma da yeni alarm da yoktur. Tekilleme kaydı ve
        # ilk bildirim zamanı korunur → sinyal geri gelince ilk bildirimin 6 saatlik hatırlatma süresi işler (olay AYNI olaydır). Süresi dolup
        # bırakılan kayıt düzelme DEĞİLDİR: o turda da «düzeldi» mektubu gitmez.
        for i in kn["tasinan"]:
            if i not in k["aktif"]:
                k["aktif"].append(i); k["izleme_aktif"].append(i)
            if i in (onceki.get("gonderim") or {}) and i not in k["gonderim"]:
                k["gonderim"][i] = onceki["gonderim"][i]
                if i in (onceki.get("ilk") or {}):
                    k["ilk"][i] = onceki["ilk"][i]
        k["duzeldi"] = False
    yo_tasinan = None
    if yo_bozuk is not None:   # D13.3-12 (R16) — yalnız PVQ_UYARI_YENI_OLAY açıkken ve koruma BU TURDA bozulduysa
        yo_tasinan = _koruma_hatasinda_tasi(sg, onceki, k)
    sonuc = {"durum": "ok", "aktif": k["aktif"], "izleme_aktif": k["izleme_aktif"], "gonderim": k["gonderim"], "ilk": k["ilk"], "gonderilen": 0, "sinyal": len(sg),
             "izleme_durumu": "ok" if bilinen else "bilinmiyor"}
    if yo_tasinan is not None:   # operatör görsün (jobs_log / Hizmet sağlığı): koruma bu turda hesaplanamadı, kritik durum korunarak taşındı
        sonuc["yeni_olay_hata"] = yo_bozuk
        if yo_tasinan["tasinan"]:
            sonuc["dogrulanamayan_kritik"] = len(yo_tasinan["tasinan"])
    if oz is not None:
        try:
            _ozet_durum_yaz(oz, onceki, sonuc)
        except Exception as e:   # noqa: BLE001 — özet durumu yazılamıyorsa bu tur ESKİ davranışa dönülür: hiçbir uyarı bastırılmaz, kritik yol sürer
            print("[hizmet_uyari][ozet_hata]", type(e).__name__, _suz(e))
            k["gonderilecek"], oz = tam_gonderilecek, None
            sonuc.pop("ozet_karar", None)
            sonuc["ozet_hata"] = type(e).__name__
            if isinstance(onceki.get("ozet"), dict):
                sonuc["ozet"] = onceki["ozet"]   # önceki özet durumu kaybolmaz
    if kn is not None and kn["tasinan"]:   # D13.2-11: operatör görsün (jobs_log / Hizmet sağlığı); neden kodu `olay.izleme[imza].n` içinde
        sonuc["dogrulanamayan_kritik"] = len(kn["tasinan"])
    if kn is not None and kn["birakilan"]:
        sonuc["dogrulanamayan_birakilan"] = len(kn["birakilan"])
    if bek is not None:
        sonuc["bekleyen"] = bek["durum"]
        sonuc["bekleyen_sayisi"] = len(bek["tasinan"])
        if bek.get("belirsiz"):   # D13.1-09: kısa kodu birden çok santrale uyan ESKİ kayıt — kendiliğinden eşlenmedi (operatör görsün)
            sonuc["bekleyen_belirsiz"] = len(bek["belirsiz"])
    gonderilenler: list[dict] = []   # bu turda anlık yoldan GERÇEKTEN gönderilen sinyaller
    if not kime or not posta_service.yapilandirildi():
        sonuc["durum"] = "atlandi"
        sonuc["neden"] = "PVQ_ALARM_TO ya da PVQ_SMTP_HOST tanımsız — uyarı kanalı yok"
        if yo is not None:
            sonuc["olay"] = _olay_durumu(yo, sonuc, gonderilenler)
        elif yo_tasinan is not None:
            _olay_tasi(onceki, sonuc, yo_tasinan, gonderilenler, simdi)
        return sonuc
    if k["gonderilecek"]:
        konu, govde = _govde(k["gonderilecek"], simdi)
        if not ayrintili:
            if not gonder(kime, konu, govde):
                raise RuntimeError(f"uyarı e-postası gönderilemedi ({len(k['gonderilecek'])} imza) — SMTP/alıcı kontrol edin")
        else:
            _anlik_teslim(gonder(kime, konu, govde), sonuc, f"uyarı e-postası ({len(k['gonderilecek'])} imza)")
        zaman = simdi.isoformat()
        for g in k["gonderilecek"]:
            sonuc["gonderim"][g["imza"]] = zaman
            if not g.get("hatirlatma"):
                sonuc["ilk"][g["imza"]] = zaman   # D-1b: yalnız gerçekten ilk gönderimde yazılır
        sonuc["gonderilen"] = len(k["gonderilecek"])
        gonderilenler = list(k["gonderilecek"])
        sonuc["durum"] = "uyari_kismi_teslim" if sonuc.get("teslim") == "kismi" else "uyari_gonderildi"
    elif k["duzeldi"]:
        r = gonder(kime, f"{KONU_ONEK} düzeldi — aktif uyarı kalmadı",
                   "PVQuant worker: önceki turdaki başarısız işler ve izleme uyarıları artık aktif değil.")   # 12.12 D-1
        if not ayrintili:
            if not r:
                raise RuntimeError("düzelme e-postası gönderilemedi")
        else:
            _anlik_teslim(r, sonuc, "düzelme e-postası")
        sonuc["gonderilen"] = 1
        sonuc["durum"] = "duzeldi"
    if yo is not None:
        sonuc["olay"] = _olay_durumu(yo, sonuc, gonderilenler)
    elif yo_tasinan is not None:
        _olay_tasi(onceki, sonuc, yo_tasinan, gonderilenler, simdi)
    if oz is not None:   # anlık (kritik) mektup YUKARIDA gitti; özetin hesabı, şablonu ya da teslimi onu engelleyemez
        try:
            _ozet_gonder(oz, onceki, sonuc, simdi, gonder_ozet,
                         anlik={"kime": kime, "gonderilen": {g["imza"] for g in gonderilenler}, "onceki": dict(onceki.get("gonderim") or {})})
        except RuntimeError:
            raise   # sözleşme: özet reddedildi ve bu turda başka hiçbir mektup gitmedi → iş 'error' (görünür), sonraki turda yeniden
        except Exception as e:   # noqa: BLE001 — beklenmedik özet hatası gönderilmiş anlık mektubun durum kaydını düşüremez (yoksa kritik mektup yinelenirdi)
            print("[hizmet_uyari][ozet_hata]", type(e).__name__, _suz(e))
            sonuc["ozet_hata"] = type(e).__name__
    return sonuc


# ---------------------------------------------------------------- D13-A/C: günlük izleme özeti (bayrak arkasında)
def ozet_etkin() -> bool:
    """PVQ_IZLEME_GUNLUK_OZET. Varsayılan KAPALI: değişken yoksa hiçbir davranış değişmez (geri dönüş = değişkeni kaldırmak)."""
    return os.environ.get("PVQ_IZLEME_GUNLUK_OZET", "kapali").strip().lower() in ("acik", "1", "true")


def _ozet_kapsam_durumlari(onceki: dict) -> dict:
    o = onceki.get("ozet") or {}
    return dict(o.get("kapsamlar") or {}) if isinstance(o.get("kapsamlar"), dict) else {}


def _ozet_hazirla(ham: dict | None, onceki: dict, sg: list[dict], kapsamlar: list[dict], *, diger_acik: bool = False) -> dict:
    """Kapsam başına özet kararı (SAF hesap; gönderim yok). Döner: kapsam {ad: {karar, kime}}, bastir (anlık yoldan ÇIKARILACAK imzalar: yalnız
    bu hesapta özet sınıfında olan ve bir kapsama düşen imzalar), tasinan (aktif tutulacak imzalar), bilinen, hata.
    Hesap sırasında istisna olursa özet DEVRE DIŞI kalır: hiçbir imza bastırılmaz (hepsi eski anlık yoldan gider), önceki özet imzaları açık
    tutulur, durum ilerlemez — kritik yol etkilenmez, hiçbir uyarı kaybolmaz."""
    from pvquant.services import izleme_ozet_service as ozs
    onceki_k = _ozet_kapsam_durumlari(onceki)
    eski_acik = [i for d in onceki_k.values() if isinstance(d, dict) for i in list(d.get("imzalar") or {}) + list(d.get("tasinan") or {})]
    try:
        gecis = onceki.get("izleme_aktif") if onceki.get("izleme_aktif") is not None else [i for i in (onceki.get("aktif") or []) if _izleme_imzasi_mi(i)]
        bildirilmis = set(onceki.get("gonderim") or {}) | set(onceki.get("ilk") or {})
        gecerli, neden = ozs.hesap_gecerli(ham, bool(gecis) or bool(eski_acik))
        bel = ozs.belirsiz_kodlar(ham) if gecerli else set()   # D13.1-09: ilk 8 hanesi aynı, tam kimliği farklı santraller (BÜTÜN hesap üzerinden)
        out = {"kapsam": {}, "bastir": set(), "tasinan": [], "bilinen": gecerli, "hata": None, "neden": neden}
        for kp in kapsamlar:
            ad = str(kp.get("ad") or ozs.VARSAYILAN_KAPSAM)
            if not (kp.get("kime") or "").strip():   # alıcısı olmayan kapsam özet üretemez: uyarıları BASTIRILMAZ, eski anlık yoldan gider
                out.setdefault("alicisiz", []).append(ad)
                continue
            on = onceki_k.get(ad) if isinstance(onceki_k.get(ad), dict) else None
            ham_k = ozs.kapsam_suz(ham, kp.get("secici"), bel) if gecerli else None
            ozet_imza = {str(u["imza"]) for u in (ham_k or {}).get("uyarilar") or [] if ozs.ozet_sinifi_mi(u)}
            # geçiş: bayrak açılmadan önce ESKİ YOLDAN GERÇEKTEN BİLDİRİLMİŞ (tekilleme kaydı olan) özet kodlu imzalar «devam» sayılır;
            # yalnız aktif olup hiç gönderilmemiş imza (ör. kanal yokken «atlandi») «yeni»dir
            gecis_k = {} if (on or {}).get("hesap") else {i: (onceki.get("ilk") or {}).get(i) for i in gecis
                                                           if ozs.ozet_kodu_mu(i) and i in bildirilmis and (kp.get("secici") is None or i in ozet_imza)
                                                           and str(i).split("|")[1] not in bel}
            izlenen = ozet_imza | set((on or {}).get("imzalar") or {}) | set((on or {}).get("tasinan") or {}) | set(gecis_k)
            kr = ozs.ozet_karar(ham_k, on, gecis_imzalari=gecis_k, diger_aktif=diger_acik or any(g["imza"] not in izlenen for g in sg), belirsiz=bel)
            if not gecerli:
                kr = {**kr, "neden": neden}
            out["kapsam"][ad] = {"karar": kr, "kime": (kp.get("kime") or "").strip(), "onceki": on or {}}
            out["bilinen"] = out["bilinen"] and kr["bilinen"]   # eski damgalı hesap da «bilinmiyor»: K-3 taşıma kuralı bütün izleme imzalarını korur
            out["bastir"] |= ozet_imza if gecerli else set()
            # açık (özette izlenen) ve taşınan imzalar aktif kalır: karar üretmeyen bir hesap (aynı/eski) onları listeden düşüremez
            out["tasinan"] += [i for i in kr["tasinan"] + kr["acik"] if i not in out["tasinan"]]
            out["birakilan"] = out.get("birakilan", False) or any(st.get("birakildi") for st in kr["satirlar"])
        return out
    except Exception as e:   # noqa: BLE001 — özet hesabı kritik yolu düşüremez
        print("[hizmet_uyari][ozet_hata]", type(e).__name__, _suz(e))
        return {"kapsam": {}, "bastir": set(), "tasinan": [i for i in eski_acik if i not in {g["imza"] for g in sg}], "bilinen": True,
                "hata": type(e).__name__, "neden": "ozet_hesaplanamadi"}


def _ozet_durum_yaz(oz: dict, onceki: dict, sonuc: dict) -> None:
    """Gönderim gerektirmeyen kararlarda (uyarı yok / değişiklik yok / tümü düzeldi) özet durumunu ilerletir; gönderim gerekenlerde önceki
    durum aynen taşınır (ilerleme yalnız teslim kesinleşince, bkz. `_ozet_gonder`)."""
    kapsamlar = _ozet_kapsam_durumlari(onceki)
    sonuc["ozet_karar"] = {}
    for ad, kp in oz["kapsam"].items():
        kr = kp["karar"]
        sonuc["ozet_karar"][ad] = kr["neden"]
        if kr.get("ilerle") and not kr["gonder"]:
            kapsamlar[ad] = {**kr["durum"], "teslim": "gerekmedi"}
    for ad in oz.get("alicisiz") or []:
        sonuc["ozet_karar"][ad] = "alici_yok_anlik_yol"
    if oz.get("hata"):
        sonuc["ozet_hata"] = oz["hata"]
    elif not oz["bilinen"] and not oz["kapsam"]:
        sonuc["ozet_karar"] = {"*": oz["neden"]}
    sonuc["ozet"] = {"surum": 2, "kapsamlar": kapsamlar}


def _teslim_sonucu(r) -> tuple[str, int]:
    """gonder_ozet dönüşünü ('kabul'|'kismi'|'red'|'belirsiz', reddedilen alıcı sayısı) biçimine indirger. Tanınmayan dönüş = red."""
    if isinstance(r, dict):
        d, n = r.get("durum"), int(r.get("reddedilen") or 0)
    else:
        d, n = {True: "kabul", False: "red"}.get(r, r), 0
    return (d if d in ("kabul", "kismi", "red", "belirsiz") else "red"), n


def _ozet_gonder(oz: dict, onceki: dict, sonuc: dict, simdi: dt.datetime, gonder_ozet, anlik: dict | None = None) -> None:
    """Kapsam başına günlük özet gönderimi. kabul / kismi → durum ilerler · belirsiz → durum ilerler, kayıt 'belirsiz' düşer, özet YENİDEN
    GÖNDERİLMEZ (başarılı da gösterilmez; ertesi özet söyler) · red → durum ilerlemez, sonraki turda yeniden denenir.
    Şablon üretilemezse aynı hesap için YALIN düz metin özet denenir. Bu turda hiçbir mektup kabul edilmediyse ve en az bir özet reddedildiyse
    eski sözleşme: RuntimeError → iş 'error' (görünür), durum yazılmaz, sonraki turda yeniden."""
    from pvquant.services import izleme_ozet_service as ozs
    from pvquant.services import posta_service
    gonder_ozet = gonder_ozet or posta_service.gonder_ayrintili
    kapsamlar = sonuc["ozet"]["kapsamlar"]
    red, teslim_edilen = [], 0
    for ad, kp in oz["kapsam"].items():
        kr, onc = kp["karar"], kp["onceki"]
        if not kr["gonder"]:
            continue
        deneme = int(onc.get("deneme") or 0) + 1 if onc.get("deneme_hesap") == kr["hesap"] else 1
        r, n, yalin = "red", 0, False
        if anlik is not None:   # D13.1-08: «önem düzeyi değişti» satırı yalnız bu alıcıya bu turda GERÇEKTEN giden anlık mektuba yönlendirir
            kr = {**kr, "anlik": {st["imza"]: _anlik_atfi(st["imza"], kp["kime"], anlik) for st in kr["satirlar"] if st.get("durum") == "yukseldi"}}
        if kp["kime"] and posta_service.yapilandirildi():
            try:
                try:
                    ep = ozs.eposta(kr, kapsam=ad, onceki_teslim=onc.get("teslim"), alan=posta_service.kimlik_alani())
                except Exception as e:   # noqa: BLE001 — şablon hatası özeti de kritik yolu da düşüremez
                    print("[hizmet_uyari][ozet_sablon_hata]", type(e).__name__, _suz(e))
                    ep, yalin = ozs.yedek_eposta(kr, kapsam=ad, alan=posta_service.kimlik_alani()), True
                r, n = _teslim_sonucu(gonder_ozet(kp["kime"], ep["konu"], ep["metin"], ep["html"], ep["mesaj_kimligi"]))
            except Exception as e:   # noqa: BLE001
                print("[hizmet_uyari][ozet_gonderim_hata]", type(e).__name__, _suz(e))
                r = "red"
            if r != "red":
                kapsamlar[ad] = {**kr["durum"], "teslim": r, "gonderim": simdi.isoformat(), "mesaj_kimligi": ep["mesaj_kimligi"], "deneme": deneme,
                                 "deneme_hesap": kr["hesap"], **({"reddedilen_alici": n} if n else {}), **({"yalin_bicim": True} if yalin else {})}
                teslim_edilen += r in ("kabul", "kismi")
                sonuc["ozet_karar"][ad] = {"kabul": "gonderildi", "kismi": "kismi_teslim", "belirsiz": "teslim_belirsiz"}[r] + ("_yalin_bicim" if yalin else "")
                continue
        else:
            sonuc["ozet_karar"][ad] = "alici_yok"
            continue
        red.append(ad)
        kapsamlar[ad] = {**onc, "deneme": deneme, "deneme_hesap": kr["hesap"], "son_hata": simdi.isoformat()}   # durum İLERLEMEZ
        sonuc["ozet_karar"][ad] = "gonderilemedi_yeniden_denenecek"
    sonuc["ozet_gonderilen"] = teslim_edilen
    durumlar = {d.get("teslim") for ad, d in kapsamlar.items() if ad in oz["kapsam"] and oz["kapsam"][ad]["karar"]["gonder"] and ad not in red}
    if red and not sonuc.get("gonderilen") and not durumlar:
        raise RuntimeError(f"günlük izleme özeti gönderilemedi ({len(red)} kapsam) — SMTP/alıcı kontrol edin")
    if sonuc["durum"] == "ok" and durumlar:
        sonuc["durum"] = ("ozet_teslim_belirsiz" if "belirsiz" in durumlar else "ozet_kismi_teslim" if "kismi" in durumlar else "ozet_gonderildi")


# ---------------------------------------------------------------- D13-C ADAYI: iş hatasında «düzeldi» yalnız başarı kanıtıyla (bayrak arkasında)
# KRİTİK AKIŞ POLİTİKASI DEĞİŞİKLİĞİDİR → varsayılan KAPALI (PVQ_UYARI_IS_DUZELME_KANITI). Kapalıyken aşağıdaki kod hiç çalışmaz.
BEKLEYEN_AZAMI_GUN = 35   # başarı kanıtı gelmeyen iş hatası en çok bu kadar gün açık tutulur (aylık işleri kapsar); sonra «düzeldi» DENMEDEN bırakılır


def is_kaniti_etkin() -> bool:
    return os.environ.get("PVQ_UYARI_IS_DUZELME_KANITI", "kapali").strip().lower() in ("acik", "1", "true")


def _zaman_coz(iso) -> dt.datetime | None:
    try:
        z = dt.datetime.fromisoformat(str(iso))
        return z if z.tzinfo else z.replace(tzinfo=dt.timezone.utc)
    except (TypeError, ValueError):
        return None


def _bekleyen_is_hatalari(s, sg: list[dict], onceki: dict, simdi: dt.datetime, satirlar: list[dict] | None = None) -> dict:
    """Bugünkü kusur (D13-05): iş hatası sinyali yalnız son PENCERE_SAAT'e bakar; pencereden çıkan hata, iş HİÇ başarıyla koşmadan «düzeldi»
    sayılır. Bu aday: bildirilen her iş hatası imzası, AYNI işin (aynı santral) hatadan SONRA başlamış başarılı (status='ok') bir koşusu
    görülene dek açık tutulur. 'atlandi' koşusu başarı kanıtı sayılmaz. Hatırlatma üretmez; yalnız `aktif` listesinde kalır.
    D13.1-09: «aynı santral» TAM kimlikle eşlenir. İmza (ve eski kayıt) yalnız kimliğin ilk 8 hanesini taşır; ilk 8 hanesi aynı iki santralde
    birinin başarısı ötekinin hatasını KAPATAMAZ. Kayıtta `santraller` = {tam kimlik özeti: o santraldeki hata zamanı}; kapanış için
    kayıttaki HER santralin kendi hatasından sonra başarılı koşusu gerekir. Tam kimlik durum kaydına yazılmaz (`kimlik_ozeti`).
    Eski kısa kayıt (`santraller` yok): kısa kod jobs_log'da TEK bir santrale aitse ona yükseltilir; birden çok santrale uyuyorsa
    KENDİLİĞİNDEN EŞLENMEZ (açık kalır, `belirsiz` listesine girer; süre dolunca «düzeldi» denmeden bırakılır).
    Döner: durum (yeni bekleyen sözlüğü), tasinan (penceredeki sinyaller dışında açık tutulan imzalar), kapanan, birakilan, belirsiz."""
    bek = {i: dict(v) for i, v in (onceki.get("bekleyen") or {}).items() if isinstance(v, dict) and v.get("job")}
    for i in onceki.get("aktif") or []:   # geçiş: bayrak açılmadan önce aktif olan iş hatası imzaları (hata zamanı bilinmiyor → kanıt BUNDAN SONRAKİ başarı)
        p = str(i).split("|")
        if i not in bek and len(p) == 3 and not _izleme_imzasi_mi(i):
            bek[i] = {"job": p[0], "plant": p[1], "zaman": simdi.isoformat()}
    en_yeni: dict[str, dict[str, dt.datetime]] = {}
    for r in satirlar or []:
        if r.get("started") is None:
            continue
        e, oz = en_yeni.setdefault(imza(r), {}), kimlik_ozeti(r.get("plant_id"))
        if oz not in e or r["started"] > e[oz]:
            e[oz] = r["started"]
    gorulen = {i: {oz: t.isoformat() for oz, t in e.items()} for i, e in en_yeni.items()}   # imza → {tam kimlik özeti: penceredeki en yeni hata zamanı}
    pencerede = set()
    for g in sg:
        if g.get("tur") != "izleme":
            pencerede.add(g["imza"])
            kayit = {"job": g["job"], "plant": g["plant"], "zaman": g.get("zaman") or simdi.isoformat()}
            if g["imza"] in gorulen:   # penceresi kapanmış başka santralin (aynı kısa kod) bekleyen hatası unutulmaz; aynı santralde zaman ilerler
                eski = (bek.get(g["imza"]) or {}).get("santraller")
                kayit["santraller"] = {**(eski if isinstance(eski, dict) else {}), **gorulen[g["imza"]]}
            bek[g["imza"]] = kayit
    disarida = {i: v for i, v in bek.items() if i not in pencerede}
    basari: dict[tuple, dt.datetime] = {}
    belirsiz: list[str] = []
    if disarida:
        zamanlar = [z for z in (_zaman_coz(v.get("zaman")) for v in disarida.values()) if z is not None]
        _eski_kisa_kayitlari_coz(s, disarida, bek, belirsiz, min(zamanlar) if zamanlar else simdi, simdi)
        try:
            rows = s.execute(text("SELECT job, plant_id, max(started) AS son FROM jobs_log WHERE status = 'ok' AND job = ANY(:j) AND started >= :a AND started <= :s "
                                  "GROUP BY job, plant_id"),
                             {"j": sorted({v["job"] for v in disarida.values()}), "a": min(zamanlar) if zamanlar else simdi, "s": simdi}).mappings().all()
            for r in rows:
                anahtar = (r["job"], kimlik_ozeti(r["plant_id"]))   # D13.1-09: TAM kimlik (eskiden ilk 8 hane)
                if r["son"] is not None and (anahtar not in basari or r["son"] > basari[anahtar]):
                    basari[anahtar] = r["son"]
        except Exception as e:   # noqa: BLE001 — kanıt okunamadıysa KANIT YOK sayılır (açık kalır); iş düşmez
            print("[hizmet_uyari][basari_kaniti_hata]", type(e).__name__)
    tasinan, kapanan, birakilan = [], [], []
    for i, v in disarida.items():
        v = bek[i]   # eski kısa kayıt çözüldüyse yükseltilmiş hâli
        hata_z = _zaman_coz(v.get("zaman"))
        if hata_z is None:   # okunamayan zaman damgası kaydı sonsuza dek açık tutmasın: bu turdan sayılır
            hata_z, bek[i] = simdi, {**v, "zaman": simdi.isoformat()}
            v = bek[i]
        santraller = v.get("santraller") if isinstance(v.get("santraller"), dict) and v.get("santraller") else None
        kapandi = santraller is not None and all(
            (son := basari.get((v["job"], oz))) is not None and son > (_zaman_coz(t) or hata_z) for oz, t in santraller.items())
        if kapandi:
            kapanan.append(i); del bek[i]
        elif (simdi - hata_z) > dt.timedelta(days=BEKLEYEN_AZAMI_GUN):
            birakilan.append(i); del bek[i]
            if i in belirsiz:
                belirsiz.remove(i)
        else:
            tasinan.append(i)
    return {"durum": bek, "tasinan": tasinan, "kapanan": kapanan, "birakilan": birakilan, "belirsiz": belirsiz}


def _eski_kisa_kayitlari_coz(s, disarida: dict, bek: dict, belirsiz: list, en_eski: dt.datetime, simdi: dt.datetime) -> None:
    """Yalnız kısa kod taşıyan ESKİ bekleyen kayıtları (yama 04 biçimi) tam kimliğe bağlamayı dener. Kısa kodu taşıyan TEK santral varsa kayıt
    onun özetine yükseltilir; hiç yoksa ya da birden çok varsa kayıt olduğu gibi kalır ve birden çok ise `belirsiz` işaretlenir (kendiliğinden
    eşleme YOK). Santralsiz ('-') kayıt kesindir. Sorgu yalnız eski kayıt varken çalışır."""
    eski = {i: v for i, v in disarida.items() if not (isinstance(v.get("santraller"), dict) and v.get("santraller"))}
    if not eski:
        return
    kodlar = sorted({str(v.get("plant") or "-") for v in eski.values()} - {"-"})
    sahip: dict[str, set] = {}
    if kodlar:
        try:
            rows = s.execute(text("SELECT DISTINCT plant_id FROM jobs_log WHERE plant_id IS NOT NULL AND left(CAST(plant_id AS text), 8) = ANY(:k) "
                                  "AND started >= :a AND started <= :s /* d131_kisa_kod */"),
                             {"k": kodlar, "a": en_eski - dt.timedelta(days=BEKLEYEN_AZAMI_GUN), "s": simdi}).mappings().all()
            for r in rows:
                sahip.setdefault(str(r["plant_id"])[:8], set()).add(kimlik_ozeti(r["plant_id"]))
        except Exception as e:   # noqa: BLE001 — çözülemeyen kayıt eşlenmez (açık kalır)
            print("[hizmet_uyari][kisa_kod_hata]", type(e).__name__)
            sahip = {k: {"?", "??"} for k in kodlar}
    for i, v in eski.items():
        kod = str(v.get("plant") or "-")
        ozetler_ = {"-"} if kod == "-" else sahip.get(kod, set())
        if len(ozetler_) == 1:
            bek[i] = {a: b for a, b in {**v, "santraller": {next(iter(ozetler_)): v.get("zaman") or simdi.isoformat()}}.items() if a != "belirsiz"}
        elif len(ozetler_) > 1:
            bek[i] = {**v, "belirsiz": True}
            belirsiz.append(i)


# ---------------------------------------------------------------------------- D13-D adayı: tek koşum kilidi (şema değişikliği YOK; varsayılan KAPALI)
KILIT_ANAHTARI = 0x5056513D13   # hizmet_uyari işine özel sabit (pg advisory lock, bigint); başka hiçbir kod bu anahtarı kullanmaz


def kilit_etkin() -> bool:
    return os.environ.get("PVQ_UYARI_KILIT", "kapali").strip().lower() in ("acik", "1", "true")


def tekil(ic, *, motor=None):
    """İki çalışan (dağıtım geçişi, yanlışlıkla ölçekleme) aynı turu AYNI ANDA yürütürse ikisi de aynı önceki durumu okur ve aynı mektubu
    gönderir (D13-08). Bu sarmal, işin TAMAMINI (durum oku → karar → gönder → durum satırını yaz) PostgreSQL oturum düzeyi danışma kilidi
    altında koşturur: kilidi alamayan çalışan turu HİÇ yürütmez ve jobs_log'a satır YAZMAZ (yazsaydı o satır «son durum» sanılırdı).
    Kilit bağlantıya bağlıdır: çalışan ölürse PostgreSQL kendiliğinden bırakır; ayrı tablo, göç ya da temizlik gerekmez.
    SINIR: bu kilit «aynı anda iki koşu»yu önler; «gönderdi ama durum satırını yazamadan öldü» hâlinde bir sonraki tur yeniden gönderir
    (en az bir kez teslim). Kilit altyapısı çalışmıyorsa iş kilitsiz koşar: uyarı kanalı tekillemeden önce gelir.
    PVQ_UYARI_KILIT kapalıyken sarmal yalnız `ic()` çağırır (bağlantı açmaz) — bugünkü davranış."""
    def sarmal():
        if not kilit_etkin():
            return ic()
        bag = None
        try:
            if motor is None:
                from pvquant.db import engine as m
            else:
                m = motor
            bag = m.connect().execution_options(isolation_level="AUTOCOMMIT")
            aldi = bool(bag.execute(text("SELECT pg_try_advisory_lock(:k)"), {"k": KILIT_ANAHTARI}).scalar())
        except Exception as e:   # noqa: BLE001
            print("[hizmet_uyari][kilit_hata] kilit alınamadı, iş kilitsiz koşuyor:", type(e).__name__)
            _kilit_kapat(bag, birak=False)
            return ic()
        if not aldi:
            print("[hizmet_uyari][kilit] başka bir çalışan bu turu yürütüyor — bu çalışan turu atladı (jobs_log satırı yazılmaz)")
            _kilit_kapat(bag, birak=False)
            return None
        try:
            return ic()
        finally:
            _kilit_kapat(bag, birak=True)
    return sarmal


def _kilit_kapat(bag, *, birak: bool) -> None:
    if bag is None:
        return
    try:
        if birak:
            bag.execute(text("SELECT pg_advisory_unlock(:k)"), {"k": KILIT_ANAHTARI})
        bag.close()
    except Exception:   # noqa: BLE001 — bırakılamayan kilit havuzda asılı kalmasın: bağlantı düşürülür (oturum kapanınca kilit kalkar)
        try:
            bag.invalidate()
        except Exception:   # noqa: BLE001
            pass


# ---------------------------------------------------------------------------- D13-E ADAYI: kritik (anlık) yolun teslim kuralı — varsayılan KAPALI
# DİKKAT: bu bölüm KRİTİK bildirim yolunun yeniden deneme kuralını değiştirir. İki bayrak da kapalıyken hiçbir satırı çalışmaz.
KONU_ONEK_KRITIK = "[PVQuant KRİTİK]"   # D13-09: yalnız PVQ_UYARI_KRITIK_KONU açıkken; «[PVQuant uyarı]» ile süzen posta kuralları bu öneki YAKALAMAZ


def teslim_durumu_etkin() -> bool:
    return os.environ.get("PVQ_UYARI_TESLIM_DURUMU", "kapali").strip().lower() in ("acik", "1", "true")


def kritik_konu_etkin() -> bool:
    return os.environ.get("PVQ_UYARI_KRITIK_KONU", "kapali").strip().lower() in ("acik", "1", "true")


def _anlik_teslim(r, sonuc: dict, ne: str) -> None:
    """Bugün (bayrak kapalı): gönderim işlevi yalnız doğru/yanlış döner → (a) sunucu mektubu KABUL ettikten sonra kapanışta (QUIT) hata olursa
    «gönderilemedi» sayılır ve aynı mektup bir saat sonra YENİDEN gider (D13-06); (b) alıcıların bir kısmı reddedilse bile «gönderildi» sayılır,
    ret hiçbir yerde görünmez. Aday kural:
      kabul    → gönderildi (kapanış hatası kabulü bozmaz; yeniden gönderilmez)
      kismi    → gönderildi sayılır (kabul eden alıcılara yeniden gönderilmez) AMA kayıt düşer: teslim='kismi', reddedilen_alici=n, durum
                 'uyari_kismi_teslim'. Reddedilen alıcıya kendiliğinden yeniden gönderim YOKTUR — adres düzeltilmelidir.
      belirsiz → başarılı GÖSTERİLMEZ: iş 'error' olur, durum yazılmaz, sonraki turda yeniden denenir (kritik uyarıda yinelenen mektup,
                 kaybolan mektuptan iyidir) — bugünkü kuralla aynı sonuç, ama günlükte «belirsiz» diye ayrışır.
      red      → bugünkü gibi: iş 'error', sonraki turda yeniden."""
    d, n = _teslim_sonucu(r)
    if d == "red":
        raise RuntimeError(f"{ne} gönderilemedi — SMTP/alıcı kontrol edin")
    if d == "belirsiz":
        raise RuntimeError(f"{ne}: teslim BELİRSİZ (gövde aktarıldı, sunucu yanıtı alınamadı) — başarılı sayılmadı, sonraki turda yeniden denenecek")
    sonuc["teslim"] = d
    if d == "kismi":
        sonuc["reddedilen_alici"] = n


# ---------------------------------------------------------------------------- D13.1-08: YENİ OLAY ile HATIRLATMANIN ayrılması — varsayılan KAPALI
# Kusur (tabanda da var): `karar` son gönderim zamanını olay kapandıktan sonra da TEKRAR_SAAT boyunca tutar; aynı imza bu sürede yeniden
# oluşursa «hatırlatma süresi dolmadı» sayılır ve bildirilmez. Bu bölüm yalnız PVQ_UYARI_YENI_OLAY açıkken çalışır; kapalıyken hiçbir satırı
# çalışmaz ve durum kaydına hiçbir anahtar eklenmez. Üreticinin (mod_c_izleme) kodları, düzeyleri ve eşikleri DEĞİŞMEZ.
#   · izleme imzası: GÜVENİLİR kapanış kanıtından (daha YENİ damgalı, yapılı, santrali değerlendirmiş bir hesapta uyarının bulunmaması) sonra
#     yeniden oluşursa yeni olaydır. Eski damgalı / eksik / boş / bilinmeyen hesap ve santralin hesaptan eksilmesi kanıt DEĞİLDİR.
#   · iş hatası: iki hata koşusu ARASINDA aynı işin aynı (TAM kimlikli) santralde başarılı koşusu varsa yeni olaydır. Hatanın iki saatlik
#     pencereden çıkması kanıt değildir.
#   · kritik düzeye yükselme: daha düşük düzeyde bildirilmiş (ya da günlük özetin dikkat düzeyinde izlediği) imza kritik olursa bekletilmez.
# Kesintisiz olayda 6 saat kuralı AYNEN sürer. Durum `sonuc_json.olay` içindedir; tam santral kimliği yazılmaz (yalnız geri döndürülemez özeti).
def yeni_olay_etkin() -> bool:
    return os.environ.get("PVQ_UYARI_YENI_OLAY", "kapali").strip().lower() in ("acik", "1", "true")


def kimlik_ozeti(plant_id) -> str:
    """Santral TAM kimliğinin geri döndürülemez özeti (sha256, 16 hane). Eşleme tam kimlik üzerinden yapılır ama kimlik durum kaydına,
    günlüğe ve mektuba YAZILMAZ. Santralsiz (küresel) iş = '-'."""
    if plant_id is None or str(plant_id).strip() in ("", "-"):
        return "-"
    return hashlib.sha256(("pvq-santral|" + str(plant_id).strip().lower()).encode()).hexdigest()[:16]


def _seviye(sg: dict) -> str:
    """Sinyalin düzeyi. İzleme sinyalinde `_izleme_oku` metni «[düzey] …» diye kurar (sinyal sözlüğünün biçimi değişmesin diye oradan okunur);
    jobs_log 'error' satırı = 'hata'."""
    if sg.get("tur") != "izleme":
        return "hata"
    m = re.match(r"\[([^\]\s]+)\]", str(sg.get("metin") or ""))
    return m.group(1) if m and m.group(1) != "None" else "bilinmiyor"


def _basari_arasi(s, job: str, plant_id, bas: dt.datetime, bit: dt.datetime) -> bool:
    """İki hata koşusu ARASINDA (bas < started < bit) aynı işin aynı TAM kimlikli santralde başarılı (status='ok') koşusu var mı.
    'atlandi' koşusu, başka işin ya da başka santralin başarısı kanıt değildir. Okunamazsa KANIT YOK sayılır."""
    try:
        return bool(s.execute(text("SELECT 1 FROM jobs_log WHERE status = 'ok' AND job = :j AND started > :a AND started < :b "
                                   "AND plant_id IS NOT DISTINCT FROM CAST(:p AS uuid) LIMIT 1 /* d131_basari_arasi */"),
                              {"j": job, "a": bas, "b": bit, "p": str(plant_id) if plant_id else None}).scalar())
    except Exception as e:   # noqa: BLE001
        print("[hizmet_uyari][basari_kaniti_hata]", type(e).__name__)
        return False


def _yeni_olay_is_hatalari(s, satirlar: list[dict], onceki: dict) -> dict:
    """Penceredeki hata satırlarını imza → {tam kimlik özeti: en yeni hata zamanı} olarak toplar ve önceki gözlemle karşılaştırır.
    Döner {"neden": {imza: 'yeniden' | 'baska_santral'}, "durum": yeni gözlem kaydı}. Yalnız tekilleme kaydı (gonderim) olan imzalar için
    karar üretir; kaydı olmayan imza zaten «yeni»dir. Önceki gözlemi olmayan imza (koruma yeni açıldı) için karar ÜRETMEZ."""
    olay = onceki.get("olay") if isinstance(onceki.get("olay"), dict) else {}
    once = olay.get("hata") if isinstance(olay.get("hata"), dict) else {}
    gonderim = onceki.get("gonderim") or {}
    simdiki: dict[str, dict[str, tuple]] = {}
    for r in satirlar:
        if r.get("started") is None:
            continue
        i, oz = imza(r), kimlik_ozeti(r.get("plant_id"))
        e = simdiki.setdefault(i, {})
        if oz not in e or r["started"] > e[oz][0]:
            e[oz] = (r["started"], r.get("plant_id"), r["job"])
    neden: dict[str, str] = {}
    durum: dict[str, dict] = {}
    for i, e in simdiki.items():
        eski = once.get(i) if isinstance(once.get(i), dict) else None
        durum[i] = dict(eski or {})
        for oz, (t, pid, job) in e.items():
            t_once = _zaman_coz(eski.get(oz)) if eski and eski.get(oz) else None
            if i in gonderim and eski is not None and i not in neden:
                if t_once is None:
                    neden[i] = "baska_santral"   # aynı kısa kod + aynı iş + aynı hata türü, ama BAŞKA tam kimlik: ayrı olay
                elif t > t_once and _basari_arasi(s, job, pid, t_once, t):
                    neden[i] = "yeniden"
            if t_once is None or t > t_once:
                durum[i][oz] = t.isoformat()
    for i, eski in once.items():   # penceresi kapanmış ama tekilleme kaydı süren imzanın gözlemi korunur (yeniden oluşunca karşılaştırılır)
        if i not in durum and i in gonderim and isinstance(eski, dict):
            durum[i] = dict(eski)
    return {"neden": neden, "durum": durum}


def _yeni_olay(sg: list[dict], onceki: dict, simdi: dt.datetime, k: dict, ham: dict | None, bilinen: bool, hata: dict, oz: dict | None,
               kn: dict) -> dict:
    """SAF (DB yok). `k["gonderilecek"]` listesine, 6 saat kuralının SUSTURDUĞU ama YENİ OLAY olan sinyalleri ekler. Döner: yeni olay durumu.
    D13.2-11: izleme uyarısının kapanış kanıtı `kn` (bkz. `_izleme_kaniti`) içinden gelir — «düzeldi» kararıyla AYNI kanıt."""
    from pvquant.services import izleme_ozet_service as ozs
    once = onceki.get("olay") if isinstance(onceki.get("olay"), dict) else {}
    gonderim_once = dict(onceki.get("gonderim") or {})
    kapali = {str(i): t for i, t in (once.get("kapali") or {}).items() if isinstance(t, str)} if isinstance(once.get("kapali"), dict) else {}
    seviye = {str(i): v for i, v in (once.get("seviye") or {}).items() if isinstance(v, str)} if isinstance(once.get("seviye"), dict) else {}
    hesap_once = _zaman_coz(once.get("hesap")) if once.get("hesap") else None
    gecerli = bool(bilinen) and isinstance(ham, dict) and ozs.hesap_gecerli(ham, True)[0]
    hz = _zaman_coz(ham.get("hesap_zamani")) if gecerli else None
    simdiki = {g["imza"] for g in sg}
    for i in kn["kapanan"]:   # D13.2-11: daha YENİ ve geçerli hesapta AYNI santral (TAM kimlik özeti) değerlendirilmiş, koşul giderilmiş
        if i in gonderim_once and i not in simdiki and i not in kapali:
            kapali[i] = simdi.isoformat()
    guncel = gecerli and (hesap_once is None or hz >= hesap_once)   # eski damgalı hesabın gösterdiği düzey gözlem sayılmaz
    yukselen = {st["imza"] for kp in ((oz or {}).get("kapsam") or {}).values() for st in kp["karar"].get("satirlar") or [] if st.get("durum") == "yukseldi"}
    zorla: dict[str, str] = {}
    for g in sg:
        i = g["imza"]
        if i not in gonderim_once:
            continue   # tekilleme kaydı yok: `karar` onu zaten «yeni» diye gönderiyor
        if g.get("tur") == "izleme":
            sv = _seviye(g)
            if i in kapali:
                zorla[i] = "yeniden"
            elif i in kn["baska"]:   # D13.2-11: aynı imza, ama uyarıyı şimdi taşıyan santral ÖNCEKİNDEN FARKLI (tam kimlik): ayrı olay
                zorla[i] = kn["baska"][i]
            elif sv == "kritik" and (i in yukselen or seviye.get(i) not in (None, "kritik")):
                zorla[i] = "yukseldi"
            elif sv != "kritik" and guncel:
                seviye[i] = sv   # kritik olmayan düzeyde GÖZLENDİ: sonraki kritik yeni bir yükselmedir (gönderim gerektirmez)
        elif i in hata["neden"]:
            zorla[i] = hata["neden"][i]
    if zorla:
        mevcut = {x["imza"]: x for x in k["gonderilecek"]}
        ilk_once = onceki.get("ilk") or {}
        k["gonderilecek"] = [({**g, "hatirlatma": False, "onceki_gonderim": gonderim_once.get(g["imza"]), "ilk_gonderim": ilk_once.get(g["imza"]),
                               "olay": zorla[g["imza"]]} if g["imza"] in zorla else mevcut[g["imza"]]) for g in sg if g["imza"] in zorla or g["imza"] in mevcut]
    hesap = max([t for t in (hesap_once, hz if guncel else None) if t is not None], default=None)
    return {"hesap": hesap.isoformat() if hesap else None, "kapali": kapali, "seviye": seviye, "hata": hata["durum"], "zorla": zorla, "izleme": kn["kayit"]}


def _olay_durumu(yo: dict, sonuc: dict, gonderilenler: list[dict]) -> dict:
    """Tur sonunda yazılacak `olay` kaydı. Kayıtlar tekilleme (gonderim) kaydıyla birlikte yaşar ve onunla birlikte düşer (sınırsız büyümez)."""
    for g in gonderilenler:   # bu turda GERÇEKTEN giden mektup: bildirilen düzey kaydedilir, kapanış kaydı tüketilir
        yo["seviye"][g["imza"]] = _seviye(g)
        yo["kapali"].pop(g["imza"], None)
    yasayan = sonuc.get("gonderim") or {}
    acik = set(sonuc.get("aktif") or [])   # D13.2-11: izleme kaydı, uyarı etkin (ya da açık tutulan) olduğu sürece ve tekilleme kaydıyla birlikte yaşar
    return {"surum": 2, "hesap": yo["hesap"], "kapali": {i: t for i, t in yo["kapali"].items() if i in yasayan},
            "seviye": {i: v for i, v in yo["seviye"].items() if i in yasayan}, "hata": {i: v for i, v in yo["hata"].items() if i in yasayan},
            "izleme": {i: v for i, v in (yo.get("izleme") or {}).items() if i in yasayan or i in acik}}


# ---------------------------------------------------------------------------- D13.2-11: KRİTİK izleme uyarısında «düzeldi» yalnız DOĞRULANMIŞ kapanışla
# PVQ_UYARI_YENI_OLAY korumasının İÇİNDEDİR (varsayılan KAPALI): kapalıyken bu bölümün hiçbir satırı çalışmaz, durum kaydına anahtar eklenmez.
# Kusur (D13.1 R4; tabanda da var): kritik uyarı verilen santral sonraki hesapta YOKSA — yalnız başka bir santral değerlendirildiyse, ilk 8
# hanesi aynı olan başka bir santral değerlendirildiyse ya da hesap boş / eksik / eski damgalıysa — eski yol «düzeldi — aktif uyarı kalmadı»
# der. Yama 08 bunu kapanış kanıtı saymıyor ama mektubu da engellemiyordu; kanıtı kimliğin ilk 8 hanesiyle aradığı için aynı kısa kodlu
# başka santralin sağlıklı sonucunu kapanış sayıyor, uyarı dönünce sahte «yeniden oluştu» diyordu.
# Kural (kapanış VE yeniden oluşma kararı AYNI kanıta dayanır): uyarı, görüldüğü hesaptan daha YENİ ve geçerli bir hesapta, uyarıyı taşıyan
# santral(ler) TAM kimlik özetiyle bulunup koşulun giderildiği santral girdisinden OKUNUYORSA kapanmıştır. Aksi hâlde:
#   · düzeyi KRİTİK olan uyarı AÇIK kalır (`aktif` listesinde taşınır): «düzeldi» mektubu gitmez, kapanış kaydı da yazılmaz;
#   · taşınan uyarı mektup ÜRETMEZ (eksik gözlemden alarm ya da hatırlatma yok); tekilleme kaydı ve ilk bildirim zamanı korunur → sinyal geri
#     gelince ilk bildirimin 6 saatlik süresi işler ve süre dolmuşsa OLAĞAN hatırlatma gider;
#   · DOGRULANAMAYAN_AZAMI_GUN boyunca doğrulanamayan kayıt «düzeldi» DENMEDEN bırakılır (iş kaydında `dogrulanamayan_birakilan`);
#   · kritik OLMAYAN anlık yol uyarıları bu yamanın kapsamında değildir (eski davranış); yalnız yeniden oluşma kanıtları tam kimliğe geçer.
# Üreticinin kodları, düzeyleri, eşikleri ve imza sözleşmesi (iş|santral8|kod) DEĞİŞMEZ; veritabanı şeması ve gönderim kuralları DEĞİŞMEZ.
# Durum: `sonuc_json.olay.izleme` = {imza: {"s": [tam kimlik özetleri], "h": uyarının görüldüğü son hesabın damgası, "k": kritik mi,
# "d": doğrulanamadığı ilk an, "n": neden kodu}}. Tam santral kimliği ve alıcı adresi yazılmaz.
DOGRULANAMAYAN_AZAMI_GUN = BEKLEYEN_AZAMI_GUN   # sınırlı saklama (yeni iş politikası DEĞİL: yama 04'teki mevcut süre; karar kullanıcıda)
GECMIS_AZAMI_SATIR = 40                         # kaynak hesabı ararken okunan en çok izleme satırı (yalnız koruma açılışındaki eski kayıtlar için)


def _kosul_durumu(kod: str, s) -> str:
    """Santralin BU hesaptaki girdisine göre uyarı koşulu: 'var' (sürüyor) | 'yok' (giderildiği OLUMLU olarak okunuyor) | 'bilinmiyor'.
    Uyarının listede bulunmaması tek başına kanıt değildir: girdi okunamıyorsa (değerlendirme eksik) ya da gözlem boşsa durum bilinmez.
    Koşulu girdiden okunabilen kod: c_onaysiz_servis (üreticinin kuralının aynası: Mod C servis edilmiş VE onay kaydı açık değil) →
    'yok' = onay kaydı AÇIK, ya da son 7 günde servis GÖZLENMİŞ ve içinde Mod C yok; hiç servis kaydı yoksa (boş gözlem) 'bilinmiyor'.
    Öteki kodlarda santralin hesapta değerlendirilmiş olması 'yok' sayılır (yama 08'deki kural; yalnız kimlik eşlemesi tamlaştı)."""
    if not isinstance(s, dict):
        return "bilinmiyor"
    if kod == "c_onaysiz_servis":
        modlar, onay = s.get("servis_modlari_7g"), s.get("santral_onay")
        if isinstance(onay, dict) and onay.get("durum") == "acik":
            return "yok"
        if not isinstance(modlar, dict) or not modlar:
            return "bilinmiyor"
        return "var" if "C" in modlar else "yok"
    return "yok"


def _izleme_tasiyicilari(ham: dict, imza_: str) -> list[str]:
    """Geçerli bir hesapta `imza_` uyarısını TAŞIYAN santrallerin tam kimlik özetleri (sıralı). İmza kimliğin yalnız ilk 8 hanesini taşır
    (üretici sözleşmesi; değişmedi): önce kısa kodu uyan santraller alınır; koşulu girdiden okunabilen kodda yalnız koşulu GÖSTEREN
    santraller kalır. Hiçbiri göstermiyorsa (çelişkili girdi ya da genel kod) kısa kodu uyanların HEPSİ taşıyıcı sayılır (tutucu: kapanış
    hepsinin olumlu değerlendirilmesini ister)."""
    p = str(imza_).split("|")
    if len(p) != 3:
        return []
    uyan = [x for x in (ham.get("santraller") or []) if isinstance(x, dict) and x.get("id") and str(x["id"])[:8] == p[1]]
    gosteren = [x for x in uyan if _kosul_durumu(p[2], x) == "var"]
    return sorted({kimlik_ozeti(x["id"]) for x in (gosteren or uyan)})


def _izleme_gecmisi(s, sg: list[dict], onceki: dict, simdi: dt.datetime) -> dict:
    """Koruma açılmadan ÖNCE (ya da yama 11'den önceki durumla) etkin olan, şimdi sinyali görünmeyen ve korumanın kaydı bulunmayan izleme
    imzalarının KAYNAK hesabını jobs_log'dan çözer: imzayı içeren en yeni `mod_c_izleme` sonucundan düzeyi ve taşıyan santral(ler)in tam
    kimlik özetini okur. Böylece açılış turunda da kapanış ancak kanıtla verilir. Kaynağı bulunamayan kayıt BELİRSİZDİR: hiçbir santrale
    kendiliğinden eşlenmez (taşıyıcısız kalır → kapanışı doğrulanamaz); düzeyi yama 08 kaydında «kritik değil» diye yazılı değilse kritik
    OLABİLİR sayılır ve açık tutulur. Günlük özetin izlediği imzalar özetin kendi kanıt kuralına bırakılır. Sorgu yalnız aranan kayıt varken
    çalışır. Döner {imza: {"s", "h", "k"}}."""
    from pvquant.services import izleme_ozet_service as ozs
    once = onceki.get("olay") if isinstance(onceki.get("olay"), dict) else {}
    kayit = once.get("izleme") if isinstance(once.get("izleme"), dict) else {}
    seviye = once.get("seviye") if isinstance(once.get("seviye"), dict) else {}
    simdiki = {g["imza"] for g in sg}
    aktif_once = onceki.get("izleme_aktif") if onceki.get("izleme_aktif") is not None else [i for i in (onceki.get("aktif") or []) if _izleme_imzasi_mi(i)]
    ozette = ({i for d in _ozet_kapsam_durumlari(onceki).values() if isinstance(d, dict) for i in list(d.get("imzalar") or {}) + list(d.get("tasinan") or {})}
              if ozet_etkin() else set())
    aranan = [i for i in aktif_once if _izleme_imzasi_mi(i) and i not in simdiki and i not in kayit and i not in ozette]
    if not aranan:
        return {}
    rows = s.execute(text("SELECT sonuc_json FROM jobs_log WHERE job = 'mod_c_izleme' AND sonuc_json IS NOT NULL AND started >= :a AND started <= :s "
                          "ORDER BY started DESC LIMIT :n /* d132_izleme_gecmisi */"),
                     {"a": simdi - dt.timedelta(days=DOGRULANAMAYAN_AZAMI_GUN), "s": simdi, "n": GECMIS_AZAMI_SATIR}).mappings().all()
    out: dict[str, dict] = {}
    for r in rows:
        d = r["sonuc_json"]
        try:
            d = d if isinstance(d, dict) else (json.loads(d) if isinstance(d, str) else None)
        except ValueError:
            d = None
        if not isinstance(d, dict) or not isinstance(d.get("uyarilar"), list):
            continue
        gecerli = ozs.hesap_gecerli(d, True)[0]
        for u in d["uyarilar"]:
            i = str(u.get("imza")) if isinstance(u, dict) and u.get("imza") else None
            if i in aranan and i not in out:   # satırlar yeniden eskiye: ilk bulunan = imzayı içeren EN YENİ hesap
                out[i] = {"s": _izleme_tasiyicilari(d, i) if gecerli else [], "h": d["hesap_zamani"] if gecerli else None, "k": u.get("seviye") == "kritik"}
        if len(out) == len(aranan):
            break
    for i in aranan:
        if i not in out:   # kaynak hesap bulunamadı: belirsiz eski kayıt
            out[i] = {"s": [], "h": None, "k": seviye.get(i) in (None, "kritik")}
    return out


def _kapanis_engeli(imza_: str, v: dict, ham, gecerli: bool, guncel: bool, hz) -> str | None:
    """Sinyali görünmeyen uyarının kapandığı bu hesapla DOĞRULANABİLİYOR mu. None = doğrulandı; aksi hâlde neden kodu (yalnız iş kaydı için)."""
    if not isinstance(ham, dict):
        return "izleme_bilinmiyor"       # son izleme sonucu okunamadı / pencerede satır yok
    if not gecerli:
        return "hesap_gecersiz"          # damgasız, eksik (santral ya da uyarı listesi yok) ya da boş hesap
    h0 = _zaman_coz(v.get("h")) if v.get("h") else None
    if not v.get("s") or h0 is None:
        return "kimlik_belirsiz"         # uyarıyı taşıyan santralin tam kimliği hiç gözlenmedi (belirsiz eski kayıt): kendiliğinden eşleme YOK
    if not guncel or hz <= h0:
        return "eski_hesap"              # uyarının görüldüğü hesaptan daha yeni DEĞİL (aynı ya da eski damga)
    girdi: dict[str, dict] = {}
    for x in ham["santraller"]:
        if isinstance(x, dict) and x.get("id"):
            girdi.setdefault(kimlik_ozeti(x["id"]), x)
    if any(o not in girdi for o in v["s"]):
        return "santral_yok"             # santral (TAM kimlik) bu hesapta değerlendirilmedi; aynı kısa kodlu başka santral onun yerine GEÇMEZ
    kod = str(imza_).split("|")[2]
    if not all(_kosul_durumu(kod, girdi[o]) == "yok" for o in v["s"]):
        return "degerlendirme_eksik"     # girdi okunamıyor, gözlem boş ya da koşulun sürdüğünü gösteriyor (uyarı listesiyle çelişkili)
    return None


def _izleme_kaniti(sg: list[dict], onceki: dict, simdi: dt.datetime, ham: dict | None, gecmis: dict | None) -> dict:
    """SAF (DB yok). İzleme uyarılarının olay kayıtlarını günceller ve sinyali GÖRÜNMEYEN her kayıt için kapanış kanıtını tartar.
    Döner: kayit (yeni `olay.izleme`), kapanan (kapanışı doğrulanan imzalar: `_yeni_olay` bunları kapanış kanıtı sayar), tasinan (kapanışı
    doğrulanamayan KRİTİK imzalar: açık tutulur), birakilan (süresi dolan; «düzeldi» denmez), baska (aynı imzayı şimdi BAŞKA santral taşıyor)."""
    from pvquant.services import izleme_ozet_service as ozs
    once = onceki.get("olay") if isinstance(onceki.get("olay"), dict) else {}
    kayit = {str(i): {a: b for a, b in v.items() if a in ("s", "h", "k", "d", "n")} for i, v in (once.get("izleme") or {}).items()
             if isinstance(v, dict)} if isinstance(once.get("izleme"), dict) else {}
    for i, v in (gecmis or {}).items():
        kayit.setdefault(i, dict(v))
    hesap_once = _zaman_coz(once.get("hesap")) if once.get("hesap") else None
    gecerli = isinstance(ham, dict) and ozs.hesap_gecerli(ham, True)[0]
    hz = _zaman_coz(ham.get("hesap_zamani")) if gecerli else None
    guncel = gecerli and (hesap_once is None or hz >= hesap_once)   # eski damgalı hesap ne gözlem ne kanıttır
    gonderim_once = onceki.get("gonderim") or {}
    simdiki, baska = set(), {}
    for g in sg:
        if g.get("tur") != "izleme":
            continue
        i = g["imza"]
        simdiki.add(i)
        eski = kayit.get(i) or {}
        kritik = _seviye(g) == "kritik"
        yeni = {"s": [str(o) for o in eski.get("s") or []], "h": eski.get("h"), "k": kritik if (guncel or not eski) else bool(eski.get("k"))}
        if guncel:
            tas = _izleme_tasiyicilari(ham, i)
            if kritik and yeni["s"] and tas and not set(yeni["s"]) & set(tas) and i in gonderim_once:
                baska[i] = "baska_santral"   # bildirilen santral(ler)in HİÇBİRİ şimdi taşıyıcı değil: kritik koşul başka bir santralde
            yeni["s"], yeni["h"] = sorted(set(yeni["s"]) | set(tas)), ham["hesap_zamani"]
        kayit[i] = yeni   # olay yine GÖZLENİYOR: «doğrulanamadı» işareti (d, n) düşer, saklama süresi yeniden başlar
    kapanan, tasinan, birakilan = [], [], []
    for i in [x for x in kayit if x not in simdiki]:
        v = kayit[i]
        neden = _kapanis_engeli(i, v, ham, gecerli, guncel, hz)
        if neden is None:
            kapanan.append(i)
            del kayit[i]
            continue
        if not v.get("k"):
            continue   # kritik değil: açık tutulmaz (eski davranış); kayıt, yeniden oluşma kanıtı için tekilleme kaydıyla birlikte yaşar
        ilk = _zaman_coz(v.get("d")) if v.get("d") else None
        if ilk is not None and (simdi - ilk) > dt.timedelta(days=DOGRULANAMAYAN_AZAMI_GUN):
            birakilan.append(i)
            del kayit[i]
            continue
        v["d"], v["n"] = (v["d"] if ilk is not None else simdi.isoformat()), neden
        tasinan.append(i)
    return {"kayit": kayit, "kapanan": kapanan, "tasinan": tasinan, "birakilan": birakilan, "baska": baska}


# ---------------------------------------------------------------------------- D13.3-12 (R16): koruma hesabı BOZULURSA kritik durum korunur
# Yama 08/11'in bilinçli seçimi «koruma hata verirse o tur eski davranış sürer» idi; eski davranış ise tam da korumanın engellediği yanlış
# «düzeldi — aktif uyarı kalmadı» mektubudur (D13.2 R16: kanıt işlevi ya da geçmiş sorgusu bir turda hata verince yanlış «düzeldi» gitti ve
# olay kaydı o turda yazılmadığı için kayboldu). Bu bölüm yalnız PVQ_UYARI_YENI_OLAY AÇIKKEN ve koruma o turda istisna verdiyse çalışır:
#   · önceki turda etkin olan, şimdi sinyali görünmeyen ve KRİTİK olduğu kayıtlı (ya da düzeyi hiç kaydedilmemiş = kritik OLABİLİR) izleme
#     uyarısı AÇIK taşınır: «düzeldi» mektubu gitmez, tekilleme kaydı ve ilk bildirim zamanı korunur (6 saatlik hatırlatma süresi bozulmaz);
#   · taşınan uyarı mektup ÜRETMEZ; etkin sinyaller `karar`ın olağan yolundan gider (yeni kritik sinyal ENGELLENMEZ);
#   · kapandığı ÖNCEDEN doğrulanmış (kayıtlı) bir uyarı bu turda geri geldiyse ya da kayıtlı düzeyi kritik değilken kritik olduysa, bu yalnız
#     kayıttan okunur ve beklemeden bildirilir (kanıt hesabı gerekmez);
#   · önceki `olay` kaydı KAYBOLMAZ: aynen taşınır; kanıt geri geldiğinde kapanış o kayıttan doğrulanır ve TEK «düzeldi» gider.
# Kritik olmadığı kayıtlı uyarılar ve iş hataları bu turda eski davranıştadır (yama 11 kapsamıyla aynı sınır). Günlük özetin izlediği
# imzalar özetin kendi kanıt kuralındadır. Bu yardımcı da hata verirse en tutucu yola düşülür: önceki bütün izleme imzaları taşınır.
def _koruma_hatasinda_tasi(sg: list[dict], onceki: dict, k: dict) -> dict:
    """SAF. `k` üzerinde yerinde çalışır. Döner {"tasinan": açık taşınan kritik imzalar, "zorla": {imza: 'yeniden' | 'yukseldi'}}."""
    simdiki = {g["imza"] for g in sg}
    aktif_once = onceki.get("izleme_aktif") if onceki.get("izleme_aktif") is not None else [i for i in (onceki.get("aktif") or []) if _izleme_imzasi_mi(i)]
    tasinan: list[str] = []
    zorla: dict[str, str] = {}
    try:
        once = onceki.get("olay") if isinstance(onceki.get("olay"), dict) else {}
        kayit = once.get("izleme") if isinstance(once.get("izleme"), dict) else {}
        seviye = once.get("seviye") if isinstance(once.get("seviye"), dict) else {}
        kapali = once.get("kapali") if isinstance(once.get("kapali"), dict) else {}
        ozette = ({i for d in _ozet_kapsam_durumlari(onceki).values() if isinstance(d, dict) for i in list(d.get("imzalar") or {}) + list(d.get("tasinan") or {})}
                  if ozet_etkin() else set())
        for i in aktif_once:
            if not _izleme_imzasi_mi(i) or i in simdiki or i in ozette:
                continue
            v = kayit.get(i)
            kritik = bool(v.get("k")) if isinstance(v, dict) and "k" in v else seviye.get(i) in (None, "kritik")
            if kritik:
                tasinan.append(i)
        gonderim_once = onceki.get("gonderim") or {}
        for g in sg:   # yalnız KAYITTAN okunan yeni olaylar (kanıt hesabı gerektirmez)
            i = g["imza"]
            if g.get("tur") != "izleme" or i not in gonderim_once:
                continue
            if isinstance(kapali.get(i), str):
                zorla[i] = "yeniden"
            elif _seviye(g) == "kritik" and seviye.get(i) not in (None, "kritik"):
                zorla[i] = "yukseldi"
    except Exception as e:   # noqa: BLE001 — en tutucu yol: önceki bütün izleme imzaları açık taşınır, yeni olay zorlanmaz
        print("[hizmet_uyari][yeni_olay_hata]", type(e).__name__, _suz(e))
        tasinan, zorla = [i for i in aktif_once if _izleme_imzasi_mi(i) and i not in simdiki], {}
    for i in tasinan:
        if i not in k["aktif"]:
            k["aktif"].append(i); k["izleme_aktif"].append(i)
        if i in (onceki.get("gonderim") or {}) and i not in k["gonderim"]:
            k["gonderim"][i] = onceki["gonderim"][i]
            if i in (onceki.get("ilk") or {}):
                k["ilk"][i] = onceki["ilk"][i]
    if tasinan:
        k["duzeldi"] = False
    if zorla:
        mevcut = {x["imza"]: x for x in k["gonderilecek"]}
        ilk_once, gonderim_once = onceki.get("ilk") or {}, onceki.get("gonderim") or {}
        k["gonderilecek"] = [({**g, "hatirlatma": False, "onceki_gonderim": gonderim_once.get(g["imza"]), "ilk_gonderim": ilk_once.get(g["imza"]),
                               "olay": zorla[g["imza"]]} if g["imza"] in zorla else mevcut[g["imza"]]) for g in sg if g["imza"] in zorla or g["imza"] in mevcut]
    return {"tasinan": tasinan, "zorla": zorla}


def _olay_tasi(onceki: dict, sonuc: dict, yo_tasinan: dict, gonderilenler: list[dict], simdi: dt.datetime) -> None:
    """Koruma bu turda hesaplanamadı: önceki `olay` kaydı AYNEN taşınır (kaybolursa sonraki turda kapanış kanıtı ve yeniden oluşma kaydı
    yeniden kurulamaz). Bu turda GERÇEKTEN giden mektubun kapanış kaydı tüketilir ve bildirilen düzeyi yazılır (aynı yeni olay iki kez
    bildirilmesin); açık taşınan kritik uyarıya «doğrulanamadı» işareti düşer (saklama süresi bu andan sayılır). Önceki kayıt yoksa
    (koruma ilk açıldığı turda bozulduysa) kayıt yazılmaz: sonraki sağlam tur, yama 11'in açılış kuralıyla kaynak hesabı geçmişten çözer."""
    once = onceki.get("olay") if isinstance(onceki.get("olay"), dict) else None
    if once is None:
        return
    try:
        olay = json.loads(json.dumps(once, default=str))
        for ad in ("kapali", "seviye", "hata", "izleme"):
            if not isinstance(olay.get(ad), dict):
                olay[ad] = {}
        for g in gonderilenler:
            olay["seviye"][g["imza"]] = _seviye(g)
            olay["kapali"].pop(g["imza"], None)
        for i in yo_tasinan["tasinan"]:
            v = olay["izleme"].get(i)
            if isinstance(v, dict) and not v.get("d"):
                v["d"], v["n"] = simdi.isoformat(), "koruma_hatasi"
        sonuc["olay"] = olay
    except Exception as e:   # noqa: BLE001 — kayıt kopyalanamıyorsa özgün kayıt aynen yazılır
        print("[hizmet_uyari][yeni_olay_hata]", type(e).__name__, _suz(e))
        sonuc["olay"] = once


def _anlik_atfi(imza_: str, kapsam_kime: str, anlik: dict):
    """Özetteki «önem düzeyi değişti» satırı için: bu alıcıya bu turda anlık mektup gitti mi? → 'bu_tur' | ('once', zaman) | 'yok' | 'baska_alici'."""
    if (kapsam_kime or "").strip() != (anlik.get("kime") or "").strip():
        return "baska_alici"   # anlık mektup yalnız işletme alıcısına gider; başka kapsamın özeti ona yönlendiremez
    if imza_ in anlik.get("gonderilen", ()):
        return "bu_tur"
    son = (anlik.get("onceki") or {}).get(imza_)
    return ("once", son) if son else "yok"
