"""Mocked test for the LIVE crawler main loop.

Proves that max_rooms=N processes exactly N rooms and performs only N-1
between-room swipes (no trailing verified swipe after the last room).

Run:  python tests/test_live_crawler_loop.py
Uses no Android device, no database writes, and no network.
"""

import sys
from contextlib import contextmanager
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from new_id_collector import live_crawler as lc


@contextmanager
def patched_android():
    old_screen_size = lc.android.screen_size
    old_swipe = lc.android.swipe
    old_wait = lc.android.wait
    old_tap = lc.android.tap
    old_back = lc.android.back
    old_screenshot = lc.android.screenshot
    # Keep hermetic: scroll_clear_podium() now screenshots for calibration.
    # Default to a no-op that reports failure so no adb/screencap is invoked.
    lc.android.screenshot = lambda path: False
    try:
        yield
    finally:
        lc.android.screen_size = old_screen_size
        lc.android.swipe = old_swipe
        lc.android.wait = old_wait
        lc.android.tap = old_tap
        lc.android.back = old_back
        lc.android.screenshot = old_screenshot


class FakeState:
    def __init__(self):
        self.current_room = 1
        self.identified = []
        self.swipes = 0


def make_crawler(max_rooms):
    crawler = lc.LiveCrawler(
        device_id="mock_device",
        worker_id="mock",
        max_rooms=max_rooms,
        room_wait=0,
        logger=None,
    )
    state = FakeState()

    crawler.enter_live_feed = lambda: True
    crawler.dump_nodes = lambda tag: [{
        "text": f"Nick{state.current_room},1.5K",
        "cx": 200, "cy": 90, "x1": 20, "y1": 60, "x2": 400, "y2": 120,
    }]

    def fake_identify(header):
        nickname = header["text"].split(",")[0].strip()
        state.identified.append(nickname)
        return nickname

    def fake_swipe(current_nickname):
        state.swipes += 1
        state.current_room += 1
        return True

    crawler.identify_and_store = fake_identify
    crawler.swipe_next_verified = fake_swipe
    return crawler, state


def run_case(n):
    crawler, state = make_crawler(n)
    stats = crawler.run()
    assert stats["rooms"] == n, f"max_rooms={n}: rooms={stats['rooms']}"
    assert len(state.identified) == n, f"max_rooms={n}: identified={len(state.identified)}"
    assert state.swipes == n - 1, f"max_rooms={n}: swipes={state.swipes}, want {n - 1}"
    assert stats["reseeds"] == 0, f"max_rooms={n}: unexpected reseeds={stats['reseeds']}"


def make_ranking_crawler(max_rooms):
    crawler = lc.LiveCrawler(
        device_id="mock_device",
        worker_id="mock",
        max_rooms=max_rooms,
        room_wait=0,
        logger=None,
        mode="daily_ranking",
        discovery_source="daily_ranking",
        seed="seed",
    )
    state_path = PROJECT_ROOT / "data" / f"daily_rank_state_{crawler.device_id}.json"
    if state_path.exists():
        state_path.unlink()
    crawler.enter_ranking_from_feed = lambda max_rooms_tried=8: True
    crawler.open_seed_live = lambda: True
    crawler.open_daily_ranking_entry = lambda allow_fallback=False: {"opened": True, "rank": 0, "kind": "daily"}
    crawler.log = lambda message: None
    crawler.store_username = lambda username, nickname: crawler.seen.add(username)
    # Keep tests hermetic: close_after_read() checks panel state via dump_nodes;
    # default it to empty so it never touches real adb (tests override as needed).
    crawler.dump_nodes = lambda tag: []
    # Default: no live rows (avoids a real screenshot); tests override as needed.
    crawler.rank_avatar_is_live = lambda cx, cy, radii=None: False
    return crawler


def make_popular_crawler(max_rooms):
    crawler = lc.LiveCrawler(
        device_id="mock_device",
        worker_id="mock",
        max_rooms=max_rooms,
        room_wait=0,
        logger=None,
        mode="popular",
        discovery_source="popular",
        seed="seed",
    )
    crawler.open_seed_live = lambda: True
    crawler.open_popular_ranking_entry = lambda allow_fallback=True: {"opened": True, "rank": 0, "kind": "popular"}
    crawler.log = lambda message: None
    crawler.store_username = lambda username, nickname: crawler.seen.add(username)
    crawler.dump_nodes = lambda tag: []
    return crawler


