-- PVQuant OPS sağlık (SALT-OKUNUR, 15 dk): yalnız worker nabzı.
START TRANSACTION READ ONLY;
SET LOCAL statement_timeout = '20s';
SELECT 'sql.nabiz_yas_dk=' || coalesce(round(extract(epoch FROM now() - max(zaman)) / 60)::text, '') FROM sistem_nabiz WHERE bilesen = 'worker';
ROLLBACK;
