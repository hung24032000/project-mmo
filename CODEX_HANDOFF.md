# Codex Handoff - TikTok Live Chest Tool

Last updated: 2026-07-11
Prepared by: Claude. Read `AGENTS.md` (shared rulebook), `CLAUDE.md`,
`HANDOFF_CLAUDE.md`, and `TASKS.md` before starting. PostgreSQL only
(`chest_tool`); never expose `.env` values.

---

## 1. Exact current task

Re-implement the `daily_ranking` cycle in `new_id_collector/live_crawler.py`
(`run_daily_ranking` / `process_ranking_target`) to match the AUTHORITATIVE
user-specified cycle in section 1a. The current 3-phase coordinate
implementation (podium + rows 4-6 + scroll-with-empty-batch-stop) does NOT
match it and stops early. Verify on a real device only AFTER user approval.

The current code's core defect vs the spec — the `surface == "room"` path:

- In `process_ranking_target()` (~line 516), when tapping a row enters a live
  account's room (`surface == "room"`), it re-opens the board via
  `open_daily_ranking()` / `enter_ranking_from_feed()` (~line 544), which RESETS
  the board to the TOP. The current outer loop in `run_daily_ranking()` keeps
  scrolling from a wrong position → duplicates → the 2-empty-batch stop fires
  early, so coverage never reaches high ranks. The user's spec (1a) fixes this
  by returning via the daily pill and RESTORING scroll position with the
  "tap the last/sticky row" trick, then continuing from the current rank.

## 1a. User-specified daily_ranking cycle (authoritative)

Recorded verbatim-in-intent from the user (2026-07-11), with two board
screenshots as evidence:

1. Input: any seed username (`--seed`).
2. Enter the seed's live room, then open the DAILY board by tapping the daily
   pill "Hạng N hằng ngày" (regex `RANKING_PILL_RE`; never the level pill
   "League B3 / Cấp ...").
3. Scroll the board to the VERY TOP so rank 1 is visible.
4. Tap ranks strictly sequentially: 1, 2, 3, 4, 5, … up to 99.
5. Each tapped row (INCLUDING podium 1/2/3) is one of two cases:
   a. Account NOT live → the tap opens the profile panel → read the username
      normally (`read_username_after_row_tap` → surface `panel`) → return to the
      board.
   b. Account IS live → the tap JUMPS INTO that streamer's live room. Then:
      - Tap the daily pill "Hạng N hằng ngày" to return to the Daily Ranking
        board (the board reopens at the TOP).
      - Tap the LAST / sticky bottom row (the "99+ <seed> … Send Gift" self row
        visible at the screen bottom) to drag the list back to the CURRENT
        position where that account was standing.
      - Tap the first position again and continue the cycle from that rank.
6. Continue until rank 99, then stop.

Notes / evidence from the two screenshots (720x1600, device R9JR207306J):
- Board has tabs "Daily Ranking" / "Popular LIVE"; a sub-pill "Daily Ranking"
  and "League B3"; "Ranking history" button; then podium 2/1/3 as large cards,
  then list rows 4,5,… ; a sticky bottom self row "99+ Embes… Send Gift".
- Screenshot 1 shows ranks 1-5 (podium 1/2/3 + rows 4,5). Screenshot 2 shows
  ranks 6-10 after scrolling. So each scroll advances ~5 ranks.
- The board is a Lynx overlay uiautomator CANNOT read, so rows/ranks are tapped
  by coordinate; the username is still read from the profile panel (readable).

Ambiguities to CONFIRM on-device before/while coding (do NOT guess):
- Exactly which element is "dòng cuối cùng" and what tapping it does to scroll
  position (the sticky self row shows "Send Gift" — confirm tapping it restores
  list scroll rather than opening a gift dialog; there may be a different last
  visible list row that performs the scroll-restore).
- How to know rank 99 / end-of-board is reached to stop.
- Whether podium taps (1/2/3) reliably enter the room when that streamer is live
  (the spec says yes — same case-b handling).

## 2. Why this task matters

The `daily_ranking` collector is calibrated 100% on the first board screen
(8/8 IDs) but a longer run (`--max-rooms 20`) previously stopped early at ~rank
6 with duplicates. The coverage fix (clear-podium scroll + 2-empty-batch stop)
was added but is unproven beyond mocked tests. Rank-number OCR was already
tested and is UNRELIABLE (~1/3 correct on faint Lynx digits) — do NOT reintroduce
OCR. Verifying the logic (especially the room-reset path) de-risks the change
before the user spends a real device run.

## 3. Files to inspect first (max 6)

- `new_id_collector/live_crawler.py` — `run_daily_ranking` (~548),
  `process_ranking_target` (~516), `enter_ranking_from_feed` (~455),
  `read_username_after_row_tap`, `open_daily_ranking`, `RANKING_PILL_RE` (~97),
  `DEFAULT_DEVICE_SETTINGS["ranking"]` (~77).
- `data/live_crawler_device_settings.json` — `ranking` block incl.
  `clear_scroll_*`, `stop_after_no_unique_batches`, `max_feed_rooms_tried`,
  `R9JR207306J` override.
- `tests/test_live_crawler_loop.py` — existing mocked tests
  (`test_daily_ranking_keeps_scrolling_after_one_duplicate_batch`,
  `test_daily_ranking_stops_after_two_duplicate_batches`).
