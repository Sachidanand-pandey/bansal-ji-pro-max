import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

from upload_instagram import build_reel_caption, has_instagram_credentials, upload_reel
from upload_youtube import get_youtube_service

ROOT = Path(__file__).resolve().parent
SYNC_STATE_PATH = ROOT / "ig_synced.json"
TEMP_DIR = ROOT / "temp_yt"


def list_channel_videos(max_results: int = 50) -> list[dict]:
    """Return uploaded YouTube videos in chronological order (oldest first)."""
    yt = get_youtube_service()
    ch = yt.channels().list(part="contentDetails", mine=True).execute()
    items = ch.get("items", [])
    if not items:
        return []
    uploads_id = items[0]["contentDetails"]["relatedPlaylists"]["uploads"]

    videos: list[dict] = []
    page_token = None
    while len(videos) < max_results:
        pl = (
            yt.playlistItems()
            .list(
                part="snippet",
                playlistId=uploads_id,
                maxResults=min(50, max_results - len(videos)),
                pageToken=page_token,
            )
            .execute()
        )
        for it in pl.get("items", []):
            snip = it.get("snippet", {})
            vid = snip.get("resourceId", {}).get("videoId")
            if vid:
                videos.append(
                    {
                        "id": vid,
                        "title": snip.get("title", ""),
                        "publishedAt": snip.get("publishedAt", ""),
                        "url": f"https://www.youtube.com/watch?v={vid}",
                    }
                )
        page_token = pl.get("nextPageToken")
        if not page_token:
            break

    videos.reverse()
    return videos


def load_synced_ids(path: Path = SYNC_STATE_PATH) -> dict[str, dict]:
    if path.exists():
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            return data
    return {}


def save_synced_ids(data: dict[str, dict], path: Path = SYNC_STATE_PATH) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def download_youtube_mp4(video_url: str, out_path: Path) -> Path:
    TEMP_DIR.mkdir(parents=True, exist_ok=True)
    if out_path.exists():
        out_path.unlink()

    cmd = [
        sys.executable,
        "-m",
        "yt_dlp",
        "--no-playlist",
        "-f",
        "bv*[vcodec^=avc1][height<=1920]+ba[acodec^=mp4a]/b[ext=mp4]/bv*+ba/b",
        "--merge-output-format",
        "mp4",
        "-o",
        str(out_path),
        video_url,
    ]
    subprocess.run(cmd, check=True)
    if not out_path.exists():
        raise FileNotFoundError(f"yt-dlp did not create {out_path}")
    return out_path


def sync_all(
    dry_run: bool = False,
    limit: int | None = None,
    delay_seconds: int = 12,
    only_video_id: str | None = None,
) -> None:
    if not dry_run and not has_instagram_credentials():
        raise RuntimeError(
            "Instagram credentials not configured. Set IG_USERNAME + IG_PASSWORD "
            "(or IG_USER_ID + IG_ACCESS_TOKEN) before syncing."
        )

    videos = list_channel_videos()
    synced = load_synced_ids()

    pending = []
    for v in videos:
        if only_video_id and v["id"] != only_video_id:
            continue
        if v["id"] in synced and not only_video_id:
            continue
        pending.append(v)

    if limit is not None and limit > 0:
        pending = pending[:limit]

    if not pending:
        print("All YouTube videos are already synced to Instagram!")
        return

    print(f"Found {len(pending)} YouTube video(s) to sync to Instagram Reels:")
    for idx, v in enumerate(pending, start=1):
        print(f"\n[{idx}/{len(pending)}] {v['id']} | {v['title']}")
        caption = build_reel_caption(title=v["title"])
        if dry_run:
            print(f"  [DRY RUN] Would download {v['url']} and upload Reel.")
            continue

        mp4_path = TEMP_DIR / f"{v['id']}.mp4"
        try:
            download_youtube_mp4(v["url"], mp4_path)
            ig_id = upload_reel(mp4_path, caption=caption, title=v["title"])
            synced[v["id"]] = {
                "title": v["title"],
                "ig_media_id": ig_id,
                "publishedAt": v["publishedAt"],
            }
            save_synced_ids(synced)
        finally:
            if mp4_path.exists():
                mp4_path.unlink()

        if idx < len(pending) and delay_seconds > 0:
            print(f"  Waiting {delay_seconds}s before next Instagram Reel upload...")
            time.sleep(delay_seconds)


def main() -> None:
    parser = argparse.ArgumentParser(description="Backfill uploaded YouTube Shorts to Instagram Reels")
    parser.add_argument("--dry-run", action="store_true", help="List pending YouTube videos without uploading")
    parser.add_argument("--limit", type=int, default=None, help="Maximum number of videos to sync")
    parser.add_argument("--delay", type=int, default=12, help="Seconds to wait between uploads (default: 12)")
    parser.add_argument("--video-id", default=None, help="Sync one specific YouTube video ID")
    args = parser.parse_args()

    try:
        sync_all(
            dry_run=args.dry_run,
            limit=args.limit,
            delay_seconds=args.delay,
            only_video_id=args.video_id,
        )
    except Exception as exc:
        print(f"\nSYNC ERROR: {exc}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
