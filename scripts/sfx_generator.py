import math
import struct
import wave
from pathlib import Path

SAMPLE_RATE = 22050


def _write_pcm_wav(path: Path, samples: list[float]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SAMPLE_RATE)
        frames = bytearray()
        for sample in samples:
            clamped = max(-0.98, min(0.98, sample))
            frames.extend(struct.pack("<h", int(clamped * 32767)))
        wf.writeframes(bytes(frames))


def _gen_boom() -> list[float]:
    duration = 0.48
    n = int(SAMPLE_RATE * duration)
    phase = 0.0
    out: list[float] = []
    for i in range(n):
        t = i / SAMPLE_RATE
        freq = 32.0 + 86.0 * math.exp(-t * 11.0)
        phase += 2.0 * math.pi * freq / SAMPLE_RATE
        env = min(1.0, t / 0.008) * math.exp(-t * 5.8)
        sub = math.sin(phase) + 0.35 * math.tanh(2.4 * math.sin(phase * 0.5))
        out.append(sub * env * 0.85)
    return out


def _gen_glitch() -> list[float]:
    duration = 0.28
    n = int(SAMPLE_RATE * duration)
    freqs = [740.0, 220.0, 1180.0, 310.0, 960.0, 180.0, 1420.0]
    step = max(1, n // len(freqs))
    phase = 0.0
    out: list[float] = []
    for i in range(n):
        t = i / SAMPLE_RATE
        freq = freqs[min(len(freqs) - 1, i // step)]
        phase += 2.0 * math.pi * freq / SAMPLE_RATE
        env = min(1.0, t / 0.005) * math.exp(-t * 6.5)
        square = 1.0 if math.sin(phase) >= 0 else -1.0
        out.append(square * env * 0.42)
    return out


def _gen_ding() -> list[float]:
    duration = 0.34
    n = int(SAMPLE_RATE * duration)
    out: list[float] = []
    for i in range(n):
        t = i / SAMPLE_RATE
        env = min(1.0, t / 0.004) * math.exp(-t * 9.0)
        tone = 0.65 * math.sin(2.0 * math.pi * 987.77 * t) + 0.35 * math.sin(2.0 * math.pi * 1318.51 * t)
        out.append(tone * env * 0.65)
    return out


def _gen_chaos() -> list[float]:
    duration = 0.42
    n = int(SAMPLE_RATE * duration)
    phase = 0.0
    out: list[float] = []
    for i in range(n):
        t = i / SAMPLE_RATE
        freq = 440.0 + 380.0 * math.sin(t * 36.0) + 260.0 * (t / duration)
        phase += 2.0 * math.pi * freq / SAMPLE_RATE
        env = min(1.0, t / 0.01) * math.exp(-t * 3.8)
        out.append(math.sin(phase) * env * 0.55)
    return out


SFX_GENERATORS = {
    "boom": _gen_boom,
    "glitch": _gen_glitch,
    "ding": _gen_ding,
    "chaos": _gen_chaos,
}


def generate_shot_sfx(episode: dict, audio_dir: Path) -> list[Path]:
    audio_dir.mkdir(parents=True, exist_ok=True)
    for old_wav in audio_dir.glob("sfx_*.wav"):
        old_wav.unlink()

    created: list[Path] = []
    for shot in episode.get("shots", []):
        sfx_kind = str(shot.get("sfx", "")).strip().lower()
        gen = SFX_GENERATORS.get(sfx_kind)
        if gen is None:
            continue
        idx = int(shot["index"])
        out_path = audio_dir / f"sfx_{idx:02d}.wav"
        _write_pcm_wav(out_path, gen())
        created.append(out_path)
    return created
