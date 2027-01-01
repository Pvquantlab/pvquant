"""P6 V2 — 6.2 portföy KGÜP/EAK (servis). Tek santral üretimi DEĞİŞMEZ: bu servis girdileri onunla AYNI SIRAYLA kurar
(`kgup_service.kaynak_kosu_df` → `kgup_service.eak_etkin` − `olay_service.saatlik_etki`) ve `program_uret` çağrısından ÖNCE ham seriyi denetler
(`ext/platform/p6_program.py`). Tek santral akışı bu servisi çağırmaz; yeni zamanlanmış iş yoktur.

Kayıt: her çalışma sonucu `p6_program_kaydi` tablosuna YALNIZ EKLEME olarak yazılır (tür «calisma»); indirilen her dosya AYNI kayıttan üretilir ve indirme izi
(tür «indirme») düşer. Bildirilen program kullanıcının yüklediği dosyadan, önizleme ve onayla, yeni SÜRÜM olarak eklenir (tür «bildirilen»); eski sürüm ezilmez.
Piyasa sistemine iletim yoktur; durum en çok «indirildi» olur."""
from __future__ import annotations

import hashlib
import json
from datetime import date, datetime, timedelta

import pandas as pd
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from pvquant.db import tenant_baglami
from pvquant.ext.platform import p6_k1
from pvquant.ext.platform import p6_program as pp
from pvquant.services import p6_saat_service, p6_uye_veri
from pvquant.zaman import PIYASA_TZ  # tek tanım: pvquant.zaman (saat dilimi bekçisi, v2.599)

YAZAN_ROLLER = ("editor", "admin")
TPYS_PORTFOY_TURLERI = ("toplayici",)   # dağıtımdan bağlı lisanssız santral yalnız toplayıcı portföyünün biriminde programa girer
DOSYA_TURLERI = ("zip", "calisma_csv", "calisma_xlsx", "ceyrek_csv", "kgup", "eak", "kontrol")


class ProgramYok(LookupError):
    pass


class ProgramYetki(PermissionError):
    pass


def varsayilan_gun(simdi: datetime | None = None) -> date:
    """Yarın — piyasa gününe göre (Türkiye saati), sunucunun UTC takvimine göre değil."""
    t = pd.Timestamp(simdi) if simdi is not None else pd.Timestamp.now(tz=PIYASA_TZ)
    t = t.tz_localize(PIYASA_TZ) if t.tz is None else t.tz_convert(PIYASA_TZ)
    return (t + pd.Timedelta(days=1)).date()


def _rol(aktor: dict | None) -> None:
    if (aktor or {}).get("role") not in YAZAN_ROLLER:
        raise ProgramYetki("Bu işlem için düzenleme yetkisi gerekir.")


def _portfoy(tenant_id, portfoy_id) -> dict:
    with tenant_baglami(tenant_id) as s:
        r = s.execute(text("SELECT id, ad, tur FROM portfoy WHERE id = CAST(:p AS uuid)"), {"p": str(portfoy_id)}).first()
    if r is None:
        raise ProgramYok("portföy bulunamadı")
    return {"id": str(r.id), "ad": r.ad, "tur": r.tur}


def _saatlik_mw(df: pd.DataFrame, gun: date, kolon: str = "kw") -> list[float | None]:
    """Koşu satırları (ts_utc, kW) → teslim gününün 24 saati (TSİ) için MW; olmayan saat None (0 DEĞİL)."""
    out: list[float | None] = [None] * 24
    if df is None or df.empty:
        return out
    ts = pd.to_datetime(df["ts_utc"], utc=True).dt.tz_convert(PIYASA_TZ)
    for t, v in zip(ts, df[kolon], strict=True):
        if t.date() == gun and t.minute == 0 and v is not None and not pd.isna(v):
            out[t.hour] = float(v) / 1000.0
    return out


