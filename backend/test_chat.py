"""
Terminal client for the backend (no Flutter needed). Run:  python test_chat.py
Your chat is remembered between runs. Type /help for commands. Ctrl+C to quit.
"""
import json
import os
import time
import uuid

import httpx

BASE = "http://127.0.0.1:8000"
HERE = os.path.dirname(os.path.abspath(__file__))
SESSION_FILE = os.path.join(HERE, ".chat_session")

HELP = """
  CHAT
    just type a message
    /newchat              start a fresh conversation (long-term memory is kept)
    /model auto|main|strong   which model answers normal chat (strong = the 3B model, if running)
    /debug                show / hide the exact prompt the model receives
    /name <new name>      rename the assistant (or just say: your name is Ilm)
  MEMORY (the assistant remembers you between chats)
    my name is ...        it picks up facts like this by itself
    remember that ...     save something;   forget ...   remove something
    what do you know about me
    /memory               list what it remembers (with numbers)
    /remember <text>      save a fact          /forget <number>   delete one
  FILES IT MAKES   (say it in plain words, e.g.)
    make a docx study guide of <file name>
    make flashcards for <file name>      create a word document with all the questions solved from <file name>
    save this as notes.md                write a python file that reverses a string called rev.py
    /outputs              list the files it has made
  LECTURE FOLDERS
    /folders  /browse [path]  /add <path>  /use <number|all>  /remove <number>  /scan  /rescan
    /files [number]       every file learned (0 chunks = nothing readable)
    /peek <file name>     what it read from a file, slide by slide (Q = counted as a question)
"""


def load_session():
    try:
        return open(SESSION_FILE).read().strip() or None
    except OSError:
        return None


def new_session():
    sid = str(uuid.uuid4())
    try:
        open(SESSION_FILE, "w").write(sid)
    except OSError:
        pass
    return sid


sid = load_session() or new_session()
scope = None            # folder id when /use is set
scope_name = "all folders"
folders = []
debug = False
model_pref = None       # None = server default


def get_folders():
    global folders
    folders = httpx.get(f"{BASE}/folders", timeout=10).json()["folders"]
    return folders


def show_folders():
    get_folders()
    if not folders:
        print("  (no folders yet - use /add <path>)")
    for i, f in enumerate(folders, 1):
        extra = f" {f['done']}/{f['total']}" if f["state"] == "indexing" else ""
        mark = "*" if f["id"] == scope else " "
        print(f" {mark}{i}. {f['name']:<22} {f['state']}{extra:<8} files={f['files']} chunks={f['chunks']}  {f['path']}")


def pick(arg):
    get_folders()
    try:
        return folders[int(arg) - 1]
    except (ValueError, IndexError):
        print("  no such folder number - see /folders")
        return None


def wait_until_ready(fid):
    while True:
        f = next((x for x in get_folders() if x["id"] == fid), None)
        if f is None:
            return
        if f["state"] in ("ready", "error"):
            print(f"\r  {f['state']}: {f['files']} files, {f['chunks']} chunks learned" + " " * 30)
            if f["error"]:
                print("  error:", f["error"])
            if f["errors"]:
                print(f"  ({f['errors']} files could not be read)")
            return
        print(f"\r  learning {f['done']}/{f['total']}  {f['current'] or ''}"[:78].ljust(78), end="", flush=True)
        time.sleep(1)


