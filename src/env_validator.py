import logging
import os

logger = logging.getLogger(__name__)

REQUIRED_ENV_VARS = [
    "REDDIT_CLIENT_ID",
    "REDDIT_CLIENT_SECRET",
    "OPENAI_API_KEY",
    "TELEGRAM_BOT_TOKEN",
    "TELEGRAM_CHAT_ID",
]


def _is_placeholder(value: str) -> bool:
    v = value.strip().lower()
    return (
        not v
        or "your_" in v
        or v in {"changeme", "todo", "none", "null"}
    )


def validate_required_env() -> bool:
    missing = []

    for key in REQUIRED_ENV_VARS:
        val = os.getenv(key, "")
        if _is_placeholder(val):
            missing.append(key)

    if missing:
        logger.error("Missing required environment variables: %s", ", ".join(missing))
        logger.error("Fill your .env file and restart.")
        return False

    return True
