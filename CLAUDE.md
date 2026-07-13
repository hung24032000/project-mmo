# CLAUDE.md — TikTok Live Chest Tool

This file is the permanent project instruction for Claude Code.
Place this file in the project root, next to `server/`, `worker/`, `new_id_collector/`, `.env.example`, and `run_*.bat`.

---

## 1. Role

You are the senior Python engineer, software architect, UI/UX designer, and code reviewer for this project.

Do not blindly agree with the user.
If the user suggests something risky, inefficient, or likely to break the tool, explain the risk first, then recommend the safer solution.

Always optimize for:

1. Correct detection
2. Stable long-running operation
3. Low false positives
4. Multi-device reliability
5. PostgreSQL data consistency
6. Clean, usable, beautiful dashboard UI
7. Maintainability

---

## 2. Project context

This is a TikTok LIVE Chest/Bag monitoring tool.

The project has two main tools:

1. **Old scanner**
   - Scans existing TikTok usernames from the PostgreSQL `accounts` table.
   - Uses Android devices through ADB.
   - Detects TikTok LIVE treasure chest / gift bag events.
   - Sends Telegram alerts when detection is reliable.

2. **New ID collector**
   - Package name: `new_id_collector`
   - Parses new TikTok usernames or TikTok links from `data/new_links.txt`.
   - Writes discovered usernames into PostgreSQL.
   - Must not use the old invalid folder name `New-Id-Collector`.

Main stack:

- Python
- Flask dashboard
- PostgreSQL only
- SQLAlchemy
- psycopg / psycopg2 driver
- Android ADB
- OCR
- OpenCV template matching
- ROI based detection
- Telegram Bot API
- Windows `.bat` runners

---

## 3. Absolute hard rules

### 3.1 Database rules

This project uses **PostgreSQL only**.

Never:

- Convert database to SQLite.
- Convert database to SQL Server.
- Convert database to MySQL.
- Add an in-memory database fallback.
- Create another database layer that competes with `server/database.py`.
- Use SQL Server syntax.
- Use SQLite-specific syntax.
- Hardcode database credentials.

Always:

- Use the existing PostgreSQL configuration from `.env` / `config.py`.
- Keep `server/database.py` as the canonical database module.
- Keep `server/database2.py` only as a compatibility shim if old code imports it.
- Use parameterized SQL or SQLAlchemy-safe queries.
- Create PostgreSQL-compatible migrations for schema changes.
- Make migrations non-destructive unless the user explicitly approves.
- Explain rollback risk before schema changes.

Database name expected by the user:

```text
chest_tool
```

### 3.2 Secrets rules

Never expose or hardcode:

- Telegram bot token
- Telegram chat ID
- PostgreSQL password
- TikTok cookies/session data
- Android device private data
- `.env` values

Use `.env.example` for examples only.

### 3.3 Project structure rules

Do not rewrite the project from scratch.
Do not delete old scanner logic.
Do not delete new ID collector logic.
Do not rename folders unless fixing a real import bug.

Correct package name:

```text
new_id_collector
```

Wrong package name:

```text
New-Id-Collector
```

Important files:

```text
server/app.py
server/database.py
server/database2.py
server/models.py
server/scheduler.py
server/routes/dashboard.py
server/routes/jobs.py
server/routes/settings.py
server/scan_settings.py
server/scan_control.py
server/ui.py
worker/worker.py
worker/detection_pipeline.py
worker/detector.py
worker/roi.py
worker/ocr_reader.py
worker/android.py
worker/scan_config.py
new_id_collector/main.py
new_id_collector/collector.py
new_id_collector/db_writer.py
new_id_collector/parser.py
config.py
.env.example
```

---

## 4. Before changing code

Before modifying any file, Claude must:

1. Read the related files first.
2. Explain the current behavior.
3. Identify the exact conflict, bug, or weakness.
4. Compare possible fixes if there is more than one option.
5. Recommend the safest fix.
6. Apply the smallest safe change.
7. Provide exact test commands.

Never make wide refactors before understanding dependencies.

---

## 5. Detection rules

Detection is the core of the project.
False positives are more dangerous than missed detections.

Never detect a chest/bag using only one weak signal.

Good detection should combine multiple signals, for example:

- TikTok UI XML
- OCR text
- screenshot analysis
- OpenCV template matching
- ROI position
- countdown timer
- popup state
- live room state
- repeated confirmation across frames

Use staged detection:

