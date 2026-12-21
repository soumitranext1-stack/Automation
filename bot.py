"""Sudip Ki Raat — Upgraded 2026 Indian Urban Horror Reel Automation Engine.

Compatible with legacy signatures (including `def kabir` wrapping `sudip`).
Generates 3 daily drafts at 9:00 IST with:
- Grounded modern Indian apartment/CCTV/voice-note horror arcs (Acts 1-3)
- Locked realistic protagonist design: Sudip (early-20s Indian male)
- Custom vertical thumbnails, word-by-word Hinglish captions, photorealistic AI video prompts
- Knock / heartbeat / room-tone audio beds with narration ducking & safe TTS fallbacks
- Modular publishers for Instagram Reels, Facebook Page ("Sudip Ki Raat"), and YouTube Shorts
"""

from __future__ import annotations

import array
import base64
import datetime as dt
import json
import math
import os
import random
import re
import subprocess
import sys
import time
from functools import lru_cache
from typing import Any

import requests
from PIL import Image, ImageDraw, ImageFont, ImageOps

from captions import build_caption_track, has_devanagari, sanitize_hinglish, save_caption_bundle
from character_config import (
    ENTITY_ACT_LOCKS,
    ENTITY_ROLE_LABELS,
    ENTITY_ROLES,
    GHOSTS,
    PROTAGONIST_NAME,
    REAL_HORROR_ARCS,
    SCENES,
    SERIES_BRAND,
    SUDIP_REFERENCE_LOCK,
    WHOS,
    act_for_part,
    build_video_prompts,
    normalize_entity_role,
    normalize_scene,
    normalize_who,
)
from publishers import (
    FacebookPagePublisher,
    InstagramReelsPublisher,
    YouTubeShortsPublisher,
    inspect_token_health,
)
from thumbnails import generate_thumbnail

KEY = os.environ.get("GEMINI_API_KEY", "")
TEXT_MODEL = os.environ.get("TEXT_MODEL") or "gemini-3.8-flash"
TTS_MODEL = os.environ.get("TTS_MODEL") or "gemini-3.8-flash-tts"
TTS_FALLBACK_MODEL = os.environ.get("TTS_FALLBACK_MODEL") or "gemini-3.8-flash-lite-tts"
IG_ID, IG_TOKEN = os.environ.get("IG_USER_ID"), os.environ.get("IG_TOKEN")
IG = "https://graph.instagram.com/v25.0"

FONT_CANDIDATES = (
    "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
)
FONT = next((p for p in FONT_CANDIDATES if os.path.exists(p)), FONT_CANDIDATES[0])

W, H = 1080, 1920
FPS = 24
STYLES = tuple(arc["name"] + " — " + arc["hook_style"] for arc in REAL_HORROR_ARCS)
S = 2  # Supersample 2x for crisp anti-aliased edges


def _iso_now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat()


def gemini(model: str, body: dict[str, Any]) -> dict[str, Any]:
    if not KEY:
        raise RuntimeError("GEMINI_API_KEY missing hai. GitHub Secrets mein GEMINI_API_KEY set karo.")
    last_status = 0
    last_text = ""
    for attempt in range(4):
        try:
            r = requests.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                headers={"x-goog-api-key": KEY},
                json=body,
                timeout=300,
            )
            last_status = r.status_code
            last_text = r.text[:500]
            if r.ok:
                data = r.json()
                return data["candidates"][0]["content"]["parts"][0]
            if r.status_code not in (429, 500, 503) or attempt == 3:
                break
        except requests.RequestException as exc:
            last_status = 0
            last_text = f"{type(exc).__name__}: {exc}"
            if attempt == 3:
                break
        time.sleep(15 * (attempt + 1))
    raise RuntimeError(f"Gemini error {last_status} ({model}): {last_text}")


def load() -> dict[str, Any]:
    base_state: dict[str, Any] = {
        "part": 0,
        "history": [],
        "media_id": None,
        "protagonist": PROTAGONIST_NAME,
        "story_id": "sudip-2026-01",
        "titles": [],
        "character_lock": SUDIP_REFERENCE_LOCK["identity"] + "; " + SUDIP_REFERENCE_LOCK["wardrobe"],
        "entity_profile": ENTITY_ROLE_LABELS["neighbor"],
        "losing_branch": None,
        "last_votes": {"A": 0, "B": 0, "total": 0, "winner": "A"},
        "published": {"instagram": [], "facebook": [], "youtube": []},
        "token_health": None,
        "updated_at": _iso_now(),
    }
    try:
        with open("state.json", encoding="utf-8") as fh:
            loaded = json.load(fh)
        if isinstance(loaded, dict):
            base_state.update(loaded)
    except FileNotFoundError:
        pass
    base_state["protagonist"] = PROTAGONIST_NAME
    return base_state


def vote(state: dict[str, Any]) -> tuple[str, int]:
    """Return `(choice, total_votes)`. Tie or 0 votes defaults to A."""
    ig_pub = InstagramReelsPublisher(IG_ID, IG_TOKEN)
    res = ig_pub.fetch_votes(state.get("media_id"))
    state["last_votes"] = res
    return res["winner"], int(res["total"])


