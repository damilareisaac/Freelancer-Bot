import re

AI_CLICHES = (
    "i am excited", "i'm excited", "i would love to", "i'd love to",
    "leverage", "seamless", "cutting-edge", "game-changer", "passionate",
    "proven track record", "look no further", "rest assured", "in today's",
    "delve", "synergy", "comprehensive solution", "tailored solution",
    "i am confident", "i'm confident", "as an ai", "i understand your",
)
LOCATION_CLAIM_TERMS = (
    "europe", "european union", "usa", "u.s.", "united states", "uk",
    "united kingdom", "canada", "australia", "germany", "france", "spain",
    "italy", "netherlands", "portugal", "poland", "sweden", "norway",
    "denmark", "ireland", "switzerland", "austria", "belgium", "finland",
    "greece", "israel", "india", "pakistan", "philippines", "kenya",
    "south africa", "uae", "dubai", "singapore", "nigeria", "africa",
)
LANGUAGE_CLAIM_TERMS = {
    "english", "spanish", "french", "german", "portuguese", "arabic",
    "persian", "farsi", "chinese", "hindi", "russian", "italian", "dutch",
    "turkish", "greek", "hebrew", "japanese", "korean",
}
URGENCY_WORDS = (
    "urgent", "urgently", "asap", "as soon as possible", "immediately",
    "right away", "promptly", "fast", "quickly", "quick turnaround",
    "today", "tomorrow", "start now",
)


def unverified_personal_claim(text, proof_context):
    context = (proof_context or "").lower()
    lower = text.lower()
    location_match = re.search(
        r"\b(?:based|located|living|residing)\s+in\s+([a-z][a-z .'-]{1,30})",
        lower,
    )
    if location_match:
        phrase = location_match.group(1)
        for region in LOCATION_CLAIM_TERMS:
            if region in phrase and region not in context:
                return region
    for match in re.finditer(
        r"\b(?:fluent\s+in|native\s+(?:speaker\s+of\s+)?|mother\s+tongue\s*(?:is\s+)?)([a-z]+)\b",
        lower,
    ):
        language = match.group(1)
        if language in LANGUAGE_CLAIM_TERMS and language not in context:
            return language
    return None


def evaluate_proposal(text, proof_context="", urgent=False):
    text = str(text or "").strip()
    lower = text.lower()
    words = re.findall(r"\b[a-zA-Z0-9']+\b", text)
    issues = []
    if "?" not in text:
        issues.append("missing_question")
    if len(words) < 25:
        issues.append("too_short")
    if len(words) > 160:
        issues.append("too_long")
    if any(phrase in lower for phrase in AI_CLICHES):
        issues.append("ai_cliche")
    if re.search(r"(^|\n)\s*(#|[-*]\s|\d+\.\s)", text):
        issues.append("markdown_or_list")
    if re.search(r"\[[^\]]+\]", text):
        issues.append("placeholder")
    claim = unverified_personal_claim(text, proof_context)
    if claim:
        issues.append(f"unverified_claim:{claim}")
    if urgent and not any(word in lower for word in URGENCY_WORDS):
        issues.append("urgency_not_addressed")
    return issues
