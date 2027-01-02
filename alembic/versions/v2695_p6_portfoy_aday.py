"""P6 V2 (22.12.2026) — ADAY göç: portföy/toplayıcı paketi 6.1–6.10 tabloları. YALNIZ EKLEME; mevcut hiçbir tablo, sütun, kısıt, politika değişmez.

Bu dosya BİLİNÇLİ olarak `alembic/versions/` dışında durur: varsayılan `alembic upgrade head` (canlı dağıtım dâhil) bu göçü GÖRMEZ, ana zincirin başı
`v2694_santral_kunye_devreye_alma` kalır. Aday yalnız `alembic -c alembic_p6_aday.ini upgrade head` ile, sentetik test veritabanında uygulanır.
Ana zincire alma kararı verilirse dosya `alembic/versions/` altına taşınır; içerik aynı kalır (down_revision zaten ana zincirin başıdır).

Tablolar (hepsi RLS + FORCE; uygulama rolü `pvq_app`; DELETE yetkisi yok):
  p6_erisim_izni      6.8  toplayıcı ↔ santral sahibi erişim izni (iki tarafın da gördüğü tek satır; geçişler tetikleyiciyle sınırlı)
  p6_erisim_denetim   6.8  yalnız ekleme denetim izi (karar + her okuma/indirme/önbellek/teslim denetimi; içerik yok)
  p6_aktarim          6.5  toplu santral/üyelik aktarımı (önizleme → onay; dosya özeti; ham dosya saklanmaz)
  p6_program_kaydi    6.2  portföy KGÜP/EAK çalışma kaydı ve bildirilen program sürümleri (yalnız ekleme)
  p6_belge            6.9  uzlaştırma belgesi sürümleri (yalnız ekleme; ayrıştırılmış satırlar + bilinmeyen kalemler)
  p6_uye_belgesi      6.4  üyeye ayrılmış dağılım belgesi (üye kuruluş YALNIZ kendi yayımlanmış belgesini görür)
  p6_bildirim_ayar    6.6  tarihli bildirim ayarları (son saatler, öteleme, eşik)
  p6_bildirim         6.6  portföy bildirimi (tekilleme anahtarı, ilk/son görülme, kanıtlı düzelme)
  p6_webhook_abonelik 6.7  açık portföy aboneliği (mevcut `webhooks` kaydına bağlı; eski abonelikler portföy olayı almaz)
  p6_webhook_teslim   6.7  teslim kuyruğu ve kaydı (asgari gövde; sır yok)
"""
from alembic import op

revision = "v2695_p6_portfoy_aday"
down_revision = "v2694_santral_kunye_devreye_alma"
branch_labels = None
depends_on = None

TABLOLAR = ("p6_webhook_teslim", "p6_webhook_abonelik", "p6_bildirim", "p6_bildirim_ayar", "p6_uye_belgesi", "p6_belge", "p6_program_kaydi",
            "p6_aktarim", "p6_erisim_denetim", "p6_erisim_izni")
KIRACI = "current_setting('app.tenant_id', true)::uuid"


def _rls(tablo: str, yetki: str, kosul: str | None = None, yazma: str | None = None) -> None:
    op.execute(f"ALTER TABLE {tablo} ENABLE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE {tablo} FORCE ROW LEVEL SECURITY")
    op.execute(f"DROP POLICY IF EXISTS {tablo}_kiraci ON {tablo}")
    op.execute(f"CREATE POLICY {tablo}_kiraci ON {tablo} USING ({kosul or f'tenant_id = {KIRACI}'}) WITH CHECK ({yazma or f'tenant_id = {KIRACI}'})")
    op.execute(f"GRANT {yetki} ON {tablo} TO pvq_app")


def _yalniz_ekleme(tablo: str) -> None:
    op.execute(f"DROP TRIGGER IF EXISTS {tablo}_degismez ON {tablo}")
    op.execute(f"CREATE TRIGGER {tablo}_degismez BEFORE UPDATE OR DELETE ON {tablo} FOR EACH ROW EXECUTE FUNCTION pvq_p6_degismez()")


