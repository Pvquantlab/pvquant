"""Faz 1 G2 (26.11.2026): gölge paralel model koşusu ARAYÜZLERİ — yalnız izole test için.

Sözleşme (kullanıcı kararı, kısıtlı kapsam):
- SAF: DB yok, ağ yok, arşiv yok, worker kancası yok. Aynı meteo + aynı `simdi` ile her mod (A/B/C) için `tahmin_uret` çağrılır;
  sonuçlar yalnız bellekte döner. Denklem/LightGBM çekirdeği ve eşikler DEĞİŞMEZ — `tahmin_uret` zinciri birebir kullanılır.
- `golge_calistir` arşive YAZMAZ (`run_id` None). Depolama (G1, göç v2667): yalnız `golge_arsivle` yazar — mevcut `arsive_yaz`
  sözleşmesiyle (forecast_runs künyesi: id, mode, model, run_at, ufuk_saat, kalibrasyon_id, etiket='golge'; forecast_values satırları).
  Göç uygulanmamış DB'de CHECK kısıtı INSERT'i reddeder → tek işlem rollback. Worker/uç çağırmaz; yalnız izole test ve ayrı onay.
- C modu artefakt yoksa `tahmin_uret` B'ye düşer ve `geri_dusus` yazar; burada GİZLENMEZ (`mode_gerceklesen` ≠ `mod`).
"""
from __future__ import annotations

import dataclasses
from dataclasses import dataclass

import numpy as np
import pandas as pd
from sqlalchemy import text as _text

from pvquant.services import (
    kalite_sozlugu as _ks,  # flag süzgeci TEK sözlükten (test_kalite_sozlugu_v2598 bekçisi)
)
from pvquant.services.forecast_service import TahminGirdisi, TahminSonucu, arsive_yaz, tahmin_uret
from pvquant.services.karne_kurali import ETIKET_GOLGE, ETIKETLER

GOLGE_MODLAR = ("A", "B", "C")


@dataclass(frozen=True)
class GolgeSonucu:
    """Tek modun gölge sonucu: kıyas için kimlik alanları (mod, yayın zamanı, ufuk) + saatlik çerçeve. Arşiv kimliği yok."""
    mod: str                         # istenen mod
    mode_gerceklesen: str            # tahmin_uret'in döndürdüğü mod (C→B düşüşü görünür)
    model_adi: str                   # barhdadi_bennis | hybrid_residual
    etiket: str                      # daima ETIKET_GOLGE
    run_id: str | None               # golge_calistir: None (yazılmadı); golge_arsivle: forecast_runs.id
    yayin_zamani: pd.Timestamp       # = simdi (bütün modlarda aynı; kıyaslanabilirlik)
    ufuk_saat: int                   # son saat − yayın zamanı
    geri_dusus: str | None
    h: pd.DataFrame
    girdi: TahminGirdisi             # kullanılan mod varyantı (kalibrasyon_id vb. künyeye bununla gider)
    kaynak_sonuc: TahminSonucu       # tahmin_uret çıktısı (arşiv yazımı için; h ile aynı çerçeve)


def golge_kayit_izinli() -> bool:
    """G1 depolama kapısı: 'golge' etiketi forecast_runs CHECK sözlüğünde mi? Göç gelmeden False (BLOCKED)."""
    return ETIKET_GOLGE in ETIKETLER


def golge_girdi(girdi: TahminGirdisi, mod: str) -> TahminGirdisi:
    """Üretim girdisinden mod varyantı türetir; kaynak girdi DEĞİŞMEZ (kopya).
    A: kalibrasyonsuz fizik (kalibrasyon_id/params/zamanı None, model yok, konformal yok)
    B: kalibre fizik (kalibrasyon korunur, model yok, konformal yok)
    C: hibrit (kalibrasyon + model + konformal korunur; model None ise tahmin_uret B'ye düşer, geri_dusus='hibrit_artefakt_yok')"""
    if mod not in GOLGE_MODLAR:
        raise ValueError("mod " + "|".join(GOLGE_MODLAR))
    g = dataclasses.replace(girdi, mode=mod, geri_dusus=None)
    if mod == "A":
        g.kalibrasyon_id, g.kalibrasyon_params, g.kalibrasyon_zamani = None, None, None
    if mod in ("A", "B"):
        g.model, g.ml_model_id, g.artefakt_sha16, g.konformal_ayar = None, None, None, None
    return g


