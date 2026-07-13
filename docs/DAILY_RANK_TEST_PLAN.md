# Daily Rank Test Plan

## Goal

Calibrate the `daily_ranking` collector so it can safely collect both:

- non-live ranking accounts that open a profile panel
- live ranking accounts that jump into a LIVE room

The current priority is to make the ranking-board walk stable before enabling
the riskier live-row pass.

## Current safe test mode

- Pass 1 walks ranks top-down.
- Non-live rows are collected immediately.
- Rows detected as LIVE are recorded in `live_ranks` and deferred.
- Pass 2 is disabled by default with `process_live_pass2=false`.
- Every important step is written to `data/daily_rank_trace_<device>.jsonl`.

## Test sequence

1. Run compile and offline mocked tests.
2. Confirm the target Android device is connected.
3. Confirm no scanner worker/crawler is already controlling the same device.
4. Back up or remove only the daily-rank state file for the target device when
   starting a fresh calibration run.
5. Run a small real-device test:

   ```powershell
   python -u -m new_id_collector.feed_live --device R9JR207306J --mode daily_ranking --seed fvgowsjlisvd4g --max-rooms 15 --room-wait 4
   ```

6. Inspect:

   - `data/daily_rank_trace_R9JR207306J.jsonl`
   - `data/daily_rank_state_R9JR207306J.json`
   - `data/live_crawler_R9JR207306J_livecheck.png`
   - crawler stdout/log lines containing `[DAILY_RANK]` and `[rank-scroll]`

7. If rank order and board state are stable at 15, run max 30.
8. Only after pass 1 is stable, enable and calibrate pass 2 live-row handling.

## What to watch

- Whether the screen is still the Daily ranking panel before every tap.
- Whether scroll keeps overlap and avoids skipping visible rows.
- Whether the live-ring detector marks the correct rows.
- Whether duplicate/stale profile panel reads appear.
- Whether any step falls back to Home/For You, multi-host live, or a loading
  sheet.

## Recovery trace events (2026-07-12)

Pass 1 now emits these when it detects it has drifted off the board. Grep the
trace for them after a run:

- `board_lost_recover` (`reason`: `dup_room` / `dup_panel` / `live_row` /
  `seed_room_drift` / `none_in_room`; includes `used`/`budget`) — a bounded board
  reopen happened.
- `seed_room_drift` — a room read equal to the seed was rejected (not stored).
- `none_in_room` — an empty read while a live-room header was visible triggered a
  reopen instead of re-tapping a dead coordinate.
- `reestablish_budget_exhausted` — the run hit `max_reestablish_per_run` and
  stopped pass 1 cleanly instead of churning in a room.
- `board_unverified` — a reopen was NOT confirmed by the screenshot signature
  (only when `board_signature.enabled=true`); reestablish retried or failed.

Success signal for the next run: ranks after 7 are DISTINCT, no long
`surface=none` cascade, and the run ends with a `Completed success=...` summary
rather than stuck in a live room.

## Honest limitation (do not re-derive)

The board is a Lynx overlay uiautomator CANNOT read, so we can positively detect
"we are in a room" (XML room header, `in_live_room()`) but CANNOT positively
confirm "the board is open" from XML. Positively confirming a reopen needs a
screenshot board-signature. That scaffold now EXISTS
(`LiveCrawler.board_open_verified` + `ranking.board_signature`, DISABLED by
default) but must be calibrated per device before it does anything. Until
calibrated+enabled, daily_ranking recovery is best-effort and bounded; `feed`
remains the reliable ID path.

## Calibrate the screenshot board-signature (optional, improves reopen)

Goal: pick a screenshot ROI + expected color that reads HIGH match on the Daily
board and LOW match in a live room, so `reestablish_board()` can confirm a reopen.

1. Device idle, no scanner/crawler on it.
2. Open the Daily board on the phone, then:

   ```powershell
   python -m new_id_collector.calibrate_board_signature --device R9JR207306J --label board
   ```

3. Back out to a plain LIVE room, then:

   ```powershell
   python -m new_id_collector.calibrate_board_signature --device R9JR207306J --label room
   ```

4. Compare the two prints. Set `expected_rgb` ~= the BOARD `mean_rgb`, choose a
   `color_tolerance` giving a high board `match_ratio` and a low room one, set
   `min_match_ratio` between them, and `enabled=true` under
   `devices.R9JR207306J.ranking.board_signature` in
   `data/live_crawler_device_settings.json`. If the colors overlap, also set
   `use_variance=true` and a `max_variance` between the board (low) and room
   (high) variance. Re-run `--label board` / `--label room` to confirm the
   thresholds separate them, then re-run the max-15 test and watch for
   `board_unverified` traces.

## Calibrate the podium -> rows scroll (fixes "skips ranks 8-11")

Symptom: while processing rank 6, the single "clear podium" swipe overshoots and
lands on ~rank 12, so ranks 7-11 are never tapped. That swipe is the podium ->
uniform-rows transition and is the easiest place to overshoot.

Rule of thumb: UNDERSHOOT is safe (overlap + username dedup re-read a row),
OVERSHOOT permanently skips ranks. So bias the swipe SHORT.

Knobs (per device, in `ranking`):
- `clear_scroll_end_y_percent` — HIGHER = shorter swipe = less advance (start is
  `clear_scroll_start_y_percent`, default 86). R9JR207306J was 38 (48% travel,
  overshot to ~12); now 60 (26% travel) as a gentler starting point.
- `post_podium_visible_start` — the rank that is at the TOP uniform row right
  after the clear swipe. MUST match reality or every later rank is mislabeled.
- `scroll_rank_step` — rows advanced per uniform-row scroll (2 = overlap, safer).

Calibration loop (device idle):
1. Run a short daily_ranking test (`--max-rooms 8`).
2. The crawler now saves `data/live_crawler_<device>_afterclear.png` right after
   the clear-podium swipe and logs the travel %. Open that PNG.
3. Read which rank sits at the TOP uniform row:
   - If it is > 7 (still overshooting) -> RAISE `clear_scroll_end_y_percent`
     (shorter swipe) and/or set `post_podium_visible_start` to that rank.
   - If the podium is still visible (undershot) -> LOWER
     `clear_scroll_end_y_percent` a little.
   - Set `post_podium_visible_start` to the rank actually at the top row.
4. Re-run; confirm the `[DAILY_RANK] Saved rank=...` lines cover 7,8,9,... with no
   gap.

## Current blocker

Do not run a real-device daily-rank test while
`worker.worker --worker-id worker_1_R9JR207306J` is controlling the same device.
