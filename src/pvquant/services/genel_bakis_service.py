"""v2.608 (Faz 5 F5-B) — GENEL BAKIŞ: müşterinin ilk ekranı, dört iş sorusu, dört kart. Mevcut servisleri ÇAĞIRIR, hesap/formül yazmaz.

  bugun    Bugün ne kadar üretim bekleniyor?   son yayımlanmış tahminin bugünkü P50 toplamı, bugüne kadar gerçekleşen (yalnız bugünün geçerli ölçüm saatleri),
                                                tahmin yayın zamanı + etiketi, son ölçüm tazeliği, sapma (≥6 ortak saat varsa)
  yarin    Yarının üretim programı hazır mı?    hizmet sağlığı KGÜP boyutu (tahmin / hazırlık / bildirim beyanı / KABUL doğrulanamadı / eksikler) + yarının P50 toplamı
  riskler  Açık veri ve operasyon riskleri      yalnız eylem gerektirenler: ölçüm, alarm/olay/iş hatası, mutabakat belgesi, sayaç dosyası, bağlantı; tahmin belirsizliği GİRMEZ
  finans   Finansal durum nedir?                son kayıtlı finansal sonuç (tahmini; hesap durumu), yüklü EPİAŞ bildirimi (resmî), ileri maruziyet (senaryo; kayıttan)
Her kart: durum (durum_sozlugu), değer(ler), dönem, tazelik, kapsam, eylem, bağlantı (sayfa kimliği). Ölçüm/tahmin yoksa değer null ve neden yazılır; sıfır uydurulmaz.
Geçmiş ya da demo ölçüm «bugün» diye gösterilmez: gerçekleşen yalnız santralın yerel bugününe düşen saatlerden."""
from __future__ import annotations

import datetime as dt
from zoneinfo import ZoneInfo

import pandas as pd
from sqlalchemy import text

from pvquant.db import tenant_baglami
from pvquant.services import durum_sozlugu as ds
from pvquant.services import gun_kapsami as _gk   # Paket 7: yerel gün kapsamı tek yardımcıdan
from pvquant.services import kalite_sozlugu as _ks
from pvquant.zaman import PIYASA_TZ

SAPMA_ASGARI_SAAT = 6   # bugünkü sapma ancak en az bu kadar ortak saat (ölçüm + tahmin) varsa yazılır
BAGLANTI = {"bugun": "santralim", "yarin": "kgup", "riskler": "veri", "finans": "finans"}   # F5-A: program kartları KGÜP sayfasında
HESAP_DURUMU_AD = {"tam": "tam hesap", "kismi": "kısmi hesap", "senaryo": "senaryo", "hesaplanamadi": "hesaplanamadı"}   # web lib/durum.ts HESAP_DURUMU ile aynı
# 15.11.2026 (Genel bakış turu): kart rozeti sözcüğü — sözlük etiketi «Sağlıklı» finans kartında kesin tutar, program kartında resmî kabul ima ediyordu.
# Durum kodu ve renk sözlükten değişmez; yalnız sözcük kartın gerçekten doğruladığı şeyi söyler.
FEM_ETIKET = {"tam": "Tahmini hesap hazır", "kismi": "Tahmini hesap kısmi", "senaryo": "Senaryo hesabı"}   # «hazır» = bütün saatler ölçülü ve fiyatlı (tam); kısmi ayrı sözcük
PROGRAM_HAZIR_ETIKET = "Program hazır"   # TPYS kabulü ayrı adım: her yanıtta «doğrulanamadı» (durum_sozlugu.kgup_durumu dogrulanmayan)
# YH-032: program zincirinin eylem cümleleri (tek yerde; Genel bakış ve KGÜP sayfası aynı yanıttan okur)
EYLEM_SEGMENT = "Santralim › Santral ayarları'ndan piyasa segmentini seçin"
EYLEM_TAHMIN = "tahmin yoksa elle tahmin isteyin; sorun sürerse destek"
EYLEM_INDIR = "KGÜP sayfasından program dosyasını indirin"
EYLEM_BEYAN = "TPYS'ye bildirdiğiniz dosyayı yükleyin (bildirim beyanı)"
# karar [a]: bildirim saati (15:30) geçtikten sonra «dosyayı üretin / indirin» denmez — yapılabilecek iş gün içi revizyondur; düzey değişmez
EYLEM_SAAT_GECTI = ("bildirim saati geçti: bildirim yaptıysanız dosyayı beyan olarak yükleyin; yapmadıysanız teslim günü KGÜP sayfasındaki "
                    "gün içi revizyon önerisini izleyin")