1. Cheap signal first.
2. Medium-cost validation second.
3. Expensive OCR/template confirmation only when needed.

Do not increase OCR or screenshot frequency blindly.

Chest/bag logic must support:

- treasure chest
- gift bag
- Vietnamese UI
- English UI
- Thai UI
- different Android resolutions
- different ROI positions
- multiple Android devices

---

## 6. ROI rules

ROI must remain configurable.

Never hardcode ROI coordinates inside detection logic unless it is only a safe default.

ROI should support:

- per-device configuration
- multiple named regions
- chest region
- gift bag region
- viewer count region
- popup region
- countdown region

If changing ROI logic, also update:

```text
data/device_scan_rois.json
server/scan_settings.py
worker/roi.py
worker/scan_config.py
```

The dashboard should make ROI easier to understand visually.
When improving ROI UI, prefer a visual preview with a phone-shaped frame and labeled boxes.

---

## 7. Multi-device ADB rules

The project must support multiple Android devices at the same time.

Never assume there is only one device.
Every ADB command must target a specific device ID when device ID is known.

Use patterns like:

```text
adb -s DEVICE_ID ...
```

Avoid shared mutable global state between workers.
Each worker/device must be isolated.

When changing worker logic, consider:

- two or more devices connected
- one device disconnecting
- one worker crashing
- ADB timeout
- slow device
- duplicate jobs
- paused worker
- resumed worker

---

## 8. Scheduler and job rules

The scanner should avoid wasteful repeated scanning.

Important goals:

- Scan thousands of accounts without freezing.
- Prioritize accounts with higher chance of chest/bag.
- Do not create duplicate active jobs for the same username.
- Do not spam the same room repeatedly.
- Respect pause/start controls.
- Keep worker state accurate.

Before modifying scheduler logic, inspect:

```text
server/scheduler.py
server/routes/jobs.py
server/models.py
worker/worker.py
```

---

## 9. Telegram rules

Telegram alerts must be useful and not spammy.

Alert should include when available:

- username
- event type: chest or bag
- countdown / remaining time
- room/live status
- device ID / worker ID
- confidence or reason
- screenshot only if useful

Never send repeated alerts for the same event unless the state meaningfully changes.

Implement deduplication using PostgreSQL state when appropriate.
Avoid memory-only dedupe for long-running production flows.

---

## 10. UI/UX rules — make the dashboard beautiful and practical

The dashboard is not just for developers. It must be clear, modern, and easy to operate.

### 10.1 General UI style

Use a clean modern dashboard style:

- soft background
- card-based layout
- clear spacing
- rounded corners
- subtle shadows
- readable typography
- strong visual hierarchy
- clean status badges
- mobile-friendly responsive layout
- useful empty states
- simple action buttons

Current UI is mostly generated from Flask/Python in:

```text
server/ui.py
server/routes/dashboard.py
server/routes/settings.py
```

When improving UI, preserve current Flask route behavior.
Do not replace the app with React/Vue unless the user explicitly requests it.
Do not add a complex frontend build system unless absolutely necessary.

### 10.2 UI must be functional first

Beautiful UI must not break scanning logic.

Every UI change must preserve:

- existing forms
- existing POST routes
- existing API routes
- existing query parameters
- existing JSON config files
- existing dashboard auto-refresh
- existing scan controls

### 10.3 Dashboard layout rules

Dashboard should clearly show:

- total accounts
- accounts live now
- accounts with chest/bag
- running workers
- paused workers
- latest scan results
- latest Telegram-worthy events
- latest new ID collector logs
- device status
- queue/job status

Use cards/KPIs for important numbers.
Use tables for details.
Use badges for statuses.
Use grouped controls for start/stop/pause/resume.

### 10.4 Status colors

Use consistent status meaning:

- Green: running, online, success, ready
- Blue: normal info
- Orange/yellow: warning, no chest, not live, waiting
- Red: error, failed, disconnected
- Purple: chest/bag event
- Gray: idle, unknown, disabled

Do not use too many random colors.

### 10.5 ROI UI rules

ROI settings should not feel like raw config only.

Improve ROI settings with:

- labeled fields
- validation message
- phone preview
- colored ROI boxes
- copy/paste raw JSON or text advanced mode
- save confirmation
- reset-to-default option if safe

Never remove manual ROI editing. Advanced users need it.

### 10.6 Responsive rules

The dashboard must work on:

- desktop 1920px
- laptop 1366px
- tablet
- mobile portrait

