import argparse
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from scripts.cover_generator import (
    find_ffmpeg_optional,
    find_ffprobe_optional,
    generate_reel_cover,
    pick_closeup_cover_shot,
)
from scripts.trending_seo import (
    IG_FOLLOW_LINE,
    build_instagram_caption,
    classify_episode_topic,
)

ROOT = Path(__file__).resolve().parent
DEFAULT_WEB_SESSION_PATH = ROOT / "ig_web_session.json"
DEFAULT_IG_GRAPH_VERSION = "v26.0"
_RESOLVED_IG_USER_CACHE: dict[tuple[str, str], str] = {}
_IG_PROFILE_CACHE_PATH = ROOT / ".cache" / "ig_profile.json"


def load_episode_metadata(episode_json: Path) -> dict:
    if episode_json.exists():
        return json.loads(episode_json.read_text(encoding="utf-8"))
    return {}


def _is_clean_ig_caption(text: str) -> bool:
    low = (text or "").lower()
    if not text.strip():
        return False
    banned = ("#reelsindia", "#hindireels", "cast:", "youtube.com", "full episodes on youtube", "follow on youtube")
    if any(b in low for b in banned):
        return False
    return IG_FOLLOW_LINE.lower() in low


def build_reel_caption(
    title: str | None = None,
    episode_json: Path = ROOT / "godot_3d" / "assets" / "episode.json",
) -> str:
    meta = load_episode_metadata(episode_json)
    if not title and isinstance(meta.get("instagram_caption"), str) and _is_clean_ig_caption(meta["instagram_caption"]):
        return meta["instagram_caption"].strip()[:2200]

    hook_source = (
        title
        or meta.get("screen_title")
        or meta.get("youtube_title")
        or meta.get("title")
        or f"1 tarikh ko salary ki jagah ye SMS aaya 😭"
    )
    topic_info = classify_episode_topic(
        title=str(meta.get("title", "")),
        yt_title=str(hook_source),
        slug=str(meta.get("slug", "")),
        shots=meta.get("shots") or [],
        notice_board=str(meta.get("notice_board", "")),
        laptop_chat=meta.get("laptop_chat") if isinstance(meta.get("laptop_chat"), dict) else None,
    )
    primary = topic_info["primary"]
    question = str(meta.get("ig_question") or primary.get("cta") or "Hike mila: 5% ya EXPOSURE? Comment karo 💸")
    return build_instagram_caption(
        hook_line=str(hook_source),
        question_line=question,
        topic_id=str(primary.get("id", "")),
    )


def has_graph_api_credentials() -> bool:
    token = os.environ.get("IG_ACCESS_TOKEN", "").strip()
    if not token:
        return False
    user_id = os.environ.get("IG_USER_ID", "").strip()
    # graph.instagram.com tokens can resolve user_id from /me; graph.facebook.com requires IG_USER_ID.
    if token.startswith("EAA") or os.environ.get("IG_GRAPH_HOST", "").strip() == "graph.facebook.com":
        return bool(user_id)
    return True


def has_instagram_credentials(session_path: Path = DEFAULT_WEB_SESSION_PATH) -> bool:
    if has_graph_api_credentials():
        return True
    if os.environ.get("IG_WEB_SESSION_JSON", "").strip() or session_path.exists():
        return True
    return bool(os.environ.get("IG_USERNAME", "").strip() and os.environ.get("IG_PASSWORD", "").strip())


def _graph_config() -> tuple[str, str, str, str]:
    user_id = os.environ.get("IG_USER_ID", "").strip()
    token = os.environ.get("IG_ACCESS_TOKEN", "").strip()
    if not token:
        raise RuntimeError("Missing IG_ACCESS_TOKEN.")
    default_host = "graph.facebook.com" if token.startswith("EAA") else "graph.instagram.com"
    host = os.environ.get("IG_GRAPH_HOST", "").strip() or default_host
    version = os.environ.get("IG_GRAPH_VERSION", "").strip() or DEFAULT_IG_GRAPH_VERSION
    base = f"https://{host}/{version}"
    if host == "graph.instagram.com":
        resolved = _resolve_ig_login_user_id(base, token, configured_user_id=user_id)
        if resolved:
            user_id = resolved
    if not user_id:
        raise RuntimeError("Missing IG_USER_ID for Instagram Graph API.")
    return base, version, user_id, token


def _cache_ig_profile(username: str, user_id: str = "") -> None:
    clean_user = str(username or "").strip().lstrip("@")
    if not clean_user:
        return
    try:
        _IG_PROFILE_CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
        _IG_PROFILE_CACHE_PATH.write_text(
            json.dumps(
                {
                    "username": clean_user,
                    "user_id": user_id,
                    "profile_url": f"https://www.instagram.com/{clean_user}/",
                },
                indent=2,
            ),
            encoding="utf-8",
        )
    except Exception:
        pass


