"""Conversation memory: last N turns per session, stored in SQLite (survives restarts)."""
import os
import sqlite3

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