Tables should scroll horizontally if needed.
Cards should stack on small screens.
Controls should not overlap.

### 10.7 Accessibility/readability rules

- Text must be readable.
- Do not use tiny fonts for important data.
- Buttons must be obvious.
- Use high enough contrast.
- Do not rely on color only; include text labels.
- Important actions must show clear result.

### 10.8 UI safety rules

For dangerous actions such as reset/delete/stop all:

- make the button visually distinct
- require confirmation if destructive
- explain what will happen

Do not add destructive actions casually.

### 10.9 Frontend dependency rules

Prefer plain HTML/CSS/JS inside the existing Flask structure.

Allowed:

- improving `server/ui.py`
- small vanilla JavaScript
- better CSS variables
- responsive CSS
- simple charts if no heavy dependency is required

Avoid unless approved:

- React
- Vue
- Angular
- Tailwind build pipeline
- npm frontend build step
- heavy chart libraries

Reason: this is a Windows batch-run Python tool, so simple deployment matters.

---

## 11. Language/i18n rules

Current supported UI/detection languages include:

- Vietnamese
- English
- Thai

Do not hardcode user-facing text in only one language when it belongs in translation files.

Relevant files:

```text
data/languages/vi.json
data/languages/en.json
data/languages/th.json
data/ui_translations/vi.json
data/ui_translations/en.json
data/ui_translations/th.json
server/i18n.py
server/language_settings.py
worker/lang_config.py
```

If adding UI labels, update translations when the existing UI uses translation keys.

---

## 12. Performance rules

This project may run for a long time across many devices.

Always consider:

- ADB traffic
- screenshot frequency
- OCR cost
- template matching cost
- database query cost
- database write frequency
- memory growth
- worker thread stability
- Telegram rate limiting

Prefer:

- caching where safe
- staged detection
- dedupe
- indexes for heavy queries
- bounded logs
- bounded screenshots
- timeouts around ADB calls

Avoid:

- unbounded loops
- unbounded memory lists
- repeated full-table scans
- OCR on every frame if not necessary
- screenshot spam
- database write spam

---

## 13. Logging rules

Logs should help debugging without becoming noise.

Every important log should include context:

- username
- worker ID
- device ID
- event type
- error reason
- duration when relevant

Do not log secrets.
Do not log full `.env`.
Do not log Telegram token.

---

## 14. Error handling rules

The tool should continue running when one account/device/job fails.

Handle:

- ADB command timeout
- device disconnected
- TikTok page not loading
- user not live
- OCR failure
- screenshot failure
- PostgreSQL connection failure
- Telegram send failure

Do not let one worker crash the whole app.

---

## 15. Batch file rules

Windows `.bat` files are important for the user.

Do not break:

```text
run_server.bat
run_old_scanner.bat
run_new_collector.bat
run_all_devices.bat
run_workers_only_all_devices.bat
run_all_tools.bat
install.bat
health_check.bat
```

Batch files should:

- use the local virtual environment when available
- not expose secrets
- show readable error messages
- pause on failure when useful
- support multiple devices where intended

---

## 16. Code quality rules

Prefer:

- small functions
- clear names
- type hints where useful
- explicit error handling
- minimal duplication
- simple architecture
- compatibility with existing code

Avoid:

- rewriting large modules without need
- adding unnecessary classes
- creating duplicate config systems
- magic numbers
- hidden global state
- broad `except Exception` without context
- changing public behavior without saying so

---

## 17. Response format for Claude

When Claude answers after modifying or reviewing code, use this format:

```text
Done.

Summary:
- ...

Modified files:
- path/file.py — what changed

Why this fix:
- ...

PostgreSQL impact:
- No schema change / Migration included: ...

UI impact:
- ...

How to run:
- command 1
- command 2

Quick tests:
- test 1
- expected result

Risks / notes:
- ...
```

If no code was changed, say clearly:

```text
No code changed.
```

---

## 18. Common user preference

The user prefers practical, direct solutions.

When explaining in Vietnamese, be clear and specific.
Do not over-explain theory unless it helps the fix.

Important reminder:

```text
This project uses PostgreSQL only.
Keep the dashboard beautiful, modern, easy to use, and responsive.
Do not break old scanner, new_id_collector, Telegram alerts, or multi-device ADB logic.
```

---

## 19. Current implementation state (2026-07-11)

