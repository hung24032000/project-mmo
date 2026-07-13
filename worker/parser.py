import re
from worker.lang_config import regex_alt, contains_any


def normalize_text(text):
    if not text:
        return ""
    return str(text).lower().replace("\r", " ").replace("\n", " ").strip()


def normalize_lines(text):
    if not text:
        return []
    return [line.strip() for line in str(text).replace("\r", "\n").split("\n") if line.strip()]


def parse_compact_number(value):
    if not value:
        return None

    value = str(value).lower().strip().replace(",", ".").replace(" ", "")

    m = re.search(r"(\d+(?:\.\d+)?)(k)", value)
    if m:
        return int(float(m.group(1)) * 1000)

    m = re.search(r"(\d+(?:\.\d+)?)(m)", value)
    if m:
        return int(float(m.group(1)) * 1_000_000)

    m = re.search(r"(\d{1,3}(?:[\.,]\d{3})+)", value)
    if m:
        return int(re.sub(r"[^\d]", "", m.group(1)))

    m = re.search(r"\d+", value)
    if m:
        return int(m.group())

    return None


def number_pattern():
    return r"(\d+(?:[\.,]\d+)?k?|\d+(?:[\.,]\d+)?m?)"


def parse_countdown(text):
    text_norm = normalize_text(text)
    compact = text_norm.replace(" ", "")

    m = re.search(r"(\d{1,2}):(\d{2})", compact)
    if m:
        return int(m.group(1)) * 60 + int(m.group(2))

    m = re.search(r"(\d{1,2})p(\d{1,2})s?", compact)
    if m:
        return int(m.group(1)) * 60 + int(m.group(2))

    m = re.search(r"(\d{1,3})s", compact)
    if m:
        return int(m.group(1))

    minute_alt = regex_alt("countdown_minute_words")
    second_alt = regex_alt("countdown_second_words")

    m = re.search(rf"(\d{{1,2}})\s*(?:{minute_alt})\s*(\d{{1,2}})?\s*(?:{second_alt})?", text_norm)
    if m:
        return int(m.group(1)) * 60 + (int(m.group(2)) if m.group(2) else 0)

    return None


def parse_reward(text):
    text_norm = normalize_text(text)
    num = number_pattern()
    unit_alt = regex_alt("reward_units")
    reward_kw_alt = regex_alt("reward_keywords")

    patterns = [
        rf"{num}\s*(?:{unit_alt}|xu|coin|coins|points?|เหรียญ|คอยน์|แต้ม)",
        rf"(?:{reward_kw_alt}|reward|gift|total|รางวัล|รวม).{{0,20}}?{num}",
    ]

    for pattern in patterns:
        m = re.search(pattern, text_norm)
        if m:
            for group in m.groups():
                val = parse_compact_number(group)
                if val is not None:
                    return val

    if contains_any(text_norm, "reward_units") or contains_any(text_norm, "reward_keywords"):
        nums = [parse_compact_number(x.group(0)) for x in re.finditer(num, text_norm)]
        nums = [n for n in nums if n is not None]
        if nums:
            return max(nums)

    return None


def parse_slots(text):
    text_norm = normalize_text(text)
    num = number_pattern()
    slot_alt = regex_alt("slot_keywords")

    patterns = [
        rf"(?:chia|share|split|random|สุ่ม).{{0,35}}?(?:cho|for|to)?\s*{num}\s*(?:người|nguoi|people|person|winner|winners|คน|ผู้ชนะ)",
        rf"(?:cho|for|to)\s*{num}\s*(?:{slot_alt}|people|person|winner|winners|คน|ผู้ชนะ)",
        rf"{num}\s*(?:{slot_alt}|winner|winners|slots|prizes|คน|ผู้ชนะ)",
    ]

    for pattern in patterns:
        m = re.search(pattern, text_norm)
        if m:
            for group in m.groups():
                val = parse_compact_number(group)
                if val is not None and val <= 999:
                    return val

    return None


