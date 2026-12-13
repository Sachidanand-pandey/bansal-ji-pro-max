import math
import random
import struct
import subprocess
import wave
from pathlib import Path

SAMPLE_RATE = 44100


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
    duration = 0.52
    n = int(SAMPLE_RATE * duration)
    phase = 0.0
    out: list[float] = []
    for i in range(n):
        t = i / SAMPLE_RATE
        freq = 34.0 + 92.0 * math.exp(-t * 10.5)
        phase += 2.0 * math.pi * freq / SAMPLE_RATE
        env = min(1.0, t / 0.008) * math.exp(-t * 5.2)
        sub = math.sin(phase) + 0.35 * math.tanh(2.4 * math.sin(phase * 0.5))
        out.append(sub * env * 0.85)
    return out


def _gen_whoosh() -> list[float]:
    duration = 0.28
    n = int(SAMPLE_RATE * duration)
    rng = random.Random(42)
    lp = 0.0
    out: list[float] = []
    for i in range(n):
        t = i / SAMPLE_RATE
        u = t / duration
        env = math.sin(math.pi * u) ** 1.3
        alpha = 0.05 + 0.45 * math.sin(math.pi * u)
        white = rng.uniform(-1.0, 1.0)
        lp = lp + alpha * (white - lp)
        out.append(lp * env * 0.52)
    return out


def _gen_pop() -> list[float]:
    duration = 0.14
    n = int(SAMPLE_RATE * duration)
    phase = 0.0
    out: list[float] = []
    for i in range(n):
        t = i / SAMPLE_RATE
        freq = 360.0 + 520.0 * math.exp(-t * 48.0)
        phase += 2.0 * math.pi * freq / SAMPLE_RATE
        env = min(1.0, t / 0.003) * math.exp(-t * 28.0)
        out.append(math.sin(phase) * env * 0.72)
    return out


def _gen_notif() -> list[float]:
    duration = 0.26
    n = int(SAMPLE_RATE * duration)
    out: list[float] = []
    for i in range(n):
        t = i / SAMPLE_RATE
        s = 0.0
        if t < 0.12:
            env1 = min(1.0, t / 0.004) * math.exp(-t * 24.0)
            s += math.sin(2.0 * math.pi * 880.0 * t) * env1
        if t >= 0.08:
            t2 = t - 0.08
            env2 = min(1.0, t2 / 0.004) * math.exp(-t2 * 18.0)
            s += math.sin(2.0 * math.pi * 1174.66 * t2) * env2
        out.append(s * 0.62)
    return out


def _gen_thunder() -> list[float]:
    duration = 0.75
    n = int(SAMPLE_RATE * duration)
    rng = random.Random(99)
    lp = 0.0
    lp2 = 0.0
    phase = 0.0
    out: list[float] = []
    for i in range(n):
        t = i / SAMPLE_RATE
        phase += 2.0 * math.pi * (42.0 + 18.0 * math.exp(-t * 5.0)) / SAMPLE_RATE
        white = rng.uniform(-1.0, 1.0)
        lp = lp + 0.03 * (white - lp)
        lp2 = lp2 + 0.04 * (lp - lp2)
        env = min(1.0, t / 0.02) * math.exp(-t * 2.8)
        out.append((0.55 * math.sin(phase) + 1.8 * lp2) * env * 0.78)
    return out


def _gen_sad() -> list[float]:
    duration = 0.56
    n = int(SAMPLE_RATE * duration)
    phase = 0.0
    out: list[float] = []
    for i in range(n):
        t = i / SAMPLE_RATE
        freq = 392.0 * math.exp(-t * 1.1) + 6.0 * math.sin(2.0 * math.pi * 6.0 * t)
        phase += 2.0 * math.pi * freq / SAMPLE_RATE
        env = min(1.0, t / 0.015) * math.exp(-t * 3.4)
        tone = 0.7 * math.sin(phase) + 0.25 * math.sin(phase * 2.0)
        out.append(tone * env * 0.58)
    return out


