"""
Small, testable helpers that make chat understand what you mean:
  - did you mention one of your files by name?  ("16. Joint Distributions.pptx", "the joint distributions slides")
  - are you asking for an overview of a file?   ("what is in this", "summarize", "check it out")
  - is this a short follow-up that only makes sense with the previous message?  ("explain this slide")
"""
import difflib
import os
import re

OVERVIEW = re.compile(
    r"\b("
    r"summar\w*|overview|outline|"
    r"what(?:'s|\s+is|\s+are|\s+does)?\s+(?:in|inside|covered|contained)\b|"
    r"what\s+(?:does|do)\s+(?:it|this|that|these)\s+(?:cover|contain|say|talk)|"
    r"explain\s+(?:me\s+)?(?:this|these|the|that|my)\s+(?:\w+\s+)?(?:slides?|file|lecture|deck|ppt|pptx|presentation|pdf|notes)|"
    r"go\s+(?:through|over)|walk\s+me\s+through|"
    r"check\s+(?:it|this|that)\s+out|take\s+a\s+look|look\s+(?:at|into)\s+(?:it|this|that)|"
    r"tell\s+me\s+about\s+(?:this|these|the)\s+(?:slides?|file|lecture|deck|pdf)"
    r")",
    re.I,
)
DEICTIC = re.compile(r"\b(this|these|that|those|it|the slides?|the file|the lecture|the deck|the ppt)\b", re.I)
FILE_WORDS = re.compile(r"\b(file|files|slides?|lecture|deck|ppt|pptx|pdf|docx|notes|presentation)\b", re.I)
HAS_EXT = re.compile(r"\.(pptx|pdf|docx|txt|md)\b", re.I)

STOP = {
    "the", "a", "an", "of", "and", "in", "on", "pptx", "pdf", "docx", "txt", "md", "file", "files", "slide",
    "slides", "lecture", "explain", "summarize", "summary", "check", "out", "please", "what", "is", "this",
    "can", "you", "u", "me", "my", "download", "downloads", "folder", "about", "tell", "to", "from", "for",
    "it", "with", "that", "these", "those", "are", "so", "i", "want", "need", "give", "show", "look", "at",
}


def tokens(s):
    out = set()
    for w in re.findall(r"[a-z]+|[0-9]+", s.lower()):   # "lecture5" -> "lecture", "5"
        if w in STOP:
            continue
        if len(w) > 3 and w.endswith("s"):
            w = w[:-1]
        out.add(w)
    return out


WALK = re.compile(
    r"\b(everything|all\s+(?:of\s+)?(?:the\s+)?(?:things|examples?|slides|topics|concepts|content|questions|stuff)|"
    r"whole|entire|full|slide\s+by\s+slide|walk\s+me\s+through|go\s+(?:through|over)|teach\s+me|"
    r"in\s+detail|detailed)\b",
    re.I,
)


SOLVE = re.compile(
    r"\b(solve[ds]?|solving|solutions?|work(?:ed)?\s+out|answers?\s+(?:to|of|for)|"
    r"(?:the|all|these|those|every|each)\s+(?:\w+\s+)?(?:questions?|problems?|exercises?|examples?))\b",
    re.I,
)
Q_WORDS = re.compile(
    r"\b(find|calculate|compute|determine|evaluate|solve|show\s+that|prove|how\s+many|"
    r"what\s+is\s+the\s+(?:probability|value|expected|variance|mean)|derive|simplify|trace|write\s+a\s+program)\b",
    re.I,
)
Q_TAG = re.compile(r"\b(question|exercise|problem|practice|quiz|homework|assignment|example)\b|\bq\s*\d+\b", re.I)
QUIZ_REQUEST = re.compile(
    r"\b(?:quiz\s+me|test\s+me|test\s+my\s+knowledge|give\s+me\s+(?:a\s+)?quiz|"
    r"start\s+(?:a\s+)?quiz|ask\s+me\s+(?:some\s+)?questions?|take\s+(?:a\s+)?quiz)\b",
    re.I,
)
QUIZ_TOPIC_PREFIX = re.compile(
    r"^\s*(?:(?:please|can\s+you|could\s+you|would\s+you)\s+)?"
    r"(?:quiz\s+me|test\s+me|test\s+my\s+knowledge|give\s+me\s+(?:a\s+)?quiz|"
    r"start\s+(?:a\s+)?quiz|ask\s+me\s+(?:some\s+)?questions?|take\s+(?:a\s+)?quiz)"
    r"\s*(?:(?:on|about|of|from|using)\s+)?",
    re.I,
)
QUIZ_STOP = re.compile(r"\b(?:stop|end|exit|quit|cancel)\s+(?:the\s+)?quiz\b", re.I)
QUIZ_SKIP = re.compile(
    r"^\s*(?:i\s+(?:do\s+not|don't)\s+know|i\s+have\s+no\s+idea|no\s+idea|idk|"
    r"not\s+sure|pass|skip)\b",
    re.I,
)


