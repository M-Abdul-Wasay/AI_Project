"""
Lecture-folder library.

You register folders (your lecture folders, Downloads, an Obsidian vault...). For each folder the
indexer learns every .pptx/.pdf/.docx/.txt/.md inside it and keeps it up to date:
  - new or edited files are re-indexed, deleted files are forgotten, unchanged files are skipped;
  - one folder is indexed at a time, in a background thread, so chat stays usable;
  - progress is exposed per folder (queued / indexing 3 of 12 / ready) for the app to display.

Settings live in backend/library_settings.json (created on first run).
Folders can only be added from inside "allowed_roots" (default: Downloads, Documents, Desktop).
"""
import hashlib
import json
import os
import queue
import re
import sqlite3
import threading
import time

import rag

BASE = os.path.dirname(os.path.abspath(__file__))
CFG_PATH = os.path.join(BASE, "library_settings.json")
DB_PATH = os.path.join(BASE, "library.db")

DEFAULT_CFG = {
    "allowed_roots": ["~/Downloads", "~/Documents", "~/Desktop"],
    "extensions": [".pptx", ".pdf", ".docx", ".txt", ".md"],
    "interval_seconds": 300,
    "max_depth": 6,
    "max_file_mb": 50,
    "max_chunks_per_file": 400,
    "min_age_seconds": 5,
    "skip_dirs": ["node_modules", ".git", ".venv", "venv", "__pycache__", "site-packages"],
    "skip_name_words": ["cnic", "passport", "payslip", "salary", "challan", "nadra", "bank statement"],
}

# Bump this whenever the way files are READ improves: every file is then re-learned once automatically.
EXTRACTOR_VERSION = "4"

STOP = threading.Event()
PROGRESS = {}                     # folder_id -> live status dict
_cancel = set()                   # folder ids removed while a scan was running
_q = queue.Queue()
_queued = set()
_q_lock = threading.Lock()
_db_lock = threading.Lock()
_db = None
_worker = None


# ---------------------------------------------------------------- settings / db
def load_cfg():
    cfg = dict(DEFAULT_CFG)
    if os.path.exists(CFG_PATH):
        try:
            with open(CFG_PATH, encoding="utf-8") as f:
                cfg.update(json.load(f))
        except Exception as e:
            print(f"[indexer] could not read library_settings.json, using defaults: {e}")
    else:
        with open(CFG_PATH, "w", encoding="utf-8") as f:
            json.dump(DEFAULT_CFG, f, indent=2)
    return cfg


def _conn():
    global _db
    if _db is None:
        _db = sqlite3.connect(DB_PATH, check_same_thread=False)
        _db.execute("CREATE TABLE IF NOT EXISTS folders(id TEXT PRIMARY KEY, path TEXT UNIQUE, name TEXT, added_at REAL)")
        _db.execute(
            "CREATE TABLE IF NOT EXISTS files(path TEXT PRIMARY KEY, folder_id TEXT, mtime REAL, size INTEGER, "
            "chunks INTEGER, status TEXT, note TEXT, indexed_at REAL)"
        )
        _db.execute("CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY, value TEXT)")
        _db.commit()
    return _db


# ---------------------------------------------------------------- paths
def _real(p):
    return os.path.realpath(os.path.expanduser(p))


def _n(p):
    return os.path.normcase(_real(p))


def _within(child, parent):
    c, p = _n(child), _n(parent)
    try:
        return os.path.commonpath([c, p]) == p
    except ValueError:                      # different drives on Windows
        return False


def _roots(cfg):
    return [_real(r) for r in cfg["allowed_roots"]]


def _safe(path, cfg):
    """Resolve a user-supplied path and make sure it is inside an allowed root."""
    p = _real(path)
    if not any(_within(p, r) for r in _roots(cfg)):
        raise ValueError(
            "That folder is outside the allowed locations. To allow it, add its drive or parent folder "
            f'to "allowed_roots" in {os.path.basename(CFG_PATH)} (for example "D:/") and try again.'
        )
    return p


