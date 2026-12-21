"""Custom dramatic thumbnail generator for Sudip Ki Raat Reels & Shorts.

Supports:
- Act 1 (Parts 1-2): Doorway / peephole CCTV framing with warm rim light & timestamp
- Act 2 (Parts 3-4): Split frame / shadow lag tension layout
- Act 3 (Part 5): Split reveal with desaturated ashen face crop + stark milky-white eyes
  (zero cheesy fangs, slime, or MS-Paint aura)
"""

from __future__ import annotations

import os
import random
from PIL import Image, ImageDraw, ImageFilter, ImageFont

DEFAULT_FONTS = (
    "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
)

TW, TH = 1080, 1920


def _pick_font(size: int, font_path: str | None = None) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = ([font_path] if font_path else []) + list(DEFAULT_FONTS)
    for path in candidates:
        if path and os.path.exists(path):
            try:
                return ImageFont.truetype(path, size)
            except OSError:
                continue
    return ImageFont.load_default()


def _wrap(draw: ImageDraw.ImageDraw, text: str, fnt, max_w: int) -> str:
    words = (text or "").split()
    lines, cur = [], ""
    for w in words:
        cand = (cur + " " + w).strip()
        if cur and draw.textlength(cand, font=fnt) > max_w:
            lines.append(cur)
            cur = w
        else:
            cur = cand
    if cur:
        lines.append(cur)
    return "\n".join(lines)


def _add_grain(img: Image.Image, strength: int = 16, seed: int = 13) -> Image.Image:
    rnd = random.Random(seed)
    w, h = 270, 480
    noise = Image.new("RGB", (w, h))
    px = noise.load()
    for y in range(h):
        for x in range(w):
            v = 128 + rnd.randint(-strength, strength)
            px[x, y] = (v, v, v)
    noise = noise.resize(img.size, Image.BILINEAR)
    return Image.blend(img.convert("RGB"), noise, 0.14)


def _draw_vignette(img: Image.Image, strength: int = 190) -> Image.Image:
    ov = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    w, h = img.size
    steps = 12
    for i in range(steps):
        pad = i * 32
        alpha = int(strength * (1 - i / steps) ** 2)
        d.rectangle((pad, pad, w - pad, h - pad), outline=(0, 0, 0, alpha), width=36)
    return Image.alpha_composite(img.convert("RGBA"), ov).convert("RGB")


