"""Natural Human-Like Indian Hinglish Voice Engine for Malik Ji Pro Max.

Supports real conversational Indian voices across tiered providers:
1. Sarvam AI Bulbul (`SARVAM_API_KEY`): Native Indian Hinglish conversational voices.
2. ElevenLabs (`ELEVENLABS_API_KEY`): Multilingual expressive voice acting.
3. OpenAI Expressive TTS (`OPENAI_API_KEY`, `gpt-4o-mini-tts`): Acting-prompted Hinglish speech.
4. Gemini 2.5 Flash TTS (`GEMINI_API_KEY`, `gemini-2.5-flash-preview-tts`): Expressive Hinglish acting
   enabled automatically in `auto` mode when GEMINI_API_KEY is configured (with 429 retry/backoff).
5. Free fallback: Studio-warmed Edge-TTS (`hi-IN-MadhurNeural` / `hi-IN-SwaraNeural`).
"""

from __future__ import annotations

import asyncio
import base64
import json
import os
import re
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path

import edge_tts

from scripts.shorts_algorithm import _find_ffmpeg_optional

# Sarvam AI Bulbul v3 native Indian conversational speaker mapping
SARVAM_VOICE_BY_SPEAKER: dict[str, tuple[str, float]] = {
    "narrator": ("aditya", 1.05),
    "malik": ("shubh", 1.02),
    "bunty": ("rohan", 1.06),
    "shruti": ("kavya", 1.04),
    "kajal": ("simran", 1.05),
    "monty": ("aditya", 1.03),
    "goli": ("rohan", 1.08),
    "chacha": ("rahul", 0.96),
}

# Gemini TTS expressive Indian corporate Hinglish acting profiles
GEMINI_VOICE_BY_SPEAKER: dict[str, tuple[str, str]] = {
    "narrator": (
        "Achird",
        "Indian speaker from Mumbai/Delhi speaking crisp urban Hinglish office banter. Fast, witty reel storyteller Indian cadence — never American or British accent.",
    ),
    "malik": (
        "Orus",
        "Indian startup/lala boss speaking expressive Gurgaon/Mumbai corporate Hinglish. Dramatic, overconfident kanjoos boss tone with natural Indian accent.",
    ),
    "bunty": (
        "Puck",
        "24-year-old Indian corporate IT developer from Bengaluru/Noida speaking tired, relatable Hinglish office complaints in genuine Indian accent.",
    ),
    "shruti": (
        "Aoede",
        "Sharp, witty young Indian female corporate teammate speaking natural Delhi/Mumbai office Hinglish with crisp Indian English corporate buzzwords.",
    ),
    "kajal": (
        "Kore",
        "Lively, fast-talking young Indian female office PA speaking expressive urban Indian Hinglish with natural corporate office inflection.",
    ),
    "monty": (
        "Charon",
        "Over-dramatic Indian corporate HR manager speaking Gurgaon/Bengaluru Hinglish packed with fake-sweet buzzwords in an authentic Indian accent.",
    ),
    "goli": (
        "Fenrir",
        "Cheeky, unfiltered 24-year-old Indian office coworker gossiping over chai in casual, punchy Indian Hinglish.",
    ),
    "chacha": (
        "Fenrir",
        "Chilled-out 55-year-old Indian office uncle speaking relaxed, humorous Hinglish with warm Delhi/UP Indian inflection.",
    ),
}

# OpenAI gpt-4o-mini-tts expressive speaker mapping
OPENAI_VOICE_BY_SPEAKER: dict[str, str] = {
    "narrator": "ash",
    "malik": "onyx",
    "bunty": "echo",
    "shruti": "nova",
    "kajal": "shimmer",
    "monty": "sage",
    "goli": "echo",
    "chacha": "fable",
}


