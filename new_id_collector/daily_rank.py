"""Daily Ranking collection state machine.

This module keeps the daily-rank workflow separate from the LIVE feed crawler.
It intentionally reuses the existing LiveCrawler Android/UI/database helpers so
the chest scanner and feed collector behavior stay untouched.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Optional

from worker import android


LIVE_ROOM = "LIVE_ROOM"
DAILY_RANK_PANEL = "DAILY_RANK_PANEL"
PROFILE_PAGE = "PROFILE_PAGE"
UNKNOWN = "UNKNOWN"


@dataclass
class DailyRankState:
    seed_username: str = ""
    current_rank: int = 1
    last_success_rank: int = 0
    last_success_username: Optional[str] = None
    ranking_date: str = field(default_factory=lambda: date.today().isoformat())
    ranking_type: str = "daily"
    current_screen: str = UNKNOWN
    recovery_rank: Optional[int] = None
    retry_count: int = 0
    collected_ranks: set[int] = field(default_factory=set)
    failed_ranks: set[int] = field(default_factory=set)
    live_ranks: set[int] = field(default_factory=set)

    def to_json(self) -> dict:
        return {
            "seed_username": self.seed_username,
            "current_rank": self.current_rank,
            "last_success_rank": self.last_success_rank,
            "last_success_username": self.last_success_username,
            "ranking_date": self.ranking_date,
            "ranking_type": self.ranking_type,
            "current_screen": self.current_screen,
            "recovery_rank": self.recovery_rank,
            "retry_count": self.retry_count,
            "collected_ranks": sorted(self.collected_ranks),
            "failed_ranks": sorted(self.failed_ranks),
            "live_ranks": sorted(self.live_ranks),
        }

    @classmethod
    def from_json(cls, data: dict) -> "DailyRankState":
        state = cls(
            seed_username=str(data.get("seed_username") or ""),
            current_rank=int(data.get("current_rank") or 1),
            last_success_rank=int(data.get("last_success_rank") or 0),
            last_success_username=data.get("last_success_username"),
            ranking_date=str(data.get("ranking_date") or date.today().isoformat()),
            ranking_type=str(data.get("ranking_type") or "daily"),
            current_screen=str(data.get("current_screen") or UNKNOWN),
            recovery_rank=data.get("recovery_rank"),
            retry_count=int(data.get("retry_count") or 0),
        )
        state.collected_ranks = {int(x) for x in data.get("collected_ranks") or []}
        state.failed_ranks = {int(x) for x in data.get("failed_ranks") or []}
        state.live_ranks = {int(x) for x in data.get("live_ranks") or []}
        if state.recovery_rank is not None:
            state.recovery_rank = int(state.recovery_rank)
        return state

class DailyRankStateStore:
    def __init__(self, path: Path):
        self.path = Path(path)

    def load_or_create(self, seed_username: str) -> DailyRankState:
        if self.path.exists():
            try:
                state = DailyRankState.from_json(json.loads(self.path.read_text(encoding="utf-8")))
                if state.seed_username == seed_username:
                    return state
            except Exception:
                pass
        return DailyRankState(seed_username=seed_username)

    def save(self, state: DailyRankState) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(state.to_json(), ensure_ascii=False, indent=2), encoding="utf-8")


class DailyRankTrace:
    """Append-only JSONL trace for real-device daily-rank analysis."""

    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def write(self, event: str, **fields) -> None:
        record = {
            "ts": time.strftime("%Y-%m-%d %H:%M:%S"),
            "event": event,
            **fields,
        }
        with self.path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n")


class DailyRankNavigator:
    """Thin wrapper around LiveCrawler methods and device settings."""

    def __init__(self, crawler):
        self.crawler = crawler
        # Rank of the host of the room the board was last opened from (from the
        # "Hạng N hằng ngày" pill). 0 = unknown. Used as the host-snap anchor.
        self.anchor_rank = 0

    @property
    def ranking_settings(self) -> dict:
        return self.crawler.device_settings["ranking"]

    def log(self, message: str) -> None:
        self.crawler.log(message)

    def open_seed_or_feed(self) -> bool:
        entered = self.crawler.open_seed_live() if self.crawler.seed else False
        if entered:
            entry = self.crawler.open_daily_ranking_entry(allow_fallback=True)
            if entry.get("opened"):
                self.anchor_rank = int(entry.get("rank") or 0)
            return bool(entry.get("opened"))

        # Daily rank must stay anchored to the user-provided seed/live context.
        # Falling back to a random LIVE-feed room can open a different ranking
        # surface (for example "Thinh hanh/Popular") and collect wrong data.
        if self.crawler.seed:
            self.log("[DAILY_RANK] Seed khong live/khong mo duoc ranking; dung de tranh lay sai bang")
        else:
            self.log("[DAILY_RANK] Thieu seed username cho daily_ranking")
        return False

    def scroll_to_top(self, anchor_rank: int = 0) -> None:
        row_count = max(1, int(self.ranking_settings.get("visible_rows", 5)))
        max_top_scrolls = max(1, int(self.ranking_settings.get("max_top_scrolls", 24)))
        if anchor_rank > 1:
            times = min(max_top_scrolls, ((anchor_rank - 1) // row_count) + 2)
        else:
            times = 1
        self.log("[DAILY_RANK] Scroll to top")
        self.crawler.scroll_ranking_toward_top(times)

    def scroll_clear_podium(self) -> None:
        w, h = android.screen_size()
        rk = self.ranking_settings
        start_pct = float(rk.get("clear_scroll_start_y_percent", 86))
        end_pct = float(rk.get("clear_scroll_end_y_percent", 38))
        android.swipe(
            w // 2,
            int(h * start_pct / 100.0),
            w // 2,
            int(h * end_pct / 100.0),
            int(rk.get("clear_scroll_duration_ms", 650)),
        )
        android.wait(1.2)
        # Calibration aid: this single swipe is the podium -> uniform-rows
        # transition and is the easiest place to OVERSHOOT (skip ranks). Capture
        # the resulting board so the operator can read which rank is now at the
        # TOP row and set post_podium_visible_start (and tune
        # clear_scroll_end_y_percent) from evidence, not guesswork.
        try:
            shot = Path("data") / f"live_crawler_{self.crawler.device_id or 'default'}_afterclear.png"
            if android.screenshot(shot):
                self.log(
                    f"[DAILY_RANK] clear-podium travel={start_pct - end_pct:.0f}% "
                    f"-> screenshot {shot}; set post_podium_visible_start = rank now at TOP row")
        except Exception:
            pass

    def scroll_next_page(self) -> None:
        self.crawler.scroll_ranking_next_page()

    def scroll_prev_page(self) -> None:
        self.crawler.scroll_ranking_prev_page()

    def tap_fixed_host_row(self) -> None:
        w, h = android.screen_size()
        rk = self.ranking_settings
        x = int(w * float(rk.get("sticky_host_row_x_percent", 42)) / 100.0)
        y = int(h * float(rk.get("sticky_host_row_y_percent", 92)) / 100.0)
        self.log(f"[DAILY_RANK] Tap fixed host row x={x} y={y}")
        android.tap(x, y)
        android.wait(float(rk.get("sticky_host_row_wait_seconds", 2.0)))

    def snap_to_host(self) -> None:
        """Tap the sticky host row so the board SNAPS the host to the TOP row.

        Confirmed by user 2026-07-12: the sticky self-row (host of the room the
        board was opened from) jumps to the top when tapped, with host_rank+1,
        +2, ... in order right below it. This gives a deterministic anchor (the
        host's known rank from the entry pill) instead of blind scroll-to-top.
        A screenshot is saved for calibration/verification.
        """
        self.tap_fixed_host_row()
        try:
            shot = Path("data") / f"live_crawler_{self.crawler.device_id or 'default'}_aftersnap.png"
            if android.screenshot(shot):
                self.log(f"[DAILY_RANK] host-snap -> screenshot {shot} (host should be TOP row)")
        except Exception:
            pass

    def tap_rank_target(self, target: tuple[int, int], rank: int,
                        prev_username: Optional[str] = None) -> dict:
        rk = self.ranking_settings
        x, y = target
        android.tap(x, y)
        android.wait(float(rk.get("profile_wait_seconds", 2.2)))

        username, surface, anchor_rank = self.crawler.read_username_after_row_tap()

        # Duplicate-guard: every rank is a distinct account, so reading the SAME
        # profile-panel username as the previous collected rank means the earlier
        # Back did not close that panel (flaky on the Lynx overlay) and we are
        # re-reading the stale panel. Do NOT store or close here; leave the stale
        # panel in place and signal the controller to force-close + re-tap.
        if username and (username in self.crawler.seen or (
                prev_username and surface == "panel" and username == prev_username)):
            self.log(f"[DAILY_RANK] Rank={rank} duplicate/stale re-read @{username}")
            return {
                "username": username,
                "surface": surface,
                "anchor_rank": int(anchor_rank or 0),
                "new_stored": False,
                "duplicate": True,
            }

        before = len(self.crawler.seen)
        if username:
            raw = f"daily_rank rank={rank} ranking_type=daily status={surface}"
            self.crawler.store_username(username, raw)
            self.crawler.stats["rooms"] += 1
        else:
            self.crawler.stats["no_username"] += 1

        self.close_after_read(surface)
        return {
            "username": username,
            "surface": surface,
            "anchor_rank": int(anchor_rank or 0),
            "new_stored": bool(username and len(self.crawler.seen) > before),
            "duplicate": False,
        }

    def retry_read_current_surface(self, rank: int,
                                   prev_username: Optional[str] = None) -> dict:
        """Try reading the username again without tapping another ranking row.

        On real devices, a deferred LIVE row can need an extra moment before its
        room/header/profile surface is readable. This retry is intentionally
        narrow: no random taps, no feed fallback, and it reuses the existing
        reader that opens the room avatar when a live header is present.
        """
        rk = self.ranking_settings
        android.wait(float(rk.get("pass2_read_retry_wait_seconds", 1.2)))
        username, surface, anchor_rank = self.crawler.read_username_after_row_tap()
        if username and (username in self.crawler.seen or (
                prev_username and surface == "panel" and username == prev_username)):
            return {
                "username": username,
                "surface": surface,
                "anchor_rank": int(anchor_rank or 0),
                "new_stored": False,
                "duplicate": True,
            }

        before = len(self.crawler.seen)
        if username:
            raw = f"daily_rank rank={rank} ranking_type=daily status={surface} retry=1"
            self.crawler.store_username(username, raw)
            self.crawler.stats["rooms"] += 1
        return {
            "username": username,
            "surface": surface,
            "anchor_rank": int(anchor_rank or 0),
            "new_stored": bool(username and len(self.crawler.seen) > before),
            "duplicate": False,
        }

    def close_after_read(self, surface: str) -> None:
        """Return to the daily board after reading a username.

        Verified on device: a single Back reliably dismisses the profile
        bottom-sheet and lands back on the daily board. Do NOT poll
        panel_opened() here — the board is a Lynx overlay that uiautomator reads
        as the room behind it, so panel_opened() reports false positives; acting
        on it (tapping "outside") dismisses the whole board and breaks the run.
        For a live row we are over the room's avatar panel; one Back returns to
        the room and LiveRecoveryHandler reopens the board.
        """
        rk = self.ranking_settings
        android.back()
        android.wait(float(rk.get("panel_close_wait_seconds", 1.4)))

    def force_close_panel(self) -> None:
        """Extra Back presses when the profile panel did not close.

        Used by the duplicate-guard: Back is flaky on the Lynx overlay, so when a
        rank re-reads the previous account (panel still open) we press Back a few
        more times to dismiss it before re-tapping the rank.
        """
        rk = self.ranking_settings
        for _ in range(max(1, int(rk.get("duplicate_close_backs", 1)))):
            android.back()
            android.wait(float(rk.get("panel_close_wait_seconds", 1.4)))

    def reopen_from_current_live(self) -> bool:
        for attempt in range(3):
            entry = self.crawler.open_daily_ranking_entry(allow_fallback=True)
            if entry.get("opened"):
                self.anchor_rank = int(entry.get("rank") or 0)
                return True
            self.log(f"[DAILY_RANK] Chua mo lai duoc daily ranking tu live ({attempt + 1}/3)")
            android.wait(1.2)
        return False

    def in_live_room(self) -> bool:
        """True when a readable live-room header is on screen.

        The Daily board is a Lynx overlay uiautomator CANNOT read, so we cannot
        positively confirm "board is open" from XML. But a live-room header IS
        XML-readable, so its presence is a reliable signal that we have drifted
        OFF the board into a room. This is the only calibration-free "are we lost"
        check available; a screenshot board-signature would be needed to
        positively confirm the board, which requires per-device calibration.
        """
        _, h = android.screen_size()
        nodes = self.crawler.dump_nodes("rank_board_check")
        return self.crawler.find_room_header(nodes, h) is not None


class RankRowDetector:
    """Coordinate-backed locator for the Lynx ranking panel.

    The panel is not reliably readable by uiautomator/OCR, so this detector uses
    per-device normalized coordinates while keeping rank as the primary state.
    """

    def __init__(self, navigator: DailyRankNavigator):
        self.navigator = navigator
        self.visible_start = 4
        self.after_podium_scroll = False
        self.page_scrolls = 0
        # Anchored-uniform mode: after a host-snap, a KNOWN rank sits at the top
        # uniform row and we navigate up/down from it (no podium/first-row logic).
        self.anchored = False

    @property
    def settings(self) -> dict:
        return self.navigator.ranking_settings

    def anchor_at(self, top_rank: int) -> None:
        """Enter anchored-uniform mode: `top_rank` is at the TOP uniform row
        (row_ys[0]) after a host-snap. Skips the podium/first-row layout and
        navigates uniformly, scrolling up OR down from this known anchor."""
        self.anchored = True
        self.after_podium_scroll = True
        self.visible_start = max(1, int(top_rank))
        self.page_scrolls = 0

    def locate_rank(self, rank: int) -> Optional[tuple[int, int]]:
        w, h = android.screen_size()
        if not self.anchored:
            if rank in (1, 2, 3):
                podium = self.settings.get("podium") or []
                if len(podium) < rank:
                    return None
                x_pct, y_pct = podium[rank - 1]
                return int(w * float(x_pct) / 100.0), int(h * float(y_pct) / 100.0)

            row_x = int(w * float(self.settings.get("row_x_percent", 42)) / 100.0)
            if rank <= 6 and not self.after_podium_scroll:
                first_rows = self.settings.get("first_row_y_percents") or [70, 77, 84]
                index = rank - 4
                if 0 <= index < len(first_rows):
                    return row_x, int(h * float(first_rows[index]) / 100.0)
                return None

            if not self.after_podium_scroll:
                self.navigator.log("[DAILY_RANK] Clear podium area before rows 7+")
                self.navigator.scroll_clear_podium()
                # Observed board after this scroll shows about ranks 6-10, so rank
                # 7 is the second uniform row. This deliberately overlaps rank 6
                # instead of risking a skipped row.
                self.visible_start = int(self.settings.get("post_podium_visible_start", 6))
                self.after_podium_scroll = True
        else:
            row_x = int(w * float(self.settings.get("row_x_percent", 42)) / 100.0)

        row_ys = [
            int(h * float(p) / 100.0)
            for p in (self.settings.get("row_y_percents") or [55, 62, 69, 77, 84])
        ]
        visible_rows = max(1, min(len(row_ys), int(self.settings.get("visible_rows", len(row_ys)))))
        scroll_step = max(1, min(visible_rows, int(self.settings.get("scroll_rank_step", 3))))
        max_scrolls = max(1, int(self.settings.get("max_scrolls", 8)) + int(self.settings.get("max_top_scrolls", 24)))

        # Scroll DOWN until the rank is within the visible window.
        while rank >= self.visible_start + visible_rows:
            if self.page_scrolls >= max_scrolls:
                return None
            self.navigator.scroll_next_page()
            self.visible_start += scroll_step
            self.page_scrolls += 1

        # Scroll UP (anchored mode can target a rank ABOVE the host anchor).
        while rank < self.visible_start:
            if self.page_scrolls >= max_scrolls:
                return None
            self.navigator.scroll_prev_page()
            self.visible_start = max(1, self.visible_start - scroll_step)
            self.page_scrolls += 1

        index = rank - self.visible_start
        if 0 <= index < len(row_ys):
            return row_x, row_ys[index]
        return None

    def avatar_center(self, rank: int, tap_target: tuple[int, int]) -> tuple[int, int]:
        """Avatar-ring center for live detection.

        Podium cards (rank 1-3) are tapped at the avatar center already; list
        rows are tapped on the name column, so the avatar is at the left edge.
        """
        if rank in (1, 2, 3):
            return tap_target
        w, _ = android.screen_size()
        x = int(w * float(self.settings.get("avatar_x_percent", 15)) / 100.0)
        return x, tap_target[1]

    def reset(self) -> None:
        self.visible_start = 4
        self.after_podium_scroll = False
        self.page_scrolls = 0
        self.anchored = False

    def recover_near_rank(self, recovery_rank: int) -> None:
        self.visible_start = max(1, int(recovery_rank) - 1)
        self.after_podium_scroll = recovery_rank > 3


class LiveRecoveryHandler:
    def __init__(self, navigator: DailyRankNavigator, detector: RankRowDetector):
        self.navigator = navigator
        self.detector = detector

    def recover(self, recovery_rank: int) -> bool:
        self.navigator.log(f"[DAILY_RANK] Rank={recovery_rank} opened LIVE; recover from current live")
        if not self.navigator.reopen_from_current_live():
            return False
        self.navigator.tap_fixed_host_row()
        self.detector.recover_near_rank(recovery_rank)
        return True


class DailyRankController:
    def __init__(self, crawler, state_store: Optional[DailyRankStateStore] = None):
        self.crawler = crawler
        self.navigator = DailyRankNavigator(crawler)
        self.detector = RankRowDetector(self.navigator)
        self.recovery = LiveRecoveryHandler(self.navigator, self.detector)
        self.state_store = state_store or DailyRankStateStore(self.default_state_path())
        self.max_retry = int(self.navigator.ranking_settings.get("max_rank_retry", 2))
        self.trace = DailyRankTrace(self.default_trace_path())
        self.process_live_pass2 = bool(self.navigator.ranking_settings.get("process_live_pass2", False))
        self.max_reestablish = int(self.navigator.ranking_settings.get("max_reestablish_per_run", 6))
        self.reestablish_used = 0

    def default_state_path(self) -> Path:
        device = self.crawler.device_id or "default"
        safe = "".join(ch if ch.isalnum() or ch in "._-" else "_" for ch in device)
        return Path("data") / f"daily_rank_state_{safe}.json"

    def default_trace_path(self) -> Path:
        device = self.crawler.device_id or "default"
        safe = "".join(ch if ch.isalnum() or ch in "._-" else "_" for ch in device)
        return Path("data") / f"daily_rank_trace_{safe}.jsonl"

    def trace_event(self, event: str, **fields) -> None:
        try:
            self.trace.write(event, **fields)
        except Exception as exc:
            self.navigator.log(f"[DAILY_RANK] trace write failed: {exc}")

    def next_unprocessed_rank(self, start: int, end_rank: int, state: DailyRankState) -> int:
        for rank in range(max(1, start), end_rank + 1):
            if rank not in state.collected_ranks and rank not in state.failed_ranks:
                return rank
        return end_rank + 1

    def mark_failed_or_retry(self, state: DailyRankState, rank: int) -> None:
        state.retry_count += 1
        if state.retry_count > self.max_retry:
            state.failed_ranks.add(rank)
            self.navigator.log(f"[DAILY_RANK] Rank={rank} FAILED_AFTER_MAX_RETRY")
            state.retry_count = 0
            state.current_rank = self.next_unprocessed_rank(rank + 1, self.end_rank, state)
        else:
            self.navigator.log(f"[DAILY_RANK] Rank={rank} retry={state.retry_count}/{self.max_retry}")

    def reestablish_board(self) -> bool:
        """Return to a clean daily board at the top (after an accidental room).

        Avoids the fragile "tap sticky host row" position-restore, which lands
        at the host's own rank, not where we were. We simply reopen the global
        board and walk from the top again; already-done ranks are skipped by
        next_pending_rank, so re-walking is safe (just slower).

        When the screenshot board-signature is calibrated+enabled, the reopen is
        VERIFIED: we retry up to `verify_attempts` times until the board is
        confirmed open. With the scaffold disabled, board_open_verified() returns
        True so this behaves exactly like the single-reopen version.
        """
        sig = self.navigator.ranking_settings.get("board_signature") or {}
        attempts = max(1, int(sig.get("verify_attempts", 2)))
        wait_s = float(sig.get("verify_wait_seconds", 1.0))
        # After a room-entry the reopen can land the board scrolled DOWN (e.g. via
        # the fallback pill), and the normal scroll_to_top() only scrolls once
        # when the position is unknown (anchor=0). Device run 2026-07-12 reopened
        # at ranks 14-19. So here we scroll up AGGRESSIVELY: over-scrolling at the
        # top is a harmless no-op, but under-scrolling starts the walk mid-board.
        top_scrolls = max(1, int(self.navigator.ranking_settings.get("reestablish_top_scrolls", 8)))
        use_host = bool(self.navigator.ranking_settings.get("use_host_anchor", True))
        for attempt in range(attempts):
            if not self.navigator.reopen_from_current_live():
                if not self.navigator.open_seed_or_feed():
                    return False
            if use_host and self.navigator.anchor_rank > 0:
                # Deterministic re-anchor: snap the host to the TOP row. The
                # detector then navigates up/down from the host's KNOWN rank
                # instead of guessing the position from a blind scroll-to-top.
                self.navigator.snap_to_host()
                self.detector.anchor_at(self.navigator.anchor_rank)
                self.trace_event("host_snap", where="reestablish", anchor_rank=self.navigator.anchor_rank)
            else:
                self.crawler.scroll_ranking_toward_top(top_scrolls)
                self.detector.reset()
            if self.crawler.board_open_verified():
                return True
            self.navigator.log(
                f"[DAILY_RANK] Board reopen not verified ({attempt + 1}/{attempts})")
            self.trace_event("board_unverified", attempt=attempt + 1)
            android.wait(wait_s)
        return False

    def _try_reestablish(self, state: DailyRankState, rank: int, reason: str) -> bool:
        """Reopen the board from the top, BOUNDED per run.

        Returns True when the board was re-established, False when the per-run
        budget is exhausted or reopen failed. On False the caller must stop pass 1
        rather than keep tapping into a room (the 2026-07-11/12 device traces
        showed unbounded room->reopen churn ending stuck in a live room).
        """
        self.reestablish_used += 1
        self.trace_event(
            "board_lost_recover", pass_name="pass1", rank=rank, reason=reason,
            used=self.reestablish_used, budget=self.max_reestablish)
        if self.reestablish_used > self.max_reestablish:
            self.navigator.log(
                f"[DAILY_RANK] Reestablish budget exhausted "
                f"({self.reestablish_used}/{self.max_reestablish}) -> stop pass1")
            self.trace_event("reestablish_budget_exhausted", rank=rank, used=self.reestablish_used)
            return False
        if not self.reestablish_board():
            self.navigator.log("[DAILY_RANK] Cannot re-establish board")
            self.trace_event("reestablish_failed", rank=rank)
            return False
        return True

    def next_pending_rank(self, start: int, state: DailyRankState) -> int:
        """Next rank not yet collected, failed, or deferred as live."""
        for rank in range(max(1, start), self.end_rank + 1):
            if (rank not in state.collected_ranks
                    and rank not in state.failed_ranks
                    and rank not in state.live_ranks):
                return rank
        return self.end_rank + 1

    def run(self, seed_username: str, end_rank: int) -> dict:
        self.end_rank = max(1, min(99, int(end_rank)))
        self.reestablish_used = 0
        state = self.state_store.load_or_create(seed_username)

        self.navigator.log("[DAILY_RANK] Open ranking panel")
        self.trace_event("run_start", seed=seed_username, end_rank=self.end_rank)
        if not self.navigator.open_seed_or_feed():
            self.navigator.log("[DAILY_RANK] Cannot open daily ranking panel")
            self.trace_event("open_failed", seed=seed_username)
            return self.crawler.stats
        state.current_screen = DAILY_RANK_PANEL
        self.navigator.scroll_to_top()
        self.state_store.save(state)

        # Pass 1: walk ranks top-down; collect non-live accounts, and DEFER live
        # accounts (pink avatar ring) so we never jump into a room mid-walk.
        self.pass1_collect_non_live(state)
        # Pass 2 is intentionally configurable. The real-device captures show
        # that live-row recovery is currently the riskiest part of the flow
        # (it can fall to Home/For You, multi-host live, or a loading sheet).
        # Keep live ranks recorded for later processing, but default to the
        # stable pass-1 walk while we calibrate screen-state guards.
        if self.process_live_pass2:
            self.pass2_collect_live(state)
        elif state.live_ranks:
            pending_live = sorted(
                r for r in state.live_ranks
                if r not in state.collected_ranks and r not in state.failed_ranks
            )
            self.navigator.log(f"[DAILY_RANK] Pass 2 disabled; deferred live ranks={pending_live}")
            self.trace_event("pass2_deferred", ranks=pending_live)

        missing = set(range(1, self.end_rank + 1)) - state.collected_ranks - state.failed_ranks
        if missing:
            self.navigator.log(f"[DAILY_RANK] Missing ranks={sorted(missing)}")
        self.navigator.log(
            f"[DAILY_RANK] Completed success={len(state.collected_ranks)} "
            f"failed={len(state.failed_ranks)} live_detected={len(state.live_ranks)}"
        )
        self.trace_event(
            "run_done",
            success=sorted(state.collected_ranks),
            failed=sorted(state.failed_ranks),
            live=sorted(state.live_ranks),
            stats=dict(self.crawler.stats),
        )
        self.state_store.save(state)
        return self.crawler.stats

    def pass1_collect_non_live(self, state: DailyRankState) -> None:
        self.detector.reset()
        rank = self.next_pending_rank(1, state)
        retries = 0
        while rank <= self.end_rank:
            state.current_rank = rank
            self.state_store.save(state)
            target = self.detector.locate_rank(rank)
            if target is None:
                retries += 1
                self.trace_event("rank_no_target", pass_name="pass1", rank=rank, retry=retries)
                if retries > self.max_retry:
                    state.failed_ranks.add(rank)
                    self.navigator.log(f"[DAILY_RANK] Rank={rank} FAILED (no target)")
                    retries = 0
                    rank = self.next_pending_rank(rank + 1, state)
                self.state_store.save(state)
                continue

            avatar = self.detector.avatar_center(rank, target)
            self.trace_event("rank_target", pass_name="pass1", rank=rank, target=target, avatar=avatar)
            # Podium (1-3) avatars are larger, so scan several radii and take the
            # max; list rows use the single calibrated radius.
            podium_radii = (self.navigator.ranking_settings.get("podium_ring_radii")
                            if rank in (1, 2, 3) else None)
            is_live = self.crawler.rank_avatar_is_live(*avatar, radii=podium_radii)
            self.trace_event("rank_live_check", pass_name="pass1", rank=rank, is_live=is_live)
            if is_live:
                state.live_ranks.add(rank)
                retries = 0
                self.navigator.log(f"[DAILY_RANK] Rank={rank} is LIVE -> skip in pass 1")
                self.state_store.save(state)
                rank = self.next_pending_rank(rank + 1, state)
                continue

            self.navigator.log(f"[DAILY_RANK] Processing rank={rank}")
            result = self.navigator.tap_rank_target(
                target, rank, prev_username=state.last_success_username
            )
            surface = result.get("surface") or "none"
            username = result.get("username") or ""
            self.trace_event(
                "rank_result",
                pass_name="pass1",
                rank=rank,
                surface=surface,
                username=username,
                duplicate=bool(result.get("duplicate")),
                anchor_rank=int(result.get("anchor_rank") or 0),
            )

            if result.get("duplicate"):
                # A duplicate read means one of two things:
                #  - Stale profile panel: the previous rank's Back did not close
                #    it, so this tap re-read the previous panel account. A cheap
                #    extra Back (force_close_panel) recovers this.
                #  - Board-lost: we drifted OFF the board into a LIVE room (e.g.
                #    the seed's own room) or a stale panel that keeps repeating.
                #    Back cannot restore the board from a room, so we must reopen
                #    the global board from the top and re-tap the SAME rank.
                # Device trace 2026-07-11 showed the second case cascading into
                # empty reads for ranks 9-12; reestablish_board() breaks that.
                retries += 1
                # A room-surface duplicate means we drifted into a room (the
                # board host's own room); a repeating panel duplicate means Back
                # kept failing. Both need a full board reopen, not another Back.
                board_lost = (surface == "room") or (retries >= 2)
                if retries > self.max_retry:
                    state.failed_ranks.add(rank)
                    self.navigator.log(
                        f"[DAILY_RANK] Rank={rank} FAILED (duplicate, max retry)")
                    retries = 0
                    rank = self.next_pending_rank(rank + 1, state)
                elif board_lost:
                    self.navigator.log(
                        f"[DAILY_RANK] Rank={rank} board-lost dup (surface={surface}) "
                        f"-> reestablish board {retries}/{self.max_retry}")
                    if not self._try_reestablish(state, rank, f"dup_{surface}"):
                        break
                else:
                    self.navigator.log(
                        f"[DAILY_RANK] Rank={rank} stale-panel retry={retries}/{self.max_retry}")
                    self.navigator.force_close_panel()
                self.state_store.save(state)
                continue

            if surface == "room":
                # A room read is a legitimate live-row tap ONLY if the account is
                # NEW. If it equals the seed/board-host account we did not tap a
                # live row — we drifted back into the host's own room (board lost).
                # Do NOT store the host under this rank; reopen and re-tap it.
                if username and username == state.seed_username:
                    self.navigator.log(
                        f"[DAILY_RANK] Rank={rank} room==seed @{username} -> board-lost, not collected")
                    self.trace_event("seed_room_drift", pass_name="pass1", rank=rank, username=username)
                    if not self._try_reestablish(state, rank, "seed_room_drift"):
                        break
                    self.state_store.save(state)
                    continue  # re-tap the SAME rank on the clean board

                # Live detection missed one (e.g. a podium card). If we already
                # read the username from the room, count this rank as collected;
                # otherwise defer it to pass 2. In both cases re-establish a
                # clean board from the top before continuing.
                if username:
                    state.collected_ranks.add(rank)
                    state.last_success_rank = rank
                    state.last_success_username = username
                    self.navigator.log(f"[DAILY_RANK] Saved rank={rank} username=@{username} surface=room")
                else:
                    state.live_ranks.add(rank)
                retries = 0
                self.navigator.log(f"[DAILY_RANK] Rank={rank} entered LIVE -> re-establish board")
                if not self._try_reestablish(state, rank, "live_row"):
                    break
                self.state_store.save(state)
                rank = self.next_pending_rank(rank + 1, state)
                continue

            if username:
                state.collected_ranks.add(rank)
                state.last_success_rank = rank
                state.last_success_username = username
                retries = 0
                self.navigator.log(f"[DAILY_RANK] Saved rank={rank} username=@{username} surface={surface}")
                self.state_store.save(state)
                rank = self.next_pending_rank(rank + 1, state)
            else:
                retries += 1
                # Empty read: if a live-room header is on screen we are OFF the
                # board (tapping ranking coordinates hits room UI = wasted). Reopen
                # instead of re-tapping the same dead coordinate. If no room header
                # is visible we may still be on the (unreadable) board, so a plain
                # coordinate retry is the right, cheaper move.
                if self.navigator.in_live_room():
                    self.navigator.log(f"[DAILY_RANK] Rank={rank} empty read but IN ROOM -> reestablish")
                    self.trace_event("none_in_room", pass_name="pass1", rank=rank, retry=retries)
                    if not self._try_reestablish(state, rank, "none_in_room"):
                        break
                    self.state_store.save(state)
                    continue  # re-tap the SAME rank on the clean board
                if retries > self.max_retry:
                    state.failed_ranks.add(rank)
                    self.navigator.log(f"[DAILY_RANK] Rank={rank} FAILED_AFTER_MAX_RETRY")
                    retries = 0
                    rank = self.next_pending_rank(rank + 1, state)
                else:
                    self.navigator.log(f"[DAILY_RANK] Rank={rank} retry={retries}/{self.max_retry}")
                self.trace_event("rank_retry_or_fail", pass_name="pass1", rank=rank, retry=retries, username="")
                self.state_store.save(state)

    def _pass2_goto_board_top(self) -> None:
        """Ensure a clean daily board at the TOP before locating a live rank.

        Between deferred live ranks we are usually inside the previous rank's LIVE
        room, so reopen the board first. A reopen (esp. via the fallback pill) can
        land the board scrolled DOWN, so scroll up robustly (over-scroll at the
        top is a no-op). This mirrors reestablish_board() for pass 2.
        """
        if self.navigator.in_live_room():
            if not self.navigator.reopen_from_current_live():
                self.navigator.open_seed_or_feed()
        use_host = bool(self.navigator.ranking_settings.get("use_host_anchor", True))
        if use_host and self.navigator.anchor_rank > 0:
            # Host-snap: the room we just reopened from has its host at a KNOWN
            # rank; snap it to the top so the next live rank (sorted ascending, so
            # BELOW the current host) is directly reachable by a down-scroll.
            self.navigator.snap_to_host()
            self.detector.anchor_at(self.navigator.anchor_rank)
            self.trace_event("host_snap", where="pass2", anchor_rank=self.navigator.anchor_rank)
        else:
            top_scrolls = max(1, int(self.navigator.ranking_settings.get("reestablish_top_scrolls", 8)))
            self.crawler.scroll_ranking_toward_top(top_scrolls)
            self.detector.reset()

    def pass2_collect_live(self, state: DailyRankState) -> None:
        pending = sorted(
            r for r in state.live_ranks
            if r not in state.collected_ranks and r not in state.failed_ranks
        )
        if not pending:
            return
        self.navigator.log(f"[DAILY_RANK] Pass 2 live ranks={pending}")
        for rank in pending:
            retries = 0
            final_surface = "none"
            while True:
                state.current_rank = rank
                self.state_store.save(state)
                # _pass2_goto_board_top() sets the detector frame (host-anchored
                # or reset). Do NOT reset() again here — it would erase the anchor.
                self._pass2_goto_board_top()
                target = self.detector.locate_rank(rank)
                if target is None:
                    state.failed_ranks.add(rank)
                    self.navigator.log(f"[DAILY_RANK] Pass2 rank={rank} no target -> FAILED")
                    self.trace_event("rank_no_target", pass_name="pass2", rank=rank)
                    self.state_store.save(state)
                    break

                self.trace_event("rank_target", pass_name="pass2", rank=rank, target=target)
                result = self.navigator.tap_rank_target(
                    target, rank, prev_username=state.last_success_username
                )
                username = result.get("username") or ""
                surface = result.get("surface") or "none"
                final_surface = surface
                self.trace_event(
                    "rank_result",
                    pass_name="pass2",
                    rank=rank,
                    surface=surface,
                    username=username,
                    duplicate=bool(result.get("duplicate")),
                    anchor_rank=int(result.get("anchor_rank") or 0),
                )

                if result.get("duplicate"):
                    retries += 1
                    if retries > self.max_retry:
                        state.failed_ranks.add(rank)
                        self.navigator.log(
                            f"[DAILY_RANK] Pass2 rank={rank} FAILED (stale panel, max retry)")
                        self.state_store.save(state)
                        break
                    self.navigator.log(
                        f"[DAILY_RANK] Pass2 rank={rank} stale-panel retry={retries}/{self.max_retry}")
                    self.navigator.force_close_panel()
                    continue

                if not username:
                    self.navigator.log(f"[DAILY_RANK] Pass2 rank={rank} no username, retry read current surface")
                    result = self.navigator.retry_read_current_surface(
                        rank, prev_username=state.last_success_username
                    )
                    username = result.get("username") or ""
                    surface = result.get("surface") or "none"
                    final_surface = surface
                    if result.get("duplicate"):
                        retries += 1
                        if retries > self.max_retry:
                            state.failed_ranks.add(rank)
                            self.navigator.log(
                                f"[DAILY_RANK] Pass2 rank={rank} FAILED (stale panel retry-read)")
                            self.state_store.save(state)
                            break
                        self.navigator.force_close_panel()
                        continue

                if username:
                    state.collected_ranks.add(rank)
                    state.last_success_rank = rank
                    state.last_success_username = username
                    self.navigator.log(f"[DAILY_RANK] Pass2 saved rank={rank} username=@{username} surface={surface}")
                else:
                    state.failed_ranks.add(rank)
                    self.navigator.log(f"[DAILY_RANK] Pass2 rank={rank} no username -> FAILED")
                self.state_store.save(state)
                break

            # Reopen only when the rank left us in a LIVE room. If it opened a
            # profile panel, close_after_read() already returned to the ranking
            # board; reopening from there can tap the wrong fallback coordinate
            # and lose the list position/context.
            if final_surface == "room":
                self.navigator.reopen_from_current_live()
