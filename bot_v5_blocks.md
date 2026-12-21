# bot.py v5.0: remove / add blocks

## `speak`

### Remove this

```python
def speak(text: str, out: str) -> None:
    """Synthesize ONLY Sudip's short spoken dialogue line (natural Indian male voice)."""
    body = {
        "contents": [
            {
                "parts": [
                    {
                        "text": text,
                        "speech_metadata": {
                            "style": (
                                "Sudip, early-20s Indian male speaking softly to himself late at night inside a quiet flat, "
                                "natural conversational Hindi, restrained tension, NOT a dramatic documentary narrator"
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
            run(
                [
                    "ffmpeg", "-y", *fmt, "-i", "raw.bin",
                    "-af", "highpass=f=90,acompressor=threshold=-20dB:ratio=2.4:attack=12:release=120,alimiter=limit=0.92",
                    "-ar", "48000", "-ac", "1", out,
                ]
            )
            return
        except Exception as exc:
            last_err = exc
            print(f"TTS fallback triggered ({model_name}): {exc}")

    raise RuntimeError(f"TTS dono models par fail hua: {last_err}")
```

### Add this

```python
def speak(text: str, out: str, role: str = "sudip") -> None:
    """Synthesize one spoken line with a voice picked by role (sudip, narrator, stranger)."""
    voice_name, style = {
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
    }[role]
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

    last_err: Exception | None = None
    for model_name in (TTS_MODEL, TTS_FALLBACK_MODEL):
        try:
            d = gemini(model_name, body)["inlineData"]
            with open("raw.bin", "wb") as fh:
                fh.write(base64.b64decode(d["data"]))
            mime = (d.get("mimeType") or "").lower()
            fmt = ["-f", "s16le", "-ar", "24000", "-ac", "1"] if ("l16" in mime or "pcm" in mime) else []
            run(
                [
                    "ffmpeg", "-y", *fmt, "-i", "raw.bin",
                    "-af", "highpass=f=90,acompressor=threshold=-20dB:ratio=2.4:attack=12:release=120,alimiter=limit=0.92",
                    "-ar", "48000", "-ac", "1", out,
                ]
            )
            return
        except Exception as exc:
            last_err = exc
            print(f"TTS fallback triggered ({model_name}): {exc}")

    raise RuntimeError(f"TTS dono models par fail hua: {last_err}")
```

## `sudip`

### Remove this

```python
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
    fd.ellipse(p(126, 216, 334, 360), fill=(76, 54, 42, 46))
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
```

### Add this

```python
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
```

## `_build_timeline_audio`

### Remove this