def uye_girdileri(tenant_id, aktor: dict | None, portfoy: dict, gun: date, bugun: date | None = None) -> list[dict]:
    """Her üye için saf denetimin girdisi. Yerel üyede tek santral yolunun girdileri aynen okunur; başka kuruluşun santralinde program yalnız BUGÜN etkin, onaylı
    ve «tahmin» alanını kapsayan erişim izniyle, her okumada kapıdan geçerek alınır. Veri yoksa üye «eksik»tir; 0 yazılmaz."""
    from pvquant.services import kgup_service, olay_service
    from pvquant.services import portfoy_varlik_service as pv
    from pvquant.services import santral_kunye_service as sk
    bugun = bugun or pd.Timestamp.now(tz=PIYASA_TZ).date()
    izinler = p6_uye_veri.izin_haritasi(tenant_id, portfoy["id"], bugun)
    out = []
    for u in pv.uyeler(tenant_id, portfoy["id"], gun):
        if u.get("archived"):
            continue
        pj = u.get("params_json") or {}
        pid = str(u["plant_id"])
        plant = {"id": pid, "capacity_kwp": float(u["capacity_kwp"] or 0.0), "ac_limit_kw": u.get("ac_limit_kw"), "uevcb": pj.get("uevcb"), "params_json": pj}
        kunye = sk.guncel(tenant_id, pid, gun)
        kunye_kod = (kunye or {}).get("uevcb_kod")
        uevcb = kunye_kod or pj.get("uevcb") or None
        dogrulama = (kunye or {}).get("dogrulama") if kunye_kod else ("beyan" if uevcb else None)
        segment = u.get("segment")
        tpys = True; sorumlu = None
        if segment == "lisanssiz_dagitim" and portfoy.get("tur") not in TPYS_PORTFOY_TURLERI:
            tpys = False; sorumlu = (str(pj.get("gts_toplayici_adi")).strip() or None) if pj.get("gts_toplayici_adi") else None
        eak = kgup_service.eak_etkin(plant, gun)
        etki = olay_service.saatlik_etki(tenant_id, plant, gun)
        olay = {int(h): {"toplam_mw": float(v["toplam_kw"]) / 1000.0, "gerekce": {g: float(kw) / 1000.0 for g, kw in (v.get("gerekce") or {}).items()}}
                for h, v in (etki.get("saatler") or {}).items()}
        df, kosu = kgup_service.kaynak_kosu_df(tenant_id, pid, gun)
        veri = {"tur": "yerel", "neden": None}; kgup_mw: list[float | None]
        if kosu is not None:
            kgup_mw = _saatlik_mw(df, gun)
            kosu = {"kaynak": "kuruluşun kendi tahmini", "yayin_zamani": kosu["run_at"], "kesim": kosu["kesim"], "mod": kosu["mode"]}
        else:
            kgup_mw = [None] * 24
            iz = izinler.get(pid)
            if iz is not None and "tahmin" in set(iz["alanlar"]):
                from pvquant.services import p6_erisim_service as es
                try:
                    t = es.oku(tenant_id, aktor or {}, iz["id"], "tahmin", gun, gun + timedelta(days=1), eylem="okuma", gun=bugun)
                    tdf = pd.DataFrame([{"ts_utc": r["ts_utc"], "kw": r["p50_kw"]} for r in t["satirlar"]])
                    kgup_mw = _saatlik_mw(tdf, gun) if not tdf.empty else [None] * 24
                    if all(x is None for x in kgup_mw):
                        veri = {"tur": "yok", "neden": "erişim izniyle okunan günde tahmin yok", "izin_id": iz["id"]}
                    else:
                        veri = {"tur": "erisim_izni", "neden": None, "izin_id": iz["id"], "izin_surumu": iz["surum"]}
                        kosu = {"kaynak": "santral sahibinin tahmini (erişim izniyle)", "yayin_zamani": t.get("yayin_zamani"), "kesim": None, "mod": None}
                except es.ErisimReddi as hata:
                    veri = {"tur": "yok", "neden": str(hata), "izin_id": iz["id"]}
            elif iz is not None:
                veri = {"tur": "yok", "neden": "erişim izni tahmin alanını kapsamıyor", "izin_id": iz["id"]}
            else:
                veri = {"tur": "yok", "neden": "bu gün için son bildirim saatinden önce yayımlanmış tahmin yok"}
        out.append({"plant_id": pid, "ad": u["santral"], "uevcb": uevcb, "uevcb_dogrulama": dogrulama, "segment": segment,
                    "kurulu_guc_mw": plant["capacity_kwp"] / 1000.0, "ac_mw": (float(u["ac_limit_kw"]) / 1000.0 if u.get("ac_limit_kw") else None),
                    "eak": eak, "olay": olay, "kgup_mw": kgup_mw, "veri": veri, "kosu": kosu, "uyelik_onay": u.get("onay_durumu"), "tpys": tpys, "sorumlu": sorumlu,
                    "yon": "uretim", "gece_saatleri": kgup_service.eak_gece(u, gun)})   # 01.01.2027: gece saatlerinde EAK 0 (tek santral yoluyla aynı hesap)
    return out


