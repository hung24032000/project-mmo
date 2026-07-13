# Claude Handoff - TikTok Live Chest Tool

Last updated: 2026-07-11

## 1. Read first

This is an existing, working project. Do not restart it from scratch and do not
rewrite unrelated modules. Read `CLAUDE.md`, `AGENTS.md`, and this file before
changing code. Inspect the directly related files first and make the smallest
compatible change.

The project uses PostgreSQL only. The expected database is `chest_tool`.
Never introduce SQLite, SQL Server, MySQL, or an in-memory fallback. Ask the
user before destructive database operations such as dropping tables, deleting
data, truncating tables, or changing existing column types.

Do not expose `.env` values, database passwords, Telegram credentials, or
device-private information.

## 2. What the project does

The system has three operational areas:

1. Flask server/dashboard assigns jobs, records results, schedules rescans,
   manages worker state/settings, deduplicates chest sessions, and sends
   Telegram alerts.
2. Android ADB workers open TikTok LIVE rooms for usernames already stored in
   PostgreSQL and detect treasure chests/gift bags using templates, ROI,
   multiple frames, UI XML, OCR, countdown parsing, and negative signals.
3. New-ID collectors insert newly discovered TikTok usernames into the same
   `accounts` table and always record discovery attempts in
   `account_discovery_logs`.

The collectors do not perform deep chest scanning and do not send Telegram
alerts by default.

## 3. Main entry points

```text
Server:
  python -m server.app

One worker:
  python -m worker.worker --worker-id worker_01

Manual/file collector:
  python new_id_collector/main.py

LIVE collector (feed or daily_ranking):
  python -m new_id_collector.feed_live --device DEVICE_ID --mode feed --max-rooms 20
  python -m new_id_collector.feed_live --device DEVICE_ID --mode daily_ranking --seed USERA --max-rooms 20
```

Dashboard also launches the collector: page /live-collector (nav "ID mới") ->
Start/Stop, via server/live_crawler_runner.py (spawns feed_live detached).

Useful Windows runners:

```text
run_old_scanner.bat
run_all_devices.bat
run_workers_only_all_devices.bat
run_new_collector.bat
run_live_crawler.bat
run_all_tools.bat
run_server.bat
health_check.bat
```

Do not run a scanner worker and LIVE crawler against the same Android device at
the same time; both control the device screen.

## 4. Architecture and important files

### Server and PostgreSQL

```text
server/app.py                 Flask application startup
server/startup.py             Runs ordered SQL migrations and ORM create_all
server/database.py            Canonical PostgreSQL connection/session module
server/models.py              SQLAlchemy models
server/routes/jobs.py         Job claim, heartbeat, results, Telegram trigger
server/routes/dashboard.py    Dashboard and scan controls
server/routes/settings.py     Settings APIs/pages
server/scheduler.py           Rescan timing, chest sessions, alert dedupe
server/scan_control.py        Global/per-worker pause state in JSON
server/telegram.py            Telegram sender
```

Server startup runs all `migrations/*.sql` in sorted order. Migrations must be
safe to run repeatedly.

### Scanner worker

```text
worker/worker.py              Worker loop and scan orchestration
worker/android.py             Device-targeted ADB operations
worker/detector.py            Template matching and frame confirmation
worker/detection_pipeline.py  Staged evidence scoring/rejection
worker/ocr_reader.py          OCR and image crops
worker/parser.py              Countdown/reward/viewer/task parsing
worker/roi.py                 Percentage/pixel ROI scaling
worker/scan_config.py         Runtime ROI settings
worker/lang_config.py         Multi-language detection terms
```

Preserve the existing chest/bag detection logic unless evidence shows it is
broken. False positives are considered more harmful than missed weak events.

### New-ID collector

```text
new_id_collector/main.py          File collector entry point
new_id_collector/collector.py     Reads data/new_links.txt and reports stats
new_id_collector/parser.py        Parses links, usernames, optional country data
new_id_collector/db_writer.py     Calls sp_add_discovered_account; ORM fallback
new_id_collector/feed_live.py     Thin LIVE crawler entry wrapper (main())
new_id_collector/live_crawler.py  ADB LIVE navigation + username capture
                                  (feed flow + daily_ranking flow)
server/live_crawler_runner.py     Dashboard-triggered launch/stop/status of the
                                  crawler subprocess (PID in data/live_crawler_run.json)
```

