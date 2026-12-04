import argparse
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from render_3d_short import render_short
from scripts.episode_3d_generator import resolve_episode_or_topic
from upload_instagram import upload_reel_if_configured
from upload_youtube import has_video_uploaded_today, upload_video

ROOT = Path(__file__).resolve().parent
IST = timezone(timedelta(hours=5, minutes=30))


def _today_ist() -> str:
    return datetime.now(IST).date().isoformat()


def main() -> None:
    parser = argparse.ArgumentParser(description="Daily 3D Short automation: Generate -> Render -> Upload")
    parser.add_argument("--date", default=_today_ist(), help="Episode date YYYY-MM-DD (default: today IST)")
    parser.add_argument("--episode", default=None, help="Optional episode index or custom script")
    parser.add_argument("--topic", default=None, help="Optional topic or custom Hindi/Hinglish script")
    parser.add_argument(
        "--privacy",
        choices=["private", "unlisted", "public"],
        default="public",
        help="YouTube privacy status (default: public)",
    )
    parser.add_argument("--skip-upload", action="store_true", help="Only generate & render MP4")
    parser.add_argument("--skip-youtube", action="store_true", help="Skip YouTube Shorts upload")
    parser.add_argument("--skip-instagram", action="store_true", help="Skip Instagram Reels upload")
    parser.add_argument(
        "--strict-instagram",
        action="store_true",
        help="Fail the run if Instagram upload errors after YouTube succeeds",
    )
    parser.add_argument(
        "--skip-if-uploaded-today",
        action="store_true",
        help="Exit cleanly if a video was already uploaded to YouTube today (used by backup cron slots)",
    )
    parser.add_argument("--force", action="store_true", help="Re-render even if today's MP4 exists")
    args = parser.parse_args()

    episode_idx, topic = resolve_episode_or_topic(args.episode, args.topic)
    mp4_path = ROOT / "output" / f"episode_3d_{args.date}.mp4"
    try:
        if (
            args.skip_if_uploaded_today
            and not args.skip_upload
            and not args.skip_youtube
            and has_video_uploaded_today()
        ):
            print("Today's Short is already uploaded on YouTube; skipping duplicate scheduled run.")
            return
        if mp4_path.exists() and not args.force:
            print(f"Today's 3D MP4 already exists: {mp4_path}")
        else:
            mp4_path = render_short(day_string=args.date, episode_idx=episode_idx, topic=topic)

        if args.skip_upload:
            print("Skipping YouTube & Instagram uploads (--skip-upload).")
            return

        if not args.skip_youtube:
            upload_video(video_path=mp4_path, privacy=args.privacy)
        else:
            print("Skipping YouTube upload (--skip-youtube).")

        if not args.skip_instagram:
            try:
                upload_reel_if_configured(video_path=mp4_path)
            except Exception as ig_exc:
                if args.strict_instagram:
                    raise
                print(f"[Instagram] Warning: {ig_exc}", file=sys.stderr)
        else:
            print("Skipping Instagram Reels upload (--skip-instagram).")
    except Exception as exc:
        print(f"\nDAILY PIPELINE ERROR: {exc}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
