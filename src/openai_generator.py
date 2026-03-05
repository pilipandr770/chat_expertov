import os
import logging
import random
from typing import Optional

from openai import OpenAI

from src.characters import CHARACTERS

logger = logging.getLogger(__name__)

_client: Optional[OpenAI] = None
_EMPTY_RESPONSE_RETRIES = int(os.getenv("OPENAI_EMPTY_RESPONSE_RETRIES", "1"))

_ROLE_FALLBACKS = {
    "reporter": "Fast brief: verify the source, track official updates, and avoid emotional reactions.",
    "hacker": "If this smells exploitable, assume attackers are already probing edge cases.",
    "cybersec": "Security first: validate links, protect keys, and tighten wallet hygiene now.",
    "professor": "Historically, reflexive hype punishes late and emotional decision-making.",
    "trader": "Volatility is a tool, not a promise — protect downside before chasing upside.",
    "cop": "Treat unusual urgency and guaranteed outcomes as immediate fraud red flags.",
    "comedian": "Market mood check: laugh first, click second, verify always.",
    "scammer": "Totally-not-a-scam alert: if it sounds effortless, it is almost certainly bait.",
    "enthusiast": "Long-term conviction still needs short-term risk discipline.",
    "hamster": "If it's confusing, pause and ask before pressing any wallet button.",
    "whale": "Liquidity moves quietly; retail usually notices after the move is done.",
    "programmer": "Code quality and threat models outlive any single market narrative.",
    "banker": "Risk management beats storytelling in every cycle.",
    "ecologist": "Any crypto thesis is incomplete without the energy and externality costs.",
    "analyst": "Follow flows and positioning data, not just loud headlines.",
}


def _get_client() -> OpenAI:
    global _client
    if _client is None:
        _client = OpenAI(api_key=os.environ["OPENAI_API_KEY"])
    return _client


def _build_news_context(news: dict) -> str:
    lines = [f"Headline: {news['title']}"]
    if news.get("selftext"):
        lines.append(f"Post body: {news['selftext']}")
    lines.append(
        f"Source: r/{news['subreddit']} | "
        f"Upvotes: {news['score']} | "
        f"Comments: {news['comments']}"
    )
    return "\n".join(lines)


def _extract_text(response) -> str:
    content = response.choices[0].message.content

    if isinstance(content, str):
        return content.strip()

    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, dict):
                value = item.get("text") or item.get("content") or ""
                if isinstance(value, str) and value.strip():
                    parts.append(value.strip())
            elif hasattr(item, "text"):
                value = getattr(item, "text", "")
                if isinstance(value, str) and value.strip():
                    parts.append(value.strip())
            elif isinstance(item, str) and item.strip():
                parts.append(item.strip())

        return "\n".join(parts).strip()

    return ""


def _extract_responses_text(response) -> str:
    output_text = getattr(response, "output_text", "")
    if isinstance(output_text, str) and output_text.strip():
        return output_text.strip()

    output = getattr(response, "output", None)
    if not output:
        return ""

    parts: list[str] = []
    for item in output:
        content = getattr(item, "content", None)
        if not content:
            continue

        for block in content:
            text_value = getattr(block, "text", None)
            if isinstance(text_value, str) and text_value.strip():
                parts.append(text_value.strip())

    return "\n".join(parts).strip()


def _generate_with_retry(
    client: OpenAI,
    model: str,
    messages: list[dict],
    max_completion_tokens: int,
    fallback: str,
    label: str,
) -> str:
    attempt_messages = list(messages)

    for attempt in range(_EMPTY_RESPONSE_RETRIES + 1):
        text = ""

        try:
            response = client.responses.create(
                model=model,
                input=attempt_messages,
                max_output_tokens=max_completion_tokens,
                reasoning={"effort": "minimal"},
            )
            text = _extract_responses_text(response)
        except Exception as responses_error:
            logger.debug("Responses API failed for %s: %s", label, responses_error)

        if not text:
            try:
                chat_response = client.chat.completions.create(
                    model=model,
                    messages=attempt_messages,
                    max_completion_tokens=max_completion_tokens,
                )
                text = _extract_text(chat_response)
            except Exception as chat_error:
                logger.debug("Chat Completions fallback failed for %s: %s", label, chat_error)

        if text:
            return text

        logger.warning("Empty model output for %s on attempt %s", label, attempt + 1)
        attempt_messages = attempt_messages + [
            {
                "role": "user",
                "content": "Reply now with plain text only, 2-4 concise sentences.",
            }
        ]

    return fallback


def _build_user_prompt(
    character_key: str,
    news: dict,
    scenario: dict,
    conversation_history: list[str],
) -> str:
    news_context = _build_news_context(news)
    narrative = scenario.get("narrative_prompt", "")
    hook_style = os.getenv("HOOK_STYLE", "auto").strip().lower()
    style_variants = [
        "Keep it tight and punchy.",
        "Use one vivid metaphor.",
        "Make it sound like a live reaction.",
        "Use one surprising angle readers might miss.",
        "Keep the rhythm conversational and dynamic.",
    ]
    style_instruction = random.choice(style_variants)

    if character_key == "reporter" and not conversation_history:
        hook_instruction = "Start with a strong opening line."
        if hook_style == "question":
            hook_instruction = "Start with one sharp question as the hook."
        elif hook_style == "statement":
            hook_instruction = "Start with one bold statement as the hook."

        return (
            f"Breaking crypto news from Reddit:\n\n"
            f"{news_context}\n\n"
            f"DISCUSSION FRAME — {scenario['name']}:\n{narrative}\n\n"
            f"You go first. Introduce this story clearly and factually. {hook_instruction} "
            f"Give one practical reason this matters to regular readers. "
            f"{style_instruction} "
            f"End with a single sharp sentence that frames the angle of this discussion "
            f"and hands it off to the experts."
        )

    history_block = ""
    if conversation_history:
        history_block = "\n\nDiscussion so far:\n" + "\n\n".join(conversation_history)

    return (
        f"Breaking crypto news from Reddit:\n\n"
        f"{news_context}\n\n"
        f"DISCUSSION FRAME — {scenario['name']}:\n{narrative}"
        f"{history_block}\n\n"
        f"Now respond as your character, staying true to the discussion frame above. "
        f"You may directly challenge or build on what others have said. "
        f"Include at least one concrete, useful takeaway for a regular crypto reader. "
        f"{style_instruction}"
    )


