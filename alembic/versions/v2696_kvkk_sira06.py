"""v2696 — Sıra 06 KVKK arka ucu (01.01.2027): aydınlatma onay kaydı + anonimleştirmede kişisel veri maskeleme işlevi.

İki parça, tek göç; mevcut hiçbir tablonun sütunu, kısıtı ya da politikası değişmez.

1. `kvkk_onay` — aydınlatma metni «bilgilendirildim» kaydı (AÇIK RIZA DEĞİLDİR). YALNIZ EKLEME: uygulama rollerinde (pvq_app, pvq_api)
   UPDATE / DELETE / TRUNCATE yok. RLS + FORCE (kiracı = app.tenant_id). Kullanıcı × metin türü × sürüm başına tek satır (yinelenen onay
   yeni satır açmaz). Sütunlar: kullanıcı, metin sürümü, metnin SHA-256 özeti, zaman, IP.

2. `kvkk_kisi_maskele(kullanıcı, eski e-posta, kiracı = NULL)` — SECURITY DEFINER (v2602 `denetim_izi_temizle` kalıbı). Uygulama rolleri
   `denetim_izi` ve `kvkk_onay` üzerinde UPDATE yapamaz; anonimleştirmenin bu iki tablodaki TEK izinli yolu budur:
     - `denetim_izi`: kullanıcının aktör olduğu satırlar ile aktörsüz müşteri satırlarında (başarısız giriş) `aktor_eposta` ve `ip`
       boşaltılır; `ayrinti` alanında adresin geçtiği her yer «<anonim>» olur (büyük/küçük harf duyarsız, adres sınırında). Satırın
       kendisi (zaman, kapsam, eylem, nesne, aktor_id, tenant_id) KORUNUR; satır silinmez.
     - `kvkk_onay`: kullanıcının onay satırlarında yalnız `ip` boşaltılır (sürüm, özet, zaman kalır).
   KAPSAM (02.01.2027, denetim bulgusu O1): `kiracı` DOLU ise `denetim_izi` güncellemelerinin ÜÇÜ de (aktör satırları, aktörsüz giriş
   denemeleri, `ayrinti`) `tenant_id = kiracı` ile sınırlıdır — müşteri ucu (kiracı yöneticisi) yalnız KENDİ kiracısının izine yazdırır;
   başka kiracının izi ve kiracısız satırlar değişmez. `kiracı` NULL ise platform çapı davranış: aktör satırları, adresle eşleşen aktörsüz
   müşteri satırları ve kiracıya bağlı HER satırın `ayrinti` alanı (kiracısız platform satırları — personel işlemleri — yine dışarıda).
   NULL'ı yalnız platform ucu (sahip + yeniden doğrulama) geçirir.
   İç kapı: işlev yalnız `users` satırı zaten maskeli adresi (`silindi-<id>@anonim.invalid`) taşıyan kullanıcı için çalışır — uygulama
   kodu yanlış kimlik verse bile etkin bir kullanıcının izi maskelenemez; `kiracı` verildiyse kullanıcının o kiracıda olması da şarttır.
   Yürütme yetkisi yalnız pvq_api (PUBLIC'ten geri alınır).

Geri dönüş: downgrade işlevi ve `kvkk_onay` tablosunu düşürür (onay kayıtları silinir; maskelenmiş izler geri GELMEZ — tasarım gereği).

Revision ID: v2696_kvkk_sira06
Revises: v2695_p6_portfoy_aday
"""
from alembic import op

revision = "v2696_kvkk_sira06"
down_revision = "v2695_p6_portfoy_aday"
branch_labels = None
depends_on = None

KIRACI = "current_setting('app.tenant_id', true)::uuid"
ROLLER = ("pvq_app", "pvq_api")

IMZA = "kvkk_kisi_maskele(uuid, text, uuid)"

