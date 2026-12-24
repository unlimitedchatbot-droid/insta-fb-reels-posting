"""
Auto business-motivation video maker (YouTube Shorts + Instagram Reels + Facebook Reels) (runs free on GitHub Actions, no PC needed, ~Rs 0 per video)

Pipeline:  topic -> Gemini writes script/title -> edge-tts voice
           -> Pexels photos (auto-download) -> FFmpeg (zoom/pan, captions, voice, music)
           -> YouTube / Instagram / Facebook upload

Usage:
    python make_video.py                # make + upload next topic (25-30 sec vertical video)
    python make_video.py --no-upload    # make only (good for testing)
    python make_video.py --topic "Why is the sky blue?"
    python make_video.py --count 3      # make + upload 3 videos in a row
"""
import argparse
import asyncio
import json
import os
import re
import subprocess
import sys
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path

# ----------------------------- CONFIG ---------------------------------
BASE = Path(__file__).resolve().parent
IMAGES_DIR = BASE / "images"          # fallback: your own images if Pexels is not used
OUT_DIR = BASE / "output"
TOPICS_FILE = BASE / "topics.txt"     # one topic per line
USED_FILE = BASE / "used_topics.txt"
MUSIC_FILE = BASE / "music.mp3"       # optional background music

NICHE = ("Motivation for Indian business owners, MDs and CEOs: a real daily business pain point "
         "(late payments, cash flow, staff problems, stress, competition, fear of failure, no family time, "
         "falling sales, etc.) and a practical, hopeful way to solve it")
# Gemini invents new pain-point topics for the niche when topics.txt runs out ("" = off)

CHANNEL_BRIEF = (
    "A motivation channel for Indian business owners, company owners, MDs and CEOs. Every video takes ONE real "
    "daily problem or pain point of an Indian businessman and gives a powerful, emotional, highly motivational "
    "message plus a practical solution he can apply today. Speak directly to the owner as 'you'. Show that you "
    "understand his struggle first, then inspire him to keep going, then give 2-3 clear action steps. "
    "Never promote, name or hint at any product, software, app, company or service. No selling at all. "
    "Never invent statistics and never promise guaranteed income or results. Friendly, strong, respectful tone."
)

LANGUAGE = "Hindi"                     # "Hindi", "English" or "Both" (Both = alternate video by video)
VOICES = {"Hindi": "hi-IN-SwaraNeural",         # free Indian female voice (Microsoft edge-tts, no cost)
          "English": "en-IN-NeerjaNeural"}     # other: "en-IN-PrabhatNeural" (male)
VERTICAL = True                       # True = Shorts 1080x1920, False = 1920x1080
TARGET_WORDS = 160                    # starting guess (~1.9 Hindi words/sec); auto-corrected to fit MIN/MAX_SECONDS
MIN_SECONDS, MAX_SECONDS = 80.0, 88.0  # hard limits for the finished video (Facebook Reels API max is 90 s)
VOICE_RATE = "-4%"                    # slightly slower = calmer, more motivational (e.g. "+0%", "-8%")
TAIL = 0.4                            # seconds of silence after the last word
# Hashtags. Title gets TITLE_HASHTAGS, description gets DESC_HASHTAGS (only used when VERTICAL = True)
TITLE_HASHTAGS = ["#Motivation", "#Shorts"]
DESC_HASHTAGS = ["#Shorts", "#Reels", "#BusinessMotivation", "#Entrepreneur", "#BusinessOwner", "#Success", "#IndianBusiness"]
PRIVACY = "public"                    # YouTube: "public" or "private" (YouTube forces private until your API project passes its audit)
# Tried in this order. If Google retires a name (404 NOT_FOUND) the next one is used automatically.
GEMINI_MODELS = ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite"]   # low-cost models; second one is the backup
YT_HASHTAGS = ["#BusinessMotivation", "#Shorts", "#Entrepreneur", "#BusinessOwner", "#Success", "#IndianBusiness"]
YT_EXTRA_TAGS = ["business motivation", "business owner", "entrepreneur", "indian business", "business tips", "motivation hindi"]
CATEGORY_ID = "22"                    # 22 = People&Blogs, 27 = Education, 24 = Entertainment
FPS = 30
# Where to publish: any of "youtube", "instagram", "facebook"
CLOSING_LINE = ("30 Years of Business Experience! Follow me for practical business tips, solutions to real "
                "business problems, and daily growth strategies. Like, Follow and Subscribe for daily updates!")
                                      # spoken at the end of every video ("" = none)
CAPTION_FOOTER = ("30 Years of Business Experience! 🚀\n"
                  "Follow me for practical business tips, solutions to real business problems, and daily growth strategies.\n"
                  "👍 Like, Follow & Subscribe for daily updates!")   # written in every caption, above the contact lines
CAPTION_LIMIT = 2150                  # Instagram caption max is 2,200 characters (and 30 hashtags)
SHOW_PHOTO_CREDITS = False            # True = add "Photos: Pixabay (names)" to the caption (not required)
CONTACT_LINES = ("🌐 unlimitedchatbot.com\n"
                 "📞 6370332622")      # added at the end of every Instagram / Facebook caption ("" = off)
META_HASHTAGS = ["#BusinessMotivation", "#Entrepreneur", "#BusinessOwner", "#Success", "#IndianBusiness",
                 "#Motivation", "#Reels"]
PLATFORMS = ["youtube", "instagram", "facebook"]   # YouTube Shorts + Instagram Reels + Facebook Reels
IG_SHARE_TO_FEED = True               # True = Reel also shows on your Instagram profile grid (still a Reel)
META_API = "v21.0"
NUM_IMAGES = 12                       # photos downloaded per video
USE_PEXELS = True                     # needs PEXELS_API_KEY (optional; Pexels paused new keys)
USE_PIXABAY = True                    # needs PIXABAY_API_KEY (free); used if Pexels is missing/fails

