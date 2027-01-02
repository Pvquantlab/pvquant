"""v2.260 — Dalga 4.13: KGÜP bildirim dosyası (saatlik program) — teslim edilebilir koşudan. 29.10.2026 (F-05/F-06):
eksik saatte 0 yazılmaz (422 + saat listesi), EAK MW, 15 dk yalnız dengeleme birimi, P25/P75, şablon eşlemesi, SHA-256 + kaynak künyesi.

Program günü D için kaynak koşu: D-1 15:30 (İstanbul) öncesinde verilmiş son koşu (dengesizlik simülatörüyle aynı
kural); bugün için henüz 15:30 geçmediyse en son koşu. Kantil: p50 (varsayılan) | p10 | p25 | p75 | p90.
Dosya: pvquant.ext.turkiye.kgup (KGÜP ≤ EAK ≤ kurulu güç; 15 dk dilimleme yalnız params_json.dengeleme_birimi=true ve ≥200 MWh
sıçramada; TPYS CSV — varsayılan biçim TPYS KGUP.csv ile birebir (v2.512), params_json.kgup_sablon ezer; EAK ayrı dosya (TPYS EAK.csv)). Koşu yoksa 409; eksik saat → 422.
Sürüm arşivi (F-06, kgup_surum tablosu) bu sürümde YOK — göç taslağı alembic/taslak/; yanıt SHA-256 ve kaynak künyesini zaten taşır.
01.01.2027: EAK dosyasında gece saatlerine 0 yazılır (eak_gece → kgup.gece_saatleri: santral konumundan gün doğumu ve batımı); gündüz saatlerinde
günün EAK'si (eak_etkin). Program ve KGÜP dosyası değişmez; konum okunamazsa gece ayrımı yapılmaz ve uyarı listesine yazılır. TEİAŞ teyidi yok.
"""
from __future__ import annotations

from pvquant.zaman import PIYASA_TZ

import hashlib
import io
from datetime import date

import pandas as pd

from pvquant.ext.turkiye import kgup as kg
from pvquant.services.karne_kurali import yayin_kosu_sql as _yayin_sql   # v2.597 (F4-B): yayımlanmış koşu süzgeci
from pvquant.ext.turkiye import kurallar as kr
# v2.535 dayanak künyeleri [DUY, GIP_KAPI, TPYS] — bu dosyadaki madde atıflarının birincil yayımı (RG tarih-sayı, karar no); metin kunye.py sicilinden üretildi,
# tests/test_kunye_bekcisi.py sicille eş tutar (kaynak: 03.11.2026 doğrulama arşivi 03_Kaynak_Envanteri).
DAYANAK_KUNYELERI = (
    'DUY: Elektrik Piyasası Dengeleme ve Uzlaştırma Yönetmeliği, RG 14.04.2009-27200; değişiklikler RG 28.03.2015-29309, 30.10.2016-29873, 18.01.2018-30305, 09.08.2019-30857, 02.02.2020-31027, 19.11.2022-32018, 19.12.2023-32404, 17.12.2024-32755, 21.01.2025-32789, 29.12.2025-33122, 19.10.2026-33405, 21.10.2026-33407, 05.12.2026-33451; '
    "GİP kapı kapanışı: DUY m.66/A(1)(f) yetkisiyle EPİAŞ duyurusu 28.08.2018 (01.10.2018'den teslimattan 60 dk önce); KGÜP revizyonu kapanış + 30 dk DUY m.69(1); "
    'TPYS Bildirim Dokümanı: EPİAŞ TPYS Bildirim Dokümanı (EAK ve KGÜP), duyuru 19.02.2025 (ek 648549); KGUP.csv / EAK.csv şablonları 28.02.2018; dayanak DUY RG 17.12.2024-32755'
)

IST = PIYASA_TZ   # v2.599


