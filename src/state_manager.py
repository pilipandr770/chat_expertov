import json
import logging
import os
from pathlib import Path

logger = logging.getLogger(__name__)

# Persist state in configurable data directory (local-friendly by default)
STATE_FILE = Path(os.getenv("DATA_DIR", "data")) / "state.json"

# Keep only the last N post IDs to prevent the file from growing unbounded
MAX_STORED_IDS = 500


def _load() -> dict:
    if STATE_FILE.exists():
        try:
            with open(STATE_FILE) as f:
                return json.load(f)
        except (json.JSONDecodeError, OSError) as e:
            logger.error(f"Could not read state file: {e}")
    return {"posted_ids": []}


def _save(state: dict) -> None:
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(STATE_FILE, "w") as f:
        json.dump(state, f, indent=2)


def get_posted_ids() -> set:
    return set(_load().get("posted_ids", []))


def mark_as_posted(post_id: str) -> None:
    state = _load()
    posted = state.get("posted_ids", [])

    if post_id not in posted:
        posted.append(post_id)

    # Trim to max size
    state["posted_ids"] = posted[-MAX_STORED_IDS:]
    _save(state)
    logger.debug(f"Marked post {post_id} as posted. Total tracked: {len(state['posted_ids'])}")