# ----- Photo style: professional business / office photos only -----
PREFER_INDIAN = True                  # add "indian" to searches first (falls back to any if none found)
MIN_PHOTO_SCORE = 1                   # a photo must score at least this to be used (see _tag_score)
IMAGE_THEMES = (
    "business team meeting seen from behind; staff sitting around a meeting table; hands working on laptop; "
    "silhouette of businessman at office window; city skyline at sunrise from office; "
    "employees working at desks in office; hands shaking in business deal; shop counter with owner at work; "
    "man walking in city street from behind; whiteboard planning session; office corridor with staff; "
    "factory or workshop floor; hands signing papers; stairs going up toward success"
)
# Words in a photo's tags that make it a good fit / a bad fit
BUSINESS_TAGS = ["success", "confident", "leader", "leadership", "city", "skyline", "sunrise", "determined", "business", "office", "meeting", "team", "laptop", "computer", "working", "professional",
                 "technology", "software", "manager", "entrepreneur", "presentation", "corporate",
                 "colleagues", "workplace", "employee", "startup", "conference", "training",
                 "businesswoman", "businessman", "customer", "support", "data", "digital", "ai ",
                 "artificial", "robot", "smartphone", "whatsapp", "chat", "shop", "store"]
FACE_TAGS = ["portrait", "face", "smile", "smiling", "closeup", "close-up", "headshot", "selfie", "happy",
             "looking at camera", "posing", "model", "beauty"]
FACELESS_TAGS = ["silhouette", "back", "behind", "hands", "hand", "meeting", "team", "staff", "table", "skyline",
                 "city", "office", "desk", "laptop", "walking", "shop", "factory", "workshop", "stairs"]
AVOID_FACES = True                    # prefer photos without a big face; falls back to any business photo
BAD_TAGS = ["dog", "cat", "pet", "animal", "wildlife", "nature", "landscape", "flower", "tree", "beach",
            "sunset", "food", "fruit", "baby", "child", "children", "kids", "wedding", "party", "bikini",
            "fashion", "model", "yoga", "sport", "travel", "vacation", "romantic", "love"]
# Used only if a search finds nothing suitable
FALLBACK_QUERIES = ["indian business meeting", "businesswoman office laptop", "team working office computer",
                    "business presentation office", "customer support headset office",
                    "software developer computer", "business owner training staff"]
                                      # if neither works, your own images/ folder is used
# -----------------------------------------------------------------------


def load_keys():
    """Read GEMINI_API_KEY / PEXELS_API_KEY from keys.env next to this script."""
    f = BASE / "keys.env"
    if not f.exists():
        return
    for line in f.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        v = v.strip().strip('"').strip("'")
        if v and not v.startswith("PASTE_"):
            os.environ.setdefault(k.strip(), v)


load_keys()

LANG_NOW = "English"
VOICE_NOW = VOICES["English"]
FONT_NOW = "Arial"


def set_language():
    """Pick the language for this video (alternates Hindi/English when LANGUAGE = 'Both')."""
    global LANG_NOW, VOICE_NOW, FONT_NOW
    if LANGUAGE == "Both":
        used = USED_FILE.read_text(encoding="utf-8").splitlines() if USED_FILE.exists() else []
        LANG_NOW = "Hindi" if len(used) % 2 == 0 else "English"
    else:
        LANG_NOW = LANGUAGE
    VOICE_NOW = VOICES[LANG_NOW]
    windows = os.name == "nt"
    if LANG_NOW == "Hindi":
        FONT_NOW = "Nirmala UI" if windows else "Noto Sans Devanagari"
    else:
        FONT_NOW = "Arial" if windows else "DejaVu Sans"
    print("Language:", LANG_NOW, "| voice:", VOICE_NOW)


def run(cmd, **kw):
    print(">", " ".join(str(c) for c in cmd)[:200])
    subprocess.run(cmd, check=True, **kw)


def pick_topic(override):
    if override:
        return override
    topics = [t.strip() for t in TOPICS_FILE.read_text(encoding="utf-8").splitlines() if t.strip()]
    used = set()
    if USED_FILE.exists():
        used = {t.strip() for t in USED_FILE.read_text(encoding="utf-8").splitlines()}
    left = [t for t in topics if t not in used]
    if not left and NICHE:
        left = generate_topics(topics + list(used))
    if not left:
        sys.exit("No topics left. Add more lines to topics.txt or set NICHE")
    return left[0]


def _parse_json(text):
    """Parse Gemini's JSON. strict=False allows real line breaks inside strings (the long caption has them)."""
    text = text.strip()
    try:
        return json.loads(text, strict=False)
    except json.JSONDecodeError:
        text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text).strip()          # remove ```json fences
        start, end = text.find("{"), text.rfind("}")
        if start != -1 and end > start:
            text = text[start:end + 1]
        return json.loads(text, strict=False)


def gemini_json(client, prompt):
    """Call Gemini and return the parsed JSON, trying each model in GEMINI_MODELS until one exists.
    A badly formed answer is asked for again (up to 3 times) instead of stopping the whole run."""
    last = None
    for model in GEMINI_MODELS:
        for attempt in range(1, 6):
            try:
                resp = client.models.generate_content(
                    model=model, contents=prompt, config={"response_mime_type": "application/json"})
                print("Gemini usage:", model, resp.usage_metadata)
                return _parse_json(resp.text)
            except json.JSONDecodeError as e:
                print(f"Gemini sent unreadable JSON (try {attempt}/5): {e}")
                last = e
                continue
            except Exception as e:
                msg = str(e)
                if "NOT_FOUND" in msg or "404" in msg or "no longer available" in msg:
                    print(f"Gemini model {model} not available, trying the next one")
                    last = e
                    break
                if "503" in msg or "UNAVAILABLE" in msg:      # model busy: wait and try again
                    print(f"Gemini model {model} is busy (try {attempt}/5)")
                    last = e
                    if attempt < 5:
                        import time
                        time.sleep(20 * attempt)
                    continue
                raise
    raise RuntimeError(f"No Gemini model worked: {last}")


