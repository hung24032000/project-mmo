"""Live-feed crawler: discover new TikTok usernames from suggested LIVE rooms.

Flow per room on one Android device:
1. Read the room header (streamer nickname) from a UI XML dump.
2. Tap the header to open the streamer profile panel and read the real
   username line (verified: the panel shows it under the nickname).
3. Insert the username into PostgreSQL via DiscoveryWriter
   (source=feed) so the old scanner picks it up on its next cycle.
4. Swipe up to the next suggested live room and repeat.

Run it while scanning is paused for this device — the crawler and the old
scanner both control the same screen.
"""

import argparse
import json
import logging
import os
import re
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[1]
load_dotenv(PROJECT_ROOT / ".env")
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import config
from new_id_collector.daily_rank import DailyRankController
from new_id_collector.db_writer import DiscoveryWriter
from worker import android
from worker.ui_reader import dump_ui

# TikTok usernames are lowercase letters, digits, dot and underscore.
USERNAME_RE = re.compile(r"^[a-z0-9._]{4,24}$")
USERNAME_BLACKLIST = {"follow", "follower", "following", "tiktok", "live", "video", "profile"}
LIVE_ENDED_HINTS = ("đã kết thúc", "da ket thuc", "has ended", "live ended", "สิ้นสุดแล้ว", "ไลฟ์จบแล้ว")
PANEL_HINTS = ("follower", "đang follow", "ผู้ติดตาม")
HEADER_VIEWERS_RE = re.compile(r",\s*[\d.,]+[KM]?$", re.IGNORECASE)
DISCOVERY_SOURCES = (
    "feed",
    "daily_ranking",
    "popular",
    "daily_ranking_history",
    "popular_history",
)

# Entering a live via a user URL disables swipe-to-next (TikTok mechanic), so
# the crawler must enter through the app's own feed: go to the For You feed,
# swipe until a live room appears, then every following swipe yields lives.
TIKTOK_COMPONENT = os.getenv(
    "TIKTOK_APP_COMPONENT",
    "com.ss.android.ugc.trill/com.ss.android.ugc.aweme.splash.SplashActivity",
)
HOME_FEED_HINTS = ("đề xuất", "for you", "dành cho bạn", "สำหรับคุณ")


DEVICE_SETTINGS_PATH = Path(
    os.getenv("LIVE_CRAWLER_DEVICE_SETTINGS_PATH", "data/live_crawler_device_settings.json")
)

DEFAULT_DEVICE_SETTINGS = {
    "verify_timeout_seconds": 8.0,
    "verify_poll_seconds": 0.8,
    "swipe_attempts": [
        {"start_y_percent": 72, "end_y_percent": 25, "duration_ms": 350},
        {"start_y_percent": 82, "end_y_percent": 15, "duration_ms": 500},
        {"start_y_percent": 75, "end_y_percent": 20, "duration_ms": 220},
    ],
    # daily_ranking flow: the ranking panel is a Lynx overlay that uiautomator
    # cannot read, so targets are tapped by coordinate. Calibrated on
    # R9JR207306J (720x1600): the first board screen shows a top-3 podium plus
    # list rows 4-6; scrolled screens show 5 uniform rows.
    "ranking": {
        "row_x_percent": 42,
        "podium": [[50, 56], [18, 56], [81, 56]],
        "first_row_y_percents": [70, 77, 84],
        "row_y_percents": [55, 62, 69, 77, 84],
        "clear_scroll_start_y_percent": 86,
        "clear_scroll_end_y_percent": 38,
        "clear_scroll_duration_ms": 650,
        "scroll_start_y_percent": 82,
        "scroll_end_y_percent": 52,
        "scroll_duration_ms": 500,
        "row_area_top_y_percent": 55,
        "row_area_bottom_y_percent": 86,
        "scroll_rank_step": 2,
        "row_scroll_duration_ms": 420,
        "top_scroll_start_y_percent": 42,
        "top_scroll_end_y_percent": 84,
        "top_scroll_duration_ms": 650,
        "max_top_scrolls": 24,
        "visible_rows": 5,
        "fallback_pill_x_percent": 18,
        "fallback_pill_y_percent": 10,
        "sticky_host_row_x_percent": 42,
        "sticky_host_row_y_percent": 92,
        "sticky_host_row_wait_seconds": 2.0,
        "popular_sticky_host_avatar_x_percent": 15,
        "panel_close_x_percent": 42,
        "panel_close_y_percent": 30,
        "panel_close_attempts": 3,
        "panel_close_wait_seconds": 1.1,
        "daily_chip_x_percent": 26,
        "daily_chip_y_percent": 42.5,
        "daily_chip_wait_seconds": 1.5,
        "daily_top_tab_x_percent": 27,
        "daily_top_tab_y_percent": 36,
        "daily_top_tab_wait_seconds": 0.8,
        "popular_top_tab_x_percent": 70,
        "popular_top_tab_y_percent": 36,
        "popular_top_tab_wait_seconds": 1.2,
        # Popular/LIVE Thinh hanh is a plain ranked list (no podium layout on
        # the observed device screen). Keep it separate from the daily board
        # geometry so daily_rank remains backup-able while popular is tuned.
        "popular_row_y_percents": [48, 55, 62, 69, 77, 84],
        "popular_visible_rows": 6,
        "popular_scroll_rank_step": 3,
        "popular_scroll_start_y_percent": 84,
        "popular_scroll_end_y_percent": 55,
        "popular_scroll_duration_ms": 420,
        "popular_sticky_read_after_live": True,
        "avatar_x_percent": 15,
        "avatar_ring_radius_px": 46,
        # Podium (rank 1-3) avatars are larger than list rows (rank 1, the center
        # pedestal, is the biggest), so the live pink ring sits at a bigger,
        # per-position radius. Sample several radii and take the max; non-live
        # podium avatars read ~0 at every radius (verified on device), so this is
        # safe. Only used for ranks 1-3.
        "podium_ring_radii": [46, 52, 58, 64, 70],
        "live_pink_ratio_threshold": 0.15,
        "post_podium_visible_start": 6,
        "max_rank_retry": 2,
        # Duplicate-guard: when a rank reads the SAME profile-panel username as
        # the previous collected rank, the earlier Back did not close the panel
        # (flaky on the Lynx overlay). Press this many extra Back keys to force
        # the stale panel closed before re-tapping the same rank. Keep this at 1:
        # the retry loop presses it again per attempt, and pressing 2+ in one
        # shot can over-back and collapse the whole board into the live room.
        "duplicate_close_backs": 1,
        # Anti-thrash: cap how many times one run may reopen the board after
        # drifting into a room. The board is a Lynx overlay we cannot verify is
        # open, so if reopen keeps failing we stop pass 1 cleanly (mark the rest
        # failed) instead of churning room->reopen->room forever.
        "max_reestablish_per_run": 6,
        # After a reopen the board position is unknown (a fallback pill can land
        # scrolled down), so reestablish scrolls up this many times to guarantee
        # the true top. Over-scrolling at the top is a harmless no-op.
        "reestablish_top_scrolls": 8,
        # Host-anchor re-navigation (user hint 2026-07-12): after a reopen, tap
        # the sticky host row so the host SNAPS to the top row at its KNOWN rank
        # (from the pill), then navigate up/down from there instead of blind
        # scrolling. Set false to fall back to reestablish_top_scrolls.
        "use_host_anchor": True,
        # Screenshot board-signature verification (SCAFFOLD, disabled by default).
        # XML cannot confirm the Lynx board is open, so this optionally samples a
        # screenshot ROI and checks it matches a calibrated board appearance
        # (solid sheet color / low variance) vs a live-room video frame. Leave
        # enabled=false until calibrated per device with
        # `python -m new_id_collector.calibrate_board_signature --device SERIAL`.
        # When disabled, board_open_verified() returns True and nothing changes.
        "board_signature": {
            "enabled": False,
            "roi_x_percent": 6,
            "roi_y_percent": 40,
            "roi_w_percent": 88,
            "roi_h_percent": 8,
            "expected_rgb": [245, 245, 245],
            "color_tolerance": 26,
            "min_match_ratio": 0.7,
            "use_variance": False,
            "max_variance": 900.0,
            "sample_step": 4,
            "verify_attempts": 2,
            "verify_wait_seconds": 1.0,
        },
        "panel_open_wait_seconds": 3.0,
        "profile_wait_seconds": 2.2,
        "seed_live_verify_timeout_seconds": 14.0,
        "seed_live_verify_poll_seconds": 1.0,
        "max_scrolls": 8,
        "stop_after_no_unique_batches": 2,
        "max_feed_rooms_tried": 8,
        # Keep pass 2 off by default while calibrating state detection. Pass 1
        # still records live ranks so a later dedicated live-row pass can handle
        # them without corrupting the main board walk.
        "process_live_pass2": False,
    },
}
# Only the DAILY pill ("Hạng N hằng ngày") opens the daily board. The level
# pill ("Cấp A1 hạng 9") opens a tier-filtered board, so it must NOT match.
RANKING_PILL_RE = re.compile(r"hằng ngày|h[aă]ng ngay|daily", re.IGNORECASE)
DAILY_RANK_RE = re.compile(r"h[ạa]ng\s*(\d{1,3}).*h[ằa]ng\s*ng[aà]y", re.IGNORECASE)
LEVEL_RANK_PILL_RE = re.compile(r"c[ấa]p\s+\S+.*h[ạa]ng\s+\d{1,3}|level\s+\S+.*rank\s+\d{1,3}", re.IGNORECASE)