def polish_voice_audio(
    mp3_path: Path,
    speaker_id: str = "",
    ffmpeg_exe: str | None = None,
    apply_de_robot_eq: bool = True,
) -> bool:
    """Apply clean broadcast polish and gently trim leading/trailing dead air without clipping speech."""
    if not mp3_path.exists() or mp3_path.stat().st_size == 0:
        return False
    ffmpeg = ffmpeg_exe or _find_ffmpeg_optional()
    if not ffmpeg:
        return False

    sp = (speaker_id or "").strip().lower()
    low_warmth_db = 2.6 if sp in ("chacha", "malik", "monty") else 1.5
    presence_db = 1.0 if sp in ("narrator", "shruti", "kajal") else 0.4

    eq_steps = (
        f"equalizer=f=175:t=q:w=1.2:g={low_warmth_db},"
        "equalizer=f=3150:t=q:w=1.8:g=-2.6,"
        f"equalizer=f=5200:t=q:w=1.6:g={presence_db},"
        "equalizer=f=7500:t=q:w=1.4:g=-1.2,"
        if apply_de_robot_eq
        else ""
    )

    filter_chain = (
        "aresample=48000,"
        "highpass=f=80,"
        f"{eq_steps}"
        "silenceremove=start_periods=1:start_duration=0.015:start_threshold=-50dB,"
        "areverse,"
        "silenceremove=start_periods=1:start_duration=0.04:start_threshold=-50dB,"
        "areverse,"
        "acompressor=threshold=-18dB:ratio=2.0:attack=12:release=120:makeup=1.3,"
        "alimiter=limit=0.92,"
        "afade=t=in:d=0.010"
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


def _is_valid_speech_audio(audio_path: Path, spoken_text: str = "") -> bool:
    """Verify synthesized MP3 actually contains audible non-empty speech (guards against silent API outputs)."""
    if not audio_path.exists() or audio_path.stat().st_size <= 800:
        return False
    ffmpeg = _find_ffmpeg_optional()
    if not ffmpeg:
        return True
    try:
        proc = subprocess.run(
            [ffmpeg, "-loglevel", "error", "-i", str(audio_path), "-f", "s16le", "-ac", "1", "-ar", "8000", "-"],
            capture_output=True,
            check=True,
            timeout=15,
        )
    except Exception:
        return False
    raw = proc.stdout
    total_samples = len(raw) // 2
    if total_samples < 3200:  # < 0.40s total audio
        return False
    word_cnt = len(re.findall(r"[A-Za-z0-9\u0900-\u097F]+", spoken_text or ""))
    if word_cnt >= 4 and total_samples < 5600:  # >=4 spoken words cannot take < 0.70s
        return False
    import struct

    step = 400  # 50ms slices @ 8kHz
    peak = 0
    active_slices = 0
    for start in range(0, total_samples * 2, step * 2):
        chunk_bytes = raw[start : start + step * 2]
        if len(chunk_bytes) < 40:
            continue
        cnt = len(chunk_bytes) // 2
        vals = struct.unpack(f"<{cnt}h", chunk_bytes[: cnt * 2])
        slice_max = max(abs(v) for v in vals)
        if slice_max > peak:
            peak = slice_max
        if slice_max >= 500:
            active_slices += 1
    return peak >= 500 and active_slices >= 2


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


def _try_sarvam_tts(text: str, speaker_id: str, out_path: Path) -> str | None:
    """Synthesize native Indian conversational Hinglish via Sarvam AI Bulbul."""
    api_key = os.environ.get("SARVAM_API_KEY", "").strip()
    if not api_key:
        return None
    sp_low = speaker_id.lower()
    default_speaker, default_pace = SARVAM_VOICE_BY_SPEAKER.get(sp_low, ("shubh", 1.03))
    speaker = os.environ.get(f"SARVAM_SPEAKER_{sp_low.upper()}", "").strip() or default_speaker
    model = os.environ.get("SARVAM_TTS_MODEL", "bulbul:v3").strip()
    payload = {
        "text": text[:2400],
        "language_code": "hi-IN",
        "model": model,
        "speaker": speaker,
        "pace": default_pace,
        "speech_sample_rate": 24000,
    }
    raw_wav = out_path.with_suffix(".wav")
    try:
        req = urllib.request.Request(
            "https://api.sarvam.ai/text-to-speech",
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "api-subscription-key": api_key,
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=25) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        audios = data.get("audios") or []
        if not audios:
            return None
        raw_wav.write_bytes(base64.b64decode(audios[0]))
        if _convert_raw_to_mp3(raw_wav, out_path, is_pcm_s16le=False):
            return f"Sarvam:{speaker}"
    except Exception as exc:
        print(f"  [Voice] Sarvam TTS skipped ({exc})")
    finally:
        if raw_wav.exists():
            raw_wav.unlink(missing_ok=True)
    return None


def _build_emotion_direction(speaker_id: str, emotion_hint: str = "") -> str:
    """Concise Indian corporate Hinglish acting metadata (never placed inside spoken transcript text)."""
    base_styles = {
        "narrator": "energetic urban Indian Hinglish comedy storyteller, natural Indian accent",
        "malik": "dramatic sarcastic Indian corporate boss, Mumbai/Delhi Indian Hinglish accent",
        "bunty": "tired relatable young Indian IT developer speaking casual Indian Hinglish",
        "shruti": "witty sarcastic young Indian female office colleague speaking natural Hinglish",
        "kajal": "lively expressive Indian female executive assistant speaking fast urban Hinglish",
        "monty": "over-dramatic fake-sweet Indian corporate HR manager speaking Hinglish",
        "goli": "cheeky unfiltered young Indian coworker gossiping over office chai in Hinglish",
        "chacha": "relaxed humorous senior Indian uncle speaking warm desi Hinglish",
    }
    base = base_styles.get(speaker_id.lower(), "conversational urban Indian corporate Hinglish")
    hint = (emotion_hint or "").lower()
    if "angry" in hint or "scold" in hint or "fist" in hint:
        return f"{base}, annoyed and dramatic"
    if "shocked" in hint or "panic" in hint:
        return f"{base}, shocked and panicked"
    if "tired" in hint or "plead" in hint or "facepalm" in hint:
        return f"{base}, exhausted and pleading"
    if "smug" in hint or "hype" in hint or "sigma" in hint:
        return f"{base}, smug and playful"
    return base


_CORPORATE_ENGLISH_RESTORES: tuple[tuple[str, str], ...] = (
    ("डब्ल्यूएफ़एच", "WFH"),
    ("सीटीसी", "CTC"),
    ("केपीआई", "KPI"),
    ("ईओडी", "EOD"),
    ("एचआर", "HR"),
    ("पीडीएफ", "PDF"),
    ("एसएमएस", "SMS"),
    ("सीईओ", "CEO"),
    ("वाई-फ़ाई", "Wi-Fi"),
    ("वाईफाई", "Wi-Fi"),
    ("क्यू फ़ोर", "Q4"),
    ("सिंक-अप", "sync-up"),
    ("सिंक अप", "sync-up"),
    ("अप्रेज़ल", "appraisal"),
    ("ओवरटाइम", "overtime"),
    ("डेडलाइन", "deadline"),
    ("बायोमेट्रिक", "biometric"),
    ("नोटिस पीरियड", "notice period"),
    ("मंडे", "Monday"),
    ("फ़्राइडे", "Friday"),
    ("वीकेंड", "weekend"),
    ("मीटिंग", "meeting"),
    ("लैपटॉप", "laptop"),
    ("बोनस", "bonus"),
    ("फ़ैमिली", "family"),
)


def format_indian_corporate_hinglish_voice(voice_text: str, hinglish_text: str = "") -> str:
    """Keep Hindi in Devanagari (for Indian hi-IN phonetics) and corporate terms in crisp Indian English."""
    src = str(voice_text or hinglish_text or "").strip()
    if not src:
        return ""
    out = src
    for deva, eng in _CORPORATE_ENGLISH_RESTORES:
        out = out.replace(deva, eng)
    return " ".join(out.split())


def _build_gemini_tts_payload(
    text: str,
    voice_name: str,
    style: str,
    use_speech_metadata: bool,
    use_system_instruction: bool = True,
) -> dict:
    """Steer Gemini TTS to an authentic Indian Hinglish accent while keeping spoken text verbatim."""
    part: dict = {"text": text}
    if use_speech_metadata and style:
        part["speechMetadata"] = {"style": style}
    payload: dict = {
        "contents": [{"role": "user", "parts": [part]}],
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": {
                "voiceConfig": {
                    "prebuiltVoiceConfig": {"voiceName": voice_name},
                }
            },
        },
    }
    if use_system_instruction:
        accent_dir = (
            "You are an Indian voice actor in a Mumbai/Bengaluru corporate office comedy. "
            "Always speak in an authentic, everyday urban Indian Hinglish accent (natural hi-IN Hindi & en-IN Indian-English corporate pronunciation, never American or British). "
            f"Character delivery: {style}. "
            "Read ONLY the user's exact dialogue verbatim — never speak stage directions or extra commentary."
        )
        payload["systemInstruction"] = {"parts": [{"text": accent_dir}]}
    return payload