def _resolve_ig_login_user_id(base: str, token: str, configured_user_id: str = "") -> str:
    """Resolve the numeric professional account user_id for graph.instagram.com tokens."""
    cache_key = (base, token[-12:])
    if cache_key in _RESOLVED_IG_USER_CACHE:
        return _RESOLVED_IG_USER_CACHE[cache_key]
    try:
        query = urllib.parse.urlencode({"fields": "id,user_id,username", "access_token": token})
        me = _http_json(f"{base}/me?{query}", method="GET", timeout=30)
        resolved_id = str(me.get("user_id") or me.get("id") or "").strip()
        if resolved_id:
            username = str(me.get("username", "")).strip()
            if username:
                _cache_ig_profile(username, resolved_id)
            if configured_user_id and configured_user_id != resolved_id:
                print(
                    f"[Instagram] Using token account @{username or '?'} (user_id={resolved_id}) "
                    "instead of mismatched IG_USER_ID.",
                    flush=True,
                )
            elif username:
                print(f"[Instagram] Verified Graph API account @{username} (user_id={resolved_id}).", flush=True)
            _RESOLVED_IG_USER_CACHE[cache_key] = resolved_id
            return resolved_id
    except Exception:
        pass
    return configured_user_id


def _http_json(
    url: str,
    method: str = "GET",
    form_data: dict[str, str] | None = None,
    raw_bytes: bytes | None = None,
    headers: dict[str, str] | None = None,
    timeout: int = 120,
) -> dict:
    req_headers = dict(headers or {})
    body: bytes | None = None
    if form_data is not None:
        body = urllib.parse.urlencode(form_data).encode("utf-8")
        req_headers.setdefault("Content-Type", "application/x-www-form-urlencoded")
    elif raw_bytes is not None:
        body = raw_bytes
        req_headers.setdefault("Content-Type", "application/octet-stream")

    req = urllib.request.Request(url, data=body, headers=req_headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        err_body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Instagram Graph API HTTP {exc.code} on {url.split('?')[0]}: {err_body}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Instagram Graph API request failed on {url.split('?')[0]}: {exc}") from exc

    try:
        return json.loads(raw) if raw.strip() else {}
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Invalid JSON from Instagram Graph API: {raw[:300]}") from exc


def check_graph_credentials() -> dict:
    """Verify IG_USER_ID and IG_ACCESS_TOKEN against the official Instagram Graph API."""
    base, _version, user_id, token = _graph_config()
    if "graph.instagram.com" in base:
        query = urllib.parse.urlencode({"fields": "id,user_id,username", "access_token": token})
        res = _http_json(f"{base}/me?{query}", method="GET", timeout=30)
    else:
        query = urllib.parse.urlencode({"fields": "id,username", "access_token": token})
        res = _http_json(f"{base}/{user_id}?{query}", method="GET", timeout=30)
    if res.get("username"):
        _cache_ig_profile(str(res["username"]), str(res.get("user_id") or res.get("id") or user_id))
    return res


def has_reel_uploaded_today(tz_offset_hours: float = 5.5) -> bool:
    """Return True if the Graph API Instagram account already published a post today (IST)."""
    if not has_graph_api_credentials():
        return False
    try:
        base, _version, user_id, token = _graph_config()
        query = urllib.parse.urlencode({"fields": "id,timestamp", "limit": "5", "access_token": token})
        res = _http_json(f"{base}/{user_id}/media?{query}", method="GET", timeout=30)
        tz = timezone(timedelta(hours=tz_offset_hours))
        today_local = datetime.now(tz).date()
        for item in res.get("data", []) or []:
            ts_raw = str(item.get("timestamp", "")).strip()
            if not ts_raw:
                continue
            normalized = ts_raw.replace("Z", "+00:00")
            if len(normalized) > 5 and normalized[-5] in ("+", "-") and ":" not in normalized[-5:]:
                normalized = f"{normalized[:-2]}:{normalized[-2:]}"
            dt_utc = datetime.fromisoformat(normalized)
            if dt_utc.astimezone(tz).date() == today_local:
                return True
    except Exception as exc:
        print(f"  [Schedule Check] Could not check today's Instagram Reels ({exc}); continuing.")
    return False


def refresh_graph_token() -> dict:
    """Refresh a long-lived Instagram Graph API token (valid 60 days)."""
    token = os.environ.get("IG_ACCESS_TOKEN", "").strip()
    if not token:
        raise RuntimeError("Missing IG_ACCESS_TOKEN.")
    query = urllib.parse.urlencode({"grant_type": "ig_refresh_token", "access_token": token})
    return _http_json(f"https://graph.instagram.com/refresh_access_token?{query}", method="GET", timeout=30)


def _ensure_1080x1920_mp4(video_path: Path) -> Path:
    """Ensure uploaded Reel MP4 is at least 1080x1920 (upscaling 540x960 legacy files cleanly)."""
    ffmpeg_exe = find_ffmpeg_optional()
    ffprobe_exe = find_ffprobe_optional(ffmpeg_exe)
    if not (ffmpeg_exe and ffprobe_exe):
        return video_path
    try:
        probe = subprocess.run(
            [
                ffprobe_exe,
                "-v",
                "error",
                "-select_streams",
                "v:0",
                "-show_entries",
                "stream=width,height",
                "-of",
                "csv=p=0:s=x",
                str(video_path),
            ],
            check=True,
            capture_output=True,
            text=True,
        )
        raw_dim = probe.stdout.strip().splitlines()[0].strip()
        w_str, h_str = raw_dim.split("x", 1)
        w, h = int(w_str), int(h_str)
        if w >= 1080 and h >= 1920:
            print(f"[Instagram] Verified Reel export resolution: {w}x{h}.", flush=True)
            return video_path
        print(f"[Instagram] Source video is {w}x{h}; upscaling to 1080x1920 before upload...", flush=True)
        out_dir = ROOT / ".cache"
        out_dir.mkdir(parents=True, exist_ok=True)
        hd_path = out_dir / f"{video_path.stem}_1080x1920.mp4"
        subprocess.run(
            [
                ffmpeg_exe,
                "-y",
                "-i",
                str(video_path),
                "-vf",
                "scale=1080:1920:flags=lanczos,setsar=1,format=yuv420p",
                "-c:v",
                "libx264",
                "-preset",
                "faster",
                "-crf",
                "20",
                "-maxrate",
                "6000k",
                "-bufsize",
                "12000k",
                "-c:a",
                "copy",
                "-movflags",
                "+faststart",
                str(hd_path),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        return hd_path if hd_path.exists() else video_path
    except Exception:
        return video_path


def _resolve_cover_and_offset(video_path: Path, episode_json: Path) -> tuple[Path | None, int]:
    meta = load_episode_metadata(episode_json)
    shot_pick = pick_closeup_cover_shot(meta)
    thumb_offset_ms = int(shot_pick.get("thumb_offset_ms") or 3500)
    expected_cover = video_path.with_name(f"{video_path.stem}_cover.jpg")
    if expected_cover.exists():
        return expected_cover, thumb_offset_ms
    try:
        cov = generate_reel_cover(video_path=video_path, episode_json=meta or None, output_path=expected_cover)
        print(
            f"[Instagram] Generated custom closeup cover: {cov['cover_path'].name} "
            f"({cov['speaker']} @ {cov['timestamp_sec']}s -> '{cov['cover_words']}').",
            flush=True,
        )
        return cov["cover_path"], int(cov.get("thumb_offset_ms") or thumb_offset_ms)
    except Exception as exc:
        print(f"[Instagram] Custom cover image skipped ({exc}); using closeup thumb_offset={thumb_offset_ms}ms.", flush=True)
        return None, thumb_offset_ms


@contextmanager
def _github_temp_release_video(video_path: Path, cover_path: Path | None = None):
    """Upload MP4 (and optional custom cover JPG) to a temporary public GitHub Release asset."""
    gh_token = os.environ.get("GITHUB_TOKEN", "").strip()
    gh_repo = os.environ.get("GITHUB_REPOSITORY", "").strip()
    if not (gh_token and gh_repo):
        yield None, None
        return

    gh_headers = {
        "Authorization": f"Bearer {gh_token}",
        "Accept": "application/vnd.github+json",
        "User-Agent": "malik-ji-pro-max",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    try:
        repo_info = _http_json(
            f"https://api.github.com/repos/{gh_repo}",
            method="GET",
            headers=gh_headers,
            timeout=30,
        )
        if repo_info.get("private", True):
            yield None, None
            return
    except Exception:
        yield None, None
        return

    tag = f"ig-tmp-{int(time.time())}"
    release_id = ""
    try:
        rel_req_headers = {**gh_headers, "Content-Type": "application/json"}
        rel = _http_json(
            f"https://api.github.com/repos/{gh_repo}/releases",
            method="POST",
            raw_bytes=json.dumps({"tag_name": tag, "name": tag, "prerelease": True}).encode("utf-8"),
            headers=rel_req_headers,
            timeout=30,
        )
        release_id = str(rel.get("id", "")).strip()
        upload_url = str(rel.get("upload_url", "")).split("{", 1)[0]
        if not (release_id and upload_url):
            yield None, None
            return

        video_bytes = video_path.read_bytes()
        size_mb = len(video_bytes) / (1024 * 1024)
        print(f"[Instagram] Uploading temporary MP4 ({size_mb:.1f} MB) to GitHub Release {tag}...", flush=True)
        asset_name = urllib.parse.quote(video_path.name)
        asset = _http_json(
            f"{upload_url}?name={asset_name}",
            method="POST",
            raw_bytes=video_bytes,
            headers={**gh_headers, "Content-Type": "video/mp4"},
            timeout=300,
        )
        cover_url: str | None = None
        if cover_path and cover_path.exists():
            try:
                cov_name = urllib.parse.quote(cover_path.name)
                cov_asset = _http_json(
                    f"{upload_url}?name={cov_name}",
                    method="POST",
                    raw_bytes=cover_path.read_bytes(),
                    headers={**gh_headers, "Content-Type": "image/jpeg"},
                    timeout=120,
                )
                cover_url = str(cov_asset.get("browser_download_url", "")).strip() or None
            except Exception as cov_exc:
                print(f"[Instagram] Warning: cover upload to temp release failed ({cov_exc}).", flush=True)
        yield (str(asset.get("browser_download_url", "")).strip() or None), cover_url
    finally:
        if release_id:
            try:
                _http_json(
                    f"https://api.github.com/repos/{gh_repo}/releases/{release_id}",
                    method="DELETE",
                    headers=gh_headers,
                    timeout=30,
                )
            except Exception:
                pass
        try:
            _http_json(
                f"https://api.github.com/repos/{gh_repo}/git/refs/tags/{urllib.parse.quote(tag)}",
                method="DELETE",
                headers=gh_headers,
                timeout=30,
            )
        except Exception:
            pass


def _upload_via_graph_api(
    video_path: Path,
    caption: str,
    video_url: str | None = None,
    cover_path: Path | None = None,
    cover_url: str | None = None,
    thumb_offset_ms: int = 3500,
) -> str:
    """Publish a Reel via the official Instagram Graph API (video_url or resumable binary upload)."""
    base, version, user_id, token = _graph_config()
    public_url = (video_url or os.environ.get("IG_VIDEO_URL", "")).strip()
    public_cover_url = (cover_url or os.environ.get("IG_COVER_URL", "")).strip() or None
    is_ig_login_host = base.startswith("https://graph.instagram.com/")

    if not public_url and is_ig_login_host:
        with _github_temp_release_video(video_path, cover_path=cover_path) as (temp_url, temp_cover_url):
            if temp_url:
                return _publish_graph_container_from_url(
                    base=base,
                    user_id=user_id,
                    token=token,
                    public_url=temp_url,
                    caption=caption,
                    cover_url=public_cover_url or temp_cover_url,
                    thumb_offset_ms=thumb_offset_ms,
                )

    if public_url:
        return _publish_graph_container_from_url(
            base=base,
            user_id=user_id,
            token=token,
            public_url=public_url,
            caption=caption,
            cover_url=public_cover_url,
            thumb_offset_ms=thumb_offset_ms,
        )

    print(f"Initializing Instagram Graph API resumable Reel upload ({base})...", flush=True)
    form_data = {
        "media_type": "REELS",
        "upload_type": "resumable",
        "caption": caption,
        "share_to_feed": "true",
        "access_token": token,
    }
    if public_cover_url:
        form_data["cover_url"] = public_cover_url
    else:
        form_data["thumb_offset"] = str(max(0, int(thumb_offset_ms)))
    try:
        container = _http_json(
            f"{base}/{user_id}/media",
            method="POST",
            form_data=form_data,
        )
    except RuntimeError as exc:
        raise RuntimeError(
            f"{exc}\nNote: graph.instagram.com (Instagram Login) requires a public video_url for Reels "
            "(auto-handled in public GitHub Actions repos via temporary release, or set IG_VIDEO_URL / "
            "use a Facebook Login Business token with IG_GRAPH_HOST=graph.facebook.com)."
        ) from exc

    container_id = str(container.get("id", "")).strip()
    if not container_id:
        raise RuntimeError(f"No container id returned by Instagram Graph API: {container}")

    upload_uri = str(container.get("uri", "")).strip() or (
        f"https://rupload.facebook.com/ig-api-upload/{version}/{container_id}"
    )
    video_bytes = video_path.read_bytes()
    print(f"Uploading {video_path.name} ({len(video_bytes)} bytes) to {upload_uri}...", flush=True)
    upload_res = _http_json(
        upload_uri,
        method="POST",
        raw_bytes=video_bytes,
        headers={
            "Authorization": f"OAuth {token}",
            "offset": "0",
            "file_size": str(len(video_bytes)),
        },
        timeout=300,
    )
    if upload_res.get("success") is False:
        raise RuntimeError(f"Resumable upload failed: {upload_res}")

    return _poll_and_publish_graph_container(base=base, user_id=user_id, token=token, container_id=container_id)


def _publish_graph_container_from_url(
    base: str,
    user_id: str,
    token: str,
    public_url: str,
    caption: str,
    cover_url: str | None = None,
    thumb_offset_ms: int = 3500,
) -> str:
    print(f"Creating Instagram Reel container from video_url ({base})...", flush=True)
    base_form = {
        "media_type": "REELS",
        "video_url": public_url,
        "caption": caption,
        "share_to_feed": "true",
        "access_token": token,
    }
    if cover_url:
        try:
            container = _http_json(
                f"{base}/{user_id}/media",
                method="POST",
                form_data={**base_form, "cover_url": cover_url},
            )
            print("[Instagram] Attached custom character closeup cover_url.", flush=True)
        except RuntimeError as cov_exc:
            print(f"[Instagram] cover_url rejected ({cov_exc}); falling back to closeup thumb_offset={thumb_offset_ms}ms.", flush=True)
            container = _http_json(
                f"{base}/{user_id}/media",
                method="POST",
                form_data={**base_form, "thumb_offset": str(max(0, int(thumb_offset_ms)))},
            )
    else:
        container = _http_json(
            f"{base}/{user_id}/media",
            method="POST",
            form_data={**base_form, "thumb_offset": str(max(0, int(thumb_offset_ms)))},
        )
    container_id = str(container.get("id", "")).strip()
    if not container_id:
        raise RuntimeError(f"No container id returned by Instagram Graph API: {container}")
    return _poll_and_publish_graph_container(base=base, user_id=user_id, token=token, container_id=container_id)


def _poll_and_publish_graph_container(
    base: str,
    user_id: str,
    token: str,
    container_id: str,
) -> str:
    print(f"Waiting for Instagram Graph API to process container {container_id}...", flush=True)
    start_ts = time.monotonic()
    deadline = start_ts + 360.0
    last_status_logged = ""
    last_log_ts = start_ts
    consecutive_errors = 0
    last_status_res: dict = {}

    while time.monotonic() < deadline:
        query = urllib.parse.urlencode({"fields": "status_code,status", "access_token": token})
        try:
            status_res = _http_json(f"{base}/{container_id}?{query}", method="GET", timeout=30)
            consecutive_errors = 0
        except RuntimeError as exc:
            consecutive_errors += 1
            if consecutive_errors >= 4:
                raise
            print(
                f"  [Instagram] Transient status poll error ({consecutive_errors}/4): {exc}",
                flush=True,
            )
            rem = deadline - time.monotonic()
            if rem <= 0:
                break
            time.sleep(min(5.0, rem))
            continue

        last_status_res = status_res
        status_code = str(status_res.get("status_code", "")).upper()
        status_detail = str(status_res.get("status", "")).strip()
        if status_code == "FINISHED":
            break
        if status_code == "PUBLISHED":
            print(f"INSTAGRAM REEL PUBLISHED via Official Graph API! Container id: {container_id}", flush=True)
            return container_id
        if status_code in {"ERROR", "EXPIRED"}:
            raise RuntimeError(f"Instagram container {container_id} failed: {status_res}")

        now = time.monotonic()
        elapsed = now - start_ts
        status_label = status_code or "PENDING"
        if status_label != last_status_logged or (now - last_log_ts) >= 25.0:
            detail_suffix = f" ({status_detail})" if status_detail and status_detail.upper() != status_label else ""
            print(
                f"  [Instagram] Container {container_id} status: {status_label}{detail_suffix} ({elapsed:.0f}s)...",
                flush=True,
            )
            last_status_logged = status_label
            last_log_ts = now

        poll_interval = 5.0 if elapsed < 60.0 else 10.0
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            break
        time.sleep(min(poll_interval, remaining))

    if str(last_status_res.get("status_code", "")).upper() != "FINISHED":
        raise RuntimeError(
            f"Timed out waiting for Instagram container {container_id} to finish processing "
            f"(last status: {last_status_res})."
        )

    # Deliberately not retried on timeout to avoid publishing the same Reel twice.
    publish_res = _http_json(
        f"{base}/{user_id}/media_publish",
        method="POST",
        form_data={"creation_id": container_id, "access_token": token},
        timeout=120,
    )
    media_id = str(publish_res.get("id", "")).strip()
    if not media_id:
        raise RuntimeError(f"Instagram media_publish returned no media id: {publish_res}")
    print(f"INSTAGRAM REEL PUBLISHED via Official Graph API! Media id: {media_id}", flush=True)
    return media_id


def _click_if_visible(page, selectors: list[str], timeout_ms: int = 1800) -> bool:
    for sel in selectors:
        loc = page.locator(sel).first
        try:
            if loc.is_visible(timeout=timeout_ms):
                loc.click()
                return True
        except Exception:
            continue
    return False


def _dismiss_ig_popups(page) -> None:
    _click_if_visible(
        page,
        [
            "button:has-text('Allow all cookies')",
            "button:has-text('Only allow essential cookies')",
            "button:has-text('Accept all')",
        ],
        timeout_ms=1500,
    )
    for _ in range(3):
        clicked = _click_if_visible(
            page,
            [
                "button:has-text('Not now')",
                "button:has-text('Not Now')",
                "div[role='button']:has-text('Not now')",
                "div[role='button']:has-text('Not Now')",
            ],
            timeout_ms=1500,
        )
        if not clicked:
            break
        time.sleep(0.8)


def _is_ig_logged_in(page) -> bool:
    logged_in_selectors = [
        "svg[aria-label='New post']",
        "svg[aria-label='Create']",
        "svg[aria-label='Home']",
        "a[href*='/accounts/edit/']",
    ]
    for sel in logged_in_selectors:
        try:
            if page.locator(sel).first.is_visible(timeout=1200):
                return True
        except Exception:
            continue
    return False


@contextmanager
def open_instagram_web_page(
    session_path: Path = DEFAULT_WEB_SESSION_PATH,
    headless: bool | None = None,
    reauth: bool = False,
):
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise RuntimeError(
            "playwright is not installed. Run `pip install playwright && playwright install chromium`."
        ) from exc

    if headless is None:
        headless = bool(os.environ.get("CI") or os.environ.get("GITHUB_ACTIONS"))

    session_env = os.environ.get("IG_WEB_SESSION_JSON", "").strip()
    if reauth and session_path.exists() and not session_env:
        session_path.unlink()
    if session_env:
        session_path.write_text(session_env, encoding="utf-8")

    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=headless,
            args=["--disable-blink-features=AutomationControlled", "--disable-notifications"],
        )
        ctx_kwargs: dict = {
            "user_agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
            ),
            "viewport": {"width": 1280, "height": 900},
        }
        if session_path.exists():
            ctx_kwargs["storage_state"] = str(session_path)

        context = browser.new_context(**ctx_kwargs)
        page = context.new_page()
        try:
            page.goto("https://www.instagram.com/", wait_until="domcontentloaded", timeout=60000)
            time.sleep(3)
            _dismiss_ig_popups(page)

            current_url = page.url.lower()
            if any(flag in current_url for flag in ("suspended", "disabled", "challenge", "checkpoint")):
                raise RuntimeError(
                    f"Instagram requires verification or blocked the session ({page.url}). "
                    "Refresh IG_WEB_SESSION_JSON after verifying in a normal browser."
                )

            if not _is_ig_logged_in(page):
                username = os.environ.get("IG_USERNAME", "").strip()
                password = os.environ.get("IG_PASSWORD", "").strip()
                if username and password:
                    user_input = page.locator("input[name='username'], input[name='email']").first
                    pass_input = page.locator("input[name='password'], input[name='pass']").first
                    user_input.wait_for(state="visible", timeout=20000)
                    user_input.fill(username)
                    pass_input.fill(password)

                    submitted = _click_if_visible(
                        page,
                        [
                            "button[type='submit']",
                            "div[role='button']:has-text('Log in')",
                            "button:has-text('Log in')",
                        ],
                        timeout_ms=5000,
                    )
                    if not submitted:
                        pass_input.press("Enter")

                    print("Logging in to Instagram Web...", flush=True)
                    deadline = time.time() + (90 if not headless else 35)
                elif not headless:
                    print(
                        "Please log in to your Instagram account in the opened browser window "
                        "(waiting up to 180s)...",
                        flush=True,
                    )
                    deadline = time.time() + 180
                else:
                    raise RuntimeError(
                        "Instagram session expired or missing. Update IG_WEB_SESSION_JSON "
                        "(or set IG_USERNAME and IG_PASSWORD)."
                    )

                while time.time() < deadline:
                    _dismiss_ig_popups(page)
                    if _is_ig_logged_in(page):
                        break
                    time.sleep(1.5)
                else:
                    raise RuntimeError(
                        "Instagram login did not complete in time. Update IG_WEB_SESSION_JSON if challenged."
                    )

            _dismiss_ig_popups(page)
            context.storage_state(path=str(session_path))
            yield page, context
            context.storage_state(path=str(session_path))
        finally:
            browser.close()


def _upload_via_playwright(
    video_path: Path,
    caption: str,
    session_path: Path = DEFAULT_WEB_SESSION_PATH,
    headless: bool | None = None,
    cover_path: Path | None = None,
) -> str:
    with open_instagram_web_page(session_path=session_path, headless=headless) as (page, _ctx):
        print(f"Uploading {video_path.name} to Instagram Reels via Web...", flush=True)
        create_clicked = _click_if_visible(
            page,
            [
                "svg[aria-label='New post']",
                "svg[aria-label='Create']",
                "a:has-text('Create')",
                "span:text-is('Create')",
            ],
            timeout_ms=8000,
        )
        if not create_clicked:
            raise RuntimeError("Could not find Instagram 'Create' button.")
        time.sleep(1.5)

        file_input = page.locator("input[type='file']")
        if file_input.count() == 0:
            _click_if_visible(
                page,
                [
                    "a:has-text('Post')",
                    "span:text-is('Post')",
                    "div[role='menuitem']:has-text('Post')",
                ],
                timeout_ms=4000,
            )
            time.sleep(1.2)

        file_input = page.locator("input[type='file']").first
        file_input.wait_for(state="attached", timeout=15000)
        file_input.set_input_files(str(video_path.resolve()))
        time.sleep(4)

        _click_if_visible(
            page,
            [
                "div[role='dialog'] button:text-is('OK')",
                "button:text-is('OK')",
                "div[role='button']:text-is('OK')",
            ],
            timeout_ms=2500,
        )

        # Keep 9:16 vertical aspect ratio ("Original") so Reels aren't cropped to 1:1 square
        if _click_if_visible(
            page,
            [
                "div[role='dialog'] svg[aria-label='Select crop']",
                "div[role='dialog'] button[aria-label='Select crop']",
                "svg[aria-label='Select crop']",
            ],
            timeout_ms=2500,
        ):
            time.sleep(0.8)
            _click_if_visible(
                page,
                [
                    "div[role='dialog'] span:text-is('Original')",
                    "span:text-is('Original')",
                    "button:text-is('Original')",
                ],
                timeout_ms=2500,
            )
            time.sleep(0.8)

        next_selectors = [
            "div[role='dialog'] div[role='button']:text-is('Next')",
            "div[role='dialog'] button:text-is('Next')",
            "div[role='button']:text-is('Next')",
            "button:text-is('Next')",
        ]
        if not _click_if_visible(page, next_selectors, timeout_ms=15000):
            raise RuntimeError("Could not advance past Instagram crop step ('Next').")
        time.sleep(2.5)

        if cover_path and cover_path.exists():
            try:
                if _click_if_visible(
                    page,
                    [
                        "div[role='dialog'] button:has-text('Select from computer')",
                        "div[role='dialog'] span:text-is('Select from computer')",
                        "div[role='dialog'] button:has-text('Edit cover')",
                    ],
                    timeout_ms=2000,
                ):
                    time.sleep(0.8)
                    cov_input = page.locator("div[role='dialog'] input[type='file']").first
                    if cov_input.count() > 0:
                        cov_input.set_input_files(str(cover_path.resolve()))
                        print(f"[Instagram] Attached custom cover via Web UI: {cover_path.name}", flush=True)
                        time.sleep(1.5)
            except Exception:
                pass

        _click_if_visible(page, next_selectors, timeout_ms=6000)
        time.sleep(2.0)

        caption_box = page.locator(
            "div[role='dialog'] div[role='textbox'][aria-label*='caption' i], "
            "div[aria-label='Add a caption...'][contenteditable='true'], "
            "div[aria-label='Write a caption...'][contenteditable='true'], "
            "textarea[aria-label*='caption' i]"
        ).first
        caption_box.wait_for(state="visible", timeout=15000)
        caption_box.click()
        caption_box.fill(caption)
        time.sleep(1.5)

        if not _click_if_visible(
            page,
            [
                "div[role='dialog'] div[role='button']:text-is('Share')",
                "div[role='dialog'] button:text-is('Share')",
                "div[role='button']:text-is('Share')",
                "button:text-is('Share')",
            ],
            timeout_ms=10000,
        ):
            raise RuntimeError("Could not click Instagram 'Share' button.")

        print("Waiting for Instagram Reel upload confirmation...", flush=True)
        confirm = page.locator(
            "text=/Your reel has been shared|Your post has been shared|Reel shared/i"
        ).first
        confirm.wait_for(state="visible", timeout=240000)
        print("INSTAGRAM REEL PUBLISHED via Web!")
        _click_if_visible(page, ["svg[aria-label='Close']", "button[aria-label='Close']"], timeout_ms=2500)
        return f"ig_web_{int(time.time())}"


def upload_reel(
    video_path: Path,
    caption: str | None = None,
    title: str | None = None,
    episode_json: Path = ROOT / "godot_3d" / "assets" / "episode.json",
    session_path: Path = DEFAULT_WEB_SESSION_PATH,
    headless: bool | None = None,
    video_url: str | None = None,
    cover_url: str | None = None,
) -> str:
    if not video_path.exists():
        raise FileNotFoundError(f"Video file not found: {video_path}")
    if not has_instagram_credentials(session_path):
        raise RuntimeError(
            "No Instagram credentials configured. Set IG_USER_ID and IG_ACCESS_TOKEN "
            "(or legacy IG_WEB_SESSION_JSON / IG_USERNAME & IG_PASSWORD)."
        )

    upload_video_path = _ensure_1080x1920_mp4(video_path)
    cover_path, thumb_offset_ms = _resolve_cover_and_offset(upload_video_path, episode_json)
    final_caption = caption or build_reel_caption(title=title, episode_json=episode_json)
    if has_graph_api_credentials():
        media_id = _upload_via_graph_api(
            upload_video_path,
            final_caption,
            video_url=video_url,
            cover_path=cover_path,
            cover_url=cover_url,
            thumb_offset_ms=thumb_offset_ms,
        )
    else:
        media_id = _upload_via_playwright(
            upload_video_path,
            final_caption,
            session_path=session_path,
            headless=headless,
            cover_path=cover_path,
        )

    meta = load_episode_metadata(episode_json)
    if meta:
        try:
            from scripts.episode_3d_generator import record_upload_history
            record_upload_history(ROOT, meta, video_id=str(media_id or ""))
        except Exception:
            pass
    return media_id


def upload_reel_if_configured(
    video_path: Path,
    caption: str | None = None,
    title: str | None = None,
    episode_json: Path = ROOT / "godot_3d" / "assets" / "episode.json",
    session_path: Path = DEFAULT_WEB_SESSION_PATH,
) -> str | None:
    if not has_instagram_credentials(session_path):
        print("Instagram credentials not configured; skipping Instagram upload.")
        return None
    return upload_reel(
        video_path=video_path,
        caption=caption,
        title=title,
        episode_json=episode_json,
        session_path=session_path,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Upload Malik Ji Pro Max 3D Short to Instagram Reels")
    parser.add_argument(
        "--video",
        default=str(ROOT / "output" / f"episode_3d_{date.today().isoformat()}.mp4"),
        help="Path to MP4 file to upload",
    )
    parser.add_argument("--title", default=None, help="Optional title used to build caption")
    parser.add_argument("--caption", default=None, help="Override full Instagram Reel caption")
    parser.add_argument("--video-url", default=None, help="Optional public MP4 URL for Graph API upload")
    parser.add_argument("--cover-url", default=None, help="Optional public JPEG cover URL for Graph API upload")
    parser.add_argument("--check-graph", action="store_true", help="Verify IG_USER_ID and IG_ACCESS_TOKEN only")
    parser.add_argument("--refresh-token", action="store_true", help="Refresh long-lived IG_ACCESS_TOKEN")
    parser.add_argument("--insights-report", action="store_true", help="Fetch weekly/2-week IG Reels Insights & update topic weights")
    parser.add_argument("--insights-limit", type=int, default=30, help="Number of recent Reels to include in Insights report")
    parser.add_argument("--reply-comments", action="store_true", help="Reply to unanswered comments on Reels posted in the first ~90 mins")
    parser.add_argument("--dry-run", action="store_true", help="Preview replies without posting")
    parser.add_argument("--headless", action="store_true", help="Run Chromium headless")
    parser.add_argument("--login-only", action="store_true", help="Login and save ig_web_session.json only")
    parser.add_argument(
        "--reauth",
        action="store_true",
        help="Clear existing ig_web_session.json and log into a new Instagram account",
    )
    args = parser.parse_args()

    try:
        if args.check_graph:
            info = check_graph_credentials()
            print(f"Instagram Graph API OK: @{info.get('username', '?')} (id={info.get('id', '?')})")
            return

        if args.refresh_token:
            refreshed = refresh_graph_token()
            print(json.dumps(refreshed, indent=2))
            return

        if args.insights_report:
            from scripts.ig_insights import generate_insights_report

            rep = generate_insights_report(limit=args.insights_limit)
            print(
                f"Insights saved ({rep['reels_count']} Reels, {rep['span_days']}d span, "
                f"best slot={rep['best_slot_ist']}):\n  CSV: {rep['csv_path']}\n  MD : {rep['md_path']}"
            )
            return

        if args.reply_comments:
            from scripts.ig_insights import reply_first_hour_comments

            cnt = reply_first_hour_comments(dry_run=args.dry_run)
            print(f"Processed {cnt} first-hour Instagram comment reply(s).")
            return

        if args.login_only:
            with open_instagram_web_page(
                headless=True if args.headless else None,
                reauth=args.reauth,
            ):
                print(
                    f"Instagram Web login verified and saved to {DEFAULT_WEB_SESSION_PATH.name}! "
                    "Copy its contents into the IG_WEB_SESSION_JSON GitHub secret if using Actions."
                )
            return

        upload_reel(
            video_path=Path(args.video),
            caption=args.caption,
            title=args.title,
            headless=True if args.headless else None,
            video_url=args.video_url,
            cover_url=args.cover_url,
        )
    except Exception as exc:
        print(f"\nINSTAGRAM ERROR: {exc}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