def kaynak_kosu_df(tenant_id, plant_id, gun: date, kantil: str = "p50", tum_kantiller: bool = False) -> tuple[pd.DataFrame, dict | None]:
    """DB: D-1 15:30 IST öncesi son koşunun D günü saatleri (UTC). Döner (df[ts_utc, kw], koşu bilgisi)."""
    from sqlalchemy import text
    from pvquant.db import tenant_baglami
    kol = {"p50": "p50_kw", "p10": "p10_kw", "p25": "p25_kw", "p75": "p75_kw", "p90": "p90_kw"}[kantil]
    d0 = pd.Timestamp(gun, tz=IST); d1 = d0 + pd.Timedelta(days=1)
    (kh, km), _ = kr.kgup_kesim(gun)                  # 03.11: 1.1.2025'ten D-1 15:30, öncesinde 16:00 (DK-154)
    kesim = (d0 - pd.Timedelta(days=1)).replace(hour=kh, minute=km)
    simdi = pd.Timestamp.now(tz=IST)
    if kesim > simdi:
        kesim = simdi
    with tenant_baglami(tenant_id) as s:
        r = s.execute(text("SELECT id, run_at, mode FROM forecast_runs WHERE plant_id=:p AND run_at <= :k "
                           "AND EXISTS (SELECT 1 FROM forecast_values v WHERE v.run_id=forecast_runs.id AND v.ts_utc >= :a AND v.ts_utc < :b) "
                           f"AND {_yayin_sql('forecast_runs')} "   # v2.597: geriye bakışlı koşu programa kaynak olmaz
                           "ORDER BY run_at DESC LIMIT 1"),
                      {"p": plant_id, "k": kesim.to_pydatetime(), "a": d0.tz_convert("UTC").to_pydatetime(), "b": d1.tz_convert("UTC").to_pydatetime()}).first()
        if r is None:
            return pd.DataFrame(columns=["ts_utc", "kw"]), None
        secim = "ts_utc, p50_kw, p10_kw, p25_kw, p75_kw, p90_kw" if tum_kantiller else f"ts_utc, {kol} AS kw"   # v2.275: toplayıcı çıktısı bandı da ister
        df = pd.read_sql(text(f"SELECT {secim} FROM forecast_values WHERE run_id=:r AND plant_id=:p AND ts_utc >= :a AND ts_utc < :b ORDER BY ts_utc"),
                         s.connection(), params={"r": r.id, "p": plant_id, "a": d0.tz_convert("UTC").to_pydatetime(), "b": d1.tz_convert("UTC").to_pydatetime()}, parse_dates=["ts_utc"])
    df["ts_utc"] = pd.to_datetime(df["ts_utc"], utc=True)
    return df, {"run_id": str(r.id), "run_at": r.run_at.isoformat(), "mode": r.mode, "kesim": kesim.isoformat()}


def eak_etkin(plant: dict, gun: date) -> dict:
    """v2.275 — EAK (emre amade kapasite, MW) o gün için: geçici kısıt (bakım/arıza, bitiş tarihine kadar) > kalıcı EAK alanı
    > AC tavanı > kurulu güç. Kaynak açıkça söylenir. v2.599 (F4-E): kural tek yerde — santral_kunye_service.guc_tanimlari."""
    from pvquant.services.santral_kunye_service import guc_tanimlari
    return guc_tanimlari(plant, gun)["eak"]


def eak_gece(plant: dict, gun: date) -> list[int] | None:
    """01.01.2027 — EAK dosyasında 0 yazılacak gece saatleri (piyasa günü, Türkiye saati) ya da None (konum okunamadı → gece ayrımı yapılmaz).
    eak_etkin günün TEK değerini verir (gündüz EAK'si; program tavanı, olay kaydı, toplayıcı dosyası ve performans hesabı onu okur, DEĞİŞMEDİ); gece/gündüz ayrımı
    saatliktir ve buradan gelir. Hesap santralin enlem ve boylamından (kgup.gece_saatleri): tahmine ve koşuya bağlı değildir."""
    return kg.gece_saatleri(gun, plant.get("lat"), plant.get("lon"))


