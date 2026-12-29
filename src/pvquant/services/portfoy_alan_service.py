"""Faz 3 tur 2 P6 — PORTFÖY ALAN SERVİSİ (03 §4.6): panelin dört alanından üçü tek istekte — genel bakış, netleşme ve maliyet, üyelik ve sözleşmeler
(program alanı `portfoy_program_service`). Mevcut servislerin ÜSTÜNDE birleştirir; yeni hesap kaynağı yoktur (tek hesap kaynağı Faz 2 motoru ve
`portfoy_finans`/`portfoy_dsg_service`). Yazmaz. Görünürlük sınıfı (sözleşme alanı yalnız `sozlesme:oku`; P10'a kadar editor/admin) yanıt üretiminde
uygulanır ve önbellek anahtarına girer (03 §4.6 önbellek kuralı). Sıfır uydurulmaz (FD-16): eksik değer None + neden."""
from __future__ import annotations

import math
from datetime import date, timedelta

import pandas as pd
from sqlalchemy import text

from pvquant.db import sistem_baglami
from pvquant.ext.platform import finans as fn
from pvquant.ext.turkiye import kurallar as kr
from pvquant.ext.turkiye import on_hesap as _oh  # K-1 (M4b)
from pvquant.services import portfoy_dsg_service as sd
from pvquant.services import istek_onbellegi as _io
from pvquant.services import kural_sicili_service as _kss  # M4: ara kayıt kimlik koruması (yazan ve okuyan aynı damga)
from pvquant.services import portfoy_finans_service as pfs
from pvquant.services import portfoy_sapma_service as sp
from pvquant.services import portfoy_tahmin_service as pt
from pvquant.services import portfoy_varlik_service as pv

SURUM = "2026-12-04"
GORUNUMLER = ("nakit", "performans")
EYLEM_SIRA = {"eylem": 0, "oneri": 1, "bilgi": 2}
SOZLESME_ROLLERI = ("editor", "admin")           # P10'a kadar `sozlesme:oku` = editor/admin (03 §4.6)
FINANS_ROLLERI = ("viewer", "editor", "admin")   # finans görür (P10'da izin kümesine bağlanır)
SOZLESME_ALANLARI = ("parametreler_json", "parametreler", "belge_sha256", "notlar", "taraf_a_kurulus_id", "taraf_b_kurulus_id", "olusturan", "olusturan_id", "karar_veren_id")
HAZIRLIK_AD = {"uyelik_onayli": "Bütün üyelikler onaylı", "sozlesme_dogrulandi": "Sözleşme doğrulanmış ve belgeli", "sozlesme_onayli": "Sözleşme onaylı",
               "katilimci_kodu": "Her üyede piyasa katılımcısı kodu", "uevcb": "Her üyede UEVÇB kodu", "dagitim_anahtari": "Dağılım anahtarı sözleşmede",
               "sorumlu": "Dengesizlik sorumlusu sözleşmede", "ay_basi": "Üyelikler ay başında başlıyor/bitiyor"}


def _r(v, n=2):
    """Yuvarlar; NaN/sonsuz → None (06.12 K-1: ölçümsüz günde `sum(min_count=1)` NaN döndürür, JSON'a NaN yazılamaz → 500. None = «ölçüm yok»)."""
    if v is None:
        return None
    x = float(v)
    return None if math.isnan(x) or math.isinf(x) else round(x, n)


def _f(v) -> float | None:
    """`portfoy_varlik_service._satir` float'ı da dizeye çevirir (`.hex` özniteliği); sayı alanları burada geri çevrilir."""
    try:
        return None if v is None or v == "" else float(v)
    except (TypeError, ValueError):
        return None


def gorunurluk_sinifi(claims: dict | None) -> str:
    """Önbellek anahtarı ve alan süzgeci için rol → sınıf: `sozlesme` görür mü, `finans` görür mü. P10 izin kümesine geçince buradan okunur."""
    rol = (claims or {}).get("role") or "viewer"
    s = ["s1" if rol in SOZLESME_ROLLERI else "s0", "f1" if rol in FINANS_ROLLERI else "f0"]
    return ":".join(s)


def sozlesme_gorur(claims: dict | None) -> bool:
    return (claims or {}).get("role") in SOZLESME_ROLLERI


def sozlesme_suz(z: dict | None, gorur: bool) -> dict | None:
    """Y-01: sözleşme ayrıntısı (paylar, belge özeti, notlar, taraflar, kimlikler) yalnız `sozlesme:oku` ile; aksi hâlde yalnız varlık/etiket."""
    if z is None:
        return None
    if gorur:
        return z
    return {k: z.get(k) for k in ("id", "tur", "gecerli_bas", "gecerli_bit", "dogrulama", "dogrulama_ad", "dagilim_etiketi", "onay_durumu") if k in z}


# ---------------------------------------------------------------- genel bakış
ARA_YARIN_AZAMI_YAS_SAAT = 30.0   # 14.12 P-B: yayın sonrası kayıt bir sonraki güne dek; damga eşleşmezse yaşa bakılmaz, canlı hesap
YARIN_KOD_EKI = "|program"        # tur='tahmin' kaydında kod = <bugün>|program (gece işinin kural='son' kaydıyla karışmaz)
EYLEM_KOD_EKI = "|yarin"          # tur='revizyon' kaydında kod = <bugün>|yarin — yazıcı ve okuyucu AYNI anahtarı türetir (rv.oneriler gün alanı «şimdi»ye bağlı; gece işi kaydıyla karışmaz)


