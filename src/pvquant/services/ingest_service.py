"""SCADA yukleme servisi: mevcut ingestion ciktisi -> kalici tablolar."""
from __future__ import annotations
import json
import pandas as pd
from sqlalchemy import text
from pvquant.db import tenant_baglami
from pvquant.services import kalite_sozlugu as _ks   # v2.598 (F4-C): flag süzgeci tek sözlükten
from pvquant.io.ingestion.pipeline import ingest_file

_KOLONLAR = {"power_kw":"power_kw","energy_kwh":"energy_kwh",
             "poa_global":"poa_wm2","t_air":"t_air",
             "t_module":"t_module","wind_speed":"wind_ms"}


OLCUM_SINIRLARI = ("inverter_ac", "plant_gross_ac", "pcc_net", "settlement")   # santral_kunye.olcum_siniri / scada_hourly.sinir sözlüğü (v2598/v2599)


def _sinir_varsayilan(s, plant_id):
    """G4-P5 (26.11.2026): yüklemede ölçüm sınırı verilmediyse santral künyesindeki (santral_kunye.olcum_siniri, bugün geçerli satır)
    beyan kullanılır; o da yoksa NULL (= bilinmiyor; uydurulmaz)."""
    return s.execute(text(
        "SELECT olcum_siniri FROM santral_kunye WHERE plant_id = CAST(:p AS uuid) AND gecerli_bas <= current_date "
        "AND (gecerli_bit IS NULL OR gecerli_bit > current_date) ORDER BY gecerli_bas DESC LIMIT 1"), {"p": str(plant_id)}).scalar()


KULLANILABILIR_FLAGLAR = ("valid", "gunluk_ozet")   # saatlik hesaplara ya da aylık toplamlara giren satırlar (kalite_sozlugu)


class KullanilabilirSatirYokError(ValueError):
    """Paket 5 (D11-02): dosya okundu ama hiçbir satırı kullanılamıyor (hepsi şüpheli/okunamayan/eksik işaretli). ValueError'dır:
    API 422 ve açıklama döner; tek satır yazılmaz, parti kaydı açılmaz."""


_FLAG_ADI = {"unparseable": "okunamayan değer", "eksik": "boş saat", "negative_power": "negatif güç", "night_production": "gece üretimi",
             "over_capacity": "kapasite üstü değer", "frozen_value": "donmuş değer", "duplicate_time": "tekrarlanan zaman",
             "dst_ambiguous": "yaz saati belirsizliği", "partial_hour": "kısmi saat", "sifir_gunduz": "gündüz sıfır üretim"}


def kullanilabilir_satir_denetle(df) -> None:
    """Yazmadan ÖNCE: en az bir satır 'valid' (ya da günlük özet) değilse açıklamalı hata. Kısmi dosya (bir kısmı işaretli) bugünkü
    güvenli politikayla aynen kabul edilir: işaretli satırlar bayrağıyla yazılır, hesaplara girmez."""
    if df is None or len(df) == 0:
        raise KullanilabilirSatirYokError("Dosyada ölçüm satırı yok. Hiçbir şey kaydedilmedi.")
    if "flag" not in getattr(df, "columns", ()):
        return
    bayrak = df["flag"].astype(str)
    if bayrak.isin(KULLANILABILIR_FLAGLAR).any():
        return
    sayim = bayrak.value_counts()
    dokum = ", ".join(f"{_FLAG_ADI.get(k, k)}: {int(v)}" for k, v in sayim.items())
    ipucu = (" Gece üretimi çoğunluktaysa dosyanın saat dilimi yanlış seçilmiş olabilir." if sayim.index[0] == "night_production" else
             " Kapasite üstü değer çoğunluktaysa birim (kW/MW) ya da kurulu güç girişi yanlış olabilir." if sayim.index[0] == "over_capacity" else "")
    raise KullanilabilirSatirYokError(
        f"Dosyadaki {len(df)} satırın hiçbiri kullanılabilir ölçüm değil ({dokum}). Hiçbir şey kaydedilmedi.{ipucu}")


