from pathlib import Path
import math
import subprocess

from PIL import Image, ImageDraw, ImageFont, ImageFilter


ROOT = Path(__file__).resolve().parents[1]
LOGO = ROOT / "desktop" / "public" / "ilm-mark.png"
OUT_DIR = ROOT / "output"
OUT_DIR.mkdir(parents=True, exist_ok=True)
OUT = OUT_DIR / "ilm-video-ad-30s-16x9.mp4"

W, H, FPS, SECONDS = 1920, 1080, 30, 30
NAVY = (9, 22, 47)
NAVY_2 = (13, 31, 63)
BLUE = (79, 183, 244)
CYAN = (115, 214, 235)
CREAM = (244, 247, 250)
MUTED = (145, 169, 194)
GOLD = (236, 177, 73)
GREEN = (90, 207, 160)


def font(size, bold=False):
    name = "arialbd.ttf" if bold else "segoeui.ttf"
    return ImageFont.truetype(str(Path("C:/Windows/Fonts") / name), size)


def ease(t):
    t = max(0.0, min(1.0, t))
    return 1.0 - (1.0 - t) ** 3


def centered(draw, cy, text, fnt, fill, width=None):
    box = draw.textbbox((0, 0), text, font=fnt)
    tw = box[2] - box[0]
    x = (width or W - tw) // 2 if width is not None else (W - tw) // 2
    draw.text((x, cy), text, font=fnt, fill=fill)


logo = Image.open(LOGO).convert("RGBA")
logo.thumbnail((150, 150), Image.Resampling.LANCZOS)

ffmpeg = [
    "ffmpeg", "-y", "-v", "error",
    "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
    "-r", str(FPS), "-i", "-",
    "-f", "lavfi", "-i",
    "sine=frequency=55:duration=30",
    "-filter_complex",
    "[1:a]volume=0.025,highpass=f=35,lowpass=f=2600,"
    "aecho=0.8:0.25:70:0.12,afade=t=in:d=1,afade=t=out:st=27:d=3[a]",
    "-map", "0:v", "-map", "[a]",
    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "medium",
    "-crf", "18", "-r", str(FPS),
    "-t", str(SECONDS), "-shortest",
    str(OUT),
]

proc = subprocess.Popen(ffmpeg, stdin=subprocess.PIPE)