# #171-2: bildirim saati geçmiş, beyan ZATEN yüklü, yalnız öneri dosyası indirilmemiş — «beyanı yükleyin» denmez (yüklü). Kalan iş kıyastır:
# «Bildirilen KGÜP ile kıyas» indirilmiş öneri ister. Hüküm «Dikkat» kalır (durum_sozlugu; burada düzey hesaplanmaz).
EYLEM_KIYAS_ICIN_INDIR = "bildirim beyanı yüklü; öneriyle saat saat kıyas için KGÜP sayfasından program dosyasını indirin"
BEYAN_ETIKET = "Müşteri beyanı var"      # bildirim adımı: yeşil = adım tamam (beyan dosyası yüklü); sözcük resmî kabul ima etmez


def _tz(plant: dict) -> ZoneInfo:
    try:
        return ZoneInfo(plant.get("tz") or PIYASA_TZ)
    except Exception:  # noqa: BLE001
        return ZoneInfo(PIYASA_TZ)


def _gun(df: pd.DataFrame | None, gun: dt.date, tz: ZoneInfo, lat=None, lon=None) -> "_gk.GunKapsami":
    """Paket 7 (T-02): yerel günün kapsamı ortak yardımcıdan (özet, portföy ve raporla aynı kural)."""
    return _gk.gun_kapsami(df, getattr(tz, "key", None) or str(tz), lat, lon, gunler=[gun])[gun]


def _gun_toplami(df: pd.DataFrame | None, gun: dt.date, tz: ZoneInfo, lat=None, lon=None) -> tuple[float | None, int]:
    """Yerel güne düşen P50 toplamı (kWh) ve saat sayısı; koşu o günü kapsamıyorsa (None, 0).
    Paket 7: günün hiçbir gündüz saati geçerli değilse toplam None'dır (gece satırlarının 0'ı «0 kWh» sayılmaz); saat sayısı var olan satırlardır."""
    k = _gun(df, gun, tz, lat, lon)
    return (None if k.toplam_kwh is None else round(k.toplam_kwh, 1)), k.saat


def _beklenen_notu(k: "_gk.GunKapsami") -> dict | None:
    """Kart alanı: gün tam değilse kapsam sözlüğü (kapsam, gecerli/beklenen gündüz saati, neden, aciklama); tam günde None."""
    return None if k.tam else k.sozluk()


def _bugun_gercek(s, plant_id: str, gun: dt.date, tz: ZoneInfo) -> pd.Series:
    """Bugünün (yerel) geçerli ölçüm saatleri: ts_utc → power_kw (kWh/saat). Dünkü ya da demo satır girmez."""
    bas = dt.datetime.combine(gun, dt.time(0), tzinfo=tz).astimezone(dt.timezone.utc)
    bit = dt.datetime.combine(gun + dt.timedelta(days=1), dt.time(0), tzinfo=tz).astimezone(dt.timezone.utc)
    rows = s.execute(text(f"SELECT ts_utc, power_kw FROM scada_hourly WHERE plant_id = :p AND ts_utc >= :a AND ts_utc < :b AND {_ks.sql_kosulu('rapor')} ORDER BY ts_utc"),
                     {"p": plant_id, "a": bas, "b": bit}).all()
    if not rows:
        return pd.Series(dtype=float)
    ix = pd.DatetimeIndex([pd.Timestamp(r[0]).tz_localize("UTC") if pd.Timestamp(r[0]).tzinfo is None else pd.Timestamp(r[0]).tz_convert("UTC") for r in rows])
    return pd.Series([float(r[1]) if r[1] is not None else float("nan") for r in rows], index=ix).dropna()


def _kart(durum, neden: str, etiket: str | None = None, **ek) -> dict:
    d = ds.Durum(durum)
    return {"durum": d.value, "etiket": etiket or ds.etiket(d), "neden": neden, **ek}