def eak_gece_bilgisi(gece: list[int] | None, uygulanan: list[int]) -> dict:
    """SAF. Yanıtın `eak_gece` alanı: kural uygulandı mı, EAK'si 0 yazılan saatler, programı 0'dan büyük olduğu için EAK'si korunan gece saatleri
    ve görünür not. Konum okunamadıysa `neden` «konum_yok»tur, not geri düşümü söyler ve `uyarilar` listesine de girer. Uygulandığında not kuralın
    ürün varsayılanı olduğunu ve TEİAŞ teyidinin bulunmadığını söyler (teyit gelene kadar kaldırılmaz)."""
    if gece is None:
        return {"uygulandi": False, "saatler": [], "programli_saatler": [], "neden": "konum_yok", "not": kg.EAK_GECE_KONUM_YOK_NOTU}
    return {"uygulandi": True, "saatler": [int(h) for h in uygulanan], "programli_saatler": [int(h) for h in gece if h not in set(uygulanan)],
            "neden": None, "not": kg.EAK_GECE_NOTU}


KANTILLER = ("p10", "p25", "p50", "p75", "p90")


def _pj(pj) -> dict:
    import json as _j
    return _j.loads(pj) if isinstance(pj, str) else (pj or {})


def sablon_ozeti(pj, sab=None) -> dict:
    """29.10 (v2.506): dışa aktarma şablonunun durumu — müşteri dosyasından öğrenildiyse kaynağı söyler, yoksa «karşılaştırılmadı» notu."""
    from pvquant.ext.turkiye import kgup as kg
    pj = _pj(pj) if not isinstance(pj, dict) else pj
    sab = sab or kg.Sablon.params_json_dan(pj)
    kaynak = pj.get("kgup_sablon_kaynak") or None
    durum = (f"müşteri dosyasından öğrenildi: {kaynak.get('dosya', '?')} ({str(kaynak.get('zaman', ''))[:10]})" if kaynak else kg.SABLON_DURUMU)
    return {"durum": durum, "kolonlar": [getattr(sab, r) for r in sab.roller()], "ayrac": sab.ayrac, "ondalik": sab.ondalik, "kaynak": kaynak,
            "saat_bicim": sab.saat_bicim, "bom": bool(sab.bom), "eak_kolonlar": list(kg.EAK_KOLONLAR)}   # v2.512


SEGMENT_NEDEN = {"lisanssiz_dagitim": "program bildirimi GTŞ/toplayıcı portföyünde yapılır", "oz_tuketim_saatlik": "saatlik mahsuplaşma; program bildirimi yok"}


def segment_notu(pj: dict) -> str | None:
    """v2.641 (02B-B5): KGUP yukumlu olmayan segmentte (lisanssiz dagitim, oz tuketim) ya da segment secilmemisken dosya yine
    uretilir; uyari satiri bunu soyler. Kapi degil: dosya bilgi amacli indirilebilir (denetim 02B-B5: 'KGUP ucunda segment kapisi yok')."""
    from pvquant.ext.turkiye import segment as sg
    from pvquant.services import dengesizlik_service
    seg = dengesizlik_service.segment_bilgisi(pj)
    if seg["segment"] is None:
        return "Segment seçilmedi (Santralim → Piyasa kimliği): KGÜP yükümlülüğü bilinmiyor; dosya bilgi amaçlı üretildi."
    if not seg["kgup_yukumlu"]:
        neden = SEGMENT_NEDEN.get(seg["segment"], "bu segmentte program bildirimi yoktur")
        return f"Beyan edilen segment «{sg.ETIKET.get(seg['segment'], seg['segment'])}» KGÜP yükümlü değil ({neden}); dosya yalnız bilgi amaçlı, TPYS bildirimi gerekmez."
    return None


def saat_araliklari(saatler) -> str:
    """G4-6: eksik saat listesini okunur aralıklara çevirir — [0,1,2,3,18,19,23] → «0–3, 18–19, 23»."""
    h = sorted({int(x) for x in (saatler or [])})
    if not h:
        return "—"
    parcalar: list[str] = []
    bas = onceki = h[0]
    for x in [*h[1:], None]:
        if x is not None and x == onceki + 1:
            onceki = x
            continue
        parcalar.append(f"{bas}–{onceki}" if onceki != bas else f"{bas}")
        if x is not None:
            bas = onceki = x
    return ", ".join(parcalar)


