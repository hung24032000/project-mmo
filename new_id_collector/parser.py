import re
from urllib.parse import urlparse

USERNAME_RE = re.compile(r"^[A-Za-z0-9._]+$")
COUNTRY_CODE_RE = re.compile(r"^[A-Za-z]{2,3}$")


def normalize_username(value):
    username = (value or "").strip()
    username = username.split("?", 1)[0].strip()
    username = username.strip("/")
    username = username.lstrip("@").strip()
    username = username.rstrip("/")

    if not username or not USERNAME_RE.match(username):
        return None
    return username


def parse_tiktok_username(raw_text):
    text = (raw_text or "").strip()
    if not text:
        return None

    if "://" not in text and not text.lower().startswith("www."):
        return normalize_username(text)

    parsed = urlparse(text if "://" in text else f"https://{text}")
    path_parts = [part for part in parsed.path.split("/") if part]

    for part in path_parts:
        if part.startswith("@"):
            return normalize_username(part)

    return None


def normalize_country_code(value):
    country_code = (value or "").strip().upper()
    if not country_code:
        return None
    if not COUNTRY_CODE_RE.match(country_code):
        return None
    return country_code


def normalize_country_name(value):
    country_name = (value or "").strip()
    return country_name or None


def split_discovery_line(raw_text):
    text = (raw_text or "").strip()
    if "|" in text:
        parts = [part.strip() for part in text.split("|")]
    elif "\t" in text:
        parts = [part.strip() for part in text.split("\t")]
    elif "," in text:
        parts = [part.strip() for part in text.split(",")]
    else:
        parts = [text]

    source_text = parts[0] if parts else ""
    country_code = normalize_country_code(parts[1]) if len(parts) >= 2 else None
    country_name = normalize_country_name(parts[2]) if len(parts) >= 3 else None
    return source_text, country_code, country_name


def parse_discovery_line(raw_text):
    source_text, country_code, country_name = split_discovery_line(raw_text)
    username = parse_tiktok_username(source_text)
    return {
        "username": username,
        "source_text": source_text,
        "country_code": country_code,
        "country_name": country_name,
    }
