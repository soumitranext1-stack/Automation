"""Character design locks, 45-60s beat pacing, strict safe zones, and 2026 horror arcs.

Protagonist: Sudip (early-20s Indian male, grounded everyday look).
Legacy wrapper `kabir` in bot.py delegates to Sudip for backwards compatibility.
"""

from __future__ import annotations

PROTAGONIST_NAME = "Sudip"
SERIES_BRAND = "Sudip Ki Raat"

# Target reel duration (seconds) — approx 2 minutes per Story Bank episode
TARGET_MIN_SECONDS = 110.0
TARGET_MAX_SECONDS = 130.0

# Strict 1080x1920 layout safe zones (prevents clipped phone cards & overlapping A/B boxes)
CANVAS_W = 1080
CANVAS_H = 1920
SAFE_MARGIN_X = 64
PHONE_BOX = (440, 560, 996, 1340)          # Guaranteed inside x<=996 (never clips right edge)
DOOR_ZONE = (230, 440, 850, 1120)          # Door, flat plate, peephole, silhouette live here
CAPTION_Y_CENTER = 1135                    # Live word-highlight caption bar during story beats
AB_ZONE_Y = (1220, 1416)                   # A/B cards strictly BELOW door, door plate & silhouette
AB_CARD_H = 162

# Locked visual reference injected into every story, thumbnail, and AI video prompt
SUDIP_REFERENCE_LOCK = {
    "name": "Sudip",
    "age": "22-24",
    "identity": "Indian male, early 20s, lean-fit build, neat dark short-cropped hair, natural light stubble clipped smoothly to jawline",
    "skin": "natural warm medium-brown skin with real pores, subtle under-eye fatigue, zero AI-plastic smoothing",
    "wardrobe": "dark charcoal zip hoodie or muted navy overshirt over plain heather-grey t-shirt, matte black smartphone",
    "earbud_rule": "strict state machine — once removed, earbuds disappear completely from BOTH ears in every subsequent frame",
    "speaking_rule": "ONLY speak and lip-sync when Sudip has a direct dialogue line; silence/reaction beats stay closed-mouth with SFX only",
    "expression_rules": "grounded natural micro-expressions, subtle brow tension, real breathing, shoulder rise/fall, zero cartoon over-acting",
    "camera_rule": "photorealistic handheld smartphone / apartment CCTV / brass peephole POV, subtle grain, moody doorway rim light",
}

ENTITY_ACT_LOCKS = {
    1: {
        "act": 1,
        "label": "Act 1: Normal Human",
        "entity_look": (
            "completely ordinary-looking Indian visitor/neighbor in everyday polo or windbreaker, "
            "relaxed polite posture, neutral face under warm hallway tubelight or peephole lens so viewers lower their guard"
        ),
        "camera_style": (
            "realistic apartment corridor CCTV / door peephole / handheld iPhone night shot, "
            "subtle sensor grain, harsh doorway rim light, natural shadows"
        ),
        "sfx_cue": "ceiling fan hum, faint corridor footsteps, crisp double knock on wooden door",
        "twist_level": "grounded-normal",
    },
    2: {
        "act": 2,
        "label": "Act 2: Uncanny Details",
        "entity_look": (
            "same ordinary clothes and face as Act 1, now unsettlingly still: "
            "half-second reflection/shadow lag, blink timing slightly off, subtle 6-degree head tilt, "
            "WhatsApp voice note audio echoing behind Sudip's own door"
        ),
        "camera_style": (
            "low-light handheld phone cam with subtle autofocus hunt, faint CCTV scanlines, "
            "cool fluorescent contrast, micro edge chromatic shift"
        ),
        "sfx_cue": "low room-tone drone, WhatsApp glitch echo, slow breath, distant elevator ding",
        "twist_level": "uncanny-escalation",
    },
    3: {
        "act": 3,
        "label": "Act 3: The Twist Reveal",
        "entity_look": (
            "same recognizable visitor from Parts 1-4 revealed as the entity: "
            "dark ashen desaturated skin, hollow low-key framing, stark milky/glowing white eyes "
            "(ZERO cheesy fangs, ZERO slime, ZERO MS-Paint neon aura), slow unnatural head and eye turn toward the lens"
        ),
        "camera_style": (
            "high-contrast desaturated found-footage reveal, harsh doorway backlight, crushed shadows, "
            "heavy night ISO grain, abrupt silence drop before final sting"
        ),
        "sfx_cue": "sudden silence drop, deep 48Hz heartbeat thud, brass latch rattle, hard cut sting",
        "twist_level": "full-reveal",
    },
}