def kirpma_izi(kirpmalar: list[dict], eak_kaynak: str | None = None) -> list[dict]:
    """P6 V2 T1 — SAF. Çekirdeğin kırpma izini yanıt satırlarına çevirir: neden etiketi, kırpılan miktar ve EAK sınırının kaynağı eklenir.
    «ham_mw» tahminin ilk değeridir; aynı saat iki sınıra da takıldıysa iki satır olur (önce kurulu güç, sonra EAK)."""
    out = []
    for k in kirpmalar or []:
        out.append({"saat": int(k["saat"]), "ham_mw": float(k["ham_mw"]), "sinir_mw": float(k["sinir_mw"]), "neden": k["neden"],
                    "neden_etiket": kg.KIRPMA_NEDENLERI.get(k["neden"], k["neden"]),
                    "kirpilan_mw": round(float(k["ham_mw"]) - float(k["sinir_mw"]), 6) if k["neden"] != "negatif" else round(-float(k["ham_mw"]), 6),
                    "sinir_kaynagi": (eak_kaynak if k["neden"] == "eak" else None)})
    return out


def kirpma_notu(iz: list[dict]) -> str | None:
    """P6 V2 T1 — kırpma izinin tek cümlelik özeti (ekran ve dış API için); iz boşsa None."""
    if not iz:
        return None
    parca = []
    for neden, etiket in kg.KIRPMA_NEDENLERI.items():
        saatler = sorted({k["saat"] for k in iz if k["neden"] == neden})
        if saatler:
            parca.append(f"{etiket}: saat {saat_araliklari(saatler)}")
    n = len({k["saat"] for k in iz})
    return (f"Program {n} saatte sınıra göre değiştirildi ({'; '.join(parca)}). Dosyaya sınırlanmış değer yazılır; "
            "tahminin ilk değeri ve uygulanan sınır aşağıdaki listededir.")


def _mw_yaz(v) -> str:
    return f"{float(v):g}".replace(".", ",")


def eak_kaynak_uyarisi(eak_bilgi: dict | None) -> dict | None:
    """P6 V2 T2 — EAK kurulu güçten türetildiyse (kök «kurulu_guc», olay düşümü dâhil) görünür uyarı; değilse None.
    `engelleme` ayrı ayarın (santral_kunye_service.EAK_KAYNAK_ENGELI_AYARI; karar K-4, varsayılan kapalı) o anki durumudur."""
    from pvquant.services import santral_kunye_service as sk
    e = eak_bilgi or {}
    if not sk.eak_kaynagi_eksik_mi(e.get("kaynak")):
        return None
    deger = f" ({_mw_yaz(e['eak_mw'])} MW)" if e.get("eak_mw") is not None else ""
    return {"kod": "eak_kaynagi_kurulu_guc", "kaynak": e.get("kaynak"), "engelleme": sk.eak_kaynak_engeli_acik(),
            "metin": (f"EAK kaynağı eksik: EAK alanı, AC sınırı ya da geçici kısıt girilmemiş; emre amade kapasite kurulu güçten{deger} türetildi. "
                      "Bildirimden önce Santral ayarları › Program sınırları bölümünden EAK ya da AC sınırı girin.")}


def eak_kaynak_engeli(eak_bilgi: dict | None, gun: date) -> dict | None:
    """P6 V2 T2 — engelleme ayarı AÇIK ve EAK kaynağı eksikse dosya üretilmez: {'hata', 'kod': 422, 'neden': 'eak_kaynagi_eksik'}; değilse None."""
    u = eak_kaynak_uyarisi(eak_bilgi)
    if not u or not u["engelleme"]:
        return None
    return {"hata": (f"EAK kaynağı eksik: {gun.strftime('%d.%m.%Y')} dosyası üretilmedi. Emre amade kapasite kurulu güçten türetilmiş; "
                     "Santral ayarları › Program sınırları bölümünden EAK ya da AC sınırı girin, ardından yeniden deneyin."),
            "gun": gun.isoformat(), "kod": 422, "neden": "eak_kaynagi_eksik", "eak": eak_bilgi, "eak_kaynak_uyarisi": u}