def yayin_damgasi(tenant_id, portfoy_id, bugun: date) -> str | None:
    """14.12 P-B (SAF-ımsı, tek hafif sorgu): portföy üyelerinin EN SON tahmin koşusu (02:00 UTC yayın ya da gün içi 09:30/15:30 UTC) zamanı — ISO.
    Ara kaydın damgası bununla birebir değilse kayıt kullanılmaz (yeni yayın → canlı hesap). Hesaplanamazsa None (kayıt kullanılmaz)."""
    try:
        from sqlalchemy import text
        from pvquant.db import tenant_baglami
        ids = [str(p["id"]) for p in pt.santraller(tenant_id, portfoy_id, bugun)]
        if not ids:
            return None
        with tenant_baglami(tenant_id) as s:
            r = s.execute(text("SELECT max(run_at) FROM forecast_runs WHERE plant_id = ANY(CAST(:ids AS uuid[]))"), {"ids": ids}).scalar()
        return r.isoformat() if r is not None else None
    except Exception:   # noqa: BLE001
        return None


def _ara_kayit(tenant_id, portfoy_id, tur: str, kod: str, damga: str | None) -> dict | None:
    """14.12 P-B: taze (≤30 sa) ve yayın damgası birebir eşleşen `portfoy_sonuc` kaydı; aksi hâlde None (kesin olmayan, bayat ya da farklı
    yayına ait kayıt servis edilmez — güvenli geri dönüş canlı hesaptır)."""
    if not damga:
        return None
    try:
        r = pv.son_sonuc(tenant_id, portfoy_id, tur, kod, azami_yas_saat=ARA_YARIN_AZAMI_YAS_SAAT)
    except Exception:   # noqa: BLE001
        return None
    if not r or (r.get("meta_json") or {}).get("yayin_damgasi") != damga:
        return None
    # M4 (MT-405 / PT-1001): kaydın hedef günü (bu kayıtlarda `donem_bit` dâhil uçtur: yarın) 2027 kuralından etkileniyorsa kayıt bugünkü kural siciliyle
    # yazılmış olmalı; eski ya da boş kimlik → None (canlı hesap). Yazıcı (`yayin_sonrasi_ara_yaz`) aynı damgayı yazar.
    if _kss.ara_kayit_reddi(r.get("meta_json"), r.get("donem_bit")):
        return None
    o = r.get("sonuc_json") or {}
    return o if o.get("durum") == "ok" else None


def _eylemler_cikar(o: dict) -> list[dict]:
    return sorted(o.get("oneriler") or [], key=lambda e: EYLEM_SIRA.get(e.get("tur"), 9))[:3]


def _eylemler(tenant_id, portfoy_id, bugun: date | None = None, damga: str | None = None) -> tuple[list[dict], str | None]:
    """Revizyon servisinden en çok 3 eylem (YAPILACAK › ÖNERİ › BİLGİ). Hesaplanamazsa boş + neden (uydurulmaz).
    14.12 P-B: yayın sonrası yazılan `revizyon` kaydı (kod = yarın, damga eşleşir) varsa oradan — aynı fonksiyonun (rv.oneriler) saklanmış çıktısı."""
    if bugun is not None:
        o = _ara_kayit(tenant_id, portfoy_id, "revizyon", bugun.isoformat() + EYLEM_KOD_EKI, damga if damga is not None else yayin_damgasi(tenant_id, portfoy_id, bugun))
        if o is not None:
            return _eylemler_cikar(o), None
    try:
        from pvquant.services import portfoy_revizyon_service as rv
        o = rv.oneriler(tenant_id, portfoy_id, "yarin")
    except Exception as ex:   # noqa: BLE001
        return [], f"eylemler hesaplanamadı: {type(ex).__name__}"
    if o.get("durum") != "ok":
        return [], o.get("not") or o.get("durum")
    return _eylemler_cikar(o), None


def _yarin_cikar(o: dict, bugun: date, kaynak: str) -> dict:
    yarin = (bugun + timedelta(days=1)).isoformat()
    g = next((x for x in o.get("gunluk") or [] if x["gun"] == yarin), None)
    b = o.get("belirsizlik") or {}
    # Paket 7 (T-10): yarının kapsamı ortak yardımcıdan (pt.saatlik `gunluk_kapsam`; eski ara kayıtta yoktur → not yazılmaz).
    k = next((x for x in o.get("gunluk_kapsam") or [] if x.get("gun") == yarin), None)
    kismi = bool(g and g.get("kismi"))
    neden = None if g else ("yarının gündüz saatleri için tahmin yok (hava verisi eksik)" if (k and k.get("kapsam") == "veri_yok" and k.get("neden") == "eksik") else "yarın için tahmin saati yok")
    return {"p50": (g or {}).get("p50_mwh"), "p10": (g or {}).get("p10_mwh"), "p90": (g or {}).get("p90_mwh"), "dogrulama": b.get("durum"), "dogrulama_ad": b.get("durum_ad"),
            "kural": o.get("kural"), "neden": neden, "kaynak": kaynak,
            "kapsam": ((g or {}).get("kapsam") or (k or {}).get("kapsam")), "kapsam_notu": ((k or {}).get("aciklama") or None) if kismi else None}


def _yarin(tenant_id, portfoy_id, bugun: date, damga: str | None = None) -> dict:
    """KPI: yarın beklentisi — program kuralı bandı (ZR-12) ve etiketi (sınanan banda ait).
    14.12 P-B: yayın sonrası yazılan `tahmin` kaydı (kod = <bugün>|program, yayın damgası eşleşir) varsa oradan (`kaynak=ara_kayit`); yoksa canlı."""
    o = _ara_kayit(tenant_id, portfoy_id, "tahmin", bugun.isoformat() + YARIN_KOD_EKI, damga if damga is not None else yayin_damgasi(tenant_id, portfoy_id, bugun))
    if o is not None:
        return _yarin_cikar(o, bugun, "ara_kayit")
    try:
        o = pt.saatlik(tenant_id, portfoy_id, kural="program", bugun=bugun)
    except Exception as ex:   # noqa: BLE001
        return {"p50": None, "p10": None, "p90": None, "dogrulama": None, "neden": f"{type(ex).__name__}", "kaynak": "canli"}
    if o.get("durum") != "ok":
        return {"p50": None, "p10": None, "p90": None, "dogrulama": None, "neden": o.get("not") or o.get("durum"), "kaynak": "canli"}
    return _yarin_cikar(o, bugun, "canli")


