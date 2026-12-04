import argparse
import json
import os
import sys
import time
from contextlib import contextmanager
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DEFAULT_WEB_SESSION_PATH = ROOT / "ig_web_session.json"


def load_episode_metadata(episode_json: Path) -> dict:
    if episode_json.exists():
        return json.loads(episode_json.read_text(encoding="utf-8"))
    return {}


def build_reel_caption(
    title: str | None = None,
    episode_json: Path = ROOT / "godot_3d" / "assets" / "episode.json",
) -> str:
    meta = load_episode_metadata(episode_json)
    if not title and isinstance(meta.get("instagram_caption"), str) and meta["instagram_caption"].strip():
        return meta["instagram_caption"].strip()[:2200]

    raw_title = (title or meta.get("youtube_title") or f"Malik Ji Pro Max {date.today()} 😂").strip()
    clean_title = raw_title.replace("#Shorts", "").replace("#shorts", "").strip(" |-")
    caption = (
        f"{clean_title}\n\n"
        "Aapke office mein bhi aisa Malik Ji hai kya? Apne office bestie ko tag karo! 😂👇\n"
        "Save & Share karo apne office group mein! 🔥\n\n"
        "🏢 Malik Ji Pro Max Pvt. Ltd. — Roz subah 8 baje naya 3D Hindi office drama!\n"
        "Cast: Malik Ji (Boss) | Mona (PA) | Chintu | Tanvi | Chacha Ji\n\n"
        "#MalikJiProMax #HindiReels #OfficeComedy #CorporateMemes #DesiComedy #ReelsIndia"
    )
    return caption[:2200]


def has_instagram_credentials(session_path: Path = DEFAULT_WEB_SESSION_PATH) -> bool:
    if os.environ.get("IG_WEB_SESSION_JSON", "").strip() or session_path.exists():
        return True
    return bool(os.environ.get("IG_USERNAME", "").strip() and os.environ.get("IG_PASSWORD", "").strip())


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
    reauth: bool = False,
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
    if reauth and session_path.exists() and not session_env:
        session_path.unlink()
    if session_env:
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

            current_url = page.url.lower()
            if any(flag in current_url for flag in ("suspended", "disabled", "challenge", "checkpoint")):
                raise RuntimeError(
                    f"Instagram requires verification or blocked the session ({page.url}). "
                    "Refresh IG_WEB_SESSION_JSON after verifying in a normal browser."
                )

            if not _is_ig_logged_in(page):
                username = os.environ.get("IG_USERNAME", "").strip()
                password = os.environ.get("IG_PASSWORD", "").strip()
                if username and password:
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
                elif not headless:
                    print(
                        "Please log in to your Instagram account in the opened browser window "
                        "(waiting up to 180s)...",
                        flush=True,
                    )
                    deadline = time.time() + 180
                else:
                    raise RuntimeError(
                        "Instagram session expired or missing. Update IG_WEB_SESSION_JSON "
                        "(or set IG_USERNAME and IG_PASSWORD)."
                    )

                while time.time() < deadline:
                    _dismiss_ig_popups(page)
                    if _is_ig_logged_in(page):
                        break
                    time.sleep(1.5)
                else:
                    raise RuntimeError(
                        "Instagram login did not complete in time. Update IG_WEB_SESSION_JSON if challenged."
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

        next_selectors = [
            "div[role='dialog'] div[role='button']:text-is('Next')",
            "div[role='dialog'] button:text-is('Next')",
            "div[role='button']:text-is('Next')",
            "button:text-is('Next')",
        ]
        if not _click_if_visible(page, next_selectors, timeout_ms=15000):
            raise RuntimeError("Could not advance past Instagram crop step ('Next').")
        time.sleep(2.5)

        _click_if_visible(page, next_selectors, timeout_ms=6000)
        time.sleep(2.0)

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
    episode_json: Path = ROOT / "godot_3d" / "assets" / "episode.json",
    session_path: Path = DEFAULT_WEB_SESSION_PATH,
    headless: bool | None = None,
) -> str:
    if not video_path.exists():
        raise FileNotFoundError(f"Video file not found: {video_path}")
    if not has_instagram_credentials(session_path):
        raise RuntimeError(
            "No Instagram credentials configured. Set IG_USERNAME and IG_PASSWORD (or IG_WEB_SESSION_JSON)."
        )

    final_caption = caption or build_reel_caption(title=title, episode_json=episode_json)
    return _upload_via_playwright(video_path, final_caption, session_path=session_path, headless=headless)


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
    parser.add_argument("--headless", action="store_true", help="Run Chromium headless")
    parser.add_argument("--login-only", action="store_true", help="Login and save ig_web_session.json only")
    parser.add_argument(
        "--reauth",
        action="store_true",
        help="Clear existing ig_web_session.json and log into a new Instagram account",
    )
    args = parser.parse_args()

    try:
        if args.login_only:
            with open_instagram_web_page(
                headless=True if args.headless else None,
                reauth=args.reauth,
            ):
                print(
                    f"Instagram Web login verified and saved to {DEFAULT_WEB_SESSION_PATH.name}! "
                    "Copy its contents into the IG_WEB_SESSION_JSON GitHub secret if using Actions."
                )
            return

        upload_reel(
            video_path=Path(args.video),
            caption=args.caption,
            title=args.title,
            headless=True if args.headless else None,
        )
    except Exception as exc:
        print(f"\nINSTAGRAM ERROR: {exc}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
