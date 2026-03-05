import os
import logging
import time
import random
from html import escape

import requests

logger = logging.getLogger(__name__)

TELEGRAM_API = "https://api.telegram.org/bot{token}/sendMessage"
MAX_TEXT_LEN = 4000
SEND_RETRIES = int(os.getenv("TELEGRAM_SEND_RETRIES", "3"))
SEND_RETRY_DELAY_SECONDS = float(os.getenv("TELEGRAM_RETRY_DELAY_SECONDS", "1.5"))


def send_message(text: str, parse_mode: str = "HTML") -> bool:
    """Send a message to the configured Telegram channel. Returns True on success."""
    token = os.environ["TELEGRAM_BOT_TOKEN"]
    chat_id = os.environ["TELEGRAM_CHAT_ID"]

    url = TELEGRAM_API.format(token=token)
    payload = {
        "chat_id": chat_id,
        "text": text[:MAX_TEXT_LEN],
        "parse_mode": parse_mode,
        "disable_web_page_preview": False,
    }

    for attempt in range(1, SEND_RETRIES + 1):
        try:
            resp = requests.post(url, json=payload, timeout=30)
            data = resp.json()

            if not data.get("ok"):
                logger.error(f"Telegram API error (attempt {attempt}/{SEND_RETRIES}): {data}")
                if attempt < SEND_RETRIES:
                    time.sleep(SEND_RETRY_DELAY_SECONDS)
                    continue
                return False

            return True

        except requests.RequestException as e:
            logger.error(f"Network error sending Telegram message (attempt {attempt}/{SEND_RETRIES}): {e}")
            if attempt < SEND_RETRIES:
                time.sleep(SEND_RETRY_DELAY_SECONDS)
                continue
            return False

    return False


def format_intro(news: dict, scenario: dict) -> str:
    """Header card for a new discussion."""
    title = escape(news.get("title", ""))
    flair_text = escape(news.get("flair", ""))
    flair = f" [{flair_text}]" if flair_text else ""
    scenario_name = escape(scenario.get("name", ""))
    subreddit = escape(news.get("subreddit", ""))
    permalink = escape(news.get("permalink", ""), quote=True)
    submitter = escape(str(news.get("submitter", "")))

    headers = [
        "🔥 <b>CRYPTO EXPERT DISCUSSION</b>",
        "🧩 <b>TODAY'S CRYPTO STORY</b>",
        "🎙️ <b>EXPERT PANEL: LIVE TAKE</b>",
        "⚡ <b>CRYPTO SIGNAL ROOM</b>",
    ]
    openers = [
        "Let's break this down.",
        "Here's what the market is reacting to.",
        "This one is moving sentiment fast.",
        "Experts are split on this one.",
    ]

    source_line = f"🌐 {subreddit} · ⬆️ {news['score']} · 💬 {news['comments']}"
    if submitter:
        source_line = f"🌐 {subreddit} · 👤 {submitter}"

    link_block = f"\n\n🔗 <a href=\"{permalink}\">View on Reddit</a>" if permalink else ""

    return (
        f"{random.choice(headers)}\n"
        f"━━━━━━━━━━━━━━━━━━━━\n\n"
        f"<b>{title}</b>{flair}\n\n"
        f"💬 <i>{random.choice(openers)}</i>\n"
        f"🎭 <i>Scenario: {scenario_name}</i>\n"
        f"{source_line}"
        f"{link_block}"
    )


def format_character_message(character: dict, response: str) -> str:
    """Individual character message block."""
    char_name = escape(character.get("name", ""))
    safe_response = escape(response)

    dividers = ["", "────────", "⋯⋯⋯"]
    divider = random.choice(dividers)
    if divider:
        return f"{character['emoji']} <b>{char_name}</b>\n{divider}\n{safe_response}"
    return f"{character['emoji']} <b>{char_name}</b>\n\n{safe_response}"


def format_marketing_message(marketing_text: str) -> str:
    """Format a generated channel marketing post."""
    safe_text = escape(marketing_text or "")
    return f"📣 <b>Channel Marketer</b>\n\n{safe_text}"


def format_outro(scenario: dict, char_count: int) -> str:
    """Closing message after all characters have spoken."""
    scenario_name = escape(scenario.get("name", ""))
    scenario_desc = escape(scenario.get("description", ""))
    return (
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"💬 <i>{char_count} experts weighed in on this one.</i>\n"
        f"🎭 <i>Scenario: {scenario_name} — {scenario_desc}</i>"
        f"\n⚠️ <i>Educational content, not financial advice.</i>"
    )