def story(state: dict[str, Any], choice: str, style: str, variant: int = 0) -> dict[str, Any]:
    """Generate a modern 2026 grounded Indian apartment horror episode starring Sudip."""
    n = state["part"] % 5 + 1
    act = act_for_part(n)
    act_lock = ENTITY_ACT_LOCKS[act]
    arc = REAL_HORROR_ARCS[variant % len(REAL_HORROR_ARCS)]
    recap = n > 1 and bool(state.get("a") and state.get("b"))
    other = "B" if choice == "A" else "A"

    locked_role = normalize_entity_role(state.get("villain") or ENTITY_ROLES[variant % len(ENTITY_ROLES)])
    role_desc = ENTITY_ROLE_LABELS[locked_role]
    history_slice = state.get("history", [])[-(n - 1) :] if n > 1 else []
    history_text = " | ".join(history_slice) if history_slice else "koi nahi, nayi 2026 apartment story shuru karo"

    act_guidance = {
        1: (
            "ACT 1 (Parts 1-2): Bilkul normal, everyday insaan darwaze/corridor mein knock karta hai ('knock, knock'). "
            "Kapde aur awaaz aam, polite lagein—parcel, voice note ya padosi ka bahana. Audience ka guard neeche rahe, "
            "par aakhir mein ek chhota realistic shak paida ho."
        ),
        2: (
            "ACT 2 (Parts 3-4): Subtle uncanny glitches—time galat dikhna, shadow ya reflection ka half-second lag, "
            "voice note ke peeche apne hi kamre ki awaaz, peephole mein posture thoda zyada static. Stakes badhao."
        ),
        3: (
            "ACT 3 (Part 5 REVEAL): Twist! Wahi normal dikhne wala insaan actually entity tha. "
            "Uski skin desaturated/ashen aur aankhein stark milky-white ho jati hain (koi cheesy fangs, slime, ya cartoon bhoot nahi). "
            "Slow, thanda, real-life shocking ending do jo replay value banaye."
        ),
    }[act]

    prompt = f"""Tum ek senior Hindi/Hinglish viral horror reel lekhak ho (series: "{SERIES_BRAND}").
Timeline: 2026 modern Indian city (rented 1BHK flat, apartment corridor, CCTV cam, brass peephole, WhatsApp voice note, late-night parcel knock).
Hero/protagonist ka naam strictly "Sudip" hai (early-20s normal Indian guy, dark hoodie/overshirt, phone/earbuds). "Kabir" naam bilkul mat use karna.
Ab Part {n}/5 likho (Draft #{variant + 1}: {arc['name']} — {arc['setting']}).

{act_guidance}

Pichle parts: {history_text}
{'Purane titles repeat mat karo: ' + str(state.get('titles', [])[-12:]) if n == 1 else ''}
Is draft ka andaaz: {style}
Locked visitor/entity persona (Acts 1-3 mein consistent): {locked_role} ({role_desc})
{'Audience ne chuna: ' + choice + ': ' + str(state.get(choice.lower(), '')) + ' — kahani usi smart choice par aage badhe.' if recap else 'Part 1: strong real-life opening hook.'}
{'Losing option ' + other + ': ' + str(state.get(other.lower(), '')) + ' nahi chuna gaya.' if recap else ''}

Writing rules (NATURAL HUMAN SPEECH, ZERO CLICHE):
- Theek 6 vaakya (`lines`), har vaakya 6 se 12 shabd. Bol-chaal ki aasaan, natural Hindi/Hinglish style.
- Pehla vaakya turant hook ho (e.g., "Bhai gate khol, tera parcel niche gir gaya tha." ya "Wait... peeche se kiski awaaz aayi?").
- Purane haveli/bhangarh/chudail clichés bilkul NAHI. Sirf 2026 urban real-life suspense.
- Gore bilkul NAHI. Realistic psychological tension.
- Chhatha vaakya strong cliffhanger ho (Part 5 mein unforgettable reveal + subtle next-case hook).
- `lines`, `a`, `b`, `agar` Devanagari mein (voiceover TTS ke liye).
- `title`, `hook_h`, `hl`, `a_h`, `b_h`, `agar_h` STRICTLY Roman Hinglish mein (on-screen text; Devanagari bilkul nahi).
- `hl` = `lines` ke wahi 6 vaakya natural Roman Hinglish mein.
- `agar` = max 14 shabd: agar Sudip losing option ({other}) chunta to uska kya realistic bura consequence hota aur kahani wahin khatam hoti (sirf recap mein, warna "").

JSON format (strict valid JSON):
{{
  "title": "max 4 words Hinglish",
  "hook_h": "short punchy thumbnail hook max 6 words Hinglish",
  "lines": ["...", "...", "...", "...", "...", "..."],
  "hl": ["...", "...", "...", "...", "...", "..."],
  "a": "max 4 words Devanagari",
  "b": "max 4 words Devanagari",
  "a_h": "max 4 words Hinglish",
  "b_h": "max 4 words Hinglish",
  "agar": "losing option consequence Devanagari ya empty string",
  "agar_h": "losing option consequence Hinglish ya empty string",
  "villain": "{locked_role}",
  "scenes": ["6 items from: {', '.join(SCENES)}"],
  "who": ["6 items from: {', '.join(WHOS)} (kam se kam 2 'none')"],
  "ph": ["6 items Hinglish max 6 words jab scene 'phone' ya 'cctv' ho warna empty string"]
}}"""

    x: dict[str, Any] = {}
    for attempt in range(3):
        try:
            raw_part = gemini(
                TEXT_MODEL,
                {
                    "contents": [{"parts": [{"text": prompt}]}],
                    "generationConfig": {"responseMimeType": "application/json"},
                },
            )
            x = json.loads(raw_part["text"])
            assert isinstance(x.get("lines"), list) and len(x["lines"]) == 6
            assert isinstance(x.get("hl"), list) and len(x["hl"]) == 6
            assert all(x.get(k) for k in ("a", "b", "a_h", "b_h", "title"))
            assert not recap or (x.get("agar") and x.get("agar_h"))
            screen_check = " ".join(
                [str(x["title"]), str(x.get("hook_h") or ""), *x["hl"], str(x["a_h"]), str(x["b_h"]), str(x.get("agar_h") or "")]
            )
            assert not has_devanagari(screen_check), "Devanagari slipped into Hinglish screen text"
            break
        except (ValueError, KeyError, TypeError, AssertionError, json.JSONDecodeError) as exc:
            if attempt == 2:
                raise RuntimeError(f"Story JSON format validation fail hua (3 tries): {exc}")
            time.sleep(2)

    role = normalize_entity_role(x.get("villain") if state["part"] % 5 == 0 else locked_role)
    x["villain"] = role
    x["entity_role"] = role
    x["entity_profile"] = ENTITY_ROLE_LABELS[role]
    x["act"] = act
    x["act_label"] = act_lock["label"]
    x["arc"] = arc
    x["hook_h"] = sanitize_hinglish(x.get("hook_h"), x["hl"][0][:46])
    x["protagonist"] = PROTAGONIST_NAME

    sc_raw = list(x.get("scenes") or []) + [""] * 6
    who_raw = list(x.get("who") or []) + [""] * 6
    ph_raw = list(x.get("ph") or []) + [""] * 6

    x["scenes"] = [normalize_scene(sc_raw[i], arc["scenes_bias"][i % len(arc["scenes_bias"])]) for i in range(6)]
    x["who"] = [normalize_who(who_raw[i]) for i in range(6)]
    x["ph"] = [
        sanitize_hinglish(str(ph_raw[i] or x["hl"][i]))[:60] if x["scenes"][i] in ("phone", "cctv") else ""
        for i in range(6)
    ]

    # Ensure at least one knock/doorway reveal tension moment on Act 1-3
    if not any(w != "none" for w in x["who"]):
        x["who"][-1] = "entity"
    if act == 3:
        x["who"][-1] = "entity"

    # Build red losing-option recap metadata (Parts 2-5)
    x["recap"] = None
    if recap:
        x["recap"] = {
            "other": other,
            "choice": choice,
            "other_label_h": state.get(f"{other.lower()}_h") or state.get(other.lower()) or other,
            "choice_label_h": state.get(f"{choice.lower()}_h") or state.get(choice.lower()) or choice,
            "fate": x["agar"],
            "fate_h": sanitize_hinglish(x["agar_h"]),
            "smart_note_h": f"Achha hua {choice} chuna — smarter choice!",
        }

    # Photorealistic AI video prompts locked to Sudip + current Act
    x["video_prompts"] = build_video_prompts(
        part_num=n,
        title=x["title"],
        scenes=x["scenes"],
        whos=x["who"],
        entity_role=role,
        arc=arc,
        hl_lines=x["hl"],
    )
    x["character_lock"] = SUDIP_REFERENCE_LOCK
    return x


def run(cmd: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, check=True, capture_output=True)


def speak(text: str, out: str) -> None:
    """Synthesize natural Hindi narration with safe TTS model fallback & clean pacing."""
    body = {
        "contents": [
            {
                "parts": [
                    {
                        "text": text,
                        "speech_metadata": {
                            "style": (
                                "natural young Indian male narrator (Sudip), late-night hushed tense realism, "
                                "grounded conversational pacing, crisp short pauses after suspense lines, "
                                "zero melodrama or cartoon ghost voice"
                            )
                        },
                    }
                ]
            }
        ],
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": "Charon"}}},
        },
    }

    last_err: Exception | None = None
    for model_name in (TTS_MODEL, TTS_FALLBACK_MODEL):
        try:
            d = gemini(model_name, body)["inlineData"]
            with open("raw.bin", "wb") as fh:
                fh.write(base64.b64decode(d["data"]))
            mime = (d.get("mimeType") or "").lower()
            fmt = ["-f", "s16le", "-ar", "24000", "-ac", "1"] if ("l16" in mime or "pcm" in mime) else []
            # Clean gentle EQ & high-pass so narration stays crisp above SFX beds
            run(
                [
                    "ffmpeg",
                    "-y",
                    *fmt,
                    "-i",
                    "raw.bin",
                    "-af",
                    "highpass=f=85,acompressor=threshold=-20dB:ratio=2.5:attack=15:release=140,alimiter=limit=0.92",
                    "-ar",
                    "48000",
                    "-ac",
                    "1",
                    out,
                ]
            )
            return
        except Exception as exc:
            last_err = exc
            print(f"TTS fallback triggered ({model_name}): {exc}")

    raise RuntimeError(f"TTS dono models par fail hua: {last_err}")