def test_daily_ranking_walks_rank_sequence():
    crawler = make_ranking_crawler(11)
    swipes = []
    reads = []
    taps = []

    with patched_android():
        lc.android.screen_size = lambda: (720, 1600)
        lc.android.swipe = lambda x1, y1, x2, y2, duration: swipes.append((x1, y1, x2, y2, duration))
        lc.android.wait = lambda seconds: None
        lc.android.tap = lambda x, y: taps.append((x, y))
        lc.android.back = lambda: None

        def fake_read():
            rank = len(reads) + 1
            reads.append(rank)
            return f"user{rank}", "panel", 0

        crawler.read_username_after_row_tap = fake_read
        stats = crawler.run_daily_ranking()

    assert stats["rooms"] == 11, f"daily_ranking rooms={stats['rooms']}"
    assert reads == list(range(1, 12)), f"daily_ranking ranks={reads}"
    assert swipes[0] == (360, 672, 360, 1344, 650), f"first swipe should go toward top: {swipes[0]}"
    assert swipes[1] == (360, 1376, 360, 608, 650), f"second swipe should clear podium: {swipes[1]}"
    assert swipes[2] == (360, 1376, 360, 1177, 420), f"third swipe should be conservative row-step page: {swipes[2]}"


def test_popular_mode_walks_distinct_flow():
    from new_id_collector.popular_flow import PopularFlow

    crawler = make_popular_crawler(4)
    reads = []
    old_read_after_tap = PopularFlow.read_after_tap

    def fake_read(self):
            rank = len(reads) + 1
            reads.append(rank)
            return f"popular{rank}", "panel", 0

    try:
        PopularFlow.read_after_tap = fake_read
        with patched_android():
            lc.android.screen_size = lambda: (720, 1600)
            lc.android.swipe = lambda *a, **k: None
            lc.android.wait = lambda seconds: None
            lc.android.tap = lambda x, y: None
            lc.android.back = lambda: None
            stats = crawler.run()
    finally:
        PopularFlow.read_after_tap = old_read_after_tap

    assert crawler.mode == "popular"
    assert crawler.discovery_source == "popular"
    assert stats["rooms"] == 4, f"popular rooms={stats['rooms']}"
    assert reads == [1, 2, 3, 4], f"popular ranks={reads}"
    assert "popular1" in crawler.seen and "popular4" in crawler.seen


def test_popular_live_row_uses_sticky_recovery():
    from new_id_collector.popular_flow import PopularFlow

    crawler = make_popular_crawler(1)
    reads = iter([
        ("", "room", 0),
        ("sticky_user", "panel", 0),
    ])
    taps = []
    old_read_after_tap = PopularFlow.read_after_tap

    try:
        PopularFlow.read_after_tap = lambda self: next(reads)
        with patched_android():
            lc.android.screen_size = lambda: (720, 1600)
            lc.android.swipe = lambda *a, **k: None
            lc.android.wait = lambda seconds: None
            lc.android.tap = lambda x, y: taps.append((x, y))
            lc.android.back = lambda: None
            stats = crawler.run()
    finally:
        PopularFlow.read_after_tap = old_read_after_tap

    assert stats["rooms"] == 1, f"popular sticky rooms={stats['rooms']}"
    assert "sticky_user" in crawler.seen, "sticky/top-row read should be preferred over room fallback"
    # New Popular v2 does not call the old open_popular_ranking_entry helper.
    # It opens from the room by Popular pill/fallback, then sticky-recovers.
    assert taps.count((129, 160)) == 2, f"initial open + recovery fallback expected: {taps}"
    assert (108, 1472) in taps, f"sticky host avatar tap missing: {taps}"
    assert taps.count((302, 768)) >= 2, f"rank row then sticky top-row taps expected: {taps}"


def test_two_pass_defers_live_then_collects():
    """Live ranks (pink avatar) are skipped in pass 1 and collected in pass 2."""
    from new_id_collector.daily_rank import DailyRankController

    crawler = make_ranking_crawler(5)
    crawler.device_settings["ranking"]["process_live_pass2"] = True
    live = {3}
    order = []

    with patched_android():
        lc.android.screen_size = lambda: (720, 1600)
        lc.android.swipe = lambda *a, **k: None
        lc.android.wait = lambda seconds: None
        lc.android.tap = lambda x, y: None
        lc.android.back = lambda: None

        controller = DailyRankController(crawler)
        # locate_rank encodes the rank in the target so the mocks can decode it.
        controller.detector.locate_rank = lambda rank: (rank, rank)
        controller.detector.avatar_center = lambda rank, target: (rank, rank)
        controller.detector.reset = lambda: None
        crawler.rank_avatar_is_live = lambda cx, cy, radii=None: cx in live

        def fake_tap(target, rank, prev_username=None):
            surface = "room" if rank in live else "panel"
            order.append((rank, surface))
            crawler.seen.add(f"user{rank}")
            crawler.stats["rooms"] += 1
            return {"username": f"user{rank}", "surface": surface, "anchor_rank": 0,
                    "new_stored": True, "duplicate": False}

        controller.navigator.tap_rank_target = fake_tap
        controller.navigator.open_seed_or_feed = lambda: True
        controller.navigator.scroll_to_top = lambda anchor_rank=0: None
        controller.navigator.reopen_from_current_live = lambda: True
        controller.recovery.recover = lambda rank: True

        controller.run("seed", 5)

    # Pass 1 collects non-live 1,2,4,5 (in order); pass 2 collects live rank 3 last.
    assert order == [(1, "panel"), (2, "panel"), (4, "panel"), (5, "panel"), (3, "room")], order
    assert {f"user{r}" for r in range(1, 6)} <= crawler.seen, crawler.seen