def _draw_realistic_doorway_panel(size: tuple[int, int], act: int, timestamp: str) -> Image.Image:
    """Create grounded apartment hallway/peephole visual with realistic rim lighting."""
    w, h = size
    img = Image.new("RGB", (w, h), (10, 11, 16))
    d = ImageDraw.Draw(img, "RGBA")

    # Corridor walls converging slightly for found-footage perspective
    d.polygon([(0, 0), (w, 0), (int(w * 0.72), int(h * 0.62)), (int(w * 0.28), int(h * 0.62))], fill=(22, 23, 30))
    d.polygon([(0, 0), (int(w * 0.28), int(h * 0.62)), (int(w * 0.28), h), (0, h)], fill=(18, 19, 25))
    d.polygon([(w, 0), (int(w * 0.72), int(h * 0.62)), (int(w * 0.72), h), (w, h)], fill=(16, 17, 23))
    d.polygon([(0, h), (int(w * 0.28), int(h * 0.62)), (int(w * 0.72), int(h * 0.62)), (w, h)], fill=(28, 28, 34))

    # Harsh overhead tubelight cone
    cone_col = (220, 212, 188, 38) if act == 1 else (168, 182, 200, 32)
    d.polygon([(int(w * 0.42), int(h * 0.14)), (int(w * 0.58), int(h * 0.14)), (int(w * 0.85), h), (int(w * 0.15), h)], fill=cone_col)
    d.rounded_rectangle((int(w * 0.36), int(h * 0.12), int(w * 0.64), int(h * 0.145)), 8, fill=(235, 238, 226, 220))

    # Door frame in back
    dx0, dy0, dx1, dy1 = int(w * 0.34), int(h * 0.24), int(w * 0.66), int(h * 0.74)
    d.rectangle((dx0, dy0, dx1, dy1), fill=(36, 26, 22), outline=(12, 10, 12), width=10)
    # Warm doorway crack rim light
    rim = (240, 190, 118, 170) if act < 3 else (196, 206, 220, 130)
    d.rectangle((dx1 - 12, dy0 + 4, dx1 - 2, dy1 - 4), fill=rim)
    d.rectangle((dx0 + 2, dy1 - 12, dx1 - 2, dy1 - 2), fill=rim)

    # Human silhouette in ordinary jacket/hoodie standing politely in Act 1-2
    cx = int(w * 0.50)
    head_y = int(h * 0.35)
    body_col = (28, 30, 38, 250) if act < 3 else (18, 18, 24, 255)
    skin_col = (146, 116, 94, 255) if act < 3 else (106, 108, 110, 255)

    d.ellipse((cx - 108, head_y + 105, cx + 108, int(h * 0.72)), fill=body_col)
    d.ellipse((cx - 56, head_y - 68, cx + 56, head_y + 84), fill=skin_col)
    # Hair crop
    d.pieslice((cx - 58, head_y - 72, cx + 58, head_y + 20), 180, 360, fill=(14, 14, 18, 255))
    # Subtle rim light along shoulder
    d.arc((cx - 108, head_y + 105, cx + 108, int(h * 0.72)), 200, 340, fill=rim, width=4)

    if act >= 2:
        # Subtle shadow lag offset
        d.ellipse((cx - 46, head_y - 62, cx + 70, head_y + 90), fill=(0, 0, 0, 75))

    if act == 3:
        # Stark milky-white eyes only (no cheesy fangs, slime, or MS-Paint glow)
        for ex in (cx - 21, cx + 21):
            d.ellipse((ex - 11, head_y - 6, ex + 11, head_y + 7), fill=(242, 245, 248, 250))
            d.ellipse((ex - 4, head_y - 3, ex + 4, head_y + 4), fill=(255, 255, 255, 255))

    # CCTV timestamp HUD
    f_hud = _pick_font(26)
    d.ellipse((28, 30, 44, 46), fill=(220, 48, 56, 255))
    d.text((56, 24), "REC  CAM-03", font=f_hud, fill=(235, 238, 242, 225))
    d.text((w - 28, 24), timestamp, font=f_hud, fill=(205, 212, 222, 210), anchor="ra")

    # Subtle scanlines
    for y in range(0, h, 6):
        d.line((0, y, w, y), fill=(0, 0, 0, 26), width=1)

    return img


def _draw_white_eye_crop(size: tuple[int, int]) -> Image.Image:
    """Dramatic close-up desaturated ashen face crop with stark milky-white eyes for Act 3."""
    w, h = size
    img = Image.new("RGB", (w, h), (9, 9, 12))
    d = ImageDraw.Draw(img, "RGBA")

    cx, cy = w // 2, int(h * 0.46)
    # Ashen desaturated skin oval with heavy shadow falloff
    d.ellipse((cx - int(w * 0.46), cy - int(h * 0.48), cx + int(w * 0.46), cy + int(h * 0.50)), fill=(86, 88, 92))
    d.ellipse((cx - int(w * 0.40), cy - int(h * 0.42), cx + int(w * 0.40), cy + int(h * 0.42)), fill=(104, 106, 110))
    # Deep hollow eye sockets
    for side in (-1, 1):
        ex = cx + side * int(w * 0.17)
        ey = cy - int(h * 0.02)
        d.ellipse((ex - 72, ey - 46, ex + 72, ey + 52), fill=(18, 18, 22, 235))
        # Subtle milky sclera (realistic, restrained)
        d.ellipse((ex - 42, ey - 18, ex + 42, ey + 18), fill=(228, 234, 240, 250))
        d.ellipse((ex - 16, ey - 12, ex + 16, ey + 12), fill=(250, 252, 255, 255))

    # Faint nose bridge & harsh low-key shadow band
    d.polygon([(cx - 12, cy + 28), (cx + 12, cy + 28), (cx + 22, cy + 122), (cx - 22, cy + 122)], fill=(70, 72, 76, 160))
    d.rectangle((0, int(h * 0.62), w, h), fill=(8, 8, 11, 200))

    # Light horizontal blur on edges to feel like rushed night-cam zoom
    soft = img.filter(ImageFilter.GaussianBlur(radius=1.2))
    return Image.blend(img, soft, 0.35)


