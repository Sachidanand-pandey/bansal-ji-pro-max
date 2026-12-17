import math
import shutil
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

W, H = 1080, 1920
FPS = 12
SCENE_SECONDS = 8
TOTAL_FRAMES = FPS * SCENE_SECONDS

CHARACTER_FILES = {
    "malik": "malik.png",
    "bunty": "chintu.png",
    "goli": "chintu.png",
    "shruti": "tanvi.png",
    "kajal": "tanvi.png",
    "monty": "chintu.png",
    "chacha": "chacha.png",
}

CHARACTER_NAMES = {
    "malik": "मालिक जी",
    "bunty": "बंटी",
    "goli": "गोली",
    "shruti": "श्रुति",
    "kajal": "काजल (PA)",
    "monty": "मोंटी (HR)",
    "chacha": "चाचा जी",
}


BUNDLED_FONT_PATH = Path(__file__).resolve().parent.parent / "godot_3d" / "assets" / "fonts" / "Poppins-Bold.ttf"


def font(size):
    candidates = [
        str(BUNDLED_FONT_PATH),
        "C:/Windows/Fonts/Nirmala.ttf",
        "C:/Windows/Fonts/NirmalaUI.ttf",
        "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ]
    for path in candidates:
        if Path(path).exists():
            try:
                return ImageFont.truetype(path, size)
            except Exception:
                pass
    return ImageFont.load_default()


def rounded(draw, box, radius, fill, outline=None, width=1):
    draw.rounded_rectangle(box, radius=radius, fill=fill, outline=outline, width=width)


def draw_background(img, scene_num):
    d = ImageDraw.Draw(img)
    for y in range(H):
        t = y / H
        col = (int(248 - 28*t), int(226 - 32*t), int(194 - 20*t))
        d.line((0, y, W, y), fill=col)

    rounded(d, (36, 190, 1044, 1250), 48, (239, 214, 178), (255, 245, 225), 8)

    # Window
    rounded(d, (70, 260, 380, 650), 28, (140, 197, 220), (255, 255, 255), 14)
    d.line((224, 264, 224, 646), fill=(245, 245, 235), width=12)
    d.line((76, 456, 374, 456), fill=(245, 245, 235), width=12)

    # Wall clock
    d.ellipse((870, 260, 990, 380), fill=(255, 255, 245), outline=(90, 75, 65), width=8)
    d.line((930, 320, 930, 280), fill=(50, 50, 50), width=8)
    d.line((930, 320, 960, 336), fill=(50, 50, 50), width=8)

    # Desk behind the characters
    rounded(d, (20, 1330, 1060, 1470), 28, (117, 72, 49))
    d.rectangle((84, 1430, 136, 1720), fill=(91, 56, 39))
    d.rectangle((944, 1430, 996, 1720), fill=(91, 56, 39))


def load_character(root, speaker, target_height):
    path = root / "characters" / CHARACTER_FILES[speaker]
    if not path.exists():
        raise FileNotFoundError(
            f"Missing character image: {path}\n"
            "Copy the supplied characters folder into your project."
        )

    character = Image.open(path).convert("RGBA")
    ratio = target_height / character.height
    new_size = (max(1, int(character.width * ratio)), target_height)
    return character.resize(new_size, Image.Resampling.LANCZOS)


def draw_character(img, root, speaker, center_x, bob=0, active=False):
    target_height = 890 if active else 820
    character = load_character(root, speaker, target_height)

    # Small vertical movement to keep the scene from looking completely static.
    y = 490 + int(math.sin(bob) * 8)
    x = center_x - character.width // 2

    # Soft floor shadow
    d = ImageDraw.Draw(img)
    shadow_width = max(110, int(character.width * 0.75))
    d.ellipse(
        (center_x - shadow_width//2, 1640, center_x + shadow_width//2, 1688),
        fill=(150, 125, 100)
    )

    img.alpha_composite(character, (x, y))


def wrap_text(text, fnt, max_width, draw):
    words = text.split()
    lines = []
    current = ""

    for word in words:
        trial = (current + " " + word).strip()
        if draw.textbbox((0, 0), trial, font=fnt)[2] <= max_width:
            current = trial
        else:
            if current:
                lines.append(current)
            current = word

    if current:
        lines.append(current)

    return lines


def make_frame(scene, frame_index, total, out_path, root):
    img = Image.new("RGBA", (W, H), (245, 220, 190, 255))
    draw_background(img, scene["number"])

    # All four reference characters are shown in every scene.
    # Active speaker is slightly larger and moved forward.
    positions = [
        ("malik", 136),
        ("bunty", 406),
        ("shruti", 674),
        ("chacha", 944),
    ]

    for speaker, x in positions:
        draw_character(
            img,
            root,
            speaker,
            x,
            frame_index / 8,
            active=(speaker == scene["speaker"])
        )

    d = ImageDraw.Draw(img)

    # Top title banner kept safely below Reels/Shorts top UI icons
    rounded(d, (72, 260, 1008, 368), 32, (55, 42, 40))
    d.text(
        (108, 290),
        f"MALIK JI PRO MAX  |  SCENE {scene['number']}/6",
        font=font(36),
        fill=(255, 240, 215)
    )

    # Speaker label kept cleanly inside bottom safe zone
    speaker_name = CHARACTER_NAMES.get(scene["speaker"], scene.get("speaker_name", ""))
    rounded(d, (330, 1170, 750, 1245), 24, (255, 245, 220))
    name_font = font(40)
    name_box = d.textbbox((0, 0), speaker_name, font=name_font)
    d.text(
        ((W - (name_box[2] - name_box[0])) / 2, 1184),
        speaker_name,
        font=name_font,
        fill=(55, 42, 40)
    )

    # Hindi subtitle panel (safe from bottom & right app UI; shows full dialogue phrases without mid-sentence cutoff)
    rounded(d, (72, 1265, 936, 1455), 34, (20, 20, 24))
    fnt = font(44)
    lines = wrap_text(scene["dialogue"], fnt, 800, d)
    if len(lines) > 3:
        fnt = font(36)
        lines = wrap_text(scene["dialogue"], fnt, 800, d)[:3]
    line_y = 1320 if len(lines) == 1 else (1295 if len(lines) == 2 else 1280)

    for line in lines:
        bbox = d.textbbox((0, 0), line, font=fnt)
        d.text(
            ((W - (bbox[2] - bbox[0])) / 2, line_y),
            line,
            font=fnt,
            fill=(255, 255, 255),
            stroke_width=2,
            stroke_fill=(0, 0, 0)
        )
        line_y += 54

    img.convert("RGB").save(out_path, quality=93)


def run(cmd):
    subprocess.run(
        cmd,
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE
    )


def build_video(episode, root: Path, voice_files):
    frames_dir = root / "frames"
    frames_dir.mkdir(exist_ok=True)

    for old in frames_dir.glob("frame_*.jpg"):
        old.unlink()

    frame_number = 0

    for scene in episode["scenes"]:
        print(f"Creating scene {scene['number']}...")
        for i in range(TOTAL_FRAMES):
            path = frames_dir / f"frame_{frame_number:05d}.jpg"
            make_frame(scene, i, TOTAL_FRAMES, path, root)
            frame_number += 1

    print(f"Total frames created: {frame_number}")

    date_tag = episode["date"]
    output = root / "output" / f"episode_{date_tag}.mp4"
    silent = root / "output" / f"silent_{date_tag}.mp4"

    run([
        "ffmpeg", "-y",
        "-framerate", str(FPS),
        "-i", str(frames_dir / "frame_%05d.jpg"),
        "-vf", "scale=1080:1920:flags=lanczos,format=yuv420p",
        "-c:v", "libx264",
        "-preset", "veryfast",
        "-crf", "24",
        "-an",
        str(silent)
    ])

    if voice_files:
        list_file = root / "audio" / "concat_list.txt"
        list_file.write_text(
            "".join(f"file '{p.as_posix()}'\n" for p in voice_files),
            encoding="utf-8"
        )

        joined = root / "audio" / "joined.mp3"
        run([
            "ffmpeg", "-y",
            "-f", "concat",
            "-safe", "0",
            "-i", str(list_file),
            "-c", "copy",
            str(joined)
        ])

        run([
            "ffmpeg", "-y",
            "-i", str(silent),
            "-i", str(joined),
            "-filter_complex", "[1:a]apad[a]",
            "-map", "0:v:0",
            "-map", "[a]",
            "-t", str(len(episode["scenes"]) * SCENE_SECONDS),
            "-c:v", "copy",
            "-c:a", "aac",
            "-b:a", "128k",
            "-shortest",
            str(output)
        ])
    else:
        shutil.copy2(silent, output)

    srt_path = root / "subtitles" / f"episode_{date_tag}.srt"
    blocks = []

    for i, scene in enumerate(episode["scenes"]):
        start = i * SCENE_SECONDS
        end = start + SCENE_SECONDS

        def stamp(sec):
            h = sec // 3600
            m = (sec % 3600) // 60
            s = sec % 60
            return f"{h:02}:{m:02}:{s:02},000"

        blocks.append(
            f"{i+1}\n{stamp(start)} --> {stamp(end)}\n{scene['dialogue']}\n"
        )

    srt_path.write_text("\n".join(blocks), encoding="utf-8")

    if silent.exists():
        silent.unlink()

    print("Video rendering completed!")
