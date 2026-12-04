import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from contextlib import contextmanager
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DEFAULT_WEB_SESSION_PATH = ROOT / "ig_web_session.json"
GRAPH_API_VERSION = "v21.0"


def load_episode_metadata(episode_json: Path) -> dict:
    if episode_json.exists():
        return json.loads(episode_json.read_text(encoding="utf-8"))
    return {}


def build_reel_caption(
    title: str | None = None,
    episode_json: Path = ROOT / "godot_3d" / "assets" / "episode.json",
) -> str:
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


def has_web_credentials(session_path: Path = DEFAULT_WEB_SESSION_PATH) -> bool:
    if os.environ.get("IG_WEB_SESSION_JSON", "").strip() or session_path.exists():
        return True
    return bool(os.environ.get("IG_USERNAME", "").strip() and os.environ.get("IG_PASSWORD", "").strip())


def has_instagram_credentials(session_path: Path = DEFAULT_WEB_SESSION_PATH) -> bool:
    return has_graph_credentials() or has_web_credentials(session_path)


def _http_json(
    url: str,
    method: str = "GET",
    data: bytes | None = None,
    headers: dict | None = None,
    timeout: int = 120,
) -> dict:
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
                "Instagram Login tokens (graph.instagram.com) require a public HTTPS --video-url."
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


def _click_if_visible(page, selectors: list[str], timeout_ms: int = 1800) -> bool:
    for sel in selectors:
        loc = page.locator(sel).first
        try:
            if loc.is_visible(timeout=timeout_ms):
                loc.click()
                return True
        except Exception:
            continue
    return False


def _dismiss_ig_popups(page) -> None:
    _click_if_visible(
        page,
        [
            "button:has-text('Allow all cookies')",
            "button:has-text('Only allow essential cookies')",
            "button:has-text('Accept all')",
        ],
        timeout_ms=1500,
    )
    for _ in range(3):
        clicked = _click_if_visible(
            page,
            [
                "button:has-text('Not now')",
                "button:has-text('Not Now')",
                "div[role='button']:has-text('Not now')",
                "div[role='button']:has-text('Not Now')",
            ],
            timeout_ms=1500,
        )
        if not clicked:
            break
        time.sleep(0.8)


def _is_ig_logged_in(page) -> bool:
    logged_in_selectors = [
        "svg[aria-label='New post']",
        "svg[aria-label='Create']",
        "svg[aria-label='Home']",
        "a[href*='/accounts/edit/']",
    ]
    for sel in logged_in_selectors:
        try:
            if page.locator(sel).first.is_visible(timeout=1200):
                return True
        except Exception:
            continue
    return False


@contextmanager
def open_instagram_web_page(
    session_path: Path = DEFAULT_WEB_SESSION_PATH,
    headless: bool | None = None,
):
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise RuntimeError(
            "playwright is not installed. Run `pip install playwright && playwright install chromium`."
        ) from exc

    if headless is None:
        headless = bool(os.environ.get("CI") or os.environ.get("GITHUB_ACTIONS"))

    session_env = os.environ.get("IG_WEB_SESSION_JSON", "").strip()
    if session_env and not session_path.exists():
        session_path.write_text(session_env, encoding="utf-8")

    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=headless,
            args=["--disable-blink-features=AutomationControlled", "--disable-notifications"],
        )
        ctx_kwargs: dict = {
            "user_agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
            ),
            "viewport": {"width": 1280, "height": 900},
        }
        if session_path.exists():
            ctx_kwargs["storage_state"] = str(session_path)

        context = browser.new_context(**ctx_kwargs)
        page = context.new_page()
        try:
            page.goto("https://www.instagram.com/", wait_until="domcontentloaded", timeout=60000)
            time.sleep(3)
            _dismiss_ig_popups(page)

            if not _is_ig_logged_in(page):
                username = os.environ.get("IG_USERNAME", "").strip()
                password = os.environ.get("IG_PASSWORD", "").strip()
                if not (username and password):
                    raise RuntimeError(
                        "Instagram session expired or missing. Set IG_USERNAME and IG_PASSWORD."
                    )

                user_input = page.locator("input[name='username'], input[name='email']").first
                pass_input = page.locator("input[name='password'], input[name='pass']").first
                user_input.wait_for(state="visible", timeout=20000)
                user_input.fill(username)
                pass_input.fill(password)

                submitted = _click_if_visible(
                    page,
                    [
                        "button[type='submit']",
                        "div[role='button']:has-text('Log in')",
                        "button:has-text('Log in')",
                    ],
                    timeout_ms=5000,
                )
                if not submitted:
                    pass_input.press("Enter")

                print("Logging in to Instagram Web...", flush=True)
                deadline = time.time() + (90 if not headless else 35)
                while time.time() < deadline:
                    _dismiss_ig_popups(page)
                    if _is_ig_logged_in(page):
                        break
                    time.sleep(1.5)
                else:
                    raise RuntimeError(
                        "Instagram login did not complete in time. If Instagram asked for OTP/challenge, "
                        "complete it in the browser window or run locally without CI."
                    )

            _dismiss_ig_popups(page)
            context.storage_state(path=str(session_path))
            yield page, context
            context.storage_state(path=str(session_path))
        finally:
            browser.close()


