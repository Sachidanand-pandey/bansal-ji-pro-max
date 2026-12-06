import argparse
from datetime import date
from pathlib import Path

from scripts.episode_3d_generator import resolve_episode_or_topic, write_episode_for_godot

ROOT = Path(__file__).resolve().parent


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate daily 3D brainrot episode JSON & Hindi voices for Godot")
    parser.add_argument("--date", default=date.today().isoformat(), help="Episode date YYYY-MM-DD")
    parser.add_argument("--episode", default=None, help="Optional episode template index or custom script")
    parser.add_argument("--topic", default=None, help="Optional topic or custom Hindi/Hinglish script")
    parser.add_argument("--script", default=None, help="Optional custom script text or path to .txt script file")
    parser.add_argument("--no-voice", action="store_true", help="Skip Edge-TTS generation")
    args = parser.parse_args()

    episode_idx, topic = resolve_episode_or_topic(args.episode, args.script or args.topic)
    print(f"Generating Malik Ji Pro Max 3D episode for {args.date}...")
    episode = write_episode_for_godot(
        ROOT,
        day_string=args.date,
        episode_idx=episode_idx,
        with_voice=not args.no_voice,
        topic=topic,
    )
    print(f"Ready: {episode['title']} ({len(episode['shots'])} shots)")


if __name__ == "__main__":
    main()
