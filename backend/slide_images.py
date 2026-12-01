"""
Pictures of slides/pages, so a citation like [Slide 14] can open the real slide.

    render(path, num) -> path of a PNG, or None if this file type / this PC can't render it

  .pdf   rendered directly (pypdfium2)
  .pptx  exported by Microsoft PowerPoint (hidden, read-only); if PowerPoint is not installed,
         LibreOffice converts it to PDF first. A whole deck is exported once, then cached.
Images are cached in backend/cache/slides/<file+modified-time>/<n>.png.
"""
import glob
import hashlib
import os
import shutil
import subprocess
import tempfile
import threading

BASE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(BASE, "cache", "slides")
WIDTH = 1280
_locks = {}
_locks_guard = threading.Lock()
_failed = {}          # cache key -> reason (don't retry a broken export on every click)

# Export every slide of a deck with PowerPoint. Paths come in through env vars (no quoting problems).
# Only quits PowerPoint if it was not already open with other presentations.
_PS_EXPORT = r"""
$ErrorActionPreference = 'Stop'
$pp = New-Object -ComObject PowerPoint.Application
$wasOpen = $pp.Presentations.Count
$pres = $pp.Presentations.Open($env:ILM_SRC, $true, $false, $false)
try {
  $w = [int]$env:ILM_W
  $h = [int]([double]$w * $pres.PageSetup.SlideHeight / $pres.PageSetup.SlideWidth)
  foreach ($s in $pres.Slides) { $s.Export((Join-Path $env:ILM_OUT ("" + $s.SlideIndex + ".png")), "PNG", $w, $h) }
} finally {
  $pres.Close()
  if ($wasOpen -eq 0 -and $pp.Presentations.Count -eq 0) { $pp.Quit() }
}
"""


def _key(path):
    st = os.stat(path)
    raw = f"{os.path.normcase(os.path.abspath(path))}|{st.st_mtime}|{st.st_size}"
    return hashlib.md5(raw.encode()).hexdigest()[:16]


def _lock_for(key):
    with _locks_guard:
        return _locks.setdefault(key, threading.Lock())


def _pdf_page(pdf_path, num, out_png):
    import pypdfium2 as pdfium

    pdf = pdfium.PdfDocument(pdf_path)
    try:
        if not 1 <= num <= len(pdf):
            return False
        page = pdf[num - 1]
        scale = WIDTH / page.get_width()
        page.render(scale=scale).to_pil().save(out_png, optimize=True)
        return True
    finally:
        pdf.close()


def _export_powerpoint(path, out_dir):
    if os.name != "nt":
        return False
    env = dict(os.environ, ILM_SRC=os.path.abspath(path), ILM_OUT=out_dir, ILM_W=str(WIDTH))
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", _PS_EXPORT],
                           env=env, capture_output=True, text=True, timeout=180,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except Exception as e:
        print(f"[slides] PowerPoint export failed: {e}")
        return False
    if r.returncode != 0:
        print(f"[slides] PowerPoint export failed: {(r.stderr or r.stdout).strip()[:300]}")
    return bool(glob.glob(os.path.join(out_dir, "*.png")))


def _soffice():
    for c in (shutil.which("soffice"), r"C:\Program Files\LibreOffice\program\soffice.exe",
              r"C:\Program Files (x86)\LibreOffice\program\soffice.exe"):
        if c and os.path.exists(c):
            return c
    return None


def _export_libreoffice(path, out_dir):
    exe = _soffice()
    if not exe:
        return None
    tmp = tempfile.mkdtemp(prefix="ilm-lo-")
    try:
        subprocess.run([exe, "--headless", "--convert-to", "pdf", "--outdir", tmp, path],
                       capture_output=True, timeout=240)
        pdfs = glob.glob(os.path.join(tmp, "*.pdf"))
        if not pdfs:
            return None
        dst = os.path.join(out_dir, "deck.pdf")
        shutil.move(pdfs[0], dst)
        return dst
    except Exception as e:
        print(f"[slides] LibreOffice export failed: {e}")
        return None
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def render(path, num):
    """PNG path for slide/page `num` (1-based) of `path`, rendering it if needed. None if impossible."""
    low = path.lower()
    if not low.endswith((".pptx", ".pdf")) or not os.path.isfile(path):
        return None
    key = _key(path)
    out_dir = os.path.join(CACHE, key)
    png = os.path.join(out_dir, f"{num}.png")
    if os.path.exists(png):
        return png
    if key in _failed:
        return None
    with _lock_for(key):
        if os.path.exists(png):
            return png
        os.makedirs(out_dir, exist_ok=True)
        if low.endswith(".pdf"):
            return png if _pdf_page(path, num, png) else None
        # .pptx: export the whole deck once
        if not glob.glob(os.path.join(out_dir, "*.png")):
            ok = _export_powerpoint(path, out_dir)
            if not ok:
                deck_pdf = os.path.join(out_dir, "deck.pdf")
                if not os.path.exists(deck_pdf):
                    deck_pdf = _export_libreoffice(path, out_dir)
                if deck_pdf:
                    return png if _pdf_page(deck_pdf, num, png) else None
                _failed[key] = "no PowerPoint or LibreOffice"
                return None
        if not os.path.exists(png) and os.path.exists(os.path.join(out_dir, "deck.pdf")):
            return png if _pdf_page(os.path.join(out_dir, "deck.pdf"), num, png) else None
        return png if os.path.exists(png) else None


def can_render():
    """For the UI: can this PC turn .pptx into pictures?"""
    if os.name == "nt":
        try:
            import winreg

            winreg.CloseKey(winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, "PowerPoint.Application"))
            return True
        except OSError:
            pass
    return _soffice() is not None
