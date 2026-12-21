import os, re, json, array, math, base64, subprocess, time, random, requests
from PIL import Image, ImageDraw, ImageFont

KEY = os.environ.get("GEMINI_API_KEY", "")
TEXT_MODEL = os.environ.get("TEXT_MODEL") or "gemini-3.8-flash"
TTS_MODEL = os.environ.get("TTS_MODEL") or "gemini-3.8-flash-tts"
IG_ID, IG_TOKEN = os.environ.get("IG_USER_ID"), os.environ.get("IG_TOKEN")
IG = "https://graph.instagram.com/v25.0"
FONT = "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Bold.ttf"
LATIN = "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf"  # A/B ke liye
W, H = 1080, 1920
FPS = 24

def gemini(model, body):
    r = requests.post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                      headers={"x-goog-api-key": KEY}, json=body, timeout=300)
    if not r.ok: raise SystemExit(f"Gemini error {r.status_code}: {r.text}")
    return r.json()["candidates"][0]["content"]["parts"][0]

def load():
    try: return json.load(open("state.json", encoding="utf-8"))
    except FileNotFoundError: return {"part": 0, "history": [], "media_id": None}

def vote(state):
    if not (IG_TOKEN and state["media_id"]): return random.choice("AB")
    r = requests.get(f"{IG}/{state['media_id']}/comments",
                     params={"access_token": IG_TOKEN, "fields": "text", "limit": 100}, timeout=60)
    t = [c.get("text", "").strip().upper() for c in r.json().get("data", [])]
    return "B" if t.count("B") > t.count("A") else "A"

def story(state, choice):
    n = state["part"] % 5 + 1
    prompt = f"""Tum Hindi (Devanagari) horror reel ke lekhak ho. 5 parts ki ek original kahani, hero 'Kabir'. Ab part {n} likho.
Pichle parts: {state['history'][-(n-1):] if n > 1 else 'nayi kahani shuru karo, ek naya anokha darr socho'}
Audience ne chuna: {choice if n > 1 else '-'} (kahani usi raste par aage badhe).
Niyam:
- Theek 6 vaakya, har ek 6 se 12 shabd, bol-chaal ki aasaan Hindi.
- Pehla vaakya seedha chaunkane wala ho, jaise koi namumkin baat. Mausam ya jagah ke varnan se shuru mat karo.
- Har vaakya darr badhaye aur thos cheez dikhaye (awaaz, saansein, chehra, phone, parchai). 'ajeeb', 'rahasya' jaise khokhle shabd nahi.
- Chhatha vaakya bada jhatka ho jo adhoora chhode (part 5 mein chaunkane wala ant).
- A aur B dono khatarnaak lagein. Gore nahi.
JSON do: title (max 4 shabd), lines (6 vaakya), a, b (max 4 shabd; part 5 mein bhi do),
scenes (6 items, har vaakya ke liye: bahar, darwaza, andar ya seedhi),
ghost (6 true/false: kis vaakya mein bhoot dikhe, zyada se zyada 3)."""
    p = gemini(TEXT_MODEL, {"contents": [{"parts": [{"text": prompt}]}],
                            "generationConfig": {"responseMimeType": "application/json"}})
    return n, json.loads(p["text"])

def speak(text, out):
    d = gemini(TTS_MODEL, {"contents": [{"parts": [{"text": text, "speech_metadata": {"style": "tense hushed horror narrator, slow, long suspenseful pause after each sentence, fear rising"}}]}],
        "generationConfig": {"responseModalities": ["AUDIO"],
        "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": "Charon"}}}}})["inlineData"]
    open("raw.bin", "wb").write(base64.b64decode(d["data"]))
    mime = d["mimeType"].lower()
    fmt = ["-f", "s16le", "-ar", "24000", "-ac", "1"] if ("l16" in mime or "pcm" in mime) else []
    run(["ffmpeg", "-y", *fmt, "-i", "raw.bin", out])

def run(cmd): subprocess.run(cmd, check=True, capture_output=True)

def wrap(d, text, font):
    lines, cur = [], ""
    for w in text.split():
        t = (cur + " " + w).strip()
        if cur and d.textlength(t, font=font) > W - 160: lines.append(cur); cur = w
        else: cur = t
    return "\n".join(lines + [cur])

