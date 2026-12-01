"""
Reads text out of pictures with the OCR engine built into Windows 10/11 (nothing to download, runs offline).
Used for slides that are screenshots / scanned pages / diagrams with labels.

    image_text(pil_image_or_bytes) -> str     ('' when OCR is unavailable or nothing was found)

Needs the winrt packages from requirements-backend.txt; without them everything still works, minus OCR.
"""
import asyncio
import io
import threading

_engine = None
_state = {"ok": None}
_lock = threading.Lock()


def _get_engine():
    global _engine
    if _state["ok"] is None:
        try:
            from winrt.windows.media.ocr import OcrEngine

            _engine = OcrEngine.try_create_from_user_profile_languages()
            _state["ok"] = _engine is not None
        except Exception as e:
            print(f"[ocr] Windows OCR not available, picture-only slides will be skipped: {e}")
            _state["ok"] = False
    return _engine if _state["ok"] else None


def available():
    return _get_engine() is not None


def _prepare(img):
    """PIL image -> PNG bytes at a size OCR likes (small images upscaled, huge ones shrunk)."""
    from PIL import Image

    if isinstance(img, (bytes, bytearray)):
        img = Image.open(io.BytesIO(img))
        img.load()
    if img.mode not in ("RGB", "L"):
        bg = Image.new("RGB", img.size, "white")             # transparent PNGs: put them on white
        bg.paste(img.convert("RGBA"), mask=img.convert("RGBA").split()[-1])
        img = bg
    w, h = img.size
    if min(w, h) < 20:
        return None
    scale = 1.0
    if max(w, h) < 1200:
        scale = 1200 / max(w, h)
    if max(w, h) * scale > 3800:
        scale = 3800 / max(w, h)
    if abs(scale - 1) > 0.05:
        img = img.resize((int(w * scale), int(h * scale)), Image.LANCZOS)
    out = io.BytesIO()
    img.save(out, "PNG")
    return out.getvalue()


async def _recognize(engine, png):
    from winrt.windows.graphics.imaging import BitmapDecoder
    from winrt.windows.storage.streams import DataWriter, InMemoryRandomAccessStream

    stream = InMemoryRandomAccessStream()
    writer = DataWriter(stream)
    writer.write_bytes(png)
    await writer.store_async()
    await writer.flush_async()
    writer.detach_stream()
    stream.seek(0)
    decoder = await BitmapDecoder.create_async(stream)
    bitmap = await decoder.get_software_bitmap_async()
    result = await engine.recognize_async(bitmap)
    return "\n".join(line.text for line in result.lines)


def image_text(img):
    """OCR one picture (PIL image or encoded bytes). Never raises."""
    engine = _get_engine()
    if engine is None:
        return ""
    try:
        png = _prepare(img)
        if not png:
            return ""
        with _lock:                       # the WinRT engine is not meant to be shared across threads at once
            text = asyncio.run(_recognize(engine, png))
        return " ".join(text.split()) if len(text.split()) >= 3 else ""
    except Exception as e:
        print(f"[ocr] could not read an image: {e}")
        return ""
