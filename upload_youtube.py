import argparse
import http.client
import json
import os
import random
import ssl
import sys
import time
import webbrowser
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import google_auth_httplib2
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from googleapiclient.http import MediaFileUpload, build_http

from scripts.shorts_algorithm import (
    build_pinned_comment,
    compute_next_ist_peak_publish_at,
    format_algorithm_report,
    optimize_youtube_title,
)

ROOT = Path(__file__).resolve().parent
SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly",
]
BOOST_SCOPES = [
    *SCOPES,
    "https://www.googleapis.com/auth/youtube.force-ssl",
]
RETRIABLE_STATUS_CODES = {500, 502, 503, 504}
RETRIABLE_EXCEPTIONS = (TimeoutError, ConnectionError, ssl.SSLError, http.client.HTTPException)
MAX_CHUNK_RETRIES = 6


def _find_chrome_browser() -> str | None:
    candidates = [
        Path("C:/Program Files/Google/Chrome/Application/chrome.exe"),
        Path("C:/Program Files (x86)/Google/Chrome/Application/chrome.exe"),
        Path(os.environ.get("LOCALAPPDATA", "")) / "Google/Chrome/Application/chrome.exe",
    ]
    for path in candidates:
        if path.exists():
            webbrowser.register("chrome", None, webbrowser.BackgroundBrowser(str(path)))
            return "chrome"
    return None


def get_youtube_service(
    client_secret_path: Path = ROOT / "client_secret.json",
    token_path: Path = ROOT / "token.json",
    reauth: bool = False,
    boost_auth: bool = False,
):
    if not client_secret_path.exists():
        raise FileNotFoundError(
            f"Missing {client_secret_path.name} in {ROOT}.\n"
            "Download your Desktop App OAuth JSON from Google Cloud Console "
            "(APIs & Services -> Credentials -> Create OAuth Client ID -> Desktop App) "
            "and save it as client_secret.json."
        )

    if reauth and token_path.exists():
        token_path.unlink()

    requested_scopes = BOOST_SCOPES if boost_auth else SCOPES
    creds = None
    if token_path.exists():
        # Preserve already-granted scopes (e.g. youtube.force-ssl) when loading token.json
        token_scopes = requested_scopes
        try:
            raw_tok = json.loads(token_path.read_text(encoding="utf-8"))
            if isinstance(raw_tok.get("scopes"), list) and raw_tok["scopes"]:
                token_scopes = list(dict.fromkeys([*raw_tok["scopes"], *SCOPES]))
        except Exception:
            pass
        creds = Credentials.from_authorized_user_file(str(token_path), token_scopes)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        elif os.environ.get("CI") or os.environ.get("GITHUB_ACTIONS"):
            raise RuntimeError(
                "No valid refreshable YouTube credentials found in CI. "
                "Update the YOUTUBE_TOKEN_JSON GitHub secret from your local token.json."
            )
        else:
            flow = InstalledAppFlow.from_client_secrets_file(str(client_secret_path), requested_scopes)
            browser_name = _find_chrome_browser()
            creds = flow.run_local_server(
                port=0,
                browser=browser_name,
                prompt="select_account consent",
            )
        token_path.write_text(creds.to_json(), encoding="utf-8")

    http_client = build_http()
    http_client.timeout = 180
    authorized_http = google_auth_httplib2.AuthorizedHttp(creds, http=http_client)
    youtube = build("youtube", "v3", http=authorized_http)
    youtube._active_scopes = set(getattr(creds, "scopes", None) or [])
    return youtube


def print_channel_info(youtube) -> None:
    resp = youtube.channels().list(part="snippet", mine=True).execute()
    items = resp.get("items", [])
    if items:
        snippet = items[0]["snippet"]
        print(f"Authenticated YouTube channel: {snippet.get('title')} ({items[0]['id']})")
    else:
        print("Authenticated, but no YouTube channel was returned for this Google account.")


def has_video_uploaded_today(tz_offset_hours: float = 5.5) -> bool:
    """Return True if the authenticated YouTube channel already uploaded a video today (IST)."""
    try:
        youtube = get_youtube_service()
        ch = youtube.channels().list(part="contentDetails", mine=True).execute()
        items = ch.get("items", [])
        if not items:
            return False
        uploads_id = items[0]["contentDetails"]["relatedPlaylists"]["uploads"]
        pl = youtube.playlistItems().list(part="snippet", playlistId=uploads_id, maxResults=5).execute()
        tz = timezone(timedelta(hours=tz_offset_hours))
        today_local = datetime.now(tz).date()
        for it in pl.get("items", []):
            published_raw = it.get("snippet", {}).get("publishedAt", "")
            if not published_raw:
                continue
            dt_utc = datetime.fromisoformat(published_raw.replace("Z", "+00:00"))
            if dt_utc.astimezone(tz).date() == today_local:
                return True
    except Exception as exc:
        print(f"  [Schedule Check] Could not check today's uploads ({exc}); continuing.")
    return False