def font(size, path=None): return ImageFont.truetype(path or FONT, size)

SCENES = ("bahar", "darwaza", "andar", "seedhi")

def background(scene):
    img = Image.new("RGB", (W, H), (14, 12, 30)); d = ImageDraw.Draw(img)
    if scene == "bahar":
        d.ellipse((500, 640, 580, 720), fill=(230, 225, 190))
        for box in ((230, 900, 850, 1500), (130, 800, 300, 1500), (780, 800, 950, 1500)): d.rectangle(box, fill=(33, 27, 52))
        for x, y, w in ((130, 800, 170), (780, 800, 170), (230, 900, 620)): d.polygon([(x-30, y), (x+w/2, y-170), (x+w+30, y)], fill=(24, 18, 40))
        for x in (185, 370, 660, 835):
            for y in (980, 1180): d.rectangle((x, y, x+60, y+90), fill=(190, 140, 50) if (x, y) == (660, 980) else (8, 6, 16))
        d.pieslice((470, 1270, 610, 1420), 180, 360, fill=(5, 3, 10)); d.rectangle((470, 1345, 610, 1500), fill=(5, 3, 10))
    else:
        d.rectangle((0, 0, W, 1500), fill=(38, 27, 44))
        for x in range(0, W, 120): d.line((x, 0, x, 1500), fill=(30, 21, 36), width=8)
    if scene == "andar":
        for x in (90, 790):
            d.rectangle((x, 760, x+200, 1020), fill=(120, 90, 40)); d.rectangle((x+20, 780, x+180, 1000), fill=(20, 14, 20))
            d.ellipse((x+60, 820, x+140, 920), fill=(90, 80, 80))
        d.rectangle((420, 760, 660, 1300), fill=(5, 3, 10))
    if scene == "seedhi":
        d.rectangle((300, 700, 780, 900), fill=(5, 3, 10))
        for i in range(9):
            y, x = 900 + i*68, 300 - i*30
            d.rectangle((x, y, W-x, y+68), fill=(75-i*3, 52-i*2, 40)); d.line((x, y, W-x, y), fill=(130, 95, 65), width=8)
    d.rectangle((0, 1500, W, H), fill=(9, 7, 16))
    return img

def bhoot(d, x, y, a):
    d.ellipse((x-70, y, x+70, y+160), fill=(0, 0, 0, a))
    d.polygon([(x-90, y+110), (x+90, y+110), (x+160, y+520), (x-160, y+520)], fill=(0, 0, 0, a))
    for dx in (-28, 28): d.ellipse((x+dx-13, y+65, x+dx+13, y+85), fill=(255, 40, 40, a))

def kabir(d, x, y, scared, blink, mouth):
    d.rounded_rectangle((x-170, y+290, x+170, y+700), 100, fill=(150, 80, 40, 255))
    d.ellipse((x-165, y, x+165, y+340), fill=(215, 165, 120, 255))
    d.pieslice((x-175, y-20, x+175, y+250), 180, 360, fill=(30, 20, 20, 255))
    for side in (-1, 1):
        ex, ey = x + side*70, y+170
        if blink: d.line((ex-42, ey, ex+42, ey), fill=(40, 20, 20, 255), width=10)
        else:
            d.ellipse((ex-44, ey-46, ex+44, ey+46), fill=(255, 255, 255, 255))
            r = 11 if scared else 22
            d.ellipse((ex-r, ey-r, ex+r, ey+r), fill=(0, 0, 0, 255))
        lift = 30 if scared else 0
        d.line((ex-40, ey-62-(lift if side > 0 else 0), ex+40, ey-62-(lift if side < 0 else 0)), fill=(30, 20, 20, 255), width=14)
    d.ellipse((x-32, y+260, x+32, y+272+mouth), fill=(90, 20, 30, 255))

