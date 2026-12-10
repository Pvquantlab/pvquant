"""Faz 1 — Mod C aktivasyon bekçisi (27.11.2026). SAF, DB yok; fail-closed.

Sorun: `calib_service.kalibre_et` kapıyı geçen hibriti `ml_models(active=true)` yazar ve `forecast_service.girdileri_topla` bunu HEMEN
müşteri tahmininde kullanırdı → aylık kalibrasyon = örtük aktivasyon. Bu modül aktivasyonu kalibrasyondan ayırır:
- `mod_c_aktivasyon()`: ayar → {etkin, onayli}; ayar yok/bozuk → kapalı.
- `artefakt_uyumlu(model)`: sınıf / MODEL_VERSION / özellik adları kodla birebir mi.
- `ml_artefakti_sec(...)`: mod C adayı için karar zinciri — bayrak kapalı → B (dosya okunmaz); dosya yok → B; C2: santral aktivasyon
  kaydı yok/kapalı → B (`mod_c_santral_onaysiz`), kayıt sha ≠ dosya sha → B (`hibrit_artefakt_onaysiz`); ortam sha listesi doluysa ek
  kısıt; (pickle HİÇ yüklenmez: güvenilmeyen dosya açılmaz); yüklendi ama uyumsuz → B; aksi C. Neden `geri_dusus`'a yazılır, gizlenmez.
Denklemler, LightGBM, eşikler ve kapı (kalibre_et) değişmez; bu yalnız «kim müşteriye servis edilir» kararıdır.
"""
from __future__ import annotations

from pvquant.config import get_settings

GERI_DUSUS_KAPALI = "mod_c_kapali"
GERI_DUSUS_YOK = "hibrit_artefakt_yok"          # v2.80 ile aynı metin (dosya ya da kayıt yok)
GERI_DUSUS_ONAYSIZ = "hibrit_artefakt_onaysiz"
GERI_DUSUS_UYUMSUZ = "hibrit_artefakt_uyumsuz"
GERI_DUSUS_SANTRAL_ONAYSIZ = "mod_c_santral_onaysiz"   # C2: santral için açık aktivasyon kaydı yok ya da kapalı
GERI_DUSUS_KALIBRASYON_UYUMSUZ = "hibrit_kalibrasyon_uyumsuz"   # 07.12 ayrışma: artefakt, servis edilen Mod B kalibrasyonuna bağlı değil


def mod_c_aktivasyon(ayar=None) -> dict:
    """{etkin: bool, onayli: frozenset[str]} — ayar okunamazsa / alan yoksa KAPALI (fail-closed)."""
    try:
        s = ayar if ayar is not None else get_settings()
        etkin = str(getattr(s, "mod_c_musteri", "kapali") or "").strip().lower() == "acik"
        ham = str(getattr(s, "mod_c_onayli_artefakt", "") or "")
        onayli = frozenset(x.strip().lower() for x in ham.split(",") if x.strip())
    except Exception:   # ayar katmanı patlasa bile tahmin yolu kapalı/B ile sürer
        return {"etkin": False, "onayli": frozenset()}
    return {"etkin": etkin, "onayli": onayli}


def golge_aktivasyon(ayar=None) -> dict:
    """Gölge C için {etkin, onayli}: `mod_c_golge` bayrağı + AYNI onaylı sha listesi (`mod_c_onayli_artefakt`). Fail-closed.
    Müşteri bayrağı (`mod_c_musteri`) okunmaz: gölge açıkken müşteri yine B alır; müşteri açıkken gölge ayrıca açılmalıdır."""
    try:
        s = ayar if ayar is not None else get_settings()
        etkin = str(getattr(s, "mod_c_golge", "kapali") or "").strip().lower() == "acik"
        ham = str(getattr(s, "mod_c_onayli_artefakt", "") or "")
        onayli = frozenset(x.strip().lower() for x in ham.split(",") if x.strip())
    except Exception:
        return {"etkin": False, "onayli": frozenset()}
    return {"etkin": etkin, "onayli": onayli}