def _sonuc(mod: str, s: TahminSonucu, g: TahminGirdisi) -> GolgeSonucu:
    simdi = pd.Timestamp(s.simdi).tz_convert("UTC")
    son = pd.Timestamp(s.h.index.max())
    son = son.tz_localize("UTC") if son.tzinfo is None else son.tz_convert("UTC")
    return GolgeSonucu(mod=mod, mode_gerceklesen=s.mode, model_adi=s.model_adi, etiket=ETIKET_GOLGE, run_id=None, yayin_zamani=simdi,
                       ufuk_saat=int((son - simdi).total_seconds() // 3600), geri_dusus=s.geri_dusus, h=s.h, girdi=g, kaynak_sonuc=s)


def golge_calistir(plant: dict, meteo, girdi: TahminGirdisi, modlar=GOLGE_MODLAR, simdi: pd.Timestamp | None = None) -> dict[str, GolgeSonucu]:
    """Aynı meteo ve aynı `simdi` ile istenen modların her biri için `tahmin_uret`; mod → GolgeSonucu. Hata gizlenmez (yayılır)."""
    simdi = pd.Timestamp(simdi) if simdi is not None else pd.Timestamp.now(tz="UTC")
    out = {}
    for m in modlar:
        g = golge_girdi(girdi, m)
        out[m] = _sonuc(m, tahmin_uret(plant, meteo, g, simdi=simdi), g)
    return out


def golge_arsivle(tenant_id, plant: dict, meteo, sonuc: GolgeSonucu) -> GolgeSonucu:
    """G1 (göç v2667): gölge sonucunu MEVCUT `arsive_yaz` sözleşmesiyle etiket='golge' olarak yazar; run_id dolu kopya döner.
    Kimlik künyede: forecast_runs.id (run_id), mode (gerçekleşen), model, run_at (= yayin_zamani), ufuk_saat, kalibrasyon_id/ml_model_id,
    meteo_ozet_json.etiket='golge'. Sözlükte 'golge' yoksa (göç gelmemiş kod) burada durur; DB kısıtı yoksa INSERT'te rollback."""
    if not golge_kayit_izinli():
        raise RuntimeError("G1 depolama kapalı: 'golge' etiketi sözlükte yok (göç v2667 gerekir)")
    run_id = arsive_yaz(tenant_id, plant, meteo, sonuc.kaynak_sonuc, kalibrasyon_id=sonuc.girdi.kalibrasyon_id, etiket=ETIKET_GOLGE,
                        girdi=sonuc.girdi)
    return dataclasses.replace(sonuc, run_id=run_id)


# ======================================================================================================================
# Faz 1 gölge MOTORU (28.11.2026) — worker orkestrasyonu, varsayılan KAPALI. Üretim yayın koşusuna DOKUNMAZ; yalnız ondan sonra,
# aynı NWP yayınıyla (nwp_kosu_zamani eşit) A/B/C gölge koşularını `etiket='golge'` olarak arşivler. Hata gizlenmez (jobs_log 'error'),
# beklenen durumlar (kapalı, listede değil, meteo farklı, tekrar, C düşüşü) 'atlandi' olarak görünür. Müşteri yüzeyleri karne_kurali ile dışlar.
# ======================================================================================================================


def golge_ayarlari(ayar=None) -> dict:
    """{etkin, santraller(frozenset[str]), modlar(tuple)} — ayar okunamazsa kapalı (fail-closed)."""
    try:
        from pvquant.config import get_settings
        s = ayar if ayar is not None else get_settings()
        etkin = str(getattr(s, "golge_etkin", "kapali") or "").strip().lower() == "acik"
        santraller = frozenset(x.strip().lower() for x in str(getattr(s, "golge_santraller", "") or "").split(",") if x.strip())
        modlar = tuple(m.strip().upper() for m in str(getattr(s, "golge_modlar", "A,B,C") or "").split(",") if m.strip().upper() in GOLGE_MODLAR)
        _hs = getattr(s, "golge_ardisik_hata_sinir", 3)
        hata_sinir = max(int(3 if _hs is None else _hs), 1)   # 0/negatif → 1 (en sıkı); None → 3
    except Exception:
        return {"etkin": False, "santraller": frozenset(), "modlar": (), "hata_sinir": 3}
    return {"etkin": etkin, "santraller": santraller, "modlar": modlar, "hata_sinir": hata_sinir}


def golge_ayar_sablonu(plant_ids, modlar=("A", "B"), mod_c_golge: str = "kapali") -> dict:
    """C3 (SAF). Gölge pilotu için ORTAM AYARI ŞABLONU (uygulanmaz; işletme belgesine kopyalanır). Varsayılan A/B; gölge C yalnız onaylı
    artefakt sha16 ile ve ayrı kararla. Müşteri bayrağı (`mod_c_musteri`) burada YOK: gölge müşteri servisini değiştirmez."""
    ids = ",".join(str(p).strip().lower() for p in plant_ids if str(p).strip())
    return {"PVQ_GOLGE_ETKIN": "acik", "PVQ_GOLGE_SANTRALLER": ids, "PVQ_GOLGE_MODLAR": ",".join(m.upper() for m in modlar),
            "PVQ_MOD_C_GOLGE": mod_c_golge, "PVQ_GOLGE_ARDISIK_HATA_SINIR": "3",
            "not": "mod_c_musteri dokunulmaz (müşteri C servisi ayrı onay); gölge koşuları etiket='golge', müşteri yüzeyleri bu etiketi görmez"}


def golge_hazirlik_kontrolu(ayar, etkin_santral_idler, onayli_sha16=frozenset(), goc_var: bool = True) -> dict:
    """C3 (SAF, fail-closed). Gölge pilotunu AÇMADAN önce kontrol listesi: {hazir, sorunlar[], ozet}. `ayar` Settings benzeri nesne."""
    a = golge_ayarlari(ayar)
    sorunlar = []
    ids = {str(x).lower() for x in etkin_santral_idler}
    if not goc_var:
        sorunlar.append("göç v2667 (etiket 'golge') uygulanmamış — gölge kaydı reddedilir")
    if not a["etkin"]:
        sorunlar.append("golge_etkin kapalı (pilot açılmadı; beklenen durum Aralık'ta)")
    if not a["santraller"]:
        sorunlar.append("golge_santraller boş — hiçbir santral gölgeye girmez")
    yabanci = sorted(a["santraller"] - ids)
    if yabanci:
        sorunlar.append(f"golge_santraller'de etkin olmayan/bilinmeyen santral: {', '.join(x[:8] for x in yabanci)}")
    if not a["modlar"]:
        sorunlar.append("golge_modlar geçersiz")
    mcg = str(getattr(ayar, "mod_c_golge", "kapali") or "").strip().lower() == "acik"
    if "C" in a["modlar"] and not mcg:
        sorunlar.append("gölge C istenmiş ama mod_c_golge kapalı — C gölgesi fail-closed atlanır (A/B sürer)")
    if mcg and not onayli_sha16:
        sorunlar.append("mod_c_golge açık ama onaylı artefakt sha16 yok — gölge C koşamaz")
    if str(getattr(ayar, "mod_c_musteri", "kapali") or "").strip().lower() == "acik":
        sorunlar.append("UYARI: mod_c_musteri açık — gölge pilotu müşteri C servisiyle aynı anda yürümemeli (kıyas kirlenir)")
    return {"hazir": not sorunlar, "sorunlar": sorunlar, "ozet": {"etkin": a["etkin"], "santral": len(a["santraller"]), "modlar": list(a["modlar"]),
                                                                  "hata_sinir": a["hata_sinir"], "mod_c_golge": mcg}}


def haftalik_golge_ozeti(satirlar: list[dict], bas, bit) -> dict:
    """C3 (SAF). golge_degerlendir çıktısını (mod × kova satırları) haftalık kanıt özetine indirger: mod başına 24-48 kovası WMAPE/sapma/PICP80,
    gölge − yayın farkı (pt), eşik durumu. Satır yoksa durum 'atlandi' (gölge koşusu yok; uydurma yok). Kabul vermez — yalnız rapor."""
    if not satirlar:
        return {"durum": "atlandi", "neden": "pencerede gölge/yayın kıyas satırı yok", "bas": str(bas), "bit": str(bit)}
    kova = "24-48" if any(s.get("kova") == "24-48" for s in satirlar) else satirlar[0].get("kova")
    modlar = {s["mod"]: s for s in satirlar if s.get("kova") == kova and s.get("n", 0) > 0}
    yayin = modlar.get("yayin")
    kiyas = {}
    for m, s in modlar.items():
        if m == "yayin":
            continue
        kiyas[m] = {"n": s["n"], "wmape": s.get("wmape"), "sapma_pct": s.get("sapma_pct"), "picp80": s.get("picp80"), "esik": s.get("esik"),
                    "fark_pt": (round(float(s["wmape"]) - float(yayin["wmape"]), 2) if yayin and s.get("wmape") is not None and yayin.get("wmape") is not None else None)}
    return {"durum": "ok", "bas": str(bas), "bit": str(bit), "kova": kova, "yayin": ({"n": yayin["n"], "wmape": yayin.get("wmape"), "picp80": yayin.get("picp80")} if yayin else None),
            "golge": kiyas, "not": "kanıt raporu; kabul kararı değil (gölge protokolü ≥30 g, eşikler GOLGE_ESIKLER yalnız bilgi)"}


def golge_son_ardisik_hata(tenant_id, plant_id, n: int = 10) -> int:
    """DB (salt okunur): jobs_log'da santralın en yeni `golge_tahmin` satırlarından başa dönük art arda 'error' sayısı (devre kesici girdisi)."""
    from pvquant.db import sistem_baglami
    with sistem_baglami() as s:
        durumlar = [r[0] for r in s.execute(_text("SELECT status FROM jobs_log WHERE job='golge_tahmin' AND plant_id=:p ORDER BY started DESC LIMIT :n"),
                                            {"p": plant_id, "n": n}).all()]
    say = 0
    for d in durumlar:
        if d != "error":
            break
        say += 1
    return say


def golge_kosu_kimligi(plant_id, mode_gerceklesen: str, model_adi: str, nwp_kosu_zamani) -> tuple:
    """Tekilleştirme anahtarı: aynı santral + aynı gerçekleşen mod/model + aynı NWP yayını → ikinci gölge satırı yazılmaz."""
    nwp = pd.Timestamp(nwp_kosu_zamani).tz_convert("UTC").isoformat() if nwp_kosu_zamani is not None else None
    return (str(plant_id), str(mode_gerceklesen), str(model_adi), nwp)


def golge_tekrar_var(tenant_id, plant_id, mode_gerceklesen: str, model_adi: str, nwp_kosu_zamani) -> bool:
    """DB: aynı kimlikte 'golge' koşusu var mı (idempotans; worker yeniden başlasa/çift tetiklense de tek satır)."""
    from pvquant.db import tenant_baglami
    if nwp_kosu_zamani is None:
        return False
    with tenant_baglami(tenant_id) as s:
        n = s.execute(_text("SELECT count(*) FROM forecast_runs WHERE plant_id=:p AND etiket=:e AND mode=:m AND model=:mo AND nwp_kosu_zamani=:nwp"),
                      {"p": plant_id, "e": ETIKET_GOLGE, "m": mode_gerceklesen, "mo": model_adi,
                       "nwp": pd.Timestamp(nwp_kosu_zamani).tz_convert("UTC").to_pydatetime()}).scalar()
    return int(n or 0) > 0


def yayin_nwp_kosusu(tenant_id, plant_id, simdi: pd.Timestamp):
    """Bugünün (koşu anı gününün) en yeni yayın koşusunun nwp_kosu_zamani'ı; yoksa None (gölge o gün yayınsız koşmaz)."""
    from pvquant.db import tenant_baglami
    from pvquant.services.karne_kurali import yayin_kosu_sql
    gun_bas = pd.Timestamp(simdi).tz_convert("UTC").normalize().to_pydatetime()
    with tenant_baglami(tenant_id) as s:
        r = s.execute(_text("SELECT nwp_kosu_zamani FROM forecast_runs r WHERE r.plant_id=:p AND r.run_at >= :g AND " + yayin_kosu_sql("r", elle_dahil=False)
                            + " ORDER BY r.run_at DESC LIMIT 1"), {"p": plant_id, "g": gun_bas}).first()
    return (pd.Timestamp(r[0]).tz_convert("UTC") if (r and r[0] is not None and pd.Timestamp(r[0]).tzinfo) else
            (pd.Timestamp(r[0], tz="UTC") if (r and r[0] is not None) else None))


def golge_motoru_calistir(plant: dict, *, simdi: pd.Timestamp | None = None, ayar=None, meteo_getir=None, girdi_getir=None,
                          nwp_yayin_getir=None, tekrar_var=None, arsivle=None, ardisik_hata_getir=None) -> dict:
    """Bir santral için gölge turu (worker `golge_tahmin`). Dönen sözlük jobs_log sonuc_json'una gider; durum ∈ {atlandi, ok, kismi}.
    Bağımlılıklar enjekte edilebilir (test); varsayılanlar üretim yolları. Sıra: kapı → yayın NWP → meteo (aynı yayın mı?) → girdi
    (gölge C artefaktı fail-closed) → modlar → tekrar denetimi → arşiv. Hiçbir adım müşteri koşusunu değiştirmez."""
    a = golge_ayarlari(ayar)
    pid = str(plant["id"]).lower()
    if not a["etkin"]:
        return {"durum": "atlandi", "neden": "golge_etkin=kapali"}
    if pid not in a["santraller"]:
        return {"durum": "atlandi", "neden": "santral golge_santraller listesinde değil"}
    if not a["modlar"]:
        return {"durum": "atlandi", "neden": "golge_modlar boş"}
    simdi = pd.Timestamp(simdi) if simdi is not None else pd.Timestamp.now(tz="UTC")
    tenant_id = plant["tenant_id"]
    # Devre kesici (otomatik durdurma): son N tur art arda hata → bu santral için gölge durur; jobs_log'a 'atlandi' + neden; elle inceleme/sıfırlama
    ardisik = (ardisik_hata_getir or golge_son_ardisik_hata)(tenant_id, plant["id"])
    if ardisik >= a["hata_sinir"]:
        return {"durum": "atlandi", "neden": f"devre kesici: son {ardisik} gölge turu art arda hatalı (sınır {a['hata_sinir']}) — elle inceleme gerekir",
                "ardisik_hata": ardisik}
    nwp_yayin = (nwp_yayin_getir or yayin_nwp_kosusu)(tenant_id, plant["id"], simdi)
    if nwp_yayin is None:
        return {"durum": "atlandi", "neden": "bugün yayın koşusu yok (gölge yayınsız koşmaz)"}
    if meteo_getir is None:
        from pvquant.config import get_settings
        from pvquant.io.meteo import OpenMeteoClient
        days = get_settings().forecast_horizon_days
        def meteo_getir(p):
            return OpenMeteoClient().get_forecast(latitude=p["lat"], longitude=p["lon"], days=days)
    meteo = meteo_getir(plant)
    nwp_golge = getattr(meteo, "kosu_zamani", None)
    if nwp_golge is None or pd.Timestamp(nwp_golge).tz_convert("UTC") != pd.Timestamp(nwp_yayin).tz_convert("UTC"):
        return {"durum": "atlandi", "neden": "meteo yayın koşusuyla aynı değil", "nwp_yayin": str(nwp_yayin), "nwp_golge": str(nwp_golge)}
    if girdi_getir is None:
        from pvquant.config import get_settings
        from pvquant.services.forecast_service import girdileri_topla
        def girdi_getir(p):
            return girdileri_topla(tenant_id, p, get_settings().forecast_horizon_days)
    girdi = girdi_getir(plant)
    # Gölge C: müşteri bekçisi artefaktı kapatmışsa (mod_c_kapali) gölge için AYRI fail-closed seçim; onaysız pickle açılmaz
    golge_c_notu = None
    if "C" in a["modlar"] and girdi.model is None:
        from pvquant.services import forecast_service as _fs
        from pvquant.services.mod_c_bekcisi import golge_aktivasyon, ml_artefakti_sec
        golge_akt = golge_aktivasyon(ayar)
        # 07.12 ayrışma: gölge C artefaktı = ortam onaylı sha16 listesindeki (aday|şampiyon) en yeni kayıt — onay BEKLEYEN aday gölgede
        # değerlendirilebilir (müşteriye çıkmaz; müşteri servisi santral onayı + terfi ister). Liste boş / bayrak kapalı → aktif şampiyon (eski yol).
        # Bağ (servis kalibrasyonu) yalnız gölge C bayrağı açık VE artefakt varsa okunur (kapalıyken DB'ye gidilmez).
        sec = _golge_artefakt(tenant_id, plant["id"], golge_akt["onayli"]) if golge_akt["etkin"] else None
        yol = sec["yol"] if sec else _aktif_artefakt_yolu(tenant_id, plant["id"])
        g2 = dataclasses.replace(girdi, mode="C", geri_dusus=None)
        bagli = (sec["bagli"] if sec else (_aktif_artefakt_bagi(tenant_id, plant["id"]) if (yol and golge_akt["etkin"]) else None))
        ml_artefakti_sec(g2, yol, golge_akt, yukle=_fs._model_yukle, sha16=_fs._artefakt_sha16,
                         santral_onay_gerekli=False,   # C2/C3: gölge müşteriye çıkmaz → santral onay kaydı gerekmez; onaylı sha listesi şart (fail-closed)
                         bagli_kalibrasyon_id=bagli,
                         aktif_kalibrasyon_id=(str(girdi.kalibrasyon_id) if girdi.kalibrasyon_id else None))
        if g2.mode == "C":
            girdi = dataclasses.replace(girdi, mode="C", model=g2.model, artefakt_sha16=g2.artefakt_sha16,
                                        ml_model_id=((sec or {}).get("id") or _aktif_ml_id(tenant_id, plant["id"])))
        else:
            golge_c_notu = g2.geri_dusus   # mod_c_kapali | hibrit_artefakt_yok | _onaysiz | _uyumsuz — gizlenmez
    sonuclar = golge_calistir(plant, meteo, girdi, modlar=a["modlar"], simdi=simdi)
    tekrar_var = tekrar_var or golge_tekrar_var
    arsivle = arsivle or golge_arsivle
    rapor = {"durum": "ok", "nwp_kosu_zamani": str(nwp_yayin), "modlar": {}}
    if golge_c_notu:
        rapor["golge_c"] = golge_c_notu
    for m, snc in sonuclar.items():
        if m == "C" and snc.mode_gerceklesen != "C":
            rapor["modlar"][m] = {"durum": "atlandi", "neden": f"C→{snc.mode_gerceklesen} düşüşü ({snc.geri_dusus}); B gölgesi zaten var"}
            continue
        if tekrar_var(tenant_id, plant["id"], snc.mode_gerceklesen, snc.model_adi, nwp_yayin):
            rapor["modlar"][m] = {"durum": "atlandi", "neden": "aynı NWP yayını için gölge koşusu zaten yazılmış"}
            continue
        try:
            yazilan = arsivle(tenant_id, plant, meteo, snc)
            rapor["modlar"][m] = {"durum": "ok", "run_id": yazilan.run_id, "mode": snc.mode_gerceklesen, "model": snc.model_adi,
                                  "ufuk_saat": snc.ufuk_saat, "artefakt_sha16": snc.girdi.artefakt_sha16}
        except Exception as e:   # bir modun hatası diğerini engellemez; durum 'kismi', jobs_log görür
            rapor["modlar"][m] = {"durum": "error", "hata": f"{type(e).__name__}: {e}"}
            rapor["durum"] = "kismi"
    if all(v.get("durum") == "atlandi" for v in rapor["modlar"].values()):
        rapor["durum"] = "atlandi"
    return rapor


def _aktif_artefakt_yolu(tenant_id, plant_id) -> str | None:
    from pvquant.db import tenant_baglami
    with tenant_baglami(tenant_id) as s:
        r = s.execute(_text("SELECT artifact_path FROM ml_models WHERE plant_id=:p AND active ORDER BY created_at DESC LIMIT 1"), {"p": plant_id}).first()
    return r[0] if r else None


def _golge_artefakt(tenant_id, plant_id, onayli) -> dict | None:
    """07.12 ayrışma: gölge C için artefakt seçimi — ortam onaylı sha16 listesinde (`mod_c_onayli_artefakt`) olan, `aday` ya da `sampiyon`
    durumundaki EN YENİ kayıt {id, yol, bagli, sha16}; yoksa aktif şampiyon (eski davranış). `reddedildi`/`emekli`/`eski` seçilmez."""
    from pvquant.db import tenant_baglami
    liste = sorted(str(x).lower() for x in (onayli or ()))
    with tenant_baglami(tenant_id) as s:
        r = None
        if liste:
            r = s.execute(_text("SELECT id, artifact_path, artefakt_sha16, training_report_json->'kalibrasyon_baglami'->>'kalibrasyon_id' AS bagli "
                                "FROM ml_models WHERE plant_id=:p AND onay_durumu IN ('aday','sampiyon') AND lower(artefakt_sha16) = ANY(:l) "
                                "ORDER BY created_at DESC LIMIT 1"), {"p": plant_id, "l": liste}).mappings().first()
            if r is not None:
                return {"id": r["id"], "yol": r["artifact_path"], "bagli": r["bagli"], "sha16": r["artefakt_sha16"], "kaynak": "onayli_sha"}
        r = s.execute(_text("SELECT id, artifact_path, artefakt_sha16, training_report_json->'kalibrasyon_baglami'->>'kalibrasyon_id' AS bagli "
                            "FROM ml_models WHERE plant_id=:p AND active ORDER BY created_at DESC LIMIT 1"), {"p": plant_id}).mappings().first()
    if r is None:
        return None
    return {"id": r["id"], "yol": r["artifact_path"], "bagli": r["bagli"], "sha16": r["artefakt_sha16"], "kaynak": "aktif"}


def _aktif_artefakt_bagi(tenant_id, plant_id):
    """07.12 ayrışma: aktif artefaktın eğitimde bağlandığı kalibrasyon kimliği (training_report_json.kalibrasyon_baglami); yoksa None."""
    from pvquant.db import tenant_baglami
    with tenant_baglami(tenant_id) as s:
        r = s.execute(_text("SELECT training_report_json->'kalibrasyon_baglami'->>'kalibrasyon_id' FROM ml_models WHERE plant_id=:p AND active "
                            "ORDER BY created_at DESC LIMIT 1"), {"p": plant_id}).first()
    return r[0] if r else None


def _aktif_ml_id(tenant_id, plant_id):
    from pvquant.db import tenant_baglami
    with tenant_baglami(tenant_id) as s:
        r = s.execute(_text("SELECT id FROM ml_models WHERE plant_id=:p AND active ORDER BY created_at DESC LIMIT 1"), {"p": plant_id}).first()
    return r[0] if r else None


# ---------------------------------------------------------------- değerlendirme (SAF + yükleyici)
GOLGE_ESIKLER = {"wmape_tavan": 25.0, "picp80_alt": 75.0, "picp80_ust": 85.0, "sapma_tavan": 5.0}   # Aralık protokolü ile aynı; DEĞİŞTİRİLMEZ
GOLGE_KOVALAR = ((0.0, 24.0, "00-24"), (24.0, 48.0, "24-48"))
GUNDUZ_ORAN = 0.02


def golge_degerlendir_df(df: pd.DataFrame, capacity_kwp: float, esikler: dict | None = None) -> list[dict]:
    """SAF. df kolonları: ts_utc, mod (yayin|golge_A|golge_B|golge_C …), ufuk_saat, p50_kw, p10_kw, p90_kw, gercek_kw.
    AYNI MASKE: bir saat yalnız (a) gerçek > %2 kWp ∧ (b) o saatte her modun p50'si tanımlı ise sayılır (kova başına). Metrikler: n, WMAPE,
    nMAE(kWp), RMSE, sapma %, PICP80 (p10/p90 varsa), bant genişliği %p50. Eşik yargısı bilgi amaçlıdır — ileriye dönük kabul değil."""
    e = {**GOLGE_ESIKLER, **(esikler or {})}
    out: list[dict] = []
    if df is None or df.empty:
        return out
    d = df.copy()
    d["mod"] = d["mod"].astype(str)
    modlar = sorted(d["mod"].unique())
    for alt, ust, ad in GOLGE_KOVALAR:
        k = d[(d["ufuk_saat"] >= alt) & (d["ufuk_saat"] < ust)]
        if k.empty:
            continue
        piv = k.pivot_table(index="ts_utc", columns="mod", values="p50_kw", aggfunc="first")
        gercek = k.groupby("ts_utc")["gercek_kw"].first()
        maske = (gercek > GUNDUZ_ORAN * float(capacity_kwp)) & piv.reindex(columns=modlar).notna().all(axis=1)
        saatler = maske[maske].index
        for m in modlar:
            km = k[k["mod"] == m].drop_duplicates("ts_utc").set_index("ts_utc").reindex(saatler)
            g = gercek.reindex(saatler)
            n = len(saatler)
            if n == 0:
                out.append({"mod": m, "kova": ad, "n": 0})
                continue
            p = km["p50_kw"].astype(float)
            hata = p - g
            satir = {"mod": m, "kova": ad, "n": n, "wmape": round(float(hata.abs().sum() / g.sum() * 100), 2),
                     "nmae_kwp_pct": round(float(hata.abs().mean() / float(capacity_kwp) * 100), 2),
                     "rmse_kw": round(float(np.sqrt((hata ** 2).mean())), 1), "sapma_pct": round(float(hata.sum() / g.sum() * 100), 2),
                     "picp80": None, "bant_pct_p50": None}
            if "p10_kw" in km and "p90_kw" in km and km["p10_kw"].notna().any() and km["p90_kw"].notna().any():
                lo, hi = km["p10_kw"].astype(float), km["p90_kw"].astype(float)
                bm = lo.notna() & hi.notna()
                if bm.any():
                    satir["picp80"] = round(float(((g[bm] >= lo[bm]) & (g[bm] <= hi[bm])).mean() * 100), 1)
                    satir["bant_pct_p50"] = round(float((hi[bm] - lo[bm]).sum() / p[bm].sum() * 100), 1) if p[bm].sum() > 0 else None
            satir["esik"] = {"wmape": satir["wmape"] <= e["wmape_tavan"], "sapma": abs(satir["sapma_pct"]) <= e["sapma_tavan"],
                             "picp80": (e["picp80_alt"] <= satir["picp80"] <= e["picp80_ust"]) if satir["picp80"] is not None else None}
            out.append(satir)
    return out


def golge_degerlendir(tenant_id, plant: dict, bas, bit) -> list[dict]:
    """DB (salt okunur): [bas, bit) içinde run_at'li yayın (müşteri) ve gölge koşuları + scada_hourly gerçekleşen (kalite sözlüğü süzgeci) → golge_degerlendir_df.
    Yayın koşusu 'yayin' etiketiyle, gölgeler 'golge_<mode>' etiketiyle kıyaslanır; aynı ts yalnız her modda tahmin varsa sayılır."""
    from pvquant.db import tenant_baglami
    from pvquant.services.karne_kurali import yayin_kosu_sql
    with tenant_baglami(tenant_id) as s:
        df = pd.read_sql(_text(
            "SELECT v.ts_utc, CASE WHEN r.etiket = :g THEN 'golge_' || r.mode ELSE 'yayin' END AS mod, "
            " EXTRACT(EPOCH FROM (v.ts_utc - r.run_at))/3600.0 AS ufuk_saat, v.p50_kw, v.p10_kw, v.p90_kw, "
            " COALESCE(h.energy_kwh, h.power_kw) AS gercek_kw "
            "FROM forecast_runs r JOIN forecast_values v ON v.run_id = r.id "
            "LEFT JOIN scada_hourly h ON h.plant_id = r.plant_id AND h.ts_utc = v.ts_utc AND " + _ks.sql_kosulu('karne', 'h') + " "
            "WHERE r.plant_id = :p AND r.run_at >= :a AND r.run_at < :b AND v.ts_utc >= r.run_at "
            " AND (r.etiket = :g OR (" + yayin_kosu_sql("r", elle_dahil=False) + " AND COALESCE(r.etiket,'yayin') = 'yayin'))"),
            s.connection(), params={"p": plant["id"], "a": pd.Timestamp(bas).to_pydatetime(), "b": pd.Timestamp(bit).to_pydatetime(), "g": ETIKET_GOLGE})
    return golge_degerlendir_df(df.dropna(subset=["gercek_kw"]), float(plant["capacity_kwp"]))
