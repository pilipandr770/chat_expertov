import os
import time
import logging
from typing import Optional

import praw

logger = logging.getLogger(__name__)

# Subreddits to scan, in priority order
SUBREDDITS = ["CryptoCurrency", "Bitcoin", "ethereum", "CryptoMarkets"]

# How old a post can be at most (seconds) — 48 hours
MAX_AGE_SECONDS = 48 * 3600

# How many hot posts to scan per subreddit
SCAN_LIMIT = 50


def _get_reddit_client() -> praw.Reddit:
    return praw.Reddit(
        client_id=os.environ["REDDIT_CLIENT_ID"],
        client_secret=os.environ["REDDIT_CLIENT_SECRET"],
        user_agent=os.getenv("REDDIT_USER_AGENT", "CryptoExpertsBot/1.0"),
    )


def _score_post(post) -> float:
    """
    Engagement score: upvotes + weighted comments + bonus for awards.
    Comments are worth more because they indicate real discussion.
    """
    return post.score + (post.num_comments * 4) + (getattr(post, "total_awards_received", 0) * 15)


def _is_low_quality(post) -> bool:
    """Filter out posts that are unlikely to generate good expert discussion."""
    title_lower = post.title.lower()

    # Skip price-only posts
    price_keywords = ["daily discussion", "daily thread", "weekly thread", "price thread",
                      "daily crypto discussion", "general discussion",
                      "moon", "to the moon", "just bought", "just sold", "portfolio"]
    if any(kw in title_lower for kw in price_keywords):
        return True

    # Skip stickied moderator posts
    if post.stickied:
        return True

    # Skip posts that are just memes with no substance
    if post.link_flair_text and post.link_flair_text.lower() in {"meme", "comedy", "fan art"}:
        return True

    return False


def get_top_crypto_news(posted_ids: set) -> Optional[dict]:
    """
    Scans configured subreddits and returns the highest-scoring
    unposted post that is suitable for expert discussion.
    Returns None if nothing suitable is found.
    """
    ranked = get_ranked_crypto_news(posted_ids=posted_ids, max_items=1)
    return ranked[0] if ranked else None


def get_ranked_crypto_news(posted_ids: set, max_items: int = 20) -> list[dict]:
    """
    Scans configured subreddits and returns a ranked list of suitable
    unposted posts ordered by engagement (highest first).
    """
    try:
        reddit = _get_reddit_client()
    except Exception as e:
        logger.error(f"Failed to initialise Reddit client: {e}")
        return []

    candidates: list[dict] = []
    seen_ids: set[str] = set()
    now = time.time()

    for sub_name in SUBREDDITS:
        try:
            subreddit = reddit.subreddit(sub_name)
            for post in subreddit.hot(limit=SCAN_LIMIT):

                # Skip already-posted
                if post.id in posted_ids:
                    continue

                # Skip too old
                if now - post.created_utc > MAX_AGE_SECONDS:
                    continue

                # Skip low-quality
                if _is_low_quality(post):
                    continue

                if post.id in seen_ids:
                    continue

                engagement = _score_post(post)
                seen_ids.add(post.id)
                candidates.append(
                    {
                        "id": post.id,
                        "title": post.title,
                        "url": post.url,
                        "permalink": f"https://reddit.com{post.permalink}",
                        "score": post.score,
                        "comments": post.num_comments,
                        "subreddit": sub_name,
                        # First 1200 chars of self-text (may be empty for link posts)
                        "selftext": post.selftext[:1200].strip() if post.selftext else "",
                        "flair": post.link_flair_text or "",
                        "engagement_score": int(engagement),
                    }
                )

        except Exception as e:
            logger.error(f"Error scanning r/{sub_name}: {e}")
            continue

    ranked = sorted(candidates, key=lambda item: item["engagement_score"], reverse=True)
    top_ranked = ranked[:max_items]

    if top_ranked:
        best_post = top_ranked[0]
        logger.info(
            f"Selected post from r/{best_post['subreddit']}: "
            f"'{best_post['title'][:60]}...' "
            f"(score={best_post['score']}, comments={best_post['comments']})"
        )
    else:
        logger.warning("No suitable posts found across all subreddits.")

    return top_ranked