def test_duplicate_guard_retaps_stale_panel():
    """A stale profile panel (flaky Back) must not be stored or advance the rank.

    Simulates rank 2 re-reading rank 1's account (panel did not close). The guard
    should force-close and re-tap the SAME rank until it reads a distinct account,
    so every collected rank maps to a distinct username."""
    from new_id_collector.daily_rank import DailyRankController

    crawler = make_ranking_crawler(3)
    # read #2 (rank 2, first tap) repeats user1 = stale panel; the re-tap reads
    # the real user2. Sequence: rank1->user1, rank2->user1(stale), rank2->user2,
    # rank3->user3.
    reads = ["user1", "user1", "user2", "user3"]
    read_calls = []
    backs = []

    with patched_android():
        lc.android.screen_size = lambda: (720, 1600)
        lc.android.swipe = lambda *a, **k: None
        lc.android.wait = lambda seconds: None
        lc.android.tap = lambda x, y: None
        lc.android.back = lambda: backs.append(1)

        def fake_read():
            username = reads[len(read_calls)]
            read_calls.append(username)
            return username, "panel", 0

        crawler.read_username_after_row_tap = fake_read
        crawler.rank_avatar_is_live = lambda cx, cy, radii=None: False

        controller = DailyRankController(crawler)
        controller.detector.locate_rank = lambda rank: (rank, rank)
        controller.detector.avatar_center = lambda rank, target: (rank, rank)
        controller.detector.reset = lambda: None
        controller.navigator.open_seed_or_feed = lambda: True
        controller.navigator.scroll_to_top = lambda anchor_rank=0: None
        controller.navigator.reopen_from_current_live = lambda: True

        controller.run("seed", 3)

    # Every rank tap consumed exactly one scripted read (no read leaked/skipped).
    assert read_calls == reads, read_calls
    # The duplicate was never stored; three distinct accounts collected.
    assert crawler.seen == {"user1", "user2", "user3"}, crawler.seen
    # A force-close Back fired for the stale panel (more than the plain close path).
    assert len(backs) >= 4, f"expected extra Back for stale panel, got {backs}"


def test_pass1_board_lost_dup_reestablishes_board():
    """A duplicate from a LIVE room (board collapsed) must reopen the board.

    Regression for the 2026-07-11 device trace: after a stale-panel duplicate the
    re-tap fell into the seed's own room and kept reading the seed, cascading into
    empty reads for later ranks. A room-surface duplicate now triggers
    reestablish_board() (reopen from top) instead of a blind Back + re-tap."""
    from new_id_collector.daily_rank import DailyRankController

    crawler = make_ranking_crawler(2)
    taps = []
    reest = []

    with patched_android():
        lc.android.screen_size = lambda: (720, 1600)
        lc.android.swipe = lambda *a, **k: None
        lc.android.wait = lambda seconds: None
        lc.android.tap = lambda x, y: None
        lc.android.back = lambda: None

        controller = DailyRankController(crawler)
        controller.detector.locate_rank = lambda rank: (rank, rank)
        controller.detector.avatar_center = lambda rank, target: (rank, rank)
        controller.detector.reset = lambda: None
        crawler.rank_avatar_is_live = lambda cx, cy, radii=None: False
        controller.navigator.open_seed_or_feed = lambda: True
        controller.navigator.scroll_to_top = lambda anchor_rank=0: None
        controller.navigator.reopen_from_current_live = lambda: True
        # Spy: reestablish must be chosen (not a blind force_close) for a room dup.
        controller.reestablish_board = lambda: reest.append(1) or True

        # rank1 -> user1 (clean). rank2 first tap collapses into the seed's room
        # (duplicate, surface="room"); after reestablish the re-tap reads user2.
        def fake_tap(target, rank, prev_username=None):
            taps.append(rank)
            if rank == 2 and taps.count(2) == 1:
                return {"username": "user1", "surface": "room", "anchor_rank": 1,
                        "new_stored": False, "duplicate": True}
            crawler.seen.add(f"user{rank}")
            crawler.stats["rooms"] += 1
            return {"username": f"user{rank}", "surface": "panel", "anchor_rank": 0,
                    "new_stored": True, "duplicate": False}

        controller.navigator.tap_rank_target = fake_tap
        state = controller.state_store.load_or_create("user1")
        state.seed_username = "user1"
        controller.end_rank = 2
        controller.pass1_collect_non_live(state)

    assert reest == [1], f"room-surface duplicate should reestablish once: {reest}"
    assert taps == [1, 2, 2], f"rank 2 should be re-tapped after reestablish: {taps}"
    assert state.collected_ranks == {1, 2}, state.collected_ranks
    assert crawler.seen == {"user1", "user2"}, crawler.seen


