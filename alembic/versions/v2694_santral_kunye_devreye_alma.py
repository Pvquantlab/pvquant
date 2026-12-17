"""v2694 — santral_kunye.devreye_alma_tarihi (17.12.2026; FABLE_HANDOFF §53; yetki «Devreye alma tarihi entegrasyonu — APPROVED»).

Tarihli santral bilgisine (santral_kunye) DEVREYE ALMA TARİHİ sütunu: santralın ilk enerji/işletmeye giriş tarihi — sürümün
geçerlilik başlangıcından (gecerli_bas) AYRIDIR (gecerli_bas = bu bilgi sürümünün hangi günden itibaren geçerli olduğu; devreye alma
= santralın fiziksel/ticari tarihi). Öncelik (deterministik): santral_kunye.devreye_alma_tarihi (güncel sürüm) → params_json.isletmeye_giris
(v2.518 P3a eski alan, /kunye-tarihler) → params_json.devreye_alma_tarihi (PR #111 ara anahtar). Çelişki (tarihli ≠ eski) raporlanır,
tarihli kazanır. Geri dolum YOK (tarih uydurulmaz; eski alan okunmaya devam eder). Geriye uyumlu: sütun NULL, eski satırlar değişmez.
Geri alma: sütun düşürülür (veri yalnız bu sütunda; eski alan params_json'da durduğu için bilgi kaybı yok)."""
from alembic import op

revision = "v2694_santral_kunye_devreye_alma"
down_revision = "v2683_faz9_guvenlik"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE santral_kunye ADD COLUMN IF NOT EXISTS devreye_alma_tarihi DATE")
    op.execute("COMMENT ON COLUMN santral_kunye.devreye_alma_tarihi IS 'Devreye alma / işletmeye giriş (ilk enerji) tarihi; gecerli_bas (sürüm geçerliliği) ile karıştırılmaz; NULL = bilinmiyor'")


def downgrade() -> None:
    op.execute("ALTER TABLE santral_kunye DROP COLUMN IF EXISTS devreye_alma_tarihi")
