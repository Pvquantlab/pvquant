"""Mod C C2 (01.12.2026) — santral kapsamlı aktivasyon kaydı ve artefakt yaşam döngüsü (DB katmanı; karar mantığı `mod_c_bekcisi`'nde SAF).

Sözleşme:
- `mod_c_aktivasyon` YALNIZ EKLEME: her karar (acik/kapali) yeni satırdır; en yeni satır geçerli; geçmiş = denetim izi.
- Aktivasyon TAM artefakta bağlıdır (ml_model_id + artefakt_sha16). Şampiyon değişince eski onay sha eşleşmez → bekçi B'ye düşer
  (`hibrit_artefakt_onaysiz`); yeni artefakt için yeni onay satırı gerekir. Küresel kesici (`mod_c_musteri`) her zaman üstündür.
- Geri alma: (a) `kapat` → anında B; (b) `sampiyonu_geri_al(ml_model_id)` eski artefaktı yeniden aktif şampiyon yapar (artefakt kaydı
  değişmez; yalnız active/onay_durumu) — ardından o artefakt için onay satırı gerekir.
- 07.12.2026 (B/C ayrışması): `kalibre_et` artefaktı `active=false` + `aday`/`reddedildi` yazar; `onay_yaz(durum='acik')` TERFİ eder
  (aynı işlemde: bağ = aktif kalibrasyon ∧ dosya sha256 = kayıt ∧ onay_durumu ∈ {aday, sampiyon, emekli} → eski aktif `emekli`, bu `sampiyon`+active).
  Bağ uyumsuzsa (Mod B şampiyonu değişti) ValueError — otomatik ret; servis bekçisi de aynı bağı koşu anında yeniden doğrular.
- Sır yok; kiracı bağlamında (RLS) çalışır.
"""
from __future__ import annotations

import json

from sqlalchemy import text

from pvquant.db import tenant_baglami

DURUMLAR = ("acik", "kapali")


def son_onay(tenant_id, plant_id) -> dict | None:
    """Santralın geçerli (en yeni) aktivasyon kaydı; yoksa None (= onay yok → bekçi B)."""
    with tenant_baglami(tenant_id) as s:
        r = s.execute(text(
            "SELECT id, ml_model_id, artefakt_sha16, durum, onaylayan, gerekce, created_at FROM mod_c_aktivasyon "
            "WHERE plant_id = CAST(:p AS uuid) ORDER BY created_at DESC, id DESC LIMIT 1"), {"p": str(plant_id)}).mappings().first()
    if r is None:
        return None
    return {"id": str(r["id"]), "ml_model_id": (str(r["ml_model_id"]) if r["ml_model_id"] else None), "artefakt_sha16": r["artefakt_sha16"],
            "durum": r["durum"], "onaylayan": r["onaylayan"], "gerekce": r["gerekce"], "created_at": r["created_at"].isoformat()}


def gecmis(tenant_id, plant_id, n: int = 50) -> list[dict]:
    with tenant_baglami(tenant_id) as s:
        rows = s.execute(text(
            "SELECT id, ml_model_id, artefakt_sha16, durum, onaylayan, gerekce, created_at FROM mod_c_aktivasyon "
            "WHERE plant_id = CAST(:p AS uuid) ORDER BY created_at DESC, id DESC LIMIT :n"), {"p": str(plant_id), "n": int(n)}).mappings().all()
    return [{"id": str(r["id"]), "ml_model_id": (str(r["ml_model_id"]) if r["ml_model_id"] else None), "artefakt_sha16": r["artefakt_sha16"],
             "durum": r["durum"], "onaylayan": r["onaylayan"], "gerekce": r["gerekce"], "created_at": r["created_at"].isoformat()} for r in rows]


def artefaktlar(tenant_id, plant_id) -> list[dict]:
    """Santralın artefakt kayıtları (sürüm, sha16, onay durumu, holdout metrikleri, kıyas) — salt okunur görünüm."""
    with tenant_baglami(tenant_id) as s:
        rows = s.execute(text(
            "SELECT id, surum, artefakt_sha16, active, onay_durumu, holdout_json, kiyas_json, red_neden, created_at, "
            " training_report_json->'kalibrasyon_baglami'->>'kalibrasyon_id' AS kalibrasyon_id FROM ml_models "   # 07.12: eğitim bağı
            "WHERE plant_id = CAST(:p AS uuid) ORDER BY created_at DESC"), {"p": str(plant_id)}).mappings().all()
    return [dict(r, id=str(r["id"]), created_at=r["created_at"].isoformat()) for r in rows]