def _ranking_controller_with_common_mocks(crawler, reest):
    """Shared pass-1 mock wiring for the recovery tests below."""
    from new_id_collector.daily_rank import DailyRankController

    controller = DailyRankController(crawler)
    controller.detector.locate_rank = lambda rank: (rank, rank)
    controller.detector.avatar_center = lambda rank, target: (rank, rank)
    controller.detector.reset = lambda: None
    crawler.rank_avatar_is_live = lambda cx, cy, radii=None: False
    controller.navigator.open_seed_or_feed = lambda: True
    controller.navigator.scroll_to_top = lambda anchor_rank=0: None
    controller.navigator.reopen_from_current_live = lambda: True
    controller.navigator.in_live_room = lambda: False
    controller.reestablish_board = lambda: reest.append(1) or True
    return controller


def test_pass1_seed_room_drift_not_collected():
    """A room read equal to the seed = drift into the host room, not a live row.

    It must NOT be stored under the current rank; the board is reopened and the
    same rank re-tapped."""
    crawler = make_ranking_crawler(2)
    taps = []
    reest = []

    with patched_android():
        lc.android.screen_size = lambda: (720, 1600)
        lc.android.swipe = lambda *a, **k: None
        lc.android.wait = lambda seconds: None
        lc.android.tap = lambda x, y: None
        lc.android.back = lambda: None

        controller = _ranking_controller_with_common_mocks(crawler, reest)

        def fake_tap(target, rank, prev_username=None):
            taps.append(rank)
            if rank == 1 and taps.count(1) == 1:
                return {"username": "seeduser", "surface": "room", "anchor_rank": 1,
                        "new_stored": False, "duplicate": False}
            crawler.seen.add(f"user{rank}")
            crawler.stats["rooms"] += 1
            return {"username": f"user{rank}", "surface": "panel", "anchor_rank": 0,
                    "new_stored": True, "duplicate": False}

        controller.navigator.tap_rank_target = fake_tap
        state = controller.state_store.load_or_create("seeduser")
        state.seed_username = "seeduser"
        controller.end_rank = 2
        controller.pass1_collect_non_live(state)

    assert reest == [1], f"seed-room drift should reestablish once: {reest}"
    assert taps == [1, 1, 2], f"rank 1 must be re-tapped after drift: {taps}"
    assert "seeduser" not in crawler.seen, "seed must not be stored under a rank"
    assert state.collected_ranks == {1, 2}, state.collected_ranks
    assert crawler.seen == {"user1", "user2"}, crawler.seen


def test_pass1_none_in_room_reestablishes():
    """An empty read WHILE a live-room header is visible reopens the board instead
    of re-tapping the same dead coordinate."""
    crawler = make_ranking_crawler(1)
    taps = []
    reest = []

    with patched_android():
        lc.android.screen_size = lambda: (720, 1600)
        lc.android.swipe = lambda *a, **k: None
        lc.android.wait = lambda seconds: None
        lc.android.tap = lambda x, y: None
        lc.android.back = lambda: None

        controller = _ranking_controller_with_common_mocks(crawler, reest)
        controller.navigator.in_live_room = lambda: True  # off the board, in a room

        def fake_tap(target, rank, prev_username=None):
            taps.append(rank)
            if taps.count(1) == 1:
                return {"username": "", "surface": "none", "anchor_rank": 0,
                        "new_stored": False, "duplicate": False}
            crawler.seen.add("user1")
            crawler.stats["rooms"] += 1
            return {"username": "user1", "surface": "panel", "anchor_rank": 0,
                    "new_stored": True, "duplicate": False}

        controller.navigator.tap_rank_target = fake_tap
        state = controller.state_store.load_or_create("seed")
        controller.end_rank = 1
        controller.pass1_collect_non_live(state)

    assert reest == [1], f"empty-read-in-room should reestablish once: {reest}"
    assert taps == [1, 1], f"rank 1 re-tapped after reopen: {taps}"
    assert state.collected_ranks == {1}, state.collected_ranks
    assert crawler.seen == {"user1"}, crawler.seen


def test_pass1_reestablish_budget_stops_run():
    """Unbounded room->reopen churn must stop once the per-run budget is spent."""
    crawler = make_ranking_crawler(5)
    reest = []

    with patched_android():
        lc.android.screen_size = lambda: (720, 1600)
        lc.android.swipe = lambda *a, **k: None
        lc.android.wait = lambda seconds: None
        lc.android.tap = lambda x, y: None
        lc.android.back = lambda: None

        controller = _ranking_controller_with_common_mocks(crawler, reest)
        controller.max_reestablish = 2

        # Every tap drifts back into the seed's room, forcing a reestablish that
        # never advances the rank -> the budget must break the loop.
        def fake_tap(target, rank, prev_username=None):
            return {"username": "seeduser", "surface": "room", "anchor_rank": 1,
                    "new_stored": False, "duplicate": False}

        controller.navigator.tap_rank_target = fake_tap
        state = controller.state_store.load_or_create("seeduser")
        state.seed_username = "seeduser"
        controller.end_rank = 5
        controller.pass1_collect_non_live(state)

    assert len(reest) == 2, f"reestablish should fire exactly budget times: {reest}"
    assert state.collected_ranks == set(), state.collected_ranks
    assert crawler.seen == set(), crawler.seen


