"""
Pictures of slides/pages, so a citation like [Slide 14] can open the real slide.

    render(path, num) -> path of a PNG, or None if this file type / this PC can't render it

  .pdf   rendered directly (pypdfium2)
  .pptx  exported by Microsoft PowerPoint (hidden, read-only); if PowerPoint is not installed,
         LibreOffice converts it to PDF first. A whole deck is exported once, then cached.
         With neither installed (e.g. a plain Linux laptop) the slide is drawn from its shapes
         with python-pptx + Pillow: text, pictures, filled boxes and tables. Not pixel-perfect,
         but always available.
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
    if not low.endswith((".pptx", ".pdf")) or not os.path.isfile(path) or num < 1:
        return None
    key = _key(path)
    out_dir = os.path.join(CACHE, key)
    png = os.path.join(out_dir, f"{num}.png")
    if os.path.exists(png):
        return png
    with _lock_for(key):
        if os.path.exists(png):
            return png
        os.makedirs(out_dir, exist_ok=True)
        if low.endswith(".pdf"):
            return png if _pdf_page(path, num, png) else None
        # .pptx: export the whole deck once with PowerPoint / LibreOffice, if this PC has one
        deck_pdf = os.path.join(out_dir, "deck.pdf")
        if key not in _failed and not glob.glob(os.path.join(out_dir, "*.png")) and not os.path.exists(deck_pdf):
            if not _export_powerpoint(path, out_dir) and not _export_libreoffice(path, out_dir):
                _failed[key] = "no PowerPoint or LibreOffice"
        if os.path.exists(png):
            return png
        if os.path.exists(deck_pdf):
            return png if _pdf_page(deck_pdf, num, png) else None
        try:                                   # no office app: draw it ourselves
            return png if _draw_pptx(path, num, png) else None
        except Exception as e:
            print(f"[slides] could not draw slide {num} of {os.path.basename(path)}: {e}")
            return None


def can_render():
    """For the UI: can this PC turn .pptx into pictures? (Always: the built-in drawer is the fallback.)"""
    return True


def exact_render():
    """True when PowerPoint or LibreOffice is available, so .pptx pictures match the real slides."""
    if os.name == "nt":
        try:
            import winreg

            winreg.CloseKey(winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, "PowerPoint.Application"))
            return True
        except OSError:
            pass
    return _soffice() is not None


# ---------------------------------------------------------------- SmartArt text (used by the indexer too)
_NS_A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
_NS_DGM = "{http://schemas.openxmlformats.org/drawingml/2006/diagram}"
_NS_R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"


def smartart_texts(shape):
    """The text items of a SmartArt diagram, in order ([] for anything else)."""
    try:
        el = shape._element
        rel = el.find(f".//{_NS_DGM}relIds")
        if rel is None:
            return []
        from lxml import etree

        data = etree.fromstring(shape.part.related_part(rel.get(f"{_NS_R}dm")).blob)
        items = []
        for pt in data.iter(f"{_NS_DGM}pt"):
            if pt.get("type") not in (None, "node"):
                continue
            text = " ".join("".join(t.text or "" for t in p.iter(f"{_NS_A}t")).strip()
                            for p in pt.iter(f"{_NS_A}p")).strip()
            if text:
                items.append(text)
        return items
    except Exception:
        return []


# ---------------------------------------------------------------- built-in .pptx drawer
_FONT_FILES = {
    False: ["DejaVuSans.ttf", "LiberationSans-Regular.ttf", "NotoSans-Regular.ttf", "arial.ttf", "segoeui.ttf"],
    True: ["DejaVuSans-Bold.ttf", "LiberationSans-Bold.ttf", "NotoSans-Bold.ttf", "arialbd.ttf", "segoeuib.ttf"],
}
_FONT_DIRS = ["/usr/share/fonts", "/usr/local/share/fonts", os.path.expanduser("~/.local/share/fonts"),
              os.path.expanduser("~/.fonts"), r"C:\Windows\Fonts", "/System/Library/Fonts", "/Library/Fonts"]
_font_paths = {}
_font_cache = {}


def _font_path(bold):
    if bold not in _font_paths:
        found = None
        for name in _FONT_FILES[bold]:
            for d in _FONT_DIRS:
                hits = glob.glob(os.path.join(d, "**", name), recursive=True) if os.path.isdir(d) else []
                if hits:
                    found = hits[0]
                    break
            if found:
                break
        _font_paths[bold] = found
    return _font_paths[bold]


def _font(px, bold=False):
    from PIL import ImageFont

    px = max(8, int(px))
    k = (px, bold)
    if k not in _font_cache:
        fp = _font_path(bold) or _font_path(False)
        try:
            _font_cache[k] = ImageFont.truetype(fp, px) if fp else ImageFont.load_default(px)
        except Exception:
            _font_cache[k] = ImageFont.load_default()
    return _font_cache[k]


def _rgb(color_format):
    """RGB tuple of a python-pptx ColorFormat, or None for theme/unknown colours."""
    try:
        if color_format is not None and color_format.type is not None and color_format.rgb is not None:
            r = color_format.rgb
            return (r[0], r[1], r[2])
    except Exception:
        pass
    return None


def _solid_fill(fill):
    try:
        from pptx.enum.dml import MSO_FILL

        if fill.type == MSO_FILL.SOLID:
            return _rgb(fill.fore_color)
    except Exception:
        pass
    return None


def _luma(c):
    return 0.299 * c[0] + 0.587 * c[1] + 0.114 * c[2]


def _wrap(draw, text, font, width):
    lines = []
    for raw in text.split("\n"):
        words, line = raw.split(" "), ""
        for w in words:
            trial = f"{line} {w}".strip()
            if not line or draw.textlength(trial, font=font) <= width:
                line = trial
            else:
                lines.append(line)
                line = w
        lines.append(line)
    return lines


def _layout_text(draw, paragraphs, width, factor):
    """[(x_indent, line, font, color, px)] plus the total height, with font sizes scaled by `factor`."""
    out, height = [], 0.0
    for text, px, bold, color, level in paragraphs:
        px = px * factor
        font = _font(px, bold)
        indent = level * px * 1.2
        for line in _wrap(draw, text, font, width - indent) if text else [""]:
            out.append((indent, line, font, color, px))
            height += px * 1.2
        height += px * 0.25
    return out, height


def _draw_text(draw, shape, box, scale, fg, is_title, is_body, slide_num):
    from pptx.util import Pt

    x0, y0, x1, y1 = box
    pad = 0.1 * 914400 * scale                       # pptx default inset is 0.1 inch
    x, y, width = x0 + pad, y0 + pad * 0.5, max(20, (x1 - x0) - 2 * pad)
    default_pt = 36 if is_title else 20 if is_body else 18
    paragraphs = []
    for p in shape.text_frame.paragraphs:
        text = p.text.replace("\u2039#\u203a", str(slide_num)).replace("\v", "\n")   # "<#>" = slide-number field
        size = next((r.font.size for r in p.runs if r.font.size), None) or p.font.size or Pt(default_pt)
        bold = bool(is_title or any(r.font.bold for r in p.runs) or p.font.bold)
        color = next((c for c in (_rgb(r.font.color) for r in p.runs) if c), None) or fg
        if is_body and text.strip():
            text = "\u2022 " + text
        paragraphs.append((text, size * scale, bold, color, p.level or 0))

    # PowerPoint shrinks text that would overflow its box ("autofit"); do the same, down to half size
    factor, lines, height = 1.0, [], 0.0
    body_pr = shape.text_frame._txBody.find(f"{_NS_A}bodyPr")
    autofit = body_pr.find(f"{_NS_A}normAutofit") if body_pr is not None else None
    if autofit is not None and autofit.get("fontScale"):
        factor = int(autofit.get("fontScale")) / 100000
    while True:
        lines, height = _layout_text(draw, paragraphs, width, factor)
        if height <= (y1 - y) * 1.05 or factor <= 0.5:
            break
        factor *= 0.9
    for indent, line, font, color, px in lines:
        if y + px > y1 + px * 0.5 and y > y0 + px:   # still too long: clip, like the real slide
            return
        draw.text((x + indent, y), line, font=font, fill=color)
        y += px * 1.2


def _draw_table(draw, shape, box, scale, fg):
    from pptx.util import Pt

    table = shape.table
    x0, y0, x1, y1 = box
    widths = [c.width * scale for c in table.columns] or [x1 - x0]
    heights = [r.height * scale for r in table.rows]
    y = y0
    for ri, row in enumerate(table.rows):
        x = x0
        for ci, cell in enumerate(row.cells):
            w, h = widths[ci] if ci < len(widths) else 0, heights[ri]
            fill = _solid_fill(cell.fill)
            draw.rectangle([x, y, x + w, y + h], fill=fill, outline=(160, 160, 160))
            font = _font(Pt(12) * scale, ri == 0)
            ty = y + 4
            for line in _wrap(draw, cell.text, font, max(10, w - 8))[:4]:
                draw.text((x + 4, ty), line, font=font, fill=fg)
                ty += Pt(12) * scale * 1.2
            x += w
        y += heights[ri]


_DIAGRAM_COLORS = [(68, 114, 196), (237, 125, 49), (112, 173, 71), (91, 155, 213), (165, 105, 189), (255, 192, 0)]


def _draw_diagram(draw, items, box, scale):
    """SmartArt, simplified: one coloured box per item, stacked down the diagram's frame."""
    x0, y0, x1, y1 = box
    gap = 8
    h = max(24, (y1 - y0 - gap * (len(items) - 1)) / len(items))
    px = min(h * 0.38, 24 * 12700 * scale)
    font = _font(px, True)
    y = y0
    for i, text in enumerate(items):
        color = _DIAGRAM_COLORS[i % len(_DIAGRAM_COLORS)]
        draw.rounded_rectangle([x0, y, x1, y + h], radius=min(12, h / 4), fill=color)
        lines = _wrap(draw, text, font, x1 - x0 - 24)
        max_lines = max(1, int(h // (px * 1.2)))
        lines = lines[:max_lines]
        ty = y + (h - len(lines) * px * 1.2) / 2
        for line in lines:
            draw.text(((x0 + x1) / 2, ty), line, font=font, fill=(255, 255, 255), anchor="ma")
            ty += px * 1.2
        y += h + gap


def _walk(shapes, dx=0, dy=0, sx=1.0, sy=1.0):
    """Shapes in drawing order, with group children mapped into slide coordinates."""
    from pptx.enum.shapes import MSO_SHAPE_TYPE

    for sh in shapes:
        if sh.shape_type == MSO_SHAPE_TYPE.GROUP:
            try:
                xfrm = sh._element.grpSpPr.find(
                    "{http://schemas.openxmlformats.org/drawingml/2006/main}xfrm")
                ns = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
                choff, chext = xfrm.find(ns + "chOff"), xfrm.find(ns + "chExt")
                cx, cy = int(choff.get("x")), int(choff.get("y"))
                cw, ch = int(chext.get("cx")) or 1, int(chext.get("cy")) or 1
                gsx, gsy = sh.width / cw, sh.height / ch
                gx, gy = sh.left - cx * gsx, sh.top - cy * gsy
            except Exception:
                gx = gy = 0
                gsx = gsy = 1.0
            yield from _walk(sh.shapes, dx + gx * sx, dy + gy * sy, sx * gsx, sy * gsy)
        else:
            yield sh, dx, dy, sx, sy


def _draw_pptx(path, num, out_png):
    import io

    from PIL import Image, ImageDraw
    from pptx import Presentation
    from pptx.enum.shapes import MSO_SHAPE_TYPE, PP_PLACEHOLDER

    prs = Presentation(path)
    if not 1 <= num <= len(prs.slides):
        return False
    slide = prs.slides[num - 1]
    scale = WIDTH / prs.slide_width
    height = round(prs.slide_height * scale)

    bg = None
    for owner in (slide, slide.slide_layout, slide.slide_layout.slide_master):
        try:
            if owner.background.fill.type is not None:
                bg = _solid_fill(owner.background.fill)
        except Exception:
            pass
        if bg:
            break
    bg = bg or (255, 255, 255)
    fg = (20, 20, 20) if _luma(bg) > 140 else (240, 240, 240)
    img = Image.new("RGB", (WIDTH, height), bg)
    draw = ImageDraw.Draw(img)

    layers = [(slide.slide_layout.slide_master.shapes, True), (slide.slide_layout.shapes, True),
              (slide.shapes, False)]
    for shapes, decoration_only in layers:
        for sh, dx, dy, sx, sy in _walk(shapes):
            if decoration_only and sh.is_placeholder:
                continue
            if sh.left is None or sh.top is None or sh.width is None or sh.height is None:
                continue
            x0 = (dx + sh.left * sx) * scale
            y0 = (dy + sh.top * sy) * scale
            box = (x0, y0, x0 + sh.width * sx * scale, y0 + sh.height * sy * scale)
            if box[2] - box[0] < 1 or box[3] - box[1] < 1:
                continue
            try:
                if sh.shape_type == MSO_SHAPE_TYPE.PICTURE or (sh.is_placeholder and hasattr(sh, "image")):
                    try:
                        pic = Image.open(io.BytesIO(sh.image.blob)).convert("RGBA")
                        pic = pic.resize((max(1, int(box[2] - box[0])), max(1, int(box[3] - box[1]))))
                        img.paste(pic, (int(box[0]), int(box[1])), pic)
                    except Exception:            # EMF/WMF and friends: show where the picture is
                        draw.rectangle(box, fill=(225, 228, 232), outline=(190, 194, 200))
                    continue
                diagram = smartart_texts(sh)
                if diagram:
                    _draw_diagram(draw, diagram, box, scale)
                    continue
                fill = _solid_fill(sh.fill) if hasattr(sh, "fill") else None
                if fill:
                    draw.rectangle(box, fill=fill)
                if getattr(sh, "has_table", False) and sh.has_table:
                    _draw_table(draw, sh, box, scale, fg)
                    continue
                if getattr(sh, "has_text_frame", False) and sh.has_text_frame and sh.text_frame.text.strip():
                    is_title = is_body = False
                    if sh.is_placeholder:
                        t = sh.placeholder_format.type
                        is_title = t in (PP_PLACEHOLDER.TITLE, PP_PLACEHOLDER.CENTER_TITLE)
                        is_body = t in (PP_PLACEHOLDER.BODY, PP_PLACEHOLDER.OBJECT)
                    text_fg = fg if not fill else ((20, 20, 20) if _luma(fill) > 140 else (240, 240, 240))
                    _draw_text(draw, sh, box, scale, text_fg, is_title, is_body, num)
            except Exception as e:
                print(f"[slides] skipped a shape on slide {num}: {e}")
    img.save(out_png, optimize=True)
    return True