def _bugun_karti(santral: dict, df, gercek: pd.Series, gun: dt.date, tz: ZoneInfo, simdi: dt.datetime, hs_santral: dict | None) -> dict:
    _k = _gun(df, gun, tz, santral.get("lat"), santral.get("lon"))
    beklenen, saat = (None if _k.toplam_kwh is None else round(_k.toplam_kwh, 1)), _k.saat
    gerceklesen = round(float(gercek.sum()), 1) if len(gercek) else None
    sapma = None; sapma_not = None; ortak = 0
    if df is not None and not df.empty and len(gercek):
        ix = pd.DatetimeIndex(df.index); ix = ix.tz_localize("UTC") if ix.tz is None else ix
        p50 = pd.Series(df["p50_kw"].values, index=ix).reindex(gercek.index).dropna()
        ortak = int(len(p50))
        if ortak >= SAPMA_ASGARI_SAAT and float(p50.sum()) > 0:
            sapma = round((float(gercek.reindex(p50.index).sum()) - float(p50.sum())) / float(p50.sum()) * 100.0, 1)
        else:
            sapma_not = f"sapma için en az {SAPMA_ASGARI_SAAT} ortak saat gerekir (şu an {ortak})"
    veri = (hs_santral or {}).get("boyutlar", {}).get("veri") or ds.veri_durumu(None, None, simdi)
    tahmin = (hs_santral or {}).get("boyutlar", {}).get("tahmin") or ds.tahmin_durumu(None, None, simdi)
    # inceleme: yayın zamanı ve etiketi hizmet sağlığının YAYIMLANMIŞ koşusundan (son_kosu ile aynı süzgeç); kosu_gecmisi süzgeçsizdi
    run_at = tahmin.get("en_yeni_kayit")
    etiket = tahmin.get("etiket_kosu") if run_at else None
    if beklenen is None:
        # Paket 7: koşu bugünü kapsıyor ama gündüz saatleri eksikse neden ayrı söylenir (0 kWh yazılmaz)
        durum, neden = (ds.Durum.KRITIK, "bugünün gündüz saatleri için tahmin yok (hava verisi eksik)" if _k.neden == _gk.NEDEN_EKSIK else "bugünü kapsayan yayımlanmış tahmin yok")
    else:
        durum = ds.en_kotu([tahmin["uretim"]["durum"], veri["durum"]])
        neden = tahmin["uretim"]["neden"] if tahmin["uretim"]["durum"] != "saglikli" else veri["neden"]
    eylem = ("bugünün ölçümünü yükleyin ya da bağlantıyı kontrol edin" if veri["durum"] in ("kritik", "dikkat") else None)
    return _kart(durum, neden, beklenen_kwh=beklenen, beklenen_saat=saat, beklenen_kapsam=_beklenen_notu(_k), gerceklesen_kwh=gerceklesen, gerceklesen_saat=int(len(gercek)), ortak_saat=ortak,
                 sapma_pct=sapma, sapma_not=sapma_not,
                 tahmin={"yayin": run_at, "etiket": etiket, "yas_saat": tahmin.get("yas_saat"), "durum": tahmin["uretim"]["durum"]},
                 olcum={"son": veri.get("en_yeni_kayit"), "son_alim": veri.get("son_veri_alimi"), "yas_saat": veri.get("yas_saat"), "durum": veri["durum"], "etiket": veri["etiket"]},
                 donem=gun.isoformat(), kapsam="seçili santral", eylem=eylem, baglanti=BAGLANTI["bugun"])


def program_zinciri(hs_santral: dict | None) -> tuple[dict, str | None]:
    """YH-032 — yarının program zinciri (dört adım) ve TEK eylem cümlesi. Kaynak hizmet sağlığının KGÜP boyutudur (durum_sozlugu.kgup_durumu);
    burada durum hesaplanmaz, yalnız eylem seçilir. Genel bakışın «Yarın programı» bölümü ve KGÜP sayfasının adım hattı bu işlevin çıktısını
    gösterir (KGÜP sayfası aynı `/genel-bakis` yanıtını okur). Bildirim saati geçtiyse eylem gün içi revizyona yönlendirir."""
    kg = (hs_santral or {}).get("boyutlar", {}).get("kgup") or ds.kgup_durumu(None, None, None, None, None)
    adimlar = kg.get("adimlar")
    if adimlar and adimlar["bildirim"]["durum"] == "saglikli":   # paylaşılan sözlük sonucu değiştirilmez; bu kart için kopya
        adimlar = {**adimlar, "bildirim": {**adimlar["bildirim"], "etiket": BEYAN_ETIKET}}
        kg = {**kg, "adimlar": adimlar}
    pencere = (kg.get("pencere") or {}).get("durum")
    eylem = None
    if kg["durum"] == "uygulanmiyor":
        eylem = None
    elif "segment" in (kg.get("eksik") or []):
        eylem = EYLEM_SEGMENT
    elif adimlar and adimlar["tahmin"]["durum"] != "saglikli":
        eylem = EYLEM_TAHMIN
    elif adimlar and pencere == "gecikti" and adimlar["bildirim"]["durum"] != "saglikli":
        eylem = EYLEM_SAAT_GECTI
    elif adimlar and pencere == "gecikti" and adimlar["hazirlik"]["durum"] != "saglikli":   # #171-2: beyan yüklü, yalnız dosya indirilmemiş
        eylem = EYLEM_KIYAS_ICIN_INDIR
    elif adimlar and adimlar["hazirlik"]["durum"] != "saglikli":
        eylem = EYLEM_INDIR
    elif adimlar and adimlar["bildirim"]["durum"] != "saglikli" and pencere != "erken":   # 15.11: pencere açılmadan eylem istenmez (veri_bekleniyor = ritim)
        eylem = EYLEM_BEYAN
    return kg, eylem