_GEMINI_QUOTA_EXHAUSTED = False
_DISCOVERED_MODELS_CACHE: dict[tuple[str, str], list[str]] = {}
_UNHEALTHY_TEXT_MODELS: set[str] = set()
_LAST_WORKING_TEXT_MODEL: str | None = None
_TTS_COOLDOWN_UNTIL: dict[str, float] = {}
_TTS_EXHAUSTED_MODELS: set[str] = set()
_TTS_RR_CURSOR = 0


def _gemini_model_version(name: str) -> float:
    ver_match = re.search(r"gemini-(\d+(?:\.\d+)?)", name.lower())
    return float(ver_match.group(1)) if ver_match else 0.0


def _gemini_model_rank(name: str, kind: str) -> tuple:
    low = name.lower()
    ver = _gemini_model_version(name)
    is_flash = 1 if "flash" in low else 0
    is_lite = 1 if "lite" in low else 0
    is_preview = 1 if ("preview" in low or "exp" in low) else 0
    if kind == "tts":
        return (1 if "tts" in low else 0, ver, is_flash, -is_lite, -is_preview)
    return (is_flash, ver, -is_lite, -is_preview)


def _thinking_config_variants(model: str) -> list[dict | None]:
    """Return ordered thinkingConfig payloads appropriate for Gemini 3+ vs Gemini 2.5."""
    ver = _gemini_model_version(model)
    if ver >= 3.0:
        return [{"thinkingLevel": "MINIMAL"}, {"thinkingLevel": "LOW"}, None]
    if ver >= 2.5:
        return [{"thinkingBudget": 0}, None]
    return [None]


