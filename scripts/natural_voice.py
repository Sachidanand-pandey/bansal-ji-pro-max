"""Natural Voice Synthesis & Studio Broadcast Polish for Malik Ji Pro Max.

Replaces harsh/robotic TTS pitch warping with:
1. Natural conversational pacing (+1% to +7%) and gentle pitch offsets (-3Hz to +3Hz max).
2. Studio vocal warmth FFmpeg chain (48kHz, warm low-mid body, -2.8dB de-harshness at 3.2kHz,
   gentle -50dB breath-preserving trim, smooth compression, and fade-in).
3. Optional ultra-natural AI voice acting tiers when API keys are configured:
   - ElevenLabs (`ELEVENLABS_API_KEY`)
   - OpenAI Expressive TTS (`OPENAI_API_KEY`, `gpt-4o-mini-tts`)
   - Gemini 2.5 Flash TTS (`GEMINI_API_KEY`, `gemini-2.5-flash-preview-tts`)
   with automatic per-shot fallback to warm Studio Edge-TTS.
"""

from __future__ import annotations

import asyncio
import base64
import json
import os
import re
import subprocess
import urllib.error
import urllib.request
from pathlib import Path

import edge_tts

from scripts.shorts_algorithm import _find_ffmpeg_optional

# Gemini 2.5 Flash TTS expressive speaker mapping
GEMINI_VOICE_BY_SPEAKER: dict[str, tuple[str, str]] = {
    "narrator": ("Achird", "Energetic, witty Indian Hindi comedy storyteller; natural conversational pace, crisp pauses."),
    "malik": ("Orus", "Confident, slightly dramatic cheapskate Indian office boss; natural Hindi comic timing, assertive."),
    "chintu": ("Puck", "Youthful, stressed yet relatable Gen-Z Indian office employee; natural expressive conversational Hindi."),
    "tanvi": ("Aoede", "Sharp, witty, smart female Indian corporate colleague; sarcastic yet natural conversational Hindi."),
    "mona": ("Kore", "Expressive, dramatic female Indian personal assistant; lively natural conversational Hindi."),
    "chacha": ("Fenrir", "Warm, calm, wise yet mischievous senior Indian office uncle; relaxed natural conversational Hindi."),
}

# OpenAI gpt-4o-mini-tts expressive speaker mapping
OPENAI_VOICE_BY_SPEAKER: dict[str, str] = {
    "narrator": "ash",
    "malik": "onyx",
    "chintu": "echo",
    "tanvi": "nova",
    "mona": "shimmer",
    "chacha": "fable",
}


def polish_voice_audio(
    mp3_path: Path,
    speaker_id: str = "",
    ffmpeg_exe: str | None = None,
) -> bool:
    """Apply studio vocal warmth, de-robotize 3kHz metallic spike, and trim dead air gently."""
    if not mp3_path.exists() or mp3_path.stat().st_size == 0:
        return False
    ffmpeg = ffmpeg_exe or _find_ffmpeg_optional()
    if not ffmpeg:
        return False

    sp = (speaker_id or "").strip().lower()
    # Subtle per-character acoustic warmth so cast stays distinct without robotic pitch shifting
    low_warmth_db = 2.8 if sp in ("chacha", "malik") else 1.8
    presence_db = 1.2 if sp in ("narrator", "tanvi", "mona") else 0.4

    filter_chain = (
        "aresample=48000,"
        "highpass=f=82,"
        f"equalizer=f=175:t=q:w=1.2:g={low_warmth_db},"
        "equalizer=f=3150:t=q:w=1.8:g=-2.8,"
        f"equalizer=f=5200:t=q:w=1.6:g={presence_db},"
        "equalizer=f=7500:t=q:w=1.4:g=-1.5,"
        "silenceremove=start_periods=1:start_duration=0.015:start_threshold=-50dB,"
        "areverse,"
        "silenceremove=start_periods=1:start_duration=0.04:start_threshold=-50dB,"
        "areverse,"
        "acompressor=threshold=-18dB:ratio=2.2:attack=12:release=120:makeup=1.4,"
        "alimiter=limit=0.92,"
        "afade=t=in:d=0.012"
    )

    tmp_path = mp3_path.with_name(f"{mp3_path.stem}_warm.mp3")
    cmd = [
        ffmpeg,
        "-y",
        "-loglevel",
        "error",
        "-i",
        str(mp3_path),
        "-af",
        filter_chain,
        "-ar",
        "48000",
        "-c:a",
        "libmp3lame",
        "-b:a",
        "192k",
        str(tmp_path),
    ]
    try:
        subprocess.run(cmd, check=True, timeout=25)
        if tmp_path.exists() and tmp_path.stat().st_size > 800:
            tmp_path.replace(mp3_path)
            return True
    except Exception:
        pass
    finally:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
    return False


