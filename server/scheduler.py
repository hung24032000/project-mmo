import datetime
import os
from server.models import Account, ChestState
from server.time_utils import utc_now

GROUP_INTERVAL_MINUTES = {
    "S": 1,
    "A": 2,
    "B": 10,
    "C": 50,
    "D": 300,
}
GROUP_DOWNGRADE_ORDER = ["S", "A", "B", "C", "D"]

ALERT_COUNTDOWN_MAX_SECONDS = int(os.getenv("ALERT_COUNTDOWN_MAX_SECONDS", "120"))
RESCAN_TARGET_REMAINING_SECONDS = int(os.getenv("RESCAN_TARGET_REMAINING_SECONDS", os.getenv("ALERT_TARGET_SECONDS", "120")))
COUNTDOWN_SAFETY_SECONDS = int(os.getenv("COUNTDOWN_SAFETY_SECONDS", "5"))
FAST_CHEST_THRESHOLD_SECONDS = int(os.getenv("FAST_CHEST_THRESHOLD_SECONDS", "60"))
FAST_CHEST_GROUP = os.getenv("FAST_CHEST_GROUP", "S").strip().upper() or "S"
FAST_CHEST_RESCAN_SECONDS = int(os.getenv("FAST_CHEST_RESCAN_SECONDS", "60"))
MISS_DOWNGRADE_THRESHOLD = int(os.getenv("MISS_DOWNGRADE_THRESHOLD", "5"))
D_RECOVERY_ENABLED = os.getenv("D_RECOVERY_ENABLED", "true").lower() == "true"
D_RECOVERY_GROUP = os.getenv("D_RECOVERY_GROUP", "C").strip().upper() or "C"
D_RECOVERY_PRIORITY_BONUS = float(os.getenv("D_RECOVERY_PRIORITY_BONUS", "5"))
HOT_AFTER_CHEST_MINUTES = int(os.getenv("HOT_AFTER_CHEST_MINUTES", "30"))
HOT_SCAN_INTERVAL_MINUTES = int(os.getenv("HOT_SCAN_INTERVAL_MINUTES", "2"))
HOT_POST_CHEST_RESCAN_SECONDS = int(os.getenv("HOT_POST_CHEST_RESCAN_SECONDS", "20"))
EARLY_RESCAN_MIN_SECONDS = int(os.getenv("EARLY_RESCAN_MIN_SECONDS", "20"))
CHEST_UNKNOWN_RESCAN_SECONDS = int(os.getenv("CHEST_UNKNOWN_RESCAN_SECONDS", "120"))
POST_ALERT_COOLDOWN_SECONDS = int(os.getenv("POST_ALERT_COOLDOWN_SECONDS", "180"))

SAME_CHEST_END_TOLERANCE_SECONDS = int(os.getenv("SAME_CHEST_END_TOLERANCE_SECONDS", "90"))
NEW_CHEST_MIN_JUMP_SECONDS = int(os.getenv("NEW_CHEST_MIN_JUMP_SECONDS", "180"))
CHEST_END_GRACE_SECONDS = int(os.getenv("CHEST_END_GRACE_SECONDS", "45"))


def account_group(account: Account):
    return (account.group_name or account.group or "C").upper()


def set_account_group(account: Account, group):
    value = (group or "C").upper()
    account.group = value
    account.group_name = value


def get_state(db, username):
    state = db.query(ChestState).filter(ChestState.username == username).first()
    if not state:
        state = ChestState(username=username)
        db.add(state)
        db.flush()
    return state


def is_chest_status(status):
    return status in {
        "CHEST_READY",
        "CHEST_TOO_EARLY",
        "CHEST_TIME_UNKNOWN",
        "CHEST_DETECTED",
    }


def observed_end_at(now, countdown_seconds):
    if countdown_seconds is None:
        return None
    try:
        return now + datetime.timedelta(seconds=int(countdown_seconds))
    except Exception:
        return None