def generate_topics(already, n=30):
    """Ask Gemini for new topics and append them to topics.txt."""
    from google import genai

    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
    skip = "; ".join(already[-60:])
    prompt = (f"Give {n} different, specific Instagram/Facebook Reels topic ideas for this niche: {NICHE}. "
              f"Each idea is ONE real daily problem or pain point of an Indian business owner, MD or CEO "
              f"(money, staff, customers, stress, family, fear, growth, competition, health, habits) "
              f"written as 'problem: what to do about it'. Never about software, AI tools or any product. "
              f"Write the ideas in English. Each is one short sentence. "
              f"Do not repeat or closely resemble these: {skip}. Return a JSON list of strings.")
    new = [t.strip() for t in gemini_json(client, prompt) if isinstance(t, str) and t.strip()]
    old = {t.lower() for t in already}
    new = [t for t in new if t.lower() not in old]
    with open(TOPICS_FILE, "a", encoding="utf-8") as f:
        for t in new:
            f.write(t + "\n")
    print(f"Added {len(new)} new topics to topics.txt")
    return new


def mark_used(topic):
    with open(USED_FILE, "a", encoding="utf-8") as f:
        f.write(topic + "\n")


def _as_text(value, sep=" "):
    """Gemini sometimes returns a list (or dict) of parts where one string was asked for. Join it."""
    if isinstance(value, dict):
        value = list(value.values())
    if isinstance(value, (list, tuple)):
        return sep.join(_as_text(v, sep) for v in value if v)
    return "" if value is None else str(value)


def write_script(topic, words=None):
    from google import genai

    words = words or TARGET_WORDS
    words = max(60, words - len(CLOSING_LINE.split()))      # the fixed closing line is added after Gemini's text
    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
    if LANG_NOW == "Hindi":
        lang_rule = ("Write title, description, tags and narration in simple, conversational Hindi "
                     "(Devanagari script). Common words like AI, software, WhatsApp, CRM, GST may stay in English.")
    else:
        lang_rule = ("Write title, description, tags and narration in simple, clear English "
                     "that Indian business owners find easy to follow.")
    prompt = f"""You write {MIN_SECONDS:.0f}-{MAX_SECONDS:.0f} second vertical motivational video scripts (YouTube Shorts, Instagram Reels, Facebook Reels).
Channel: {CHANNEL_BRIEF}
Topic (the business owner's pain point): {topic}
{lang_rule}
Return JSON with keys:
  "title": catchy, emotional title under 70 characters, no hashtags,
  "description": 2 short sentences that work as an Instagram/Facebook caption, no hashtags, no product mention,
  "tags": list of 6 short tags,
  "caption": a detailed Instagram/Facebook caption of 1400-1800 characters (including spaces), no hashtags, no emojis
             except 1-2 simple ones, no product mention. Use short lines with blank lines between parts:
             a hook line naming the pain point; 2-3 lines that show you understand the owner's struggle;
             "आज से ये करें:" followed by 5-6 numbered practical steps (each 1-2 lines, concrete and doable);
             a powerful motivating closing paragraph; last line a question that makes owners comment
             (for example which step they will start with),
  "image_keywords": list of {NUM_IMAGES} ENGLISH stock-photo search phrases (2-4 words each). The narration is split
                    into {NUM_IMAGES} equal consecutive parts and phrase number N is shown while part N is spoken, so
                    phrase N must show exactly what part N talks about. The photos must clearly relate to the topic
                    and to the spoken words, never random. Use concrete objects and scenes of THIS problem, e.g.
                    late payments -> "invoice papers desk", "calculator cash notes", "bank cheque payment";
                    staff not responsible -> "team meeting table", "task list whiteboard";
                    no family time -> "empty office night", "family dinner table", "office clock evening";
                    cash flow -> "calculator accounts book", "money counting hands". Generic office scenes
                    (from: {IMAGE_THEMES}) only when nothing more specific fits.
                    NO big visible faces or portraits: show people only from behind, from the side, as a silhouette,
                    small in the frame, or show hands, objects, documents, screens, offices, shops, city.
                    Never write portrait, face, smiling or close-up. Never pets, nature, food, travel or children.
                    All {NUM_IMAGES} scenes must be clearly different from each other,
  "image_alternates": list of {NUM_IMAGES} lists; each inner list has 2 simpler ENGLISH backup phrases (1-3 words)
                      for the SAME scene as image_keywords[N], used if the first phrase finds no photo
                      (for example ["invoice", "payment bill"]),
  "narration": spoken text of {words} words (stay between {words - 6} and {words + 6} words), for a video of
               about {(MIN_SECONDS + MAX_SECONDS) / 2:.0f} seconds. Split it into {NUM_IMAGES} consecutive parts of about equal
               length (no part labels in the text). Structure:
               1) a hook that names the pain point so the owner feels understood,
               2) a short real-life style situation (without names) showing the struggle,
               3) one powerful motivating thought (you are stronger than this problem),
               4) four or five practical steps that solve it, each with a one-line example,
               5) a strong, inspiring closing line that the owner will remember. End with that line only: do NOT ask the listener to follow, like, subscribe, share or comment, do not mention the channel, and do not say goodbye (a fixed closing is added after your text).
               Do NOT mention any product, software, app or company. No selling. Simple words, no emojis, no stage directions."""
    for attempt in range(1, 4):
        data = gemini_json(client, prompt)
        if isinstance(data, list) and data and isinstance(data[0], dict):
            data = data[0]                                  # answer wrapped in a list
        if isinstance(data, dict):
            for key, sep in (("title", " "), ("description", " "), ("caption", "\n"), ("narration", " ")):
                data[key] = _as_text(data.get(key), sep).strip()
            if data["title"] and data["narration"]:
                data["description"] = data["description"] or data["title"]
                break
        print(f"Gemini left out the title or narration (try {attempt}/3)")
    else:
        raise RuntimeError("Gemini did not return a usable script after 3 tries")
    data["narration"] = re.sub(r"\s+", " ", data["narration"]).strip()
    if CLOSING_LINE:
        data["narration"] += " " + CLOSING_LINE
    return data


