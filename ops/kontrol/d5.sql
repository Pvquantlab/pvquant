-- PVQuant OPS D5 (SALT-OKUNUR). Değişkenler: :sha (kısa HEAD), :golge_santral (uuid), :baslangic (timestamptz).
-- Çıktı satırları `sql.<ad>=<deger>`; değerlendirme degerlendir.py'de. pvq_ops rolü RLS'e tabidir: kiracı politikası
-- için sahte tenant bağlamı SET LOCAL ile verilir; ops için ayrıca `USING (true)` SELECT politikaları vardır (mod_c_aktivasyon, forecast_runs, ml_models; pvq_ops_rol.sql).
START TRANSACTION READ ONLY;
SET LOCAL app.tenant_id = '00000000-0000-0000-0000-000000000000';
SET LOCAL statement_timeout = '60s';
SELECT 'sql.alembic=' || coalesce(string_agg(version_num, ','), '') FROM alembic_version;
SELECT 'sql.yayin_kosu=' || count(*) FROM forecast_runs WHERE run_at > :'baslangic'::timestamptz AND etiket = 'yayin';
SELECT 'sql.yayin_kunye_eski=' || count(*) FROM forecast_runs WHERE run_at > :'baslangic'::timestamptz AND etiket = 'yayin' AND coalesce(yazilim_surumu,'') NOT LIKE '%g' || :'sha';
SELECT 'sql.yayin_c=' || count(*) FROM forecast_runs WHERE run_at > :'baslangic'::timestamptz AND etiket = 'yayin' AND mode = 'C';
SELECT 'sql.musteri_c_toplam=' || count(*) FILTER (WHERE mode = 'C' AND coalesce(etiket,'') <> 'golge') FROM forecast_runs;
SELECT 'sql.artefaktli_musteri=' || count(*) FILTER (WHERE (ml_model_id IS NOT NULL OR artefakt_sha16 IS NOT NULL) AND coalesce(etiket,'') <> 'golge') FROM forecast_runs;
SELECT 'sql.aktivasyon=' || count(*) FROM mod_c_aktivasyon;
SELECT 'sql.aktif_sampiyon=' || count(*) FROM ml_models WHERE active AND onay_durumu = 'sampiyon';
SELECT 'sql.santral_yayin=' || count(*) FROM forecast_runs WHERE run_at > :'baslangic'::timestamptz AND etiket = 'yayin' AND plant_id = :'golge_santral'::uuid;
SELECT 'sql.golge_ab=' || count(DISTINCT mode) FROM forecast_runs WHERE run_at > :'baslangic'::timestamptz AND etiket = 'golge' AND plant_id = :'golge_santral'::uuid AND mode IN ('A','B');
SELECT 'sql.golge_c=' || count(*) FROM forecast_runs WHERE run_at > :'baslangic'::timestamptz AND etiket = 'golge' AND plant_id = :'golge_santral'::uuid AND mode = 'C';
SELECT 'sql.golge_job=' || count(*) FROM jobs_log WHERE job = 'golge_tahmin' AND started > :'baslangic'::timestamptz;
SELECT 'sql.golge_c_sebep=' || coalesce(string_agg(DISTINCT sonuc_json->>'golge_c', ','), '') FROM jobs_log WHERE job = 'golge_tahmin' AND started > :'baslangic'::timestamptz;
SELECT 'sql.golge_ilk=' || coalesce(min(run_at)::text, '') FROM forecast_runs WHERE etiket = 'golge';
-- G2-04 (16.12.2026) BİLGİ: gece CQR q̂ üretimde uygulanmaz (A/B okumaz; C'de artefakt K3 ofseti varsa atlanır) → yalnız tanı metriği.
-- |ort q̂| ≤ 2 %kWp beklenir (G2_04_KONFORMAL_TASARIM §4 K1); > 3 %kWp 14 gece sürerse yeniden açma koşulu. Kapı DEĞİL.
-- En az yetki (§33 düzeltmesi): `plants` OKUNMAZ; santral etiketi plant_id öneki, kapasite son yayın koşusunun `kapasite_kwp`'si
-- (forecast_runs ops politikası zaten var). konformal_ayar: yalnız sütun düzeyi SELECT (plant_id, q_hat_json, aktif, hesap_zamani) + `USING (aktif)`.
SELECT 'sql.konformal_qhat=' || coalesce(string_agg(ad || ':' || yuzde || '%kWp', ';' ORDER BY ad), 'yok') FROM (
  SELECT left(k.plant_id::text, 8) AS ad, round((100 * avg((s.value)::numeric) / NULLIF(r.kapasite_kwp, 0))::numeric, 1) AS yuzde
  FROM konformal_ayar k
  JOIN LATERAL (SELECT kapasite_kwp FROM forecast_runs fr WHERE fr.plant_id = k.plant_id AND fr.kapasite_kwp > 0 ORDER BY fr.run_at DESC LIMIT 1) r ON true,
  jsonb_each(k.q_hat_json) kv, jsonb_each_text(kv.value) s
  WHERE k.aktif AND k.hesap_zamani > now() - interval '3 days' AND jsonb_typeof(kv.value) = 'object' AND s.key <> '_genel'
  GROUP BY k.plant_id, r.kapasite_kwp) t;
SELECT 'sql.politika=' || count(*) FROM pg_policies;
SELECT 'sql.kosu_toplam=' || count(*) || '|' || coalesce(max(run_at)::text, '') FROM forecast_runs;
SELECT 'sql.nabiz_yas_dk=' || coalesce(round(extract(epoch FROM now() - max(zaman)) / 60)::text, '') FROM sistem_nabiz WHERE bilesen = 'worker';
ROLLBACK;