def overlay(title, text, part, options=None):
    img = Image.new("RGBA", (W, H)); d = ImageDraw.Draw(img)
    def put(t, y, size, col):
        d.multiline_text((W/2, y), wrap(d, t, font(size)), font=font(size), fill=col, anchor="ma",
                         align="center", spacing=20, stroke_width=4, stroke_fill="black")
    put(f"भाग {part}", 180, 50, (110, 220, 170)); put(title, 270, 80, (255, 90, 110))
    if text: put(text, 430, 68, "white")
    if options:
        for y, letter, opt in zip((460, 660), "AB", options):
            d.rounded_rectangle((80, y, 1000, y+170), 40, fill=(45, 40, 85, 245))
            d.text((180, y+85), letter, font=font(100, LATIN), fill=(255, 210, 90), anchor="mm")
            size = 60
            while size > 30 and d.textlength(opt, font=font(size)) > 690: size -= 4
            d.text((620, y+85), opt, font=font(size), fill="white", anchor="mm")
        put("नीचे कमेंट करो!", 870, 56, (110, 220, 170))
    return img

def loudness(wav):
    pcm = array.array("h", subprocess.check_output(["ffmpeg", "-v", "error", "-i", wav, "-ac", "1", "-ar", "8000", "-f", "s16le", "-"]))
    step = 8000 // FPS
    vals = [sum(map(abs, pcm[i:i+step])) / step for i in range(0, len(pcm), step)]
    top = max(vals) or 1
    return [v / top for v in vals]

def render(shots, voice, out):
    levels = loudness(voice); total = sum(x["dur"] for x in shots)
    # baarish, dheemi goonj aur har scene badalne par bijli ki gadgadahat
    inputs = ["-i", voice, "-f", "lavfi", "-t", f"{total:.2f}", "-i", "anoisesrc=color=pink:amplitude=0.12",
              "-f", "lavfi", "-t", f"{total:.2f}", "-i", "sine=frequency=55"]
    mix = "[2:a]highpass=f=900,lowpass=f=6000,volume=0.25[r];[3:a]tremolo=f=0.5:d=0.8,volume=0.5[h];"
    names = "[1:a][r][h]"
    starts = [sum(x["dur"] for x in shots[:i]) for i in range(len(shots))]
    for k, t in enumerate(starts[1::2]):
        inputs += ["-f", "lavfi", "-t", "2", "-i", "anoisesrc=color=brown:amplitude=0.9"]
        mix += f"[{4+k}:a]lowpass=f=250,afade=t=out:st=0.2:d=1.8,adelay={int(t*1000)}:all=1[t{k}];"; names += f"[t{k}]"
    mix += f"{names}amix=inputs={names.count('[')}:duration=longest:normalize=0,loudnorm=I=-14:TP=-1.5:LRA=11[a]"
    # input 0 = video frames, 1 = awaaz
    ff = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
        *inputs, "-filter_complex", mix, "-map", "0:v", "-map", "[a]", "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-ar", "48000", "-movflags", "+faststart", "-t", f"{total:.2f}", out], stdin=subprocess.PIPE)
    rnd = random.Random(7)
    drops = [(rnd.randrange(W), rnd.randrange(H), rnd.randrange(35, 70)) for _ in range(160)]
    n = 0; end = 0.0
    for i, shot in enumerate(shots):
        bg = background(shot["scene"]); end += shot["dur"]; first = n
        while n < round(end * FPS):
            t = (n - first) / FPS; prog = min(1, t / shot["dur"])
            img = bg.copy(); d = ImageDraw.Draw(img, "RGBA")
            if shot["scene"] == "darwaza":
                gap = int(20 + 250*prog)
                d.rectangle((250, 680, 830, 1500), fill=(2, 1, 5, 255))
                if prog > 0.5:
                    for x in (505, 575): d.ellipse((x-14, 900, x+14, 922), fill=(255, 40, 40, 255))
                for x0, x1 in ((250, 540-gap), (540+gap, 830)):
                    d.rectangle((x0, 680, x1, 1500), fill=(96, 55, 32, 255), outline=(40, 20, 10, 255), width=10)
            if shot["ghost"]: bhoot(d, 850 - int(120*prog), 800, int(255 * min(1, prog*1.6)))
            if shot["scene"] == "bahar":
                for x, y, ln in drops:
                    yy = (y + n*55) % H
                    d.line((x, yy, x-12, yy+ln), fill=(150, 170, 220, 90), width=3)
            level = levels[n] if n < len(levels) else 0
            shake = rnd.randint(-10, 10) if shot["ghost"] and t < 0.6 else 0
            kabir(d, 320 + shake, 1190 + int(6*math.sin(n/10)), shot["ghost"] or i % 2 == 1, n % 70 < 4, int(level*70))
            # dheere zoom (har shot mein andar ya bahar)
            z = 1 + 0.12 * (prog if i % 2 == 0 else 1 - prog)
            cw, ch = W/z, H/z
            img = img.resize((W, H), Image.BILINEAR, box=((W-cw)/2, (H-ch)*0.6, (W+cw)/2, (H-ch)*0.6+ch))
            img.paste(shot["text"], (0, 0), shot["text"])
            if i and i % 2 == 0 and (t < 0.08 or 0.16 < t < 0.24):  # bijli
                img = Image.blend(img, Image.new("RGB", (W, H), (210, 220, 255)), 0.55)
            ff.stdin.write(img.tobytes()); n += 1
    ff.stdin.close()
    if ff.wait(): raise SystemExit("FFmpeg fail")