def aktif_kalibrasyon_id(tenant_id, plant_id) -> str | None:
    """Servis edilen (aktif) Mod B kalibrasyonunun kimliği; yoksa None (→ C servis edilemez, fail-closed)."""
    with tenant_baglami(tenant_id) as s:
        r = s.execute(text("SELECT id FROM calibrations WHERE plant_id = CAST(:p AS uuid) AND active ORDER BY created_at DESC LIMIT 1"),
                      {"p": str(plant_id)}).first()
    return str(r[0]) if r else None


def artefakt_uyum_denetimi(m: dict, aktif_kal_id: str | None) -> tuple[bool, str | None]:
    """07.12 (SAF): terfi öncesi yeniden doğrulama — sha16 var ∧ onay_durumu terfi edilebilir ∧ bağ = aktif kalibrasyon ∧ dosya var ve sha256 eşit."""
    import hashlib
    from pathlib import Path
    if not m.get("artefakt_sha16"):
        return False, "artefaktın sha16 kaydı yok (eski artefakt) — önce yeniden kalibrasyon/kayıt gerekir"
    if m.get("onay_durumu") not in ("aday", "sampiyon", "emekli"):
        return False, f"onay_durumu={m.get('onay_durumu')!r} terfi edilemez (yalnız aday/sampiyon/emekli)"
    if not aktif_kal_id:
        return False, "servis edilen (aktif) Mod B kalibrasyonu yok — C servis edilemez (fail-closed)"
    bag = m.get("bagli_kalibrasyon_id")
    if not bag or str(bag) != str(aktif_kal_id):
        return False, f"artefakt servis kalibrasyonuyla uyumsuz (bağlı {bag or 'yok'} ≠ aktif {aktif_kal_id}) — Mod B şampiyonu değişti; yeniden kalibrasyon gerekir"
    yol = m.get("artifact_path")
    try:
        sha = hashlib.sha256(Path(yol).read_bytes()).hexdigest() if yol else None
    except OSError:
        sha = None
    if sha is None or (m.get("artefakt_sha256") and sha != m["artefakt_sha256"]):
        return False, "artefakt dosyası yok ya da sha256 kayıtla uyuşmuyor (fail-closed)"
    return True, None


