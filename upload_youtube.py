import argparse
import http.client
import json
import os
import random
import re
import ssl
import sys
import time
import webbrowser
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import google_auth_httplib2
from google.auth.exceptions import RefreshError
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from googleapiclient.http import MediaFileUpload, build_http

from scripts.episode_3d_generator import record_upload_history
from scripts.shorts_algorithm import (
    build_boost_metadata_for_title,
    build_pinned_comment,
    compute_next_ist_peak_publish_at,
    format_algorithm_report,
    optimize_youtube_title,
)
from scripts.trending_seo import build_video_seo_package, fetch_live_trending_hashtags, get_instagram_profile_url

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
                token_scopes = list(dict.fromkeys(raw_tok["scopes"]))
        except Exception:
            pass
        creds = Credentials.from_authorized_user_file(str(token_path), token_scopes)

    if not creds or not creds.valid:
        refresh_err: Exception | None = None
        if creds and creds.expired and creds.refresh_token:
            try:
                creds.refresh(Request())
            except RefreshError as exc:
                refresh_err = exc
                creds = None

        if not creds or not creds.valid:
            fallback_tok = ROOT / "token_channel.json"
            if token_path == ROOT / "token.json" and not reauth and fallback_tok.exists():
                try:
                    print("  [Auth] token.json unavailable/expired; falling back to token_channel.json.")
                    return get_youtube_service(
                        client_secret_path=client_secret_path,
                        token_path=fallback_tok,
                        reauth=False,
                        boost_auth=True,
                    )
                except Exception:
                    pass

            if os.environ.get("CI") or os.environ.get("GITHUB_ACTIONS"):
                if refresh_err:
                    raise RuntimeError(
                        "YouTube OAuth token expired or revoked ('invalid_grant'). "
                        "Fix: (1) Run `python upload_youtube.py --reauth --boost-auth` locally in Chrome, "
                        "(2) Update GitHub secret YOUTUBE_TOKEN_JSON from the new token.json, and "
                        "(3) In Google Cloud Console -> OAuth consent screen, click 'Publish App' "
                        "so refresh tokens don't expire every 7 days."
                    ) from refresh_err
                raise RuntimeError(
                    "No valid refreshable YouTube credentials found in CI. "
                    "Update the YOUTUBE_TOKEN_JSON GitHub secret from your local token.json."
                )

            if refresh_err and not reauth and not (sys.stdin and sys.stdin.isatty()):
                raise RuntimeError(
                    "YouTube OAuth token expired/revoked. Run `python upload_youtube.py --reauth --boost-auth` interactively in Chrome."
                ) from refresh_err
            if refresh_err:
                print("  [Auth] Saved token expired/revoked; opening Chrome to re-authorize...")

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
    return (
        "https://www.googleapis.com/auth/youtube.force-ssl" in scopes
        or "https://www.googleapis.com/auth/youtube" in scopes
    )


def _has_comment_scope(youtube) -> bool:
    # commentThreads.insert requires youtube.force-ssl (plain youtube scope gets 403 insufficientPermissions).
    scopes = getattr(youtube, "_active_scopes", set())
    return "https://www.googleapis.com/auth/youtube.force-ssl" in scopes


def _get_boost_youtube_service(primary_yt, prefer_comment_scope: bool = False):
    """Return a YouTube service with boost permissions (token.json or fallback token_channel.json)."""
    checker = _has_comment_scope if prefer_comment_scope else _has_boost_scope
    if checker(primary_yt):
        return primary_yt
    ch_tok = ROOT / "token_channel.json"
    if ch_tok.exists():
        try:
            ch_yt = get_youtube_service(token_path=ch_tok, boost_auth=True)
            if checker(ch_yt):
                return ch_yt
        except Exception:
            pass
    if prefer_comment_scope:
        return _get_boost_youtube_service(primary_yt, prefer_comment_scope=False)
    return primary_yt


def _normalize_title_key(title: str) -> str:
    cleaned = re.sub(r"#\w+", "", (title or "").lower())
    return re.sub(r"[^a-z0-9\u0900-\u097f]+", " ", cleaned).strip()


