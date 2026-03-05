import csv
import logging
import os
from datetime import datetime, timezone
from pathlib import Path

logger = logging.getLogger(__name__)


METRICS_HEADERS = [
    "timestamp_utc",
    "news_id",
    "source_type",
    "subreddit",
    "scenario",
    "character_count",
    "messages_sent",
    "source_score",
    "source_comments",
    "published",
]


def _metrics_path() -> Path:
    data_dir = Path(os.getenv("DATA_DIR", "data"))
    return data_dir / "post_metrics.csv"


def append_post_metrics(
    news: dict,
    scenario: dict,
    character_count: int,
    messages_sent: int,
    published: bool,
) -> None:
    path = _metrics_path()
    path.parent.mkdir(parents=True, exist_ok=True)

    row = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "news_id": news.get("id", ""),
        "source_type": news.get("source_type", "reddit"),
        "subreddit": news.get("subreddit", ""),
        "scenario": scenario.get("name", ""),
        "character_count": character_count,
        "messages_sent": messages_sent,
        "source_score": news.get("score", 0),
        "source_comments": news.get("comments", 0),
        "published": int(bool(published)),
    }

    write_header = not path.exists()
    with open(path, "a", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=METRICS_HEADERS)
        if write_header:
            writer.writeheader()
        writer.writerow(row)

    logger.debug(f"Metrics appended to {path}")