def load_device_settings(device_id):
    """Load LIVE crawler gesture settings from JSON, never from the database."""
    path = DEVICE_SETTINGS_PATH
    if not path.is_absolute():
        path = PROJECT_ROOT / path

    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        data = {}

    settings = dict(DEFAULT_DEVICE_SETTINGS)
    settings.update(data.get("default") or {})
    settings.update((data.get("devices") or {}).get(device_id or "default") or {})

    try:
        settings["verify_timeout_seconds"] = max(1.0, float(settings["verify_timeout_seconds"]))
        settings["verify_poll_seconds"] = max(0.2, float(settings["verify_poll_seconds"]))
    except (TypeError, ValueError, KeyError):
        settings["verify_timeout_seconds"] = DEFAULT_DEVICE_SETTINGS["verify_timeout_seconds"]
        settings["verify_poll_seconds"] = DEFAULT_DEVICE_SETTINGS["verify_poll_seconds"]

    attempts = []
    for attempt in settings.get("swipe_attempts") or []:
        try:
            attempts.append({
                "start_y_percent": min(95.0, max(5.0, float(attempt["start_y_percent"]))),
                "end_y_percent": min(95.0, max(5.0, float(attempt["end_y_percent"]))),
                "duration_ms": min(1500, max(100, int(attempt["duration_ms"]))),
            })
        except (TypeError, ValueError, KeyError):
            continue
    settings["swipe_attempts"] = attempts or list(DEFAULT_DEVICE_SETTINGS["swipe_attempts"])

    ranking = dict(DEFAULT_DEVICE_SETTINGS["ranking"])
    ranking.update(settings.get("ranking") or {})
    # Deep-merge the board_signature sub-dict so a partial per-device override
    # (e.g. only expected_rgb + enabled) keeps the remaining defaults.
    board_sig = dict(DEFAULT_DEVICE_SETTINGS["ranking"]["board_signature"])
    board_sig.update((settings.get("ranking") or {}).get("board_signature") or {})
    ranking["board_signature"] = board_sig
    settings["ranking"] = ranking

    settings["settings_path"] = str(path)
    return settings