def _upload_via_playwright(
    video_path: Path,
    caption: str,
    session_path: Path = DEFAULT_WEB_SESSION_PATH,
    headless: bool | None = None,
) -> str:
    with open_instagram_web_page(session_path=session_path, headless=headless) as (page, _ctx):
        print(f"Uploading {video_path.name} to Instagram Reels via Web...", flush=True)
        create_clicked = _click_if_visible(
            page,
            [
                "svg[aria-label='New post']",
                "svg[aria-label='Create']",
                "a:has-text('Create')",
                "span:text-is('Create')",
            ],
            timeout_ms=8000,
        )
        if not create_clicked:
            raise RuntimeError("Could not find Instagram 'Create' button.")
        time.sleep(1.5)

        # Newer Instagram sidebar opens a submenu ('Post', 'Live video', ...)
        file_input = page.locator("input[type='file']")
        if file_input.count() == 0:
            _click_if_visible(
                page,
                [
                    "a:has-text('Post')",
                    "span:text-is('Post')",
                    "div[role='menuitem']:has-text('Post')",
                ],
                timeout_ms=4000,
            )
            time.sleep(1.2)

        file_input = page.locator("input[type='file']").first
        file_input.wait_for(state="attached", timeout=15000)
        file_input.set_input_files(str(video_path.resolve()))
        time.sleep(4)

        # Dismiss "Video posts are now shared as reels" popup if shown
        _click_if_visible(
            page,
            [
                "div[role='dialog'] button:text-is('OK')",
                "button:text-is('OK')",
                "div[role='button']:text-is('OK')",
            ],
            timeout_ms=2500,
        )

        # Keep 9:16 vertical aspect ratio ("Original") so Reels aren't cropped to 1:1 square
        if _click_if_visible(
            page,
            [
                "div[role='dialog'] svg[aria-label='Select crop']",
                "div[role='dialog'] button[aria-label='Select crop']",
                "svg[aria-label='Select crop']",
            ],
            timeout_ms=2500,
        ):
            time.sleep(0.8)
            _click_if_visible(
                page,
                [
                    "div[role='dialog'] span:text-is('Original')",
                    "span:text-is('Original')",
                    "button:text-is('Original')",
                ],
                timeout_ms=2500,
            )
            time.sleep(0.8)

        # Step 1: Crop -> Trim/Cover
        next_selectors = [
            "div[role='dialog'] div[role='button']:text-is('Next')",
            "div[role='dialog'] button:text-is('Next')",
            "div[role='button']:text-is('Next')",
            "button:text-is('Next')",
        ]
        if not _click_if_visible(page, next_selectors, timeout_ms=15000):
            raise RuntimeError("Could not advance past Instagram crop step ('Next').")
        time.sleep(2.5)

        # Step 2: Trim/Cover -> Caption
        _click_if_visible(page, next_selectors, timeout_ms=6000)
        time.sleep(2.0)

        # Step 3: Caption + Share
        caption_box = page.locator(
            "div[role='dialog'] div[role='textbox'][aria-label*='caption' i], "
            "div[aria-label='Add a caption...'][contenteditable='true'], "
            "div[aria-label='Write a caption...'][contenteditable='true'], "
            "textarea[aria-label*='caption' i]"
        ).first
        caption_box.wait_for(state="visible", timeout=15000)
        caption_box.click()
        caption_box.fill(caption)
        time.sleep(1.5)

        if not _click_if_visible(
            page,
            [
                "div[role='dialog'] div[role='button']:text-is('Share')",
                "div[role='dialog'] button:text-is('Share')",
                "div[role='button']:text-is('Share')",
                "button:text-is('Share')",
            ],
            timeout_ms=10000,
        ):
            raise RuntimeError("Could not click Instagram 'Share' button.")

        print("Waiting for Instagram Reel upload confirmation...", flush=True)
        confirm = page.locator(
            "text=/Your reel has been shared|Your post has been shared|Reel shared/i"
        ).first
        confirm.wait_for(state="visible", timeout=240000)
        print("INSTAGRAM REEL PUBLISHED via Web!")
        _click_if_visible(page, ["svg[aria-label='Close']", "button[aria-label='Close']"], timeout_ms=2500)
        return f"ig_web_{int(time.time())}"


def upload_reel(
    video_path: Path,
    caption: str | None = None,
    title: str | None = None,
    video_url: str | None = None,
    episode_json: Path = ROOT / "godot_3d" / "assets" / "episode.json",
    session_path: Path = DEFAULT_WEB_SESSION_PATH,
    headless: bool | None = None,
) -> str:
    if not video_path.exists() and not video_url:
        raise FileNotFoundError(f"Video file not found: {video_path}")

    final_caption = caption or build_reel_caption(title=title, episode_json=episode_json)

    if has_graph_credentials():
        return _upload_via_graph_api(video_path, final_caption, video_url=video_url)
    if has_web_credentials(session_path):
        return _upload_via_playwright(video_path, final_caption, session_path=session_path, headless=headless)

    raise RuntimeError(
        "No Instagram credentials configured. Set IG_USERNAME and IG_PASSWORD "
        "(or IG_USER_ID + IG_ACCESS_TOKEN)."
    )


def upload_reel_if_configured(
    video_path: Path,
    caption: str | None = None,
    title: str | None = None,
    episode_json: Path = ROOT / "godot_3d" / "assets" / "episode.json",
    session_path: Path = DEFAULT_WEB_SESSION_PATH,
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
    parser.add_argument("--headless", action="store_true", help="Run Chromium headless")
    parser.add_argument("--login-only", action="store_true", help="Login and save ig_web_session.json only")
    args = parser.parse_args()

    try:
        if args.login_only:
            with open_instagram_web_page(headless=True if args.headless else None):
                print(f"Instagram Web login verified and saved to {DEFAULT_WEB_SESSION_PATH.name}!")
            return

        upload_reel(
            video_path=Path(args.video),
            caption=args.caption,
            title=args.title,
            video_url=args.video_url,
            headless=True if args.headless else None,
        )
    except Exception as exc:
        print(f"\nINSTAGRAM ERROR: {exc}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
