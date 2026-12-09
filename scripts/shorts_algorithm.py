"""YouTube Shorts & Instagram Reels algorithm optimization and readiness scoring.

Optimizes pacing, first-2-second hook signals, loopability, CTR title framing,
focused metadata, pinned engagement comments, and peak IST scheduling windows.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path

IST = timezone(timedelta(hours=5, minutes=30))
PEAK_IST_SLOTS: tuple[tuple[int, int], ...] = (
    (8, 15),   # Morning commute / before work
    (13, 10),  # Lunch break scroll
    (19, 30),  # Evening prime time
)

_HOOK_TRIGGER_WORDS = (
    "pov",
    "wait",
    "shocking",
    "emergency",
    "breaking",
    "secret",
    "ruko",
    "kya",
    "kyun",
    "kaise",
    "caught",
    "fired",
    "salary",
    "meeting",
    "twist",
    "viral",
    "scam",
    "expose",
    "bawal",
    "!",
    "?",
)

_COMMENT_CTA_WORDS = (
    "comment",
    "batao",
    "likho",
    "vote",
    "tag",
    "team",
    "part 2",
    "kiska",
    "kaun",
)


def _find_ffmpeg_optional() -> str | None:
    env_path = os.environ.get("FFMPEG_PATH")
    if env_path and Path(env_path).exists():
        return env_path
    found = shutil.which("ffmpeg")
    if found:
        return found
    winget_dir = Path.home() / "AppData/Local/Microsoft/WinGet/Packages"
    for base in [Path("C:/ffmpeg"), winget_dir, Path.home() / "Downloads"]:
        if not base.exists():
            continue
        for exe in base.rglob("ffmpeg.exe"):
            return str(exe)
    return None


def trim_audio_dead_air(mp3_path: Path, ffmpeg_exe: str | None = None, speaker_id: str = "") -> bool:
    """Apply studio vocal warmth and gently trim leading/trailing dead air without robotic clipping."""
    from scripts.natural_voice import polish_voice_audio

    return polish_voice_audio(mp3_path, speaker_id=speaker_id, ffmpeg_exe=ffmpeg_exe)


def build_pinned_comment(episode: dict) -> str:
    """Create a high-velocity comment-bait poll tailored to the episode's cast & setting."""
    shots = episode.get("shots", [])
    speakers: list[str] = []
    seen: set[str] = set()
    for s in shots:
        sp = str(s.get("speaker", "")).strip().lower()
        name = str(s.get("speaker_name", sp.upper())).strip()
        if sp and sp != "narrator" and sp not in seen:
            seen.add(sp)
            speakers.append(name)

    location = str(episode.get("location", "office")).lower()
    if any(str(s.get("location", "")).lower() == "meeting_room" for s in shots):
        location = "meeting_room"

    def _fmt_sp(raw: str) -> str:
        return str(raw).strip().title().replace("(Hr)", "(HR)").replace("(Pa)", "(PA)")

    if len(speakers) >= 2:
        a, b = _fmt_sp(speakers[0]), _fmt_sp(speakers[1])
        if location == "meeting_room":
            return (
                f"Meeting Room Poll: Team {a} 🔥 vs Team {b} ❤️ — "
                "is meeting mein sabse zyada sahi kaun tha? Vote in comments! 👇"
            )
        return (
            f"Aap kiske side ho? Team {a} 🔥 vs Team {b} ❤️ — "
            "comment mein apna vote likho! Part 2 chahiye toh 'PART 2' likho 👇"
        )
    if len(speakers) == 1:
        a = _fmt_sp(speakers[0])
        return f"{a} ne sahi kiya ya galat? 😂 Comment mein 1-10 rate karo! 👇"
    return "Aapke office mein bhi aisa drama hota hai kya? 😂 Apne office bestie ko tag karo! 👇"


def build_boost_metadata_for_title(
    title: str,
    duration_sec: float = 45.0,
    youtube=None,
    live_trends: dict | None = None,
    preserve_title: bool = True,
) -> dict:
    """Build video-specific SEO title, description, tags, and comment poll for any uploaded Short."""
    from scripts.trending_seo import build_video_seo_package, find_matching_episode_for_title

    pkg = build_video_seo_package(
        title=title,
        duration_sec=duration_sec,
        youtube=youtube,
        live_trends=live_trends,
        preserve_title=preserve_title,
    )
    matched_ep = find_matching_episode_for_title(title)
    pinned = build_pinned_comment(matched_ep) if matched_ep and matched_ep.get("shots") else pkg["cta_comment"]
    return {
        "title": pkg["youtube_title"],
        "description": pkg["youtube_description"],
        "tags": pkg["youtube_tags"],
        "hashtags": pkg["youtube_hashtags"],
        "pinned_comment": pinned,
        "topic_id": pkg["topic_id"],
        "trending_5h_tags": pkg["trending_5h_tags"],
    }


