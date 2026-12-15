"""YouTube SEO Specialist & Rank Builder with live 5-hour India trending hashtag discovery.

Fetches real-time trending hashtags and search completions from:
1. YouTube Data API v3 `search.list` (last 5 hours, India Hindi comedy/office/cartoon Shorts)
2. YouTube Data API v3 `videos.list(chart='mostPopular', regionCode='IN', videoCategoryId='23')`
3. Google Trends India RSS (`https://trends.google.com/trending/rss?geo=IN`)
4. YouTube Search Autocomplete (`suggestqueries.google.com`, `gl=IN`)

Builds unique, plot-grounded, high-retention SEO descriptions, titles, tags, and hashtags
for each individual episode/video without cross-topic keyword leakage.
"""

from __future__ import annotations

import json
import math
import os
import re
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
IST = timezone(timedelta(hours=5, minutes=30))
DEFAULT_CACHE_PATH = ROOT / ".cache" / "trending_seo_in.json"
CACHE_TTL_SECONDS = 30 * 60  # Refresh live 5-hour trends every 30 minutes

# Proven high-volume evergreen discovery hashtags for Indian Hindi 3D/Office Comedy Shorts
EVERGREEN_SHORTS_HASHTAGS: list[str] = [
    "#Shorts",
    "#YouTubeShorts",
    "#HindiComedy",
    "#OfficeComedy",
    "#OfficePolitics",
    "#ToxicBoss",
    "#CorporateLife",
    "#ViralShorts",
    "#TrendingShorts",
    "#ShortsFeed",
    "#ComedyShorts",
    "#FunnyShorts",
    "#DesiComedy",
    "#CorporateMemes",
    "#3DAnimation",
    "#CartoonComedy",
    "#ViralVideo",
    "#YTShorts",
]

# Filter out competitor vanity handles, spam tags, and unrelated viral niches
_BLOCKED_HASHTAG_TOKENS: tuple[str, ...] = (
    "nehacomedy",
    "clipversehub",
    "montymamashow",
    "sumanxai",
    "asksingh",
    "saggistudios",
    "lakkhashowbest",
    "khushalkimasti",
    "jahircomedy",
    "crazyplop",
    "crazymonkey",
    "funnymastiaj",
    "comedyclinics",
    "snakofy",
    "greensapua",
    "sapwa",
    "trandingsapwa",
    "olidavines",
    "keshavshashi",
    "neetubisht",
    "lakhneet",
    "naagnagin",
    "snake",
    "biryani",
    "roblox",
    "minecraft",
    "saasbahu",
    "nanadbhabhi",
    "husbandwife",
    "husbandandwife",
    "nonfollowers",
    "viralreel",
    "trendingreels",
    "pappucomedy",
    "asmriya",
    "policecomedy",
    "funnyhelmet",
    "padosi",
    "villagecomedy",
    "bhojpuri",
    "khesari",
    "melenchon",
    "macron",
    "anime",
    "jjk",
    "opm",
    "gta",
    "gaming",
    "bhajan",
    "kavisammelan",
    "mother",
    "daughter",
    "shadi",
    "shaadi",
    "marriage",
    "couple",
    "bassboosted",
    "chihuahua",
    "dogfunny",
    "tranding",
    "lala",
    "lalaji",
    "lalacompany",
)

# Whitelisted discovery tokens allowed from single-channel 5h trending videos
_ALLOWED_DISCOVERY_TOKENS: tuple[str, ...] = (
    "short",
    "yt",
    "viral",
    "trend",
    "comedy",
    "funny",
    "humor",
    "humour",
    "joke",
    "meme",
    "office",
    "boss",
    "manager",
    "employee",
    "corporate",
    "work",
    "job",
    "salary",
    "appraisal",
    "wfh",
    "meeting",
    "leave",
    "overtime",
    "hindi",
    "hinglish",
    "desi",
    "india",
    "3d",
    "cartoon",
    "anim",
    "ai",
    "coding",
    "programming",
    "client",
    "developer",
    "tech",
    "software",
    "deploy",
    "relatable",
    "drama",
    "scam",
    "hustle",
    "linkedin",
    "feed",
    "reel",
    "explore",
    "laugh",
    "masti",
    "politics",
    "toxic",
    "culture",
    "haanji",
    "story",
    "hindistory",
)

