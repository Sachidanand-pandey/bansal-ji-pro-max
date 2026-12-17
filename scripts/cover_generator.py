"""Generate custom 1080x1920 Instagram Reel covers using a character close-up + 2-4 big words."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

COVER_W, COVER_H = 1080, 1920

_FILLER_WORDS = {
    "jab", "ne", "ko", "ki", "ka", "ke", "se", "mein", "pe", "par", "aur",
    "toh", "bhi", "hai", "hain", "tha", "the", "thi", "hi", "ye", "woh",
    "ek", "ho", "kar", "karo", "diya", "gaya", "gaye", "liya", "de",
    "le", "pehle", "baad", "liye", "apna", "apne", "apni", "sab", "sabko",
    "malik", "ji", "pro", "max", "shorts", "part", "the", "a", "an", "in",
    "on", "of", "for", "to", "with", "and", "is", "are",
}


def find_ffmpeg_optional() -> str | None:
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


def find_ffprobe_optional(ffmpeg_exe: str | None = None) -> str | None:
    found = shutil.which("ffprobe")
    if found:
        return found
    if ffmpeg_exe:
        cand = Path(ffmpeg_exe).with_name("ffprobe.exe" if os.name == "nt" else "ffprobe")
        if cand.exists():
            return str(cand)
    return None


BUNDLED_FONT_PATH = Path(__file__).resolve().parent.parent / "godot_3d" / "assets" / "fonts" / "Poppins-Bold.ttf"


def _load_bold_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = [
        str(BUNDLED_FONT_PATH),
        "C:/Windows/Fonts/segoeuib.ttf",
        "C:/Windows/Fonts/arialbd.ttf",
        "C:/Windows/Fonts/NirmalaB.ttf",
        "C:/Windows/Fonts/Nirmala.ttf",
        "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    ]
    for path in candidates:
        if Path(path).exists():
            try:
                return ImageFont.truetype(path, size)
            except Exception:
                continue
    return ImageFont.load_default()


def _shot_duration_sec(shot: dict) -> float:
    env = shot.get("mouth_env")
    if isinstance(env, list) and env:
        audio_sec = len(env) / 20.0
        if audio_sec > 0.35:
            return max(audio_sec + 0.14, 1.20)
    return max(1.2, float(shot.get("duration", 3.0)))


def _is_wide_or_insert_camera(cam: str) -> bool:
    c = (cam or "").strip().lower()
    return c.startswith(("wide_", "chaos_", "outro_", "insert_"))


def pick_closeup_cover_shot(episode: dict | None, total_duration_sec: float | None = None) -> dict:
    """Select an expressive single-character close-up shot and timestamp (never the default wide shot)."""
    shots = (episode or {}).get("shots") or []
    if not shots:
        dur = float(total_duration_sec or 30.0)
        ts = round(min(max(dur * 0.28, 3.2), max(dur - 2.0, 3.2)), 2)
        return {"shot_index": 2, "speaker": "malik", "camera": "malik_closeup", "timestamp_sec": ts, "thumb_offset_ms": int(ts * 1000)}

    timeline: list[dict] = []
    cur = 0.0
    for idx, shot in enumerate(shots, start=1):
        dur = _shot_duration_sec(shot)
        speaker = str(shot.get("speaker", "narrator")).strip().lower()
        cam = str(shot.get("camera", "")).strip().lower()
        has_black_card = bool(str(shot.get("black_card", "")).strip())
        is_closeup = (
            speaker != "narrator"
            and not _is_wide_or_insert_camera(cam)
            and not bool(shot.get("walks"))
        )
        timeline.append({
            "shot_index": idx,
            "speaker": speaker,
            "camera": cam or f"{speaker}_closeup",
            "start_sec": cur,
            "duration": dur,
            "timestamp_sec": round(cur + dur * 0.45, 2),
            "is_closeup": is_closeup,
            "is_pure_closeup": is_closeup and not cam.startswith("ots_") and not cam.startswith("fg_"),
            "has_black_card": has_black_card,
            "expr": shot.get("expr") if isinstance(shot.get("expr"), dict) else {},
            "stamp": str(shot.get("stamp", "")).strip(),
            "actions": shot.get("actions") if isinstance(shot.get("actions"), dict) else {},
        })
        cur += dur

    # Prefer pure character close-up shots without black_card overlays
    pool = [t for t in timeline if t["is_pure_closeup"] and not t["has_black_card"]]
    if not pool:
        pool = [t for t in timeline if t["is_closeup"] and not t["has_black_card"]]
    if not pool:
        pool = [t for t in timeline if t["speaker"] != "narrator" and not t["has_black_card"]]
    if not pool:
        pool = timeline[1:2] or timeline[:1]

    seed_key = f"{(episode or {}).get('date', '')}:{(episode or {}).get('slug', '')}:{(episode or {}).get('title', '')}"
    seed_int = int(hashlib.sha256(seed_key.encode("utf-8")).hexdigest()[:8], 16)

    # Rotate featured character across episodes while scoring high-expression shots
    distinct_speakers = list(dict.fromkeys(t["speaker"] for t in pool))
    preferred_speaker = distinct_speakers[seed_int % len(distinct_speakers)] if distinct_speakers else ""

    def _score(item: dict) -> tuple[int, int]:
        sc = 0
        if item["speaker"] == preferred_speaker:
            sc += 4
        sp_expr = str(item["expr"].get(item["speaker"], "")).lower()
        if sp_expr in ("shocked", "angry", "smug"):
            sc += 3
        if item["actions"].get(item["speaker"]) == "big_head":
            sc -= 4
        elif item["actions"].get(item["speaker"]):
            sc += 2
        if not item["stamp"]:
            sc += 2
        if "zoom" in item["camera"] or "closeup" in item["camera"]:
            sc += 2
        return (sc, -item["shot_index"])

    chosen = max(pool, key=_score)
    ts = max(0.5, min(chosen["timestamp_sec"], max(cur - 0.6, 0.5)))
    return {
        "shot_index": chosen["shot_index"],
        "speaker": chosen["speaker"],
        "camera": chosen["camera"],
        "timestamp_sec": round(ts, 2),
        "thumb_offset_ms": int(round(ts * 1000)),
    }


def derive_cover_words(episode: dict | None, fallback_title: str = "") -> str:
    """Return 2 to 4 big punchy ASCII/Latin words for the custom Instagram Reel cover."""
    ep = episode or {}
    explicit = str(ep.get("cover_text", "")).strip()
    if explicit:
        words = re.findall(r"[A-Za-z0-9₹%+\-!?:']+", explicit)
        if 2 <= len(words) <= 4:
            return " ".join(words).upper()
        if len(words) > 4:
            return " ".join(words[:4]).upper()

    raw = (
        str(ep.get("title", "")).strip()
        or str(ep.get("screen_title", "")).strip()
        or str(ep.get("youtube_title", "")).strip()
        or fallback_title
        or "OFFICE KAAND"
    )
    cleaned = re.sub(r"#\w+", "", raw)
    cleaned = re.sub(r"\|\s*Malik Ji.*", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"[•|]+", " ", cleaned)
    tokens = re.findall(r"[A-Za-z0-9₹%+']+", cleaned)

    strong = [t for t in tokens if t.lower() not in _FILLER_WORDS]
    chosen = strong[:4] if len(strong) >= 2 else tokens[:4]
    if len(chosen) < 2:
        chosen = (chosen + ["OFFICE", "DRAMA"])[:2]
    elif len(chosen) > 4:
        chosen = chosen[:4]
    return " ".join(chosen).upper()


def _wrap_cover_words(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont, max_width: int) -> list[str]:
    words = text.split()
    if len(words) <= 2:
        line = " ".join(words)
        if draw.textbbox((0, 0), line, font=font)[2] <= max_width:
            return [line]
        return words
    # Prefer balanced 2-line layout for 3-4 big words
    mid = (len(words) + 1) // 2
    line1 = " ".join(words[:mid])
    line2 = " ".join(words[mid:])
    if (
        draw.textbbox((0, 0), line1, font=font)[2] <= max_width
        and draw.textbbox((0, 0), line2, font=font)[2] <= max_width
    ):
        return [line1, line2]
    return words


def _extract_closeup_frame(
    video_path: Path,
    timestamp_sec: float,
    ffmpeg_exe: str,
    crop_hud_band: bool = True,
) -> Image.Image:
    with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tmp:
        tmp_path = Path(tmp.name)
    try:
        subprocess.run(
            [
                ffmpeg_exe,
                "-y",
                "-ss",
                f"{max(0.0, timestamp_sec):.2f}",
                "-i",
                str(video_path),
                "-frames:v",
                "1",
                str(tmp_path),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        frame = Image.open(tmp_path).convert("RGB")
    finally:
        if tmp_path.exists():
            tmp_path.unlink()

    w, h = frame.size
    if crop_hud_band and w >= 540 and h >= 960:
        # Crop moderately below the top title HUD while preserving full head, hair & shoulders
        # (never zoom 2.7x into eyes/nose; bottom dark gradient covers any lower subtitle band).
        crop_h = int(h * 0.48)
        crop_w = int(crop_h * (COVER_W / COVER_H))
        cx = w // 2
        y1 = int(h * 0.225)
        y2 = min(h, y1 + crop_h)
        x1 = max(0, cx - crop_w // 2)
        x2 = min(w, x1 + crop_w)
        if (x2 - x1) >= 200 and (y2 - y1) >= 350:
            frame = frame.crop((x1, y1, x2, y2))

    return frame.resize((COVER_W, COVER_H), Image.Resampling.LANCZOS)


def generate_reel_cover(
    video_path: Path,
    episode_json: Path | dict | None = None,
    output_path: Path | None = None,
    ffmpeg_exe: str | None = None,
    cover_words: str | None = None,
    raw_cover_path: Path | None = None,
) -> dict:
    """Create a 1080x1920 custom Reel cover from a character close-up frame + 2-4 big words."""
    ep: dict = {}
    if isinstance(episode_json, dict):
        ep = episode_json
    elif isinstance(episode_json, Path) and episode_json.exists():
        ep = json.loads(episode_json.read_text(encoding="utf-8"))

    shot_pick = pick_closeup_cover_shot(ep)
    words_text = (cover_words or "").strip().upper() or derive_cover_words(ep, fallback_title=video_path.stem)
    word_list = words_text.split()
    if len(word_list) > 4:
        words_text = " ".join(word_list[:4])
    elif len(word_list) == 1:
        words_text = f"{word_list[0]} KAAND"

    out_path = output_path or video_path.with_name(f"{video_path.stem}_cover.jpg")

    auto_raw = video_path.with_name(f"{video_path.stem}_cover_raw.png")
    chosen_raw = raw_cover_path if (raw_cover_path and raw_cover_path.exists()) else (auto_raw if auto_raw.exists() else None)
    used_raw_hud_free = chosen_raw is not None
    if used_raw_hud_free:
        img = Image.open(chosen_raw).convert("RGB").resize((COVER_W, COVER_H), Image.Resampling.LANCZOS)
    else:
        if not video_path.exists():
            raise FileNotFoundError(f"Video file not found for cover generation: {video_path}")
        ff_exe = ffmpeg_exe or find_ffmpeg_optional()
        if not ff_exe:
            raise FileNotFoundError("ffmpeg not found for cover frame extraction.")
        img = _extract_closeup_frame(video_path, shot_pick["timestamp_sec"], ff_exe, crop_hud_band=True)

    img = ImageEnhance.Contrast(img).enhance(1.08)
    img = ImageEnhance.Color(img).enhance(1.10)
    img = img.filter(ImageFilter.UnsharpMask(radius=1.4, percent=110, threshold=2))

    # Add smooth bottom-band gradient inside 3:4 profile grid safe area for razor-sharp cover text
    overlay = Image.new("RGBA", (COVER_W, COVER_H), (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)
    if used_raw_hud_free:
        for y in range(1060, 1760):
            t = (y - 1060) / (1760 - 1060)
            alpha = int(185 * (1.0 - abs(2.0 * t - 1.0) ** 1.5))
            od.line((0, y, COVER_W, y), fill=(8, 10, 18, alpha))
    else:
        for y in range(1040, COVER_H):
            t = min(1.0, (y - 1040) / 420.0)
            alpha = int(248 * (t ** 1.25))
            od.line((0, y, COVER_W, y), fill=(8, 10, 18, alpha))

    base = Image.alpha_composite(img.convert("RGBA"), overlay)
    draw = ImageDraw.Draw(base)

    # Fit 2 to 4 huge words inside Instagram grid-safe center-lower band (y=1180..1560)
    font_size = 136
    lines: list[str] = [words_text]
    fnt = _load_bold_font(font_size)
    while font_size >= 76:
        fnt = _load_bold_font(font_size)
        lines = _wrap_cover_words(draw, words_text, fnt, max_width=880)
        widest = max(draw.textbbox((0, 0), ln, font=fnt)[2] for ln in lines)
        if widest <= 880 and len(lines) <= 2:
            break
        font_size -= 6

    line_heights = [draw.textbbox((0, 0), ln, font=fnt)[3] - draw.textbbox((0, 0), ln, font=fnt)[1] for ln in lines]
    gap = 22
    total_h = sum(line_heights) + gap * max(0, len(lines) - 1)
    cur_y = 1360 - total_h // 2

    for idx, ln in enumerate(lines):
        bbox = draw.textbbox((0, 0), ln, font=fnt)
        lw = bbox[2] - bbox[0]
        lh = bbox[3] - bbox[1]
        x = (COVER_W - lw) // 2 - bbox[0]
        y = cur_y - bbox[1]
        fill_col = (255, 224, 58, 255) if idx == 0 else (255, 255, 255, 255)
        draw.text((x, y + 6), ln, font=fnt, fill=(0, 0, 0, 210), stroke_width=14, stroke_fill=(8, 8, 14, 240))
        draw.text((x, y), ln, font=fnt, fill=fill_col, stroke_width=10, stroke_fill=(10, 10, 18, 255))
        cur_y += lh + gap

    out_path.parent.mkdir(parents=True, exist_ok=True)
    base.convert("RGB").save(out_path, format="JPEG", quality=95)
    return {
        "cover_path": out_path,
        "cover_words": words_text,
        **shot_pick,
    }
