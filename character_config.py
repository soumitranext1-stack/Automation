"""Character design locks, 2026 Indian urban horror arcs, and AI video-prompt specs.

Protagonist is Sudip (early-20s Indian male, realistic everyday look).
Legacy wrapper `kabir` in bot.py delegates to Sudip for backwards compatibility.
"""

from __future__ import annotations

PROTAGONIST_NAME = "Sudip"
SERIES_BRAND = "Sudip Ki Raat"

# Locked visual reference injected into every story, thumbnail, and AI video prompt
# so Sudip looks consistent, believable, and street-real across Parts 1-5.
SUDIP_REFERENCE_LOCK = {
    "name": "Sudip",
    "age": "22-24",
    "identity": "Indian male, early 20s, lean-fit build, neat dark short-cropped hair, light stubble",
    "skin": "natural warm medium-brown skin with real pores, subtle under-eye fatigue, zero AI-plastic smoothing",
    "wardrobe": "dark charcoal zip hoodie or muted navy overshirt over plain heather-grey t-shirt, realistic wired/TWS earbuds, matte black smartphone",
    "expression_rules": "grounded natural micro-expressions, believable squinting/listening posture, subtle brow tension, no theatrical over-acting",
    "camera_rule": "real handheld smartphone / hallway CCTV / door peephole POV, subtle grain, natural shadows, zero cartoon or painting textures",
}

ENTITY_ACT_LOCKS = {
    1: {
        "act": 1,
        "label": "Act 1: Normal Human",
        "entity_look": (
            "completely ordinary-looking Indian neighbor/visitor in everyday shirt or hoodie, "
            "normal posture, soft neutral expression, standing under realistic warm tube-light or "
            "peephole fisheye lighting so the viewer completely lowers their guard"
        ),
        "camera_style": (
            "realistic apartment corridor CCTV / door peephole / handheld iPhone night shot, "
            "subtle sensor grain, harsh doorway rim light, natural shadows"
        ),
        "sfx_cue": "distant ceiling fan hum, soft hallway footsteps, crisp double knock on wooden door",
        "twist_level": "grounded-normal",
    },
    2: {
        "act": 2,
        "label": "Act 2: Uncanny Details",
        "entity_look": (
            "same ordinary clothes and face as Act 1, now slightly too still: "
            "subtle reflection/shadow lag, blinking out of sync, head tilted just 6 degrees too far, "
            "voice note or intercom audio slightly delayed behind mouth movement"
        ),
        "camera_style": (
            "low-light handheld phone camera with micro autofocus hunt, faint CCTV scanlines, "
            "flickering tubelight flicker, cool fluorescent shadow contrast, slight chromatic edge"
        ),
        "sfx_cue": "low room-tone drone, muffled audio glitch, slow irregular breathing, distant lift ding",
        "twist_level": "uncanny-escalation",
    },
    3: {
        "act": 3,
        "label": "Act 3: The Twist Reveal",
        "entity_look": (
            "same recognizable visitor from Parts 1-4 revealed as the entity: "
            "desaturated ashen cold skin tone, hollow low-key framing, stark milky-white/pale glowing eyes "
            "(ZERO cheesy fangs, ZERO slime, ZERO neon MS-Paint aura), slow unnatural head and eye movement "
            "toward the peephole or phone lens"
        ),
        "camera_style": (
            "high-contrast desaturated found-footage reveal, harsh doorway backlight, deep crushed blacks, "
            "heavy night ISO grain, abrupt silence drop before final frame"
        ),
        "sfx_cue": "sudden room-tone cut, low 48Hz heartbeat thud, faint metallic lock rattle, dry breath near mic",
        "twist_level": "full-reveal",
    },
}

# 2026 Indian urban apartment suspense templates used across the 3 daily drafts.
REAL_HORROR_ARCS = (
    {
        "id": "doorbell_cctv",
        "name": "Doorbell / Peephole Knock",
        "setting": "modern Indian 3rd-floor apartment corridor at 2:14 AM",
        "hook_style": "late-night knock / parcel or voice-note excuse outside the main door",
        "sample_hook": "Bhai gate khol, tera parcel niche gir gaya tha.",
        "scenes_bias": ("darwaza", "peephole", "cctv", "corridor"),
    },
    {
        "id": "voice_note_call",
        "name": "Missed Call / Voice Note Glitch",
        "setting": "rented 1BHK bedroom lit only by phone screen and AC indicator at 1:47 AM",
        "hook_style": "missed call or forwarded voice note recorded from inside the corridor",
        "sample_hook": "Wait... is voice note ke peeche mere hi darwaze ki awaaz kaise hai?",
        "scenes_bias": ("phone", "room", "khidki", "darwaza"),
    },
    {
        "id": "lift_corridor",
        "name": "Apartment Lift / Mirror Lag",
        "setting": "dimly lit apartment stairwell, elevator lobby, and wall mirror at 2:38 AM",
        "hook_style": "CCTV motion alert or reflection lagging half a second behind Sudip",
        "sample_hook": "Isne mera naam kaise jaana? Maine toh building mein kisi ko bataya bhi nahi.",
        "scenes_bias": ("lift", "cctv", "aaina", "seedhi"),
    },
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
)

