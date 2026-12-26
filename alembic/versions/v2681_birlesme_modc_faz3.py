"""v2681 — BİRLEŞME GÖÇÜ TASLAĞI (Mod C × Faz 3): `v2679_birlesme_modc_faz2` (Mod C + Faz 2) ile `v2680_portfoy_tur2` (Faz 3 tur 2) tek başa iner.

DURUM (06.12.2026): Mod C v2.675 canlıda (11254ec, DB v2679); Faz 3 dalı yayın tabanıyla birleştirilirken bu dosya depoya alındı (05 plan P8, 03 §3.4).
Şema değişikliği YOKTUR: yalnız iki başı birleştirir (boş upgrade/downgrade). Canlı yolu: v2679 → v2680 → v2681 (v2680 down=v2678 korunur, tarihçe dokunulmaz).
Ön koşul: hedef DB'de iki sürüm satırı birden (v2679 ve v2680) ya da yalnız biri + diğer zincirin uygulanmış olması. `alembic heads` → tek baş: v2681.

Revision ID: v2681_birlesme_modc_faz3
Revises: ('v2679_birlesme_modc_faz2', 'v2680_portfoy_tur2')
Create Date: 2026-12-06
"""
from __future__ import annotations

revision = "v2681_birlesme_modc_faz3"
down_revision = ("v2679_birlesme_modc_faz2", "v2680_portfoy_tur2")
branch_labels = None
depends_on = None


def upgrade() -> None:
    pass   # yalnız birleşme; şema değişikliği yok


def downgrade() -> None:
    pass