def command(line):
    global scope, scope_name, debug, sid, model_pref
    cmd, _, arg = line.partition(" ")
    arg = arg.strip().strip('"')
    if cmd == "/help":
        print(HELP)
    elif cmd == "/newchat":
        sid = new_session()
        print("  new conversation started (I still remember you)")
    elif cmd == "/model":
        if arg in ("auto", "main", "strong"):
            model_pref = None if arg == "auto" else arg
            print(f"  normal chat model: {arg}")
        else:
            print("  use: /model auto | main | strong")
    elif cmd == "/name":
        if not arg:
            print("  my name is", httpx.get(f"{BASE}/settings/name").json()["name"], "- change it with: /name Ilm")
        else:
            r = httpx.post(f"{BASE}/settings/name", json={"name": arg})
            print("  I'm now", r.json()["name"] if r.status_code == 200 else r.json().get("detail"))
    elif cmd == "/memory":
        facts = httpx.get(f"{BASE}/memory").json()["facts"]
        if not facts:
            print("  I don't remember anything about you yet. Try: my name is ...")
        for f in facts:
            print(f"   {f['id']:>3}. {f['text']}")
    elif cmd == "/remember":
        r = httpx.post(f"{BASE}/memory", json={"text": arg})
        print("  saved" if r.status_code == 200 else "  " + r.json().get("detail", "could not save"))
    elif cmd == "/forget":
        r = httpx.delete(f"{BASE}/memory/{arg}")
        print("  forgotten" if r.status_code == 200 else "  no memory with that number (see /memory)")
    elif cmd == "/outputs":
        d = httpx.get(f"{BASE}/outputs").json()
        print(f"  folder: {d['folder']}")
        for f in d["files"][:30]:
            print(f"   {f['size']:>9} bytes  {f['name']}")
        if not d["files"]:
            print("  (nothing made yet)")
    elif cmd == "/folders":
        show_folders()
    elif cmd == "/browse":
        r = httpx.get(f"{BASE}/browse", params={"path": arg})
        if r.status_code != 200:
            print("  ", r.json().get("detail"))
            return
        d = r.json()
        print(f"  {d['path'] or '(start)'}   [{d['docs']} lecture files directly inside]")
        for x in d["dirs"]:
            print("   ", x["path"])
    elif cmd == "/add":
        r = httpx.post(f"{BASE}/folders", json={"path": arg})
        if r.status_code != 200:
            print("  ", r.json().get("detail"))
            return
        f = r.json()
        print(f"  added '{f['name']}'")
        wait_until_ready(f["id"])
    elif cmd == "/use":
        if arg == "all":
            scope, scope_name = None, "all folders"
        else:
            f = pick(arg)
            if f:
                scope, scope_name = f["id"], f["name"]
        print(f"  chatting about: {scope_name}")
    elif cmd == "/remove":
        f = pick(arg)
        if f:
            httpx.delete(f"{BASE}/folders/{f['id']}")
            if scope == f["id"]:
                scope, scope_name = None, "all folders"
            print(f"  removed '{f['name']}'")
    elif cmd == "/files":
        fid = None
        if arg:
            f = pick(arg)
            if not f:
                return
            fid = f["id"]
        rows = httpx.get(f"{BASE}/files", params={"folder_id": fid}).json()["files"]
        print(f"  {len(rows)} files (fewest chunks first):")
        for r in rows[:40]:
            print(f"   {r['chunks']:>4} chunks  {r['status']:<6} {r['file']}  {r['note']}")
        if len(rows) > 40:
            print(f"   ... and {len(rows) - 40} more")
    elif cmd == "/peek":
        r = httpx.get(f"{BASE}/peek", params={"name": arg})
        if r.status_code != 200:
            print("  ", r.json().get("detail"))
            return
        d = r.json()
        print(f"  {d['file']}: {len(d['slides'])} slides/pages with text")
        for s in d["slides"]:
            print(f"  {'Q' if s['question'] else ' '} [{s['source'].split(', ', 1)[-1]}] {s['text'][:110]}")
    elif cmd == "/debug":
        debug = not debug
        print(f"  debug {'ON: you will see exactly what the model receives' if debug else 'off'}")
    elif cmd == "/rescan":
        print("  ", httpx.post(f"{BASE}/scan", params={"force": "true"}).json(), "- watch progress with /folders")
    elif cmd == "/scan":
        print("  ", httpx.post(f"{BASE}/scan").json())
    else:
        print("  unknown command, try /help")


def ask(text):
    body = {"session_id": sid, "text": text, "folder_id": scope, "debug": debug, "model": model_pref}
    with httpx.stream("POST", f"{BASE}/chat", json=body, timeout=None) as r:
        print("Bot: ", end="", flush=True)
        for line in r.iter_lines():
            if not line.startswith("data: "):
                continue
            d = json.loads(line[6:])
            if "token" in d:
                print(d["token"], end="", flush=True)
            if d.get("error"):
                print("\n[error]", d["error"])
            if d.get("done") and "stats" in d:
                s = d["stats"]
                if s["tokens"]:
                    print(f"\n   {s['ttft']}s to first token | {s['tps']} tok/s | {s['ram_mb']} MB")
                else:
                    print()
                if d.get("focus"):
                    model = "" if d.get("solver") is None else f"  [{'stronger model' if d['solver'] else 'main model'}]"
                    print(f"   talking about: {d['focus']}  (mode: {d.get('mode')}){model}")
                for m in d.get("matches", []):
                    print(f"   from: {m['source']}  (distance {m['dist']})")
                if d.get("prompt"):
                    print("   ---------- what the model received ----------")
                    print("\n".join("   " + ln for ln in d["prompt"][:3000].splitlines()))
                    print("   ----------------------------------------------")


def main():
    try:
        print(httpx.get(f"{BASE}/health").json())
    except Exception:
        print("Cannot reach the backend on port 8000. Start it first (uvicorn main:app ...).")
        return
    print("Type /help for commands. Ctrl+C to quit.")
    show_folders()
    while True:
        try:
            text = input(f"\n[{scope_name}] You: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return
        if not text:
            continue
        try:
            command(text) if text.startswith("/") else ask(text)
        except httpx.HTTPError as e:
            print(f"\n[connection problem] {e}")


if __name__ == "__main__":
    main()
