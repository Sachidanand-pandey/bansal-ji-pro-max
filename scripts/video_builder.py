import math
import shutil
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

W, H = 540, 960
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


def font(size):
    candidates = [
        "C:/Windows/Fonts/mangal.ttf",
        "C:/Windows/Fonts/Nirmala.ttf",
        "C:/Windows/Fonts/NirmalaUI.ttf",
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

    rounded(d, (18, 95, 522, 625), 24, (239, 214, 178), (255, 245, 225), 4)

    # Window
    rounded(d, (35, 130, 190, 325), 14, (140, 197, 220), (255, 255, 255), 7)
    d.line((112, 132, 112, 323), fill=(245, 245, 235), width=6)
    d.line((38, 228, 187, 228), fill=(245, 245, 235), width=6)

    # Wall clock
    d.ellipse((435, 130, 495, 190), fill=(255, 255, 245), outline=(90, 75, 65), width=4)
    d.line((465, 160, 465, 140), fill=(50, 50, 50), width=4)
    d.line((465, 160, 480, 168), fill=(50, 50, 50), width=4)

    # Desk behind the characters
    rounded(d, (10, 665, 530, 735), 14, (117, 72, 49))
    d.rectangle((42, 715, 68, 860), fill=(91, 56, 39))
    d.rectangle((472, 715, 498, 860), fill=(91, 56, 39))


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
    target_height = 445 if active else 410
    character = load_character(root, speaker, target_height)

    # Small vertical movement to keep the scene from looking completely static.
    y = 245 + int(math.sin(bob) * 4)
    x = center_x - character.width // 2

    # Soft floor shadow
    d = ImageDraw.Draw(img)
    shadow_width = max(55, int(character.width * 0.75))
    d.ellipse(
        (center_x - shadow_width//2, 820, center_x + shadow_width//2, 844),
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
        ("malik", 68),
        ("bunty", 203),
        ("shruti", 337),
        ("chacha", 472),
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

    rounded(d, (18, 24, 522, 78), 16, (55, 42, 40))
    d.text(
        (34, 38),
        f"MALIK JI PRO MAX  |  SCENE {scene['number']}/6",
        font=font(19),
        fill=(255, 240, 215)
    )

    # Speaker label
    speaker_name = CHARACTER_NAMES.get(scene["speaker"], scene.get("speaker_name", ""))
    rounded(d, (175, 785, 365, 825), 12, (255, 245, 220))
    name_font = font(21)
    name_box = d.textbbox((0, 0), speaker_name, font=name_font)
    d.text(
        ((W - (name_box[2] - name_box[0])) / 2, 791),
        speaker_name,
        font=name_font,
        fill=(55, 42, 40)
    )

    # Hindi subtitle panel
    rounded(d, (18, 860, 522, 944), 18, (20, 20, 24))
    fnt = font(25)
    lines = wrap_text(scene["dialogue"], fnt, 460, d)[:2]
    line_y = 872 if len(lines) == 1 else 866

    for line in lines:
        bbox = d.textbbox((0, 0), line, font=fnt)
        d.text(
            ((W - (bbox[2] - bbox[0])) / 2, line_y),
            line,
            font=fnt,
            fill=(255, 255, 255),
            stroke_width=1,
            stroke_fill=(0, 0, 0)
        )
        line_y += 33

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
