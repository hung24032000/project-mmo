import json
import logging
import os
from typing import Any

import requests
from dotenv import load_dotenv


load_dotenv()

logger = logging.getLogger(__name__)


def format_notification_message(message: Any) -> str:
    if isinstance(message, (dict, list)):
        return json.dumps(message, ensure_ascii=False, indent=2)
    return str(message)


def send_to_telegram_notifier(title: str, message: Any) -> bool:
    notifier_url = os.getenv("NOTIFIER_URL", "http://127.0.0.1:8000/notify")
    notifier_secret = os.getenv("NOTIFIER_SECRET", "")
    timeout = float(os.getenv("NOTIFIER_TIMEOUT_SECONDS", "10"))

    headers = {"Content-Type": "application/json"}
    if notifier_secret:
        headers["x-notify-secret"] = notifier_secret

    try:
        response = requests.post(
            notifier_url,
            json={"title": title, "message": format_notification_message(message)},
            headers=headers,
            timeout=timeout,
        )
        response.raise_for_status()
    except requests.Timeout:
        logger.exception("Timeout when sending notification to Telegram-bot")
        return False
    except requests.RequestException as exc:
        logger.exception("Failed to send notification to Telegram-bot: %s", exc)
        return False

    logger.info("Sent notification to Telegram-bot successfully")
    return True
