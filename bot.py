import os, re, json, array, math, base64, subprocess, sys, time, random, requests
from functools import lru_cache
from PIL import Image, ImageDraw, ImageFont

KEY = os.environ.get("GEMINI_API_KEY", "")
TEXT_MODEL = os.environ.get("TEXT_MODEL") or "gemini-3.8-flash"
TTS_MODEL = os.environ.get("TTS_MODEL") or "gemini-3.8-flash-tts"
IG_ID, IG_TOKEN = os.environ.get("IG_USER_ID"), os.environ.get("IG_TOKEN")
IG = "https://graph.instagram.com/v25.0"
FONT = "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf"
W, H = 1080, 1920
FPS = 24

def gemini(model, body):
    for attempt in range(4):
        r = requests.post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                          headers={"x-goog-api-key": KEY}, json=body, timeout=300)
        if r.ok: return r.json()["candidates"][0]["content"]["parts"][0]
        if r.status_code not in (429, 500, 503) or attempt == 3: break
        time.sleep(30 * (attempt + 1))
    raise RuntimeError(f"Gemini error {r.status_code}: {r.text[:500]}")

def load():
    try: return json.load(open("state.json", encoding="utf-8"))
    except FileNotFoundError: return {"part": 0, "history": [], "media_id": None}

def vote(state):
    """(choice, kitne log ne vote diya). Tie ya 0 vote par A."""
    count = {"A": 0, "B": 0}
    if IG_TOKEN and state.get("media_id"):
        url, params = f"{IG}/{state['media_id']}/comments", {"access_token": IG_TOKEN, "fields": "text", "limit": 100}
        while url:
            j = requests.get(url, params=params, timeout=60).json()
            if "error" in j: print("Comments nahi mile:", j["error"].get("message")); break
            for c in j.get("data", []):
                # "a", "B 🔥", "option b", "बी" sab gine jayenge
                m = re.match(r"\W*(?:option\s*)?(a|b|ए|बी)(?![\w\u0900-\u097F])", c.get("text", "").strip(), re.I)
                if m: count["A" if m[1].lower() in ("a", "ए") else "B"] += 1
            url, params = j.get("paging", {}).get("next"), None
    return ("B" if count["B"] > count["A"] else "A"), sum(count.values())

STYLES = ("ghar ke andar ka darr (parivaar ki awaaz, aaina, darwaza)",
          "phone ya technology wala darr (call, message, video, photo)",
          "raat mein bahar ka darr (seedhi, gali, padosi, lift)")

