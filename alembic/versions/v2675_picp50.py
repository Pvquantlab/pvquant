"""v2675 — Mod B B5: iç bant kapsaması PICP50 (01.12.2026; yalnız genişletme).

NE: `skill_daily.picp50` (double, NULL) — gün×kova satırında gerçekleşenin P25–P75 iç bandında kaldığı saat oranı (0–1; nominal 0,50);
`skill_daily.ic_bant_n` (integer, NULL) — PICP50'ye giren saat sayısı. İç bant yalnız iç bantlı koşularda vardır (Mod C hibrit / GEFS üye
kantilleri; Mod A/B model bandında p25/p75 NULL → picp50 NULL = «iç bant yok», uydurulmaz).

NEDEN: Mod B denetimi (01.12): belirsizlik yalnız PICP80 ile izleniyordu; iç bant kapsaması ölçülmüyor, bant «nominal» etiketi yoktu.
Kolonlar NULL kabul eder; eski uygulama bu kolonları yazmaz ve etkilenmez.

GERİ DÖNÜŞ: downgrade iki kolonu düşürür.

Revision ID: v2675_picp50
Revises: v2674_ham_fizik_mod_kirilimi
"""
import sqlalchemy as sa

from alembic import op

revision = "v2675_picp50"
down_revision = "v2674_ham_fizik_mod_kirilimi"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("skill_daily", sa.Column("picp50", sa.Float(), nullable=True))
    op.add_column("skill_daily", sa.Column("ic_bant_n", sa.Integer(), nullable=True))


def downgrade() -> None:
    op.drop_column("skill_daily", "ic_bant_n")
    op.drop_column("skill_daily", "picp50")
