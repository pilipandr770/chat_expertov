"""
Crypto Experts Bot
==================
Fetches the top crypto discussion from Reddit, picks a random scenario
with a cast of expert characters, and posts their opinions one by one
to a Telegram channel with random delays between each message.

Runs on a fixed interval (default: every 3 hours).

Usage:
    python main.py            — start the scheduler
    python main.py --now      — trigger one discussion immediately, then exit
"""

import logging
import os
import random
import sys
import time

from dotenv import load_dotenv

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s — %(message)s",
    handlers=[logging.StreamHandler()],
)
logger = logging.getLogger("crypto_experts")

from src.characters import CHARACTERS
from src.openai_generator import (
    generate_character_response,
    generate_discussion_wrap_up,
    generate_marketing_post,
)
from src.news_queue import get_next_news_item
from src.paid_posts import get_next_paid_submission, process_paid_post_updates
from src.scenarios import get_random_scenario
from src.state_manager import get_posted_ids, mark_as_posted
from src.analytics import append_post_metrics
from src.env_validator import validate_required_env
from src.safety import apply_content_guardrails
from src.telegram_sender import (
    format_character_message,
    format_intro,
    format_marketing_message,
    send_message,
)

# Delay range between character messages (seconds)
MIN_DELAY = int(os.getenv("MIN_DELAY_SECONDS", "60"))   # 1 minute
MAX_DELAY = int(os.getenv("MAX_DELAY_SECONDS", "300"))  # 5 minutes

# Delay after intro and before first character (seconds)
INTRO_PAUSE_MIN = int(os.getenv("INTRO_PAUSE_MIN_SECONDS", "4"))
INTRO_PAUSE_MAX = int(os.getenv("INTRO_PAUSE_MAX_SECONDS", "12"))

# How often the full cycle runs
INTERVAL_HOURS = float(os.getenv("INTERVAL_HOURS", "3"))
MIN_INTERVAL_HOURS = float(os.getenv("MIN_INTERVAL_HOURS", str(INTERVAL_HOURS)))
MAX_INTERVAL_HOURS = float(os.getenv("MAX_INTERVAL_HOURS", str(INTERVAL_HOURS)))
MARKETING_CTA_ENABLED = os.getenv("MARKETING_CTA_ENABLED", "true").strip().lower() in {"1", "true", "yes"}


def _random_delay() -> None:
    delay = random.randint(MIN_DELAY, MAX_DELAY)
    logger.info(f"Waiting {delay}s before next message…")
    time.sleep(delay)


def _pause_after_intro() -> None:
    delay = random.randint(INTRO_PAUSE_MIN, INTRO_PAUSE_MAX)
    logger.info(f"Pausing {delay}s before the first expert reply…")
    time.sleep(delay)


def _next_cycle_delay_seconds() -> int:
    min_h = min(MIN_INTERVAL_HOURS, MAX_INTERVAL_HOURS)
    max_h = max(MIN_INTERVAL_HOURS, MAX_INTERVAL_HOURS)
    return int(random.uniform(min_h, max_h) * 3600)


def _normalize_text_for_repeat_check(text: str) -> str:
    return " ".join(text.lower().split())


def _opening_signature(text: str, words: int = 10) -> str:
    normalized = _normalize_text_for_repeat_check(text)
    return " ".join(normalized.split()[:words])


