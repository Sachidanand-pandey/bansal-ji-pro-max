import argparse
import sys
from pathlib import Path

from upload_instagram import _get_instagrapi_client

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
    session_id: str | None = None,
) -> None:
    cl = _get_instagrapi_client(session_id=session_id)

    if update_picture and logo_path.exists():
        print(f"Uploading profile picture: {logo_path.name}...", flush=True)
        cl.account_change_picture(logo_path)
        print("  Profile picture updated!")
    elif update_picture:
        print(f"  Logo not found at {logo_path}; skipping profile picture.")

    print("Updating full name, bio, and YouTube link...", flush=True)
    cl.account_edit(
        full_name=IG_FULL_NAME,
        biography=IG_BIO,
        external_url=IG_EXTERNAL_URL,
    )
    print("Instagram profile updated successfully!")


def main() -> None:
    parser = argparse.ArgumentParser(description="Update @malikjipromax Instagram profile picture, bio, and YouTube link")
    parser.add_argument("--no-picture", action="store_true", help="Skip updating profile picture")
    parser.add_argument("--session-id", default=None, help="Instagram sessionid cookie from browser")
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
            session_id=args.session_id,
        )
    except Exception as exc:
        print(f"\nINSTAGRAM SETUP ERROR: {exc}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