def yayin_sonrasi_ara_yaz(tenant_id, portfoy_id, bugun: date) -> dict:
    """14.12 P-B: yayın (02:00 UTC) ya da gün içi (09:30/15:30 UTC) tahmin koşusundan HEMEN SONRA, Genel bakış ek parçasının iki canlı hesabını
    (yarın beklentisi `pt.saatlik(kural=program)`, eylemler `rv.oneriler`) bir kez hesaplayıp `portfoy_sonuc`a yazar; meta `yayin_damgasi` o anki
    en son koşu zamanıdır — okuyucu yalnız damga birebir eşleşirse kullanır. Aynı fonksiyonlar, aynı sayılar; sayı uydurulmaz (hesaplanamayan yazılmaz)."""
    from pvquant.services import portfoy_revizyon_service as rv
    damga = yayin_damgasi(tenant_id, portfoy_id, bugun)
    out = {"damga": damga, "tahmin": None, "revizyon": None}
    if not damga:
        return {**out, "not": "yayın koşusu yok"}
    yarin = (bugun + timedelta(days=1)).isoformat()
    try:
        t = pt.saatlik(tenant_id, portfoy_id, kural="program", bugun=bugun)
        if t.get("durum") == "ok" and (t.get("pencere") or {}).get("n_saat"):
            pv.sonuc_kaydet(tenant_id, portfoy_id, "tahmin", {"kod": bugun.isoformat() + YARIN_KOD_EKI, "bas": bugun.isoformat(), "bit": yarin}, t,
                            {"yayin_damgasi": damga, **_kss.meta_damgasi(), "kural": "program", "uyelik_anlik": pv.uyelik_anlik(tenant_id, portfoy_id, bugun), "kaynak": "yayin_sonrasi"})
            out["tahmin"] = "yazıldı"
        else:
            out["tahmin"] = f"atlandı: {t.get('not') or t.get('durum')}"
    except Exception as e:   # noqa: BLE001 — bir parçanın hatası diğerini düşürmez; günlüğe
        out["tahmin"] = f"hata: {type(e).__name__}"
    try:
        o = rv.oneriler(tenant_id, portfoy_id, "yarin")
        if o.get("durum") == "ok":
            pv.sonuc_kaydet(tenant_id, portfoy_id, "revizyon", {"kod": bugun.isoformat() + EYLEM_KOD_EKI, "bas": o.get("gun") or yarin, "bit": o.get("gun") or yarin}, o,
                            {"yayin_damgasi": damga, **_kss.meta_damgasi(), "hedef": "yarin", "uyelik_anlik": pv.uyelik_anlik(tenant_id, portfoy_id, bugun), "kaynak": "yayin_sonrasi"})
            out["revizyon"] = "yazıldı"
        else:
            out["revizyon"] = f"atlandı: {o.get('not') or o.get('durum')}"
    except Exception as e:   # noqa: BLE001
        out["revizyon"] = f"hata: {type(e).__name__}"
    return out


def _gunluk(s: dict) -> list[dict]:
    """Sapma servisinin saatlik satırlarından yerel güne toplanmış program/gerçekleşen/sapma (MWh); bir saati tam olmayan gün «eksik» (sıfır sayılmaz)."""
    sat = s.get("saatlik") or []
    if not sat:
        return []
    df = pd.DataFrame(sat)
    idx = pd.to_datetime(df["ts"], utc=True).dt.tz_convert(s.get("tz") or fn.IST_AD)
    df["gun"] = idx.dt.date.astype(str)
    out = []
    for gun, g in df.groupby("gun", sort=True):
        out.append({"gun": gun, "program_mwh": _r(g["program_mwh"].sum(min_count=1), 3), "gerceklesen_mwh": _r(g["gercek_mwh"].sum(min_count=1), 3),
                    "sapma_mwh": _r(g["program_sapma_mwh"].sum(min_count=1), 3), "saat": int(len(g)), "eksik": bool((~g["tam"].astype(bool)).any())})
    return out


PARCALAR = ("hafif", "ek")   # 14.12 P-A: Genel bakış iki aşamalı — hafif (kpi/finans/üretim/santraller; yarın ve eylemler yok) + ek (yarın + eylemler)
YARIN_BEKLIYOR = {"p50": None, "p10": None, "p90": None, "dogrulama": None, "neden": "yükleniyor", "bekliyor": True}


