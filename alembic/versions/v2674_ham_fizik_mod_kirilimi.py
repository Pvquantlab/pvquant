"""v2674 — Mod B B1: ham fizik referansı ve karne mod kırılımı (01.12.2026, B1 paketi; yalnız genişletme).

NE: (1) `forecast_values.ham_fizik_kw` (double, NULL) — aynı koşunun KALİBRASYONSUZ fizik P50'si (η_BoS varsayılan, kalibrasyon
parametresi yok, hibrit yok). `physics_kw` ANLAMI DEĞİŞMEZ (kalibre fizik, katman öncesi). Eski koşularda NULL = «yoktu».
(2) `skill_daily.mode` (text, NULL), `skill_daily.kalibrasyon_id` (uuid, NULL), `skill_daily.mod_karisik` (boolean, NOT NULL DEFAULT false)
— gün×kova skorunun hangi servis modu/kalibrasyon kaydıyla üretildiği; eski satırlar NULL = «bilinmiyor». Birincil anahtar değişmez.

NEDEN: Mod B denetimi (01.12): «fizik referansı» kalibre fiziğin kendisiydi ve karne mod kırılımı taşımıyordu → Mod B'nin Mod A'ya
katkısı ölçülemiyordu. Kolonlar NULL kabul eder; eski uygulama (v2.669) bu kolonları yazmaz ve etkilenmez (göç → kod sırası serbest).

GERİ DÖNÜŞ: downgrade kolonları düşürür (veri kaybı yalnız bu kolonlarda; eski anlam zaten korunur).

Revision ID: v2674_ham_fizik_mod_kirilimi
Revises: v2667_golge_etiket
"""
import sqlalchemy as sa

from alembic import op

revision = "v2674_ham_fizik_mod_kirilimi"
down_revision = "v2667_golge_etiket"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("forecast_values", sa.Column("ham_fizik_kw", sa.Float(), nullable=True))
    op.add_column("skill_daily", sa.Column("mode", sa.Text(), nullable=True))
    op.add_column("skill_daily", sa.Column("kalibrasyon_id", sa.dialects.postgresql.UUID(as_uuid=True), nullable=True))
    op.add_column("skill_daily", sa.Column("mod_karisik", sa.Boolean(), nullable=False, server_default=sa.false()))


def downgrade() -> None:
    op.drop_column("skill_daily", "mod_karisik")
    op.drop_column("skill_daily", "kalibrasyon_id")
    op.drop_column("skill_daily", "mode")
    op.drop_column("forecast_values", "ham_fizik_kw")