USED_IMAGES_FILE = BASE / "used_images.txt"
LAST_IMAGE_IDS = []


def load_used_images():
    if USED_IMAGES_FILE.exists():
        return {l.strip() for l in USED_IMAGES_FILE.read_text(encoding="utf-8").splitlines() if l.strip()}
    return set()


def mark_used_images(ids):
    if ids:
        with open(USED_IMAGES_FILE, "a", encoding="utf-8") as f:
            f.write("\n".join(ids) + "\n")


def _used_ids(source):
    return {x.split(":", 1)[1] for x in load_used_images() if x.startswith(source + ":")}


def _words(kw):
    return [w for w in re.findall(r"[a-z]+", kw.lower()) if len(w) > 2 and w != "indian"]


def _need_hits(kw):
    return 2 if len(_words(kw)) >= 3 else 1          # longer phrases must match at least 2 words of the photo tags


def _word_hits(hit, kw):
    tags = hit.get("tags", "").lower() + " "
    return sum(1 for w in _words(kw) if w in tags)


def pexels_download(keywords, dest):
    """Download one photo per keyword from Pexels into dest. Returns (paths, credits)."""
    key = os.environ.get("PEXELS_API_KEY")
    if not key:
        raise RuntimeError("PEXELS_API_KEY is not set")
    dest.mkdir(parents=True, exist_ok=True)
    orient = "portrait" if VERTICAL else "landscape"
    headers = {"Authorization": key, "User-Agent": "auto-video-maker/1.0"}
    seen, paths, credits, chosen = {int(x) for x in _used_ids("pexels") if x.isdigit()}, [], [], []
    for i, kw in enumerate(keywords[:NUM_IMAGES], 1):
        kw = kw.split("||")[0].strip()
        url = ("https://api.pexels.com/v1/search?"
               + urllib.parse.urlencode({"query": kw, "orientation": orient, "per_page": 15}))
        req = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(req, timeout=30) as r:
            photos = json.load(r).get("photos", [])
        fresh = [p for p in photos if p["id"] not in seen]

        def _bad(p):
            alt = (p.get("alt") or "").lower()
            return any(t in alt for t in FACE_TAGS)
        photo = None
        if AVOID_FACES:
            photo = next((p for p in fresh if not _bad(p)), None)     # prefer no-face photos
        if photo is None and fresh:
            photo = fresh[0]                                          # otherwise any photo
        if photo is None:
            print(f"No Pexels result for '{kw}'")
            continue
        seen.add(photo["id"])
        chosen.append(f"pexels:{photo['id']}")
        img_req = urllib.request.Request(photo["src"]["large2x"], headers={"User-Agent": headers["User-Agent"]})
        path = dest / f"{i}.jpg"
        with urllib.request.urlopen(img_req, timeout=60) as r:
            path.write_bytes(r.read())
        paths.append(path)
        credits.append(photo.get("photographer", ""))
        print(f"Image {i}: '{kw}' -> {photo['url']}")
    globals()["LAST_IMAGE_IDS"] = chosen
    return paths, credits


def _tag_score(hit, kw):
    """Score a Pixabay photo from its tags. Higher = better match for kw and for a business/office look."""
    words = [w for w in re.findall(r"[a-z]+", kw.lower()) if len(w) > 2 and w != "indian"]
    tags = hit.get("tags", "").lower() + " "
    score = 3 * sum(1 for w in words if w in tags)
    score += sum(1 for t in BUSINESS_TAGS if t in tags)
    score -= 4 * sum(1 for t in BAD_TAGS if t in tags)
    if PREFER_INDIAN and ("indian" in tags or "india" in tags):
        score += 2
    if AVOID_FACES:
        score -= 4 * sum(1 for t in FACE_TAGS if t in tags)
        score += sum(1 for t in FACELESS_TAGS if t in tags)
    return score


def _pixabay_search(key, q, orientation, category=None):
    params = {"key": key, "q": q[:100], "image_type": "photo", "orientation": orientation,
              "per_page": 60, "safe_search": "true"}
    if category:
        params["category"] = category
    url = "https://pixabay.com/api/?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": "auto-video-maker/1.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r).get("hits", [])