# Grounded 2026 Indian urban/apartment/PG incidents (zero generic filler names or haveli tropes)
REAL_HORROR_ARCS = (
    {
        "id": "doorbell_cctv",
        "name": "2:14 AM Door Knock",
        "setting": "modern Indian 3rd-floor rented 1BHK corridor at 2:14 AM",
        "hook_style": "two normal knocks claiming Blinkit/parcel dropped outside flat 304",
        "sample_hook": "2:14 AM... do baar knock hua. App pe koi order tha hi nahi.",
        "scenes_bias": ("room", "darwaza", "peephole", "cctv"),
    },
    {
        "id": "voice_note_call",
        "name": "Corridor Voice Note",
        "setting": "dim rented PG/1BHK bedroom lit by smartphone glow and AC indicator at 1:47 AM",
        "hook_style": "neighbor's voice note sounds recorded from right outside Sudip's locked door",
        "sample_hook": "Wait... is voice note ke peeche mere hi fan ki awaaz hai.",
        "scenes_bias": ("phone", "room", "darwaza", "khidki"),
    },
    {
        "id": "wifi_peephole",
        "name": "Exact Room Detail",
        "setting": "quiet apartment lift lobby, wall mirror, and hallway CCTV at 2:38 AM",
        "hook_style": "ordinary visitor knows Sudip's exact Wi-Fi name and desk lamp state",
        "sample_hook": "Isne mera Wi-Fi password hint kaise padh liya?",
        "scenes_bias": ("cctv", "peephole", "lift", "aaina"),
    },
)

# Beat pacing blueprint targeting 45-60s (sum = ~52s before tiny TTS variance)
BEAT_TIMELINE_BLUEPRINT = (
    {"phase": "hook", "target_sec": 5.0, "default_sfx": "room_tone"},
    {"phase": "hook", "target_sec": 5.0, "default_sfx": "knock"},
    {"phase": "normal_stranger", "target_sec": 5.5, "default_sfx": "footsteps"},
    {"phase": "normal_stranger", "target_sec": 5.0, "default_sfx": "doorbell"},
    {"phase": "normal_stranger", "target_sec": 5.0, "default_sfx": "room_tone"},
    {"phase": "uncanny", "target_sec": 6.0, "default_sfx": "whatsapp_ring"},
    {"phase": "uncanny", "target_sec": 5.5, "default_sfx": "voice_note_glitch"},
    {"phase": "uncanny", "target_sec": 5.5, "default_sfx": "heartbeat"},
    {"phase": "decision", "target_sec": 6.5, "default_sfx": "heartbeat"},
    {"phase": "sting", "target_sec": 4.0, "default_sfx": "sting"},
)

ENTITY_ROLES = ("neighbor", "delivery", "visitor", "friend")
ENTITY_ROLE_LABELS = {
    "neighbor": "upper-floor neighbor in plain polo tee",
    "delivery": "late-night parcel runner in dark windbreaker",
    "visitor": "soft-spoken visitor in casual checked shirt",
    "friend": "familiar building acquaintance in dark overshirt",
}

SCENES = (
    "darwaza",
    "peephole",
    "cctv",
    "corridor",
    "room",
    "phone",
    "aaina",
    "lift",
    "seedhi",
    "khidki",
    "stair_landing",
    "balcony",
    "highway",
    "dim_roadside",
    "petrol_pump",
    "cab",
    "metro_station",
    "terrace",
    "parking_basement",
    "pg_kitchen",
)

