# Tasks - TikTok Live Chest Tool

Last updated: 2026-07-11

Status legend:

```text
DONE     Implemented and verified
NEXT     Recommended next task
PLANNED  Valid future work; inspect UI/device behavior before implementation
HOLD     Do not change without a concrete bug/request
```

## Completed

- [x] **DONE** Keep the project PostgreSQL-only with database `chest_tool`.
- [x] **DONE** File collector parses TikTok links/usernames from
  `data/new_links.txt`, avoids duplicate accounts, and always writes discovery
  logs for valid usernames.
- [x] **DONE** LIVE feed crawler discovers usernames through Android ADB and
  stores them in the shared PostgreSQL database.
- [x] **DONE** Add per-device, file-based crawler gesture settings in
  `data/live_crawler_device_settings.json`.
- [x] **DONE** Add `swipe_next_verified()` while preserving the original
  `swipe_next()` backup.
- [x] **DONE** Verify adaptive swipe on device `R9JR207306J` across 20 rooms:
  20 verified changes, 18 new, 2 existing, 0 unreadable, 0 reseeds.
- [x] **DONE** Reuse the existing `source` columns instead of adding a duplicate
  database field.
- [x] **DONE** Normalize legacy source values:
  `live_crawler -> feed`, `top_trending -> popular`, and
  `day_trending -> daily_ranking`.
- [x] **DONE** Support these LIVE crawler source labels:
  `feed`, `daily_ranking`, `popular`, `daily_ranking_history`,
  `popular_history`.
- [x] **DONE** Add source indexes through safe PostgreSQL migration 003.
- [x] **DONE** Stop the LIVE crawler immediately after processing the configured
  last room instead of performing one unnecessary verified swipe. Mocked test:
  `tests/test_live_crawler_loop.py` proves `max_rooms=N` processes N rooms with
  only N-1 between-room swipes (verified for N=1, 3, 5).
- [x] **DONE** Dashboard LIVE collector UI (2026-07-11). Page `/live-collector`
  (nav "ID mới") to Start/Stop the crawler with mode (feed / daily_ranking),
  seed, device, max-rooms. `server/live_crawler_runner.py` spawns `feed_live`
  detached, tracks PID in `data/live_crawler_run.json`, refuses a device with an
  active scanner worker, allows one run at a time. Logic verified with mocked
  `subprocess.Popen`; NOT pressed on a real device yet.

## Recommended next task

- [x] **DONE (offline; device test pending)** DUPLICATE-GUARD in the daily_rank
  two-pass flow (`new_id_collector/daily_rank.py`, 2026-07-11). Implements the
  agreed guard: `tap_rank_target(target, rank, prev_username=...)` now detects a
  STALE PANEL — surface="panel" AND the same username as the previous collected
  rank — and returns `duplicate=True` WITHOUT storing or advancing.
  `pass1_collect_non_live` and `pass2_collect_live` handle that flag by calling
  `navigator.force_close_panel()` (extra Back, count = `duplicate_close_backs`,
  default 1) and RE-TAPPING the same rank, capped by `max_rank_retry`; on cap the
  rank is marked failed and the walk advances. New config
  `ranking.duplicate_close_backs` (default 1; kept at 1 because the retry loop
  presses Back again per attempt, and 2+ in one shot can over-back and collapse
  the board into the room). Offline test:
  `tests/test_duplicate_guard_retaps_stale_panel` (proves the duplicate is never
  stored and every collected rank is a distinct account). STILL PENDING: a
  bounded real-device run (`--max-rooms 6`, serial idle, move
  `data/daily_rank_state_<serial>.json` aside first) confirming every
  `[DAILY_RANK] Saved rank=N username=@...` line is DISTINCT — requires an idle
  Android serial (cannot be done without a phone). Did NOT use rank OCR
  (unreliable ~1/3) and did NOT tap-outside/swipe-down. If the guard is still
  flaky after that honest device run, treat daily_ranking as best-effort — the
  `feed` crawler is the reliable ID path. See HANDOFF sections 6a + 8 item 0.
- [x] **DONE (calibrated on device 2026-07-12)** Fix podium (rank 1-3)
  live-detection. Calibration screenshot captured a board where podium rank 2
  (LC-shine) was LIVE and ranks 1/3 were not. Podium avatars are larger and rank
  1 (center pedestal) is the biggest, so a single radius can sample inside the
  avatar and miss the ring. Fix: `rank_avatar_is_live(cx, cy, radii=...)` now
  scans `ranking.podium_ring_radii` ([46,52,58,64,70]) from ONE screenshot and
  takes the max; list rows keep the single `avatar_ring_radius_px`. pass 1 passes
  the podium radii only for ranks 1-3. Non-live podium avatars read ~0 at every
  radius, so max-across-radii is safe. Verified on the real board image: rank2
  max=0.200 -> live; rank1 0.017 / rank3 0.000 -> not live. Tests:
  `test_rank_avatar_is_live_podium_multi_radius`. (Could not calibrate a LIVE
  rank-1 specifically — Sam was not live in the sample — but the radius sweep to
  70px covers the larger center avatar.)
