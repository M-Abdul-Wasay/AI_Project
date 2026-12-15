"""
Ilm - one file to run everything.

    py ilm.py --setup     first time only: makes .venv and installs the backend packages
    py ilm.py             starts the AI model(s) + backend + chat widget, opens your browser

What it starts:
    llama-server  :8080   main model     (models/gguf/persona-q4_k_m.gguf, or the only .gguf you have)
    llama-server  :8081   stronger model (models/gguf/*Instruct*.gguf, optional - used for slides & solving)
    backend       :8000   FastAPI + the chat widget at http://127.0.0.1:8000
Ctrl+C stops all of it. Model logs go to logs/.

Options:
    --no-browser        don't open the browser
    --no-llm            don't start model servers (use ones you started yourself)
    --host 0.0.0.0      let other devices on your Wi-Fi reach it (default: this laptop only)
    --port 8000         backend port
    --threads 6         CPU threads per model
    --ctx 8192          context size per model (more = longer slides fit, but more RAM)
    --parent-pid N      stop everything when process N exits (used by the desktop app)
Env overrides: ILM_MAIN_MODEL, ILM_SOLVER_MODEL (paths to .gguf files), AUTO_INDEX=0, CHAT_MODEL=main
"""
import argparse
import atexit
import glob
import os
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser

ROOT = os.path.dirname(os.path.abspath(__file__))
BACKEND = os.path.join(ROOT, "backend")
VENV = os.path.join(ROOT, ".venv")
VENV_PY = os.path.join(VENV, "Scripts", "python.exe") if os.name == "nt" else os.path.join(VENV, "bin", "python")
LOGS = os.path.join(ROOT, "logs")
REQS = os.path.join(ROOT, "requirements-backend.txt")
CHILDREN = []


def say(msg):
    print(f"[ilm] {msg}", flush=True)


# ---------------------------------------------------------------- python environment
def _has_core_packages():
    try:
        import fastapi, uvicorn, httpx, psutil  # noqa: F401
        return True
    except ImportError:
        return False


def _py_version(exe):
    try:
        out = subprocess.run([exe, "-c", "import sys; print('%d.%d' % sys.version_info[:2])"],
                             capture_output=True, text=True, timeout=30).stdout.strip()
        return tuple(int(x) for x in out.split("."))
    except Exception:
        return (0, 0)


def _best_python():
    """Newest installed Python 3.10-3.13 (via the Windows `py` launcher), else the one running this file."""
    if (3, 10) <= sys.version_info[:2] <= (3, 13):
        return sys.executable
    if os.name != "nt":                      # Linux/macOS: torch/chromadb lag behind the newest Python
        for v in ("3.12", "3.11", "3.13", "3.10"):
            exe = shutil.which(f"python{v}")
            if exe:
                return exe
    if sys.version_info[:2] >= (3, 10):
        return sys.executable
    for v in ("3.12", "3.11", "3.13", "3.10"):
        try:
            exe = subprocess.run(["py", f"-{v}", "-c", "import sys; print(sys.executable)"],
                                 capture_output=True, text=True, timeout=30).stdout.strip()
            if exe and os.path.exists(exe):
                return exe
        except Exception:
            pass
    say(f"WARNING: only Python {sys.version_info[0]}.{sys.version_info[1]} found. It is end-of-life and new package "
        "versions are dropping it. Install Python 3.12 from python.org (tick 'Add to PATH'), delete the .venv "
        "folder and run  py ilm.py --setup  again. Trying with this Python anyway...")
    return sys.executable


def _pip(*args, attempts=3):
    """pip with long timeouts + retries: big downloads (torch) often get cut off on flaky Wi-Fi."""
    cmd = [VENV_PY, "-m", "pip", "install", "--retries", "10", "--timeout", "60", *args]
    for n in range(1, attempts + 1):
        if subprocess.call(cmd) == 0:
            return True
        if n < attempts:
            say(f"download failed (network?) - retrying ({n + 1}/{attempts}) ...")
            time.sleep(5)
    return False


def setup():
    base = _best_python()
    if os.path.exists(VENV_PY) and _py_version(VENV_PY) < (3, 10) <= _py_version(base):
        say("old .venv uses Python < 3.10 - rebuilding it with the newer Python ...")
        shutil.rmtree(VENV, ignore_errors=True)
    if not os.path.exists(VENV_PY):
        say(f"creating .venv with Python {'.'.join(map(str, _py_version(base)))} ...")
        subprocess.check_call([base, "-m", "venv", VENV])
    say("installing packages (first time can take 5-10 minutes: the slide search model needs torch) ...")
    _pip("--upgrade", "pip")
    if sys.platform.startswith("linux"):     # default Linux torch bundles CUDA (GBs); Ilm only needs the CPU build
        _pip("torch", "--index-url", "https://download.pytorch.org/whl/cpu")
    if not _pip("-r", REQS):
        say("setup could not finish - this is almost always the internet connection dropping. "
            "Just run  py ilm.py --setup  again: it continues where it stopped.")
        sys.exit(1)
    say("setup done. Now run:  py ilm.py")


def ensure_env():
    """Use .venv automatically, so `py ilm.py` works from any terminal."""
    if os.path.exists(VENV_PY) and os.path.abspath(sys.executable).lower() != os.path.abspath(VENV_PY).lower():
        sys.exit(subprocess.call([VENV_PY, os.path.abspath(__file__)] + sys.argv[1:]))
    if _has_core_packages():
        return
    say("backend packages are missing. Run this once:   py ilm.py --setup")
    sys.exit(1)