def artefakt_uyumlu(model) -> tuple[bool, str | None]:
    """Yüklenmiş artefakt kodla uyumlu mu: HybridResidualModel, aynı MODEL_VERSION, booster özellik adları = FEATURE_COLUMNS."""
    from pvquant.models_v2 import hybrid_residual as hr
    if type(model).__name__ != "HybridResidualModel":
        return False, f"sınıf {type(model).__name__}"
    kod_surum = getattr(hr.HybridResidualModel, "MODEL_VERSION", None)
    if getattr(model, "MODEL_VERSION", None) != kod_surum:
        return False, f"sürüm {getattr(model, 'MODEL_VERSION', None)} ≠ kod {kod_surum}"
    b = getattr(model, "_booster", None)
    adlar = list(getattr(b, "feature_name_", None) or []) if b is not None else []
    if adlar != list(hr.FEATURE_COLUMNS):
        return False, "özellik şeması kodla uyuşmuyor"
    # Faz 1 K4 (28.11.2026): `kt` özelliği `kt_referans` ayarına bağlı üretilir (toa | ineichen). Eğitim ayarı artefaktta
    # yazılıysa servis ayarıyla aynı olmalı; değilse sessiz özellik kayması yerine B'ye düşülür. Eski artefakt (alan yok) → serbest.
    kt_art = getattr(model, "kt_referans", None)
    if kt_art is not None:
        try:
            kt_kod = str(getattr(get_settings(), "kt_referans", "toa") or "toa")
        except Exception:
            kt_kod = "toa"
        if str(kt_art) != kt_kod:
            return False, f"kt_referans eğitim {kt_art} ≠ servis {kt_kod}"
    return True, None


def santral_onayi_gecerli(santral_onay: dict | None, sha: str) -> tuple[bool, str | None]:
    """C2 (SAF). Santral kapsamlı aktivasyon kaydı: en yeni satır `acik` ∧ kayıttaki sha16 = dosyanın sha16'sı → geçerli.
    Kayıt yok / kapalı → (False, mod_c_santral_onaysiz); sha farklı (şampiyon değişti, onay eski artefakta) → (False, hibrit_artefakt_onaysiz)."""
    if not santral_onay or str(santral_onay.get("durum", "")).lower() != "acik":
        return False, GERI_DUSUS_SANTRAL_ONAYSIZ
    kayit = str(santral_onay.get("artefakt_sha16") or "").strip().lower()
    if not kayit or kayit != str(sha).lower():
        return False, GERI_DUSUS_ONAYSIZ
    return True, None


def kalibrasyon_bagi_uyumlu(bagli_kalibrasyon_id, aktif_kalibrasyon_id) -> bool:
    """07.12 ayrışma (SAF): artefaktın eğitimde bağlandığı Mod B kalibrasyon kimliği, şu an servis edilen (aktif) kalibrasyonla aynı mı.
    Bağ yok (eski artefakt) ya da farklı (şampiyon değişti) → uyumsuz (fail-closed). `aktif_kalibrasyon_id=None` → denetim istenmedi."""
    if aktif_kalibrasyon_id is None:
        return True
    return bool(bagli_kalibrasyon_id) and str(bagli_kalibrasyon_id) == str(aktif_kalibrasyon_id)


