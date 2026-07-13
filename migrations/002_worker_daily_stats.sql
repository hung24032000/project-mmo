-- Marker date for the daily reset of workers.jobs_done_today/errors_today.
-- Stores the project-local date (see server/time_utils.utc_now convention).
ALTER TABLE workers ADD COLUMN IF NOT EXISTS stats_date DATE NULL;

-- /job/next selects due accounts by a next_scan_at range without filtering on
-- status, so ix_accounts_scan_schedule (which leads with status) cannot serve
-- that query. Plain index on next_scan_at keeps the picker fast at scale.
CREATE INDEX IF NOT EXISTS ix_accounts_next_scan_at
ON accounts(next_scan_at);
