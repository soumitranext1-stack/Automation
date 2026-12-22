"""Standalone 20-30s Hindi horror sample video generator for Sudip Ki Raat.

Features:
- Reads an existing Hindi story from stories_bank.json (never modifies original files).
- Uses edge-tts ONLY (zero Gemini API calls):
    - Male voice:   hi-IN-MadhurNeural
    - Female voice: hi-IN-SwaraNeural
- Reuses existing painted assets (darwaza.png + Sudip 6-layer PNG rig) and sound_design.py.
- Renders smooth ease-in-out camera motion, handheld drift, breathing, blinking,
  audio-synced lip movement, and 0.35s crossfade transitions.
- Burns large, clear Hindi subtitles via ffmpeg libass using Noto Sans Devanagari
  (guarantees proper Devanagari conjunct/matra shaping and safe screen wrapping).
- Fails loudly if any required asset, font, tool, or package is missing.
- No uploading, no publishing, outputs strictly sample.mp4.

Run:
    python sample.py
"""

from __future__ import annotations

import array
import asyncio
import inspect
import json
import math
import os
import random
import shutil
import subprocess
import sys
import tempfile
from functools import lru_cache
from pathlib import Path
from typing import Any

# Target output configuration
OUTPUT_PATH = "sample.mp4"
STORY_ID = "sk_01_flat304_knock"
TARGET_MIN_SEC = 20.0
TARGET_MAX_SEC = 30.0
W, H = 1080, 1920
FPS = 24
TRANSITION_SEC = 0.35

# Existing project assets (read-only)
STORY_BANK_PATH = "stories_bank.json"
DOOR_ART = "assets/backgrounds/darwaza.png"
RIG_DIR = "assets/characters/sudip"
RIG_LAYERS = (
    "base.png",
    "eyes_half.png",
    "eyes_blink.png",
    "mouth_closed.png",
    "mouth_mid.png",
    "mouth_open.png",
)

# edge-tts voices (zero Gemini API calls)
MALE_VOICE = "hi-IN-MadhurNeural"
FEMALE_VOICE = "hi-IN-SwaraNeural"

ROLE_VOICE_CONFIG: dict[str, tuple[str, str, str]] = {
    "narrator": (MALE_VOICE, "-6%", "-5Hz"),
    "sudip": (MALE_VOICE, "+0%", "+0Hz"),
    "stranger": (MALE_VOICE, "-5%", "-3Hz"),
    "female": (FEMALE_VOICE, "-4%", "+0Hz"),
}

# Selected tight Hindi arc from sk_01_flat304_knock (indices into its beats list).
# Opening beat is the 0-3s hook; total lands naturally around 22-28 seconds.
SAMPLE_BEAT_INDICES = (0, 2, 3, 4, 7, 10)

# Common Noto Sans Devanagari font locations across Linux, GitHub Actions, Colab, and Termux
FONT_SEARCH_PATHS = (
    "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Bold.ttf",
    "/usr/share/fonts/opentype/noto/NotoSansDevanagari-Bold.ttf",
    "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Regular.ttf",
    "/usr/share/fonts/opentype/noto/NotoSansDevanagari-Regular.ttf",
    "/usr/local/share/fonts/NotoSansDevanagari-Bold.ttf",
    "/data/data/com.termux/files/usr/share/fonts/TTF/NotoSansDevanagari-Bold.ttf",
)

FONT_FAMILY_NAME = "Noto Sans Devanagari"


def _find_devanagari_font() -> str | None:
    """Locate a Noto Sans Devanagari TTF/OTF file on disk or via fc-list."""
    for path in FONT_SEARCH_PATHS:
        if os.path.isfile(path):
            return path
    if shutil.which("fc-list"):
        try:
            out = subprocess.check_output(
                ["fc-list", "-f", "%{file}\n", f":family={FONT_FAMILY_NAME}"],
                text=True,
                stderr=subprocess.DEVNULL,
            )
            candidates = [ln.strip() for ln in out.splitlines() if ln.strip() and os.path.isfile(ln.strip())]
            bold = next((p for p in candidates if "Bold" in os.path.basename(p)), None)
            if bold:
                return bold
            if candidates:
                return candidates[0]
        except Exception:
            pass
    return None


