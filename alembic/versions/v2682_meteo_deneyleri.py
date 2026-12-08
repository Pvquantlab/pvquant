"""v2682 — Adaptif Meteoroloji M4: `meteo_deneyleri` KANIT TABANI (09.12.2026).

Yalnız AÇIK onayla yazılan rapor-only karşılaştırma sonuçları: bölge/il/koordinat/rakım/mevsim, ölçüm ve doğrulama penceresi, plan, gerçekleşen
kaynaklar, kapsama, kaynak-seçim doğrulama ve holdout metrikleri, kabul durumu, yazılım sürümü, onay veren, anonim paylaşım rızası.
Kiracı RLS (kendi satırları); kiracılar arası toplulaştırma yalnız `anonim_paylasim` satırlar ve sistem bağlamı (kimliksiz). YALNIZ EKLEME
(UPDATE yasak — denetim izi); aynı rapor özeti ikinci kez yazılmaz (tekil indeks). Üretime uygulanması AYRI yetki.
Revision ID: v2682_meteo_deneyleri
Revises: v2681_birlesme_modc_faz3
Create Date: 2026-12-09
"""
from __future__ import annotations

from alembic import op

revision = "v2682_meteo_deneyleri"
down_revision = "v2681_birlesme_modc_faz3"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
    CREATE TABLE IF NOT EXISTS meteo_deneyleri(
      id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
      tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
      plant_id UUID NOT NULL REFERENCES plants(id),
      created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
      deney_id TEXT NOT NULL,
      rapor_sha256 TEXT NOT NULL,
      bolge TEXT CHECK (bolge IS NULL OR bolge IN ('Marmara','Ege','Akdeniz','İç Anadolu','Karadeniz','Doğu Anadolu','Güneydoğu Anadolu')),
      il TEXT,
      lat DOUBLE PRECISION, lon DOUBLE PRECISION, rakim_m DOUBLE PRECISION,
      mevsim TEXT CHECK (mevsim IN ('kış','ilkbahar','yaz','sonbahar')),
      pencere_bas TIMESTAMPTZ NOT NULL, pencere_bit TIMESTAMPTZ NOT NULL,
      dogrulama_bas TIMESTAMPTZ NOT NULL, dogrulama_bit TIMESTAMPTZ NOT NULL,
      pencere_sinif TEXT,
      plan JSONB NOT NULL, kaynaklar JSONB, kapsama JSONB,
      dogrulama JSONB, holdout JSONB, kabul JSONB,
      egitim_saat INTEGER, n_dogrulama INTEGER,
      yazilim_surumu TEXT, onay_veren TEXT NOT NULL,
      anonim_paylasim BOOLEAN NOT NULL DEFAULT false);
    CREATE UNIQUE INDEX IF NOT EXISTS ux_meteo_deneyleri_rapor ON meteo_deneyleri(plant_id, rapor_sha256);
    CREATE INDEX IF NOT EXISTS ix_meteo_deneyleri_bolge ON meteo_deneyleri(bolge, anonim_paylasim, created_at DESC);
    CREATE INDEX IF NOT EXISTS ix_meteo_deneyleri_plant ON meteo_deneyleri(plant_id, created_at DESC);
    CREATE OR REPLACE FUNCTION meteo_deneyleri_yalniz_ekleme() RETURNS trigger AS $$
    BEGIN
      RAISE EXCEPTION 'meteo_deneyleri yalnız ekleme: kanıt satırı değişmez (izlenebilirlik); düzeltme yeni deneyle yapılır';
    END $$ LANGUAGE plpgsql;
    DROP TRIGGER IF EXISTS trg_meteo_deneyleri_update ON meteo_deneyleri;
    CREATE TRIGGER trg_meteo_deneyleri_update BEFORE UPDATE ON meteo_deneyleri FOR EACH ROW EXECUTE FUNCTION meteo_deneyleri_yalniz_ekleme();
    ALTER TABLE meteo_deneyleri ENABLE ROW LEVEL SECURITY;
    ALTER TABLE meteo_deneyleri FORCE ROW LEVEL SECURITY;
    DROP POLICY IF EXISTS p_meteo_deneyleri ON meteo_deneyleri;
    CREATE POLICY p_meteo_deneyleri ON meteo_deneyleri USING (tenant_id = current_setting('app.tenant_id')::uuid)
      WITH CHECK (tenant_id = current_setting('app.tenant_id')::uuid);
    GRANT SELECT, INSERT ON meteo_deneyleri TO pvq_app;   -- kiracı bağlamı: yalnız ekleme; UPDATE/DELETE yok
    GRANT SELECT, INSERT ON meteo_deneyleri TO pvq_api;
    """)


def downgrade() -> None:
    op.execute("""
    DROP TABLE IF EXISTS meteo_deneyleri;
    DROP FUNCTION IF EXISTS meteo_deneyleri_yalniz_ekleme();
    """)
