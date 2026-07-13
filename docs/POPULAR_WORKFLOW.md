# Popular / LIVE Thinh Hanh Workflow

## Goal

Collect TikTok usernames from the `LIVE Thinh hanh` / Popular ranking tab.

This is a separate navigation flow from:

- `feed`: swipe through the LIVE feed
- `daily_ranking`: collect the Daily Ranking board

The database source label is `popular`.

## Current implementation

Active implementation: `new_id_collector/popular_flow.py`.

Entry command:

```powershell
python -u -m new_id_collector.feed_live --device R9JR207306J --mode popular --seed USERNAME --max-rooms 30 --room-wait 4
```

Flow:

1. Open the seed account live room.
2. Open the ranking overlay from a visible ranking pill or fallback coordinate.
3. Tap the top `LIVE Thinh hanh / Popular` tab by calibrated coordinate.
4. Walk the visible ranking targets by Popular-specific row coordinates.
   - Popular is treated as a normal row list, not the Daily Ranking podium.
   - Observed first screen uses 6 rows, configured by `popular_row_y_percents`.
   - Scrolling uses `popular_scroll_rank_step` so the list can advance in measured row chunks.
5. Tap each target and read username from:
   - profile panel, or
   - live room header/profile if the row opens a live room.
6. If a row opens a live room, reopen the Popular board, tap the avatar on the
   bottom sticky host row, then tap the top row to read/store that same account
   from a known board position.
   - Do not tap/open the avatar inside the live room itself; reopening Popular
     from the room is the recovery step.
7. Store usernames through the existing `DiscoveryWriter` with `source=popular`.

## Files

- `new_id_collector/live_crawler.py`
  - `run_popular` delegates to `new_id_collector.popular_flow.PopularFlow`
  - older Popular prototype helpers remain only as backup/debug code
- `new_id_collector/popular_flow.py`
  - `PopularFlow`
  - `open_popular_board_from_room`
  - `process_rank`
  - `tap_sticky_host_row`
  - `scroll_next_page`
- `new_id_collector/live_crawler.py` backup helpers
  - `ensure_popular_ranking_tab`
  - `open_popular_ranking_entry`
  - `process_popular_target_detail`
  - `run_popular`
- `server/live_crawler_runner.py`
  - allows dashboard mode `popular`
- `tests/test_live_crawler_loop.py`
  - `test_popular_mode_walks_distinct_flow`
  - `test_popular_live_row_uses_sticky_recovery`

## Current status

Offline implementation is complete and compiles.

Device validation is still pending. Start with max 30 only. Do not run
on a device currently used by scanner worker.

## Risks

- The Popular tab target is coordinate-based.
- TikTok may still expose only a level/tier pill from some seed rooms.
- `board_signature` only confirms a ranking sheet appearance; it does not prove
  the selected tab is Popular.
- The sticky-row recovery is offline-tested but still needs a real-device max-30
  run. If it fails, inspect whether sticky tap coordinates or top-row coordinates
  differ on that device/resolution.
