"""Independent Popular/LIVE Thinh hanh collector flow.

This module intentionally keeps Popular navigation separate from the older
daily_rank coordinate/state machine. It reuses only low-level primitives from
LiveCrawler (ADB wrapper access, XML dump, username extraction/store), but owns
the Popular-specific board opening, row walking, sticky-row recovery, and scroll
cursor.
"""

import re
import unicodedata

from worker import android


def _fold_text(text):
    text = unicodedata.normalize("NFKD", text or "")
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    return text.lower()


POPULAR_PILL_RE = re.compile(r"(thinh\s*hanh|popular|trending)")


class PopularFlow:
    """Scan Popular ranks by row list, not by daily_rank podium logic."""

    def __init__(self, crawler):
        self.crawler = crawler
        self.rk = crawler.device_settings["ranking"]

    def log(self, message):
        self.crawler.log(message)

    def _point(self, x_percent, y_percent):
        w, h = android.screen_size()
        return (
            int(w * float(x_percent) / 100.0),
            int(h * float(y_percent) / 100.0),
        )

    def row_points(self):
        w, h = android.screen_size()
        x = int(w * float(self.rk.get("row_x_percent", 42)) / 100.0)
        ys = [
            int(h * float(p) / 100.0)
            for p in (self.rk.get("popular_row_y_percents") or [48, 55, 62, 69, 77, 84])
        ]
        return [(x, y) for y in ys]

    def tap_popular_tab(self):
        x, y = self._point(
            self.rk.get("popular_top_tab_x_percent", 70),
            self.rk.get("popular_top_tab_y_percent", 36),
        )
        self.log(f"[popular-v2] chon tab LIVE Thinh hanh tai ({x},{y})")
        android.tap(x, y)
        android.wait(float(self.rk.get("popular_top_tab_wait_seconds", 1.2)))

    def find_popular_pill(self):
        """Find a visible 'Hang N Thinh hanh' pill in the current live room."""
        for node in self.crawler.dump_nodes("popular_pill"):
            folded = _fold_text(node.get("text", ""))
            if POPULAR_PILL_RE.search(folded):
                return node
        return None

    def open_popular_board_from_room(self, allow_fallback=True):
        """Open Popular board from the current live room only.

        Prefer an XML-readable Popular/Thinh-hanh pill. If the Lynx pill is not
        XML-readable on this device, use the calibrated top-left badge fallback
        then force-select the Popular tab.
        """
        pill = self.find_popular_pill()
        if pill:
            self.log(f"[popular-v2] mo bang tu pill: {pill.get('text', '')!r}")
            android.tap(pill["cx"], pill["cy"])
        elif allow_fallback:
            x, y = self._point(
                self.rk.get("fallback_pill_x_percent", 18),
                self.rk.get("fallback_pill_y_percent", 10),
            )
            self.log(f"[popular-v2] khong thay pill XML, fallback tap badge ({x},{y})")
            android.tap(x, y)
        else:
            return False

        android.wait(float(self.rk.get("panel_open_wait_seconds", 3.0)))
        self.tap_popular_tab()
        return True

    def tap_sticky_host_row(self):
        x, y = self._point(
            self.rk.get("popular_sticky_host_avatar_x_percent", 15),
            self.rk.get("sticky_host_row_y_percent", 92),
        )
        self.log(f"[popular-v2] tap sticky avatar ({x},{y}) de dua live account len top")
        android.tap(x, y)
        android.wait(float(self.rk.get("sticky_host_row_wait_seconds", 2.0)))

    def scroll_next_page(self):
        w, h = android.screen_size()
        start_y = int(h * float(self.rk.get("popular_scroll_start_y_percent", 84)) / 100.0)
        end_y = int(h * float(self.rk.get("popular_scroll_end_y_percent", 55)) / 100.0)
        duration = int(self.rk.get("popular_scroll_duration_ms", 420))
        self.log(f"[popular-v2] scroll rows y={start_y}->{end_y} duration={duration}ms")
        android.swipe(w // 2, start_y, w // 2, end_y, duration)
        android.wait(1.0)

    def read_after_tap(self):
        """Read row-tap result for Popular without tapping the live-room avatar.

        The shared LiveCrawler.read_username_after_row_tap() opens a streamer's
        profile by tapping the avatar if a row lands in a live room. That is OK
        for older flows, but Popular's new rule is different: when a row opens a
        live room, immediately reopen Popular and use the sticky row/top row
        recovery. So here we only classify the surface.
        """
        _, h = android.screen_size()
        nodes = self.crawler.dump_nodes("popular_rowtap")
        anchor_rank = self.crawler.extract_daily_rank(nodes)

        if self.crawler.panel_opened(nodes):
            return self.crawler.extract_username(nodes), "panel", anchor_rank

        if self.crawler.find_room_header(nodes, h):
            return "", "room", anchor_rank

        return "", "none", anchor_rank

    def close_profile_or_panel(self):
        android.back()
        android.wait(float(self.rk.get("panel_close_wait_seconds", 1.2)))

    def store_rank_username(self, rank, username, surface, sticky):
        before = len(self.crawler.seen)
        raw = f"popular_v2 rank={rank} surface={surface} sticky={1 if sticky else 0}"
        self.crawler.store_username(username, raw)
        self.crawler.stats["rooms"] += 1
        return len(self.crawler.seen) > before

    def process_rank(self, rank, target):
        """Tap one Popular row and return current board state metadata."""
        android.tap(*target)
        android.wait(float(self.rk.get("profile_wait_seconds", 2.2)))

        username, surface, anchor_rank = self.read_after_tap()
        final_username = username
        final_surface = surface
        sticky_recovered = False
        board_open = surface != "room"

        if surface == "room":
            # Do NOT tap/open the live owner's avatar here. From the room, open
            # Popular directly, then use sticky avatar -> top row.
            board_open = self.open_popular_board_from_room(allow_fallback=True)
            if board_open:
                self.tap_sticky_host_row()
                sticky_recovered = True
                top_target = self.row_points()[0]
                self.log(f"[popular-v2] rank={rank} da snap len top, tap top row {top_target}")
                android.tap(*top_target)
                android.wait(float(self.rk.get("profile_wait_seconds", 2.2)))
                sticky_username, sticky_surface, sticky_anchor = self.read_after_tap()
                if sticky_username:
                    final_username = sticky_username
                    final_surface = sticky_surface
                    anchor_rank = sticky_anchor
                else:
                    self.log("[popular-v2] sticky top row khong doc duoc username, dung room username fallback")

        if final_username:
            self.store_rank_username(rank, final_username, final_surface, sticky_recovered)
        else:
            self.crawler.stats["no_username"] += 1
            self.log(f"[popular-v2] rank={rank} khong doc duoc username surface={final_surface}")

        if final_surface == "panel":
            self.close_profile_or_panel()
        elif final_surface == "room":
            # We are in a room, not a profile panel. Do not Back. Reopen Popular
            # directly so the next rank starts from the board.
            board_open = self.open_popular_board_from_room(allow_fallback=True)
        else:
            # surface=none normally means the row tap missed or the panel has
            # not become XML-readable. Do NOT press Back here: Back closes the
            # ranking sheet/live and makes following rank taps run on For You.
            board_open = True

        return {
            "username": final_username,
            "surface": final_surface,
            "first_surface": surface,
            "anchor_rank": anchor_rank or 0,
            "sticky_recovered": sticky_recovered,
            "board_open": board_open,
        }

    def run(self):
        if not self.crawler.seed:
            self.log("[popular-v2] thieu seed username dang LIVE")
            return self.crawler.stats
        if not self.crawler.open_seed_live():
            self.log(f"[popular-v2] seed @{self.crawler.seed} khong o trong live")
            return self.crawler.stats
        if not self.open_popular_board_from_room(allow_fallback=True):
            self.log("[popular-v2] khong mo duoc bang LIVE Thinh hanh")
            return self.crawler.stats

        rows = self.row_points()
        visible_rows = max(1, min(len(rows), int(self.rk.get("popular_visible_rows", len(rows)))))
        scroll_step = max(1, min(visible_rows, int(self.rk.get("popular_scroll_rank_step", 3))))
        end_rank = max(1, min(99, int(self.crawler.max_rooms)))
        visible_start = 1
        page_scrolls = 0
        max_page_scrolls = max(1, int(self.rk.get("max_scrolls", 8)) + int(self.rk.get("max_top_scrolls", 24)))

        for rank in range(1, end_rank + 1):
            while rank >= visible_start + visible_rows:
                if page_scrolls >= max_page_scrolls:
                    self.log("[popular-v2] qua gioi han scroll page, dung")
                    return self.crawler.stats
                self.scroll_next_page()
                visible_start += scroll_step
                page_scrolls += 1

            index = rank - visible_start
            if not (0 <= index < len(rows)):
                self.log(f"[popular-v2] rank={rank} nam ngoai window visible_start={visible_start}")
                self.crawler.stats["no_username"] += 1
                continue

            self.log(f"[popular-v2] tap rank={rank} visible_start={visible_start} row={index + 1}")
            result = self.process_rank(rank, rows[index])

            if result.get("sticky_recovered"):
                # Sticky makes the just-tapped rank the top row. Continue from
                # that known anchor instead of trusting the old scroll cursor.
                visible_start = rank
                page_scrolls = 0
            elif result.get("first_surface") == "room":
                self.log("[popular-v2] live row khong recover duoc bang sticky, dung de tranh nhay loan")
                return self.crawler.stats

            if not result.get("board_open", True):
                self.log("[popular-v2] khong con o Popular board, dung")
                return self.crawler.stats

        return self.crawler.stats