```python
def _build_timeline_audio(shots: list[dict], out_wav: str) -> list[float]:
    """Mixes ONLY Sudip's spoken dialogue clips at exact beat windows + realistic SFX beds.

    Non-speaking beats remain narration-free with knock, doorbell, WhatsApp ring, heartbeat,
    footsteps, voice-note glitch, room tone, and sting SFX.
    """
    total = max(TARGET_MIN_SECONDS, sum(float(s["dur"]) for s in shots))
    inputs: list[str] = [
        "-f", "lavfi", "-t", f"{total:.2f}", "-i", "anoisesrc=color=brown:amplitude=0.08",  # 0: room tone
        "-f", "lavfi", "-t", f"{total:.2f}", "-i", "sine=frequency=50",                      # 1: subtle sub drone
    ]
    filter_parts: list[str] = [
        "[0:a]lowpass=f=380,highpass=f=55,volume=0.32[rt];",
        "[1:a]lowpass=f=85,tremolo=f=0.9:d=0.6,volume=0.18[sub];",
    ]
    sfx_labels = ["[rt]", "[sub]"]
    vox_labels: list[str] = []
    idx = 2
    cursor = 0.0

    for shot in shots:
        dur = float(shot["dur"])
        sfx = normalize_sfx(shot.get("sfx", "room_tone"))
        delay_ms = int(cursor * 1000)

        if sfx == "knock":
            for off in (0.35, 0.72):
                inputs += ["-f", "lavfi", "-t", "0.14", "-i", "anoisesrc=color=pink:amplitude=0.9"]
                filter_parts.append(
                    f"[{idx}:a]bandpass=f=240:width_type=h:w=180,afade=t=out:st=0.01:d=0.12,"
                    f"adelay={int((cursor + off) * 1000)}:all=1,volume=1.15[s{idx}];"
                )
                sfx_labels.append(f"[s{idx}]")
                idx += 1
        elif sfx == "doorbell":
            for off, freq in ((0.25, 784), (0.62, 659)):
                inputs += ["-f", "lavfi", "-t", "0.45", "-i", f"sine=frequency={freq}"]
                filter_parts.append(
                    f"[{idx}:a]volume=0.14,afade=t=out:st=0.06:d=0.38,adelay={int((cursor + off) * 1000)}:all=1[s{idx}];"
                )
                sfx_labels.append(f"[s{idx}]")
                idx += 1
        elif sfx == "whatsapp_ring":
            for off in (0.2, 0.85):
                inputs += ["-f", "lavfi", "-t", "0.28", "-i", "sine=frequency=1046"]
                filter_parts.append(
                    f"[{idx}:a]volume=0.09,tremolo=f=12:d=0.8,afade=t=out:st=0.08:d=0.20,adelay={int((cursor + off) * 1000)}:all=1[s{idx}];"
                )
                sfx_labels.append(f"[s{idx}]")
                idx += 1
        elif sfx == "voice_note_glitch":
            inputs += ["-f", "lavfi", "-t", "0.26", "-i", "sine=frequency=1280"]
            filter_parts.append(
                f"[{idx}:a]volume=0.06,afade=t=out:st=0.02:d=0.22,adelay={delay_ms + 300}:all=1[s{idx}];"
            )
            sfx_labels.append(f"[s{idx}]")
            idx += 1
        elif sfx == "heartbeat":
            for beat_off in range(0, max(1, int(dur)), 1):
                inputs += ["-f", "lavfi", "-t", "0.22", "-i", "sine=frequency=58"]
                filter_parts.append(
                    f"[{idx}:a]volume=0.36,afade=t=out:st=0.03:d=0.18,adelay={int((cursor + beat_off + 0.1) * 1000)}:all=1[s{idx}];"
                )
                sfx_labels.append(f"[s{idx}]")
                idx += 1
        elif sfx == "footsteps":
            for step_off in (0.5, 1.35, 2.2):
                if step_off < dur - 0.3:
                    inputs += ["-f", "lavfi", "-t", "0.10", "-i", "anoisesrc=color=brown:amplitude=0.7"]
                    filter_parts.append(
                        f"[{idx}:a]lowpass=f=320,afade=t=out:st=0.01:d=0.09,adelay={int((cursor + step_off) * 1000)}:all=1,volume=0.65[s{idx}];"
                    )
                    sfx_labels.append(f"[s{idx}]")
                    idx += 1
        elif sfx in ("lock_rattle", "sting"):
            freq = 92 if sfx == "sting" else 420
            amp = "0.42" if sfx == "sting" else "0.16"
            inputs += ["-f", "lavfi", "-t", "1.4", "-i", f"sine=frequency={freq}"]
            filter_parts.append(
                f"[{idx}:a]volume={amp},afade=t=out:st=0.12:d=1.25,adelay={delay_ms + 200}:all=1[s{idx}];"
            )
            sfx_labels.append(f"[s{idx}]")
            idx += 1

        # Add Sudip's dialogue clip ONLY when this beat has speaking=True
        v_path = shot.get("voice_clip")
        if v_path and os.path.exists(v_path):
            v_delay = int((cursor + float(shot.get("voice_offset", 0.25))) * 1000)
            inputs += ["-i", v_path]
            filter_parts.append(f"[{idx}:a]adelay={v_delay}:all=1,volume=1.05[v{idx}];")
            vox_labels.append(f"[v{idx}]")
            idx += 1

        cursor += dur

    filter_parts.append(f"{''.join(sfx_labels)}amix=inputs={len(sfx_labels)}:duration=longest:normalize=0[sfx_raw];")
    if vox_labels:
        filter_parts.append(f"{''.join(vox_labels)}amix=inputs={len(vox_labels)}:duration=longest:normalize=0,asplit=2[vox_m][vox_sc];")
        filter_parts.append("[sfx_raw][vox_sc]sidechaincompress=threshold=0.03:ratio=6:attack=20:release=240[sfx_d];")
        filter_parts.append("[vox_m][sfx_d]amix=inputs=2:duration=longest:normalize=0,loudnorm=I=-14:TP=-1.5:LRA=11[a]")
    else:
        filter_parts.append("[sfx_raw]loudnorm=I=-14:TP=-1.5:LRA=11[a]")

    run([
        "ffmpeg", "-v", "error", "-y",
        *inputs,
        "-filter_complex", "".join(filter_parts),
        "-map", "[a]", "-ar", "48000", "-ac", "1", "-t", f"{total:.2f}", out_wav,
    ])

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
```