def parse_participants(text):
    text_norm = normalize_text(text)
    num = number_pattern()
    participant_alt = regex_alt("participants_keywords")

    patterns = [
        rf"{num}\s*(?:người xem|nguoi xem|viewers?|people|คนดู|ผู้ชม)?.{{0,18}}?(?:đã tham gia|da tham gia|tham gia|joined|entered|participated|เข้าร่วม)",
        rf"{num}\s*(?:people|person|nguoi|คน)?\s*(?:{participant_alt}|joined|entered|participated|เข้าร่วม)",
        rf"(?:{participant_alt}|participants?|joined|entered|participated|เข้าร่วม)\s*{num}",
    ]

    for pattern in patterns:
        m = re.search(pattern, text_norm)
        if m:
            for group in m.groups():
                val = parse_compact_number(group)
                if val is not None:
                    return val

    return None


def parse_viewers(text):
    text_norm = normalize_text(text)
    num = number_pattern()
    viewer_alt = regex_alt("viewer_keywords")

    patterns = [
        rf"{num}\s*(?:{viewer_alt}|viewers?|watching|views|คนดู|ผู้ชม)",
        rf"(?:{viewer_alt}|viewers?|watching|views|คนดู|ผู้ชม)\s*{num}",
    ]

    for pattern in patterns:
        m = re.search(pattern, text_norm)
        if m:
            for group in m.groups():
                val = parse_compact_number(group)
                if val is not None:
                    return val

    return parse_compact_number(text_norm)


def parse_comment_text(text):
    patterns = [
        r"(?:gửi\s*bình\s*luận|gui\s*binh\s*luan|comment|send\s+a\s+comment|send\s+comment|คอมเมนต์|แสดงความคิดเห็น)\s*[\"“”'‘’]?([^\"“”'‘’\n]+)[\"“”'‘’]?",
        r"[\"“”'‘’]([^\"“”'‘’]{1,80})[\"“”'‘’]",
    ]

    for pattern in patterns:
        m = re.search(pattern, text, re.IGNORECASE)
        if m:
            value = m.group(1).strip(" .:-•\t")
            if value:
                return value

    return None


def task_area_text(text):
    lines = normalize_lines(text)
    kept = []
    capture = False

    for line in lines:
        line_norm = normalize_text(line)
        if re.search(r"(cách tham gia|cach tham gia|how to participate|how to join|วิธีเข้าร่วม)", line_norm):
            capture = True
            continue

        if capture:
            if re.search(r"(khi tiếp tục|khi tiep tuc|terms|điều khoản|dieu khoan|ยอมรับ)", line_norm):
                break
            kept.append(line.lstrip("•-* ").strip())

    return "\n".join([line for line in kept if line]).strip()


def parse_tasks(text):
    raw_text = text or ""
    text_norm = normalize_text(raw_text)
    task_text = task_area_text(raw_text)
    task_norm = normalize_text(task_text) or text_norm
    tasks = []

    def add_task(task_type, label, value=None):
        key = (task_type, value or "")
        for task in tasks:
            if (task.get("type"), task.get("value") or "") == key:
                return
        tasks.append({"type": task_type, "label": label, "value": value})

    comment_value = parse_comment_text(raw_text)
    if comment_value or re.search(r"(comment|binh luan|bình luận|คอมเมนต์|แสดงความคิดเห็น)", task_norm):
        add_task("comment", "Comment", comment_value)

    if re.search(r"(fan\s*club|tham gia fan club|join fan club|เข้าร่วมแฟนคลับ)", task_norm):
        add_task("fan_club", "Join Fan Club")

    if re.search(r"(share|chia sẻ|chia se|chia sẻ phiên live|chia se phien live|แชร์)", task_norm):
        add_task("share", "Share")

    task_types = {task.get("type") for task in tasks}
    task_level = 1 if "fan_club" in task_types or len(task_types) >= 2 else 0

    return {
        "tasks": tasks,
        "task_text": task_text or None,
        "comment_text": comment_value,
        "task_level": task_level,
    }


def parse_all(raw_text, viewer_text=""):
    merged = f"{raw_text}\n{viewer_text}".strip()
    task_info = parse_tasks(merged)
    return {
        "countdown_seconds": parse_countdown(merged),
        "total_reward": parse_reward(merged),
        "slots": parse_slots(merged),
        "participants": parse_participants(merged),
        "viewers": parse_viewers(viewer_text) or parse_viewers(merged),
        "tasks": task_info["tasks"],
        "task_text": task_info["task_text"],
        "comment_text": task_info["comment_text"],
        "task_level": task_info["task_level"],
    }
