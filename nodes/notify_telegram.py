import logging
import os

import requests

from state import PosterState
from utils.last_article import save_last_article

logger = logging.getLogger(__name__)

TELEGRAM_API = "https://api.telegram.org"


def notify_telegram(state: PosterState) -> dict:
    token = os.environ["TELEGRAM_BOT_TOKEN"]
    chat_id = os.environ["TELEGRAM_CHAT_ID"]
    post = state["draft_post"]
    message = f"{post['hook']}\n\n{post['body']}\n\nLink: {post['url']}"

    url = f"{TELEGRAM_API}/bot{token}/sendMessage"
    payload = {
        "chat_id": chat_id,
        "text": message,
        "disable_web_page_preview": False,
    }

    try:
        resp = requests.post(url, json=payload, timeout=10)
        resp.raise_for_status()
        save_last_article(state["ranked_article"])
        logger.info("Telegram notification sent.")
        return {"telegram_status": "sent"}
    except requests.RequestException:
        logger.exception("Failed to send Telegram notification.")
        return {"telegram_status": "failed"}


def send_alert(text: str) -> None:
    """Best-effort private alert; never raises.

    Goes only to TELEGRAM_ALERT_CHAT_ID (e.g. your personal chat), never to the
    public post channel. If it's unset, the alert is just logged.
    """
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    chat_id = os.getenv("TELEGRAM_ALERT_CHAT_ID")
    if not token or not chat_id:
        logger.info("TELEGRAM_ALERT_CHAT_ID not set; skipping Telegram alert.")
        return
    try:
        resp = requests.post(
            f"{TELEGRAM_API}/bot{token}/sendMessage",
            json={"chat_id": chat_id, "text": text, "disable_web_page_preview": True},
            timeout=10,
        )
        resp.raise_for_status()
    except requests.RequestException:
        logger.exception("Failed to send Telegram alert.")