### Add this

```python
def _build_timeline_audio(shots: list[dict], out_wav: str) -> list[float]:
    """Mixes ONLY Sudip's spoken dialogue clips at exact beat windows + realistic SFX beds.

    Non-speaking beats remain narration-free with knock, doorbell, WhatsApp ring, heartbeat,
    footsteps, voice-note glitch, room tone, and sting SFX.
    """
    total = max(TARGET_MIN_SECONDS, sum(float(s["dur"]) for s in shots))
    inputs: list[str] = [
        "-f", "lavfi", "-t", f"{total:.2f}", "-i", "anoisesrc=color=brown:amplitude=0.08",  # 0: room tone
        "-f", "lavfi", "-t", f"{total:.2f}", "-i", "sine=frequency=50",                      # 1: subtle sub drone
    ]
    filter_parts: list[str] = [
        "[0:a]lowpass=f=380,highpass=f=55,volume=0.32[rt];",
        "[1:a]lowpass=f=85,tremolo=f=0.9:d=0.6,volume=0.18[sub];",
    ]
    sfx_labels = ["[rt]", "[sub]"]
    vox_labels: list[str] = []
    idx = 2
    cursor = 0.0

    for shot in shots:
        dur = float(shot["dur"])
        sfx = normalize_sfx(shot.get("sfx", "room_tone"))
        delay_ms = int(cursor * 1000)

        if sfx == "knock":
            for off in (0.35, 0.72):
                inputs += ["-f", "lavfi", "-t", "0.14", "-i", "anoisesrc=color=pink:amplitude=0.9"]
                filter_parts.append(
                    f"[{idx}:a]bandpass=f=240:width_type=h:w=180,afade=t=out:st=0.01:d=0.12,"
                    f"adelay={int((cursor + off) * 1000)}:all=1,volume=1.15[s{idx}];"
                )
                sfx_labels.append(f"[s{idx}]")
                idx += 1
        elif sfx == "doorbell":
            for off, freq in ((0.25, 784), (0.62, 659)):
                inputs += ["-f", "lavfi", "-t", "0.45", "-i", f"sine=frequency={freq}"]
                filter_parts.append(
                    f"[{idx}:a]volume=0.14,afade=t=out:st=0.06:d=0.38,adelay={int((cursor + off) * 1000)}:all=1[s{idx}];"
                )
                sfx_labels.append(f"[s{idx}]")
                idx += 1
        elif sfx == "whatsapp_ring":
            for off in (0.2, 0.85):
                inputs += ["-f", "lavfi", "-t", "0.28", "-i", "sine=frequency=1046"]
                filter_parts.append(
                    f"[{idx}:a]volume=0.09,tremolo=f=12:d=0.8,afade=t=out:st=0.08:d=0.20,adelay={int((cursor + off) * 1000)}:all=1[s{idx}];"
                )
                sfx_labels.append(f"[s{idx}]")
                idx += 1
        elif sfx == "voice_note_glitch":
            inputs += ["-f", "lavfi", "-t", "0.26", "-i", "sine=frequency=1280"]
            filter_parts.append(
                f"[{idx}:a]volume=0.06,afade=t=out:st=0.02:d=0.22,adelay={delay_ms + 300}:all=1[s{idx}];"
            )
            sfx_labels.append(f"[s{idx}]")
            idx += 1
        elif sfx == "heartbeat":
            for beat_off in range(0, max(1, int(dur)), 1):
                inputs += ["-f", "lavfi", "-t", "0.22", "-i", "sine=frequency=58"]
                filter_parts.append(
                    f"[{idx}:a]volume=0.36,afade=t=out:st=0.03:d=0.18,adelay={int((cursor + beat_off + 0.1) * 1000)}:all=1[s{idx}];"
                )
                sfx_labels.append(f"[s{idx}]")
                idx += 1
        elif sfx == "footsteps":
            for step_off in (0.5, 1.35, 2.2):
                if step_off < dur - 0.3:
                    inputs += ["-f", "lavfi", "-t", "0.10", "-i", "anoisesrc=color=brown:amplitude=0.7"]
                    filter_parts.append(
                        f"[{idx}:a]lowpass=f=320,afade=t=out:st=0.01:d=0.09,adelay={int((cursor + step_off) * 1000)}:all=1,volume=0.65[s{idx}];"
                    )
                    sfx_labels.append(f"[s{idx}]")
                    idx += 1
        elif sfx in ("lock_rattle", "sting"):
            freq = 92 if sfx == "sting" else 420
            amp = "0.42" if sfx == "sting" else "0.16"
            inputs += ["-f", "lavfi", "-t", "1.4", "-i", f"sine=frequency={freq}"]
            filter_parts.append(
                f"[{idx}:a]volume={amp},afade=t=out:st=0.12:d=1.25,adelay={delay_ms + 200}:all=1[s{idx}];"
            )
            sfx_labels.append(f"[s{idx}]")
            idx += 1

        # Add Sudip's dialogue clip ONLY when this beat has speaking=True
        v_path = shot.get("voice_clip")
        if v_path and os.path.exists(v_path):
            v_delay = int((cursor + float(shot.get("voice_offset", 0.25))) * 1000)
            inputs += ["-i", v_path]
            filter_parts.append(f"[{idx}:a]adelay={v_delay}:all=1,volume=1.05[v{idx}];")
            vox_labels.append(f"[v{idx}]")
            idx += 1

        cursor += dur

    filter_parts.append(f"{''.join(sfx_labels)}amix=inputs={len(sfx_labels)}:duration=longest:normalize=0[sfx_raw];")
    if vox_labels:
        filter_parts.append(f"{''.join(vox_labels)}amix=inputs={len(vox_labels)}:duration=longest:normalize=0,asplit=2[vox_m][vox_raw];")
        filter_parts.append(f"[vox_raw]apad=whole_dur={total:.2f}[vox_sc];")  # keep SFX alive after last line
        filter_parts.append("[sfx_raw][vox_sc]sidechaincompress=threshold=0.03:ratio=6:attack=20:release=240[sfx_d];")
        filter_parts.append("[vox_m][sfx_d]amix=inputs=2:duration=longest:normalize=0,loudnorm=I=-14:TP=-1.5:LRA=11[a]")
    else:
        filter_parts.append("[sfx_raw]loudnorm=I=-14:TP=-1.5:LRA=11[a]")

    run([
        "ffmpeg", "-v", "error", "-y",
        *inputs,
        "-filter_complex", "".join(filter_parts),
        "-map", "[a]", "-ar", "48000", "-ac", "1", "-t", f"{total:.2f}", out_wav,
    ])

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
```

