-- Normalize the discovery source names without deleting discovery history.
-- top_trending is now popular; day_trending is now daily_ranking.

UPDATE accounts
SET source = 'popular'
WHERE source = 'top_trending';

UPDATE accounts
SET source = 'daily_ranking'
WHERE source = 'day_trending';

UPDATE account_discovery_logs
SET source = 'popular'
WHERE source = 'top_trending';

UPDATE account_discovery_logs
SET source = 'daily_ranking'
WHERE source = 'day_trending';
