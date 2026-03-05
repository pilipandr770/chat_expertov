import json
import logging
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from src.reddit_fetcher import get_ranked_crypto_news

logger = logging.getLogger(__name__)

QUEUE_FILE = Path(os.getenv("DATA_DIR", "data")) / "news_queue.json"
DAILY_QUEUE_SIZE = int(os.getenv("DAILY_QUEUE_SIZE", "20"))


def _today_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def _load_state() -> dict:
    if QUEUE_FILE.exists():
        try:
            with open(QUEUE_FILE, "r", encoding="utf-8") as handle:
                data = json.load(handle)
                if isinstance(data, dict):
                    return data
        except (OSError, json.JSONDecodeError) as error:
            logger.warning("Failed to read queue state: %s", error)

    return {"date": "", "queue": []}


def _save_state(state: dict) -> None:
    QUEUE_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(QUEUE_FILE, "w", encoding="utf-8") as handle:
        json.dump(state, handle, ensure_ascii=False, indent=2)


def _refresh_queue(posted_ids: set[str]) -> list[dict]:
    queue_size = max(1, DAILY_QUEUE_SIZE)
    ranked = get_ranked_crypto_news(posted_ids=posted_ids, max_items=queue_size)
    logger.info("Daily queue refreshed with %s candidate post(s).", len(ranked))
    return ranked


def get_next_news_item(posted_ids: set[str]) -> Optional[dict]:
    """
    Returns next news item from a daily queue (UTC day based).
    Queue is refreshed once per day or when depleted.
    """
    state = _load_state()
    today = _today_utc()

    if state.get("date") != today or not state.get("queue"):
        state = {
            "date": today,
            "queue": _refresh_queue(posted_ids),
        }
        _save_state(state)

    queue = state.get("queue", [])

    while queue:
        item = queue.pop(0)
        if item.get("id") in posted_ids:
            continue

        state["queue"] = queue
        _save_state(state)
        return item

    # Queue exhausted during filtering, refresh once and retry
    state = {
        "date": today,
        "queue": _refresh_queue(posted_ids),
    }
    queue = state.get("queue", [])

    while queue:
        item = queue.pop(0)
        if item.get("id") in posted_ids:
            continue

        state["queue"] = queue
        _save_state(state)
        return item

    state["queue"] = []
    _save_state(state)
    return None