def story(state, choice, style):
    n = state["part"] % 5 + 1
    recap = n > 1 and bool(state.get("a"))
    other = "B" if choice == "A" else "A"
    villain = state.get("villain")
    villain_line = f"{villain} (poori kahani mein yahi bhoot, badalna nahi)" if villain else "aurat, budhiya, bachcha ya saya mein se jo kahani se mile, ek chuno"
    prompt = f"""Tum Hindi (Devanagari) horror reel ke lekhak ho. 5 parts ki ek original kahani, hero 'Kabir'. Ab part {n} likho.
Pichle parts: {(state['history'][-(n-1):] or 'koi nahi, kahani khud sochkar likho') if n > 1 else 'nayi kahani shuru karo, ek naya anokha darr socho'}
{'Ye titles ho chuke hain, inse bilkul alag socho: ' + str(state.get('titles', [])) if n == 1 else ''}
Is draft ka andaaz: {style}.
Bhoot ka roop: {villain_line}.
Audience ne chuna: {f'{choice}: {state.get(choice.lower())}' if recap else '-'} (kahani usi raste par aage badhe).
{f"Dusra option {other}: {state.get(other.lower())} nahi chuna gaya." if recap else ""}
Niyam:
- Theek 6 vaakya, har ek 6 se 12 shabd, bol-chaal ki aasaan Hindi.
- Pehla vaakya seedha chaunkane wala ho. Mausam ya jagah ke varnan se shuru mat karo.
- Har vaakya darr badhaye aur thos cheez dikhaye. 'ajeeb', 'rahasya' jaise khokhle shabd nahi.
- Chhatha vaakya bada jhatka ho jo adhoora chhode (part 5 mein chaunkane wala ant).
- A aur B dono khatarnaak lagein. Gore nahi.
lines, a, b Devanagari mein (ye awaaz ke liye hain). title, hl, a_h, b_h, agar_h Roman Hinglish mein (ye screen ke liye hain, Devanagari bilkul nahi).
hl = lines ke wahi 6 vaakya Hinglish mein; a_h, b_h, agar_h = a, b, agar Hinglish mein.
JSON do: title (max 4 shabd), lines (6 vaakya), hl, a_h, b_h, agar_h, a, b (max 4 shabd; part 5 mein bhi do),
agar (ek vaakya, max 14 shabd: agar Kabir dusra option chunta to uska kya bura ant hota aur kahani wahin khatam ho jati; sirf recap ke liye, warna khaali),
villain (bhoot ka roop: aurat, budhiya, bachcha ya saya),
scenes (6 items, har vaakya ki jagah ke hisaab se, sirf in mein se: bahar=ghar ke bahar raat, darwaza=darwaza khulna, andar=ghar ke andar, seedhi=seedhiyan, khidki=khidki ya shisha, phone=phone/call/message screen, aaina=aaina ya sheesha, gali=sunsaan gali ya sadak). Scene vaakya se milna chahiye: phone ka zikr ho to phone, khidki ho to khidki, aaina ho to aaina.
who (6 items: us vaakya ke waqt screen par kaun dikhe, sirf in mein se: none, aurat, budhiya, bachcha, saya, haath; 'haath' = sirf haath dikhe). Jo vaakya mein ho wahi dikhao, bina wajah bhoot mat dikhao, kam se kam 2 vaakya mein none.
ph (6 items, Roman Hinglish, max 6 shabd: jis vaakya ka scene phone ho wahan phone screen par kya likha dikhe, jaise unknown number ka message; baaki "")."""
    for attempt in range(2):
        try:
            x = json.loads(gemini(TEXT_MODEL, {"contents": [{"parts": [{"text": prompt}]}],
                           "generationConfig": {"responseMimeType": "application/json"}})["text"])
            assert len(x["lines"]) == 6 and len(x["hl"]) == 6 and all(x[k] for k in ("a", "b", "a_h", "b_h", "title")) and (not recap or (x["agar"] and x["agar_h"]))
            assert not re.search(r"[\u0900-\u097F]", " ".join([x["title"], *x["hl"], x["a_h"], x["b_h"], x.get("agar_h") or ""]))
            break
        except (ValueError, KeyError, TypeError, AssertionError):
            if attempt: raise RuntimeError("Story ka format do baar galat aaya")
    v = villain if villain in GHOSTS else (x.get("villain") if x.get("villain") in GHOSTS else "aurat")
    x["villain"] = v
    sc, who, ph = (list(x.get(k) or []) + [""] * 6 for k in ("scenes", "who", "ph"))
    x["scenes"] = [q if q in SCENES else SCENES[i % 4] for i, q in enumerate(sc[:6])]
    x["who"] = ["none" if w not in WHOS else (w if w in ("none", "haath") else v) for w in who[:6]]
    x["ph"] = [(str(ph[i] or x["hl"][i])[:60] if x["scenes"][i] == "phone" else "") for i in range(6)]
    x["recap"] = None
    if recap:
        x["recap"] = {"other": other, "choice": choice, "fate": x["agar"], "fate_h": x["agar_h"]}
    return x

def speak(text, out):
    d = gemini(TTS_MODEL, {"contents": [{"parts": [{"text": text, "speech_metadata": {"style": "tense hushed horror narrator, slow, long suspenseful pause after each sentence, fear rising"}}]}],
        "generationConfig": {"responseModalities": ["AUDIO"],
        "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": "Charon"}}}}})["inlineData"]
    open("raw.bin", "wb").write(base64.b64decode(d["data"]))
    mime = d["mimeType"].lower()
    fmt = ["-f", "s16le", "-ar", "24000", "-ac", "1"] if ("l16" in mime or "pcm" in mime) else []
    run(["ffmpeg", "-y", *fmt, "-i", "raw.bin", out])

