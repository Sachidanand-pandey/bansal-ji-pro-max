import argparse
from datetime import date
from pathlib import Path

from scripts.episode_3d_generator import write_episode_for_godot

ROOT = Path(__file__).resolve().parent


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate daily 3D brainrot episode JSON & Hindi voices for Godot")
    parser.add_argument("--date", default=date.today().isoformat(), help="Episode date YYYY-MM-DD")
    parser.add_argument("--episode", type=int, default=None, help="Force episode template index (0, 1, 2...)")
    parser.add_argument("--topic", default=None, help="Optional reference/topic for brainrot story generation")
    parser.add_argument("--no-voice", action="store_true", help="Skip Edge-TTS generation")
    args = parser.parse_args()

    print(f"Generating Malik Ji Pro Max 3D episode for {args.date}...")
    episode = write_episode_for_godot(
        ROOT,
        day_string=args.date,
        episode_idx=args.episode,
        with_voice=not args.no_voice,
        topic=args.topic,
    )
    print(f"Ready: {episode['title']} ({len(episode['shots'])} shots)")


if __name__ == "__main__":
    main()