def _program_mwh(kg: dict, yarin: dt.date, program_onizleme: dict | None) -> tuple[float | None, str | None]:
    """YH-032 — yarının program toplamı (MWh) ve dayandığı koşunun zamanı: KGÜP sayfasının gösterdiği önizlemenin AYNI gövdesinden
    (P50; kesim öncesi koşu, EAK sınırı uygulanmış). Yalnız program yükümlüsü santralde ve önizleme aynı teslim gününü anlatıyorsa; yoksa None
    (Genel bakış o zaman «yarın beklenen» tahminini gösterir, sayı uydurulmaz)."""
    o = program_onizleme or {}
    if not kg.get("adimlar") or str(o.get("gun") or "")[:10] != yarin.isoformat() or o.get("toplam_mwh") is None:
        return None, None
    return round(float(o["toplam_mwh"]), 3), (o.get("kosu") or {}).get("run_at")


def _yarin_karti(df, yarin: dt.date, tz: ZoneInfo, hs_santral: dict | None, simdi: dt.datetime, santral: dict | None = None,
                 program_onizleme: dict | None = None) -> dict:
    _k = _gun(df, yarin, tz, (santral or {}).get("lat"), (santral or {}).get("lon"))
    beklenen, saat = (None if _k.toplam_kwh is None else round(_k.toplam_kwh, 1)), _k.saat
    kg, eylem = program_zinciri(hs_santral)
    program_mwh, program_kosu = _program_mwh(kg, yarin, program_onizleme)
    return _kart(kg["durum"], kg["neden"], etiket=(PROGRAM_HAZIR_ETIKET if kg["durum"] == "saglikli" else None), beklenen_kwh=beklenen, beklenen_saat=saat, beklenen_kapsam=_beklenen_notu(_k), program=kg, donem=yarin.isoformat(), kapsam="seçili santral",
                 program_mwh=program_mwh, program_kosu=program_kosu,   # YH-032: KGÜP sayfasıyla aynı sayı (aynı önizleme gövdesi)
                 eylem=eylem, baglanti=BAGLANTI["yarin"], not_="Program dosyası PVQuant'ta üretilir; TPYS'ye gönderim ve kabul müşterinin sisteminden yapılır ve burada doğrulanamaz.")


