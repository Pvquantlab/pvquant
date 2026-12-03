"""v2680 — Faz 3 ikinci tur (04.12.2026): portföy katmanı mevzuat uyumu, onay ve tarihsel geçerlilik. YALNIZ EKLEYİCİ; mevcut veri silinmez.

P1: `portfoy_sonuc.tur` kümesine `kapanis` (önceki ay kapanışı) ve `risk` (ileri risk arşivi); kapanış revizyonu (D-9: `revizyon_no`, `onceki_id`, `neden`);
    kiracı bayrağı `tenants.fem_sorumlu_kaynagi` (beyan | uyelik; varsayılan beyan — DK-1, 03 §4.8).
P2: D-1 `portfoy_uyelik.uzlastirma_turu` (dsg | toplayici | NULL; portföy türünden doldurulur) + btree_gist zamanlı dışlama (aynı santral aynı tarihte
    iki DSG/toplayıcı kaydında olamaz); D-2 ay başı kuralı CHECK (NOT VALID; mevcut veri raporlanır) + `kaynak` kümesine `devir` (m.34(5));
    D-7 `katilimci_kodu` + katılımcı bazlı DSG dışlaması (aynı katılımcı aynı tarihte farklı DSG'de olamaz); D-8 onay sütunları
    (`olusturan_id`, `olusturma_zamani`, `onay_durumu`, `karar_veren_id`, `karar_zamani`) + karar tutarlılığı CHECK + tetikleyiciler
    (oluşturan değişmez, karar oturumdan ve now()'dan, yalnız bekliyor → son durum, DELETE reddi).
Göç topolojisi (03 §3.4): Mod C (v2679) henüz canlıda değil → down_revision = v2678; Mod C çıkarken boş birleşme v2681 (taslak rapor ekinde).

Revision ID: v2680_portfoy_tur2
Revises: v2678_birlesme_modb_faz2
"""
from alembic import op

revision = "v2680_portfoy_tur2"
down_revision = "v2678_birlesme_modb_faz2"
branch_labels = None
depends_on = None

SISTEM_GOC_KULLANICISI = "00000000-0000-4000-8000-00000000a680"   # denetim izinde aktörü bulunamayan eski satırlar (D-8 göç kuralı; raporlanır)