# Fine-grained 14-topic taxonomy so one casual word (e.g. "chai") never hijacks unrelated videos
_SEO_TOPIC_RULES: list[dict] = [
    {
        "id": "linkedin_hustle",
        "title_keywords": ("linkedin", "viral post", "trophy", "best ceo", "founder", "hustle", "selfie"),
        "body_keywords": ("linkedin", "viral post", "best boss", "sleep is for weak", "trophy", "founder"),
        "tags": [
            "LinkedIn Memes India",
            "Fake Hustle Culture",
            "Indian Startup Comedy",
            "Toxic Boss LinkedIn",
            "Corporate Hustle Memes",
        ],
        "hashtags": ["#LinkedInMemes", "#CorporateCulture", "#OfficeComedy"],
        "cta": "Boss ka gyaan: REAL ya FAKE? Comment karo 😂",
        "search_phrases": ["linkedin memes india", "fake startup hustle comedy", "boss vs employee hindi comedy"],
    },
    {
        "id": "wfh_zoom_mic",
        "title_keywords": ("wfh", "work from home", "zoom", "mic", "unmute", "ludo", "screen share", "goa"),
        "body_keywords": ("unmute", "mute", "zoom", "investor call", "screen share", "ludo", "work from home", "wfh"),
        "tags": [
            "WFH Comedy Hindi",
            "Zoom Call Funny Moments",
            "Mic Unmuted Comedy",
            "Work From Home Memes",
            "Client Call Comedy",
        ],
        "hashtags": ["#WorkFromHome", "#WFHComedy", "#OfficeComedy"],
        "cta": "WFH best ya OFFICE? Comment karo 💻",
        "search_phrases": ["work from home comedy shorts", "zoom meeting funny hindi", "wfh office memes"],
    },
    {
        "id": "monday_morning",
        "title_keywords": ("monday", "9:01", "subah", "biometric", "alarm", "weekend"),
        "body_keywords": ("monday", "9:01", "biometric", "half day", "weekend", "alarm", "smile check"),
        "tags": [
            "Monday Morning Office Comedy",
            "Monday Blues Memes India",
            "Indian Office Late Mark",
            "9:01 Biometric Comedy",
            "Corporate Monday Struggles",
        ],
        "hashtags": ["#MondayBlues", "#OfficeComedy", "#CorporateLife"],
        "cta": "Monday mood: KAAM ya CHHUTTI? Comment karo ⏰",
        "search_phrases": ["monday morning office comedy", "monday blues memes india", "office late biometric comedy"],
    },
    {
        "id": "leaving_6pm_overtime",
        "title_keywords": ("6 baje", "6 pm", "5:55", "5:58", "5:59", "bag pack", "overtime", "late"),
        "body_keywords": ("bag pack", "6 baj", "overtime", "half day", "ghar ja", "time loop"),
        "tags": [
            "6 PM Office Comedy",
            "Corporate Overtime Memes",
            "9 to 5 Life India",
            "Monday Blues Hindi",
            "Indian Boss Reactions",
        ],
        "hashtags": ["#CorporateLife", "#OfficeComedy", "#DesiComedy"],
        "cta": "6 PM pe: BHAGTE ho ya RUKTE ho? Comment karo 🕕",
        "search_phrases": ["6 pm leaving office comedy", "corporate 9 to 5 memes india", "monday office comedy hindi"],
    },
    {
        "id": "wifi_it_printer",
        "title_keywords": ("wi-fi", "wifi", "password", "auction", "neelami", "printer", "keyboard", "typing", "light jaane", "charging", "powerbank"),
        "body_keywords": ("wi-fi", "wifi", "password", "hotspot", "router", "printer", "keyboard", "socket", "bijli"),
        "tags": [
            "Office WiFi Comedy",
            "IT Support Memes India",
            "Funny Office Rules",
            "Indian Office Struggles",
            "Keyboard Typing Comedy",
        ],
        "hashtags": ["#OfficeComedy", "#CorporateLife", "#DesiComedy"],
        "cta": "Office Wi-Fi: FAST ya SLOW? Comment karo 📶",
        "search_phrases": ["office wifi funny video", "indian office struggles comedy", "it office comedy hindi"],
    },
    {
        "id": "appraisal_salary",
        "title_keywords": ("appraisal", "hike", "salary", "bonus", "soan papdi", "aura points", "samosa coin", "crypto", "red flags", "1 tarikh", "salary slip", "bhatije", "sms", "emi"),
        "body_keywords": ("appraisal", "hike", "salary", "bonus", "soan papdi", "0%", "exposure", "ctc", "salary slip", "1.5 lakh", "bhatija", "1 tarikh", "sms", "emi", "credited"),
        "tags": [
            "Appraisal Comedy Hindi",
            "Salary Hike Memes",
            "Indian Corporate Appraisal",
            "Zero Hike Comedy",
            "Office Salary Jokes",
        ],
        "hashtags": ["#SalaryDay", "#AppraisalSeason", "#CorporateLife"],
        "cta": "Hike mila: 5% ya EXPOSURE? Comment karo 💸",
        "search_phrases": ["appraisal comedy hindi shorts", "salary hike memes india", "boss appraisal funny video"],
    },
    {
        "id": "office_emails_meetings",
        "title_keywords": ("email", "emails", "mail", "sync", "gentle reminder", "eod", "meeting room", "dubai", "quick call", "5:59"),
        "body_keywords": ("email", "gentle reminder", "quick 2-minute", "we are like family", "noted with thanks", "eod", "quick sync", "circle back"),
        "tags": [
            "Corporate Email Memes",
            "Office Meeting Comedy",
            "Boss Email Meaning",
            "Indian Corporate Humor",
            "Office Jargon Decoded",
        ],
        "hashtags": ["#OfficeComedy", "#CorporateLife", "#DesiComedy"],
        "cta": "5:59 PM call: JOIN ya IGNORE? Comment karo 📧",
        "search_phrases": ["office email comedy hindi", "corporate jargon funny shorts", "indian meeting comedy"],
    },
    {
        "id": "client_visit_meeting",
        "title_keywords": ("client", "foreign client", "us client", "inspection", "visitor", "investor", "sofa", "screen share", "naukri"),
        "body_keywords": ("client", "john", "vikram", "investor", "foreign", "inspection", "unicorn", "tapri", "deal sign", "rented"),
        "tags": [
            "Client Visit Office Comedy",
            "US Client Meeting Funny Hindi",
            "Indian IT Client Drama",
            "Office Inspection Memes",
            "Corporate Client Comedy",
        ],
        "hashtags": ["#OfficeComedy", "#CorporateLife", "#DesiComedy"],
        "cta": "Client visit pe boss: HERO ya ZERO? Comment karo 🤝",
        "search_phrases": ["client visit office comedy hindi", "us client meeting funny shorts", "indian it office client drama"],
    },
    {
        "id": "ai_boss",
        "title_keywords": ("ai ", "ai ne", "chatgpt", "clone", "robot", "sasta ai", "prompt", "ai prompt"),
        "body_keywords": ("ai boss", "chatgpt", "ai ne", "ai clone", "prompt", "robot", "ai tool", "ai coding"),
        "tags": [
            "AI Office Comedy",
            "AI Coding Memes Hindi",
            "ChatGPT Funny Shorts",
            "Tech Memes India",
            "AI Boss Comedy Hindi",
        ],
        "hashtags": ["#OfficeComedy", "#CorporateLife", "#DesiComedy"],
        "cta": "Code likhna: KHUD ya AI? Comment karo 🤖",
        "search_phrases": ["ai coding comedy hindi", "ai boss comedy hindi", "chatgpt office memes india"],
    },
    {
        "id": "developer_tech_work",
        "title_keywords": ("metaverse", "developer", "developers", "blinkit", "coding", "code crash", "deploy", "server", "bug", "git", "database", "200 line", "screenshare"),
        "body_keywords": ("metaverse", "vs code", "coding", "developer", "bug", "deploy", "localhost", "git blame", "server", "terminal", "production", "database"),
        "tags": [
            "Coding Comedy Hindi",
            "Developer Comedy Hindi",
            "Software Engineer Memes India",
            "Friday Deploy Bug Memes",
            "IT Corporate Comedy",
        ],
        "hashtags": ["#OfficeComedy", "#CorporateLife", "#DesiComedy"],
        "cta": "Friday deploy: SAFE ya CRASH? Comment karo 💻",
        "search_phrases": ["coding comedy hindi shorts", "software developer memes india", "friday deploy funny shorts"],
    },
    {
        "id": "birthday_party_scam",
        "title_keywords": ("birthday", "cake", "marie", "biscuit", "5-star", "outing", "resort", "terrace"),
        "body_keywords": ("birthday", "cake", "marie", "mombatti", "contribution", "party fund", "5-star", "terrace"),
        "tags": [
            "Office Birthday Memes",
            "Corporate Party Comedy",
            "Office Cake Scam",
            "Kanjoos Boss Comedy",
            "Indian Office Party",
        ],
        "hashtags": ["#OfficeComedy", "#CorporateLife", "#DesiComedy"],
        "cta": "Office party mein: CAKE ya BISCUIT? Comment karo 🎂",
        "search_phrases": ["office birthday cake comedy", "kanjoos boss funny shorts", "indian office party memes"],
    },
    {
        "id": "office_rules_fines",
        "title_keywords": ("chappal", "dress code", "fine", "smile", "attendance", "pankha", "fan", "ac", "remote", "tiffin", "cctv", "bigg boss"),
        "body_keywords": ("fine", "chappal", "dress code", "regulator", "ac remote", "tiffin", "cctv", "fake smile"),
        "tags": [
            "Weird Office Rules Comedy",
            "Kanjoos Boss Memes",
            "Indian Office Drama",
            "Toxic Boss Comedy",
            "Desi Office Jokes",
        ],
        "hashtags": ["#OfficeComedy", "#CorporateLife", "#DesiComedy"],
        "cta": "Boss ka rule: FAIR ya TOXIC? Comment karo 😂",
        "search_phrases": ["weird office rules comedy", "kanjoos boss hindi cartoon", "indian corporate comedy"],
    },
    {
        "id": "leave_excuses",
        "title_keywords": ("chhutti", "leave", "bahane", "bahana", "resign", "notice", "naukri", "sick", "bukhar", "shaadi"),
        "body_keywords": ("chhutti", "sick leave", "bahane", "resign", "notice period", "shaadi", "104 bukhar", "wedding buffet"),
        "tags": [
            "Leave Excuse Comedy",
            "Chhutti Ke Bahane",
            "Notice Period Memes",
            "Resignation Comedy Hindi",
            "Employee vs Boss",
        ],
        "hashtags": ["#OfficeComedy", "#CorporateLife", "#DesiComedy"],
        "cta": "Chhutti bahana: BUKHAR ya SHAADI? Comment karo 🤒",
        "search_phrases": ["chhutti ke bahane comedy", "office leave funny shorts", "notice period comedy hindi"],
    },
    {
        "id": "hiring_hr_interview",
        "title_keywords": ("kundali", "hiring", "resume", "interview", "intern", "hr", "monty", "rangoli", "manager"),
        "body_keywords": ("kundali", "hiring", "resume", "interview", "hr ", "monty", "intern", "rangoli"),
        "tags": [
            "HR Interview Comedy",
            "Hiring Memes India",
            "Job Interview Funny Hindi",
            "Intern vs Boss Comedy",
            "Corporate HR Jokes",
        ],
        "hashtags": ["#OfficeComedy", "#CorporateLife", "#DesiComedy"],
        "cta": "HR ka promise: SACH ya JHOOTH? Comment karo 📋",
        "search_phrases": ["hr interview comedy hindi", "job hiring memes india", "funny interview shorts"],
    },
    {
        "id": "colleagues_types",
        "title_keywords": ("namoone", "colleagues", "types", "stages", "roop", "5 "),
        "body_keywords": ("type one", "type two", "stage one", "stage two", "red flag one", "colleagues"),
        "tags": [
            "Types of Colleagues Hindi",
            "Office People Comedy",
            "Relatable Office Shorts",
            "Corporate Characters India",
            "5 Types Office Comedy",
        ],
        "hashtags": ["#OfficeComedy", "#CorporateLife", "#DesiComedy"],
        "cta": "Office bestie: BUNTY ya GOLI? Comment karo 😂",
        "search_phrases": ["types of people in office hindi", "relatable office comedy shorts", "indian colleagues funny"],
    },
    {
        "id": "startup_pitch",
        "title_keywords": ("shark tank", "500 rupaye", "investor", "budget", "company khareed"),
        "body_keywords": ("shark tank", "pitch", "₹500", "500 rupaye", "unicorn", "valuation"),
        "tags": [
            "Indian Startup Comedy",
            "Shark Tank Parody Hindi",
            "Cheapskate Boss Memes",
            "Startup Founder Comedy",
            "Desi Business Humor",
        ],
        "hashtags": ["#OfficeComedy", "#CorporateLife", "#DesiComedy"],
        "cta": "₹500 startup: HIT ya FLOP? Comment karo 🦈",
        "search_phrases": ["indian startup comedy hindi", "shark tank parody shorts", "cheapskate boss comedy"],
    },
    {
        "id": "chai_samosa_canteen",
        "title_keywords": ("chai", "samosa", "canteen", "coffee", "sharbat", "pantry", "qr"),
        "body_keywords": ("chai break", "chai subscription", "free chai", "canteen", "pantry", "samosa coin", "scan qr", "fintech"),
        "tags": [
            "Office Chai Memes",
            "Chai Samosa Comedy",
            "Indian Office Break",
            "Desi Foodie Comedy",
            "Corporate Chai Humor",
        ],
        "hashtags": ["#OfficeComedy", "#CorporateLife", "#DesiComedy"],
        "cta": "Break time pe: CHAI ya SAMOSA? Comment karo ☕",
        "search_phrases": ["office chai samosa comedy", "indian office break funny", "chai lover comedy shorts"],
    },
]