def timings(wav, weights):
    # screen tab badlo jab awaaz rukti hai
    dur = float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", wav]))
    log = subprocess.run(["ffmpeg", "-i", wav, "-af", "silencedetect=n=-35dB:d=0.4", "-f", "null", "-"], capture_output=True, text=True).stderr
    starts = [float(x) for x in re.findall(r"silence_start: ([\d.]+)", log)]
    ends = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", log)]
    pauses = [(a + b) / 2 for a, b in zip(starts, ends)]
    cuts = [0.0]
    for i in range(1, len(weights)):
        guess = dur * sum(weights[:i]) / sum(weights)
        near = [p for p in pauses if p > cuts[-1] + 1 and abs(p - guess) < 2.5]
        cuts.append(min(near, key=lambda p: abs(p - guess)) if near else max(guess, cuts[-1] + 0.5))
    cuts.append(dur)
    return [b - a for a, b in zip(cuts, cuts[1:])]

def video(n, s):
    lines = s["lines"]
    question = f"आप बताओ। ए, {s['a']}। या बी, {s['b']}?"
    # ek hi voiceover (free limit bachane ke liye)
    speak(" ".join(lines) + " " + question, "voice.wav")
    durs = timings("voice.wav", [len(x) for x in lines + [question]])
    scenes, ghosts = s.get("scenes", []), s.get("ghost", [])
    shots = []
    for i, line in enumerate(lines + [""]):
        last = i == len(lines)
        scene = scenes[i] if i < len(scenes) and scenes[i] in SCENES else SCENES[min(i, len(lines)-1) % 4]
        shots.append({"dur": durs[i], "scene": scene, "ghost": last or (i < len(ghosts) and ghosts[i] is True),
                      "text": overlay(s["title"], line, n, (s["a"], s["b"]) if last else None)})
    render(shots, "voice.wav", "video.mp4")

def post(url, caption):
    def call(path, **data):
        r = requests.post(f"{IG}/{path}", data={**data, "access_token": IG_TOKEN}, timeout=120)
        if not r.ok: raise SystemExit("Instagram error: " + r.text)
        return r.json()["id"]
    cid = call(f"{IG_ID}/media", media_type="REELS", video_url=url, caption=caption)
    for _ in range(40):
        time.sleep(15)
        st = requests.get(f"{IG}/{cid}", params={"fields": "status_code", "access_token": IG_TOKEN}, timeout=60).json()
        if st.get("status_code") == "FINISHED": return call(f"{IG_ID}/media_publish", creation_id=cid)
    raise SystemExit(f"Instagram processing fail: {st}")

def save(state): json.dump(state, open("state.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)

if __name__ == "__main__":
    import sys
    if sys.argv[1] == "make":
        state = load(); n, s = story(state, vote(state)); video(n, s)
        state["part"] += 1; state["history"] = (state["history"] + [" ".join(s["lines"])])[-5:]; save(state)
        open("caption.txt", "w", encoding="utf-8").write(f"{s['title']} - Part {n}\nA ya B? Comment karo!\n#horrorstory #hindikahani (AI se bani)")
    else:
        state = load(); state["media_id"] = post(sys.argv[2], open("caption.txt", encoding="utf-8").read()); save(state)
