-- PVQuant OPS gölge/30 g kanıt takibi (SALT-OKUNUR). Değişkenler: :golge_santral (uuid), :baslangic (bugünkü 01:50 UTC).
-- Geçerli gün = aynı UTC gününde A, B ve C gölge satırı; A/B gün = A ve B. Çıktı `sql.<ad>=<deger>`.
START TRANSACTION READ ONLY;
SET LOCAL app.tenant_id = '00000000-0000-0000-0000-000000000000';
SET LOCAL statement_timeout = '60s';
WITH g AS (
  SELECT (run_at AT TIME ZONE 'UTC')::date AS gun, mode FROM forecast_runs
  WHERE etiket = 'golge' AND plant_id = :'golge_santral'::uuid
), gunler AS (
  SELECT gun, bool_or(mode='A') a, bool_or(mode='B') b, bool_or(mode='C') c FROM g GROUP BY gun
)
SELECT 'sql.gun_toplam=' || count(*) || E'\nsql.gun_ab=' || count(*) FILTER (WHERE a AND b) || E'\nsql.gun_gecerli=' || count(*) FILTER (WHERE a AND b AND c)
  || E'\nsql.golge_ilk=' || coalesce(min(gun)::text, '') || E'\nsql.golge_son=' || coalesce(max(gun)::text, '') FROM gunler;
SELECT 'sql.bugun_ab=' || count(DISTINCT mode) FROM forecast_runs WHERE etiket = 'golge' AND plant_id = :'golge_santral'::uuid AND run_at > :'baslangic'::timestamptz AND mode IN ('A','B');
SELECT 'sql.bugun_c=' || count(*) FROM forecast_runs WHERE etiket = 'golge' AND plant_id = :'golge_santral'::uuid AND run_at > :'baslangic'::timestamptz AND mode = 'C';
SELECT 'sql.c_sebepler=' || coalesce(string_agg(DISTINCT sonuc_json->>'golge_c', ','), '') FROM jobs_log WHERE job = 'golge_tahmin' AND started > now() - interval '7 days' AND sonuc_json ? 'golge_c';
SELECT 'sql.golge_job_7g=' || count(*) FROM jobs_log WHERE job = 'golge_tahmin' AND started > now() - interval '7 days';
SELECT 'sql.musteri_c_toplam=' || count(*) FILTER (WHERE mode = 'C' AND coalesce(etiket,'') <> 'golge') FROM forecast_runs;
SELECT 'sql.aktivasyon=' || count(*) FROM mod_c_aktivasyon;
ROLLBACK;