for frame in range(W * 0 if False else FPS * SECONDS):
    t = frame / FPS
    im = Image.new("RGB", (W, H), NAVY)
    d = ImageDraw.Draw(im, "RGBA")

    # Subtle architectural grid and moving light.
    d.rectangle((0, 0, W, H), fill=NAVY + (255,))
    for x in range(-180, W + 180, 180):
        d.line((x + int(t * 8) % 180, 0, x + int(t * 8) % 180, H), fill=(56, 92, 132, 28), width=1)
    for y in range(120, H, 180):
        d.line((0, y, W, y), fill=(56, 92, 132, 22), width=1)
    glow_x = int(150 + 1620 * ((t * 0.04) % 1))
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse((glow_x - 320, 120, glow_x + 320, 760), fill=(28, 109, 174, 30))
    glow = glow.filter(ImageFilter.GaussianBlur(150))
    im = Image.alpha_composite(im.convert("RGBA"), glow).convert("RGB")
    d = ImageDraw.Draw(im, "RGBA")

    if t < 5:
        a = ease(min(1, t / 0.8))
        count = int(482 + 964 * ease(min(1, t / 4)))
        d.text((180, 155), "YOUR COURSEWORK", font=font(30), fill=(115, 214, 235, int(255 * a)))
        s = font(190, True)
        tw = d.textbbox((0, 0), f"{count:,}", font=s)[2]
        d.text(((W - tw) / 2, 270), f"{count:,}", font=s, fill=(244, 247, 250, int(255 * a)))
        centered(d, 500, "slides ready to understand", font(52), (244, 247, 250, int(255 * a)))
        d.text((180, 720), "PPTX  •  PDF  •  DOCX", font=font(34), fill=(145, 169, 194, int(255 * a)))

    elif t < 11:
        p = ease((t - 5) / 2)
        d.text((145, 112), "ILM  /  COURSE LIBRARY", font=font(28), fill=(115, 214, 235, 230))
        panel_x = int(145 + 250 * (1 - p))
        d.rounded_rectangle((panel_x, 190, 1775, 870), 28, fill=(11, 27, 55, 245), outline=(74, 120, 159, 150), width=2)
        d.rounded_rectangle((panel_x + 28, 220, panel_x + 440, 842), 18, fill=(16, 38, 73, 255))
        items = ["Overview", "Slides", "Practice", "Notes", "Settings"]
        for i, label in enumerate(items):
            y = 270 + i * 105
            if i == 1:
                d.rounded_rectangle((panel_x + 48, y - 18, panel_x + 420, y + 52), 12, fill=(49, 129, 190, 205))
            d.text((panel_x + 82, y), label, font=font(30, i == 1), fill=CREAM + (255,))

        x0 = panel_x + 500
        d.text((x0, 250), "Lecture 05 — Joint Distributions", font=font(38, True), fill=CREAM + (255,))
        for i in range(5):
            y = 345 + i * 92
            d.rounded_rectangle((x0, y, 1710, y + 66), 12, fill=(18, 46, 84, 255), outline=(62, 105, 145, 120), width=1)
            d.text((x0 + 24, y + 12), f"Slide {i + 1:02d}", font=font(27), fill=(115, 214, 235, 255))
            d.rectangle((x0 + 220, y + 24, x0 + 220 + 520 - i * 45, y + 32), fill=(82, 145, 191, 255))
            d.rectangle((x0 + 220, y + 38, x0 + 220 + 390 - i * 35, y + 46), fill=(54, 91, 129, 255))

        scan = int((t - 5) * 180) % 1020
        d.rectangle((x0 - 10, 330 + scan, 1710, 334 + scan), fill=(115, 214, 235, 90))

    elif t < 17:
        p = ease((t - 11) / 1.5)
        d.text((160, 115), "ASK ANYTHING", font=font(30), fill=(115, 214, 235, 230))
        centered(d, 210, "Explain slide 7", font(72, True), CREAM + (255,))
        d.text((160, 430), "ILM", font=font(34, True), fill=BLUE + (255,))
        d.rounded_rectangle((160, 485, 1760, 800), 26, fill=(13, 32, 61, 245), outline=(74, 120, 159, 150), width=2)
        answer = (
            "A joint distribution describes the probability\n"
            "of two random variables occurring together.\n"
            "It helps you calculate marginal and conditional\n"
            "probabilities with each slide as a source."
        )
        d.multiline_text((230, 535), answer, font=font(43), fill=CREAM + (int(255 * p),), spacing=14)

        bubble_y = 830
        d.rounded_rectangle((160, bubble_y, 1760, 920), 28, fill=(18, 49, 84, 220))
        d.text((205, bubble_y + 23), "Ask a follow-up...", font=font(29), fill=MUTED + (255,))
        d.ellipse((1660, bubble_y + 18, 1718, bubble_y + 76), fill=BLUE + (255,))

    elif t < 23:
        p = ease((t - 17) / 1.2)
        cx, cy = 1450, 520
        d.text((150, 125), "PRIVATE BY DESIGN", font=font(30), fill=(115, 214, 235, 230))
        d.text((150, 300), "Every answer", font=font(92, True), fill=CREAM + (255,))
        d.text((150, 410), "stays on your laptop.", font=font(92, True), fill=CREAM + (255,))

        # Shield
        shield = [(cx, 260), (cx + 210, 330), (cx + 170, 650), (cx, 790), (cx - 170, 650), (cx - 210, 330)]
        d.polygon(shield, fill=(53, 146, 203, int(230 * p)), outline=CYAN + (255,))
        d.line((shield[0], shield[1], shield[2], shield[3], shield[4], shield[5], shield[0]), fill=(150, 224, 243, 255), width=12)
        d.line((cx - 70, 530, cx - 10, 590, cx + 95, 465), fill=CREAM + (255,), width=24)

    else:
        p = ease((t - 23) / 1.2)
        cx, cy = W // 2, 430
        linked = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ld = ImageDraw.Draw(linked)
        nodes = [
            (-540, -90), (-350, 90), (-180, -150), (80, -40),
            (300, 120), (520, -80), (650, 170),
        ]
        center = (cx, cy)
        for i, (dx, dy) in enumerate(nodes):
            nx, ny = cx + dx, cy + dy
            ld.line((center[0], center[1], nx, ny), fill=(89, 178, 215, int(90 * p)), width=3)
            ld.ellipse((nx - 9, ny - 9, nx + 9, ny + 9), fill=CYAN + (255,))
        im = Image.alpha_composite(im.convert("RGBA"), linked).convert("RGB")
        d = ImageDraw.Draw(im, "RGBA")

        lm = logo.copy()
        lm = lm.resize((190, 190), Image.Resampling.LANCZOS)
        im.paste(lm, (cx - 95, cy - 145), lm)
        d = ImageDraw.Draw(im, "RGBA")
        centered(d, 600, "ILM", font(150, True), CREAM + (255,))
        centered(d, 760, "Learn locally. Understand deeply.", font(46), (170, 200, 220, 255))
        d.rounded_rectangle((760, 870, 1160, 930), 30, fill=BLUE + (255,))
        centered(d, 880, "OFFLINE STUDY ASSISTANT", font(24, True), NAVY + (255,), width=W)

    proc.stdin.write(im.convert("RGB").tobytes())

proc.stdin.close()
proc.wait()
if proc.returncode:
    raise SystemExit(proc.returncode)
print(OUT)
