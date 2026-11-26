"""Conversation memory: last N turns per session, stored in SQLite (survives restarts)."""
import os
import sqlite3
import threading
import time

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "memory.db")
db = sqlite3.connect(DB_PATH, check_same_thread=False)
db.execute("CREATE TABLE IF NOT EXISTS turns(sid TEXT, role TEXT, content TEXT)")
db.commit()


def get_context(sid: str, n_turns: int = 6):
    """Last n_turns user+assistant pairs, oldest first. Kept small: context = latency."""
    rows = db.execute(
        "SELECT role, content FROM turns WHERE sid=? ORDER BY rowid DESC LIMIT ?",
        (sid, n_turns * 2),
    ).fetchall()
    return [{"role": r, "content": c} for r, c in reversed(rows)]


def save_turn(sid: str, user: str, bot: str):
    db.executemany(
        "INSERT INTO turns VALUES (?,?,?)",
        [(sid, "user", user), (sid, "assistant", bot)],
    )
    db.commit()


def reset(sid: str):
    db.execute("DELETE FROM turns WHERE sid=?", (sid,))
    db.commit()


# ---------------------------------------------------------------- long-term facts about the user
_lock = threading.Lock()
KEYED = {"Name", "Semester", "Studies", "Lives in"}      # one value each: a new one replaces the old one
MAX_FACTS = 60

db.execute("CREATE TABLE IF NOT EXISTS facts(id INTEGER PRIMARY KEY AUTOINCREMENT, user_id TEXT, text TEXT, created REAL)")
db.commit()


def add_fact(user_id: str, text: str) -> bool:
    """Returns False if it was already known."""
    text = " ".join(text.split())[:200]
    if not text:
        return False
    key = text.split(":", 1)[0] if ":" in text else None
    with _lock:
        if key in KEYED:
            old = db.execute("SELECT text FROM facts WHERE user_id=? AND text LIKE ?", (user_id, key + ":%")).fetchone()
            if old and old[0].lower() == text.lower():
                return False
            db.execute("DELETE FROM facts WHERE user_id=? AND text LIKE ?", (user_id, key + ":%"))
        elif db.execute("SELECT 1 FROM facts WHERE user_id=? AND lower(text)=lower(?)", (user_id, text)).fetchone():
            return False
        db.execute("INSERT INTO facts(user_id, text, created) VALUES (?,?,?)", (user_id, text, time.time()))
        db.execute(
            "DELETE FROM facts WHERE user_id=? AND id NOT IN (SELECT id FROM facts WHERE user_id=? ORDER BY id DESC LIMIT ?)",
            (user_id, user_id, MAX_FACTS),
        )
        db.commit()
    return True


def list_facts(user_id: str):
    rows = db.execute("SELECT id, text FROM facts WHERE user_id=? ORDER BY id", (user_id,)).fetchall()
    return [{"id": i, "text": t} for i, t in rows]


def delete_facts(user_id: str, fragment: str) -> int:
    """Forget every fact that contains this text."""
    with _lock:
        cur = db.execute("DELETE FROM facts WHERE user_id=? AND lower(text) LIKE ?", (user_id, f"%{fragment.lower()}%"))
        db.commit()
        return cur.rowcount


def delete_fact_id(user_id: str, fact_id: int) -> bool:
    with _lock:
        cur = db.execute("DELETE FROM facts WHERE user_id=? AND id=?", (user_id, fact_id))
        db.commit()
        return cur.rowcount > 0


def clear_facts(user_id: str) -> int:
    with _lock:
        cur = db.execute("DELETE FROM facts WHERE user_id=?", (user_id,))
        db.commit()
        return cur.rowcount