def _order_text_candidates(discovered: list[str], max_models: int) -> list[str]:
    """Put last-working model first, newest Flash second, then active fallbacks (no hardcoded 404 models when live list exists)."""
    pool = list(discovered[:max_models])
    prioritized: list[str] = []
    if _LAST_WORKING_TEXT_MODEL and _LAST_WORKING_TEXT_MODEL not in _UNHEALTHY_TEXT_MODELS:
        prioritized.append(_LAST_WORKING_TEXT_MODEL)

    head_3x = [m for m in pool if _gemini_model_version(m) >= 3.0 and m not in _UNHEALTHY_TEXT_MODELS]
    if head_3x and head_3x[0] not in prioritized:
        prioritized.append(head_3x[0])

    for fb in ("gemini-2.5-flash", "gemini-2.5-flash-lite"):
        if fb in pool and fb not in prioritized and fb not in _UNHEALTHY_TEXT_MODELS:
            prioritized.append(fb)

    for m in pool:
        if m not in prioritized and m not in _UNHEALTHY_TEXT_MODELS:
            prioritized.append(m)

    return prioritized or [m for m in pool if m not in _UNHEALTHY_TEXT_MODELS] or pool


def generate_gemini_text(
    api_key: str,
    prompt: str,
    *,
    temperature: float = 0.8,
    max_output_tokens: int = 2400,
    response_mime_type: str | None = None,
    timeout: int = 18,
    explicit_model: str = "",
    max_models: int = 6,
    log_prefix: str = "[Story]",
    quiet: bool = False,
) -> str:
    """Call Gemini generateContent across active text models with version-aware thinking disable and failure memory."""
    global _LAST_WORKING_TEXT_MODEL
    if not api_key:
        raise RuntimeError("Missing GEMINI_API_KEY.")

    candidates = (
        [explicit_model]
        if explicit_model
        else _order_text_candidates(discover_gemini_models(api_key, kind="text"), max_models=max_models)
    )
    last_err: Exception | None = None

    for model in candidates:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
        for thinking_cfg in _thinking_config_variants(model):
            gen_cfg: dict = {
                "temperature": temperature,
                "maxOutputTokens": max_output_tokens,
            }
            if response_mime_type:
                gen_cfg["responseMimeType"] = response_mime_type
            if thinking_cfg is not None:
                gen_cfg["thinkingConfig"] = thinking_cfg

            body = json.dumps({
                "contents": [{"parts": [{"text": prompt}]}],
                "generationConfig": gen_cfg,
            }).encode("utf-8")
            req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"}, method="POST")
            try:
                with urllib.request.urlopen(req, timeout=timeout) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                raw_text = str(data["candidates"][0]["content"]["parts"][0]["text"])
                if raw_text:
                    _LAST_WORKING_TEXT_MODEL = model
                    return raw_text
                break
            except urllib.error.HTTPError as http_exc:
                last_err = http_exc
                if http_exc.code == 400 and thinking_cfg is not None:
                    continue
                if http_exc.code in (404, 429, 500, 502, 503, 504):
                    _UNHEALTHY_TEXT_MODELS.add(model)
                if not quiet:
                    print(f"  {log_prefix} Gemini model {model} failed (HTTP {http_exc.code}); trying next...")
                break
            except (urllib.error.URLError, TimeoutError, OSError, KeyError, IndexError, ValueError) as exc:
                last_err = exc
                _UNHEALTHY_TEXT_MODELS.add(model)
                if not quiet:
                    print(f"  {log_prefix} Gemini model {model} failed ({exc}); trying next...")
                break

    if last_err is not None:
        raise last_err
    raise RuntimeError("No Gemini text models returned content.")