def generate_character_response(
    character_key: str,
    news: dict,
    scenario: dict,
    conversation_history: list[str],
) -> str:
    """
    Generate a response for the given character within the given scenario.
    conversation_history: list of formatted strings '📰 Name: ...'
    scenario: must contain 'name' and 'narrative_prompt'
    """
    character = CHARACTERS[character_key]
    client = _get_client()
    model = os.getenv("OPENAI_MODEL", "gpt-4o-mini")

    user_prompt = _build_user_prompt(character_key, news, scenario, conversation_history)
    text = _generate_with_retry(
        client=client,
        model=model,
        messages=[
            {"role": "system", "content": character["system_prompt"]},
            {"role": "user", "content": user_prompt},
        ],
        max_completion_tokens=320,
        fallback=_ROLE_FALLBACKS.get(
            character_key,
            "Quick update: verify sources, stay cautious, and protect wallet security.",
        ),
        label=character_key,
    )
    logger.debug(f"[{character['name']}] {text[:80]}...")
    return text


def generate_discussion_wrap_up(
    news: dict,
    scenario: dict,
    conversation_history: list[str],
) -> str:
    """
    Generate a concise educational wrap-up with practical, safe guidance.
    """
    client = _get_client()
    model = os.getenv("OPENAI_MODEL", "gpt-4o-mini")

    history_block = "\n\n".join(conversation_history[-8:]) if conversation_history else ""
    prompt = (
        f"News:\n{_build_news_context(news)}\n\n"
        f"Scenario: {scenario['name']} — {scenario.get('description', '')}\n\n"
        f"Discussion transcript:\n{history_block}\n\n"
        f"Write a short channel wrap-up in English for Telegram using this exact format:\n"
        f"1) '🧠 Key Takeaways' with 2 bullet points\n"
        f"2) '🛠️ What To Do Now' with 2 practical actions for ordinary users\n"
        f"3) one-line CTA question to drive comments\n\n"
        f"Constraints: keep it concise, educational, and entertaining; avoid financial advice; "
        f"do not suggest illegal or unsafe actions."
    )

    return _generate_with_retry(
        client=client,
        model=model,
        messages=[
            {
                "role": "system",
                "content": (
                    "You are the channel editor of a crypto edutainment Telegram channel. "
                    "Be concise, clear, and practical."
                ),
            },
            {"role": "user", "content": prompt},
        ],
        max_completion_tokens=320,
        fallback=(
            "🧠 Key Takeaways\n"
            "• Volatility and narratives move fast in crypto markets.\n"
            "• Check primary sources before reacting to hype.\n\n"
            "🛠️ What To Do Now\n"
            "• Verify links, wallets, and announcements before any action.\n"
            "• Use strong security basics: 2FA, hardware wallet, and OPSEC.\n\n"
            "What do you think is the biggest hidden risk in this story?"
        ),
        label="wrap_up",
    )


def generate_marketing_post() -> str:
    """
    Generate a standalone promotional post from the channel marketer role.
    Not tied to Reddit news; focused on channel growth and paid submissions.
    """
    client = _get_client()
    model = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
    stars_price = os.getenv("PAID_POST_PRICE_STARS", "100").strip() or "100"

    angles = [
        "community growth and daily learning",
        "practical expert insights and risk awareness",
        "engagement, comments, and audience participation",
        "real use-cases and subscriber questions",
    ]

    prompt = (
        "Write one short Telegram channel promo post in English.\n"
        "Role: Channel Marketer.\n"
        f"Primary angle: {random.choice(angles)}.\n"
        "Goals:\n"
        "1) Encourage users to subscribe and follow daily updates\n"
        "2) Emphasize learning, crypto news context, and multi-expert analysis\n"
        "3) Invite users to send their own topic/question via /submit\n"
        f"4) Mention paid submission price: {stars_price} ⭐ (~$1 target)\n\n"
        "Constraints:\n"
        "- 3 to 5 lines\n"
        "- energetic but not spammy\n"
        "- no mention of Reddit\n"
        "- avoid financial advice promises\n"
        "- plain text only"
    )

    return _generate_with_retry(
        client=client,
        model=model,
        messages=[
            {
                "role": "system",
                "content": (
                    "You are a growth marketer for a crypto education channel. "
                    "Write clear, persuasive, concise channel posts."
                ),
            },
            {"role": "user", "content": prompt},
        ],
        max_completion_tokens=220,
        fallback=(
            f"Subscribe for daily crypto insights, real expert debates, and practical risk-aware analysis.\n"
            f"Want your own topic discussed by our expert panel? Send /submit in bot DM.\n"
            f"Paid channel submission: {stars_price} ⭐ (~$1 target)."
        ),
        label="marketing_post",
    )
