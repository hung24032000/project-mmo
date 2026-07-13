"""Bounded retention for worker-generated files under data/.

Every scan writes frame screenshots, OCR crops and UI XML dumps. Without a
retention limit these grow forever and slow the machine down (disk + OneDrive
sync), so old artifacts are pruned by file age. Log files are never touched.
"""

import time
from pathlib import Path

import config

# (folder, glob) pairs that only match per-scan artifacts, never logs/config.
CLEANUP_GLOBS = [
    ("data/screenshots", "*.png"),
    ("data/popup", "*.png"),
    ("data/view", "*.png"),
    ("data", "*_window.xml"),
]

_LAST_CLEANUP_AT = 0.0


def cleanup_old_artifacts(now=None):
    """Delete scan artifacts older than DATA_ARTIFACT_RETENTION_HOURS.

    Returns the number of files removed. Safe to run from several worker
    processes at once: a file already removed by another worker is skipped.
    """
    retention_hours = float(getattr(config, "DATA_ARTIFACT_RETENTION_HOURS", 24))
    if retention_hours <= 0:
        return 0

    now = now if now is not None else time.time()
    cutoff = now - retention_hours * 3600
    removed = 0

    for folder, pattern in CLEANUP_GLOBS:
        base = Path(folder)
        if not base.exists():
            continue

        for path in base.glob(pattern):
            try:
                if path.is_file() and path.stat().st_mtime < cutoff:
                    path.unlink()
                    removed += 1
            except OSError:
                continue

    return removed


def maybe_cleanup(force=False):
    """Run cleanup at most once per DATA_CLEANUP_INTERVAL_MINUTES."""
    global _LAST_CLEANUP_AT

    interval_seconds = float(getattr(config, "DATA_CLEANUP_INTERVAL_MINUTES", 60)) * 60
    now = time.time()
    if not force and now - _LAST_CLEANUP_AT < interval_seconds:
        return 0

    _LAST_CLEANUP_AT = now
    removed = cleanup_old_artifacts(now)
    if removed:
        retention = float(getattr(config, "DATA_ARTIFACT_RETENTION_HOURS", 24))
        print(f"[cleanup] removed {removed} old data/ files (retention={retention:g}h)")
    return removed