def hazirla(tenant_id, aktor: dict | None, portfoy_id, gun: date | None = None, topluluk: dict | None = None, simdi: datetime | None = None) -> dict:
    """Seçilen teslim günü için portföy KGÜP/EAK çalışma sonucu. HİÇBİR ŞEY YAZMAZ."""
    p = _portfoy(tenant_id, portfoy_id)
    g = gun or varsayilan_gun(simdi)
    t = pd.Timestamp(simdi) if simdi is not None else pd.Timestamp.now(tz=PIYASA_TZ)
    t = t.tz_localize(PIYASA_TZ) if t.tz is None else t.tz_convert(PIYASA_TZ)
    girdiler = uye_girdileri(tenant_id, aktor, p, g, bugun=t.date())
    saatler = p6_saat_service.gorunum(tenant_id, p["id"], g)
    son = pd.Timestamp(saatler["secili"]["an_tsi"])
    saatler["simdi_tsi"] = t.isoformat(timespec="minutes")
    saatler["son_saat_gecti"] = bool(t > son)
    saatler["uyari"] = "Gün öncesi son saat geçti; dosya yine üretilebilir, bildirimin kabulü sizin sisteminizdedir." if t > son else None
    k = p6_k1.kural_kimligi(g)
    s = pp.sonuc_kur(girdiler, g, portfoy=p, topluluk=topluluk,
                     baglam={"saatler": saatler, "kural": {"surum": k["surum"], "surum_tam": k["surum_tam"], "sicil_sha16": k["sicil_sha16"]},
                             "hesap_zamani": t.tz_convert("UTC").isoformat(timespec="seconds"), "kayit_surumu": "kaydedilmedi"})
    s["icerik_ozeti"] = pp.icerik_ozeti(s)
    return s


def _kilit(s, tenant_id, portfoy_id, gun: date, tur: str) -> None:
    anahtar = int.from_bytes(hashlib.sha256(f"p6-program:{tenant_id}:{portfoy_id}:{gun.isoformat()}:{tur}".encode()).digest()[:8], "big", signed=True)
    s.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": anahtar})


def _sonraki_surum(s, portfoy_id, gun: date, tur: str) -> int:
    return int(s.execute(text("SELECT COALESCE(max(surum), 0) + 1 FROM p6_program_kaydi WHERE portfoy_id = CAST(:p AS uuid) AND gun = :g AND tur = :t"),
                         {"p": str(portfoy_id), "g": gun, "t": tur}).scalar())


