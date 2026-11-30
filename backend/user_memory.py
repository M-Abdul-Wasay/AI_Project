"""
Rule-based long-term memory: picks durable facts out of what you say and handles
remember / forget / recall requests. No model involved, so it is fast and predictable.
"""
import re

SENSITIVE = re.compile(
    r"\b(password|passcode|pin|otp|cvv|cnic|passport|credit\s+card|card\s+number|account\s+number|iban)\b|\d{9,}",
    re.I,
)
_STOP = {"and", "but", "i", "im", "i'm", "because", "so", "or", "which", "who", "that"}

RECALL = re.compile(
    r"\b(what\s+do\s+you\s+(?:know|remember)\s+(?:about|of)\s+me|do\s+you\s+remember\s+me|"
    r"tell\s+me\s+what\s+you\s+(?:know|remember)|what\s+have\s+i\s+told\s+you)\b", re.I)
NAME_Q = re.compile(r"\b(what(?:'s|\s+is)\s+my\s+name|who\s+am\s+i|do\s+you\s+know\s+my\s+name)\b", re.I)
FORGET_ALL = re.compile(r"^\s*(?:please\s+)?(?:forget\s+(?:everything|all)|(?:clear|delete|wipe)\s+(?:all\s+)?(?:of\s+)?(?:my\s+)?memory)\b", re.I)
FORGET = re.compile(r"^\s*(?:please\s+)?(?:forget|delete|remove)\s+(?:that\s+|about\s+|my\s+)?(.{2,80}?)\s*[.!]?\s*$", re.I)
REMEMBER = re.compile(r"^\s*(?:please\s+)?(?:remember|don'?t\s+forget|note\s+that|keep\s+in\s+mind)\s*(?:that|this|:)?\s*(.{3,200}?)\s*$", re.I)

RENAME = re.compile(
    r"^\s*(?:from\s+now\s+on[, ]+)?(?:your\s+name\s+is|your\s+name\s+will\s+be|call\s+yourself|rename\s+yourself\s+(?:to|as)|"
    r"i(?:'ll|\s+will|\s+want\s+to)\s+call\s+you|i\s+am\s+naming\s+you|you\s+are\s+now\s+called)\s+(.+?)\s*[.!]?\s*$", re.I)
NAME = re.compile(r"\b(?:my\s+name\s+is|my\s+name's|call\s+me|you\s+can\s+call\s+me|i\s+am\s+called)\s+(.+)", re.I)
SEMESTER = re.compile(r"\b(?:i\s*am|i'm|im)\s+in\s+(?:the\s+)?(\d{1,2})(?:st|nd|rd|th)?\s+semester\b", re.I)
STUDIES = re.compile(r"\bi(?:'m|\s+am)?\s+(?:study|studying)\s+([A-Za-z &]{3,40}?)(?:\s+at\s+([A-Za-z &]{2,40}?))?(?:[.,!?]|\s+and\b|\s+in\b|$)", re.I)
LIVES = re.compile(r"\bi\s+live\s+in\s+([A-Za-z ]{2,30}?)(?:[.,!?]|\s+and\b|$)", re.I)
PREFERS = re.compile(r"\bi\s+(?:really\s+|actually\s+)?prefer\s+(.{3,60}?)(?:[.!?]|$)", re.I)
LIKES = re.compile(r"\bi\s+(?:really\s+|actually\s+)?(?:like|love|enjoy)\s+(.{3,60}?)(?:[.!?]|$)", re.I)
DISLIKES = re.compile(r"\bi\s+(?:really\s+)?(?:hate|dislike|can't\s+stand)\s+(.{3,60}?)(?:[.!?]|$)", re.I)
UPCOMING = re.compile(r"\bmy\s+([\w\- ]{2,40}?\s+(?:exam|quiz|test|deadline|presentation|submission|lab)\s+(?:is|are|will\s+be)\s+.{2,40}?)(?:[.!?]|$)", re.I)


def _clean_name(raw):
    words = []
    for w in raw.strip().split():
        if w.lower().strip(",.!?") in _STOP:
            break
        words.append(w.strip(",.!?"))
    name = " ".join(words[:4]).strip()
    if not name or not re.match(r"^[A-Za-z][A-Za-z'\- ]*$", name):
        return None
    return name.title() if name.islower() else name


def extract(text):
    """
    Returns a list of events:
      ("recall", None) | ("name_q", None) | ("forget_all", None) | ("forget", fragment)
      ("remember", fact) | ("refuse", None) | ("fact", "Key: value")
    """
    t = text.strip()
    m = RENAME.match(t)
    if m:
        new = _clean_name(m.group(1))
        return [("rename", new)] if new else []
    if NAME_Q.search(t):
        return [("name_q", None)]
    if RECALL.search(t):
        return [("recall", None)]
    if FORGET_ALL.search(t):
        return [("forget_all", None)]
    m = FORGET.match(t)
    if m:
        return [("forget", m.group(1).strip())]
    m = REMEMBER.match(t)
    if m:
        fact = m.group(1).strip()
        return [("refuse", None)] if SENSITIVE.search(fact) else [("remember", fact[0].upper() + fact[1:])]

    out = []

    def add(fact):
        if not SENSITIVE.search(fact) and ("fact", fact) not in out:
            out.append(("fact", fact))

    m = NAME.search(t)
    if m and _clean_name(m.group(1)):
        add(f"Name: {_clean_name(m.group(1))}")
    m = SEMESTER.search(t)
    if m:
        add(f"Semester: {m.group(1)}")
    m = STUDIES.search(t)
    if m:
        add("Studies: " + m.group(1).strip() + (f" at {m.group(2).strip()}" if m.group(2) else ""))
    m = LIVES.search(t)
    if m:
        add(f"Lives in: {m.group(1).strip()}")
    m = PREFERS.search(t)
    if m:
        add(f"Prefers {m.group(1).strip()}")
    m = LIKES.search(t)
    if m:
        add(f"Likes {m.group(1).strip()}")
    m = DISLIKES.search(t)
    if m:
        add(f"Dislikes {m.group(1).strip()}")
    m = UPCOMING.search(t)
    if m:
        add("Upcoming: " + m.group(1).strip())
    return out