def seconds_to_next_ready(countdown_seconds):
    """
    Final logic: tối đa 2 lần quét cho cùng một rương.

    Lần 1 thấy còn 08:00 = 480s:
      wait = 480 - RESCAN_TARGET_REMAINING_SECONDS(120)
           = 360s

    Lần 2 quay lại còn khoảng 02:00:
      gửi cảnh báo
      sau đó đợi rương hết + cooldown, không quét lại lần 3 cùng rương.
    """
    if countdown_seconds is None:
        return CHEST_UNKNOWN_RESCAN_SECONDS

    try:
        countdown_seconds = int(countdown_seconds)
    except Exception:
        return CHEST_UNKNOWN_RESCAN_SECONDS

    if countdown_seconds <= FAST_CHEST_THRESHOLD_SECONDS:
        return max(EARLY_RESCAN_MIN_SECONDS, FAST_CHEST_RESCAN_SECONDS)

    ready_threshold = RESCAN_TARGET_REMAINING_SECONDS + COUNTDOWN_SAFETY_SECONDS

    if countdown_seconds > ready_threshold:
        wait = countdown_seconds - ready_threshold
        return max(EARLY_RESCAN_MIN_SECONDS, wait)

    return max(EARLY_RESCAN_MIN_SECONDS, countdown_seconds - COUNTDOWN_SAFETY_SECONDS + POST_ALERT_COOLDOWN_SECONDS)


def seconds_to_next_after_chest(account: Account, countdown_seconds):
    base = seconds_to_next_ready(countdown_seconds)

    try:
        countdown_seconds = int(countdown_seconds)
    except Exception:
        return base

    if (
        is_hot_account(account)
        and FAST_CHEST_THRESHOLD_SECONDS < countdown_seconds <= RESCAN_TARGET_REMAINING_SECONDS + COUNTDOWN_SAFETY_SECONDS
    ):
        return max(
            EARLY_RESCAN_MIN_SECONDS,
            countdown_seconds - COUNTDOWN_SAFETY_SECONDS + HOT_POST_CHEST_RESCAN_SECONDS,
        )

    return base


def is_fast_chest(countdown_seconds):
    try:
        return int(countdown_seconds) <= FAST_CHEST_THRESHOLD_SECONDS
    except Exception:
        return False


def promote_fast_chest_account(account: Account):
    if account_group(account) != FAST_CHEST_GROUP:
        account.priority_score += 30
    set_account_group(account, FAST_CHEST_GROUP)


def promote_cold_account_to_b(account: Account):
    group = account_group(account)
    if group in {"C", "D"}:
        set_account_group(account, "B")
        account.priority_score += 10
        return True, group, "B"
    return False, group, group


def activate_hot_mode(account: Account, now):
    account.hot_until = now + datetime.timedelta(minutes=HOT_AFTER_CHEST_MINUTES)


def clear_hot_mode(account: Account):
    account.hot_until = None


def is_hot_account(account: Account, now=None):
    hot_until = getattr(account, "hot_until", None)
    if not hot_until:
        return False

    now = now or utc_now()
    return hot_until > now


def downgrade_account_group(account: Account):
    group = account_group(account)
    if group not in GROUP_DOWNGRADE_ORDER:
        group = "C"

    index = GROUP_DOWNGRADE_ORDER.index(group)
    if index >= len(GROUP_DOWNGRADE_ORDER) - 1:
        return False, group, group

    new_group = GROUP_DOWNGRADE_ORDER[index + 1]
    set_account_group(account, new_group)
    return True, group, new_group


def recover_d_account(account: Account):
    if not D_RECOVERY_ENABLED:
        return False, "D", "D"

    target = D_RECOVERY_GROUP
    if target not in GROUP_INTERVAL_MINUTES or target == "D":
        target = "C"

    set_account_group(account, target)
    account.priority_score += D_RECOVERY_PRIORITY_BONUS
    return True, "D", target


def record_missed_scan(account: Account, status: str):
    account.no_live_count = (account.no_live_count or 0) + 1

    if status == "NOT_LIVE":
        account.priority_score -= 5
    else:
        account.priority_score -= 1

    if account.no_live_count < MISS_DOWNGRADE_THRESHOLD:
        return None

    downgraded, old_group, new_group = downgrade_account_group(account)
    account.no_live_count = 0

    if downgraded:
        account.priority_score -= 10
        clear_hot_mode(account)
        return f"{status}_GROUP_DOWNGRADED_{old_group}_TO_{new_group}"

    if old_group == "D":
        recovered, old_group, new_group = recover_d_account(account)
        if recovered:
            clear_hot_mode(account)
            return f"{status}_GROUP_RECOVERY_{old_group}_TO_{new_group}"

    clear_hot_mode(account)
    return f"{status}_GROUP_D_ALREADY"