def _fetch_channel_videos(youtube, max_results: int = 150) -> list[dict]:
    """Fetch recent uploaded videos (id, title, publishedAt) across pages."""
    ch = youtube.channels().list(part="id,contentDetails", mine=True).execute()
    items = ch.get("items", [])
    if not items:
        return []
    uploads_id = items[0]["contentDetails"]["relatedPlaylists"]["uploads"]
    videos: list[dict] = []
    page_token = None
    while len(videos) < max_results:
        pl = youtube.playlistItems().list(
            part="snippet",
            playlistId=uploads_id,
            maxResults=min(50, max_results - len(videos)),
            pageToken=page_token,
        ).execute()
        batch = pl.get("items", [])
        for it in batch:
            sn = it.get("snippet", {})
            vid = str(sn.get("resourceId", {}).get("videoId", "")).strip()
            if vid:
                videos.append({
                    "video_id": vid,
                    "title": str(sn.get("title", "")).strip(),
                    "publishedAt": str(sn.get("publishedAt", "")).strip(),
                })
        page_token = pl.get("nextPageToken")
        if not page_token or not batch:
            break
    return videos


def _find_duplicate_channel_video(youtube, candidate_title: str, ep_title: str = "") -> dict | None:
    cand_key = _normalize_title_key(candidate_title)
    ep_key = _normalize_title_key(ep_title)
    try:
        existing = _fetch_channel_videos(youtube, max_results=200)
    except Exception:
        return None
    for item in existing:
        ex_key = _normalize_title_key(item.get("title", ""))
        if not ex_key:
            continue
        if (cand_key and ex_key == cand_key) or (ep_key and len(ep_key) >= 12 and ep_key in ex_key):
            return item
    return None


def _ensure_series_playlist(youtube, playlist_title: str) -> str | None:
    """Find or create a public series playlist to boost session watch time."""
    resp = youtube.playlists().list(part="snippet,status", mine=True, maxResults=25).execute()
    for item in resp.get("items", []):
        if str(item.get("snippet", {}).get("title", "")).strip().lower() == playlist_title.strip().lower():
            return str(item["id"])
    ig_url = get_instagram_profile_url()
    created = youtube.playlists().insert(
        part="snippet,status",
        body={
            "snippet": {
                "title": playlist_title[:150],
                "description": (
                    "Malik Ji Pro Max — Daily 3D Hindi Office Comedy Shorts! "
                    "Salary day, appraisal, Monday morning aur WFH kaand sab ek playlist mein.\n"
                    f"Instagram: {ig_url}"
                ),
                "defaultLanguage": "hi",
            },
            "status": {"privacyStatus": "public"},
        },
    ).execute()
    created_id = str(created.get("id", "")) or None
    if created_id:
        # Allow YouTube API propagation before inserting the first playlist item.
        time.sleep(2.0)
    return created_id


def _playlist_has_video(youtube, playlist_id: str, video_id: str) -> bool:
    resp = youtube.playlistItems().list(part="id", playlistId=playlist_id, videoId=video_id, maxResults=1).execute()
    return bool(resp.get("items"))


def _add_video_to_series_playlist(youtube, video_id: str, playlist_title: str) -> bool:
    playlist_id = _ensure_series_playlist(youtube, playlist_title)
    if not playlist_id:
        return False
    for attempt in range(2):
        try:
            if _playlist_has_video(youtube, playlist_id, video_id):
                return False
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
            return True
        except HttpError as exc:
            if exc.resp.status == 404 and attempt == 0:
                time.sleep(2.0)
                continue
            raise
    return False


def _channel_already_commented(youtube, video_id: str, channel_id: str) -> bool:
    try:
        threads = youtube.commentThreads().list(part="snippet", videoId=video_id, maxResults=25).execute()
        for th in threads.get("items", []):
            author_id = (
                th.get("snippet", {})
                .get("topLevelComment", {})
                .get("snippet", {})
                .get("authorChannelId", {})
                .get("value", "")
            )
            if author_id == channel_id:
                return True
    except Exception:
        pass
    return False


def _post_engagement_comment(youtube, video_id: str, comment_text: str) -> bool:
    if not comment_text.strip():
        return False
    ch = youtube.channels().list(part="id", mine=True).execute()
    items = ch.get("items", [])
    if not items:
        return False
    channel_id = items[0]["id"]
    if _channel_already_commented(youtube, video_id, channel_id):
        return False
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
    return True