@_io.kapsamli   # 07.12 İ-6: alan isteği boyunca aynı okuma bir kez
def genel(tenant_id, portfoy_id, donem: str | None = None, gorunum: str = "nakit", bugun: date | None = None, claims: dict | None = None,
          parca: str | None = None) -> dict:
    """03 §4.6 `GET /v1/portfoyler/{id}/genel`: kpi, finans (kapanış kaydı önce — pfs.donem), uretim, gunluk, santraller, eylemler (≤3), meta.
    `gorunum` nakit | performans (mercek eşitliği yalnız PTF rejiminde — NS-08; iki görünüm ayrı toplam, fark açıklanır).
    14.12 P-A `parca`: None = tam yanıt (ısıtıcı ve eski istemci); 'hafif' = ağır canlı hesaplar (yarın beklentisi `_yarin`, eylemler `_eylemler`)
    hariç, yerine `kpi.yarin.bekliyor=True` ve boş eylemler + not; 'ek' = yalnız o iki alan. Sayılar ve formüller parçaya göre değişmez."""
    if gorunum not in GORUNUMLER:
        raise ValueError("gorunum " + "|".join(GORUNUMLER))
    if parca is not None and parca not in PARCALAR:
        raise ValueError("parca " + "|".join(PARCALAR))
    bugun = bugun or pd.Timestamp.now(tz=fn.IST_AD).date()
    dn = fn.donem_cozumle(donem, bugun, tz=fn.IST_AD)
    try:
        p_bilgi = pv.portfoy(tenant_id, portfoy_id, min(dn["bit"] - timedelta(days=1), bugun))
    except pv.PortfoyHatasi:
        return {"durum": "portfoy_yok", "not": "Portföy bulunamadı."}
    # F2_01 (24.12.2026): üye santraller istek kapsamına bildirilir — santral başına yinelenen okumalar (tahmin arşivi, ölçüm, olay, program, sayaç,
    # bildirim, kayıtlı sonuç) bütün üyeler için tek ifadede yapılır (istek_onbellegi «toplu sorgu»). Hesap ve çıktı değişmez; sorgu adedi santral
    # sayısından bağımsızlaşır. Üyeliği bu tarihte olmayan bir santral (yarın/eylem okumaları bugünün üyeliğini kullanır) eski yoldan okunur.
    _io.toplu_bildir(tenant_id, [u["plant_id"] for u in (p_bilgi.get("uyeler") or [])])
    if parca == "ek":
        damga = yayin_damgasi(tenant_id, portfoy_id, bugun)   # P-B: tek sorgu, iki okumada ortak
        eylemler, eylem_notu = _eylemler(tenant_id, portfoy_id, bugun, damga)
        return {"durum": "ok", "portfoy_id": str(portfoy_id), "kpi": {"yarin": _yarin(tenant_id, portfoy_id, bugun, damga)}, "eylemler": eylemler, "eylem_notu": eylem_notu,
                "meta": {"surum": SURUM, "parca": "ek", "yayin_damgasi": damga}}
    _damga = None if parca == "hafif" else yayin_damgasi(tenant_id, portfoy_id, bugun)   # P-B: tam yanıtta yarın+eylemler ara kaydı için
    f = pfs.donem(tenant_id, portfoy_id, dn["kod"], bugun=bugun)
    s = sp.donem(tenant_id, portfoy_id, dn["kod"], bugun=bugun)
    uyeler = {u["plant_id"]: u for u in (p_bilgi.get("uyeler") or [])}
    son_gun = dn["bit"] - timedelta(days=1)
    belirsiz = bool(kr.kural(son_gun).belirsiz_2027 or kr.kural(dn["bas"]).belirsiz_2027)
    # finans: pf.birlestir çıktısı (nakit merceği toplamı; performans görünümü santral satırlarından türetilir — ayrı toplam, NS-08)
    fin = None
    if f.get("durum") == "ok":
        top = f.get("toplam") or {}; net = f.get("net") or {}
        kalemler = [{"kod": b.get("kod"), "ad": b.get("ad"), "tutar_tl": b.get("tutar_tl"), "nitelik": b.get("nitelik"), "taban": b.get("taban"), "toplanir": b.get("toplanir")}
                    for b in (f.get("bilesenler") or [])]
        satis = next((b for b in kalemler if b["kod"] == "satis_geliri"), None)
        fin = {"gorunum": gorunum, "kismi": f.get("kismi"), "kural_durumu": "belirsiz_2027" if belirsiz else "gecerli", "satis": satis, "kalemler": kalemler,
               "on_hesap": f.get("on_hesap"),   # K-1 (M4b): makinece okunur ön hesap durumu (yoksa None); toplam ve net ön hesap HARİÇ
               "net": {"tutar_tl": net.get("tutar_tl"), "nitelik": net.get("nitelik"), "etiket": net.get("etiket")}, "toplam": {"tutar_tl": top.get("tutar_tl"), "nitelik": top.get("nitelik")},
               "nitelik": net.get("nitelik") or top.get("nitelik"), "rejimler": f.get("rejimler"), "kapsam": f.get("kapsam"), "bakislar": f.get("bakislar"), "eski_bicim": f.get("eski_bicim"),
               "toplama_girmeyen": f.get("toplama_girmeyen"), "hesap_durumu": (f.get("meta") or {}).get("hesap_durumu"),
               # 08.12 T3: kapanış kaydı `kapanis_kaydi` ile gelince `kayitli=True` taşır (kapanis bayrağı meta_json sütununda kalıyordu → etiket hep «donem» idi)
               # 14.12 P-A: üç kaynak — kapanis (KESİN), ara_kayit (gece hesabı, kesin değil), donem (anında hesap, kesin değil); `kesin` yalnız kapanışta True
               "kaynak": ("ara_kayit" if f.get("ara") else ("kapanis" if (f.get("kayitli") or (f.get("meta") or {}).get("kapanis")) else "donem")),
               "kesin": bool(not f.get("ara") and (f.get("kayitli") or (f.get("meta") or {}).get("kapanis")) and f.get("kesin") is not False),   # K-1: ön hesaplı (eski) kapanış kesin sunulmaz
               "hesap_zamani": ((f.get("kayit") or {}).get("hesap_zamani").isoformat() if hasattr((f.get("kayit") or {}).get("hesap_zamani"), "isoformat")
                                else (f.get("kayit") or {}).get("hesap_zamani")),
               "ara_not": f.get("ara_not"),
               "isaret": fn.ISARET_KURALI, "not": ("İki görünümün toplamı yalnız PTF rejiminde ve dengesizlik santraldeyken eşittir (NS-08); aksi durumda ayrı toplam, fark netleşme payıdır."
                                                  if gorunum == "performans" else None)}
    ozet = (s.get("ozet") or {}) if s.get("durum") == "ok" else {}
    prog = ozet.get("program") or {}; ger = ozet.get("gerceklesen") or {}; sap = ozet.get("program_sapma") or {}
    katki = {k["santral"]: k for k in ((s.get("katkilar") or {}).get("satirlar") or [])} if s.get("durum") == "ok" else {}
    kapasite_kwp = float(sum((_f(u.get("capacity_kwp")) or 0.0) for u in uyeler.values()))
    tam = ((s.get("kapsama") or {}).get("oran_pct")) if s.get("durum") == "ok" else None
    bak = (f.get("bakislar") or {}) if f.get("durum") == "ok" else {}
    kpi = {"kurulu_mw": _r(kapasite_kwp / 1000.0, 3), "santral": len(uyeler), "tam_veri_pct": tam,
           "yarin": (dict(YARIN_BEKLIYOR) if parca == "hafif" else _yarin(tenant_id, portfoy_id, bugun, _damga)),   # P-A: hafif parçada canlı tahmin okunmaz; P-B: ara kayıt
           "sapma": {"mwh": sap.get("mwh"), "pct": sap.get("pct"), "karsit_mwh": ((s.get("katkilar") or {}).get("karsit_sapma_mwh") if s.get("durum") == "ok" else None)},
           "dengesizlik": {"tl": bak.get("portfoy_dengesizlik_tl") if bak else (((f.get("net") or {}).get("tutar_tl")) if f.get("durum") == "ok" and p_bilgi["tur"] != "dsg" else None),
                           "tek_basina_tl": (bak.get("tek_basina_H_tl") if bak else None),
                           # K-1 (M4b): DSG tutarı 2027 saati içeriyorsa etiket tutarın yanında; DSG dışı portföyde net toplam ön hesap hariçtir
                           "etiket": ("DSG içinde" if bak else "tek başına") + ((" (" + _oh.ETIKET + ")") if (bak and f.get("on_hesap")) else (" (2027 dengesizlik tutarı hariç)" if f.get("on_hesap") else "")),
                           "on_hesap": bool(f.get("on_hesap")) if f.get("durum") == "ok" else None}}
    santraller = []
    for u in uyeler.values():
        ad = u.get("santral"); fr = next((x for x in (f.get("santraller") or []) if x.get("plant_id") == u["plant_id"] or x.get("ad") == ad), {}) if f.get("durum") == "ok" else {}
        k = katki.get(ad) or {}
        santraller.append({"plant_id": u["plant_id"], "ad": ad, "katilimci": u.get("katilimci_kodu"), "mw": _r((_f(u.get("capacity_kwp")) or 0.0) / 1000.0, 3),
                           "program_mwh": k.get("program_mwh"), "gerceklesen_mwh": k.get("gercek_mwh"), "sapma_mwh": k.get("mwh"), "pay_pct": k.get("pay_pct"),
                           # 06.12 K-3: pay_pct = santral sapması / portföy NET sapması (işaretli; karşıt yönlü santral eksi, Σ = %100) — arayüz bunu «sapmaya katkı» diye adlandırır, mutlak değer almaz
                           # 06.12 K-2: «tek başına» = santralin DÖNEM dengesizlik kalemi (FEM `dengesizlik`); net etki (satış dâhil) ayrı alan
                           "tek_basina_tl": (fr.get("dengesizlik") or {}).get("tutar_tl"), "net_tl": (fr.get("toplam") or {}).get("tutar_tl"),
                           "nitelik": ((fr.get("dengesizlik") or {}).get("nitelik")) or (fr.get("toplam") or {}).get("nitelik"), "rejim": fr.get("rejim"),
                           "olculen_saat": fr.get("kapsam_saat"), "beklenen_saat": fr.get("beklenen_saat"), "hata": fr.get("hata"),
                           "uyelik_durumu": u.get("onay_durumu"), "dogrulama": u.get("dogrulama"), "segment": u.get("segment")})
    tek = [x["tek_basina_tl"] for x in santraller if x.get("tek_basina_tl") is not None]
    kpi["dengesizlik"]["santral_toplami_tl"] = _r(sum(tek), 2) if tek else None   # 06.12 K-2: tablo «Portföy» satırı = satır toplamı (dönem), finans kartındaki santral toplamıyla aynı
    kpi["dengesizlik"]["santral_toplami_kismi"] = bool(tek) and len(tek) < len(santraller)
    eylemler, eylem_notu = ([], "Öneriler ayrı yükleniyor") if parca == "hafif" else _eylemler(tenant_id, portfoy_id, bugun, _damga)   # P-A / P-B
    gunluk = _gunluk(s) if s.get("durum") == "ok" else []
    return {"durum": "ok", "portfoy_id": str(portfoy_id), "portfoy": {"ad": p_bilgi["ad"], "tur": p_bilgi["tur"], "dsg_kodu": p_bilgi.get("dsg_kodu")},
            "donem": {k: (v.isoformat() if hasattr(v, "isoformat") else v) for k, v in dn.items() if k != "izgara"}, "kpi": kpi, "finans": fin,
            "finans_durumu": f.get("durum"), "finans_notu": f.get("not"), "uretim": {"program_mwh": prog.get("mwh"), "gerceklesen_mwh": ger.get("mwh"), "sapma_mwh": sap.get("mwh"), "saat": ozet.get("saat")},
            "sapma_durumu": s.get("durum"), "sapma_kaynak": ("ara_kayit" if s.get("ara") else "donem"), "sapma_not": s.get("ara_not"),   # 14.12 P-A
            "gunluk": gunluk, "santraller": santraller, "eylemler": eylemler, "eylem_notu": eylem_notu,
            "kural_durumu": "belirsiz_2027" if belirsiz else "gecerli", "belirsiz_gerekce": kr.BELIRSIZ_2027_GEREKCE if belirsiz else None,
            "on_hesap": (f.get("on_hesap") if f.get("durum") == "ok" else None),   # K-1 (M4b)
            "meta": {"surum": SURUM, "gorunum": gorunum, "parca": parca, "finans_meta": (f.get("meta") if f.get("durum") == "ok" else None), "sapma_meta": (s.get("meta") if s.get("durum") == "ok" else None),
                     "kaynaklar": {"finans": "portfoy_finans_service.donem (kapanış kaydı önce; Faz 2 motoru)", "sapma": "portfoy_sapma_service.donem", "yarin": "portfoy_tahmin_service.saatlik (program kuralı)"},
                     "isaret": fn.ISARET_KURALI}}