def _risk_karti(tenant_id, plant: dict, hs_santral: dict | None, hs: dict | None, simdi: dt.datetime) -> dict:
    b = (hs_santral or {}).get("boyutlar", {})
    liste = []
    v = b.get("veri")
    if v and v["durum"] in ("kritik", "dikkat"):
        liste.append({"kod": "olcum", "durum": v["durum"], "baslik": "Üretim ölçümü eksik ya da gecikmiş", "ayrinti": v["neden"], "zaman": v.get("en_yeni_kayit"), "baglanti": "veri"})
    a = b.get("alarm")
    if a and a["durum"] in ("kritik", "dikkat"):
        if a.get("acik_kritik") or a.get("acik_uyari"):
            n = int(a.get("acik_kritik") or 0) + int(a.get("acik_uyari") or 0)
            liste.append({"kod": "alarm", "durum": "kritik" if a.get("acik_kritik") else "dikkat", "baslik": f"{n} okunmamış alarm", "ayrinti": "son 7 gün; zil simgesinden okuyun", "baglanti": "santralim"})
        if a.get("suren_olay"):
            liste.append({"kod": "olay", "durum": "dikkat", "baslik": f"{int(a['suren_olay'])} süren olay", "ayrinti": "bitişini Olay kaydı'ndan verin; program tavanını düşürür", "baglanti": "olaylar"})
        if a.get("son_is_hatasi") and ds.yas_saat(a["son_is_hatasi"], simdi) is not None and ds.yas_saat(a["son_is_hatasi"], simdi) <= ds.ESIK["is_hatasi_saat"]:
            liste.append({"kod": "is_hatasi", "durum": "dikkat", "baslik": f"Otomatik işlem başarısız: {a.get('son_is', 'iş')}", "ayrinti": "son 48 saat; ayrıntı Veri yükleme › gece işlemleri",
                          "zaman": a["son_is_hatasi"], "baglanti": "veri"})
    m = b.get("mutabakat")
    if m and m["durum"] == "dikkat":   # G4-B (K-A): plan dışı / uygulanmıyor / doğrulanamadı risk DEĞİL; yalnız eylemli «dikkat»
        liste.append({"kod": "mutabakat", "durum": "dikkat", "baslik": "DSG uzlaştırma bildirimi temin edilmedi" if m.get("eylem") == "temin" else "Uzlaştırma belgesi eksik",
                      "ayrinti": m["neden"], "baglanti": "mutabakat"})
    # sayaç dosyası ve bağlantı: veri yolu servisinin tazelik hükmü (dosya kaynağında beyan edilen sıklığın iki katı; bağlantıda 48 sa)
    try:
        from pvquant.services import veri_yolu_service as vys
        for y in vys.etkin_yollar(tenant_id, plant, simdi):
            if not y.get("tanimli"):
                continue
            if y["tur"] == "sayac_dosya" and y.get("tazelik") == "dosya_eski":
                liste.append({"kod": "sayac", "durum": "dikkat", "baslik": "Sayaç dosyası eski", "ayrinti": y.get("veri_etiketi") or y.get("tazelik_etiketi"), "zaman": y.get("son"), "baglanti": "sayac"})
            elif y["tur"] in ("modbus_sunspec", "iec104", "inverter_bulut_api", "epias_seffaflik"):
                bag = y.get("baglanti") or {}
                if bag.get("durum") == "hata" or y.get("tazelik") in ("gecikmis",):
                    liste.append({"kod": "baglanti", "durum": "dikkat", "baslik": f"Bağlantı sorunu: {y.get('etiket')}", "ayrinti": bag.get("etiket") or y.get("veri_etiketi"),
                                  "zaman": y.get("son"), "baglanti": "santralim"})
    except Exception:  # noqa: BLE001 — veri yolu okunamazsa risk listesi düşmez; eksikliği yazılır
        liste.append({"kod": "baglanti", "durum": "dogrulanamadi", "baslik": "Bağlantı durumu okunamadı", "ayrinti": "veri kaynakları sınanamadı", "baglanti": "santralim"})
    liste.sort(key=lambda x: ds.SIRA.index(ds.Durum(x["durum"])))
    durum = ds.en_kotu([x["durum"] for x in liste]) if liste else ds.Durum.SAGLIKLI
    neden = liste[0]["baslik"] if liste else "eylem gerektiren açık risk yok"
    kiraci = None
    if hs and hs.get("ozet"):
        vs = hs["ozet"]["boyut"].get("veri", {}).get("sayim", {})
        kiraci = {"santral": hs["ozet"]["santral"], "olcum_gecikmis": int(vs.get("kritik", 0) + vs.get("dikkat", 0)),
                  "dikkat": hs["ozet"]["sayim"].get("dikkat", 0), "kritik": hs["ozet"]["sayim"].get("kritik", 0), "baglanti": "portfoy"}
    return _kart(durum, neden, liste=liste, adet=len(liste), kapsam="seçili santral; kuruluş geneli ayrı satırda", kiraci=kiraci,
                 mutabakat_durum=(m["durum"] if m else None),   # G4-B: «açık risk yok» cümlesi uzlaştırma takibi kapalıyken «belgeler yüklü» demesin
                 eylem=(liste[0].get("ayrinti") if liste else None), baglanti=BAGLANTI["riskler"],
                 not_="Tahmin belirsizliği (P10–P90) risk değildir; burada yalnız eylem gerektiren veri ve operasyon maddeleri listelenir.")


def _son_fem(s, plant_id: str):
    return s.execute(text("SELECT hesap_zamani, donem_kodu, donem_bas, donem_bit, toplam_json, maruziyet_json, meta_json FROM finansal_etki_sonuc "
                          "WHERE plant_id = :p ORDER BY hesap_zamani DESC LIMIT 1"), {"p": plant_id}).mappings().first()


