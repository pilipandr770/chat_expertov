import logging
import re

logger = logging.getLogger(__name__)

_BLOCK_PATTERNS = [
    r"\bseed phrase\b",
    r"\bprivate key\b",
    r"\bevad(e|ing) (tax|kyc|aml)\b",
    r"\bmoney laund(er|ering)\b",
    r"\bguaranteed profit\b",
    r"\b100% (profit|win)\b",
]


_REPLACEMENTS = [
    (r"\bguaranteed\b", "high-conviction"),
    (r"\brisk-free\b", "lower-risk"),
]


def apply_content_guardrails(text: str, character_key: str) -> str:
    sanitized = text

    for pattern in _BLOCK_PATTERNS:
        if re.search(pattern, sanitized, flags=re.IGNORECASE):
            logger.warning("Blocked unsafe pattern detected in %s output: %s", character_key, pattern)
            return (
                "🚨 Quick safety note: this angle crosses the line into unsafe territory. "
                "Treat unsolicited promises and sensitive key requests as scams."
            )

    for pattern, replacement in _REPLACEMENTS:
        sanitized = re.sub(pattern, replacement, sanitized, flags=re.IGNORECASE)

    if character_key == "scammer":
        lower = sanitized.lower()
        if "satire" not in lower and "scam" not in lower:
            sanitized = f"{sanitized}\n\n🚨 Satire only. Do NOT follow this in real life."

    return sanitized
