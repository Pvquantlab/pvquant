"""P6 V2 — 6.5 toplu santral ve üyelik yükleme (servis).

Akış: dosya → sütun eşleme → ÖNİZLEME (hiçbir şey yazmaz: saf doğrulama + mevcut üyelik servisinin denetimleri geri alınan bir işlemde) → kullanıcı onayı →
ATOMİK yazım (bütün satırlar tek işlemde; bir satır hata verirse hiçbir şey yazılmaz). Onayda dosya, kapsam ve veri sürümü yeniden hesaplanır; önizlemeden
beri bir şey değiştiyse yeni önizleme istenir. Aynı dosya aynı portföye ikinci kez işlenmez. Ham dosya saklanmaz (özet ve satır sonuçları saklanır).
Üyelik kuralları (ay başı, çakışma, katılımcı tutarlılığı, toplayıcı giriş koşulları, geçmiş düzeltme) mevcut `portfoy_varlik_service` ile uygulanır."""
from __future__ import annotations

import hashlib
import json
from datetime import date

import pandas as pd
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from pvquant.db import tenant_baglami
from pvquant.ext.platform import p6_toplu as pt
from pvquant.services import portfoy_varlik_service as pv
from pvquant.zaman import PIYASA_TZ  # tek tanım: pvquant.zaman (saat dilimi bekçisi, v2.599)



class TopluHata(ValueError):
    """Doğrulama hatası (API 422)."""


class TopluYetki(PermissionError):
    """Rol yetersiz (API 403)."""


class TopluCakisma(RuntimeError):
    """Önizleme eskidi, dosya zaten işlendi ya da eşzamanlı yükleme (API 409)."""


class _GeriAl(Exception):
    pass


def _bugun(g: date | None) -> date:
    return g or pd.Timestamp.now(tz=PIYASA_TZ).date()


def _rol(aktor: dict | None) -> str:
    if not aktor or not aktor.get("sub") or aktor.get("role") not in ("editor", "admin"):
        raise TopluYetki("Toplu yüklemeyi editör ya da yönetici yapar.")
    return str(aktor["role"])


def baglam_kur(tenant_id, portfoy_id: str, santral_esleme: dict | None = None, yeni_kayit=None) -> dict:
    """Saf doğrulamanın ihtiyaç duyduğu kuruluş içi kayıtlar + veri sürümü (portföy, kuruluş, santral ve üyelik satırlarının özeti)."""
    with tenant_baglami(tenant_id) as s:
        p = s.execute(text("SELECT id, ad, tur, gecerli_bas, gecerli_bit FROM portfoy WHERE id = CAST(:p AS uuid)"), {"p": str(portfoy_id)}).first()
        if p is None:
            raise LookupError("portföy bulunamadı")
        kur = [dict(r._mapping) for r in s.execute(text("SELECT id, ad, tur, epias_kodu FROM kurulus WHERE aktif ORDER BY id"))]
        pls = s.execute(text("SELECT id, name, capacity_kwp, ac_limit_kw, params_json FROM plants WHERE NOT archived ORDER BY id")).fetchall()
        uy = [dict(r._mapping) for r in s.execute(text(
            "SELECT id, plant_id, gecerli_bas, gecerli_bit, onay_durumu FROM portfoy_uyelik WHERE portfoy_id = CAST(:p AS uuid) "
            "AND onay_durumu NOT IN ('reddedildi','geri_cekildi') ORDER BY id"), {"p": str(portfoy_id)})]
    santraller = []
    for r in pls:
        pj = r.params_json if isinstance(r.params_json, dict) else (json.loads(r.params_json) if r.params_json else {})
        kw = r.ac_limit_kw or r.capacity_kwp or 0.0
        santraller.append({"id": str(r.id), "ad": r.name, "uevcb": (str(pj.get("uevcb")).strip() or None) if pj.get("uevcb") else None,
                           "katilimci": (str(pj.get("piyasa_katilimcisi")).strip() or None) if pj.get("piyasa_katilimcisi") else None, "mw": float(kw) / 1000.0})
    ham = json.dumps({"p": [str(p.id), p.ad, p.tur, str(p.gecerli_bas), str(p.gecerli_bit)], "k": [[str(k["id"]), k["epias_kodu"], k["tur"]] for k in kur],
                      "s": [[x["id"], x["uevcb"], x["katilimci"], x["mw"]] for x in santraller],
                      "u": [[str(u["id"]), str(u["plant_id"]), str(u["gecerli_bas"]), str(u["gecerli_bit"]), u["onay_durumu"]] for u in uy]}, ensure_ascii=False, sort_keys=True)
    return {"portfoy": {"id": str(p.id), "ad": p.ad, "tur": p.tur, "gecerli_bas": p.gecerli_bas, "gecerli_bit": p.gecerli_bit},
            "kuruluslar": [{**k, "id": str(k["id"])} for k in kur], "santraller": santraller,
            "uyelikler": [{"plant_id": str(u["plant_id"]), "gecerli_bas": u["gecerli_bas"], "gecerli_bit": u["gecerli_bit"]} for u in uy],
            "santral_esleme": dict(santral_esleme or {}), "yeni_kayit": sorted({str(x) for x in (yeni_kayit or [])}),
            "veri_surumu": hashlib.sha256(ham.encode("utf-8")).hexdigest()[:24]}