# ---------------------------------------------------------------- netleşme ve maliyet
EDT_2027_AD = "Dengesizlik formülü (1 Ocak 2027 sonrası)"
EDT_2027_ETIKET = "2026 formülüyle ön hesap"
EDT_2027_KAYNAK = "1.1.2027 dengesizlik formülü için kurum teyidi bekleniyor; tutarlar 2026 formülüyle hesaplanır"


def _kural_satirlari(kural: dict, tur: str, dn: dict) -> list[dict]:
    """M2 (MT-208, MT-209) — «Kullanılan kurallar» satırları. Her satır `kod` ve `ad` taşır (ekran yalnız adı olan satırı çizer; eski tek satırda ikisi de yoktu):
    `dsg.esik` (yalnız DSG; eşik kural nesnesinden, belirsiz DEĞİL — oran Karar 15046 ile yayımlandı) ve yalnız 2027 saatine değen dönemlerde
    `edt.formul_2027` (belirsiz: formül teyitsiz). Kural nesnesinin kendi alanları ve `belirsiz_2027` bayrağı geriye uyum için ilk satırda aynen durur."""
    out: list[dict] = []
    if not kural:
        return out
    if tur == "dsg":
        out.append({**kural, "kod": "dsg.esik", "ad": "DSG üye eşiği", "kaynak": kural.get("esik_kaynak"), "etiket": kr.esik_yuzde_metni(kural.get("esik")) or "eşik yok",
                    "belirsiz_2027": False, "formul_belirsiz_2027": bool(kural.get("belirsiz_2027"))})
    if kural.get("belirsiz_2027"):
        out.append({"kod": "edt.formul_2027", "ad": EDT_2027_AD, "etiket": EDT_2027_ETIKET, "kaynak": EDT_2027_KAYNAK, "belirsiz_2027": True,
                    "belirsiz_gerekce": kural.get("belirsiz_gerekce")})
    return out