- [ ] **PLANNED** (only after guard) Make `pass2_collect_live` reliably
  re-locate + tap each deferred live rank and read its username in-room.

## Source-specific collector flows

The labels below are database-ready but their real TikTok navigation flows are
not implemented. Each requires inspection of the actual device UI/XML before
coding. Do not reuse the feed flow and merely change `--source`.

- [x] **DONE** Implement a real `daily_ranking` navigation and collection flow
  (2026-07-11). `--mode daily_ranking` opens a live room's ranking pill, taps
  ranking rows, and reads the username from the profile panel or, when a row
  enters a live account's room, from that room via the avatar. Enters via
  `--seed` live or falls back to the LIVE feed (the board is global). The
  ranking panel is a Lynx overlay that uiautomator cannot read, so targets are
  tapped by calibrated coordinates in `data/live_crawler_device_settings.json`
  (`ranking` block). Only the daily pill ("Hạng N hằng ngày") is tapped; the
  level pill ("Cấp A1 hạng 9") is ignored to avoid the wrong board. Layout is
  handled by a two-pass state machine (see the daily_rank split item below).
  KNOWN BLOCKER: profile-panel close via Back is flaky on the Lynx overlay →
  intermittent duplicate reads. See the NEXT task (duplicate-guard) and HANDOFF
  section 6a. Follow-up: add a `ranking` block for other serials.
- [x] **DONE (offline; device test pending)** Implement a first real `popular`
  navigation flow. `--mode popular` now opens a seed live room, opens the ranking
  overlay, selects the top `LIVE Thinh hanh / Popular` tab by coordinate, walks
  Popular-specific list rows (not Daily podium targets), reads usernames through
  the existing profile/live-room reader, and stores them with `source=popular`.
  If a tapped row enters a live room, it reopens Popular, taps the avatar on the
  bottom sticky host row, then taps the top row to read the same account from a
  known position. It must not tap/open the avatar inside the live room before
  reopening Popular.
  Active path is now isolated in `new_id_collector/popular_flow.py`; older
  in-file Popular prototype helpers in `live_crawler.py` are backup/debug only.
  Dashboard runner accepts `popular`; `/live-collector` recent logs include
  source `popular`. Offline tests: `test_popular_mode_walks_distinct_flow` and
  `test_popular_live_row_uses_sticky_recovery`. Next: bounded device test
  (`--max-rooms 30`) with a currently-live seed.
- [ ] **PLANNED** Define what `daily_ranking_history` means in the TikTok UI and
  implement a distinct, evidence-based flow.
- [ ] **PLANNED** Define what `popular_history` means in the TikTok UI and
  implement a distinct, evidence-based flow.
- [ ] **PLANNED** For each new flow, capture bounded UI XML samples, add
  per-device settings only when needed, and test on a small room count before a
  20-room verification.
- [x] **DONE** Dashboard source view: `/live-collector` shows feed/daily_ranking
  KPIs for today and the 40 latest discovery logs for those sources.
- [ ] **PLANNED** OCR the ranking rank number to drive exact sequential coverage
  — OBSOLETE for now: tested unreliable (~1/3 correct on faint Lynx digits). Only
  revisit with a materially better OCR pipeline; the NEXT task uses dedup+scroll
  instead.
- [x] **DONE** Split documented `daily_rank` workflow into
  `new_id_collector/daily_rank.py` (2026-07-11). `run_daily_ranking()` delegates
  to `DailyRankController`; `run_daily_ranking_backup()` kept for rollback.
- [x] **DONE** (2026-07-11) daily_rank TWO-PASS redesign per user's idea, to
  avoid fragile mid-walk position recovery. Pass 1 walks ranks 1..N, detects
  LIVE accounts by the avatar pink ring (`rank_avatar_is_live`, threshold 0.15;
  verified 0.0 non-live vs 0.25-0.33 live on rows) and SKIPS them; pass 2
  processes the deferred live ranks (tap enters their room, read username).
  Replaced the sticky-host-row recovery with `reestablish_board()` (reopen +
  scroll-top + reset). Offline tests updated:
  `test_two_pass_defers_live_then_collects`. NOTE: still blocked by the flaky
  Back close (NEXT task) and by podium live-detection.
- [x] **DONE** (2026-07-11) daily_rank chip fix: `ensure_daily_ranking_chip()`
  taps the "Bảng xếp hạng hằng ngày" SUB-CHIP by COORDINATE (187,680 on
  720x1600; not XML-readable) and is always called after opening, so a board
  opened from a level pill switches to the global daily list instead of the tier
  list. Config: `daily_chip_x/y_percent`, `daily_chip_wait_seconds`.