def _convert_raw_to_mp3(raw_path: Path, out_mp3: Path, is_pcm_s16le: bool = False, sample_rate: int = 24000) -> bool:
    ffmpeg = _find_ffmpeg_optional()
    if not ffmpeg or not raw_path.exists() or raw_path.stat().st_size == 0:
        return False
    cmd = [ffmpeg, "-y", "-loglevel", "error"]
    if is_pcm_s16le:
        cmd.extend(["-f", "s16le", "-ar", str(sample_rate), "-ac", "1"])
    cmd.extend(["-i", str(raw_path), "-ar", "48000", "-c:a", "libmp3lame", "-b:a", "192k", str(out_mp3)])
    try:
        subprocess.run(cmd, check=True, timeout=25)
        return out_mp3.exists() and out_mp3.stat().st_size > 800
    except Exception:
        return False


def _try_gemini_tts(text: str, speaker_id: str, out_path: Path) -> str | None:
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        return None
    voice_name, style_note = GEMINI_VOICE_BY_SPEAKER.get(
        speaker_id.lower(),
        ("Puck", "Expressive, natural Indian Hindi comedy character."),
    )
    model = os.environ.get("GEMINI_TTS_MODEL", "gemini-2.5-flash-preview-tts").strip()
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
    prompt = f"{style_note} Say this line naturally in Indian Hindi/Hinglish without sounding robotic: {text}"
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": {
                "voiceConfig": {
                    "prebuiltVoiceConfig": {"voiceName": voice_name},
                }
            },
        },
    }
    raw_pcm = out_path.with_suffix(".pcm")
    try:
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=25) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        inline = data["candidates"][0]["content"]["parts"][0]["inlineData"]
        audio_bytes = base64.b64decode(inline["data"])
        mime = str(inline.get("mimeType", "")).lower()
        if "mpeg" in mime or "mp3" in mime:
            out_path.write_bytes(audio_bytes)
            return f"Gemini:{voice_name}"
        raw_pcm.write_bytes(audio_bytes)
        sr = 24000
        if "rate=" in mime:
            try:
                sr = int(mime.split("rate=")[1].split(";")[0].strip())
            except Exception:
                sr = 24000
        if _convert_raw_to_mp3(raw_pcm, out_path, is_pcm_s16le=("pcm" in mime or "l16" in mime), sample_rate=sr):
            return f"Gemini:{voice_name}"
    except Exception:
        pass
    finally:
        if raw_pcm.exists():
            raw_pcm.unlink(missing_ok=True)
    return None


def _try_openai_tts(text: str, speaker_id: str, out_path: Path) -> str | None:
    api_key = os.environ.get("OPENAI_API_KEY", "").strip()
    if not api_key:
        return None
    voice_name = OPENAI_VOICE_BY_SPEAKER.get(speaker_id.lower(), "onyx")
    model = os.environ.get("OPENAI_TTS_MODEL", "gpt-4o-mini-tts").strip()
    payload: dict = {
        "model": model,
        "voice": voice_name,
        "input": text,
        "response_format": "mp3",
    }
    if "gpt-4o-mini-tts" in model:
        payload["instructions"] = (
            "Speak naturally in expressive Indian Hindi/Hinglish comedy style with human breathing, "
            "warm conversational tone, and clear comic timing."
        )
    try:
        req = urllib.request.Request(
            "https://api.openai.com/v1/audio/speech",
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {api_key}",
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=25) as resp:
            audio_bytes = resp.read()
        if len(audio_bytes) > 800:
            out_path.write_bytes(audio_bytes)
            return f"OpenAI:{voice_name}"
    except Exception:
        pass
    return None