def ml_artefakti_sec(girdi, artefakt_yolu: str | None, aktivasyon: dict | None = None, *, yukle, sha16, santral_onay: dict | None = None,
                     santral_onay_gerekli: bool = True, bagli_kalibrasyon_id=None, aktif_kalibrasyon_id=None, aday_var: bool = False) -> None:
    """`girdi` (TahminGirdisi, mode 'C' adayı) üzerinde YERİNDE karar verir; DB/ağ yok. `yukle(yol)`/`sha16(yol)` enjekte edilir
    (forecast_service._model_yukle / _artefakt_sha16). Çıkış: girdi.mode ∈ {C, B}; B'de model/ml_model_id/artefakt_sha16 None, geri_dusus dolu.
    C2: karar zinciri = küresel kesici (`mod_c_musteri`) → dosya sha16 → SANTRAL onay kaydı (`santral_onay`: en yeni mod_c_aktivasyon satırı;
    None = kayıt yok → B) → ortam sha listesi (doluysa ek kısıt; boşsa santral kaydı yeter) → pickle yükle → kod uyumu."""
    a = aktivasyon if aktivasyon is not None else mod_c_aktivasyon()

    def _b(neden: str) -> None:
        girdi.mode, girdi.model, girdi.ml_model_id, girdi.artefakt_sha16, girdi.geri_dusus = "B", None, None, None, neden

    if not artefakt_yolu and not aday_var:
        return _b(GERI_DUSUS_YOK)                 # kayıt yok (eski davranış); 07.12: onay bekleyen aday varsa «yok» denmez, zincir sürer
    if not a["etkin"]:
        return _b(GERI_DUSUS_KAPALI)              # küresel kesici kapalı: dosyaya hiç dokunulmaz
    sha = sha16(artefakt_yolu) if artefakt_yolu else None
    if sha is None and not aday_var:
        return _b(GERI_DUSUS_YOK)                 # dosya yok/okunamaz (eski davranış, v2.80 vakası)
    # 07.12 ayrışma: `aday_var` = aktif (onaylı) artefakt yok ama onay bekleyen aday var → künye «artefakt yok» değil «santral onaysız» der;
    # pickle yine açılmaz (aşağıda sha None → onay eşleşmez / YOK).
    if a["onayli"] and (sha or "").lower() not in a["onayli"]:
        return _b(GERI_DUSUS_ONAYSIZ)         # ortam sha listesi doluysa ilk kısıt (eski kural); pickle yüklenmez
    if santral_onay_gerekli:                  # müşteri servisi (C2): santral kapsamlı, tam artefakta bağlı onay kaydı
        ok, neden = santral_onayi_gecerli(santral_onay, sha or "")
        if not ok:
            return _b(neden)
    elif not a["onayli"]:                     # gölge (müşteriye çıkmaz): boş onaylı liste = hiçbir artefakt → B
        return _b(GERI_DUSUS_ONAYSIZ)
    if sha is None or not artefakt_yolu:
        return _b(GERI_DUSUS_YOK)                 # onay var ama yüklenebilir aktif artefakt yok (fail-closed)
    if not kalibrasyon_bagi_uyumlu(bagli_kalibrasyon_id, aktif_kalibrasyon_id):   # 07.12 ayrışma: şampiyon değişti/bağ yok → pickle açılmaz
        return _b(GERI_DUSUS_KALIBRASYON_UYUMSUZ)
    model = yukle(artefakt_yolu)
    if model is None:
        return _b(GERI_DUSUS_YOK)
    uyumlu, _neden = artefakt_uyumlu(model)   # neden künyeye değil günlüğe/teste; etiket sabit (sözlük küçük kalsın)
    if not uyumlu:
        return _b(GERI_DUSUS_UYUMSUZ)
    girdi.mode, girdi.model, girdi.artefakt_sha16, girdi.geri_dusus = "C", model, sha, None
    return None

def on_karar(aktivasyon: dict, artefakt_sha16: str | None, santral_onay: dict | None, *, artefakt_var: bool = True,
             bagli_kalibrasyon_id=None, aktif_kalibrasyon_id=None) -> tuple[str, str | None]:
    """M3 (07.12.2026; SAF, dosya/ağ yok): işletme aracı için bekçi karar zincirinin ÖN hükmü — `ml_artefakti_sec` ile aynı sırada
    (küresel kesici → artefakt kaydı → sha16 → santral onayı → ortam listesi). Döner (mode, geri_dusus): ('C', None) = pickle yükleme ve
    kod uyumu DIŞINDA her kapı geçti; aksi ('B', neden). Çalışma anındaki yükleme/uyum kararı yalnız `ml_artefakti_sec`'te verilir."""
    if not artefakt_var:
        return "B", GERI_DUSUS_YOK
    if not aktivasyon.get("etkin"):
        return "B", GERI_DUSUS_KAPALI
    sha = (artefakt_sha16 or "").strip().lower()
    if not sha:
        return "B", GERI_DUSUS_ONAYSIZ          # v2676 öncesi kayıt (sha16 yok) ya da sha hesaplanamadı → onaysız sayılır
    ok, neden = santral_onayi_gecerli(santral_onay, sha)
    if not ok:
        return "B", neden
    onayli = aktivasyon.get("onayli") or frozenset()
    if onayli and sha not in onayli:
        return "B", GERI_DUSUS_ONAYSIZ
    if not kalibrasyon_bagi_uyumlu(bagli_kalibrasyon_id, aktif_kalibrasyon_id):
        return "B", GERI_DUSUS_KALIBRASYON_UYUMSUZ
    return "C", None