class _FakeImg:
    """Minimal stand-in for a PIL image: only .size and .getpixel are used."""

    def __init__(self, w, h, color):
        self.size = (w, h)
        self._c = color

    def getpixel(self, xy):
        return self._c


def test_region_signature_stats_pure():
    """Pure ROI stats: solid matching color -> ratio 1.0/var 0; off-color -> 0."""
    match = lc.LiveCrawler.region_signature_stats(
        _FakeImg(100, 100, (245, 245, 245)), (0, 0, 100, 100), [245, 245, 245], 10, step=5)
    assert match["match_ratio"] == 1.0, match
    assert match["variance"] == 0.0, match
    assert match["mean_rgb"] == [245.0, 245.0, 245.0], match

    nomatch = lc.LiveCrawler.region_signature_stats(
        _FakeImg(100, 100, (20, 20, 20)), (0, 0, 100, 100), [245, 245, 245], 10, step=5)
    assert nomatch["match_ratio"] == 0.0, nomatch


def test_board_open_verified_decision():
    """board_open_verified: disabled=no-op True; enabled applies match/variance
    thresholds; screenshot error fails OPEN."""
    crawler = make_ranking_crawler(1)
    sig = crawler.device_settings["ranking"]["board_signature"]

    # Disabled scaffold must not even capture a screenshot.
    sig["enabled"] = False

    def _boom(*a, **k):
        raise AssertionError("must not capture when disabled")

    crawler.capture_board_signature = _boom
    assert crawler.board_open_verified() is True

    sig["enabled"] = True
    sig["min_match_ratio"] = 0.7
    sig["use_variance"] = False
    crawler.capture_board_signature = lambda *a, **k: {
        "match_ratio": 0.9, "variance": 100.0, "mean_rgb": [245, 245, 245], "samples": 50}
    assert crawler.board_open_verified() is True
    crawler.capture_board_signature = lambda *a, **k: {
        "match_ratio": 0.3, "variance": 100.0, "mean_rgb": [20, 20, 20], "samples": 50}
    assert crawler.board_open_verified() is False
    # Screenshot failure -> fail open (never block the walk on a transient error).
    crawler.capture_board_signature = lambda *a, **k: None
    assert crawler.board_open_verified() is True
    # Variance gate rejects a high-variance (video) frame even if color matches.
    sig["use_variance"] = True
    sig["max_variance"] = 500.0
    crawler.capture_board_signature = lambda *a, **k: {
        "match_ratio": 0.9, "variance": 900.0, "mean_rgb": [245, 245, 245], "samples": 50}
    assert crawler.board_open_verified() is False


def test_reestablish_board_verifies_reopen():
    """When the signature is enabled, reestablish retries reopen until the board
    is verified, and fails after verify_attempts if never verified."""
    from new_id_collector.daily_rank import DailyRankController

    crawler = make_ranking_crawler(1)
    sig = crawler.device_settings["ranking"]["board_signature"]
    sig["enabled"] = True
    sig["verify_wait_seconds"] = 0

    with patched_android():
        lc.android.screen_size = lambda: (720, 1600)
        lc.android.swipe = lambda *a, **k: None
        lc.android.wait = lambda seconds: None
        lc.android.tap = lambda x, y: None
        lc.android.back = lambda: None

        controller = DailyRankController(crawler)
        controller.navigator.scroll_to_top = lambda anchor_rank=0: None
        controller.detector.reset = lambda: None

        # Verified on the 3rd reopen.
        sig["verify_attempts"] = 3
        reopens = []
        verify_seq = [False, False, True]
        controller.navigator.reopen_from_current_live = lambda: reopens.append(1) or True
        crawler.board_open_verified = lambda: verify_seq[len(reopens) - 1]
        assert controller.reestablish_board() is True
        assert len(reopens) == 3, reopens

        # Never verified within the budget -> fail.
        sig["verify_attempts"] = 2
        reopens2 = []
        controller.navigator.reopen_from_current_live = lambda: reopens2.append(1) or True
        crawler.board_open_verified = lambda: False
        assert controller.reestablish_board() is False
        assert len(reopens2) == 2, reopens2