def setup_logger(log_file):
    log_path = Path(log_file)
    if not log_path.is_absolute():
        log_path = PROJECT_ROOT / log_path
    log_path.parent.mkdir(parents=True, exist_ok=True)

    logger = logging.getLogger("live_crawler")
    logger.setLevel(logging.INFO)
    logger.handlers.clear()
    handler = logging.FileHandler(log_path, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    logger.addHandler(handler)
    return logger


class LiveCrawler:
    def __init__(
        self,
        device_id,
        worker_id,
        max_rooms,
        room_wait,
        logger,
        max_feed_swipes=15,
        discovery_source="feed",
        mode="feed",
        seed="",
    ):
        self.device_id = device_id
        self.worker_id = worker_id
        self.max_rooms = max_rooms
        self.room_wait = room_wait
        self.max_feed_swipes = max_feed_swipes
        self.mode = mode
        self.seed = (seed or "").strip().lstrip("@")
        self.discovery_source = discovery_source if discovery_source in DISCOVERY_SOURCES else "feed"
        self.logger = logger
        self.device_settings = load_device_settings(device_id)
        self.writer = DiscoveryWriter()
        self.seen = set()
        self.stats = {"rooms": 0, "inserted": 0, "exists": 0, "no_username": 0, "reseeds": 0}

    def log(self, message):
        print(message)
        if self.logger:
            self.logger.info(message)

    # ---------- UI reading ----------

    def dump_nodes(self, tag):
        path = dump_ui(f"data/live_crawler_{self.device_id or 'default'}_{tag}_window.xml")
        nodes = []
        if not path:
            return nodes
        try:
            root = ET.parse(path).getroot()
        except Exception:
            return nodes
        for node in root.iter("node"):
            text = (node.attrib.get("text") or "").strip()
            desc = (node.attrib.get("content-desc") or "").strip()
            m = re.match(r"\[(\d+),(\d+)\]\[(\d+),(\d+)\]", node.attrib.get("bounds") or "")
            if (text or desc) and m:
                x1, y1, x2, y2 = map(int, m.groups())
                nodes.append({
                    "text": text or desc,
                    "cx": (x1 + x2) // 2, "cy": (y1 + y2) // 2,
                    "x1": x1, "y1": y1, "x2": x2, "y2": y2,
                })
        return nodes

    @staticmethod
    def is_ended(nodes):
        joined = "\n".join(n["text"] for n in nodes).lower()
        return any(hint in joined for hint in LIVE_ENDED_HINTS)

    @staticmethod
    def find_room_header(nodes, screen_h):
        """Streamer header at the top of a live room, e.g. 'Nick 💜,11.5K'."""
        top = int(screen_h * 0.25)
        for n in nodes:
            if n["cy"] <= top and HEADER_VIEWERS_RE.search(n["text"]):
                return n
        return None

    def is_live_room_surface(self, nodes, screen_h):
        """Return True when the current XML looks like a TikTok live room.

        TikTok's live header is usually readable as "Nick,3.5K", but recent UI
        states can expose it late or expose stronger live-only widgets first
        (chat input, viewer count, ranking pill). Use these signals to avoid
        declaring a live seed offline just because the header text arrived late.
        """
        if not nodes or self.is_ended(nodes):
            return False
        if self.find_room_header(nodes, screen_h):
            return True
        texts = [(n.get("text") or "").strip().lower() for n in nodes]
        joined = "\n".join(texts)
        has_chat_input = any(t in ("type...", "type…") for t in texts)
        has_live_signal = (
            "views" in joined
            or "follow" in joined
            or "hạng " in joined
            or "hang " in joined
            or "live match" in joined
        )
        return bool(has_chat_input and has_live_signal)

    @staticmethod
    def panel_opened(nodes):
        joined = "\n".join(n["text"] for n in nodes).lower()
        return any(hint in joined for hint in PANEL_HINTS)

    @staticmethod
    def extract_username(nodes):
        for n in nodes:
            candidate = n["text"].strip().lstrip("@")
            if candidate != candidate.lower():
                continue
            if not USERNAME_RE.match(candidate):
                continue
            if candidate in USERNAME_BLACKLIST:
                continue
            if not re.search(r"[a-z]", candidate):
                continue
            return candidate
        return ""

    # ---------- room actions ----------

    def _on_home_feed(self):
        nodes = self.dump_nodes("home")
        joined = "\n".join(n["text"] for n in nodes).lower()
        return any(hint in joined for hint in HOME_FEED_HINTS)

    def go_home_feed(self):
        """ALWAYS the first step of any cycle: bring TikTok to the home feed.

        Backs out of rooms/panels; cold-restarts the app as a last resort.
        """
        android.adb_cmd(["shell", f"am start -n {TIKTOK_COMPONENT}"])
        android.wait(4.0)
        for _ in range(6):
            if self._on_home_feed():
                return True
            android.back()
            android.wait(1.5)

        package = TIKTOK_COMPONENT.split("/")[0]
        self.log("[home] khong back ve duoc home, khoi dong lai app")
        android.adb_cmd(["shell", f"am force-stop {package}"])
        android.wait(2.0)
        android.adb_cmd(["shell", f"am start -n {TIKTOK_COMPONENT}"])
        android.wait(8.0)
        return self._on_home_feed()

    def find_live_button(self):
        """Locate the icon-only LIVE button: the leftmost clickable element in
        the top strip of the home feed."""
        w, h = android.screen_size()
        path = dump_ui(f"data/live_crawler_{self.device_id or 'default'}_homebtn_window.xml")
        best = None
        if path:
            try:
                root = ET.parse(path).getroot()
                for node in root.iter("node"):
                    if node.attrib.get("clickable") != "true":
                        continue
                    m = re.match(r"\[(\d+),(\d+)\]\[(\d+),(\d+)\]", node.attrib.get("bounds") or "")
                    if not m:
                        continue
                    x1, y1, x2, y2 = map(int, m.groups())
                    cx, cy = (x1 + x2) // 2, (y1 + y2) // 2
                    if y2 <= int(h * 0.16) and (x2 - x1) < int(w * 0.5):
                        if best is None or cx < best[0]:
                            best = (cx, cy)
            except Exception:
                best = None
        return best or (int(w * 0.07), int(h * 0.06))

    def enter_live_feed(self):
        """Home -> LIVE button -> (tap through the preview page) -> live room."""
        if not self.go_home_feed():
            self.log("[seed] khong ve duoc home feed")
            return False

        w, h = android.screen_size()
        btn = self.find_live_button()
        self.log(f"[seed] bam nut LIVE tai {btn}")
        android.tap(*btn)
        android.wait(self.room_wait)

        for _ in range(self.max_feed_swipes):
            nodes = self.dump_nodes("feed")
            if nodes and not self.is_ended(nodes) and self.find_room_header(nodes, h):
                return True
            # The LIVE button lands on a preview page ("Nhan de xem LIVE"):
            # one more tap enters the actual room.
            preview = next((n for n in nodes if "nhấn để xem" in n["text"].lower()), None)
            if preview:
                android.tap(preview["cx"], preview["cy"])
            else:
                android.tap(w // 2, int(h * 0.45))
            android.wait(self.room_wait)
            nodes = self.dump_nodes("feed")
            if nodes and not self.is_ended(nodes) and self.find_room_header(nodes, h):
                return True
            self.swipe_next()
        self.log("[seed] khong vao duoc room tu nut LIVE")
        return False

    def swipe_next(self):
        """Original fixed swipe retained as a backup."""
        # Long swipe: verified to switch rooms on the test devices (a short
        # 80ms flick often fails to register as a page change).
        w, h = android.screen_size()
        android.swipe(w // 2, int(h * 0.72), w // 2, int(h * 0.25), 350)
        android.wait(self.room_wait)

    def swipe_next_verified(self, current_nickname):
        """Try device-specific swipe gestures and verify the LIVE room changed."""
        w, h = android.screen_size()
        timeout = self.device_settings["verify_timeout_seconds"]
        poll = self.device_settings["verify_poll_seconds"]

        for attempt_no, gesture in enumerate(self.device_settings["swipe_attempts"], start=1):
            start_y = int(h * gesture["start_y_percent"] / 100.0)
            end_y = int(h * gesture["end_y_percent"] / 100.0)
            self.log(
                f"[swipe] thu={attempt_no} y={start_y}->{end_y} "
                f"duration={gesture['duration_ms']}ms"
            )
            android.swipe(w // 2, start_y, w // 2, end_y, gesture["duration_ms"])

            deadline = time.time() + timeout
            while time.time() < deadline:
                android.wait(poll)
                nodes = self.dump_nodes(f"verify_{attempt_no}")
                if not nodes or self.is_ended(nodes):
                    continue
                header = self.find_room_header(nodes, h)
                if not header:
                    continue
                next_nickname = header["text"].split(",")[0].strip()
                if next_nickname and next_nickname != current_nickname:
                    self.log(f"[swipe] da doi phong: {current_nickname} -> {next_nickname}")
                    return True

            self.log(f"[swipe] thu={attempt_no} chua doi phong")

        self.log("[swipe] tat ca gesture deu that bai")
        return False

    def identify_and_store(self, header):
        nickname = header["text"].split(",")[0].strip()
        # The streamer avatar sits at the left edge of the header row.
        android.tap(header.get("x1", header["cx"]) + 25, header["cy"])
        android.wait(2.0)

        panel = self.dump_nodes("panel")
        if not self.panel_opened(panel):
            self.log(f"[skip] panel khong mo cho nickname={nickname}")
            return nickname

        try:
            username = self.extract_username(panel)
            if username and username not in self.seen:
                self.seen.add(username)
                try:
                    inserted = self.writer.add_discovered_account(
                        username=username,
                        source=self.discovery_source,
                        device_id=self.device_id,
                        worker_id=self.worker_id,
                        raw_text=f"nickname={nickname}",
                    )
                except Exception as exc:
                    self.log(f"[error] db insert @{username}: {exc}")
                    inserted = None
                if inserted == 1:
                    self.stats["inserted"] += 1
                    self.log(f"[new] @{username} (nickname={nickname})")
                elif inserted == 0:
                    self.stats["exists"] += 1
                    self.log(f"[exists] @{username} (nickname={nickname})")
            elif not username:
                self.stats["no_username"] += 1
                self.log(f"[skip] khong doc duoc username cho nickname={nickname}")
        finally:
            # Close the panel by tapping outside it (matches the human flow;
            # safer than BACK, which exits the room when no panel is open),
            # and confirm it actually closed before the caller swipes on.
            w, h = android.screen_size()
            for _ in range(2):
                android.tap(int(w * 0.42), int(h * 0.37))
                android.wait(1.2)
                if not self.panel_opened(self.dump_nodes("panelclose")):
                    break
        return nickname

    # ---------- daily_ranking flow ----------

    def open_seed_live(self):
        """Open the seed account's live room (entry point for the ranking flow)."""
        if not self.seed:
            self.log("[rank] thieu seed username (--seed hoac LIVE_CRAWLER_SEED_USERNAME)")
            return False
        self.go_home_feed()
        _, h = android.screen_size()
        rk = self.device_settings["ranking"]
        verify_timeout = max(1.0, float(rk.get("seed_live_verify_timeout_seconds", 14.0)))
        poll = max(0.5, float(rk.get("seed_live_verify_poll_seconds", 1.0)))
        for attempt in (1, 2):
            self.log(f"[rank] mo seed live @{self.seed} (lan {attempt})")
            android.open_url(f"https://www.tiktok.com/@{self.seed}/live")
            deadline = time.time() + max(float(self.room_wait), verify_timeout)
            while time.time() < deadline:
                android.wait(poll)
                nodes = self.dump_nodes("rank_seed")
                if self.is_live_room_surface(nodes, h):
                    return True
        self.log(f"[rank] seed @{self.seed} khong o trong live")
        return False

    @staticmethod
    def extract_daily_rank(nodes):
        for n in nodes:
            text = (n.get("text") or "").strip().lower()
            if not RANKING_PILL_RE.search(text):
                continue
            match = DAILY_RANK_RE.search(text)
            if match:
                try:
                    return int(match.group(1))
                except ValueError:
                    return 0
        return 0

    def find_daily_rank_pill(self):
        nodes = self.dump_nodes("rank_pill")
        pill = next((n for n in nodes if RANKING_PILL_RE.search(n["text"])), None)
        return pill, self.extract_daily_rank(nodes)

    def find_rank_entry_pill(self, allow_fallback=False):
        nodes = self.dump_nodes("rank_pill")
        daily = next((n for n in nodes if RANKING_PILL_RE.search(n["text"])), None)
        if daily:
            return daily, self.extract_daily_rank(nodes), "daily"

        w, h = android.screen_size()
        top_limit = int(h * 0.18)
        left_limit = int(w * 0.55)
        level = next(
            (
                n for n in nodes
                if n["cy"] <= top_limit
                and n["cx"] <= left_limit
                and LEVEL_RANK_PILL_RE.search(n["text"])
            ),
            None,
        )
        if level:
            return level, 0, "level"

        if not allow_fallback:
            return None, 0, "none"

        rk = self.device_settings["ranking"]
        return {
            "text": "fallback_rank_pill",
            "cx": int(w * float(rk.get("fallback_pill_x_percent", 18)) / 100.0),
            "cy": int(h * float(rk.get("fallback_pill_y_percent", 10)) / 100.0),
        }, 0, "fallback"

    def ensure_daily_ranking_chip(self):
        """Select the "Bảng xếp hạng hằng ngày" sub-chip BY COORDINATE.

        The sub-chip strip is inside the Lynx overlay and is NOT readable by
        uiautomator, so it cannot be located via XML. When the board is opened
        from a level/tier pill (e.g. "Cấp A3 hạng 63") the sub-chip defaults to
        that tier and the list shows the wrong ranks (verified on device: the
        tier list, not the global daily list). Tapping the daily sub-chip
        switches to the global daily ranking; tapping an already-selected chip
        is harmless.
        """
        w, h = android.screen_size()
        rk = self.device_settings["ranking"]
        tab_x = int(w * float(rk.get("daily_top_tab_x_percent", 27)) / 100.0)
        tab_y = int(h * float(rk.get("daily_top_tab_y_percent", 36)) / 100.0)
        android.tap(tab_x, tab_y)
        android.wait(float(rk.get("daily_top_tab_wait_seconds", 0.8)))

        x = int(w * float(rk.get("daily_chip_x_percent", 26)) / 100.0)
        y = int(h * float(rk.get("daily_chip_y_percent", 42.5)) / 100.0)
        android.tap(x, y)
        android.wait(float(rk.get("daily_chip_wait_seconds", 1.5)))
        return True

    def ensure_popular_ranking_tab(self):
        """Select the top Popular/LIVE Thinh hanh ranking tab by coordinate."""
        w, h = android.screen_size()
        rk = self.device_settings["ranking"]
        x = int(w * float(rk.get("popular_top_tab_x_percent", 70)) / 100.0)
        y = int(h * float(rk.get("popular_top_tab_y_percent", 36)) / 100.0)
        self.log(f"[popular] chon tab LIVE Thinh hanh tai ({x},{y})")
        android.tap(x, y)
        android.wait(float(rk.get("popular_top_tab_wait_seconds", 1.2)))
        return True

    def open_daily_ranking(self):
        """Tap the DAILY ranking pill in the current room to open the board.

        Only "Hạng N hằng ngày" is tapped; the level pill ("Cấp A1 hạng 9")
        opens a different (tier) board and is ignored. The pill text is
        XML-readable; the resulting panel is not, so callers work by
        coordinates afterwards.
        """
        pill, rank, kind = self.find_rank_entry_pill(allow_fallback=False)
        if not pill:
            return False
        suffix = f" anchor_rank={rank}" if rank else ""
        self.log(f"[rank] mo bang xep hang tu pill: {pill['text']!r} kind={kind}{suffix}")
        android.tap(pill["cx"], pill["cy"])
        android.wait(float(self.device_settings["ranking"]["panel_open_wait_seconds"]))
        # Always select the daily sub-chip: the board may default to a tier chip.
        self.ensure_daily_ranking_chip()
        return True

    def open_daily_ranking_with_anchor(self):
        pill, rank, kind = self.find_rank_entry_pill(allow_fallback=True)
        if not pill:
            return 0
        self.log(f"[rank] mo bang xep hang tu pill: {pill['text']!r} kind={kind} anchor_rank={rank or '-'}")
        android.tap(pill["cx"], pill["cy"])
        android.wait(float(self.device_settings["ranking"]["panel_open_wait_seconds"]))
        if kind != "daily":
            self.ensure_daily_ranking_chip()
        return rank

    def open_daily_ranking_entry(self, allow_fallback=False):
        """Open ranking and report success even when the pill has no daily rank.

        This is the new daily-rank entry helper. The old int-returning
        open_daily_ranking_with_anchor() is kept for backup compatibility.
        """
        pill, rank, kind = self.find_rank_entry_pill(allow_fallback=allow_fallback)
        if not pill:
            return {"opened": False, "rank": 0, "kind": "none"}
        self.log(f"[rank-v2] mo bang tu pill: {pill['text']!r} kind={kind} anchor_rank={rank or '-'}")
        android.tap(pill["cx"], pill["cy"])
        android.wait(float(self.device_settings["ranking"]["panel_open_wait_seconds"]))
        # Always ensure the daily tab is selected: the panel may open on a
        # different tab even from a daily pill.
        self.ensure_daily_ranking_chip()
        return {"opened": True, "rank": rank or 0, "kind": kind}

    def open_popular_ranking_entry(self, allow_fallback=True):
        """Open ranking panel and switch to the Popular/LIVE Thinh hanh tab."""
        pill, rank, kind = self.find_rank_entry_pill(allow_fallback=allow_fallback)
        if not pill:
            return {"opened": False, "rank": 0, "kind": "none"}
        self.log(f"[popular] mo bang tu pill: {pill['text']!r} kind={kind} anchor_rank={rank or '-'}")
        android.tap(pill["cx"], pill["cy"])
        android.wait(float(self.device_settings["ranking"]["panel_open_wait_seconds"]))
        self.ensure_popular_ranking_tab()
        return {"opened": True, "rank": rank or 0, "kind": kind}

    def tap_popular_sticky_host_row(self):
        """Tap the bottom sticky host row in the Popular board.

        User-observed behavior: after entering a live room from Popular, reopening
        the ranking board and tapping this sticky row snaps that same account to
        the top of the visible Popular list. We use it as a position recovery
        action only; the sticky row itself is not stored as a collected account.
        """
        w, h = android.screen_size()
        rk = self.device_settings["ranking"]
        x = int(w * float(rk.get("popular_sticky_host_avatar_x_percent", 15)) / 100.0)
        y = int(h * float(rk.get("sticky_host_row_y_percent", 92)) / 100.0)
        self.log(f"[popular] tap sticky host avatar tai ({x},{y}) de snap ve account hien tai")
        android.tap(x, y)
        android.wait(float(rk.get("sticky_host_row_wait_seconds", 2.0)))
        return (x, y)

    def scroll_popular_next_page(self):
        """Scroll the Popular list by a measured row-step page."""
        w, h = android.screen_size()
        rk = self.device_settings["ranking"]
        x = w // 2
        start_y = int(h * float(rk.get("popular_scroll_start_y_percent", 84)) / 100.0)
        end_y = int(h * float(rk.get("popular_scroll_end_y_percent", 55)) / 100.0)
        duration = int(rk.get("popular_scroll_duration_ms", rk.get("row_scroll_duration_ms", 420)))
        android.swipe(x, start_y, x, end_y, duration)
        android.wait(1.0)

    def rank_row_ys(self, screen_h):
        return [int(screen_h * p / 100.0) for p in self.device_settings["ranking"]["row_y_percents"]]

    def _load_livecheck_image(self):
        """Screenshot to the livecheck path and return a PIL image (or None)."""
        from PIL import Image

        path = Path("data") / f"live_crawler_{self.device_id or 'default'}_livecheck.png"
        if not android.screenshot(path):
            return None
        try:
            return Image.open(path).convert("RGB")
        except Exception:
            return None

    @staticmethod
    def _ring_pink_ratio_img(img, cx, cy, r):
        """Fraction of pink pixels on the circle of radius r around (cx, cy) in an
        already-loaded image. Pure, so it is unit-testable without a device."""
        import math

        width, height = img.size
        pink = 0
        total = 0
        for ang in range(0, 360, 6):
            x = int(cx + r * math.cos(math.radians(ang)))
            y = int(cy + r * math.sin(math.radians(ang)))
            if 0 <= x < width and 0 <= y < height:
                px = img.getpixel((x, y))
                red, green, blue = px[0], px[1], px[2]
                total += 1
                if red > 150 and blue > 90 and green < 140 and (red - green) > 40:
                    pink += 1
        return pink / total if total else 0.0

    def avatar_ring_pink_ratio(self, cx, cy, radius=None):
        """Fraction of pink pixels on the avatar's ring circle.

        Live ranking accounts show a pink/magenta ring + live badge on their
        avatar; non-live accounts have a plain avatar. Verified on device: live
        rows measure ~0.20-0.33, non-live ~0.0, so a ~0.15 threshold separates
        them. This avoids tapping live rows (which jump into the room) during
        the ranking walk.
        """
        rk = self.device_settings["ranking"]
        r = int(radius if radius is not None else rk.get("avatar_ring_radius_px", 46))
        img = self._load_livecheck_image()
        if img is None:
            return 0.0
        return self._ring_pink_ratio_img(img, cx, cy, r)

    def rank_avatar_is_live(self, cx, cy, radii=None):
        """True if the avatar at (cx, cy) has a live pink ring.

        Podium cards (rank 1-3) have LARGER avatars than list rows and rank 1 is
        the biggest (center pedestal), so a single list-row radius can sample
        INSIDE a podium avatar and miss the ring. For those, pass `radii` (a list)
        and we take the max pink ratio across them from ONE screenshot. Non-live
        avatars read ~0 at every radius (device-verified on ranks 1 and 3), so the
        max is safe. List rows keep the single calibrated radius.
        """
        rk = self.device_settings["ranking"]
        thr = float(rk.get("live_pink_ratio_threshold", 0.15))
        if radii:
            img = self._load_livecheck_image()
            if img is None:
                return False
            best = max(self._ring_pink_ratio_img(img, cx, cy, int(r)) for r in radii)
            return best >= thr
        return self.avatar_ring_pink_ratio(cx, cy) >= thr

    @staticmethod
    def region_signature_stats(img, region_px, expected_rgb, tolerance, step=4):
        """Pure pixel stats for one ROI: color-match ratio, mean RGB, luminance
        variance. Kept side-effect-free so it can be unit-tested with a synthetic
        image (no device/screenshot needed)."""
        x0, y0, x1, y1 = region_px
        width, height = img.size
        x0 = max(0, min(width - 1, int(x0)))
        y0 = max(0, min(height - 1, int(y0)))
        x1 = max(x0 + 1, min(width, int(x1)))
        y1 = max(y0 + 1, min(height, int(y1)))
        er, eg, eb = (int(expected_rgb[0]), int(expected_rgb[1]), int(expected_rgb[2]))
        tol = int(tolerance)
        step = max(1, int(step))
        total = matched = 0
        sum_r = sum_g = sum_b = 0
        sum_l = sum_l2 = 0.0
        for y in range(y0, y1, step):
            for x in range(x0, x1, step):
                px = img.getpixel((x, y))
                r, g, b = px[0], px[1], px[2]
                total += 1
                if abs(r - er) <= tol and abs(g - eg) <= tol and abs(b - eb) <= tol:
                    matched += 1
                sum_r += r
                sum_g += g
                sum_b += b
                lum = 0.299 * r + 0.587 * g + 0.114 * b
                sum_l += lum
                sum_l2 += lum * lum
        if total == 0:
            return {"samples": 0, "match_ratio": 0.0, "mean_rgb": [0, 0, 0], "variance": 0.0}
        mean_l = sum_l / total
        variance = max(0.0, sum_l2 / total - mean_l * mean_l)
        return {
            "samples": total,
            "match_ratio": matched / total,
            "mean_rgb": [round(sum_r / total, 1), round(sum_g / total, 1), round(sum_b / total, 1)],
            "variance": round(variance, 1),
        }

    def capture_board_signature(self, sig=None, tag="boardcheck"):
        """Screenshot the board ROI and return its signature stats (or None on a
        screenshot/decoding failure). ROI is derived from the actual screenshot
        dimensions so it is resolution-independent."""
        from PIL import Image

        rk = self.device_settings["ranking"]
        sig = sig if sig is not None else (rk.get("board_signature") or {})
        path = Path("data") / f"live_crawler_{self.device_id or 'default'}_{tag}.png"
        if not android.screenshot(path):
            return None
        try:
            img = Image.open(path).convert("RGB")
        except Exception:
            return None
        w, h = img.size
        x0 = w * float(sig.get("roi_x_percent", 6)) / 100.0
        y0 = h * float(sig.get("roi_y_percent", 40)) / 100.0
        x1 = x0 + w * float(sig.get("roi_w_percent", 88)) / 100.0
        y1 = y0 + h * float(sig.get("roi_h_percent", 8)) / 100.0
        stats = self.region_signature_stats(
            img, (x0, y0, x1, y1),
            sig.get("expected_rgb", [245, 245, 245]),
            float(sig.get("color_tolerance", 26)),
            int(sig.get("sample_step", 4)),
        )
        stats["roi_px"] = [int(x0), int(y0), int(x1), int(y1)]
        stats["screenshot"] = str(path)
        return stats

    def board_open_verified(self):
        """True if the Daily board looks open on a screenshot.

        SCAFFOLD: returns True unchanged when `board_signature.enabled` is false,
        so it is a no-op until calibrated per device. When enabled, it compares a
        board ROI against the calibrated color-match ratio (and optionally the
        luminance variance) to reject a live-room frame. Fails OPEN on screenshot
        errors so a transient capture failure never blocks the walk.
        """
        rk = self.device_settings["ranking"]
        sig = rk.get("board_signature") or {}
        if not sig.get("enabled", False):
            return True
        stats = self.capture_board_signature(sig)
        if stats is None:
            self.log("[rank-board] verify: screenshot failed -> fail-open")
            return True
        ok = stats["match_ratio"] >= float(sig.get("min_match_ratio", 0.7))
        if sig.get("use_variance", False):
            ok = ok and stats["variance"] <= float(sig.get("max_variance", 900.0))
        self.log(
            f"[rank-board] verify match={stats['match_ratio']:.2f} "
            f"var={stats['variance']:.0f} mean={stats['mean_rgb']} -> {'OK' if ok else 'FAIL'}"
        )
        return ok

    def scroll_ranking_toward_top(self, times):
        w, h = android.screen_size()
        rk = self.device_settings["ranking"]
        for i in range(max(0, int(times))):
            self.log(f"[rank] ve dau bang xep hang ({i + 1}/{times})")
            android.swipe(
                w // 2,
                int(h * rk["top_scroll_start_y_percent"] / 100.0),
                w // 2,
                int(h * rk["top_scroll_end_y_percent"] / 100.0),
                int(rk["top_scroll_duration_ms"]),
            )
            android.wait(1.0)

    def scroll_ranking_next_page(self):
        w, h = android.screen_size()
        rk = self.device_settings["ranking"]
        visible_rows = max(1, int(rk.get("visible_rows", 5)))
        row_top = h * float(rk.get("row_area_top_y_percent", 55)) / 100.0
        row_bottom = h * float(rk.get("row_area_bottom_y_percent", 86)) / 100.0
        row_height = max(1.0, (row_bottom - row_top) / visible_rows)
        step = max(1, min(visible_rows, int(rk.get("scroll_rank_step", 3))))
        distance = row_height * step
        start_y = int(row_bottom)
        end_y = int(max(row_top, row_bottom - distance))
        duration = int(rk.get("row_scroll_duration_ms", rk.get("scroll_duration_ms", 500)))
        self.log(
            f"[rank-scroll] visible_rows={visible_rows} step={step} "
            f"row_height={row_height:.1f} y={start_y}->{end_y} duration={duration}ms"
        )
        android.swipe(
            w // 2,
            start_y,
            w // 2,
            end_y,
            duration,
        )
        android.wait(1.2)

    def scroll_ranking_prev_page(self):
        """Scroll the list UP by scroll_rank_step rows (toward lower ranks).

        Mirror of scroll_ranking_next_page: swipe from the top of the row area
        downward so board content moves up toward rank 1. Used by anchored
        navigation to reach a rank ABOVE the current host anchor.
        """
        w, h = android.screen_size()
        rk = self.device_settings["ranking"]
        visible_rows = max(1, int(rk.get("visible_rows", 5)))
        row_top = h * float(rk.get("row_area_top_y_percent", 55)) / 100.0
        row_bottom = h * float(rk.get("row_area_bottom_y_percent", 86)) / 100.0
        row_height = max(1.0, (row_bottom - row_top) / visible_rows)
        step = max(1, min(visible_rows, int(rk.get("scroll_rank_step", 3))))
        distance = row_height * step
        start_y = int(row_top)
        end_y = int(min(row_bottom, row_top + distance))
        duration = int(rk.get("row_scroll_duration_ms", rk.get("scroll_duration_ms", 500)))
        self.log(f"[rank-scroll-up] step={step} row_height={row_height:.1f} y={start_y}->{end_y}")
        android.swipe(w // 2, start_y, w // 2, end_y, duration)
        android.wait(1.2)

    def enter_ranking_from_feed(self, max_rooms_tried=8):
        """Enter live rooms from the feed until one shows the daily pill."""
        _, h = android.screen_size()
        if not self.enter_live_feed():
            return False
        for _ in range(max_rooms_tried):
            if self.open_daily_ranking():
                return True
            # This room has no daily pill; move to the next live room.
            nodes = self.dump_nodes("rank_findpill")
            header = self.find_room_header(nodes, h)
            nickname = header["text"].split(",")[0].strip() if header else ""
            if not self.swipe_next_verified(nickname):
                if not self.enter_live_feed():
                    return False
        self.log("[rank] khong gap room nao co pill daily")
        return False

    def read_username_after_row_tap(self):
        """After tapping a ranking row, read the username from whichever surface
        appears: the profile panel (usual) or the streamer's live room (the
        user warned this can happen for currently-live accounts)."""
        _, h = android.screen_size()
        rk = self.device_settings["ranking"]
        nodes = self.dump_nodes("rank_rowtap")
        anchor_rank = self.extract_daily_rank(nodes)

        if self.panel_opened(nodes):
            return self.extract_username(nodes), "panel", anchor_rank

        header = self.find_room_header(nodes, h)
        if header:
            # Landed inside the streamer's room: open their profile via avatar.
            android.tap(header.get("x1", header["cx"]) + 25, header["cy"])
            android.wait(float(rk["profile_wait_seconds"]))
            panel = self.dump_nodes("rank_room_panel")
            return self.extract_username(panel), "room", anchor_rank

        return "", "none", anchor_rank

    def store_username(self, username, nickname):
        if not username or username in self.seen:
            return
        self.seen.add(username)
        try:
            inserted = self.writer.add_discovered_account(
                username=username,
                source=self.discovery_source,
                device_id=self.device_id,
                worker_id=self.worker_id,
                raw_text=nickname,
            )
        except Exception as exc:
            self.log(f"[error] db insert @{username}: {exc}")
            return
        if inserted == 1:
            self.stats["inserted"] += 1
            self.log(f"[new] @{username}")
        elif inserted == 0:
            self.stats["exists"] += 1
            self.log(f"[exists] @{username}")

    def process_ranking_target_detail(self, x, y, target_rank=None):
        """Tap one ranking target, read+store the username, return to the board.

        Always leaves the phone on the daily board (re-opening it if a live row
        entered a room).
        """
        rk = self.device_settings["ranking"]
        android.tap(x, y)
        android.wait(float(rk["profile_wait_seconds"]))

        username, surface, anchor_rank = self.read_username_after_row_tap()
        before = len(self.seen)
        new_stored = False
        if username:
            raw = f"ranking rank={target_rank or '-'} surface={surface}"
            self.store_username(username, raw)
            self.stats["rooms"] += 1
            if len(self.seen) > before:
                new_stored = True
        else:
            self.stats["no_username"] += 1

        android.back()
        android.wait(1.2)
        if surface == "room":
            # A live row entered that streamer's room. Stay in this live: it is
            # the selected ranked account, so its daily-rank pill is the safest
            # way back to the same board position. Do not jump to home/feed.
            reopened_rank = 0
            for attempt in range(3):
                reopened_rank = self.open_daily_ranking_with_anchor()
                if reopened_rank:
                    anchor_rank = reopened_rank
                    break
                self.log(f"[rank] chua thay pill daily trong live hien tai, thu lai {attempt + 1}/3")
                android.wait(1.2)
            if not reopened_rank:
                self.log("[rank] khong mo lai duoc bang tu live hien tai")
        return {
            "new_stored": new_stored,
            "surface": surface,
            "anchor_rank": anchor_rank or 0,
            "username": username,
            "ranking_reopened": surface != "room" or bool(anchor_rank),
        }

    def process_ranking_target(self, x, y):
        """Tap one ranking target, read+store the username, return True if new."""
        if self.stats["rooms"] >= self.max_rooms:
            return False
        return bool(self.process_ranking_target_detail(x, y).get("new_stored"))

    def process_daily_rank_target_v2(self, x, y, target_rank):
        """New daily-rank row processor.

        If a row opens a LIVE, stay in that LIVE and reopen the ranking from
        there. When the current LIVE only exposes a level/tier pill, keep using
        target_rank as the anchor because that is the ranked row we just tapped.
        """
        rk = self.device_settings["ranking"]
        android.tap(x, y)
        android.wait(float(rk["profile_wait_seconds"]))

        username, surface, anchor_rank = self.read_username_after_row_tap()
        before = len(self.seen)
        if username:
            self.store_username(username, f"daily_rank_v2 rank={target_rank} surface={surface}")
            self.stats["rooms"] += 1
        else:
            self.stats["no_username"] += 1

        android.back()
        android.wait(1.2)

        opened = True
        if surface == "room":
            opened = False
            for attempt in range(3):
                entry = self.open_daily_ranking_entry(allow_fallback=True)
                if entry["opened"]:
                    opened = True
                    anchor_rank = int(entry.get("rank") or 0) or int(target_rank or 0)
                    break
                self.log(f"[rank-v2] chua mo lai duoc bang tu live hien tai {attempt + 1}/3")
                android.wait(1.2)
            if not opened:
                self.log("[rank-v2] khong quay lai duoc bang tu live hien tai")

        return {
            "new_stored": bool(username and len(self.seen) > before),
            "surface": surface,
            "anchor_rank": anchor_rank or 0,
            "username": username,
            "ranking_reopened": opened,
        }

    def run_daily_ranking_backup(self):
        """Collect usernames from daily ranking in rank order.

        The seed can be any rank. We use the "Hang N hang ngay" pill as an
        anchor, move the ranking sheet back to rank 1, then walk ranks 1..N.
        When tapping a LIVE account jumps into that creator's room, the same
        pill re-opens the board around the current rank so the cursor can
        continue from the next rank.
        """
        w, h = android.screen_size()
        rk = self.device_settings["ranking"]
        row_x = int(w * rk["row_x_percent"] / 100.0)
        row_ys = self.rank_row_ys(h)
        visible_rows = max(1, min(len(row_ys), int(rk.get("visible_rows", len(row_ys)))))
        end_rank = max(1, min(99, int(self.max_rooms)))

        # The daily board is global: any live room showing the daily pill opens
        # it. Prefer the seed live; otherwise try live rooms from the feed.
        entered = self.open_seed_live() if self.seed else False
        anchor_rank = 0
        if entered:
            opened_rank = self.open_daily_ranking_with_anchor()
            anchor_rank = opened_rank
        if not (entered and anchor_rank):
            if self.seed:
                self.log("[rank] seed khong live/khong co pill daily, dung live feed")
            if not self.enter_ranking_from_feed(int(rk.get("max_feed_rooms_tried", 8))):
                self.log("[stop] khong mo duoc bang xep hang hang ngay")
                return self.stats
            anchor_rank = 0

        if anchor_rank:
            self.log(f"[rank] seed anchor_rank={anchor_rank}")
        else:
            self.log("[rank] khong doc duoc seed rank, vuot ve dau bang bang gioi han an toan")

        max_top_scrolls = max(1, int(rk.get("max_top_scrolls", 24)))
        if anchor_rank > 1:
            top_scrolls = min(max_top_scrolls, ((anchor_rank - 1) // visible_rows) + 2)
        else:
            top_scrolls = 1 if not anchor_rank else 0
        self.scroll_ranking_toward_top(top_scrolls)

        visible_start = 1
        target_rank = 1
        page_scrolls = 0
        max_page_scrolls = max(1, int(rk.get("max_scrolls", 8)) + max_top_scrolls)
        while target_rank <= end_rank and page_scrolls <= max_page_scrolls:
            while target_rank >= visible_start + visible_rows:
                self.scroll_ranking_next_page()
                visible_start += visible_rows
                page_scrolls += 1
                if page_scrolls > max_page_scrolls:
                    self.log("[rank] qua gioi han scroll page, dung")
                    return self.stats

            row_index = max(0, min(visible_rows - 1, target_rank - visible_start))
            self.log(f"[rank] tap rank={target_rank} visible_start={visible_start} row={row_index + 1}")
            result = self.process_ranking_target_detail(row_x, row_ys[row_index], target_rank=target_rank)
            target_rank += 1

            if result.get("surface") == "room":
                if not result.get("ranking_reopened"):
                    self.log("[rank] dung vi khong quay lai duoc bang xep hang tu live hien tai")
                    return self.stats
                anchor = int(result.get("anchor_rank") or 0)
                if anchor:
                    visible_start = max(1, anchor - 2)
                    target_rank = max(target_rank, anchor + 1)
                    self.log(f"[rank] quay lai bang tu live anchor={anchor}, tiep tuc rank={target_rank}")
                else:
                    visible_start = max(1, target_rank - visible_rows + 1)
                    self.log(f"[rank] quay lai bang tu live nhung khong co anchor, tiep tuc rank={target_rank}")

        return self.stats

    def run_daily_ranking(self):
        """Run the documented daily_rank state machine.

        The older coordinate loop remains in run_daily_ranking_backup() for
        rollback/testing.
        """
        controller = DailyRankController(self)
        return controller.run(seed_username=self.seed, end_rank=self.max_rooms)

    def process_popular_target_detail(self, x, y, target_rank=None):
        """Tap one Popular target, read/store username, and return to Popular.

        Important Popular behavior from device observation:
        - tapping a non-live account usually opens a profile panel;
        - tapping a live account can drop into that live room;
        - from that live room, reopening Popular and tapping the bottom sticky
          host row snaps that same account to the top visible row.

        This method uses the sticky row only as a recovery/navigation action; it
        does not store the sticky row itself. After the snap, it taps the top row
        and reads the username from that account as the user requested.
        """
        rk = self.device_settings["ranking"]
        w, h = android.screen_size()
        row_x = int(w * float(rk.get("row_x_percent", 42)) / 100.0)
        popular_row_ys = [
            int(h * float(p) / 100.0)
            for p in (rk.get("popular_row_y_percents") or rk.get("row_y_percents") or [48, 55, 62, 69, 77, 84])
        ]
        top_row_y = popular_row_ys[0] if popular_row_ys else y

        android.tap(x, y)
        android.wait(float(rk["profile_wait_seconds"]))

        username, surface, anchor_rank = self.read_username_after_row_tap()
        final_username = username
        final_surface = surface
        final_anchor_rank = anchor_rank or 0
        sticky_recovered = False
        sticky_read_username = ""
        ranking_reopened = surface != "room"

        if surface == "room" and rk.get("popular_sticky_read_after_live", True):
            # read_username_after_row_tap() opens the room owner's profile panel.
            # Close that panel back to the live room before reopening the board.
            android.back()
            android.wait(float(rk.get("panel_close_wait_seconds", 1.2)))

            entry = {"opened": False}
            for attempt in range(3):
                entry = self.open_popular_ranking_entry(allow_fallback=True)
                if entry.get("opened"):
                    break
                self.log(f"[popular] chua mo lai duoc tab popular truoc sticky {attempt + 1}/3")
                android.wait(1.2)

            if entry.get("opened"):
                ranking_reopened = True
                self.tap_popular_sticky_host_row()
                sticky_recovered = True
                self.log(f"[popular] sticky da snap rank={target_rank or '-'} len top row, tap top row de doc user")
                android.tap(row_x, top_row_y)
                android.wait(float(rk["profile_wait_seconds"]))
                sticky_username, sticky_surface, sticky_anchor_rank = self.read_username_after_row_tap()
                sticky_read_username = sticky_username
                if sticky_username:
                    final_username = sticky_username
                    final_surface = sticky_surface
                    final_anchor_rank = sticky_anchor_rank or final_anchor_rank
                else:
                    self.log("[popular] sticky top row khong doc duoc username, dung username doc trong room lam fallback")
            else:
                ranking_reopened = False

        before = len(self.seen)
        if final_username:
            raw = (
                f"popular rank={target_rank or '-'} surface={final_surface}"
                f" sticky={1 if sticky_recovered else 0}"
            )
            self.store_username(final_username, raw)
            self.stats["rooms"] += 1
        else:
            self.stats["no_username"] += 1

        android.back()
        android.wait(float(rk.get("panel_close_wait_seconds", 1.2)))

        if final_surface == "room":
            ranking_reopened = False
            for attempt in range(3):
                entry = self.open_popular_ranking_entry(allow_fallback=True)
                if entry.get("opened"):
                    ranking_reopened = True
                    break
                self.log(f"[popular] chua mo lai duoc tab popular {attempt + 1}/3")
                android.wait(1.2)

        return {
            "username": final_username,
            "surface": final_surface,
            "first_surface": surface,
            "anchor_rank": final_anchor_rank,
            "new_stored": bool(final_username and len(self.seen) > before),
            "ranking_reopened": ranking_reopened,
            "sticky_recovered": sticky_recovered,
            "sticky_read_username": sticky_read_username,
        }

    def run_popular(self):
        """Collect usernames from Popular via the independent v2 flow.

        The older in-file Popular prototype is intentionally kept above as
        backup/debug code, but the active `--mode popular` path no longer uses
        the daily_rank-style coordinate loop.
        """
        from new_id_collector.popular_flow import PopularFlow

        return PopularFlow(self).run()

    # ---------- main loop ----------

    def run(self):
        if self.mode == "popular":
            return self.run_popular()
        if self.mode == "daily_ranking":
            return self.run_daily_ranking()

        _, screen_h = android.screen_size()
        if not self.enter_live_feed():
            self.log("[stop] khong vao duoc live feed")
            return self.stats

        last_nick = ""
        stuck = 0
        while self.stats["rooms"] < self.max_rooms:
            nodes = self.dump_nodes("room")
            header = None if self.is_ended(nodes) else self.find_room_header(nodes, screen_h)

            if not header:
                self.stats["reseeds"] += 1
                self.log("[reseed] man hinh khong phai live room, vao lai live feed")
                if not self.enter_live_feed():
                    break
                last_nick = ""
                continue

            nickname = header["text"].split(",")[0].strip()
            if nickname == last_nick:
                stuck += 1
                if stuck >= 3:
                    self.stats["reseeds"] += 1
                    self.log("[reseed] vuot khong doi room, vao lai live feed")
                    if not self.enter_live_feed():
                        break
                    last_nick = ""
                    stuck = 0
                    continue
            else:
                stuck = 0
                self.stats["rooms"] += 1
                last_nick = self.identify_and_store(header)
                if self.stats["rooms"] >= self.max_rooms:
                    # Last configured room processed: exit without the
                    # (useless) verified swipe toward a room we won't visit.
                    break

            if not self.swipe_next_verified(last_nick):
                self.stats["reseeds"] += 1
                self.log("[reseed] swipe verified that bai, vao lai live feed")
                if not self.enter_live_feed():
                    break
                last_nick = ""
                stuck = 0

        return self.stats


def main():
    # Nicknames carry Vietnamese/Thai/emoji; never let a cp1252 console crash the crawl.
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

    parser = argparse.ArgumentParser(description="TikTok LIVE feed username crawler")
    parser.add_argument("--device", default=os.getenv("ANDROID_DEVICE_ID", ""))
    parser.add_argument("--max-rooms", type=int, default=int(os.getenv("LIVE_CRAWLER_MAX_ROOMS", "30")))
    parser.add_argument("--room-wait", type=float, default=float(os.getenv("LIVE_CRAWLER_ROOM_WAIT_SECONDS", "6")))
    parser.add_argument("--max-feed-swipes", type=int, default=int(os.getenv("LIVE_CRAWLER_MAX_FEED_SWIPES", "15")))
    parser.add_argument(
        "--mode",
        choices=("feed", "daily_ranking", "popular"),
        default=os.getenv("LIVE_CRAWLER_MODE", "feed"),
        help="feed = swipe LIVE feed; daily_ranking = daily ranking board; popular = LIVE Thinh hanh ranking tab",
    )
    parser.add_argument(
        "--seed",
        default=os.getenv("LIVE_CRAWLER_SEED_USERNAME", ""),
        help="Seed account whose live room hosts the ranking board (daily_ranking/popular mode)",
    )
    parser.add_argument(
        "--source",
        choices=DISCOVERY_SOURCES,
        default=os.getenv("LIVE_CRAWLER_SOURCE", ""),
        help="Discovery source stored in accounts and account_discovery_logs",
    )
    args = parser.parse_args()

    config.ANDROID_DEVICE_ID = args.device.strip()
    worker_id = os.getenv("LIVE_CRAWLER_WORKER_ID", "live_crawler_01")
    logger = setup_logger(os.getenv("LIVE_CRAWLER_LOG_FILE", "data/live_crawler.log"))

    # Default the DB source label to match the navigation mode.
    source = args.source or (
        "daily_ranking" if args.mode == "daily_ranking"
        else ("popular" if args.mode == "popular" else "feed")
    )

    crawler = LiveCrawler(
        device_id=config.ANDROID_DEVICE_ID,
        worker_id=worker_id,
        max_rooms=max(1, args.max_rooms),
        room_wait=max(2.0, args.room_wait),
        logger=logger,
        max_feed_swipes=max(1, args.max_feed_swipes),
        discovery_source=source,
        mode=args.mode,
        seed=args.seed,
    )
    crawler.log(
        f"live_crawler started device={config.ANDROID_DEVICE_ID or 'default'} mode={crawler.mode} "
        f"max_rooms={crawler.max_rooms} room_wait={crawler.room_wait:g}s "
        f"source={crawler.discovery_source} seed={crawler.seed or '-'} "
        f"device_settings={crawler.device_settings['settings_path']}"
    )
    stats = crawler.run()
    summary = (
        f"\nLive crawler summary\n"
        f"Rooms visited: {stats['rooms']}\n"
        f"New usernames inserted: {stats['inserted']}\n"
        f"Already existed: {stats['exists']}\n"
        f"Rooms without readable username: {stats['no_username']}\n"
        f"Reseeds: {stats['reseeds']}"
    )
    crawler.log(summary)


if __name__ == "__main__":
    main()