def run_discussion() -> bool:
    """
    Run one full discussion cycle.
    Returns True if a discussion was successfully published, False otherwise.
    """
    logger.info("=== Starting new discussion cycle ===")

    # 1. Get already-posted IDs so we don't repeat
    posted_ids = get_posted_ids()

    # 1.1 Process user paid/free submissions from bot private chat
    try:
        process_paid_post_updates()
    except Exception as e:
        logger.warning(f"Failed to process paid-post updates: {e}")

    # 2. Prefer subscriber/owner queue, fallback to Reddit daily queue
    news = get_next_paid_submission(posted_ids)
    if news:
        logger.info(f"Using queued submission: {news['id']} ({news.get('subreddit', 'custom')})")
    else:
        news = get_next_news_item(posted_ids)

    if not news:
        logger.warning("No suitable Reddit post found — skipping this cycle.")
        return False

    # 3. Pick a random scenario
    scenario = get_random_scenario()
    logger.info(
        f"Scenario: '{scenario['name']}' | "
        f"Characters: {scenario['characters']}"
    )

    # 4. Generate character responses first, so we never post an empty discussion
    conversation_history: list[str] = []
    prepared_messages: list[tuple[dict, str]] = []
    messages_sent = 0
    used_responses: set[str] = set()
    used_openings: set[str] = set()

    for i, char_key in enumerate(scenario["characters"]):
        character = CHARACTERS[char_key]
        logger.info(f"Generating response [{i+1}/{len(scenario['characters'])}]: {character['name']}")

        try:
            response = generate_character_response(char_key, news, scenario, conversation_history)
        except Exception as e:
            logger.error(f"OpenAI error for {char_key}: {e} — skipping character.")
            continue

        # Anti-repeat: retry generation if output is too similar to prior role messages
        for retry_index in range(2):
            normalized = _normalize_text_for_repeat_check(response)
            opening = _opening_signature(response)
            if normalized not in used_responses and opening not in used_openings:
                break

            logger.info(
                "Detected repetitive output for %s (retry %s/2).",
                character["name"],
                retry_index + 1,
            )
            try:
                response = generate_character_response(char_key, news, scenario, conversation_history)
            except Exception as e:
                logger.warning(f"Retry generation failed for {char_key}: {e}")
                break

        response = apply_content_guardrails(response, char_key)
        if not response or not response.strip():
            logger.warning(f"Empty response for {character['name']} — skipping character.")
            continue

        normalized = _normalize_text_for_repeat_check(response)
        opening = _opening_signature(response)
        used_responses.add(normalized)
        used_openings.add(opening)

        # Append to history so the next character has context
        history_line = f"{character['emoji']} {character['name']}: {response}"
        conversation_history.append(history_line)
        prepared_messages.append((character, response))

    if not prepared_messages:
        logger.error("No valid expert responses generated — discussion NOT published.")
        append_post_metrics(
            news=news,
            scenario=scenario,
            character_count=len(scenario["characters"]),
            messages_sent=0,
            published=False,
        )
        return False

    # 5. Send the intro and then publish prepared expert messages
    intro_text = format_intro(news, scenario)
    if not send_message(intro_text):
        logger.error("Failed to send intro message — aborting cycle.")
        append_post_metrics(
            news=news,
            scenario=scenario,
            character_count=len(scenario["characters"]),
            messages_sent=0,
            published=False,
        )
        return False

    _pause_after_intro()

    for i, (character, response) in enumerate(prepared_messages):
        # Format and send the Telegram message
        message = format_character_message(character, response)
        success = send_message(message)

        if success:
            messages_sent += 1
            logger.info(f"Sent message from {character['name']}")
        else:
            logger.warning(f"Failed to send message from {character['name']}")

        # Random delay between messages (skip after the last character)
        if i < len(prepared_messages) - 1:
            _random_delay()

    # 6. Mark completion if at least some messages got through
    if messages_sent > 0:
        try:
            wrap_up = generate_discussion_wrap_up(news, scenario, conversation_history)
            wrap_up = apply_content_guardrails(wrap_up, "editor")
            send_message(wrap_up)
            time.sleep(3)
        except Exception as e:
            logger.warning(f"Failed to generate/send wrap-up: {e}")

        if MARKETING_CTA_ENABLED:
            try:
                generated_marketing = generate_marketing_post()
                generated_marketing = apply_content_guardrails(generated_marketing, "editor")
                marketing_text = format_marketing_message(generated_marketing)
                send_message(marketing_text)
                time.sleep(2)
            except Exception as e:
                logger.warning(f"Failed to generate/send marketing post: {e}")

        mark_as_posted(news["id"])
        append_post_metrics(
            news=news,
            scenario=scenario,
            character_count=len(scenario["characters"]),
            messages_sent=messages_sent,
            published=True,
        )
        logger.info(
            f"Discussion complete — {messages_sent}/{len(scenario['characters'])} "
            f"messages sent for post '{news['id']}'."
        )
        return True

    logger.error("No messages were sent — post NOT marked as used.")
    append_post_metrics(
        news=news,
        scenario=scenario,
        character_count=len(scenario["characters"]),
        messages_sent=0,
        published=False,
    )
    return False


def main() -> None:
    logger.info(
        f"Crypto Experts Bot started. Interval range: "
        f"{MIN_INTERVAL_HOURS:.2f}h–{MAX_INTERVAL_HOURS:.2f}h"
    )

    while True:
        try:
            run_discussion()
        except Exception as e:
            logger.exception(f"Unhandled error in discussion cycle: {e}")

        sleep_seconds = _next_cycle_delay_seconds()
        logger.info(f"Next run in {sleep_seconds // 60} minute(s).")
        time.sleep(sleep_seconds)


if __name__ == "__main__":
    if not validate_required_env():
        sys.exit(1)

    if "--now" in sys.argv:
        logger.info("Running single discussion (--now flag).")
        run_discussion()
    else:
        main()