def upgrade() -> None:
    op.execute("""
    CREATE OR REPLACE FUNCTION pvq_p6_degismez() RETURNS trigger AS $$
    BEGIN
      IF current_setting('app.arsiv_bakim', true) = '1' OR (SELECT rolsuper FROM pg_roles WHERE rolname = current_user) THEN
        IF TG_OP = 'DELETE' THEN RETURN OLD; ELSE RETURN NEW; END IF;
      END IF;
      RAISE EXCEPTION 'kayıt yalnız eklenir; değiştirilemez ve silinemez (%)', TG_TABLE_NAME USING ERRCODE = 'check_violation';
    END $$ LANGUAGE plpgsql""")
    op.execute("""
    CREATE OR REPLACE FUNCTION pvq_p6_silme_reddi() RETURNS trigger AS $$
    BEGIN
      IF current_setting('app.arsiv_bakim', true) = '1' OR (SELECT rolsuper FROM pg_roles WHERE rolname = current_user) THEN RETURN OLD; END IF;
      RAISE EXCEPTION 'kayıt silinmez; durumla kapatılır (%)', TG_TABLE_NAME USING ERRCODE = 'check_violation';
    END $$ LANGUAGE plpgsql""")

    # ------------------------------------------------------------------ 6.8 erişim izni
    op.execute("""
    CREATE TABLE IF NOT EXISTS p6_erisim_izni (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
      tenant_id uuid NOT NULL,                                  -- talep eden (hedef) kuruluş: toplayıcı / DSG yöneticisi
      kaynak_tenant_id uuid,                                    -- veri sahibi kuruluş; çözülemediyse NULL (kimse onaylayamaz)
      hedef_portfoy_id uuid NOT NULL REFERENCES portfoy(id),
      hedef_plant_id uuid REFERENCES plants(id),                -- talep edenin kendi kuruluşundaki santral kaydı (üyeliğin bağlı olduğu)
      kaynak_plant_id uuid,                                     -- sahibin santrali; ONAY anında sahip bağlar (FK yok: başka kuruluşun satırı)
      kaynak_iletisim_maske text NOT NULL,                      -- talepte yazılan e-postanın maskeli hâli (a***@alan); tam adres saklanmaz
      hedef_kurulus_adi text NOT NULL,                          -- talep edenin kendi kuruluş adı (sahip onay ekranında görür)
      hedef_portfoy_adi text NOT NULL,
      veri_bas date,                                            -- okunabilecek en eski veri günü; sahip ONAYDA seçer (varsayılan: iznin başlangıcı)
      santral_tanimi text NOT NULL,
      amac text NOT NULL,
      alanlar text[] NOT NULL,
      gecerli_bas date NOT NULL,
      gecerli_bit date NOT NULL,                                -- hariç sınır; süresiz izin yok
      durum text NOT NULL DEFAULT 'bekliyor' CHECK (durum IN ('bekliyor','onaylandi','reddedildi','geri_cekildi','iptal')),
      kurum_kaydi text NOT NULL DEFAULT 'gorulmedi' CHECK (kurum_kaydi IN ('gorulmedi','beyan_edildi','belge_goruldu')),
      kurum_kaydi_notu text,
      talep_eden_id uuid NOT NULL,
      talep_zamani timestamptz NOT NULL DEFAULT now(),
      karar_veren_id uuid,
      karar_zamani timestamptz,
      karar_notu text,
      kapatan_id uuid,
      kapanma_zamani timestamptz,
      surum integer NOT NULL DEFAULT 1,
      CHECK (gecerli_bit > gecerli_bas),
      CHECK (cardinality(alanlar) >= 1 AND alanlar <@ ARRAY['olcum','tahmin','kunye']::text[]),
      CHECK (kaynak_tenant_id IS NULL OR kaynak_tenant_id <> tenant_id),
      CHECK (char_length(amac) BETWEEN 5 AND 300 AND char_length(santral_tanimi) BETWEEN 1 AND 200))""")
    op.execute("CREATE INDEX IF NOT EXISTS p6_erisim_izni_hedef ON p6_erisim_izni (tenant_id, hedef_portfoy_id, durum)")
    op.execute("CREATE INDEX IF NOT EXISTS p6_erisim_izni_kaynak ON p6_erisim_izni (kaynak_tenant_id, durum)")
    op.execute("""CREATE UNIQUE INDEX IF NOT EXISTS p6_erisim_izni_tek_acik ON p6_erisim_izni (tenant_id, hedef_portfoy_id, hedef_plant_id)
                  WHERE durum IN ('bekliyor','onaylandi') AND hedef_plant_id IS NOT NULL""")
    op.execute("""
    CREATE OR REPLACE FUNCTION pvq_p6_erisim_insert() RETURNS trigger AS $$
    DECLARE kullanici TEXT := current_setting('app.user_id', true);
    BEGIN
      IF kullanici IS NULL OR kullanici = '' THEN RAISE EXCEPTION 'talep için oturum kimliği (app.user_id) gerekli' USING ERRCODE = 'check_violation'; END IF;
      NEW.talep_eden_id := kullanici::uuid; NEW.talep_zamani := now();
      NEW.durum := 'bekliyor'; NEW.kurum_kaydi := 'gorulmedi'; NEW.kurum_kaydi_notu := NULL; NEW.kaynak_plant_id := NULL; NEW.veri_bas := NULL;
      NEW.karar_veren_id := NULL; NEW.karar_zamani := NULL; NEW.karar_notu := NULL; NEW.kapatan_id := NULL; NEW.kapanma_zamani := NULL; NEW.surum := 1;
      RETURN NEW;
    END $$ LANGUAGE plpgsql""")
    op.execute("""
    CREATE OR REPLACE FUNCTION pvq_p6_erisim_update() RETURNS trigger AS $$
    DECLARE kullanici TEXT := current_setting('app.user_id', true);
            kiraci TEXT := current_setting('app.tenant_id', true);
            kaynak_mi BOOLEAN; hedef_mi BOOLEAN;
    BEGIN
      IF current_setting('app.arsiv_bakim', true) = '1' THEN RETURN NEW; END IF;
      IF kullanici IS NULL OR kullanici = '' OR kiraci IS NULL OR kiraci = '' THEN
        RAISE EXCEPTION 'izin değişikliği için oturum kimliği gerekli' USING ERRCODE = 'check_violation';
      END IF;
      kaynak_mi := OLD.kaynak_tenant_id IS NOT NULL AND OLD.kaynak_tenant_id::text = kiraci;
      hedef_mi := OLD.tenant_id::text = kiraci;
      IF NEW.id IS DISTINCT FROM OLD.id OR NEW.tenant_id IS DISTINCT FROM OLD.tenant_id OR NEW.kaynak_tenant_id IS DISTINCT FROM OLD.kaynak_tenant_id
         OR NEW.hedef_portfoy_id IS DISTINCT FROM OLD.hedef_portfoy_id OR NEW.hedef_plant_id IS DISTINCT FROM OLD.hedef_plant_id
         OR NEW.kaynak_iletisim_maske IS DISTINCT FROM OLD.kaynak_iletisim_maske OR NEW.santral_tanimi IS DISTINCT FROM OLD.santral_tanimi
         OR NEW.hedef_kurulus_adi IS DISTINCT FROM OLD.hedef_kurulus_adi OR NEW.hedef_portfoy_adi IS DISTINCT FROM OLD.hedef_portfoy_adi
         OR NEW.amac IS DISTINCT FROM OLD.amac OR NEW.gecerli_bas IS DISTINCT FROM OLD.gecerli_bas
         OR NEW.talep_eden_id IS DISTINCT FROM OLD.talep_eden_id OR NEW.talep_zamani IS DISTINCT FROM OLD.talep_zamani THEN
        RAISE EXCEPTION 'iznin kimliği, tarafları, amacı ve başlangıcı değiştirilemez; yeni talep açın' USING ERRCODE = 'check_violation';
      END IF;
      IF NOT (NEW.alanlar <@ OLD.alanlar) OR NEW.gecerli_bit > OLD.gecerli_bit THEN
        RAISE EXCEPTION 'izin yalnız daraltılabilir (alan çıkarma, süre kısaltma); genişletme için yeni talep açın' USING ERRCODE = 'check_violation';
      END IF;
      IF (NEW.alanlar IS DISTINCT FROM OLD.alanlar OR NEW.gecerli_bit IS DISTINCT FROM OLD.gecerli_bit) THEN
        IF NOT kaynak_mi THEN RAISE EXCEPTION 'kapsamı yalnız veri sahibi kuruluş daraltır' USING ERRCODE = 'insufficient_privilege'; END IF;
        IF OLD.durum NOT IN ('bekliyor','onaylandi') THEN RAISE EXCEPTION 'kapanmış izin değiştirilemez' USING ERRCODE = 'check_violation'; END IF;
      END IF;
      IF NEW.kurum_kaydi IS DISTINCT FROM OLD.kurum_kaydi OR NEW.kurum_kaydi_notu IS DISTINCT FROM OLD.kurum_kaydi_notu THEN
        IF NOT hedef_mi AND NOT kaynak_mi THEN RAISE EXCEPTION 'kurum kaydı beyanını yalnız taraflar değiştirir' USING ERRCODE = 'insufficient_privilege'; END IF;
      END IF;
      IF NEW.durum IS DISTINCT FROM OLD.durum THEN
        IF OLD.durum = 'bekliyor' AND NEW.durum IN ('onaylandi','reddedildi') THEN
          IF NOT kaynak_mi THEN RAISE EXCEPTION 'talebi yalnız veri sahibi kuruluş karara bağlar' USING ERRCODE = 'insufficient_privilege'; END IF;
          IF NEW.durum = 'onaylandi' THEN
            IF NEW.kaynak_plant_id IS NULL OR NOT EXISTS (SELECT 1 FROM plants p WHERE p.id = NEW.kaynak_plant_id AND p.tenant_id = OLD.kaynak_tenant_id) THEN
              RAISE EXCEPTION 'onay için veri sahibinin kendi santrali seçilmeli' USING ERRCODE = 'check_violation';
            END IF;
          END IF;
          IF NEW.durum = 'onaylandi' AND NEW.veri_bas IS NULL THEN NEW.veri_bas := OLD.gecerli_bas; END IF;
          NEW.karar_veren_id := kullanici::uuid; NEW.karar_zamani := now();
        ELSIF OLD.durum = 'bekliyor' AND NEW.durum = 'geri_cekildi' THEN
          IF NOT hedef_mi THEN RAISE EXCEPTION 'talebi yalnız talep eden kuruluş geri çeker' USING ERRCODE = 'insufficient_privilege'; END IF;
          NEW.kapatan_id := kullanici::uuid; NEW.kapanma_zamani := now();
        ELSIF OLD.durum = 'onaylandi' AND NEW.durum = 'iptal' THEN
          IF NOT hedef_mi AND NOT kaynak_mi THEN RAISE EXCEPTION 'izni yalnız taraflar iptal eder' USING ERRCODE = 'insufficient_privilege'; END IF;
          NEW.kapatan_id := kullanici::uuid; NEW.kapanma_zamani := now();
        ELSE
          RAISE EXCEPTION 'geçersiz durum geçişi (% → %)', OLD.durum, NEW.durum USING ERRCODE = 'check_violation';
        END IF;
      ELSE
        IF NEW.kaynak_plant_id IS DISTINCT FROM OLD.kaynak_plant_id OR NEW.veri_bas IS DISTINCT FROM OLD.veri_bas OR NEW.karar_veren_id IS DISTINCT FROM OLD.karar_veren_id
           OR NEW.karar_zamani IS DISTINCT FROM OLD.karar_zamani OR NEW.kapatan_id IS DISTINCT FROM OLD.kapatan_id
           OR NEW.kapanma_zamani IS DISTINCT FROM OLD.kapanma_zamani THEN
          RAISE EXCEPTION 'karar alanları yalnız durum geçişiyle yazılır' USING ERRCODE = 'check_violation';
        END IF;
      END IF;
      NEW.surum := OLD.surum + 1;
      RETURN NEW;
    END $$ LANGUAGE plpgsql""")
    op.execute("DROP TRIGGER IF EXISTS p6_erisim_izni_ins ON p6_erisim_izni")
    op.execute("CREATE TRIGGER p6_erisim_izni_ins BEFORE INSERT ON p6_erisim_izni FOR EACH ROW EXECUTE FUNCTION pvq_p6_erisim_insert()")
    op.execute("DROP TRIGGER IF EXISTS p6_erisim_izni_upd ON p6_erisim_izni")
    op.execute("CREATE TRIGGER p6_erisim_izni_upd BEFORE UPDATE ON p6_erisim_izni FOR EACH ROW EXECUTE FUNCTION pvq_p6_erisim_update()")
    op.execute("DROP TRIGGER IF EXISTS p6_erisim_izni_silme ON p6_erisim_izni")
    op.execute("CREATE TRIGGER p6_erisim_izni_silme BEFORE DELETE ON p6_erisim_izni FOR EACH ROW EXECUTE FUNCTION pvq_p6_silme_reddi()")
    # iki taraf da satırı görür; YAZMA: ekleme yalnız talep eden kuruluş adına (WITH CHECK), güncelleme tetikleyiciyle taraf ve geçişe bağlı
    _rls("p6_erisim_izni", "SELECT, INSERT, UPDATE",
         kosul=f"tenant_id = {KIRACI} OR kaynak_tenant_id = {KIRACI}", yazma=f"tenant_id = {KIRACI} OR kaynak_tenant_id = {KIRACI}")
    op.execute("DROP POLICY IF EXISTS p6_erisim_izni_ekleme ON p6_erisim_izni")
    op.execute(f"CREATE POLICY p6_erisim_izni_ekleme ON p6_erisim_izni AS RESTRICTIVE FOR INSERT WITH CHECK (tenant_id = {KIRACI})")

    op.execute("""
    CREATE TABLE IF NOT EXISTS p6_erisim_denetim (
      id bigserial PRIMARY KEY,
      tenant_id uuid NOT NULL,                                  -- kaydı yazan bağlamın kuruluşu
      izin_id uuid REFERENCES p6_erisim_izni(id),
      kaynak_tenant_id uuid,
      hedef_tenant_id uuid,
      aktor_id text,
      aktor_rol text,
      eylem text NOT NULL,
      alan text,
      sonuc text NOT NULL CHECK (sonuc IN ('izin','ret')),
      neden text,
      zaman timestamptz NOT NULL DEFAULT now())""")
    op.execute("CREATE INDEX IF NOT EXISTS p6_erisim_denetim_izin ON p6_erisim_denetim (izin_id, zaman DESC)")
    op.execute("CREATE INDEX IF NOT EXISTS p6_erisim_denetim_kaynak ON p6_erisim_denetim (kaynak_tenant_id, zaman DESC)")
    op.execute("CREATE INDEX IF NOT EXISTS p6_erisim_denetim_hedef ON p6_erisim_denetim (hedef_tenant_id, zaman DESC)")
    _rls("p6_erisim_denetim", "SELECT, INSERT",
         kosul=f"tenant_id = {KIRACI} OR kaynak_tenant_id = {KIRACI} OR hedef_tenant_id = {KIRACI}", yazma=f"tenant_id = {KIRACI}")
    op.execute("GRANT USAGE, SELECT ON SEQUENCE p6_erisim_denetim_id_seq TO pvq_app")
    _yalniz_ekleme("p6_erisim_denetim")

    # ------------------------------------------------------------------ 6.5 toplu aktarım
    op.execute("""
    CREATE TABLE IF NOT EXISTS p6_aktarim (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
      tenant_id uuid NOT NULL,
      portfoy_id uuid NOT NULL REFERENCES portfoy(id),
      dosya_sha256 text NOT NULL,
      dosya_adi text,
      satir_sayisi integer NOT NULL,
      hata_sayisi integer NOT NULL DEFAULT 0,
      kapsam_ozeti text NOT NULL,                               -- portföy + eşleme + veri sürümü özeti; onayda yeniden hesaplanıp karşılaştırılır
      onizleme_json jsonb NOT NULL,
      sonuc_json jsonb,
      durum text NOT NULL DEFAULT 'onizleme' CHECK (durum IN ('onizleme','onaylandi','gecersiz')),
      olusturan_id uuid NOT NULL,
      olusturma_zamani timestamptz NOT NULL DEFAULT now(),
      onaylayan_id uuid,
      onay_zamani timestamptz)""")
    op.execute("CREATE INDEX IF NOT EXISTS p6_aktarim_portfoy ON p6_aktarim (tenant_id, portfoy_id, olusturma_zamani DESC)")
    op.execute("CREATE UNIQUE INDEX IF NOT EXISTS p6_aktarim_tek_onay ON p6_aktarim (tenant_id, portfoy_id, dosya_sha256) WHERE durum = 'onaylandi'")
    _rls("p6_aktarim", "SELECT, INSERT, UPDATE")
    op.execute("DROP TRIGGER IF EXISTS p6_aktarim_silme ON p6_aktarim")
    op.execute("CREATE TRIGGER p6_aktarim_silme BEFORE DELETE ON p6_aktarim FOR EACH ROW EXECUTE FUNCTION pvq_p6_silme_reddi()")

    # ------------------------------------------------------------------ 6.2 program kayıtları
    op.execute("""
    CREATE TABLE IF NOT EXISTS p6_program_kaydi (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
      tenant_id uuid NOT NULL,
      portfoy_id uuid NOT NULL REFERENCES portfoy(id),
      gun date NOT NULL,
      tur text NOT NULL CHECK (tur IN ('calisma','bildirilen','indirme')),   -- indirme: çalışma kaydından üretilen dosyanın indirilme izi (durum «indirildi»; kabul anlamı taşımaz)
      surum integer NOT NULL,
      durum text NOT NULL CHECK (durum IN ('tamam','kismi','engelli','onaylandi')),
      dosya_sha256 text,
      icerik_json jsonb NOT NULL,
      meta_json jsonb NOT NULL DEFAULT '{}'::jsonb,
      olusturan_id uuid,
      olusturma_zamani timestamptz NOT NULL DEFAULT now(),
      UNIQUE (tenant_id, portfoy_id, gun, tur, surum))""")
    op.execute("CREATE UNIQUE INDEX IF NOT EXISTS p6_program_kaydi_tek_dosya ON p6_program_kaydi (tenant_id, portfoy_id, gun, dosya_sha256) WHERE tur = 'bildirilen'")
    _rls("p6_program_kaydi", "SELECT, INSERT")
    _yalniz_ekleme("p6_program_kaydi")

    # ------------------------------------------------------------------ 6.9 uzlaştırma belgesi
    op.execute("""
    CREATE TABLE IF NOT EXISTS p6_belge (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
      tenant_id uuid NOT NULL,
      portfoy_id uuid NOT NULL REFERENCES portfoy(id),
      fatura_donemi text NOT NULL CHECK (fatura_donemi ~ '^[0-9]{4}-(0[1-9]|1[0-2])$'),
      versiyon_donemi text NOT NULL CHECK (versiyon_donemi ~ '^[0-9]{4}-(0[1-9]|1[0-2])$'),
      belge_turu text NOT NULL CHECK (belge_turu IN ('grup_toplami','uye_detayi','epys_uye_detayi','fatura_kalemi')),
      kaynak_turu text NOT NULL CHECK (kaynak_turu IN ('epys_disa_aktarim','kurum_bildirimi','elle_hazirlanan','diger')),
      revizyon text,
      surum integer NOT NULL,
      dosya_sha256 text NOT NULL,
      dosya_adi text,
      icerik_json jsonb NOT NULL,
      yukleyen_id uuid NOT NULL,
      yukleyen_rol text NOT NULL,
      yukleme_zamani timestamptz NOT NULL DEFAULT now(),
      CHECK (versiyon_donemi >= fatura_donemi),
      UNIQUE (tenant_id, portfoy_id, fatura_donemi, belge_turu, surum),
      UNIQUE (tenant_id, portfoy_id, fatura_donemi, belge_turu, dosya_sha256))""")
    _rls("p6_belge", "SELECT, INSERT")
    _yalniz_ekleme("p6_belge")

    # ------------------------------------------------------------------ 6.4 üye belgesi
    op.execute("""
    CREATE TABLE IF NOT EXISTS p6_uye_belgesi (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
      tenant_id uuid NOT NULL,                                  -- belgeyi üreten kuruluş (toplayıcı / DSG yöneticisi)
      portfoy_id uuid NOT NULL REFERENCES portfoy(id),
      uye_plant_id uuid NOT NULL REFERENCES plants(id),
      uye_tenant_id uuid,                                       -- üye başka kuruluşsa (onaylı erişim izninden); yoksa NULL
      donem text NOT NULL CHECK (donem ~ '^[0-9]{4}-(0[1-9]|1[0-2])$'),
      surum integer NOT NULL,
      durum text NOT NULL DEFAULT 'taslak' CHECK (durum IN ('taslak','yayimlandi','gecersiz')),
      etiket text NOT NULL,
      icerik_json jsonb NOT NULL,                               -- YALNIZ bu üyenin payı; diğer üyelerin hiçbir alanı ve grup toplamı yok
      icerik_sha256 text NOT NULL,
      olusturan_id uuid NOT NULL,
      olusturma_zamani timestamptz NOT NULL DEFAULT now(),
      yayimlayan_id uuid,
      yayim_zamani timestamptz,
      gecersiz_neden text,
      UNIQUE (tenant_id, portfoy_id, uye_plant_id, donem, surum))""")
    op.execute("CREATE INDEX IF NOT EXISTS p6_uye_belgesi_uye ON p6_uye_belgesi (uye_tenant_id, donem) WHERE uye_tenant_id IS NOT NULL")
    op.execute("""
    CREATE OR REPLACE FUNCTION pvq_p6_uye_belgesi_update() RETURNS trigger AS $$
    DECLARE kullanici TEXT := current_setting('app.user_id', true);
    BEGIN
      IF current_setting('app.arsiv_bakim', true) = '1' THEN RETURN NEW; END IF;
      IF OLD.tenant_id::text IS DISTINCT FROM current_setting('app.tenant_id', true) THEN
        RAISE EXCEPTION 'üye belgesini yalnız üreten kuruluş değiştirir' USING ERRCODE = 'insufficient_privilege';
      END IF;
      IF NEW.icerik_json IS DISTINCT FROM OLD.icerik_json OR NEW.icerik_sha256 IS DISTINCT FROM OLD.icerik_sha256 OR NEW.uye_plant_id IS DISTINCT FROM OLD.uye_plant_id
         OR NEW.uye_tenant_id IS DISTINCT FROM OLD.uye_tenant_id OR NEW.donem IS DISTINCT FROM OLD.donem OR NEW.surum IS DISTINCT FROM OLD.surum
         OR NEW.portfoy_id IS DISTINCT FROM OLD.portfoy_id OR NEW.tenant_id IS DISTINCT FROM OLD.tenant_id OR NEW.etiket IS DISTINCT FROM OLD.etiket
         OR NEW.olusturan_id IS DISTINCT FROM OLD.olusturan_id THEN
        RAISE EXCEPTION 'üye belgesinin içeriği değiştirilemez; yeni sürüm üretin' USING ERRCODE = 'check_violation';
      END IF;
      IF NEW.durum IS DISTINCT FROM OLD.durum THEN
        IF kullanici IS NULL OR kullanici = '' THEN RAISE EXCEPTION 'durum değişikliği için oturum kimliği gerekli' USING ERRCODE = 'check_violation'; END IF;
        IF OLD.durum = 'taslak' AND NEW.durum = 'yayimlandi' THEN
          IF OLD.olusturan_id::text = kullanici THEN RAISE EXCEPTION 'belgeyi üreten kişi yayımlayamaz; ikinci yönetici onayı gerekir' USING ERRCODE = 'insufficient_privilege'; END IF;
          NEW.yayimlayan_id := kullanici::uuid; NEW.yayim_zamani := now();
        ELSIF OLD.durum IN ('taslak','yayimlandi') AND NEW.durum = 'gecersiz' THEN
          IF NEW.gecersiz_neden IS NULL OR char_length(NEW.gecersiz_neden) < 5 THEN RAISE EXCEPTION 'geçersiz kılma nedeni yazılmalı' USING ERRCODE = 'check_violation'; END IF;
        ELSE
          RAISE EXCEPTION 'geçersiz durum geçişi (% → %)', OLD.durum, NEW.durum USING ERRCODE = 'check_violation';
        END IF;
      END IF;
      RETURN NEW;
    END $$ LANGUAGE plpgsql""")
    op.execute("DROP TRIGGER IF EXISTS p6_uye_belgesi_upd ON p6_uye_belgesi")
    op.execute("CREATE TRIGGER p6_uye_belgesi_upd BEFORE UPDATE ON p6_uye_belgesi FOR EACH ROW EXECUTE FUNCTION pvq_p6_uye_belgesi_update()")
    op.execute("DROP TRIGGER IF EXISTS p6_uye_belgesi_silme ON p6_uye_belgesi")
    op.execute("CREATE TRIGGER p6_uye_belgesi_silme BEFORE DELETE ON p6_uye_belgesi FOR EACH ROW EXECUTE FUNCTION pvq_p6_silme_reddi()")
    # üreten kuruluş hepsini; üye kuruluş YALNIZ kendi yayımlanmış/geçersiz kılınmış belgesini görür (taslak görünmez)
    _rls("p6_uye_belgesi", "SELECT, INSERT, UPDATE",
         kosul=f"tenant_id = {KIRACI} OR (uye_tenant_id = {KIRACI} AND durum IN ('yayimlandi','gecersiz'))", yazma=f"tenant_id = {KIRACI}")

    # ------------------------------------------------------------------ 6.6 bildirim
    op.execute("""
    CREATE TABLE IF NOT EXISTS p6_bildirim_ayar (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
      tenant_id uuid NOT NULL,
      portfoy_id uuid REFERENCES portfoy(id),
      ad text NOT NULL CHECK (ad IN ('kgup_son_saat','byt_son_saat','gun_ici_kapanis_dk','gop_oteleme_dk','fark_esigi_pct','bitis_uyari_gun','profil')),
      deger text NOT NULL,
      gecerli_bas date NOT NULL,
      kaynak text NOT NULL,
      olusturan_id uuid,
      olusturma_zamani timestamptz NOT NULL DEFAULT now())""")
    op.execute("CREATE INDEX IF NOT EXISTS p6_bildirim_ayar_ad ON p6_bildirim_ayar (tenant_id, ad, gecerli_bas DESC)")
    _rls("p6_bildirim_ayar", "SELECT, INSERT")
    _yalniz_ekleme("p6_bildirim_ayar")
    op.execute("""
    CREATE TABLE IF NOT EXISTS p6_bildirim (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
      tenant_id uuid NOT NULL,
      portfoy_id uuid NOT NULL REFERENCES portfoy(id),
      kural text NOT NULL,
      anahtar text NOT NULL,                                    -- tekilleme anahtarı: aynı olay yeniden taranınca yeni satır açılmaz
      durum text NOT NULL DEFAULT 'acik' CHECK (durum IN ('acik','duzeldi')),
      onem text NOT NULL DEFAULT 'uyari' CHECK (onem IN ('bilgi','uyari')),
      baslik text NOT NULL,
      kanit_json jsonb NOT NULL DEFAULT '{}'::jsonb,
      hedef_rol text NOT NULL DEFAULT 'admin',
      kamuya_aciklandi boolean,
      ilk_gorulme timestamptz NOT NULL DEFAULT now(),
      son_gorulme timestamptz NOT NULL DEFAULT now(),
      gorulme_sayisi integer NOT NULL DEFAULT 1,
      ileti_sayisi integer NOT NULL DEFAULT 0,
      duzelme_zamani timestamptz,
      duzelme_kaniti_json jsonb,
      UNIQUE (tenant_id, anahtar))""")
    op.execute("CREATE INDEX IF NOT EXISTS p6_bildirim_portfoy ON p6_bildirim (tenant_id, portfoy_id, durum, son_gorulme DESC)")
    _rls("p6_bildirim", "SELECT, INSERT, UPDATE")
    op.execute("DROP TRIGGER IF EXISTS p6_bildirim_silme ON p6_bildirim")
    op.execute("CREATE TRIGGER p6_bildirim_silme BEFORE DELETE ON p6_bildirim FOR EACH ROW EXECUTE FUNCTION pvq_p6_silme_reddi()")

    # ------------------------------------------------------------------ 6.7 webhook
    op.execute("""
    CREATE TABLE IF NOT EXISTS p6_webhook_abonelik (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
      tenant_id uuid NOT NULL,
      webhook_id uuid NOT NULL REFERENCES webhooks(id) ON DELETE CASCADE,
      portfoy_id uuid NOT NULL REFERENCES portfoy(id),
      olaylar text[] NOT NULL CHECK (cardinality(olaylar) >= 1 AND olaylar <@ ARRAY['portfoy.uyari','portfoy.sonuc']::text[]),
      aktif boolean NOT NULL DEFAULT true,
      olusturan_id uuid NOT NULL,
      olusturma_zamani timestamptz NOT NULL DEFAULT now(),
      kapanma_zamani timestamptz,
      UNIQUE (tenant_id, webhook_id, portfoy_id))""")
    _rls("p6_webhook_abonelik", "SELECT, INSERT, UPDATE")
    op.execute("""
    CREATE TABLE IF NOT EXISTS p6_webhook_teslim (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
      tenant_id uuid NOT NULL,
      abonelik_id uuid NOT NULL REFERENCES p6_webhook_abonelik(id) ON DELETE CASCADE,
      portfoy_id uuid NOT NULL,
      olay_kimligi text NOT NULL,
      olay_turu text NOT NULL CHECK (olay_turu IN ('portfoy.uyari','portfoy.sonuc')),
      govde_surumu integer NOT NULL DEFAULT 1,
      govde_json jsonb NOT NULL,                                -- asgari gövde: kimlik, tür, zaman, portföy kimliği, oturum gerektiren bağlantı
      dayanak_izinler uuid[] NOT NULL DEFAULT '{}'::uuid[],     -- olayın dayandığı erişim izinleri: teslimde HEPSİ yeniden denetlenir
      durum text NOT NULL DEFAULT 'kuyrukta' CHECK (durum IN ('kuyrukta','teslim_edildi','yeniden_denenecek','kalici_hata','yetki_sona_erdi','abonelik_kapali','tasiyici_kapali')),
      deneme integer NOT NULL DEFAULT 0,
      son_durum_kodu integer,
      sonraki_deneme timestamptz,
      olusturma_zamani timestamptz NOT NULL DEFAULT now(),
      son_deneme_zamani timestamptz,
      UNIQUE (tenant_id, abonelik_id, olay_kimligi))""")
    op.execute("CREATE INDEX IF NOT EXISTS p6_webhook_teslim_kuyruk ON p6_webhook_teslim (tenant_id, durum, sonraki_deneme)")
    _rls("p6_webhook_teslim", "SELECT, INSERT, UPDATE")


def downgrade() -> None:
    for t in TABLOLAR:
        op.execute(f"DROP TABLE IF EXISTS {t} CASCADE")
    for f in ("pvq_p6_uye_belgesi_update", "pvq_p6_erisim_update", "pvq_p6_erisim_insert", "pvq_p6_silme_reddi", "pvq_p6_degismez"):
        op.execute(f"DROP FUNCTION IF EXISTS {f}()")