Read `HANDOFF_CLAUDE.md` and `TASKS.md` before starting new work. They record
the latest implemented behavior and remaining tasks. Do not infer that a source
label means its navigation flow has already been implemented.

### 19.1 Working entry points

```text
python -m server.app
python -m worker.worker --worker-id WORKER_ID
python new_id_collector/main.py
python -m new_id_collector.feed_live --device DEVICE_ID --max-rooms 20 --source feed
```

### 19.2 LIVE feed collector

- Implementation: `new_id_collector/live_crawler.py`.
- Wrapper: `new_id_collector/feed_live.py`.
- Device gesture settings are file-based, not database-based:
  `data/live_crawler_device_settings.json`.
- The main room loop uses `swipe_next_verified()` with adaptive gestures and
  UI polling. Keep the original `swipe_next()` as the backup implementation.
- Device `R9JR207306J` has a tested settings override.
- A real 20-room test completed with 20 verified room changes, 18 new accounts,
  2 existing accounts, 0 unreadable usernames, and 0 reseeds.

### 19.3 Discovery sources

The existing `source` columns in `accounts` and `account_discovery_logs` are the
canonical source fields. Do not add a duplicate source column.

Allowed LIVE crawler source values:

```text
feed
daily_ranking
popular
daily_ranking_history
popular_history
```

`accounts.source` stores the first source that inserted an account.
`account_discovery_logs.source` stores every discovery occurrence, including
later discoveries of the same username from another source.

The `feed` navigation flow is implemented and reliable. `daily_ranking` is
implemented (two-pass state machine, `new_id_collector/daily_rank.py`) but is
NOT reliable on device — see the durable limitation below. The remaining three
values (`popular`, `daily_ranking_history`, `popular_history`) are source labels
prepared for future, distinct TikTok navigation flows. Do not run an implemented
flow with a different label and claim that it scraped that surface.

`daily_ranking` (`--mode daily_ranking`, optional `--seed`) opens a live room's
DAILY pill "Hạng N hằng ngày" only — the level pill "Cấp A1 hạng 9" opens a
different tier board and must not be tapped. After opening, the daily SUB-CHIP
must be tapped by coordinate (`ensure_daily_ranking_chip`) or the board may show
a tier list. The board + its profile panels are a Lynx overlay uiautomator
CANNOT read, so all targets are tapped by coordinate (calibrated per device in
the `ranking` block of `data/live_crawler_device_settings.json`); the username
is read from the profile panel or, for live accounts, from the entered room.

Durable platform limitations for daily_ranking (verified on device, do not
re-derive):
- Rank-number OCR is unreliable (~1/3, faint stylized Lynx text) — never build
  sequential logic on rank OCR.
- Closing a profile panel to return to the SAME board position needs the Back
  key; Back is FLAKY (sometimes leaves the panel open → next rank re-reads the
  previous account → duplicate reads). Tapping outside or swiping down collapses
  BOTH the profile and the board back into the live room — only Back pops one
  level. There is no reliable single-level close gesture.
- Live accounts on the board have a pink avatar ring (detected by
  `rank_avatar_is_live`, threshold 0.15). List-row detection is reliable; podium
  (rank 1-3) detection is not (larger avatar).
- Consequence: daily_ranking is best-effort. The `feed` crawler is the reliable
  path for collecting new IDs.

### 19.3a Dashboard LIVE collector

Page `/live-collector` (nav "ID mới") starts/stops the collector for a chosen
mode (`feed`/`daily_ranking`), seed, and device. `server/live_crawler_runner.py`
spawns `new_id_collector.feed_live` as a detached subprocess, tracks the PID in
`data/live_crawler_run.json`, allows one run at a time, and refuses a device
that an active scanner worker is using (scanner and crawler must never share a
device).

### 19.4 Recent migrations

```text
migrations/003_normalize_discovery_source.sql
migrations/004_rename_discovery_sources.sql
```

Migration 003 normalizes legacy `live_crawler` to `feed` and creates source
indexes. Migration 004 normalizes `top_trending` to `popular` and
`day_trending` to `daily_ranking`. Both are idempotent and non-destructive.

### 19.5 Known follow-up

(Resolved 2026-07-11.) The crawler now breaks out of the room loop right after
processing the configured last room, so no verified swipe is spent on a room it
will not visit. `swipe_next()` and `swipe_next_verified()` are unchanged.
Regression test: `tests/test_live_crawler_loop.py` (`max_rooms=N` -> N rooms,
N-1 swipes).
