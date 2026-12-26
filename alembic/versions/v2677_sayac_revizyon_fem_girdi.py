"""v2677 — Faz 2 F3: sayaç revizyon günlüğü (yalnız ekleme) ve FEM girdi paketi (yeniden üretim), 02.12.2026.

NE: `sayac_revizyon` — her sayaç yüklemesinin satırları olduğu gibi, üzerine yazılmadan eklenir (sayac_saatlik güncel görünüm olarak kalır;
ON CONFLICT DO UPDATE davranışı değişmez). `finansal_etki_girdi` — kayıtlı FEM sonucunun (finansal_etki_sonuc) hesaplandığı girdi paketi
(ölçüm/program/bildirilen/fiyat serileri + ayar) tek JSONB; `replay(sonuc_id)` bu paketten bit bit yeniden üretir; paket yoksa «yeniden
üretilemez» denir, canlı tablolardan uydurulmaz. İkisi de RLS'li ve pvq_app için SELECT, INSERT (UPDATE/DELETE yok).

NEDEN: 02_FINANSAL_DOGRULUK C10 (anlık görüntü yeniden üretilebilir olmalı) ve 01 §«Bit bit yeniden üretim PARTIAL» (sayaç üzerine
yazılıyor, SCADA sürümsüz). SCADA'nın tamamı sürümlenmez; hesapta kullanılan seri paketle saklanır (uygulanabilir ve yeterli).

GERİ DÖNÜŞ: downgrade iki tabloyu düşürür; başka tablo değişmez. Main ile birleşmede (v2674/v2675/v2676) bu revizyon v2667 dalı olarak kalır; v2678 birleşme göçü eklenir (iki baş → tek baş).

Revision ID: v2677_sayac_revizyon_fem_girdi
Revises: v2667_golge_etiket (bağımsız yayın; Mod B göçleri v2674/v2675 bu dalda yok)
"""
from alembic import op

revision = "v2677_sayac_revizyon_fem_girdi"
down_revision = "v2667_golge_etiket"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
    CREATE TABLE IF NOT EXISTS sayac_revizyon (
      id BIGSERIAL PRIMARY KEY,
      tenant_id UUID NOT NULL REFERENCES tenants(id),
      plant_id UUID NOT NULL REFERENCES plants(id) ON DELETE CASCADE,
      yukleme_id UUID NOT NULL,
      ts_utc TIMESTAMPTZ NOT NULL,
      kaynak TEXT NOT NULL,
      veris_kwh DOUBLE PRECISION,
      cekis_kwh DOUBLE PRECISION,
      nitelik TEXT,
      n_dilim INTEGER,
      kayit_zamani TIMESTAMPTZ NOT NULL DEFAULT now()
    )""")
    op.execute("CREATE INDEX IF NOT EXISTS sayac_revizyon_plant_ts ON sayac_revizyon(plant_id, ts_utc, kayit_zamani DESC)")
    op.execute("CREATE INDEX IF NOT EXISTS sayac_revizyon_yukleme ON sayac_revizyon(yukleme_id)")
    op.execute("ALTER TABLE sayac_revizyon ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE sayac_revizyon FORCE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS p_sayac_revizyon ON sayac_revizyon")
    op.execute("CREATE POLICY p_sayac_revizyon ON sayac_revizyon USING (tenant_id = current_setting('app.tenant_id')::uuid) "
               "WITH CHECK (tenant_id = current_setting('app.tenant_id')::uuid)")
    op.execute("GRANT SELECT, INSERT ON sayac_revizyon TO pvq_app")
    op.execute("GRANT USAGE, SELECT ON SEQUENCE sayac_revizyon_id_seq TO pvq_app")
    op.execute("""
    CREATE TABLE IF NOT EXISTS finansal_etki_girdi (
      sonuc_id UUID PRIMARY KEY REFERENCES finansal_etki_sonuc(id) ON DELETE CASCADE,
      tenant_id UUID NOT NULL REFERENCES tenants(id),
      plant_id UUID NOT NULL REFERENCES plants(id) ON DELETE CASCADE,
      sha16 TEXT NOT NULL,
      paket_json JSONB NOT NULL,
      olusturma TIMESTAMPTZ NOT NULL DEFAULT now()
    )""")
    op.execute("CREATE INDEX IF NOT EXISTS finansal_etki_girdi_plant_sha ON finansal_etki_girdi(plant_id, sha16)")
    op.execute("ALTER TABLE finansal_etki_girdi ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE finansal_etki_girdi FORCE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS p_finansal_etki_girdi ON finansal_etki_girdi")
    op.execute("CREATE POLICY p_finansal_etki_girdi ON finansal_etki_girdi USING (tenant_id = current_setting('app.tenant_id')::uuid) "
               "WITH CHECK (tenant_id = current_setting('app.tenant_id')::uuid)")
    op.execute("GRANT SELECT, INSERT ON finansal_etki_girdi TO pvq_app")


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS finansal_etki_girdi")
    op.execute("DROP TABLE IF EXISTS sayac_revizyon")
