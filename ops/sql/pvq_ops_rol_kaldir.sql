-- PVQuant OPS — pvq_ops rolünü ve politikasını GERİ AL (F1 geri dönüşü). DB sahibi çalıştırır; idempotent.
DROP POLICY IF EXISTS p_mod_c_aktivasyon_ops ON mod_c_aktivasyon;
DROP POLICY IF EXISTS p_forecast_runs_ops ON forecast_runs;
DROP POLICY IF EXISTS p_ml_models_ops ON ml_models;
DO $$ BEGIN
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'pvq_ops') THEN
    REVOKE ALL ON alembic_version, forecast_runs, jobs_log, mod_c_aktivasyon, ml_models, sistem_nabiz FROM pvq_ops;
    REVOKE USAGE ON SCHEMA public FROM pvq_ops;
    REVOKE CONNECT ON DATABASE pvquant FROM pvq_ops;
    DROP ROLE pvq_ops;
  END IF;
END $$;
