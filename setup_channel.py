import argparse
import sys
from pathlib import Path

import google_auth_httplib2
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload, build_http

from upload_youtube import _find_chrome_browser

ROOT = Path(__file__).resolve().parent
MANAGE_SCOPES = ["https://www.googleapis.com/auth/youtube"]

CHANNEL_DESCRIPTION = """Welcome to Malik Ji Pro Max! 🏢🔥

Yahan har roz subah 8 baje milta hai Indian office ka sabse funny 3D comedy aur brainrot drama!

👥 Meet the Office Cast:
• Malik Ji — Cheapskate Sigma Boss ("Budget sirf ₹500 hai!")
• Mona (PA) — Boss ki Personal Secretary (har rule aur gossip note karti hain 📋)
• Chintu — Bechara Gen-Z employee (late aane aur excuses ka king 😅)
• Tanvi — Savage aur smart colleague (ek line mein sabki band bajati hain)
• Chacha Ji — Chai-Samosa loving senior uncle (asli boss vibes 🥟☕)

🎯 Subscribe karo aur bell icon dabao — roz naya Hindi 3D Comedy Short!
#MalikJiProMax #HindiShorts #OfficeComedy #3DAnimation #CorporateMemes #DesiComedy #Shorts"""

CHANNEL_KEYWORDS = (
    '"Malik Ji Pro Max" "Malik Ji" "Mona PA" "Chintu" "Tanvi" "Chacha Ji" '
    '"Hindi Office Comedy" "Hindi 3D Shorts" "Corporate Memes" "Desi Comedy" '
    '"Office Memes" "Hindi Brainrot" "Funny Shorts" "Indian Startup Comedy"'
)

DEFAULT_VIDEO_TAGS = [
    "Malik Ji Pro Max",
    "Malik Ji",
    "Mona PA",
    "Chintu",
    "Chacha Ji",
    "Hindi Office Comedy",
    "Indian Corporate Memes",
    "Hindi 3D Animation",
    "Hindi Brainrot",
    "Desi Office Jokes",
    "Hindi Shorts",
    "Funny Shorts",
    "Shorts",
]


def get_manage_service(
    client_secret_path: Path = ROOT / "client_secret.json",
    token_path: Path = ROOT / "token_channel.json",
    reauth: bool = False,
):
    if not client_secret_path.exists():
        raise FileNotFoundError(f"Missing {client_secret_path}")
    if reauth and token_path.exists():
        token_path.unlink()

    creds = None
    if token_path.exists():
        creds = Credentials.from_authorized_user_file(str(token_path), MANAGE_SCOPES)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file(str(client_secret_path), MANAGE_SCOPES)
            browser_name = _find_chrome_browser()
            creds = flow.run_local_server(
                port=0,
                browser=browser_name,
                prompt="select_account consent",
            )
        token_path.write_text(creds.to_json(), encoding="utf-8")

    http_client = build_http()
    http_client.timeout = 180
    return build("youtube", "v3", http=google_auth_httplib2.AuthorizedHttp(creds, http=http_client))


def update_channel_branding(youtube, banner_path: Path, update_videos: bool = True) -> None:
    ch_resp = youtube.channels().list(part="id,snippet,brandingSettings,contentDetails", mine=True).execute()
    items = ch_resp.get("items", [])
    if not items:
        raise RuntimeError("No YouTube channel found for the authenticated Google account.")

    channel = items[0]
    channel_id = channel["id"]
    ch_title = channel["snippet"].get("title", "Malik Ji Pro Max")
    print(f"Updating channel: {ch_title} ({channel_id})")

    banner_url = None
    if banner_path.exists():
        print(f"Uploading channel banner: {banner_path.name}...")
        media = MediaFileUpload(str(banner_path), mimetype="image/png")
        banner_resp = youtube.channelBanners().insert(media_body=media).execute()
        banner_url = banner_resp.get("url")
        print(f"  Banner uploaded -> {banner_url}")
    else:
        print(f"  Banner file not found at {banner_path}; skipping banner upload.")

    branding = channel.get("brandingSettings", {})
    ch_brand = branding.get("channel", {})
    ch_brand["description"] = CHANNEL_DESCRIPTION
    ch_brand["keywords"] = CHANNEL_KEYWORDS
    ch_brand["country"] = "IN"
    ch_brand["defaultLanguage"] = "hi"
    branding["channel"] = ch_brand

    if banner_url:
        img_brand = branding.get("image", {})
        img_brand["bannerExternalUrl"] = banner_url
        branding["image"] = img_brand

    youtube.channels().update(
        part="brandingSettings",
        body={
            "id": channel_id,
            "brandingSettings": branding,
        },
    ).execute()
    print("Channel description, keywords, country (IN), language (hi), and banner updated!")

    if update_videos:
        uploads_id = channel["contentDetails"]["relatedPlaylists"]["uploads"]
        pl = youtube.playlistItems().list(part="snippet", playlistId=uploads_id, maxResults=25).execute()
        video_ids = [it["snippet"]["resourceId"]["videoId"] for it in pl.get("items", [])]
        if video_ids:
            v_resp = youtube.videos().list(part="id,snippet", id=",".join(video_ids)).execute()
            for v in v_resp.get("items", []):
                vid = v["id"]
                snip = v["snippet"]
                old_title = snip.get("title", "")
                new_title = old_title.replace("Bansal Ji", "Malik Ji").replace("bansal ji", "Malik Ji")
                snip["title"] = new_title[:100]
                snip["description"] = (
                    f"{snip['title']}\n\n"
                    "🏢 Malik Ji Pro Max Pvt. Ltd. mein har roz naya office drama!\n"
                    "Cast: Malik Ji (Boss) | Mona (PA) | Chintu | Tanvi | Chacha Ji\n"
                    "🔔 Roz subah 8 baje naya 3D Hindi Comedy Short — Subscribe zaroor karein!\n\n"
                    "#MalikJiProMax #OfficeComedy #HindiShorts #CorporateMemes #DesiComedy #3DAnimation #Shorts"
                )
                snip["tags"] = DEFAULT_VIDEO_TAGS
                snip["categoryId"] = "23"
                snip["defaultLanguage"] = "hi"
                snip["defaultAudioLanguage"] = "hi"
                youtube.videos().update(part="snippet", body={"id": vid, "snippet": snip}).execute()
                print(f"  Updated video {vid}: {snip['title']}")

    print("\nNote: YouTube Data API v3 does not allow uploading the circular channel profile picture.")
    print(f"Upload your logo in YouTube Studio -> Customization -> Basic info / Picture:\n  {ROOT / 'branding' / 'channel_logo.png'}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Update Malik Ji Pro Max YouTube channel branding & metadata")
    parser.add_argument("--reauth", action="store_true", help="Re-authenticate YouTube management scope")
    parser.add_argument("--no-videos", action="store_true", help="Skip updating existing uploaded videos")
    parser.add_argument(
        "--banner",
        default=str(ROOT / "branding" / "channel_banner.png"),
        help="Path to 2560x1440 banner image",
    )
    args = parser.parse_args()

    try:
        yt = get_manage_service(reauth=args.reauth)
        update_channel_branding(yt, Path(args.banner), update_videos=not args.no_videos)
    except Exception as exc:
        print(f"\nERROR: {exc}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