SFX_TYPES = (
    "room_tone",
    "knock",
    "doorbell",
    "footsteps",
    "whatsapp_ring",
    "voice_note_glitch",
    "heartbeat",
    "silence_drop",
    "lock_rattle",
    "sting",
)

GHOSTS = ENTITY_ROLES
WHOS = ("none", "entity", "hand", "shadow", "reflection")

LEGACY_WHO_MAP = {
    "aurat": "entity",
    "budhiya": "entity",
    "bachcha": "entity",
    "saya": "shadow",
    "haath": "hand",
}

LEGACY_SCENE_MAP = {
    "bahar": "corridor",
    "andar": "room",
    "gali": "corridor",
}


def act_for_part(part_num: int) -> int:
    """Map story part (1-5) to Act 1 (normal), Act 2 (uncanny), or Act 3 (twist reveal)."""
    if part_num <= 2:
        return 1
    if part_num <= 4:
        return 2
    return 3


def normalize_scene(scene: str, fallback: str = "corridor") -> str:
    s = (scene or "").strip().lower()
    s = LEGACY_SCENE_MAP.get(s, s)
    return s if s in SCENES else fallback


def normalize_who(who: str) -> str:
    w = (who or "").strip().lower()
    w = LEGACY_WHO_MAP.get(w, w)
    return w if w in WHOS else "none"


def normalize_sfx(sfx: str, fallback: str = "room_tone") -> str:
    v = (sfx or "").strip().lower()
    return v if v in SFX_TYPES else fallback


def normalize_entity_role(role: str) -> str:
    r = (role or "").strip().lower()
    return r if r in ENTITY_ROLES else "neighbor"


def apply_earbud_state_machine(beats: list[dict]) -> list[dict]:
    """Strict irreversible earbud rule: once removed, earbuds stay hidden in ALL later beats."""
    removed = False
    for beat in beats:
        state = str(beat.get("earbuds") or "").strip().lower()
        caption_low = (beat.get("caption_h") or "").lower()
        if state in ("removed", "off", "none", "out") or any(
            k in caption_low for k in ("earbud", "earphone", "nikal", "utaar")
        ) and ("nikal" in caption_low or "utaar" in caption_low or "hataya" in caption_low):
            removed = True
        beat["earbuds"] = "removed" if removed else "on"
    return beats


def clamp_beat_durations(beats: list[dict], min_total: float = TARGET_MIN_SECONDS, max_total: float = TARGET_MAX_SECONDS) -> list[dict]:
    """Scale non-speaking pacing pauses gently so final reel sits strictly inside 45-60 seconds."""
    if not beats:
        return beats
    total = sum(max(2.0, float(b.get("dur", 4.5))) for b in beats)
    if min_total <= total <= max_total:
        for b in beats:
            b["dur"] = round(max(2.0, float(b.get("dur", 4.5))), 2)
        return beats

    target = 118.0 if total < min_total else 126.0
    # Adjust proportionally while respecting spoken dialogue clip minimum lengths
    flex_total = sum(max(0.5, float(b.get("dur", 4.5)) - float(b.get("voice_dur", 0.0))) for b in beats)
    fixed_total = sum(float(b.get("voice_dur", 0.0)) for b in beats)
    needed_flex = max(len(beats) * 0.6, target - fixed_total)
    scale = needed_flex / (flex_total or 1.0)
    for b in beats:
        vd = float(b.get("voice_dur", 0.0))
        cur_flex = max(0.5, float(b.get("dur", 4.5)) - vd)
        new_dur = max(vd + 0.55 if vd > 0 else 2.6, vd + cur_flex * scale)
        b["dur"] = round(new_dur, 2)
    return beats