def discover_gemini_models(api_key: str, kind: str = "text") -> list[str]:
    """Query live Gemini v1beta models enabled on api_key to avoid 404s from retired model IDs."""
    defaults = (
        ["gemini-3.8-flash-tts", "gemini-3.8-flash-lite-tts", "gemini-3.1-flash-tts-preview", "gemini-2.5-flash-preview-tts", "gemini-2.5-flash-tts"]
        if kind == "tts"
        else ["gemini-2.5-flash", "gemini-3-flash-preview", "gemini-2.5-flash-lite", "gemini-2.0-flash"]
    )
    if not api_key:
        return defaults
    cache_key = (api_key[-8:], kind)
    if cache_key in _DISCOVERED_MODELS_CACHE:
        return _DISCOVERED_MODELS_CACHE[cache_key]

    discovered: list[str] = []
    try:
        url = f"https://generativelanguage.googleapis.com/v1beta/models?key={api_key}"
        req = urllib.request.Request(url, method="GET")
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        for m in data.get("models", []) or []:
            methods = m.get("supportedGenerationMethods") or []
            if "generateContent" not in methods:
                continue
            short_name = str(m.get("name", "")).split("/")[-1].strip()
            low = short_name.lower()
            if not low.startswith("gemini-"):
                continue
            if kind == "tts":
                if "tts" in low:
                    discovered.append(short_name)
            else:
                if any(bad in low for bad in ("tts", "image", "imagen", "veo", "embedding", "aqa", "robotics", "audio", "live", "computer")):
                    continue
                discovered.append(short_name)
    except Exception:
        discovered = []

    discovered.sort(key=lambda n: _gemini_model_rank(n, kind), reverse=True)
    merged: list[str] = []
    seen: set[str] = set()
    pool_order = discovered if discovered else defaults
    for name in [*pool_order, *(defaults if not discovered else [])]:
        if name not in seen:
            seen.add(name)
            merged.append(name)
    _DISCOVERED_MODELS_CACHE[cache_key] = merged
    if discovered:
        print(f"  [Gemini] Active {kind} models on key: {', '.join(discovered[:4])}")
    return merged