def group_interval(account: Account, status: str = ""):
    group = account_group(account)
    base = GROUP_INTERVAL_MINUTES.get(group, 50)

    if status in {"LIVE_NO_CHEST", "NOT_LIVE"} and is_hot_account(account):
        return min(base, HOT_SCAN_INTERVAL_MINUTES)

    if status == "NOT_LIVE":
        return max(base, 60)
    if status == "LIVE_NO_CHEST":
        if group == FAST_CHEST_GROUP:
            return base
        return max(base, 10)
    if status == "ERROR":
        return max(base, 30)

    return base


def start_tracking_session(state, now, countdown_seconds, counted_new_session=False):
    state.active_current = 1
    state.first_seen_at = now
    state.last_seen_at = now
    state.last_countdown_seconds = int(countdown_seconds) if countdown_seconds is not None else None
    state.expected_end_at = observed_end_at(now, countdown_seconds)
    state.alerted_ready = 0
    state.last_state = "COUNTED_NEW_SESSION" if counted_new_session else "BASELINE_TRACKING"

    if counted_new_session:
        state.session_index = (state.session_index or 0) + 1
        state.last_session_counted_at = now


def same_chest_or_new(state, now, countdown_seconds):
    new_end = observed_end_at(now, countdown_seconds)

    if countdown_seconds is None or new_end is None:
        return "unknown"

    if not state.expected_end_at:
        return "same"

    diff = (new_end - state.expected_end_at).total_seconds()

    if abs(diff) <= SAME_CHEST_END_TOLERANCE_SECONDS:
        return "same"

    if now < (state.expected_end_at - datetime.timedelta(seconds=CHEST_END_GRACE_SECONDS)):
        return "same"

    if diff >= NEW_CHEST_MIN_JUMP_SECONDS:
        return "new"

    return "same"


def update_existing_session(state, now, countdown_seconds, status):
    state.active_current = 1
    state.last_seen_at = now
    state.last_countdown_seconds = int(countdown_seconds) if countdown_seconds is not None else state.last_countdown_seconds

    new_end = observed_end_at(now, countdown_seconds)

    if new_end and state.expected_end_at:
        diff = abs((new_end - state.expected_end_at).total_seconds())
        if diff <= SAME_CHEST_END_TOLERANCE_SECONDS:
            # Weighted smoothing (70% old / 30% new) in pure timedelta
            # arithmetic. Round-tripping through epoch timestamps here mixes
            # the machine timezone into the project's naive local-time
            # convention and shifted expected_end_at by the UTC offset.
            state.expected_end_at = state.expected_end_at + (new_end - state.expected_end_at) * 0.3
    elif new_end and not state.expected_end_at:
        state.expected_end_at = new_end

    state.last_state = status


def mark_no_chest(state, now):
    state.last_no_chest_at = now

    if state.active_current:
        if not state.expected_end_at or now >= (state.expected_end_at - datetime.timedelta(seconds=CHEST_END_GRACE_SECONDS)):
            state.active_current = 0
            state.baseline_completed = 1
            state.alerted_ready = 0
            state.last_state = "CHEST_ENDED_BASELINE_READY"