def pixabay_download(keywords, dest):
    """Download one business/office photo per keyword from Pixabay. Returns (paths, credits)."""
    key = os.environ.get("PIXABAY_API_KEY")
    if not key:
        raise RuntimeError("PIXABAY_API_KEY is not set")
    dest.mkdir(parents=True, exist_ok=True)
    orient = "vertical" if VERTICAL else "horizontal"
    seen, paths, credits, chosen = {int(x) for x in _used_ids("pixabay") if x.isdigit()}, [], [], []

    def best_hit(kw):
        """Try searches from strict to loose; return the best-scoring unused photo."""
        base = kw.strip()
        ind = base if "indian" in base.lower() or not PREFER_INDIAN else "indian " + base
        rungs = [(ind, "business", orient), (base, "business", orient), (ind, None, orient),
                 (base, "business", "all"), (base, None, "all")]
        for q, cat, ori in rungs:
            try:
                hits = _pixabay_search(key, q, ori, cat)
            except Exception as e:
                print(f"  search failed for '{q}': {e}")
                continue
            fresh = [h for h in hits if h["id"] not in seen and _word_hits(h, kw) >= _need_hits(kw)]   # unused + on topic
            if not fresh:
                continue
            top = max(fresh, key=lambda h: _tag_score(h, kw))
            if _tag_score(top, kw) >= MIN_PHOTO_SCORE:
                return top, q
        return None, None

    fallbacks = iter(FALLBACK_QUERIES)
    for i, kw_all in enumerate(keywords[:NUM_IMAGES], 1):
        cands = [c.strip() for c in kw_all.split("||") if c.strip()] or [kw_all]
        kw = cands[0]
        hit, used_q = None, None
        for c in cands:                          # main phrase first, then the topic backups
            hit, used_q = best_hit(c)
            if hit:
                kw = c
                break
        while hit is None:                      # nothing suitable: use the next generic business scene
            nxt = next(fallbacks, None)
            if nxt is None:
                break
            print(f"No good photo for '{kw}', trying '{nxt}'")
            hit, used_q = best_hit(nxt)
        if hit is None and AVOID_FACES:           # last chance: accept any good business photo
            print(f"No faceless photo for '{kw}', allowing any business photo")
            globals()["AVOID_FACES"] = False
            try:
                hit, used_q = best_hit(kw)
            finally:
                globals()["AVOID_FACES"] = True
        if hit is None:
            print(f"No suitable photo for '{kw}'")
            continue
        seen.add(hit["id"])
        chosen.append(f"pixabay:{hit['id']}")
        path = dest / f"{i}.jpg"
        req = urllib.request.Request(hit["largeImageURL"], headers={"User-Agent": "auto-video-maker/1.0"})
        with urllib.request.urlopen(req, timeout=60) as r:
            path.write_bytes(r.read())
        paths.append(path)
        credits.append(hit.get("user", ""))
        print(f"Image {i}: '{kw}' (searched '{used_q}', score {_tag_score(hit, kw)}) -> {hit.get('pageURL', '')}")
    globals()["LAST_IMAGE_IDS"] = chosen
    return paths, credits


def get_images(meta, topic, work):
    """Pexels, then Pixabay, then your own images/ folder."""
    kws = list(meta.get("image_keywords") or [topic])
    alts = meta.get("image_alternates") or []
    for i in range(len(kws)):
        extra = alts[i] if i < len(alts) and isinstance(alts[i], list) else []
        kws[i] = "||".join([kws[i]] + [str(x) for x in extra[:2]])
    while len(kws) < NUM_IMAGES:
        kws.append(topic)
    sources = []
    if USE_PEXELS and os.environ.get("PEXELS_API_KEY"):
        sources.append(("Pexels", pexels_download))
    if USE_PIXABAY and os.environ.get("PIXABAY_API_KEY"):
        sources.append(("Pixabay", pixabay_download))
    for name, fn in sources:
        try:
            paths, credits = fn(kws, work / "images")
            if len(paths) == NUM_IMAGES:
                meta["_image_ids"] = list(LAST_IMAGE_IDS)
                if SHOW_PHOTO_CREDITS:
                    names = ", ".join(sorted({c for c in credits if c}))
                    meta["description"] += f"\n\nPhotos: {name} ({names})"
                return paths
            print(f"{name} gave too few photos")
        except Exception as e:  # network error, bad key, rate limit...
            print(f"{name} failed:", e)
    paths = sorted(p for p in IMAGES_DIR.glob("*") if p.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"})
    if not paths:
        sys.exit(f"No images. Set PIXABAY_API_KEY (or PEXELS_API_KEY) or put images in {IMAGES_DIR}")
    print("Using local images/ folder")
    return paths[:NUM_IMAGES]


async def _tts(text, path):
    try:
        import edge_tts

        await edge_tts.Communicate(text, VOICE_NOW, rate=VOICE_RATE).save(str(path))
        if Path(path).stat().st_size < 1000:
            raise RuntimeError("edge-tts returned empty audio")
    except Exception as e:
        print("edge-tts failed (", repr(e), ") - using gTTS backup voice")
        from gtts import gTTS

        gTTS(text=text, lang=VOICE_NOW.split("-")[0]).save(str(path))


def audio_duration(path):
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=nw=1:nk=1", str(path)],
        capture_output=True, text=True, check=True,
    ).stdout
    return float(out.strip())


def change_speed(src, dst, factor):
    """Speed the voice up (factor > 1) or slow it down (factor < 1) without changing pitch."""
    run(["ffmpeg", "-y", "-i", str(src), "-filter:a", f"atempo={factor:.4f}", str(dst)])


def fit_voice(voice, work):
    """Make voice + TAIL land inside the safe part of MIN_SECONDS..MAX_SECONDS.
    Returns (voice_path, video_duration)."""
    safe_min, safe_max = MIN_SECONDS + 0.5, MAX_SECONDS - 0.6
    speech = audio_duration(voice)
    total = speech + TAIL
    if total > safe_max:
        factor = speech / (safe_max - TAIL)
    elif total < safe_min:
        factor = speech / (safe_min - TAIL)
    else:
        return voice, total
    factor = min(max(factor, 0.8), 1.3)
    fitted = work / "voice_fit.mp3"
    print(f"Voice is {total:.1f}s, adjusting speed x{factor:.2f}")
    change_speed(voice, fitted, factor)
    return fitted, audio_duration(fitted) + TAIL


def srt_time(t):
    h, rem = divmod(t, 3600)
    m, s = divmod(rem, 60)
    return f"{int(h):02d}:{int(m):02d}:{int(s):02d},{int((s % 1) * 1000):03d}"


def write_srt(text, duration, path, words_per_line=4):
    words = text.split()
    chunks = [words[i:i + words_per_line] for i in range(0, len(words), words_per_line)]
    total = len(words)
    t = 0.0
    lines = []
    for i, ch in enumerate(chunks, 1):
        span = duration * len(ch) / total
        lines.append(f"{i}\n{srt_time(t)} --> {srt_time(t + span)}\n{' '.join(ch)}\n")
        t += span
    path.write_text("\n".join(lines), encoding="utf-8")