def _candidates(root, cfg):
    exts = {e.lower() for e in cfg["extensions"]}
    skip_dirs = {d.lower() for d in cfg["skip_dirs"]}
    words = [w.lower() for w in cfg["skip_name_words"]]
    max_bytes = cfg["max_file_mb"] * 1024 * 1024
    base_depth = root.rstrip(os.sep).count(os.sep)
    for dirpath, dirnames, filenames in os.walk(root):
        depth = dirpath.rstrip(os.sep).count(os.sep) - base_depth
        if depth >= cfg["max_depth"]:
            dirnames[:] = []
        else:
            dirnames[:] = sorted(d for d in dirnames if not d.startswith(".") and d.lower() not in skip_dirs)
        for fn in sorted(filenames):
            if fn.startswith(("~$", ".")):
                continue
            low = fn.lower()
            if os.path.splitext(low)[1] not in exts:
                continue
            if any(w in re.sub(r"[_\-.]+", " ", low) for w in words):
                continue
            p = os.path.join(dirpath, fn)
            try:
                if not _within(_real(p), root):
                    continue
                if os.path.getsize(p) > max_bytes:
                    continue
            except OSError:
                continue
            yield p


def browse(path=""):
    """List sub-folders so the app can offer a folder picker (works from any device)."""
    cfg = load_cfg()
    roots = _roots(cfg)
    if not path:
        items = [{"name": os.path.basename(r) or r, "path": r} for r in roots if os.path.isdir(r)]
        home = os.path.expanduser("~")
        for sub in ("Downloads", "Documents", "Desktop"):
            p = _real(os.path.join(home, sub))
            if os.path.isdir(p) and p not in roots and any(_within(p, r) for r in roots):
                items.append({"name": sub, "path": p})
        return {"path": "", "parent": None, "docs": 0, "dirs": items}

    p = _safe(path, cfg)
    if not os.path.isdir(p):
        raise ValueError("Not a folder.")
    skip = {d.lower() for d in cfg["skip_dirs"]}
    exts = {e.lower() for e in cfg["extensions"]}
    dirs, docs = [], 0
    try:
        for e in sorted(os.scandir(p), key=lambda e: e.name.lower()):
            try:
                if e.is_dir(follow_symlinks=False):
                    if not e.name.startswith(".") and e.name.lower() not in skip and len(dirs) < 300:
                        dirs.append({"name": e.name, "path": e.path})
                elif os.path.splitext(e.name.lower())[1] in exts:
                    docs += 1
            except OSError:
                continue
    except PermissionError:
        raise ValueError("No permission to open that folder.")
    parent = os.path.dirname(p)
    parent = parent if parent != p and any(_within(parent, r) for r in roots) else None
    return {"path": p, "parent": parent, "docs": docs, "dirs": dirs}


# ---------------------------------------------------------------- folders
def _row(folder_id):
    with _db_lock:
        return _conn().execute("SELECT id, path, name FROM folders WHERE id=?", (folder_id,)).fetchone()


def validate_scope(folder_id, path):
    """Resolve a subfolder only when it remains inside its registered source folder."""
    row = _row(folder_id)
    if not row:
        raise ValueError("That source folder is no longer available.")
    p = _safe(path, load_cfg())
    if not _within(p, row[1]):
        raise ValueError("That folder is outside the selected source.")
    if not os.path.isdir(p):
        raise ValueError("That folder no longer exists.")
    return p


def add_folder(path, name=None):
    cfg = load_cfg()
    p = _safe(path, cfg)
    if not os.path.isdir(p):
        raise ValueError("That path is not a folder.")
    with _db_lock:
        existing = _conn().execute("SELECT id, path, name FROM folders").fetchall()
    for _id, fpath, fname in existing:
        if _n(fpath) == _n(p):
            raise ValueError(f'"{fname}" is already added.')
        if _within(p, fpath):
            raise ValueError(f'That folder is already covered by "{fname}".')
        if _within(fpath, p):
            raise ValueError(f'That folder contains "{fname}". Remove "{fname}" first, then add the bigger folder.')
    folder_id = hashlib.md5(_n(p).encode()).hexdigest()[:10]
    name = (name or os.path.basename(p.rstrip(os.sep)) or p).strip()
    with _db_lock:
        c = _conn()
        c.execute("INSERT INTO folders VALUES (?,?,?,?)", (folder_id, p, name, time.time()))
        c.commit()
    _cancel.discard(folder_id)
    enqueue(folder_id)
    return _folder_dict(folder_id)