def update_account_after_result(db, account: Account, result):
    now = utc_now()
    status = result.get("status", "")
    username = account.username
    countdown = result.get("countdown_seconds")

    state = get_state(db, username)

    account.last_scan_at = now
    account.updated_at = now
    account.total_scan_count = (account.total_scan_count or 0) + 1
    result["_send_alert"] = False
    result["account_status"] = status

    if is_chest_status(status):
        account.last_live_at = now
        account.last_chest_at = now
        account.no_live_count = 0
        activate_hot_mode(account, now)
        promoted, old_group, new_group = False, account_group(account), account_group(account)

        if countdown is None:
            promoted, old_group, new_group = promote_cold_account_to_b(account)

            if not state.active_current:
                start_tracking_session(state, now, None, counted_new_session=False)
                result["account_status"] = "CHEST_TIME_UNKNOWN_BASELINE"
            else:
                update_existing_session(state, now, None, "CHEST_TIME_UNKNOWN_SAME")
                result["account_status"] = "CHEST_TIME_UNKNOWN_SAME"

            account.last_result = result["account_status"]
            if promoted:
                account.last_result = f"{account.last_result}_GROUP_{old_group}_TO_{new_group}"
            account.next_scan_at = now + datetime.timedelta(seconds=CHEST_UNKNOWN_RESCAN_SECONDS)
            db.add(state)
            db.add(account)
            db.commit()
            return

        try:
            countdown = int(countdown)
            result["countdown_seconds"] = countdown
        except Exception:
            countdown = None

        if countdown is None:
            promoted, old_group, new_group = promote_cold_account_to_b(account)

            if not state.active_current:
                start_tracking_session(state, now, None, counted_new_session=False)
                result["account_status"] = "CHEST_TIME_UNKNOWN_BASELINE"
            else:
                update_existing_session(state, now, None, "CHEST_TIME_UNKNOWN_SAME")
                result["account_status"] = "CHEST_TIME_UNKNOWN_SAME"

            account.last_result = result["account_status"]
            if promoted:
                account.last_result = f"{account.last_result}_GROUP_{old_group}_TO_{new_group}"
            account.next_scan_at = now + datetime.timedelta(seconds=CHEST_UNKNOWN_RESCAN_SECONDS)
            db.add(state)
            db.add(account)
            db.commit()
            return

        if is_fast_chest(countdown):
            promote_fast_chest_account(account)
        else:
            promoted, old_group, new_group = promote_cold_account_to_b(account)

        if not state.active_current:
            counted_new = bool(state.baseline_completed)
            start_tracking_session(state, now, countdown, counted_new_session=counted_new)

            if counted_new:
                account.chest_count += 1
                account.priority_score += 20
                score = result.get("quality_score") or 0
                if score >= 20:
                    account.good_chest_count += 1
                result["account_status"] = "CHEST_NEW_SESSION"
            else:
                result["account_status"] = "CHEST_BASELINE_TRACKING"

        else:
            relation = same_chest_or_new(state, now, countdown)

            if relation == "new":
                start_tracking_session(state, now, countdown, counted_new_session=True)
                account.chest_count += 1
                account.priority_score += 20
                score = result.get("quality_score") or 0
                if score >= 20:
                    account.good_chest_count += 1
                result["account_status"] = "CHEST_NEW_SESSION"

            else:
                if countdown <= RESCAN_TARGET_REMAINING_SECONDS + COUNTDOWN_SAFETY_SECONDS:
                    if not state.alerted_ready:
                        state.alerted_ready = 1
                        result["_send_alert"] = True
                        result["account_status"] = "CHEST_READY_SAME_FIRST_ALERT"
                    else:
                        result["account_status"] = "CHEST_READY_SAME_ALREADY_ALERTED"
                else:
                    result["account_status"] = "CHEST_SAME_RUNNING"

                update_existing_session(state, now, countdown, result["account_status"])

        if countdown is not None and countdown <= RESCAN_TARGET_REMAINING_SECONDS + COUNTDOWN_SAFETY_SECONDS:
            if not state.alerted_ready:
                state.alerted_ready = 1
                result["_send_alert"] = True

            if result["account_status"] in ["CHEST_NEW_SESSION", "CHEST_BASELINE_TRACKING"]:
                result["account_status"] = "CHEST_READY_IMMEDIATE_ALERT"

        account.last_result = result["account_status"]
        account.next_scan_at = now + datetime.timedelta(seconds=seconds_to_next_after_chest(account, countdown))

        if promoted:
            account.last_result = f"{account.last_result}_GROUP_{old_group}_TO_{new_group}"

    elif status in ["LIVE_NO_CHEST", "NOT_LIVE"]:
        if status == "LIVE_NO_CHEST":
            account.last_live_at = now
        mark_no_chest(state, now)

        result["account_status"] = record_missed_scan(account, status) or status
        account.last_result = result["account_status"]
        account.next_scan_at = now + datetime.timedelta(minutes=group_interval(account, status))

    elif status == "ERROR":
        account.error_count += 1
        account.priority_score -= 3
        account.last_result = "ERROR"
        result["account_status"] = "ERROR"
        account.next_scan_at = now + datetime.timedelta(minutes=group_interval(account, status))

    else:
        account.last_result = status
        result["account_status"] = status
        account.next_scan_at = now + datetime.timedelta(minutes=GROUP_INTERVAL_MINUTES.get(account_group(account), 50))

    db.add(state)
    db.add(account)
    db.commit()
