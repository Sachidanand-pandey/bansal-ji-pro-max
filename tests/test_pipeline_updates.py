import json
import os
import py_compile
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import render_3d_short
import upload_facebook
import upload_instagram
import upload_youtube
from scripts import cinematic_episodes, cover_generator, episode_3d_generator, ig_insights, natural_voice, shorts_algorithm, trending_seo, video_builder


class PipelineUpdatesTest(unittest.TestCase):
    def test_python_files_compile(self) -> None:
        py_files = [
            *ROOT.glob("*.py"),
            *(ROOT / "scripts").glob("*.py"),
        ]
        for path in py_files:
            py_compile.compile(str(path), doraise=True)

    def test_1080x1920_config_and_safe_zones(self) -> None:
        godot_cfg = (ROOT / "godot_3d" / "project.godot").read_text(encoding="utf-8")
        self.assertIn("window/size/viewport_width=1080", godot_cfg)
        self.assertIn("window/size/viewport_height=1920", godot_cfg)
        self.assertIn("window/size/window_width_override=1080", godot_cfg)
        self.assertIn("window/size/window_height_override=1920", godot_cfg)
        self.assertEqual((video_builder.W, video_builder.H), (1080, 1920))

        main_gd = (ROOT / "godot_3d" / "scripts" / "main.gd").read_text(encoding="utf-8")
        self.assertIn("top_box.offset_top = 260", main_gd)
        self.assertIn("sub_box.offset_bottom = -470", main_gd)
        self.assertIn("sub_box.offset_right = -144", main_gd)
        self.assertIn("func _split_subtitle_phrases", main_gd)
        self.assertIn("func _prepare_cover_shot", main_gd)
        self.assertIn("--cover-out=", main_gd)
        self.assertIn("screen_title", main_gd)
        self.assertNotIn("chunk_size := 4", main_gd)

    def test_instagram_caption_layout_and_removals(self) -> None:
        pkg = trending_seo.build_video_seo_package(
            title="1 tarikh ko salary ki jagah ye SMS aaya 😭",
            ep_title="1 TARIKH SALARY SMS KAAND 😭",
            slug="salary_day_sms_kaand",
            shots=[{"speaker": "malik", "text": "Bank server slow hai!"}],
            live_trends={"trending_hashtags_5h": [], "youtube_5h_raw": []},
        )
        cap = pkg["instagram_caption"]
        lines = cap.splitlines()
        self.assertGreaterEqual(len(lines), 5)
        self.assertIn("1 tarikh ko salary ki jagah ye SMS aaya", lines[0])
        self.assertIn("Comment karo", lines[1])
        self.assertNotIn("Comment mein", lines[1])
        self.assertEqual(lines[2], "Roz naya episode, follow karo 🔔")

        tags = re.findall(r"#\w+", cap)
        self.assertTrue(3 <= len(tags) <= 5, f"Expected 3-5 hashtags, got {tags}")
        low = cap.lower()
        for banned in ("cast:", "youtube.com", "full episodes on youtube", "#reelsindia", "#hindireels"):
            self.assertNotIn(banned, low)

    def test_stale_episode_json_caption_rebuilt_cleanly(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            ep_path = Path(td) / "episode.json"
            ep_path.write_text(
                json.dumps(
                    {
                        "title": "SALARY DAY KA NATAK 💸",
                        "screen_title": "1 tarikh ko salary ki jagah ye SMS aaya 😭",
                        "instagram_caption": (
                            "Old hook\nOld question\n\n"
                            "Full episodes on YouTube: https://youtube.com/@malikjipromax\n"
                            "Cast: Malik Ji\n#ReelsIndia #HindiReels"
                        ),
                    }
                ),
                encoding="utf-8",
            )
            rebuilt = upload_instagram.build_reel_caption(episode_json=ep_path)
            lines = rebuilt.splitlines()
            self.assertEqual(lines[2], "Roz naya episode, follow karo 🔔")
            self.assertNotIn("#ReelsIndia", rebuilt)
            self.assertNotIn("#HindiReels", rebuilt)
            self.assertNotIn("Cast:", rebuilt)
            self.assertNotIn("youtube.com", rebuilt.lower())

    def test_youtube_description_format(self) -> None:
        with patch.dict(os.environ, {"IG_PROFILE_URL": "https://www.instagram.com/bansaljipromax/"}):
            pkg = trending_seo.build_video_seo_package(
                title="Hike mila: 5% ya EXPOSURE? 💀",
                ep_title="HIKE: 5% YA EXPOSURE? 💀",
                slug="appraisal_5_percent_vs_exposure",
                shots=[
                    {"speaker": "narrator", "text": "Saal bhar overtime karne ke baad appraisal meeting shuru hua!"},
                    {"speaker": "malik", "text": "Bunty tujhe 5% nahi pure EXPOSURE milega!"},
                ],
                live_trends={"trending_hashtags_5h": [], "youtube_5h_raw": []},
            )
        desc = pkg["youtube_description"]
        self.assertIn("Instagram: https://www.instagram.com/bansaljipromax/", desc)
        tags = re.findall(r"#\w+", desc)
        self.assertTrue(3 <= len(tags) <= 5, f"Expected 3-5 YT hashtags, got {tags}")
        non_empty_story_lines = [
            ln for ln in desc.splitlines()
            if ln.strip() and not ln.startswith("Instagram:") and not ln.startswith("#")
        ]
        self.assertTrue(2 <= len(non_empty_story_lines) <= 3, f"Expected 2-3 description lines, got {non_empty_story_lines}")

    def test_no_legacy_comment_mein_ctas(self) -> None:
        for rule in trending_seo._SEO_TOPIC_RULES:
            self.assertNotIn("comment mein", rule["cta"].lower())
            self.assertIn("Comment karo", rule["cta"])
        for text, voice, _stamp in episode_3d_generator.REMIX_OUTROS:
            self.assertNotIn("comment mein", text.lower())
            self.assertIn("Comment karo", text)
            self.assertIn("कमेंट करो", voice)
        for ep in cinematic_episodes.ALL_CINEMATIC_EPISODES:
            last_shot = ep["shots"][-1]
            self.assertNotIn("comment mein", last_shot["text"].lower(), f"Failed in {ep['slug']}")
        pinned = shorts_algorithm.build_pinned_comment(
            {"shots": [{"speaker": "malik", "speaker_name": "MALIK JI"}, {"speaker": "bunty", "speaker_name": "BUNTY"}]}
        )
        self.assertNotIn("comment mein", pinned.lower())
        self.assertIn("Comment karo", pinned)

    def test_subtitle_phrases_never_drop_words_or_orphan(self) -> None:
        samples = [
            "1 tarikh ko salary ki jagah ye SMS aaya 😭",
            "Sir, maine AI se leave maangi... AI ne mera resignation khud hi type karke bhej diya!",
            "Saal bhar overtime karne ke baad aaj Bunty ka appraisal meeting shuru hua!",
        ]
        for s in samples:
            phrases = episode_3d_generator.split_subtitle_phrases(s)
            self.assertTrue(phrases)
            self.assertEqual(" ".join(phrases).split(), s.split())
            if len(s.split()) > 1:
                for p in phrases:
                    self.assertGreaterEqual(len(p.split()), 2, f"Orphan phrase in {s!r}: {phrases}")

    def test_previous_topics_preserved_and_new_taggable_topics_added(self) -> None:
        cinematic_slugs = {ep["slug"] for ep in cinematic_episodes.ALL_CINEMATIC_EPISODES}
        for old_slug in (
            "leave_excuse_types",
            "office_colleague_types",
            "appraisal_red_flags",
            "friday_6pm_bosses",
            "monday_5_stages",
            "wfh_mic_unmuted_kaand",
            "bhatija_ai_ka_chomu",
        ):
            self.assertIn(old_slug, cinematic_slugs)
        for new_slug in (
            "salary_day_sms_kaand",
            "appraisal_5_percent_vs_exposure",
            "monday_morning_901_trap",
            "wfh_pajama_blazer_kaand",
        ):
            self.assertIn(new_slug, cinematic_slugs)

        arc_slugs = {arc["slug"] for arc in episode_3d_generator.BRAINROT_ARCS}
        for old_arc in ("aura_appraisal", "ai_boss_glitch", "chai_subscription", "wfh_goa_caught"):
            self.assertIn(old_arc, arc_slugs)
        for new_arc in (
            "salary_1_tarikh_sms_arc",
            "appraisal_5_percent_arc",
            "monday_901_biometric_arc",
            "wfh_shorts_camera_arc",
        ):
            self.assertIn(new_arc, arc_slugs)

    def test_build_episode_outputs_curious_screen_title_and_cover_words(self) -> None:
        with patch("scripts.trending_seo.fetch_live_trending_hashtags", return_value={"trending_hashtags_5h": [], "youtube_5h_raw": []}):
            ep = episode_3d_generator.build_3d_episode(
                day_string="2026-12-15",
                episode_idx=len(cinematic_episodes.ALL_CINEMATIC_EPISODES) - 4,
                root=ROOT,
            )
        self.assertTrue(ep.get("screen_title"))
        words = ep.get("cover_text", "").split()
        self.assertTrue(2 <= len(words) <= 4, f"Cover words must be 2-4 words, got: {words}")
        self.assertTrue(all("subtitle_phrases" in s and s["subtitle_phrases"] for s in ep["shots"]))

    def test_cover_picks_character_closeup_not_wide_shot(self) -> None:
        ep = {
            "date": "2026-12-15",
            "slug": "salary_day_sms_kaand",
            "title": "1 TARIKH SALARY SMS KAAND 😭",
            "shots": [
                {"speaker": "narrator", "camera": "wide_office", "duration": 3.5},
                {"speaker": "bunty", "camera": "bunty_closeup", "duration": 3.0, "expr": {"bunty": "shocked"}},
                {"speaker": "malik", "camera": "malik_closeup", "duration": 3.0, "expr": {"malik": "smug"}},
            ],
        }
        pick = cover_generator.pick_closeup_cover_shot(ep)
        self.assertNotEqual(pick["speaker"], "narrator")
        self.assertNotIn("wide", pick["camera"])
        self.assertGreater(pick["thumb_offset_ms"], 3500)

        sample_mp4 = ROOT / "output" / "episode_3d_2026-12-09.mp4"
        if sample_mp4.exists() and cover_generator.find_ffmpeg_optional():
            with tempfile.TemporaryDirectory() as td:
                out_cov = Path(td) / "test_cover.jpg"
                cov = cover_generator.generate_reel_cover(sample_mp4, episode_json=ep, output_path=out_cov)
                self.assertTrue(cov["cover_path"].exists())
                with Image.open(cov["cover_path"]) as im:
                    self.assertEqual(im.size, (1080, 1920))

    def test_channel_branding_and_playlist_helpers(self) -> None:
        about = upload_youtube.build_channel_about_text(ig_url="https://www.instagram.com/malikjipromax/")
        self.assertIn("https://www.instagram.com/malikjipromax/", about)
        self.assertTrue((ROOT / "branding" / "channel_banner.png").exists())

        fake_yt = MagicMock()
        fake_yt._active_scopes = {"https://www.googleapis.com/auth/youtube.force-ssl"}
        fake_yt.channels().list().execute.return_value = {
            "items": [{"id": "UC123", "brandingSettings": {"channel": {}, "image": {}}}]
        }
        fake_yt.channelBanners().insert().execute.return_value = {"url": "https://yt3.ggpht.com/banner123"}
        fake_yt.channels().update().execute.return_value = {}

        with patch("upload_youtube.get_youtube_service", return_value=fake_yt):
            res = upload_youtube.setup_channel_branding(ig_url="https://www.instagram.com/malikjipromax/")
        self.assertEqual(res["channel_id"], "UC123")
        self.assertEqual(res["banner_url"], "https://yt3.ggpht.com/banner123")

    def test_ig_insights_report_and_share_weighting(self) -> None:
        fake_media = {
            "data": [
                {
                    "id": "m1",
                    "media_product_type": "REELS",
                    "caption": "1 tarikh ko salary ki jagah ye SMS aaya 😭\n1 tarikh ko: SALARY aayi ya SMS? Comment karo\nRoz naya episode, follow karo 🔔",
                    "timestamp": "2026-12-01T02:30:00+0000",
                    "permalink": "https://instagram.com/reel/m1",
                },
                {
                    "id": "m2",
                    "media_product_type": "REELS",
                    "caption": "WFH call pe camera on hua 😳\nWFH best ya OFFICE? Comment karo\nRoz naya episode, follow karo 🔔",
                    "timestamp": "2026-12-15T02:35:00+0000",
                    "permalink": "https://instagram.com/reel/m2",
                },
            ]
        }

        def fake_http(url: str, method: str = "GET", **kwargs):
            if "/media?" in url:
                return fake_media
            if "/m1/insights" in url:
                return {
                    "data": [
                        {"name": "views", "values": [{"value": 12000}]},
                        {"name": "shares", "values": [{"value": 850}]},
                        {"name": "saved", "values": [{"value": 400}]},
                        {"name": "ig_reels_avg_watch_time", "values": [{"value": 18500}]},
                    ]
                }
            if "/m2/insights" in url:
                return {
                    "data": [
                        {"name": "views", "values": [{"value": 6000}]},
                        {"name": "shares", "values": [{"value": 120}]},
                        {"name": "saved", "values": [{"value": 80}]},
                        {"name": "ig_reels_avg_watch_time", "values": [{"value": 14000}]},
                    ]
                }
            return {}

        with tempfile.TemporaryDirectory() as td, \
             patch("upload_instagram._graph_config", return_value=("https://graph.instagram.com/v26.0", "v26.0", "123", "tok")), \
             patch("upload_instagram._http_json", side_effect=fake_http):
            rep = ig_insights.generate_insights_report(
                limit=10,
                csv_path=Path(td) / "ig.csv",
                md_path=Path(td) / "ig.md",
                perf_path=Path(td) / "perf.json",
            )
            self.assertEqual(rep["reels_count"], 2)
            self.assertGreaterEqual(rep["span_days"], 14)
            self.assertEqual(rep["best_slot_ist"], "08:00 IST")
            self.assertEqual(rep["top_shared_topics"][0], "appraisal_salary")
            self.assertTrue((Path(td) / "ig.csv").exists())
            self.assertTrue((Path(td) / "ig.md").exists())

    def test_uniform_bundled_font_used_everywhere(self) -> None:
        bundled = ROOT / "godot_3d" / "assets" / "fonts" / "Poppins-Bold.ttf"
        self.assertTrue(bundled.exists(), f"Missing bundled font: {bundled}")
        self.assertGreater(bundled.stat().st_size, 50_000)

        cov_font = cover_generator._load_bold_font(64)
        vid_font = video_builder.font(36)
        self.assertEqual(Path(cov_font.path).resolve(), bundled.resolve())
        self.assertEqual(Path(vid_font.path).resolve(), bundled.resolve())

        main_gd = (ROOT / "godot_3d" / "scripts" / "main.gd").read_text(encoding="utf-8")
        self.assertIn("res://assets/fonts/Poppins-Bold.ttf", main_gd)
        self.assertIn("FontFile.new()", main_gd)

    def test_no_ai_ka_c_or_topic_repetition(self) -> None:
        for text, _voice, _stamp in episode_3d_generator.GOLI_BOSS_ABSENT_BANTER:
            self.assertNotIn("ai ka c", text.lower())
            self.assertNotIn("bhatija", text.lower())
        banter_texts = [b[0].lower() for b in episode_3d_generator.GOLI_BOSS_ABSENT_BANTER]
        self.assertGreaterEqual(len(set(banter_texts)), 7)
        self.assertTrue(any("gali chhoda" in t for t in banter_texts))
        self.assertTrue(any("b...c..." in t for t in banter_texts))
        self.assertGreaterEqual(len(episode_3d_generator.ROAST_SLANG_ROTATION), 6)

        recent = [
            "Subah 6 Baje Standup Call Ka Chakkar 😂 #mondayblues",
            "Malik ka bhatija khud ko AI ka chomu samajhta hai 😂",
            "MALIK KA BHATIJA AI KA C... 🤖😂",
        ]
        ep = cinematic_episodes.pick_cinematic_episode(
            day_string="2026-12-18",
            recent_titles=recent,
            run_salt=3,
        )
        ep_blob = f"{ep['slug']} {ep['title']} {ep['youtube_title']} " + " ".join(s.get("text", "") for s in ep["shots"])
        self.assertNotIn("ai ka c", ep_blob.lower())
        self.assertNotIn("bhatija", ep_blob.lower())
        self.assertNotEqual(
            trending_seo.classify_episode_topic(title=ep["title"], yt_title=ep["youtube_title"], slug=ep["slug"])["primary"]["id"],
            "monday_morning",
        )

        arc = episode_3d_generator._pick_non_repeating_arc("2026-12-18", recent_titles=recent, run_salt=3)
        self.assertFalse(episode_3d_generator._contains_overused_ai_trope(arc))

        fake_ai_payload = {
            "choices": [{
                "message": {
                    "content": json.dumps({
                        "title": "AI KA C... BHATIJA",
                        "screen_title": "Malik ka bhatija AI ka chomu nikla 😂",
                        "youtube_title": "Malik ka bhatija AI ka chomu #Shorts",
                        "cover_text": "AI KA CHOMU",
                        "bgm_mood": "chaos",
                        "location": "office",
                        "shots": [
                            {
                                "speaker": ("goli" if i % 2 == 0 else "bunty"),
                                "text": "Malik ka bhatija AI ka C... matlab AI ka chomu nikla yaar!",
                            }
                            for i in range(6)
                        ],
                    })
                }
            }]
        }
        with patch.dict(os.environ, {"GEMINI_API_KEY": "", "GROQ_API_KEY": "fake-key", "OPENAI_API_KEY": ""}, clear=False), \
             patch("scripts.episode_3d_generator._http_post_json", return_value=fake_ai_payload):
            rejected = episode_3d_generator._try_generate_ai_episode("2026-12-18", recent_titles=recent)
        self.assertIsNone(rejected)

    def test_rejects_broken_all_narrator_or_empty_ai_script(self) -> None:
        broken_payload = {
            "choices": [{
                "message": {
                    "content": json.dumps({
                        "title": "WFH BUFFET SCAM",
                        "youtube_title": "WFH Buffet Scam #Shorts",
                        "shots": [{"speaker": "narrator", "text": "..."} for _ in range(10)],
                    })
                }
            }]
        }
        with patch.dict(os.environ, {"GEMINI_API_KEY": "", "GROQ_API_KEY": "fake-key", "OPENAI_API_KEY": ""}, clear=False), \
             patch("scripts.episode_3d_generator._http_post_json", return_value=broken_payload):
            self.assertIsNone(episode_3d_generator._try_generate_ai_episode("2026-12-18", recent_titles=[]))

        # Speaker alias & dialogue key normalization
        shot = episode_3d_generator._resolve_shot({"speaker": "Malik Ji", "dialogue": "Sab log subah 6 baje call pe aao!"}, 1)
        self.assertEqual(shot["speaker"], "malik")
        self.assertIn("6 baje call", shot["text"])

    def test_silent_ai_tts_triggers_edge_tts_fallback(self) -> None:
        import asyncio
        import subprocess

        ff = shorts_algorithm._find_ffmpeg_optional()
        if not ff:
            return
        with tempfile.TemporaryDirectory() as td:
            silent_mp3 = Path(td) / "silent.mp3"
            subprocess.run(
                [ff, "-y", "-loglevel", "error", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=mono", "-t", "1.0", "-c:a", "libmp3lame", str(silent_mp3)],
                check=True,
            )
            self.assertFalse(natural_voice._is_valid_speech_audio(silent_mp3, "Bhai ye toh bahut galat hua boss ke saath!"))

            audible_mp3 = Path(td) / "audible.mp3"
            subprocess.run(
                [ff, "-y", "-loglevel", "error", "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000", "-t", "1.2", "-c:a", "libmp3lame", str(audible_mp3)],
                check=True,
            )
            self.assertTrue(natural_voice._is_valid_speech_audio(audible_mp3, "Bhai ye toh bahut galat hua boss!"))

            out_mp3 = Path(td) / "out.mp3"

            def fake_silent_gemini(_text, _sp, p, _hint=""):
                p.write_bytes(silent_mp3.read_bytes())
                return "GeminiTTS:Achird"

            class FakeCommunicate:
                def __init__(self, text, voice, rate="+0%", pitch="+0Hz"):
                    self.text = text
                    self.voice = voice

                async def save(self, path: str) -> None:
                    Path(path).write_bytes(audible_mp3.read_bytes())

            with patch.dict(os.environ, {"GEMINI_API_KEY": "fake-gem", "SARVAM_API_KEY": "", "OPENAI_API_KEY": "", "ELEVENLABS_API_KEY": ""}, clear=False), \
                 patch("scripts.natural_voice._try_gemini_tts", side_effect=fake_silent_gemini), \
                 patch("scripts.natural_voice.edge_tts.Communicate", FakeCommunicate):
                used = asyncio.run(
                    natural_voice.synthesize_natural_voice(
                        voice_text="भाई ये तो बहुत ग़लत हुआ!",
                        edge_voice="hi-IN-MadhurNeural",
                        rate="+4%",
                        pitch="+0Hz",
                        out_path=out_mp3,
                        speaker_id="bunty",
                        hinglish_text="Bhai ye toh bahut galat hua!",
                    )
                )
            self.assertIn("hi-IN-MadhurNeural", used)
            self.assertTrue(out_mp3.exists())
            self.assertEqual(natural_voice._prepare_natural_tts_text("..."), "")

    def test_indian_corporate_hinglish_voice_steering(self) -> None:
        mixed = natural_voice.format_indian_corporate_hinglish_voice(
            "एचआर ने क्यू फ़ोर अप्रेज़ल में डब्ल्यूएफ़एच और सिंक-अप बंद कर दिया!"
        )
        self.assertIn("HR", mixed)
        self.assertIn("Q4", mixed)
        self.assertIn("appraisal", mixed)
        self.assertIn("WFH", mixed)
        self.assertIn("sync-up", mixed)
        self.assertIn("बंद कर दिया", mixed)

        payload = natural_voice._build_gemini_tts_payload(
            mixed,
            "Puck",
            "tiered Indian IT developer",
            use_speech_metadata=False,
            use_system_instruction=True,
        )
        sys_txt = payload["systemInstruction"]["parts"][0]["text"]
        self.assertIn("Indian Hinglish", sys_txt)
        self.assertIn("never American or British", sys_txt)
        self.assertEqual(payload["contents"][0]["parts"][0]["text"], mixed)

    def test_facebook_reel_upload_and_token_exchange(self) -> None:
        with patch.dict(os.environ, {"FB_PAGE_ACCESS_TOKEN": "", "FB_PAGE_ID": ""}, clear=False):
            self.assertFalse(upload_facebook.has_facebook_credentials())
            self.assertIsNone(upload_facebook.upload_facebook_reel_if_configured(ROOT / "nonexistent.mp4"))

        calls: list[tuple[str, str, dict | None, bool]] = []

        def fake_fb_http(url: str, method: str = "GET", form_data=None, raw_bytes=None, headers=None, timeout=120):
            calls.append((method, url.split("?")[0], form_data, raw_bytes is not None))
            if "oauth/access_token" in url:
                return {"access_token": "long_user_tok"}
            if "/me/accounts" in url:
                return {
                    "data": [
                        {"id": "61597548788568", "name": "Malik Ji Pro Max", "access_token": "perm_page_tok_123"}
                    ]
                }
            if method == "GET" and url.split("?")[0].endswith("/61597548788568"):
                return {"id": "61597548788568", "name": "Malik Ji Pro Max"}
            if url.endswith("/video_reels") and form_data and form_data.get("upload_phase") == "start":
                return {
                    "video_id": "fb_vid_999",
                    "upload_url": "https://rupload.facebook.com/video-upload/v26.0/fb_vid_999",
                }
            if "rupload.facebook.com" in url:
                return {"success": True}
            if url.endswith("/video_reels") and form_data and form_data.get("upload_phase") == "finish":
                return {"success": True}
            if "fb_vid_999" in url:
                return {"status": {"video_status": "ready"}}
            return {}

        with patch("upload_facebook._fb_http_json", side_effect=fake_fb_http):
            tok_info = upload_facebook.exchange_for_permanent_page_token(
                app_id="12345",
                app_secret="sec",
                short_user_token="short_tok",
                page_id="61597548788568",
            )
            self.assertEqual(tok_info["page_id"], "61597548788568")
            self.assertEqual(tok_info["page_access_token"], "perm_page_tok_123")

            with tempfile.TemporaryDirectory() as td:
                fake_mp4 = Path(td) / "short.mp4"
                fake_mp4.write_bytes(b"ftypmp42" + b"\x00" * 1024)
                ep_json = Path(td) / "ep.json"
                ep_json.write_text(
                    json.dumps(
                        {
                            "title": "SALARY SMS KAAND 😭",
                            "screen_title": "1 tarikh ko salary ki jagah ye SMS aaya 😭",
                            "shots": [{"speaker": "malik", "text": "Bank server down hai!"}],
                        }
                    ),
                    encoding="utf-8",
                )
                with patch.dict(
                    os.environ,
                    {"FB_PAGE_ID": "61597548788568", "FB_PAGE_ACCESS_TOKEN": "perm_page_tok_123"},
                    clear=False,
                ), patch("upload_facebook._ensure_1080x1920_mp4", return_value=fake_mp4), patch(
                    "scripts.episode_3d_generator.record_upload_history"
                ):
                    vid_id = upload_facebook.upload_facebook_reel(fake_mp4, episode_json=ep_json)
                self.assertEqual(vid_id, "fb_vid_999")

        finish_calls = [c for c in calls if c[2] and c[2].get("upload_phase") == "finish"]
        self.assertEqual(len(finish_calls), 1)
        self.assertEqual(finish_calls[0][2]["video_state"], "PUBLISHED")
        self.assertIn("Roz naya episode, follow karo", finish_calls[0][2]["description"])

        wf_yml = (ROOT / ".github" / "workflows" / "daily_short.yml").read_text(encoding="utf-8")
        self.assertIn("FB_PAGE_ID", wf_yml)
        self.assertIn("FB_PAGE_ACCESS_TOKEN", wf_yml)
        self.assertIn("--skip-facebook", wf_yml)


if __name__ == "__main__":
    unittest.main()
