# Malik Ji Pro Max

A free Hindi/Hinglish office-brainrot Shorts generator (3D Godot Movie Maker + fallback 2D Pillow mode).

## What it creates
- A fresh date-based office-comedy episode
- Reusable cartoon characters drawn with Python/Pillow (3D-looking 2D style)
- Hindi dialogue using Microsoft Edge TTS (internet required)
- Hindi subtitles burned into the video
- Vertical MP4 video (1080x1920)

## Requirements
- Windows 10/11
- Python 3.10+
- FFmpeg installed and available in PATH
- Internet for Hindi voice generation

## First-time setup (VS Code terminal / PowerShell)
```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

If PowerShell blocks activation:
```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
```

Install FFmpeg:
1. Download a Windows FFmpeg build from https://www.gyan.dev/ffmpeg/builds/
2. Extract it, for example to `C:\ffmpeg`
3. Add `C:\ffmpeg\bin` to Windows PATH
4. Close and reopen VS Code.
5. Test:
```powershell
ffmpeg -version
ffprobe -version
```

## Generate your first episode
```powershell
python main.py
```
Output:
- `output/episode_YYYY-MM-DD.mp4`
- `scenes/episode_YYYY-MM-DD.json`
- `subtitles/episode_YYYY-MM-DD.srt`
- `audio/` contains generated voice clips

To regenerate today's episode:
```powershell
python main.py --force
```

To test without online voice:
```powershell
python main.py --no-voice
```
This creates a video with no spoken audio but keeps Hindi subtitles.

## Important
- Edge TTS is a free online speech service, not an unlimited or guaranteed service. If it is unavailable, retry later or use `--no-voice` to test video generation.
- The included story engine generates daily remixed brainrot episodes (and optionally uses `GEMINI_API_KEY`, `GROQ_API_KEY`, or `OPENAI_API_KEY` if set in environment variables or GitHub Actions Secrets). You can also pass `--topic "your reference"` to `generate_3d_episode.py`, `render_3d_short.py`, or `run_daily.py`.
- The first version uses illustrated 2D characters with depth-like shading, not full 3D models.
- Do not commit credentials, personal files, or generated large videos to GitHub.