def optimize_youtube_title(
    raw_title: str,
    ep_title: str,
    location: str = "office",
    total_duration_sec: float = 35.0,
) -> str:
    """Keep mobile Shorts title hook punchy (<62 chars core) and properly tagged."""
    cleaned = " ".join(str(raw_title or "").split()).strip()
    is_short = total_duration_sec <= 180.0
    core = re.sub(r"#shorts\b", "", cleaned, flags=re.IGNORECASE).strip(" |-:")
    if not core:
        core = ep_title.strip() or "Malik Ji Office Drama"

    if location == "meeting_room" and "meeting" not in core.lower():
        if len(core) <= 44:
            core = f"{core} (Meeting Room)"

    # Mobile Shorts player truncates long titles around ~55-65 chars; drop trailing brand suffix if core hook is long.
    if len(core) > 48:
        without_suffix = re.sub(r"\s*\|\s*Malik Ji Pro(?:\s*Max)?\s*$", "", core, flags=re.IGNORECASE).strip()
        if without_suffix:
            core = without_suffix
    if len(core) > 74:
        trimmed = core[:72].rsplit(" ", 1)[0].rstrip(" ,;:-|")
        core = (trimmed or core[:71].rstrip(" ,;:-|")) + "..."

    if is_short:
        return f"{core} #Shorts"[:100].strip()
    return core[:100].strip()


def score_episode_for_algorithm(episode: dict) -> dict:
    """Score a Short (0-100) across YouTube Shorts & Reels ranking signals."""
    shots = episode.get("shots", [])
    yt_title = str(episode.get("youtube_title", ""))
    desc = str(episode.get("youtube_description", ""))
    tags = episode.get("youtube_tags", [])
    pinned_comment = str(episode.get("pinned_comment", ""))

    if not shots:
        return {
            "total_score": 0,
            "grade": "F",
            "estimated_duration_sec": 0.0,
            "breakdown": {},
            "tips": ["No shots found in episode."],
        }

    # 1. Hook Strength (0-25): first 2s visual/audio pattern interrupt
    first = shots[0]
    first_text = str(first.get("text", "")).lower()
    hook_score = 8
    if first.get("flash"):
        hook_score += 5
    if first.get("sfx"):
        hook_score += 4
    if first.get("stamp") or first.get("black_card"):
        hook_score += 3
    if any(tok in first_text for tok in _HOOK_TRIGGER_WORDS):
        hook_score += 5
    hook_score = min(25, hook_score)

    # 2. Retention & Pacing (0-25): 16-58s Shorts sweet spot, 60-180s extended Shorts, >180s full episode
    durations = [float(s.get("duration", 3.0)) for s in shots]
    total_dur = round(sum(durations), 2)
    avg_dur = total_dur / max(1, len(durations))
    pacing_score = 10
    if 16.0 <= total_dur <= 58.0:
        pacing_score += 8
    elif 58.0 < total_dur <= 180.0:
        pacing_score += 7
    else:
        pacing_score += 6
    if avg_dur <= 3.6:
        pacing_score += 5
    elif avg_dur <= 4.6:
        pacing_score += 3
    if len(shots) >= 6:
        pacing_score += 2
    pacing_score = min(25, pacing_score)

    # 3. Loop & Cliffhanger (0-15)
    last_text = str(shots[-1].get("text", "")).lower()
    last_stamp = str(shots[-1].get("stamp", "")).lower()
    loop_score = 4
    if any(w in last_text or w in last_stamp for w in ("part 2", "?", "comment", "subscribe", "kya hoga", "wait", "kal")):
        loop_score += 6
    if shots[-1].get("sfx") or shots[-1].get("stamp"):
        loop_score += 3
    if len(shots[-1].get("text", "").split()) <= 16:
        loop_score += 2
    loop_score = min(15, loop_score)

    # 4. Engagement Triggers (0-20)
    eng_score = 5
    if any(w in desc.lower() for w in _COMMENT_CTA_WORDS):
        eng_score += 5
    if pinned_comment:
        eng_score += 6
    distinct_speakers = {str(s.get("speaker", "")) for s in shots if s.get("speaker") != "narrator"}
    if len(distinct_speakers) >= 3:
        eng_score += 4
    elif len(distinct_speakers) >= 2:
        eng_score += 2
    eng_score = min(20, eng_score)

    # 5. Discovery & Metadata SEO (0-15)
    seo_score = 4
    if "#shorts" in yt_title.lower() and len(yt_title) <= 85:
        seo_score += 4
    if 5 <= len(tags) <= 25:
        seo_score += 4
    hashtag_count = len(re.findall(r"#\w+", desc))
    if 3 <= hashtag_count <= 14 and len(desc) >= 200:
        seo_score += 3
    elif 3 <= hashtag_count <= 14:
        seo_score += 2
    seo_score = min(15, seo_score)

    total = hook_score + pacing_score + loop_score + eng_score + seo_score
    if total >= 90:
        grade = "S (Viral Ready)"
    elif total >= 80:
        grade = "A (Strong Boost)"
    elif total >= 65:
        grade = "B (Good)"
    else:
        grade = "C (Needs Hook/Pacing)"

    tips: list[str] = []
    if not first.get("flash") or not first.get("sfx"):
        tips.append("Add flash + SFX on Shot 1 to cut swipe-away rate in the first 1.5s.")
    if total_dur > 48.0:
        tips.append(f"Duration is {total_dur:.1f}s; tightening lines under 42s improves >65% completion.")
    if avg_dur > 3.9:
        tips.append(f"Average shot is {avg_dur:.1f}s; faster 2.5-3.4s cuts boost retention.")
    if not pinned_comment:
        tips.append("Include a pinned comment poll to accelerate early comment velocity.")

    return {
        "total_score": total,
        "grade": grade,
        "estimated_duration_sec": total_dur,
        "avg_shot_sec": round(avg_dur, 2),
        "breakdown": {
            "hook_0_2s": f"{hook_score}/25",
            "retention_pacing": f"{pacing_score}/25",
            "loop_replay": f"{loop_score}/15",
            "engagement_velocity": f"{eng_score}/20",
            "seo_discovery": f"{seo_score}/15",
        },
        "tips": tips,
    }