def test_rank_avatar_is_live_podium_multi_radius():
    """Podium live-ring sits at a larger radius than a list row. Multi-radius max
    catches it where the single list-row radius (46) would miss it. Calibrated
    from the real board where podium rank 2 (LC-shine) was live."""
    crawler = make_ranking_crawler(1)
    del crawler.rank_avatar_is_live  # restore the real method (mock removed)

    # Live ring only lights up at a larger radius (big center podium avatar);
    # radius 46 reads near-zero.
    ratios = {40: 0.02, 46: 0.03, 52: 0.05, 58: 0.10, 64: 0.22, 70: 0.08}
    crawler._load_livecheck_image = lambda: object()
    crawler._ring_pink_ratio_img = lambda img, cx, cy, r: ratios.get(int(r), 0.0)
    rk = crawler.device_settings["ranking"]
    rk["live_pink_ratio_threshold"] = 0.15
    radii = rk["podium_ring_radii"]

    # Single list-row radius misses the big podium ring.
    assert crawler.rank_avatar_is_live(100, 200) is False
    # Multi-radius podium scan catches it (max at r64=0.22 >= 0.15).
    assert crawler.rank_avatar_is_live(100, 200, radii=radii) is True

    # A genuinely non-live podium reads ~0 at every radius -> still not live.
    crawler._ring_pink_ratio_img = lambda img, cx, cy, r: {40: 0.03, 46: 0.02}.get(int(r), 0.0)
    assert crawler.rank_avatar_is_live(100, 200, radii=radii) is False


def test_detector_host_anchor_bidirectional():
    """anchor_at(host_rank) puts host at the top row; locate_rank navigates up OR
    down from that anchor (user hint: tapping the sticky host row snaps host@top,
    host_rank+1,+2 below)."""
    from new_id_collector.daily_rank import DailyRankController

    crawler = make_ranking_crawler(1)
    with patched_android():
        lc.android.screen_size = lambda: (720, 1600)
        lc.android.swipe = lambda *a, **k: None
        lc.android.wait = lambda seconds: None

        controller = DailyRankController(crawler)
        det = controller.detector
        downs, ups = [], []
        det.navigator.scroll_next_page = lambda: downs.append(1)
        det.navigator.scroll_prev_page = lambda: ups.append(1)
        rk = crawler.device_settings["ranking"]
        row_x = int(720 * rk["row_x_percent"] / 100)
        ys = [int(1600 * p / 100) for p in rk["row_y_percents"]]  # [55,62,69,77,84]

        # host rank 9 at top row, no scrolling.
        det.anchor_at(9)
        assert det.locate_rank(9) == (row_x, ys[0]), det.locate_rank(9)
        assert downs == [] and ups == []

        # rank 10 = one row below the anchor, still in window.
        det.anchor_at(9)
        assert det.locate_rank(10) == (row_x, ys[1])

        # rank 7 is ABOVE the host -> one up-scroll (step 2: 9->7), then top row.
        det.anchor_at(9); ups.clear(); downs.clear()
        assert det.locate_rank(7) == (row_x, ys[0])
        assert len(ups) == 1 and downs == [], (ups, downs)

        # rank 14 is below the window -> one down-scroll (9->11), index 3.
        det.anchor_at(9); ups.clear(); downs.clear()
        assert det.locate_rank(14) == (row_x, ys[3])
        assert len(downs) == 1 and ups == [], (downs, ups)


def test_pass2_host_snap_anchors_at_known_rank():
    """When the host rank is known, pass 2 re-navigation snaps the host to the top
    and anchors the detector there (no blind scroll)."""
    from new_id_collector.daily_rank import DailyRankController

    crawler = make_ranking_crawler(1)
    with patched_android():
        lc.android.screen_size = lambda: (720, 1600)
        lc.android.swipe = lambda *a, **k: None
        lc.android.wait = lambda seconds: None
        lc.android.tap = lambda x, y: None

        controller = DailyRankController(crawler)
        snaps = []
        controller.navigator.in_live_room = lambda: False
        controller.navigator.snap_to_host = lambda: snaps.append(1)
        controller.navigator.anchor_rank = 9
        controller._pass2_goto_board_top()

    assert snaps == [1], snaps
    assert controller.detector.anchored is True
    assert controller.detector.visible_start == 9, controller.detector.visible_start


def test_pass2_retries_no_username_surface():
    """Pass 2 should retry reading the current surface before failing live ranks."""
    from new_id_collector.daily_rank import DailyRankController

    crawler = make_ranking_crawler(2)
    read_calls = []

    with patched_android():
        lc.android.screen_size = lambda: (720, 1600)
        lc.android.swipe = lambda *a, **k: None
        lc.android.wait = lambda seconds: None
        lc.android.tap = lambda x, y: None
        lc.android.back = lambda: None

        controller = DailyRankController(crawler)
        controller.detector.locate_rank = lambda rank: (rank, rank)
        controller.detector.avatar_center = lambda rank, target: (rank, rank)
        controller.detector.reset = lambda: None
        controller.navigator.open_seed_or_feed = lambda: True
        controller.navigator.scroll_to_top = lambda anchor_rank=0: None
        controller.navigator.reopen_from_current_live = lambda: True

        def fake_tap(target, rank, prev_username=None):
            # Rank 2's first pass2 tap has no readable username.
            if rank == 2:
                return {"username": "", "surface": "none", "anchor_rank": 0,
                        "new_stored": False, "duplicate": False}
            crawler.seen.add(f"user{rank}")
            crawler.stats["rooms"] += 1
            return {"username": f"user{rank}", "surface": "panel", "anchor_rank": 0,
                    "new_stored": True, "duplicate": False}

        def fake_retry(rank, prev_username=None):
            read_calls.append(rank)
            crawler.seen.add(f"user{rank}")
            crawler.stats["rooms"] += 1
            return {"username": f"user{rank}", "surface": "room", "anchor_rank": 0,
                    "new_stored": True, "duplicate": False}

        controller.navigator.tap_rank_target = fake_tap
        controller.navigator.retry_read_current_surface = fake_retry

        # Pretend pass 1 collected rank 1 and deferred rank 2 as live.
        state = controller.state_store.load_or_create("seed")
        state.collected_ranks.add(1)
        state.last_success_rank = 1
        state.last_success_username = "user1"
        state.live_ranks.add(2)
        controller.end_rank = 2
        controller.pass2_collect_live(state)

    assert read_calls == [2], read_calls
    assert 2 in state.collected_ranks, state.collected_ranks
    assert 2 not in state.failed_ranks, state.failed_ranks
    assert "user2" in crawler.seen, crawler.seen


