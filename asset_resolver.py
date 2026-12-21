"""Deterministic 2D asset resolver & Story Bank loader for Sudip Ki Raat.

Resolution order (never returns blank/black/error):
1. Exact ID match in assets/manifest.json with file present on disk
2. Manifest fallback chain (e.g. petrol_pump -> highway -> dim_roadside)
3. Tag/category similarity match
4. Generic safe fallback ('corridor' or 'room')

Every non-exact resolution is logged in state['asset_fallbacks'] so missing art
can be replaced later without breaking daily 9:00 IST runs.
"""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path
from typing import Any

MANIFEST_PATH = "assets/manifest.json"
STORY_BANK_PATH = "stories_bank.json"
GENERIC_FALLBACK = "corridor"

# Extra keyword -> tag hints when a story requests an unmapped scene name
KEYWORD_TAGS = {
    "petrol": ("highway", "roadside", "fuel"),
    "pump": ("highway", "roadside", "fuel"),
    "fuel": ("highway", "roadside", "fuel"),
    "road": ("highway", "roadside", "outdoor"),
    "dhaba": ("highway", "roadside", "outdoor"),
    "toll": ("highway", "roadside", "outdoor"),
    "highway": ("highway", "roadside", "outdoor"),
    "car": ("highway", "vehicle"),
    "cab": ("highway", "vehicle"),
    "taxi": ("highway", "vehicle"),
    "metro": ("urban_transit", "metro", "corridor"),
    "train": ("urban_transit", "metro", "corridor"),
    "station": ("urban_transit", "metro", "corridor"),
    "stair": ("apartment", "stairs"),
    "seedhi": ("apartment", "stairs"),
    "lift": ("apartment", "elevator"),
    "elevator": ("apartment", "elevator"),
    "parking": ("apartment", "parking", "basement"),
    "basement": ("apartment", "parking", "basement"),
    "kitchen": ("apartment", "pg", "kitchen"),
    "terrace": ("apartment", "rooftop", "outdoor"),
    "roof": ("apartment", "rooftop", "outdoor"),
    "balcony": ("apartment", "window", "outdoor"),
    "window": ("apartment", "window"),
    "mirror": ("apartment", "mirror"),
    "aaina": ("apartment", "mirror"),
    "door": ("apartment", "door"),
    "darwaza": ("apartment", "door"),
    "peep": ("apartment", "door", "pov"),
    "cctv": ("apartment", "surveillance"),
    "cam": ("apartment", "surveillance"),
    "phone": ("apartment", "bedroom"),
}


def _iso_now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat()


def load_manifest(path: str = MANIFEST_PATH) -> dict[str, Any]:
    p = Path(path)
    if not p.exists():
        return {"generic_fallback": GENERIC_FALLBACK, "backgrounds": {}, "props": {}, "characters": {"sudip": {}}}
    with p.open(encoding="utf-8") as fh:
        return json.load(fh)


def load_story_bank(path: str = STORY_BANK_PATH) -> list[dict[str, Any]]:
    p = Path(path)
    if not p.exists():
        return []
    with p.open(encoding="utf-8") as fh:
        data = json.load(fh)
    return list(data.get("stories") or []) if isinstance(data, dict) else list(data)


def _record_fallback(state: dict[str, Any] | None, requested: str, resolved: str, tier: str, story_id: str) -> None:
    if state is None:
        return
    logs = state.setdefault("asset_fallbacks", [])
    # Keep last 50 entries and avoid spamming identical back-to-back logs in same story
    entry = {
        "requested": requested,
        "resolved": resolved,
        "tier": tier,
        "story_id": story_id or state.get("story_id", ""),
        "at": _iso_now(),
    }
    if any(x.get("requested") == requested and x.get("resolved") == resolved and x.get("story_id") == entry["story_id"] for x in logs[-12:]):
        return
    logs.append(entry)
    if len(logs) > 50:
        del logs[:-50]