def get_active_voice_provider(provider: str | None = None) -> str:
    chosen = (provider or os.environ.get("TTS_PROVIDER", "auto")).strip().lower()
    if chosen in ("auto", "sarvam") and os.environ.get("SARVAM_API_KEY", "").strip():
        return "Sarvam AI Bulbul (Native Indian Hinglish)"
    if chosen in ("auto", "elevenlabs") and os.environ.get("ELEVENLABS_API_KEY", "").strip():
        return "ElevenLabs Multilingual"
    if chosen in ("auto", "openai") and os.environ.get("OPENAI_API_KEY", "").strip():
        return "OpenAI Expressive TTS (gpt-4o-mini-tts)"
    if chosen in ("auto", "gemini") and os.environ.get("GEMINI_API_KEY", "").strip() and not _GEMINI_QUOTA_EXHAUSTED:
        return "Gemini 2.5 Flash TTS (Expressive Hinglish)"
    return "Edge-TTS Studio Warm (add SARVAM_API_KEY or GEMINI_API_KEY for real human Indian acting voices)"


def _try_gemini_tts(text: str, speaker_id: str, out_path: Path, emotion_hint: str = "") -> str | None:
    """Synthesize expressive Indian Hinglish dialogue via Gemini TTS with round-robin 429 failover."""
    global _GEMINI_QUOTA_EXHAUSTED, _TTS_RR_CURSOR
    if _GEMINI_QUOTA_EXHAUSTED:
        return None
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        return None
    voice_name, _base = GEMINI_VOICE_BY_SPEAKER.get(speaker_id.lower(), ("Puck", ""))
    direction = _build_emotion_direction(speaker_id, emotion_hint)
    explicit_model = os.environ.get("GEMINI_TTS_MODEL", "").strip()
    base_models = [explicit_model] if explicit_model else discover_gemini_models(api_key, kind="tts")
    raw_pcm = out_path.with_suffix(".pcm")
    retry_waits = (5.0, 12.0, 22.0)

    def _call_tts_model(model: str) -> str | None:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
        use_meta = "3.8" in model.lower()
        use_sys_inst = True
        net_attempts = 0
        while True:
            payload = _build_gemini_tts_payload(
                text,
                voice_name,
                direction,
                use_speech_metadata=use_meta,
                use_system_instruction=use_sys_inst,
            )
            try:
                req = urllib.request.Request(
                    url,
                    data=json.dumps(payload).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=30) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                parts = data["candidates"][0]["content"].get("parts") or []
                inline = next(
                    (p["inlineData"] for p in parts if isinstance(p, dict) and isinstance(p.get("inlineData"), dict) and p["inlineData"].get("data")),
                    None,
                )
                if not inline:
                    raise KeyError("inlineData")
                audio_bytes = base64.b64decode(inline["data"])
                mime = str(inline.get("mimeType", "")).lower()
                converted_ok = False
                if "mpeg" in mime or "mp3" in mime:
                    out_path.write_bytes(audio_bytes)
                    converted_ok = out_path.exists() and out_path.stat().st_size > 800
                else:
                    raw_pcm.write_bytes(audio_bytes)
                    sr = 24000
                    if "rate=" in mime:
                        try:
                            sr = int(mime.split("rate=")[1].split(";")[0].strip())
                        except Exception:
                            sr = 24000
                    converted_ok = _convert_raw_to_mp3(
                        raw_pcm,
                        out_path,
                        is_pcm_s16le=("pcm" in mime or "l16" in mime),
                        sample_rate=sr,
                    )
                if converted_ok and _is_valid_speech_audio(out_path, text):
                    return f"GeminiTTS:{voice_name}"
                if out_path.exists():
                    out_path.unlink(missing_ok=True)
                print(f"  [Voice] Gemini TTS ({model}) produced silent/clipped audio; trying next TTS model...")
                _TTS_COOLDOWN_UNTIL[model] = time.monotonic() + 20.0
                return None
            except urllib.error.HTTPError as exc:
                err_txt = ""
                try:
                    err_txt = exc.read().decode("utf-8", errors="replace")[:220]
                except Exception:
                    pass
                if exc.code == 400 and use_meta:
                    use_meta = False
                    continue
                if exc.code == 400 and use_sys_inst:
                    use_sys_inst = False
                    continue
                if exc.code in (400, 404):
                    _TTS_EXHAUSTED_MODELS.add(model)
                    print(f"  [Voice] Model {model} unavailable ({exc.code}); trying next TTS model...")
                    return None
                if exc.code == 429:
                    if "PerDay" in err_txt or '"limit": 0' in err_txt or "limit: 0" in err_txt:
                        _TTS_EXHAUSTED_MODELS.add(model)
                        print(f"  [Voice] Quota reached for {model}; trying fallback...")
                    else:
                        _TTS_COOLDOWN_UNTIL[model] = time.monotonic() + 22.0
                        print(f"  [Voice] {model} rate-limited (429); trying next TTS model...")
                    return None
                _TTS_COOLDOWN_UNTIL[model] = time.monotonic() + 30.0
                print(f"  [Voice] Gemini TTS ({model}) HTTP {exc.code} ({err_txt})")
                return None
            except Exception as exc:
                if net_attempts < 1:
                    net_attempts += 1
                    time.sleep(1.5)
                    continue
                _TTS_COOLDOWN_UNTIL[model] = time.monotonic() + 15.0
                print(f"  [Voice] Gemini TTS ({model}) unavailable ({exc}); trying next...")
                return None

    try:
        for round_idx in range(len(retry_waits) + 1):
            active_models = [m for m in base_models if m not in _TTS_EXHAUSTED_MODELS]
            if not active_models:
                _GEMINI_QUOTA_EXHAUSTED = True
                return None

            start = _TTS_RR_CURSOR % len(active_models)
            ordered = active_models[start:] + active_models[:start]
            now = time.monotonic()
            ready_models = [m for m in ordered if _TTS_COOLDOWN_UNTIL.get(m, 0.0) <= now]

            if not ready_models:
                if round_idx >= len(retry_waits):
                    return None
                earliest = min(_TTS_COOLDOWN_UNTIL.get(m, now) for m in active_models)
                wait_s = min(max(1.0, earliest - now), retry_waits[round_idx])
                print(f"  [Voice] All Gemini TTS models rate-limited (429); waiting {wait_s:.0f}s to keep natural voice...")
                time.sleep(wait_s)
                now = time.monotonic()
                ready_models = [m for m in ordered if _TTS_COOLDOWN_UNTIL.get(m, 0.0) <= now]
                if not ready_models:
                    ready_models = ordered

            for model in ready_models:
                if raw_pcm.exists():
                    raw_pcm.unlink(missing_ok=True)
                result = _call_tts_model(model)
                if result:
                    if model in base_models:
                        _TTS_RR_CURSOR = (base_models.index(model) + 1) % len(base_models)
                    else:
                        _TTS_RR_CURSOR += 1
                    return result
    finally:
        if raw_pcm.exists():
            raw_pcm.unlink(missing_ok=True)
    return None