# ---------------------------------------------------------------- T4.5-B (D06-03, D06-04): yeniden yükleme kararı
# Kural: dosyadaki BOŞ, OKUNAMAYAN ya da dosyada HİÇ BULUNMAYAN alan, kayıtlı geçerli değeri silemez.
#  - Güç değeri boş/okunamayan satır, o saat için kayıtlı bir güç varsa YAZILMAZ (reddedilir); kayıtlı satırın tamamı — güç, enerji,
#    bayrak, kaynak, parti — olduğu gibi kalır. Yarım satır yazmak (ör. yalnız ışınımı güncellemek) güç ile parti/kaynak bilgisini
#    ayırırdı; şemada alan başına kaynak tutulmadığı için tutarlı koruma mümkün değildir, bu yüzden satır açık nedenle reddedilir.
#  - Gücü geçerli satırda dosyada bulunmayan/boş yardımcı ölçüm (ışınım, sıcaklık, rüzgâr) kayıtlı değerle KORUNUR.
#  - Enerji güçle bir çifttir: güç aynıysa kayıtlı enerji korunur; güç değiştiyse ve dosyada enerji yoksa satır REDDEDİLİR
#    (T4.5-Ek, 21.12.2026: kayıtlı enerji sessizce düşmez; enerji kolonlu dosya ya da aynı güç ile yeniden yükleme serbesttir).
#  - Sayısal ama geçersiz kalite işaretli yeni satır (kapasite üstü, negatif güç, donmuş değer…) kayıtlı GEÇERLİ ölçümü ezmez (T4.5-Ek).
#  - Işınım korunduysa «gündüz sıfır üretim» bayrağı korunan ışınıma göre yeniden değerlendirilir (bayrak ile veri tutarlı kalır).
#  - Gerçek sıfır bir ölçümdür: yazılır. Bilinçli silme (scada_sil) bu kuralın dışındadır, değişmedi.
_YARDIMCI_ALANLAR = ("poa_wm2", "t_air", "t_module", "wind_ms")
_KIYAS_ALANLARI = ("power_kw", "energy_kwh", "poa_wm2", "t_air", "t_module", "wind_ms", "flag", "kapsama_dk")
_ALAN_ADI = {"power_kw": "güç", "energy_kwh": "enerji", "poa_wm2": "ışınım", "t_air": "ortam sıcaklığı", "t_module": "modül sıcaklığı",
             "wind_ms": "rüzgâr hızı", "flag": "kalite işareti", "kapsama_dk": "ölçüm kapsaması"}
KARAR_ORNEK_SINIRI = 20
RET_NEDENI = {"guc_bos": "güç değeri boş", "guc_okunamadi": "güç değeri okunamadı",
              "enerji_dusecek": "güç değişti ve dosyada enerji değeri yok (kayıtlı enerji kaybolacaktı)"}   # T4.5-Ek (21.12.2026)
# T4.5-Ek: kayıtlı satırın «geçerli ölçüm» sayıldığı işaretler — bunların üzerine sayısal ama geçersiz işaretli yeni satır yazılmaz
GECERLI_KAYIT_ISARETLERI = ("valid", "kisinti", "gunluk_ozet")


def ret_nedeni_adi(neden: str) -> str:
    """`isaretli:<işaret>` nedenleri işaret adıyla okunur; bilinmeyen neden kodu olduğu gibi kalır."""
    if neden.startswith("isaretli:"):
        return f"yeni satır geçersiz kalite işareti taşıyor ({_FLAG_ADI.get(neden[9:], neden[9:])})"
    return RET_NEDENI.get(neden, neden)


def _sayi(v):
    return None if v is None or pd.isna(v) else float(v)


def _esit(a, b) -> bool:
    if a is None or b is None:
        return a is None and b is None
    if isinstance(a, str) or isinstance(b, str):
        return a == b
    return abs(float(a) - float(b)) <= 1e-9 * max(1.0, abs(float(a)), abs(float(b)))


def _utc(ts) -> pd.Timestamp:
    ts = pd.Timestamp(ts)
    return ts.tz_localize("UTC") if ts.tzinfo is None else ts.tz_convert("UTC")


def _damga(ts) -> str:
    return _utc(ts).strftime("%Y-%m-%dT%H:%M:%SZ")


def _temiz_cerceve(res) -> pd.DataFrame:
    clean = res.data if hasattr(res, "data") else res.to_clean_frame()
    return clean.set_index("timestamp") if "timestamp" in clean.columns else clean


def mevcut_satirlar(s, plant_id, df) -> dict:
    """Dosyanın kapsadığı aralıkta kayıtlı satırlar: {ts_utc: alanlar}. Yalnız okur."""
    if df is None or len(df) == 0:
        return {}
    r = s.execute(text(
        "SELECT ts_utc, power_kw, energy_kwh, poa_wm2, t_air, t_module, wind_ms, flag, kapsama_dk, kaynak FROM scada_hourly "
        "WHERE plant_id = CAST(:p AS uuid) AND ts_utc >= :a AND ts_utc <= :b"),
        {"p": str(plant_id), "a": _utc(df.index.min()).to_pydatetime(), "b": _utc(df.index.max()).to_pydatetime()}).mappings().all()
    return {_utc(x["ts_utc"]): dict(x) for x in r}


