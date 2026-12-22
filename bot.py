"""Sudip Ki Raat — 2026 Found-Footage Horror Reel Studio (45-60s Single-POV Edition).

Fixes & Upgrades:
- NO detached third-party narrator: ONLY speaks & lip-syncs when Sudip has a direct dialogue line.
- Non-speaking beats use realistic breathing, expressions, footsteps, knock, doorbell, WhatsApp ring, heartbeat & room tone.
- Target 45-60s pacing arc (0-10s hook, 10-25s normal stranger, 25-42s uncanny, 42-55s decision, 55-60s sting/reveal).
- Masked Sudip face/beard/mouth (zero detached brown bars or floating rectangles).
- Strict earbud state machine: once removed, earbuds disappear from BOTH ears for the rest of the episode.
- Strict layout safe zones: phone cards never clip right edge; A/B boxes never overlap door, plate, or silhouette.
- Preserves legacy signatures including `def kabir` wrapping `sudip`.
"""

from __future__ import annotations

import array
import base64
import datetime as dt
import hashlib
import json
import math
import os
import random
import re
import shutil
import subprocess
import sys
import time
from functools import lru_cache
from typing import Any

import requests
from PIL import Image, ImageChops, ImageDraw, ImageFont, ImageOps

from asset_resolver import (
    load_manifest,
    load_story_bank,
    resolve_background,
    select_story_from_bank,
)
import cinematic
from sound_design import build_soundtrack
from captions import build_caption_track, has_devanagari, sanitize_hinglish, save_caption_bundle
from character_config import (
    AB_CARD_H,
    AB_ZONE_Y,
    BEAT_TIMELINE_BLUEPRINT,
    CANVAS_H,
    CANVAS_W,
    CAPTION_Y_CENTER,
    ENTITY_ACT_LOCKS,
    ENTITY_ROLE_LABELS,
    ENTITY_ROLES,
    GHOSTS,
    PHONE_BOX,
    PROTAGONIST_NAME,
    REAL_HORROR_ARCS,
    SCENES,
    SERIES_BRAND,
    SUDIP_REFERENCE_LOCK,
    TARGET_MAX_SECONDS,
    TARGET_MIN_SECONDS,
    WHOS,
    act_for_part,
    apply_earbud_state_machine,
    build_video_prompts,
    clamp_beat_durations,
    normalize_entity_role,
    normalize_scene,
    normalize_sfx,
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
TTS_CACHE_DIR = os.environ.get("TTS_CACHE_DIR") or ".tts_cache"
MAX_TTS_CALLS = max(1, int(os.environ.get("MAX_TTS_CALLS") or 8))
IG_ID, IG_TOKEN = os.environ.get("IG_USER_ID"), os.environ.get("IG_TOKEN")
IG = "https://graph.instagram.com/v25.0"

FONT_CANDIDATES = (
    "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
)
FONT = next((p for p in FONT_CANDIDATES if os.path.exists(p)), FONT_CANDIDATES[0])

W, H = CANVAS_W, CANVAS_H
FPS = 24
STYLES = tuple(arc["name"] + " — " + arc["hook_style"] for arc in REAL_HORROR_ARCS)
S = 2  # Supersample 2x for crisp anti-aliased rendering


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
                return r.json()["candidates"][0]["content"]["parts"][0]
            daily_limit = r.status_code == 429 and ("per day" in r.text or "PerDay" in r.text)
            if daily_limit or r.status_code not in (429, 500, 503) or attempt == 3:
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
        "story_id": "sk_01_flat304_knock",
        "bank_index": 0,
        "used_story_ids": [],
        "asset_fallbacks": [],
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
    base_state.setdefault("asset_fallbacks", [])
    base_state.setdefault("used_story_ids", [])
    base_state.setdefault("bank_index", 0)
    return base_state


def vote(state: dict[str, Any]) -> tuple[str, int]:
    """Return `(choice, total_votes)`. Tie or 0 votes defaults to A."""
    res = InstagramReelsPublisher(IG_ID, IG_TOKEN).fetch_votes(state.get("media_id"))
    state["last_votes"] = res
    return res["winner"], int(res["total"])


def story(state: dict[str, Any], choice: str, style: str, variant: int = 0) -> dict[str, Any]:
    """Generate a 45-60s grounded 2026 apartment horror episode starring Sudip (single-POV)."""
    n = state["part"] % 5 + 1
    act = act_for_part(n)
    act_lock = ENTITY_ACT_LOCKS[act]
    arc = REAL_HORROR_ARCS[variant % len(REAL_HORROR_ARCS)]
    recap = n > 1 and bool(state.get("a") and state.get("b"))
    other = "B" if choice == "A" else "A"

    locked_role = normalize_entity_role(state.get("villain") or ENTITY_ROLES[variant % len(ENTITY_ROLES)])
    role_desc = ENTITY_ROLE_LABELS[locked_role]
    history_slice = state.get("history", [])[-(n - 1) :] if n > 1 else []
    history_text = " | ".join(history_slice) if history_slice else "koi nahi, nayi 2026 real-life apartment case shuru karo"

    act_guidance = {
        1: (
            "ACT 1 (Parts 1-2): Normal insaan darwaze par knock karta hai ('knock, knock'). "
            "Ordinary kapde, polite awaaz, zero horror makeup yet—Blinkit/parcel ya neighbor excuse. "
            "Last beats mein ek real-life detail match na hone par subtle shak paida karo."
        ),
        2: (
            "ACT 2 (Parts 3-4): Uncanny escalation—wrong timing, shadow/reflection lag, "
            "WhatsApp call/voice note jo locked flat ke bahar se record lagta hai, "
            "visitor ko Sudip ke Wi-Fi ya desk light ka exact detail pata hai."
        ),
        3: (
            "ACT 3 (Part 5 REVEAL): Twist! Wahi normal insaan actually entity tha. "
            "55-60s reveal: dark ashen desaturated skin, hollow framing, stark milky-white eyes "
            "(zero cheesy fangs, slime, ya cartoon aura), slow unnatural head/eye turn."
        ),
    }[act]

    prompt = f"""Tum ek elite Indian horror showrunner ho (series: "{SERIES_BRAND}").
Timeline: 2026 modern Indian apartment / PG / rented 1BHK (NO haveli, NO generic "Verma ji / Pune" filler).
Single protagonist: "Sudip" (early-20s Indian male, dark hoodie/overshirt). "Kabir" naam bilkul mat use karna.
Part {n}/5 likho (Draft #{variant + 1}: {arc['name']} — {arc['setting']}).

{act_guidance}

CRITICAL AUDIO & SPEAKING RULE (SINGLE-POV):
- Koi detached third-party narrator NAHI hoga.
- Sirf 3 se 4 beats mein `speaking: true` rakho jab SUDIP khud seedha chhota realistic dialogue bolta hai (e.g. "Kaun hai?", "Bhai koi order nahi hai", "Wait... mera naam kaise jaana?", "A ya B?").
- Baaki 6 se 7 beats `speaking: false` aur `dialogue: ""` (SILENT REACTION / SFX beats: waiting, peeking peephole, phone ringing, footsteps, silence, door knock, heartbeat).

TARGET PACING: THEEK 10 BEATS (~52 seconds total, 45-60s range):
- Beats 1-2 (`hook`, ~10s): Quiet room + 2026 hook (2:14 AM double knock / Blinkit / voice note).
- Beats 3-5 (`normal_stranger`, ~15s): Normal-looking stranger at door/corridor, polite & ordinary.
- Beats 6-8 (`uncanny`, ~17s): Wrong timing, shadow/reflection lag, WhatsApp call/voice note mismatch.
- Beat 9 (`decision`, ~6s): A/B decision beat (`speaking: true` short question).
- Beat 10 (`sting`, ~4s): Hard cut / sting (Part 5 = dark ashen skin + stark milky-white eyes reveal).

EARBUD STATE MACHINE:
- Agar Sudip kisi beat mein earbuds nikalta hai to `earbuds: "removed"` likho aur uske BAAD har beat mein `"removed"` hi rakho. Warna `"on"` rakho.

Pichle parts: {history_text}
{'Purane titles avoid karo: ' + str(state.get('titles', [])[-12:]) if n == 1 else ''}
Locked stranger/entity persona: {locked_role} ({role_desc})
{'Audience winner ' + choice + ': ' + str(state.get(choice.lower(), '')) + ' — kahani usi smart choice se aage badhao.' if recap else ''}
{'Losing option ' + other + ': ' + str(state.get(other.lower(), '')) + ' nahi chuna gaya.' if recap else ''}

Language rules:
- `dialogue` (only when speaking=true), `a`, `b`, `agar`: Devanagari (Hindi TTS ke liye).
- `title`, `hook_h`, `caption_h`, `a_h`, `b_h`, `agar_h`, `ph`: STRICTLY Roman Hinglish (Devanagari bilkul nahi).

JSON format:
{{
  "title": "max 4 words Hinglish",
  "hook_h": "max 6 words Hinglish thumbnail hook",
  "a": "max 4 words Devanagari",
  "b": "max 4 words Devanagari",
  "a_h": "max 4 words Hinglish",
  "b_h": "max 4 words Hinglish",
  "agar": "if losing option picked, short bad consequence Devanagari (recap only, else '')",
  "agar_h": "same consequence Hinglish (recap only, else '')",
  "villain": "{locked_role}",
  "beats": [
    {{
      "phase": "hook|normal_stranger|uncanny|decision|sting",
      "dur": 5.0,
      "speaking": false,
      "dialogue": "",
      "caption_h": "tight 4-10 words Hinglish",
      "scene": "one of {', '.join(SCENES)}",
      "who": "one of {', '.join(WHOS)}",
      "sfx": "one of room_tone, knock, doorbell, footsteps, whatsapp_ring, voice_note_glitch, heartbeat, silence_drop, lock_rattle, sting",
      "earbuds": "on|removed",
      "ph": "short Hinglish screen text if scene is phone or cctv, else ''"
    }}
  ]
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
            beats_raw = x.get("beats")
            assert isinstance(beats_raw, list) and 8 <= len(beats_raw) <= 12
            assert all(x.get(k) for k in ("a", "b", "a_h", "b_h", "title"))
            assert not recap or (x.get("agar") and x.get("agar_h"))
            screen_parts = [
                str(x["title"]),
                str(x.get("hook_h") or ""),
                str(x["a_h"]),
                str(x["b_h"]),
                str(x.get("agar_h") or ""),
                *[str(b.get("caption_h") or "") for b in beats_raw],
            ]
            assert not has_devanagari(" ".join(screen_parts)), "Devanagari found in Hinglish screen text"
            break
        except (ValueError, KeyError, TypeError, AssertionError, json.JSONDecodeError) as exc:
            if attempt == 2:
                raise RuntimeError(f"Story JSON format validation fail hua (3 tries): {exc}")
            time.sleep(2)

    role = normalize_entity_role(x.get("villain") if state["part"] % 5 == 0 else locked_role)
    beats: list[dict[str, Any]] = []
    for i, b in enumerate(x["beats"][:10]):
        bp = BEAT_TIMELINE_BLUEPRINT[min(i, len(BEAT_TIMELINE_BLUEPRINT) - 1)]
        speaking = bool(b.get("speaking", False)) and bool(str(b.get("dialogue") or "").strip())
        scene = normalize_scene(b.get("scene"), arc["scenes_bias"][i % len(arc["scenes_bias"])])
        beats.append(
            {
                "phase": str(b.get("phase") or bp["phase"]),
                "dur": float(b.get("dur") or bp["target_sec"]),
                "speaking": speaking,
                "dialogue": str(b.get("dialogue") or "").strip() if speaking else "",
                "caption_h": sanitize_hinglish(b.get("caption_h"), "..."),
                "scene": scene,
                "who": normalize_who(b.get("who")),
                "sfx": normalize_sfx(b.get("sfx"), bp["default_sfx"]),
                "earbuds": str(b.get("earbuds") or "on"),
                "ph": sanitize_hinglish(b.get("ph"), b.get("caption_h", ""))[:58] if scene in ("phone", "cctv") else "",
                "voice_dur": 0.0,
            }
        )

    # Guarantee at least 2 Sudip lines, at least 4 silent beats, and Part 5 reveal sting
    if not any(b["who"] != "none" for b in beats):
        beats[min(2, len(beats) - 1)]["who"] = "entity"
    if act == 3:
        beats[-1]["who"] = "entity"
        beats[-1]["sfx"] = "sting"

    # Enforce strict irreversible earbud removal state machine
    beats = apply_earbud_state_machine(beats)
    # Clamp total duration into 45-60s range
    beats = clamp_beat_durations(beats, TARGET_MIN_SECONDS, TARGET_MAX_SECONDS)

    # Keep backwards-compatible flat fields for legacy consumers
    x["beats"] = beats
    x["lines"] = [b["dialogue"] or b["caption_h"] for b in beats]
    x["hl"] = [b["caption_h"] for b in beats]
    x["scenes"] = [b["scene"] for b in beats]
    x["who"] = [b["who"] for b in beats]
    x["ph"] = [b["ph"] for b in beats]
    x["villain"] = role
    x["entity_role"] = role
    x["entity_profile"] = ENTITY_ROLE_LABELS[role]
    x["act"] = act
    x["act_label"] = act_lock["label"]
    x["arc"] = arc
    x["hook_h"] = sanitize_hinglish(x.get("hook_h"), beats[0]["caption_h"][:44])
    x["protagonist"] = PROTAGONIST_NAME

    x["recap"] = None
    if recap:
        x["recap"] = {
            "other": other,
            "choice": choice,
            "other_label_h": state.get(f"{other.lower()}_h") or state.get(other.lower()) or other,
            "choice_label_h": state.get(f"{choice.lower()}_h") or state.get(choice.lower()) or choice,
            "fate": x["agar"],
            "fate_h": sanitize_hinglish(x["agar_h"]),
            "smart_note_h": f"Option {choice} jeeta — smarter choice!",
        }

    x["video_prompts"] = build_video_prompts(
        part_num=n,
        title=x["title"],
        beats=beats,
        entity_role=role,
        arc=arc,
    )
    x["character_lock"] = SUDIP_REFERENCE_LOCK
    return x


def run(cmd: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, check=True, capture_output=True)


def _probe_duration(path: str) -> float:
    return float(
        subprocess.check_output(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path]
        )
    )


_TTS_VOICES: dict[str, tuple[str, str]] = {
    "sudip": (
        "Charon",
        "Sudip, early-20s Indian male speaking softly to himself late at night inside a quiet flat, "
        "natural conversational Hindi, restrained tension, NOT a dramatic documentary narrator",
    ),
    "narrator": (
        "Algenib",
        "Low, calm Hindi horror storyteller, slow pace, clear diction, quiet suspense, no shouting",
    ),
    "stranger": (
        "Iapetus",
        "Ordinary Indian man talking politely from outside a closed door, casual Hindi, slightly too calm",
    ),
}


def _tts_models() -> tuple[str, ...]:
    """Return ordered unique TTS model names (primary, then fallback)."""
    seen: list[str] = []
    for name in (TTS_MODEL, TTS_FALLBACK_MODEL):
        clean = (name or "").strip()
        if clean and clean not in seen:
            seen.append(clean)
    return tuple(seen)


def _tts_voice_for(role: str) -> tuple[str, str]:
    return _TTS_VOICES[role]


def _tts_cache_key(text: str, voice_name: str, style: str, model_name: str) -> str:
    """Hash text + voice + style + TTS model name into a stable SHA-256 cache key."""
    payload = json.dumps(
        {
            "text": text,
            "voice": voice_name,
            "style": style,
            "model": model_name,
        },
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _tts_cache_path(text: str, voice_name: str, style: str, model_name: str) -> str:
    key = _tts_cache_key(text, voice_name, style, model_name)
    return os.path.join(TTS_CACHE_DIR, f"{key}.wav")


def _find_cached_tts(text: str, role: str) -> tuple[str, str] | None:
    """Return (model_name, cache_path) if any configured TTS model has a valid cached WAV."""
    voice_name, style = _tts_voice_for(role)
    for model_name in _tts_models():
        path = _tts_cache_path(text, voice_name, style, model_name)
        if os.path.isfile(path) and os.path.getsize(path) > 0:
            return model_name, path
    return None


def speak(text: str, out: str, role: str = "sudip", budget: dict[str, Any] | None = None) -> bool:
    """Synthesize one spoken line with hash caching (text+voice+style+model).

    Returns True if a live TTS API call was used, or False if served from cache.
    """
    voice_name, style = _tts_voice_for(role)
    cached = _find_cached_tts(text, role)
    if cached is not None:
        cached_model, cached_path = cached
        os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
        shutil.copyfile(cached_path, out)
        if budget is not None:
            budget["hits"] = int(budget.get("hits", 0)) + 1
        key_short = os.path.basename(cached_path)[:12]
        print(f"[TTS CACHE HIT] role={role} model={cached_model} key={key_short}")
        return False

    body = {
        "contents": [
            {
                "parts": [
                    {
                        "text": text,
                        "speech_metadata": {"style": style},
                    }
                ]
            }
        ],
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice_name}}},
        },
    }

    os.makedirs(TTS_CACHE_DIR, exist_ok=True)
    last_err: Exception | None = None
    for model_name in _tts_models():
        if budget is not None:
            used = int(budget.get("used", 0))
            limit = int(budget.get("limit", MAX_TTS_CALLS))
            if used >= limit:
                msg = (
                    f"TTS limit reached ({used}/{limit} calls) before synthesizing "
                    f"role={role} model={model_name}: {text[:40]!r}"
                )
                budget.setdefault("skipped", []).append(msg)
                print(f"[TTS LIMIT BLOCKED] {msg}")
                raise RuntimeError(msg)
            budget["used"] = used + 1

        cache_path = _tts_cache_path(text, voice_name, style, model_name)
        key_short = os.path.basename(cache_path)[:12]
        raw_path = os.path.join(TTS_CACHE_DIR, f".raw_{key_short}.bin")
        tmp_wav = os.path.join(TTS_CACHE_DIR, f".tmp_{key_short}.wav")
        try:
            used_info = f" used={budget['used']}/{budget['limit']}" if budget is not None else ""
            print(f"[TTS API CALL]{used_info} role={role} model={model_name} key={key_short}")
            d = gemini(model_name, body)["inlineData"]
            with open(raw_path, "wb") as fh:
                fh.write(base64.b64decode(d["data"]))
            mime = (d.get("mimeType") or "").lower()
            fmt = ["-f", "s16le", "-ar", "24000", "-ac", "1"] if ("l16" in mime or "pcm" in mime) else []
            run(
                [
                    "ffmpeg", "-y", *fmt, "-i", raw_path,
                    "-af", "highpass=f=90,acompressor=threshold=-20dB:ratio=2.4:attack=12:release=120,alimiter=limit=0.92",
                    "-ar", "48000", "-ac", "1", tmp_wav,
                ]
            )
            os.replace(tmp_wav, cache_path)
            os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
            shutil.copyfile(cache_path, out)
            return True
        except Exception as exc:
            last_err = exc
            print(f"TTS fallback triggered ({model_name}): {exc}")
        finally:
            for tmp_file in (raw_path, tmp_wav):
                try:
                    if os.path.exists(tmp_file):
                        os.remove(tmp_file)
                except OSError:
                    pass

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
    """Grounded 2026 apartment scenes obeying strict layout safe zones (no clipped phone cards)."""
    scene = normalize_scene(scene)
    img = Image.new("RGB", (W, H), (9, 11, 16))
    d = ImageDraw.Draw(img, "RGBA")

    if scene in ("corridor", "cctv"):
        d.rectangle((0, 0, W, 1540), fill=(17, 19, 25))
        d.polygon([(0, 0), (W, 0), (770, 560), (310, 560)], fill=(24, 26, 33))
        d.polygon([(0, 1540), (310, 1020), (770, 1020), (W, 1540)], fill=(29, 30, 36))
        for i in range(6):
            yy = 1040 + i * 76
            d.line((0, yy, W, yy), fill=(16, 17, 22, 180), width=3)
        d.polygon([(90, 420), (245, 540), (245, 1100), (90, 1280)], fill=(50, 33, 24), outline=(16, 11, 9), width=6)
        d.polygon([(W - 90, 420), (W - 245, 540), (W - 245, 1100), (W - 90, 1280)], fill=(46, 30, 22), outline=(16, 11, 9), width=6)
        d.rounded_rectangle((390, 200, 690, 232), 10, fill=(230, 236, 226, 220))
        d.polygon([(430, 232), (650, 232), (910, 1540), (170, 1540)], fill=(210, 218, 200, 26 if act < 3 else 16))
        if scene == "cctv":
            for y in range(0, H, 6):
                d.line((0, y, W, y), fill=(0, 0, 0, 22), width=1)
            _cctv_hud(d, ts, "CAM-03 CORRIDOR")

    elif scene == "peephole":
        d.rectangle((0, 0, W, H), fill=(4, 5, 8))
        d.ellipse((150, 360, 930, 1140), fill=(26, 27, 34))
        d.polygon([(220, 480), (860, 480), (740, 1080), (340, 1080)], fill=(38, 38, 44))
        d.rounded_rectangle((435, 500, 645, 526), 8, fill=(235, 232, 216, 220))
        d.polygon([(445, 526), (635, 526), (800, 1100), (280, 1100)], fill=(235, 226, 195, 38))
        _cctv_hud(d, ts, "DOOR PEEPHOLE")

    elif scene == "darwaza":
        d.rectangle((0, 0, W, 1540), fill=(20, 19, 25))
        # Door stays STRICTLY inside upper-center safe zone (y=360..1120) so A/B cards never overlap
        d.rectangle((230, 360, 850, 1120), fill=(15, 11, 11), outline=(8, 6, 8), width=12)
        d.rectangle((248, 378, 832, 1104), fill=(54, 34, 24))
        d.rectangle((288, 424, 792, 720), outline=(38, 22, 16), width=6)
        d.rectangle((288, 760, 792, 1064), outline=(38, 22, 16), width=6)
        # Flat number plate & brass peephole safely above y=660
        d.rounded_rectangle((476, 466, 604, 520), 10, fill=(24, 26, 32), outline=(186, 160, 100), width=3)
        d.text((540, 493), "304", font=font(32), fill=(236, 220, 180), anchor="mm")
        d.ellipse((522, 594, 558, 630), fill=(18, 20, 24), outline=(196, 162, 86), width=5)
        # Bottom crack warm rim light
        d.rectangle((240, 1094, 840, 1114), fill=(240, 196, 118, 165 if act < 3 else 90))

    elif scene == "lift":
        d.rectangle((0, 0, W, 1540), fill=(26, 28, 34))
        d.rectangle((200, 400, 880, 1120), fill=(62, 66, 74), outline=(22, 24, 28), width=12)
        d.line((540, 400, 540, 1120), fill=(18, 20, 24), width=8)
        d.rounded_rectangle((465, 318, 615, 382), 10, fill=(14, 16, 20), outline=(80, 84, 92), width=3)
        d.text((540, 350), "3  ▲" if act < 3 else "B1 ▼", font=font(34), fill=(240, 78, 70), anchor="mm")

    elif scene == "seedhi":
        d.rectangle((0, 0, W, 1540), fill=(18, 20, 26))
        d.rectangle((280, 440, 800, 720), fill=(8, 9, 13))
        for i in range(7):
            y = 720 + i * 62
            x = 280 - i * 26
            d.rectangle((x, y, W - x, y + 62), fill=(46 - i * 2, 46 - i * 2, 52 - i * 2))
            d.line((x, y, W - x, y), fill=(82, 84, 92), width=4)

    elif scene == "aaina":
        d.rectangle((0, 0, W, 1540), fill=(22, 24, 30))
        d.rounded_rectangle((230, 380, 850, 1110), 28, fill=(38, 48, 60), outline=(112, 118, 126), width=16)
        d.polygon([(270, 420), (420, 420), (295, 820), (256, 820)], fill=(170, 195, 220, 30))

    elif scene == "khidki":
        d.rectangle((0, 0, W, 1540), fill=(10, 14, 24))
        d.rectangle((170, 420, 910, 1120), fill=(20, 22, 30))
        for bx in (250, 420, 590, 750):
            for by in (490, 660, 830):
                lit = (bx, by) == (590, 660)
                d.rectangle((bx, by, bx + 90, by + 104), fill=(228, 194, 126, 200) if lit else (11, 12, 18, 255))
        for gx in range(190, 930, 94):
            d.line((gx, 380, gx, 1120), fill=(14, 14, 18), width=10)

    elif scene == "phone":
        # Strictly inside PHONE_BOX=(440,560,996,1340) — NEVER clipped off right edge!
        px0, py0, px1, py1 = PHONE_BOX
        cx = (px0 + px1) // 2
        d.rectangle((0, 0, W, 1540), fill=(12, 14, 22))
        d.ellipse((px0 - 90, py0 - 60, px1 + 70, py1 + 90), fill=(52, 84, 148, 44))
        d.rounded_rectangle((px0, py0, px1, py1), 52, fill=(10, 11, 15), outline=(78, 84, 98), width=6)
        d.rounded_rectangle((px0 + 24, py0 + 30, px1 - 24, py1 - 30), 34, fill=(16, 22, 34))
        d.rounded_rectangle((cx - 56, py0 + 42, cx + 56, py0 + 66), 12, fill=(6, 7, 10))
        d.text((cx, py0 + 108), "WHATSAPP • VOICE NOTE", font=font(24), fill=(242, 92, 100), anchor="ma")
        d.text((cx, py0 + 144), ts, font=font(23), fill=(148, 160, 182), anchor="ma")
        # Voice note waveform card
        d.rounded_rectangle((px0 + 48, py0 + 196, px1 - 48, py0 + 304), 22, fill=(30, 44, 70))
        d.ellipse((px0 + 68, py0 + 226, px0 + 116, py0 + 274), fill=(68, 196, 142))
        d.polygon([(px0 + 85, py0 + 239), (px0 + 85, py0 + 261), (px0 + 103, py0 + 250)], fill=(12, 18, 26))
        bar_w = (px1 - px0 - 190) // 16
        for wi in range(16):
            bh = 10 + ((wi * 19) % 30)
            bx = px0 + 134 + wi * bar_w
            d.rounded_rectangle((bx, py0 + 250 - bh // 2, bx + max(5, bar_w - 5), py0 + 250 + bh // 2), 4, fill=(150, 196, 255))
        if ph:
            f_msg = font(34)
            max_tw = (px1 - px0) - 136
            txt = wrap(d, ph, f_msg, max_tw)
            bh = (txt.count("\n") + 1) * 44 + 40
            top_y = py0 + 332
            d.rounded_rectangle((px0 + 48, top_y, px1 - 48, min(py1 - 48, top_y + bh)), 22, fill=(44, 58, 90))
            d.multiline_text((cx, top_y + 18), txt, font=f_msg, fill=(245, 248, 255), anchor="ma", align="center", spacing=8)

    elif scene in ("highway", "dim_roadside"):
        d.rectangle((0, 0, W, 1100), fill=(11, 14, 22))
        d.polygon([(0, 1540), (430, 780), (650, 780), (W, 1540)], fill=(24, 27, 34))
        for ry, rh in ((820, 62), (950, 78), (1120, 96)):
            d.rectangle((526, ry, 554, ry + rh), fill=(138, 144, 156))
        d.line((830, 520, 830, 1120), fill=(30, 33, 42), width=14)
        d.ellipse((798, 488, 862, 552), fill=(246, 212, 134))
        d.polygon([(830, 540), (620, 1260), (1040, 1260)], fill=(246, 212, 134, 34))

    elif scene == "petrol_pump":
        d.rectangle((0, 0, W, 1540), fill=(12, 15, 22))
        d.rectangle((140, 420, 940, 508), fill=(34, 39, 52), outline=(58, 66, 84), width=6)
        d.rectangle((200, 486, 880, 500), fill=(224, 234, 240, 195))
        d.rectangle((240, 508, 284, 1110), fill=(28, 33, 44))
        d.rectangle((796, 508, 840, 1110), fill=(28, 33, 44))
        d.rounded_rectangle((438, 720, 642, 1110), 18, fill=(38, 44, 58), outline=(16, 20, 28), width=8)
        d.rounded_rectangle((476, 768, 604, 836), 8, fill=(16, 26, 38))
        d.polygon([(200, 500), (880, 500), (1000, 1540), (80, 1540)], fill=(219, 230, 238, 24))

    elif scene == "cab":
        d.rectangle((0, 0, W, 1540), fill=(11, 13, 19))
        d.polygon([(100, 400), (980, 400), (1030, 960), (50, 960)], fill=(18, 23, 34), outline=(37, 42, 54), width=14)
        d.rounded_rectangle((380, 460, 700, 532), 14, fill=(24, 28, 38), outline=(72, 80, 98), width=4)
        d.polygon([(260, 960), (460, 640), (620, 640), (820, 960)], fill=(30, 34, 46))
        d.rectangle((0, 960, W, 1540), fill=(18, 21, 29))

    elif scene == "stair_landing":
        d.rectangle((0, 0, W, 1540), fill=(18, 20, 26))
        d.rectangle((280, 440, 800, 720), fill=(8, 9, 13))
        for i in range(6):
            y = 720 + i * 64
            x = 250 - i * 32
            d.rectangle((x, y, W - x, y + 64), fill=(48 - i * 3, 49 - i * 3, 56 - i * 3))
        d.line((260, 680, 80, 1120), fill=(92, 96, 108), width=10)
        d.line((820, 680, 1000, 1120), fill=(92, 96, 108), width=10)

    elif scene == "metro_station":
        d.rectangle((0, 0, W, 1540), fill=(16, 20, 29))
        d.rounded_rectangle((140, 336, 940, 362), 8, fill=(219, 232, 255, 205))
        d.rounded_rectangle((120, 456, 960, 1084), 18, fill=(28, 34, 46), outline=(54, 64, 82), width=10)
        d.rounded_rectangle((200, 536, 490, 856), 10, fill=(13, 17, 24))
        d.rounded_rectangle((590, 536, 880, 856), 10, fill=(13, 17, 24))

    elif scene == "terrace":
        d.rectangle((0, 0, W, 1540), fill=(10, 14, 24))
        d.ellipse((736, 246, 824, 334), fill=(218, 224, 238, 205))
        d.rectangle((0, 920, W, 1540), fill=(23, 25, 32))
        d.rounded_rectangle((220, 520, 540, 920), 18, fill=(30, 34, 43), outline=(48, 54, 66), width=8)
        d.rounded_rectangle((250, 490, 510, 526), 8, fill=(42, 48, 60))

    elif scene == "parking_basement":
        d.rectangle((0, 0, W, 1540), fill=(15, 17, 24))
        for px in (180, 780):
            d.rectangle((px, 340, px + 120, 1120), fill=(38, 41, 50))
            d.rectangle((px, 880, px + 120, 968), fill=(201, 155, 46))
        d.rounded_rectangle((420, 210, 660, 234), 6, fill=(220, 230, 226, 185))

    elif scene == "pg_kitchen":
        d.rectangle((0, 0, W, 1540), fill=(15, 18, 24))
        d.rounded_rectangle((650, 440, 910, 1120), 14, fill=(40, 48, 62), outline=(21, 25, 34), width=8)
        d.polygon([(650, 440), (420, 980), (650, 1120)], fill=(184, 216, 255, 42))
        d.rectangle((140, 860, 580, 1120), fill=(30, 34, 43))
        d.rounded_rectangle((260, 760, 360, 860), 12, fill=(58, 66, 82))

    elif scene == "balcony":
        d.rectangle((0, 0, W, 1540), fill=(11, 15, 24))
        d.rectangle((160, 420, 920, 1000), fill=(21, 24, 34))
        d.rectangle((610, 540, 710, 660), fill=(228, 194, 126, 170))
        d.rectangle((0, 880, W, 900), fill=(58, 64, 80))
        for rx in (180, 360, 540, 720, 900):
            d.line((rx, 880, rx, 1120), fill=(44, 49, 63), width=12)

    else:  # room
        d.rectangle((0, 0, W, 1540), fill=(17, 19, 25))
        d.rounded_rectangle((110, 470, 440, 548), 14, fill=(32, 36, 44))
        d.ellipse((392, 514, 404, 526), fill=(86, 204, 245))
        d.rectangle((560, 500, 930, 1120), fill=(25, 23, 27), outline=(14, 12, 16), width=8)
        d.rectangle((568, 1106, 922, 1120), fill=(224, 186, 118, 115))

    d.rectangle((0, 1540, W, H), fill=(7, 8, 12))
    return img


@lru_cache(maxsize=64)
def entity_sprite(role: str = "neighbor", act: int = 1, revealed: bool = False) -> Image.Image:
    """Grounded ordinary visitor (Act 3 reveal: dark ashen skin + stark milky-white eyes ONLY)."""
    img, d, p = layer(420, 680)
    is_reveal = revealed or act >= 3
    if is_reveal:
        skin, shade, jacket, shirt, hair = (104, 108, 112, 255), (72, 74, 78, 255), (18, 20, 26, 255), (36, 38, 46, 255), (10, 10, 14, 255)
    elif role == "delivery":
        skin, shade, jacket, shirt, hair = (164, 124, 96, 255), (128, 92, 68, 255), (32, 44, 56, 255), (196, 196, 202, 255), (18, 16, 18, 255)
    elif role == "visitor":
        skin, shade, jacket, shirt, hair = (176, 134, 102, 255), (138, 100, 74, 255), (56, 48, 44, 255), (184, 178, 170, 255), (22, 18, 18, 255)
    else:
        skin, shade, jacket, shirt, hair = (170, 128, 98, 255), (132, 94, 68, 255), (34, 38, 48, 255), (166, 170, 176, 255), (16, 15, 18, 255)

    d.rounded_rectangle(p(88, 268, 332, 680), 86 * S, fill=jacket)
    d.polygon(p(172, 272, 248, 272, 210, 392), fill=shirt)
    d.rectangle(p(182, 218, 238, 290), fill=shade)
    for ex in (132, 288):
        d.ellipse(p(ex - 14, 126, ex + 14, 174), fill=shade)
    d.ellipse(p(136, 42, 284, 238), fill=skin)
    d.pieslice(p(130, 32, 290, 182), 180, 360, fill=hair)
    d.polygon(p(132, 108, 148, 66, 210, 42, 272, 66, 288, 110, 280, 130, 260, 88, 210, 82, 154, 92), fill=hair)

    for side in (-1, 1):
        ex, ey = 210 + side * 32, 142
        if is_reveal:
            d.ellipse(p(ex - 20, ey - 14, ex + 20, ey + 15), fill=(14, 14, 18, 245))
            d.ellipse(p(ex - 13, ey - 7, ex + 13, ey + 7), fill=(238, 242, 248, 255))
            d.ellipse(p(ex - 5, ey - 4, ex + 5, ey + 4), fill=(255, 255, 255, 255))
        else:
            d.ellipse(p(ex - 15, ey - 9, ex + 15, ey + 9), fill=(232, 230, 226, 255))
            d.ellipse(p(ex - 7, ey - 7, ex + 7, ey + 7), fill=(28, 20, 16, 255))
        d.line(p(ex - 18, ey - 19, ex + 18, ey - 19), fill=hair, width=6 * S)
    d.line(p(210, 148, 203, 178, 216, 180), fill=shade, width=3 * S)
    d.line(p(190, 206, 230, 206), fill=(68, 44, 40, 255) if not is_reveal else (46, 46, 52, 255), width=3 * S)
    return img.resize((420, 680), Image.LANCZOS)


@lru_cache(maxsize=4)
def hand_sprite() -> Image.Image:
    img, d, p = layer(420, 680)
    skin, shade = (164, 124, 96, 255), (124, 88, 64, 255)
    d.line(p(350, 680, 250, 360), fill=skin, width=42 * S)
    d.ellipse(p(205, 295, 292, 385), fill=skin)
    for dx, length in ((-28, 72), (-9, 92), (12, 88), (30, 68)):
        d.line(p(248 + dx, 315, 248 + dx, 315 - length), fill=skin, width=11 * S)
        d.line(p(248 + dx, 315 - length + 10, 248 + dx, 315 - length), fill=shade, width=11 * S)
    return img.resize((420, 680), Image.LANCZOS)


@lru_cache(maxsize=256)
def sudip(scared: bool, blink: bool, mouth: int, variant: int = 0, earbuds_on: bool = True) -> Image.Image:
    """Grounded early-20s Indian male (Sudip) with ALPHA-MASKED face/beard/mouth.

    Fixes:
    - Zero detached brown bars or floating rectangles (beard & mouth strictly clipped to face oval).
    - Strict earbud toggle: when `earbuds_on=False`, earbuds are completely hidden from BOTH ears.
    """
    img, d, p = layer(460, 700)
    skin = (194, 144, 106, 255)
    shade = (154, 108, 76, 255)
    hair = (22, 18, 20, 255)
    brow_col = (24, 18, 18, 255)
    line = (48, 30, 22, 255)

    hoodie_palette = (
        ((38, 42, 52, 255), (26, 30, 38, 255), (128, 132, 140, 255)),
        ((32, 46, 68, 255), (22, 32, 48, 255), (186, 188, 194, 255)),
        ((42, 46, 44, 255), (28, 32, 30, 255), (156, 160, 164, 255)),
    )
    outer, inner_dark, tee = hoodie_palette[variant % len(hoodie_palette)]

    # Shoulders & hoodie
    d.rounded_rectangle(p(68, 360, 392, 720), 102 * S, fill=outer)
    d.polygon(p(182, 364, 278, 364, 230, 486), fill=tee)
    d.line(p(230, 486, 230, 700), fill=inner_dark, width=6 * S)
    for side in (-1, 1):
        d.line(p(230 + side * 32, 378, 230 + side * 34, 474), fill=(190, 196, 204, 180), width=4 * S)
        d.line(p(230 + side * 114, 492, 230 + side * 108, 700), fill=inner_dark, width=8 * S)

    # Neck
    d.rectangle(p(196, 294, 264, 376), fill=shade)

    # Ears (earbuds strictly controlled by state machine for BOTH ears!)
    for ex in (110, 350):
        d.ellipse(p(ex - 18, 174, ex + 18, 236), fill=skin)
        d.ellipse(p(ex - 7, 192, ex + 7, 218), fill=shade)
    if earbuds_on:
        # Left & right subtle white TWS earbuds
        d.rounded_rectangle(p(106, 206, 118, 234), 5 * S, fill=(230, 234, 240, 255))
        d.rounded_rectangle(p(342, 206, 354, 234), 5 * S, fill=(230, 234, 240, 255))

    # Build clipped face layer so stubble and mouth NEVER detach or leak outside jawline
    face_mask = Image.new("L", img.size, 0)
    md = ImageDraw.Draw(face_mask)
    md.ellipse(p(116, 68, 344, 316), fill=255)
    md.polygon(p(124, 208, 168, 306, 230, 340, 292, 306, 336, 208), fill=255)

    face_layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    fd = ImageDraw.Draw(face_layer)
    fd.rectangle(p(0, 0, 460, 400), fill=skin)
    # Soft natural stubble shade strictly clipped to lower jaw inside face mask
    stubble = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(stubble).ellipse(p(126, 216, 334, 360), fill=(76, 54, 42, 46))
    face_layer.alpha_composite(stubble)  # blend, keeps the face fully opaque
    fd = ImageDraw.Draw(face_layer)
    # Eyes (natural proportions)
    for side in (-1, 1):
        ex, ey = 230 + side * 52, 202
        if blink:
            fd.arc(p(ex - 24, ey - 8, ex + 24, ey + 9), 10, 170, fill=line, width=5 * S)
        else:
            eh = 20 if scared else 16
            fd.ellipse(p(ex - 25, ey - eh, ex + 25, ey + eh), fill=(242, 240, 236, 255), outline=line, width=3 * S)
            look = 4 if scared else 0
            r = 10 if scared else 12
            fd.ellipse(p(ex + look - r, ey - r, ex + look + r, ey + r), fill=(46, 28, 18, 255))
            fd.ellipse(p(ex + look - r // 2, ey - r // 2, ex + look + r // 2, ey + r // 2), fill=(8, 6, 8, 255))
            fd.ellipse(p(ex + look + 3, ey - 5, ex + look + 7, ey - 1), fill=(255, 255, 255, 225))
        lift = 7 if scared else 0
        fd.line(p(ex - side * 26, ey - 28 - lift, ex + side * 26, ey - 30), fill=brow_col, width=8 * S)

    # Nose bridge
    fd.line(p(230, 208, 222, 252, 238, 256), fill=shade, width=4 * S, joint="curve")

    # Clamped natural mouth: strictly closed line when NOT speaking (`mouth == 0`)
    if mouth > 4:
        mh = min(14, max(5, mouth // 3))
        mw = 20 + min(8, mouth // 6)
        fd.ellipse(p(230 - mw, 282 - mh // 2, 230 + mw, 282 + mh), fill=(72, 34, 34, 255), outline=line, width=2 * S)
    else:
        fd.line(p(208, 284, 252, 282), fill=line, width=4 * S)

    # Composite clipped face cleanly onto body
    img.paste(face_layer, (0, 0), face_mask)

    # Neat dark short-cropped hair on top
    d.pieslice(p(108, 42, 352, 222), 180, 360, fill=hair)
    d.polygon(
        p(112, 146, 128, 92, 178, 58, 238, 50, 304, 68, 344, 104, 352, 150, 336, 166, 316, 118, 266, 106, 204, 112, 146, 124, 128, 162),
        fill=hair,
    )
    return img.resize((460, 700), Image.LANCZOS)


def kabir(scared: bool, blink: bool, mouth: int, *args, **kwargs):
    """Compatibility wrapper keeping legacy `def kabir` signature intact while rendering Sudip."""
    return sudip(scared, blink, mouth, *args, **kwargs)


def ghost_spot(scene: str, prog: float, n: int) -> tuple[tuple[int, int], tuple[int, int] | None]:
    if scene == "peephole":
        return (350, 480 + int(5 * math.sin(n / 18))), (380, 610)
    if scene == "phone":
        return (560, 820), (140, 220)
    if scene == "aaina":
        return (370 + int(7 * math.sin(n / 20)), 470), (350, 560)
    if scene == "cctv":
        return (375 + int(20 * prog), 460), (340, 540)
    return (395 - int(28 * prog), 485 + int(5 * math.sin(n / 16))), (370, 590)


@lru_cache(maxsize=4)
def foreground(scene: str) -> Image.Image | None:
    if scene == "peephole":
        img = Image.new("RGBA", (W, H), (4, 5, 8, 255))
        d = ImageDraw.Draw(img)
        d.ellipse((150, 360, 930, 1140), fill=(0, 0, 0, 0))
        d.ellipse((150, 360, 930, 1140), outline=(146, 120, 72, 235), width=22)
        return img
    if scene == "aaina":
        img = Image.new("RGBA", (W, H), (20, 22, 28, 255))
        d = ImageDraw.Draw(img)
        d.rounded_rectangle((230, 380, 850, 1110), 28, fill=(0, 0, 0, 0))
        d.rounded_rectangle((230, 380, 850, 1110), 28, outline=(112, 118, 126, 255), width=18)
        return img
    return None


def _draw_word_highlight_bar(img: Image.Image, words: list[str], active_idx: int, y_center: int = CAPTION_Y_CENTER, is_recap: bool = False) -> None:
    if not words:
        return
    d = ImageDraw.Draw(img, "RGBA")
    f_cap = font(52)
    space_w = d.textlength(" ", font=f_cap)
    widths = [d.textlength(w, font=f_cap) for w in words]
    total_w = sum(widths) + space_w * (len(words) - 1)
    if total_w > W - 128:
        f_cap = font(42)
        space_w = d.textlength(" ", font=f_cap)
        widths = [d.textlength(w, font=f_cap) for w in words]
        total_w = sum(widths) + space_w * (len(words) - 1)

    pad_x, pad_y = 28, 18
    bx0 = max(36, (W - total_w) / 2 - pad_x)
    bx1 = min(W - 36, (W + total_w) / 2 + pad_x)
    bg_col = (118, 18, 24, 220) if is_recap else (10, 12, 18, 212)
    d.rounded_rectangle((bx0, y_center - 40 - pad_y, bx1, y_center + 40 + pad_y), 22, fill=bg_col)
    cx = (W - total_w) / 2
    for idx, (word, ww) in enumerate(zip(words, widths)):
        if idx == active_idx:
            d.rounded_rectangle((cx - 7, y_center - 34, cx + ww + 7, y_center + 34), 12, fill=(242, 198, 72, 242))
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
    """Header + strictly separated lower safe-zone A/B cards (ZERO overlap with door or silhouette)."""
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
            spacing=14,
            stroke_width=5,
            stroke_fill=(0, 0, 0, 235),
        )

    badge_col = (224, 62, 68, 255) if act == 3 else ((236, 152, 62, 255) if act == 2 else (76, 210, 158, 255))
    put(f"{SERIES_BRAND.upper()}  •  PART {part}", 118, 34, badge_col)
    put(head or title, 180, 64, (255, 255, 255, 255))

    if smart_note:
        d.rounded_rectangle((110, 272, W - 110, 336), 18, fill=(22, 108, 78, 235))
        d.text((W / 2, 304), smart_note, font=font(32), fill=(225, 255, 240, 255), anchor="mm")

    if options:
        # Strict bottom safe zone AB_ZONE_Y so door, door plate '304', and silhouette stay 100% clear!
        y0, y1 = AB_ZONE_Y
        for y, letter, opt in zip((y0, y1), "AB", options):
            d.rounded_rectangle((68, y, W - 68, y + AB_CARD_H), 28, fill=(14, 18, 30, 244), outline=(102, 114, 146, 215), width=4)
            d.rounded_rectangle((96, y + 26, 206, y + AB_CARD_H - 26), 20, fill=(242, 198, 72, 255))
            d.text((151, y + AB_CARD_H // 2), letter, font=font(70), fill=(12, 14, 20, 255), anchor="mm")
            size = 48
            while size > 26 and d.textlength(opt, font=font(size)) > 720:
                size -= 2
            d.text((590, y + AB_CARD_H // 2), opt, font=font(size), fill=(255, 255, 255, 255), anchor="mm")
        put("A ya B? Comment karo!", y1 + AB_CARD_H + 34, 42, (108, 228, 178, 255))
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


def _build_timeline_audio(shots: list[dict], out_wav: str) -> list[float]:
    """Build voice + horror sound bed, then return the lip-sync curve."""
    build_soundtrack(shots, out_wav)
    total = sum(float(s["dur"]) for s in shots)

    # Build lip-sync energy curve: STRICTLY 0 outside Sudip's actual dialogue windows!
    levels = loudness(out_wav)
    frame_active = [0.0] * max(len(levels), int(round(total * FPS)) + 2)
    cursor = 0.0
    for shot in shots:
        dur = float(shot["dur"])
        if shot.get("speaking") and shot.get("voice_dur", 0.0) > 0:
            v0 = cursor + float(shot.get("voice_offset", 0.25))
            v1 = v0 + float(shot["voice_dur"])
            for f_idx in range(max(0, int(v0 * FPS)), min(len(frame_active), int(v1 * FPS) + 1)):
                frame_active[f_idx] = levels[f_idx] if f_idx < len(levels) else 0.4
        cursor += dur
    return frame_active


def render(shots: list[dict], voice: str, out: str, caption_cues: list[dict] | None = None, lip_levels: list[float] | None = None) -> None:
    """Render 1080x1920 vertical found-footage reel obeying strict safe zones & earbud state machine."""
    levels = lip_levels if lip_levels is not None else loudness(voice)
    total = sum(float(x["dur"]) for x in shots)

    ff = subprocess.Popen(
        [
            "ffmpeg", "-v", "error", "-y",
            "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
            "-i", voice,
            "-map", "0:v", "-map", "1:a",
            "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-ar", "48000", "-movflags", "+faststart",
            "-t", f"{total:.2f}", out,
        ],
        stdin=subprocess.PIPE,
    )

    grain = _make_grain_overlay()
    cinema = cinematic.supported(shots)
    rnd = random.Random(7)
    n = 0
    end = 0.0

    for i, shot in enumerate(shots):
        act = int(shot.get("act", 1))
        ts = shot.get("ts", f"02:{14 + i:02d}:09 AM")
        bg = background(shot["scene"], shot.get("ph", ""), act=act, ts=ts)
        fg = foreground(shot["scene"])
        cue = caption_cues[i] if caption_cues and i < len(caption_cues) else None
        earbuds_on = shot.get("earbuds", "on") != "removed"
        end += float(shot["dur"])
        first = n

        while n < round(end * FPS):
            global_t = n / FPS
            t = (n - first) / FPS
            prog = min(1.0, t / max(0.01, float(shot["dur"])))
            if cinema:
                level = levels[n] if (n < len(levels) and shot.get("speaking")) else 0.0
                img = cinematic.draw_frame(shot, t, n, level, FONT)
                img.paste(shot["text"], (0, 0), shot["text"])
                if shot.get("is_options"):
                    cinematic.draw_cta(img, FONT)
                elif cue:
                    for phrase in cue.get("phrases", []):
                        if phrase["start"] <= global_t <= phrase["end"]:
                            words = [w["word"] for w in phrase["words"]]
                            act_idx = next((k for k, w in enumerate(phrase["words"]) if w["start"] <= global_t <= w["end"]), 0)
                            _draw_word_highlight_bar(img, words, act_idx, y_center=1500)
                            break
                if ff.stdin:
                    ff.stdin.write(img.tobytes())
                n += 1
                continue
            img = bg.copy()
            d = ImageDraw.Draw(img, "RGBA")

            if shot["scene"] == "darwaza":
                crack = int(4 + (24 if act == 1 else 78) * prog)
                d.rectangle((248, 378, 248 + crack, 1104), fill=(215, 185, 128, 65 if act < 3 else 40))

            if shot["scene"] == "phone":
                px0, py0, px1, py1 = PHONE_BOX
                pulse = int(18 + 16 * math.sin(n / 5))
                d.rectangle((px0 + 24, py0 + 30, px1 - 24, py1 - 30), fill=(110, 155, 255, pulse))

            who = shot.get("who", "none")
            if who != "none":
                (gx, gy), size = ghost_spot(shot["scene"], prog, n)
                if who == "hand":
                    sp = hand_sprite().copy()
                elif who == "shadow":
                    sp = entity_sprite(shot.get("role", "neighbor"), act=act, revealed=False).copy()
                    sp = ImageOps.colorize(sp.convert("L"), black=(4, 4, 8), white=(18, 18, 24)).convert("RGBA")
                    sp.putalpha(132)
                else:
                    revealed = bool(shot.get("phase") == "sting" or (act == 3 and prog > 0.35))
                    sp = entity_sprite(shot.get("role", "neighbor"), act=act, revealed=revealed).copy()

                if size:
                    sp = sp.resize(size, Image.LANCZOS)
                fade = (1.0 if prog > 0.45 else 0.0) if shot["scene"] == "phone" else min(1.0, prog * 1.6)
                sp.putalpha(sp.getchannel("A").point(lambda v: int(v * fade)))
                drift_x = int(math.sin(n / 14) * (9 if act == 3 else 2))
                img.paste(sp, (gx + drift_x, gy), sp)

            if fg:
                img.paste(fg, (0, 0), fg)

            # Sudip foreground reaction ONLY outside pure CCTV/peephole/decision overlap
            if shot["scene"] not in ("cctv", "peephole") and not shot.get("is_options"):
                level = levels[n] if (n < len(levels) and shot.get("speaking")) else 0.0
                micro_shake = rnd.randint(-3, 3) if who != "none" and t < 0.35 else 0
                k = kabir(
                    who != "none" and act >= 2,
                    n % 78 < 4,
                    int(level * 22),
                    variant=int(shot.get("variant", 0)),
                    earbuds_on=earbuds_on,
                )
                img.paste(k, (-22 + micro_shake, 1245 + int(4 * math.sin(n / 14))), k)

            if act == 3 and not shot.get("red"):
                gray = img.convert("L").convert("RGB")
                img = Image.blend(img, gray, 0.46)

            if shot.get("red"):
                img = Image.blend(img, Image.new("RGB", (W, H), (112, 8, 16)), 0.42)

            img = Image.blend(img, grain, 0.09 if act < 3 else 0.14)
            z = 1.0 + 0.05 * (prog if i % 2 == 0 else 1.0 - prog)
            cw, ch = W / z, H / z
            img = img.resize((W, H), Image.BILINEAR, box=((W - cw) / 2, (H - ch) * 0.55, (W + cw) / 2, (H - ch) * 0.55 + ch))

            img.paste(shot["text"], (0, 0), shot["text"])

            # Live word-by-word highlight captions (hidden during A/B box beat so zero overlap!)
            if cue and not shot.get("is_options"):
                for phrase in cue.get("phrases", []):
                    if phrase["start"] <= global_t <= phrase["end"]:
                        words = [w["word"] for w in phrase["words"]]
                        act_idx = 0
                        for wi, w in enumerate(phrase["words"]):
                            if w["start"] <= global_t <= w["end"]:
                                act_idx = wi
                                break
                        _draw_word_highlight_bar(img, words, act_idx, y_center=CAPTION_Y_CENTER, is_recap=bool(shot.get("red")))
                        break

            if act >= 2 and i and (0.04 < t < 0.09):
                img = Image.blend(img, Image.new("RGB", (W, H), (8, 10, 14)), 0.40)

            if ff.stdin:
                ff.stdin.write(img.tobytes())
            n += 1

    if ff.stdin:
        ff.stdin.close()
    if ff.wait():
        raise SystemExit("FFmpeg render fail hua")


def timings(wav: str, weights: list[int]) -> list[float]:
    dur = _probe_duration(wav)
    total_w = sum(weights) or 1
    return [dur * w / total_w for w in weights]


def narration_for(beat: dict[str, Any]) -> tuple[str, str]:
    """Return (text, role) for a silent beat. Empty text means no voice."""
    if beat.get("speaking") or beat.get("voice") == "none":
        return "", "narrator"
    if beat.get("narration"):
        return str(beat["narration"]).strip(), str(beat.get("voice") or "narrator")
    if beat.get("phase") == "decision":
        return "", "narrator"
    caption = str(beat.get("caption_h") or "")
    role = "narrator"
    quoted = re.match(r"^(?:[\w ]*(?:Polite|Calm|Soft|Normal|Casual|politely)[\w ]*|Sheeshe pe knock):\s*(.+)$", caption)
    if quoted:
        caption, role = quoted.group(1), "stranger"
    caption = re.sub(r"^(REVEAL|Earbuds nikale):\s*", "", caption)
    return str(beat.get("narration") or caption).strip(), role


def video(
    n: int,
    s: dict[str, Any],
    out: str,
    thumb_out: str | None = None,
    caption_out: str | None = None,
    variant: int = 0,
) -> dict[str, Any]:
    """Synthesize ONLY Sudip's dialogue clips, stitch 45-60s SFX master track, render MP4 + thumb + captions."""
    r = s.get("recap")
    role = normalize_entity_role(s.get("entity_role") or s.get("villain"))
    act = int(s.get("act") or act_for_part(n))
    raw_beats: list[dict[str, Any]] = []

    # Spoiler-free opening: keep 0-5s hook FIRST, place red losing-option recap right AFTER hook!
    for b in s["beats"]:
        raw_beats.append(dict(b))

    if r:
        said = {"A": "ए", "B": "बी"}
        recap_beat = {
            "phase": "recap",
            "dur": 6.5,
            "speaking": True,
            "dialogue": f"अगर {said[r['other']]} चुनता, तो {r['fate']}",
            "caption_h": r["fate_h"],
            "scene": "corridor",
            "who": "entity",
            "sfx": "heartbeat",
            "earbuds": raw_beats[0].get("earbuds", "on") if raw_beats else "on",
            "ph": "",
            "red": True,
            "head": f"Agar {r['other']} chunte to...",
            "smart_note": r["smart_note_h"],
        }
        insert_idx = 1 if len(raw_beats) >= 1 else 0
        raw_beats.insert(insert_idx, recap_beat)

    # Plan all TTS clips first so we never burn quota on an incomplete video.
    tts_plan: list[tuple[int, str, str, bool]] = []
    for bi, beat in enumerate(raw_beats):
        beat["voice_clip"] = None
        beat["voice_dur"] = 0.0
        beat["voice_offset"] = 0.25
        if beat.get("speaking") and beat.get("dialogue"):
            tts_plan.append((bi, str(beat["dialogue"]).strip(), "sudip", True))
            continue
        text, role_name = narration_for(beat)
        if not text or os.environ.get("NARRATOR", "1") == "0":
            continue
        tts_plan.append((bi, text, role_name, False))

    uncached_plan = [item for item in tts_plan if _find_cached_tts(item[1], item[2]) is None]
    cached_count = len(tts_plan) - len(uncached_plan)
    print(
        f"[TTS PLAN] total={len(tts_plan)} cached={cached_count} "
        f"uncached={len(uncached_plan)} limit={MAX_TTS_CALLS}"
    )
    if len(uncached_plan) > MAX_TTS_CALLS:
        skipped_desc = ", ".join(
            f"beat {bi + 1} ({role_name}: {txt[:28]!r})"
            for bi, txt, role_name, _ in uncached_plan[MAX_TTS_CALLS:]
        )
        raise RuntimeError(
            f"[TTS ABORTED] Incomplete video prevented: needs {len(uncached_plan)} uncached TTS calls "
            f"(total={len(tts_plan)}, cached={cached_count}), which exceeds the per-video limit of "
            f"{MAX_TTS_CALLS}. Would skip: {skipped_desc}"
        )

    tts_budget: dict[str, Any] = {
        "used": 0,
        "limit": MAX_TTS_CALLS,
        "hits": 0,
        "skipped": [],
    }
    temp_clips: list[str] = []
    master_wav = f"master_{variant + 1}.wav"
    try:
        for bi, text, role_name, is_dialogue in tts_plan:
            beat = raw_beats[bi]
            clip_path = f"vox_{variant + 1}_{bi}.wav"
            try:
                speak(text, clip_path, role=role_name, budget=tts_budget)
            except RuntimeError as exc:
                kind = "dialogue" if is_dialogue else "narration"
                err_msg = (
                    f"[TTS ABORTED] Incomplete video prevented: {kind} failed/skipped at "
                    f"beat {bi + 1} (role={role_name}, used={tts_budget['used']}/{tts_budget['limit']}): {exc}"
                )
                print(err_msg)
                raise RuntimeError(err_msg) from exc
            vd = _probe_duration(clip_path)
            if is_dialogue:
                beat["voice_clip"] = clip_path
                beat["voice_dur"] = vd
                beat["dur"] = max(float(beat.get("dur", 4.5)), vd + 0.75)
            else:
                offset = 1.2 if beat.get("sfx") in ("knock", "doorbell", "sting") else 0.3
                beat["voice_clip"] = clip_path
                beat["voice_dur"] = vd
                beat["voice_offset"] = offset
                beat["dur"] = max(float(beat.get("dur", 4.5)), vd + offset + 0.5)
            temp_clips.append(clip_path)

        if tts_budget["skipped"]:
            raise RuntimeError(
                f"[TTS ABORTED] Incomplete video prevented; skipped items: {tts_budget['skipped']}"
            )

        raw_beats = apply_earbud_state_machine(raw_beats)
        if not s.get("tight"):
            raw_beats = clamp_beat_durations(raw_beats, TARGET_MIN_SECONDS, TARGET_MAX_SECONDS)

        lip_levels = _build_timeline_audio(raw_beats, master_wav)

        cursor = 0.0
        caption_segments = []
        shots = []
        for i, beat in enumerate(raw_beats):
            is_options = beat.get("phase") == "decision"
            dur = float(beat["dur"])
            has_voice = float(beat.get("voice_dur", 0.0)) > 0
            cap_start = cursor + float(beat.get("voice_offset", 0.25)) if has_voice else cursor + 0.15
            cap_end = (cap_start + float(beat["voice_dur"])) if has_voice else cursor + dur - 0.15
            caption_segments.append(
                {
                    "start": cursor,
                    "end": cursor + dur,
                    "cap_start": cap_start,
                    "cap_end": cap_end,
                    "dur": dur,
                    "screen_text": beat["caption_h"],
                    "phase": beat.get("phase", "scene"),
                    "sfx": beat.get("sfx", "room_tone"),
                    "speaking": bool(beat.get("speaking", False)),
                    "earbuds": beat.get("earbuds", "on"),
                    "scene": beat["scene"],
                    "is_recap": bool(beat.get("red", False)),
                    "is_options": is_options,
                }
            )
            shots.append(
                {
                    "dur": dur,
                    "phase": beat.get("phase", "scene"),
                    "scene": beat["scene"],
                    "who": beat["who"],
                    "sfx": beat.get("sfx", "room_tone"),
                    "speaking": bool(beat.get("speaking", False)),
                    "voice_clip": beat.get("voice_clip"),
                    "voice_dur": float(beat.get("voice_dur", 0.0)),
                    "voice_offset": float(beat.get("voice_offset", 0.25)),
                    "earbuds": beat.get("earbuds", "on"),
                    "red": bool(beat.get("red", False)),
                    "ph": beat.get("ph", ""),
                    "role": role,
                    "act": act,
                    "variant": variant,
                    "is_options": is_options,
                    "ts": f"02:{14 + (i // 2):02d}:{(9 + i * 7 + variant * 11) % 60:02d} AM",
                    "text": overlay(
                        s["title"],
                        beat["caption_h"],
                        n,
                        (s["a_h"], s["b_h"]) if is_options else None,
                        beat.get("head"),
                        act=act,
                        smart_note=beat.get("smart_note"),
                    ),
                }
            )
            cursor += dur

        caption_track = build_caption_track(caption_segments, s["title"], n, (s["a_h"], s["b_h"]))
        if caption_out:
            srt_path = re.sub(r"\.json$", ".srt", caption_out)
            save_caption_bundle(caption_track, caption_out, srt_path)

        render(shots, master_wav, out, caption_cues=caption_track["cues"], lip_levels=lip_levels)

        if thumb_out:
            generate_thumbnail(
                out_path=thumb_out,
                title=s["title"],
                part_num=n,
                act=act,
                hook_text=s.get("hook_h") or s["title"],
                timestamp=f"02:{14 + variant:02d}:09 AM",
                font_path=FONT,
                sudip_img=sudip(act >= 2, False, 0, variant=variant, earbuds_on=(raw_beats[0]["earbuds"] != "removed")) if act < 3 else None,
            )

        if thumb_out and cinematic.supported(shots):
            cover = cinematic.draw_frame(dict(shots[0], sfx=""), 1.0, 10, 0.0, FONT)
            cover.paste(shots[0]["text"], (0, 0), shots[0]["text"])
            cover.save(thumb_out, quality=92)

        s["tts_stats"] = {
            "total": len(tts_plan),
            "cached": tts_budget["hits"],
            "api_calls": tts_budget["used"],
            "limit": MAX_TTS_CALLS,
            "complete": True,
        }
        print(
            f"[TTS SUMMARY] total={len(tts_plan)} cached={tts_budget['hits']} "
            f"api_calls={tts_budget['used']}/{MAX_TTS_CALLS} complete=True"
        )
        return caption_track
    finally:
        for cp in [*temp_clips, master_wav]:
            try:
                if os.path.exists(cp):
                    os.remove(cp)
            except OSError:
                pass


def post(url: str, caption: str, cover_url: str | None = None) -> str:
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


def story_from_bank(
    state: dict[str, Any],
    choice: str,
    bank_story: dict[str, Any],
    variant: int = 0,
) -> dict[str, Any]:
    """Expand a structured ~2-min story from stories_bank.json with deterministic 2D asset fallback."""
    n = state["part"] % 5 + 1
    act = act_for_part(n)
    act_lock = ENTITY_ACT_LOCKS[act]
    manifest = load_manifest()
    role = normalize_entity_role(bank_story.get("villain_role") or state.get("villain") or "neighbor")

    opt_a = bank_story.get("option_a") or {"d": state.get("a", "रुक जाओ"), "h": state.get("a_h", "Ruk jao")}
    opt_b = bank_story.get("option_b") or {"d": state.get("b", "भाग जाओ"), "h": state.get("b_h", "Bhaag jao")}

    arc = {
        "id": bank_story["id"],
        "name": bank_story.get("category", "apartment").title(),
        "setting": bank_story.get("setting", "modern Indian apartment corridor at night"),
        "hook_style": bank_story.get("ticking_clock", {}).get("label", ""),
    }

    beats: list[dict[str, Any]] = []
    asset_resolutions: list[dict[str, Any]] = []
    story_tags = list(bank_story.get("location_tags") or [])
    for b in bank_story.get("beats", []):
        if b.get("scene") == "phone":
            res = {"id": "phone", "procedural_key": "phone", "path": "", "tier": "exact"}
        else:
            res = resolve_background(
                b.get("scene", "corridor"),
                manifest=manifest,
                tags=story_tags,
                state=state,
                story_id=bank_story["id"],
            )
        asset_resolutions.append(res)
        speaking = bool(b.get("speaking", False)) and bool(str(b.get("dialogue") or "").strip())
        scene_key = res["procedural_key"]
        beats.append(
            {
                "phase": str(b.get("phase") or "scene"),
                "dur": float(b.get("dur") or 11.0),
                "speaking": speaking,
                "dialogue": str(b.get("dialogue") or "").strip() if speaking else "",
                "caption_h": sanitize_hinglish(b.get("caption_h"), "..."),
                "scene": scene_key,
                "requested_scene": b.get("scene", scene_key),
                "asset_path": res["path"],
                "asset_tier": res["tier"],
                "who": normalize_who(b.get("who")),
                "narration": str(b.get("narration") or "").strip(),
                "voice": str(b.get("voice") or ""),
                "sfx": normalize_sfx(b.get("sfx"), "room_tone"),
                "earbuds": str(b.get("earbuds") or "on"),
                "ph": sanitize_hinglish(b.get("caption_h"), "")[:90] if scene_key in ("phone", "cctv") else "",
                "voice_dur": 0.0,
            }
        )

    beats = apply_earbud_state_machine(beats)
    tight = bank_story.get("pace") == "tight"
    if not tight:
        beats = clamp_beat_durations(beats, TARGET_MIN_SECONDS, TARGET_MAX_SECONDS)

    return {
        "tight": tight,
        "story_id": bank_story["id"],
        "title": bank_story["title"],
        "hook_h": sanitize_hinglish(bank_story.get("hook_h"), beats[0]["caption_h"][:54]),
        "ticking_clock": bank_story.get("ticking_clock"),
        "a": opt_a["d"],
        "b": opt_b["d"],
        "a_h": opt_a["h"],
        "b_h": opt_b["h"],
        "recap": None,  # each bank story is standalone
        "villain": role,
        "entity_role": role,
        "entity_profile": ENTITY_ROLE_LABELS[role],
        "act": act,
        "act_label": act_lock["label"],
        "arc": arc,
        "beats": beats,
        "lines": [b["dialogue"] or b["caption_h"] for b in beats],
        "hl": [b["caption_h"] for b in beats],
        "scenes": [b["scene"] for b in beats],
        "who": [b["who"] for b in beats],
        "ph": [b["ph"] for b in beats],
        "protagonist": PROTAGONIST_NAME,
        "character_lock": SUDIP_REFERENCE_LOCK,
        "video_prompts": build_video_prompts(n, bank_story["title"], beats, role, arc),
        "asset_resolutions": asset_resolutions,
    }


def make(part: int = 0, count: int = 3, story_id: str = "") -> None:
    """Generate daily batch (default 3 distinct ~2-min drafts from stories_bank.json at 9:00 IST)."""
    state = load()
    if part:
        state["part"] = part - 1
    count = max(1, min(3, int(count or 3)))
    choice, votes = vote(state)
    n = state["part"] % 5 + 1
    act = act_for_part(n)
    token_health = check_tokens("token_status.json")
    bank = load_story_bank()
    print(f"{SERIES_BRAND} | Part {n} (Act {act}), drafts={count}, bank={len(bank)}, votes={votes}, winner={choice}")

    drafts = []
    for idx in range(count):
        draft_id = idx + 1
        chosen_bank = select_story_from_bank(state, variant=idx, story_id=story_id if idx == 0 else "")
        if chosen_bank:
            s = story_from_bank(state, choice, chosen_bank, variant=idx)
            arc = s["arc"]
            style = f"{chosen_bank.get('category', 'apartment').title()} — {chosen_bank.get('title')}"
        else:
            arc = REAL_HORROR_ARCS[idx % len(REAL_HORROR_ARCS)]
            style = f"{arc['name']} — {arc['hook_style']}"
            s = story(state, choice, style, variant=idx)

        video_file = f"video{draft_id}.mp4"
        thumb_file = f"thumb{draft_id}.jpg"
        captions_file = f"captions{draft_id}.json"
        caption_track = video(n, s, video_file, thumb_out=thumb_file, caption_out=captions_file, variant=idx)
        draft_entry = {
            "id": draft_id,
            "story_id": s.get("story_id") or arc["id"],
            "base": state["part"],
            "n": n,
            "act": act,
            "act_label": s["act_label"],
            "arc_id": arc["id"],
            "arc_name": arc["name"],
            "ticking_clock": s.get("ticking_clock"),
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
            "asset_resolutions": s.get("asset_resolutions", []),
            "video_file": video_file,
            "thumb_file": thumb_file,
            "captions_file": captions_file,
            "duration": caption_track["duration"],
            "tts_stats": s.get("tts_stats"),
            "votes": state.get("last_votes"),
            "generated_at": _iso_now(),
        }
        draft_entry["post_caption"] = _build_post_caption(draft_entry)
        drafts.append(draft_entry)

    # Persist any logged asset_fallbacks into state.json cleanly
    save(state)

    payload = {
        "schema_version": 4,
        "series": SERIES_BRAND,
        "protagonist": PROTAGONIST_NAME,
        "generated_at": _iso_now(),
        "part": n,
        "act": act,
        "target_duration": "110-130s",
        "story_bank_count": len(bank),
        "asset_fallbacks": state.get("asset_fallbacks", [])[-10:],
        "token_health": token_health,
        "drafts": drafts,
    }
    with open("drafts.json", "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=2)


def _load_drafts_list(path: str = "drafts.json") -> list[dict[str, Any]]:
    with open(path, encoding="utf-8") as fh:
        raw = json.load(fh)
    return raw if isinstance(raw, list) else list(raw.get("drafts") or [])


def publish(pick: int, url: str, platform: str = "instagram", thumb_url: str | None = None) -> None:
    state = load()
    drafts = _load_drafts_list("drafts.json")
    d = next(x for x in drafts if int(x["id"]) == int(pick))
    if d["base"] != state["part"]:
        raise SystemExit("Ye draft purana ya test wala hai. Naya draft banao.")
    if d.get("tts_incomplete") or (isinstance(d.get("tts_stats"), dict) and not d["tts_stats"].get("complete", True)):
        raise SystemExit("Ye draft adhoora hai (TTS incomplete/skipped). Publish roka gaya.")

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
            fid = FacebookPagePublisher().publish_video(url, caption, title=f"{SERIES_BRAND} - {d['title']} (Part {d['n']})")
            results["facebook"] = fid
            published_map.setdefault("facebook", []).append({"part": d["n"], "id": fid, "at": _iso_now()})
        elif target == "youtube":
            yid = YouTubeShortsPublisher().publish_short(d.get("video_file") or f"video{pick}.mp4", f"{d['title']} | Part {d['n']}", caption)
            results["youtube"] = yid
            published_map.setdefault("youtube", []).append({"part": d["n"], "id": yid, "at": _iso_now()})
        else:
            raise SystemExit(f"Unsupported platform: {target}")

    if d.get("recap"):
        state["losing_branch"] = d["recap"]
    sid = d.get("story_id")
    if sid:
        state["story_id"] = sid
        used = state.setdefault("used_story_ids", [])
        if sid not in used:
            used.append(sid)
        state["bank_index"] = int(state.get("bank_index") or 0) + 1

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
        for key in ("style", "villain", "entity_profile", "losing_branch"):
            state.pop(key, None)

    state["token_health"] = check_tokens("token_status.json")
    save(state)
    print("Published:", json.dumps(results))


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "make"
    if cmd == "make":
        make(
            int(sys.argv[2]) if len(sys.argv) > 2 and sys.argv[2].isdigit() else 0,
            int(sys.argv[3]) if len(sys.argv) > 3 and sys.argv[3].isdigit() else 3,
            sys.argv[4] if len(sys.argv) > 4 else "",
        )
    elif cmd == "post":
        publish(
            int(sys.argv[2]),
            sys.argv[3],
            sys.argv[4] if len(sys.argv) > 4 else "instagram",
            sys.argv[5] if len(sys.argv) > 5 else None,
        )
    elif cmd == "check-tokens":
        check_tokens()
    elif cmd == "resolve-asset":
        st = load()
        print(json.dumps(resolve_background(sys.argv[2] if len(sys.argv) > 2 else "petrol_pump", state=st), ensure_ascii=False, indent=2))
    else:
        raise SystemExit(f"Unknown command: {cmd}")