# YH-032 (karar [b]): önizleme «program hazır» der; dosyanın indirilip indirilmediğini adım hattı söyler («dosya indirildi (sürüm N)» /
# «program dosyası henüz indirilmedi»). Eski cümle («Dosya PVQuant'ta üretildi») indirilmemiş dosya için de yazılıyor, adımla çelişiyordu.
PROGRAM_HAZIR_NOTU = ("Program hazır; dosya indirildiğinde sürüm olarak kaydedilir. TPYS'ye gönderim ve kabul müşterinin sisteminden yapılır — "
                      "indirilen dosya teslim edilmiş sayılmaz.")


def uret(tenant_id, plant: dict, gun: date, kantil: str = "p50", uevcb: str | None = None) -> dict:
    """Program tablosu + doğrulama + TPYS CSV metni. Koşu yoksa {'hata': ..., 'kod': 409}; eksik saat varsa {'hata', 'kod': 422, 'eksik_saatler'}."""
    import json as _j
    df, kosu = kaynak_kosu_df(tenant_id, plant["id"], gun, kantil)
    if kosu is None:
        return {"hata": "bu gün için teslim penceresi öncesinde verilmiş koşu yok", "gun": gun.isoformat(), "kod": 409}
    pj = plant.get("params_json") or {}
    if isinstance(pj, str):
        pj = _j.loads(pj)
    uevcb = uevcb or plant.get("uevcb") or None   # 01.11 son kontrol: API kwarg geçmiyor; dosya adı santralın kodunu kullanmıyordu (v2.513 niyeti)
    seri = pd.Series(df["kw"].values, index=pd.DatetimeIndex(df["ts_utc"])) / 1000.0   # kW → MW
    kap = float(plant["capacity_kwp"]) / 1000.0
    eak_bilgi = eak_etkin(plant, gun); eak = eak_bilgi["eak_mw"]   # v2.275: EAK alanı / geçici kısıt
    # P6 V2 T3 (karar K-5; varsayılan kapalı): EAK.csv eksik kapasite gerekçesinde esas güç — kapalıyken bugünkü DC, açıkken AC/MWe (tanımlıysa)
    from pvquant.services import santral_kunye_service as _sk
    ac_esasi = _sk.ac_esasi_acik(); _ac_kw = _sk.guc_tanimlari(plant, gun).get("ac_kw")
    # Bağımsız denetim (23.12.2026): esas güç kurulu DC gücü AŞMAZ — AC sınırı DC'nin üstündeyse (AC > DC) esas güç DC'dir (min(AC, DC)) ve nedeni görünür
    _ac_mw = (float(_ac_kw) / 1000.0) if _ac_kw else None
    esas_mw, esas_kaynak = (_ac_mw, "ac_tavani") if (ac_esasi and _ac_mw and _ac_mw <= kap + 1e-9) else (kap, "dc_kurulu_guc")
    # v2.521 (P1a): olay kaydı (planlı bakım, arıza, acil kesme, şebeke kesintisi, hasar) saat bazında EAK'yi düşürür; gerekçe sütunu olaydan
    from pvquant.services import olay_service
    etki = olay_service.saatlik_etki(tenant_id, plant, gun)
    gerekce_saat = {h: {g: kw / 1000.0 for g, kw in v["gerekce"].items()} for h, v in etki["saatler"].items()}
    if etki["saatler"]:
        idx_ist = pd.date_range(pd.Timestamp(gun).tz_localize(PIYASA_TZ), periods=24, freq="h")
        eak_seri = pd.Series([max(eak - etki["saatler"].get(h, {"toplam_kw": 0.0})["toplam_kw"] / 1000.0, 0.0) for h in range(24)], index=idx_ist)
        eak_bilgi = {**eak_bilgi, "olay_saat": len(etki["saatler"]), "olay_en_cok_mw": round(max(v["toplam_kw"] for v in etki["saatler"].values()) / 1000.0, 3),
                     "kaynak": eak_bilgi["kaynak"] + "+olay"}
    else:
        eak_seri = eak
    engel = eak_kaynak_engeli(eak_bilgi, gun)   # P6 V2 T2: ayar kapalıyken (varsayılan) her zaman None
    if engel:
        return {**engel, "kosu": kosu}
    gece = eak_gece(plant, gun)   # 01.01.2027: gece saatlerinde EAK 0 (programı 0 olan saatte); None → konum okunamadı, gece ayrımı yok
    son = kg.program_uret(seri, gun.isoformat(), uevcb or plant.get("uevcb") or str(plant["id"])[:8].upper(), kap, eak_mw=eak_seri, kantil=None, gece_saatleri=gece)
    if son.eksik_saatler:
        return {"hata": f"{gun.strftime('%d.%m.%Y')} programı üretilemedi: {saat_araliklari(son.eksik_saatler)} saatleri için tahmin yok; KGÜP'e 0 yazılmaz. Tahmin yayını tamamlanınca yeniden deneyin.",   # QA İ-2: uç ?gun= ile her gün için çağrılır   # G4-6 (UAT 21.11): müşteri dili, saat aralıkları
                "gun": gun.isoformat(), "kod": 422, "eksik_saatler": son.eksik_saatler, "kosu": kosu}
    hatalar = kg.dogrula(son, kap)
    dengeleme_birimi = bool(pj.get("dengeleme_birimi"))
    tablo = kg.ceyrek_dilimle(son) if (son.sicrama_saatleri and dengeleme_birimi) else son.tablo
    sab = kg.Sablon.params_json_dan(pj)
    baytlar = kg.csv_baytlari(tablo, sab)
    eak_metin = kg.eak_csv_metni(son.tablo, esas_mw, gerekce_saat=gerekce_saat)   # v2.512: TPYS EAK.csv; fark «kaynak yetersizliği»; v2.521: olay gerekçesi; T3: esas güç (kapalıyken = kap)
    uyarilar = son.uyarilar + hatalar   # v2.513 rötuş: şablon durumu artık uyarı değil (sablon.durum alanında; v2.512'den beri TPYS ile birebir)
    seg_notu = segment_notu(pj)   # v2.641 (02B-B5): KGUP yukumlu olmayan segment / secilmemis segment uyari satiri
    if seg_notu:
        uyarilar.append(seg_notu)
    if son.sicrama_saatleri and not dengeleme_birimi:
        uyarilar.append(f"≥200 MWh saatlik değişim var (saat {', '.join(map(str, son.sicrama_saatleri))}); santral dengeleme birimi değil, 15 dk satırı üretilmedi (DUY m.69(3))")
    # v2.287: gün içi revizyon kapısı (md. 69(1)) — öğlen örneğiyle; öneri kantili dengesizlik servisinden
    ogle = kg.gun_ici_revizyon_penceresi(pd.Timestamp(gun).tz_localize(PIYASA_TZ) + pd.Timedelta(hours=12))
    gip = {"kural": "Her teslimat saatinin gün içi piyasa kapısı 1 saat önce kapanır; KGÜP revizyonu kapanış + 30 dakikaya kadar.",
           "ornek_teslimat": "12:00", "ornek_kapi": str(ogle["gip_kapi_kapanis"].time())[:5], "ornek_revizyon_son": str(ogle["kgup_revizyon_son"].time())[:5]}
    oneri = None
    try:
        from pvquant.services import dengesizlik_service, piyasa_service
        idx = pd.date_range(pd.Timestamp.now(tz="UTC") - pd.Timedelta(days=30), periods=30 * 24, freq="h")
        oneri = dengesizlik_service.oneri_kantili(piyasa_service.fiyatlar(idx), dengesizlik_service.katsayilar(plant.get("params_json")))
    except Exception:   # noqa: BLE001 — öneri süsleme; KGÜP üretimi düşmez
        oneri = None
    eak_uyarisi = eak_kaynak_uyarisi(eak_bilgi)   # P6 V2 T2: EAK kurulu güçten türetildiyse görünür uyarı (dosya tabandaki gibi üretilir)
    if eak_uyarisi:
        uyarilar.append(eak_uyarisi["metin"])
    if ac_esasi:   # P6 V2 T3: karar açıkken sınırlama ve esas güç görünür nedenle yazılır
        sn = eak_bilgi.get("sinirlandi")
        if sn:
            uyarilar.append(f"EAK alanı ({_mw_yaz(sn['istenen_mw'])} MW) AC sınırının ({_mw_yaz(sn['sinir_mw'])} MW) üstünde; EAK {_mw_yaz(sn['sinir_mw'])} MW ile sınırlandı (AC esası).")
        if esas_kaynak != "ac_tavani":
            uyarilar.append((f"AC sınırı ({_mw_yaz(_ac_mw)} MW) kurulu DC gücün ({_mw_yaz(kap)} MW) üstünde" if _ac_mw else "AC sınırı tanımlı değil")
                            + "; EAK dosyasındaki eksik kapasite kurulu DC güce göre hesaplandı (kapasite kaynağı DC güç).")
    gece_bilgi = eak_gece_bilgisi(gece, son.gece_saatleri)
    if gece_bilgi["neden"]:   # geri düşüm görünür: gece saatleri ayrılamadı, EAK 24 saate yazıldı
        uyarilar.append(gece_bilgi["not"])
    iz = kirpma_izi(son.kirpmalar, eak_bilgi.get("kaynak"))   # P6 V2 T1: yalnız ek alan; tablo ve CSV aynı
    return {"gun": gun.isoformat(), "kantil": kantil, "kosu": kosu, "uyarilar": uyarilar, "sicrama_saatleri": son.sicrama_saatleri,
            "kirpmalar": iz, "kirpma_notu": kirpma_notu(iz), "eak_kaynak_uyarisi": eak_uyarisi,
            "eak_esas_guc": {"mw": round(float(esas_mw), 3), "kaynak": esas_kaynak, "ac_esasi": ac_esasi},   # P6 V2 T3: EAK.csv eksik kapasitesinin esas aldığı güç
            "dengeleme_birimi": dengeleme_birimi, "luy_istisna": bool(pj.get("luy_istisna")), "gip": gip, "oneri": oneri,
            "toplam_mwh": round(float(son.tablo["kgup_mwh"].sum()), 3), "eak": eak_bilgi,   # v2.275
            "eak_gece": gece_bilgi,   # 01.01.2027: gece saatlerinde EAK 0 (satirlar[].eak_mw ve EAK.csv aynı değeri taşır); `eak.eak_mw` günün gündüz değeridir
            "satirlar": [{"saat": int(r.saat), "kgup_mwh": float(r.kgup_mwh), "eak_mw": float(r.eak_mw), "eak_mwh": float(r.eak_mw)}   # eak_mwh: eski alan adı (aynı değer, MW); yeni istemciler eak_mw okur
                         for r in son.tablo.itertuples()],
            "csv": baytlar.decode("utf-8-sig"), "bom": bool(sab.bom), "dosya_adi": f"KGUP_{(uevcb or 'UEVCB')}_{gun.isoformat()}_{kantil}.csv",
            "sha256": hashlib.sha256(baytlar).hexdigest(), "sablon": sablon_ozeti(plant.get("params_json"), sab),
            "eak_csv": eak_metin, "eak_dosya_adi": f"EAK_{(uevcb or 'UEVCB')}_{gun.isoformat()}.csv",   # v2.512
            "eak_sha256": hashlib.sha256(eak_metin.encode("utf-8")).hexdigest(),
            "takvim": kg.TAKVIM, "teslim": kg.teslim_durumu(),
            "bildirim": PROGRAM_HAZIR_NOTU}