def upgrade() -> None:
    # ---------------- P1: sonuç türleri, kapanış revizyonu, FEM sorumlu bayrağı
    op.execute("ALTER TABLE portfoy_sonuc DROP CONSTRAINT IF EXISTS portfoy_sonuc_tur_check")
    op.execute("ALTER TABLE portfoy_sonuc ADD CONSTRAINT portfoy_sonuc_tur_check CHECK (tur IN ('tahmin','sapma','dsg','finans','revizyon','kapanis','risk'))")
    op.execute("ALTER TABLE portfoy_sonuc ADD COLUMN IF NOT EXISTS revizyon_no INTEGER NOT NULL DEFAULT 1")
    op.execute("ALTER TABLE portfoy_sonuc ADD COLUMN IF NOT EXISTS onceki_id UUID REFERENCES portfoy_sonuc(id)")
    op.execute("ALTER TABLE portfoy_sonuc ADD COLUMN IF NOT EXISTS neden TEXT")
    # yeniden upgrade (downgrade sonrası): `v2680_yedek`ten kapanış/risk satırları ve revizyon sütunları geri gelir (AT-45; yedek yoksa atlanır)
    op.execute("""
    DO $$ BEGIN
      IF to_regclass('v2680_yedek') IS NOT NULL THEN
        INSERT INTO portfoy_sonuc SELECT (jsonb_populate_record(NULL::portfoy_sonuc, y.veri)).*
          FROM v2680_yedek y WHERE y.kaynak = 'portfoy_sonuc' AND y.veri->>'tur' IN ('kapanis','risk')
            AND NOT EXISTS (SELECT 1 FROM portfoy_sonuc s WHERE s.id = y.satir_id)
          ORDER BY COALESCE((y.veri->>'revizyon_no')::int, 1);
        UPDATE portfoy_sonuc s SET revizyon_no = COALESCE((y.veri->>'revizyon_no')::int, 1), onceki_id = (y.veri->>'onceki_id')::uuid, neden = y.veri->>'neden'
          FROM v2680_yedek y WHERE y.kaynak = 'portfoy_sonuc' AND y.satir_id = s.id;
        DELETE FROM v2680_yedek WHERE kaynak = 'portfoy_sonuc';
      END IF;
    END $$""")
    op.execute("ALTER TABLE tenants ADD COLUMN IF NOT EXISTS fem_sorumlu_kaynagi TEXT NOT NULL DEFAULT 'beyan' "
               "CHECK (fem_sorumlu_kaynagi IN ('beyan','uyelik'))")
    # ---------------- P2: D-1 uzlaştırma türü + zamanlı dışlama (DSG ↔ toplayıcı iki yönlü, DB düzeyinde)
    op.execute("CREATE EXTENSION IF NOT EXISTS btree_gist")
    op.execute("ALTER TABLE portfoy_uyelik ADD COLUMN IF NOT EXISTS uzlastirma_turu TEXT CHECK (uzlastirma_turu IS NULL OR uzlastirma_turu IN ('dsg','toplayici'))")
    op.execute("UPDATE portfoy_uyelik u SET uzlastirma_turu = p.tur FROM portfoy p WHERE p.id = u.portfoy_id AND p.tur IN ('dsg','toplayici') AND u.uzlastirma_turu IS NULL")
    op.execute("ALTER TABLE portfoy_uyelik DROP CONSTRAINT IF EXISTS portfoy_uyelik_kaynak_check")
    op.execute("ALTER TABLE portfoy_uyelik ADD CONSTRAINT portfoy_uyelik_kaynak_check CHECK (kaynak IN ('beyan','belge','paylasim','devir'))")
    # ---------------- P2: D-7 katılımcı kodu (yazma anında santral kaydından; sonradan değişmez)
    op.execute("ALTER TABLE portfoy_uyelik ADD COLUMN IF NOT EXISTS katilimci_kodu TEXT")
    op.execute("UPDATE portfoy_uyelik u SET katilimci_kodu = NULLIF(btrim(p.params_json->>'piyasa_katilimcisi'), '') FROM plants p "
               "WHERE p.id = u.plant_id AND u.katilimci_kodu IS NULL")
    # ---------------- P2: D-8 onay sütunları (önce NULL'a izinli, doldurma, sonra NOT NULL)
    for tablo, eylem in (("portfoy_uyelik", "uyelik_ekle"), ("ticari_sozlesme", "sozlesme_ekle")):
        op.execute(f"ALTER TABLE {tablo} ADD COLUMN IF NOT EXISTS olusturan_id UUID")
        op.execute(f"ALTER TABLE {tablo} ADD COLUMN IF NOT EXISTS olusturma_zamani TIMESTAMPTZ")
        op.execute(f"ALTER TABLE {tablo} ADD COLUMN IF NOT EXISTS onay_durumu TEXT NOT NULL DEFAULT 'bekliyor' "
                   f"CHECK (onay_durumu IN ('bekliyor','onaylandi','reddedildi','geri_cekildi'))")
        op.execute(f"ALTER TABLE {tablo} ADD COLUMN IF NOT EXISTS karar_veren_id UUID")
        op.execute(f"ALTER TABLE {tablo} ADD COLUMN IF NOT EXISTS karar_zamani TIMESTAMPTZ")
        # doldurma: mevcut satırın oluşturanı — varsa kendi `olusturan` sütunu, yoksa denetim izindeki ilk aktör, yoksa sistem göç kullanıcısı (raporlanır)
        op.execute(f"""
        UPDATE {tablo} x SET
          olusturan_id = COALESCE(x.olusturan,
                                  (SELECT d.aktor_id::uuid FROM denetim_izi d WHERE d.eylem = '{eylem}' AND d.nesne_id = x.id::text AND d.aktor_id IS NOT NULL ORDER BY d.zaman LIMIT 1),
                                  '{SISTEM_GOC_KULLANICISI}'::uuid),
          olusturma_zamani = COALESCE(x.created_at, now())
        WHERE x.olusturan_id IS NULL""")
        op.execute(f"ALTER TABLE {tablo} ALTER COLUMN olusturan_id SET NOT NULL")
        op.execute(f"ALTER TABLE {tablo} ALTER COLUMN olusturma_zamani SET NOT NULL")
        # mevcut «doğrulandı» kayıtlar onay akışından önce: beyan kalır (onay_durumu bekliyor) — hesapta beyan sayılır (D-8); rapor göç notunda
        op.execute(f"ALTER TABLE {tablo} DROP CONSTRAINT IF EXISTS {tablo}_karar_tutarli")
        op.execute(f"""
        ALTER TABLE {tablo} ADD CONSTRAINT {tablo}_karar_tutarli CHECK (
          (onay_durumu = 'bekliyor' AND karar_veren_id IS NULL AND karar_zamani IS NULL)
          OR (onay_durumu IN ('onaylandi','reddedildi') AND karar_veren_id IS NOT NULL AND karar_zamani IS NOT NULL
              AND karar_veren_id IS DISTINCT FROM olusturan_id AND karar_zamani >= olusturma_zamani)
          OR (onay_durumu = 'geri_cekildi' AND karar_veren_id IS NOT NULL AND karar_zamani IS NOT NULL AND karar_veren_id = olusturan_id))""")
        # yeniden upgrade: yedekteki onay/katılımcı değerleri (tetikleyiciler kurulmadan önce; AT-45)
        op.execute(f"""
        DO $$ BEGIN
          IF to_regclass('v2680_yedek') IS NOT NULL THEN
            UPDATE {tablo} x SET olusturan_id = COALESCE((y.veri->>'olusturan_id')::uuid, x.olusturan_id),
                                 olusturma_zamani = COALESCE((y.veri->>'olusturma_zamani')::timestamptz, x.olusturma_zamani),
                                 onay_durumu = COALESCE(y.veri->>'onay_durumu', x.onay_durumu),
                                 karar_veren_id = (y.veri->>'karar_veren_id')::uuid, karar_zamani = (y.veri->>'karar_zamani')::timestamptz
                                 {", uzlastirma_turu = COALESCE(y.veri->>'uzlastirma_turu', x.uzlastirma_turu), katilimci_kodu = COALESCE(y.veri->>'katilimci_kodu', x.katilimci_kodu)" if tablo == "portfoy_uyelik" else ""}
              FROM v2680_yedek y WHERE y.kaynak = '{tablo}' AND y.satir_id = x.id;
            DELETE FROM v2680_yedek WHERE kaynak = '{tablo}';
          END IF;
        END $$""")
    # yedek boşaldıysa tablo kalkar (plpgsql IF koşulunda tabloya doğrudan atıf taze DB'de ayrıştırma hatası verir → EXECUTE)
    op.execute("""
    DO $$ DECLARE n BIGINT; BEGIN
      IF to_regclass('v2680_yedek') IS NOT NULL THEN
        EXECUTE 'SELECT count(*) FROM v2680_yedek' INTO n;
        IF n = 0 THEN EXECUTE 'DROP TABLE v2680_yedek'; END IF;
      END IF;
    END $$""")
    # tetikleyiciler: oluşturan oturumdan, değişmez; karar oturumdan/now(); durum geçişi yalnız bekliyor → son; DELETE reddi
    op.execute("""
    CREATE OR REPLACE FUNCTION pvq_onay_kaydi_insert() RETURNS trigger AS $$
    DECLARE kullanici TEXT := current_setting('app.user_id', true);
    BEGIN
      IF kullanici IS NOT NULL AND kullanici <> '' THEN NEW.olusturan_id := kullanici::uuid; END IF;
      IF NEW.olusturan_id IS NULL THEN RAISE EXCEPTION 'olusturan_id: oturum kimliği (app.user_id) yok' USING ERRCODE = 'check_violation'; END IF;
      NEW.olusturma_zamani := now();
      IF NEW.onay_durumu IS DISTINCT FROM 'bekliyor' THEN NEW.onay_durumu := 'bekliyor'; END IF;   -- kayıt bekleyen açılır; karar ayrı UPDATE
      NEW.karar_veren_id := NULL; NEW.karar_zamani := NULL;
      RETURN NEW;
    END $$ LANGUAGE plpgsql""")
    op.execute("""
    CREATE OR REPLACE FUNCTION pvq_onay_kaydi_update() RETURNS trigger AS $$
    DECLARE kullanici TEXT := current_setting('app.user_id', true);
    BEGIN
      IF NEW.olusturan_id IS DISTINCT FROM OLD.olusturan_id OR NEW.olusturma_zamani IS DISTINCT FROM OLD.olusturma_zamani THEN
        RAISE EXCEPTION 'oluşturan kimliği ve zamanı değiştirilemez' USING ERRCODE = 'check_violation';
      END IF;
      IF NEW.onay_durumu IS DISTINCT FROM OLD.onay_durumu THEN
        IF OLD.onay_durumu <> 'bekliyor' THEN
          RAISE EXCEPTION 'son durum (%) değiştirilemez', OLD.onay_durumu USING ERRCODE = 'check_violation';
        END IF;
        IF kullanici IS NULL OR kullanici = '' THEN
          RAISE EXCEPTION 'karar için oturum kimliği (app.user_id) gerekli' USING ERRCODE = 'check_violation';
        END IF;
        NEW.karar_veren_id := kullanici::uuid; NEW.karar_zamani := now();   -- gövdeden gelen değer yok sayılır
      ELSE
        NEW.karar_veren_id := OLD.karar_veren_id; NEW.karar_zamani := OLD.karar_zamani;   -- karar dışı UPDATE karar sütunlarına dokunamaz
      END IF;
      RETURN NEW;
    END $$ LANGUAGE plpgsql""")
    op.execute("""
    CREATE OR REPLACE FUNCTION pvq_silme_reddi() RETURNS trigger AS $$
    BEGIN
      -- uygulama rolleri (pvq_app/pvq_api) silemez; bakım bağlamı (app.arsiv_bakim = '1': göç, yedekten geri yükleme, test temizliği; v2.597 kalıbı) serbest
      IF current_setting('app.arsiv_bakim', true) = '1' OR (SELECT rolsuper FROM pg_roles WHERE rolname = current_user) THEN RETURN OLD; END IF;
      RAISE EXCEPTION 'ana veri silinmez; bitiş tarihiyle kapatılır (%)', TG_TABLE_NAME USING ERRCODE = 'check_violation';
    END $$ LANGUAGE plpgsql""")
    for tablo in ("portfoy_uyelik", "ticari_sozlesme"):
        op.execute(f"DROP TRIGGER IF EXISTS {tablo}_onay_ins ON {tablo}")
        op.execute(f"CREATE TRIGGER {tablo}_onay_ins BEFORE INSERT ON {tablo} FOR EACH ROW EXECUTE FUNCTION pvq_onay_kaydi_insert()")
        op.execute(f"DROP TRIGGER IF EXISTS {tablo}_onay_upd ON {tablo}")
        op.execute(f"CREATE TRIGGER {tablo}_onay_upd BEFORE UPDATE ON {tablo} FOR EACH ROW EXECUTE FUNCTION pvq_onay_kaydi_update()")
        op.execute(f"DROP TRIGGER IF EXISTS {tablo}_silme_reddi ON {tablo}")
        op.execute(f"CREATE TRIGGER {tablo}_silme_reddi BEFORE DELETE ON {tablo} FOR EACH ROW EXECUTE FUNCTION pvq_silme_reddi()")
    # ---------------- P2: zamanlı dışlama kısıtları (reddedilen/geri çekilen kayıtlar dışarıda)
    op.execute("ALTER TABLE portfoy_uyelik DROP CONSTRAINT IF EXISTS portfoy_uyelik_santral_dislama")
    op.execute("""
    ALTER TABLE portfoy_uyelik ADD CONSTRAINT portfoy_uyelik_santral_dislama EXCLUDE USING gist (
      tenant_id WITH =, plant_id WITH =, daterange(gecerli_bas, COALESCE(gecerli_bit, DATE '9999-12-31'), '[)') WITH &&)
      WHERE (uzlastirma_turu IS NOT NULL AND onay_durumu NOT IN ('reddedildi','geri_cekildi'))""")
    op.execute("ALTER TABLE portfoy_uyelik DROP CONSTRAINT IF EXISTS portfoy_uyelik_katilimci_dislama")
    op.execute("""
    ALTER TABLE portfoy_uyelik ADD CONSTRAINT portfoy_uyelik_katilimci_dislama EXCLUDE USING gist (
      tenant_id WITH =, katilimci_kodu WITH =, portfoy_id WITH <>, daterange(gecerli_bas, COALESCE(gecerli_bit, DATE '9999-12-31'), '[)') WITH &&)
      WHERE (uzlastirma_turu = 'dsg' AND katilimci_kodu IS NOT NULL AND onay_durumu NOT IN ('reddedildi','geri_cekildi'))""")
    # ---------------- P2: D-2 ay başı kuralı (NOT VALID: mevcut veri raporlanır, yeni kayıtlar denetlenir; devir kaynaklı kayıtta gün serbest)
    op.execute("ALTER TABLE portfoy_uyelik DROP CONSTRAINT IF EXISTS portfoy_uyelik_ay_basi")
    op.execute("""
    ALTER TABLE portfoy_uyelik ADD CONSTRAINT portfoy_uyelik_ay_basi CHECK (
      uzlastirma_turu IS NULL OR kaynak = 'devir'
      OR (extract(day FROM gecerli_bas) = 1 AND (gecerli_bit IS NULL OR extract(day FROM gecerli_bit) = 1))) NOT VALID""")
    op.execute("GRANT SELECT, INSERT, UPDATE ON portfoy_uyelik, ticari_sozlesme TO pvq_app")   # yetki kümesi aynen (DELETE yok)


