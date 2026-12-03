import re
import unicodedata
from dataclasses import dataclass


SUPPORTED_INTENTS = {
    "latest_announcement",
    "inclusion_status",
    "senior_requirements",
    "proxy_requirements",
    "requirements_summary",
    "payout_date",
    "payout_time",
    "payout_venue",
    "benefit_amount",
    "deadline",
    "payout_summary",
    "previous_announcements",
    "assistance",
    "unsupported",
}


@dataclass(frozen=True)
class IntentResult:
    intents: tuple[str, ...]
    requires_clarification: bool = False
    source: str = "local"


PHRASES = {
    "latest_announcement": (
        "latest benefit", "latest benefits", "latest post", "latest announcement",
        "new announcement", "bagong anunsyo", "bagong announcement",
        "pinakabagong benepisyo", "ano ang pinakabagong benepisyo",
    ),
    "inclusion_status": (
        "included", "inlcuded", "am i included", "kasama ba ako",
        "nasa listahan ba ako", "kasali ba ako", "in the list",
    ),
    "requirements_summary": (
        "what documents", "documents should i bring", "documents need to bring",
        "required documents", "ano ang dadalhin", "anong mga dokumento",
        "mga kailangan dalhin", "requirements",
    ),
    "senior_requirements": (
        "documents for senior", "senior requirements", "para sa senior",
        "dadalhin ko", "kailangan ko dalhin",
    ),
    "proxy_requirements": (
        "documents for proxy", "proxy requirements", "for proxy", "para sa proxy",
        "representative requirements", "requirements ng representative",
    ),
    "payout_date": ("payout date", "date of payout", "kailan ang payout", "anong petsa"),
    "payout_time": ("payout time", "anong oras", "what time"),
    "payout_venue": ("payout venue", "payout place", "payout location", "saan ang payout", "where is the payout"),
    "benefit_amount": ("benefit amount", "how much", "magkano", "halaga"),
    "deadline": ("deadline", "hanggang kailan", "last day"),
    "payout_summary": ("payout details", "when and where", "saan at kailan", "show all details", "payout schedule"),
    "previous_announcements": ("previous benefits", "past announcements", "nakaraang anunsyo", "older posts"),
    "assistance": ("contact osca", "help desk", "kailangan ko ng tulong", "need help"),
}

EXACT_KEYWORDS = {
    "latest": "latest_announcement",
    "included": "inclusion_status",
    "inlcuded": "inclusion_status",
    "documents": "requirements_summary",
    "requirements": "requirements_summary",
    "date": "payout_date",
    "time": "payout_time",
    "schedule": "payout_time",
    "place": "payout_venue",
    "location": "payout_venue",
    "venue": "payout_venue",
    "amount": "benefit_amount",
    "deadline": "deadline",
    "help": "assistance",
}


def normalize_message(message):
    value = unicodedata.normalize("NFKC", message or "").lower()
    value = re.sub(r"[^a-z0-9\u00c0-\u024f\s]", " ", value)
    return re.sub(r"\s+", " ", value).strip()


def detect_local_intents(message):
    normalized = normalize_message(message)
    if not normalized:
        return IntentResult((), requires_clarification=True)
    if normalized in EXACT_KEYWORDS:
        return IntentResult((EXACT_KEYWORDS[normalized],))

    matches = []
    for intent, phrases in PHRASES.items():
        if any(phrase in normalized for phrase in phrases):
            matches.append(intent)

    # A complete payout phrase supersedes its individual fragments.
    if "payout_summary" in matches:
        matches = [item for item in matches if item not in {"payout_date", "payout_time", "payout_venue"}]
    # A specific audience is more useful than the generic requirements intent.
    if "senior_requirements" in matches or "proxy_requirements" in matches:
        matches = [item for item in matches if item != "requirements_summary"]

    ordered = tuple(dict.fromkeys(matches))
    return IntentResult(ordered) if ordered else None

