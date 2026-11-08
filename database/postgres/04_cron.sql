-- Optional: daily maintenance with pg_cron (Supabase: Database > Extensions > enable "pg_cron" first).
-- Expires ended Pro periods and purges expired revoked tokens every day at 03:00 UTC.
CREATE EXTENSION IF NOT EXISTS pg_cron;
SELECT cron.unschedule('resumeiq-daily-maintenance')
 WHERE EXISTS (SELECT 1 FROM cron.job WHERE jobname = 'resumeiq-daily-maintenance');
SELECT cron.schedule('resumeiq-daily-maintenance', '0 3 * * *', $$CALL sp_daily_maintenance()$$);
