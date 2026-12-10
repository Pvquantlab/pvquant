-- PVQuant OPS — salt-okunur izleme rolü (F1). DB sahibi (pvquant) çalıştırır; yeniden çalıştırılabilir (idempotent).
-- Yalnız SELECT, yalnız izleme tabloları; LOGIN yerel soket üzerinden (db konteyneri içi, parola yok); BYPASSRLS YOK.
-- RLS'li mod_c_aktivasyon için ops'a `USING (true)` SELECT politikası (pg_policies sayısı +3 → d4/D5 beklentisi ≥ 53).
DO $$ BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'pvq_ops') THEN
    CREATE ROLE pvq_ops LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOBYPASSRLS CONNECTION LIMIT 2;
  END IF;
END $$;
ALTER ROLE pvq_ops SET default_transaction_read_only = on;
ALTER ROLE pvq_ops SET statement_timeout = '60s';
GRANT CONNECT ON DATABASE pvquant TO pvq_ops;
GRANT USAGE ON SCHEMA public TO pvq_ops;
GRANT SELECT ON alembic_version, forecast_runs, jobs_log, mod_c_aktivasyon, ml_models, sistem_nabiz TO pvq_ops;
DO $$ BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_policies WHERE tablename = 'mod_c_aktivasyon' AND policyname = 'p_mod_c_aktivasyon_ops') THEN
    CREATE POLICY p_mod_c_aktivasyon_ops ON mod_c_aktivasyon FOR SELECT TO pvq_ops USING (true);
  END IF;
  -- 09.12 kurulum bulgusu: forecast_runs ve ml_models de FORCE RLS (kiracı politikası) → pvq_ops aksi hâlde 0 satır görür (yanlış FAIL)
  IF NOT EXISTS (SELECT 1 FROM pg_policies WHERE tablename = 'forecast_runs' AND policyname = 'p_forecast_runs_ops') THEN
    CREATE POLICY p_forecast_runs_ops ON forecast_runs FOR SELECT TO pvq_ops USING (true);
  END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_policies WHERE tablename = 'ml_models' AND policyname = 'p_ml_models_ops') THEN
    CREATE POLICY p_ml_models_ops ON ml_models FOR SELECT TO pvq_ops USING (true);
  END IF;
END $$;
-- Doğrulama (salt-okunur): \du pvq_ops ; SELECT rolbypassrls FROM pg_roles WHERE rolname='pvq_ops'  → false