def onay_yaz(tenant_id, plant_id, *, durum: str, onaylayan: str, gerekce: str | None = None, ml_model_id=None) -> dict:
    """Yeni aktivasyon satırı. `acik` için ml_model_id zorunlu ve santrala ait olmalı; sha16 artefakt kaydından alınır (elle girilmez).
    `kapali` için ml_model_id isteğe bağlı (hangi artefaktın kapatıldığı not düşer)."""
    if durum not in DURUMLAR:
        raise ValueError(f"durum {durum!r} ∉ {DURUMLAR}")
    if not (onaylayan or "").strip():
        raise ValueError("onaylayan zorunlu (denetim izi)")
    sha = None
    with tenant_baglami(tenant_id) as s:
        if s.execute(text("SELECT 1 FROM plants WHERE id = CAST(:p AS uuid)"), {"p": str(plant_id)}).scalar() is None:
            raise ValueError("santral bu kiracıya ait değil ya da yok")   # RLS: yabancı kiracının santrali görünmez → yazılamaz
        if ml_model_id is not None:
            m = s.execute(text("SELECT id, artefakt_sha16, artefakt_sha256, artifact_path, onay_durumu, "
                               " training_report_json->'kalibrasyon_baglami'->>'kalibrasyon_id' AS bagli_kalibrasyon_id "
                               "FROM ml_models WHERE id = CAST(:m AS uuid) AND plant_id = CAST(:p AS uuid)"),
                          {"m": str(ml_model_id), "p": str(plant_id)}).mappings().first()
            if m is None:
                raise ValueError("ml_model_id bu santrala ait değil ya da yok")
            sha = m["artefakt_sha16"]
            if durum == "acik":
                # 07.12 ayrışma: TERFİ — bağ/sha/durum yeniden doğrulanır (aynı işlem); uyumsuz artefakt otomatik reddedilir
                kal = s.execute(text("SELECT id FROM calibrations WHERE plant_id = CAST(:p AS uuid) AND active ORDER BY created_at DESC LIMIT 1"),
                                {"p": str(plant_id)}).first()
                ok, neden = artefakt_uyum_denetimi(dict(m), (str(kal[0]) if kal else None))
                if not ok:
                    raise ValueError(neden)
                s.execute(text("UPDATE ml_models SET active=false, onay_durumu = CASE WHEN onay_durumu IN ('sampiyon','eski') THEN 'emekli' ELSE onay_durumu END, "
                               "kiyas_json = COALESCE(kiyas_json,'{}'::jsonb) || CAST(:k AS jsonb) WHERE plant_id = CAST(:p AS uuid) AND active AND id <> CAST(:m AS uuid)"),
                          {"p": str(plant_id), "m": str(ml_model_id), "k": json.dumps({"terfi_yerine": str(ml_model_id), "aktor": onaylayan.strip()})})
                s.execute(text("UPDATE ml_models SET active=true, onay_durumu='sampiyon', kiyas_json = COALESCE(kiyas_json,'{}'::jsonb) || CAST(:k AS jsonb) "
                               "WHERE id = CAST(:m AS uuid)"),
                          {"m": str(ml_model_id), "k": json.dumps({"terfi": {"aktor": onaylayan.strip(), "gerekce": gerekce, "kalibrasyon_id": str(kal[0])}})})
        elif durum == "acik":
            raise ValueError("acik için ml_model_id zorunlu")
        rid = s.execute(text(
            "INSERT INTO mod_c_aktivasyon(tenant_id, plant_id, ml_model_id, artefakt_sha16, durum, onaylayan, gerekce) "
            "VALUES(CAST(:t AS uuid), CAST(:p AS uuid), CAST(:m AS uuid), :sha, :d, :o, :g) RETURNING id"),
            {"t": str(tenant_id), "p": str(plant_id), "m": (str(ml_model_id) if ml_model_id else None), "sha": sha, "d": durum,
             "o": onaylayan.strip(), "g": gerekce}).scalar()
    return {"id": str(rid), "durum": durum, "ml_model_id": (str(ml_model_id) if ml_model_id else None), "artefakt_sha16": sha}


def sampiyonu_geri_al(tenant_id, plant_id, ml_model_id, *, aktor: str, gerekce: str | None = None) -> dict:
    """Geri dönüş: verilen (eski) artefaktı yeniden aktif şampiyon yapar; şimdiki şampiyon `emekli`. Artefakt kaydı değişmez (tetikleyici korur).
    Aktivasyon satırı YAZMAZ — yeni şampiyon için onay ayrıca `onay_yaz(durum='acik')` ile verilir (fail-closed)."""
    with tenant_baglami(tenant_id) as s:
        m = s.execute(text("SELECT id, onay_durumu FROM ml_models WHERE id = CAST(:m AS uuid) AND plant_id = CAST(:p AS uuid)"),
                      {"m": str(ml_model_id), "p": str(plant_id)}).mappings().first()
        if m is None:
            raise ValueError("ml_model_id bu santrala ait değil ya da yok")
        s.execute(text("UPDATE ml_models SET active=false, onay_durumu='emekli', kiyas_json = COALESCE(kiyas_json,'{}'::jsonb) || CAST(:k AS jsonb) "
                       "WHERE plant_id = CAST(:p AS uuid) AND active"),
                  {"p": str(plant_id), "k": json.dumps({"geri_alma": {"aktor": aktor, "gerekce": gerekce, "yerine": str(ml_model_id)}})})
        s.execute(text("UPDATE ml_models SET active=true, onay_durumu='sampiyon', kiyas_json = COALESCE(kiyas_json,'{}'::jsonb) || CAST(:k AS jsonb) "
                       "WHERE id = CAST(:m AS uuid)"),
                  {"m": str(ml_model_id), "k": json.dumps({"geri_alindi": {"aktor": aktor, "gerekce": gerekce}})})
    return {"aktif_ml_model_id": str(ml_model_id), "not": "aktivasyon için bu artefakta onay satırı gerekir (onay_yaz durum=acik)"}