def test_pass2_rejects_repeated_room_username():
    """A deferred live rank must not succeed by re-reading an earlier live room."""
    from new_id_collector.daily_rank import DailyRankController

    crawler = make_ranking_crawler(2)
    crawler.seen.add("user1")

    with patched_android():
        lc.android.screen_size = lambda: (720, 1600)
        lc.android.swipe = lambda *a, **k: None
        lc.android.wait = lambda seconds: None
        lc.android.tap = lambda x, y: None
        lc.android.back = lambda: None

        controller = DailyRankController(crawler)
        controller.detector.locate_rank = lambda rank: (rank, rank)
        controller.detector.reset = lambda: None
        controller.navigator.scroll_to_top = lambda anchor_rank=0: None
        controller.navigator.reopen_from_current_live = lambda: True

        def fake_tap(target, rank, prev_username=None):
            return {"username": "user1", "surface": "room", "anchor_rank": 0,
                    "new_stored": False, "duplicate": True}

        controller.navigator.tap_rank_target = fake_tap

        state = controller.state_store.load_or_create("seed")
        state.collected_ranks.add(1)
        state.last_success_rank = 1
        state.last_success_username = "user1"
        state.live_ranks.add(2)
        controller.end_rank = 2
        controller.pass2_collect_live(state)

    assert 2 not in state.collected_ranks, state.collected_ranks
    assert 2 in state.failed_ranks, state.failed_ranks


def test_pass2_reopens_only_after_room_surface():
    """Pass 2 must not reopen ranking after a profile-panel result."""
    from new_id_collector.daily_rank import DailyRankController

    crawler = make_ranking_crawler(3)
    reopen_calls = []

    with patched_android():
        lc.android.screen_size = lambda: (720, 1600)
        lc.android.swipe = lambda *a, **k: None
        lc.android.wait = lambda seconds: None
        lc.android.tap = lambda x, y: None
        lc.android.back = lambda: None

        controller = DailyRankController(crawler)
        controller.detector.locate_rank = lambda rank: (rank, rank)
        controller.detector.reset = lambda: None
        controller.navigator.scroll_to_top = lambda anchor_rank=0: None
        controller.navigator.reopen_from_current_live = lambda: reopen_calls.append(1) or True

        def fake_tap(target, rank, prev_username=None):
            surface = "panel" if rank == 2 else "room"
            crawler.seen.add(f"user{rank}")
            crawler.stats["rooms"] += 1
            return {"username": f"user{rank}", "surface": surface, "anchor_rank": 0,
                    "new_stored": True, "duplicate": False}

        controller.navigator.tap_rank_target = fake_tap

        state = controller.state_store.load_or_create("seed")
        state.live_ranks.update({2, 3})
        controller.end_rank = 3
        controller.pass2_collect_live(state)

    assert reopen_calls == [1], f"should reopen only for rank 3 room surface: {reopen_calls}"
    assert {2, 3} <= state.collected_ranks, state.collected_ranks


def test_pass1_collects_unexpected_room_username():
    """If pass 1 unexpectedly enters a room but reads username, count the rank."""
    from new_id_collector.daily_rank import DailyRankController

    crawler = make_ranking_crawler(1)

    with patched_android():
        lc.android.screen_size = lambda: (720, 1600)
        lc.android.swipe = lambda *a, **k: None
        lc.android.wait = lambda seconds: None
        lc.android.tap = lambda x, y: None
        lc.android.back = lambda: None

        controller = DailyRankController(crawler)
        controller.detector.locate_rank = lambda rank: (rank, rank)
        controller.detector.avatar_center = lambda rank, target: (rank, rank)
        controller.detector.reset = lambda: None
        crawler.rank_avatar_is_live = lambda cx, cy, radii=None: False
        controller.navigator.reestablish_called = 0
        controller.reestablish_board = lambda: True

        def fake_tap(target, rank, prev_username=None):
            crawler.seen.add("room_user")
            crawler.stats["rooms"] += 1
            return {"username": "room_user", "surface": "room", "anchor_rank": 0,
                    "new_stored": True, "duplicate": False}

        controller.navigator.tap_rank_target = fake_tap
        state = controller.state_store.load_or_create("seed")
        controller.end_rank = 1
        controller.pass1_collect_non_live(state)

    assert 1 in state.collected_ranks, state.collected_ranks
    assert 1 not in state.live_ranks, state.live_ranks
    assert state.current_rank == 1, state.current_rank


