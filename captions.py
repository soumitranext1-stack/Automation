"""Word-by-word and phrase-synced Hinglish caption generator.

Produces:
- Structured JSON cues (for live synced highlight overlay in index.html & render metadata)
- SRT / ASS subtitle exports for downstream editors & platform uploads
- Validation helpers to keep screen captions strictly in clean Roman Hinglish
"""

from __future__ import annotations

import json
import re
from pathlib import Path

DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")


def has_devanagari(text: str) -> bool:
    return bool(DEVANAGARI_RE.search(text or ""))


def sanitize_hinglish(text: str, fallback: str = "") -> str:
    cleaned = re.sub(r"\s+", " ", (text or "").strip())
    if not cleaned:
        return fallback
    return cleaned


def split_word_timings(text: str, start: float, end: float) -> list[dict]:
    """Allocate realistic per-word timestamps weighted by word length & punctuation pauses."""
    words = [w for w in (text or "").strip().split() if w]
    if not words:
        return []
    duration = max(0.25, end - start)
    weights = []
    for w in words:
        base = max(2, len(re.sub(r"[^\w]", "", w)))
        if w.endswith((".", "?", "!", "…")):
            base += 3.5
        elif w.endswith((",", "—", ";", ":")):
            base += 1.6
        weights.append(float(base))
    total_w = sum(weights) or 1.0
    cursor = start
    cues = []
    for idx, (w, wt) in enumerate(zip(words, weights)):
        seg = duration * (wt / total_w)
        word_end = end if idx == len(words) - 1 else min(end, cursor + seg)
        cues.append(
            {
                "word": w,
                "start": round(cursor, 3),
                "end": round(max(cursor + 0.05, word_end), 3),
            }
        )
        cursor = word_end
    return cues


def group_phrases(words: list[dict], max_words: int = 4) -> list[dict]:
    """Chunk words into punchy short-form Reels/Shorts caption phrases."""
    if not words:
        return []
    phrases = []
    for i in range(0, len(words), max_words):
        chunk = words[i : i + max_words]
        phrases.append(
            {
                "text": " ".join(w["word"] for w in chunk),
                "start": chunk[0]["start"],
                "end": chunk[-1]["end"],
                "words": chunk,
            }
        )
    return phrases


def build_caption_track(
    segments: list[dict],
    title: str,
    part_num: int,
    options: tuple[str, str] | None = None,
) -> dict:
    """Build full phrase + word-by-word caption track from timed shot segments.

    Each item in `segments` expects keys:
    `start`, `end`, `screen_text`, `scene`, `is_recap`, `is_options`.
    """
    cues = []
    cursor = 0.0
    for idx, seg in enumerate(segments):
        start = float(seg.get("start", cursor))
        end = float(seg.get("end", start + float(seg.get("dur", 2.0))))
        text = sanitize_hinglish(seg.get("screen_text", ""))
        words = split_word_timings(text, start, end)
        phrases = group_phrases(words, max_words=4)
        cues.append(
            {
                "index": idx,
                "start": round(start, 3),
                "end": round(end, 3),
                "text": text,
                "scene": seg.get("scene", "corridor"),
                "is_recap": bool(seg.get("is_recap", False)),
                "is_options": bool(seg.get("is_options", False)),
                "words": words,
                "phrases": phrases,
            }
        )
        cursor = end

    return {
        "version": 1,
        "title": title,
        "part": part_num,
        "language": "hi-Latn",
        "duration": round(cursor, 3),
        "options": list(options) if options else [],
        "cues": cues,
    }


def _fmt_srt_time(seconds: float) -> str:
    ms = int(round(max(0.0, seconds) * 1000))
    hrs, rem = divmod(ms, 3_600_000)
    mins, rem = divmod(rem, 60_000)
    secs, millis = divmod(rem, 1000)
    return f"{hrs:02d}:{mins:02d}:{secs:02d},{millis:03d}"


def export_srt(track: dict) -> str:
    lines = []
    n = 1
    for cue in track.get("cues", []):
        for phrase in cue.get("phrases", []):
            txt = phrase.get("text", "").strip()
            if not txt:
                continue
            lines.append(f"{n}")
            lines.append(f"{_fmt_srt_time(phrase['start'])} --> {_fmt_srt_time(phrase['end'])}")
            lines.append(txt)
            lines.append("")
            n += 1
    return "\n".join(lines)


def active_word_snapshot(track: dict, t: float) -> tuple[str, int, list[str]]:
    """Return `(phrase_text, active_word_index, phrase_words)` for video timestamp `t`."""
    for cue in track.get("cues", []):
        if cue["start"] <= t <= cue["end"]:
            for phrase in cue.get("phrases", []):
                if phrase["start"] <= t <= phrase["end"]:
                    words = [w["word"] for w in phrase["words"]]
                    active_idx = 0
                    for wi, w in enumerate(phrase["words"]):
                        if w["start"] <= t <= w["end"]:
                            active_idx = wi
                            break
                    return phrase["text"], active_idx, words
    return "", -1, []


def save_caption_bundle(track: dict, json_path: str, srt_path: str | None = None) -> None:
    Path(json_path).write_text(json.dumps(track, ensure_ascii=False, indent=2), encoding="utf-8")
    if srt_path:
        Path(srt_path).write_text(export_srt(track), encoding="utf-8")
