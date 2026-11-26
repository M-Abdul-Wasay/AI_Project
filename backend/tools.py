"""
File creation. The model only writes the CONTENT; this module decides when to make a file and writes it.
Safety: files go ONLY into the outputs folder, only allowed file types are written, existing files are
never overwritten, and nothing the model writes is ever executed.
"""
import os
import re
import time

OUTPUT_DIR = os.environ.get("OUTPUT_DIR") or os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "outputs"
)

CODE_EXT = {"py", "js", "cpp", "c", "java", "html", "css", "json", "csv", "sql", "sh"}
TEXT_EXT = {"md", "txt"}
DOC_EXT = {"docx", "pptx"}
ALLOWED = CODE_EXT | TEXT_EXT | DOC_EXT
EXT_RE = "|".join(sorted(ALLOWED, key=len, reverse=True))

MAKE = re.compile(r"\b(make|create|write|generate|save|export|produce|prepare|build|convert)\b", re.I)
SAVE = re.compile(
    r"\b(save|export)\s+(?:this|that|it|these|everything|the\s+(?:answer|reply|response|solution|solutions|notes?|summary|explanation))\b",
    re.I,
)
FILEWORD = re.compile(
    r"\b(files?|documents?|docx?|pdf(?=\s+(?:file|document|copy|version|of|from|for|with)\b|\s*[.!?]*$)|word\s+doc(?:ument)?|powerpoint|presentation|slides?\s+deck|"
    r"study\s+guide|cheat\s*sheet|flash\s*cards?|worksheet|markdown)\b|(?<![\w.])pptx\b",
    re.I,
)
NAMED = re.compile(rf"\b(?:called|named|as)\s+[\"']?([\w\- ]{{1,40}}?)\.({EXT_RE})\b", re.I)

_FMT_RULES = [
    ("pptx", r"(?<![\w.])pptx\b|powerpoint|presentation|slides?\s+deck"),
    ("docx", r"(?<![\w.])docx?\b|\bword\b|document"),
    ("md", r"markdown|(?<![\w.])md\b"),
    ("py", r"python|(?<![\w.])py\b|\bscript\b"),
    ("cpp", r"c\+\+|(?<![\w.])cpp\b"),
    ("java", r"(?<![\w.])java\b"),
    ("js", r"javascript|(?<![\w.])js\b"),
    ("csv", r"\bcsv\b|spreadsheet"),
    ("json", r"\bjson\b"),
    ("html", r"\bhtml\b|web\s*page"),
    ("txt", r"(?<![\w.])txt\b|text\s+file|plain\s+text"),
]


def _slug(s):
    s = re.sub(r"[^\w\- ]+", "", s).strip().replace(" ", "_")
    return s[:60] or "file"


def parse_request(text, known_names=()):
    """
    Is this a 'make me a file' request? Returns
      {"fmt", "name", "kind", "wants_last", "pdf"}  or None.
    known_names = file names from your library; they are blanked out first so
    '16. Joint Distributions.pptx' (the SOURCE) is not mistaken for the wanted file type.
    """
    t = text
    for n in sorted(known_names, key=len, reverse=True):
        t = re.sub(re.escape(n), " ", t, flags=re.I)
    if not MAKE.search(t):
        return None
    named = NAMED.search(t)
    if not (FILEWORD.search(t) or named or SAVE.search(t)):
        return None

    fmt = named.group(2).lower() if named else None
    if not fmt:
        for f, pat in _FMT_RULES:
            if re.search(pat, t, re.I):
                fmt = f
                break
    pdf = bool(re.search(r"\bpdf\b", t, re.I))
    if pdf and not fmt:
        fmt = "docx"
    fmt = fmt or "md"

    if re.search(r"flash\s*cards?|\bquiz\b|questions?\s+(?:and|with)\s+answers", t, re.I):
        kind = "quiz"
    elif re.search(r"cheat\s*sheet", t, re.I):
        kind = "cheatsheet"
    elif re.search(r"solutions?|solved|\banswers?\b|worked", t, re.I):
        kind = "solutions"
    else:
        kind = "notes"
    return {
        "fmt": fmt,
        "name": named.group(1).strip() if named else None,
        "kind": kind,
        "wants_last": bool(SAVE.search(t)),
        "pdf": pdf,
    }


# ---------------------------------------------------------------- writing
def _unique(base, ext):
    path = f"{base}.{ext}"
    n = 2
    while os.path.exists(path):
        path = f"{base}_{n}.{ext}"
        n += 1
    return path