def _ffmpeg_has_ass_filter() -> bool:
    try:
        out = subprocess.check_output(
            ["ffmpeg", "-hide_banner", "-filters"],
            text=True,
            stderr=subprocess.DEVNULL,
        )
        return any(" ass " in line for line in out.splitlines())
    except Exception:
        return False


def verify_requirements() -> str:
    """Check every required dependency, tool, asset, and font. Never silently skip."""
    missing: list[str] = []

    try:
        import PIL  # noqa: F401
    except ImportError:
        missing.append("Python package: Pillow (pip install pillow)")

    try:
        import edge_tts  # noqa: F401
    except ImportError:
        missing.append("Python package: edge-tts (pip install edge-tts)")

    if not shutil.which("ffmpeg"):
        missing.append("System binary: ffmpeg")
    elif not _ffmpeg_has_ass_filter():
        missing.append("FFmpeg filter: libass / 'ass' filter (needed for proper Hindi Devanagari subtitles)")

    if not shutil.which("ffprobe"):
        missing.append("System binary: ffprobe")

    if not os.path.isfile(STORY_BANK_PATH):
        missing.append(f"File: {STORY_BANK_PATH}")

    if not os.path.isfile("sound_design.py"):
        missing.append("File: sound_design.py")

    if not os.path.isfile(DOOR_ART):
        missing.append(f"Background asset: {DOOR_ART}")

    for layer in RIG_LAYERS:
        p = os.path.join(RIG_DIR, layer)
        if not os.path.isfile(p):
            missing.append(f"Character rig layer: {p}")

    font_path = _find_devanagari_font()
    if not font_path:
        missing.append("Font: Noto Sans Devanagari (install fonts-noto-core or fonts-noto)")

    if missing:
        print("MISSING REQUIREMENTS — sample.py cannot run safely without skipping:", file=sys.stderr)
        for item in missing:
            print(f"  - {item}", file=sys.stderr)
        raise SystemExit(1)

    return font_path