def remove_folder(folder_id):
    if not _row(folder_id):
        raise KeyError(folder_id)
    _cancel.add(folder_id)
    with _db_lock:
        c = _conn()
        c.execute("DELETE FROM files WHERE folder_id=?", (folder_id,))
        c.execute("DELETE FROM folders WHERE id=?", (folder_id,))
        c.commit()
    PROGRESS.pop(folder_id, None)
    rag.remove_folder(folder_id)


def _folder_dict(folder_id):
    r = _row(folder_id)
    if not r:
        return None
    with _db_lock:
        c = _conn()
        files, chunks = c.execute(
            "SELECT COUNT(*), COALESCE(SUM(chunks),0) FROM files WHERE folder_id=? AND status='ok'", (folder_id,)
        ).fetchone()
        errors = c.execute(
            "SELECT COUNT(*) FROM files WHERE folder_id=? AND status='error'", (folder_id,)
        ).fetchone()[0]
    p = PROGRESS.get(folder_id, {})
    return {
        "id": r[0], "path": r[1], "name": r[2],
        "files": files, "chunks": chunks, "errors": errors,
        "state": p.get("state", "idle"),
        "total": p.get("total", 0), "done": p.get("done", 0), "current": p.get("current"),
        "last_scan": p.get("last_scan"), "last_result": p.get("last_result"), "error": p.get("error"),
    }


def file_status(folder_id=None):
    """Every file with how many chunks were learned, worst first (0 chunks = nothing readable)."""
    q = "SELECT path, chunks, status, note FROM files"
    args = ()
    if folder_id:
        q += " WHERE folder_id=?"
        args = (folder_id,)
    q += " ORDER BY chunks ASC, path"
    with _db_lock:
        rows = _conn().execute(q, args).fetchall()
    return [{"file": os.path.basename(p), "chunks": n, "status": s, "note": note or ""} for p, n, s, note in rows]


def list_files(folder_id=None, path=None):
    """[(path, file name)] of every file that was learned successfully (for matching names in chat)."""
    q = "SELECT path FROM files WHERE status='ok'"
    args = ()
    if folder_id:
        q += " AND folder_id=?"
        args = (folder_id,)
    with _db_lock:
        rows = _conn().execute(q, args).fetchall()
    items = [(r[0], os.path.basename(r[0])) for r in rows]
    if path:
        scope = _real(path)
        items = [item for item in items if _within(item[0], scope)]
    return items


def list_folders():
    with _db_lock:
        ids = [r[0] for r in _conn().execute("SELECT id FROM folders ORDER BY added_at").fetchall()]
    return [d for d in (_folder_dict(i) for i in ids) if d]