## 5. PostgreSQL data model

Core tables:

```text
accounts
jobs
workers
scan_results
chest_states
account_discovery_logs
```

The PostgreSQL function `sp_add_discovered_account`:

- normalizes and validates a username;
- returns `1` when a new account is inserted;
- returns `0` when the account already exists;
- returns `-1` for invalid input;
- writes one `account_discovery_logs` row for every valid call, including
  duplicates.

`accounts.source` is the first discovery source. A duplicate discovery does
not overwrite it. `account_discovery_logs.source` preserves each occurrence,
so one username can have logs from multiple sources.

Current source names:

```text
feed
daily_ranking
popular
daily_ranking_history
popular_history
```

The file collector currently uses `manual_file`; CSV seed accounts use
`accounts_csv`. These are legitimate non-LIVE-crawler sources and should not be
silently renamed.

Recent migrations:

```text
001_postgresql_new_id_collector.sql  Core PostgreSQL schema/function
002_worker_daily_stats.sql           Worker daily stats support
003_normalize_discovery_source.sql   live_crawler -> feed; source indexes
004_rename_discovery_sources.sql     top_trending -> popular;
                                     day_trending -> daily_ranking
```

## 6. LIVE feed crawler - latest implementation

The working flow is:

1. Bring TikTok to the Home/For You screen.
2. Tap the LIVE button and enter a LIVE room.
3. Read the room header from UI XML.
4. Tap the streamer avatar/header and read the real username from the profile
   panel.
5. Insert/log the username through `DiscoveryWriter`.
6. Close the profile panel.
7. Call `swipe_next_verified(current_nickname)`.
8. Verify the next room header changed; retry with another gesture if needed.
9. Reseed the LIVE feed only after all configured gestures fail.

The original fixed `swipe_next()` remains in `live_crawler.py` as a backup and
is still used while trying to enter the LIVE feed. Do not delete it.

Gesture settings are deliberately stored outside PostgreSQL:

```text
data/live_crawler_device_settings.json
```

The JSON contains a `default` block and per-serial entries under `devices`.
Supported fields:

```text
verify_timeout_seconds
verify_poll_seconds
swipe_attempts[].start_y_percent
swipe_attempts[].end_y_percent
swipe_attempts[].duration_ms
```

Device `R9JR207306J` currently has a tested override. Do not assume its values
are optimal for another device; add a per-device entry when calibration is
needed.

### Real device verification already completed

Command shape:

```text
python -u -m new_id_collector.feed_live --device R9JR207306J --max-rooms 20
```

Observed result:

```text
Rooms visited: 20
New usernames inserted: 18
Already existed: 2
Rooms without readable username: 0
Reseeds: 0
Verified room changes: 20
Gesture 1 calls/failures: 20/6
Gesture 2 calls/failures: 6/1
Gesture 3 calls: 1
```

This demonstrated that attempts 2 and 3 recover room changes that the original
fixed swipe misses.

### Source labels versus actual navigation

`feed` and `daily_ranking` navigation flows are implemented and device-tested.
`popular`, `daily_ranking_history`, and `popular_history` are accepted source
values that work in PostgreSQL, but their separate TikTok UI navigation flows do
not exist yet. Do not label feed data as ranking data. Implement and verify a
distinct navigation flow before using each remaining label operationally.

`daily_ranking` flow (`--mode daily_ranking`, optional `--seed <user>`): open a
live room (seed live, else LIVE-feed fallback via `enter_ranking_from_feed`; the
board is global), tap ONLY the daily pill "Hạng N hằng ngày" (regex
`RANKING_PILL_RE`; the level pill "Cấp A1 hạng 9" opens a different tier board
and must be ignored), then tap targets by CALIBRATED coordinates because the
board is a Lynx overlay uiautomator cannot read. Username is read from the
profile panel, or — when a row enters a live account's room — from that room via
the avatar (`read_username_after_row_tap` returns surface `panel`/`room`).

Board layout (verified on R9JR207306J 720x1600): the first screen shows a top-3
podium (rank 1-3, big cards, order left-to-right is 2/1/3) plus list rows 4-6,
then a sticky self row "99+ <seed> … Gửi Quà tặng"; scrolled screens show 5
uniform rows. All coordinates live in the `ranking` block of
`data/live_crawler_device_settings.json` (defaults in
`DEFAULT_DEVICE_SETTINGS["ranking"]` in live_crawler.py). See section 6a for the
current two-pass state machine that replaced the old 3-phase loop.