# Legacy alias support for existing workflows/imports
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


def normalize_entity_role(role: str) -> str:
    r = (role or "").strip().lower()
    if r in ENTITY_ROLES:
        return r
    return "neighbor"


def build_video_prompts(part_num: int, title: str, scenes: list[str], whos: list[str], entity_role: str, arc: dict, hl_lines: list[str]) -> list[dict]:
    """Build photorealistic AI video-generation prompts locked to Sudip and the current Act."""
    act = act_for_part(part_num)
    lock = ENTITY_ACT_LOCKS[act]
    role_desc = ENTITY_ROLE_LABELS.get(normalize_entity_role(entity_role), ENTITY_ROLE_LABELS["neighbor"])
    prompts = []

    for idx, line in enumerate(hl_lines):
        scene = normalize_scene(scenes[idx] if idx < len(scenes) else "corridor")
        who = normalize_who(whos[idx] if idx < len(whos) else "none")
        subject_block = (
            f"Protagonist ({SUDIP_REFERENCE_LOCK['name']}): {SUDIP_REFERENCE_LOCK['identity']}, {SUDIP_REFERENCE_LOCK['skin']}, "
            f"wearing {SUDIP_REFERENCE_LOCK['wardrobe']}. {SUDIP_REFERENCE_LOCK['expression_rules']}."
        )
        if who == "none":
            entity_block = "No visitor visible in frame yet; empty space creates tension."
        elif who == "hand":
            entity_block = "Close crop of ordinary human hand resting calmly on door frame or knock point."
        elif who == "reflection":
            entity_block = f"Subtle mirror/glass reflection of {role_desc}; slight timing lag in Act 2+."
        elif who == "shadow":
            entity_block = "Long grounded shadow under doorway crack or corridor tube light shifting slowly."
        else:
            entity_block = f"Subject at doorway/corridor: {role_desc}. {lock['entity_look']}."

        if scene == "cctv":
            cam = "overhead apartment corridor CCTV camera, fisheye distortion, subtle timestamp '02:14:09 AM CAM-03', low-bitrate night noise"
        elif scene == "peephole":
            cam = "circular wide-angle brass door peephole POV, curved hallway distortion, harsh corridor rim light"
        elif scene == "phone":
            cam = "over-the-shoulder handheld smartphone POV held by Sudip in a dark bedroom, blue screen glow on real skin texture"
        elif scene == "lift":
            cam = "handheld vertical smartphone shot inside brushed-steel Indian apartment elevator, warm flickering overhead panel"
        elif scene == "aaina":
            cam = "bathroom/hallway mirror shot over Sudip's shoulder, slight fluorescent hum, realistic condensation edges"
        elif scene == "darwaza":
            cam = "eye-level handheld shot facing laminated wooden apartment door with safety chain and brass latch"
        elif scene == "seedhi":
            cam = "vertical stairwell landing shot looking down painted concrete steps with motion-sensor LED flicker"
        elif scene == "khidki":
            cam = "dark bedroom window with security grill looking toward opposite apartment block lights at 2 AM"
        elif scene == "room":
            cam = "tight handheld 1BHK rented room shot, bedsheet/desk/AC indicator light, natural low-key shadows"
        else:
            cam = "narrow Indian apartment corridor with tiled floor, numbered wooden doors, cool tubelight shadows"

        prompt = (
            f"Vertical 9:16 photorealistic found-footage horror reel shot ({lock['label']}). "
            f"Setting: {arc['setting']}. Camera: {cam}. "
            f"{subject_block} {entity_block} "
            f"Visual style: {lock['camera_style']}. "
            f"Narrative beat: \"{line}\". "
            f"Audio bed note: {lock['sfx_cue']}. "
            f"Negative constraints: zero cartoon look, zero plastic AI skin, zero fangs, zero slime, zero neon MS-Paint glow."
        )
        prompts.append(
            {
                "shot": idx + 1,
                "scene": scene,
                "who": who,
                "act": act,
                "beat": line,
                "prompt": prompt,
            }
        )
    return prompts
