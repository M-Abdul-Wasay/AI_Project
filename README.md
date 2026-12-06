# Ilm - offline study assistant

Ilm reads your lecture slides (PPTX / PDF / DOCX) and explains them, solves practice questions and makes notes,
running fully offline on a laptop CPU.

## Run it

```powershell
py ilm.py --setup     # first time only: creates .venv and installs packages
py ilm.py             # starts the model(s) + backend + chat widget, opens http://127.0.0.1:8000
```

Put the models in `models/gguf/`:
- `persona-q4_k_m.gguf` - main chat model (port 8080)
- `Qwen2.5-3B-Instruct-Q4_K_M.gguf` (any `*Instruct*.gguf`) - stronger model for slides and solving (port 8081, optional)

If you only have one model, it does both jobs. `py ilm.py --help` lists the options. Model logs go to `logs/`.

## How the pieces fit

| Folder | What it is |
|---|---|
| `Extension/` | Chrome extension: downloads course files from LMS into `Downloads/NUST Moodle` |
| `backend/` | FastAPI server: learns the files in Downloads (and any folder you add), answers questions |
| `frontend/` | The chat widget: a floating Ilm logo that opens a chat panel (`ilm-widget.js`). Replace `ilm-logo.svg` with the real logo |
| `desktop/` | React + Tauri desktop frontend (uses the same backend API) |
| `app/` | Legacy Flutter frontend |
| `ilm.py` | The one file that starts everything |

Embed the widget on any page with `<script src="http://127.0.0.1:8000/ui/ilm-widget.js"></script>`.

## Run the React + Tauri desktop frontend

In the first terminal, start the backend:

```powershell
py ilm.py --no-browser
```

In a second terminal, start the desktop frontend:

```powershell
cd desktop
npm install
npm run tauri dev
```

The desktop app requires the Rust MSVC toolchain and WebView2 on Windows. The browser widget remains available separately.
The Files picker can browse nested course folders (for example, Moodle → subject → week) and scope chat to the selected folder.

## Things to ask

- "what's in the joint distributions slides?" - outline of the file
- "explain slide 7" - exactly that slide (and the one after it)
- "explain everything in lecture 5" - slide-by-slide walkthrough
- "solve the practice questions" - step-by-step solutions
- "make notes from lecture 5 as docx" - saves a file you can download from the chat
