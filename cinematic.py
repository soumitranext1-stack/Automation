"""Painted 2D renderer for stories that stay around the flat: door, room, peephole, CCTV, phone."""
from __future__ import annotations

import math
import os
import random
from functools import lru_cache

from PIL import Image, ImageChops, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps

W, H = 1080, 1920
ART = "assets/backgrounds/darwaza.png"
RIG = "assets/characters/sudip/"
SCENES = {"darwaza", "peephole", "room", "cctv", "corridor", "phone"}
CUT = 2.6  # seconds between camera changes


def supported(shots_or_beats: list[dict]) -> bool:
    have_art = os.path.exists(ART) and os.path.exists(RIG + "base.png")
    return have_art and all(s.get("scene") in SCENES for s in shots_or_beats)


@lru_cache(maxsize=16)
def _font(size: int, path: str):
    return ImageFont.truetype(path, size) if path and os.path.exists(path) else ImageFont.load_default(size)


@lru_cache(maxsize=1)
def _door() -> Image.Image:
    return Image.open(ART).convert("RGB").resize((W, H), Image.LANCZOS)


@lru_cache(maxsize=2)
def _blurred(dim: float) -> Image.Image:
    return ImageEnhance.Brightness(_door().filter(ImageFilter.GaussianBlur(9))).enhance(dim)


@lru_cache(maxsize=16)
def _sudip(eyes: str, mouth: str) -> Image.Image:
    img = Image.open(RIG + "base.png").convert("RGBA")
    for name in (eyes, mouth):
        if name:
            img.alpha_composite(Image.open(RIG + name + ".png").convert("RGBA"))
    return img


@lru_cache(maxsize=2)
def _villain(revealed: bool) -> Image.Image:
    """Shadow figure. When revealed it has Sudip's own face with milky-white eyes."""
    base = _sudip("", "")
    alpha = base.getchannel("A")
    if not revealed:
        fig = Image.new("RGBA", base.size, (6, 8, 13, 255))
        fig.putalpha(alpha)
        return fig
    face = ImageOps.colorize(ImageOps.grayscale(base), (4, 6, 10), (168, 184, 188)).convert("RGBA")
    face.putalpha(alpha)
    glow = Image.new("RGBA", base.size, (0, 0, 0, 0))
    g = ImageDraw.Draw(glow)
    for box in ((362, 332, 414, 358), (488, 331, 542, 358)):
        g.ellipse((box[0] - 14, box[1] - 14, box[2] + 14, box[3] + 14), fill=(190, 215, 230, 110))
    face.alpha_composite(glow.filter(ImageFilter.GaussianBlur(9)))
    d = ImageDraw.Draw(face)
    for box in ((365, 336, 411, 356), (491, 335, 539, 356)):
        d.ellipse(box, fill=(236, 242, 244, 255))
    return face


def _place(canvas: Image.Image, sprite: Image.Image, cx: float, bottom: float, width: float) -> None:
    height = int(sprite.height * width / sprite.width)
    sp = sprite.resize((int(width), height), Image.BILINEAR)
    canvas.paste(sp, (int(cx - width / 2), int(bottom - height)), sp)


def _camera(img: Image.Image, cx: float, cy: float, zoom: float) -> Image.Image:
    cw, ch = W / zoom, H / zoom
    x = min(max(cx - cw / 2, 0), W - cw)
    y = min(max(cy - ch / 2, 0), H - ch)
    return img.resize((W, H), Image.BICUBIC, box=(x, y, x + cw, y + ch))


@lru_cache(maxsize=1)
def _vignette() -> Image.Image:
    small = Image.new("L", (108, 192), 0)
    ImageDraw.Draw(small).ellipse((-22, -10, 130, 196), fill=255)
    mask = small.filter(ImageFilter.GaussianBlur(20)).resize((W, H), Image.BILINEAR)
    return Image.merge("RGB", (mask, mask, mask))


@lru_cache(maxsize=4)
def _grain(i: int) -> Image.Image:
    rnd = random.Random(i)
    g = Image.frombytes("L", (270, 480), bytes(rnd.randrange(119, 138) for _ in range(270 * 480)))
    return g.resize((W, H), Image.BILINEAR).convert("RGB")


def _phone(canvas: Image.Image, text: str, t: float, font_path: str) -> None:
    d = ImageDraw.Draw(canvas, "RGBA")
    y = int(20 * math.sin(t * 2))
    d.rounded_rectangle((150, 330 + y, 930, 1330 + y), 70, fill=(12, 15, 24, 248), outline=(120, 135, 170), width=6)
    d.text((W / 2, 440 + y), "Unknown", font=_font(62, font_path), fill=(255, 255, 255), anchor="mm")
    d.text((W / 2, 515 + y), "Voice note  •  02:17 AM", font=_font(34, font_path), fill=(255, 110, 110), anchor="mm")
    for i in range(34):
        h = 18 + abs(math.sin(i * 1.7 + t * 9)) * 120
        x = 215 + i * 19.5
        d.rounded_rectangle((x, 720 + y - h / 2, x + 11, 720 + y + h / 2), 5, fill=(96, 176, 255))
    words, line, lines = text.split(), "", []
    for word in words:
        trial = (line + " " + word).strip()
        if d.textlength(trial, font=_font(44, font_path)) > 660:
            lines.append(line)
            line = word
        else:
            line = trial
    lines.append(line)
    d.multiline_text((W / 2, 1010 + y), "\n".join(lines[:4]), font=_font(44, font_path),
                     fill=(215, 225, 245), anchor="mm", align="center", spacing=16)