def _finans_karti(r, tenant_id, plant: dict, hs_santral: dict | None, simdi: dt.datetime) -> dict:
    """`r` = son finansal_etki_sonuc satırı (oturum dışında çağrılır: mutabakat servisi kendi oturumunu açar, iç içe bağlantı tutulmaz)."""
    from pvquant.services import mutabakat_service as ms
    hesaplanamiyor = None
    fem = None
    if r is None:
        fem_durum = ds.Durum.VERI_BEKLENIYOR
        hesaplanamiyor = "kayıtlı finansal sonuç yok: gece hesabı ölçüm ve piyasa fiyatı ister"
    else:
        top = r["toplam_json"] or {}; meta = r["meta_json"] or {}; ma = r["maruziyet_json"] or {}
        hd = meta.get("hesap_durumu")
        on_hesap = meta.get("on_hesap") if isinstance(meta.get("on_hesap"), dict) else None   # K-1 (M4b)
        fem_durum = {"tam": ds.Durum.SAGLIKLI, "kismi": ds.Durum.DIKKAT, "senaryo": ds.Durum.DOGRULANAMADI, "hesaplanamadi": ds.Durum.DIKKAT}.get(hd, ds.Durum.DOGRULANAMADI)
        if on_hesap and fem_durum == ds.Durum.SAGLIKLI:   # K-1: ön hesaplı dönemin toplamı kesin değildir — «sağlıklı/hazır» gösterilmez
            fem_durum = ds.Durum.DIKKAT
        if hd == "hesaplanamadi" or top.get("tutar_tl") is None:
            hesaplanamiyor = "ölçüm ya da fiyat eksik; tutar hesaplanamadı"
        q = (ma.get("aralik_tl") or {}) if isinstance(ma, dict) else {}
        fem = {"donem_kodu": r["donem_kodu"], "donem_bas": r["donem_bas"].isoformat(), "donem_bit": r["donem_bit"].isoformat(),
               "hesap_zamani": r["hesap_zamani"].isoformat(timespec="minutes"), "yas_saat": ds.yas_saat(r["hesap_zamani"], simdi),
               "tutar_tl": top.get("tutar_tl"), "alacak_tl": top.get("alacak_tl"), "borc_tl": top.get("borc_tl"), "nitelik_ad": top.get("nitelik_ad"), "eksik": top.get("eksik"),
               "hesap_durumu": hd, "nitelik": "tahmini", "isaret": top.get("isaret"),
               **({"on_hesap": {"etiket": on_hesap.get("etiket"), "donem": on_hesap.get("donem")}} if on_hesap else {}),   # K-1 (M4b): toplam 2027 dengesizlik tutarı HARİÇ
               "maruziyet": ({"aralik_tl": q, "ufuk": ma.get("ufuk"), "nitelik": "senaryo", "program_mwh": ma.get("program_mwh")} if q else None)}
    # resmî: yüklü EPİAŞ bildirimi (son yükleme)
    epias = None
    try:
        d = ms.donemler(tenant_id, plant["id"])
        if d:
            son = d[0]
            bil = ms.bildirim(tenant_id, plant["id"], dt.date.fromisoformat(son["donem"] + "-01"), son["surum"])
            if bil:
                borc = round(sum(k["tutar_tl"] for k in bil["kalemler"] if k["yon"] == "borc"), 2)
                alacak = round(sum(k["tutar_tl"] for k in bil["kalemler"] if k["yon"] == "alacak"), 2)
                epias = {"donem": son["donem"], "surum": son["surum"], "surum_etiket": son["surum_etiket"], "zaman": bil["zaman"], "borc_tl": borc, "alacak_tl": alacak,
                         "net_tl": round(alacak - borc, 2), "nitelik": "resmi_belge", "resmi_durum": "dogrulanmadi", "kalem": len(bil["kalemler"])}
    except Exception:  # noqa: BLE001 — bildirim tablosu okunamazsa resmî satır yok
        epias = None
    m = (hs_santral or {}).get("boyutlar", {}).get("mutabakat")
    durumlar = [fem_durum] + ([m["durum"]] if m and m["durum"] in ("dikkat", "kritik") else [])
    durum = ds.en_kotu(durumlar)
    mutabakat_sorunu = bool(m and m["durum"] in ("dikkat", "kritik"))
    etiket = FEM_ETIKET.get(fem["hesap_durumu"] or "") if fem and not hesaplanamiyor and not mutabakat_sorunu else None   # sorun varsa sözlük sözcüğü kalır
    on_ek = ""
    if fem and fem.get("on_hesap"):   # K-1 (M4b): «hazır» yerine kısmi sözcüğü; neden satırında etiket
        etiket = FEM_ETIKET["kismi"] if etiket == FEM_ETIKET["tam"] else etiket
        on_ek = f"; 2027 dengesizlik tutarı toplam dışı ({fem['on_hesap']['etiket']})"
    neden = hesaplanamiyor or (m["neden"] if m and m["durum"] in ("dikkat", "kritik") else
                               (f"son kayıtlı dönem {fem['donem_kodu']}, {HESAP_DURUMU_AD.get(fem['hesap_durumu'], 'hesap durumu kayıtta yok')}{on_ek}" if fem else "—"))
    return _kart(durum, neden, etiket=etiket, son_sonuc=fem, epias=epias, hesaplanamiyor=hesaplanamiyor, kapsam="seçili santral",
                 eylem=(m["neden"] if m and m["durum"] == "dikkat" else None), baglanti=BAGLANTI["finans"],
                 not_="Tahmini tutarlar PVQuant hesabıdır; resmî alacak/borç yalnız yüklenen EPİAŞ bildirimindeki tutardır. Maruziyet senaryodur.")