# ---------------------------------------------------------------- model servers
def _alive(url):
    try:
        with urllib.request.urlopen(url + "/health", timeout=2) as r:
            return r.status == 200
    except Exception:
        return False


def _llama_exe():
    exe = os.path.join(ROOT, "tools", "llama-bin", "llama-server.exe" if os.name == "nt" else "llama-server")
    return exe if os.path.exists(exe) else shutil.which("llama-server")


def find_models():
    """(main, solver) .gguf paths. Either may be None; if only one exists it does both jobs."""
    found = sorted(glob.glob(os.path.join(ROOT, "models", "**", "*.gguf"), recursive=True))
    main = os.environ.get("ILM_MAIN_MODEL") or next(
        (f for f in found if os.path.basename(f).lower() == "persona-q4_k_m.gguf"),
        None,
    ) or next((f for f in found if "persona" in os.path.basename(f).lower()), None)
    solver = os.environ.get("ILM_SOLVER_MODEL") or next(
        (f for f in found if f != main and any(w in os.path.basename(f).lower() for w in ("instruct", "qwen", "llama", "phi"))),
        None)
    if not main and not solver and found:
        main = found[0]
    return main, solver


def start_llama(model, port, threads, ctx):
    url = f"http://127.0.0.1:{port}"
    if _alive(url):
        say(f"model already running on :{port} - reusing it")
        return url
    exe = _llama_exe()
    if not exe:
        say("llama-server not found (expected tools/llama-bin/llama-server.exe)")
        return None
    os.makedirs(LOGS, exist_ok=True)
    log = open(os.path.join(LOGS, f"model-{port}.log"), "w", encoding="utf-8", errors="ignore")
    cmd = [exe, "-m", model, "-ngl", "0", "-t", str(threads), "-c", str(ctx),
           "--host", "127.0.0.1", "--port", str(port)]
    flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    CHILDREN.append(subprocess.Popen(cmd, stdout=log, stderr=subprocess.STDOUT, creationflags=flags))
    say(f"loading {os.path.basename(model)} on :{port} ...")
    return url


def wait_for(urls, timeout=180):
    start = time.time()
    pending = [u for u in urls if u]
    while pending and time.time() - start < timeout:
        for u in list(pending):
            if _alive(u):
                say(f"model ready: {u}  ({time.time() - start:.0f}s)")
                pending.remove(u)
        if any(p.poll() is not None for p in CHILDREN):
            say("a model server crashed - see the logs/ folder")
            break
        time.sleep(1)
    for u in pending:
        say(f"model at {u} is not ready yet; the backend will keep checking")


def remember_home():
    """Write this folder to ~/.ilm/home so the desktop app can find and start Ilm."""
    try:
        d = os.path.join(os.path.expanduser("~"), ".ilm")
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, "home"), "w", encoding="utf-8") as f:
            f.write(ROOT)
    except OSError:
        pass


def watch_parent(pid):
    """The desktop app started us: shut down (models included) once it is closed."""
    import psutil

    def loop():
        while psutil.pid_exists(pid):
            time.sleep(2)
        say("desktop app closed - stopping")
        stop_children()
        os._exit(0)
    threading.Thread(target=loop, daemon=True).start()


def stop_children():
    for p in CHILDREN:
        if p.poll() is None:
            p.terminate()
    for p in CHILDREN:
        try:
            p.wait(timeout=5)
        except Exception:
            p.kill()


# ---------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser(description="Run Ilm (models + backend + chat widget).")
    ap.add_argument("--setup", action="store_true", help="create .venv and install packages")
    ap.add_argument("--no-browser", action="store_true")
    ap.add_argument("--no-llm", action="store_true", help="don't start model servers")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--threads", type=int, default=max(2, min(6, (os.cpu_count() or 4) - 2)))
    ap.add_argument("--ctx", type=int, default=8192)
    ap.add_argument("--parent-pid", type=int, help="exit when this process exits (desktop app)")
    args = ap.parse_args()

    remember_home()
    if args.setup:
        setup()
        return
    ensure_env()
    if args.parent_pid:
        watch_parent(args.parent_pid)

    atexit.register(stop_children)
    if not args.no_llm:
        main_model, solver_model = find_models()
        if not main_model and not solver_model:
            say("no .gguf model found in models/ - the widget will open but cannot answer yet")
        else:
            main_url = start_llama(main_model or solver_model, 8080, args.threads, args.ctx)
            solver_url = start_llama(solver_model, 8081, args.threads, args.ctx) if (main_model and solver_model) else None
            os.environ["LLAMA_URL"] = main_url or "http://127.0.0.1:8080"
            os.environ["SOLVER_URL"] = solver_url or os.environ["LLAMA_URL"]   # one model -> it does both jobs
            wait_for([main_url, solver_url])

    os.chdir(BACKEND)
    sys.path.insert(0, BACKEND)
    import uvicorn

    shown = "127.0.0.1" if args.host in ("0.0.0.0", "::") else args.host
    url = f"http://{shown}:{args.port}"
    say(f"Ilm is running at {url}   (Ctrl+C to stop)")
    if not args.no_browser:
        threading.Timer(2.5, lambda: webbrowser.open(url)).start()
    try:
        uvicorn.run("main:app", host=args.host, port=args.port, log_level="warning")
    finally:
        stop_children()


if __name__ == "__main__":
    main()