def _scene(shot: dict, cut: int, t: float, prog: float, frame: int, level: float, font_path: str) -> Image.Image:
    scene = shot["scene"]
    reveal = shot.get("phase") == "sting" and prog > 0.3
    scared = shot.get("phase") in ("uncanny", "decision", "sting")
    eyes = "eyes_blink" if frame % 80 < 4 else ""
    mouth = "mouth_open" if level > 0.45 else ("mouth_mid" if level > 0.12 else "")
    breathe = math.sin(t * (7 if scared else 2.5)) * (9 if scared else 4)
    shake = random.Random(frame).randint(-9, 9) if shot.get("sfx") in ("knock", "sting") and t < 0.8 else 0

    if scene == "peephole":
        inside = _blurred(0.95).copy()
        rise = min(1.0, t / 1.5)
        _place(inside, _villain(reveal), W / 2, 1900 - 90 * rise, 620 + 330 * prog + (240 if reveal else 0))
        inside = _camera(inside, W / 2, 1000, 1.08 + 0.12 * prog)
        hole = Image.new("L", (W, H), 0)
        ImageDraw.Draw(hole).ellipse((40, 420, 1040, 1420), fill=255)
        img = Image.composite(inside, Image.new("RGB", (W, H), (2, 3, 5)), hole.filter(ImageFilter.GaussianBlur(14)))
        ImageDraw.Draw(img).ellipse((40, 420, 1040, 1420), outline=(150, 122, 70), width=26)
        return img

    if scene == "cctv":
        cam = _door().copy()
        if cut % 2:  # first view is empty, the next one has someone in it
            _place(cam, _villain(False), 690, 1600, 520 + 60 * prog)
        cam = ImageOps.colorize(ImageOps.grayscale(cam), (2, 14, 8), (170, 225, 185)).convert("RGB")
        cam = _camera(cam, W / 2, 900, 1.0 if cut % 2 == 0 else 1.35)
        d = ImageDraw.Draw(cam, "RGBA")
        for y in range((frame * 3) % 8, H, 8):
            d.line((0, y, W, y), fill=(0, 0, 0, 70), width=2)
        d.ellipse((50, 90, 78, 118), fill=(230, 50, 50))
        d.text((95, 104), "REC  CAM-03", font=_font(36, font_path), fill=(235, 245, 235), anchor="lm")
        d.text((W - 50, 104), f"02:16:{40 + int(t) % 20} AM", font=_font(36, font_path), fill=(235, 245, 235), anchor="rm")
        return cam

    if scene == "phone":
        img = _blurred(0.4).copy()
        _phone(img, shot.get("ph") or "", t, font_path)
        return img

    if scene == "room":
        img = _blurred(0.65).copy()
        _place(img, _sudip(eyes, mouth), W / 2 + shake, H + 30 + breathe, 1180)
        views = ((540, 960, 1.0), (540, 850, 1.55), (540, 960, 1.18))
    else:  # darwaza, corridor
        img = _door().copy()
        glow = ImageDraw.Draw(img, "RGBA")
        flicker = 60 if random.Random(frame // 3).random() > 0.12 else 10
        glow.rectangle((248, 378, 262 + int((70 if scared else 30) * prog), 1104), fill=(235, 190, 120, flicker))
        beside = shot.get("who") in ("entity", "reflection")
        if beside or shot.get("is_options"):
            _place(img, _villain(False), 690 if beside and not shot.get("is_options") else 540, 1420, 500 + 90 * prog)
        if not shot.get("is_options"):  # keep the A/B cards clear of any face
            _place(img, _sudip(eyes, mouth), (330 if beside else 470) + shake, H + 20 + breathe, 820)
        views = ((540, 960, 1.0), (470, 1340, 1.9), (330, 700, 2.1), (540, 800, 1.3))

    start = 1 if shot.get("speaking") else 0
    cx, cy, zoom = views[(cut + start) % len(views)] if not shot.get("is_options") else (540, 960, 1.0)
    return _camera(img, cx + shake, cy, zoom * (1.0 + 0.07 * (t % CUT) / CUT))


def draw_frame(shot: dict, t: float, frame: int, level: float, font_path: str) -> Image.Image:
    dur = max(0.1, float(shot["dur"]))
    cut = int(t / CUT)
    img = _scene(shot, cut, t, min(1.0, t / dur), frame, level, font_path)
    if shot.get("phase") in ("uncanny", "sting", "decision"):
        img = Image.blend(img, ImageOps.grayscale(img).convert("RGB"), 0.3)
    img = ImageChops.multiply(img, _vignette())
    img = ImageChops.add(img, _grain(frame % 4), 1.0, -128)
    if shot.get("phase") == "sting" and 0 <= t - dur * 0.3 < 0.12:
        img = Image.blend(img, Image.new("RGB", (W, H), (255, 255, 255)), 0.6)
    elif t % CUT < 0.08:
        img = Image.blend(img, Image.new("RGB", (W, H), (0, 0, 0)), 0.45)
    return img


def draw_cta(img: Image.Image, font_path: str) -> None:
    d = ImageDraw.Draw(img, "RGBA")
    d.rounded_rectangle((90, 1600, W - 90, 1700), 28, fill=(190, 25, 35, 255))
    d.text((W / 2, 1650), "Comment A ya B  •  Part 2 ke liye Follow", font=_font(36, font_path),
           fill=(255, 255, 255), anchor="mm")