def yazim_karari(df: pd.DataFrame, mevcut: dict, *, latitude=None, longitude=None) -> tuple[list[dict], dict]:
    """Saf fonksiyon (DB'siz): temiz çerçeve + kayıtlı satırlar → (yazılacak satırlar, karar dökümü).

    Karar sınıfları birbirini dışlar ve toplamı dosyadaki saat sayısıdır: eklenen (o saat kayıtlı değildi), degisen (kayıtlı en az bir
    değer değişir), ayni (hiçbir değer değişmez), reddedilen (yazılmaz; kayıtlı satır korunur). `korunan` ayrı bir sayımdır: yazılan
    satırlardan, dosyada bulunmayan bir alanı kayıtlı değerle taşınan saatler (degisen/ayni içindedir). Önizleme ile kayıt AYNI
    fonksiyonu kullanır; kayıt, kararı yazma işleminin içinde yeniden hesaplar."""
    from pvquant.io.ingestion import validate as _vd
    yazilacak: list[dict] = []
    say = {"eklenen": 0, "degisen": 0, "ayni": 0, "korunan": 0, "reddedilen": 0}
    korunan_alan: dict[str, int] = {}
    ret_neden: dict[str, int] = {}
    ornek: dict[str, list] = {"degisen": [], "korunan": [], "reddedilen": []}
    enerji_birakilan = bayrak_yeniden = 0
    sifir_aday: list[int] = []   # ışınımı korunan, gücü tam 0, bayrağı 'valid' satırlar: güneş yüksekliği toplu hesaplanır
    for ts, row in df.iterrows():
        yeni = {hedef: _sayi(row.get(src)) for src, hedef in _KOLONLAR.items()}
        yeni["flag"] = str(row.get("flag", "valid"))
        k = row.get("kapsama_dk")   # v2.573 (Faz 1 F1-B): saat başına ölçüm kapsaması; yoksa NULL = bilinmiyor
        yeni["kapsama_dk"] = None if k is None or pd.isna(k) else int(round(float(k)))
        m = mevcut.get(_utc(ts))
        if m is None:
            say["eklenen"] += 1
            yazilacak.append({"ts": ts, **yeni})
            continue
        if yeni["power_kw"] is None and m.get("power_kw") is not None:
            neden = "guc_bos" if yeni["flag"] == "eksik" else "guc_okunamadi"
            say["reddedilen"] += 1
            ret_neden[neden] = ret_neden.get(neden, 0) + 1
            if len(ornek["reddedilen"]) < KARAR_ORNEK_SINIRI:
                ornek["reddedilen"].append({"ts_utc": _damga(ts), "neden": neden, "korunan_guc_kw": float(m["power_kw"]),
                                            "korunan_isaret": m.get("flag")})
            continue
        # T4.5-Ek (21.12.2026, ürün sahibi kararı): sayısal ama GEÇERSİZ kalite işaretli yeni satır (kapasite üstü, negatif, donmuş, gece üretimi…)
        # kayıtlı GEÇERLİ ölçümü (gerçek sıfır dâhil) ezmez; satır nedeniyle reddedilir, kayıtlı satır olduğu gibi kalır. Kayıtlı satır da geçersizse
        # korunacak geçerli ölçüm yoktur → eski davranış (yazılır). Geçerli → geçerli yazım (düzeltme, gerçek sıfır) kısıtlanmaz.
        if yeni["flag"] not in GECERLI_KAYIT_ISARETLERI and m.get("flag") in GECERLI_KAYIT_ISARETLERI and m.get("power_kw") is not None:
            neden = f"isaretli:{yeni['flag']}"
            say["reddedilen"] += 1
            ret_neden[neden] = ret_neden.get(neden, 0) + 1
            if len(ornek["reddedilen"]) < KARAR_ORNEK_SINIRI:
                ornek["reddedilen"].append({"ts_utc": _damga(ts), "neden": neden, "korunan_guc_kw": float(m["power_kw"]), "korunan_isaret": m.get("flag"),
                                            "yeni_guc_kw": yeni["power_kw"], "yeni_isaret": yeni["flag"]})
            continue
        # T4.5-Ek: güç değişir ve dosyada enerji yoksa kayıtlı enerji yeni güçle tutarsız kalır; eskiden sessizce düşürülüyordu (veri kaybı).
        # Ürün sahibi kararı: satır gerekçesiyle reddedilir; enerji kolonlu dosyayla ya da aynı güçle yeniden yükleme serbesttir.
        if yeni["energy_kwh"] is None and m.get("energy_kwh") is not None and not _esit(yeni["power_kw"], _sayi(m.get("power_kw"))):
            say["reddedilen"] += 1
            ret_neden["enerji_dusecek"] = ret_neden.get("enerji_dusecek", 0) + 1
            if len(ornek["reddedilen"]) < KARAR_ORNEK_SINIRI:
                ornek["reddedilen"].append({"ts_utc": _damga(ts), "neden": "enerji_dusecek", "korunan_guc_kw": _sayi(m.get("power_kw")), "korunan_isaret": m.get("flag"),
                                            "korunan_enerji_kwh": float(m["energy_kwh"]), "yeni_guc_kw": yeni["power_kw"]})
            continue
        korunanlar = []
        for a in _YARDIMCI_ALANLAR:
            if yeni[a] is None and m.get(a) is not None:
                yeni[a] = float(m[a])
                korunanlar.append(a)
        if yeni["energy_kwh"] is None and m.get("energy_kwh") is not None:   # güç aynı (farklıysa yukarıda reddedildi): kayıtlı enerji taşınır
            yeni["energy_kwh"] = float(m["energy_kwh"])
            korunanlar.append("energy_kwh")
        if "poa_wm2" in korunanlar and yeni["flag"] == "valid" and yeni["power_kw"] == 0.0 and yeni["poa_wm2"] > _vd.ZERO_DAYTIME_IRRADIANCE_WM2:
            sifir_aday.append(len(yazilacak))
        if m.get("flag") == "kisinti" and yeni["flag"] == "valid":
            yeni["flag"] = "kisinti"   # v2.598 kuralı (yazma SQL'iyle aynı): hijyenin kısıntı işareti yeni 'valid' satırla silinmez
        yazilacak.append({"ts": ts, **yeni, "_m": m, "_korunan": korunanlar})
    if sifir_aday and latitude is not None and longitude is not None:
        ix = pd.DatetimeIndex([_utc(yazilacak[i]["ts"]) for i in sifir_aday])
        yuk = _vd._solar_elevation(ix, float(latitude), float(longitude))
        for i, y in zip(sifir_aday, list(yuk)):
            if y > _vd.ZERO_DAYTIME_ELEVATION_DEG:
                yazilacak[i]["flag"] = "sifir_gunduz"
                bayrak_yeniden += 1
    for kayit in yazilacak:
        m = kayit.pop("_m", None)
        korunanlar = kayit.pop("_korunan", [])
        if m is None:
            continue
        fark = {a: [m.get(a), kayit[a]] for a in _KIYAS_ALANLARI
                if not _esit(kayit[a], m.get(a) if a == "flag" else _sayi(m.get(a)))}
        if fark:
            say["degisen"] += 1
            if len(ornek["degisen"]) < KARAR_ORNEK_SINIRI:
                ornek["degisen"].append({"ts_utc": _damga(kayit["ts"]), "alanlar": fark})
        else:
            say["ayni"] += 1
        if korunanlar:
            say["korunan"] += 1
            for a in korunanlar:
                korunan_alan[a] = korunan_alan.get(a, 0) + 1
            if len(ornek["korunan"]) < KARAR_ORNEK_SINIRI:
                ornek["korunan"].append({"ts_utc": _damga(kayit["ts"]), "alanlar": korunanlar})
    karar = {"satir": int(len(df)), "yazilan": len(yazilacak), **say, "korunan_alan": korunan_alan, "ret_nedeni": ret_neden,
             "eski_enerji_birakilan": enerji_birakilan, "isaret_yeniden_degerlendirilen": bayrak_yeniden, "ornek": ornek}
    return yazilacak, karar