def run(cmd): subprocess.run(cmd, check=True, capture_output=True)

def wrap(d, text, font, width=W - 160):
    lines, cur = [], ""
    for w in text.split():
        t = (cur + " " + w).strip()
        if cur and d.textlength(t, font=font) > width: lines.append(cur); cur = w
        else: cur = t
    return "\n".join(lines + [cur])

def font(size, path=None): return ImageFont.truetype(path or FONT, size)

SCENES = ("bahar", "darwaza", "andar", "seedhi", "khidki", "phone", "aaina", "gali")
GHOSTS = ("aurat", "budhiya", "bachcha", "saya")
WHOS = ("none",) + GHOSTS + ("haath",)

def background(scene, ph=""):
    img = Image.new("RGB", (W, H), (14, 12, 30)); d = ImageDraw.Draw(img)
    if scene == "bahar":
        d.ellipse((500, 640, 580, 720), fill=(230, 225, 190))
        for box in ((230, 900, 850, 1500), (130, 800, 300, 1500), (780, 800, 950, 1500)): d.rectangle(box, fill=(33, 27, 52))
        for x, y, w in ((130, 800, 170), (780, 800, 170), (230, 900, 620)): d.polygon([(x-30, y), (x+w/2, y-170), (x+w+30, y)], fill=(24, 18, 40))
        for x in (185, 370, 660, 835):
            for y in (980, 1180): d.rectangle((x, y, x+60, y+90), fill=(190, 140, 50) if (x, y) == (660, 980) else (8, 6, 16))
        d.pieslice((470, 1270, 610, 1420), 180, 360, fill=(5, 3, 10)); d.rectangle((470, 1345, 610, 1500), fill=(5, 3, 10))
    elif scene == "gali":
        d.rectangle((0, 0, W, 1500), fill=(12, 14, 34))
        d.ellipse((120, 160, 200, 240), fill=(225, 222, 190))
        d.polygon([(0, 300), (400, 660), (400, 1120), (0, 1500)], fill=(30, 24, 44))
        d.polygon([(W, 300), (680, 660), (680, 1120), (W, 1500)], fill=(30, 24, 44))
        d.rectangle((400, 660, 680, 1120), fill=(18, 14, 28))
        d.polygon([(0, 1500), (400, 1120), (680, 1120), (W, 1500)], fill=(36, 34, 46))
        for y in range(1160, 1500, 90): d.rectangle((530, y, 550, y + 40), fill=(90, 88, 100))
        for x0, y0, lit in ((150, 640, 0), (150, 820, 1), (860, 640, 0), (860, 820, 0)):
            d.rectangle((x0, y0, x0 + 70, y0 + 90), fill=(190, 140, 50) if lit else (8, 6, 16))
        d.line((800, 760, 800, 1330), fill=(18, 16, 24), width=14)
        d.ellipse((765, 710, 835, 760), fill=(255, 225, 130))
        ov = Image.new("RGBA", (W, H)); ImageDraw.Draw(ov).polygon([(800, 750), (620, 1340), (980, 1340)], fill=(255, 220, 120, 45))
        img.paste(ov, (0, 0), ov)
    elif scene == "khidki":
        d.rectangle((0, 0, W, 1500), fill=(12, 16, 40))
        d.ellipse((580, 720, 670, 810), fill=(228, 224, 190))
        d.polygon([(300, 1290), (300, 1150), (420, 1060), (520, 1150), (640, 1020), (780, 1150), (780, 1290)], fill=(6, 6, 14))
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
    if scene == "aaina":
        d.ellipse((230, 520, 850, 1400), fill=(46, 62, 88))
        d.polygon([(330, 640), (400, 640), (300, 900), (250, 900)], fill=(66, 84, 112))
    if scene == "phone":
        d.rectangle((0, 1180, W, 1500), fill=(30, 22, 34))
        d.rounded_rectangle((440, 700, 1020, 1480), 60, fill=(12, 12, 16), outline=(80, 80, 95), width=6)
        d.rounded_rectangle((470, 740, 990, 1440), 36, fill=(18, 26, 46))
        d.text((730, 790), "Unknown Number", font=font(44), fill=(255, 90, 110), anchor="ma")
        d.text((730, 850), "12:03 AM", font=font(32), fill=(140, 150, 180), anchor="ma")
        f = font(46); txt = wrap(d, ph, f, 400)
        d.rounded_rectangle((500, 920, 960, 920 + (txt.count("\n") + 1) * 62 + 50), 32, fill=(55, 70, 110))
        d.multiline_text((730, 945), txt, font=f, fill="white", anchor="ma", align="center", spacing=14)
    d.rectangle((0, 1500, W, H), fill=(9, 7, 16))
    return img