def _kilit(s, tenant_id, portfoy_id) -> None:
    """Aynı portföye eşzamanlı toplu yazım sıraya girer (işlem sonuna kadar)."""
    s.execute(text("SELECT pg_advisory_xact_lock(hashtext(:k))"), {"k": f"p6_aktarim:{tenant_id}:{portfoy_id}"})


def _satir_yaz(s, tenant_id, portfoy_id: str, satir: dict, aktor: dict, g: date) -> dict:
    """Tek satırı AÇIK işlemde yazar: (istenirse) yeni santral kaydı + mevcut servis gövdesiyle üyelik. Hata → PortfoyHatasi."""
    d = satir["degerler"]; plant_id = satir["plant_id"]; yeni_santral = None
    if satir["eslesme"] == "yeni":
        kw = float(pt.sayi_coz(d["ac_mw"])) * 1000.0
        pj = {k: v for k, v in {"uevcb": d["uevcb"], "piyasa_katilimcisi": d["katilimci"]}.items() if v}
        try:
            plant_id = str(s.execute(text(
                "INSERT INTO plants(tenant_id, name, lat, lon, tz, capacity_kwp, ac_limit_kw, params_json) VALUES(CAST(:t AS uuid), :n, :la, :lo, :tz, :c, :ac, CAST(:pj AS jsonb)) RETURNING id"),
                {"t": str(tenant_id), "n": d["santral_adi"], "la": float(pt.sayi_coz(d["enlem"])), "lo": float(pt.sayi_coz(d["boylam"])), "tz": PIYASA_TZ,
                 "c": float(pt.sayi_coz(d["dc_kwp"])), "ac": kw, "pj": json.dumps(pj, ensure_ascii=False)}).scalar())
        except IntegrityError as e:
            if "plants_tenant" in str(e.orig):
                raise pv.PortfoyHatasi(f"«{d['santral_adi']}» adında bir santral zaten var; mevcut kayda eşleyin ya da farklı bir ad yazın") from None
            raise
        yeni_santral = plant_id
    b = date.fromisoformat(d["baslangic"]); e = date.fromisoformat(d["bitis_haric"]) if d["bitis_haric"] else None
    uid, uyarilar, gecmis, ut, kk = pv._uyelik_ekle_s(s, tenant_id, portfoy_id, plant_id, b, e, "beyan", "beyan", None, None,
                                                      f"Toplu yükleme, satır {satir['no']}", aktor, None, g)
    return {"no": satir["no"], "uyelik_id": str(uid), "plant_id": plant_id, "yeni_santral": yeni_santral, "uyarilar": uyarilar, "gecmis_duzeltme": gecmis,
            "uzlastirma_turu": ut, "katilimci_kodu": kk, "gecerli_bas": b.isoformat(), "gecerli_bit": e.isoformat() if e else None}


def _hazirla(tenant_id, portfoy_id, icerik: bytes, dosya_adi, esleme, santral_esleme, yeni_kayit) -> dict:
    try:
        okuma = pt.dosya_oku(icerik, dosya_adi)
    except pt.DosyaHatasi as e:
        raise TopluHata(str(e)) from None
    es = pt.esleme_kur(okuma["basliklar"], esleme)
    baglam = baglam_kur(tenant_id, portfoy_id, santral_esleme, yeni_kayit)
    ko = pt.kapsam_ozeti(okuma["sha256"], portfoy_id, es["esleme"], baglam["santral_esleme"], baglam["yeni_kayit"], baglam["veri_surumu"])
    satirlar = pt.dogrula(pt.satirlari_cozumle(okuma, es), baglam) if es["tamam"] else []
    return {"okuma": okuma, "es": es, "baglam": baglam, "kapsam_ozeti": ko, "satirlar": satirlar}