def kaydet(tenant_id, aktor: dict, portfoy_id, gun: date | None = None, topluluk: dict | None = None, simdi: datetime | None = None) -> dict:
    """Çalışma sonucunu yeni SÜRÜM olarak ekler. Aynı içerik (aynı girdi, aynı sonuç) son sürümle özdeşse yeni satır açılmaz (yinelenen istek güvenlidir).
    Kırpma, sınırlama ya da düzeltilmiş revizyon üretmez: engelli sonuç engelli olarak kaydedilir."""
    _rol(aktor)
    s_ = hazirla(tenant_id, aktor, portfoy_id, gun, topluluk, simdi)
    g = date.fromisoformat(s_["gun"])
    with tenant_baglami(tenant_id, aktor.get("sub")) as s:
        _kilit(s, tenant_id, portfoy_id, g, "calisma")
        son = s.execute(text("SELECT id, surum, meta_json FROM p6_program_kaydi WHERE portfoy_id = CAST(:p AS uuid) AND gun = :g AND tur = 'calisma' ORDER BY surum DESC LIMIT 1"),
                        {"p": str(portfoy_id), "g": g}).first()
        if son is not None and (son.meta_json or {}).get("icerik_ozeti") == s_["icerik_ozeti"]:
            return {"kayit_id": str(son.id), "surum": int(son.surum), "durum": s_["durum"], "tekrar": True, "gun": s_["gun"], "ozet": pp.ozet(s_)}
        surum = _sonraki_surum(s, portfoy_id, g, "calisma")
        s_["baglam"]["kayit_surumu"] = surum
        durum = {"tamam": "tamam", "kismi": "kismi"}.get(s_["durum"], "engelli")
        kid = s.execute(text("INSERT INTO p6_program_kaydi(tenant_id, portfoy_id, gun, tur, surum, durum, icerik_json, meta_json, olusturan_id) VALUES(CAST(:t AS uuid), CAST(:p AS uuid), "
                             ":g, 'calisma', :s, :d, CAST(:i AS jsonb), CAST(:m AS jsonb), CAST(:a AS uuid)) RETURNING id"),
                        {"t": str(tenant_id), "p": str(portfoy_id), "g": g, "s": surum, "d": durum, "i": json.dumps(s_, ensure_ascii=False, default=str),
                         "m": json.dumps({"icerik_ozeti": s_["icerik_ozeti"], "ozet": pp.ozet(s_), "topluluk": topluluk, "sonuc_durumu": s_["durum"]}, ensure_ascii=False),
                         "a": str(aktor["sub"])}).scalar()
    return {"kayit_id": str(kid), "surum": surum, "durum": s_["durum"], "tekrar": False, "gun": s_["gun"], "ozet": pp.ozet(s_)}


def kayitlar(tenant_id, portfoy_id, gun: date | None = None, n: int = 30) -> list[dict]:
    """Çalışma kayıtları (en yeni önce) ve indirme durumu. Durum «taslak» ya da «indirildi»dir; kabul anlamı taşıyan bir durum YOKTUR.
    Bağımsız denetim (P22): «indirildi» yalnız düzenleyici ya da yöneticinin indirmesiyle oluşur; izleyicinin indirmesi ize yazılır ama durumu ve sayacı değiştirmez."""
    with tenant_baglami(tenant_id) as s:
        rows = s.execute(text(
            "SELECT k.id, k.gun, k.surum, k.durum, k.meta_json, k.olusturma_zamani, "
            "(SELECT count(*) FROM p6_program_kaydi i WHERE i.portfoy_id = k.portfoy_id AND i.gun = k.gun AND i.tur = 'indirme' AND i.meta_json->>'kayit_id' = k.id::text AND COALESCE(i.meta_json->>'indiren_rol', 'editor') IN ('editor', 'admin')) AS indirme, "
            "(SELECT max(i.olusturma_zamani) FROM p6_program_kaydi i WHERE i.portfoy_id = k.portfoy_id AND i.gun = k.gun AND i.tur = 'indirme' AND i.meta_json->>'kayit_id' = k.id::text AND COALESCE(i.meta_json->>'indiren_rol', 'editor') IN ('editor', 'admin')) AS son_indirme "
            "FROM p6_program_kaydi k WHERE k.portfoy_id = CAST(:p AS uuid) AND k.tur = 'calisma' AND (CAST(:g AS date) IS NULL OR k.gun = CAST(:g AS date)) "
            "ORDER BY k.gun DESC, k.surum DESC LIMIT :n"), {"p": str(portfoy_id), "g": gun, "n": max(1, min(int(n), 200))}).fetchall()
    return [{"kayit_id": str(r.id), "gun": r.gun.isoformat(), "surum": int(r.surum), "durum": (r.meta_json or {}).get("sonuc_durumu") or r.durum, "ozet": (r.meta_json or {}).get("ozet"),
             "olusturma_zamani": r.olusturma_zamani.isoformat(), "indirme_sayisi": int(r.indirme or 0), "son_indirme": r.son_indirme.isoformat() if r.son_indirme else None,
             "dosya_durumu": pp.DURUM_INDIRILDI if r.indirme else "taslak"} for r in rows]