def optimize_episode_for_algorithm(episode: dict) -> dict:
    """Mutate/enrich episode dict in-place with Shorts algorithm optimizations & score."""
    shots = episode.get("shots", [])
    total_dur = sum(float(s.get("duration", 3.0)) for s in shots)
    if shots:
        first = shots[0]
        if not first.get("sfx"):
            first["sfx"] = "whoosh"
        if "flash" not in first:
            first["flash"] = True

        # Never truncate long Shot 1 lines; only tighten short opening hooks
        first_words = len(str(first.get("text", "")).split())
        if first_words <= 14 and total_dur <= 60.0 and float(first.get("duration", 3.2)) > 3.8:
            first["duration"] = 3.8

        # Keep ending clean; only ensure a subtle chime if no SFX was chosen
        last = shots[-1]
        if not last.get("sfx"):
            last["sfx"] = "ding"

    location = str(episode.get("location", "office"))
    ep_title = str(episode.get("title", "MALIK JI PRO MAX"))
    raw_yt_title = str(episode.get("youtube_title", ep_title))
    episode["youtube_title"] = optimize_youtube_title(
        raw_yt_title,
        ep_title,
        location=location,
        total_duration_sec=total_dur,
    )
    episode["pinned_comment"] = build_pinned_comment(episode)
    episode.setdefault("playlist_title", "Malik Ji Pro Max — Office Comedy Shorts")
    episode["algorithm_report"] = score_episode_for_algorithm(episode)
    return episode


def compute_next_ist_peak_publish_at(now_utc: datetime | None = None) -> str:
    """Return ISO-8601 UTC timestamp for the next Indian peak Shorts window (08:15, 13:10, 19:30 IST)."""
    base_utc = now_utc or datetime.now(timezone.utc)
    now_ist = base_utc.astimezone(IST)
    candidates: list[datetime] = []
    for day_offset in (0, 1):
        target_date = (now_ist + timedelta(days=day_offset)).date()
        for hour, minute in PEAK_IST_SLOTS:
            slot_ist = datetime(
                target_date.year,
                target_date.month,
                target_date.day,
                hour,
                minute,
                tzinfo=IST,
            )
            if slot_ist > now_ist + timedelta(minutes=10):
                candidates.append(slot_ist)
    chosen_ist = min(candidates)
    return chosen_ist.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def format_algorithm_report(episode: dict) -> str:
    """Human-readable summary of Shorts algorithm readiness & optimizations."""
    report = episode.get("algorithm_report") or score_episode_for_algorithm(episode)
    bd = report.get("breakdown", {})
    lines = [
        f"  [Algorithm] Score: {report.get('total_score', 0)}/100 ({report.get('grade', '')}) | "
        f"Est. Length: {report.get('estimated_duration_sec', 0):.1f}s | "
        f"Avg Shot: {report.get('avg_shot_sec', 0):.1f}s",
        "  [Algorithm] Signals -> "
        f"Hook: {bd.get('hook_0_2s', '-')}, "
        f"Pacing: {bd.get('retention_pacing', '-')}, "
        f"Loop: {bd.get('loop_replay', '-')}, "
        f"Engagement: {bd.get('engagement_velocity', '-')}, "
        f"SEO: {bd.get('seo_discovery', '-')}",
    ]
    if episode.get("pinned_comment"):
        lines.append(f"  [Algorithm] Pinned Poll: {episode['pinned_comment']}")
    for tip in report.get("tips", []):
        lines.append(f"  [Algorithm Tip] {tip}")
    return "\n".join(lines)