_CAST_MAP = {
    "malik": "Malik Ji (Boss)",
    "kajal": "Kajal (PA)",
    "monty": "Monty (HR)",
    "bunty": "Bunty",
    "goli": "Goli",
    "shruti": "Shruti",
    "chacha": "Chacha Ji",
}


_CANONICAL_HASHTAG_CASE: dict[str, str] = {
    "shorts": "#Shorts",
    "youtubeshorts": "#YouTubeShorts",
    "ytshorts": "#YTShorts",
    "shortsfeed": "#ShortsFeed",
    "viral": "#Viral",
    "viralshorts": "#ViralShorts",
    "trending": "#Trending",
    "trendingshorts": "#TrendingShorts",
    "comedy": "#Comedy",
    "comedyshorts": "#ComedyShorts",
    "funny": "#Funny",
    "funnyshorts": "#FunnyShorts",
    "funnyvideo": "#FunnyVideo",
    "hindicomedy": "#HindiComedy",
    "officecomedy": "#OfficeComedy",
    "desicomedy": "#DesiComedy",
    "indiancomedy": "#IndianComedy",
    "corporatememes": "#CorporateMemes",
    "corporatelife": "#CorporateLife",
    "3danimation": "#3DAnimation",
    "animation": "#Animation",
    "cartoon": "#Cartoon",
    "cartooncomedy": "#CartoonComedy",
    "funnycartoon": "#FunnyCartoon",
    "fun": "#Fun",
    "aicomedy": "#AIComedy",
    "relatable": "#Relatable",
    "relatablecomedy": "#RelatableComedy",
    "bosscomedy": "#BossComedy",
    "bossvsemployee": "#BossVsEmployee",
    "employeevsboss": "#EmployeeVsBoss",
    "officepolitics": "#OfficePolitics",
    "toxicboss": "#ToxicBoss",
    "meetingculture": "#MeetingCulture",
    "haanjiculture": "#HaanJiCulture",
    "corporateculture": "#CorporateCulture",
    "viralvideo": "#ViralVideo",
    "malikjipromax": "#MalikJiProMax",
}


def _canon_hashtag(tag: str) -> str:
    clean = str(tag).strip().lstrip("#")
    return f"#{clean.lower()}" if clean else ""


def _now_utc() -> datetime:
    return datetime.now(timezone.utc)


def _norm_tag_key(tag: str) -> str:
    return re.sub(r"[^a-z0-9\u0900-\u097f]+", "", (tag or "").lower())


def _is_acceptable_trending_hashtag(tag: str, channel_count: int = 1) -> bool:
    clean = tag.strip().lstrip("#")
    if not clean or len(clean) < 2 or len(clean) > 28:
        return False
    low = clean.lower()
    if any(tok in low for tok in _BLOCKED_HASHTAG_TOKENS):
        return False
    # Reject pure numbers or overly obscure gibberish
    if clean.isdigit():
        return False
    if channel_count >= 2:
        return True
    return any(tok in low for tok in _ALLOWED_DISCOVERY_TOKENS)


