import json
import logging
import os
import uuid
from pathlib import Path
from typing import Optional

import requests

logger = logging.getLogger(__name__)

DATA_DIR = Path(os.getenv("DATA_DIR", "data"))
STATE_FILE = DATA_DIR / "paid_posts_state.json"
QUEUE_FILE = DATA_DIR / "paid_posts_queue.json"

PAID_POSTS_ENABLED = os.getenv("PAID_POSTS_ENABLED", "false").strip().lower() in {"1", "true", "yes"}
PAID_POST_PRICE_STARS = int(os.getenv("PAID_POST_PRICE_STARS", "50"))
DEMO_SUBMITTER_NAME = os.getenv("DEMO_SUBMITTER_NAME", "demo_subscriber")

BUTTON_SUBMIT = "📝 Submit post"
BUTTON_DEMO_PAID = "🎬 Demo paid post"


def _free_user_ids() -> set[int]:
    raw = os.getenv("FREE_PUBLISHER_USER_IDS", "").strip()
    if not raw:
        return set()

    result: set[int] = set()
    for item in raw.split(","):
        item = item.strip()
        if not item:
            continue
        try:
            result.add(int(item))
        except ValueError:
            logger.warning("Invalid FREE_PUBLISHER_USER_IDS item: %s", item)
    return result


def _load_json(path: Path, default):
    if not path.exists():
        return default

    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, json.JSONDecodeError):
        return default


def _save_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=2)


def _state() -> dict:
    return _load_json(STATE_FILE, {"update_offset": 0, "pending": {}})


def _save_state(state: dict) -> None:
    _save_json(STATE_FILE, state)


def _queue() -> list[dict]:
    return _load_json(QUEUE_FILE, [])


def _save_queue(items: list[dict]) -> None:
    _save_json(QUEUE_FILE, items)


def _tg_api_url(method: str) -> str:
    token = os.getenv("TELEGRAM_BOT_TOKEN", "")
    return f"https://api.telegram.org/bot{token}/{method}"


def _tg_post(method: str, payload: dict) -> dict:
    response = requests.post(_tg_api_url(method), json=payload, timeout=30)
    data = response.json()
    if not data.get("ok"):
        logger.warning("Telegram API %s failed: %s", method, data)
    return data


def _send_private_message(chat_id: int, text: str) -> None:
    _send_private_message_with_markup(chat_id, text=text, reply_markup=None)


def _send_private_message_with_markup(chat_id: int, text: str, reply_markup: Optional[dict]) -> None:
    payload = {
        "chat_id": chat_id,
        "text": text,
    }
    if reply_markup:
        payload["reply_markup"] = reply_markup

    _tg_post(
        "sendMessage",
        payload,
    )


def _menu_markup(is_owner: bool) -> dict:
    first_row = [{"text": BUTTON_SUBMIT}]
    rows = [first_row]
    if is_owner:
        rows.append([{"text": BUTTON_DEMO_PAID}])

    return {
        "keyboard": rows,
        "resize_keyboard": True,
        "one_time_keyboard": False,
    }


def _send_stars_invoice(chat_id: int, payload: str, text: str) -> bool:
    data = _tg_post(
        "sendInvoice",
        {
            "chat_id": chat_id,
            "title": "Paid crypto expert discussion",
            "description": "Publish your post in the channel and get expert reactions.",
            "payload": payload,
            "currency": "XTR",
            "prices": [{"label": "Channel post", "amount": PAID_POST_PRICE_STARS}],
            "start_parameter": "paid-post",
        },
    )
    if data.get("ok"):
        _send_private_message(
            chat_id,
            f"Invoice sent. Pay {PAID_POST_PRICE_STARS} ⭐ and your post goes into today queue.",
        )
        return True

    _send_private_message(chat_id, "Failed to create invoice right now. Please try again later.")
    return False


def _build_submission_item(
    post_id: str,
    text: str,
    user_id: int,
    username: str,
    paid: bool,
) -> dict:
    title = text.strip().splitlines()[0][:140] if text.strip() else "Subscriber post"
    return {
        "id": post_id,
        "title": title,
        "body": text.strip(),
        "user_id": user_id,
        "username": username,
        "paid": paid,
    }


def _enqueue_submission(item: dict) -> None:
    queue = _queue()
    queue.append(item)
    _save_queue(queue)


def _is_private_user_message(msg: dict) -> bool:
    chat = msg.get("chat", {})
    return chat.get("type") == "private" and bool(msg.get("from"))


def _parse_submit_text(text: str) -> str:
    cmd = "/submit"
    if not text.lower().startswith(cmd):
        return ""
    return text[len(cmd):].strip()


