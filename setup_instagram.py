import argparse
import sys
import time
from pathlib import Path

from upload_instagram import _click_if_visible, open_instagram_web_page

ROOT = Path(__file__).resolve().parent

IG_FULL_NAME = "Malik Ji Pro Max"
IG_BIO = (
    "🏢 Malik Ji Pro Max Pvt. Ltd.\n"
    "Daily 3D Hindi Office Comedy Reels 😂\n"
    "Malik Ji • Mona PA • Chintu • Tanvi • Chacha Ji"
)
IG_EXTERNAL_URL = "https://youtube.com/@malikjipromax"


def update_instagram_profile(
    logo_path: Path = ROOT / "branding" / "channel_logo.png",
    update_picture: bool = True,
    headless: bool | None = None,
) -> None:
    with open_instagram_web_page(headless=headless) as (page, _ctx):
        print("Opening Instagram Edit Profile...", flush=True)
        page.goto("https://www.instagram.com/accounts/edit/", wait_until="domcontentloaded", timeout=60000)
        time.sleep(3)

        if update_picture and logo_path.exists():
            try:
                file_input = page.locator("input[type='file']").first
                if file_input.count() > 0:
                    print(f"Uploading profile picture: {logo_path.name}...", flush=True)
                    file_input.set_input_files(str(logo_path.resolve()))
                    time.sleep(3)
                else:
                    with page.expect_file_chooser(timeout=6000) as fc_info:
                        _click_if_visible(
                            page,
                            [
                                "button:has-text('Change photo')",
                                "div[role='button']:has-text('Change photo')",
                            ],
                            timeout_ms=4000,
                        )
                    fc_info.value.set_files(str(logo_path.resolve()))
                    time.sleep(3)
                _click_if_visible(page, ["button:has-text('Upload Photo')"], timeout_ms=2000)
                print("  Profile picture updated!")
            except Exception as pic_exc:
                print(f"  Could not update profile picture automatically ({pic_exc}); continuing with bio.")

        bio_box = page.locator("textarea#pepBio, textarea[name='biography'], textarea").first
        if bio_box.is_visible(timeout=8000):
            bio_box.click()
            bio_box.fill(IG_BIO)
            print("  Filled Instagram bio.")

        web_box = page.locator("input#pepWebsite, input[name='external_url']").first
        try:
            if web_box.is_visible(timeout=1500) and web_box.is_enabled(timeout=1500):
                web_box.fill(IG_EXTERNAL_URL)
                print("  Filled website link.")
        except Exception:
            pass

        if _click_if_visible(
            page,
            [
                "div[role='button']:has-text('Submit')",
                "button:has-text('Submit')",
                "button[type='submit']",
            ],
            timeout_ms=6000,
        ):
            time.sleep(3)
            print("Instagram profile saved!")
        else:
            print("Profile changes filled; click Submit if not auto-saved.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Update @malikjipromax Instagram profile picture and bio via Web")
    parser.add_argument("--no-picture", action="store_true", help="Skip updating profile picture")
    parser.add_argument("--headless", action="store_true", help="Run Chromium headless")
    parser.add_argument(
        "--logo",
        default=str(ROOT / "branding" / "channel_logo.png"),
        help="Path to square logo image",
    )
    args = parser.parse_args()

    try:
        update_instagram_profile(
            logo_path=Path(args.logo),
            update_picture=not args.no_picture,
            headless=True if args.headless else None,
        )
    except Exception as exc:
        print(f"\nINSTAGRAM SETUP ERROR: {exc}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
