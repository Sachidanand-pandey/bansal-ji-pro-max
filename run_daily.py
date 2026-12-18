import argparse
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from render_3d_short import render_short
from scripts.episode_3d_generator import resolve_episode_or_topic
from upload_facebook import (
    has_facebook_credentials,
    has_facebook_reel_uploaded_today,
    upload_facebook_reel_if_configured,
)
from upload_instagram import (
    has_graph_api_credentials,
    has_instagram_credentials,
    has_reel_uploaded_today,
    upload_reel_if_configured,
)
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
    parser.add_argument("--script", default=None, help="Optional custom script text or path to .txt script file")
    parser.add_argument(
        "--privacy",
        choices=["private", "unlisted", "public"],
        default="public",
        help="YouTube privacy status (default: public)",
    )
    parser.add_argument("--schedule-peak", action="store_true", help="Schedule YouTube upload for next peak IST Shorts slot")
    parser.add_argument("--pin-comment", action="store_true", help="Auto-post engagement poll comment on YouTube after upload")
    parser.add_argument("--playlist", action="store_true", help="Add uploaded Short to series playlist for session watch time")
    parser.add_argument("--no-boost", action="store_true", help="Disable default post-upload playlist & comment boost")
    parser.add_argument("--allow-duplicate", action="store_true", help="Allow uploading even if a matching title already exists on YouTube")
    parser.add_argument("--skip-upload", action="store_true", help="Only generate & render MP4")
    parser.add_argument("--skip-youtube", action="store_true", help="Skip YouTube Shorts upload")
    parser.add_argument("--skip-instagram", action="store_true", help="Skip Instagram Reels upload")
    parser.add_argument("--skip-facebook", action="store_true", help="Skip Facebook Page Reels upload")
    parser.add_argument(
        "--strict-instagram",
        action="store_true",
        help="Fail the run if Instagram upload errors after YouTube succeeds",
    )
    parser.add_argument(
        "--strict-facebook",
        action="store_true",
        help="Fail the run if Facebook Page upload errors after YouTube succeeds",
    )
    parser.add_argument(
        "--skip-if-uploaded-today",
        action="store_true",
        help="Exit cleanly if a video was already uploaded to YouTube today (used by backup cron slots)",
    )
    parser.add_argument(
        "--one-youtube-per-day",
        action="store_true",
        help="Skip YouTube upload if 1 Short was already uploaded today (prevents YouTube burst throttling)",
    )
    parser.add_argument("--force", action="store_true", help="Re-render even if today's MP4 exists")
    parser.add_argument(
        "--sync-insights",
        action="store_true",
        help="Non-fatally sync Instagram Reels insights so high-share topics get prioritized",
    )
    args = parser.parse_args()

    if args.sync_insights and has_graph_api_credentials():
        try:
            from scripts.ig_insights import generate_insights_report

            rep = generate_insights_report(limit=30)
            print(
                f"[Insights] Synced {rep['reels_count']} Reels ({rep['span_days']}d span, "
                f"best slot={rep['best_slot_ist']}, top shared={rep['top_shared_topics']})"
            )
        except Exception as ins_exc:
            print(f"[Insights] Warning: skipped sync ({ins_exc})")

    episode_idx, topic = resolve_episode_or_topic(args.episode, args.script or args.topic)
    mp4_path = ROOT / "output" / f"episode_3d_{args.date}.mp4"
    skip_youtube = args.skip_youtube
    skip_instagram = args.skip_instagram
    skip_facebook = args.skip_facebook
    try:
        if args.skip_if_uploaded_today and not args.skip_upload:
            yt_done = skip_youtube or has_video_uploaded_today()
            ig_done = skip_instagram or not has_instagram_credentials() or has_reel_uploaded_today()
            fb_done = skip_facebook or not has_facebook_credentials() or has_facebook_reel_uploaded_today()
            if yt_done and ig_done and fb_done:
                print("Today's Short, IG Reel & FB Reel are already uploaded; skipping duplicate scheduled run.")
                return
            if yt_done and not skip_youtube:
                print("Today's YouTube Short is already uploaded; skipping YouTube and retrying remaining platforms.")
                skip_youtube = True
            if ig_done and not skip_instagram and has_instagram_credentials():
                print("Today's Instagram Reel is already uploaded; skipping Instagram.")
                skip_instagram = True
            if fb_done and not skip_facebook and has_facebook_credentials():
                print("Today's Facebook Reel is already uploaded; skipping Facebook.")
                skip_facebook = True
        elif args.one_youtube_per_day and not args.skip_upload and not skip_youtube:
            if has_video_uploaded_today():
                print(
                    "YouTube already has 1 Short uploaded today; skipping extra YouTube upload "
                    "to protect Shorts feed reach."
                )
                skip_youtube = True
        if mp4_path.exists() and not args.force:
            print(f"Today's 3D MP4 already exists: {mp4_path}")
        else:
            mp4_path = render_short(day_string=args.date, episode_idx=episode_idx, topic=topic)
            ep_json = ROOT / "godot_3d" / "assets" / "episode.json"
            if ep_json.exists():
                try:
                    import json as _json
                    import time as _time
                    from scripts.episode_3d_generator import record_upload_history
                    _meta = _json.loads(ep_json.read_text(encoding="utf-8"))
                    record_upload_history(ROOT, _meta, video_id=f"rendered_{args.date}_{int(_time.time())}")
                except Exception:
                    pass

        if args.skip_upload:
            print("Skipping YouTube & Instagram uploads (--skip-upload).")
            return

        if not skip_youtube:
            upload_video(
                video_path=mp4_path,
                privacy=args.privacy,
                schedule_peak=args.schedule_peak,
                pin_comment=(not args.no_boost) or args.pin_comment,
                add_to_playlist=(not args.no_boost) or args.playlist,
                allow_duplicate=args.allow_duplicate,
            )
        else:
            print("Skipping YouTube upload (--skip-youtube).")

        if not skip_instagram:
            try:
                upload_reel_if_configured(video_path=mp4_path)
            except Exception as ig_exc:
                if args.strict_instagram:
                    raise
                print(f"[Instagram] Warning: {ig_exc}", file=sys.stderr, flush=True)
        else:
            print("Skipping Instagram Reels upload (--skip-instagram).")

        if not skip_facebook:
            try:
                upload_facebook_reel_if_configured(video_path=mp4_path)
            except Exception as fb_exc:
                if args.strict_facebook:
                    raise
                print(f"[Facebook] Warning: {fb_exc}", file=sys.stderr, flush=True)
        else:
            print("Skipping Facebook Page Reels upload (--skip-facebook).")
    except Exception as exc:
        print(f"\nDAILY PIPELINE ERROR: {exc}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
