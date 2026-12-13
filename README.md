# Ilm - offline study assistant

Ilm reads your lecture slides (PPTX / PDF / DOCX) and explains them, solves practice questions and makes notes,
running fully offline on a laptop CPU.

## Run it

**Windows**

```powershell
py ilm.py --setup     # first time only: creates .venv and installs packages
py ilm.py             # starts the model(s) + backend + chat widget, opens http://127.0.0.1:8000
```

**Linux / macOS**

```bash
python3 ilm.py --setup    # picks Python 3.10-3.13 if installed; on Linux installs the small CPU-only torch
python3 ilm.py
```

Faster alternative with [uv](https://docs.astral.sh/uv/):

```bash
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python torch --index-url https://download.pytorch.org/whl/cpu
uv pip install --python .venv/bin/python -r requirements-backend.txt
.venv/bin/python ilm.py
```

Put the models in `models/gguf/`:
- `persona-q4_k_m.gguf` - main chat model (port 8080)
- `Qwen2.5-3B-Instruct-Q4_K_M.gguf` (any `*Instruct*.gguf`) - stronger model for slides and solving (port 8081, optional)

If you only have one model, it does both jobs. `llama-server` is looked up in `tools/llama-bin/` and then on your `PATH`.
The llama.cpp binaries are not in the repo: download a CPU build from the
[llama.cpp releases](https://github.com/ggml-org/llama.cpp/releases) (Windows: `llama-*-bin-win-cpu-x64.zip`)
and unzip it into `tools/llama-bin/`, or install `llama.cpp` with your package manager.

Which folders Ilm may read is set by `allowed_roots` in `backend/library_settings.json`
(default: Downloads, Documents, Desktop; the file is created on first run). The API only answers
Ilm's own frontends (localhost pages and the Tauri app); to embed the widget on another site, set
`ILM_ALLOWED_ORIGINS=https://that.site`.
No model yet? `ilm.py --no-llm` still starts the backend: file indexing, search and slide previews work, chat replies need a model.
`ilm.py --help` lists the options. Model logs go to `logs/`.

## How the pieces fit

| Folder | What it is |
|---|---|
| `Extension/` | Chrome extension: downloads course files from LMS into `Downloads/NUST Moodle` |
| `backend/` | FastAPI server: learns the files in Downloads (and any folder you add), answers questions |
| `frontend/` | The chat widget: a floating Ilm logo that opens a chat panel (`ilm-widget.js`). Replace `ilm-logo.svg` with the real logo |
| `desktop/` | React + Tauri desktop frontend (uses the same backend API) |
| `app/` | Legacy Flutter frontend |
| `ilm.py` | The one file that starts everything |
| `benchmarks/`, `data/`, `training/` | Retrieval/latency benchmarks, persona dataset and fine-tuning scripts |

Embed the widget on any page with `<script src="http://127.0.0.1:8000/ui/ilm-widget.js"></script>`.

## Windows desktop app

GitHub builds a Windows installer on every push that changes `desktop/`:
open the repo's **Actions** tab → **Windows desktop app** → the latest run → download **Ilm-Windows-installer**,
unzip it and run `Ilm_1.0.0_x64-setup.exe`.

Before the first launch, set up Ilm once on that PC (this also tells the app where Ilm lives):

```powershell
py ilm.py --setup
```

and put a `.gguf` model in `models\gguf\` and `llama-server.exe` in `tools\llama-bin\` (see above).
When the app opens it starts the backend and model by itself (log: `logs\desktop-backend.log`) and
stops them when you quit it. If Ilm is already running, it just connects. To point it at another
folder, set the `ILM_HOME` environment variable.

## Run the React + Tauri desktop frontend

In the first terminal, start the backend:

```bash
py ilm.py --no-browser        # Linux/macOS: python3 ilm.py --no-browser
```

In a second terminal, start the desktop frontend:

```bash
cd desktop
npm install                   # or: pnpm install
npm run tauri dev
```

Just want to look at the UI? `npm run dev` serves it at http://127.0.0.1:1420 in a normal browser (no Tauri/Rust needed).

The desktop app needs Rust. On Windows also the MSVC toolchain and WebView2; on Linux the
[Tauri system packages](https://v2.tauri.app/start/prerequisites/) (webkit2gtk etc.). The browser widget remains available separately.
The Files picker can browse nested course folders (for example, Moodle → subject → week) and scope chat to the selected folder.

## Slide previews

Every answer that uses your lecture files shows the slides it used as **thumbnail cards** under the reply.
Citations in the text such as `[Slide 7]` or `[Slide 7 of Lecture 5.pptx]` are clickable too, and after a
"explain the whole lecture" walkthrough a **Preview** button opens the deck.

The preview window has previous/next buttons (or ← / →), a filmstrip of every slide, and Esc to close.

How slides become pictures (`backend/slide_images.py`, cached in `backend/cache/slides/`):

| File | Rendered with |
|---|---|
| `.pdf` | pypdfium2, always exact |
| `.pptx` | Microsoft PowerPoint (Windows) → else LibreOffice (`soffice`) → else Ilm's built-in drawer |

The built-in drawer needs nothing extra: it draws titles, bullets, pictures, filled shapes, tables and SmartArt
from the `.pptx` itself, so previews work on any laptop. It is close, not pixel-perfect (no theme colours,
charts or EMF pictures); the preview says so and suggests installing LibreOffice for exact slides
(`sudo pacman -S libreoffice-fresh`, `sudo apt install libreoffice-impress`, or libreoffice.org on Windows/macOS).

Backend endpoints: `GET /slide/{file_id}/{n}/info` (text, title, slide count, `image`, `exact`) and `GET /slide/{file_id}/{n}.png`.

## Things to ask

- "what's in the joint distributions slides?" - outline of the file
- "explain slide 7" - exactly that slide (and the one after it)
- "explain everything in lecture 5" - slide-by-slide walkthrough
- "solve the practice questions" - step-by-step solutions
- "make notes from lecture 5 as docx" - saves a file you can download from the chat

## Tests

```bash
cd backend
../.venv/bin/python test_indexer.py      # Windows: ..\.venv\Scripts\python test_indexer.py
../.venv/bin/python test_quiz_logic.py
../.venv/bin/python test_chat.py         # end-to-end: needs the backend and a model running
```