def _close(a, b):
    """Same word, allowing small typos ('join' ~ 'joint', 'distrubtion' ~ 'distribution')."""
    return a == b or (len(a) > 3 and len(b) > 3 and difflib.SequenceMatcher(None, a, b).ratio() >= 0.8)


def match_files(query, files, limit=3):
    """
    files = [(path, file name)]. Returns the best matching paths for a file mentioned in `query`.
    If you spell out an extension or say 'file/slides/lecture', a partial name is enough (60% of its words).
    Otherwise the whole multi-word name has to appear, so 'what is a network' never grabs Networks.docx.
    """
    q = tokens(query)
    q.difference_update(str(n) for n in slide_numbers(query))
    explicit = bool(HAS_EXT.search(query) or FILE_WORDS.search(query))
    scored = []
    for path, name in files:
        f = tokens(os.path.splitext(name)[0])
        common = {ft for ft in f if any(_close(qt, ft) for qt in q)}
        if not f or not common or all(t.isdigit() for t in common):
            continue
        score = len(common) / len(f)
        if score >= 0.6 if explicit else (score == 1.0 and len(f) >= 2):
            scored.append((score, path))
    scored.sort(key=lambda x: -x[0])
    if not scored:
        return []
    best = scored[0][0]
    return [p for s, p in scored if s == best][:limit]


def is_overview(text):
    return bool(OVERVIEW.search(text))


def is_solve(text):
    """'solve the questions / all the examples / answers to the problems'"""
    return bool(SOLVE.search(text))


def is_quiz_request(text):
    """The student wants to be quizzed interactively."""
    return bool(QUIZ_REQUEST.search(text))


def quiz_topic(text):
    """Return the topic after an interactive quiz request, if one was supplied."""
    return QUIZ_TOPIC_PREFIX.sub("", text, count=1).strip(" \t\r\n.,!?")


def is_quiz_stop(text):
    """The student wants to leave interactive quiz mode."""
    return bool(QUIZ_STOP.search(text))


def is_quiz_skip(text):
    """The student wants to pass or does not know the quiz answer."""
    return bool(QUIZ_SKIP.match(text))


def looks_like_question(text):
    """Is this slide/page a practice question or worked example (rather than a definition)?"""
    t = text.strip()
    if "?" in t and len(t.split()) >= 6:
        return True
    return bool(Q_WORDS.search(t) and (Q_TAG.search(t) or re.search(r"\d", t)))


def is_walkthrough(text):
    """'explain everything / all the examples / slide by slide' -> go through the whole file in order."""
    return bool(WALK.search(text))


def is_followup(text):
    return len(text.split()) <= 12 and bool(DEICTIC.search(text))


SMALLTALK = re.compile(
    r"^\s*(?:hi+|hello+|hey+|yo|salam|assalam\w*|thanks?(?:\s+you)?|thx|ok(?:ay)?|cool|nice|great|good\s+(?:morning|night|evening|afternoon)|"
    r"bye|goodbye|see\s+you|lol|haha+|hmm+|yes|no|yeah|yep|nope|sure|please|sorry|wow)\b[\s!.,?]*(?:\w+\W*){0,3}$",
    re.I,
)
REFERS_LAST = re.compile(
    r"\b(?:make|turn|convert|put|save|export)\s+(?:this|that|it|the\s+above)\b|"
    r"\b(?:of|from|with|using)\s+(?:this|that|the\s+above|your\s+(?:last\s+)?(?:answer|reply|response))\b",
    re.I,
)