TL_GIZLI_NOTU = "Finansal tutarlar izleyici rolünde gösterilmez; Editör ya da Yönetici rolü görür."
TL_GIZLI_KISA = "izleyici rolünde gösterilmez"


def tl_gizle(govde: dict) -> dict:
    """Rapor Faz 0, karar R4 (29.12.2026) — Genel bakış yanıtının İZLEYİCİ kopyası: «Aylık finansal etki» kartındaki tutarlar (tahmini toplam, alacak /
    borç, maruziyet aralığı, EPİAŞ bildirimi tutarları) düşülür (`son_sonuc` içindeki tutar alanları ve `epias` boş); kartın durumu, dönemi ve hesap zamanı kalır (tutar değildir). Girdi DEĞİŞMEZ
    (önbellekteki gövde bütün rollerce paylaşılır). Finans kartı olmayan gövde aynen döner."""
    if not isinstance(govde, dict) or not isinstance(govde.get("finans"), dict):
        return govde
    f = dict(govde["finans"])
    son = f.get("son_sonuc")
    if isinstance(son, dict):   # kayıtlı sonucun kimliği (dönem, hesap zamanı, durum) tutar değildir: kalır; tutar alanları boşalır
        f["son_sonuc"] = {**son, "tutar_tl": None, "alacak_tl": None, "borc_tl": None, "maruziyet": None}
        f["hesaplanamiyor"] = TL_GIZLI_KISA   # şerit bu metni tutarın yerine yazar («—» + neden)
    f["epias"] = None          # EPİAŞ bildirimi tutarları
    f["tl_gizli"] = True
    f["not_"] = TL_GIZLI_NOTU   # durum, etiket, neden ve eylem (ör. «EPİAŞ bildirimini yükleyin») tutar taşımaz: kalır
    return {**govde, "finans": f}


_KART_SIRASI = ("bugun", "yarin", "riskler", "finans")


