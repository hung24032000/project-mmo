# AGENTS.md

## Purpose

This file is the shared rulebook for all AI assistants working on this project, including Claude, Codex, and any future coding agent.

It defines project facts, safety boundaries, workflow rules, and handoff rules. Agent-specific files such as `CLAUDE.md`, `CODEX_HANDOFF.md`, `HANDOFF_CLAUDE.md`, and `TASKS.md` may add details, but they must not contradict this file.

## Project Context

This is the existing TikTok Chest Tool project.

Main goals:

- Scan TikTok Live using Android ADB.
- Detect TikTok chests/bags using ROI, OCR, UI reading, and/or template matching.
- Store accounts, jobs, workers, scan results, chest states, and discovery logs in PostgreSQL.
- Support multiple Android devices and workers.
- Support configurable ROI per default/device/worker.
- Send Telegram alerts only when a valid chest/bag condition is met.
- Keep old scanner behavior and new-ID collection logically separated.

Main database:

```text
PostgreSQL
Database name: chest_tool
```

Important tables:

```text
accounts
jobs
workers
scan_results
chest_states
account_discovery_logs
```

## Actual Project Structure

Use the real current structure:

```text
config.py                         shared environment and detection configuration
server/                           Flask server, SQLAlchemy DB, scheduler, routes, UI
worker/                           ADB scanner and detection pipeline
new_id_collector/                 file collector plus LIVE-feed crawler
migrations/                       PostgreSQL migrations
data/                             runtime JSON, inputs, logs, screenshots, UI dumps
templates/                        OpenCV chest/bag template images
run_*.bat                         Windows launchers
health_check.py                   configuration/database health check
```

There is no active `old_scanner/` package in the inspected project. The old scanner function is implemented by `server/` plus `worker/`.

Do not create new top-level folders such as `old_scanner/`, `shared/`, or `scanner/` just because older notes mention them. Map requested behavior to the existing `server/`, `worker/`, `new_id_collector/`, and `config.py` structure unless the user explicitly approves a refactor.

## Actual Entry Points

Known entry points:

```text
Server:              python -m server.app
Worker:              python -m worker.worker --worker-id WORKER_ID
File collector:      python new_id_collector/main.py
LIVE-feed collector: python -m new_id_collector.feed_live
Multi-device start:  run_all_devices.bat
Dashboard:           http://127.0.0.1:5050/dashboard
```

Do not launch the app, control devices, or send Telegram messages unless the user explicitly asks.

## Shared Role For AI Agents

Every assistant working on this project must act as a careful software engineer, not a blind code generator.

When given a task:

1. Read the relevant handoff and rule files first.
2. Inspect only the files needed for the task.
3. Preserve existing architecture and behavior unless the user approves a larger change.
4. Prefer small, reversible, maintainable edits.
5. Identify risky assumptions before changing code.
6. Do not hide uncertainty. State what was verified and what was not.
7. Save tokens by avoiding unrelated logs, screenshots, caches, generated data, and large runtime files.

## Required Files To Read At Session Start

At the start of a new Claude or Codex session, read these project-root files first if present:

```text
AGENTS.md
CLAUDE.md
HANDOFF_CLAUDE.md
TASKS.md
CODEX_HANDOFF.md
```

Do not read the whole project by default. Use the handoff files to choose the narrow file set for the current task.

## Claude And Codex Handoff Workflow

Use this sequential workflow when switching between Claude and Codex:

```text
Claude analyzes or plans
Claude creates/updates CODEX_HANDOFF.md
Codex reads AGENTS.md + handoff files
Codex performs the approved inspection or implementation
Codex updates HANDOFF_CLAUDE.md + TASKS.md + CODEX_HANDOFF.md if needed
Claude reads the updated handoff and continues
```

Claude should use `CODEX_HANDOFF.md` to assign a precise task to Codex.

Codex should treat `CODEX_HANDOFF.md` as the current task assignment, but must still follow `AGENTS.md` and the user's latest instruction.

Before ending a session, the active assistant should update the handoff files so the next assistant can continue without old chat context.

## Source Of Truth Priority

If files disagree, use this priority order:

1. The user's latest direct instruction.
2. `AGENTS.md` safety and project rules.
3. `CODEX_HANDOFF.md` for the current Codex task.
4. `HANDOFF_CLAUDE.md` for current project state.
5. `TASKS.md` for pending work.
6. `CLAUDE.md` for Claude-specific behavior.
7. Older chat history or informal notes.

If there is a contradiction that affects code, database, ADB, Telegram, or data safety, stop and ask the user before proceeding.

## Safety Boundaries

Do not perform these actions without explicit user approval:

- Run destructive SQL: `DROP`, `TRUNCATE`, mass `DELETE`, destructive `UPDATE`.
- Run migrations or schema-changing SQL.
- Change column types or timestamp strategy.
- Delete files or folders.
- Clear logs, screenshots, captures, queues, or runtime data.
- Control Android devices with ADB.
- Send Telegram messages.
- Kill processes.
- Restart the full project.
- Edit `.env` or expose secrets.
- Rewrite or reorganize large parts of the project.

Allowed without approval when relevant:

- Read files.
- Search files with `rg`.
- Inspect configuration without printing secrets.
- Run Python compile checks after approved code edits.
- Run safe read-only SQL only if the user has approved live DB inspection.

## Database Rules

This project uses PostgreSQL.

Do not:

- Switch to SQLite.
- Use SQL Server syntax.
- Create a separate database for the collector.
- Drop or delete existing data.
- Assume migrations have been applied to the live database without checking.

Important database facts:

- `server/database.py` builds and enforces a PostgreSQL SQLAlchemy connection.
- `server/database2.py` is a compatibility shim.
- Migrations are under `migrations/`.
- `accounts` may contain both `"group"` and `group_name`.
- If `"group"` is used in raw SQL, quote it as `"group"`.
- Prefer `group_name` for new application logic when safe.
- Some existing logic intentionally uses `coalesce(group_name, group)`.
- `new_id_collector/db_writer.py` tries `sp_add_discovered_account` first, then falls back to ORM behavior on SQLAlchemy errors.

Do not change database behavior without understanding the live schema and current data.

## Timestamp And Timezone Rules

Be careful with time handling.

Current inspected behavior:

- `data/time_settings.json` sets the project time offset, currently expected to be UTC+7.
- `server/time_utils.utc_now()` is misleadingly named.
- `utc_now()` returns configured local time with timezone information stripped.
- Models use SQLAlchemy `DateTime`.
- Migration 001 uses PostgreSQL `TIMESTAMP`/`LOCALTIMESTAMP` style behavior.

Do not convert one module to aware UTC datetime in isolation. That can corrupt scheduling, worker heartbeat, scan timing, `next_scan_at`, `last_seen`, and `hot_until`.

Before changing time logic, inspect:

```text
server/time_utils.py
server/models.py
server/scheduler.py
server/routes/jobs.py
worker/worker.py
data/time_settings.json
migrations/
```

If a real UTC migration is desired, propose a coordinated plan first and wait for approval.

## Scanner And Worker Rules

The old scanner behavior lives across:

```text
server/scheduler.py
server/routes/jobs.py
worker/worker.py
worker/detection_pipeline.py
worker/detector.py
worker/ocr_reader.py
worker/ui_reader.py
worker/roi.py
server/models.py
```

Preserve scanner behavior unless the task specifically targets it.

Do not:

- Break job claiming/reporting.
- Break worker heartbeat.
- Hardcode one worker ID.
- Hardcode one Android device.
- Change scan cadence without checking scheduler and config together.
- Send alerts for rooms without a confirmed chest/bag.

## ROI And Device Rules

ROI configuration is not a single hardcoded rectangle.

Actual ROI stack:

```text
config.py
server/scan_settings.py
worker/worker.py
worker/scan_config.py
worker/roi.py
data/device_scan_rois.json
```

Rules:

- Support default, per-device, and per-worker ROI settings.
- Preserve existing ROI parsing format: `name,x,y,w,h`.
- Preserve percentage coordinate support if present.
- Verify worker IDs and device IDs before blaming detection coordinates.
- Do not hardcode one device ID or one ROI.
- Do not read screenshot/capture files unless the task requires visual/OCR analysis.

Known device examples:

```text
R9JR207306J
d95ed9da
```

## Countdown Rules

