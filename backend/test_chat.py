"""
Terminal client for the backend (no Flutter needed). Run:  python test_chat.py

Commands:
  /folders            list your lecture folders and their status
  /browse [path]      list sub-folders (no path = starting points)
  /add <path>         open a lecture folder (it is learned in the background)
  /use <number|all>   chat about ONE folder, or about everything
  /remove <number>    forget a folder
  /files [number]     every file learned (0 chunks = nothing readable), optionally for one folder
  /peek <file name>   show what the assistant read from a file, slide by slide (Q = counted as a question)
  /debug              show / hide the exact notes the model receives
  /scan               re-check all folders now
  /rescan             re-read EVERY file again from scratch (slow, use if answers look wrong)
  /help               show this list
Anything else is sent to the assistant.
"""
import json
import sys
import time
import uuid

import httpx

BASE = "http://127.0.0.1:8000"
sid = str(uuid.uuid4())
scope = None            # folder id when /use is set
scope_name = "all folders"
folders = []
debug = False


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
    global scope, scope_name
    cmd, _, arg = line.partition(" ")
    arg = arg.strip().strip('"')
    if cmd == "/help":
        print(__doc__)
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
        global debug
        debug = not debug
        print(f"  debug {'ON: you will see exactly what the model receives' if debug else 'off'}")
    elif cmd == "/rescan":
        print("  ", httpx.post(f"{BASE}/scan", params={"force": "true"}).json(), "- watch progress with /folders")
    elif cmd == "/scan":
        print("  ", httpx.post(f"{BASE}/scan").json())
    else:
        print("  unknown command, try /help")


def ask(text):
    body = {"session_id": sid, "text": text, "folder_id": scope, "debug": debug}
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
                print(f"\n   {s['ttft']}s to first token | {s['tps']} tok/s | {s['ram_mb']} MB")
                if d.get("focus"):
                    model = "" if d.get("solver") is None else f"  [{'stronger model' if d['solver'] else 'main model'}]"
                    print(f"   talking about: {d['focus']}  (mode: {d.get('mode')}){model}")
                for m in d.get("matches", []):
                    print(f"   from: {m['source']}  (distance {m['dist']})")
                if d.get("prompt"):
                    print("   ---------- what the model received ----------")
                    print("\n".join("   " + ln for ln in d["prompt"][:2500].splitlines()))
                    print("   ----------------------------------------------")


print(httpx.get(f"{BASE}/health").json())
print("Type /help for commands. Ctrl+C to quit.")
show_folders()
while True:
    text = input(f"\n[{scope_name}] You: ").strip()
    if not text:
        continue
    command(text) if text.startswith("/") else ask(text)