S = 2  # 2x par banao, phir chhota karo = smooth kinare

def layer(w, h):
    img = Image.new("RGBA", (w*S, h*S)); d = ImageDraw.Draw(img)
    p = lambda *v: [a*S for a in v]
    return img, d, p

@lru_cache(maxsize=1)
def bhoot():
    img, d, p = layer(400, 640)
    black, pale = (8, 6, 12, 255), (196, 204, 200, 255)
    d.polygon(p(130,190, 270,190, 340,600, 300,560, 265,630, 225,570, 190,635, 150,565, 105,620, 60,590), fill=(205, 205, 215, 235))
    d.ellipse(p(105,20, 295,250), fill=black)
    d.ellipse(p(137,65, 263,230), fill=pale)
    for x in (172, 228):
        d.ellipse(p(x-22,115, x+22,155), fill=(20, 8, 12, 255))
        d.ellipse(p(x-6,129, x+6,141), fill=(255, 40, 40, 255))
    d.ellipse(p(180,172, 220,222), fill=(25, 0, 5, 255))
    for x0, x1, x2 in ((105,175,95), (295,225,305), (130,150,120), (270,250,285)):  # baal
        d.polygon(p(x0,90, x1,35, x2,360), fill=black)
    for side in (-1, 1):  # haath aur naakhun
        sx = 200 + side*60
        d.line(p(sx,240, sx+side*75,340, sx+side*50,440), fill=pale, width=16*S, joint="curve")
        for k in (-22, -7, 8, 23):
            d.line(p(sx+side*50,435, sx+side*50+k,500), fill=pale, width=5*S)
    return img.resize((400, 640), Image.LANCZOS)

@lru_cache(maxsize=1)
def budhiya():
    img, d, p = layer(400, 640)
    shawl, deep, skin, hair, dark, wr = (58, 46, 66, 255), (34, 26, 44, 255), (176, 168, 150, 255), (214, 214, 208, 255), (22, 12, 16, 255), (120, 110, 95, 255)
    d.polygon(p(105,250, 295,250, 360,630, 285,600, 200,640, 115,600, 40,630), fill=shawl)
    d.polygon(p(150,280, 250,280, 270,600, 200,570, 130,600), fill=deep)
    d.ellipse(p(92,30, 308,300), fill=hair)
    for x0, x1, x2 in ((100,55,125), (300,345,275), (122,92,150), (278,308,250)):
        d.polygon(p(x0,150, x1,470, x2,300), fill=hair)
    d.ellipse(p(128,75, 272,260), fill=skin)
    d.polygon(p(150,230, 250,230, 200,300), fill=skin)
    d.pieslice(p(105,45, 295,215), 180, 360, fill=hair)
    for y in (112, 128, 144): d.arc(p(150,y-18, 250,y+8), 200, 340, fill=wr, width=3*S)
    for x in (172, 228):
        d.ellipse(p(x-26,150, x+26,196), fill=dark)
        d.ellipse(p(x-6,166, x+6,180), fill=(240, 240, 230, 255))
    d.line(p(200,175, 190,215, 208,220), fill=wr, width=5*S, joint="curve")
    for side in (-1, 1): d.line(p(200+side*48,200, 200+side*52,248), fill=wr, width=3*S)
    d.ellipse(p(172,232, 228,282), fill=dark)
    d.polygon(p(180,234, 192,234, 186,252), fill=(235, 230, 215, 255))
    d.polygon(p(208,234, 220,234, 214,248), fill=(235, 230, 215, 255))
    for side in (-1, 1):
        sx = 200 + side*85
        d.line(p(sx,320, sx+side*55,420, sx+side*30,510), fill=skin, width=14*S, joint="curve")
        for k in (-20, -7, 6, 19): d.line(p(sx+side*30,505, sx+side*30+k,575), fill=skin, width=5*S)
    return img.resize((400, 640), Image.LANCZOS)

