"""v2679 — birleşme göçü (03.12.2026): Mod C zinciri (v2676_mod_c_artefakt_yonetisimi ← v2675_picp50) ile canlı zincir
(v2678_birlesme_modb_faz2 ← v2675 + v2677) tek başa iner. Şema değişikliği YOK. Canlıdaki v2678 tarihçesi korunur; v2676'nın
down_revision'ı (v2675) değiştirilmedi. Mod C aktivasyonu ve gölge bu göçle AÇILMAZ (yalnız tablo/kolon; bayraklar kapalı).

Revision ID: v2679_birlesme_modc_faz2
Revises: v2676_mod_c_artefakt_yonetisimi, v2678_birlesme_modb_faz2
"""
revision = "v2679_birlesme_modc_faz2"
down_revision = ("v2676_mod_c_artefakt_yonetisimi", "v2678_birlesme_modb_faz2")
branch_labels = None
depends_on = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
