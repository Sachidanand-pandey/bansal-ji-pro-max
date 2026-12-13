import asyncio
from pathlib import Path

from scripts.natural_voice import synthesize_natural_voice

VOICE_BY_SPEAKER = {
    "malik": ("hi-IN-MadhurNeural", "+3%", "-2Hz"),
    "bunty": ("hi-IN-MadhurNeural", "+6%", "+3Hz"),
    "shruti": ("hi-IN-SwaraNeural", "+4%", "+0Hz"),
    "kajal": ("hi-IN-SwaraNeural", "+5%", "+2Hz"),
    "monty": ("hi-IN-MadhurNeural", "+2%", "-1Hz"),
    "goli": ("hi-IN-MadhurNeural", "+7%", "+4Hz"),
    "chacha": ("hi-IN-MadhurNeural", "+1%", "-3Hz"),
}

async def generate_voices(episode, root: Path):
    audio_dir = root / "audio"
    audio_dir.mkdir(exist_ok=True)
    generated = []
    for scene in episode["scenes"]:
        filename = audio_dir / f"scene_{scene['number']:02d}.mp3"
        speaker = str(scene.get("speaker", "malik")).lower()
        voice, rate, pitch = VOICE_BY_SPEAKER.get(speaker, ("hi-IN-MadhurNeural", "+4%", "+0Hz"))
        try:
            used = await synthesize_natural_voice(
                voice_text=scene["dialogue"],
                edge_voice=voice,
                rate=rate,
                pitch=pitch,
                out_path=filename,
                speaker_id=speaker,
            )
        except Exception as exc:
            raise RuntimeError(
                f"Hindi voice generation failed for scene {scene['number']}. "
                "Check internet and retry, or run: python main.py --no-voice"
            ) from exc
        generated.append(filename)
        print(f"  Voice ready: {filename.name} ({used})")
    return generated
