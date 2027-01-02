"""v2683 — Faz 9 güvenlik paketi P3 + P4 (13.12.2026; yetki «Phase 9 security and job-contract package (P9 + P3/P4) — APPROVED»).

Kaynak bulgular: ~/Desktop/PVQuant_Faz9_Uygulama_ve_Dogrulama/06_Guvenlik_ve_Veri_Izolasyonu.md §2.2 (F9-E01, F9-E02),
10_Uygulanan_Degisiklikler.md (P3/P4 satırı), 02_Gereksinim_Kod_Eslestirmesi.md (E-B1, E-B2).

P3 — F9-E01 (Yüksek): `users`, `tenants`, `kullanim_sayac` RLS'sizdi; kiracı A bağlamında (SET LOCAL ROLE pvq_app) B'nin kullanıcı
  satırı okunup güncellenebiliyordu (API katmanı bunu bugün engelliyor; savunma derinliği eksiği). Üç tabloda RLS + FORCE + politika
  (v2479 kalıbı): users/kullanim_sayac → tenant_id = app.tenant_id; tenants → id = app.tenant_id. Kiracı bağlamındaki tüm mevcut yollar
  kendi kiracısını okur/yazar (alarm_service, yetki_service, finansal_etki_service, report_service, basvuru_service, abonelik_service);
  kiracılar arası okumalar (auth_service, platform_service, paylasim_service.hedef_bul/listele, kullanim_service, kurulus_service, worker
  _tum_santraller) sistem/platform bağlamında pvq_api (BYPASSRLS) ile koşar — DAVRANIŞ DEĞİŞMEZ. Bütünlük denetimleri (FK, UNIQUE) RLS'den
  bağımsızdır (PostgreSQL güvencesi). Hiçbir tetikleyici/fonksiyon bu üç tabloyu okumaz (alembic taraması 13.12).

P4 — F9-E02 (Yüksek): 20 «yalnız ekleme» niyetli tablodan 12'sinde pvq_api'nin UPDATE/DELETE yetkisi açıktı (v2488 varsayılan GRANT).
  12 tabloda pvq_api ve pvq_app'ten REVOKE UPDATE, DELETE. Üretim kodu taraması (src+apps, 13.12): bu tablolara UPDATE yok,
  ON CONFLICT … DO UPDATE yok; tek DELETE = kgup_arsiv_service.temizle (F-06 saklama, aylık iş) → v2602 kalıbıyla SECURITY DEFINER
  `kgup_surum_temizle(ay)` (dar parametre, taban 15 ay fonksiyonun İÇİNDE de uygulanır). Test fixture temizlikleri bakim_baglami'na alındı.

Geri dönüş: downgrade politikaları düşürür, RLS'i kapatır, 12 tabloda pvq_api'ye UPDATE/DELETE'i geri verir, fonksiyonu siler.
Veri değişikliği YOK (yalnız politika/yetki/fonksiyon); göç saniyeler sürer, kilit yalnız katalog düzeyinde.

Revision ID: v2683_faz9_guvenlik
Revises: v2682_meteo_deneyleri
"""
from alembic import op

revision = "v2683_faz9_guvenlik"
down_revision = "v2682_meteo_deneyleri"
branch_labels = None
depends_on = None

# P3: RLS'siz kiracı tabloları → (tablo, kiracı sütunu)
RLS_TABLOLAR = (("users", "tenant_id"), ("tenants", "id"), ("kullanim_sayac", "tenant_id"))

# P4: «yalnız ekleme» tabloları (F9-E02'nin 12'si) — pvq_api/pvq_app'te UPDATE/DELETE kalkar
YALNIZ_EKLEME = (
    "uzlastirma_bildirimi", "uzlastirma_saatlik", "kgup_surum", "dogrulama_sonuc", "finansal_etki_sonuc", "portfoy_sonuc",
    "report_log", "paylasim_denetim", "canli_ornek", "sayac_yukleme", "kaynak_saatlik", "edge_alim",
)


def upgrade() -> None:
    # --- P3: RLS + FORCE + politika (v2479 kalıbı; politika adı p_<tablo>) ---
    for tablo, sutun in RLS_TABLOLAR:
        op.execute(f"ALTER TABLE {tablo} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {tablo} FORCE ROW LEVEL SECURITY")
        op.execute(f"DROP POLICY IF EXISTS p_{tablo} ON {tablo}")
        op.execute(f"CREATE POLICY p_{tablo} ON {tablo} "
                   f"USING ({sutun} = current_setting('app.tenant_id')::uuid) "
                   f"WITH CHECK ({sutun} = current_setting('app.tenant_id')::uuid)")

    # --- P4: REVOKE UPDATE, DELETE (v2609 kalıbı); tablo yoksa atla (eski test DB'leri) ---
    for tablo in YALNIZ_EKLEME:
        op.execute(f"""
        DO $$ BEGIN
          IF to_regclass('public.{tablo}') IS NOT NULL THEN
            REVOKE UPDATE, DELETE ON {tablo} FROM pvq_api;
            REVOKE UPDATE, DELETE ON {tablo} FROM pvq_app;
          END IF;
        END $$;
        """)

    # --- P4: KGÜP arşivi saklama silmesi için tek izinli yol (v2602 denetim_izi_temizle kalıbı) ---
    # Taban 15 ay (kgup_arsiv_service.SAKLAMA_TABAN_AY: itiraz 12 ay m.133(5) + fatura itirazı + pay) fonksiyonun içinde de uygulanır:
    # uygulama kodu yanlış parametre verse bile itiraz penceresi kapanmadan kayıt silinemez. ay <= 0 → dokunmaz.
    op.execute("""
CREATE OR REPLACE FUNCTION kgup_surum_temizle(ay integer) RETURNS integer
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public AS $$
DECLARE n integer;
BEGIN
  IF ay IS NULL OR ay <= 0 THEN RETURN 0; END IF;
  IF ay < 15 THEN ay := 15; END IF;
  DELETE FROM kgup_surum WHERE teslim_gunu < current_date - (ay * interval '1 month');
  GET DIAGNOSTICS n = ROW_COUNT;
  RETURN n;
END $$""")
    op.execute("REVOKE ALL ON FUNCTION kgup_surum_temizle(integer) FROM PUBLIC")
    op.execute("GRANT EXECUTE ON FUNCTION kgup_surum_temizle(integer) TO pvq_api")


def downgrade() -> None:
    op.execute("DROP FUNCTION IF EXISTS kgup_surum_temizle(integer)")
    for tablo in YALNIZ_EKLEME:
        op.execute(f"""
        DO $$ BEGIN
          IF to_regclass('public.{tablo}') IS NOT NULL THEN
            GRANT UPDATE, DELETE ON {tablo} TO pvq_api;
          END IF;
        END $$;
        """)   # pvq_app'e geri verilmez: v2502 vb. göçler onu zaten bilinçli kaldırmıştı
    for tablo, _ in RLS_TABLOLAR:
        op.execute(f"DROP POLICY IF EXISTS p_{tablo} ON {tablo}")
        op.execute(f"ALTER TABLE {tablo} NO FORCE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {tablo} DISABLE ROW LEVEL SECURITY")