def load_episode_metadata(episode_json: Path) -> dict:
    if episode_json.exists():
        return json.loads(episode_json.read_text(encoding="utf-8"))
    return {}


def _sanitize_youtube_tags(raw_tags: list[str] | None) -> list[str]:
    """Deduplicate and enforce YouTube's 500-character combined tag limit."""
    seen: set[str] = set()
    clean: list[str] = []
    total_chars = 0
    for tag in raw_tags or []:
        t = str(tag).strip()
        key = t.lower()
        if not t or key in seen:
            continue
        added = len(t) + (1 if clean else 0)
        if total_chars + added > 460:
            break
        seen.add(key)
        clean.append(t)
        total_chars += added
    return clean


def _has_boost_scope(youtube) -> bool:
    scopes = getattr(youtube, "_active_scopes", set())
    return "https://www.googleapis.com/auth/youtube.force-ssl" in scopes


def _ensure_series_playlist(youtube, playlist_title: str) -> str | None:
    """Find or create a public series playlist to boost session watch time."""
    resp = youtube.playlists().list(part="snippet,status", mine=True, maxResults=25).execute()
    for item in resp.get("items", []):
        if str(item.get("snippet", {}).get("title", "")).strip().lower() == playlist_title.strip().lower():
            return str(item["id"])
    created = youtube.playlists().insert(
        part="snippet,status",
        body={
            "snippet": {
                "title": playlist_title[:150],
                "description": (
                    "Malik Ji Pro Max — Daily 3D Hindi Office Comedy & Corporate Brainrot Shorts! "
                    "Binge all parts in order!"
                ),
                "defaultLanguage": "hi",
            },
            "status": {"privacyStatus": "public"},
        },
    ).execute()
    return str(created.get("id", "")) or None


def _add_video_to_series_playlist(youtube, video_id: str, playlist_title: str) -> None:
    playlist_id = _ensure_series_playlist(youtube, playlist_title)
    if not playlist_id:
        return
    youtube.playlistItems().insert(
        part="snippet",
        body={
            "snippet": {
                "playlistId": playlist_id,
                "resourceId": {"kind": "youtube#video", "videoId": video_id},
            }
        },
    ).execute()
    print(f"  [Boost] Added Short to series playlist: '{playlist_title}' ({playlist_id})")


def _post_engagement_comment(youtube, video_id: str, comment_text: str) -> None:
    if not comment_text.strip():
        return
    ch = youtube.channels().list(part="id", mine=True).execute()
    items = ch.get("items", [])
    if not items:
        return
    channel_id = items[0]["id"]
    youtube.commentThreads().insert(
        part="snippet",
        body={
            "snippet": {
                "channelId": channel_id,
                "videoId": video_id,
                "topLevelComment": {"snippet": {"textOriginal": comment_text[:1000]}},
            }
        },
    ).execute()
    print(f"  [Boost] Posted engagement comment poll on {video_id}!")