def _gen_glitch() -> list[float]:
    duration = 0.24
    n = int(SAMPLE_RATE * duration)
    freqs = [740.0, 220.0, 1180.0, 310.0, 960.0, 180.0, 1420.0]
    step = max(1, n // len(freqs))
    phase = 0.0
    out: list[float] = []
    for i in range(n):
        t = i / SAMPLE_RATE
        freq = freqs[min(len(freqs) - 1, i // step)]
        phase += 2.0 * math.pi * freq / SAMPLE_RATE
        env = min(1.0, t / 0.006) * math.exp(-t * 8.0)
        soft_tone = math.tanh(1.8 * math.sin(phase)) * 0.7 + 0.2 * math.sin(phase * 2.0)
        out.append(soft_tone * env * 0.34)
    return out


def _gen_ding() -> list[float]:
    duration = 0.34
    n = int(SAMPLE_RATE * duration)
    out: list[float] = []
    for i in range(n):
        t = i / SAMPLE_RATE
        env = min(1.0, t / 0.004) * math.exp(-t * 9.0)
        tone = 0.65 * math.sin(2.0 * math.pi * 987.77 * t) + 0.35 * math.sin(2.0 * math.pi * 1318.51 * t)
        out.append(tone * env * 0.62)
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
        out.append(math.sin(phase) * env * 0.52)
    return out


def _gen_laugh() -> list[float]:
    """Synthesize a playful 5-burst cartoon chuckle/laugh SFX for comedy punchlines."""
    duration = 0.72
    n = int(SAMPLE_RATE * duration)
    out = [0.0] * n
    bursts = [(0.0, 520.0), (0.14, 490.0), (0.28, 460.0), (0.42, 430.0), (0.55, 395.0)]
    for start_t, base_f in bursts:
        b_len = int(0.115 * SAMPLE_RATE)
        s_idx = int(start_t * SAMPLE_RATE)
        phase = 0.0
        for j in range(b_len):
            idx = s_idx + j
            if idx >= n:
                break
            lt = j / SAMPLE_RATE
            f = base_f * (1.0 - 0.16 * (lt / 0.115)) + 18.0 * math.sin(lt * 52.0)
            phase += 2.0 * math.pi * f / SAMPLE_RATE
            env = min(1.0, lt / 0.008) * math.exp(-lt * 19.0)
            voice = 0.65 * math.sin(phase) + 0.25 * math.sin(2.0 * phase) + 0.10 * math.sin(3.0 * phase)
            out[idx] += voice * env * 0.72
    return [max(-0.92, min(0.92, s)) for s in out]


SFX_GENERATORS = {
    "boom": _gen_boom,
    "whoosh": _gen_whoosh,
    "pop": _gen_pop,
    "notif": _gen_notif,
    "thunder": _gen_thunder,
    "sad": _gen_sad,
    "glitch": _gen_glitch,
    "ding": _gen_ding,
    "chaos": _gen_chaos,
    "laugh": _gen_laugh,
}


def _add_pluck(buf: list[float], start_s: float, freq: float, dur_s: float, amp: float, harmonic: float = 0.25) -> None:
    start_idx = int(start_s * SAMPLE_RATE)
    count = int(dur_s * SAMPLE_RATE)
    n_total = len(buf)
    for k in range(count):
        idx = (start_idx + k) % n_total
        t = k / SAMPLE_RATE
        env = min(1.0, t / 0.008) * math.exp(-t * (6.5 / max(0.15, dur_s)))
        val = (math.sin(2.0 * math.pi * freq * t) + harmonic * math.sin(4.0 * math.pi * freq * t)) * env * amp
        buf[idx] += val


def _add_hat(buf: list[float], start_s: float, amp: float, rng: random.Random) -> None:
    start_idx = int(start_s * SAMPLE_RATE)
    count = int(0.045 * SAMPLE_RATE)
    n_total = len(buf)
    prev = 0.0
    for k in range(count):
        idx = (start_idx + k) % n_total
        t = k / SAMPLE_RATE
        w = rng.uniform(-1.0, 1.0)
        hp = w - prev
        prev = w
        env = math.exp(-t * 90.0)
        buf[idx] += hp * env * amp


def _gen_bgm_loop(mood: str) -> list[float]:
    """Synthesize a clean 8-second seamless copyright-free comedy/suspense background loop."""
    if mood == "suspense":
        beat = 0.50  # 120 BPM, 16 beats = 8.0s
        n = int(16 * beat * SAMPLE_RATE)
        buf = [0.0] * n
        rng = random.Random(7)
        # Minor pizzicato tension bass + subtle marimba pulse
        bass_notes = [130.81, 130.81, 155.56, 146.83, 130.81, 130.81, 196.00, 174.61] * 2
        lead_notes = [523.25, 0.0, 622.25, 587.33, 523.25, 0.0, 493.88, 523.25] * 2
        for b in range(16):
            _add_pluck(buf, b * beat, bass_notes[b], 0.34, 0.28, 0.15)
            if lead_notes[b] > 0.0:
                _add_pluck(buf, b * beat + beat * 0.5, lead_notes[b], 0.24, 0.13, 0.10)
            _add_hat(buf, b * beat + beat * 0.5, 0.045, rng)
        return [max(-0.85, min(0.85, s)) for s in buf]

    if mood == "chaos":
        beat = 0.40  # 150 BPM, 20 beats = 8.0s
        n = int(20 * beat * SAMPLE_RATE)
        buf = [0.0] * n
        rng = random.Random(13)
        bass = [146.83, 220.0, 164.81, 220.0] * 5
        mel = [587.33, 659.25, 698.46, 783.99, 698.46, 659.25, 587.33, 523.25]
        for b in range(20):
            _add_pluck(buf, b * beat, bass[b], 0.24, 0.26, 0.18)
            _add_pluck(buf, b * beat + beat * 0.5, mel[b % len(mel)], 0.18, 0.14, 0.10)
            _add_hat(buf, b * beat, 0.05, rng)
            _add_hat(buf, b * beat + beat * 0.5, 0.05, rng)
        return [max(-0.85, min(0.85, s)) for s in buf]

    # Default "quirky" upbeat Indian comedy pizzicato marimba loop (8.0s @ 120 BPM)
    beat = 0.50
    n = int(16 * beat * SAMPLE_RATE)
    buf = [0.0] * n
    rng = random.Random(21)
    bass_prog = [
        130.81, 196.00, 130.81, 196.00,
        110.00, 164.81, 110.00, 164.81,
        174.61, 220.00, 174.61, 220.00,
        196.00, 246.94, 196.00, 146.83,
    ]
    marimba = [
        523.25, 659.25, 783.99, 659.25,
        440.00, 523.25, 659.25, 523.25,
        349.23, 440.00, 523.25, 659.25,
        392.00, 493.88, 587.33, 493.88,
    ]
    for b in range(16):
        _add_pluck(buf, b * beat, bass_prog[b], 0.30, 0.25, 0.12)
        _add_pluck(buf, b * beat + beat * 0.5, marimba[b], 0.22, 0.15, 0.08)
        _add_hat(buf, b * beat + beat * 0.5, 0.04, rng)
    return [max(-0.85, min(0.85, s)) for s in buf]


def generate_bgm_track(mood: str, audio_dir: Path) -> Path:
    audio_dir.mkdir(parents=True, exist_ok=True)
    for old_bgm in audio_dir.glob("bgm*.wav"):
        old_bgm.unlink()
    clean_mood = mood if mood in ("quirky", "suspense", "chaos") else "quirky"
    out_path = audio_dir / f"bgm_{clean_mood}.wav"
    _write_pcm_wav(out_path, _gen_bgm_loop(clean_mood))
    return out_path


def extract_mouth_envelope(mp3_path: Path, ffmpeg_exe: str | None = None, fps: int = 20) -> list[float]:
    """Compute normalized per-slice RMS speech envelope (0.0-1.0) for accurate Godot lip sync."""
    if not mp3_path.exists() or mp3_path.stat().st_size == 0 or not ffmpeg_exe:
        return []
    sample_rate = 8000
    cmd = [
        ffmpeg_exe,
        "-loglevel", "error",
        "-i", str(mp3_path),
        "-f", "s16le",
        "-ac", "1",
        "-ar", str(sample_rate),
        "-",
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, check=True, timeout=20)
    except Exception:
        return []

    raw = proc.stdout
    total_samples = len(raw) // 2
    if total_samples < 400:
        return []

    samples = struct.unpack(f"<{total_samples}h", raw[: total_samples * 2])
    win = max(1, sample_rate // fps)
    rms_vals: list[float] = []
    for start in range(0, total_samples, win):
        chunk = samples[start : start + win]
        if not chunk:
            continue
        sq = sum(v * v for v in chunk) / len(chunk)
        rms_vals.append(math.sqrt(sq) / 32768.0)

    if not rms_vals:
        return []
    peak = max(rms_vals)
    if peak < 0.01:
        return [0.0 for _ in rms_vals]

    env: list[float] = []
    for v in rms_vals:
        norm = v / peak
        gated = 0.0 if norm < 0.09 else min(1.0, (norm - 0.09) / 0.72)
        env.append(round(gated, 3))
    return env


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

    bgm_mood = str(episode.get("bgm_mood", "quirky")).strip().lower()
    bgm_path = generate_bgm_track(bgm_mood, audio_dir)
    created.append(bgm_path)
    return created