def kayit(tenant_id, portfoy_id, kayit_id) -> dict:
    with tenant_baglami(tenant_id) as s:
        r = s.execute(text("SELECT id, gun, surum, durum, icerik_json, olusturma_zamani FROM p6_program_kaydi WHERE id = CAST(:k AS uuid) AND portfoy_id = CAST(:p AS uuid) AND tur = 'calisma'"),
                      {"k": str(kayit_id), "p": str(portfoy_id)}).first()
    if r is None:
        raise ProgramYok("çalışma kaydı bulunamadı")
    return {"kayit_id": str(r.id), "gun": r.gun.isoformat(), "surum": int(r.surum), "olusturma_zamani": r.olusturma_zamani.isoformat(), "sonuc": r.icerik_json}


def dosya(tenant_id, aktor: dict | None, portfoy_id, kayit_id, tur: str, uevcb: str | None = None, kismi: bool = False) -> dict:
    """Dosyayı KAYITTAKİ anlık görüntüden üretir (yeniden hesap yok): API yanıtı, ekran ve dosya aynı kayıttan gelir. İndirme izi düşer; durum «indirildi» olur.
    Döner {"icerik": bayt, "ad", "tur_mime", "sha256", "etiket"}. Tamamlanmamış portföyde kurum dosyası verilmez (ProgramEngeli)."""
    if tur not in DOSYA_TURLERI:
        raise pp.ProgramHatasi("tur " + " | ".join(DOSYA_TURLERI) + " olmalı")
    k = kayit(tenant_id, portfoy_id, kayit_id); s_ = k["sonuc"]; gun = s_["gun"]
    if tur == "zip":
        b = pp.zip_yaz(s_, kismi=bool(kismi)); ad = f"PVQuant_KGUP_EAK_{gun}_s{k['surum']}" + ("_KISMI" if s_["durum"] != "tamam" else "") + ".zip"; mime = "application/zip"; etiket = pp.ETIKET_KURUM
    elif tur == "calisma_csv":
        b = pp.calisma_csv(s_); ad = f"PVQuant_calisma_{gun}_s{k['surum']}.csv"; mime = "text/csv; charset=utf-8"; etiket = pp.ETIKET_CALISMA
    elif tur == "calisma_xlsx":
        b = pp.calisma_xlsx(s_); ad = f"PVQuant_calisma_{gun}_s{k['surum']}.xlsx"; mime = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"; etiket = pp.ETIKET_CALISMA
    elif tur == "ceyrek_csv":
        if not any(u["durum"] == "tamam" for u in s_["uyeler"]):
            raise pp.ProgramEngeli("15 dakikalık hazırlık için denetimi geçen üye yok.")
        b = pp.ceyrek_csv(s_); ad = f"PVQuant_15dk_hazirlik_{gun}_s{k['surum']}.csv"; mime = "text/csv; charset=utf-8"; etiket = pp.ETIKET_CEYREK
    elif tur == "kontrol":
        b = pp.kontrol_listesi(s_).encode("utf-8"); ad = f"KONTROL_{gun}_s{k['surum']}.txt"; mime = "text/plain; charset=utf-8"; etiket = pp.ETIKET_CALISMA
    else:
        birim = next((x for x in s_["birimler"] + ([s_["topluluk"]] if s_.get("topluluk") else []) if x["uevcb"] == (uevcb or "")), None)
        if birim is None:
            raise ProgramYok("birim bu kayıtta yok")
        if not birim["dosyalar"]:
            raise pp.ProgramEngeli("Bu birim için tamamlanmış dosya yok: " + " ".join(e["metin"] for e in birim["engeller"]))
        if birim["tur"] == "topluluk" and s_["topluluk"]["durum"] != "tamam":
            raise pp.ProgramEngeli("Topluluk dosyası üretilmedi.")
        d = birim["dosyalar"][tur]; b = d["icerik"].encode("utf-8"); ad = d["ad"]; mime = "text/csv; charset=utf-8"; etiket = pp.ETIKET_KURUM
    sha = hashlib.sha256(b).hexdigest()
    g = date.fromisoformat(gun)
    rol = str((aktor or {}).get("role") or ""); isleyen = rol in YAZAN_ROLLER      # bağımsız denetim (P22): izleyici indirmesi «indirildi» durumu üretmez
    with tenant_baglami(tenant_id, (aktor or {}).get("sub")) as s:
        _kilit(s, tenant_id, portfoy_id, g, "indirme")
        s.execute(text("INSERT INTO p6_program_kaydi(tenant_id, portfoy_id, gun, tur, surum, durum, dosya_sha256, icerik_json, meta_json, olusturan_id) VALUES(CAST(:t AS uuid), "
                       "CAST(:p AS uuid), :g, 'indirme', :s, :d, :sha, '{}'::jsonb, CAST(:m AS jsonb), CAST(:a AS uuid))"),
                  {"t": str(tenant_id), "p": str(portfoy_id), "g": g, "s": _sonraki_surum(s, portfoy_id, g, "indirme"),
                   "d": {"tamam": "tamam", "kismi": "kismi"}.get(s_["durum"], "engelli"), "sha": sha,
                   "m": json.dumps({"kayit_id": k["kayit_id"], "kayit_surumu": k["surum"], "dosya_turu": tur, "uevcb": uevcb, "ad": ad, "durum": pp.DURUM_INDIRILDI if isleyen else "izleyici_indirmesi", "kismi": bool(kismi),
                                    "indiren_rol": rol or None},
                                   ensure_ascii=False), "a": (str(aktor["sub"]) if (aktor or {}).get("sub") else None)})
        islendi = isleyen or bool(s.execute(text("SELECT 1 FROM p6_program_kaydi i WHERE i.portfoy_id = CAST(:p AS uuid) AND i.gun = :g AND i.tur = 'indirme' AND i.meta_json->>'kayit_id' = :k "
                                                 "AND COALESCE(i.meta_json->>'indiren_rol', 'editor') IN ('editor', 'admin') LIMIT 1"), {"p": str(portfoy_id), "g": g, "k": k["kayit_id"]}).first())
    return {"icerik": b, "ad": ad, "tur_mime": mime, "sha256": sha, "etiket": etiket, "durum": pp.DURUM_INDIRILDI if islendi else "taslak"}


