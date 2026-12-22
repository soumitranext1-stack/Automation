"""Horror soundtrack built in code (no downloads needed).

Put your own file in assets/audio/<name>.wav|.mp3|.ogg to replace any sound.
Names: knock, creak, heartbeat, sting, riser, ring, footsteps, glitch, breathing, drone.
"""
from __future__ import annotations

import array
import glob
import math
import os
import random
import subprocess
import wave

SR = 24000
TAU = 2 * math.pi


def _empty(sec: float) -> list[float]:
    return [0.0] * int(SR * sec)


def _noise(sec: float, cutoff: float, seed: int) -> list[float]:
    rnd = random.Random(seed)
    k = 1 - math.exp(-TAU * cutoff / SR)
    y, out = 0.0, _empty(sec)
    for i in range(len(out)):
        y += k * (rnd.uniform(-1, 1) - y)
        out[i] = y
    return out


def _norm(x: list[float], peak: float) -> list[float]:
    top = max(map(abs, x), default=0.0) or 1.0
    return [v * peak / top for v in x]


def _tone(out: list[float], at: float, freq: float, amp: float, decay: float, length: float) -> None:
    start = int(at * SR)
    for i in range(min(int(length * SR), len(out) - start)):
        t = i / SR
        out[start + i] += amp * math.sin(TAU * freq * t) * math.exp(-t * decay) * min(1.0, t * 400)


def _knock() -> list[float]:
    out = _empty(1.5)
    click = _noise(0.04, 2500, 3)
    for at, amp in ((0.0, 1.0), (0.36, 0.85), (0.74, 1.0)):
        for freq, a, dec in ((95, 1.0, 16), (190, 0.6, 24), (340, 0.3, 40)):
            _tone(out, at, freq, a * amp, dec, 0.4)
        start = int(at * SR)
        for i, v in enumerate(click):
            out[start + i] += v * amp * 1.6 * (1 - i / len(click))
    return _norm(out, 0.9)


def _creak() -> list[float]:
    out, phase, rnd = _empty(1.8), 0.0, random.Random(5)
    for i in range(len(out)):
        p = i / len(out)
        phase += (38 + 55 * p + 14 * math.sin(p * 23)) / SR
        saw = (phase % 1.0) * 2 - 1
        out[i] = saw ** 5 * math.sin(math.pi * p) * (0.7 + 0.3 * rnd.random())
    return _norm(out, 0.45)


def _heartbeat() -> list[float]:
    out = _empty(5.2)
    for n in range(6):
        for off, amp in ((0.0, 1.0), (0.24, 0.65)):
            _tone(out, n * 0.85 + off, 55, amp, 18, 0.25)
            _tone(out, n * 0.85 + off, 82, amp * 0.5, 24, 0.2)
    return _norm(out, 0.75)


def _sting() -> list[float]:
    out = _empty(2.8)
    for freq in (73, 77, 311, 329, 622, 659, 987):
        _tone(out, 0.0, freq, 0.5 if freq > 100 else 1.0, 1.7, 2.8)
    hit = _noise(0.6, 4000, 9)
    for i, v in enumerate(hit):
        out[i] += v * 2.5 * math.exp(-i / SR * 8)
    return _norm(out, 0.95)


def _riser() -> list[float]:
    out, phase = _empty(3.0), 0.0
    hiss = _noise(3.0, 3000, 11)
    for i in range(len(out)):
        p = i / len(out)
        phase += (90 + 700 * p ** 2) / SR
        out[i] = (math.sin(TAU * phase) * 0.5 + hiss[i]) * p ** 2.5
    return _norm(out, 0.6)


def _ring() -> list[float]:
    out = _empty(1.7)
    for at in (0.0, 0.8):
        for i in range(int(0.55 * SR)):
            t = i / SR
            buzz = math.sin(TAU * 155 * t) + 0.4 * math.sin(TAU * 310 * t)
            gate = 0.5 + 0.5 * math.sin(TAU * 28 * t)
            out[int(at * SR) + i] += buzz * gate * min(1.0, t * 60, (0.55 - t) * 60)
    return _norm(out, 0.5)


def _footsteps() -> list[float]:
    out = _empty(3.6)
    thud = _noise(0.18, 420, 13)
    for n in range(5):
        start, amp = int(n * 0.68 * SR), 0.45 + n * 0.14
        for i, v in enumerate(thud):
            out[start + i] += v * amp * math.exp(-i / SR * 28)
        _tone(out, n * 0.68, 70, amp * 0.12, 30, 0.15)
    return _norm(out, 0.6)