### 6a. daily_rank two-pass state machine (current, this session)

`run_daily_ranking()` (live_crawler.py ~821) now delegates to
`DailyRankController` in `new_id_collector/daily_rank.py` (the documented state
machine per `docs/DAILY_RANK_WORKFLOW.md`). The old coordinate loop remains as
`run_daily_ranking_backup()` for rollback. `--max-rooms N` is reinterpreted as
`end_rank` (max rank to collect, capped 99). CLI:
`python -m new_id_collector.feed_live --device SERIAL --mode daily_ranking --seed USER --max-rooms N`.

daily_rank.py structure: `DailyRankState`(+StateStore, JSON at
`data/daily_rank_state_<device>.json`, keyed by seed, has
collected_ranks/failed_ranks/live_ranks), `DailyRankNavigator`,
`RankRowDetector` (coordinate locator: podium for 1-3, first_row for 4-6,
scroll+uniform for 7+), `LiveRecoveryHandler`, `DailyRankController`.

Two-pass design (implements the USER's idea to avoid mid-walk room recovery):
- PASS 1 `pass1_collect_non_live`: walk ranks 1..end_rank. Before tapping each
  rank, `crawler.rank_avatar_is_live(cx,cy)` screenshots and measures the pink
  ratio on the avatar RING (live rows have a pink ring + live badge). If live →
  add to `live_ranks`, SKIP (do not tap). If not live → tap, read profile
  username, `close_after_read`, collect. If a tap unexpectedly enters a room
  (live detection missed it) → defer to live_ranks and `reestablish_board()`
  (reopen board + scroll top + reset detector; NOT the sticky-host-row trick).
- PASS 2 `pass2_collect_live`: for each deferred live rank, scroll-to-top +
  reset + locate + tap (enters the room) + read username + reopen board. Order
  no longer matters, so no position restore is needed.

FIXES verified this session:
- Chip-switch to the daily list: the "Bảng xếp hạng hằng ngày" SUB-CHIP is a
  Lynx element uiautomator cannot read. When the board opens from a LEVEL pill
  ("Cấp A3 hạng 63") it defaults to the TIER sub-chip and shows the WRONG list
  (verified: tier ranks, not global daily). `ensure_daily_ranking_chip()` now
  taps it BY COORDINATE (daily_chip_x/y_percent = 26 / 42.5 → (187,680) on
  720x1600) and is ALWAYS called after opening. This fixed rank 1 reading the
  wrong account. (User note: "khi bật bảng mà chưa ở mục daily thì phải tap vào
  mục này".)
- Live detection by avatar pink ring: verified 0.0 (non-live) vs 0.25-0.33
  (live) on list rows; threshold `live_pink_ratio_threshold`=0.15. Config keys:
  avatar_x_percent(15), avatar_ring_radius_px(46), live_pink_ratio_threshold.
- Profile-panel close = a single `android.back()` (close_after_read). Do NOT
  poll `panel_opened()` and tap "outside": panel_opened gives false positives on
  the Lynx board, and tapping outside collapses BOTH the profile AND the board
  back into the live room (verified with screenshots).

BLOCKER (see section 8 item 0): `back()` is FLAKY. Some runs collect distinct
usernames cleanly (e.g. ranks 3-6 correct); other runs the panel does not close
and ranks 1-5 all read the SAME account (e.g. all "@_tolaphuongnek_"). Because
the board is not XML-readable there is no reliable way to verify the close and
retry. Podium (rank 1-3) live-detection is also unreliable (avatar is larger, so
radius 46 misses the ring) — podium lives slip through, get tapped, and are
deferred; pass 2 collection of them is imperfect.

Rank-number OCR was tested (Tesseract, binarize+upscale, `--psm 10` digit
whitelist) and is UNRELIABLE (~1/3 correct) — do NOT build sequential logic on
rank OCR.

Offline tests (`tests/test_live_crawler_loop.py`) cover the feed loop and the
two-pass logic with mocks: `test_daily_ranking_walks_rank_sequence`,
`test_two_pass_defers_live_then_collects`, `test_live_row_reopens_ranking_...`,
`test_level_rank_pill_opens_daily_sheet_fallback`. They are hermetic
(make_ranking_crawler mocks `dump_nodes` and `rank_avatar_is_live`).

### Dashboard LIVE collector UI (this session)

New page `/live-collector` (nav "ID mới" now points here, not
`/new-collector-settings`). Lets the user pick mode (`daily_ranking` needs a
seed / `feed` needs none), a device, and max-rooms, then Start/Stop the crawler.
Implementation: `server/live_crawler_runner.py` spawns
`python -m new_id_collector.feed_live ...` DETACHED (subprocess.Popen,
CREATE_NEW_PROCESS_GROUP), tracks PID in `data/live_crawler_run.json`, streams
child output to `data/live_crawler_run.log`. Guards: only one run at a time;
`daily_ranking` requires a seed; `device_busy_worker()` refuses a device whose
scanner worker is RUNNING with a heartbeat < 120s (honors "no scanner+crawler on
same device"). Routes in `server/routes/settings.py`:
`/live-collector` (GET), `/live-collector/start` (POST), `/live-collector/stop`
(POST). The page shows source KPIs (feed/daily_ranking today) and the 40 latest
`account_discovery_logs` rows for those sources; it auto-refreshes only while a
run is active. NOT YET tested by actually pressing Start on a device (would
control the phone); all logic verified with mocked `subprocess.Popen`.

## 7. Scanner scheduling and alerts

Default group intervals in `server/scheduler.py`:

```text
S = 1 minute
A = 2 minutes
B = 10 minutes
C = 50 minutes
D = 300 minutes
```

When a chest countdown is known, the scheduler prioritizes countdown-based
rescan timing. `chest_states` tracks the current chest session and prevents
duplicate alerts. Workers never send Telegram directly; `/job/result` lets the
server schedule/dedupe first and then send an alert when `_send_alert` is true.

Do not change scheduler, job-lock, chest-session, or Telegram behavior without
reading `server/scheduler.py`, `server/routes/jobs.py`, `server/models.py`, and
`worker/worker.py` together.

## 8. Known issues and cautions

0. (Open, HIGH priority) daily_ranking rank-by-rank collection is BLOCKED by a
   platform limitation, not a simple bug. See section 6a for the full state
   machine + evidence. Short version: the ranking board and its profile panels
   are a Lynx/webview overlay uiautomator CANNOT read; closing a profile panel
   to return to the SAME board position needs the Back key, which is FLAKY
   (sometimes it does not dismiss the panel, so the next rank tap re-reads the
   previous account → all-duplicate reads). Tapping outside collapses BOTH the
   profile and the board back into the live room. No reliable single-level close
   gesture was found. Rank-number OCR is also unreliable (~1/3) — do NOT retry
   OCR. A duplicate-guard is now IMPLEMENTED (offline-tested) to recover from the
   flaky Back: `tap_rank_target(..., prev_username=...)` returns `duplicate=True`
   when a rank re-reads the previous collected username from surface="panel", and
   pass 1/pass 2 respond by `force_close_panel()` (extra Back,
   `duplicate_close_backs`, default 1) + re-tap the same rank, capped by
   `max_rank_retry`. A real max-15 run (2026-07-11, seed `vanha_1626`) showed the
   guard DETECTS duplicates correctly (ranks 1-7 distinct, no false data stored)
   but the blind re-tap then fell into the seed's OWN room and cascaded into
   empty reads for ranks 9-12. Added (2026-07-12) a board-lost escalation in
   `pass1_collect_non_live`: `board_lost = (surface == "room") or (retries >= 2)`
   calls `reestablish_board()` (reopen the global board from the top + re-tap the
   same rank) instead of only `force_close_panel()`; it emits `board_lost_recover`
   trace events. Offline-tested (`test_pass1_board_lost_dup_reestablishes_board`)
   but NOT yet validated on device. If it is still flaky on the next device run,
   treat daily_ranking as best-effort and rely on the working `feed` crawler for
   ID collection.
1. (Fixed 2026-07-11) The LIVE crawler now exits immediately after processing
   the configured last room; the trailing verified swipe was removed. Regression
   test: `tests/test_live_crawler_loop.py`.
2. Several old Vietnamese/Thai strings appear mojibaked when displayed by some
   terminals. Avoid broad encoding rewrites; preserve source encoding and edit
   around stable ASCII lines when necessary.
3. `server/database2.py` exists but the canonical module is
   `server/database.py`. Inspect imports before considering cleanup.
4. `run_all_tools.bat` starts the old scanner and file collector; it does not
   start the LIVE crawler.
5. The repository directory currently has no `.git` metadata, so `git diff` and
   `git status` cannot be used here. Verify edits using direct file inspection,
   compilation, and targeted tests.

## 9. Verification practices

Safe checks that do not control a phone or persist test data:

```text
python -m py_compile <changed Python files>
python -m new_id_collector.feed_live --help
python health_check.py
```

For database writer tests, use a transaction and explicitly roll it back, then
verify no test account/log remains. Do not run destructive cleanup statements.

Before a real crawler test:

1. Run `adb devices`.
2. Confirm the target serial is in state `device`.
3. Confirm no scanner worker or another crawler controls that serial.
4. State that real usernames and discovery logs will be persisted.
5. Use a bounded `--max-rooms` value.
6. Confirm the crawler process exits or stop only the exact process started.

## 10. Immediate continuation guidance

Session performed by: CLAUDE (2026-07-11), continuing after Codex added
`daily_rank.py`. Objective: make the daily_rank two-pass flow actually work on a
real device. Result: the wrong-tab (chip), live-detection, close-gesture, and
two-pass structure are DONE and verified; the run is blocked by flaky Back (see
section 6a + section 8 item 0). ~12 device runs/diagnostics were spent reaching
this conclusion — do NOT re-derive it.

FIRST TASK (DONE offline this session; only a DEVICE run remains): the
DUPLICATE-GUARD in `daily_rank.py` is implemented and offline-tested.
`tap_rank_target(target, rank, prev_username=...)` detects a stale panel
(surface="panel" AND username == previous collected rank), returns
`duplicate=True` without storing/closing, and `pass1_collect_non_live` /
`pass2_collect_live` respond by `navigator.force_close_panel()` (extra Back,
count = `ranking.duplicate_close_backs`, default 1) + re-tap the SAME rank,
capped by `max_rank_retry`; on cap the rank is failed and the walk advances.
Offline proof: `tests/test_duplicate_guard_retaps_stale_panel` in
`tests/test_live_crawler_loop.py` (all tests pass). Config default is 1 extra
Back on purpose — the retry loop presses Back again per attempt, and 2+ Backs in
one shot can over-back and collapse the board into the live room.

REMAINING for next session: a bounded REAL-DEVICE run (`--max-rooms 6`, serial
idle, move `data/daily_rank_state_<serial>.json` aside first) confirming every
`[DAILY_RANK] Saved rank=N username=@...` line is DISTINCT. This needs a phone,
so it was not done here. If the guard is still flaky after ONE honest device
run: STOP and tell the user daily_ranking is best-effort due to the Lynx
overlay; the `feed` crawler already collects IDs reliably and should be the
primary path. Do NOT keep burning device runs.

Secondary (only if the guard makes pass 1 clean): (a) fix podium live-detection
— podium avatars are larger, so add `podium_avatar_ring_radius_px` (~58) and use
it for ranks 1-3 in `rank_avatar_is_live`; needs a screenshot of a board whose
podium account is live to calibrate. (b) make pass 2 reliably re-locate and tap
each deferred live rank.

Files to inspect first (max 6):
- new_id_collector/daily_rank.py  (DailyRankController, pass1/pass2,
  close_after_read, reestablish_board, RankRowDetector)
- new_id_collector/live_crawler.py  (rank_avatar_is_live, avatar_ring_pink_ratio,
  ensure_daily_ranking_chip, DEFAULT_DEVICE_SETTINGS["ranking"] ~78)
- data/live_crawler_device_settings.json  (ranking block, R9JR207306J override)
- tests/test_live_crawler_loop.py  (hermetic mocked tests)
- HANDOFF_CLAUDE.md sections 6a + 8 (this file)
- docs/DAILY_RANK_WORKFLOW.md  (source-of-truth spec)

Smallest safe read-only next commands:
- python -m py_compile new_id_collector/daily_rank.py new_id_collector/live_crawler.py
- python tests/test_live_crawler_loop.py
- python -m new_id_collector.feed_live --help

Before any real-device run: `adb devices` shows the serial as `device`; no
scanner worker or other crawler uses it; state persists real usernames; use a
small `--max-rooms`; move `data/daily_rank_state_<serial>.json` aside first for a
clean run (it resumes and would skip already-collected ranks otherwise).

Do NOT repeat: rank-number OCR (unreliable ~1/3); tap-outside / swipe-down to
close the profile panel (both collapse the board back to the room — only Back
pops one level); re-deriving the chip coordinate (187,680) or the pink-ring
threshold (0.15) — both calibrated on R9JR207306J. Larger future work remains:
real distinct navigation flows for `popular`, `daily_ranking_history`,
`popular_history` (labels accepted in DB, flows not implemented).

## 11. Codex correction - no feed fallback for daily_rank (2026-07-11)

During a real `--max-rooms 6` run with seed `lunadangyeuday`, the seed was not
live, so the previous code fell back to a random LIVE-feed room. The board then
came from a room whose top badge showed `Hang 14 Thinh hanh`; the user correctly
flagged that the data context was wrong. The run inserted/logged some usernames
before the issue was caught; do not delete or clean database rows without
explicit user approval.

Fix applied: `DailyRankNavigator.open_seed_or_feed()` in
`new_id_collector/daily_rank.py` no longer falls back to LIVE feed for
`daily_ranking`. If the provided seed is not live or cannot open its ranking
panel, the run stops to avoid collecting from the wrong board.

Validation:
- `python -B -m py_compile new_id_collector\daily_rank.py new_id_collector\live_crawler.py tests\test_live_crawler_loop.py`
- `python -B tests\test_live_crawler_loop.py`

## 12. Codex correction - always tap Daily top tab before sub-chip (2026-07-11)

User pointed out a valid case: if the ranking panel is on `LIVE Thinh hanh` /
Popular, tapping only the lower `Bang xep hang hang ngay` sub-chip is not
enough. `ensure_daily_ranking_chip()` now taps two coordinate targets every time
the panel opens:

1. top tab `Bang xep hang hang ngay` (`daily_top_tab_x/y_percent`, default
   27/36; on 720x1600 -> 194,576);
2. lower daily sub-chip (`daily_chip_x/y_percent`, default 26/42.5; on 720x1600
   -> 187,680).

`data/live_crawler_device_settings.json` now includes these keys in the
R9JR207306J ranking block. Offline tests were updated and pass.

## 13. Real-device bounded run after tab fix (2026-07-11)

Command run with explicit user request:

```text
python -u -m new_id_collector.feed_live --device R9JR207306J --mode daily_ranking --seed _diu.yu_6666 --max-rooms 6 --room-wait 4
```

Pre-checks:
- `adb devices` showed `R9JR207306J device`.
- `device_busy_worker("R9JR207306J")` returned empty.
- crawler status was not running.
- Existing `data/daily_rank_state_R9JR207306J.json` was moved to a timestamped
  `.bak.json` file before the run.

Observed result:

```text
rank 1 -> @vanha_1626, panel, exists
rank 2 -> @_diu.yu_6666, panel, exists (deferred as live in pass 1)
rank 3 -> @fvgowsjlisvd4g, panel, exists
rank 4 -> @0612duvip, panel, exists
rank 5 -> FAILED no username
rank 6 -> FAILED no username
summary: Rooms visited 4, inserted 0, exists 4, no_username 2, reseeds 0
```

Interpretation:
- The duplicate-guard did not trigger; the 4 readable ranks were distinct.
- The run still is not good enough for 99 ranks because pass 2 could not read
  usernames for deferred live ranks 5 and 6.
- Continue only with small bounded tests. Next code focus should be
  `pass2_collect_live`: after tapping a deferred live rank, detect whether it
  opened a room or a panel and recover/reopen board more reliably before the next
  deferred rank.

Follow-up fix/test:
- Added `retry_read_current_surface()` for pass2 no-username cases.
- Strengthened duplicate guard: any username already seen in the same run is now
  treated as duplicate/stale, regardless of `surface` (`panel` or `room`).
- Real-device rerun with the same seed/max showed the guard works: rank 5/6 no
  longer get false-success as `_diu.yu_6666`; they are marked failed after
  duplicate/stale retries.
- Remaining root issue: pass2 is still not reliably re-locating/tapping the
  deferred live ranks 5/6. Do not run 20/99 until pass2 navigation is fixed.

Next pass2 fix applied:
- `pass2_collect_live()` no longer calls `reopen_from_current_live()` after every
  deferred rank. It now reopens only when the final surface was `room`; if a rank
  opened a profile `panel`, `close_after_read()` already returns to the board.
  The old unconditional reopen could tap fallback coordinates while already on
  the board and lose context.
- Offline test added: `test_pass2_reopens_only_after_room_surface`.
- Compile and mocked tests pass.
- A real rerun was attempted with `_diu.yu_6666`, but the seed was no longer live
  at that moment. The corrected no-feed-fallback behavior stopped with zero DB
  writes. Need a currently-live seed to verify pass2 on device.

## 14. Daily-rank stability instrumentation and safe test plan (2026-07-11)

User asked to implement a trackable test plan toward scanning both non-live and
live ranking accounts. Based on screenshots/contact sheets, the main risk is
not DB insert or source labeling; the crawler can lose the Daily ranking panel
after tapping live rows and fall to Home/For You, multi-host live, loading sheet,
or stale profile panels.

Changes made:
- Added append-only JSONL trace in `new_id_collector/daily_rank.py`:
  `data/daily_rank_trace_<device>.jsonl`.
- Trace records run start/end, rank targets, live checks, surfaces, usernames,
  duplicate/stale reads, failures, and deferred pass2 ranks.
- Added `process_live_pass2` ranking setting. It defaults to `false` while
  calibrating pass-1 stability. Live rows are still detected and saved in
  `live_ranks`, but pass2 is deferred instead of risking board-context loss.
- Changed default and R9JR207306J `scroll_rank_step` from 3 to 2 for more row
  overlap. `scroll_ranking_next_page()` now logs `[rank-scroll]` geometry.
- Added `docs/DAILY_RANK_TEST_PLAN.md`.
- Updated mocked tests for the conservative scroll and explicit pass2 coverage.

Validation passed:
```text
python -B -m py_compile .\new_id_collector\daily_rank.py .\new_id_collector\live_crawler.py .\tests\test_live_crawler_loop.py
python -B .\tests\test_live_crawler_loop.py
```

Real-device test was not run because `python -m worker.worker --worker-id
worker_1_R9JR207306J` was active and controls the same Android device. Do not
run daily crawler on `R9JR207306J` until that worker is stopped/paused or another
device is selected.

Next safe real-device command after the device is free:
```text
python -u -m new_id_collector.feed_live --device R9JR207306J --mode daily_ranking --seed fvgowsjlisvd4g --max-rooms 15 --room-wait 4
```

After max 15, inspect:
- `data/daily_rank_trace_R9JR207306J.jsonl`
- `data/daily_rank_state_R9JR207306J.json`
- `data/live_crawler_R9JR207306J_livecheck.png`
- stdout/log lines with `[DAILY_RANK]` and `[rank-scroll]`

Attempted after user approved stopping the worker:
- Stopped `python -m worker.worker --worker-id worker_1_R9JR207306J`.
- Backed up previous daily-rank state/trace files with timestamped `.bak`
  names.
- Ran the max-15 command above.
- Result: seed `fvgowsjlisvd4g` was not live. The daily_rank flow stopped safely
  with zero rooms/DB writes from rank collection:

```text
[rank] seed @fvgowsjlisvd4g khong o trong live
[DAILY_RANK] Seed khong live/khong mo duoc ranking; dung de tranh lay sai bang
[DAILY_RANK] Cannot open daily ranking panel
```

Trace contains only `run_start` and `open_failed`. No rank state was created.
Need a currently-live seed account before max-15 can test ranking collection.

## 15. Popular flow first implementation (2026-07-12)

User asked to stop daily_rank for now and create a new `popular` flow.

Implemented offline:
- `new_id_collector/live_crawler.py`
  - added `ensure_popular_ranking_tab()`
  - added `open_popular_ranking_entry()`
  - added `process_popular_target_detail()`
  - added `run_popular()`
  - CLI `--mode` now accepts `popular`
  - default source label is `popular` for `--mode popular`
- `server/live_crawler_runner.py`
  - dashboard runner accepts `popular`
  - seed is required for `popular`, same as ranking modes
- `server/routes/settings.py`
  - `/live-collector` mode dropdown injects a `popular` option
  - recent discovery logs include `source=popular`
- `tests/test_live_crawler_loop.py`
  - added `test_popular_mode_walks_distinct_flow`
- `docs/POPULAR_WORKFLOW.md`
  - documents goal, command, files, risks, and device-test plan

Validation:
```text
python -B -m py_compile .\new_id_collector\live_crawler.py .\server\live_crawler_runner.py .\server\routes\settings.py .\tests\test_live_crawler_loop.py
python -B .\tests\test_live_crawler_loop.py
```
Result: pass.

Not yet device-tested. Suggested first real command:
```text
python -u -m new_id_collector.feed_live --device R9JR207306J --mode popular --seed USERNAME --max-rooms 10 --room-wait 4
```

Risks:
- Popular tab is coordinate-selected (`popular_top_tab_x/y_percent`).
- It can still open from a level/tier pill depending on the seed room.
- This first version proves separate navigation/source plumbing, not 99-rank
  reliability.

User provided live seed `vanha_1626`; a max-15 run was started and then stopped
on user request for joint code review. Current result at stop:
- collected ranks: 1, 2, 3, 6, 7
- live/deferred ranks: 4, 5
- failed/stuck ranks: 8, 9, 10, 11, 12
- current_rank in state: 13

Root cause from trace:
- After rank 7, rank 8/9 repeatedly re-read stale usernames (`gmzcy5`,
  `vanha_1626`), including `surface=room anchor_rank=1`.
- Rank 10-12 then produced `surface=none`.
- Duplicate guard prevented wrong DB writes, but recovery after stale/duplicate
  is insufficient. Back/force-close does not reliably return to the Daily board.

Added documentation:
- `docs/DAILY_RANK_CODE_MAP.md` explains all daily_rank-related code sections,
  the latest test result, and the next suspected fix path.

Next implementation direction:
- On duplicate/stale or `surface=room` duplicate, do not immediately retry the
  same coordinate. Re-establish/verify the Daily board first, then re-locate rank
  from top.
- Add a lightweight "still on Daily ranking panel" guard before tapping the next
  rank.

## 16. Popular list-layout + sticky live-row recovery (2026-07-12)

User clarified the `popular` goal:
- scan `LIVE Thinh hanh / Popular` ranks 1-99 (first real run capped at 30);
- do not replace `daily_rank`; daily_rank remains paused/best-effort;
- Popular screen is a row list, not the Daily podium layout;
- if tapping a live account enters that room, do not tap/open the avatar inside
  the room; reopen Popular directly, tap the avatar on the bottom sticky host
  row, then tap the top row to read/store that same account.

Implemented offline:
- `new_id_collector/popular_flow.py`
  - new independent `PopularFlow`; this is now the active `--mode popular`
    implementation.
  - owns Popular board opening, row-list walking, sticky live-row recovery, and
    row-step scrolling. Room-surface reads classify the room without tapping the
    room avatar.
- `new_id_collector/live_crawler.py`
  - added Popular-specific row settings:
    `popular_row_y_percents`, `popular_visible_rows`,
    `popular_scroll_rank_step`, `popular_scroll_*`,
    `popular_sticky_read_after_live`.
  - `run_popular()` now delegates to `PopularFlow(self).run()`.
  - older in-file Popular prototype helpers remain as backup/debug only and are
    not called by the active path.
- `tests/test_live_crawler_loop.py`
  - added `test_popular_live_row_uses_sticky_recovery`.
- `docs/POPULAR_WORKFLOW.md` and `TASKS.md`
  - updated to document list layout, sticky recovery, and max-30 first device run.

Validation:
```text
python -B -m py_compile .\new_id_collector\popular_flow.py .\new_id_collector\live_crawler.py .\tests\test_live_crawler_loop.py .\server\live_crawler_runner.py .\server\routes\settings.py
python -B .\tests\test_live_crawler_loop.py
```
Result: pass.

Next safe real-device test (only if scanner is not using the same device):
```text
python -u -m new_id_collector.feed_live --device R9JR207306J --mode popular --seed USERNAME --max-rooms 30 --room-wait 4
```

Risks:
- coordinate calibration may need tuning per device/resolution;
- sticky row and top-row y positions were inferred from the current observed UI;
- no live DB schema changes were made.