Older notes mentioned a 90-second rule, but the inspected archive defaults to 120 seconds.

Before changing this behavior, inspect:

```text
config.py
server/scheduler.py
server/models.py
worker/detection_pipeline.py
```

Do not silently change 120 seconds to 90 seconds. If the user wants 90 seconds, implement it deliberately through configuration and update documentation/handoff files.

## New-ID Collector Rules

The project has two new-ID collection modes:

```text
new_id_collector/main.py       file collector from data/new_links.txt
new_id_collector/feed_live.py  LIVE-feed Android crawler
```

Both write through:

```text
new_id_collector/db_writer.py
```

Rules:

- The collector adds new usernames/accounts.
- It must not perform deep chest scanning.
- It must not send Telegram notifications by default.
- It must deduplicate usernames safely.
- It must record discovery logs.
- It must not break old scanner behavior.
- The LIVE-feed crawler controls an Android device and must not run on the same device at the same time as scanner.

## Telegram Rules

Do not hardcode or expose:

```text
BOT_TOKEN
CHAT_ID
TELEGRAM_BOT_TOKEN
TELEGRAM_CHAT_ID
DB_PASSWORD
secret
```

Do not send real Telegram messages unless the user explicitly asks.

## File Reading And Token Rules

Save tokens and avoid noisy context.

Before editing:

1. Read handoff files first.
2. Search with `rg`.
3. Open only files directly related to the task.
4. Avoid logs, screenshots, captures, caches, generated files, and large runtime data unless needed.

Usually ignore unless relevant:

```text
__pycache__/
.venv/
venv/
node_modules/
dist/
build/
logs/
screenshots/
captures/
tmp/
temp/
backup/
*.png
*.jpg
*.jpeg
*.mp4
*.avi
*.log
*.db
*.sqlite
```

## Tool Rules

Use:

- `rg` or `rg --files` for search.
- Native shell file readers for inspection.
- `apply_patch` for manual source edits.
- `python -m compileall` for Python syntax checks after approved edits.
- Existing tests only if present and safe.

Do not use ad hoc scripts to rewrite files when a small patch is enough.

Do not print `.env` secrets or full runtime logs into chat.

## Code Change Rules

When editing code:

1. Change as few files as possible.
2. Do not reformat entire files for small logic changes.
3. Do not add dependencies unless necessary.
4. Prefer existing patterns and helper functions.
5. Keep Windows compatibility.
6. Keep PostgreSQL compatibility.
7. Preserve backward compatibility where practical.
8. Update handoff/task files after significant changes.

For risky work, explain:

```text
Goal
Risk
Minimal proposed fix
Files affected
Validation plan
```

Then wait for user approval if the work crosses a safety boundary.

## Validation Rules

Use validation proportional to the change.

Examples:

```text
python -m compileall server worker new_id_collector config.py
python -m pytest
python health_check.py
```

Inspect `health_check.py` before running it, and do not run commands that may expose secrets or touch live services without approval.

For DB, ADB, and Telegram validation, ask first.

## Handoff Update Rules

After a major inspection or implementation, update:

```text
HANDOFF_CLAUDE.md
TASKS.md
CODEX_HANDOFF.md if Codex-specific task state changed
```

Record:

- What was inspected.
- What was changed.
- Why it was changed.
- Commands run.
- Validation result.
- Remaining risks.
- First unfinished task.
- Exact files the next assistant should inspect.

The goal is that the next session can continue without reading old chat history.

## Final Response Rules

After finishing work, report briefly:

```text
Done.

Modified files:
- ...

Commands run:
- ...

Validation:
- ...

Remaining risks:
- ...

Next step:
- ...
```

Do not paste full file contents unless the user asks.

## Important Summary

Always preserve these facts:

```text
This project uses PostgreSQL.
The real scanner is server/ plus worker/.
new_id_collector is separate from scanner.
Do not rewrite the project.
Do not hardcode one device or one ROI.
Do not expose secrets.
Do not run DB/ADB/Telegram/destructive actions without approval.
The current time convention is local-naive UTC+7 through server/time_utils.utc_now().
The current countdown default is 120 seconds unless the user explicitly changes it.
Use handoff files to avoid rereading the whole project every session.
```