def build_video(images, voice_path, srt_name, out_path, duration, workdir):
    w, h = (1080, 1920) if VERTICAL else (1920, 1080)
    n = len(images)
    per = duration / n
    frames = int(per * FPS) + 1

    inputs = []
    for img in images:
        inputs += ["-i", str(img)]
    inputs += ["-i", str(voice_path)]
    voice_idx = n
    music = MUSIC_FILE.exists()
    if music:
        inputs += ["-stream_loop", "-1", "-i", str(MUSIC_FILE)]

    parts = []
    for i in range(n):
        if i % 2 == 0:   # zoom in
            z = "min(zoom+0.0007,1.25)"
        else:            # zoom out
            z = "if(eq(on,0),1.25,max(zoom-0.0007,1.0))"
        parts.append(
            f"[{i}:v]scale={w*2}:{h*2}:force_original_aspect_ratio=increase,"
            f"crop={w*2}:{h*2},"
            f"zoompan=z='{z}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s={w}x{h}:fps={FPS},"
            f"setsar=1[v{i}]"
        )
    concat_in = "".join(f"[v{i}]" for i in range(n))
    parts.append(f"{concat_in}concat=n={n}:v=1:a=0[cv]")
    style = f"FontName={FONT_NOW},FontSize=14,Bold=1,Outline=2,Shadow=0,Alignment=2,MarginV=40"
    parts.append(f"[cv]subtitles={srt_name}:force_style='{style}',scale=out_range=tv,format=yuv420p[v]")

    if music:
        parts.append(
            f"[{voice_idx+1}:a]volume=0.12[m];[{voice_idx}:a][m]amix=inputs=2:duration=first:dropout_transition=0[a]"
        )
        amap = "[a]"
    else:
        amap = f"{voice_idx}:a"

    cmd = ["ffmpeg", "-y", *inputs, "-filter_complex", ";".join(parts),
           "-map", "[v]", "-map", amap,
           "-t", f"{duration:.2f}",
           "-c:v", "libx264", "-preset", "medium", "-crf", "21", "-profile:v", "high", "-level", "4.1",
           "-pix_fmt", "yuv420p", "-color_range", "tv", "-r", str(FPS),
           "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2", "-movflags", "+faststart",
           str(out_path)]
    # cwd = workdir so the subtitles filter can use a simple relative file name
    run(cmd, cwd=str(workdir))


def youtube_service():
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow
    from googleapiclient.discovery import build

    scopes = ["https://www.googleapis.com/auth/youtube.upload"]
    token = BASE / "token.json"
    creds = None
    if token.exists():
        creds = Credentials.from_authorized_user_file(str(token), scopes)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            if os.environ.get("CI"):
                raise RuntimeError("YouTube login missing/expired. Run youtube_login.py on your PC "
                                   "and update the YOUTUBE_TOKEN_JSON secret on GitHub.")
            flow = InstalledAppFlow.from_client_secrets_file(str(BASE / "client_secret.json"), scopes)
            creds = flow.run_local_server(port=0)
        token.write_text(creds.to_json())
    return build("youtube", "v3", credentials=creds)


def upload(video_path, meta):
    from googleapiclient.http import MediaFileUpload

    yt = youtube_service()
    title = meta["title"][:90]
    desc = _caption(meta, hashtags=YT_HASHTAGS, limit=4900)       # long description, footer, contact, hashtags
    tags = (list(meta.get("tags", [])) + YT_EXTRA_TAGS)[:15]
    if VERTICAL:                                                  # vertical and under 3 min = a YouTube Short
        tag_title = " ".join(TITLE_HASHTAGS)
        title = title[:95 - len(tag_title)].rstrip() + " " + tag_title
    body = {
        "snippet": {"title": title, "description": desc, "tags": tags, "categoryId": CATEGORY_ID},
        "status": {"privacyStatus": PRIVACY, "selfDeclaredMadeForKids": False},
    }
    media = MediaFileUpload(str(video_path), chunksize=-1, resumable=True, mimetype="video/mp4")
    req = yt.videos().insert(part="snippet,status", body=body, media_body=media)
    resp = None
    while resp is None:
        _, resp = req.next_chunk()
    print("Uploaded: https://youtu.be/" + resp["id"])


def _caption(meta, hashtags=None, limit=None):
    """Long caption: title + detailed text + contact + hashtags, kept under Instagram's 2,200 character limit."""
    tail = []
    if CAPTION_FOOTER:
        tail.append(CAPTION_FOOTER)
    if CONTACT_LINES:
        tail.append(CONTACT_LINES)
    tail.append(" ".join((hashtags or META_HASHTAGS)[:30]))
    tail_text = "\n\n".join(tail)
    body = (meta.get("caption") or meta["description"]).strip()
    head = meta["title"] + "\n\n" + body
    room = (limit or CAPTION_LIMIT) - len(tail_text) - 2
    if len(head) > room:                                  # cut at the last full line, never mid-sentence
        cut = head[:room]
        head = cut[:cut.rfind("\n")] if "\n" in cut else cut
    return (head.rstrip() + "\n\n" + tail_text)


def _env(name):
    """Read a secret and strip spaces, line breaks and quotes that are often pasted by mistake."""
    v = os.environ.get(name, "").strip().strip('"').strip("'").strip()
    if not v:
        raise RuntimeError(f"Secret {name} is empty or missing in GitHub secrets")
    return v


def _check(r):
    try:
        data = r.json()
    except Exception:
        data = {"raw": r.text[:300]}
    if r.status_code >= 400 or (isinstance(data, dict) and "error" in data):
        raise RuntimeError(f"Meta API error {r.status_code}: {data}")
    return data


_HOST_CLEANUP = []


def _reachable(url):
    """Instagram must be able to download the video: check that the link answers like a video file."""
    import requests
    r = requests.get(url, headers={"Range": "bytes=0-1023"}, stream=True, allow_redirects=True, timeout=60)
    ctype = r.headers.get("content-type", "")
    r.close()
    print(f"Hosted video check: HTTP {r.status_code}, {ctype}")
    if r.status_code not in (200, 206):
        raise RuntimeError(f"hosted video not reachable: HTTP {r.status_code}")
    return url