def _fetch_google_trends_india(timeout: int = 8) -> list[dict]:
    """Fetch live Google Trends India RSS items (hourly/today trending searches)."""
    url = "https://trends.google.com/trending/rss?geo=IN"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        xml_bytes = resp.read()
    root = ET.fromstring(xml_bytes)
    ns = {"ht": "https://trends.google.com/trending/rss"}
    items: list[dict] = []
    for item in root.findall("./channel/item")[:20]:
        title = str(item.findtext("title") or "").strip()
        pub_date = str(item.findtext("pubDate") or "").strip()
        traffic = str(item.findtext("ht:approx_traffic", "", ns) or "").strip()
        if title:
            items.append({"title": title, "pub_date": pub_date, "traffic": traffic})
    return items


def _fetch_youtube_autocomplete(queries: list[str], timeout: int = 5) -> list[str]:
    """Fetch live Indian YouTube search autocomplete suggestions."""
    suggestions: list[str] = []
    seen: set[str] = set()
    for q in queries[:4]:
        try:
            url = (
                "https://suggestqueries.google.com/complete/search?"
                + urllib.parse.urlencode({"client": "firefox", "ds": "yt", "gl": "IN", "q": q})
            )
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = json.loads(resp.read().decode("utf-8", errors="replace"))
            for cand in (data[1] if isinstance(data, list) and len(data) > 1 else []):
                s = str(cand).strip()
                k = s.lower()
                if s and k not in seen and "tamil" not in k and "telugu" not in k:
                    seen.add(k)
                    suggestions.append(s)
        except Exception:
            continue
    return suggestions[:12]


def _try_get_readonly_youtube_service():
    """Load an existing YouTube Data API client silently if token files exist."""
    for tok_name in ("token.json", "token_channel.json"):
        tok_path = ROOT / tok_name
        if not tok_path.exists():
            continue
        try:
            import google_auth_httplib2
            from google.auth.transport.requests import Request
            from google.oauth2.credentials import Credentials
            from googleapiclient.discovery import build
            from googleapiclient.http import build_http

            raw = json.loads(tok_path.read_text(encoding="utf-8"))
            scopes = raw.get("scopes") or ["https://www.googleapis.com/auth/youtube.readonly"]
            creds = Credentials.from_authorized_user_file(str(tok_path), scopes)
            if not creds or not creds.valid:
                if creds and creds.expired and creds.refresh_token:
                    creds.refresh(Request())
                else:
                    continue
            http_client = build_http()
            http_client.timeout = 8
            return build("youtube", "v3", http=google_auth_httplib2.AuthorizedHttp(creds, http=http_client))
        except Exception:
            continue
    return None