def generate_thumbnail(
    out_path: str,
    title: str,
    part_num: int,
    act: int = 1,
    hook_text: str = "",
    timestamp: str = "02:14:09 AM",
    font_path: str | None = None,
    sudip_img: Image.Image | None = None,
) -> str:
    """Render a dramatic 1080x1920 vertical thumbnail saved as JPEG."""
    canvas = Image.new("RGB", (TW, TH), (8, 9, 13))

    if act == 3:
        # Split reveal: top 55% desaturated white-eye crop, bottom 45% doorway silhouette
        top = _draw_white_eye_crop((TW, int(TH * 0.54)))
        bottom = _draw_realistic_doorway_panel((TW, TH - int(TH * 0.54)), act=3, timestamp=timestamp)
        canvas.paste(top, (0, 0))
        canvas.paste(bottom, (0, int(TH * 0.54)))
        split_d = ImageDraw.Draw(canvas)
        split_d.line((0, int(TH * 0.54), TW, int(TH * 0.54)), fill=(224, 52, 62), width=6)
    elif act == 2:
        # Tension split: CCTV corridor main + peephole rim insert
        main_panel = _draw_realistic_doorway_panel((TW, TH), act=2, timestamp=timestamp)
        canvas.paste(main_panel, (0, 0))
        # Circular peephole crop insert on upper right
        d_mask = Image.new("L", (420, 420), 0)
        ImageDraw.Draw(d_mask).ellipse((0, 0, 420, 420), fill=255)
        peep = _draw_realistic_doorway_panel((420, 420), act=2, timestamp="LIVE")
        canvas.paste(peep, (TW - 480, 150), d_mask)
        ImageDraw.Draw(canvas).ellipse((TW - 480, 150, TW - 60, 570), outline=(224, 62, 68), width=8)
    else:
        # Act 1: Realistic grounded doorway / peephole CCTV framing
        panel = _draw_realistic_doorway_panel((TW, TH), act=1, timestamp=timestamp)
        canvas.paste(panel, (0, 0))

    # Optional Sudip foreground inset (grounded, bottom-left corner)
    if sudip_img is not None:
        scaled = sudip_img.resize((420, 638), Image.LANCZOS)
        canvas.paste(scaled, (-24, TH - 610), scaled)

    # Subtle cinematic grain & dark vignette
    canvas = _add_grain(canvas, strength=20 if act == 3 else 12, seed=part_num * 31)
    canvas = _draw_vignette(canvas, strength=205)

    # Bottom gradient scrim for readable Hinglish hook
    scrim = Image.new("RGBA", (TW, TH), (0, 0, 0, 0))
    sd = ImageDraw.Draw(scrim)
    for i in range(620):
        alpha = int(235 * (i / 620) ** 1.4)
        sd.line((0, TH - 620 + i, TW, TH - 620 + i), fill=(6, 6, 10, alpha))
    canvas = Image.alpha_composite(canvas.convert("RGBA"), scrim).convert("RGB")

    d = ImageDraw.Draw(canvas)
    badge_bg = (196, 40, 48) if act == 3 else ((214, 118, 42) if act == 2 else (44, 168, 128))
    f_badge = _pick_font(40, font_path)
    badge_txt = f"SUDIP KI RAAT  •  PART {part_num}"
    bw = int(d.textlength(badge_txt, font=f_badge)) + 64
    bx = (TW - bw) // 2
    d.rounded_rectangle((bx, 118, bx + bw, 194), 38, fill=badge_bg)
    d.text((TW // 2, 156), badge_txt, font=f_badge, fill=(255, 255, 255), anchor="mm")

    # Main Hinglish hook
    hook = (hook_text or title or "Darwaza mat kholna").strip()
    if len(hook) > 46:
        hook = hook[:43].rstrip() + "..."
    f_hook = _pick_font(86, font_path)
    wrapped_hook = _wrap(d, hook.upper(), f_hook, TW - 130)
    d.multiline_text(
        (TW // 2, TH - 340),
        wrapped_hook,
        font=f_hook,
        fill=(255, 255, 255),
        anchor="ma",
        align="center",
        spacing=16,
        stroke_width=8,
        stroke_fill=(0, 0, 0),
    )

    f_sub = _pick_font(46, font_path)
    sub_label = "REVEAL PART  •  A YA B?" if part_num == 5 else f"{title}  •  A YA B?"
    d.text((TW // 2, TH - 125), sub_label, font=f_sub, fill=(255, 214, 102), anchor="mm", stroke_width=4, stroke_fill=(0, 0, 0))

    os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
    canvas.save(out_path, "JPEG", quality=92, optimize=True)
    return out_path