def pencere_tazele(govde: dict, simdi: dt.datetime | None = None) -> dict:
    """ÖNBELLEKTEN dönen Genel bakış gövdesinin «Yarın programı» kartını o anki bildirim penceresiyle (14:00–15:30) yeniden kurar; KOPYA
    döner, girdi DEĞİŞMEZ (önbellekteki gövde bütün isteklerce paylaşılır). Canlı bulgu (29.12.2026): gövde 15 dk saklanırken «bildirim saati
    açık, N dk kaldı» sayacı ve 15:30 eşiğine bağlı durum / eylem üretildiği anda donuyordu; KGÜP sayfasının adım hattı da aynı yanıtı okur.
    Yenilenen: pencere (durum, kalan dakika), ona bağlı adımlar (program dosyası, bildirim beyanı), kartın durumu / etiketi / nedeni / eylemi ve
    sayfanın genel hükmü. Kural tekrar yazılmaz: `durum_sozlugu.kgup_pencere_tazele` + `program_zinciri` — sonuç aynı anda üretilen gövdeyle
    aynıdır. Dokunulmayan: program sayısı, öteki kartlar. Aynen dönen gövde: program / pencere taşımayan; penceresi zaten güncel olan; teslim
    günü değişmiş olan (gece yarısı — o gövdenin tamamı eskidir, pencere tek başına yeni güne taşınmaz)."""
    yarin = govde.get("yarin") if isinstance(govde, dict) else None
    kg = yarin.get("program") if isinstance(yarin, dict) else None
    eski = kg.get("pencere") if isinstance(kg, dict) else None
    if not isinstance(eski, dict) or not eski.get("durum"):
        return govde
    from pvquant.ext.turkiye import kgup as _kgup
    pencere = _kgup.teslim_durumu(pd.Timestamp(simdi or dt.datetime.now(dt.timezone.utc)))
    if pencere == eski or pencere.get("hedef_gun") != eski.get("hedef_gun"):
        return govde
    kg, eylem = program_zinciri({"boyutlar": {"kgup": ds.kgup_pencere_tazele(kg, pencere)}})
    kart = {**yarin, **_kart(kg["durum"], kg["neden"], etiket=(PROGRAM_HAZIR_ETIKET if kg["durum"] == "saglikli" else None)), "program": kg, "eylem": eylem}
    yeni = {**govde, "yarin": kart}
    durumlar = {k: yeni[k]["durum"] for k in _KART_SIRASI if isinstance(yeni.get(k), dict) and yeni[k].get("durum")}
    if isinstance(govde.get("genel"), dict):
        genel = ds.en_kotu(list(durumlar.values()))
        yeni["genel"] = {**govde["genel"], "durum": genel.value, "etiket": ds.etiket(genel), "eylem_gereken": [k for k, d in durumlar.items() if d in ("kritik", "dikkat")]}
    return yeni


def ozet(tenant_id, plant: dict, simdi: dt.datetime | None = None, program_onizleme: dict | None = None) -> dict:
    from pvquant.services import forecast_service as fs
    from pvquant.services import hizmet_sagligi_service as hs_srv
    from pvquant.services.dengesizlik_service import segment_bilgisi
    simdi = (simdi.astimezone(dt.timezone.utc) if simdi.tzinfo else simdi.replace(tzinfo=dt.timezone.utc)) if simdi else dt.datetime.now(dt.timezone.utc)
    tz = _tz(plant)
    bugun = simdi.astimezone(tz).date(); yarin = bugun + dt.timedelta(days=1)
    pid = str(plant["id"])
    hs = hs_srv.ozet(tenant_id, simdi=simdi)
    hs_santral = next((p for p in hs.get("santraller", []) if p["id"] == pid), None)
    df = fs.son_kosu(tenant_id, pid)
    with tenant_baglami(tenant_id) as s:   # tek oturumda iki okuma; mutabakat/veri yolu servisleri bu blok kapandıktan sonra kendi oturumlarını açar
        gercek = _bugun_gercek(s, pid, bugun, tz)
        fem_satiri = _son_fem(s, pid)
    finans = _finans_karti(fem_satiri, tenant_id, plant, hs_santral, simdi)
    seg = segment_bilgisi(plant.get("params_json"))
    kartlar = {
        "bugun": _bugun_karti(plant, df, gercek, bugun, tz, simdi, hs_santral),
        "yarin": _yarin_karti(df, yarin, tz, hs_santral, simdi, plant, program_onizleme),
        "riskler": _risk_karti(tenant_id, plant, hs_santral, hs, simdi),
        "finans": finans,
    }
    genel = ds.en_kotu([k["durum"] for k in kartlar.values()])
    from pvquant import zaman as _zaman
    vs = ds.santral_sinifi(plant.get("params_json"))   # Faz 0 P0-01 (C1): santral türü / veri türü etiketleri
    return {"zaman": simdi.isoformat(), "santral": {"id": pid, "ad": plant.get("name"), "tz": str(tz), "kapasite_kwp": float(plant.get("capacity_kwp") or 0),
                                                     "segment": seg["segment"], "kgup_yukumlu": seg["kgup_yukumlu"],
                                                     **vs,
                                                     "tz_uyari": _zaman.tz_koordinat_uyumu(plant.get("lon"), str(tz))},   # Faz 0 P0-02: koordinat–dilim uyumu
            "bugun_gun": bugun.isoformat(), "yarin_gun": yarin.isoformat(), **kartlar,
            "genel": {"durum": genel.value, "etiket": ds.etiket(genel), "eylem_gereken": [k for k, v in kartlar.items() if v["durum"] in ("kritik", "dikkat")]},
            "esik": dict(ds.ESIK), "sozluk_surumu": ds.SOZLUK_SURUMU}
