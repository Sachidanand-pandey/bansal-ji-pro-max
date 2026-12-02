import asyncio
from pathlib import Path
import edge_tts

VOICE_BY_SPEAKER = {
    "malik": "hi-IN-MadhurNeural",
    "chintu": "hi-IN-MadhurNeural",
    "tanvi": "hi-IN-SwaraNeural",
    "chacha": "hi-IN-MadhurNeural",
}

async def generate_voices(episode, root: Path):
    audio_dir = root / "audio"
    audio_dir.mkdir(exist_ok=True)
    generated = []
    for scene in episode["scenes"]:
        filename = audio_dir / f"scene_{scene['number']:02d}.mp3"
        voice = VOICE_BY_SPEAKER.get(scene["speaker"], "hi-IN-MadhurNeural")
        try:
            communicate = edge_tts.Communicate(scene["dialogue"], voice, rate="-5%")
            await communicate.save(str(filename))
        except Exception as exc:
            raise RuntimeError(
                f"Hindi voice generation failed for scene {scene['number']}. "
                "Check internet and retry, or run: python main.py --no-voice"
            ) from exc
        generated.append(filename)
        print(f"  Voice ready: {filename.name} ({voice})")
    return generated
