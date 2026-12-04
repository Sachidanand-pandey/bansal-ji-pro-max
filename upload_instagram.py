import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DEFAULT_SESSION_PATH = ROOT / "ig_session.json"
GRAPH_API_VERSION = "v21.0"


def load_episode_metadata(episode_json: Path) -> dict:
    if episode_json.exists():
        return json.loads(episode_json.read_text(encoding="utf-8"))
    return {}


def build_reel_caption(title: str | None = None, episode_json: Path = ROOT / "godot_3d" / "assets" / "episode.json") -> str:
    meta = load_episode_metadata(episode_json)
    raw_title = (title or meta.get("youtube_title") or f"Malik Ji Pro Max {date.today()} 😂").strip()
    clean_title = raw_title.replace("#Shorts", "").replace("#shorts", "").strip()
    caption = (
        f"{clean_title}\n\n"
        "🏢 Malik Ji Pro Max Pvt. Ltd. — roz naya Indian office comedy drama!\n"
        "Cast: Malik Ji (Boss) | Mona (PA) | Chintu | Tanvi | Chacha Ji\n"
        "Follow karo roz subah naye 3D Hindi Reels ke liye! 🔥\n\n"
        "#MalikJiProMax #OfficeComedy #HindiReels #CorporateMemes "
        "#DesiComedy #3DAnimation #IndianMemes #FunnyReels #ReelsIndia"
    )
    return caption[:2200]


def has_graph_credentials() -> bool:
    return bool(os.environ.get("IG_USER_ID", "").strip() and os.environ.get("IG_ACCESS_TOKEN", "").strip())


def has_instagrapi_credentials(session_path: Path = DEFAULT_SESSION_PATH) -> bool:
    if (
        os.environ.get("IG_SESSION_ID", "").strip()
        or os.environ.get("IG_SESSION_JSON", "").strip()
        or session_path.exists()
    ):
        return True
    return bool(os.environ.get("IG_USERNAME", "").strip() and os.environ.get("IG_PASSWORD", "").strip())


def has_instagram_credentials(session_path: Path = DEFAULT_SESSION_PATH) -> bool:
    return has_graph_credentials() or has_instagrapi_credentials(session_path)