def _extract_code(text):
    blocks = re.findall(r"```[\w+#-]*\n(.*?)```", text, re.S)
    if blocks:
        return max(blocks, key=len).strip("\n") + "\n"
    return text.strip() + "\n"


def _plain(s):
    return re.sub(r"[*_`]+", "", s).strip()


def _runs(par, text):
    for part in re.split(r"(\*\*[^*]+\*\*)", text):
        if part.startswith("**") and part.endswith("**") and len(part) > 4:
            par.add_run(part[2:-2]).bold = True
        elif part:
            par.add_run(part.replace("`", ""))


def _write_docx(path, title, md):
    from docx import Document
    from docx.shared import Pt

    d = Document()
    d.add_heading(title, 0)
    in_code, code = False, []
    for line in md.splitlines():
        s = line.rstrip()
        if s.strip().startswith("```"):
            if in_code:
                r = d.add_paragraph().add_run("\n".join(code))
                r.font.name, r.font.size = "Consolas", Pt(10)
                code, in_code = [], False
            else:
                in_code = True
            continue
        if in_code:
            code.append(s)
            continue
        if not s.strip():
            continue
        m = re.match(r"^(#{1,3})\s+(.*)", s)
        if m:
            d.add_heading(_plain(m.group(2)), len(m.group(1)))
            continue
        m = re.match(r"^\s*[-*\u2022]\s+(.*)", s)
        if m:
            _runs(d.add_paragraph(style="List Bullet"), m.group(1))
            continue
        m = re.match(r"^\s*\d+[.)]\s+(.*)", s)
        if m:
            _runs(d.add_paragraph(style="List Number"), m.group(1))
            continue
        _runs(d.add_paragraph(), s)
    if in_code and code:
        d.add_paragraph().add_run("\n".join(code)).font.name = "Consolas"
    d.save(path)


def _write_pptx(path, title, md):
    from pptx import Presentation
    from pptx.util import Pt

    prs = Presentation()
    s = prs.slides.add_slide(prs.slide_layouts[0])
    s.shapes.title.text = title
    s.placeholders[1].text = time.strftime("%d %b %Y")

    slides, cur = [], None
    for line in md.splitlines():
        m = re.match(r"^(#{1,3})\s+(.*)", line.strip())
        if m:
            cur = (_plain(m.group(2)), [])
            slides.append(cur)
            continue
        txt = _plain(re.sub(r"^\s*(?:[-*\u2022]|\d+[.)])\s+", "", line))
        if not txt or txt.startswith("```"):
            continue
        if cur is None:
            cur = ("Overview", [])
            slides.append(cur)
        cur[1].append(txt[:220])

    for t, bullets in slides or [("Overview", [])]:
        for k, chunk in enumerate([bullets[i:i + 6] for i in range(0, len(bullets), 6)] or [[]]):
            sl = prs.slides.add_slide(prs.slide_layouts[1])
            sl.shapes.title.text = t + (" (cont.)" if k else "")
            tf = sl.placeholders[1].text_frame
            tf.text = chunk[0] if chunk else ""
            for b in chunk[1:]:
                tf.add_paragraph().text = b
            for p in tf.paragraphs:
                for r in p.runs:
                    r.font.size = Pt(20)
    prs.save(path)


def write_file(fmt, title, text, name=None):
    """Writes the file into OUTPUT_DIR and returns its full path."""
    fmt = fmt.lower()
    if fmt not in ALLOWED:
        raise ValueError(f"File type .{fmt} is not supported.")
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    path = _unique(os.path.join(OUTPUT_DIR, _slug(name or title)), fmt)
    if fmt == "docx":
        _write_docx(path, title, text)
    elif fmt == "pptx":
        _write_pptx(path, title, text)
    elif fmt in CODE_EXT:
        with open(path, "w", encoding="utf-8") as f:
            f.write(_extract_code(text))
    else:
        with open(path, "w", encoding="utf-8") as f:
            f.write(text.strip() + "\n")
    return path


def list_outputs():
    if not os.path.isdir(OUTPUT_DIR):
        return []
    rows = []
    for n in os.listdir(OUTPUT_DIR):
        p = os.path.join(OUTPUT_DIR, n)
        if os.path.isfile(p):
            rows.append({"name": n, "size": os.path.getsize(p), "modified": os.path.getmtime(p)})
    return sorted(rows, key=lambda r: -r["modified"])
