from notifier_client import send_to_telegram_notifier


def send_message(text):
    return send_to_telegram_notifier(title="", message=text)