## Reliability follow-ups

- [x] **DONE (device 2026-07-12)** Two daily_rank walk fixes after live runs:
  (1) `post_podium_visible_start` 6->7 for R9JR207306J — with the 26% clear-podium
  travel the first uniform row is rank 7, not 6; the old value made "rank 7" tap
  the real rank 8 and SKIP the real rank 7 (user watched: real rank7=zeno,
  tool read rank8=tsonacc3 as rank7). (2) `reestablish_top_scrolls`=8 —
  after a room-entry the reopen (esp. via fallback pill) landed the board scrolled
  DOWN (device showed ranks 14-19) because scroll_to_top only scrolled once with
  unknown anchor; reestablish now scrolls up aggressively (over-scroll at top is a
  no-op). board_signature verify CONFIRMED working on device (match=0.73 -> OK
  after each reopen). REMAINING REALITY: the daily board churns fast and often has
  many live accounts near the top (run A: 7/8 collected; run B: 4/8 because
  ranks 4,5,7,8 were live) — with pass2 disabled those are deferred/Missing. This
  is board state, not a code bug; feed stays the reliable ID path.
- [x] **SUPERSEDED** Reduce podium->rows scroll overshoot that skipped ranks 8-11
  (2026-07-12). User saw: processing rank 6,
  the single clear-podium swipe jumped to ~rank 12. `scroll_clear_podium` now
  saves `data/live_crawler_<device>_afterclear.png` + logs the travel % so the
  operator can set `post_podium_visible_start` from the actual landing.
  R9JR207306J `clear_scroll_end_y_percent` reduced 38 -> 60 (travel 48% -> 26%,
  biased to undershoot; overlap+dedup re-read a row, overshoot skips permanently).
  Calibration loop documented in docs/DAILY_RANK_TEST_PLAN.md. Test hermeticity:
  `patched_android()` now also stubs `android.screenshot`. NOTE: exact
  end-percent + `post_podium_visible_start` must be confirmed with the afterclear
  screenshot on device.


- [x] **DONE** (2026-07-11) Add daily_rank trace/test-plan instrumentation for
  real-device calibration. `new_id_collector/daily_rank.py` now writes
  `data/daily_rank_trace_<device>.jsonl`; `docs/DAILY_RANK_TEST_PLAN.md`
  documents the safe max 15 -> max 30 sequence.
- [ ] **NEXT** Free `R9JR207306J` from the active scanner worker, then run the
  daily_rank max-15 calibration command and inspect trace/state/screenshot before
  attempting max 30.
- [ ] **BLOCKED** The first max-15 calibration attempt stopped safely because
  seed `fvgowsjlisvd4g` was not live. Need a currently-live seed account, or
  explicit approval to use a feed-based method to find one.
- [x] **DONE** Document daily_rank code map for joint debugging:
  `docs/DAILY_RANK_CODE_MAP.md`.
- [x] **DONE (offline; device test pending)** Fix stale/duplicate recovery after
  rank 7 observed with seed `vanha_1626` (2026-07-12). Root cause in the device
  trace: after a stale-panel duplicate the blind re-tap fell into the seed's OWN
  live room and kept reading the seed, cascading into empty reads for ranks 9-12.
  Fix in `daily_rank.py::pass1_collect_non_live`: a duplicate now escalates —
  `board_lost = (surface == "room") or (retries >= 2)` calls
  `reestablish_board()` (reopen the global board from the top + reset detector +
  re-tap the SAME rank) instead of only `force_close_panel()`. A room-surface
  duplicate reestablishes immediately; a repeating panel duplicate escalates on
  the 2nd try. Emits `board_lost_recover` trace events. Offline test:
  `tests/test_pass1_board_lost_dup_reestablishes_board`. Real max-15 run then
  improved coverage from ~7 to 10/15 but still ended stuck in a live room.
- [x] **DONE (offline; device test pending)** Bound + smarten daily_rank recovery
  (2026-07-12) after the 10/15 run. Three offline-safe additions in
  `daily_rank.py::pass1_collect_non_live`:
  (1) `_try_reestablish()` caps board reopens at `max_reestablish_per_run`
  (default 6) and stops pass 1 cleanly when spent, so the run degrades instead of
  churning room->reopen forever (`reestablish_budget_exhausted` trace);
  (2) `navigator.in_live_room()` (XML room-header check) turns a `surface=none`
  read that is actually IN a room into a reopen instead of re-tapping a dead
  coordinate (`none_in_room` trace); (3) a `surface=room` read equal to the seed
  is rejected as host-room drift, not stored under the rank (`seed_room_drift`
  trace). Tests: `test_pass1_seed_room_drift_not_collected`,
  `test_pass1_none_in_room_reestablishes`, `test_pass1_reestablish_budget_stops_run`.
  HONEST LIMIT: XML cannot positively confirm the Lynx board is open (only that
  we are in a room), so fully verified reopen needs a per-device screenshot
  board-signature (see next item). daily_ranking stays best-effort; `feed` is the
  reliable ID path. Validate on the next real max-15 run.
