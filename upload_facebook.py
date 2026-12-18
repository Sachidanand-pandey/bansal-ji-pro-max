"""Upload Malik Ji Pro Max 3D Shorts to Facebook Page Reels via official Meta Graph API."""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from upload_instagram import (
    _ensure_1080x1920_mp4,
    build_reel_caption,
    load_episode_metadata,
)

ROOT = Path(__file__).resolve().parent
DEFAULT_FB_GRAPH_VERSION = "v26.0"
_RESOLVED_FB_PAGE_CACHE: dict[str, tuple[str, str]] = {}


def _fb_http_json(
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
        raise RuntimeError(f"Facebook Graph API HTTP {exc.code} on {url.split('?')[0]}: {err_body}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Facebook Graph API request failed on {url.split('?')[0]}: {exc}") from exc

    try:
        return json.loads(raw) if raw.strip() else {}
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Invalid JSON from Facebook Graph API: {raw[:300]}") from exc


def has_facebook_credentials() -> bool:
    """Return True when FB_PAGE_ACCESS_TOKEN is configured (FB_PAGE_ID optional if Page token resolves /me)."""
    return bool(os.environ.get("FB_PAGE_ACCESS_TOKEN", "").strip())


def _resolve_fb_page_info(base: str, token: str, configured_page_id: str = "") -> tuple[str, str]:
    cache_key = f"{base}:{configured_page_id}:{token[-12:]}"
    if cache_key in _RESOLVED_FB_PAGE_CACHE:
        return _RESOLVED_FB_PAGE_CACHE[cache_key]

    page_id = configured_page_id.strip()
    page_name = ""
    try:
        target = page_id or "me"
        query = urllib.parse.urlencode({"fields": "id,name", "access_token": token})
        info = _fb_http_json(f"{base}/{target}?{query}", method="GET", timeout=30)
        resolved_id = str(info.get("id", "")).strip()
        page_name = str(info.get("name", "")).strip()
        if resolved_id and not page_id:
            page_id = resolved_id
    except Exception:
        pass

    if not page_id:
        raise RuntimeError("Missing FB_PAGE_ID and could not resolve Page ID from FB_PAGE_ACCESS_TOKEN.")
    _RESOLVED_FB_PAGE_CACHE[cache_key] = (page_id, page_name)
    return page_id, page_name


def _fb_graph_config() -> tuple[str, str, str, str]:
    token = os.environ.get("FB_PAGE_ACCESS_TOKEN", "").strip()
    if not token:
        raise RuntimeError("Missing FB_PAGE_ACCESS_TOKEN.")
    version = os.environ.get("FB_GRAPH_VERSION", "").strip() or DEFAULT_FB_GRAPH_VERSION
    base = f"https://graph.facebook.com/{version}"
    configured_page_id = os.environ.get("FB_PAGE_ID", "").strip()
    page_id, page_name = _resolve_fb_page_info(base, token, configured_page_id=configured_page_id)
    if page_name:
        print(f"[Facebook] Verified Page '{page_name}' (id={page_id}).", flush=True)
    return base, version, page_id, token


def check_facebook_credentials() -> dict:
    """Verify FB_PAGE_ACCESS_TOKEN and FB_PAGE_ID against the Facebook Graph API."""
    base, _version, page_id, token = _fb_graph_config()
    query = urllib.parse.urlencode({"fields": "id,name", "access_token": token})
    return _fb_http_json(f"{base}/{page_id}?{query}", method="GET", timeout=30)


def exchange_for_permanent_page_token(
    app_id: str,
    app_secret: str,
    short_user_token: str,
    page_id: str = "",
    graph_version: str = DEFAULT_FB_GRAPH_VERSION,
) -> dict:
    """Exchange a short-lived Meta User token into a permanent never-expiring Page Access Token."""
    ver = graph_version.strip() or DEFAULT_FB_GRAPH_VERSION
    base = f"https://graph.facebook.com/{ver}"
    ex_query = urllib.parse.urlencode(
        {
            "grant_type": "fb_exchange_token",
            "client_id": app_id.strip(),
            "client_secret": app_secret.strip(),
            "fb_exchange_token": short_user_token.strip(),
        }
    )
    long_user = _fb_http_json(f"{base}/oauth/access_token?{ex_query}", method="GET", timeout=30)
    long_user_tok = str(long_user.get("access_token", "")).strip()
    if not long_user_tok:
        raise RuntimeError(f"Failed to exchange user token: {long_user}")

    acc_query = urllib.parse.urlencode({"fields": "id,name,access_token", "access_token": long_user_tok})
    accounts = _fb_http_json(f"{base}/me/accounts?{acc_query}", method="GET", timeout=30)
    pages = accounts.get("data", []) or []
    if not pages:
        raise RuntimeError(
            "No Facebook Pages returned under /me/accounts. Ensure 'pages_show_list', "
            "'pages_read_engagement', and 'pages_manage_posts' permissions were granted."
        )

    want = page_id.strip()
    chosen = next((p for p in pages if str(p.get("id", "")).strip() == want), None) if want else pages[0]
    if not chosen:
        available = ", ".join(f"{p.get('name', '?')} ({p.get('id', '?')})" for p in pages)
        raise RuntimeError(f"Page ID '{want}' not found in /me/accounts. Found: {available}")
    return {
        "page_id": str(chosen.get("id", "")).strip(),
        "page_name": str(chosen.get("name", "")).strip(),
        "page_access_token": str(chosen.get("access_token", "")).strip(),
    }


def has_facebook_reel_uploaded_today(tz_offset_hours: float = 5.5) -> bool:
    """Return True if the configured Facebook Page already published a Reel today (IST)."""
    if not has_facebook_credentials():
        return False
    try:
        base, _version, page_id, token = _fb_graph_config()
        query = urllib.parse.urlencode({"fields": "id,updated_time", "limit": "5", "access_token": token})
        res = _fb_http_json(f"{base}/{page_id}/video_reels?{query}", method="GET", timeout=30)
        tz = timezone(timedelta(hours=tz_offset_hours))
        today_local = datetime.now(tz).date()
        for item in res.get("data", []) or []:
            ts_raw = str(item.get("updated_time") or item.get("created_time") or "").strip()
            if not ts_raw:
                continue
            normalized = ts_raw.replace("Z", "+00:00")
            if len(normalized) > 5 and normalized[-5] in ("+", "-") and ":" not in normalized[-5:]:
                normalized = f"{normalized[:-2]}:{normalized[-2:]}"
            dt_utc = datetime.fromisoformat(normalized)
            if dt_utc.astimezone(tz).date() == today_local:
                return True
    except Exception as exc:
        print(f"  [Schedule Check] Could not check today's Facebook Reels ({exc}); continuing.")
    return False


def _poll_fb_reel_ready(base: str, video_id: str, token: str, timeout_sec: float = 90.0) -> None:
    deadline = time.monotonic() + timeout_sec
    while time.monotonic() < deadline:
        query = urllib.parse.urlencode({"fields": "status", "access_token": token})
        try:
            res = _fb_http_json(f"{base}/{video_id}?{query}", method="GET", timeout=30)
        except Exception:
            return
        status = res.get("status") if isinstance(res.get("status"), dict) else {}
        phase = str(status.get("video_status") or status.get("publishing_phase", {}).get("status", "")).lower()
        if phase in ("ready", "complete", "published"):
            return
        if phase in ("error", "failed"):
            raise RuntimeError(f"Facebook Reel processing failed for {video_id}: {res}")
        time.sleep(5.0)


def upload_facebook_reel(
    video_path: Path,
    caption: str | None = None,
    title: str | None = None,
    episode_json: Path = ROOT / "godot_3d" / "assets" / "episode.json",
    video_url: str | None = None,
    video_state: str = "PUBLISHED",
) -> str:
    """Publish a 1080x1920 vertical MP4 to the configured Facebook Page using official Reels Graph API."""
    if not video_path.exists():
        raise FileNotFoundError(f"Video file not found: {video_path}")
    base, version, page_id, token = _fb_graph_config()

    upload_video_path = _ensure_1080x1920_mp4(video_path)
    meta = load_episode_metadata(episode_json)
    final_caption = caption or build_reel_caption(title=title, episode_json=episode_json)
    reel_title = str(title or meta.get("screen_title") or meta.get("title") or "").strip()[:120]

    print(f"[Facebook] Initializing Page Reel upload on {base}/{page_id}/video_reels...", flush=True)
    start_res = _fb_http_json(
        f"{base}/{page_id}/video_reels",
        method="POST",
        form_data={
            "upload_phase": "start",
            "access_token": token,
        },
        timeout=60,
    )
    video_id = str(start_res.get("video_id", "")).strip()
    upload_url = str(start_res.get("upload_url", "")).strip() or (
        f"https://rupload.facebook.com/video-upload/{version}/{video_id}"
    )
    if not video_id:
        raise RuntimeError(f"Facebook Graph API did not return video_id: {start_res}")

    public_url = (video_url or os.environ.get("FB_VIDEO_URL", "")).strip()
    if public_url:
        print(f"[Facebook] Attaching hosted MP4 URL to {upload_url}...", flush=True)
        up_res = _fb_http_json(
            upload_url,
            method="POST",
            raw_bytes=b"",
            headers={
                "Authorization": f"OAuth {token}",
                "file_url": public_url,
            },
            timeout=300,
        )
    else:
        video_bytes = upload_video_path.read_bytes()
        size_mb = len(video_bytes) / (1024 * 1024)
        print(f"[Facebook] Uploading {upload_video_path.name} ({size_mb:.1f} MB) to {upload_url}...", flush=True)
        up_res = _fb_http_json(
            upload_url,
            method="POST",
            raw_bytes=video_bytes,
            headers={
                "Authorization": f"OAuth {token}",
                "offset": "0",
                "file_size": str(len(video_bytes)),
            },
            timeout=300,
        )
    if up_res.get("success") is False:
        raise RuntimeError(f"Facebook Reel upload step failed: {up_res}")

    finish_form: dict[str, str] = {
        "upload_phase": "finish",
        "video_id": video_id,
        "video_state": video_state,
        "description": final_caption,
        "access_token": token,
    }
    if reel_title:
        finish_form["title"] = reel_title
    finish_res = _fb_http_json(
        f"{base}/{page_id}/video_reels",
        method="POST",
        form_data=finish_form,
        timeout=120,
    )
    if finish_res.get("success") is False:
        raise RuntimeError(f"Facebook Reel finish step failed: {finish_res}")

    _poll_fb_reel_ready(base, video_id, token, timeout_sec=60.0)
    print(f"FACEBOOK REEL PUBLISHED via Official Graph API! Video id: {video_id} (Page {page_id})", flush=True)

    if meta:
        try:
            from scripts.episode_3d_generator import record_upload_history

            record_upload_history(ROOT, meta, video_id=f"fb_{video_id}")
        except Exception:
            pass
    return video_id


def upload_facebook_reel_if_configured(
    video_path: Path,
    caption: str | None = None,
    title: str | None = None,
    episode_json: Path = ROOT / "godot_3d" / "assets" / "episode.json",
) -> str | None:
    if not has_facebook_credentials():
        print("Facebook credentials not configured; skipping Facebook Page upload.")
        return None
    return upload_facebook_reel(
        video_path=video_path,
        caption=caption,
        title=title,
        episode_json=episode_json,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Upload Malik Ji Pro Max 3D Short to Facebook Page Reels")
    parser.add_argument(
        "--video",
        default=str(ROOT / "output" / f"episode_3d_{date.today().isoformat()}.mp4"),
        help="Path to MP4 file to upload",
    )
    parser.add_argument("--title", default=None, help="Optional Reel title")
    parser.add_argument("--caption", default=None, help="Override full Facebook Reel caption")
    parser.add_argument("--video-url", default=None, help="Optional public MP4 URL instead of binary upload")
    parser.add_argument(
        "--state",
        choices=["PUBLISHED", "DRAFT"],
        default="PUBLISHED",
        help="Facebook Reel state (default: PUBLISHED)",
    )
    parser.add_argument("--check-graph", action="store_true", help="Verify FB_PAGE_ACCESS_TOKEN and FB_PAGE_ID")
    parser.add_argument("--get-page-token", action="store_true", help="Exchange short user token into permanent Page token")
    parser.add_argument("--app-id", default=None, help="Meta App ID (for --get-page-token)")
    parser.add_argument("--app-secret", default=None, help="Meta App Secret (for --get-page-token)")
    parser.add_argument("--user-token", default=None, help="Short-lived User Access Token (for --get-page-token)")
    parser.add_argument("--page-id", default=None, help="Target Facebook Page ID (for --get-page-token)")
    args = parser.parse_args()

    try:
        if args.get_page_token:
            if not (args.app_id and args.app_secret and args.user_token):
                raise RuntimeError("--get-page-token requires --app-id, --app-secret, and --user-token.")
            res = exchange_for_permanent_page_token(
                app_id=args.app_id,
                app_secret=args.app_secret,
                short_user_token=args.user_token,
                page_id=args.page_id or os.environ.get("FB_PAGE_ID", ""),
            )
            print(json.dumps(res, indent=2, ensure_ascii=False))
            return

        if args.check_graph:
            info = check_facebook_credentials()
            print(f"Facebook Graph API OK: {info.get('name', '?')} (page_id={info.get('id', '?')})")
            return

        upload_facebook_reel(
            video_path=Path(args.video),
            caption=args.caption,
            title=args.title,
            video_url=args.video_url,
            video_state=args.state,
        )
    except Exception as exc:
        print(f"\nFACEBOOK ERROR: {exc}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