@_io.kapsamli
def netlesme(tenant_id, portfoy_id, donem: str | None = None, anahtar: str | None = None, bugun: date | None = None, claims: dict | None = None) -> dict:
    """03 §4.6 `GET /v1/portfoyler/{id}/netlesme`: tur, bakislar (NS-01..04), saat_kumesi, kural_durumu, kaynak, dagilim (PK-01/02; sözleşme anahtarı),
    kurallar, mutabakat, meta. `analitik` türde bakislar null + açıklama. Toplayıcıda eşik yok (net sapma tek birimde), KÜPST UEVÇB bazında (DUY m.110(6))."""
    bugun = bugun or pd.Timestamp.now(tz=fn.IST_AD).date()
    dn = fn.donem_cozumle(donem, bugun, tz=fn.IST_AD)
    try:
        p_bilgi = pv.portfoy(tenant_id, portfoy_id, min(dn["bit"] - timedelta(days=1), bugun))
    except pv.PortfoyHatasi:
        return {"durum": "portfoy_yok", "not": "Portföy bulunamadı."}
    tur = p_bilgi["tur"]
    son_gun = dn["bit"] - timedelta(days=1)
    belirsiz = bool(kr.kural(son_gun).belirsiz_2027 or kr.kural(dn["bas"]).belirsiz_2027)
    ortak = {"durum": "ok", "portfoy_id": str(portfoy_id), "tur": tur, "donem": {k: (v.isoformat() if hasattr(v, "isoformat") else v) for k, v in dn.items() if k != "izgara"},
             "kural_durumu": "belirsiz_2027" if belirsiz else "gecerli", "belirsiz_gerekce": kr.BELIRSIZ_2027_GEREKCE if belirsiz else None}
    if tur not in ("dsg", "toplayici"):
        return {**ortak, "bakislar": None, "saat_kumesi": None, "kaynak": None, "dagilim": None, "kurallar": [], "mutabakat": {"durum": "uygulanmaz"},
                "aciklama": "Analitik portföyde mevzuat ilişkisi yoktur: dengesizlik üyelerde tek başına uzlaştırılır; netleşme yalnız DSG ya da toplayıcı portföyünde hesaplanır.",
                "meta": {"surum": SURUM}}
    o = sd.donem(tenant_id, portfoy_id, dn["kod"], bugun=bugun, anahtar=anahtar, tur_motoru=tur)
    if o.get("durum") != "ok":
        return {**ortak, "durum": o.get("durum"), "not": o.get("not"), "bakislar": None, "dagilim": None, "meta": {"surum": SURUM}}
    b = o.get("bakislar") or {}; d = o.get("dsg") or {}; per = o.get("perspektifler") or {}; dag = per.get("sozlesmesel") or per.get("dagilim") or {}
    gorur = sozlesme_gorur(claims)
    uyeler = []
    for s_ in dag.get("satirlar") or []:
        uyeler.append({"santral": s_.get("santral"), "plant_id": next((u["plant_id"] for u in (p_bilgi.get("uyeler") or []) if u.get("santral") == s_.get("santral")), None),
                       "tek_basina_tl": s_.get("edt_tek_tl"), "pay_pct": s_.get("pay_pct"), "dagitilan_tl": s_.get("grup_payi_tl"), "fark_tl": s_.get("netlesme_farki_tl"),
                       "kupst_tl": s_.get("kupst_tl"), "ucret_tl": s_.get("ucret_tl"), "durum": s_.get("durum", "ok")})
    soz = o.get("sozlesme")
    kur = o.get("kural") or {}   # M2 (MT-208): eşik ve kaynağı kural nesnesinde durur (portfoy_dsg_service.donem); eskiden `dsg` içinde aranıyor, hep boş dönüyordu
    nedenler = [n for n in (dag.get("notlar") or []) if n]
    return {**ortak, "bakislar": {k: b.get(k) for k in ("tek_basina_H_tl", "kural_H_tl", "netlesme_farki_H_tl", "h_disi_tek_basina_tl", "portfoy_dengesizlik_tl", "not")},
            "saat_kumesi": b.get("saat_kumesi"), "kaynak": {"esik": kur.get("esik") if tur == "dsg" else None, "esik_kaynak": kur.get("esik_kaynak"), "esik_dilimleri": (kur.get("esik_dilimleri") or []) if tur == "dsg" else [], "asim_tl": d.get("edt_bireysel_tl"),
                                                             "grup_tl": d.get("edt_grup_tl"), "kupst_tl": d.get("kupst_uye_tl"), "karsit_mwh": None if d.get("sapma_ayri_mwh") is None or d.get("sapma_net_mwh") is None
                                                             else _r(d["sapma_ayri_mwh"] - d["sapma_net_mwh"], 1), "dagitilamayan_tl": d.get("dagitilamayan_tl"), "uyarilar": d.get("uyarilar") or []},
            "dagilim": {"anahtar": o.get("yontem"), "anahtar_ad": o.get("yontem_ad"), "sozlesme_anahtari": (soz or {}).get("dagitim_yontemi"), "nitelik": dag.get("nitelik"), "etiket": dag.get("etiket"),
                        "durum": dag.get("durum", "ok"), "dagitilamayan_tl": dag.get("dagitilamayan_tl"), "nedenler": nedenler, "uyeler": uyeler, "kontrol": dag.get("kontrol")},
            "sozlesme": sozlesme_suz(soz, gorur), "kurallar": _kural_satirlari(kur, tur, dn), "katilimci_gruplari": o.get("katilimci_gruplari"),
            "mutabakat": {"durum": "yok", "not": "EPİAŞ uzlaştırma bildirimiyle mutabakat ayrı adım (resmî belge yüklenince)."}, "uye_detay": o.get("uye_detay"),
            "on_hesap": o.get("on_hesap"),   # K-1 (M4b): 2027 saati içeren dönemde tutarlar ve üye dağılımı ön hesap (etiket, formül dayanağı, dönem, kesin/ön hesap grup tutarları)
            "notlar": o.get("notlar"), "fiyat": o.get("fiyat"), "meta": {**(o.get("meta") or {}), "surum": SURUM, "gorunurluk": gorunurluk_sinifi(claims)}}