- `HANDOFF_CLAUDE.md` — section 6 (daily_ranking) and issue 0.

## 4. Safe read-only commands Codex may run

```text
python -m py_compile new_id_collector/live_crawler.py
python -m new_id_collector.feed_live --help
python tests/test_live_crawler_loop.py
```

These do not touch a phone, the database, or the network (the tests mock
`android.*` and `process_ranking_target`). Baseline: the test suite currently
prints "OK: feed loop va daily_ranking duplicate-batch logic deu dat".

## 5. What Codex is allowed to do now (no approval)

- Read any source/config/doc file (avoid large logs, screenshots, XML dumps).
- Run the read-only commands in section 4.
- Write a review with findings and a recommended fix.
- If a CONCRETE correctness bug is confirmed: apply the SMALLEST safe source
  change to `new_id_collector/live_crawler.py`, and add/extend an OFFLINE mocked
  test in `tests/test_live_crawler_loop.py`. Keep the `feed` flow, `swipe_next`,
  `swipe_next_verified`, DB writes, and dedup semantics unchanged. Recompile and
  re-run the offline tests.

## 6. What Codex must NOT do without my (user) approval

- Do NOT run the crawler on a real device (`--device ... --max-rooms N`) or any
  command that controls a phone via ADB (tap/swipe/screencap/uiautomator).
- Do NOT run migrations or any database write / destructive SQL.
- Do NOT send Telegram messages.
- Do NOT start/stop/kill processes or launch the server/workers.
- Do NOT delete files or clean runtime data (`data/*`).
- Do NOT reintroduce rank-number OCR (proven unreliable this session).
- Do NOT edit `AGENTS.md`. Do NOT broadly refactor or reformat files.

## 7. Acceptance criteria

- A written review that explicitly answers: is the `surface == "room"` re-open
  a real defect for sequential coverage? With the concrete failing scenario if
  yes.
- `python -m py_compile new_id_collector/live_crawler.py` succeeds.
- `python tests/test_live_crawler_loop.py` passes (all cases green).
- If a fix was applied: it is minimal, compiles, has an offline mocked test that
  FAILS on the old logic and PASSES on the new logic, and does not alter the
  `feed` flow or DB/dedup behavior.
- No device, database, Telegram, process, or file-deletion actions were taken.
- A clear statement of what still needs a real-device run (and that it needs
  user approval).

## 8. Final report format (Codex must respond exactly like this)

```text
CODEX REPORT

Task:
- [one line]

Review findings:
- room-reset path: [real defect / not a defect] — [failing scenario or why safe]
- other observations: [bullets]

Source changes:
- [exact files + what changed, or "None"]

Tests:
- [commands run + pass/fail]

Remaining / needs user approval:
- [device run + exact command, or other blockers]

Risks / notes:
- [bullets]
```

## 9. Codex implementation update (2026-07-11)

Done offline:

- Added `new_id_collector/daily_rank.py`.
- `new_id_collector/live_crawler.py::run_daily_ranking()` now delegates to the
  new `DailyRankController`.
- Kept `run_daily_ranking_backup()` for rollback.
- Added sticky bottom host-row settings to
  `data/live_crawler_device_settings.json`.
- Updated `tests/test_live_crawler_loop.py` to cover:
  - sequential rank walking;
  - clear-podium scroll before rows 7+;
  - LIVE-row recovery reopening Daily Ranking from the current live;
  - sticky host-row tap during recovery;
  - no home/feed fallback in the live-row recovery helper.

Validation passed:

```text
python -B -m py_compile new_id_collector\daily_rank.py new_id_collector\live_crawler.py tests\test_live_crawler_loop.py
python -B tests\test_live_crawler_loop.py
```

Still pending user approval:

- Real-device ADB test. Start with 5-10 ranks, then 20, then 99 only if stable.
- Do not run while scanner worker controls the same device.
- No PostgreSQL schema migration was added; rank/status details are currently
  recorded in `raw_text` through the existing discovery writer.

## 10. Codex update - traceable daily-rank test plan (2026-07-11)

Implemented for the user's current request:

- `new_id_collector/daily_rank.py` writes
  `data/daily_rank_trace_<device>.jsonl` with rank targets, live checks,
  surfaces, usernames, duplicate/stale markers, failures, and final summary.
- `process_live_pass2` defaults to `false` in ranking settings. Pass 1 now
  collects stable non-live rows and records LIVE rows as deferred. This is a
  calibration mode to avoid losing board context while analyzing screenshots and
  traces.
- `scroll_rank_step` changed from 3 to 2 in defaults and
  `data/live_crawler_device_settings.json` for R9JR207306J.
- `scroll_ranking_next_page()` logs `[rank-scroll]` geometry.
- Added `docs/DAILY_RANK_TEST_PLAN.md`.
- Updated tests; offline validation passed:

```text
python -B -m py_compile .\new_id_collector\daily_rank.py .\new_id_collector\live_crawler.py .\tests\test_live_crawler_loop.py
python -B .\tests\test_live_crawler_loop.py
```

Blocked real-device run:

- `adb devices` showed `R9JR207306J device`.
- `python -m worker.worker --worker-id worker_1_R9JR207306J` was running, so
  daily crawler was not started on that same device.

Next command only after the device is free:

```text
python -u -m new_id_collector.feed_live --device R9JR207306J --mode daily_ranking --seed fvgowsjlisvd4g --max-rooms 15 --room-wait 4
```