- [x] **DONE (scaffold; needs device calibration)** Screenshot board-signature
  verification (2026-07-12). `LiveCrawler.board_open_verified()` samples a
  screenshot ROI and checks it matches a calibrated board appearance (color-match
  ratio, optional luminance-variance gate) to reject a live-room frame;
  `reestablish_board()` now retries reopen up to `verify_attempts` until verified.
  Config: `ranking.board_signature` (DISABLED by default → `board_open_verified()`
  returns True and behavior is unchanged). Pure stats in
  `LiveCrawler.region_signature_stats` (unit-tested with a fake image, no PIL).
  Calibration tool: `python -m new_id_collector.calibrate_board_signature
  --device SERIAL --label board|room` (DB-free, read-only screencap) prints
  mean_rgb / variance / match_ratio and a starter config block. Tests:
  `test_region_signature_stats_pure`, `test_board_open_verified_decision`,
  `test_reestablish_board_verifies_reopen`. TO ACTIVATE: run the calibration tool
  on the board and on a room, set `expected_rgb`/`color_tolerance`/
  `min_match_ratio` (and optionally `use_variance`+`max_variance`) plus
  `enabled=true` under `devices.<SERIAL>.ranking.board_signature` in
  `data/live_crawler_device_settings.json`, then re-run the max-15 test.
- [x] **DONE (calibrated on device 2026-07-12)** Calibrated + ENABLED
  `board_signature` for `R9JR207306J`. Measured on real screenshots (default ROI
  6/40/88/8%): BOARD match=0.728 var=1290 vs ROOM(PK) match=0.103 var=6085 —
  clean separation. Config written to
  `devices.R9JR207306J.ranking.board_signature`: `expected_rgb=[245,245,245]`
  (pure white, NOT the mean — the sheet is bright white; mean is pulled down by
  the yellow chip), `color_tolerance=26`, `min_match_ratio=0.35`,
  `use_variance=false` (match alone separates 6.6x; avoids false-negatives on
  scrolled boards), `verify_attempts=2`. Verified via the saved PNGs:
  board_open_verified True on board / False on room. Only affects daily_ranking
  reopen; feed/scanner unaffected. NEXT: real max-15 daily_ranking run, watch
  `board_unverified` traces stay rare and coverage past rank 7 improves.
- [ ] **PLANNED** Re-enable/calibrate live-row pass2 only after pass1 keeps the
  Daily ranking board stable. Current default is `process_live_pass2=false`, so
  live ranks are deferred instead of forcing risky live-room recovery.
- [ ] **PLANNED** Track swipe success counts in the final crawler summary
  (attempt 1/2/3 and reseed count) instead of calculating them from logs.
- [ ] **PLANNED** Consider a stronger room fingerprint only if nickname-based
  verification produces a demonstrated false result. Candidate signals:
  nickname, header text, viewer count, and a small screenshot-region hash.
- [ ] **PLANNED** Calibrate and add an entry in
  `data/live_crawler_device_settings.json` for each new Android serial rather
  than changing defaults based on one device.
- [ ] **PLANNED** Review the profile-panel close confirmation if future logs show
  swipes being captured by an unclosed overlay.

## Preserve unless clearly broken

- [ ] **HOLD** Existing chest/bag staged detection and false-positive controls.
- [ ] **HOLD** Chest-session deduplication and Telegram alert decisions in
  `server/scheduler.py` and `server/routes/jobs.py`.
- [ ] **HOLD** Worker heartbeat and 90-second job-lock extension behavior.
- [ ] **HOLD** Group scan intervals and automatic promotion/downgrade behavior.
- [ ] **HOLD** PostgreSQL function `sp_add_discovered_account` semantics.
- [ ] **HOLD** Existing Windows runner files unless a startup bug is reproduced.

## Required safety checklist for future changes

- [ ] Read the directly related files before editing.
- [ ] Do not restart or broadly refactor the project.
- [ ] Do not introduce a second database engine or duplicate database layer.
- [ ] Ask before destructive PostgreSQL operations.
- [ ] Never hardcode or print secrets from `.env`.
- [ ] Do not run scanner and crawler on the same device simultaneously.
- [ ] Use safe, idempotent migrations for schema/data-label changes.
- [ ] Compile changed Python files and run targeted tests.
- [ ] State exactly which files changed and whether PostgreSQL was affected.