def wrap(d: ImageDraw.ImageDraw, text: str, fnt, width: int = W - 150) -> str:
    lines, cur = [], ""
    for w in (text or "").split():
        t = (cur + " " + w).strip()
        if cur and d.textlength(t, font=fnt) > width:
            lines.append(cur)
            cur = w
        else:
            cur = t
    if cur:
        lines.append(cur)
    return "\n".join(lines)


def font(size: int, path: str | None = None):
    target = path or FONT
    if os.path.exists(target):
        try:
            return ImageFont.truetype(target, size)
        except OSError:
            pass
    for fallback in FONT_CANDIDATES:
        if os.path.exists(fallback):
            try:
                return ImageFont.truetype(fallback, size)
            except OSError:
                continue
    return ImageFont.load_default()


def layer(w: int, h: int):
    img = Image.new("RGBA", (w * S, h * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    p = lambda *v: [a * S for a in v]
    return img, d, p


def _cctv_hud(d: ImageDraw.ImageDraw, ts: str, label: str = "CAM-03 HALLWAY") -> None:
    d.ellipse((46, 54, 68, 76), fill=(224, 48, 56, 240))
    d.text((84, 48), f"REC  {label}", font=font(28), fill=(235, 240, 245, 215))
    d.text((W - 46, 48), ts, font=font(28), fill=(210, 218, 228, 200), anchor="ra")


def background(scene: str, ph: str = "", act: int = 1, ts: str = "02:14:09 AM") -> Image.Image:
    """Grounded 2026 Indian apartment backgrounds with harsh rim light & realistic low-key shadows."""
    scene = normalize_scene(scene)
    img = Image.new("RGB", (W, H), (10, 12, 18))
    d = ImageDraw.Draw(img, "RGBA")

    if scene in ("corridor", "cctv"):
        # Modern tiled apartment corridor converging toward elevator/doors
        d.rectangle((0, 0, W, 1520), fill=(18, 20, 27))
        d.polygon([(0, 0), (W, 0), (770, 620), (310, 620)], fill=(25, 27, 35))
        d.polygon([(0, 1520), (310, 1080), (770, 1080), (W, 1520)], fill=(30, 31, 38))
        for i in range(6):
            yy = 1090 + i * 74
            d.line((0, yy, W, yy), fill=(18, 19, 24, 180), width=3)
        # Side wooden flat doors
        d.polygon([(90, 420), (245, 580), (245, 1210), (90, 1380)], fill=(52, 34, 24), outline=(18, 12, 10), width=6)
        d.polygon([(W - 90, 420), (W - 245, 580), (W - 245, 1210), (W - 90, 1380)], fill=(48, 32, 23), outline=(18, 12, 10), width=6)
        # Overhead fluorescent tubelight cone
        d.rounded_rectangle((390, 190, 690, 224), 10, fill=(230, 236, 226, 225))
        d.polygon([(430, 224), (650, 224), (920, 1520), (160, 1520)], fill=(210, 218, 200, 28 if act < 3 else 18))
        if scene == "cctv":
            for y in range(0, H, 6):
                d.line((0, y, W, y), fill=(0, 0, 0, 24), width=1)
            _cctv_hud(d, ts, "CAM-03 CORRIDOR")

    elif scene == "peephole":
        d.rectangle((0, 0, W, H), fill=(5, 6, 9))
        d.ellipse((120, 440, 960, 1280), fill=(26, 27, 34))
        d.polygon([(200, 560), (880, 560), (760, 1180), (320, 1180)], fill=(38, 38, 44))
        d.rounded_rectangle((430, 580, 650, 608), 8, fill=(235, 232, 216, 220))
        d.polygon([(440, 608), (640, 608), (820, 1220), (260, 1220)], fill=(235, 226, 195, 42))
        _cctv_hud(d, ts, "DOOR PEEPHOLE")

    elif scene == "darwaza":
        d.rectangle((0, 0, W, 1520), fill=(22, 21, 27))
        # Laminated wooden flat door + safety chain + brass latch + bottom crack light
        d.rectangle((210, 480, 870, 1520), fill=(16, 12, 12), outline=(8, 6, 8), width=12)
        d.rectangle((230, 500, 850, 1500), fill=(56, 36, 26))
        d.rectangle((270, 560, 810, 930), outline=(40, 24, 18), width=6)
        d.rectangle((270, 980, 810, 1440), outline=(40, 24, 18), width=6)
        # Peephole brass ring
        d.ellipse((520, 745, 560, 785), fill=(20, 22, 26), outline=(196, 162, 86), width=5)
        # Warm rim light under bottom gap
        d.rectangle((220, 1488, 860, 1510), fill=(242, 198, 120, 165 if act < 3 else 95))
        # Flat number plate
        d.rounded_rectangle((475, 620, 605, 678), 10, fill=(26, 28, 34), outline=(185, 160, 102), width=3)
        d.text((540, 649), "304", font=font(34), fill=(235, 220, 180), anchor="mm")

    elif scene == "lift":
        d.rectangle((0, 0, W, 1520), fill=(28, 30, 36))
        d.rectangle((190, 460, 890, 1520), fill=(62, 66, 74), outline=(22, 24, 28), width=12)
        d.line((540, 460, 540, 1520), fill=(18, 20, 24), width=8)
        d.rounded_rectangle((465, 360, 615, 430), 10, fill=(14, 16, 20), outline=(80, 84, 92), width=3)
        d.text((540, 395), "3  ▲" if act < 3 else "B1 ▼", font=font(36), fill=(240, 78, 70), anchor="mm")

    elif scene == "seedhi":
        d.rectangle((0, 0, W, 1520), fill=(18, 20, 26))
        d.rectangle((280, 540, 800, 820), fill=(8, 9, 13))
        for i in range(10):
            y = 820 + i * 70
            x = 280 - i * 28
            d.rectangle((x, y, W - x, y + 70), fill=(46 - i * 2, 46 - i * 2, 52 - i * 2))
            d.line((x, y, W - x, y), fill=(82, 84, 92), width=4)
        # Metal railing lines
        d.line((260, 720, 40, 1500), fill=(95, 98, 108), width=10)
        d.line((820, 720, 1040, 1500), fill=(95, 98, 108), width=10)

    elif scene == "aaina":
        d.rectangle((0, 0, W, 1520), fill=(24, 26, 32))
        d.rounded_rectangle((220, 460, 860, 1360), 28, fill=(40, 50, 62), outline=(112, 118, 126), width=16)
        d.polygon([(260, 500), (420, 500), (290, 960), (250, 960)], fill=(170, 195, 220, 32))

    elif scene == "khidki":
        d.rectangle((0, 0, W, 1520), fill=(10, 14, 24))
        # Opposite apartment block with 1 lit window
        d.rectangle((160, 560, 920, 1420), fill=(20, 22, 30))
        for bx in (240, 420, 600, 760):
            for by in (650, 830, 1010):
                lit = (bx, by) == (600, 830)
                d.rectangle((bx, by, bx + 90, by + 110), fill=(228, 194, 126, 200) if lit else (11, 12, 18, 255))
        # Security grill bars
        for gx in range(180, 940, 96):
            d.line((gx, 460, gx, 1460), fill=(14, 14, 18), width=10)

    elif scene == "phone":
        d.rectangle((0, 0, W, 1520), fill=(12, 14, 22))
        # Ambient smartphone blue cast
        d.ellipse((320, 560, 1080, 1480), fill=(52, 84, 148, 45))
        d.rounded_rectangle((430, 610, 1010, 1460), 64, fill=(10, 11, 15), outline=(74, 80, 94), width=6)
        d.rounded_rectangle((460, 650, 980, 1420), 40, fill=(16, 22, 34))
        d.rounded_rectangle((650, 666, 790, 694), 14, fill=(6, 7, 10))
        d.text((720, 738), "UNKNOWN  •  VOICE NOTE", font=font(28), fill=(242, 92, 100), anchor="ma")
        d.text((720, 784), ts, font=font(26), fill=(148, 160, 182), anchor="ma")
        # Voice note waveform card
        d.rounded_rectangle((496, 846, 944, 968), 24, fill=(30, 44, 70))
        d.ellipse((520, 882, 572, 934), fill=(68, 196, 142))
        d.polygon([(539, 896), (539, 920), (558, 908)], fill=(12, 18, 26))
        for wi in range(20):
            bh = 10 + ((wi * 17) % 34)
            bx = 594 + wi * 16
            d.rounded_rectangle((bx, 908 - bh // 2, bx + 8, 908 + bh // 2), 4, fill=(150, 196, 255))
        if ph:
            f_msg = font(40)
            txt = wrap(d, ph, f_msg, 390)
            bh = (txt.count("\n") + 1) * 52 + 44
            d.rounded_rectangle((496, 1002, 944, 1002 + bh), 26, fill=(44, 58, 90))
            d.multiline_text((720, 1024), txt, font=f_msg, fill=(245, 248, 255), anchor="ma", align="center", spacing=10)

    else:  # room
        d.rectangle((0, 0, W, 1520), fill=(18, 20, 26))
        # Subtle AC indicator LED + wall shadow
        d.rounded_rectangle((120, 560, 460, 645), 14, fill=(34, 38, 46))
        d.ellipse((412, 608, 424, 620), fill=(86, 204, 245))
        d.rectangle((560, 720, 960, 1480), fill=(26, 24, 28), outline=(14, 12, 16), width=8)
        d.rectangle((570, 1468, 950, 1486), fill=(224, 186, 118, 120))

    d.rectangle((0, 1520, W, H), fill=(7, 8, 12))
    return img


@lru_cache(maxsize=64)
def entity_sprite(role: str = "neighbor", act: int = 1, revealed: bool = False) -> Image.Image:
    """Grounded ordinary Indian visitor/neighbor sprite (Act 3: ashen skin + milky white eyes ONLY)."""
    img, d, p = layer(420, 680)
    is_reveal = revealed or act >= 3

    if is_reveal:
        skin = (118, 120, 124, 255)
        shade = (82, 84, 88, 255)
        jacket = (22, 24, 30, 255)
        shirt = (42, 44, 52, 255)
        hair = (12, 12, 16, 255)
    elif role == "delivery":
        skin = (164, 124, 96, 255)
        shade = (128, 92, 68, 255)
        jacket = (32, 44, 56, 255)
        shirt = (196, 196, 202, 255)
        hair = (18, 16, 18, 255)
    elif role == "visitor":
        skin = (176, 134, 102, 255)
        shade = (138, 100, 74, 255)
        jacket = (56, 48, 44, 255)
        shirt = (184, 178, 170, 255)
        hair = (22, 18, 18, 255)
    else:
        skin = (170, 128, 98, 255)
        shade = (132, 94, 68, 255)
        jacket = (34, 38, 48, 255)
        shirt = (166, 170, 176, 255)
        hair = (16, 15, 18, 255)

    # Shoulders & ordinary jacket/hoodie silhouette
    d.rounded_rectangle(p(88, 268, 332, 680), 86 * S, fill=jacket)
    d.polygon(p(172, 272, 248, 272, 210, 392), fill=shirt)
    # Realistic neck shadow
    d.rectangle(p(182, 218, 238, 290), fill=shade)
    # Ears
    for ex in (132, 288):
        d.ellipse(p(ex - 14, 126, ex + 14, 174), fill=shade)
    # Natural head shape
    d.ellipse(p(136, 42, 284, 238), fill=skin)
    # Neat dark everyday hair crop
    d.pieslice(p(130, 32, 290, 182), 180, 360, fill=hair)
    d.polygon(p(132, 108, 148, 66, 210, 42, 272, 66, 288, 110, 280, 130, 260, 88, 210, 82, 154, 92), fill=hair)

    # Eyes
    for side in (-1, 1):
        ex, ey = 210 + side * 32, 142
        if is_reveal:
            # Deep hollow socket + stark milky-white eyes (NO fangs/slime/neon glow)
            d.ellipse(p(ex - 20, ey - 14, ex + 20, ey + 15), fill=(18, 18, 22, 240))
            d.ellipse(p(ex - 13, ey - 7, ex + 13, ey + 7), fill=(236, 240, 246, 255))
            d.ellipse(p(ex - 5, ey - 4, ex + 5, ey + 4), fill=(255, 255, 255, 255))
        else:
            d.ellipse(p(ex - 15, ey - 9, ex + 15, ey + 9), fill=(232, 230, 226, 255))
            d.ellipse(p(ex - 7, ey - 7, ex + 7, ey + 7), fill=(28, 20, 16, 255))
        d.line(p(ex - 18, ey - 19, ex + 18, ey - 19), fill=hair, width=6 * S)

    # Subtle nose & closed neutral mouth
    d.line(p(210, 148, 203, 178, 216, 180), fill=shade, width=3 * S)
    d.line(p(190, 206, 230, 206), fill=(72, 46, 42, 255) if not is_reveal else (48, 48, 52, 255), width=3 * S)

    return img.resize((420, 680), Image.LANCZOS)


@lru_cache(maxsize=4)
def hand_sprite() -> Image.Image:
    """Ordinary human hand crop resting at door frame."""
    img, d, p = layer(420, 680)
    skin, shade = (164, 124, 96, 255), (124, 88, 64, 255)
    d.line(p(350, 680, 250, 360), fill=skin, width=42 * S)
    d.ellipse(p(205, 295, 292, 385), fill=skin)
    for dx, length in ((-28, 72), (-9, 92), (12, 88), (30, 68)):
        d.line(p(248 + dx, 315, 248 + dx, 315 - length), fill=skin, width=11 * S)
        d.line(p(248 + dx, 315 - length + 10, 248 + dx, 315 - length), fill=shade, width=11 * S)
    return img.resize((420, 680), Image.LANCZOS)


@lru_cache(maxsize=128)
def sudip(scared: bool, blink: bool, mouth: int, variant: int = 0) -> Image.Image:
    """Consistent, grounded early-20s Indian male protagonist (Sudip).

    Natural medium-brown skin, lean-fit build, neat dark short hair, light stubble,
    modern dark charcoal hoodie / navy overshirt, subtle earbuds.
    Zero weird/cartoon/plastic look.
    """
    img, d, p = layer(500, 760)
    skin = (196, 146, 108, 255)
    shade = (156, 110, 78, 255)
    hair = (22, 18, 20, 255)
    brow_col = (24, 18, 18, 255)
    line = (48, 30, 22, 255)

    # Rotate subtle everyday outfits across daily drafts while keeping Sudip instantly recognizable
    hoodie_palette = (
        ((38, 42, 52, 255), (26, 30, 38, 255), (128, 132, 140, 255)),   # Charcoal zip hoodie + grey tee
        ((32, 46, 68, 255), (22, 32, 48, 255), (186, 188, 194, 255)),   # Muted navy overshirt
        ((42, 46, 44, 255), (28, 32, 30, 255), (156, 160, 164, 255)),   # Dark olive-slate hoodie
    )
    outer, inner_dark, tee = hoodie_palette[variant % len(hoodie_palette)]

    # Shoulders / modern hoodie
    d.rounded_rectangle(p(78, 392, 422, 780), 108 * S, fill=outer)
    d.polygon(p(196, 396, 304, 396, 250, 526), fill=tee)
    # Zip & subtle hoodie seams
    d.line(p(250, 526, 250, 760), fill=inner_dark, width=6 * S)
    for side in (-1, 1):
        d.line(p(250 + side * 34, 412, 250 + side * 36, 514), fill=(190, 196, 204, 180), width=4 * S)
        d.line(p(250 + side * 124, 528, 250 + side * 116, 760), fill=inner_dark, width=9 * S)

    # Neck with realistic shadow
    d.rectangle(p(214, 318, 286, 408), fill=shade)
    # Ears + realistic small white earbud
    for ex in (118, 382):
        d.ellipse(p(ex - 20, 186, ex + 20, 252), fill=skin)
        d.ellipse(p(ex - 8, 206, ex + 8, 234), fill=shade)
    d.rounded_rectangle(p(116, 218, 128, 248), 5 * S, fill=(230, 234, 240, 255))

    # Realistic jawline & matte warm skin
    d.ellipse(p(122, 72, 378, 326), fill=skin)
    d.polygon(p(132, 216, 178, 326, 250, 366, 322, 326, 368, 216), fill=skin)
    # Light natural stubble
    d.pieslice(p(144, 224, 356, 362), 18, 162, fill=(78, 56, 44, 55))

    # Neat short-cropped dark hair (realistic silhouette, no spiky anime hair)
    d.pieslice(p(114, 44, 386, 238), 180, 360, fill=hair)
    d.polygon(
        p(118, 152, 134, 96, 190, 62, 258, 54, 328, 72, 374, 110, 382, 158, 366, 176, 344, 124, 290, 112, 220, 118, 156, 132, 134, 172),
        fill=hair,
    )

    # Eyes (grounded, natural proportions — subtle tension when scared)
    for side in (-1, 1):
        ex, ey = 250 + side * 56, 218
        if blink:
            d.arc(p(ex - 28, ey - 10, ex + 28, ey + 10), 10, 170, fill=line, width=6 * S)
        else:
            eh = 23 if scared else 18
            d.ellipse(p(ex - 28, ey - eh, ex + 28, ey + eh), fill=(242, 240, 236, 255), outline=line, width=3 * S)
            look = 4 if scared else 0
            r = 11 if scared else 13
            d.ellipse(p(ex + look - r, ey - r, ex + look + r, ey + r), fill=(46, 28, 18, 255))
            d.ellipse(p(ex + look - r // 2, ey - r // 2, ex + look + r // 2, ey + r // 2), fill=(8, 6, 8, 255))
            d.ellipse(p(ex + look + 3, ey - 6, ex + look + 7, ey - 2), fill=(255, 255, 255, 230))
        lift = 8 if scared else 0
        d.line(p(ex - side * 28, ey - 32 - lift, ex + side * 30, ey - 34), fill=brow_col, width=9 * S)

    # Realistic nose bridge
    d.line(p(250, 224, 240, 272, 258, 276), fill=shade, width=5 * S, joint="curve")

    # Subtle realistic mouth motion (zero goofy open cartoon mouth)
    if mouth > 18 or scared:
        mh = min(14, max(6, mouth // 3))
        d.rounded_rectangle(p(226, 304, 274, 308 + mh), 6 * S, fill=(76, 36, 34, 255), outline=line, width=2 * S)
    else:
        d.line(p(226, 308, 274, 306), fill=line, width=4 * S)

    return img.resize((500, 760), Image.LANCZOS)


def kabir(scared: bool, blink: bool, mouth: int, *args, **kwargs):
    """Compatibility wrapper keeping legacy `def kabir` signature intact while rendering Sudip."""
    return sudip(scared, blink, mouth, *args, **kwargs)


def ghost_spot(scene: str, prog: float, n: int) -> tuple[tuple[int, int], tuple[int, int] | None]:
    if scene == "peephole":
        return (330, 560 + int(6 * math.sin(n / 18))), (420, 680)
    if scene == "phone":
        return (620, 990), (150, 240)
    if scene == "aaina":
        # Subtle lag behind mirror frame in Act 2+
        return (380 + int(8 * math.sin(n / 20)), 610), (360, 580)
    if scene == "cctv":
        return (370 + int(22 * prog), 540), (340, 550)
    return (410 - int(36 * prog), 620 + int(6 * math.sin(n / 16))), (390, 630)


@lru_cache(maxsize=4)
def foreground(scene: str) -> Image.Image | None:
    if scene == "peephole":
        img = Image.new("RGBA", (W, H), (5, 6, 9, 255))
        d = ImageDraw.Draw(img)
        d.ellipse((120, 440, 960, 1280), fill=(0, 0, 0, 0))
        d.ellipse((120, 440, 960, 1280), outline=(146, 120, 72, 235), width=22)
        return img
    if scene == "aaina":
        img = Image.new("RGBA", (W, H), (22, 24, 30, 255))
        d = ImageDraw.Draw(img)
        d.rounded_rectangle((220, 460, 860, 1360), 28, fill=(0, 0, 0, 0))
        d.rounded_rectangle((220, 460, 860, 1360), 28, outline=(112, 118, 126, 255), width=18)
        return img
    return None


def _draw_word_highlight_bar(
    img: Image.Image,
    words: list[str],
    active_idx: int,
    y_center: int = 1360,
    is_recap: bool = False,
) -> None:
    """Render word-by-word synced Hinglish highlight caption bar directly onto frame."""
    if not words:
        return
    d = ImageDraw.Draw(img, "RGBA")
    f_cap = font(56)
    space_w = d.textlength(" ", font=f_cap)
    widths = [d.textlength(w, font=f_cap) for w in words]
    total_w = sum(widths) + space_w * (len(words) - 1)
    if total_w > W - 120:
        f_cap = font(46)
        space_w = d.textlength(" ", font=f_cap)
        widths = [d.textlength(w, font=f_cap) for w in words]
        total_w = sum(widths) + space_w * (len(words) - 1)

    pad_x, pad_y = 32, 20
    box_x0 = max(32, (W - total_w) / 2 - pad_x)
    box_x1 = min(W - 32, (W + total_w) / 2 + pad_x)
    bg_col = (118, 18, 24, 215) if is_recap else (10, 12, 18, 205)
    d.rounded_rectangle((box_x0, y_center - 44 - pad_y, box_x1, y_center + 44 + pad_y), 24, fill=bg_col)

    cx = (W - total_w) / 2
    for idx, (word, ww) in enumerate(zip(words, widths)):
        if idx == active_idx:
            d.rounded_rectangle((cx - 8, y_center - 38, cx + ww + 8, y_center + 38), 14, fill=(242, 198, 72, 240))
            d.text((cx, y_center), word, font=f_cap, fill=(14, 14, 18, 255), anchor="lm")
        else:
            d.text((cx, y_center), word, font=f_cap, fill=(246, 248, 252, 255), anchor="lm")
        cx += ww + space_w


def overlay(
    title: str,
    text: str,
    part: int,
    options: tuple[str, str] | None = None,
    head: str | None = None,
    act: int = 1,
    smart_note: str | None = None,
) -> Image.Image:
    """Top series badge, title/recap header, and optional A/B voting cards."""
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img, "RGBA")

    def put(t: str, y: int, size: int, col):
        d.multiline_text(
            (W / 2, y),
            wrap(d, t, font(size)),
            font=font(size),
            fill=col,
            anchor="ma",
            align="center",
            spacing=16,
            stroke_width=5,
            stroke_fill=(0, 0, 0, 235),
        )

    badge_col = (224, 62, 68, 255) if act == 3 else ((236, 152, 62, 255) if act == 2 else (76, 210, 158, 255))
    put(f"{SERIES_BRAND.upper()}  •  PART {part}", 156, 36, badge_col)
    put(head or title, 224, 70, (255, 255, 255, 255))

    if smart_note:
        d.rounded_rectangle((110, 326, W - 110, 396), 20, fill=(22, 108, 78, 235))
        d.text((W / 2, 361), smart_note, font=font(34), fill=(225, 255, 240, 255), anchor="mm")

    if options:
        for y, letter, opt in zip((460, 668), "AB", options):
            d.rounded_rectangle((74, y, W - 74, y + 172), 34, fill=(18, 22, 36, 240), outline=(92, 104, 134, 210), width=4)
            d.rounded_rectangle((106, y + 28, 222, y + 144), 24, fill=(242, 198, 72, 255))
            d.text((164, y + 86), letter, font=font(78), fill=(12, 14, 20, 255), anchor="mm")
            size = 52
            while size > 28 and d.textlength(opt, font=font(size)) > 700:
                size -= 3
            d.text((600, y + 86), opt, font=font(size), fill=(255, 255, 255, 255), anchor="mm")
        put("A ya B? Comment mein likho!", 876, 46, (108, 228, 178, 255))
    return img


def loudness(wav: str) -> list[float]:
    pcm = array.array(
        "h",
        subprocess.check_output(["ffmpeg", "-v", "error", "-i", wav, "-ac", "1", "-ar", "8000", "-f", "s16le", "-"]),
    )
    step = 8000 // FPS
    vals = [sum(map(abs, pcm[i : i + step])) / step for i in range(0, len(pcm), step)]
    top = max(vals) or 1
    return [v / top for v in vals]


def _make_grain_overlay() -> Image.Image:
    rnd = random.Random(42)
    g = Image.new("RGB", (270, 480))
    px = g.load()
    for y in range(480):
        for x in range(270):
            v = 128 + rnd.randint(-26, 26)
            px[x, y] = (v, v, v)
    return g.resize((W, H), Image.BILINEAR)


def _build_audio_filter(shots: list[dict], total: float) -> tuple[list[str], str]:
    """Build grounded horror SFX bed: room-tone hum, knock-knock hits, heartbeat pulse + ducking."""
    inputs: list[str] = [
        "-f", "lavfi", "-t", f"{total:.2f}", "-i", "anoisesrc=color=brown:amplitude=0.09",   # 2: room tone
        "-f", "lavfi", "-t", f"{total:.2f}", "-i", "sine=frequency=52",                       # 3: low tension sub
    ]
    mix = (
        "[2:a]lowpass=f=420,highpass=f=60,volume=0.35[rt];"
        "[3:a]tremolo=f=1.1:d=0.65,lowpass=f=90,volume=0.28[hb];"
    )
    bed_names = ["[rt]", "[hb]"]
    next_idx = 4
    cursor = 0.0

    for idx, shot in enumerate(shots):
        scene = shot.get("scene", "")
        dur = float(shot.get("dur", 2.0))
        if scene in ("darwaza", "peephole") and idx < len(shots) - 1:
            # Double wooden door knock (knock, knock) at beat start
            for offset in (0.18, 0.56):
                inputs += ["-f", "lavfi", "-t", "0.14", "-i", "anoisesrc=color=pink:amplitude=0.85"]
                delay_ms = int((cursor + offset) * 1000)
                mix += f"[{next_idx}:a]bandpass=f=240:width_type=h:w=180,afade=t=out:st=0.01:d=0.12,adelay={delay_ms}:all=1,volume=1.1[k{next_idx}];"
                bed_names.append(f"[k{next_idx}]")
                next_idx += 1
        elif scene in ("cctv", "phone") and idx % 2 == 1:
            # Subtle digital glitch pulse
            inputs += ["-f", "lavfi", "-t", "0.18", "-i", "sine=frequency=1180"]
            delay_ms = int((cursor + min(0.35, dur * 0.25)) * 1000)
            mix += f"[{next_idx}:a]volume=0.06,afade=t=out:st=0.02:d=0.15,adelay={delay_ms}:all=1[g{next_idx}];"
            bed_names.append(f"[g{next_idx}]")
            next_idx += 1
        cursor += dur

    # Mix SFX bed then duck it cleanly beneath Hindi narration via sidechaincompress
    mix += f"{''.join(bed_names)}amix=inputs={len(bed_names)}:duration=longest:normalize=0[sfx_raw];"
    mix += (
        "[1:a]asplit=2[vox_main][vox_sc];"
        "[sfx_raw][vox_sc]sidechaincompress=threshold=0.04:ratio=6:attack=25:release=260[sfx_ducked];"
        "[vox_main][sfx_ducked]amix=inputs=2:duration=longest:normalize=0,loudnorm=I=-14:TP=-1.5:LRA=11[a]"
    )
    return inputs, mix


def render(shots: list[dict], voice: str, out: str, caption_cues: list[dict] | None = None) -> None:
    """Render 1080x1920 vertical found-footage reel with ducked SFX, Sudip POV, and word-highlight captions."""
    levels = loudness(voice)
    total = sum(float(x["dur"]) for x in shots)
    sfx_inputs, mix = _build_audio_filter(shots, total)
    inputs = ["-i", voice, *sfx_inputs]

    ff = subprocess.Popen(
        [
            "ffmpeg", "-v", "error", "-y",
            "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
            *inputs,
            "-filter_complex", mix,
            "-map", "0:v", "-map", "[a]",
            "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-ar", "48000", "-movflags", "+faststart",
            "-t", f"{total:.2f}", out,
        ],
        stdin=subprocess.PIPE,
    )

    grain = _make_grain_overlay()
    rnd = random.Random(7)
    n = 0
    end = 0.0

    for i, shot in enumerate(shots):
        act = int(shot.get("act", 1))
        ts = shot.get("ts", f"02:{14 + i:02d}:09 AM")
        bg = background(shot["scene"], shot.get("ph", ""), act=act, ts=ts)
        fg = foreground(shot["scene"])
        cue = caption_cues[i] if caption_cues and i < len(caption_cues) else None
        end += float(shot["dur"])
        first = n

        while n < round(end * FPS):
            global_t = n / FPS
            t = (n - first) / FPS
            prog = min(1.0, t / max(0.01, float(shot["dur"])))
            img = bg.copy()
            d = ImageDraw.Draw(img, "RGBA")

            if shot["scene"] == "darwaza":
                # Subtle controlled door crack widen in Act 2-3
                crack = int(4 + (32 if act == 1 else 96) * prog)
                d.rectangle((230, 500, 230 + crack, 1500), fill=(215, 185, 128, 70 if act < 3 else 45))

            if shot["scene"] == "phone":
                pulse = int(20 + 18 * math.sin(n / 5))
                d.rectangle((460, 650, 980, 1420), fill=(110, 155, 255, pulse))

            who = shot.get("who", "none")
            if who != "none":
                (gx, gy), size = ghost_spot(shot["scene"], prog, n)
                if who == "hand":
                    sp = hand_sprite().copy()
                elif who == "shadow":
                    sp = entity_sprite(shot.get("role", "neighbor"), act=act, revealed=False).copy()
                    sp = ImageOps.colorize(sp.convert("L"), black=(4, 4, 8), white=(18, 18, 24)).convert("RGBA")
                    sp.putalpha(135)
                else:
                    revealed = bool(act == 3 and prog > 0.25)
                    sp = entity_sprite(shot.get("role", "neighbor"), act=act, revealed=revealed).copy()

                if size:
                    sp = sp.resize(size, Image.LANCZOS)
                fade = (1.0 if prog > 0.45 else 0.0) if shot["scene"] == "phone" else min(1.0, prog * 1.8)
                sp.putalpha(sp.getchannel("A").point(lambda v: int(v * fade)))
                # Slow unnatural head shift on Act 3 reveal
                drift_x = int(math.sin(n / 14) * (10 if act == 3 else 3))
                img.paste(sp, (gx + drift_x, gy), sp)

            if fg:
                img.paste(fg, (0, 0), fg)

            # Grounded Sudip foreground reaction (visible outside pure CCTV/peephole POV)
            if shot["scene"] not in ("cctv", "peephole"):
                level = levels[n] if n < len(levels) else 0
                micro_shake = rnd.randint(-4, 4) if who != "none" and t < 0.45 else 0
                k = kabir(who != "none" and act >= 2, n % 78 < 4, int(level * 12) * 5, variant=int(shot.get("variant", 0)))
                img.paste(k, (-30 + micro_shake, 1185 + int(4 * math.sin(n / 12))), k)

            # Act 3 desaturated cold color shift
            if act == 3 and not shot.get("red"):
                gray = img.convert("L").convert("RGB")
                img = Image.blend(img, gray, 0.42)

            # Red-tinted losing-option consequence branch on Parts 2-5
            if shot.get("red"):
                img = Image.blend(img, Image.new("RGB", (W, H), (112, 8, 16)), 0.42)

            # Realistic subtle film grain + handheld micro-zoom
            img = Image.blend(img, grain, 0.09 if act < 3 else 0.14)
            z = 1.0 + 0.06 * (prog if i % 2 == 0 else 1.0 - prog)
            cw, ch = W / z, H / z
            img = img.resize((W, H), Image.BILINEAR, box=((W - cw) / 2, (H - ch) * 0.55, (W + cw) / 2, (H - ch) * 0.55 + ch))

            # Top header / A-B card overlay
            img.paste(shot["text"], (0, 0), shot["text"])

            # Live word-by-word synced Hinglish highlight caption bar
            if cue and not shot.get("is_options"):
                for phrase in cue.get("phrases", []):
                    if phrase["start"] <= global_t <= phrase["end"]:
                        words = [w["word"] for w in phrase["words"]]
                        act_idx = 0
                        for wi, w in enumerate(phrase["words"]):
                            if w["start"] <= global_t <= w["end"]:
                                act_idx = wi
                                break
                        _draw_word_highlight_bar(img, words, act_idx, y_center=1150, is_recap=bool(shot.get("red")))
                        break

            # Subtle tubelight flicker (NOT cheesy bright lightning flash)
            if act >= 2 and i and (0.04 < t < 0.09):
                img = Image.blend(img, Image.new("RGB", (W, H), (8, 10, 14)), 0.42)

            if ff.stdin:
                ff.stdin.write(img.tobytes())
            n += 1

    if ff.stdin:
        ff.stdin.close()
    if ff.wait():
        raise SystemExit("FFmpeg render fail hua")


def timings(wav: str, weights: list[int]) -> list[float]:
    """Align visual shot cuts to natural silence pauses in Hindi voiceover."""
    dur = float(
        subprocess.check_output(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", wav]
        )
    )
    log = subprocess.run(
        ["ffmpeg", "-i", wav, "-af", "silencedetect=n=-35dB:d=0.35", "-f", "null", "-"],
        capture_output=True,
        text=True,
    ).stderr
    starts = [float(x) for x in re.findall(r"silence_start: ([\d.]+)", log)]
    ends = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", log)]
    pauses = [(a + b) / 2 for a, b in zip(starts, ends)]
    total_w = sum(weights) or 1
    cuts = [0.0]
    for i in range(1, len(weights)):
        guess = dur * sum(weights[:i]) / total_w
        near = [p for p in pauses if p > cuts[-1] + 0.9 and abs(p - guess) < 2.5]
        cuts.append(min(near, key=lambda p: abs(p - guess)) if near else max(guess, cuts[-1] + 0.5))
    cuts.append(dur)
    return [b - a for a, b in zip(cuts, cuts[1:])]


def video(
    n: int,
    s: dict[str, Any],
    out: str,
    thumb_out: str | None = None,
    caption_out: str | None = None,
    variant: int = 0,
) -> dict[str, Any]:
    """Produce reel MP4, synced caption JSON/SRT, and Act-aware vertical thumbnail."""
    lines, r, role = s["lines"], s.get("recap"), normalize_entity_role(s.get("entity_role") or s.get("villain"))
    act = int(s.get("act") or act_for_part(n))
    question = f"आप बताओ सुदीप क्या करे। ए, {s['a']}। या बी, {s['b']}?"
    intro: list[tuple] = []

    if r:
        said = {"A": "ए", "B": "बी"}
        head = f"Agar {r['other']} chunte to..."
        intro = [
            (
                f"अगर सुदीप {said[r['other']]} चुनता, तो। {r['fate']} कहानी यहीं ख़त्म हो जाती।",
                r["fate_h"],
                head,
                "corridor",
                "entity",
                True,
                "",
                None,
            ),
            (
                f"अच्छा हुआ, {said[r['choice']]} चुना गया। यही स्मार्ट फ़ैसला था।",
                r["smart_note_h"],
                None,
                "darwaza",
                "none",
                False,
                "",
                r["smart_note_h"],
            ),
        ]

    body = [
        (line, s["hl"][i], None, s["scenes"][i], s["who"][i], False, s["ph"][i], None)
        for i, line in enumerate(lines)
    ]
    last_scene = body[-1][3] if body[-1][3] not in ("phone",) else "darwaza"
    parts = intro + body + [(question, f"A: {s['a_h']} | B: {s['b_h']}", None, last_scene, "entity", False, "", None)]

    voice_file = f"voice_{variant + 1}.wav"
    speak(" ".join(x[0] for x in parts), voice_file)
    durs = timings(voice_file, [max(4, len(x[0])) for x in parts])

    cursor = 0.0
    caption_segments = []
    shots = []
    for i, (dur, (_, screen, head, scene, who, red, ph, smart_note)) in enumerate(zip(durs, parts)):
        is_options = i == len(parts) - 1
        caption_segments.append(
            {
                "start": cursor,
                "end": cursor + dur,
                "dur": dur,
                "screen_text": screen,
                "scene": scene,
                "is_recap": red,
                "is_options": is_options,
            }
        )
        shots.append(
            {
                "dur": dur,
                "scene": scene,
                "who": who,
                "red": red,
                "ph": ph,
                "role": role,
                "act": act,
                "variant": variant,
                "is_options": is_options,
                "ts": f"02:{14 + i:02d}:{(9 + variant * 13) % 60:02d} AM",
                "text": overlay(
                    s["title"],
                    screen,
                    n,
                    (s["a_h"], s["b_h"]) if is_options else None,
                    head,
                    act=act,
                    smart_note=smart_note,
                ),
            }
        )
        cursor += dur

    caption_track = build_caption_track(caption_segments, s["title"], n, (s["a_h"], s["b_h"]))
    if caption_out:
        srt_path = re.sub(r"\.json$", ".srt", caption_out)
        save_caption_bundle(caption_track, caption_out, srt_path)

    render(shots, voice_file, out, caption_cues=caption_track["cues"])

    if thumb_out:
        generate_thumbnail(
            out_path=thumb_out,
            title=s["title"],
            part_num=n,
            act=act,
            hook_text=s.get("hook_h") or s["title"],
            timestamp=f"02:{14 + variant:02d}:09 AM",
            font_path=FONT,
            sudip_img=sudip(act >= 2, False, 0, variant=variant) if act < 3 else None,
        )

    return caption_track


def post(url: str, caption: str, cover_url: str | None = None) -> str:
    """Publish a Reel via Instagram Graph API v25.0."""
    return InstagramReelsPublisher(IG_ID, IG_TOKEN).publish_reel(url, caption, cover_url=cover_url)


def save(state: dict[str, Any]) -> None:
    state["updated_at"] = _iso_now()
    with open("state.json", "w", encoding="utf-8") as fh:
        json.dump(state, fh, ensure_ascii=False, indent=2)


def check_tokens(out_path: str = "token_status.json") -> dict[str, Any]:
    report = inspect_token_health()
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump(report, fh, ensure_ascii=False, indent=2)
    print("Token health:", json.dumps(report, ensure_ascii=False))
    return report


def _build_post_caption(d: dict[str, Any]) -> str:
    smart = ""
    if d.get("recap") and d["recap"].get("choice"):
        smart = f"\n(Last part: Option {d['recap']['choice']} jeeta — smarter choice!)"
    return (
        f"{SERIES_BRAND} | {d['title']} - Part {d['n']}{smart}\n"
        f"{d.get('hook_h', '')}\n"
        f"A: {d.get('a_h', d.get('a', ''))} | B: {d.get('b_h', d.get('b', ''))}\n"
        "Comment A ya B! #SudipKiRaat #HindiHorror #RealHorror #FoundFootage #HorrorReels"
    )


def make(part: int = 0, count: int = 3) -> None:
    """Generate daily batch (default 3 distinct drafts at 9:00 IST) with thumbnails & captions."""
    state = load()
    if part:
        state["part"] = part - 1  # test-only override; never saved to state.json
    count = max(1, min(3, int(count or 3)))
    choice, votes = vote(state)
    n = state["part"] % 5 + 1
    act = act_for_part(n)
    token_health = check_tokens("token_status.json")
    print(f"{SERIES_BRAND} | Part {n} (Act {act}), drafts={count}, votes={votes}, winner={choice}")

    drafts = []
    for idx in range(count):
        draft_id = idx + 1
        arc = REAL_HORROR_ARCS[idx % len(REAL_HORROR_ARCS)]
        style = f"{arc['name']} — {arc['hook_style']}"
        s = story(state, choice, style, variant=idx)
        video_file = f"video{draft_id}.mp4"
        thumb_file = f"thumb{draft_id}.jpg"
        captions_file = f"captions{draft_id}.json"

        caption_track = video(n, s, video_file, thumb_out=thumb_file, caption_out=captions_file, variant=idx)
        draft_entry = {
            "id": draft_id,
            "base": state["part"],
            "n": n,
            "act": act,
            "act_label": s["act_label"],
            "arc_id": arc["id"],
            "arc_name": arc["name"],
            "style": style,
            "protagonist": PROTAGONIST_NAME,
            "title": s["title"],
            "hook_h": s["hook_h"],
            "lines": s["lines"],
            "hl": s["hl"],
            "a": s["a"],
            "b": s["b"],
            "a_h": s["a_h"],
            "b_h": s["b_h"],
            "recap": s["recap"],
            "villain": s["villain"],
            "entity_role": s["entity_role"],
            "entity_profile": s["entity_profile"],
            "character_lock": s["character_lock"],
            "video_prompts": s["video_prompts"],
            "video_file": video_file,
            "thumb_file": thumb_file,
            "captions_file": captions_file,
            "duration": caption_track["duration"],
            "votes": state.get("last_votes"),
            "generated_at": _iso_now(),
        }
        draft_entry["post_caption"] = _build_post_caption(draft_entry)
        drafts.append(draft_entry)

    payload = {
        "schema_version": 2,
        "series": SERIES_BRAND,
        "protagonist": PROTAGONIST_NAME,
        "generated_at": _iso_now(),
        "part": n,
        "act": act,
        "token_health": token_health,
        "drafts": drafts,
    }
    # Write array inside drafts.json? Wait: keep wrapper object supported by index.html v2
    with open("drafts.json", "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=2)


def _load_drafts_list(path: str = "drafts.json") -> list[dict[str, Any]]:
    with open(path, encoding="utf-8") as fh:
        raw = json.load(fh)
    if isinstance(raw, list):
        return raw
    return list(raw.get("drafts") or [])


def publish(pick: int, url: str, platform: str = "instagram", thumb_url: str | None = None) -> None:
    """Publish reviewed draft to Instagram Reels, Facebook Page ('Sudip Ki Raat'), YouTube Shorts, or all."""
    state = load()
    drafts = _load_drafts_list("drafts.json")
    d = next(x for x in drafts if int(x["id"]) == int(pick))
    if d["base"] != state["part"]:
        raise SystemExit("Ye draft purana ya test wala hai (is part ki video already upload ho chuki). Naya draft banao.")

    caption = d.get("post_caption") or _build_post_caption(d)
    plat = (platform or "instagram").strip().lower()
    targets = ["instagram", "facebook", "youtube"] if plat == "all" else [plat]
    published_map = state.setdefault("published", {"instagram": [], "facebook": [], "youtube": []})
    results: dict[str, str] = {}

    for target in targets:
        if target == "instagram":
            mid = post(url, caption, cover_url=thumb_url)
            state["media_id"] = mid
            results["instagram"] = mid
            published_map.setdefault("instagram", []).append({"part": d["n"], "id": mid, "at": _iso_now()})
        elif target == "facebook":
            fb = FacebookPagePublisher()
            fid = fb.publish_video(url, caption, title=f"{SERIES_BRAND} - {d['title']} (Part {d['n']})")
            results["facebook"] = fid
            published_map.setdefault("facebook", []).append({"part": d["n"], "id": fid, "at": _iso_now()})
        elif target == "youtube":
            yt = YouTubeShortsPublisher()
            local_mp4 = d.get("video_file") or f"video{pick}.mp4"
            yid = yt.publish_short(local_mp4, f"{d['title']} | Part {d['n']}", caption)
            results["youtube"] = yid
            published_map.setdefault("youtube", []).append({"part": d["n"], "id": yid, "at": _iso_now()})
        else:
            raise SystemExit(f"Unsupported platform: {target}")

    # Persist sequel chaining & losing-branch consequence state
    if d.get("recap"):
        state["losing_branch"] = d["recap"]
    state["part"] = state["part"] + 1
    state["a"] = d["a"]
    state["b"] = d["b"]
    state["a_h"] = d.get("a_h", d["a"])
    state["b_h"] = d.get("b_h", d["b"])
    state["history"] = (state.get("history", []) + [" ".join(d["lines"])])[-5:]
    state["titles"] = (state.get("titles", []) + [d["title"]])[-30:]

    if state["part"] % 5:
        state["style"] = d["style"]
        state["villain"] = d.get("entity_role") or d["villain"]
        state["entity_profile"] = d.get("entity_profile") or ENTITY_ROLE_LABELS["neighbor"]
    else:
        # 5-part series complete; next run starts a fresh case
        for key in ("style", "villain", "entity_profile", "losing_branch"):
            state.pop(key, None)

    state["token_health"] = check_tokens("token_status.json")
    save(state)
    print("Published:", json.dumps(results))


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "make"
    if cmd == "make":
        part_arg = int(sys.argv[2]) if len(sys.argv) > 2 and sys.argv[2].isdigit() else 0
        count_arg = int(sys.argv[3]) if len(sys.argv) > 3 and sys.argv[3].isdigit() else 3
        make(part_arg, count_arg)
    elif cmd == "post":
        pick_arg = int(sys.argv[2])
        url_arg = sys.argv[3]
        plat_arg = sys.argv[4] if len(sys.argv) > 4 else "instagram"
        thumb_arg = sys.argv[5] if len(sys.argv) > 5 else None
        publish(pick_arg, url_arg, plat_arg, thumb_arg)
    elif cmd == "check-tokens":
        check_tokens()
    else:
        raise SystemExit(f"Unknown command: {cmd}")