def karar_aciklamasi(karar: dict, *, uygulandi: bool) -> list[str]:
    """Kararın insan diliyle dökümü. Önizlemede gelecek kipinde, kayıtta geçmiş kipinde; sayılar aynıdır."""
    e, d, a, r = karar["eklenen"], karar["degisen"], karar["ayni"], karar["reddedilen"]
    if uygulandi:
        out = [f"Dosyadaki {karar['satir']} saatten {e} saat eklendi, {d} saat değişti, {a} saat aynı kaldı, {r} saat alınmadı."]
    else:
        out = [f"Dosyadaki {karar['satir']} saatten {e} saat eklenecek, {d} saat değişecek, {a} saat aynı kalacak, {r} saat alınmayacak."]
    for neden, n in sorted(karar.get("ret_nedeni", {}).items()):
        ilk = next((o["ts_utc"] for o in karar["ornek"]["reddedilen"] if o["neden"] == neden), None)
        out.append(f"{n} saatte {ret_nedeni_adi(neden)}: bu satırlar " + ("alınmadı" if uygulandi else "alınmayacak")
                   + ", kayıtlı ölçüm olduğu gibi " + ("korundu" if uygulandi else "korunacak") + (f" (ilk saat: {ilk})." if ilk else "."))
    if karar["korunan"]:
        dokum = ", ".join(f"{_ALAN_ADI.get(k, k)}: {v} saat" for k, v in sorted(karar["korunan_alan"].items()))
        out.append(f"{karar['korunan']} saatte dosyada bulunmayan değer kayıtlı değerle " + ("korundu" if uygulandi else "korunacak") + f" ({dokum}).")
    if karar.get("eski_enerji_birakilan"):
        out.append(f"{karar['eski_enerji_birakilan']} saatte güç değişti ve dosyada enerji değeri yok: kayıtlı enerji yeni güçle tutarsız "
                   "olacağı için " + ("taşınmadı" if uygulandi else "taşınmayacak") + "; enerji güçten hesaplanır.")
    if karar.get("isaret_yeniden_degerlendirilen"):
        out.append(f"{karar['isaret_yeniden_degerlendirilen']} saatte güç sıfır ve korunan ışınım yüksek: gündüz sıfır üretim şüpheli "
                   + ("sayıldı" if uygulandi else "sayılacak") + ".")
    return out