# ---------------------------------------------------------------- scanning
def scan_folder(folder_id):
    row = _row(folder_id)
    if not row:
        return
    _, root, _name = row
    cfg = load_cfg()
    prog = PROGRESS.setdefault(folder_id, {})
    if not os.path.isdir(root):
        prog.update(state="error", error="Folder not found (moved or drive not connected?)", current=None)
        return
    prog.update(state="indexing", total=0, done=0, current=None, error=None)
    paths = list(_candidates(root, cfg))
    prog["total"] = len(paths)
    result = {"new": 0, "updated": 0, "removed": 0, "errors": 0, "chunks": 0}
    deferred = 0

    for path in paths:
        if STOP.is_set() or folder_id in _cancel:
            return
        prog["done"] += 1
        try:
            st = os.stat(path)
        except OSError:
            continue
        with _db_lock:
            old = _conn().execute(
                "SELECT mtime, size, status FROM files WHERE path=?", (path,)
            ).fetchone()
        if _unchanged_file(old, st):
            continue                                      # unchanged
        if time.time() - st.st_mtime < cfg["min_age_seconds"]:
            deferred += 1                                 # probably still being copied/downloaded
            continue
        prog["current"] = os.path.basename(path)
        status, note, n = "ok", "", 0
        try:
            n = rag.ingest(path, os.path.basename(path), folder_id=folder_id,
                           max_chunks=cfg["max_chunks_per_file"])
        except Exception as e:
            status, note = "error", str(e)[:200]
        else:
            s = getattr(rag, "STATS", {}).get(os.path.abspath(path))
            if s and s["empty"]:
                note = f'{s["empty"]} of {s["units"]} slides/pages had no readable text (pictures only?)'
        if folder_id in _cancel:
            rag.remove(path)
            return
        with _db_lock:
            c = _conn()
            c.execute("INSERT OR REPLACE INTO files VALUES (?,?,?,?,?,?,?,?)",
                      (path, folder_id, st.st_mtime, st.st_size, n, status, note, time.time()))
            c.commit()
        if status == "error":
            result["errors"] += 1
        else:
            result["updated" if old else "new"] += 1
            result["chunks"] += n

    with _db_lock:                                        # forget files deleted from disk
        known = [r[0] for r in _conn().execute("SELECT path FROM files WHERE folder_id=?", (folder_id,)).fetchall()]
    for p in known:
        if not os.path.exists(p):
            try:
                rag.remove(p)
            except Exception as e:
                print(f"[indexer] remove failed for {p}: {e}")
            with _db_lock:
                c = _conn()
                c.execute("DELETE FROM files WHERE path=?", (p,))
                c.commit()
            result["removed"] += 1
    prog.update(state="ready", current=None, last_scan=time.time(), last_result=result, error=None)
    if deferred:                                          # look again once those files have settled
        timer = threading.Timer(cfg["min_age_seconds"] + 2, enqueue, args=(folder_id,))
        timer.daemon = True
        timer.start()


def _unchanged_file(old, stat):
    return bool(
        old
        and old[2] == "ok"
        and old[0] == stat.st_mtime
        and old[1] == stat.st_size
    )


def enqueue(folder_id):
    if not _row(folder_id):                               # folder was removed in the meantime
        return False
    with _q_lock:
        if folder_id in _queued:
            return False
        _queued.add(folder_id)
    PROGRESS.setdefault(folder_id, {}).update(state="queued", error=None)
    _q.put(folder_id)
    return True


def force_rescan(folder_id=None):
    """Re-read every file again, even unchanged ones. Returns how many folders were queued."""
    with _db_lock:
        c = _conn()
        if folder_id:
            c.execute("DELETE FROM files WHERE folder_id=?", (folder_id,))
        else:
            c.execute("DELETE FROM files")
        c.commit()
    return int(enqueue(folder_id)) if folder_id else enqueue_all()


def enqueue_all():
    return sum(1 for f in list_folders() if enqueue(f["id"]))


def _work():
    while not STOP.is_set():
        try:
            fid = _q.get(timeout=1)
        except queue.Empty:
            continue
        with _q_lock:
            _queued.discard(fid)
        try:
            scan_folder(fid)
        except Exception as e:
            PROGRESS.setdefault(fid, {}).update(state="error", error=str(e)[:200], current=None)
            print(f"[indexer] scan of {fid} failed: {e}")


def start_worker():
    """Start the background thread once; seed Downloads on the very first run."""
    global _worker
    if _worker is not None:
        return
    with _db_lock:
        c = _conn()
        seeded = c.execute("SELECT value FROM meta WHERE key='seeded'").fetchone()
        c.execute("INSERT OR REPLACE INTO meta VALUES ('seeded','1')")
        c.commit()
    with _db_lock:
        c = _conn()
        ver = c.execute("SELECT value FROM meta WHERE key='extractor'").fetchone()
        if not ver or ver[0] != EXTRACTOR_VERSION:
            c.execute("DELETE FROM files")               # forget "already learned" so files get re-read
            c.execute("INSERT OR REPLACE INTO meta VALUES ('extractor', ?)", (EXTRACTOR_VERSION,))
            c.commit()
            if ver:
                print("[indexer] file reader improved - re-learning every file once")
    if not seeded:
        dl = os.path.join(os.path.expanduser("~"), "Downloads")
        if os.path.isdir(dl):
            try:
                add_folder(dl, "Downloads")
            except ValueError as e:
                print(f"[indexer] could not add Downloads: {e}")
    _worker = threading.Thread(target=_work, daemon=True, name="indexer")
    _worker.start()
    enqueue_all()
