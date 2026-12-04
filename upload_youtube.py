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

ROOT = Path(__file__).resolve().parent
SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly",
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

    creds = None
    if token_path.exists():
        creds = Credentials.from_authorized_user_file(str(token_path), SCOPES)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        elif os.environ.get("CI") or os.environ.get("GITHUB_ACTIONS"):
            raise RuntimeError(
                "No valid refreshable YouTube credentials found in CI. "
                "Update the YOUTUBE_TOKEN_JSON GitHub secret from your local token.json."
            )
        else:
            flow = InstalledAppFlow.from_client_secrets_file(str(client_secret_path), SCOPES)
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
    return build("youtube", "v3", http=authorized_http)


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


def upload_video(
    video_path: Path,
    title: str | None = None,
    description: str | None = None,
    tags: list[str] | None = None,
    privacy: str = "public",
    episode_json: Path = ROOT / "godot_3d" / "assets" / "episode.json",
) -> str:
    if not video_path.exists():
        raise FileNotFoundError(f"Video file not found: {video_path}")

    meta = load_episode_metadata(episode_json)
    final_title = (title or meta.get("youtube_title") or f"Malik Ji Pro Max {date.today()} #Shorts")[:100]
    if "#shorts" not in final_title.lower() and len(final_title) <= 92:
        final_title = f"{final_title} #Shorts"
    final_desc = description or meta.get(
        "youtube_description",
        "Malik Ji Pro Max — Daily Hindi Office Brainrot 3D Shorts!\n#MalikJiProMax #Shorts",
    )
    final_tags = _sanitize_youtube_tags(
        tags or meta.get("youtube_tags", ["Malik Ji Pro Max", "Office Comedy", "Brainrot", "Shorts"])
    )

    youtube = get_youtube_service()
    body = {
        "snippet": {
            "title": final_title,
            "description": final_desc,
            "tags": final_tags,
            "categoryId": "23",  # Comedy
            "defaultLanguage": "hi",
            "defaultAudioLanguage": "hi",
        },
        "status": {
            "privacyStatus": privacy,
            "selfDeclaredMadeForKids": False,
            "embeddable": True,
            "publicStatsViewable": True,
        },
    }

    media = MediaFileUpload(str(video_path), chunksize=4 * 1024 * 1024, resumable=True)
    request = youtube.videos().insert(part="snippet,status", body=body, media_body=media)

    print(f"Uploading '{final_title}' ({privacy})...", flush=True)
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
    parser.add_argument("--auth-only", action="store_true", help="Authenticate and verify channel only")
    parser.add_argument("--reauth", action="store_true", help="Clear saved token.json and re-select channel")
    args = parser.parse_args()

    try:
        if args.auth_only:
            yt = get_youtube_service(reauth=args.reauth)
            print_channel_info(yt)
            return

        upload_video(
            video_path=Path(args.video),
            title=args.title,
            description=args.description,
            privacy=args.privacy,
        )
    except Exception as exc:
        print(f"\nERROR: {exc}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