def build_video_prompts(
    part_num: int,
    title: str,
    beats: list[dict],
    entity_role: str,
    arc: dict,
) -> list[dict]:
    """Build photorealistic AI video-generation prompts locked to Sudip, earbud state, and Act."""
    act = act_for_part(part_num)
    lock = ENTITY_ACT_LOCKS[act]
    role_desc = ENTITY_ROLE_LABELS.get(normalize_entity_role(entity_role), ENTITY_ROLE_LABELS["neighbor"])
    prompts = []

    for idx, beat in enumerate(beats):
        scene = normalize_scene(beat.get("scene", "corridor"))
        who = normalize_who(beat.get("who", "none"))
        earbud_txt = "NO earbuds visible in either ear (removed earlier)" if beat.get("earbuds") == "removed" else "small matte white TWS earbuds worn in both ears"
        speak_txt = (
            f"Sudip speaks natural line softly: \"{beat.get('caption_h', '')}\""
            if beat.get("speaking")
            else "SILENT REACTION BEAT: Sudip does NOT speak, mouth strictly closed, subtle breathing and micro eye/brow movement only"
        )
        subject_block = (
            f"Protagonist ({SUDIP_REFERENCE_LOCK['name']}): {SUDIP_REFERENCE_LOCK['identity']}, {SUDIP_REFERENCE_LOCK['skin']}, "
            f"wearing {SUDIP_REFERENCE_LOCK['wardrobe']}, {earbud_txt}. {speak_txt}."
        )
        if who == "none":
            entity_block = "No stranger visible yet; empty quiet space drives tension."
        elif who == "hand":
            entity_block = "Close realistic crop of an ordinary human hand pausing gently against wooden door frame."
        elif who == "reflection":
            entity_block = f"Mirror/glass reflection of {role_desc}; subtle half-second timing lag."
        elif who == "shadow":
            entity_block = "Grounded long shadow slipping silently under apartment doorway gap."
        else:
            entity_block = f"Visitor in frame: {role_desc}. {lock['entity_look']}."

        if scene == "cctv":
            cam = "overhead hallway CCTV camera, subtle fisheye, timestamp '02:14:09 AM CAM-03', low-bitrate night noise"
        elif scene == "peephole":
            cam = "circular wide-angle brass peephole POV, natural lens falloff, harsh corridor rim light"
        elif scene == "phone":
            cam = "over-the-shoulder handheld smartphone POV held by Sudip in dark room, clean phone screen centered inside safe frame"
        elif scene == "lift":
            cam = "vertical handheld shot inside brushed-steel apartment elevator, subtle overhead panel flicker"
        elif scene == "aaina":
            cam = "over-the-shoulder mirror frame in quiet rented flat, natural low-key contrast"
        elif scene == "darwaza":
            cam = "eye-level handheld shot facing laminated wooden apartment door '304' with brass peephole and safety chain"
        elif scene == "seedhi":
            cam = "concrete stairwell landing under motion-sensor LED flicker"
        elif scene == "khidki":
            cam = "dark bedroom grilled window looking toward opposite apartment block at 2 AM"
        elif scene == "room":
            cam = "tight handheld 1BHK bedroom shot lit by phone screen and AC indicator LED"
        else:
            cam = "narrow tiled Indian apartment corridor, cool tubelight shadows, numbered flat doors"

        prompt = (
            f"Vertical 9:16 photorealistic found-footage horror reel beat ({beat.get('phase', 'scene')} • {lock['label']}). "
            f"Duration: {beat.get('dur', 4.5)}s. Setting: {arc['setting']}. Camera: {cam}. "
            f"{subject_block} {entity_block} "
            f"Visual style: {lock['camera_style']}. "
            f"On-screen caption: \"{beat.get('caption_h', '')}\". "
            f"SFX: {beat.get('sfx', lock['sfx_cue'])}. "
            f"Negative constraints: zero detached mouth/beard artifacts, zero cartoon/MS-Paint ghosts, zero plastic AI skin, zero fangs, zero slime, zero neon aura."
        )
        prompts.append(
            {
                "shot": idx + 1,
                "phase": beat.get("phase", "scene"),
                "dur": beat.get("dur", 4.5),
                "speaking": bool(beat.get("speaking", False)),
                "earbuds": beat.get("earbuds", "on"),
                "scene": scene,
                "who": who,
                "sfx": beat.get("sfx", "room_tone"),
                "act": act,
                "beat": beat.get("caption_h", ""),
                "prompt": prompt,
            }
        )
    return prompts