# ---------------------------------------------------------------- üyelik ve sözleşmeler
def gecmis_kisileri_gizle(gecmis: list[dict]) -> list[dict]:
    """Paket 1b (28.12.2026): izleyici rolü portföyün değişiklik geçmişinde işlemi yapan kişiyi görmez — e-posta yerine «ekip üyesi»,
    kullanıcı kimliği boş. Kişisi olmayan (sistem) kayıtta alanlar boş kalır; zaman, eylem ve kayıt aynı. Girdi değiştirilmez."""
    from pvquant.services.alarm_service import EKIP_UYESI
    return [{**g, "aktor_eposta": EKIP_UYESI if (g.get("aktor_eposta") or g.get("aktor_id")) else g.get("aktor_eposta"), "aktor_id": None} for g in gecmis]


def _gecmis(tenant_id, nesne_idler: list[str], n: int = 50) -> list[dict]:
    if not nesne_idler:
        return []
    with sistem_baglami() as s:   # denetim_izi uygulama rolüne açık değil (denetim_service.listele kalıbı); kiracı süzgeci açık
        rows = s.execute(text("SELECT id, zaman, eylem, nesne_tur, nesne_id, aktor_id, aktor_eposta, ayrinti FROM denetim_izi "
                              "WHERE tenant_id = CAST(:t AS uuid) AND nesne_id = ANY(:ids) ORDER BY id DESC LIMIT :n"),
                         {"t": str(tenant_id), "ids": [str(x) for x in nesne_idler], "n": int(n)}).mappings().all()
    return [{"id": int(r["id"]), "zaman": r["zaman"].isoformat(timespec="seconds"), "eylem": r["eylem"], "nesne_tur": r["nesne_tur"], "nesne_id": r["nesne_id"],
             "aktor_id": str(r["aktor_id"]) if r["aktor_id"] else None, "aktor_eposta": r["aktor_eposta"], "ayrinti": r["ayrinti"] if isinstance(r["ayrinti"], dict) else None} for r in rows]


def hazirlik(uyelikler: list[dict], sozlesmeler: list[dict], tur: str) -> list[dict]:
    """Hazırlık listesi: her koşul {kod, ad, durum (tamam|eksik|uygulanmaz), aciklama}. Analitik portföyde mevzuat koşulları uygulanmaz."""
    if tur not in ("dsg", "toplayici"):
        return [{"kod": k, "ad": HAZIRLIK_AD[k], "durum": "uygulanmaz", "aciklama": "analitik portföy"} for k in HAZIRLIK_AD]
    etkin = [u for u in uyelikler if u.get("onay_durumu") not in ("reddedildi", "geri_cekildi")]
    soz = sozlesmeler[0] if sozlesmeler else None
    out = []
    def _ekle(kod, ok, eksik):
        out.append({"kod": kod, "ad": HAZIRLIK_AD[kod], "durum": "tamam" if ok else "eksik", "aciklama": None if ok else eksik})
    bek = [u.get("santral") for u in etkin if u.get("onay_durumu") != "onaylandi"]
    _ekle("uyelik_onayli", not bek and bool(etkin), ("onay bekleyen: " + ", ".join(map(str, bek))) if bek else "etkin üyelik yok")
    _ekle("sozlesme_dogrulandi", bool(soz) and soz.get("dogrulama") == "dogrulandi" and bool(soz.get("belge_adi")), "doğrulanmış ve belgeli sözleşme yok" if not soz else "sözleşme doğrulanmamış ya da belge yok")
    _ekle("sozlesme_onayli", bool(soz) and soz.get("onay_durumu") == "onaylandi", "sözleşme onayı bekliyor" if soz else "sözleşme yok")
    kk = [u.get("santral") for u in etkin if not u.get("katilimci_kodu")]
    _ekle("katilimci_kodu", not kk, ("katılımcı kodu eksik: " + ", ".join(map(str, kk))) if kk else None)
    uv = [u.get("santral") for u in etkin if not u.get("uevcb")]
    _ekle("uevcb", not uv, ("UEVÇB kodu eksik: " + ", ".join(map(str, uv))) if uv else None)
    _ekle("dagitim_anahtari", bool(soz) and bool(soz.get("dagitim_yontemi")), "sözleşmede dağılım anahtarı yok (varsayımsal sapma anahtarı)")
    _ekle("sorumlu", bool(soz) and bool(soz.get("dengesizlik_sorumlusu")), "sözleşmede dengesizlik sorumlusu yok (beyan yolu)")
    ab = [u.get("santral") for u in etkin if (u.get("kaynak") != "devir") and (str(u.get("gecerli_bas"))[-2:] != "01" or (u.get("gecerli_bit") and str(u.get("gecerli_bit"))[-2:] != "01"))]
    _ekle("ay_basi", not ab, ("ay ortası tarihli üyelik: " + ", ".join(map(str, ab))) if ab else None)
    return out