def yukleme_onizle(tenant_id, plant_id, res, *, latitude=None, longitude=None) -> dict:
    """KAYDETMEDEN karar: aynı dosya aynı seçimlerle kaydedilirse ne olacağını söyler. Tek satır yazmaz, parti açmaz, önbelleğe dokunmaz."""
    df = _temiz_cerceve(res)
    kullanilabilir_satir_denetle(df)
    with tenant_baglami(tenant_id) as s:
        _, karar = yazim_karari(df, mevcut_satirlar(s, plant_id, df), latitude=latitude, longitude=longitude)
    karar["aciklama"] = karar_aciklamasi(karar, uygulandi=False)
    return karar


def yukle_ve_kaydet(tenant_id, plant_id, dosya_yolu, *, capacity_kwp,
                    latitude, longitude, source_timezone,
                    file_format=None, mapping=None,
                    hazir_sonuc=None, sinir: str | None = None) -> dict:
    """hazir_sonuc verilirse ingest_file ATLANIR; Faz 1'de uretilip
    kullanicinin onayladigi sonuc aynen kalicilastirilir. None ise
    eski atomik davranis (yukle+kaydet) aynen gecerli.
    G4-P5: `sinir` = ölçüm sınırı (inverter_ac | plant_gross_ac | pcc_net | settlement); None → santral künyesi beyanı → NULL.
    Pilot protokolü Aşama 2 §7 «sinir dolu» ön koşulu; eski yüklemelerin NULL sınırı yeni yüklemede boş gelirse korunur."""
    if sinir is not None and sinir not in OLCUM_SINIRLARI:
        raise ValueError(f"sinir {', '.join(OLCUM_SINIRLARI)} olmalı")
    res = hazir_sonuc if hazir_sonuc is not None else ingest_file(
        str(dosya_yolu), capacity_kwp=capacity_kwp,
        latitude=latitude, longitude=longitude,
        source_timezone=source_timezone,
        file_format=file_format, mapping=mapping)
    df = _temiz_cerceve(res)
    kullanilabilir_satir_denetle(df)   # Paket 5 (D11-02): sıfır kullanılabilir satır → açıklamalı hata, sıfır yazım
    with tenant_baglami(tenant_id) as s:
        # T4.5-B: aynı santrale eş zamanlı iki yükleme kararı birbirinin eski hâline göre vermesin — işlem süresince santral başına kilit
        s.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:k, 0))"), {"k": f"scada_yukle:{plant_id}"})
        if sinir is None:
            sinir = _sinir_varsayilan(s, plant_id)   # G4-P5
        yazilacak, karar = yazim_karari(df, mevcut_satirlar(s, plant_id, df), latitude=latitude, longitude=longitude)   # T4.5-B (D06-03)
        _q = _j(res, "report")
        try:   # karar dökümü parti kaydına da yazılır (kalıcı iz; şema değişmez — mevcut JSON sütunu)
            _qd = json.loads(_q) if _q else {}
            _qd["yazim_karari"] = karar
            _q = json.dumps(_qd, default=str, ensure_ascii=False)
        except (TypeError, ValueError):
            pass
        batch_id = s.execute(text(
            "INSERT INTO ingestion_batches(tenant_id,plant_id,filename,"
            " format_json,mapping_json,transform_json,quality_json) "
            "VALUES (:t,:p,:f,:fmt,:map,:tr,:q) RETURNING id"),
            {"t": tenant_id, "p": plant_id, "f": str(dosya_yolu),
             "fmt": _kaynakli(_j(res, "file_format")), "map": _j(res, "mapping"),
             "tr": _j(res, "transform"), "q": _q}).scalar()
        _tr = res.transform if hasattr(res, "transform") else None
        _aralik = getattr(_tr, "source_timestep_minutes", None)   # v2.598: kaynak adımı künyeye
        _damga_tipi = getattr(_tr, "kaynak_damga_tipi", None) or "aralik_basi"   # v2.599 (F4-D): kaynağın damga konvansiyonu (çıktı daima aralık başı)
        satirlar = [{"t": tenant_id, "p": plant_id, "b": batch_id, "aralik": (int(_aralik) if _aralik else None), "damga": _damga_tipi,
                     "sinir": sinir, **kayit} for kayit in yazilacak]
        # v2.598 (Faz 4 F4-C): SCADA dosyası birincil kaynaktır (EPİAŞ/canlı satırının üstüne yazar) ama hijyenin koyduğu 'kisinti'
        # bayrağı ve kirpma işareti yeni 'valid' satırla silinmez (bir sonraki hijyen koşusu yeniden değerlendirir); künye sütunları
        # kaynak/alinma_zamani/aralik_dk dolar. T4.5-B: yazılan değerler yazim_karari'nin birleştirdiği değerlerdir (boş alan eskiyi silmez).
        if satirlar:
            s.execute(text(
                "INSERT INTO scada_hourly(tenant_id,plant_id,ts_utc,power_kw,"
                " energy_kwh,poa_wm2,t_air,t_module,wind_ms,flag,batch_id,kapsama_dk,kaynak,alinma_zamani,aralik_dk,kaynak_damga_tipi,sinir) "
                "VALUES (:t,:p,:ts,:power_kw,:energy_kwh,:poa_wm2,:t_air,"
                " :t_module,:wind_ms,:flag,:b,:kapsama_dk,'scada_dosya',now(),:aralik,:damga,:sinir) "
                "ON CONFLICT (plant_id, ts_utc) DO UPDATE SET "
                " power_kw=EXCLUDED.power_kw, energy_kwh=EXCLUDED.energy_kwh,"
                " poa_wm2=EXCLUDED.poa_wm2, t_air=EXCLUDED.t_air,"
                " t_module=EXCLUDED.t_module, wind_ms=EXCLUDED.wind_ms,"
                " flag=(CASE WHEN scada_hourly.flag='kisinti' AND EXCLUDED.flag='valid' THEN 'kisinti' ELSE EXCLUDED.flag END),"
                " batch_id=EXCLUDED.batch_id, kapsama_dk=EXCLUDED.kapsama_dk,"
                " kaynak='scada_dosya', alinma_zamani=now(), aralik_dk=EXCLUDED.aralik_dk, kaynak_damga_tipi=EXCLUDED.kaynak_damga_tipi,"
                " sinir=COALESCE(EXCLUDED.sinir, scada_hourly.sinir)"), satirlar)   # G4-P5: boş sınır eskisini silmez
    _onbellek_gecersiz(tenant_id)   # Paket 5 (D06-02): işlem BAŞARIYLA kapandıktan sonra; hata/geri alma durumunda buraya gelinmez
    karar["aciklama"] = karar_aciklamasi(karar, uygulandi=True)
    return {"batch_id": str(batch_id), "n_satir": len(satirlar), "sinir": sinir, "karar": karar}