@lru_cache(maxsize=1)
def bachcha():
    img, d, p = layer(400, 640)
    white, pale, black, red = (225, 225, 232, 240), (200, 205, 200, 255), (6, 4, 10, 255), (255, 40, 40, 255)
    d.polygon(p(140,300, 260,300, 330,600, 70,600), fill=white)
    for x in (150, 240): d.line(p(x,595, x,640), fill=pale, width=16*S)
    d.line(p(145,310, 105,460, 120,540), fill=pale, width=14*S, joint="curve")
    d.line(p(255,310, 295,460, 280,540), fill=pale, width=14*S, joint="curve")
    d.ellipse(p(130,150, 270,330), fill=pale)
    for x in (178, 222):
        d.ellipse(p(x-17,232, x+17,276), fill=black)
        d.ellipse(p(x-4,246, x+4,254), fill=red)
    d.arc(p(160,272, 240,318), 10, 170, fill=black, width=5*S)
    d.pieslice(p(115,130, 285,300), 180, 360, fill=black)
    d.polygon(p(125,190, 150,262, 185,215, 215,268, 250,215, 275,262, 275,190), fill=black)
    for x0, x1, x2 in ((120,95,150), (280,305,250)): d.polygon(p(x0,200, x1,440, x2,300), fill=black)
    return img.resize((400, 640), Image.LANCZOS)

@lru_cache(maxsize=1)
def saya():
    img, d, p = layer(400, 640)
    fill, rim, white = (16, 12, 24, 250), (150, 140, 185, 255), (255, 255, 255, 255)
    for side in (-1, 1):
        sx = 200 + side*115
        d.line(p(sx,170, sx+side*45,380, sx+side*30,560), fill=rim, width=28*S, joint="curve")
        for k in (-16, -5, 6, 17): d.line(p(sx+side*30,555, sx+side*30+k,630), fill=rim, width=5*S)
    d.polygon(p(115,140, 285,140, 330,430, 285,640, 115,640, 70,430), fill=fill, outline=rim, width=4*S)
    for side in (-1, 1):
        sx = 200 + side*115
        d.line(p(sx,170, sx+side*45,380, sx+side*30,560), fill=fill, width=18*S, joint="curve")
    d.ellipse(p(145,15, 255,150), fill=fill, outline=rim, width=4*S)
    d.ellipse(p(163,65, 193,100), fill=white); d.ellipse(p(207,65, 237,100), fill=white)
    d.arc(p(165,100, 235,135), 10, 170, fill=white, width=5*S)
    return img.resize((400, 640), Image.LANCZOS)

@lru_cache(maxsize=1)
def haath():
    img, d, p = layer(400, 640)
    pale, nail = (200, 206, 202, 255), (40, 20, 24, 255)
    for x0, x1 in ((130, 150), (270, 245)):
        d.line(p(x0,640, x1,330), fill=pale, width=34*S)
        d.ellipse(p(x1-32,280, x1+32,352), fill=pale)
        for k, h in ((-26, 60), (-9, 88), (9, 88), (26, 60)):
            tx, ty = x1 + k*1.3, 300 - h
            d.line(p(x1+k*0.6,305, tx,ty), fill=pale, width=9*S)
            d.ellipse(p(tx-5,ty-6, tx+5,ty+6), fill=nail)
    return img.resize((400, 640), Image.LANCZOS)

