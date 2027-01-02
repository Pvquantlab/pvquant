"""v2678 — birleşme göçü (02.12.2026): Faz 2 bağımsız yayın dalı (v2677_sayac_revizyon_fem_girdi ← v2667) ile Mod B zinciri
(v2675_picp50 ← v2674_ham_fizik_mod_kirilimi ← v2667) tek başa iner. Şema değişikliği YOK. Mod C (v2676) bu birleşmeye
GİRMEZ; PR #59 alınırken ayrı bir birleşme revizyonu (v2679) gerekir. yayin_hazirlik'teki v2678_birlesme_faz2_modbc (v2676'lı)
kullanılmadı; kimlikler farklıdır.

Revision ID: v2678_birlesme_modb_faz2
Revises: v2675_picp50, v2677_sayac_revizyon_fem_girdi
"""
revision = "v2678_birlesme_modb_faz2"
down_revision = ("v2675_picp50", "v2677_sayac_revizyon_fem_girdi")
branch_labels = None
depends_on = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