def _onbellek_gecersiz(tenant_id) -> None:
    """Paket 5 (D06-02): ölçüm yazıldı/silindi — YALNIZ bu kuruluşun yanıt önbelleği «son bilinen» katmanı ve damga hatırlaması
    geçersizleşir (santral + ilgili portföy + kuruluş uçları). Başka kuruluşa dokunulmaz. Önbellek sorunu yazmayı bozmaz."""
    try:
        from pvquant.services import yanit_onbellegi
        yanit_onbellegi.gecersiz_kil(tenant_id)
    except Exception:   # noqa: BLE001 — önbellek yardımcıdır; veri zaten yazıldı
        pass


def _kaynakli(fmt):
    """Faz 0 (10.11.2026): dosya yüklemesi format_json'a açık kaynak etiketi yazar; önceden yalnız yokluğundan (COALESCE) çıkarılıyordu.
    v2.598 (F4-C, bulgu M7): `_j` JSON METNİ döndürür; eski `dict(fmt)` metinde ValueError, None'da sözlük (psycopg adapte edemez) veriyordu —
    yükleme kaydı 500 düşüyordu. Girdi metin/sözlük/None olabilir; çıktı her zaman JSON metni."""
    if isinstance(fmt, str):
        try:
            d = json.loads(fmt)
        except ValueError:
            d = {}
    else:
        d = dict(fmt or {})
    if not isinstance(d, dict):
        d = {}
    d.setdefault("kaynak", "scada_dosya")
    return json.dumps(d, default=str, ensure_ascii=False)