GHOST = {"aurat": bhoot, "budhiya": budhiya, "bachcha": bachcha, "saya": saya, "haath": haath}

def ghost_spot(scene, prog, n):
    if scene == "khidki": return (340, 1250 - int(560*min(1, prog*1.4))), None
    if scene == "aaina": return (330, 760), None
    if scene == "phone": return (800, 1190), (150, 240)
    return (650 - int(120*prog), 760 + int(14*math.sin(n/7))), None

@lru_cache(maxsize=4)
def foreground(scene):
    if scene not in ("khidki", "aaina"): return None
    img = Image.new("RGBA", (W, H)); d = ImageDraw.Draw(img)
    d.rectangle((0, 0, W, 1500), fill=(38, 27, 44, 255))
    for x in range(0, W, 120): d.line((x, 0, x, 1500), fill=(30, 21, 36, 255), width=8)
    if scene == "khidki":
        wood = (110, 75, 45, 255)
        d.rectangle((300, 640, 780, 1290), fill=(0, 0, 0, 0))
        d.rectangle((300, 640, 780, 1290), outline=wood, width=24)
        d.rectangle((532, 640, 548, 1290), fill=wood); d.rectangle((300, 957, 780, 973), fill=wood)
        d.rectangle((250, 1290, 830, 1345), fill=(140, 100, 60, 255))
        for sg, x in ((1, 300), (-1, 780)): d.polygon([(x, 640), (x + sg*95, 640), (x + sg*40, 1000), (x, 1120)], fill=(92, 40, 52, 255))
    else:
        d.ellipse((230, 520, 850, 1400), fill=(0, 0, 0, 0))
        d.ellipse((230, 520, 850, 1400), outline=(210, 160, 70, 255), width=28)
    return img