## `render`

### Remove this

```python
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
                    revealed = bool(act == 3 and (shot.get("phase") == "sting" or prog > 0.35))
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
```

### Add this

```python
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
```

## `video`

### Remove this

```python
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

    # Synthesize individual TTS clips ONLY when speaking=True (zero constant narrator!)
    temp_clips: list[str] = []
    for bi, beat in enumerate(raw_beats):
        beat["voice_clip"] = None
        beat["voice_dur"] = 0.0
        beat["voice_offset"] = 0.25
        if beat.get("speaking") and beat.get("dialogue"):
            clip_path = f"vox_{variant + 1}_{bi}.wav"
            speak(beat["dialogue"], clip_path)
            vd = _probe_duration(clip_path)
            beat["voice_clip"] = clip_path
            beat["voice_dur"] = vd
            beat["dur"] = max(float(beat.get("dur", 4.5)), vd + 0.75)
            temp_clips.append(clip_path)

    raw_beats = apply_earbud_state_machine(raw_beats)
    raw_beats = clamp_beat_durations(raw_beats, TARGET_MIN_SECONDS, TARGET_MAX_SECONDS)

    master_wav = f"master_{variant + 1}.wav"
    lip_levels = _build_timeline_audio(raw_beats, master_wav)

    cursor = 0.0
    caption_segments = []
    shots = []
    for i, beat in enumerate(raw_beats):
        is_options = beat.get("phase") == "decision"
        dur = float(beat["dur"])
        cap_start = cursor + float(beat.get("voice_offset", 0.25)) if beat.get("speaking") else cursor + 0.15
        cap_end = (cap_start + float(beat["voice_dur"])) if (beat.get("speaking") and beat.get("voice_dur", 0) > 0) else cursor + dur - 0.15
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

    for cp in temp_clips:
        try:
            os.remove(cp)
        except OSError:
            pass
    return caption_track
```

### Add this

