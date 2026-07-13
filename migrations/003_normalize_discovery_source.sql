-- Reuse the existing source columns; do not add a duplicate field.
-- accounts.source stores the first discovery source, while the log table
-- records every discovery attempt and can therefore contain multiple sources
-- for the same username.

ALTER TABLE accounts ADD COLUMN IF NOT EXISTS source VARCHAR(100) NULL;
ALTER TABLE account_discovery_logs ADD COLUMN IF NOT EXISTS source VARCHAR(100) NULL;

UPDATE accounts
SET source = 'feed'
WHERE source = 'live_crawler';

UPDATE account_discovery_logs
SET source = 'feed'
WHERE source = 'live_crawler';

CREATE INDEX IF NOT EXISTS ix_accounts_source
ON accounts(source);

CREATE INDEX IF NOT EXISTS ix_account_discovery_logs_source_created_at
ON account_discovery_logs(source, created_at DESC);