# ------------------------------------------------------------------------------------------------ bildirilen program
def _birim_haritasi(tenant_id, portfoy: dict, gun: date) -> dict[str, list[str]]:
    """Portföyün o günkü UEVÇB kodu → üye adları (kod metindir). Adla eşleme yapılmaz; aynı adlı iki üye ayrı kodlarla ayrı birimdir."""
    from pvquant.services import portfoy_varlik_service as pv
    from pvquant.services import santral_kunye_service as sk
    out: dict[str, list[str]] = {}
    for u in pv.uyeler(tenant_id, portfoy["id"], gun):
        if u.get("archived"):
            continue
        kod = (sk.guncel(tenant_id, u["plant_id"], gun) or {}).get("uevcb_kod") or (u.get("params_json") or {}).get("uevcb")
        if kod:
            out.setdefault(str(kod).strip(), []).append(u["santral"])
    return out


def bildirilen_onizle(tenant_id, portfoy_id, gun: date, icerik: bytes, dosya_adi: str | None = None, esleme: dict | None = None, uevcb: str | None = None,
                      birim: str | None = None, versiyon: str | None = None) -> dict:
    """Önizleme. HİÇBİR ŞEY YAZMAZ."""
    p = _portfoy(tenant_id, portfoy_id)
    okuma = pp.bildirilen_oku(icerik, dosya_adi)
    o = pp.bildirilen_dogrula(okuma, gun, _birim_haritasi(tenant_id, p, gun), esleme, (uevcb or "").strip() or None, (birim or "").strip().lower() or None,
                              (versiyon or "").strip() or None)
    o["portfoy"] = p
    return o