def _kota_denetimi(tenant_id, satirlar: list[dict]) -> list[str]:
    """Yeni santral kaydı kotası mevcut abonelik servisiyle. Zorlama kipinde hata, uyarı kipinde uyarı döner."""
    n = sum(1 for s in satirlar if s["durum"] == "gecerli" and s["eslesme"] == "yeni")
    if not n:
        return []
    from pvquant.services import yetki_service
    try:
        h = yetki_service.kapi_hukmu(tenant_id, alan="santral", artis=n, yazma=True)
    except LookupError:
        h = None
    if h is None:
        return []
    if yetki_service.zorlama_kipi() == "zorla":
        for s in satirlar:
            if s["durum"] == "gecerli" and s["eslesme"] == "yeni":
                s["hatalar"].append(h["mesaj"]); s["durum"] = "hatali"; s["islem"] = None
        return []
    return [h["mesaj"]]


def _satir_gorunumu(s: dict) -> dict:
    return {"no": s["no"], "durum": s["durum"], "islem": s["islem"], "eslesme": s["eslesme"], "plant_id": s["plant_id"], "kurulus_id": s["kurulus_id"],
            "hatalar": list(s["hatalar"]), "uyarilar": list(s["uyarilar"]), "degerler": s["degerler"]}


def onizle(tenant_id, aktor: dict, portfoy_id: str, icerik: bytes, dosya_adi: str | None = None, esleme: dict | None = None,
           santral_esleme: dict | None = None, yeni_kayit=None, bugun: date | None = None) -> dict:
    """Önizleme. KALICI KAYIT YAZMAZ: mevcut servis denetimleri tek işlemde denenir ve işlem geri alınır."""
    _rol(aktor); g = _bugun(bugun)
    h = _hazirla(tenant_id, portfoy_id, icerik, dosya_adi, esleme, santral_esleme, yeni_kayit)
    okuma, es, baglam, satirlar = h["okuma"], h["es"], h["baglam"], h["satirlar"]
    ust = {"portfoy_id": str(portfoy_id), "portfoy": baglam["portfoy"]["ad"], "portfoy_turu": baglam["portfoy"]["tur"], "dosya_adi": okuma["dosya_adi"],
           "dosya_sha256": okuma["sha256"], "bicim": okuma["bicim"], "basliklar": okuma["basliklar"], "esleme": es["esleme"], "taninmayan_sutunlar": es["taninmayan"],
           "alanlar": [{"kod": a, "ad": pt.ALAN_AD[a], "zorunlu": a in pt.ZORUNLU} for a in pt.ALANLAR], "veri_surumu": baglam["veri_surumu"], "kapsam_ozeti": h["kapsam_ozeti"],
           "santraller": [{"id": p["id"], "ad": p["ad"], "uevcb": p["uevcb"]} for p in baglam["santraller"]], "yazildi": 0}
    if not es["tamam"]:
        return {**ust, "durum": "esleme_gerekli", "eksik_alanlar": es["eksik"], "eksik_adlari": es["eksik_adlari"], "esleme_hatalari": es["hatalar"], "satirlar": [],
                "ozet": {"satir": len(okuma["satirlar"]), "gecerli": 0, "hatali": 0, "hata_satirlari": [], "yeni_santral": 0, "uyari": 0, "yazilabilir": False},
                "not": "Zorunlu sütunlar eşlenmeden satırlar doğrulanmaz."}
    uyarilar = _kota_denetimi(tenant_id, satirlar)
    # mevcut servisin denetimleri (çakışma, katılımcı, toplayıcı giriş koşulu, geçmiş düzeltme, DB kısıtları): deneme işlemi, sonunda GERİ ALINIR
    try:
        with pv._yazma_baglami(tenant_id, aktor) as s:
            _kilit(s, tenant_id, portfoy_id)
            for satir in satirlar:
                if satir["durum"] != "gecerli":
                    continue
                kayit = s.begin_nested()
                try:
                    r = _satir_yaz(s, tenant_id, str(portfoy_id), satir, aktor, g)
                    kayit.commit()
                    satir["uyarilar"] += [u for u in r["uyarilar"] if u not in satir["uyarilar"]]
                except (pv.PortfoyHatasi, IntegrityError) as e:
                    kayit.rollback()
                    satir["hatalar"].append(str(pv._db_hatasi(e)) if isinstance(e, IntegrityError) else str(e)); satir["durum"] = "hatali"; satir["islem"] = None
            raise _GeriAl()
    except _GeriAl:
        pass
    oz = pt.ozet(satirlar)
    return {**ust, "durum": "hazir" if oz["yazilabilir"] else "hatali", "satirlar": [_satir_gorunumu(s) for s in satirlar], "ozet": oz, "uyarilar": uyarilar,
            "not": ("Önizleme hiçbir kayıt yazmadı. Onaylarsanız bütün satırlar tek işlemde yazılır; üyelikler «onay bekliyor» açılır ve ikinci yöneticinin doğrulamasını bekler."
                    if oz["yazilabilir"] else "Önizleme hiçbir kayıt yazmadı. Hatalı satır varken onay verilemez; düzeltme dosyasını indirip düzeltin ve yeniden yükleyin.")}