def _glitch() -> list[float]:
    out, rnd, level = _empty(1.1), random.Random(17), 0.0
    for i in range(len(out)):
        if i % 700 == 0:
            level = rnd.choice((0.0, 0.3, 1.0))
        out[i] = level * (rnd.uniform(-1, 1) * 0.6 + 0.4 * math.sin(TAU * 1100 * i / SR))
    return _norm(out, 0.28)


def _breathing() -> list[float]:
    out = _noise(4.2, 1100, 19)
    for i in range(len(out)):
        out[i] *= max(0.0, math.sin(TAU * (i / SR) / 1.4)) ** 2
    return _norm(out, 0.35)


def _drone(total: float) -> list[float]:
    """Low bed that slowly gets louder, so the whole reel builds tension."""
    wind = _noise(total, 260, 23)
    n = len(wind)
    out = [0.0] * n
    for i in range(n):
        t = i / SR
        tone = math.sin(TAU * 55 * t) + 0.8 * math.sin(TAU * 58.3 * t) + 0.35 * math.sin(TAU * 110.7 * t)
        swell = 0.75 + 0.25 * math.sin(TAU * t / 7)
        out[i] = (tone * 0.045 + wind[i] * 0.55) * swell * (0.6 + 0.7 * t / total)
    return out


BUILDERS = {
    "knock": _knock, "creak": _creak, "heartbeat": _heartbeat, "sting": _sting, "riser": _riser,
    "ring": _ring, "footsteps": _footsteps, "glitch": _glitch, "breathing": _breathing,
}

# Story sfx name -> list of (sound, start offset in seconds, volume)
CUES = {
    "knock": [("knock", 0.1, 1.0)],
    "doorbell": [("knock", 0.1, 0.8)],
    "whatsapp_ring": [("ring", 0.1, 0.9)],
    "voice_note_glitch": [("glitch", 0.1, 1.0)],
    "heartbeat": [("heartbeat", 0.0, 0.9), ("breathing", 0.8, 0.6)],
    "footsteps": [("footsteps", 0.2, 1.0)],
    "lock_rattle": [("creak", 0.2, 0.9)],
    "sting": [("sting", 0.0, 1.0), ("glitch", 0.3, 0.6)],
}


def _decode(path: str) -> list[float]:
    pcm = array.array("h", subprocess.check_output(
        ["ffmpeg", "-v", "error", "-i", path, "-ac", "1", "-ar", str(SR), "-f", "s16le", "-"]))
    return [v / 32768 for v in pcm]


def _load(name: str, cache: dict) -> list[float] | None:
    if name not in cache:
        found = glob.glob(os.path.join("assets", "audio", name + ".*"))
        cache[name] = _decode(found[0]) if found else (BUILDERS[name]() if name in BUILDERS else None)
    return cache[name]


def _add(mix: list[float], clip: list[float], at: float, vol: float) -> None:
    start = max(0, int(at * SR))
    for i in range(min(len(clip), len(mix) - start)):
        mix[start + i] += clip[i] * vol


def build_soundtrack(shots: list[dict], out_wav: str) -> None:
    total = sum(float(s["dur"]) for s in shots)
    cache: dict = {}
    custom = _load("drone", cache)
    bed = [custom[i % len(custom)] * 0.35 for i in range(int(total * SR))] if custom else _drone(total)
    voice = [0.0] * len(bed)

    cursor = 0.0
    for shot in shots:
        dur = float(shot["dur"])
        for name, offset, vol in CUES.get(shot.get("sfx"), []):
            _add(bed, _load(name, cache), cursor + offset, vol)
        if shot.get("phase") in ("uncanny", "decision"):
            _add(bed, _load("riser", cache), cursor + max(0.0, dur - 3.0), 0.55)
        path = shot.get("voice_clip")
        if path and os.path.exists(path):
            _add(voice, _norm(_decode(path), 0.8), cursor + float(shot.get("voice_offset", 0.25)), 1.0)
        cursor += dur

    # Duck the bed under speech, then soft-limit the mix
    env, out = 0.0, array.array("h", bytes(2 * len(bed)))
    attack, release = 1 - math.exp(-1 / (SR * 0.02)), 1 - math.exp(-1 / (SR * 0.3))
    for i, v in enumerate(voice):
        level = abs(v)
        env += (attack if level > env else release) * (level - env)
        duck = 1.0 / (1.0 + env * 9)
        out[i] = int(math.tanh((bed[i] * duck + v) * 1.1) * 30000)

    raw = out_wav + ".raw.wav"
    with wave.open(raw, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(out.tobytes())
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", raw, "-af", "loudnorm=I=-14:TP=-1.5:LRA=13",
                    "-ar", "48000", "-t", f"{total:.2f}", out_wav], check=True)
    os.remove(raw)