def bildirilen_onayla(tenant_id, aktor: dict, portfoy_id, gun: date, icerik: bytes, kapsam_ozeti: str, dosya_adi: str | None = None, esleme: dict | None = None,
                      uevcb: str | None = None, birim: str | None = None, versiyon: str | None = None) -> dict:
    """Kullanıcı onayıyla yeni SÜRÜM ekler. Önizlemedeki `kapsam_ozeti` aynen gelmeli. Aynı dosya aynı güne ikinci kez yazılmaz (ilk kaydın sürümü döner).
    Eski sürümler değişmez ve silinmez."""
    _rol(aktor)
    o = bildirilen_onizle(tenant_id, portfoy_id, gun, icerik, dosya_adi, esleme, uevcb, birim, versiyon)
    if o["kapsam_ozeti"] != (kapsam_ozeti or ""):
        raise pp.ProgramEngeli("Önizlemeden sonra dosya, eşleme ya da üyeler değişti; yeni önizleme alın.")
    if o["durum"] != "gecerli":
        raise pp.ProgramHatasi(f"Dosyada {len(o['hatalar'])} hata var; hiçbir kayıt yazılmadı.")
    sha = o["dosya"]["sha256"]
    try:
        with tenant_baglami(tenant_id, aktor.get("sub")) as s:
            _kilit(s, tenant_id, portfoy_id, gun, "bildirilen")
            onceki = s.execute(text("SELECT id, surum FROM p6_program_kaydi WHERE portfoy_id = CAST(:p AS uuid) AND gun = :g AND tur = 'bildirilen' AND dosya_sha256 = :d"),
                               {"p": str(portfoy_id), "g": gun, "d": sha}).first()
            if onceki is not None:
                return {"kayit_id": str(onceki.id), "surum": int(onceki.surum), "tekrar": True, "durum": "onaylandi", "gun": gun.isoformat(),
                        "not": f"Bu dosya bu güne zaten sürüm {int(onceki.surum)} olarak kayıtlı; ikinci kez yazılmadı."}
            surum = _sonraki_surum(s, portfoy_id, gun, "bildirilen")
            kid = s.execute(text("INSERT INTO p6_program_kaydi(tenant_id, portfoy_id, gun, tur, surum, durum, dosya_sha256, icerik_json, meta_json, olusturan_id) VALUES(CAST(:t AS uuid), "
                                 "CAST(:p AS uuid), :g, 'bildirilen', :s, 'onaylandi', :d, CAST(:i AS jsonb), CAST(:m AS jsonb), CAST(:a AS uuid)) RETURNING id"),
                            {"t": str(tenant_id), "p": str(portfoy_id), "g": gun, "s": surum, "d": sha, "i": json.dumps(o["icerik"], ensure_ascii=False, default=str),
                             "m": json.dumps({"dosya": o["dosya"], "esleme": o["esleme"], "uyarilar": o["uyarilar"], "etiket": pp.ETIKET_BILDIRILEN,
                                              "toplam_mwh": o["icerik"]["toplam_mwh"], "tam_kapsam": o["icerik"]["tam_kapsam"]}, ensure_ascii=False),
                             "a": str(aktor["sub"])}).scalar()
    except IntegrityError:
        raise pp.ProgramEngeli("Bu dosya bu güne az önce kaydedildi; listeyi yenileyin.") from None
    return {"kayit_id": str(kid), "surum": surum, "tekrar": False, "durum": "onaylandi", "gun": gun.isoformat(), "toplam_mwh": o["icerik"]["toplam_mwh"],
            "not": "Bildirilen program yeni sürüm olarak eklendi; önceki sürümler değişmedi."}