def is_smalltalk(text):
    """Keep greetings and short replies out of retrieval, including bare greeting typos."""
    if SMALLTALK.match(text):
        return True

    normalized = text.strip().lower().strip("!.,?")
    if not re.fullmatch(r"[a-z]+", normalized):
        return False
    return any(
        _close(normalized, greeting)
        for greeting in ("hello", "thanks", "sorry", "goodbye", "salam")
    )


def refers_to_last_reply(text):
    """'make this into a docx', 'a document of that'  (NOT 'a file that reverses a string')"""
    return bool(REFERS_LAST.search(text))


SLIDE_REF = re.compile(
    r"\b(?:slides?|pages?|pg|sl)\s*(?:no\.?|number|#)?\s*(\d{1,3})((?:\s*(?:-|to|,|and|&)\s*\d{1,3})*)",
    re.I,
)


def slide_numbers(text, limit=6):
    """'explain slide 5' -> [5];  'slides 3-5' -> [3, 4, 5];  'page 2 and 7' -> [2, 7]."""
    out = []
    for m in SLIDE_REF.finditer(text):
        first = int(m.group(1))
        out.append(first)
        rest = m.group(2) or ""
        rng = re.match(r"\s*(?:-|to)\s*(\d{1,3})", rest)
        if rng:
            last = int(rng.group(1))
            if first < last <= first + limit:
                out.extend(range(first + 1, last + 1))
        out.extend(int(n) for n in re.findall(r"(?:,|and|&)\s*(\d{1,3})", rest))
    seen = []
    for n in out:
        if n not in seen:
            seen.append(n)
    return seen[:limit]


def needs_course_context(text):
    """Whether a request depends on a specific lecture or its extracted material."""
    return bool(
        slide_numbers(text)
        or is_overview(text)
        or is_solve(text)
        or is_walkthrough(text)
    )


# "my latest slides", "the newest lecture", "most recent pdf", "the file I just downloaded"
_LATEST_NOUN = r"(?:lectures?|files?|slides?|decks?|ppts?|pptx|pdfs?|docs?|docx|presentations?|notes|uploads?|downloads?|material)"
LATEST = re.compile(
    rf"\b(?:latest|newest|most\s+recent(?:ly\s+(?:added|downloaded|uploaded))?|recent)\s+(?:\w+\s+){{0,2}}{_LATEST_NOUN}\b|"
    rf"\bnew\s+{_LATEST_NOUN}\b|"
    rf"\blast\s+(?:\w+\s+)?(?:lectures?|files?|decks?|ppts?|pptx|pdfs?|presentations?|uploads?|downloads?)\b|"
    rf"\b{_LATEST_NOUN}\s+(?:i|we)\s+(?:just|recently)\s+(?:got|added|downloaded|uploaded|saved)\b",
    re.I,
)
SLIDE_TYPES = (".pptx", ".ppt", ".pdf")


def wants_latest(text):
    """Is the question about the most recently added file, rather than one named in it?"""
    return bool(LATEST.search(text))


def latest_file(text, files, mtime=os.path.getmtime):
    """Path of the newest file in `files` = [(path, name)]. Slides/lectures prefer PPTX/PDF; 'pdf' means PDF only."""
    if re.search(r"\bpdfs?\b", text, re.I):
        allowed = (".pdf",)
    elif re.search(r"\b(?:ppts?|pptx|powerpoints?|presentations?|decks?)\b", text, re.I):
        allowed = (".pptx", ".ppt")
    elif re.search(r"\b(?:slides?|lectures?)\b", text, re.I):
        allowed = SLIDE_TYPES
    else:
        allowed = None
    best = None
    for path, _name in files:
        if allowed and os.path.splitext(path)[1].lower() not in allowed:
            continue
        try:
            t = mtime(path)
        except OSError:
            continue
        if best is None or t > best[0]:
            best = (t, path)
    return best[1] if best else None