def _host_own_server(video_path):
    """Method 1: your own server (upload.php). Needs secrets REELS_UPLOAD_URL and REELS_UPLOAD_KEY."""
    import requests
    url = os.environ.get("REELS_UPLOAD_URL", "").strip()
    key = os.environ.get("REELS_UPLOAD_KEY", "").strip()
    if not url or not key:
        return None
    with open(video_path, "rb") as f:
        r = requests.post(url, headers={"X-Upload-Key": key},
                          files={"video": ("reel.mp4", f, "video/mp4")}, timeout=900)
    return _check(r)["url"]


def _host_litterbox(video_path):
    """Method 2: free temporary file host litterbox.catbox.moe (no account, file is deleted after 24 hours)."""
    import requests
    with open(video_path, "rb") as f:
        r = requests.post("https://litterbox.catbox.moe/resources/internals/api.php",
                          data={"reqtype": "fileupload", "time": "24h"},
                          files={"fileToUpload": ("reel.mp4", f, "video/mp4")}, timeout=900)
    url = r.text.strip()
    if r.status_code != 200 or not url.startswith("https://"):
        raise RuntimeError(f"litterbox said: HTTP {r.status_code} {url[:150]}")
    return url


def _host_github_release(video_path):
    """Method 3: GitHub release asset. Works only if THIS repository is public. Needs no extra secret."""
    import requests
    token, repo = os.environ.get("GITHUB_TOKEN", ""), os.environ.get("GITHUB_REPOSITORY", "")
    if not token or not repo:
        raise RuntimeError("GITHUB_TOKEN is missing: add the line  GITHUB_TOKEN: ${{ secrets.GITHUB_TOKEN }}  "
                           "under env: of the 'Make and upload' step in .github/workflows/daily.yml")
    hdr = {"Authorization": "Bearer " + token, "Accept": "application/vnd.github+json"}
    info = requests.get(f"https://api.github.com/repos/{repo}", headers=hdr, timeout=60).json()
    if info.get("private", True):
        raise RuntimeError("repository is private, so the release link would not be public")
    tag = "reel-" + datetime.now().strftime("%Y%m%d-%H%M%S")
    rel = _check(requests.post(f"https://api.github.com/repos/{repo}/releases", headers=hdr,
                               json={"tag_name": tag, "name": tag, "body": "temporary"}, timeout=60))
    def cleanup():
        requests.delete(f"https://api.github.com/repos/{repo}/releases/{rel['id']}", headers=hdr, timeout=60)
        requests.delete(f"https://api.github.com/repos/{repo}/git/refs/tags/{tag}", headers=hdr, timeout=60)
    _HOST_CLEANUP.append(cleanup)
    upload_url = rel["upload_url"].split("{")[0] + "?name=reel.mp4"
    with open(video_path, "rb") as f:
        asset = _check(requests.post(upload_url, headers={**hdr, "Content-Type": "video/mp4"}, data=f, timeout=900))
    return asset["browser_download_url"]


HOST_ORDER = ["github release", "litterbox", "your server"]    # which way to try first for the Instagram video link


def host_video(video_path):
    """Instagram only accepts a public https link to the video. Try each free way until one works."""
    ways = {"your server": _host_own_server, "litterbox": _host_litterbox, "github release": _host_github_release}
    errors = []
    for name in HOST_ORDER:
        try:
            url = ways[name](video_path)
            if not url:
                continue
            print(f"Video hosted with {name}: {url}")
            return _reachable(url)
        except Exception as e:
            errors.append(f"{name}: {e}")
            print(f"Hosting with {name} failed: {e}")
            for fn in _HOST_CLEANUP:                       # remove a half-made release before the next way
                try:
                    fn()
                except Exception:
                    pass
            _HOST_CLEANUP.clear()
    raise RuntimeError("Could not make a public link for Instagram. " + " | ".join(errors))


def upload_instagram(video_path, meta):
    """Instagram Reel via Graph API. Uses video_url (your server) - the direct-upload route of Meta
    only works for apps with 'Facebook Login for Business'."""
    import time
    import requests

    token, ig_id = _env("META_PAGE_TOKEN"), _env("IG_USER_ID")
    if not token.startswith("EAA"):
        raise RuntimeError("META_PAGE_TOKEN should start with EAA - re-copy only the access_token value")
    base = f"https://graph.facebook.com/{META_API}"
    try:
        video_url = host_video(video_path)
        data = {"media_type": "REELS", "caption": _caption(meta), "video_url": video_url,
                "share_to_feed": "true" if IG_SHARE_TO_FEED else "false", "access_token": token}
        cid = _check(requests.post(f"{base}/{ig_id}/media", data=data))["id"]
        _ig_wait_and_publish(base, ig_id, cid, token)
    finally:
        for fn in _HOST_CLEANUP:
            try:
                fn()
            except Exception as e:
                print("cleanup failed:", e)
        _HOST_CLEANUP.clear()


def _ig_wait_and_publish(base, ig_id, cid, token):
    import time
    import requests

    for _ in range(40):                      # wait until Instagram finished processing (max ~7 min)
        st = requests.get(f"{base}/{cid}", params={"fields": "status_code,status", "access_token": token}).json()
        code = st.get("status_code")
        print("Instagram status:", code, st.get("status", ""))
        if code == "FINISHED":
            break
        if code in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"Instagram processing failed: {st}")
        time.sleep(10)
    else:
        raise RuntimeError("Instagram processing timed out")
    r = requests.post(f"{base}/{ig_id}/media_publish", data={"creation_id": cid, "access_token": token})
    print("Instagram Reel published, id:", _check(r)["id"])


