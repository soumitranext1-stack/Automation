import os, json, base64, subprocess, time, random, requests
from PIL import Image, ImageDraw, ImageFont

KEY = os.environ.get("GEMINI_API_KEY", "")
TEXT_MODEL = os.environ.get("TEXT_MODEL") or "gemini-3.8-flash"
TTS_MODEL = os.environ.get("TTS_MODEL") or "gemini-3.8-flash-tts"
IG_ID, IG_TOKEN = os.environ.get("IG_USER_ID"), os.environ.get("IG_TOKEN")
IG = "https://graph.instagram.com/v25.0"
FONT = "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Bold.ttf"
W, H = 1080, 1920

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
    prompt = f"""Hindi (Devanagari) horror kahani, 5 parts, hero 'Kabir'. Ab part {n} likho.
Pichle parts: {state['history'][-(n-1):] if n > 1 else 'nayi kahani shuru karo'}
Audience ne chuna: {choice if n > 1 else '-'}. Gore nahi, sirf suspense.
JSON do: title (max 4 shabd), lines (6 chhote vaakya), a, b (max 4 shabd; part 5 mein bhi do)."""
    p = gemini(TEXT_MODEL, {"contents": [{"parts": [{"text": prompt}]}],
                            "generationConfig": {"responseMimeType": "application/json"}})
    return n, json.loads(p["text"])

def speak(text, out):
    d = gemini(TTS_MODEL, {"contents": [{"parts": [{"text": text, "speech_metadata": {"style": "slow, eerie, whispered horror storytelling"}}]}],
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

def frame(title, text, part, out, scared):
    img = Image.new("RGB", (W, H), (14, 12, 30)); d = ImageDraw.Draw(img)
    f = lambda s: ImageFont.truetype(FONT, s)
    d.ellipse((780, 130, 960, 310), fill=(230, 225, 190))
    def put(t, y, s, col): d.multiline_text((W/2, y), wrap(d, t, f(s)), font=f(s), fill=col, anchor="ma", align="center", spacing=20)
    put(f"Part {part}", 250, 50, (110, 220, 170)); put(title, 350, 90, (255, 90, 110))
    put(text, 620, 62, "white")
    # apna character: yahan rang/shape badal sakte ho
    d.rounded_rectangle((290, 1550, 790, 1920), 140, fill=(150, 80, 40))
    d.ellipse((310, 1120, 770, 1600), fill=(215, 165, 120))
    d.pieslice((300, 1090, 780, 1480), 180, 360, fill=(30, 20, 20))
    for x in (440, 640):
        d.ellipse((x-60, 1290, x+60, 1420), fill="white"); r = 16 if scared else 30
        d.ellipse((x-r, 1355-r, x+r, 1355+r), fill="black")
    d.ellipse((505, 1470, 575, 1550 if scared else 1500), fill=(90, 20, 30))
    img.save(out)

def video(n, s):
    screens = s["lines"] + [f"A: {s['a']}\nB: {s['b']}\nComment mein likho!"]
    clips = []
    for i, line in enumerate(screens):
        frame(s["title"], line.replace("\n", " | ") if i < 6 else f"A: {s['a']}  या  B: {s['b']}? Comment करो!", n, f"{i}.png", i % 2)
    # ek hi voiceover (free limit bachane ke liye), screens barabar time par
    speak(" ".join(s["lines"]) + f" Aap batao. A, {s['a']}. Ya B, {s['b']}?", "voice.wav")
    dur = float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", "voice.wav"]))
    weights = [len(x) for x in screens]
    with open("list.txt", "w") as fh:
        for i, w in enumerate(weights): fh.write(f"file '{i}.png'\nduration {dur*w/sum(weights):.2f}\n")
        fh.write(f"file '{len(weights)-1}.png'\n")
    run(["ffmpeg", "-y", "-f", "concat", "-i", "list.txt", "-i", "voice.wav", "-r", "30", "-c:v", "libx264",
         "-pix_fmt", "yuv420p", "-c:a", "aac", "-ar", "48000", "-movflags", "+faststart", "-shortest", "video.mp4"])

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