def process_paid_post_updates() -> None:
    """
    Poll Telegram updates and convert paid/free submissions into queue items.
    Usage pattern for users in bot DM:
      /submit your post text here
    Owner IDs from FREE_PUBLISHER_USER_IDS bypass payment.
    """
    if not PAID_POSTS_ENABLED:
        return

    state = _state()
    offset = int(state.get("update_offset", 0))
    free_ids = _free_user_ids()

    updates_data = _tg_post(
        "getUpdates",
        {
            "offset": offset,
            "timeout": 0,
            "allowed_updates": ["message", "pre_checkout_query"],
        },
    )

    updates = updates_data.get("result", []) if isinstance(updates_data, dict) else []
    if not updates:
        return

    pending = state.get("pending", {})
    awaiting_demo = state.get("awaiting_demo", {})

    for update in updates:
        update_id = update.get("update_id")
        if isinstance(update_id, int):
            offset = max(offset, update_id + 1)

        pre_checkout = update.get("pre_checkout_query")
        if pre_checkout:
            _tg_post(
                "answerPreCheckoutQuery",
                {
                    "pre_checkout_query_id": pre_checkout.get("id"),
                    "ok": True,
                },
            )
            continue

        msg = update.get("message")
        if not msg or not _is_private_user_message(msg):
            continue

        from_user = msg.get("from", {})
        user_id = int(from_user.get("id", 0))
        chat_id = int(msg.get("chat", {}).get("id", 0))
        username = from_user.get("username") or from_user.get("first_name") or str(user_id)

        successful_payment = msg.get("successful_payment")
        if successful_payment:
            invoice_payload = successful_payment.get("invoice_payload", "")
            draft = pending.pop(invoice_payload, None)
            if draft:
                queue_id = f"paid_{invoice_payload}"
                item = _build_submission_item(
                    post_id=queue_id,
                    text=draft.get("text", ""),
                    user_id=draft.get("user_id", user_id),
                    username=draft.get("username", username),
                    paid=True,
                )
                _enqueue_submission(item)
                _send_private_message(chat_id, "Payment confirmed ✅ Your post was queued for expert discussion.")
            continue

        text = msg.get("text", "")
        if not text:
            continue

        is_owner = user_id in free_ids
        lower_text = text.strip().lower()

        if text.startswith("/start"):
            _send_private_message_with_markup(
                chat_id,
                (
                    "Choose an action from the menu.\n"
                    "- Submit post: normal user paid route\n"
                    "- Demo paid post: owner-only, free test that behaves like paid"
                ),
                reply_markup=_menu_markup(is_owner=is_owner),
            )
            continue

        if text.strip() == BUTTON_SUBMIT:
            _send_private_message_with_markup(
                chat_id,
                "Send your text as: /submit your post text",
                reply_markup=_menu_markup(is_owner=is_owner),
            )
            continue

        if text.strip() == BUTTON_DEMO_PAID:
            if not is_owner:
                _send_private_message_with_markup(
                    chat_id,
                    "Demo mode is owner-only.",
                    reply_markup=_menu_markup(is_owner=is_owner),
                )
                continue

            awaiting_demo[str(user_id)] = True
            _send_private_message_with_markup(
                chat_id,
                "Send the demo text in your next message. It will be queued as a paid subscriber post.",
                reply_markup=_menu_markup(is_owner=is_owner),
            )
            continue

        if awaiting_demo.get(str(user_id)):
            demo_text = text.strip()
            if not demo_text:
                _send_private_message_with_markup(
                    chat_id,
                    "Demo text is empty. Send a non-empty message.",
                    reply_markup=_menu_markup(is_owner=is_owner),
                )
                continue

            queue_id = f"demo_paid_{uuid.uuid4().hex[:10]}"
            item = _build_submission_item(
                post_id=queue_id,
                text=demo_text,
                user_id=user_id,
                username=DEMO_SUBMITTER_NAME,
                paid=True,
            )
            _enqueue_submission(item)
            awaiting_demo.pop(str(user_id), None)
            _send_private_message_with_markup(
                chat_id,
                "Demo paid post queued ✅ It will be discussed before Reddit news.",
                reply_markup=_menu_markup(is_owner=is_owner),
            )
            continue

        submission_text = _parse_submit_text(text)
        if not submission_text:
            continue

        # free route for owner/admin IDs
        if user_id in free_ids:
            queue_id = f"free_{uuid.uuid4().hex[:10]}"
            item = _build_submission_item(
                post_id=queue_id,
                text=submission_text,
                user_id=user_id,
                username=username,
                paid=False,
            )
            _enqueue_submission(item)
            _send_private_message(chat_id, "Queued for free owner publishing ✅")
            continue

        # paid route
        payload = f"{user_id}_{uuid.uuid4().hex[:12]}"
        pending[payload] = {
            "user_id": user_id,
            "username": username,
            "text": submission_text,
        }
        if not _send_stars_invoice(chat_id, payload, submission_text):
            pending.pop(payload, None)

    state["update_offset"] = offset
    state["pending"] = pending
    state["awaiting_demo"] = awaiting_demo
    _save_state(state)


def get_next_paid_submission(posted_ids: set[str]) -> Optional[dict]:
    """
    Returns next paid/free subscriber submission mapped into a discussion input.
    Priority: this queue should be consumed before Reddit news.
    """
    queue = _queue()
    if not queue:
        return None

    while queue:
        item = queue.pop(0)
        post_id = item.get("id", "")
        if not post_id or post_id in posted_ids:
            continue

        _save_queue(queue)

        paid = bool(item.get("paid", False))
        source_label = "Subscriber Paid Post" if paid else "Owner Post"
        body = item.get("body", "")

        return {
            "id": post_id,
            "title": item.get("title", "Subscriber post"),
            "url": "",
            "permalink": "",
            "score": 0,
            "comments": 0,
            "subreddit": source_label,
            "selftext": body[:1200],
            "flair": "PAID" if paid else "OWNER",
            "engagement_score": 0,
            "source_type": "paid_submission" if paid else "owner_submission",
            "submitter": item.get("username", "anonymous"),
        }

    _save_queue([])
    return None