def load_sample_beats() -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Load selected Hindi beats from stories_bank.json without modifying it."""
    with open(STORY_BANK_PATH, encoding="utf-8") as fh:
        bank = json.load(fh)
    stories = bank.get("stories") or []
    story = next((s for s in stories if s.get("id") == STORY_ID), None)
    if not story:
        raise SystemExit(f"Story '{STORY_ID}' not found in {STORY_BANK_PATH}")

    all_beats = story.get("beats") or []
    selected: list[dict[str, Any]] = []
    for idx in SAMPLE_BEAT_INDICES:
        if idx >= len(all_beats):
            raise SystemExit(f"Beat index {idx} out of range for story '{STORY_ID}' ({len(all_beats)} beats).")
        b = dict(all_beats[idx])
        hindi_text = str(b.get("dialogue") or b.get("narration") or "").strip()
        if not hindi_text:
            raise SystemExit(f"Selected beat {idx} in '{STORY_ID}' has no Hindi dialogue/narration text.")
        role = "sudip" if b.get("speaking") else str(b.get("voice") or "narrator")
        if role not in ROLE_VOICE_CONFIG:
            role = "narrator"
        b["hindi_text"] = hindi_text
        b["voice_role"] = role
        selected.append(b)

    return story, selected


def _probe_duration(path: str) -> float:
    return float(
        subprocess.check_output(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
            text=True,
        ).strip()
    )


async def _edge_tts_synthesize(
    text: str,
    voice: str,
    rate: str,
    pitch: str,
    out_mp3: str,
) -> list[dict[str, Any]]:
    """Synthesize speech with edge-tts and collect WordBoundary timing cues."""
    import edge_tts

    kwargs: dict[str, Any] = {"text": text, "voice": voice, "rate": rate, "pitch": pitch}
    if "boundary" in inspect.signature(edge_tts.Communicate.__init__).parameters:
        kwargs["boundary"] = "WordBoundary"
    communicate = edge_tts.Communicate(**kwargs)
    word_cues: list[dict[str, Any]] = []
    with open(out_mp3, "wb") as fh:
        async for chunk in communicate.stream():
            ctype = chunk.get("type")
            if ctype == "audio":
                fh.write(chunk["data"])
            elif ctype == "WordBoundary":
                offset_sec = float(chunk.get("offset", 0)) / 10_000_000.0
                dur_sec = max(0.08, float(chunk.get("duration", 0)) / 10_000_000.0)
                word = str(chunk.get("text") or "").strip()
                if word:
                    word_cues.append({"word": word, "start": offset_sec, "end": offset_sec + dur_sec})
    return word_cues


def synthesize_line(text: str, role: str, out_wav: str, tmp_dir: str, idx: int) -> tuple[float, list[dict[str, Any]]]:
    """Generate one Hindi voice clip via edge-tts, convert to clean 48kHz mono WAV."""
    voice, rate, pitch = ROLE_VOICE_CONFIG.get(role, ROLE_VOICE_CONFIG["narrator"])
    out_mp3 = os.path.join(tmp_dir, f"tts_{idx}.mp3")
    word_cues = asyncio.run(_edge_tts_synthesize(text, voice, rate, pitch, out_mp3))
    if not os.path.isfile(out_mp3) or os.path.getsize(out_mp3) == 0:
        raise RuntimeError(f"edge-tts produced empty audio for beat {idx + 1}: {text!r}")
    subprocess.run(
        [
            "ffmpeg", "-v", "error", "-y", "-i", out_mp3,
            "-af", "highpass=f=90,acompressor=threshold=-20dB:ratio=2.4:attack=12:release=120,alimiter=limit=0.92",
            "-ar", "48000", "-ac", "1", out_wav,
        ],
        check=True,
    )
    dur = _probe_duration(out_wav)
    return dur, word_cues


def _proportional_word_cues(text: str, dur: float) -> list[dict[str, Any]]:
    words = [w for w in text.split() if w]
    if not words:
        return []
    weights = [max(2.0, float(len(w))) for w in words]
    total = sum(weights) or 1.0
    cur = 0.0
    cues: list[dict[str, Any]] = []
    for i, (word, wt) in enumerate(zip(words, weights)):
        seg = dur * (wt / total)
        end = dur if i == len(words) - 1 else min(dur, cur + seg)
        cues.append({"word": word, "start": cur, "end": max(cur + 0.08, end)})
        cur = end
    return cues


def _fmt_ass_time(sec: float) -> str:
    cs = int(round(max(0.0, sec) * 100))
    hrs, rem = divmod(cs, 360_000)
    mins, rem = divmod(rem, 6_000)
    secs, centis = divmod(rem, 100)
    return f"{hrs}:{mins:02d}:{secs:02d}.{centis:02d}"


def _escape_ass_text(text: str) -> str:
    return text.replace("\\", r"\\").replace("{", r"\{").replace("}", r"\}").replace("\n", r"\N")


def _chunk_text_phrases(text: str, max_words: int = 5, max_chars: int = 28) -> list[str]:
    """Split a Hindi sentence into short readable subtitle chunks that never overflow."""
    words = [w for w in text.split() if w]
    if not words:
        return []
    chunks: list[str] = []
    cur: list[str] = []
    for w in words:
        cand = " ".join([*cur, w])
        if cur and (len(cur) >= max_words or len(cand) > max_chars):
            chunks.append(" ".join(cur))
            cur = [w]
        else:
            cur.append(w)
    if cur:
        chunks.append(" ".join(cur))
    return chunks


def build_ass_subtitles(shots: list[dict[str, Any]], out_ass: str) -> None:
    """Write a styled ASS subtitle file using Noto Sans Devanagari synced to voice clips."""
    header = (
        "[Script Info]\n"
        "ScriptType: v4.00+\n"
        f"PlayResX: {W}\n"
        f"PlayResY: {H}\n"
        "WrapStyle: 0\n"
        "ScaledBorderAndShadow: yes\n\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, "
        "BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, "
        "BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
        f"Style: Main,{FONT_FAMILY_NAME},64,&H00FFFFFF,&H0000FFFF,&H000A0C12,&H90080A10,"
        "-1,0,0,0,100,100,0,0,3,18,0,2,84,84,220,1\n\n"
        "[Events]\n"
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    )
    events: list[str] = []
    cursor = 0.0
    for shot in shots:
        dur = float(shot["dur"])
        v_start = cursor + float(shot["voice_offset"])
        v_dur = float(shot["voice_dur"])
        text = str(shot["hindi_text"]).strip()
        chunks = _chunk_text_phrases(text)

        if chunks:
            word_cues = shot.get("word_cues") or _proportional_word_cues(text, v_dur)
            # Allocate chunk windows using word count mapped onto actual audio timing
            w_idx = 0
            for c_i, chunk in enumerate(chunks):
                cw = len(chunk.split())
                if word_cues and w_idx < len(word_cues):
                    st_local = float(word_cues[w_idx]["start"])
                    end_i = min(len(word_cues) - 1, w_idx + cw - 1)
                    en_local = float(word_cues[end_i]["end"])
                else:
                    st_local = v_dur * (c_i / len(chunks))
                    en_local = v_dur * ((c_i + 1) / len(chunks))
                if c_i == 0:
                    st_local = min(st_local, 0.05)
                if c_i == len(chunks) - 1:
                    en_local = max(en_local, v_dur)
                w_idx += cw

                ev_start = max(cursor, v_start + st_local)
                ev_end = min(cursor + dur - 0.05, max(ev_start + 0.35, v_start + en_local + 0.12))
                if ev_end > ev_start:
                    # Subtle pop-in fade for smooth readability
                    txt = r"{\fad(80,80)}" + _escape_ass_text(chunk)
                    events.append(
                        f"Dialogue: 0,{_fmt_ass_time(ev_start)},{_fmt_ass_time(ev_end)},Main,,0,0,0,,{txt}"
                    )
        cursor += dur

    Path(out_ass).write_text(header + "\n".join(events) + "\n", encoding="utf-8")


def _smoothstep(x: float) -> float:
    x = max(0.0, min(1.0, x))
    return x * x * (3.0 - 2.0 * x)


def _ease_out_cubic(x: float) -> float:
    x = max(0.0, min(1.0, x))
    return 1.0 - (1.0 - x) ** 3


def _load_audio_levels(wav_path: str) -> list[float]:
    pcm = array.array(
        "h",
        subprocess.check_output(
            ["ffmpeg", "-v", "error", "-i", wav_path, "-ac", "1", "-ar", "8000", "-f", "s16le", "-"]
        ),
    )
    step = max(1, 8000 // FPS)
    vals = [sum(map(abs, pcm[i : i + step])) / step for i in range(0, len(pcm), step)]
    top = max(vals) or 1.0
    return [v / top for v in vals]


def _make_renderer(font_path: str):
    """Create cached Pillow asset helpers for smooth 1080x1920 vertical rendering."""
    from PIL import Image, ImageChops, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps

    @lru_cache(maxsize=8)
    def hud_font(size: int):
        try:
            return ImageFont.truetype(font_path, size)
        except OSError:
            return ImageFont.load_default()

    @lru_cache(maxsize=1)
    def door_img() -> Image.Image:
        return Image.open(DOOR_ART).convert("RGB").resize((W, H), Image.LANCZOS)

    @lru_cache(maxsize=4)
    def blurred_door(dim: float) -> Image.Image:
        return ImageEnhance.Brightness(door_img().filter(ImageFilter.GaussianBlur(10))).enhance(dim)

    @lru_cache(maxsize=16)
    def sudip_sprite(eyes: str, mouth: str) -> Image.Image:
        img = Image.open(os.path.join(RIG_DIR, "base.png")).convert("RGBA")
        for layer_name in (eyes, mouth):
            if layer_name:
                img.alpha_composite(Image.open(os.path.join(RIG_DIR, f"{layer_name}.png")).convert("RGBA"))
        return img

    @lru_cache(maxsize=2)
    def villain_sprite(revealed: bool) -> Image.Image:
        base = sudip_sprite("", "")
        alpha = base.getchannel("A")
        if not revealed:
            fig = Image.new("RGBA", base.size, (5, 7, 12, 255))
            fig.putalpha(alpha)
            return fig
        face = ImageOps.colorize(ImageOps.grayscale(base), (4, 6, 10), (168, 182, 188)).convert("RGBA")
        face.putalpha(alpha)
        glow = Image.new("RGBA", base.size, (0, 0, 0, 0))
        g = ImageDraw.Draw(glow)
        for box in ((362, 332, 414, 358), (488, 331, 542, 358)):
            g.ellipse((box[0] - 14, box[1] - 14, box[2] + 14, box[3] + 14), fill=(195, 220, 235, 115))
        face.alpha_composite(glow.filter(ImageFilter.GaussianBlur(9)))
        d = ImageDraw.Draw(face)
        for box in ((365, 336, 411, 356), (491, 335, 539, 356)):
            d.ellipse(box, fill=(242, 246, 250, 255))
        return face

    @lru_cache(maxsize=1)
    def vignette() -> Image.Image:
        small = Image.new("L", (108, 192), 0)
        ImageDraw.Draw(small).ellipse((-20, -10, 128, 196), fill=255)
        mask = small.filter(ImageFilter.GaussianBlur(22)).resize((W, H), Image.BILINEAR)
        return Image.merge("RGB", (mask, mask, mask))

    @lru_cache(maxsize=4)
    def grain(idx: int) -> Image.Image:
        rnd = random.Random(100 + idx)
        g = Image.frombytes("L", (270, 480), bytes(rnd.randrange(120, 137) for _ in range(270 * 480)))
        return g.resize((W, H), Image.BILINEAR).convert("RGB")

    def place(canvas: Image.Image, sp: Image.Image, cx: float, bottom: float, width: float) -> None:
        height = max(1, int(sp.height * width / sp.width))
        resized = sp.resize((max(1, int(width)), height), Image.BILINEAR)
        canvas.paste(resized, (int(cx - width / 2), int(bottom - height)), resized)

    def camera(img: Image.Image, cx: float, cy: float, zoom: float) -> Image.Image:
        zoom = max(1.0, zoom)
        cw, ch = W / zoom, H / zoom
        x = min(max(cx - cw / 2, 0.0), W - cw)
        y = min(max(cy - ch / 2, 0.0), H - ch)
        return img.resize((W, H), Image.BICUBIC, box=(x, y, x + cw, y + ch))

    def draw_phone(canvas: Image.Image, t: float) -> None:
        d = ImageDraw.Draw(canvas, "RGBA")
        bob = int(14 * math.sin(t * 2.0))
        d.ellipse((120, 320 + bob, 960, 1360 + bob), fill=(48, 86, 152, 42))
        d.rounded_rectangle((170, 360 + bob, 910, 1280 + bob), 66, fill=(10, 13, 22, 248), outline=(120, 138, 174), width=6)
        d.rounded_rectangle((W // 2 - 64, 386 + bob, W // 2 + 64, 412 + bob), 13, fill=(4, 5, 8))
        d.text((W // 2, 495 + bob), "UNKNOWN", font=hud_font(56), fill=(255, 255, 255), anchor="mm")
        d.text((W // 2, 565 + bob), "VOICE NOTE  •  02:17 AM", font=hud_font(30), fill=(255, 108, 112), anchor="mm")
        # Animated waveform
        d.rounded_rectangle((225, 650 + bob, 855, 865 + bob), 28, fill=(24, 36, 58, 245))
        d.ellipse((255, 718 + bob, 333, 796 + bob), fill=(62, 198, 140))
        d.polygon([(282, 738 + bob), (282, 776 + bob), (314, 757 + bob)], fill=(12, 18, 26))
        for i in range(22):
            amp = 22 + abs(math.sin(i * 1.4 + t * 8.5)) * 105
            x = 365 + i * 21
            d.rounded_rectangle((x, 757 + bob - amp / 2, x + 12, 757 + bob + amp / 2), 6, fill=(106, 184, 255))
        # Subtle signal warning bar
        pulse = int(150 + 90 * math.sin(t * 7.0))
        d.rounded_rectangle((290, 960 + bob, 790, 1045 + bob), 20, fill=(112, 20, 28, 220), outline=(240, 82, 92, pulse), width=3)
        d.text((W // 2, 1002 + bob), "PLAYING  •  0:04 / 0:14", font=hud_font(30), fill=(255, 220, 224), anchor="mm")

    def draw_shot(shot: dict[str, Any], shot_idx: int, t: float, frame_idx: int, lip_level: float) -> Image.Image:
        dur = max(0.2, float(shot["dur"]))
        prog = max(0.0, min(1.0, t / dur))
        ease = _smoothstep(prog)
        scene = shot["scene"]
        phase = shot.get("phase", "build")
        is_hook = shot_idx == 0
        is_sting = phase == "sting"
        scared = phase in ("suspense", "uncanny", "sting") or is_hook
        reveal = is_sting and prog > 0.28

        # Realistic blink + half-lid fear expression using all 6 rig layers
        blink_cycle = frame_idx % 82
        if blink_cycle < 3:
            eyes = "eyes_blink"
        elif blink_cycle in (3, 4) or (scared and math.sin(t * 2.1) > 0.65):
            eyes = "eyes_half"
        else:
            eyes = ""

        if shot.get("speaking") and lip_level > 0.08:
            mouth = "mouth_open" if lip_level > 0.42 else "mouth_mid"
        else:
            mouth = "mouth_closed"

        breathe = math.sin(t * (6.2 if scared else 2.6)) * (8.0 if scared else 3.8)
        drift_x = math.sin(t * 1.1 + shot_idx) * 14.0
        drift_y = math.cos(t * 0.9 + shot_idx) * 9.0
        knock_shake = 0.0
        if shot.get("sfx") in ("knock", "sting") and t < 0.9:
            decay = 1.0 - (t / 0.9)
            knock_shake = math.sin(t * 58.0) * 13.0 * decay

        if scene == "peephole":
            inside = blurred_door(0.95).copy()
            rise = _ease_out_cubic(min(1.0, t / 1.4))
            v_width = 600 + 340 * ease + (180 if reveal else 0)
            v_y = 1920 - 110 * rise + math.sin(t * 3.0) * 6.0
            place(inside, villain_sprite(reveal), W / 2 + knock_shake * 0.5, v_y, v_width)
            inside = camera(inside, W / 2 + drift_x * 0.5, 960 + drift_y * 0.4, 1.08 + 0.16 * ease)
            hole = Image.new("L", (W, H), 0)
            ImageDraw.Draw(hole).ellipse((45, 390, 1035, 1380), fill=255)
            img = Image.composite(inside, Image.new("RGB", (W, H), (2, 3, 5)), hole.filter(ImageFilter.GaussianBlur(14)))
            ImageDraw.Draw(img).ellipse((45, 390, 1035, 1380), outline=(156, 128, 76), width=24)

        elif scene == "phone":
            img = blurred_door(0.36).copy()
            draw_phone(img, t)
            img = camera(img, W / 2 + drift_x * 0.4, H / 2 + drift_y * 0.4, 1.02 + 0.05 * ease)

        elif scene == "room":
            img = blurred_door(0.58).copy()
            sp_x = W / 2 + knock_shake + math.sin(t * 1.4) * 6.0
            place(img, sudip_sprite(eyes, mouth), sp_x, H + 40 + breathe, 1180)
            img = camera(img, W / 2 + drift_x * 0.6, 890 - 40 * ease, 1.04 + 0.16 * ease)

        else:  # darwaza (including high-impact 0-3s hook!)
            img = door_img().copy()
            glow = ImageDraw.Draw(img, "RGBA")
            flicker = 74 if random.Random(frame_idx // 3).random() > 0.14 else 14
            crack_w = 24 + int((72 if is_hook else 36) * ease)
            glow.rectangle((248, 378, 248 + crack_w, 1104), fill=(242, 194, 118, flicker))

            if shot.get("who") in ("entity", "shadow") or (is_hook and t > 0.4):
                v_w = 500 + 130 * ease
                v_x = 690 - 25 * ease + math.sin(t * 2.2) * 8.0
                place(img, villain_sprite(False), v_x, 1440, v_w)

            place(img, sudip_sprite(eyes, mouth), 380 + knock_shake, H + 28 + breathe, 860)

            if is_hook:
                # Attention-grabbing rapid push-in during first 3 seconds
                hook_zoom = 1.0 + 0.28 * _ease_out_cubic(min(1.0, t / 3.0))
                hook_cx = 540 - 65 * ease + knock_shake
                hook_cy = 960 - 110 * ease + drift_y
                img = camera(img, hook_cx, hook_cy, hook_zoom)
            else:
                img = camera(img, 500 + drift_x, 940 + drift_y - 35 * ease, 1.04 + 0.14 * ease)

        if phase in ("uncanny", "sting"):
            img = Image.blend(img, ImageOps.grayscale(img).convert("RGB"), 0.28)

        img = ImageChops.multiply(img, vignette())
        img = ImageChops.add(img, grain(frame_idx % 4), 1.0, -128)

        # Crisp reveal flash on sting beat only (no harsh black cuts between scenes)
        if is_sting and 0.0 <= t - dur * 0.28 < 0.14:
            flash = 0.65 * (1.0 - (t - dur * 0.28) / 0.14)
            img = Image.blend(img, Image.new("RGB", (W, H), (255, 255, 255)), flash)

        # Subtle English/numeric top badge rendered cleanly by Pillow
        d = ImageDraw.Draw(img, "RGBA")
        badge_col = (212, 48, 56, 228) if is_sting else (20, 24, 34, 198)
        d.rounded_rectangle((310, 88, 770, 148), 30, fill=badge_col)
        d.text((W // 2, 118), "SUDIP KI RAAT  •  FLAT 304", font=hud_font(26), fill=(245, 248, 255), anchor="mm")
        return img

    return draw_shot


def _escape_ffmpeg_filter_path(path: str) -> str:
    return path.replace("\\", "/").replace(":", r"\:").replace("'", r"\'")


def main() -> None:
    font_path = verify_requirements()
    font_dir = os.path.dirname(os.path.abspath(font_path))
    print(f"[OK] Using Noto Sans Devanagari font: {font_path}")

    story, beats = load_sample_beats()
    print(f"[OK] Selected story: {story['id']} — {story['title']} ({len(beats)} Hindi beats)")
    print(f"[OK] Voices: male={MALE_VOICE}, female={FEMALE_VOICE} (edge-tts only, ZERO Gemini calls)")
    if not any(b["voice_role"] == "female" for b in beats):
        print("[INFO] Selected story beats are all male roles (narrator/sudip/stranger); female voice hi-IN-SwaraNeural is wired and ready.")

    from sound_design import build_soundtrack

    with tempfile.TemporaryDirectory(prefix="sudip_sample_") as tmp_dir:
        shots: list[dict[str, Any]] = []
        for idx, b in enumerate(beats):
            wav_path = os.path.join(tmp_dir, f"voice_{idx}.wav")
            print(f"[TTS {idx + 1}/{len(beats)}] role={b['voice_role']} text={b['hindi_text']}")
            vd, word_cues = synthesize_line(b["hindi_text"], b["voice_role"], wav_path, tmp_dir, idx)
            sfx = str(b.get("sfx") or "room_tone")
            offset = 0.75 if sfx in ("knock", "doorbell", "sting") else 0.28
            tail = 0.85 if idx == len(beats) - 1 else 0.45
            dur = max(3.2 if idx == 0 else 2.8, vd + offset + tail)
            shots.append(
                {
                    "phase": str(b.get("phase") or "build"),
                    "scene": str(b.get("scene") or "darwaza"),
                    "who": str(b.get("who") or "none"),
                    "sfx": sfx,
                    "speaking": bool(b.get("speaking", False)),
                    "hindi_text": b["hindi_text"],
                    "voice_role": b["voice_role"],
                    "voice_clip": wav_path,
                    "voice_offset": offset,
                    "voice_dur": vd,
                    "word_cues": word_cues,
                    "dur": round(dur, 3),
                }
            )

        # Keep total duration smoothly inside 20-30s without cutting off any spoken clip
        total = sum(s["dur"] for s in shots)
        if total < TARGET_MIN_SEC:
            extra = (TARGET_MIN_SEC + 1.0 - total) / len(shots)
            for s in shots:
                s["dur"] = round(s["dur"] + extra, 3)
        elif total > TARGET_MAX_SEC:
            flex = sum(max(0.0, s["dur"] - (s["voice_offset"] + s["voice_dur"] + 0.18)) for s in shots)
            excess = total - (TARGET_MAX_SEC - 0.5)
            if flex > 0:
                ratio = max(0.0, (flex - excess) / flex)
                for s in shots:
                    floor_d = s["voice_offset"] + s["voice_dur"] + 0.18
                    s["dur"] = round(floor_d + max(0.0, s["dur"] - floor_d) * ratio, 3)
        total = sum(s["dur"] for s in shots)
        print(f"[OK] Total duration planned: {total:.2f}s (target {TARGET_MIN_SEC:.0f}-{TARGET_MAX_SEC:.0f}s)")

        # Build background horror bed + ducked speech mix with sound_design.py
        master_wav = os.path.join(tmp_dir, "master.wav")
        print("[AUDIO] Building ducked horror soundtrack via sound_design.py...")
        build_soundtrack(shots, master_wav)

        # Compute lip-sync curve strictly during Sudip speaking windows
        raw_levels = _load_audio_levels(master_wav)
        lip_levels = [0.0] * max(len(raw_levels), int(round(total * FPS)) + 4)
        cursor = 0.0
        for s in shots:
            if s["speaking"] and s["voice_dur"] > 0:
                f0 = max(0, int((cursor + s["voice_offset"]) * FPS))
                f1 = min(len(lip_levels), int((cursor + s["voice_offset"] + s["voice_dur"]) * FPS) + 1)
                for f_i in range(f0, f1):
                    lip_levels[f_i] = raw_levels[f_i] if f_i < len(raw_levels) else 0.35
            cursor += s["dur"]

        # Build Devanagari ASS subtitles synced to exact audio timing
        ass_path = os.path.join(tmp_dir, "subtitles.ass")
        build_ass_subtitles(shots, ass_path)

        # Render raw RGB frames with smooth crossfade transitions + burn ASS subtitles via libass
        draw_shot = _make_renderer(font_path)
        from PIL import Image

        ass_esc = _escape_ffmpeg_filter_path(ass_path)
        fdir_esc = _escape_ffmpeg_filter_path(font_dir)
        vf = f"ass='{ass_esc}':fontsdir='{fdir_esc}'"

        ff = subprocess.Popen(
            [
                "ffmpeg", "-v", "error", "-y",
                "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
                "-i", master_wav,
                "-vf", vf,
                "-map", "0:v", "-map", "1:a",
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart",
                "-t", f"{total:.2f}", OUTPUT_PATH,
            ],
            stdin=subprocess.PIPE,
        )

        print(f"[VIDEO] Rendering {OUTPUT_PATH} ({W}x{H} @ {FPS}fps, smooth crossfades + libass Hindi subs)...")
        frame_idx = 0
        shot_end = 0.0
        prev_tail_frame: Image.Image | None = None
        xfade_frames = max(1, int(round(TRANSITION_SEC * FPS)))

        try:
            for s_i, shot in enumerate(shots):
                shot_start = shot_end
                shot_end += float(shot["dur"])
                first_f = frame_idx
                last_frame_img: Image.Image | None = None
                while frame_idx < round(shot_end * FPS):
                    t_local = (frame_idx - first_f) / FPS
                    level = lip_levels[frame_idx] if frame_idx < len(lip_levels) else 0.0
                    img = draw_shot(shot, s_i, t_local, frame_idx, level)
                    if prev_tail_frame is not None and (frame_idx - first_f) < xfade_frames:
                        alpha = _smoothstep((frame_idx - first_f + 1) / (xfade_frames + 1))
                        img = Image.blend(prev_tail_frame, img, alpha)
                    last_frame_img = img
                    if ff.stdin:
                        ff.stdin.write(img.tobytes())
                    frame_idx += 1
                prev_tail_frame = last_frame_img
        finally:
            if ff.stdin and not ff.stdin.closed:
                ff.stdin.close()
        rc = ff.wait()
        if rc != 0:
            raise SystemExit(f"FFmpeg failed with exit code {rc}")

    final_dur = _probe_duration(OUTPUT_PATH)
    size_mb = os.path.getsize(OUTPUT_PATH) / (1024 * 1024)
    print(f"[DONE] Saved {OUTPUT_PATH} — {final_dur:.2f}s, {size_mb:.2f} MB")


if __name__ == "__main__":
    main()