def _try_elevenlabs_tts(text: str, speaker_id: str, out_path: Path) -> str | None:
    api_key = os.environ.get("ELEVENLABS_API_KEY", "").strip()
    if not api_key:
        return None
    # Allow per-speaker voice ID env override (e.g. ELEVENLABS_VOICE_MALIK) or default ELEVENLABS_VOICE_ID
    sp_env = f"ELEVENLABS_VOICE_{speaker_id.upper()}"
    voice_id = os.environ.get(sp_env, "").strip() or os.environ.get("ELEVENLABS_VOICE_ID", "").strip()
    if not voice_id:
        return None
    payload = {
        "text": text,
        "model_id": os.environ.get("ELEVENLABS_MODEL_ID", "eleven_multilingual_v2").strip(),
        "voice_settings": {
            "stability": 0.42,
            "similarity_boost": 0.78,
            "style": 0.45,
            "use_speaker_boost": True,
        },
    }
    try:
        req = urllib.request.Request(
            f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}",
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Accept": "audio/mpeg",
                "xi-api-key": api_key,
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=25) as resp:
            audio_bytes = resp.read()
        if len(audio_bytes) > 800:
            out_path.write_bytes(audio_bytes)
            return f"ElevenLabs:{voice_id[:8]}"
    except Exception:
        pass
    return None


def _prepare_natural_tts_text(voice_text: str) -> str:
    """Enhance punctuation spacing slightly so neural TTS pauses naturally without rushing."""
    clean = " ".join(str(voice_text or "").split()).strip()
    return re.sub(r"\s*\.{3,}\s*", ", ", clean)


async def synthesize_natural_voice(
    voice_text: str,
    edge_voice: str,
    rate: str,
    pitch: str,
    out_path: Path,
    speaker_id: str = "",
    provider: str | None = None,
    retry_delays: tuple[float, ...] = (1.5, 3.0, 5.0),
) -> str:
    """Synthesize natural-sounding speech using configured AI provider or warm Studio Edge-TTS."""
    chosen_provider = (provider or os.environ.get("TTS_PROVIDER", "auto")).strip().lower()
    natural_text = _prepare_natural_tts_text(voice_text)

    if chosen_provider in ("auto", "elevenlabs") and os.environ.get("ELEVENLABS_API_KEY"):
        used = await asyncio.to_thread(_try_elevenlabs_tts, natural_text, speaker_id, out_path)
        if used:
            polish_voice_audio(out_path, speaker_id=speaker_id)
            return used

    if chosen_provider in ("auto", "openai") and os.environ.get("OPENAI_API_KEY"):
        used = await asyncio.to_thread(_try_openai_tts, natural_text, speaker_id, out_path)
        if used:
            polish_voice_audio(out_path, speaker_id=speaker_id)
            return used

    use_gemini_tts = chosen_provider == "gemini" or (
        chosen_provider == "auto" and os.environ.get("USE_GEMINI_TTS", "").strip() == "1"
    )
    if use_gemini_tts and os.environ.get("GEMINI_API_KEY"):
        used = await asyncio.to_thread(_try_gemini_tts, natural_text, speaker_id, out_path)
        if used:
            polish_voice_audio(out_path, speaker_id=speaker_id)
            return used

    # Free high-clarity Studio Edge-TTS with gentle pitch/rate (zero metallic robot distortion)
    last_exc: Exception | None = None
    for attempt in range(1, len(retry_delays) + 3):
        try:
            if out_path.exists():
                out_path.unlink()
            if attempt <= len(retry_delays) + 1:
                communicate = edge_tts.Communicate(natural_text, edge_voice, rate=rate, pitch=pitch)
            else:
                communicate = edge_tts.Communicate(natural_text, edge_voice)
            await asyncio.wait_for(communicate.save(str(out_path)), timeout=20)
            if out_path.exists() and out_path.stat().st_size > 0:
                polish_voice_audio(out_path, speaker_id=speaker_id)
                return f"{edge_voice} (Studio Warm)"
            raise RuntimeError("Edge-TTS produced an empty audio file.")
        except Exception as exc:
            last_exc = exc
            if out_path.exists():
                out_path.unlink()
            if attempt <= len(retry_delays):
                await asyncio.sleep(retry_delays[attempt - 1])

    try:
        from gtts import gTTS

        await asyncio.to_thread(lambda: gTTS(text=natural_text, lang="hi").save(str(out_path)))
        if out_path.exists() and out_path.stat().st_size > 0:
            polish_voice_audio(out_path, speaker_id=speaker_id)
            return "gTTS (hi)"
    except Exception:
        pass

    assert last_exc is not None
    raise last_exc