def bildirilenler(tenant_id, portfoy_id, gun: date | None = None, n: int = 30, icerikli: bool = False) -> list[dict]:
    with tenant_baglami(tenant_id) as s:
        rows = s.execute(text("SELECT id, gun, surum, dosya_sha256, meta_json, olusturma_zamani" + (", icerik_json" if icerikli else "") + " FROM p6_program_kaydi "
                              "WHERE portfoy_id = CAST(:p AS uuid) AND tur = 'bildirilen' AND (CAST(:g AS date) IS NULL OR gun = CAST(:g AS date)) ORDER BY gun DESC, surum DESC LIMIT :n"),
                         {"p": str(portfoy_id), "g": gun, "n": max(1, min(int(n), 200))}).fetchall()
    out = []
    for r in rows:
        m = r.meta_json or {}
        d = {"kayit_id": str(r.id), "gun": r.gun.isoformat(), "surum": int(r.surum), "dosya_sha256": r.dosya_sha256, "dosya_adi": (m.get("dosya") or {}).get("ad"),
             "dosya_turu": (m.get("dosya") or {}).get("tur_adi"), "toplam_mwh": m.get("toplam_mwh"), "tam_kapsam": m.get("tam_kapsam"), "etiket": pp.ETIKET_BILDIRILEN,
             "olusturma_zamani": r.olusturma_zamani.isoformat()}
        if icerikli:
            d["icerik"] = r.icerik_json
        out.append(d)
    return out


def karsilastirma(tenant_id, portfoy_id, gun: date) -> dict:
    """Son çalışma kaydı ile son bildirilen sürümün farkı (6.6 fark uyarısı da bunu okur). Taraflardan biri yoksa fark yazılmaz."""
    ks = kayitlar(tenant_id, portfoy_id, gun, 1)
    bs = bildirilenler(tenant_id, portfoy_id, gun, 1, icerikli=True)
    calisma = kayit(tenant_id, portfoy_id, ks[0]["kayit_id"])["sonuc"] if ks else None
    o = pp.karsilastir(calisma, bs[0]["icerik"] if bs else None)
    o["calisma"] = {"kayit_id": ks[0]["kayit_id"], "surum": ks[0]["surum"], "durum": ks[0]["durum"]} if ks else None
    o["bildirilen"] = {"kayit_id": bs[0]["kayit_id"], "surum": bs[0]["surum"]} if bs else None
    o["gun"] = gun.isoformat()
    return o


def ekran(tenant_id, aktor: dict | None, portfoy_id, gun: date | None = None, simdi: datetime | None = None) -> dict:
    """Ekranın tek isteği: güncel hesap (yazmaz) + günün kayıtları + bildirilen sürümler + karşılaştırma. Dosya içerikleri yanıtta taşınmaz."""
    s_ = hazirla(tenant_id, aktor, portfoy_id, gun, None, simdi)
    g = date.fromisoformat(s_["gun"])
    for b in s_["birimler"] + ([s_["topluluk"]] if s_.get("topluluk") else []):
        if b.get("dosyalar"):
            for d in b["dosyalar"].values():
                d.pop("icerik", None)
    return {**s_, "kayitlar": kayitlar(tenant_id, portfoy_id, g, 10), "bildirilenler": bildirilenler(tenant_id, portfoy_id, g, 10), "karsilastirma": karsilastirma(tenant_id, portfoy_id, g)}