```python
def narration_for(beat: dict[str, Any]) -> tuple[str, str]:
    """Return (text, role) for a silent beat. Empty text means no voice."""
    if beat.get("speaking") or beat.get("phase") == "decision":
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

    # Synthesize individual TTS clips ONLY when speaking=True (zero constant narrator!)
    temp_clips: list[str] = []
    for bi, beat in enumerate(raw_beats):
        beat["voice_clip"] = None
        beat["voice_dur"] = 0.0
        beat["voice_offset"] = 0.25
        if beat.get("speaking") and beat.get("dialogue"):
            clip_path = f"vox_{variant + 1}_{bi}.wav"
            speak(beat["dialogue"], clip_path)
            vd = _probe_duration(clip_path)
            beat["voice_clip"] = clip_path
            beat["voice_dur"] = vd
            beat["dur"] = max(float(beat.get("dur", 4.5)), vd + 0.75)
            temp_clips.append(clip_path)
            continue

        text, role_name = narration_for(beat)
        if not text or os.environ.get("NARRATOR", "1") == "0":
            continue
        clip_path = f"vox_{variant + 1}_{bi}.wav"
        try:
            speak(text, clip_path, role=role_name)
        except RuntimeError as exc:
            print(f"Narrator skipped for beat {bi + 1}: {exc}")
            continue
        vd = _probe_duration(clip_path)
        offset = 1.2 if beat.get("sfx") in ("knock", "doorbell", "sting") else 0.3
        beat["voice_clip"] = clip_path
        beat["voice_dur"] = vd
        beat["voice_offset"] = offset
        beat["dur"] = max(float(beat.get("dur", 4.5)), vd + offset + 0.5)
        temp_clips.append(clip_path)

    raw_beats = apply_earbud_state_machine(raw_beats)
    raw_beats = clamp_beat_durations(raw_beats, TARGET_MIN_SECONDS, TARGET_MAX_SECONDS)

    master_wav = f"master_{variant + 1}.wav"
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

    for cp in temp_clips:
        try:
            os.remove(cp)
        except OSError:
            pass
    return caption_track
```

## `story_from_bank`

### Remove this

```python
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
    other = "B" if choice == "A" else "A"
    recap = n > 1 and bool(state.get("a") and state.get("b"))

    opt_a = bank_story.get("option_a") or {"d": state.get("a", "रुक जाओ"), "h": state.get("a_h", "Ruk jao")}
    opt_b = bank_story.get("option_b") or {"d": state.get("b", "भाग जाओ"), "h": state.get("b_h", "Bhaag jao")}
    other_opt = opt_b if other == "B" else opt_a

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
                "sfx": normalize_sfx(b.get("sfx"), "room_tone"),
                "earbuds": str(b.get("earbuds") or "on"),
                "ph": sanitize_hinglish(b.get("caption_h"), "")[:56] if scene_key in ("phone", "cctv") else "",
                "voice_dur": 0.0,
            }
        )

    beats = apply_earbud_state_machine(beats)
    beats = clamp_beat_durations(beats, TARGET_MIN_SECONDS, TARGET_MAX_SECONDS)

    recap_obj = None
    if recap:
        recap_obj = {
            "other": other,
            "choice": choice,
            "other_label_h": state.get(f"{other.lower()}_h") or other_opt.get("h", other),
            "choice_label_h": state.get(f"{choice.lower()}_h") or (opt_a.get("h") if choice == "A" else opt_b.get("h")),
            "fate": other_opt.get("losing_fate_d") or "अंधेरे में रास्ता बंद हो गया और कहानी वहीं खत्म हुई।",
            "fate_h": other_opt.get("losing_fate_h") or "Andhere mein rasta band ho gaya aur kahani wahin khatam hui.",
            "smart_note_h": f"Option {choice} jeeta — smarter choice!",
        }

    return {
        "story_id": bank_story["id"],
        "title": bank_story["title"],
        "hook_h": sanitize_hinglish(bank_story.get("hook_h"), beats[0]["caption_h"][:54]),
        "ticking_clock": bank_story.get("ticking_clock"),
        "a": opt_a["d"],
        "b": opt_b["d"],
        "a_h": opt_a["h"],
        "b_h": opt_b["h"],
        "recap": recap_obj,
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
```

### Add this

```python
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
                "sfx": normalize_sfx(b.get("sfx"), "room_tone"),
                "earbuds": str(b.get("earbuds") or "on"),
                "ph": sanitize_hinglish(b.get("caption_h"), "")[:90] if scene_key in ("phone", "cctv") else "",
                "voice_dur": 0.0,
            }
        )

    beats = apply_earbud_state_machine(beats)
    beats = clamp_beat_durations(beats, TARGET_MIN_SECONDS, TARGET_MAX_SECONDS)

    return {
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
```
