# Project Context

## Project Name

TikTok Live Chest Tool

---

## Project Purpose

This project is a TikTok LIVE monitoring tool.

Its main purpose is to scan TikTok LIVE rooms and detect valuable LIVE events such as:

- Treasure Chest
- Gift Bag

When a valid event is detected, the system can notify the user through Telegram and record the result in the database.

The tool is designed for long-running operation and multi-device scanning.

---

## Core Goals

The main goals of this project are:

1. Detect TikTok LIVE Treasure Chest events accurately.
2. Detect TikTok LIVE Gift Bag events accurately.
3. Reduce false positives.
4. Avoid duplicate alerts.
5. Support multiple Android devices.
6. Support scanning many TikTok accounts.
7. Keep ADB, OCR, screenshot and database usage efficient.
8. Keep the system stable for continuous use.

---

## Current Technology Stack

The project uses:

- Python
- Flask
- PostgreSQL
- Android ADB
- OCR
- OpenCV / image processing
- Screenshot scanning
- UI XML dump
- ROI detection
- Template matching
- Telegram Bot API
- Windows batch scripts

---

## Main System Components

### 1. Web Server

The web server provides the dashboard and control interface.

It is responsible for:

- Managing accounts
- Showing scan status
- Showing workers/devices
- Showing scan results
- Configuring scan settings
- Starting or controlling scanning jobs

The server is expected to be implemented mainly with Flask.

---

### 2. Worker Scanner

The worker scanner is responsible for scanning TikTok LIVE rooms through Android devices.

It may perform tasks such as:

- Opening TikTok profile/live room
- Taking screenshots
- Reading UI XML
- Running OCR
- Checking ROI areas
- Matching templates
- Detecting chest/bag state
- Reporting results back to the system

Workers must support explicit Android device IDs.

---

### 3. Android ADB Layer

The ADB layer communicates with Android devices.

It is responsible for:

- Running ADB commands
- Taking screenshots
- Dumping UI XML
- Tapping/swiping when required
- Opening TikTok links
- Managing device-specific actions

Every ADB command should specify a device ID when multiple devices are used.

---

### 4. Detection Layer

The detection layer is the most important part of this project.

It should detect only valid TikTok LIVE chest/bag events.

Detection may use multiple signals:

- UI XML text
- OCR text
- Screenshot analysis
- Template matching
- ROI position
- Countdown timer
- Popup state
- Live room state

The system should avoid relying on only one weak signal.

A valid detection should preferably be confirmed by multiple independent signals.

---

### 5. PostgreSQL Database

The project uses PostgreSQL.

The database stores project data such as:

- TikTok accounts
- Scan jobs
- Workers
- Devices
- Scan results
- Chest states
- Alert history
- Configuration/state data

The database must not be replaced with SQLite, MySQL, or another database unless explicitly approved.

Schema changes must be safe and should include migration SQL.

---

### 6. Telegram Notification

Telegram is used to notify the user when a valid event is detected.

Notifications should avoid spam.

The system should deduplicate alerts based on signals such as:

- Username
- Event type
- Device ID
- Countdown/time
- Event state
- Recent alert history

Telegram secrets must be stored only in environment variables.

---

### 7. Configuration

Configuration may come from:

- .env
- config.py
- JSON files
- database settings
- device-specific settings

Important configuration areas include:

- ADB device IDs
- ROI coordinates
- OCR settings
- language settings
- Telegram settings
- scan timing
- worker settings
- database connection

Avoid hardcoding values that should be configurable.

---

## Important Detection Requirements

The tool should focus on:

- TikTok Treasure Chest
- TikTok Gift Bag

The tool should ignore:

- Normal gifts
- Likes
- Comments
- Random popups
- Expired events
- Closed chest/bag states
- Unrelated TikTok UI elements
- OCR false matches
- Template false matches

False positive reduction is more important than detecting every possible weak event.

---

## Multi-device Requirements

The project must support multiple Android devices.

Device examples may include:

- R9JR207306J
- d95ed9da

Each worker should be associated with a specific device.

The system must avoid shared global state that can mix results between devices.

---

## Performance Requirements

The project may scan many accounts and run for a long time.

Performance-sensitive operations include:

- ADB commands
- Screenshots
- OCR
- Template matching
- Database writes
- Telegram sending
- Worker scheduling

Preferred detection strategy:

1. Use cheap checks first.
2. Use screenshot/ROI validation only when needed.
3. Use OCR/template matching only for confirmation.
4. Avoid sending duplicate alerts.

---

## Language Support

The project may support multiple TikTok UI languages such as:

- Vietnamese
- English
- Thai

Detection logic should not depend only on Vietnamese text.

Language-specific keywords should be configurable.

---

## Stability Requirements

The project should be stable for long-running usage.

It should handle:

- ADB disconnects
- device offline
- TikTok app lag
- failed screenshots
- failed XML dump
- OCR errors
- database connection issues
- Telegram API failures
- worker crashes

Errors should be logged with enough context for debugging.

---

## What Should Not Be Changed Casually

Do not casually change:

- Database type
- Folder structure
- Batch scripts
- Existing config file format
- Existing worker flow
- Existing API routes
- Existing UI behavior
- Existing detection logic

Any major change must include explanation, risks, and migration plan.

---

## Current Development Direction

The project should evolve toward:

- More accurate chest/bag detection
- Better false-positive prevention
- Better multi-device worker management
- Better Telegram deduplication
- Better logging and debugging
- Better PostgreSQL schema/index usage
- Better documentation
- Cleaner module separation