@lru_cache(maxsize=128)
def kabir(scared, blink, mouth):
    img, d, p = layer(500, 760)
    skin, shade, hair, line = (214, 160, 116, 255), (178, 120, 84, 255), (28, 20, 24, 255), (45, 24, 20, 255)
    jacket, dark = (176, 58, 46, 255), (122, 36, 34, 255)
    d.rounded_rectangle(p(70,370, 430,780), 110*S, fill=jacket)
    d.polygon(p(185,380, 315,380, 250,520), fill=(225, 225, 230, 255))  # andar ki t-shirt
    for side in (-1, 1):
        d.polygon(p(250+side*68,365, 250+side*120,400, 250+side*20,540), fill=dark)  # collar
        d.line(p(250+side*130,520, 250+side*120,760), fill=dark, width=10*S)  # baazu
    d.line(p(250,520, 250,760), fill=dark, width=6*S)
    d.rectangle(p(212,310, 288,400), fill=shade)
    for x in (92, 408):
        d.ellipse(p(x-25,180, x+25,255), fill=skin); d.ellipse(p(x-10,200, x+10,235), fill=shade)
    d.ellipse(p(100,50, 400,330), fill=skin)
    d.polygon(p(108,210, 160,330, 250,375, 340,330, 392,210), fill=skin)  # jabda
    d.pieslice(p(90,25, 410,290), 180, 360, fill=hair)
    d.polygon(p(92,155, 100,235, 130,140, 170,165, 185,120, 235,160, 265,105, 300,150, 350,115, 370,150, 400,235, 408,155, 380,70, 330,50, 345,10, 270,30, 210,5, 190,40, 120,60), fill=hair)
    for side in (-1, 1):
        ex, ey = 250 + side*66, 222
        if blink: d.arc(p(ex-40,ey-20, ex+40,ey+14), 10, 170, fill=line, width=8*S)
        else:
            h = 42 if scared else 30
            d.ellipse(p(ex-40,ey-h, ex+40,ey+h), fill=(255, 255, 255, 255), outline=line, width=4*S)
            look = 10 if scared else 0
            r = 12 if scared else 20
            d.ellipse(p(ex+look-r,ey-r, ex+look+r,ey+r), fill=(70, 38, 22, 255))
            d.ellipse(p(ex+look-r//2,ey-r//2, ex+look+r//2,ey+r//2), fill=(0, 0, 0, 255))
            d.ellipse(p(ex+look+2,ey-9, ex+look+10,ey-1), fill=(255, 255, 255, 255))
        lift = 26 if scared else 0
        d.line(p(ex-side*40,ey-52-lift, ex+side*42,ey-52), fill=hair, width=13*S)
    d.line(p(250,232, 236,282, 258,286), fill=shade, width=7*S, joint="curve")
    if scared or mouth > 12:
        d.ellipse(p(220,305, 280,322+mouth//2+(14 if scared else 0)), fill=(80, 18, 28, 255), outline=line, width=4*S)
        d.rectangle(p(232,308, 268,316), fill=(245, 240, 230, 255))
    else: d.arc(p(218,292, 282,325), 25, 155, fill=line, width=7*S)
    if scared:
        d.ellipse(p(370,150, 394,182), fill=(150, 205, 255, 255)); d.polygon(p(372,160, 382,126, 392,160), fill=(150, 205, 255, 255))
    return img.resize((500, 760), Image.LANCZOS)

def overlay(title, text, part, options=None, head=None):
    img = Image.new("RGBA", (W, H)); d = ImageDraw.Draw(img)
    def put(t, y, size, col):
        d.multiline_text((W/2, y), wrap(d, t, font(size)), font=font(size), fill=col, anchor="ma",
                         align="center", spacing=20, stroke_width=4, stroke_fill="black")
    put(f"Part {part}", 180, 50, (110, 220, 170)); put(head or title, 270, 80, (255, 90, 110))
    if text: put(text, 430, 68, "white")
    if options:
        for y, letter, opt in zip((460, 660), "AB", options):
            d.rounded_rectangle((80, y, 1000, y+170), 40, fill=(45, 40, 85, 245))
            d.text((180, y+85), letter, font=font(100, FONT), fill=(255, 210, 90), anchor="mm")
            size = 60
            while size > 30 and d.textlength(opt, font=font(size)) > 690: size -= 4
            d.text((620, y+85), opt, font=font(size), fill="white", anchor="mm")
        put("Neeche comment karo!", 870, 56, (110, 220, 170))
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
        bg = background(shot["scene"], shot["ph"]); fg = foreground(shot["scene"]); end += shot["dur"]; first = n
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
            if shot["scene"] == "phone":
                d.rectangle((470, 740, 990, 1440), fill=(120, 160, 255, int(35 + 25*math.sin(n/4))))
            if shot["who"] != "none":
                (gx, gy), size = ghost_spot(shot["scene"], prog, n)
                g = GHOST[shot["who"]]().copy()
                if size: g = g.resize(size, Image.LANCZOS)
                a = (1 if prog > 0.5 else 0) if shot["scene"] == "phone" else min(1, prog*1.6)
                g.putalpha(g.getchannel("A").point(lambda v: int(v * a)))
                img.paste(g, (gx, gy), g)
            if fg: img.paste(fg, (0, 0), fg)
            if shot["scene"] == "bahar":
                for x, y, ln in drops:
                    yy = (y + n*55) % H
                    d.line((x, yy, x-12, yy+ln), fill=(150, 170, 220, 90), width=3)
            level = levels[n] if n < len(levels) else 0
            shake = rnd.randint(-10, 10) if shot["who"] != "none" and t < 0.6 else 0
            k = kabir(shot["who"] != "none" or i % 2 == 1, n % 70 < 4, int(level*10)*7)
            img.paste(k, (70 + shake, 1130 + int(6*math.sin(n/10))), k)
            if shot.get("red"):  # "agar" wala scene laal
                img = Image.blend(img, Image.new("RGB", (W, H), (120, 0, 10)), 0.35)
                d = ImageDraw.Draw(img, "RGBA")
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

def video(n, s, out):
    lines, r, v = s["lines"], s["recap"], s["villain"]
    question = f"आप बताओ। ए, {s['a']}। या बी, {s['b']}?"
    intro = []  # (bolne wala text, screen text, heading, scene, kaun, red, phone text)
    if r:
        said = {"A": "ए", "B": "बी"}
        head = f"Agar {r['other']} chunte to…"
        intro = [(f"अगर आप {said[r['other']]} चुनते, तो। {r['fate']} कहानी यहीं ख़त्म हो जाती।", r["fate_h"], head, "andar", v, True, ""),
                 (f"अच्छा हुआ, {said[r['choice']]} चुना गया।", f"Achha hua {r['choice']} chuna! Ab aage…", None, "darwaza", "none", False, "")]
    body = [(line, s["hl"][i], None, s["scenes"][i], s["who"][i], False, s["ph"][i]) for i, line in enumerate(lines)]
    last = body[-1][3] if body[-1][3] != "phone" else "andar"
    parts = intro + body + [(question, "", None, last, v, False, "")]
    speak(" ".join(x[0] for x in parts), "voice.wav")
    durs = timings("voice.wav", [len(x[0]) for x in parts])
    shots = [{"dur": dur, "scene": scene, "who": who, "red": red, "ph": ph,
              "text": overlay(s["title"], screen, n, (s["a_h"], s["b_h"]) if i == len(parts)-1 else None, head)}
             for i, (dur, (_, screen, head, scene, who, red, ph)) in enumerate(zip(durs, parts))]
    render(shots, "voice.wav", out)

def post(url, caption):
    def call(path, **data):
        r = requests.post(f"{IG}/{path}", data={**data, "access_token": IG_TOKEN}, timeout=120)
        if not r.ok: raise SystemExit("Instagram error: " + r.text)
        return r.json()["id"]
    cid = call(f"{IG_ID}/media", media_type="REELS", video_url=url, caption=caption)
    for _ in range(40):
        time.sleep(15)
        st = requests.get(f"{IG}/{cid}", params={"fields": "status_code,status", "access_token": IG_TOKEN}, timeout=60).json()
        if st.get("status_code") == "FINISHED": return call(f"{IG_ID}/media_publish", creation_id=cid)
        if st.get("status_code") == "ERROR": break
    raise SystemExit(f"Instagram processing fail: {st}")

def save(state): json.dump(state, open("state.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)

def make(part=0):
    state = load()
    if part: state["part"] = part - 1  # sirf test ke liye, state.json mein save nahi hota
    choice, votes = vote(state); n = state["part"] % 5 + 1
    print(f"Part {n}, votes: {votes}, chuna: {choice}")
    style = state.get("style") or STYLES[len(state.get("titles", [])) % len(STYLES)]
    s = story(state, choice, style); video(n, s, "video1.mp4")
    drafts = [{"id": 1, "base": state["part"], "n": n, "style": style, **{x: s[x] for x in ("title", "lines", "a", "b", "recap", "villain")}}]
    json.dump(drafts, open("drafts.json", "w", encoding="utf-8"), ensure_ascii=False)

def publish(pick, url):
    state = load()
    d = next(x for x in json.load(open("drafts.json", encoding="utf-8")) if x["id"] == pick)
    if d["base"] != state["part"]: raise SystemExit("Ye draft purana ya test wala hai (is part ki video already upload ho chuki). Naya banao.")
    caption = f"{d['title']} - Part {d['n']}\nA ya B? Comment karo!\n#horrorstory #hindikahani (AI se bani)"
    state["media_id"] = post(url, caption)
    state.update(part=state["part"] + 1, a=d["a"], b=d["b"],
                 history=(state["history"] + [" ".join(d["lines"])])[-5:],
                 titles=(state.get("titles", []) + [d["title"]])[-30:])
    if state["part"] % 5: state.update(style=d["style"], villain=d["villain"])
    else: state.pop("style", None); state.pop("villain", None)  # kahani poori, agli nayi
    save(state)

if __name__ == "__main__":
    if sys.argv[1] == "make": make(int(sys.argv[2]) if len(sys.argv) > 2 and sys.argv[2].isdigit() else 0)
    else: publish(int(sys.argv[2]), sys.argv[3])