def _parse_iso_duration_sec(raw_dur: str) -> float:
    m = re.match(r"^PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?$", raw_dur or "")
    if not m:
        return 45.0
    h = int(m.group(1) or 0)
    mi = int(m.group(2) or 0)
    s = int(m.group(3) or 0)
    return float(h * 3600 + mi * 60 + s)


def build_channel_about_text(about_text: str | None = None, ig_url: str | None = None) -> str:
    """Load or build the YouTube channel About-text including Instagram cross-link."""
    resolved_ig = (ig_url or "").strip() or get_instagram_profile_url()
    if about_text:
        p = Path(about_text)
        raw = p.read_text(encoding="utf-8") if p.is_file() else str(about_text)
    else:
        default_file = ROOT / "branding" / "channel_about.txt"
        if default_file.exists():
            raw = default_file.read_text(encoding="utf-8")
        else:
            raw = (
                "Malik Ji Pro Max — Daily 3D Hindi Office Comedy Shorts!\n"
                "Salary Day, Appraisal, Monday Morning aur WFH comedy roz dekho.\n\n"
                "Instagram: {INSTAGRAM_URL}"
            )
    text = raw.replace("{INSTAGRAM_URL}", resolved_ig).strip()
    if resolved_ig not in text:
        text = f"{text}\n\nInstagram: {resolved_ig}"
    return text[:1000]


def setup_channel_branding(
    banner_path: Path = ROOT / "branding" / "channel_banner.png",
    about_text: str | None = None,
    ig_url: str | None = None,
) -> dict:
    """Upload channel banner and update YouTube channel About-text (brandingSettings)."""
    yt = _get_boost_youtube_service(get_youtube_service(boost_auth=True))
    if not _has_boost_scope(yt):
        raise RuntimeError(
            "Channel branding update requires youtube.force-ssl or youtube manage scope. "
            "Run `python upload_youtube.py --reauth --boost-auth` once in Chrome."
        )

    ch_resp = yt.channels().list(part="id,snippet,brandingSettings", mine=True).execute()
    items = ch_resp.get("items", [])
    if not items:
        raise RuntimeError("No YouTube channel found for the authenticated account.")
    channel = items[0]
    channel_id = channel["id"]

    banner_url = ""
    if banner_path.exists():
        mime = "image/jpeg" if banner_path.suffix.lower() in (".jpg", ".jpeg") else "image/png"
        media = MediaFileUpload(str(banner_path), mimetype=mime)
        banner_res = yt.channelBanners().insert(media_body=media).execute()
        banner_url = str(banner_res.get("url", "")).strip()
        print(f"  [Channel] Uploaded channel banner from {banner_path.name}: {banner_url}")
    else:
        print(f"  [Channel] Banner file not found ({banner_path}); updating About-text only.")

    final_about = build_channel_about_text(about_text=about_text, ig_url=ig_url)
    branding = dict(channel.get("brandingSettings") or {})
    ch_cfg = dict(branding.get("channel") or {})
    ch_cfg["description"] = final_about
    img_cfg = dict(branding.get("image") or {})
    if banner_url:
        img_cfg["bannerExternalUrl"] = banner_url
    branding["channel"] = ch_cfg
    if img_cfg:
        branding["image"] = img_cfg

    yt.channels().update(
        part="brandingSettings",
        body={"id": channel_id, "brandingSettings": branding},
    ).execute()
    print(f"  [Channel] Updated channel About-text & branding for {channel_id}.")
    return {"channel_id": channel_id, "banner_url": banner_url, "about_text": final_about}


def group_all_shorts_into_playlist(
    playlist_title: str = "Malik Ji Pro Max — Office Comedy Shorts",
    max_videos: int = 100,
) -> list[str]:
    """Group all channel Shorts into the public series playlist without rewriting metadata."""
    yt = _get_boost_youtube_service(get_youtube_service(boost_auth=True))
    if not _has_boost_scope(yt):
        raise RuntimeError(
            "Playlist grouping requires youtube.force-ssl or youtube manage scope. "
            "Run `python upload_youtube.py --reauth --boost-auth` once in Chrome."
        )
    playlist_id = _ensure_series_playlist(yt, playlist_title)
    if not playlist_id:
        return []
    videos = _fetch_channel_videos(yt, max_results=max_videos)
    added_ids: list[str] = []
    for v in videos:
        vid = v["video_id"]
        try:
            if not _playlist_has_video(yt, playlist_id, vid):
                yt.playlistItems().insert(
                    part="snippet",
                    body={
                        "snippet": {
                            "playlistId": playlist_id,
                            "resourceId": {"kind": "youtube#video", "videoId": vid},
                        }
                    },
                ).execute()
                print(f"  [Playlist] Added {vid} ({v.get('title', '')[:45]}) -> '{playlist_title}'")
                added_ids.append(vid)
        except Exception as exc:
            print(f"  [Playlist] Skipped {vid} ({exc})")
    print(f"  [Playlist] Done! Checked {len(videos)} video(s), added {len(added_ids)} new to '{playlist_title}'.")
    return added_ids