def upload_facebook(video_path, meta):
    """Facebook Page Reel (3 steps: start, upload bytes, finish)."""
    import time
    import requests

    token, page_id = _env("META_PAGE_TOKEN"), _env("FB_PAGE_ID")
    base = f"https://graph.facebook.com/{META_API}"
    size = Path(video_path).stat().st_size
    r = requests.post(f"{base}/{page_id}/video_reels", data={"upload_phase": "start", "access_token": token})
    d = _check(r)
    vid, url = d["video_id"], d["upload_url"]
    with open(video_path, "rb") as f:
        r = requests.post(url, headers={"Authorization": "OAuth " + token, "offset": "0", "file_size": str(size)},
                          data=f)
    _check(r)
    r = requests.post(f"{base}/{page_id}/video_reels", data={
        "upload_phase": "finish", "video_id": vid, "video_state": "PUBLISHED",
        "description": _caption(meta), "title": meta["title"][:100], "access_token": token})
    _check(r)
    print("Facebook Reel submitted, video id:", vid)


def publish_all(video_path, meta):
    """Publish to every platform in PLATFORMS; one failure does not block the others."""
    errors = []
    for name, fn in (("youtube", upload), ("instagram", upload_instagram), ("facebook", upload_facebook)):
        if name not in PLATFORMS:
            continue
        try:
            fn(video_path, meta)
        except Exception as e:
            errors.append(f"{name}: {e!r}")
            print(f"FAILED {name}:", repr(e))
    if errors:
        raise RuntimeError("Some uploads failed: " + " | ".join(errors))


def verify_reel(path):
    """Check the file matches Instagram / Facebook Reels rules before anything is uploaded."""
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,codec_name,width,height,r_frame_rate,"
         "pix_fmt,sample_rate:format=duration,size", "-of", "json", str(path)],
        capture_output=True, text=True, check=True).stdout
    info = json.loads(out)
    v = next(x for x in info["streams"] if x["codec_type"] == "video")
    a = next((x for x in info["streams"] if x["codec_type"] == "audio"), None)
    dur = float(info["format"]["duration"])
    num, den = v["r_frame_rate"].split("/")
    fps = float(num) / float(den)
    size_mb = int(info["format"]["size"]) / 1e6
    print(f"Reel check: {v['width']}x{v['height']}, {v['codec_name']}, {v['pix_fmt']}, {fps:.0f} fps, "
          f"audio {a['codec_name'] if a else None} {a['sample_rate'] if a else ''} Hz, {dur:.1f}s, {size_mb:.1f} MB")
    problems = []
    if (v["width"], v["height"]) != (1080, 1920):
        problems.append("size must be 1080x1920 (9:16)")
    if v["codec_name"] != "h264" or v["pix_fmt"] not in ("yuv420p", "yuvj420p"):
        problems.append("video must be H.264 yuv420p (4:2:0)")
    if not a or a["codec_name"] != "aac":
        problems.append("audio must be AAC")
    if not (23 <= fps <= 60):
        problems.append("frame rate must be 23-60 fps")
    if not (MIN_SECONDS <= dur <= MAX_SECONDS):
        problems.append(f"length must be {MIN_SECONDS:.0f}-{MAX_SECONDS:.0f} s")
    if size_mb > 250:
        problems.append("file is larger than 250 MB")
    if problems:
        raise RuntimeError("Reel format check failed: " + "; ".join(problems))


def make_one(topic_override, do_upload):
    topic = pick_topic(topic_override)
    print("Topic:", topic)
    set_language()

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    work = OUT_DIR / stamp
    work.mkdir(parents=True, exist_ok=True)

    # Write script + voice. If the voice is too long/short for 25-30 s, ask Gemini again
    # with a corrected word count (up to 3 tries), then fine-tune the speed with fit_voice().
    safe_min, safe_max = MIN_SECONDS + 0.5, MAX_SECONDS - 0.6
    voice = work / "voice.mp3"
    words = TARGET_WORDS
    for attempt in range(1, 4):
        meta = write_script(topic, words)
        asyncio.run(_tts(meta["narration"], voice))
        speech = audio_duration(voice)
        n_words = len(meta["narration"].split())
        print(f"Attempt {attempt}: {n_words} words -> {speech + TAIL:.1f}s")
        if safe_min <= speech + TAIL <= safe_max:
            break
        rate = n_words / speech
        words = max(35, round(rate * ((safe_min + safe_max) / 2 - TAIL)))

    (work / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print("Title:", meta["title"])

    images = get_images(meta, topic, work)

    voice, dur = fit_voice(voice, work)
    # final clamp: never shorter than MIN_SECONDS or longer than MAX_SECONDS
    dur = min(max(dur, MIN_SECONDS + 0.2), MAX_SECONDS - 0.2)

    write_srt(meta["narration"], dur, work / "subs.srt")
    out = work / "video.mp4"
    build_video(images, voice, "subs.srt", out, dur, work)

    final = audio_duration(out)
    print(f"Video ready: {out} ({final:.1f}s)")
    if not (MIN_SECONDS <= final <= MAX_SECONDS):
        raise RuntimeError(f"Video is {final:.1f}s, outside {MIN_SECONDS:.0f}-{MAX_SECONDS:.0f}s - not uploading")

    verify_reel(out)
    if do_upload:
        mark_used_images(meta.get("_image_ids"))   # these photos are never used again in later videos
        if not topic_override:
            mark_used(topic)              # mark first so a partial failure never re-posts it everywhere
        publish_all(out, meta)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-upload", action="store_true")
    ap.add_argument("--topic")
    ap.add_argument("--count", type=int, default=1, help="how many videos to make")
    args = ap.parse_args()

    failed = 0
    for n in range(1, args.count + 1):
        print(f"\n===== Video {n} of {args.count} =====")
        try:
            make_one(args.topic, not args.no_upload)
        except SystemExit:
            raise
        except Exception as e:  # keep going so one bad video doesn't stop the rest
            failed += 1
            print("FAILED:", repr(e))
    if failed:
        sys.exit(1)


if __name__ == "__main__":
    main()