MASKELE = r"""
CREATE OR REPLACE FUNCTION kvkk_kisi_maskele(p_kullanici uuid, p_eposta text, p_kiraci uuid DEFAULT NULL) RETURNS integer
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public AS $$
DECLARE
  n integer := 0;
  m integer;
  e text := lower(btrim(coalesce(p_eposta, '')));
  desen text;
BEGIN
  IF p_kullanici IS NULL THEN RETURN 0; END IF;
  IF NOT EXISTS (SELECT 1 FROM users WHERE id = p_kullanici AND email = 'silindi-' || p_kullanici::text || '@anonim.invalid') THEN
    RAISE EXCEPTION 'kvkk_kisi_maskele: kullanici anonimlestirilmemis' USING ERRCODE = '42501';
  END IF;
  IF p_kiraci IS NOT NULL AND NOT EXISTS (SELECT 1 FROM users WHERE id = p_kullanici AND tenant_id = p_kiraci) THEN
    RAISE EXCEPTION 'kvkk_kisi_maskele: kullanici bu kiracida degil' USING ERRCODE = '42501';
  END IF;
  -- p_kiraci DOLU: uc guncelleme de yalniz o kiracinin satirlarinda (O1). p_kiraci NULL: platform capi.
  UPDATE denetim_izi SET aktor_eposta = NULL, ip = NULL
   WHERE (aktor_id = p_kullanici OR (e <> '' AND aktor_id IS NULL AND kapsam = 'musteri' AND lower(aktor_eposta) = e))
     AND (p_kiraci IS NULL OR tenant_id = p_kiraci)
     AND (aktor_eposta IS NOT NULL OR ip IS NOT NULL);
  GET DIAGNOSTICS m = ROW_COUNT;
  n := n + m;
  IF position('@' in e) > 1 THEN
    desen := '(?<![a-z0-9._%+-])' || regexp_replace(e, '([.^$*+?()\[\]{}|\\-])', '\\\1', 'g') || '(?![a-z0-9._%+@-])';
    UPDATE denetim_izi SET ayrinti = regexp_replace(ayrinti::text, desen, '<anonim>', 'gi')::jsonb
     WHERE tenant_id IS NOT NULL AND (p_kiraci IS NULL OR tenant_id = p_kiraci) AND position(e in lower(ayrinti::text)) > 0;
    GET DIAGNOSTICS m = ROW_COUNT;
    n := n + m;
  END IF;
  UPDATE kvkk_onay SET ip = NULL WHERE user_id = p_kullanici AND ip IS NOT NULL;
  RETURN n;
END $$
"""


def upgrade() -> None:
    op.execute("""
CREATE TABLE IF NOT EXISTS kvkk_onay (
  id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id     uuid NOT NULL REFERENCES tenants(id),
  user_id       uuid NOT NULL REFERENCES users(id),
  metin_turu    text NOT NULL DEFAULT 'aydinlatma' CHECK (metin_turu IN ('aydinlatma')),
  metin_surumu  text NOT NULL CHECK (length(metin_surumu) BETWEEN 1 AND 64),
  metin_sha256  text NOT NULL CHECK (metin_sha256 ~ '^[0-9a-f]{64}$'),
  zaman         timestamptz NOT NULL DEFAULT now(),
  ip            text,
  CONSTRAINT kvkk_onay_tek UNIQUE (user_id, metin_turu, metin_surumu)
)""")
    op.execute("CREATE INDEX IF NOT EXISTS ix_kvkk_onay_kiraci ON kvkk_onay(tenant_id, zaman DESC)")
    op.execute("ALTER TABLE kvkk_onay ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE kvkk_onay FORCE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS kvkk_onay_kiraci ON kvkk_onay")
    op.execute(f"CREATE POLICY kvkk_onay_kiraci ON kvkk_onay USING (tenant_id = {KIRACI}) WITH CHECK (tenant_id = {KIRACI})")
    for rol in ROLLER:   # v2488 varsayılan GRANT pvq_api'ye tam DML verir: yalnız ekleme için açıkça geri alınır
        op.execute(f"REVOKE ALL ON kvkk_onay FROM {rol}")
        op.execute(f"GRANT SELECT, INSERT ON kvkk_onay TO {rol}")
    op.execute(MASKELE)
    op.execute(f"REVOKE ALL ON FUNCTION {IMZA} FROM PUBLIC")
    op.execute(f"GRANT EXECUTE ON FUNCTION {IMZA} TO pvq_api")


def downgrade() -> None:
    op.execute(f"DROP FUNCTION IF EXISTS {IMZA}")
    # 02.01.2027 (O1) öncesi bu göçü iki bağımsız değişkenli işlevle uygulamış GELİŞTİRME veritabanları için (canlıda hiç koşmadı):
    op.execute("DROP FUNCTION IF EXISTS kvkk_kisi_maskele(uuid, text)")
    op.execute("DROP TABLE IF EXISTS kvkk_onay")