def _http_json(url: str, method: str = "GET", data: bytes | None = None, headers: dict | None = None, timeout: int = 120) -> dict:
    req = urllib.request.Request(url, data=data, headers=headers or {}, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        err_body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Instagram API HTTP {exc.code}: {err_body}") from exc


def _upload_via_graph_api(
    video_path: Path,
    caption: str,
    video_url: str | None = None,
) -> str:
    ig_user_id = os.environ["IG_USER_ID"].strip()
    access_token = os.environ["IG_ACCESS_TOKEN"].strip()
    graph_host = os.environ.get("IG_GRAPH_HOST", "").strip()
    if not graph_host:
        graph_host = "graph.instagram.com" if access_token.startswith("IGAA") else "graph.facebook.com"

    base_url = f"https://{graph_host}/{GRAPH_API_VERSION}"

    if video_url:
        params = urllib.parse.urlencode(
            {
                "media_type": "REELS",
                "video_url": video_url,
                "caption": caption,
                "share_to_feed": "true",
                "access_token": access_token,
            }
        ).encode("utf-8")
        container = _http_json(f"{base_url}/{ig_user_id}/media", method="POST", data=params)
        container_id = container["id"]
    else:
        if graph_host == "graph.instagram.com":
            raise RuntimeError(
                "Instagram Login tokens (graph.instagram.com) require a public HTTPS --video-url. "
                "For direct local MP4 uploads without Facebook, use IG_USERNAME + IG_PASSWORD (instagrapi) "
                "with `pip install instagrapi`."
            )
        init_params = urllib.parse.urlencode(
            {
                "media_type": "REELS",
                "upload_type": "resumable",
                "caption": caption,
                "share_to_feed": "true",
                "access_token": access_token,
            }
        ).encode("utf-8")
        container = _http_json(f"{base_url}/{ig_user_id}/media", method="POST", data=init_params)
        container_id = container["id"]
        upload_uri = container.get("uri") or f"https://rupload.facebook.com/ig-api-upload/{GRAPH_API_VERSION}/{container_id}"

        video_bytes = video_path.read_bytes()
        print(f"Uploading {video_path.name} ({len(video_bytes) // 1024} KB) to Instagram...", flush=True)
        _http_json(
            upload_uri,
            method="POST",
            data=video_bytes,
            headers={
                "Authorization": f"OAuth {access_token}",
                "offset": "0",
                "file_size": str(len(video_bytes)),
                "Content-Type": "application/octet-stream",
            },
            timeout=300,
        )

    print(f"Waiting for Instagram to process container {container_id}...", flush=True)
    for _ in range(45):
        status_url = f"{base_url}/{container_id}?" + urllib.parse.urlencode(
            {"fields": "status_code,status", "access_token": access_token}
        )
        st = _http_json(status_url, method="GET")
        code = st.get("status_code", "")
        if code == "FINISHED":
            break
        if code in {"ERROR", "EXPIRED"}:
            raise RuntimeError(f"Instagram media processing failed: {st}")
        time.sleep(4)
    else:
        raise TimeoutError(f"Timed out waiting for Instagram container {container_id}")

    pub_params = urllib.parse.urlencode(
        {"creation_id": container_id, "access_token": access_token}
    ).encode("utf-8")
    published = _http_json(f"{base_url}/{ig_user_id}/media_publish", method="POST", data=pub_params)
    media_id = str(published["id"])
    print(f"INSTAGRAM REEL PUBLISHED! Media ID: {media_id}")
    return media_id


def _get_instagrapi_client(
    session_path: Path = DEFAULT_SESSION_PATH,
    session_id: str | None = None,
):
    try:
        from instagrapi import Client
    except ImportError as exc:
        raise RuntimeError(
            "instagrapi is not installed. Run `pip install instagrapi` to upload directly with your Instagram ID/password."
        ) from exc

    cl = Client()
    raw_session_id = (session_id or os.environ.get("IG_SESSION_ID", "")).strip()
    if raw_session_id:
        clean_sid = urllib.parse.unquote(raw_session_id)
        cl.login_by_sessionid(clean_sid)
        cl.dump_settings(str(session_path))
        print(f"Logged in via sessionid and saved session to {session_path.name}")
        return cl

    session_env = os.environ.get("IG_SESSION_JSON", "").strip()
    if session_env:
        settings = json.loads(session_env)
        cl.set_settings(settings)
        saved_sid = (
            settings.get("authorization_data", {}).get("sessionid")
            or settings.get("cookies", {}).get("sessionid")
        )
        if saved_sid:
            cl.init()
            return cl
        username = os.environ.get("IG_USERNAME", "").strip()
        password = os.environ.get("IG_PASSWORD", "").strip()
        if username and password:
            cl.login(username, password)
        return cl

    if session_path.exists():
        settings = json.loads(session_path.read_text(encoding="utf-8"))
        cl.set_settings(settings)
        saved_sid = (
            settings.get("authorization_data", {}).get("sessionid")
            or settings.get("cookies", {}).get("sessionid")
        )
        if saved_sid:
            cl.init()
            return cl
        username = os.environ.get("IG_USERNAME", "").strip()
        password = os.environ.get("IG_PASSWORD", "").strip()
        if username and password:
            cl.login(username, password)
        return cl

    username = os.environ.get("IG_USERNAME", "").strip()
    password = os.environ.get("IG_PASSWORD", "").strip()
    if not (username and password):
        raise RuntimeError(
            "Set IG_SESSION_ID (recommended) or IG_USERNAME and IG_PASSWORD (or ig_session.json / IG_SESSION_JSON)."
        )

    verification_code = os.environ.get("IG_VERIFICATION_CODE", "").strip()
    if verification_code:
        cl.login(username, password, verification_code=verification_code)
    else:
        cl.login(username, password)
    cl.dump_settings(str(session_path))
    print(f"Saved Instagram session to {session_path.name}")
    return cl


def _extract_reel_thumbnail(video_path: Path, out_jpg: Path) -> Path | None:
    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin:
        winget_dir = Path.home() / "AppData/Local/Microsoft/WinGet/Packages"
        for base in [Path("C:/ffmpeg"), winget_dir, Path.home() / "Downloads"]:
            if not base.exists():
                continue
            for exe in base.rglob("ffmpeg.exe"):
                ffmpeg_bin = str(exe)
                break
            if ffmpeg_bin:
                break
    if not ffmpeg_bin:
        return None
    subprocess.run(
        [ffmpeg_bin, "-y", "-ss", "0.5", "-i", str(video_path), "-frames:v", "1", "-q:v", "2", str(out_jpg)],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    return out_jpg if out_jpg.exists() else None


def _upload_via_instagrapi(video_path: Path, caption: str, session_path: Path = DEFAULT_SESSION_PATH) -> str:
    cl = _get_instagrapi_client(session_path)
    print(f"Uploading {video_path.name} to Instagram Reels via instagrapi...", flush=True)
    with tempfile.TemporaryDirectory() as tmp:
        thumb = _extract_reel_thumbnail(video_path, Path(tmp) / "cover.jpg")
        kwargs = {"thumbnail": thumb} if thumb else {}
        media = cl.clip_upload(video_path, caption=caption, **kwargs)
    cl.dump_settings(str(session_path))
    code = getattr(media, "code", None) or getattr(media, "pk", "")
    url = f"https://www.instagram.com/reel/{code}/" if getattr(media, "code", None) else str(code)
    print(f"INSTAGRAM REEL PUBLISHED! {url}")
    return str(getattr(media, "pk", code))


def upload_reel(
    video_path: Path,
    caption: str | None = None,
    title: str | None = None,
    video_url: str | None = None,
    episode_json: Path = ROOT / "godot_3d" / "assets" / "episode.json",
    session_path: Path = DEFAULT_SESSION_PATH,
) -> str:
    if not video_path.exists() and not video_url:
        raise FileNotFoundError(f"Video file not found: {video_path}")

    final_caption = caption or build_reel_caption(title=title, episode_json=episode_json)

    if has_graph_credentials():
        return _upload_via_graph_api(video_path, final_caption, video_url=video_url)
    if has_instagrapi_credentials(session_path):
        return _upload_via_instagrapi(video_path, final_caption, session_path=session_path)

    raise RuntimeError(
        "No Instagram credentials configured. Set either (IG_USER_ID + IG_ACCESS_TOKEN) "
        "or (IG_USERNAME + IG_PASSWORD)."
    )


def upload_reel_if_configured(
    video_path: Path,
    caption: str | None = None,
    title: str | None = None,
    episode_json: Path = ROOT / "godot_3d" / "assets" / "episode.json",
    session_path: Path = DEFAULT_SESSION_PATH,
) -> str | None:
    if not has_instagram_credentials(session_path):
        print("Instagram credentials not configured; skipping Instagram upload.")
        return None
    return upload_reel(
        video_path=video_path,
        caption=caption,
        title=title,
        episode_json=episode_json,
        session_path=session_path,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Upload Malik Ji Pro Max 3D Short to Instagram Reels")
    parser.add_argument(
        "--video",
        default=str(ROOT / "output" / f"episode_3d_{date.today().isoformat()}.mp4"),
        help="Path to MP4 file to upload",
    )
    parser.add_argument("--title", default=None, help="Optional title used to build caption")
    parser.add_argument("--caption", default=None, help="Override full Instagram Reel caption")
    parser.add_argument("--video-url", default=None, help="Public HTTPS MP4 URL (for graph.instagram.com)")
    parser.add_argument("--session-id", default=None, help="Instagram sessionid cookie from browser")
    parser.add_argument("--login-only", action="store_true", help="Login and save ig_session.json only")
    args = parser.parse_args()

    try:
        if args.login_only:
            _get_instagrapi_client(session_id=args.session_id)
            print("Instagram login verified and session saved!")
            return

        upload_reel(
            video_path=Path(args.video),
            caption=args.caption,
            title=args.title,
            video_url=args.video_url,
        )
    except Exception as exc:
        print(f"\nINSTAGRAM ERROR: {exc}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