def _guess_tags(name: str, extra_tags: list[str] | None = None) -> set[str]:
    tags = {t.lower() for t in (extra_tags or []) if t}
    low = (name or "").lower()
    for kw, kw_tags in KEYWORD_TAGS.items():
        if kw in low:
            tags.update(kw_tags)
    return tags


def resolve_background(
    requested_id: str,
    manifest: dict[str, Any] | None = None,
    tags: list[str] | None = None,
    state: dict[str, Any] | None = None,
    story_id: str = "",
) -> dict[str, Any]:
    """Resolve a 2D background deterministically: exact -> fallback chain -> tag match -> generic."""
    mf = manifest if manifest is not None else load_manifest()
    bgs: dict[str, Any] = mf.get("backgrounds") or {}
    req = (requested_id or "").strip().lower()
    generic_id = mf.get("generic_fallback") or GENERIC_FALLBACK

    # 1. Exact match with file present on disk
    if req in bgs:
        entry = bgs[req]
        if Path(entry.get("path", "")).exists():
            return {"id": req, "procedural_key": entry.get("procedural_key", req), "path": entry["path"], "tier": "exact"}

        # 2. Explicit manifest fallback chain
        visited = {req}
        cur_fb = str(entry.get("fallback") or "").strip().lower()
        while cur_fb and cur_fb not in visited:
            visited.add(cur_fb)
            fb_entry = bgs.get(cur_fb)
            if fb_entry and Path(fb_entry.get("path", "")).exists():
                _record_fallback(state, req, cur_fb, "fallback_chain", story_id)
                return {
                    "id": cur_fb,
                    "procedural_key": fb_entry.get("procedural_key", cur_fb),
                    "path": fb_entry["path"],
                    "tier": "fallback_chain",
                }
            cur_fb = str((fb_entry or {}).get("fallback") or "").strip().lower()

    # 3. Deterministic tag / category match
    query_tags = _guess_tags(req, tags)
    if query_tags and bgs:
        best_id, best_score = "", 0
        for bid in sorted(bgs.keys()):
            item = bgs[bid]
            if not Path(item.get("path", "")).exists():
                continue
            item_tags = {t.lower() for t in item.get("tags", [])}
            score = len(query_tags & item_tags)
            if score > best_score:
                best_score = score
                best_id = bid
        if best_id and best_score > 0:
            chosen = bgs[best_id]
            _record_fallback(state, req or "empty", best_id, "tag_match", story_id)
            return {
                "id": best_id,
                "procedural_key": chosen.get("procedural_key", best_id),
                "path": chosen["path"],
                "tier": "tag_match",
            }

    # 4. Guaranteed generic safe fallback (never blank/black/error)
    safe_id = generic_id if generic_id in bgs else (next(iter(sorted(bgs.keys())), GENERIC_FALLBACK))
    safe_entry = bgs.get(safe_id, {"procedural_key": safe_id, "path": f"assets/backgrounds/{safe_id}.svg"})
    _record_fallback(state, req or "empty", safe_id, "generic", story_id)
    return {
        "id": safe_id,
        "procedural_key": safe_entry.get("procedural_key", safe_id),
        "path": safe_entry.get("path", ""),
        "tier": "generic",
    }


def select_story_from_bank(state: dict[str, Any], variant: int = 0, story_id: str = "") -> dict[str, Any] | None:
    """Pick an explicit story_id or the next unused grounded story from stories_bank.json."""
    bank = load_story_bank()
    if not bank:
        return None
    if story_id:
        match = next((s for s in bank if s.get("id") == story_id), None)
        if match:
            return match
    used = set(state.get("used_story_ids") or [])
    fresh = [s for s in bank if s.get("id") not in used]
    pool = fresh if fresh else bank
    base_idx = int(state.get("bank_index") or 0)
    return pool[(base_idx + variant) % len(pool)]