def _j(res, alan):
    o = getattr(res, alan, None)
    if o is None: return None
    d = o.to_dict() if hasattr(o, "to_dict") else (
        o.model_dump() if hasattr(o, "model_dump") else None)
    return json.dumps(d, default=str, ensure_ascii=False) if d else None


def scada_oku(tenant_id, plant_id, *, gunluk_dahil: bool = False) -> pd.DataFrame:
    """Kalibrasyonun kullanacagi temiz okuma: valid satirlar, UTC index.
    v2.367: gunluk_dahil=True aylik/enerji toplamlari icindir — 'gunluk_ozet'
    bayrakli satirlar (gunluk ozet dosyalari) da okunur; kalibrasyon ve saatlik
    isler varsayilanda onlari GORMEZ."""
    kosul = ("flag IN ('valid','gunluk_ozet')" if gunluk_dahil
             else f"{_ks.sql_kosulu('tazelik')}")
    with tenant_baglami(tenant_id) as s:
        df = pd.read_sql(text(
            "SELECT ts_utc, power_kw, energy_kwh, poa_wm2, t_air,"
            " t_module, wind_ms, kirpma FROM scada_hourly "
            "WHERE plant_id=:p AND " + kosul + " ORDER BY ts_utc"),
            s.connection(), params={"p": plant_id},
            index_col="ts_utc", parse_dates=["ts_utc"])
    return df


def aylik_ozet(df: pd.DataFrame, tz: str | None = None) -> pd.DataFrame:
    """Issue #1 (v2.68): valid saatlik SCADA'dan aylik uretim ozeti.
    Saf fonksiyon — DB'siz test edilir. Girdi: scada_oku ciktisi (UTC index).
    tz verilirse ay siniri o saat diliminin takvimiyle cizilir (durust ay:
    31 Mart 21:00 UTC, Istanbul'da 1 Nisan'dir). tz=None -> UTC takvimi.
    Cikti kolonlari: ay (YYYY-MM), uretim_mwh, saat, kapsam_pct.
    kWh kaynagi: energy_kwh; bos satirda power_kw (saatlik seri: kW x 1h = kWh).
    """
    if df is None or df.empty:
        return pd.DataFrame(columns=["ay", "uretim_mwh", "saat", "kapsam_pct"])
    kwh = df["energy_kwh"].fillna(df["power_kw"])
    idx = df.index.tz_convert(tz) if tz else df.index
    g = kwh.groupby(idx.tz_localize(None).to_period("M"))
    out = pd.DataFrame({
        "uretim_mwh": (g.sum() / 1000.0).round(2),
        "saat": g.count().astype(int),
    })
    ay_saat = out.index.to_timestamp().days_in_month * 24
    out["kapsam_pct"] = (out["saat"] / ay_saat * 100).round(1)
    # v2.316: gozlenen ILK->SON ay arasindaki IC bosluklar satir olarak dogar —
    # verisi olmayan takvim ayi eksenden sessizce dusuyordu (canlida Mayis 2026:
    # 13 aylik aralik 12 cubukla ciziliyordu). uretim_mwh NaN kalir (API katmani
    # _kw ile null basar: durust yokluk, 0 uydurulmaz), saat 0, kapsam 0.
    # BASTAKI aylar uretilmez: 3 aylik verisi olan santral 9 bos yuva gormesin.
    out = out.reindex(pd.period_range(out.index.min(), out.index.max(), freq="M"))
    out["saat"] = out["saat"].fillna(0).astype(int)
    out["kapsam_pct"] = out["kapsam_pct"].fillna(0.0)
    out.insert(0, "ay", out.index.astype(str))
    return out.reset_index(drop=True)


