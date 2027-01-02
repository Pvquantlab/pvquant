"""v2676 — Mod C C2: artefakt yaşam döngüsü ve santral kapsamlı aktivasyon kaydı (01.12.2026; yalnız genişletme).

NE: (1) `ml_models` yeni kolonlar (NULL kabul; eski satırlar = «eski»): `artefakt_sha16`, `artefakt_sha256` (dosya bütünlüğü), `surum`
(santral başına artan), `onay_durumu` (aday | sampiyon | reddedildi | emekli | eski), `holdout_json` (adayın holdout metrikleri + bölme künyesi),
`kiyas_json` (champion/challenger kararı), `red_neden`. Değişmezlik tetikleyicisi: `artifact_path`, `artefakt_sha256`, `training_report_json`,
`holdout_json` yazıldıktan sonra GÜNCELLENEMEZ (yalnız `active`/`onay_durumu`/`kiyas_json`/`red_neden` değişir).
(2) `mod_c_aktivasyon`: kiracı/santral kapsamlı, TAM artefakta (ml_model_id + sha16) bağlı aktivasyon kaydı; yalnız ekleme (UPDATE yasak;
her değişiklik yeni satır = denetim izi; en yeni satır geçerli). RLS kiracı politikası; pvq_api SELECT/INSERT.
NEDEN: Mod C denetimi (01.12): aktivasyon yalnız ortam bayrağıyla, onay izi yoktu; aylık kalibrasyon şampiyonu kıyassız eziyordu.
Servis kararı (bekçi) küresel kesici (`mod_c_musteri`) ∧ santral kaydı `acik` ∧ sha16 eşleşmesi ∧ kod uyumu → aksi B (fail-closed).
GERİ DÖNÜŞ: downgrade tabloyu, tetikleyicileri ve kolonları düşürür.

Revision ID: v2676_mod_c_artefakt_yonetisimi
Revises: v2675_picp50
"""
from alembic import op

revision = "v2676_mod_c_artefakt_yonetisimi"
down_revision = "v2675_picp50"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
    ALTER TABLE ml_models
      ADD COLUMN IF NOT EXISTS artefakt_sha16 TEXT,
      ADD COLUMN IF NOT EXISTS artefakt_sha256 TEXT,
      ADD COLUMN IF NOT EXISTS surum INTEGER,
      ADD COLUMN IF NOT EXISTS onay_durumu TEXT NOT NULL DEFAULT 'eski',
      ADD COLUMN IF NOT EXISTS holdout_json JSONB,
      ADD COLUMN IF NOT EXISTS kiyas_json JSONB,
      ADD COLUMN IF NOT EXISTS red_neden TEXT;
    ALTER TABLE ml_models DROP CONSTRAINT IF EXISTS ml_models_onay_durumu_check;
    ALTER TABLE ml_models ADD CONSTRAINT ml_models_onay_durumu_check
      CHECK (onay_durumu IN ('aday','sampiyon','reddedildi','emekli','eski'));
    CREATE OR REPLACE FUNCTION ml_models_degismez() RETURNS trigger AS $$
    BEGIN
      IF NEW.artifact_path IS DISTINCT FROM OLD.artifact_path
         OR NEW.artefakt_sha256 IS DISTINCT FROM OLD.artefakt_sha256
         OR NEW.artefakt_sha16 IS DISTINCT FROM OLD.artefakt_sha16
         OR NEW.training_report_json IS DISTINCT FROM OLD.training_report_json
         OR NEW.holdout_json IS DISTINCT FROM OLD.holdout_json
         OR NEW.surum IS DISTINCT FROM OLD.surum THEN
        RAISE EXCEPTION 'ml_models: artefakt kaydı değişmez (yol/sha/rapor/holdout/sürüm); yeni artefakt = yeni satır';
      END IF;
      RETURN NEW;
    END $$ LANGUAGE plpgsql;
    DROP TRIGGER IF EXISTS trg_ml_models_degismez ON ml_models;
    CREATE TRIGGER trg_ml_models_degismez BEFORE UPDATE ON ml_models FOR EACH ROW EXECUTE FUNCTION ml_models_degismez();

    CREATE TABLE IF NOT EXISTS mod_c_aktivasyon(
      id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
      tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
      plant_id UUID NOT NULL REFERENCES plants(id),
      ml_model_id UUID REFERENCES ml_models(id),
      artefakt_sha16 TEXT,
      durum TEXT NOT NULL CHECK (durum IN ('acik','kapali')),
      onaylayan TEXT NOT NULL,
      gerekce TEXT,
      created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
      CHECK (durum = 'kapali' OR (ml_model_id IS NOT NULL AND artefakt_sha16 IS NOT NULL)));
    CREATE INDEX IF NOT EXISTS ix_mod_c_aktivasyon_plant ON mod_c_aktivasyon(plant_id, created_at DESC);
    CREATE OR REPLACE FUNCTION mod_c_aktivasyon_yalniz_ekleme() RETURNS trigger AS $$
    BEGIN
      RAISE EXCEPTION 'mod_c_aktivasyon yalnız ekleme: değişiklik yeni satırla yapılır (denetim izi)';
    END $$ LANGUAGE plpgsql;
    DROP TRIGGER IF EXISTS trg_mod_c_aktivasyon_update ON mod_c_aktivasyon;
    CREATE TRIGGER trg_mod_c_aktivasyon_update BEFORE UPDATE ON mod_c_aktivasyon FOR EACH ROW EXECUTE FUNCTION mod_c_aktivasyon_yalniz_ekleme();
    ALTER TABLE mod_c_aktivasyon ENABLE ROW LEVEL SECURITY;
    ALTER TABLE mod_c_aktivasyon FORCE ROW LEVEL SECURITY;
    DROP POLICY IF EXISTS p_mod_c_aktivasyon ON mod_c_aktivasyon;
    CREATE POLICY p_mod_c_aktivasyon ON mod_c_aktivasyon USING (tenant_id = current_setting('app.tenant_id')::uuid)
      WITH CHECK (tenant_id = current_setting('app.tenant_id')::uuid);
    GRANT SELECT, INSERT ON mod_c_aktivasyon TO pvq_app;   -- kiracı bağlamı (RLS rolü) onay satırı EKLER; UPDATE/DELETE yok (yalnız ekleme)
    GRANT SELECT, INSERT ON mod_c_aktivasyon TO pvq_api;
    """)


def downgrade() -> None:
    op.execute("""
    DROP TABLE IF EXISTS mod_c_aktivasyon;
    DROP FUNCTION IF EXISTS mod_c_aktivasyon_yalniz_ekleme();
    DROP TRIGGER IF EXISTS trg_ml_models_degismez ON ml_models;
    DROP FUNCTION IF EXISTS ml_models_degismez();
    ALTER TABLE ml_models DROP CONSTRAINT IF EXISTS ml_models_onay_durumu_check;
    ALTER TABLE ml_models DROP COLUMN IF EXISTS red_neden, DROP COLUMN IF EXISTS kiyas_json, DROP COLUMN IF EXISTS holdout_json,
      DROP COLUMN IF EXISTS onay_durumu, DROP COLUMN IF EXISTS surum, DROP COLUMN IF EXISTS artefakt_sha256, DROP COLUMN IF EXISTS artefakt_sha16;
    """)