def downgrade() -> None:
    """Geri dönüş (veri kaybı yok): tetikleyici/kısıt/sütunlar kaldırılır; `tur IN ('kapanis','risk')` satırları `v2680_yedek` tablosuna taşınır ki eski
    CHECK geri konabilsin (yeniden upgrade geri yükler). Onay ve katılımcı sütunları da yedeğe alınır."""
    op.execute("CREATE TABLE IF NOT EXISTS v2680_yedek (kaynak TEXT NOT NULL, satir_id UUID NOT NULL, veri JSONB NOT NULL, zaman TIMESTAMPTZ NOT NULL DEFAULT now(), PRIMARY KEY (kaynak, satir_id))")
    op.execute("INSERT INTO v2680_yedek(kaynak, satir_id, veri) SELECT 'portfoy_sonuc', id, to_jsonb(s) FROM portfoy_sonuc s WHERE tur IN ('kapanis','risk') OR revizyon_no <> 1 OR onceki_id IS NOT NULL OR neden IS NOT NULL "
               "ON CONFLICT (kaynak, satir_id) DO UPDATE SET veri = EXCLUDED.veri, zaman = now()")
    op.execute("ALTER TABLE portfoy_uyelik DROP CONSTRAINT IF EXISTS portfoy_uyelik_ay_basi")
    op.execute("ALTER TABLE portfoy_uyelik DROP CONSTRAINT IF EXISTS portfoy_uyelik_katilimci_dislama")
    op.execute("ALTER TABLE portfoy_uyelik DROP CONSTRAINT IF EXISTS portfoy_uyelik_santral_dislama")
    for tablo in ("portfoy_uyelik", "ticari_sozlesme"):
        op.execute(f"INSERT INTO v2680_yedek(kaynak, satir_id, veri) SELECT '{tablo}', id, jsonb_build_object('olusturan_id', olusturan_id, 'olusturma_zamani', olusturma_zamani, "
                   f"'onay_durumu', onay_durumu, 'karar_veren_id', karar_veren_id, 'karar_zamani', karar_zamani"
                   + (", 'uzlastirma_turu', uzlastirma_turu, 'katilimci_kodu', katilimci_kodu" if tablo == "portfoy_uyelik" else "")
                   + f") FROM {tablo} ON CONFLICT (kaynak, satir_id) DO UPDATE SET veri = EXCLUDED.veri, zaman = now()")
        for tr in (f"{tablo}_onay_ins", f"{tablo}_onay_upd", f"{tablo}_silme_reddi"):
            op.execute(f"DROP TRIGGER IF EXISTS {tr} ON {tablo}")
        op.execute(f"ALTER TABLE {tablo} DROP CONSTRAINT IF EXISTS {tablo}_karar_tutarli")
        for kol in ("karar_zamani", "karar_veren_id", "onay_durumu", "olusturma_zamani", "olusturan_id"):
            op.execute(f"ALTER TABLE {tablo} DROP COLUMN IF EXISTS {kol}")
    op.execute("DROP FUNCTION IF EXISTS pvq_onay_kaydi_insert()")
    op.execute("DROP FUNCTION IF EXISTS pvq_onay_kaydi_update()")
    op.execute("DROP FUNCTION IF EXISTS pvq_silme_reddi()")
    op.execute("ALTER TABLE portfoy_uyelik DROP CONSTRAINT IF EXISTS portfoy_uyelik_ay_basi")
    op.execute("ALTER TABLE portfoy_uyelik DROP CONSTRAINT IF EXISTS portfoy_uyelik_katilimci_dislama")
    op.execute("ALTER TABLE portfoy_uyelik DROP CONSTRAINT IF EXISTS portfoy_uyelik_santral_dislama")
    op.execute("ALTER TABLE portfoy_uyelik DROP COLUMN IF EXISTS katilimci_kodu")
    op.execute("ALTER TABLE portfoy_uyelik DROP COLUMN IF EXISTS uzlastirma_turu")
    op.execute("UPDATE portfoy_uyelik SET kaynak = 'belge' WHERE kaynak = 'devir'")
    op.execute("ALTER TABLE portfoy_uyelik DROP CONSTRAINT IF EXISTS portfoy_uyelik_kaynak_check")
    op.execute("ALTER TABLE portfoy_uyelik ADD CONSTRAINT portfoy_uyelik_kaynak_check CHECK (kaynak IN ('beyan','belge','paylasim'))")
    op.execute("ALTER TABLE tenants DROP COLUMN IF EXISTS fem_sorumlu_kaynagi")
    # kapanış/risk satırları yedeğe alındı → siliniyor ki eski CHECK geçerli (VALID) olsun; yeniden upgrade geri yükler
    op.execute("DELETE FROM portfoy_sonuc WHERE tur IN ('kapanis','risk')")
    op.execute("ALTER TABLE portfoy_sonuc DROP COLUMN IF EXISTS neden")
    op.execute("ALTER TABLE portfoy_sonuc DROP COLUMN IF EXISTS onceki_id")
    op.execute("ALTER TABLE portfoy_sonuc DROP COLUMN IF EXISTS revizyon_no")
    op.execute("ALTER TABLE portfoy_sonuc DROP CONSTRAINT IF EXISTS portfoy_sonuc_tur_check")
    op.execute("ALTER TABLE portfoy_sonuc ADD CONSTRAINT portfoy_sonuc_tur_check CHECK (tur IN ('tahmin','sapma','dsg','finans','revizyon'))")