def boost_existing_videos(
    video_id: str | None = None,
    max_videos: int = 10,
    playlist_title: str = "Malik Ji Pro Max — Office Comedy Shorts",
    force_seo: bool = True,
    preserve_titles: bool = True,
    backup_path: Path | None = None,
) -> list[str]:
    """Optimize video-specific SEO descriptions, 5h trending hashtags, tags, playlist & poll comments."""
    yt = _get_boost_youtube_service(get_youtube_service(boost_auth=True))
    if not _has_boost_scope(yt):
        raise RuntimeError(
            "Boost requires youtube.force-ssl or youtube manage scope. "
            "Run `python upload_youtube.py --reauth --boost-auth` once in Chrome."
        )
    comment_yt = _get_boost_youtube_service(yt, prefer_comment_scope=True)
    can_comment = _has_comment_scope(comment_yt)
    if not can_comment:
        print(
            "  [Boost] Note: Engagement poll comments need `youtube.force-ssl` scope — "
            "run `python upload_youtube.py --reauth --boost-auth` once in Chrome to unlock auto-comments."
        )

    live_trends = fetch_live_trending_hashtags(youtube=yt, hours=5, force_refresh=True)
    print(
        f"  [SEO] Live 5h India trends ({live_trends.get('fetched_at_ist', 'offline')}): "
        f"{' '.join((live_trends.get('trending_hashtags_5h') or [])[:10])}"
    )

    if video_id:
        target_ids = [video_id.strip()]
    else:
        recent = _fetch_channel_videos(yt, max_results=max_videos)
        target_ids = [r["video_id"] for r in recent]

    if not target_ids:
        print("No channel videos found to boost.")
        return []

    v_resp = yt.videos().list(part="id,snippet,status,contentDetails", id=",".join(target_ids[:50])).execute()
    items = v_resp.get("items", [])

    if items:
        bak_file = backup_path or (ROOT / ".cache" / f"seo_backup_{date.today().isoformat()}.json")
        try:
            bak_file.parent.mkdir(parents=True, exist_ok=True)
            bak_snapshot = [
                {
                    "id": it["id"],
                    "title": it.get("snippet", {}).get("title"),
                    "description": it.get("snippet", {}).get("description"),
                    "tags": it.get("snippet", {}).get("tags"),
                    "categoryId": it.get("snippet", {}).get("categoryId"),
                }
                for it in items
            ]
            bak_file.write_text(json.dumps(bak_snapshot, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception:
            pass

    boosted_ids: list[str] = []
    for v in items:
        vid = v["id"]
        snip = v.get("snippet", {})
        status = v.get("status", {})
        dur_sec = _parse_iso_duration_sec(v.get("contentDetails", {}).get("duration", ""))
        if dur_sec == 0.0:
            print(f"  [Warning] Video {vid} has 0s duration (processing may be stuck on YouTube).")
        if status.get("privacyStatus") == "private" and not video_id and not status.get("publishAt"):
            print(f"  [Boost] Skipping private video {vid} ({snip.get('title', '')})")
            continue

        raw_title = str(snip.get("title", "Malik Ji Pro Max #Shorts"))
        clean_raw_title = re.sub(r"\s*\|\s*Malik Ji Pro\.{3}\s*", " ", raw_title).strip()
        boost_meta = build_boost_metadata_for_title(
            clean_raw_title,
            duration_sec=dur_sec or 45.0,
            youtube=yt,
            live_trends=live_trends,
            preserve_title=preserve_titles,
        )
        existing_desc = str(snip.get("description", "")).strip()
        existing_tags = list(snip.get("tags") or [])
        merged_tags = _sanitize_youtube_tags(boost_meta["tags"])

        needs_seo_upgrade = (
            snip.get("categoryId") != "23"
            or snip.get("defaultLanguage") != "hi"
            or snip.get("defaultAudioLanguage") != "hi"
            or ("#shorts" not in raw_title.lower() and (dur_sec or 45.0) <= 180.0)
            or ("malik ji pro..." in raw_title.lower())
            or len(existing_tags) < 6
            or len(existing_desc) < 120
            or (
                force_seo
                and (
                    snip.get("title", "").strip() != boost_meta["title"].strip()
                    or existing_desc != boost_meta["description"].strip()
                    or [t.lower() for t in existing_tags] != [t.lower() for t in merged_tags]
                )
            )
        )
        if needs_seo_upgrade:
            snip["title"] = boost_meta["title"]
            snip["description"] = boost_meta["description"]
            snip["tags"] = merged_tags
            snip["categoryId"] = "23"
            snip["defaultLanguage"] = "hi"
            snip["defaultAudioLanguage"] = "hi"
            try:
                yt.videos().update(part="snippet", body={"id": vid, "snippet": snip}).execute()
                print(
                    f"  [Boost] Upgraded video-specific SEO & 5h hashtags [{boost_meta.get('topic_id')}] "
                    f"for {vid}: {snip['title']}"
                )
            except HttpError as exc:
                print(f"  [Boost] Metadata update failed for {vid} ({exc})")
        else:
            print(f"  [Boost] SEO & 5h hashtags already up-to-date for {vid}: {raw_title}")

        try:
            _add_video_to_series_playlist(yt, vid, playlist_title)
        except Exception as exc:
            print(f"  [Boost] Playlist skipped for {vid} ({exc})")

        if can_comment:
            try:
                _post_engagement_comment(comment_yt, vid, boost_meta["pinned_comment"])
            except Exception as exc:
                print(f"  [Boost] Comment skipped for {vid} ({exc})")

        boosted_ids.append(vid)
    return boosted_ids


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
    allow_duplicate: bool = False,
) -> str:
    if not video_path.exists():
        raise FileNotFoundError(f"Video file not found: {video_path}")

    meta = load_episode_metadata(episode_json)
    if meta:
        print(format_algorithm_report(meta))

    youtube = get_youtube_service()
    live_trends = fetch_live_trending_hashtags(youtube=youtube, hours=5)
    total_dur = sum(float(s.get("duration", 3.0)) for s in (meta.get("shots") or [])) or 35.0
    raw_title = title or meta.get("youtube_title") or f"Malik Ji Pro Max {date.today()} #Shorts"

    seo_pkg = build_video_seo_package(
        title=raw_title,
        ep_title=str(meta.get("title", "")),
        slug=str(meta.get("slug", "")),
        shots=meta.get("shots") or [],
        notice_board=str(meta.get("notice_board", "")),
        laptop_chat=meta.get("laptop_chat") if isinstance(meta.get("laptop_chat"), dict) else None,
        duration_sec=total_dur,
        youtube=youtube,
        live_trends=live_trends,
        preserve_title=bool(title),
    )

    final_title = (
        optimize_youtube_title(
            title,
            str(meta.get("title", "Malik Ji Pro Max")),
            location=str(meta.get("location", "office")),
            total_duration_sec=total_dur,
        )
        if title
        else seo_pkg["youtube_title"]
    )
    final_desc = description or seo_pkg["youtube_description"]
    final_tags = _sanitize_youtube_tags(tags or seo_pkg["youtube_tags"])
    print(
        f"  [SEO] Applied video-specific rank builder [{seo_pkg['topic_id']}] + 5h trends: "
        f"{' '.join(seo_pkg['youtube_hashtags'][:8])}"
    )

    if not allow_duplicate:
        dup = _find_duplicate_channel_video(youtube, final_title, str(meta.get("title", "")))
        if dup:
            print(
                f"  [Duplicate Guard] Skipping upload: '{dup['title']}' ({dup['video_id']}) "
                "is already uploaded on this channel."
            )
            if meta:
                record_upload_history(ROOT, meta, video_id=dup["video_id"])
            return dup["video_id"]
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
    if meta:
        record_upload_history(ROOT, meta, video_id=video_id)

    boost_yt = _get_boost_youtube_service(youtube)
    comment_yt = _get_boost_youtube_service(youtube, prefer_comment_scope=True)
    has_playlist_scope = _has_boost_scope(boost_yt)
    has_comment_scope = _has_comment_scope(comment_yt)
    if add_to_playlist or has_playlist_scope:
        if has_playlist_scope:
            try:
                playlist_title = str(meta.get("playlist_title") or "Malik Ji Pro Max — Office Comedy Shorts")
                _add_video_to_series_playlist(boost_yt, video_id, playlist_title)
            except Exception as exc:
                print(f"  [Boost] Playlist add skipped ({exc})")
        elif add_to_playlist:
            print("  [Boost] Playlist skipped: run `python upload_youtube.py --reauth --boost-auth` to grant youtube.force-ssl.")

    if pin_comment or has_comment_scope:
        if has_comment_scope:
            try:
                comment_text = str(meta.get("pinned_comment") or build_pinned_comment(meta))
                _post_engagement_comment(comment_yt, video_id, comment_text)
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
    parser.add_argument("--allow-duplicate", action="store_true", help="Allow uploading even if a matching title already exists")
    parser.add_argument("--boost-existing", action="store_true", help="Boost already-uploaded channel Shorts (SEO description, 5h trending #, tags, playlist, poll)")
    parser.add_argument("--boost-video", default=None, help="Specific YouTube video ID to boost")
    parser.add_argument("--group-playlist", action="store_true", help="Group all channel Shorts into the series playlist")
    parser.add_argument("--setup-channel", action="store_true", help="Upload channel banner and update YouTube channel About-text")
    parser.add_argument("--banner", default=str(ROOT / "branding" / "channel_banner.png"), help="Path to channel banner image")
    parser.add_argument("--about-text", default=None, help="Custom channel About-text string or .txt path")
    parser.add_argument("--ig-url", default=None, help="Instagram profile URL to include in descriptions and About-text")
    parser.add_argument("--limit", type=int, default=25, help="Max recent videos to boost/group")
    parser.add_argument("--no-force-seo", action="store_true", help="Skip rewriting existing long descriptions during --boost-existing")
    parser.add_argument("--update-titles", action="store_true", help="Also shorten/reformat existing video titles during --boost-existing")
    parser.add_argument("--trending-report", action="store_true", help="Print live 5-hour India trending hashtags and search suggestions")
    parser.add_argument("--auth-only", action="store_true", help="Authenticate and verify channel only")
    parser.add_argument("--reauth", action="store_true", help="Clear saved token.json and re-select channel")
    parser.add_argument("--boost-auth", action="store_true", help="Include youtube.force-ssl scope for playlist & comment boost")
    args = parser.parse_args()

    if args.ig_url:
        os.environ["IG_PROFILE_URL"] = args.ig_url.strip()

    try:
        if args.auth_only:
            yt = get_youtube_service(reauth=args.reauth, boost_auth=args.boost_auth)
            print_channel_info(yt)
            return

        if args.setup_channel:
            setup_channel_branding(
                banner_path=Path(args.banner),
                about_text=args.about_text,
                ig_url=args.ig_url,
            )
            if args.group_playlist:
                group_all_shorts_into_playlist(max_videos=max(args.limit, 100))
            return

        if args.group_playlist:
            group_all_shorts_into_playlist(max_videos=max(args.limit, 100))
            return

        if args.trending_report:
            yt = get_youtube_service()
            snap = fetch_live_trending_hashtags(youtube=yt, hours=5, force_refresh=True)
            print(json.dumps(snap, ensure_ascii=False, indent=2))
            return

        if args.boost_existing or args.boost_video:
            boosted = boost_existing_videos(
                video_id=args.boost_video,
                max_videos=args.limit,
                force_seo=not args.no_force_seo,
                preserve_titles=not args.update_titles,
            )
            print(f"BOOST COMPLETE! Updated/verified {len(boosted)} video(s).")
            return

        upload_video(
            video_path=Path(args.video),
            title=args.title,
            description=args.description,
            privacy=args.privacy,
            schedule_peak=args.schedule_peak,
            pin_comment=args.pin_comment,
            add_to_playlist=args.playlist,
            allow_duplicate=args.allow_duplicate,
        )
    except Exception as exc:
        print(f"\nERROR: {exc}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