def duzeltme_dosyasi(tenant_id, aktor: dict, portfoy_id: str, icerik: bytes, dosya_adi=None, esleme=None, santral_esleme=None, yeni_kayit=None, bugun=None) -> str:
    """Satır bazlı hata iletileriyle düzeltme CSV'si (önizlemeyle aynı sonuç; yazmaz)."""
    o = onizle(tenant_id, aktor, portfoy_id, icerik, dosya_adi, esleme, santral_esleme, yeni_kayit, bugun)
    okuma = pt.dosya_oku(icerik, dosya_adi)
    satirlar = [{"no": s["no"], "durum": s["durum"], "hatalar": s["hatalar"], "uyarilar": s["uyarilar"]} for s in o["satirlar"]]
    return pt.duzeltme_csv(okuma, satirlar)


def onayla(tenant_id, aktor: dict, portfoy_id: str, icerik: bytes, kapsam_ozeti: str, dosya_adi: str | None = None, esleme: dict | None = None,
           santral_esleme: dict | None = None, yeni_kayit=None, bugun: date | None = None) -> dict:
    """Kullanıcı onayıyla ATOMİK yazım. Önizlemedeki `kapsam_ozeti` aynen gelmeli; dosya, eşleme ya da veri sürümü değiştiyse 409 (yeni önizleme)."""
    _rol(aktor); g = _bugun(bugun)
    o = onizle(tenant_id, aktor, portfoy_id, icerik, dosya_adi, esleme, santral_esleme, yeni_kayit, g)
    if o["durum"] == "esleme_gerekli":
        raise TopluHata("Sütun eşleme eksik; önce önizlemeyi tamamlayın.")
    if o["kapsam_ozeti"] != (kapsam_ozeti or ""):
        raise TopluCakisma("Önizlemeden sonra dosya, eşleme ya da kayıtlar değişti; yeni önizleme alın.")
    if not o["ozet"]["yazilabilir"]:
        raise TopluHata(f"Hatalı satır var ({o['ozet']['hatali']}); hiçbir kayıt yazılmadı. Düzeltme dosyasını indirip düzeltin.")
    h = _hazirla(tenant_id, portfoy_id, icerik, dosya_adi, esleme, santral_esleme, yeni_kayit)
    sonuclar: list[dict] = []
    try:
        with pv._yazma_baglami(tenant_id, aktor) as s:
            _kilit(s, tenant_id, portfoy_id)
            onceki = s.execute(text("SELECT id, onay_zamani FROM p6_aktarim WHERE portfoy_id = CAST(:p AS uuid) AND dosya_sha256 = :d AND durum = 'onaylandi'"),
                               {"p": str(portfoy_id), "d": h["okuma"]["sha256"]}).first()
            if onceki is not None:
                raise TopluCakisma("Bu dosya bu portföye daha önce işlendi; aynı dosya ikinci kez yazılmaz.")
            # kilit alındıktan SONRA veri sürümü yeniden okunur: eşzamanlı başka yükleme araya girdiyse önizleme eskimiştir
            if baglam_kur(tenant_id, portfoy_id, santral_esleme, yeni_kayit)["veri_surumu"] != o["veri_surumu"]:
                raise TopluCakisma("Önizlemeden sonra kayıtlar değişti; yeni önizleme alın.")
            for satir in h["satirlar"]:
                sonuclar.append(_satir_yaz(s, tenant_id, str(portfoy_id), satir, aktor, g))      # herhangi bir hata → işlem tümüyle geri alınır
            aid = s.execute(text(
                "INSERT INTO p6_aktarim(tenant_id, portfoy_id, dosya_sha256, dosya_adi, satir_sayisi, hata_sayisi, kapsam_ozeti, onizleme_json, sonuc_json, durum, olusturan_id, "
                "onaylayan_id, onay_zamani) VALUES(CAST(:t AS uuid), CAST(:p AS uuid), :d, :ad, :n, 0, :ko, CAST(:oj AS jsonb), CAST(:sj AS jsonb), 'onaylandi', CAST(:a AS uuid), "
                "CAST(:a AS uuid), now()) RETURNING id"),
                {"t": str(tenant_id), "p": str(portfoy_id), "d": h["okuma"]["sha256"], "ad": h["okuma"]["dosya_adi"], "n": len(sonuclar), "ko": o["kapsam_ozeti"],
                 "oj": json.dumps({"esleme": o["esleme"], "ozet": o["ozet"], "veri_surumu": o["veri_surumu"]}, ensure_ascii=False),
                 "sj": json.dumps({"uyelikler": [x["uyelik_id"] for x in sonuclar], "yeni_santraller": [x["yeni_santral"] for x in sonuclar if x["yeni_santral"]]}),
                 "a": str(aktor["sub"])}).scalar()
    except IntegrityError as e:   # aynı dosyanın eşzamanlı ikinci onayı (tekil dizin) ya da DB kısıtı
        if "p6_aktarim_tek_onay" in str(getattr(e, "orig", e)):
            raise TopluCakisma("Bu dosya bu portföye daha önce işlendi; aynı dosya ikinci kez yazılmaz.") from None
        raise TopluHata(str(pv._db_hatasi(e))) from None
    except pv.CakismaHatasi as e:
        raise TopluCakisma(str(e)) from None
    except pv.PortfoyHatasi as e:
        if "p6_aktarim_tek_onay" in str(e):
            raise TopluCakisma("Bu dosya bu portföye daha önce işlendi; aynı dosya ikinci kez yazılmaz.") from None
        raise TopluHata(f"Yazım durduruldu, hiçbir kayıt yazılmadı: {e}") from None
    # işlem tamamlandı: denetim izi ve yeni santrallerin ilk künyesi (yardımcı kayıtlar)
    for x in sonuclar:
        pv._iz("uyelik_ekle", tenant_id, aktor, "portfoy_uyelik", x["uyelik_id"], {"portfoy_id": str(portfoy_id), "plant_id": x["plant_id"], "gecerli_bas": x["gecerli_bas"],
                                                                                  "gecerli_bit": x["gecerli_bit"], "kaynak": "beyan", "dogrulama": "beyan", "uzlastirma_turu": x["uzlastirma_turu"],
                                                                                  "katilimci_kodu": x["katilimci_kodu"], "uyarilar": x["uyarilar"], "toplu_aktarim": str(aid)})
        if x["yeni_santral"]:
            try:
                from pvquant.services import santral_kunye_service
                satir = next(s for s in h["satirlar"] if s["no"] == x["no"])
                santral_kunye_service.ilk_surum(tenant_id, x["yeni_santral"], dc_kwp=float(pt.sayi_coz(satir["degerler"]["dc_kwp"])), ac_kw=float(pt.sayi_coz(satir["degerler"]["ac_mw"])) * 1000.0)
            except Exception as e:   # noqa: BLE001 — künye yardımcıdır; santral ve üyelik kaydı düşmez
                print("[p6][toplu] ilk künye yazılamadı:", type(e).__name__)
    return {"aktarim_id": str(aid), "durum": "onaylandi", "yazildi": len(sonuclar), "yeni_santral": sum(1 for x in sonuclar if x["yeni_santral"]),
            "uyelikler": [{"no": x["no"], "uyelik_id": x["uyelik_id"], "plant_id": x["plant_id"], "onay_durumu": "bekliyor", "uyarilar": x["uyarilar"]} for x in sonuclar],
            "dosya_sha256": h["okuma"]["sha256"], "not": "Üyelikler «onay bekliyor» durumunda açıldı; doğrulama ikinci yöneticidedir."}


def gecmis(tenant_id, portfoy_id: str, n: int = 20) -> list[dict]:
    with tenant_baglami(tenant_id) as s:
        rows = s.execute(text("SELECT id, dosya_adi, dosya_sha256, satir_sayisi, durum, onay_zamani, sonuc_json FROM p6_aktarim WHERE portfoy_id = CAST(:p AS uuid) "
                              "ORDER BY olusturma_zamani DESC LIMIT :n"), {"p": str(portfoy_id), "n": max(1, min(int(n), 100))}).fetchall()
    return [{"id": str(r.id), "dosya_adi": r.dosya_adi, "dosya_sha256": r.dosya_sha256, "satir": r.satir_sayisi, "durum": r.durum,
             "onay_zamani": r.onay_zamani.isoformat() if r.onay_zamani else None, "yazilan_uyelik": len((r.sonuc_json or {}).get("uyelikler", []))} for r in rows]