def test_live_row_reopens_ranking_without_home_feed():
    crawler = make_ranking_crawler(1)
    calls = {"feed": 0, "open": 0}

    old_tap = lc.android.tap
    old_wait = lc.android.wait
    old_back = lc.android.back
    lc.android.tap = lambda x, y: None
    lc.android.wait = lambda seconds: None
    lc.android.back = lambda: None

    crawler.read_username_after_row_tap = lambda: ("liveuser", "room", 0)
    crawler.store_username = lambda username, nickname: crawler.seen.add(username)
    crawler.enter_ranking_from_feed = lambda max_rooms_tried=8: calls.__setitem__("feed", calls["feed"] + 1) or True

    def fake_open():
        calls["open"] += 1
        return {"opened": True, "rank": 0, "kind": "level"}

    crawler.open_daily_ranking_entry = lambda allow_fallback=False: fake_open()
    try:
        result = crawler.process_daily_rank_target_v2(100, 200, target_rank=7)
    finally:
        lc.android.tap = old_tap
        lc.android.wait = old_wait
        lc.android.back = old_back

    assert result["surface"] == "room", f"surface={result['surface']}"
    assert result["ranking_reopened"], "ranking should reopen from current live"
    assert result["anchor_rank"] == 7, f"target rank should become anchor when pill has no rank: {result}"
    assert calls["open"] == 1, f"open calls={calls['open']}"
    assert calls["feed"] == 0, "must not go home/feed after tapping a live ranking row"


def test_level_rank_pill_opens_daily_sheet_fallback():
    crawler = make_ranking_crawler(1)
    taps = []
    dump_calls = {"rank_pill": 0}

    old_screen_size = lc.android.screen_size
    old_tap = lc.android.tap
    old_wait = lc.android.wait
    lc.android.screen_size = lambda: (720, 1600)
    lc.android.tap = lambda x, y: taps.append((x, y))
    lc.android.wait = lambda seconds: None

    def fake_dump(tag):
        if tag == "rank_pill":
            dump_calls["rank_pill"] += 1
            return [{
                "text": "Cấp B2 hạng 1",
                "cx": 115, "cy": 153, "x1": 21, "y1": 134, "x2": 209, "y2": 176,
            }]
        if tag == "rank_sheet":
            return [{
                "text": "Bảng xếp hạng hằng ngày",
                "cx": 202, "cy": 681, "x1": 29, "y1": 653, "x2": 383, "y2": 708,
            }]
        return []

    crawler.dump_nodes = fake_dump
    try:
        rank = crawler.open_daily_ranking_with_anchor()
    finally:
        lc.android.screen_size = old_screen_size
        lc.android.tap = old_tap
        lc.android.wait = old_wait

    assert rank == 0, f"level pill has no daily anchor rank, got {rank}"
    assert taps[0] == (115, 153), f"should tap level rank pill, taps={taps}"
    # The top Daily tab and sub-chip are not XML-readable, so both are tapped by
    # calibrated coordinates. Top tab: 27% x 720 = 194, 36% x 1600 = 576.
    # Sub-chip: 26% x 720 = 187, 42.5% x 1600 = 680.
    assert taps[1] == (194, 576), f"should tap Daily top tab by coordinate, taps={taps}"
    assert taps[2] == (187, 680), f"should tap daily sub-chip by coordinate, taps={taps}"


def main():
    lc.android.screen_size = lambda: (720, 1600)
    for n in (1, 3, 5):
        run_case(n)
    test_popular_mode_walks_distinct_flow()
    test_popular_live_row_uses_sticky_recovery()
    test_daily_ranking_walks_rank_sequence()
    test_two_pass_defers_live_then_collects()
    test_duplicate_guard_retaps_stale_panel()
    test_pass1_board_lost_dup_reestablishes_board()
    test_pass1_seed_room_drift_not_collected()
    test_pass1_none_in_room_reestablishes()
    test_pass1_reestablish_budget_stops_run()
    test_region_signature_stats_pure()
    test_board_open_verified_decision()
    test_reestablish_board_verifies_reopen()
    test_rank_avatar_is_live_podium_multi_radius()
    test_detector_host_anchor_bidirectional()
    test_pass2_host_snap_anchors_at_known_rank()
    test_pass2_retries_no_username_surface()
    test_pass2_rejects_repeated_room_username()
    test_pass2_reopens_only_after_room_surface()
    test_pass1_collects_unexpected_room_username()
    test_live_row_reopens_ranking_without_home_feed()
    test_level_rank_pill_opens_daily_sheet_fallback()
    print("OK: feed loop va daily_ranking rank-sequence logic deu dat")


if __name__ == "__main__":
    main()