def _try_openai_tts(text: str, speaker_id: str, out_path: Path, emotion_hint: str = "") -> str | None:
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
        payload["instructions"] = _build_emotion_direction(speaker_id, emotion_hint)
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
    except Exception as exc:
        print(f"  [Voice] OpenAI TTS skipped ({exc})")
    return None


def _try_elevenlabs_tts(text: str, speaker_id: str, out_path: Path) -> str | None:
    api_key = os.environ.get("ELEVENLABS_API_KEY", "").strip()
    if not api_key:
        return None
    sp_env = f"ELEVENLABS_VOICE_{speaker_id.upper()}"
    voice_id = os.environ.get(sp_env, "").strip() or os.environ.get("ELEVENLABS_VOICE_ID", "").strip()
    if not voice_id:
        return None
    payload = {
        "text": text,
        "model_id": os.environ.get("ELEVENLABS_MODEL_ID", "eleven_multilingual_v2").strip(),
        "voice_settings": {
            "stability": 0.40,
            "similarity_boost": 0.78,
            "style": 0.50,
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
    except Exception as exc:
        print(f"  [Voice] ElevenLabs TTS skipped ({exc})")
    return None


def _prepare_natural_tts_text(raw_text: str) -> str:
    clean = " ".join(str(raw_text or "").split()).strip()
    clean = re.sub(r"\s*\.{3,}\s*", ", ", clean).strip(" ,;:-")
    if not re.search(r"[A-Za-z0-9\u0900-\u097F]", clean):
        return ""
    return clean


async def synthesize_natural_voice(
    voice_text: str,
    edge_voice: str,
    rate: str,
    pitch: str,
    out_path: Path,
    speaker_id: str = "",
    hinglish_text: str = "",
    emotion_hint: str = "",
    provider: str | None = None,
    retry_delays: tuple[float, ...] = (1.5, 3.0, 5.0),
) -> str:
    """Synthesize conversational Indian speech via Sarvam/ElevenLabs/OpenAI/Gemini or Edge-TTS."""
    chosen_provider = (provider or os.environ.get("TTS_PROVIDER", "auto")).strip().lower()
    # Mixed Devanagari Hindi + crisp English corporate words ensures genuine Indian hi-IN/en-IN pronunciation across ALL TTS engines.
    mixed_corporate = format_indian_corporate_hinglish_voice(voice_text, hinglish_text)
    ai_text = _prepare_natural_tts_text(mixed_corporate or hinglish_text or voice_text) or _prepare_natural_tts_text(hinglish_text or voice_text)
    edge_text = _prepare_natural_tts_text(mixed_corporate or voice_text or hinglish_text) or _prepare_natural_tts_text(hinglish_text)
    if not ai_text:
        ai_text = "अरे भाई, office में आज फिर नया kaand हो गया!"
    if not edge_text:
        edge_text = "अरे भाई, office में आज फिर नया कांड हो गया!"

    for env_key, fn_call, apply_eq in (
        ("SARVAM_API_KEY", lambda: _try_sarvam_tts(ai_text, speaker_id, out_path), False),
        ("ELEVENLABS_API_KEY", lambda: _try_elevenlabs_tts(ai_text, speaker_id, out_path), False),
        ("OPENAI_API_KEY", lambda: _try_openai_tts(ai_text, speaker_id, out_path, emotion_hint), False),
        ("GEMINI_API_KEY", lambda: _try_gemini_tts(ai_text, speaker_id, out_path, emotion_hint), False),
    ):
        prov_name = env_key.split("_")[0].lower()
        if chosen_provider in ("auto", prov_name) and os.environ.get(env_key):
            used = await asyncio.to_thread(fn_call)
            if used:
                polish_voice_audio(out_path, speaker_id=speaker_id, apply_de_robot_eq=apply_eq)
                if _is_valid_speech_audio(out_path, ai_text):
                    return used
                print(f"  [Voice] {used} post-polish audio silent/invalid; falling back to Edge-TTS...")
                if out_path.exists():
                    out_path.unlink(missing_ok=True)

    # Free fallback: Studio-warmed Edge-TTS
    last_exc: Exception | None = None
    for attempt in range(1, len(retry_delays) + 3):
        try:
            if out_path.exists():
                out_path.unlink()
            if attempt <= len(retry_delays) + 1:
                communicate = edge_tts.Communicate(edge_text, edge_voice, rate=rate, pitch=pitch)
            else:
                communicate = edge_tts.Communicate(edge_text, edge_voice)
            await asyncio.wait_for(communicate.save(str(out_path)), timeout=20)
            if out_path.exists() and out_path.stat().st_size > 0:
                polish_voice_audio(out_path, speaker_id=speaker_id, apply_de_robot_eq=True)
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

        await asyncio.to_thread(lambda: gTTS(text=edge_text, lang="hi").save(str(out_path)))
        if out_path.exists() and out_path.stat().st_size > 0:
            polish_voice_audio(out_path, speaker_id=speaker_id, apply_de_robot_eq=True)
            return "gTTS (hi)"
    except Exception:
        pass

    assert last_exc is not None
    raise last_exc
