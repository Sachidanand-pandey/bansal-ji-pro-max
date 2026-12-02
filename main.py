import argparse
import asyncio
import json
import shutil
import subprocess
import sys
from datetime import date
from pathlib import Path

from scripts.story_generator import make_episode
from scripts.voice_generator import generate_voices
from scripts.video_builder import build_video

ROOT = Path(__file__).resolve().parent

def check_ffmpeg():
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        print("\nERROR: FFmpeg / FFprobe was not found.")
        print("Install FFmpeg and add its bin folder to Windows PATH.")
        print("Instructions are in README.md")
        sys.exit(1)

def main():
    parser = argparse.ArgumentParser(description="Create a Malik Ji Pro Max Hindi comedy Short")
    parser.add_argument("--force", action="store_true", help="Regenerate today's episode")
    parser.add_argument("--no-voice", action="store_true", help="Render video without online voice")
    args = parser.parse_args()

    today = date.today().isoformat()
    episode_path = ROOT / "scenes" / f"episode_{today}.json"
    output_path = ROOT / "output" / f"episode_{today}.mp4"

    for folder in ["scenes", "audio", "subtitles", "output", "frames"]:
        (ROOT / folder).mkdir(exist_ok=True)

    if output_path.exists() and not args.force:
        print(f"Today's video already exists: {output_path}")
        print("Use python main.py --force to create it again.")
        return

    episode = make_episode(today)
    episode_path.write_text(json.dumps(episode, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Story created: {episode_path}")

    check_ffmpeg()
    voice_files = []
    if not args.no_voice:
        print("Generating Hindi voices. Internet connection is required...")
        voice_files = asyncio.run(generate_voices(episode, ROOT))
    else:
        print("Skipping voice generation (--no-voice).")

    print("Rendering cartoon scenes and assembling MP4...")
    build_video(episode, ROOT, voice_files)
    print(f"\nSUCCESS! Your video is ready:\n{output_path}")

if __name__ == "__main__":
    main()
