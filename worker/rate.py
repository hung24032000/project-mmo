def safe_div(a, b):
    try:
        if a is None or b is None or float(b) == 0:
            return None
        return float(a) / float(b)
    except Exception:
        return None


def quality_score(total_reward=None, slots=None, participants=None, viewers=None, countdown_seconds=None):
    stats = {}

    stats["avg_per_winner"] = safe_div(total_reward, slots)
    true_rate = safe_div(slots, participants)
    viewer_rate = safe_div(slots, viewers)
    join_ratio = safe_div(participants, viewers)

    stats["true_rate"] = true_rate * 100 if true_rate is not None else None
    stats["viewer_rate"] = viewer_rate * 100 if viewer_rate is not None else None
    stats["join_ratio"] = join_ratio * 100 if join_ratio is not None else None

    score = 0

    if stats["true_rate"] is not None:
        if stats["true_rate"] >= 5:
            score += 15
        elif stats["true_rate"] >= 2:
            score += 10
        elif stats["true_rate"] >= 1:
            score += 5

    if stats["avg_per_winner"] is not None:
        if stats["avg_per_winner"] >= 200:
            score += 10
        elif stats["avg_per_winner"] >= 100:
            score += 5

    if viewers is not None:
        if viewers <= 300:
            score += 10
        elif viewers <= 1000:
            score += 5
        elif viewers > 3000:
            score -= 5

    if stats["join_ratio"] is not None:
        if stats["join_ratio"] <= 20:
            score += 10
        elif stats["join_ratio"] <= 50:
            score += 5
        elif stats["join_ratio"] > 70:
            score -= 5

    if countdown_seconds is not None:
        if countdown_seconds <= 30:
            score += 10
        elif countdown_seconds <= 90:
            score += 5

    return score, stats