@_io.kapsamli
def uyelik(tenant_id, portfoy_id, bugun: date | None = None, claims: dict | None = None) -> dict:
    """03 §4.6 `GET /v1/portfoyler/{id}/uyelik`: uyelikler[{plant_id, katilimci, parcalar[{bas, bit, durum, portfoy_ad}]}], sozlesme (yalnız sozlesme:oku),
    hazirlik[], gecmis[] (denetim izi nesne süzgeci). Yazmaz."""
    bugun = bugun or pd.Timestamp.now(tz=fn.IST_AD).date()
    try:
        p_bilgi = pv.portfoy(tenant_id, portfoy_id, bugun)
    except pv.PortfoyHatasi:
        return {"durum": "portfoy_yok", "not": "Portföy bulunamadı."}
    hepsi = pv.uyeler(tenant_id, portfoy_id, None)
    gorur = sozlesme_gorur(claims)
    plant_ids = sorted({u["plant_id"] for u in hepsi})
    uyelikler = []
    for pid in plant_ids:
        satirlar = [u for u in hepsi if u["plant_id"] == pid]
        parcalar = [{"uyelik_id": u.get("id"), "bas": str(u.get("gecerli_bas")), "bit": str(u.get("gecerli_bit")) if u.get("gecerli_bit") else None, "durum": u.get("onay_durumu"),
                     "dogrulama": u.get("dogrulama"), "dogrulama_etkin": u.get("dogrulama_etkin"), "kaynak": u.get("kaynak"), "portfoy_ad": p_bilgi["ad"], "bu_portfoy": True} for u in satirlar]
        try:   # diğer portföylerdeki parçalar (zaman çizelgesi bütün)
            for d_ in pv.santralin_portfoyleri(tenant_id, pid, None):
                if str(d_.get("portfoy_id")) != str(portfoy_id):
                    parcalar.append({"uyelik_id": d_.get("uyelik_id"), "bas": str(d_.get("gecerli_bas")), "bit": str(d_.get("gecerli_bit")) if d_.get("gecerli_bit") else None,
                                     "durum": d_.get("onay_durumu"), "dogrulama": d_.get("dogrulama"), "kaynak": d_.get("kaynak"), "portfoy_ad": d_.get("ad"), "tur": d_.get("tur"), "bu_portfoy": False})
        except Exception:   # noqa: BLE001
            pass
        parcalar.sort(key=lambda x: x["bas"])
        u0 = satirlar[-1]
        uyelikler.append({"plant_id": pid, "santral": u0.get("santral"), "katilimci": u0.get("katilimci_kodu"), "uevcb": u0.get("uevcb"), "segment": u0.get("segment"),
                          "kapasite_kwp": _f(u0.get("capacity_kwp")), "etkin": any(p["durum"] not in ("reddedildi", "geri_cekildi") and p["bu_portfoy"] and (p["bit"] is None or p["bit"] > bugun.isoformat()) and p["bas"] <= bugun.isoformat() for p in parcalar),
                          "parcalar": parcalar})
    sozler = pv.sozlesmeler(tenant_id, portfoy_id=portfoy_id)
    etkin_soz = [z for z in sozler if z.get("onay_durumu") not in ("reddedildi", "geri_cekildi") and (z.get("gecerli_bit") is None or str(z.get("gecerli_bit")) > bugun.isoformat())]
    ids = [str(u.get("id")) for u in hepsi] + [str(z.get("id")) for z in sozler] + [str(portfoy_id)]
    return {"durum": "ok", "portfoy_id": str(portfoy_id), "portfoy": {"ad": p_bilgi["ad"], "tur": p_bilgi["tur"], "gecerli_bas": str(p_bilgi.get("gecerli_bas")), "gecerli_bit": str(p_bilgi["gecerli_bit"]) if p_bilgi.get("gecerli_bit") else None},
            "uyelikler": uyelikler, "sozlesme": sozlesme_suz(etkin_soz[0] if etkin_soz else None, gorur), "sozlesmeler": [sozlesme_suz(z, gorur) for z in sozler] if gorur else None,
            "sozlesme_gorunur": gorur, "hazirlik": hazirlik(hepsi, etkin_soz, p_bilgi["tur"]),
            "gecmis": _gecmis(tenant_id, ids) if gorur else gecmis_kisileri_gizle(_gecmis(tenant_id, ids)),   # Paket 1b: sözleşmeyi görmeyen rol (izleyici) kişiyi de görmez
            "meta": {"surum": SURUM, "gorunurluk": gorunurluk_sinifi(claims), "bugun": bugun.isoformat(), "kurallar": "DSG/toplayıcı üyeliği ay başı (DUY m.34), katılımcı bazında; onay ikinci yöneticiyle (D-8)"}}