def aylik_uretim(tenant_id, plant_id) -> pd.DataFrame:
    """Ince DB sarmalayici: scada_oku -> aylik_ozet, santralin tz'siyle (v2.68)."""
    with tenant_baglami(tenant_id) as s:
        tz = s.execute(text("SELECT tz FROM plants WHERE id=:p"),
                       {"p": plant_id}).scalar()
    return aylik_ozet(scada_oku(tenant_id, plant_id, gunluk_dahil=True), tz=tz)   # v2.367


def veri_ozeti(tenant_id, plant_id) -> dict:
    """Hafif varlık kontrolü: tüm satırları ÇEKMEDEN sayım + son damga.
    (scada_oku 15 bin satırı yükler; boş-durum kontrolü için israftır.)"""
    from sqlalchemy import text
    from pvquant.db import tenant_baglami
    with tenant_baglami(tenant_id) as s:
        r = s.execute(text(
            f"SELECT count(*) FILTER (WHERE {_ks.sql_kosulu('tazelik')}) AS valid_saat,"
            " max(ts_utc) AS son_ts FROM scada_hourly WHERE plant_id=:p"),
            {"p": plant_id}).first()
    return {"valid_saat": int(r.valid_saat or 0), "son_ts": r.son_ts}


# ---------------- v2.298: "Veriniz sizindir" — dışa aktarma ve silme ----------------
DISA_KOLONLAR = ("ts_utc", "power_kw", "energy_kwh", "poa_wm2", "t_air", "t_module", "wind_ms", "flag", "kirpma")


def scada_disa_csv(tenant_id, plant_id, baslangic=None, bitis=None) -> str:
    """Müşterinin YÜKLEDİĞİ ham serinin tamamı, yorumsuz CSV (UTC damga; bayrak ve kırpma işaretiyle).
    Giriş ekranındaki söz burada ödenir: dışa aktarım her role açıktır, filtre yalnız tarihtir."""
    from io import StringIO
    from sqlalchemy import text
    import pandas as pd
    from pvquant.db import tenant_baglami
    kosul = "plant_id=:p"
    par: dict = {"p": plant_id}
    if baslangic:
        kosul += " AND ts_utc >= :b"; par["b"] = baslangic
    if bitis:
        kosul += " AND ts_utc < CAST(:e AS timestamptz) + INTERVAL '1 day'"; par["e"] = bitis   # bitiş günü dâhil
    with tenant_baglami(tenant_id) as s:
        df = pd.read_sql(text(f"SELECT {', '.join(DISA_KOLONLAR)} FROM scada_hourly WHERE {kosul} ORDER BY ts_utc"),
                         s.connection(), params=par)
    buf = StringIO()
    df.to_csv(buf, index=False, date_format="%Y-%m-%dT%H:%M:%SZ")
    return buf.getvalue()


def scada_sil(tenant_id, plant_id, baslangic: str, bitis: str) -> int:
    """Ham SCADA satırlarını tarih aralığında siler (bitiş günü dâhil); silinen satır sayısını döner.
    Karne arşivi (skill_daily) BİLEREK korunur: geçmiş sonuç değiştirilmez, yenisi eklenir — silme
    ham veriyi kaldırır, geçmiş sınav sonuçlarını yeniden yazmaz. Kalibrasyon bir sonraki koşuda
    kalan veriyle yeniden öğrenir."""
    from sqlalchemy import text
    from pvquant.db import tenant_baglami
    if not baslangic or not bitis:
        raise ValueError("silme için başlangıç ve bitiş günü zorunlu")
    with tenant_baglami(tenant_id) as s:
        n = s.execute(text(
            "DELETE FROM scada_hourly WHERE plant_id=:p AND ts_utc >= :b "
            "AND ts_utc < CAST(:e AS timestamptz) + INTERVAL '1 day'"),
            {"p": plant_id, "b": baslangic, "e": bitis}).rowcount
    if n:
        _onbellek_gecersiz(tenant_id)   # Paket 5 (D06-02): silinen aralık son damgayı değiştirmeyebilir
    return int(n)