def upload_video(
    video_path: Path,
    title: str | None = None,
    description: str | None = None,
    tags: list[str] | None = None,
    privacy: str = "public",
    episode_json: Path = ROOT / "godot_3d" / "assets" / "episode.json",
    schedule_peak: bool = False,
    pin_comment: bool = False,
    add_to_playlist: bool = False,
) -> str:
    if not video_path.exists():
        raise FileNotFoundError(f"Video file not found: {video_path}")

    meta = load_episode_metadata(episode_json)
    if meta:
        print(format_algorithm_report(meta))

    raw_title = title or meta.get("youtube_title") or f"Malik Ji Pro Max {date.today()} #Shorts"
    total_dur = sum(float(s.get("duration", 3.0)) for s in (meta.get("shots") or [])) or 35.0
    final_title = optimize_youtube_title(
        raw_title,
        str(meta.get("title", "Malik Ji Pro Max")),
        location=str(meta.get("location", "office")),
        total_duration_sec=total_dur,
    )
    final_desc = description or meta.get(
        "youtube_description",
        "Malik Ji Pro Max — Daily Hindi Office Brainrot 3D Shorts!\n#MalikJiProMax #Shorts",
    )
    final_tags = _sanitize_youtube_tags(
        tags or meta.get("youtube_tags", ["Malik Ji Pro Max", "Office Comedy", "Brainrot", "Shorts"])
    )

    youtube = get_youtube_service()
    status_body: dict = {
        "privacyStatus": privacy,
        "selfDeclaredMadeForKids": False,
        "embeddable": True,
        "publicStatsViewable": True,
    }
    if schedule_peak:
        publish_at = compute_next_ist_peak_publish_at()
        status_body["privacyStatus"] = "private"
        status_body["publishAt"] = publish_at
        print(f"  [Boost] Scheduling Short for peak IST window: {publish_at}")

    body = {
        "snippet": {
            "title": final_title,
            "description": final_desc,
            "tags": final_tags,
            "categoryId": "23",  # Comedy
            "defaultLanguage": "hi",
            "defaultAudioLanguage": "hi",
        },
        "status": status_body,
    }

    media = MediaFileUpload(str(video_path), chunksize=4 * 1024 * 1024, resumable=True)
    request = youtube.videos().insert(
        part="snippet,status",
        body=body,
        media_body=media,
        notifySubscribers=True,
    )

    print(f"Uploading '{final_title}' ({status_body['privacyStatus']})...", flush=True)
    response = None
    retries = 0
    while response is None:
        try:
            status, response = request.next_chunk()
            retries = 0
            if status:
                print(f"  Upload progress: {int(status.progress() * 100)}%", flush=True)
        except HttpError as exc:
            if exc.resp.status not in RETRIABLE_STATUS_CODES or retries >= MAX_CHUNK_RETRIES:
                raise
            retries += 1
            delay = min(60.0, (2 ** retries) + random.uniform(0, 1))
            print(
                f"  Transient HTTP {exc.resp.status}; retrying chunk ({retries}/{MAX_CHUNK_RETRIES}) in {delay:.1f}s...",
                flush=True,
            )
            time.sleep(delay)
        except RETRIABLE_EXCEPTIONS as exc:
            if retries >= MAX_CHUNK_RETRIES:
                raise
            retries += 1
            delay = min(60.0, (2 ** retries) + random.uniform(0, 1))
            print(
                f"  Transient upload error ({exc}); retrying chunk ({retries}/{MAX_CHUNK_RETRIES}) in {delay:.1f}s...",
                flush=True,
            )
            time.sleep(delay)

    video_id = response["id"]
    short_url = f"https://youtube.com/shorts/{video_id}"
    print(f"UPLOAD COMPLETE! Video URL: {short_url}")

    # Post-upload Shorts boost actions (requires youtube.force-ssl scope in token.json)
    has_force_ssl = _has_boost_scope(youtube)
    if add_to_playlist or has_force_ssl:
        if has_force_ssl:
            try:
                playlist_title = str(meta.get("playlist_title") or "Malik Ji Pro Max — Office Comedy Shorts")
                _add_video_to_series_playlist(youtube, video_id, playlist_title)
            except Exception as exc:
                print(f"  [Boost] Playlist add skipped ({exc})")
        elif add_to_playlist:
            print("  [Boost] Playlist skipped: run `python upload_youtube.py --reauth --boost-auth` to grant youtube.force-ssl.")

    if pin_comment or has_force_ssl:
        if has_force_ssl:
            try:
                comment_text = str(meta.get("pinned_comment") or build_pinned_comment(meta))
                _post_engagement_comment(youtube, video_id, comment_text)
            except Exception as exc:
                print(f"  [Boost] Comment post skipped ({exc})")
        elif pin_comment:
            print("  [Boost] Engagement comment skipped: run `python upload_youtube.py --reauth --boost-auth` to grant youtube.force-ssl.")

    return video_id


def main() -> None:
    parser = argparse.ArgumentParser(description="Upload Malik Ji Pro Max 3D Short to YouTube")
    parser.add_argument(
        "--video",
        default=str(ROOT / "output" / f"episode_3d_{date.today().isoformat()}.mp4"),
        help="Path to MP4 file to upload",
    )
    parser.add_argument("--title", default=None, help="Override YouTube title")
    parser.add_argument("--description", default=None, help="Override YouTube description")
    parser.add_argument(
        "--privacy",
        choices=["private", "unlisted", "public"],
        default="public",
        help="YouTube privacy status (default: public)",
    )
    parser.add_argument("--schedule-peak", action="store_true", help="Schedule publishAt to next peak IST Shorts slot")
    parser.add_argument("--pin-comment", action="store_true", help="Post engagement poll comment right after upload")
    parser.add_argument("--playlist", action="store_true", help="Add Short to series playlist for session watch time")
    parser.add_argument("--auth-only", action="store_true", help="Authenticate and verify channel only")
    parser.add_argument("--reauth", action="store_true", help="Clear saved token.json and re-select channel")
    parser.add_argument("--boost-auth", action="store_true", help="Include youtube.force-ssl scope for playlist & comment boost")
    args = parser.parse_args()

    try:
        if args.auth_only:
            yt = get_youtube_service(reauth=args.reauth, boost_auth=args.boost_auth)
            print_channel_info(yt)
            return

        upload_video(
            video_path=Path(args.video),
            title=args.title,
            description=args.description,
            privacy=args.privacy,
            schedule_peak=args.schedule_peak,
            pin_comment=args.pin_comment,
            add_to_playlist=args.playlist,
        )
    except Exception as exc:
        print(f"\nERROR: {exc}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
