import argparse
import os
import shlex
import shutil
import subprocess
import sys
from datetime import date
from pathlib import Path

from scripts.cover_generator import generate_reel_cover
from scripts.episode_3d_generator import resolve_episode_or_topic, write_episode_for_godot

ROOT = Path(__file__).resolve().parent


def find_godot() -> str:
    env_path = os.environ.get("GODOT_PATH")
    if env_path and Path(env_path).is_file():
        return env_path

    for name in ("godot", "godot4", "Godot_v4.7.2-stable_win64_console.exe"):
        found = shutil.which(name)
        if found and Path(found).is_file():
            return found

    # Check common Windows download/install locations
    search_roots = [
        Path.home() / "Downloads",
        Path.home() / "Desktop",
        Path("C:/Godot"),
        Path("C:/Program Files/Godot"),
    ]
    for base in search_roots:
        if not base.exists():
            continue
        for exe in base.rglob("*godot*console*.exe"):
            if exe.is_file():
                return str(exe)
        for exe in base.rglob("*godot*.exe"):
            if exe.is_file():
                return str(exe)

    raise FileNotFoundError(
        "Godot executable not found. Set GODOT_PATH or add Godot console exe to PATH."
    )


def find_ffmpeg() -> str:
    env_path = os.environ.get("FFMPEG_PATH")
    if env_path and Path(env_path).exists():
        return env_path

    found = shutil.which("ffmpeg")
    if found:
        return found

    winget_dir = Path.home() / "AppData/Local/Microsoft/WinGet/Packages"
    for base in [Path("C:/ffmpeg"), winget_dir, Path.home() / "Downloads"]:
        if not base.exists():
            continue
        for exe in base.rglob("ffmpeg.exe"):
            return str(exe)

    raise FileNotFoundError("ffmpeg.exe not found. Set FFMPEG_PATH or add FFmpeg bin to PATH.")


def render_short(
    day_string: str,
    episode_idx: int | None = None,
    skip_story: bool = False,
    no_voice: bool = False,
    fps: int = 30,
    topic: str | None = None,
) -> Path:
    godot_exe = find_godot()
    ffmpeg_exe = find_ffmpeg()

    if not skip_story:
        print(f"[1/3] Generating 3D brainrot episode & Hindi voices for {day_string}...")
        write_episode_for_godot(
            ROOT,
            day_string=day_string,
            episode_idx=episode_idx,
            with_voice=not no_voice,
            topic=topic,
        )
    else:
        print("[1/3] Using existing godot_3d/assets/episode.json & audio...")

    frames_dir = ROOT / "frames"
    output_dir = ROOT / "output"
    frames_dir.mkdir(exist_ok=True)
    output_dir.mkdir(exist_ok=True)

    raw_avi = frames_dir / f"raw_3d_{day_string}.avi"
    final_mp4 = output_dir / f"episode_3d_{day_string}.mp4"
    if raw_avi.exists():
        raw_avi.unlink()

    print(f"[2/3] Recording 3D scene in Godot Movie Maker ({fps} FPS)...")
    extra_args = shlex.split(os.environ.get("GODOT_EXTRA_ARGS", ""))
    godot_cmd = [
        godot_exe,
        "--path",
        str(ROOT / "godot_3d"),
        *extra_args,
        "--write-movie",
        str(raw_avi),
        "--fixed-fps",
        str(fps),
        "--",
        "--auto-quit",
    ]
    subprocess.run(godot_cmd, check=True)

    if not raw_avi.exists():
        raise RuntimeError(f"Godot did not produce movie file: {raw_avi}")

    print(f"[3/3] Encoding 1080x1920 Shorts/Reels MP4 -> {final_mp4.name}...")
    ffmpeg_cmd = [
        ffmpeg_exe,
        "-y",
        "-i",
        str(raw_avi),
        "-vf",
        "scale=1080:1920:flags=lanczos,setsar=1,format=yuv420p",
        "-c:v",
        "libx264",
                "-preset",
        "faster",
        "-crf",
        "20",
        "-maxrate",
        "6000k",
        "-bufsize",
        "12000k",
        "-profile:v",
        "high",
        "-level",
        "4.2",
        "-pix_fmt",
        "yuv420p",
        "-g",
        str(fps * 2),
        "-r",
        str(fps),
        "-c:a",
        "aac",
        "-ar",
        "48000",
        "-b:a",
        "192k",
        "-af",
        "loudnorm=I=-14:TP=-1.5:LRA=11",
        "-movflags",
        "+faststart",
        str(final_mp4),
    ]
    subprocess.run(ffmpeg_cmd, check=True)

    if raw_avi.exists():
        raw_avi.unlink()

    raw_cover_png = frames_dir / f"raw_cover_{day_string}.png"
    if raw_cover_png.exists():
        raw_cover_png.unlink()
    try:
        cover_cmd = [
            godot_exe,
            "--path",
            str(ROOT / "godot_3d"),
            *extra_args,
            "--",
            f"--cover-out={raw_cover_png}",
        ]
        subprocess.run(cover_cmd, check=False, timeout=45)
    except Exception as raw_cov_exc:
        print(f"[Cover] Raw HUD-free cover frame skipped ({raw_cov_exc})")

    ep_json = ROOT / "godot_3d" / "assets" / "episode.json"
    try:
        cov_info = generate_reel_cover(
            video_path=final_mp4,
            episode_json=ep_json if ep_json.exists() else None,
            ffmpeg_exe=ffmpeg_exe,
            raw_cover_path=raw_cover_png if raw_cover_png.exists() else None,
        )
        print(
            f"[Cover] Custom IG closeup cover ready: {cov_info['cover_path'].name} "
            f"({cov_info['speaker']} @ {cov_info['timestamp_sec']}s -> '{cov_info['cover_words']}')"
        )
    except Exception as cov_exc:
        print(f"[Cover] Warning: could not generate custom IG cover ({cov_exc})")
    finally:
        if raw_cover_png.exists():
            raw_cover_png.unlink()

    print(f"\nSUCCESS! 3D YouTube Short ready:\n  {final_mp4}")
    return final_mp4


def main() -> None:
    parser = argparse.ArgumentParser(description="Render Malik Ji Pro Max 3D YouTube Short MP4")
    parser.add_argument("--date", default=date.today().isoformat(), help="Episode date YYYY-MM-DD")
    parser.add_argument("--episode", default=None, help="Optional episode template index or custom script")
    parser.add_argument("--topic", default=None, help="Optional topic or custom script")
    parser.add_argument("--script", default=None, help="Optional custom script text or path to .txt script file")
    parser.add_argument("--skip-story", action="store_true", help="Reuse existing episode.json & audio")
    parser.add_argument("--no-voice", action="store_true", help="Skip Edge-TTS generation")
    parser.add_argument("--fps", type=int, default=30, help="Output video FPS")
    args = parser.parse_args()

    episode_idx, topic = resolve_episode_or_topic(args.episode, args.script or args.topic)
    try:
        render_short(
            day_string=args.date,
            episode_idx=episode_idx,
            skip_story=args.skip_story,
            no_voice=args.no_voice,
            fps=args.fps,
            topic=topic,
        )
    except Exception as exc:
        print(f"\nERROR: {exc}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