def _fetch_youtube_5h_trending(youtube, hours: int = 5) -> tuple[list[str], list[str], list[dict]]:
    """Query YouTube India Shorts from the last N hours + India Comedy trending chart."""
    cutoff_iso = (_now_utc() - timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M:%SZ")
    video_ids: list[str] = []
    seen_vids: set[str] = set()

    for query in ("#shorts hindi comedy", "#shorts office comedy", "#shorts funny cartoon"):
        try:
            res = youtube.search().list(
                part="id",
                q=query,
                type="video",
                videoDuration="short",
                regionCode="IN",
                relevanceLanguage="hi",
                publishedAfter=cutoff_iso,
                order="viewCount",
                maxResults=12,
            ).execute()
            for item in res.get("items", []):
                vid = str(item.get("id", {}).get("videoId", "")).strip()
                if vid and vid not in seen_vids:
                    seen_vids.add(vid)
                    video_ids.append(vid)
        except Exception:
            continue

    tag_scores: dict[str, float] = {}
    tag_display: dict[str, str] = {}
    tag_channels: dict[str, set[str]] = {}
    sample_videos: list[dict] = []

    if video_ids:
        for start in range(0, len(video_ids), 40):
            chunk = video_ids[start : start + 40]
            try:
                det = youtube.videos().list(part="snippet,statistics", id=",".join(chunk)).execute()
            except Exception:
                continue
            for v in det.get("items", []):
                sn = v.get("snippet", {})
                st = v.get("statistics", {})
                views = int(st.get("viewCount") or 0)
                ch_id = str(sn.get("channelId") or v.get("id") or "")
                blob = f"{sn.get('title', '')} {sn.get('description', '')}"
                found_tags = re.findall(r"#([A-Za-z0-9_]{2,28})", blob)
                sample_videos.append({
                    "id": v.get("id"),
                    "title": str(sn.get("title", ""))[:80],
                    "views": views,
                    "publishedAt": sn.get("publishedAt"),
                    "hashtags": [f"#{t}" for t in found_tags[:8]],
                })
                weight = min(4.5, math.log10(views + 10))
                seen_in_video: set[str] = set()
                for raw_t in found_tags:
                    key = raw_t.lower()
                    if key in seen_in_video:
                        continue
                    seen_in_video.add(key)
                    tag_channels.setdefault(key, set()).add(ch_id)
                    tag_scores[key] = tag_scores.get(key, 0.0) + weight
                    tag_display.setdefault(key, f"#{raw_t}")

    # Also inspect YouTube India Comedy (category 23) trending chart
    chart_tags: list[str] = []
    try:
        pop = youtube.videos().list(
            part="snippet,statistics",
            chart="mostPopular",
            regionCode="IN",
            videoCategoryId="23",
            maxResults=15,
        ).execute()
        for v in pop.get("items", []):
            sn = v.get("snippet", {})
            ch_id = str(sn.get("channelId") or v.get("id") or "")
            blob = f"{sn.get('title', '')} {sn.get('description', '')}"
            for raw_t in re.findall(r"#([A-Za-z0-9_]{2,28})", blob):
                key = raw_t.lower()
                tag_channels.setdefault(key, set()).add(f"chart_{ch_id}")
                tag_scores[key] = tag_scores.get(key, 0.0) + 2.5
                tag_display.setdefault(key, f"#{raw_t}")
                if _is_acceptable_trending_hashtag(raw_t, channel_count=2):
                    chart_tags.append(f"#{raw_t}")
    except Exception:
        pass

    ranked: list[tuple[float, str]] = []
    for key, score in tag_scores.items():
        ch_count = len(tag_channels.get(key, set()))
        disp = tag_display[key]
        if not _is_acceptable_trending_hashtag(disp, channel_count=ch_count):
            continue
        ranked.append((score + ch_count * 3.0, disp))
    ranked.sort(key=lambda item: item[0], reverse=True)

    ordered_5h: list[str] = []
    seen_keys: set[str] = set()
    for _sc, tag in ranked:
        k = tag.lower()
        if k not in seen_keys:
            seen_keys.add(k)
            ordered_5h.append(tag)

    return ordered_5h[:18], list(dict.fromkeys(chart_tags))[:10], sample_videos[:10]


def fetch_live_trending_hashtags(
    youtube=None,
    hours: int = 5,
    force_refresh: bool = False,
    cache_path: Path = DEFAULT_CACHE_PATH,
) -> dict:
    """Return live 5-hour trending hashtags, autocomplete keywords, and Google Trends IN snapshot."""
    now = _now_utc()
    if not force_refresh and cache_path.exists():
        try:
            cached = json.loads(cache_path.read_text(encoding="utf-8"))
            fetched_raw = str(cached.get("fetched_at_utc") or "")
            if fetched_raw:
                fetched_dt = datetime.fromisoformat(fetched_raw.replace("Z", "+00:00"))
                age = (now - fetched_dt).total_seconds()
                if age <= CACHE_TTL_SECONDS and cached.get("trending_hashtags_5h"):
                    return cached
        except Exception:
            pass

    yt = youtube or _try_get_readonly_youtube_service()
    hashtags_5h: list[str] = []
    chart_hashtags: list[str] = []
    sample_videos: list[dict] = []
    if yt is not None:
        hashtags_5h, chart_hashtags, sample_videos = _fetch_youtube_5h_trending(yt, hours=hours)

    google_trends: list[dict] = []
    try:
        google_trends = _fetch_google_trends_india()
    except Exception:
        pass

    autocomplete: list[str] = []
    try:
        autocomplete = _fetch_youtube_autocomplete([
            "office comedy shorts",
            "hindi comedy shorts",
            "boss employee comedy",
            "hindi 3d cartoon comedy",
        ])
    except Exception:
        pass

    # Merge live 5-hour YouTube tags + chart tags + proven India Shorts discovery pool
    merged_hashtags: list[str] = []
    seen: set[str] = set()
    for tag in [*hashtags_5h, *chart_hashtags, *EVERGREEN_SHORTS_HASHTAGS]:
        k = tag.lower()
        if k not in seen:
            seen.add(k)
            merged_hashtags.append(tag)

    result = {
        "fetched_at_utc": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "fetched_at_ist": now.astimezone(IST).strftime("%Y-%m-%d %H:%M IST"),
        "window_hours": hours,
        "live_source_used": bool(hashtags_5h or google_trends or autocomplete),
        "trending_hashtags_5h": merged_hashtags[:20],
        "youtube_5h_raw": hashtags_5h[:15],
        "youtube_chart_comedy": chart_hashtags[:10],
        "google_trends_in": google_trends[:12],
        "youtube_autocomplete": autocomplete[:12],
        "sample_5h_videos": sample_videos[:8],
    }

    if result["live_source_used"]:
        try:
            cache_path.parent.mkdir(parents=True, exist_ok=True)
            cache_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception:
            pass
    return result


def _count_phrase_hits(text: str, phrases: tuple[str, ...]) -> int:
    hits = 0
    low = (text or "").lower()
    for ph in phrases:
        p = ph.lower()
        if p.isascii() and p.replace("-", "").replace(" ", "").isalnum():
            if re.search(rf"\b{re.escape(p)}\b", low):
                hits += 1
        elif p in low:
            hits += 1
    return hits


def classify_episode_topic(
    title: str = "",
    yt_title: str = "",
    slug: str = "",
    shots: list[dict] | None = None,
    notice_board: str = "",
    laptop_chat: dict | None = None,
    topic_hint: str | None = None,
) -> dict:
    """Classify the exact primary/secondary office comedy topic using title-heavy weighting."""
    title_blob = " ".join([title, yt_title, slug.replace("_", " "), topic_hint or ""]).lower()
    prop_parts = [notice_board]
    if isinstance(laptop_chat, dict):
        prop_parts.append(str(laptop_chat.get("header", "")))
        for msg in laptop_chat.get("messages", []) or []:
            if isinstance(msg, dict):
                prop_parts.append(str(msg.get("text", "")))
    prop_blob = " ".join(prop_parts).lower()
    shot_blob = " ".join(
        f"{s.get('text', '')} {s.get('stamp', '')} {s.get('black_card', '')}"
        for s in (shots or [])
    ).lower()

    scored: list[tuple[int, dict]] = []
    for rule in _SEO_TOPIC_RULES:
        t_hits = _count_phrase_hits(title_blob, rule["title_keywords"])
        p_hits = _count_phrase_hits(prop_blob, rule["body_keywords"])
        s_hits = _count_phrase_hits(shot_blob, rule["body_keywords"])

        # Guard: casual mention of "chai" or "samosa" in a single line should never override main plot
        if rule["id"] == "chai_samosa_canteen" and t_hits == 0 and (p_hits + s_hits) < 3:
            continue

        score = t_hits * 12 + p_hits * 4 + s_hits * 2
        if score > 0:
            scored.append((score, rule))

    scored.sort(key=lambda item: item[0], reverse=True)
    if scored:
        primary = scored[0][1]
        secondary = scored[1][1] if len(scored) > 1 and scored[1][0] >= 6 else None
        return {"primary": primary, "secondary": secondary}

    # Default clean Indian office comedy bucket
    return {
        "primary": {
            "id": "office_drama_general",
            "tags": [
                "Indian Office Comedy",
                "Boss vs Employee Hindi",
                "Desi Corporate Memes",
                "Office Drama Shorts",
                "Funny Hindi 3D Animation",
            ],
            "hashtags": ["#OfficeComedy", "#CorporateLife", "#DesiComedy"],
            "cta": "Aap kiske side: MALIK ya BUNTY? Comment karo 😂",
            "search_phrases": ["indian office comedy shorts", "boss vs employee funny hindi", "3d cartoon office drama"],
        },
        "secondary": None,
    }


def _normalize_match_key(text: str) -> str:
    cleaned = re.sub(r"#\w+", "", (text or "").lower())
    cleaned = re.sub(r"\|\s*malik ji pro\.{0,3}(?:\s*max)?", "", cleaned)
    return re.sub(r"[^a-z0-9\u0900-\u097f]+", " ", cleaned).strip()


def find_matching_episode_for_title(video_title: str) -> dict | None:
    """Match an existing YouTube video title back to its original script in the local catalog."""
    target_key = _normalize_match_key(video_title)
    if not target_key:
        return None
    target_tokens = {w for w in target_key.split() if len(w) >= 3}

    candidates: list[dict] = []
    ep_json = ROOT / "godot_3d" / "assets" / "episode.json"
    if ep_json.exists():
        try:
            candidates.append(json.loads(ep_json.read_text(encoding="utf-8")))
        except Exception:
            pass

    try:
        from scripts.cinematic_episodes import ALL_CINEMATIC_EPISODES
        candidates.extend(ALL_CINEMATIC_EPISODES)
    except Exception:
        pass

    try:
        from scripts.episode_3d_generator import BRAINROT_ARCS
        for arc in BRAINROT_ARCS:
            shots = []
            for key, sp in (
                ("hook", "narrator"),
                ("malik_rule", "malik"),
                ("bunty_reply", "bunty"),
                ("shruti_burn", "shruti"),
                ("monty_line", "monty"),
                ("malik_double", "malik"),
                ("chacha_twist", "chacha"),
            ):
                val = arc.get(key)
                if isinstance(val, (tuple, list)) and val:
                    shots.append({
                        "speaker": sp,
                        "text": str(val[0]),
                        "stamp": str(val[2]) if len(val) > 2 else "",
                    })
            candidates.append({
                "slug": arc.get("slug", ""),
                "title": arc.get("title", ""),
                "youtube_title": arc.get("youtube_title", ""),
                "shots": shots,
            })
    except Exception:
        pass

    best_match = None
    best_score = 0.0
    for ep in candidates:
        cand_yt = _normalize_match_key(str(ep.get("youtube_title", "")))
        cand_t = _normalize_match_key(str(ep.get("title", "")))
        if cand_yt and (cand_yt == target_key or cand_yt in target_key or target_key in cand_yt):
            return ep
        cand_tokens = {w for w in f"{cand_yt} {cand_t}".split() if len(w) >= 3}
        if not cand_tokens or not target_tokens:
            continue
        overlap = len(cand_tokens & target_tokens)
        ratio = overlap / max(1, min(len(cand_tokens), len(target_tokens)))
        if overlap >= 4 and ratio >= 0.55 and ratio > best_score:
            best_score = ratio
            best_match = ep
    return best_match


def _summarize_episode_story(
    clean_title: str,
    shots: list[dict] | None = None,
    laptop_chat: dict | None = None,
    notice_board: str = "",
) -> tuple[str, list[str], list[str]]:
    """Distill the video's actual script into natural SEO story sentences and cast names."""
    shots = shots or []
    cast_names: list[str] = []
    seen_cast: set[str] = set()
    for s in shots:
        sp = str(s.get("speaker", "")).strip().lower()
        if not sp or sp == "narrator" or sp in seen_cast:
            continue
        seen_cast.add(sp)
        label = _CAST_MAP.get(sp) or str(s.get("speaker_name") or sp).strip().title()
        cast_names.append(label)

    if not cast_names:
        cast_names = ["Malik Ji (Boss)", "Bunty", "Goli", "Shruti", "Kajal (PA)", "Monty (HR)", "Chacha Ji"]

    lines: list[str] = []
    for s in shots:
        txt = " ".join(str(s.get("text", "")).split()).strip()
        if txt:
            lines.append(txt)

    if lines:
        opening = lines[0]
        mid_beats: list[tuple[str, str]] = []
        # Pick up to 2 high-impact non-outro lines from distinct speakers where possible
        for s in shots[1:-1]:
            txt = " ".join(str(s.get("text", "")).split()).strip()
            if not txt:
                continue
            sp = str(s.get("speaker", "")).lower()
            sp_label = _CAST_MAP.get(sp, sp.title()) if sp != "narrator" else ""
            if s.get("stamp") or s.get("black_card") or sp in ("malik", "bunty", "shruti", "monty", "chacha", "kajal"):
                prefix = f"{sp_label}: " if sp_label and sp_label.lower() not in txt.lower() else ""
                mid_beats.append((sp, f"{prefix}{txt}"))
        if not mid_beats and len(lines) >= 3:
            mid_beats = [("", l) for l in lines[1:3]]

        selected_beats: list[str] = []
        if mid_beats:
            first_sp, first_line = mid_beats[0]
            selected_beats.append(first_line)
            second_line = next((line for sp, line in reversed(mid_beats[1:]) if sp != first_sp), None)
            if not second_line and len(mid_beats) >= 2:
                second_line = mid_beats[-1][1]
            if second_line and second_line != first_line:
                selected_beats.append(second_line)

        parts = [opening, *selected_beats[:1]]

        recap_parts: list[str] = []
        total_len = 0
        for part in parts:
            p = part.strip()
            if not p:
                continue
            added = len(p) + (1 if recap_parts else 0)
            if total_len + added > 260 and recap_parts:
                break
            recap_parts.append(p)
            total_len += added
        recap = " ".join(recap_parts).strip()
        if len(recap) > 270:
            recap = recap[:265].rsplit(" ", 1)[0].rstrip(" ,;:-") + "..."
        return recap, cast_names, lines

    # Title-only fallback (no local script matched)
    recap = (
        f"{clean_title}! Dekhiye Malik Ji Pvt. Ltd. ke is naye 3D Hindi office comedy episode mein "
        "jab boss ke ajeeb rules aur staff ka jugaad aamne-saamne aata hai toh kya bawaal hota hai."
    )
    return recap, cast_names, []


def _try_ai_seo_summary(
    clean_title: str,
    story_lines: list[str],
    topic_label: str,
    trending_hashtags: list[str],
) -> str | None:
    """Optionally polish a 2-sentence YouTube SEO summary using Gemini/Groq/OpenAI if configured."""
    if not story_lines:
        return None
    gemini_key = os.environ.get("GEMINI_API_KEY", "").strip()
    groq_key = os.environ.get("GROQ_API_KEY", "").strip()
    openai_key = os.environ.get("OPENAI_API_KEY", "").strip()
    if not (gemini_key or groq_key or openai_key):
        return None

    prompt = (
        "You are a YouTube Shorts SEO Specialist & Rank Builder for Indian Hindi/Hinglish comedy.\n"
        f"Video Title: {clean_title}\n"
        f"Topic Category: {topic_label}\n"
        f"Trending 5h Hashtags: {' '.join(trending_hashtags[:6])}\n"
        "Script lines:\n- " + "\n- ".join(story_lines[:10]) + "\n\n"
        "Write a crisp, high-CTR, curiosity-driven 3-line Hinglish story hook summary "
        "strictly about THIS video's exact plot and characters (Malik Ji, Bunty, Shruti, Kajal, Monty HR, Chacha Ji). "
        "End with a suspenseful punchy hook line like 'aur aakhir mein jo twist aaya woh dekh kar aap has padoge 😳' "
        "matching the exact story. Include natural Indian YouTube search phrases (office comedy, toxic boss, office politics). "
        "Do NOT copy 'Lala' brand names, hashtags, or boilerplate 'Subscribe' lines — return ONLY plain text (max 340 chars)."
    )
    try:
        txt = ""
        if gemini_key:
            from scripts.natural_voice import generate_gemini_text

            try:
                txt = generate_gemini_text(
                    gemini_key,
                    prompt,
                    temperature=0.6,
                    max_output_tokens=220,
                    timeout=12,
                    explicit_model=os.environ.get("GEMINI_MODEL", "").strip(),
                    max_models=5,
                    log_prefix="[SEO]",
                    quiet=True,
                ).strip()
            except Exception:
                txt = ""
        if not txt and (groq_key or openai_key):
            is_groq = bool(groq_key)
            key = groq_key if is_groq else openai_key
            url = "https://api.groq.com/openai/v1/chat/completions" if is_groq else "https://api.openai.com/v1/chat/completions"
            model = os.environ.get("GROQ_MODEL" if is_groq else "OPENAI_MODEL", "llama-3.3-70b-versatile" if is_groq else "gpt-4o-mini")
            body = json.dumps({
                "model": model,
                "messages": [{"role": "user", "content": prompt}],
                "temperature": 0.6,
                "max_tokens": 180,
            }).encode("utf-8")
            req = urllib.request.Request(
                url,
                data=body,
                headers={"Content-Type": "application/json", "Authorization": f"Bearer {key}"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=12) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            txt = str(data["choices"][0]["message"]["content"]).strip()
        txt = re.sub(r"#\w+", "", txt).strip()
        return txt[:380] if len(txt) >= 50 else None
    except Exception:
        return None


def get_instagram_profile_url() -> str:
    """Resolve the Instagram profile URL from env, cached Graph profile, or channel default."""
    explicit = os.environ.get("IG_PROFILE_URL", "").strip()
    if explicit:
        return explicit
    handle = os.environ.get("IG_USERNAME", "").strip().lstrip("@")
    if handle:
        return f"https://www.instagram.com/{handle}/"
    prof_cache = ROOT / ".cache" / "ig_profile.json"
    if prof_cache.exists():
        try:
            data = json.loads(prof_cache.read_text(encoding="utf-8"))
            url = str(data.get("profile_url", "")).strip()
            if url:
                return url
            uname = str(data.get("username", "")).strip().lstrip("@")
            if uname:
                return f"https://www.instagram.com/{uname}/"
        except Exception:
            pass
    return "https://www.instagram.com/malikjipromax/"


IG_FOLLOW_LINE = "Roz naya episode, follow karo 🔔"
IG_NICHE_DEFAULT_HASHTAGS: tuple[str, ...] = (
    "#OfficeComedy",
    "#CorporateLife",
    "#SalaryDay",
    "#AppraisalSeason",
    "#DesiComedy",
)
_IG_DROPPED_HASHTAGS = {
    "#reelsindia",
    "#hindireels",
    "#shorts",
    "#youtubeshorts",
    "#ytshorts",
    "#shortsfeed",
    "#trendingreels",
    "#viralreel",
}


def build_instagram_hashtags(topic_id: str = "", extra_hashtags: list[str] | None = None) -> list[str]:
    """Select 3 to 5 niche Instagram Reels hashtags (dropping #ReelsIndia and #HindiReels)."""
    tid = (topic_id or "").lower()
    if "wfh" in tid:
        base = ["#OfficeComedy", "#CorporateLife", "#WorkFromHome", "#SalaryDay", "#DesiComedy"]
    elif "monday" in tid or "6pm" in tid:
        base = ["#OfficeComedy", "#CorporateLife", "#MondayBlues", "#SalaryDay", "#DesiComedy"]
    else:
        base = list(IG_NICHE_DEFAULT_HASHTAGS)

    clean: list[str] = []
    seen: set[str] = set()
    for h in [*base, *(extra_hashtags or [])]:
        ht = str(h).strip()
        if not ht.startswith("#"):
            ht = f"#{ht}"
        low = ht.lower()
        if len(ht) < 3 or low in seen or low in _IG_DROPPED_HASHTAGS:
            continue
        seen.add(low)
        clean.append(ht)
        if len(clean) >= 5:
            break
    return clean[:5]


def build_instagram_caption(
    hook_line: str,
    question_line: str | None = None,
    topic_id: str = "",
    hashtags: list[str] | None = None,
) -> str:
    """Format IG Reel caption: Line 1 hook, Line 2 either/or question, Line 3 follow line, then 3-5 niche hashtags."""
    clean_hook = re.sub(r"#\w+", "", str(hook_line or "")).strip(" |-")
    clean_hook = re.sub(r"\s*\|\s*Malik Ji Pro\.{0,3}(?:\s*Max)?\s*$", "", clean_hook, flags=re.IGNORECASE).strip()
    if not clean_hook:
        clean_hook = "1 tarikh ko salary ki jagah ye SMS aaya 😭"

    q_line = " ".join(str(question_line or "").split()).strip()
    if not q_line:
        q_line = "Hike mila: 5% ya EXPOSURE? Comment karo 💸"

    tags = build_instagram_hashtags(topic_id=topic_id, extra_hashtags=hashtags)
    return (
        f"{clean_hook}\n"
        f"{q_line}\n"
        f"{IG_FOLLOW_LINE}\n\n"
        f"{' '.join(tags)}"
    )[:2200]


def _build_ranked_hashtags(
    topic_info: dict,
    live_trends: dict,
    max_hashtags: int = 5,
) -> list[str]:
    """Select 3 to 5 focused discovery hashtags for YouTube Shorts descriptions."""
    primary = topic_info["primary"]
    primary_topic_tag = primary["hashtags"][0] if primary.get("hashtags") else "#OfficeComedy"
    candidate_pool: list[str] = [
        "#Shorts",
        primary_topic_tag,
        "#OfficeComedy",
        "#CorporateLife",
        "#DesiComedy",
        *(primary.get("hashtags") or [])[1:],
        "#SalaryDay",
        "#AppraisalSeason",
        "#HindiComedy",
    ]

    final_tags: list[str] = []
    seen: set[str] = set()
    limit = max(3, min(5, max_hashtags))
    for raw_tag in candidate_pool:
        clean = str(raw_tag).strip()
        if not clean.startswith("#"):
            clean = f"#{clean}"
        key = clean.lower()
        if key in seen or len(clean) < 3:
            continue
        if not _is_acceptable_trending_hashtag(clean, channel_count=2):
            continue
        seen.add(key)
        final_tags.append(clean)
        if len(final_tags) >= limit:
            break
    return final_tags[:5]


def format_shorts_title_with_hashtags(
    raw_title: str,
    ep_title: str = "",
    primary_hashtag: str = "#officecomedy",
    is_short: bool = True,
    preserve_hook: bool = False,
    location: str = "office",
) -> str:
    """Format Shorts title with punchy hook + multiple clickable lowercase hashtags up to 100 chars."""
    raw_str = " ".join(str(raw_title or "").split()).strip()
    core = re.sub(r"#\w+", "", raw_str).strip(" |-:")
    core = re.sub(r"\s*\|\s*Malik Ji Pro\.{0,3}(?:\s*Max)?\s*$", "", core, flags=re.IGNORECASE).strip(" |-:")
    if not core:
        core = str(ep_title or "").strip() or "Malik Ji Office Comedy"

    if not preserve_hook and location == "meeting_room" and "meeting" not in core.lower() and len(core) <= 44:
        core = f"{core} (Meeting Room)"

    if not is_short:
        return core[:100].strip()

    if not preserve_hook and len(core) > 62:
        trimmed = core[:60].rsplit(" ", 1)[0].rstrip(" ,;:-|")
        core = (trimmed or core[:59].rstrip(" ,;:-|")) + "..."

    topic_clean = re.sub(r"[^a-z0-9]", "", (primary_hashtag or "corporatelife").lstrip("#").lower())
    topic_ht = f"#{topic_clean}" if len(topic_clean) >= 3 else "#corporatelife"
    if topic_ht in ("#shorts", "#youtubeshorts", "#ytshorts", "#viralshorts", "#funny"):
        topic_ht = "#corporatelife"

    candidates = [topic_ht, "#shorts", "#youtubeshorts", "#ytshorts", "#viralshorts", "#funny", "#officecomedy"]
    title_tags: list[str] = []
    seen: set[str] = set()
    cur_len = len(core)
    for ht in candidates:
        if ht in seen:
            continue
        if cur_len + 1 + len(ht) > 100:
            continue
        seen.add(ht)
        title_tags.append(ht)
        cur_len += 1 + len(ht)

    if "#shorts" not in seen:
        while title_tags and cur_len + len(" #shorts") > 100:
            removed = title_tags.pop()
            cur_len -= 1 + len(removed)
        if cur_len + len(" #shorts") <= 100:
            title_tags.append("#shorts")
            seen.add("#shorts")

    if title_tags:
        return f"{core} {' '.join(title_tags)}"[:100].strip()
    return f"{core[:92].strip()} #shorts"[:100].strip()


def _build_ranked_youtube_tags(
    clean_title: str,
    topic_info: dict,
    cast_names: list[str],
    live_trends: dict,
    max_chars: int = 460,
) -> list[str]:
    """Build YouTube tag list up to ~460 chars prioritizing high-search-volume Indian queries."""
    primary = topic_info["primary"]
    secondary = topic_info.get("secondary")

    title_words = [
        w for w in re.findall(r"[A-Za-z0-9\u0900-\u097f]+", clean_title)
        if len(w) >= 3 and w.lower() not in {"shorts", "malik", "pro", "max"}
    ]
    short_title_tag = " ".join(title_words[:5]) if len(title_words) >= 3 else ""

    live_5h_words = [
        t.lstrip("#")
        for t in (live_trends.get("youtube_5h_raw") or [])
        if len(t) >= 4
    ]
    autocomplete = list(live_trends.get("youtube_autocomplete") or [])

    candidates: list[str] = [
        *(primary.get("tags") or [])[:4],
        *(primary.get("search_phrases") or [])[:2],
        short_title_tag,
        "office politics story",
        "toxic boss story hindi",
        "haan ji culture office",
        "corporate life comedy",
        *live_5h_words[:3],
        *autocomplete[:3],
        *(secondary.get("tags")[:2] if secondary else []),
        "hindi comedy shorts",
        "office comedy hindi",
        "boss vs employee comedy",
        "3d cartoon comedy hindi",
        "Malik Ji Pro Max",
        *[c.split(" (")[0] for c in cast_names[:7]],
        "Shorts",
    ]

    clean_list: list[str] = []
    seen: set[str] = set()
    total_chars = 0
    for raw in candidates:
        t = " ".join(str(raw or "").split()).strip()
        k = t.lower()
        if not t or len(t) < 2 or k in seen:
            continue
        added = len(t) + (1 if clean_list else 0)
        if total_chars + added > max_chars:
            break
        seen.add(k)
        clean_list.append(t)
        total_chars += added
    return clean_list


def build_video_seo_package(
    title: str,
    ep_title: str = "",
    slug: str = "",
    shots: list[dict] | None = None,
    notice_board: str = "",
    laptop_chat: dict | None = None,
    topic_hint: str | None = None,
    duration_sec: float = 45.0,
    youtube=None,
    live_trends: dict | None = None,
    preserve_title: bool = False,
) -> dict:
    """Build complete YouTube Rank Builder SEO metadata tailored to this exact video."""
    trends = live_trends or fetch_live_trending_hashtags(youtube=youtube)
    clean_title = re.sub(r"#\w+", "", str(title or ep_title)).strip(" |-:")
    clean_title = re.sub(r"\s*\|\s*Malik Ji Pro\.{0,3}(?:\s*Max)?\s*$", "", clean_title, flags=re.IGNORECASE).strip()
    if not clean_title:
        clean_title = ep_title.strip() or "Malik Ji Office Comedy"

    # Match existing script when called on a title-only video (e.g. boost_existing_videos)
    if not shots:
        matched_ep = find_matching_episode_for_title(clean_title)
        if matched_ep:
            shots = matched_ep.get("shots") or []
            slug = slug or str(matched_ep.get("slug", ""))
            notice_board = notice_board or str(matched_ep.get("notice_board", ""))
            laptop_chat = laptop_chat or matched_ep.get("laptop_chat")
            ep_title = ep_title or str(matched_ep.get("title", ""))

    topic_info = classify_episode_topic(
        title=ep_title or clean_title,
        yt_title=clean_title,
        slug=slug,
        shots=shots,
        notice_board=notice_board,
        laptop_chat=laptop_chat,
        topic_hint=topic_hint,
    )
    primary = topic_info["primary"]

    story_summary, cast_names, story_lines = _summarize_episode_story(
        clean_title=clean_title,
        shots=shots,
        laptop_chat=laptop_chat,
        notice_board=notice_board,
    )
    ai_summary = _try_ai_seo_summary(
        clean_title=clean_title,
        story_lines=story_lines,
        topic_label=primary["id"],
        trending_hashtags=trends.get("trending_hashtags_5h") or [],
    )
    final_story = ai_summary or story_summary

    hashtags = _build_ranked_hashtags(topic_info, trends, max_hashtags=5)
    yt_tags = _build_ranked_youtube_tags(clean_title, topic_info, cast_names, trends)

    is_short = duration_sec <= 180.0
    primary_topic_ht = (primary.get("hashtags") or ["#corporatelife"])[0]
    if preserve_title:
        raw_preserved = re.sub(r"\s*\|\s*Malik Ji Pro\.{3}\s*", " ", str(title or clean_title)).strip()
        existing_hash_count = len(re.findall(r"#\w+", raw_preserved))
        if existing_hash_count >= 2:
            opt_title = raw_preserved[:100].strip()
        else:
            opt_title = format_shorts_title_with_hashtags(
                raw_preserved,
                ep_title=ep_title,
                primary_hashtag=primary_topic_ht,
                is_short=is_short,
                preserve_hook=True,
            )
    else:
        opt_title = format_shorts_title_with_hashtags(
            clean_title,
            ep_title=ep_title,
            primary_hashtag=primary_topic_ht,
            is_short=is_short,
            preserve_hook=False,
        )

    shot_cta = ""
    if shots:
        last_txt = " ".join(str(shots[-1].get("text", "")).split()).strip()
        if "comment karo" in last_txt.lower() and "?" in last_txt:
            shot_cta = last_txt

    cta_line = shot_cta or primary.get("cta") or "Aap kiske side: MALIK ya BUNTY? Comment karo 😂"
    has_trailing_emoji = any(ord(ch) > 0x2600 for ch in clean_title[-3:])
    heading_title = clean_title if has_trailing_emoji else f"{clean_title} 😂"
    ig_url = get_instagram_profile_url()

    # Keep YouTube description concise: 2 to 3 lines about the video, Instagram link, and 3 to 5 hashtags.
    story_sents = [s.strip() for s in re.split(r"(?<=[.!?।])\s+", final_story.strip()) if s.strip()]
    if len(story_sents) >= 2:
        video_lines = [story_sents[0], " ".join(story_sents[1:]), cta_line]
    else:
        video_lines = [final_story.strip(), cta_line]

    description = (
        "\n".join(video_lines[:3])
        + f"\n\nInstagram: {ig_url}\n\n"
        + f"{' '.join(hashtags)}"
    ).strip()[:4800]

    ig_hashtags = build_instagram_hashtags(topic_id=primary["id"])
    instagram_caption = build_instagram_caption(
        hook_line=heading_title,
        question_line=cta_line,
        topic_id=primary["id"],
        hashtags=ig_hashtags,
    )

    return {
        "youtube_title": opt_title,
        "youtube_description": description,
        "youtube_tags": yt_tags,
        "youtube_hashtags": hashtags,
        "instagram_caption": instagram_caption,
        "topic_id": primary["id"],
        "cta_comment": cta_line,
        "trending_fetched_at_ist": trends.get("fetched_at_ist", ""),
        "trending_5h_tags": trends.get("youtube_5h_raw", []),
    }
