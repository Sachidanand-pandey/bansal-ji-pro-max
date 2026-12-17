import asyncio
import hashlib
import json
import math
import os
import random
import re
import urllib.error
import urllib.parse
import urllib.request
from datetime import date
from pathlib import Path

import edge_tts

from scripts.cinematic_episodes import (
    CINEMATIC_CAMERA_PRESETS,
    char_focus_preset as _cinematic_char_focus_preset,
    pick_cinematic_episode,
)
from scripts.sfx_generator import extract_mouth_envelope, generate_shot_sfx
from scripts.shorts_algorithm import (
    _find_ffmpeg_optional,
    format_algorithm_report,
    optimize_episode_for_algorithm,
    score_episode_for_algorithm,
    trim_audio_dead_air,
)

SPEAKER_STYLE = {
    "narrator": {
        "name": "NARRATOR",
        "color": [0.97, 0.97, 0.98],
        "voice": "hi-IN-MadhurNeural",
        "rate": "+5%",
        "pitch": "+0Hz",
    },
    "malik": {
        "name": "MALIK JI",
        "color": [0.96, 0.78, 0.34],
        "voice": "hi-IN-MadhurNeural",
        "rate": "+3%",
        "pitch": "-2Hz",
    },
    "bunty": {
        "name": "BUNTY",
        "color": [0.58, 0.92, 0.72],
        "voice": "hi-IN-MadhurNeural",
        "rate": "+6%",
        "pitch": "+3Hz",
    },
    "shruti": {
        "name": "SHRUTI",
        "color": [0.76, 0.68, 0.98],
        "voice": "hi-IN-SwaraNeural",
        "rate": "+4%",
        "pitch": "+0Hz",
    },
    "chacha": {
        "name": "CHACHA JI",
        "color": [0.88, 0.68, 0.44],
        "voice": "hi-IN-MadhurNeural",
        "rate": "+1%",
        "pitch": "-3Hz",
    },
    "kajal": {
        "name": "KAJAL (PA)",
        "color": [0.96, 0.56, 0.74],
        "voice": "hi-IN-SwaraNeural",
        "rate": "+5%",
        "pitch": "+2Hz",
    },
    "monty": {
        "name": "MONTY (HR)",
        "color": [0.22, 0.80, 0.72],
        "voice": "hi-IN-MadhurNeural",
        "rate": "+2%",
        "pitch": "-1Hz",
    },
    "goli": {
        "name": "GOLI",
        "color": [1.0, 0.62, 0.24],
        "voice": "hi-IN-MadhurNeural",
        "rate": "+7%",
        "pitch": "+4Hz",
    },
}

def _char_focus_preset(
    pos: tuple[float, float, float],
    yaw_deg: float,
    height_scale: float,
    dist_from: float = 1.88,
    dist_to: float = 1.72,
    walk_from: tuple[float, float, float] | None = None,
    seated: bool = False,
    angle_offset_deg: float = 18.0,
) -> dict:
    return _cinematic_char_focus_preset(
        pos=pos,
        yaw_deg=yaw_deg,
        height_scale=height_scale,
        dist_from=dist_from,
        dist_to=dist_to,
        walk_from=walk_from,
        seated=seated,
        angle_offset_deg=angle_offset_deg,
    )


CORE_OFFICE_LAYOUT = {
    "malik": {"pos": (-0.35, 0.0, -4.02), "yaw": 4.0, "height_scale": 1.03, "seated": True},
    "bunty": {"pos": (-1.90, 0.0, 0.45), "yaw": 35.0, "height_scale": 0.97, "seated": True},
    "goli": {"pos": (-3.75, 0.0, 0.55), "yaw": 22.0, "height_scale": 0.98, "seated": True},
    "shruti": {"pos": (1.90, 0.0, 0.45), "yaw": -35.0, "height_scale": 0.96, "seated": True},
    "chacha": {"pos": (1.90, 0.0, -1.55), "yaw": -32.0, "height_scale": 0.99, "seated": True},
    "kajal": {"pos": (1.55, 0.0, -3.25), "yaw": -22.0, "height_scale": 0.96, "seated": True},
    "monty": {"pos": (-1.90, 0.0, -1.55), "yaw": 32.0, "height_scale": 1.00, "seated": True},
}

CORE_MEETING_LAYOUT = {
    "malik": {"pos": (0.0, 0.0, -2.25), "yaw": 0.0, "height_scale": 1.03, "seated": True},
    "kajal": {"pos": (1.35, 0.0, -1.40), "yaw": -55.0, "height_scale": 0.96, "seated": True},
    "bunty": {"pos": (-1.35, 0.0, 0.70), "yaw": 65.0, "height_scale": 0.97, "seated": True},
    "goli": {"pos": (-1.35, 0.0, -1.40), "yaw": 55.0, "height_scale": 0.98, "seated": True},
    "shruti": {"pos": (1.35, 0.0, 0.70), "yaw": -65.0, "height_scale": 0.95, "seated": True},
    "chacha": {"pos": (-1.35, 0.0, -0.35), "yaw": 70.0, "height_scale": 0.99, "seated": True},
    "monty": {"pos": (1.35, 0.0, -0.35), "yaw": -70.0, "height_scale": 1.00, "seated": True},
}

EXTRA_OFFICE_SPOTS: list[tuple[tuple[float, float, float], float]] = [
    ((3.75, 0.0, 0.55), -22.0),
    ((-3.75, 0.0, -1.45), 22.0),
    ((3.75, 0.0, -1.45), -22.0),
]

EXTRA_MEETING_SPOTS: list[tuple[tuple[float, float, float], float, bool]] = [
    ((-2.25, 0.0, -2.35), 26.0, False),
    ((2.25, 0.0, -2.35), -26.0, False),
    ((0.0, 0.0, 1.85), 180.0, False),
    ((-2.55, 0.0, 0.25), 55.0, False),
]


CAMERA_PRESETS = CINEMATIC_CAMERA_PRESETS

VALID_EXPRS = {"normal", "angry", "tired", "shocked", "smug"}
VALID_ACTIONS = {"", "panic", "hype", "big_head", "sigma_lean", "float"}
VALID_POSES = {
    "", "explain", "talk_hands", "plead", "shrug", "point", "scold",
    "raise_hand", "wave", "angry_fist", "desk_slam", "hold_register",
    "hold_phone", "typing", "facepalm", "head_shake", "crossed_arms",
    "sigma_lean", "hype", "panic",
}
VALID_VFX = {"", "raincloud", "sweatdrop", "anger_vein"}
VALID_SFX = {"", "boom", "whoosh", "pop", "notif", "thunder", "sad", "glitch", "ding", "chaos", "laugh"}

# Style reference shown to the optional AI writer so daily scripts match the vibe.
REFERENCE_EXAMPLE = {
    "title": "AURA POINTS APPRAISAL 💀",
    "youtube_title": "Jab Malik Ji ne salary Aura Points mein di 💀 #MalikJiProMax #Brainrot #Shorts",
    "shots": [
        {
            "speaker": "narrator",
            "camera": "chaos_pan",
            "text": "POV: Malik Ji ne subah subah LinkedIn dekh ke dimaag kharab kar liya!",
            "voice_text": "पीओवी: मालिक जी ने सुबह सुबह लिंक्डइन देखकर दिमाग़ ख़राब कर लिया!",
            "stamp": "CORPORATE HUSTLE 💀",
            "sfx": "boom",
            "flash": True,
        },
        {
            "speaker": "malik",
            "camera": "malik_closeup",
            "text": "Is mahine salary nahi... sirf Aura Points milenge! Bunty, tera aura minus nine thousand hai!",
            "voice_text": "इस महीने सैलरी नहीं... सिर्फ़ ऑरा पॉइंट्स मिलेंगे! बंटी, तेरा ऑरा माइनस नौ हज़ार है!",
            "stamp": "AURA -9000",
            "sfx": "boom",
            "expr": {"malik": "smug"},
            "actions": {"malik": "sigma_lean"},
        },
    ],
}

# Modular Brainrot Story Arcs: each arc has a unique setup, escalation & twist,
# then gets remixed with daily hooks, time-skip cards, Bunty excuses, Shruti roasts,
# Chacha Ji unhinged twists, stamps, and cliffhangers for fresh daily episodes.
BRAINROT_ARCS = [
    {
        "slug": "aura_appraisal",
        "title": "AURA POINTS APPRAISAL 💀",
        "youtube_title": "Jab Malik Ji ne salary Aura Points mein di 💀 | Malik Ji Pro Max #Shorts",
        "hook": (
            "POV: Malik Ji ne subah LinkedIn dekh ke office ka system hi hila diya!",
            "पीओवी: मालिक जी ने सुबह लिंक्डइन देखकर ऑफ़िस का सिस्टम ही हिला दिया!",
        ),
        "malik_rule": (
            "Aaj se salary rupaye mein nahi, Aura Points mein milegi! Bunty, tera aura minus 9999 hai!",
            "आज से सैलरी रुपये में नहीं, ऑरा पॉइंट्स में मिलेगी! बंटी, तेरा ऑरा माइनस नौ हज़ार नौ सौ निन्यानवे है!",
            "AURA -9999 💀",
        ),
        "bunty_reply": (
            "Sir, landlord ko Aura Points bheje the... usne mera tiffin aur Wi-Fi dono block kar diya!",
            "सर, लैंडलॉर्ड को ऑरा पॉइंट्स भेजे थे... उसने मेरा टिफ़िन और वाई-फ़ाई दोनों ब्लॉक कर दिया!",
        ),
        "shruti_burn": (
            "Bro thinks he is Sigma CEO... par office ke router ka bill bhi Chacha Ji ke recharge pe hai!",
            "ब्रो खुद को सिग्मा सीईओ समझता है... पर ऑफ़िस के राउटर का बिल भी चाचा जी के रिचार्ज पर है!",
            "ZERO RIZZ 📉",
        ),
        "malik_double": (
            "Chup! Hustle mode on hai! Agar fan fast chala toh bijli bill bhi tumhare aura se katega!",
            "चुप! हसल मोड ऑन है! अगर पंखा तेज़ चला तो बिजली बिल भी तुम्हारे ऑरा से कटेगा!",
            "COOKED 🔥",
        ),
        "chacha_twist": (
            "Main toh abhi office ka AC OLX pe bech ke aura farm kar raha hoon beta!",
            "मैं तो अभी ऑफ़िस का एसी ओएलएक्स पर बेचकर ऑरा फ़ार्म कर रहा हूँ बेटा!",
            "CHACHA SIGMA 🗿",
        ),
    },
    {
        "slug": "ai_boss_glitch",
        "title": "CHATGPT BANA BOSS 🤖",
        "youtube_title": "Malik Ji ne AI ko boss bana diya aur khud so gaye 🤖 | Malik Ji Pro Max #Shorts",
        "hook": (
            "Emergency! Malik Ji ne khud ko replace karke ek sasta AI boss install kar diya!",
            "इमरजेंसी! मालिक जी ने ख़ुद को रिप्लेस करके एक सस्ता एआई बॉस इंस्टॉल कर दिया!",
        ),
        "malik_rule": (
            "Main ab AI CEO hoon! No coffee, no sleep, sirf prompt daalo aur double kaam nikaalo!",
            "मैं अब एआई सीईओ हूँ! नो कॉफ़ी, नो स्लीप, सिर्फ़ प्रॉम्प्ट डालो और डबल काम निकालो!",
            "SYSTEM HANG 🤯",
        ),
        "bunty_reply": (
            "Sir, maine AI se leave maangi... AI ne mera resignation khud hi type karke bhej diya!",
            "सर, मैंने एआई से लीव माँगी... एआई ने मेरा रेज़िग्नेशन ख़ुद ही टाइप करके भेज दिया!",
        ),
        "shruti_burn": (
            "AI ne office ka code dekh ke server ko khud hi formatting pe laga diya hai, GG!",
            "एआई ने ऑफ़िस का कोड देखकर सर्वर को ख़ुद ही फ़ॉर्मेटिंग पर लगा दिया है, जीजी!",
            "404 BRAIN NOT FOUND",
        ),
        "malik_double": (
            "Error 404 nahi chalega! Bunty, tu AI ka backup ban ke keyboard pe haath chala!",
            "एरर चार सौ चार नहीं चलेगा! बंटी, तू एआई का बैकअप बनकर कीबोर्ड पर हाथ चला!",
            "OVERCONFIDENT BOSS",
        ),
        "chacha_twist": (
            "Maine toh ChatGPT se samosa talne ki recipe poochh ke printer mein tel daal diya!",
            "मैंने तो चैटजीपीटी से समोसा तलने की रेसिपी पूछकर प्रिंटर में तेल डाल दिया!",
            "PRINTER COOKED 💀",
        ),
    },
    {
        "slug": "chai_subscription",
        "title": "CHAI PRO MAX SUBSCRIPTION ☕",
        "youtube_title": "Office ki chai pe bhi 18% GST aur subscription laga diya 💀 | Malik Ji Pro Max #Shorts",
        "hook": (
            "Breaking News: Malik Ji ne office ki free chai pe subscription model launch kar diya!",
            "ब्रेकिंग न्यूज़: मालिक जी ने ऑफ़िस की फ़्री चाय पर सब्सक्रिप्शन मॉडल लॉन्च कर दिया!",
        ),
        "malik_rule": (
            "Basic plan mein sirf garam paani milega! Adrak aur cheeni ke liye Chai Pro Max kharido!",
            "बेसिक प्लान में सिर्फ़ गरम पानी मिलेगा! अदरक और चीनी के लिए चाय प्रो मैक्स खरीदो!",
            "CHAI TAX 18%",
        ),
        "bunty_reply": (
            "Sir, maine free trial liya tha... teesri chuski pe 30 second ka unskippable ad chal gaya!",
            "सर, मैंने फ़्री ट्रायल लिया था... तीसरी चुस्की पर तीस सेकंड का अनस्किपेबल ऐड चल गया!",
        ),
        "shruti_burn": (
            "Cup mein chai kam aur capitalist brainrot zyada bhar diya hai aapne!",
            "कप में चाय कम और कैपिटलिस्ट ब्रेनरॉट ज़्यादा भर दिया है आपने!",
            "SCAM ALERT 🚨",
        ),
        "malik_double": (
            "Yeh startup mindset hai! Saans lene ka bhi premium tier kal launch hoga!",
            "यह स्टार्टअप माइंडसेट है! साँस लेने का भी प्रीमियम टियर कल लॉन्च होगा!",
            "UNICORN SOON 🦄",
        ),
        "chacha_twist": (
            "Maine toh biscuit ko EMI pe convert kar diya... har mahine ek tukda khata hoon!",
            "मैंने तो बिस्कुट को ईएमआई पर कन्वर्ट कर दिया... हर महीने एक टुकड़ा खाता हूँ!",
            "CHACHA GENIUS 🧠",
        ),
    },
    {
        "slug": "fake_accent_client_call",
        "title": "US CLIENT KI FAKE CALL 📞",
        "youtube_title": "Jab client Zoom call pe Malik Ji ka scam pakad le 😂 | Malik Ji Pro Max #Shorts",
        "hook": (
            "Alert! US client ke saamne Malik Ji ka fake accent glitch hone wala hai!",
            "अलर्ट! यूएस क्लाइंट के सामने मालिक जी का फ़ेक एक्सेंट ग्लिच होने वाला है!",
        ),
        "malik_rule": (
            "Hello sir! Hamari 500 engineers ki team Silicon Valley mein coding kar rahi hai... Bunty, mask pehen ke baith!",
            "हेलो सर! हमारी पाँच सौ इंजीनियर्स की टीम सिलिकॉन वैली में कोडिंग कर रही है... बंटी, मास्क पहनकर बैठ!",
            "FAKE ACCENT ON",
        ),
        "bunty_reply": (
            "Sir, galti se meri screen share ho gayi... client ne mera Ludo King leaderboard dekh liya!",
            "सर, ग़लती से मेरी स्क्रीन शेयर हो गई... क्लाइंट ने मेरा लूडो किंग लीडरबोर्ड देख लिया!",
        ),
        "shruti_burn": (
            "Client chat mein likh raha hai: 'Are you guys coding from a samosa shop?' Rip deal!",
            "क्लाइंट चैट में लिख रहा है: आर यू गाइज़ कोडिंग फ़्रॉम अ समोसा शॉप? आरआईपी डील!",
            "EMOTIONAL DAMAGE",
        ),
        "malik_double": (
            "Bol do Ludo hamara next-gen neural network simulator hai! Confidence mat girao!",
            "बोल दो लूडो हमारा नेक्स्ट जेन न्यूरल नेटवर्क सिम्युलेटर है! कॉन्फ़िडेंस मत गिराओ!",
            "NO CAP 💀",
        ),
        "chacha_twist": (
            "Client ne mujhe CEO samajh ke 2000 dollar tip bhej diye... kyunki main mic pe chai sarak raha tha!",
            "क्लाइंट ने मुझे सीईओ समझकर दो हज़ार डॉलर टिप भेज दिए... क्योंकि मैं माइक पर चाय सरक रहा था!",
            "STONKS 📈",
        ),
    },
    {
        "slug": "samosa_crypto",
        "title": "SAMOSA COIN CRASH 🥟",
        "youtube_title": "Malik Ji ne salary ka Samosa Coin bana diya aur market crash ho gaya 💀 #Shorts",
        "hook": (
            "Doston, Malik Ji ne company ki salary crypto mein shift kar di... naam rakha Samosa Coin!",
            "दोस्तों, मालिक जी ने कंपनी की सैलरी क्रिप्टो में शिफ़्ट कर दी... नाम रखा समोसा कॉइन!",
        ),
        "malik_rule": (
            "To the moon! Aaj se sabko 1000 Samosa Coin milenge... kal subah sab millionaire!",
            "टू द मून! आज से सबको एक हज़ार समोसा कॉइन मिलेंगे... कल सुबह सब मिलियनेयर!",
            "TO THE MOON 🚀",
        ),
        "bunty_reply": (
            "Sir, Samosa Coin itna crash hua ki ab isse asli chutney bhi nahi khareed sakte!",
            "सर, समोसा कॉइन इतना क्रैश हुआ कि अब इससे असली चटनी भी नहीं ख़रीद सकते!",
        ),
        "shruti_burn": (
            "Whitepaper mein sirf 'Trust me bro' aur halwai ka phone number likha hai!",
            "वाइटपेपर में सिर्फ़ ट्रस्ट मी ब्रो और हलवाई का फ़ोन नंबर लिखा है!",
            "RUG PULL 💀",
        ),
        "malik_double": (
            "Dip buy karo! Maine office ka printer girvi rakh ke aur coin mint kiye hain!",
            "डिप बाय करो! मैंने ऑफ़िस का प्रिंटर गिरवी रखकर और कॉइन मिंट किए हैं!",
            "HODL OR FIRED",
        ),
        "chacha_twist": (
            "Maine toh crypto wallet mein asli garam samosa rakh diya... ab laptop se aloo nikal raha hai!",
            "मैंने तो क्रिप्टो वॉलेट में असली गरम समोसा रख दिया... अब लैपटॉप से आलू निकल रहा है!",
            "ALOO BLOCKCHAIN",
        ),
    },
    {
        "slug": "wfh_goa_caught",
        "title": "WFH GOA KAAND 🏖️",
        "youtube_title": "Work From Home bolke Goa pahuncha Bunty, par Malik Ji ne pakad liya 😂 #Shorts",
        "hook": (
            "Bunty ne bola 'Sir ghar pe network issue hai'... par peeche samundar ki awaaz aa rahi hai!",
            "बंटी ने बोला सर घर पर नेटवर्क इश्यू है... पर पीछे समंदर की आवाज़ आ रही है!",
        ),
        "malik_rule": (
            "Bunty! Tere Zoom background mein beach aur coconut tree kaise aa rahe hain?!",
            "बंटी! तेरे ज़ूम बैकग्राउंड में बीच और कोकोनट ट्री कैसे आ रहे हैं?!",
            "CAUGHT IN 4K 📸",
        ),
        "bunty_reply": (
            "Sir, yeh toh mera naya 3D wallpaper hai... aur jo hawa chal rahi hai wo table fan hai!",
            "सर, यह तो मेरा नया थ्रीडी वॉलपेपर है... और जो हवा चल रही है वो टेबल फ़ैन है!",
        ),
        "shruti_burn": (
            "Table fan mein pichhe se DJ aur 'Goa Police' ki gaadi kabse bajne lagi Bunty?",
            "टेबल फ़ैन में पीछे से डीजे और गोवा पुलिस की गाड़ी कब से बजने लगी बंटी?",
            "BRO IS COOKED 💀",
        ),
        "malik_double": (
            "Wahin se kaam kar! Par ab teri salary Goa ke sand castles mein convert hogi!",
            "वहीं से काम कर! पर अब तेरी सैलरी गोवा के सैंड कास्टल में कन्वर्ट होगी!",
            "QUARTER DAY!",
        ),
        "chacha_twist": (
            "Arre ruk! Goa mein jo resort pe tu baitha hai, uska Wi-Fi bhi mere hi naam pe hai beta!",
            "अरे रुक! गोवा में जिस रिज़ॉर्ट पर तू बैठा है, उसका वाई-फ़ाई भी मेरे ही नाम पर है बेटा!",
            "PLOT TWIST 🤯",
        ),
    },
    {
        "slug": "intern_became_ceo",
        "title": "INTERN BANA CEO 👑",
        "youtube_title": "Bunty ne 500 rupaye mein Malik Ji ki company khareed li 😂 | Malik Ji Pro Max #Shorts",
        "hook": (
            "Plot twist! Office ka budget 500 rupaye tha... aur Bunty ne 501 rupaye bid kar diye!",
            "प्लॉट ट्विस्ट! ऑफ़िस का बजट पाँच सौ रुपये था... और बंटी ने पाँच सौ एक रुपये बिड कर दिए!",
        ),
        "malik_rule": (
            "Ruko! Tum ek intern ho... tum mere cabin ke chair pe sigma pose mein kaise baithe ho?!",
            "रुको! तुम एक इंटर्न हो... तुम मेरे केबिन की चेयर पर सिग्मा पोज़ में कैसे बैठे हो?!",
            "WHO IS THE BOSS?",
        ),
        "bunty_reply": (
            "Malik Ji, 9 baj ke 1 minute pe aaye ho... aaj aapka half day aur chai band!",
            "मालिक जी, नौ बज के एक मिनट पर आए हो... आज आपका हाफ़ डे और चाय बंद!",
        ),
        "shruti_burn": (
            "Uno Reverse card itna hard maara ki Malik Ji ka chashma glitch kar gaya!",
            "उनो रिवर्स कार्ड इतना हार्ड मारा कि मालिक जी का चश्मा ग्लिच कर गया!",
            "UNO REVERSE 🔁",
        ),
        "malik_double": (
            "Yeh illegal takeover hai! Mere 500 rupaye waapas karo warna main HR ko bulaunga!",
            "यह इल्लीगल टेकओवर है! मेरे पाँच सौ रुपये वापस करो वरना मैं एचआर को बुलाऊँगा!",
            "PANIC MODE 🚨",
        ),
        "chacha_twist": (
            "Shant raho bachchon... company ke papers toh mere samosa wrapper mein bandhe hain!",
            "शांत रहो बच्चों... कंपनी के पेपर्स तो मेरे समोसा रैपर में बंधे हैं!",
            "TRUE OWNER 🗿",
        ),
    },
    {
        "slug": "wifi_password_auction",
        "title": "WIFI PASSWORD NEELAMI 📶",
        "youtube_title": "Malik Ji ne office ka Wi-Fi password auction pe rakh diya 💀 | Malik Ji Pro Max #Shorts",
        "hook": (
            "Office mein tabahi! Malik Ji ne Monday subah Wi-Fi password change kar diya!",
            "ऑफ़िस में तबाही! मालिक जी ने मंडे सुबह वाई-फ़ाई पासवर्ड चेंज कर दिया!",
        ),
        "malik_rule": (
            "Jo sabse pehle 100 Excel sheet bharega, sirf usi ko Wi-Fi ka ek digit milega!",
            "जो सबसे पहले सौ एक्सेल शीट भरेगा, सिर्फ़ उसी को वाई-फ़ाई का एक डिजिट मिलेगा!",
            "NO WIFI NO LIFE",
        ),
        "bunty_reply": (
            "Sir, bina internet ke Excel sheet kaise bhejoon? Kabootar ke gale mein USB baandh doon?!",
            "सर, बिना इंटरनेट के एक्सेल शीट कैसे भेजूँ? कबूतर के गले में यूएसबी बाँध दूँ?!",
        ),
        "shruti_burn": (
            "Password crack ho gaya guys: 'MalikJiProMax500' — zero security, 100% brainrot!",
            "पासवर्ड क्रैक हो गया गाइज़: मालिक जी प्रो मैक्स फाइव हंड्रेड — ज़ीरो सिक्योरिटी, हंड्रेड परसेंट ब्रेनरॉट!",
            "HACKED 💻",
        ),
        "malik_double": (
            "Kisne leak kiya?! Ab password 64-character ka Sanskrit shlok hoga!",
            "किसने लीक किया?! अब पासवर्ड चौंसठ कैरेक्टर का संस्कृत श्लोक होगा!",
            "NPC RAGE 🤬",
        ),
        "chacha_twist": (
            "Main toh pichhle 6 mahine se pados ke salon ke Wi-Fi pe 4K reels dekh raha hoon!",
            "मैं तो पिछले छह महीने से पड़ोस के सैलून के वाई-फ़ाई पर फ़ोर-के रील्स देख रहा हूँ!",
            "500 IQ CHACHA",
        ),
    },
    {
        "slug": "monday_glitch_loop",
        "title": "MONDAY TIME LOOP ⏰",
        "youtube_title": "Malik Ji ke office mein Monday khatam hi nahi ho raha 💀 | Malik Ji Pro Max #Shorts",
        "hook": (
            "Glitch in the Matrix! Clock mein 5 bajte hi wapas subah 9 baj jaate hain!",
            "ग्लिच इन द मैट्रिक्स! क्लॉक में पाँच बजते ही वापस सुबह नौ बज जाते हैं!",
        ),
        "malik_rule": (
            "Awesome! Time loop ka matlab free overtime! Koi extra salary nahi maangega!",
            "ऑसम! टाइम लूप का मतलब फ़्री ओवरटाइम! कोई एक्स्ट्रा सैलरी नहीं माँगेगा!",
            "INFINITE SHIFT ♾️",
        ),
        "bunty_reply": (
            "Sir, main pichhle 47 ghante se same Monday mein baitha hoon... mera dimaag hang ho gaya!",
            "सर, मैं पिछले सैंतालीस घंटे से सेम मंडे में बैठा हूँ... मेरा दिमाग़ हैंग हो गया!",
        ),
        "shruti_burn": (
            "Weekend cancel karne ke liye Malik Ji ne universe ka code hi edit kar diya!",
            "वीकेंड कैंसल करने के लिए मालिक जी ने यूनिवर्स का कोड ही एडिट कर दिया!",
            "ENDLESS MONDAY",
        ),
        "malik_double": (
            "Kaam karo! Jab tak Q4 target hit nahi hota, Tuesday unlock nahi hoga!",
            "काम करो! जब तक क्यू-फ़ोर टारगेट हिट नहीं होता, ट्यूज़डे अनलॉक नहीं होगा!",
            "LOCKED 🔒",
        ),
        "chacha_twist": (
            "Mujhe kya, time loop mein har 10 minute baad samosa phir se garam ho jaata hai!",
            "मुझे क्या, टाइम लूप में हर दस मिनट बाद समोसा फिर से गरम हो जाता है!",
            "UNLIMITED SAMOSA",
        ),
    },
    {
        "slug": "fan_speed_tax",
        "title": "PANKHA SPEED TAX 🌀",
        "youtube_title": "Malik Ji ne pankha 5 pe chalane pe fine laga diya 💀 | Malik Ji Pro Max #Shorts",
        "hook": (
            "Garmi 45 degree hai... par Malik Ji ne ceiling fan ke regulator pe lock laga diya!",
            "गर्मी पैंतालीस डिग्री है... पर मालिक जी ने सीलिंग फ़ैन के रेगुलेटर पर लॉक लगा दिया!",
        ),
        "malik_rule": (
            "Pankha 2 se upar gaya toh har extra number pe ₹100 hawa tax katega!",
            "पंखा दो से ऊपर गया तो हर एक्स्ट्रा नंबर पर सौ रुपये हवा टैक्स कटेगा!",
            "HAWA TAX 💨",
        ),
        "bunty_reply": (
            "Sir, mere laptop se itni garmi nikal rahi hai ki uspe Chacha Ji papad sek rahe hain!",
            "सर, मेरे लैपटॉप से इतनी गर्मी निकल रही है कि उसपर चाचा जी पापड़ सेक रहे हैं!",
        ),
        "shruti_burn": (
            "Split AC sirf Malik Ji ke ego ko thanda rakhne ke liye wall pe laga hai!",
            "स्प्लिट एसी सिर्फ़ मालिक जी के ईगो को ठंडा रखने के लिए वॉल पर लगा है!",
            "ROASTED 🔥",
        ),
        "malik_double": (
            "Garmi lag rahi hai toh thande comments padho! Budget ₹500 hi rahega!",
            "गर्मी लग रही है तो ठंडे कमेंट्स पढ़ो! बजट पाँच सौ रुपये ही रहेगा!",
            "SIGMA BUDGET",
        ),
        "chacha_twist": (
            "Maine toh AC ke pipe mein baraf daal ke apna alag fridge bana liya!",
            "मैंने तो एसी के पाइप में बर्फ़ डालकर अपना अलग फ़्रिज बना लिया!",
            "DESI JUGAAD 🧊",
        ),
    },
    {
        "slug": "lunchbox_gst",
        "title": "TIFFIN OPENING TAX 🍱",
        "youtube_title": "Malik Ji ne office mein tiffin kholne pe bhi tax laga diya 💀 | Malik Ji Pro Max #Shorts",
        "hook": (
            "Lunch time! Par jaise hi Bunty ne tiffin khola, Malik Ji calculator leke aa gaye!",
            "लंच टाइम! पर जैसे ही बंटी ने टिफ़िन खोला, मालिक जी कैलकुलेटर लेकर आ गए!",
        ),
        "malik_rule": (
            "Office ke microwave aur khushbu ka bill kaun dega? Har roti pe ₹20 platform fee!",
            "ऑफ़िस के माइक्रोवेव और ख़ुशबू का बिल कौन देगा? हर रोटी पर बीस रुपये प्लैटफ़ॉर्म फ़ी!",
            "ROTI TAX 🫓",
        ),
        "bunty_reply": (
            "Sir, meri maa ne bhindi bheji hai... ispe bhi GST lagega toh main hawa kha ke kaam karoon?!",
            "सर, मेरी माँ ने भिंडी भेजी है... इसपर भी जीएसटी लगेगा तो मैं हवा खाकर काम करूँ?!",
        ),
        "shruti_burn": (
            "Zomato se bhi zyada convenience fee toh Malik Ji tiffin pe laga rahe hain!",
            "ज़ोमैटो से भी ज़्यादा कन्वीनियंस फ़ी तो मालिक जी टिफ़िन पर लगा रहे हैं!",
            "ZOMATO WHO? 💀",
        ),
        "malik_double": (
            "Chup! Jo office mein paneer laayega usko luxury slab mein 28% extra kaam karna hoga!",
            "चुप! जो ऑफ़िस में पनीर लाएगा उसको लक्ज़री स्लैब में अट्ठाईस परसेंट एक्स्ट्रा काम करना होगा!",
            "PANEER SLAB 28%",
        ),
        "chacha_twist": (
            "Main toh khali tiffin laata hoon aur sabke lunch mein se 'quality check' ke naam pe kha leta hoon!",
            "मैं तो खाली टिफ़िन लाता हूँ और सबके लंच में से क्वालिटी चेक के नाम पर खा लेता हूँ!",
            "TAX FREE CHACHA 😎",
        ),
    },
    {
        "slug": "bigg_boss_cctv",
        "title": "OFFICE BANA BIGG BOSS 👁️",
        "youtube_title": "Malik Ji ne office ke CCTV ko Bigg Boss bana diya 😂 | Malik Ji Pro Max #Shorts",
        "hook": (
            "Shocking! Malik Ji ne office mein naya 4K CCTV lagwa ke Bigg Boss wali awaaz chala di!",
            "शॉकिंग! मालिक जी ने ऑफ़िस में नया फ़ोर-के सीसीटीवी लगवाकर बिग बॉस वाली आवाज़ चला दी!",
        ),
        "malik_rule": (
            "Bigg Boss chahte hain ki Bunty apni neend tyag ke turant Excel sheet complete kare!",
            "बिग बॉस चाहते हैं कि बंटी अपनी नींद त्यागकर तुरंत एक्सेल शीट कंप्लीट करे!",
            "MALIK BOSS 👁️",
        ),
        "bunty_reply": (
            "Sir, washroom ke bahar bhi mic laga diya! Ab chhup ke reels bhi nahi dekh sakta!",
            "सर, वॉशरूम के बाहर भी माइक लगा दिया! अब छुपकर रील्स भी नहीं देख सकता!",
        ),
        "shruti_burn": (
            "Weekend Ka Vaar mein Malik Ji appraisal nahi, seedha elimination announce karte hain!",
            "वीकेंड का वार में मालिक जी अप्रेज़ल नहीं, सीधा एलिमिनेशन अनाउंस करते हैं!",
            "NOMINATED 💀",
        ),
        "malik_double": (
            "Aaj ka task: jo sabse kam bathroom break lega, usko ek free chai token milega!",
            "आज का टास्क: जो सबसे कम बाथरूम ब्रेक लेगा, उसको एक फ़्री चाय टोकन मिलेगा!",
            "CAPTAIN TASK 🏆",
        ),
        "chacha_twist": (
            "Maine toh CCTV ke saamne cardboard ka apna cutout rakh diya... camera 3 din se confuse hai!",
            "मैंने तो सीसीटीवी के सामने कार्डबोर्ड का अपना कटआउट रख दिया... कैमरा तीन दिन से कन्फ़्यूज़ है!",
            "PRO GAMER MOVE 🎮",
        ),
    },
    {
        "slug": "kundali_hiring",
        "title": "KUNDALI SE HIRING 🔮",
        "youtube_title": "Malik Ji ne resume chhod ke kundali dekh ke hiring shuru kar di 😂 #Shorts",
        "hook": (
            "HR shock mein hai! Malik Ji ne resume aur coding test band karke kundali mangwa li!",
            "एचआर शॉक में है! मालिक जी ने रिज़्यूमे और कोडिंग टेस्ट बंद करके कुंडली मँगवा ली!",
        ),
        "malik_rule": (
            "Python aaye ya na aaye, agar shani bhaari hai toh server crash karwa dega! Kundali dikhao!",
            "पाइथन आए या न आए, अगर शनि भारी है तो सर्वर क्रैश करवा देगा! कुंडली दिखाओ!",
            "MANGAL DOSH 🔮",
        ),
        "bunty_reply": (
            "Sir, mere resume mein 5-star Python skill hai... par pandit ji bole mujhe chai ka yog hai!",
            "सर, मेरे रिज़्यूमे में फ़ाइव-स्टार पाइथन स्किल है... पर पंडित जी बोले मुझे चाय का योग है!",
        ),
        "shruti_burn": (
            "Company ka code Mercury retrograde mein likha tha kya jo roz subah crash hota hai?",
            "कंपनी का कोड मर्करी रेट्रोग्रेड में लिखा था क्या जो रोज़ सुबह क्रैश होता है?",
            "ASTRO BUG 🪐",
        ),
        "malik_double": (
            "Kal se sab keyboard pe peela dhaaga baandh ke deploy karenge! No bugs guaranteed!",
            "कल से सब कीबोर्ड पर पीला धागा बाँधकर डिप्लॉय करेंगे! नो बग्स गारंटीड!",
            "VEDIC DEVOPS 🙏",
        ),
        "chacha_twist": (
            "Meri kundali mein likha hai ki mujhe bina kaam kiye har mahine samosa aur salary milegi!",
            "मेरी कुंडली में लिखा है कि मुझे बिना काम किए हर महीने समोसा और सैलरी मिलेगी!",
            "RAJYOG ACTIVATED 👑",
        ),
    },
    {
        "slug": "soan_papdi_bonus",
        "title": "BONUS MEIN SOAN PAPDI 📦",
        "youtube_title": "Jab Malik Ji ne 1 lakh bonus bolke Soan Papdi ka dabba pakda diya 😭 #Shorts",
        "hook": (
            "Sabko laga is baar fat bonus milega... par Malik Ji ek bada red box leke aaye!",
            "सबको लगा इस बार फ़ैट बोनस मिलेगा... पर मालिक जी एक बड़ा रेड बॉक्स लेकर आए!",
        ),
        "malik_rule": (
            "Congratulations team! Yeh 2022 ki rare vintage Soan Papdi box tumhara annual bonus hai!",
            "कांग्रेचुलेशन्स टीम! यह दो हज़ार बाईस की रेयर विंटेज सोन पापड़ी बॉक्स तुम्हारा एनुअल बोनस है!",
            "VINTAGE BONUS 🎁",
        ),
        "bunty_reply": (
            "Sir, is dabbe pe toh mera hi purana naam likha hai... yeh pichhle saal maine hi return kiya tha!",
            "सर, इस डब्बे पर तो मेरा ही पुराना नाम लिखा है... यह पिछले साल मैंने ही रिटर्न किया था!",
        ),
        "shruti_burn": (
            "Is Soan Papdi ne jitna travel kiya hai, utna toh humare company ke client bhi nahi ghoome!",
            "इस सोन पापड़ी ने जितना ट्रैवल किया है, उतना तो हमारी कंपनी के क्लाइंट भी नहीं घूमे!",
            "WORLD TOUR 📦",
        ),
        "malik_double": (
            "Recycled gift hai toh kya hua? Environment bachana bhi toh humara Q4 mission hai!",
            "रीसाइकल्ड गिफ़्ट है तो क्या हुआ? एनवायरनमेंट बचाना भी तो हमारा क्यू-फ़ोर मिशन है!",
            "GREENwashing 🌱",
        ),
        "chacha_twist": (
            "Chup raho! Main toh isi dabbe mein eent bhar ke Malik Ji ke ghar shaadi mein de aaya hoon!",
            "चुप रहो! मैं तो इसी डब्बे में ईंट भरकर मालिक जी के घर शादी में दे आया हूँ!",
            "SAVAGE CHACHA 🔥",
        ),
    },
    {
        "slug": "face_scan_smile",
        "title": "SMILE ATTENDANCE SCAN 😁",
        "youtube_title": "Malik Ji ki nayi machine: bina smile kiye office mein entry band 😂 #Shorts",
        "hook": (
            "Office gate pe nayi AI machine lag gayi! Bina fake smile ke attendance mark nahi hogi!",
            "ऑफ़िस गेट पर नई एआई मशीन लग गई! बिना फ़ेक स्माइल के अटेंडेंस मार्क नहीं होगी!",
        ),
        "malik_rule": (
            "Sad face leke aane se office ka vibe kharab hota hai! 100% Colgate smile dikhao tab entry!",
            "सैड फ़ेस लेकर आने से ऑफ़िस का वाइब ख़राब होता है! हंड्रेड परसेंट कोलगेट स्माइल दिखाओ तब एंट्री!",
            "FAKE SMILE 😁",
        ),
        "bunty_reply": (
            "Sir, Monday subah mera face machine dekh ke khud hi 'Error: Dead Inside' bol raha hai!",
            "सर, मंडे सुबह मेरा फ़ेस मशीन देखकर ख़ुद ही एरर डेड इनसाइड बोल रहा है!",
        ),
        "shruti_burn": (
            "Appraisal dekh ke rona aa raha hai aur aap gate pe Oscar-level acting maang rahe ho!",
            "अप्रेज़ल देखकर रोना आ रहा है और आप गेट पर ऑस्कर-लेवल एक्टिंग माँग रहे हो!",
            "DEAD INSIDE 💀",
        ),
        "malik_double": (
            "Jo smile nahi karega usko positive energy fee mein ₹250 katwana padega!",
            "जो स्माइल नहीं करेगा उसको पॉज़िटिव एनर्जी फ़ी में ढाई सौ रुपये कटवाना पड़ेगा!",
            "SMILE OR PAY 💸",
        ),
        "chacha_twist": (
            "Maine toh gate ke camera pe Shah Rukh Khan ka poster chipka diya... ab sabka attendance full hai!",
            "मैंने तो गेट के कैमरा पर शाहरुख़ ख़ान का पोस्टर चिपका दिया... अब सबका अटेंडेंस फ़ुल है!",
            "SRK HACK 😎",
        ),
    },
    {
        "slug": "powerbank_rent",
        "title": "CHARGING SOCKET BILL 🔌",
        "youtube_title": "Phone charge karne ka bhi ₹50 ghanta rent maang liya Malik Ji ne 💀 #Shorts",
        "hook": (
            "Bunty ne office socket mein apna phone lagaya... aur Malik Ji meter leke khade ho gaye!",
            "बंटी ने ऑफ़िस सॉकेट में अपना फ़ोन लगाया... और मालिक जी मीटर लेकर खड़े हो गए!",
        ),
        "malik_rule": (
            "Personal phone aur powerbank office ki bijli se charge karna chori hai! ₹50 per 10% battery!",
            "पर्सनल फ़ोन और पावरबैंक ऑफ़िस की बिजली से चार्ज करना चोरी है! पचास रुपये पर टेन परसेंट बैटरी!",
            "BIJLI CHORI ⚡",
        ),
        "bunty_reply": (
            "Sir, aap hi ke WhatsApp message padh-padh ke toh meri battery 100 se 2% pe aayi hai!",
            "सर, आप ही के व्हाट्सएप मैसेज पढ़-पढ़कर तो मेरी बैटरी सौ से दो परसेंट पर आई है!",
        ),
        "shruti_burn": (
            "Laptop bhi kya ab ghar se petrol generator laake chalayein hum log?!",
            "लैपटॉप भी क्या अब घर से पेट्रोल जेनरेटर लाकर चलाएँ हम लोग?!",
            "ZERO WATTS 🔋",
        ),
        "malik_double": (
            "Cycle dynamo lagwa raha hoon har desk ke neeche! Pair chalao aur laptop charge karo!",
            "साइकिल डायनेमो लगवा रहा हूँ हर डेस्क के नीचे! पैर चलाओ और लैपटॉप चार्ज करो!",
            "GYM + WORK 💪",
        ),
        "chacha_twist": (
            "Main toh 3 mahine se Malik Ji ke cabin wale socket se apni e-scooter charge kar raha hoon!",
            "मैं तो तीन महीने से मालिक जी के केबिन वाले सॉकेट से अपनी ई-स्कूटर चार्ज कर रहा हूँ!",
            "TESLA CHACHA 🛵",
        ),
    },
    {
        "slug": "4am_whatsapp_boss",
        "title": "4 BAJE KA WHATSAPP 📱",
        "youtube_title": "Jab boss raat 4 baje 'Urgent Call' likh ke khud so jaye 💀 #Shorts",
        "hook": (
            "Raat ke 3:58 AM... Malik Ji ne group pe likha 'Sab urgent call pe aao'!",
            "रात के तीन बजकर अट्ठावन मिनट... मालिक जी ने ग्रुप पर लिखा सब अर्जेंट कॉल पर आओ!",
        ),
        "malik_rule": (
            "Ek million-dollar idea aaya hai! Hum samosa delivery drone app banayenge... abhi shuru karo!",
            "एक मिलियन डॉलर आइडिया आया है! हम समोसा डिलीवरी ड्रोन ऐप बनाएँगे... अभी शुरू करो!",
            "4AM GENIUS 🧠",
        ),
        "bunty_reply": (
            "Sir, 4 baje main neend mein kharaate le raha tha... aapne mujhe meeting host bana diya!",
            "सर, चार बजे मैं नींद में खर्राटे ले रहा था... आपने मुझे मीटिंग होस्ट बना दिया!",
        ),
        "shruti_burn": (
            "Aur jab subah 10 baje humne code bheja, tab aap 'Good morning' likh ke so rahe the!",
            "और जब सुबह दस बजे हमने कोड भेजा, तब आप गुड मॉर्निंग लिखकर सो रहे थे!",
            "SLEEP SCHEDULE RIP",
        ),
        "malik_double": (
            "Founder ko neend ki zaroorat nahi hoti! Tum log 8 ghante so ke time waste karte ho!",
            "फ़ाउंडर को नींद की ज़रूरत नहीं होती! तुम लोग आठ घंटे सोकर टाइम वेस्ट करते हो!",
            "NO SLEEP CLUB ☕",
        ),
        "chacha_twist": (
            "Main toh us 4 AM call mein mic on karke Hanuman Chalisa chala ke wapas so gaya!",
            "मैं तो उस चार एएम कॉल में माइक ऑन करके हनुमान चालीसा चलाकर वापस सो गया!",
            "PEAK PEACE 🙏",
        ),
    },
    {
        "slug": "reel_in_meeting",
        "title": "MEETING MEIN REEL SHOOT 🎬",
        "youtube_title": "Client meeting ke beech Bunty viral reel shoot karte pakda gaya 😂 #Shorts",
        "hook": (
            "Badi presentation chal rahi thi... par Bunty desk ke peeche ring light laga ke naach raha hai!",
            "बड़ी प्रेज़ेंटेशन चल रही थी... पर बंटी डेस्क के पीछे रिंग लाइट लगाकर नाच रहा है!",
        ),
        "malik_rule": (
            "Bunty! Q4 revenue report kahan hai? Tu camera ke saamne 'Moy Moy' kyun kar raha hai?!",
            "बंटी! क्यू-फ़ोर रेवेन्यू रिपोर्ट कहाँ है? तू कैमरा के सामने मोय मोय क्यों कर रहा है?!",
            "MOY MOY 💀",
        ),
        "bunty_reply": (
            "Sir, hamari company ka reach zero tha... main office ko viral karke marketing cost bacha raha hoon!",
            "सर, हमारी कंपनी का रीच ज़ीरो था... मैं ऑफ़िस को वायरल करके मार्केटिंग कॉस्ट बचा रहा हूँ!",
        ),
        "shruti_burn": (
            "Bunty ke dance pe 2 lakh views aa gaye, aur Malik Ji ke LinkedIn post pe sirf 2 likes!",
            "बंटी के डांस पर दो लाख व्यूज़ आ गए, और मालिक जी के लिंक्डइन पोस्ट पर सिर्फ़ दो लाइक्स!",
            "RATIOED 📈",
        ),
        "malik_double": (
            "2 lakh views?! Toh ab se aadhe views ka revenue company account mein transfer hoga!",
            "दो लाख व्यूज़?! तो अब से आधे व्यूज़ का रेवेन्यू कंपनी अकाउंट में ट्रांसफ़र होगा!",
            "REVENUE SHARE 💸",
        ),
        "chacha_twist": (
            "Mere samosa khane wale vlog pe 10 lakh views aaye hain... aaj se mujhe influencer bolo!",
            "मेरे समोसा खाने वाले व्लॉग पर दस लाख व्यूज़ आए हैं... आज से मुझे इन्फ़्लुएंसर बोलो!",
            "1M VIRAL STAR ⭐",
        ),
    },
    {
        "slug": "office_dog_promotion",
        "title": "KUTTA BANA MANAGER 🐶",
        "youtube_title": "Jab Malik Ji ne Bunty ko chhod ke gali ke Tommy ko Manager bana diya 😂 #Shorts",
        "hook": (
            "Badi news! Bunty 3 saal se promotion maang raha tha... par Malik Ji ne Tommy ko cabin de diya!",
            "बड़ी न्यूज़! बंटी तीन साल से प्रमोशन माँग रहा था... पर मालिक जी ने टॉमी को केबिन दे दिया!",
        ),
        "malik_rule": (
            "Tommy na salary maangta hai, na leave leta hai, aur late aane walon pe bhaunkta bhi hai!",
            "टॉमी न सैलरी माँगता है, न लीव लेता है, और लेट आने वालों पर भौंकता भी है!",
            "DOG MANAGER 🐶",
        ),
        "bunty_reply": (
            "Sir, kya ab mujhe apni chhutti approve karwane ke liye Tommy ko Parle-G khilana padega?!",
            "सर, क्या अब मुझे अपनी छुट्टी अप्रूव करवाने के लिए टॉमी को पार्ले-जी खिलाना पड़ेगा?!",
        ),
        "shruti_burn": (
            "Honestly, Tommy ke leadership skills Malik Ji se toh kaafi better lag rahe hain!",
            "ऑनेस्टली, टॉमी के लीडरशिप स्किल्स मालिक जी से तो काफ़ी बेटर लग रहे हैं!",
            "GOOD BOY OP 🔥",
        ),
        "malik_double": (
            "Kal se Tommy hi code review karega! Ek baar bhaunka matlab approved, do baar matlab rejected!",
            "कल से टॉमी ही कोड रिव्यू करेगा! एक बार भौंका मतलब अप्रूव्ड, दो बार मतलब रिजेक्टेड!",
            "BARK REVIEW 🐾",
        ),
        "chacha_twist": (
            "Maine Tommy ko ek samosa khilaya... usne mujhe Senior Vice President bana diya!",
            "मैंने टॉमी को एक समोसा खिलाया... उसने मुझे सीनियर वाइस प्रेसिडेंट बना दिया!",
            "BRIBE SUCCESS 🤝",
        ),
    },
    {
        "slug": "hr_yoga_torture",
        "title": "HR KA ZABARDASTI YOGA 🧘",
        "youtube_title": "Friday Fun Activity ke naam pe Malik Ji ne 2 ghante plank karwaya 😭 #Shorts",
        "hook": (
            "Friday 6 PM! Ghar jaane ka time tha... par Malik Ji ne 'Fun Yoga' declare kar diya!",
            "फ़्राइडे छह पीएम! घर जाने का टाइम था... पर मालिक जी ने फ़न योगा डिक्लेयर कर दिया!",
        ),
        "malik_rule": (
            "Work-life balance ke liye sab 10 minute plank karenge! Jo gira uska Saturday off cancel!",
            "वर्क-लाइफ़ बैलेंस के लिए सब दस मिनट प्लैंक करेंगे! जो गिरा उसका सैटरडे ऑफ़ कैंसल!",
            "FUN ACTIVITY 😭",
        ),
        "bunty_reply": (
            "Sir, meri kamar mein 'Q4 deadline' atki hai... main toh zameen se chipak gaya hoon!",
            "सर, मेरी कमर में क्यू-फ़ोर डेडलाइन अटकी है... मैं तो ज़मीन से चिपक गया हूँ!",
        ),
        "shruti_burn": (
            "Pizza party maangi thi, inhone shavasana bol ke sabko zameen pe lita diya!",
            "पिज़्ज़ा पार्टी माँगी थी, इन्होंने शवासन बोलकर सबको ज़मीन पर लिटा दिया!",
            "SCAMMED 🍕",
        ),
        "monty_line": (
            "HR Policy update guys! Jo 10 minute plank karega usko free breathing oxygen milegi!",
            "एचआर पॉलिसी अपडेट गाइज़! जो दस मिनट प्लैंक करेगा उसको फ़्री ब्रीदिंग ऑक्सीजन मिलेगी!",
            "HR MONTY WELLNESS 🧘",
        ),
        "malik_double": (
            "Lambi saans lo! Paisa nahi, inner peace hi asli increment hai!",
            "लंबी साँस लो! पैसा नहीं, इनर पीस ही असली इंक्रीमेंट है!",
            "INNER PEACE 0% 💸",
        ),
        "chacha_twist": (
            "Main toh shavasana mein sachmuch 3 ghante so gaya... aur overtime bhi claim kar liya!",
            "मैं तो शवासन में सचमुच तीन घंटे सो गया... और ओवरटाइम भी क्लेम कर लिया!",
            "SLEEPING KING 😴",
        ),
    },
    {
        "slug": "shark_tank_pitch",
        "title": "CHAIWALA SHARK TANK 🦈",
        "youtube_title": "Malik Ji 500 rupaye ke budget se Shark Tank mein pitch karne gaye 😂 #Shorts",
        "hook": (
            "Malik Ji ko lagta hai unki company 1000 crore ki hai... aur aaj Shark Tank ka audition hai!",
            "मालिक जी को लगता है उनकी कंपनी एक हज़ार करोड़ की है... और आज शार्क टैंक का ऑडिशन है!",
        ),
        "malik_rule": (
            "Sharks! Humara valuation 500 crore hai... 1% equity ke liye 5 crore aur ek iPhone do!",
            "शार्क्स! हमारा वैल्यूएशन पाँच सौ करोड़ है... एक परसेंट इक्विटी के लिए पाँच करोड़ और एक आईफ़ोन दो!",
            "500 CRORE SAPNA",
        ),
        "bunty_reply": (
            "Sir, pitch deck mein aapne revenue ke aage 'Coming Soon' aur emoji laga rakha hai!",
            "सर, पिच डेक में आपने रेवेन्यू के आगे कमिंग सून और इमोजी लगा रखा है!",
        ),
        "shruti_burn": (
            "Sharks ne slide dekhte hi bol diya: 'For that reason, main is room se hi out hoon!'",
            "शार्क्स ने स्लाइड देखते ही बोल दिया: फ़ॉर दैट रीज़न, मैं इस रूम से ही आउट हूँ!",
            "ALL SHARKS OUT 🦈",
        ),
        "malik_double": (
            "Unko vision samajh nahi aaya! Chalo wapas office, aaj raat sab pitch deck redesign karenge!",
            "उनको विज़न समझ नहीं आया! चलो वापस ऑफ़िस, आज रात सब पिच डेक रिडिज़ाइन करेंगे!",
            "OVERCONFIDENCE MAX 🤡",
        ),
        "chacha_twist": (
            "Sharks ne mera samosa taste kiya aur meri chutney mein 2 crore invest kar diye!",
            "शार्क्स ने मेरा समोसा टेस्ट किया और मेरी चटनी में दो करोड़ इन्वेस्ट कर दिए!",
            "CHUTNEY FUNDED 💰",
        ),
    },
    {
        "slug": "metaverse_cabin",
        "title": "METAVERSE MEIN CABIN 🥽",
        "youtube_title": "Rent bachane ke liye Malik Ji ne office Metaverse mein shift kar diya 💀 #Shorts",
        "hook": (
            "Malik Ji ne office ka rent bachane ke liye poori company VR Metaverse mein shift kar di!",
            "मालिक जी ने ऑफ़िस का रेंट बचाने के लिए पूरी कंपनी वीआर मेटावर्स में शिफ़्ट कर दी!",
        ),
        "malik_rule": (
            "Ab koi AC nahi, koi chair nahi! Sab ghar pe cardboard dabba sar pe pehen ke login karo!",
            "अब कोई एसी नहीं, कोई चेयर नहीं! सब घर पर कार्डबोर्ड डब्बा सर पर पहनकर लॉगिन करो!",
            "CARDBOARD VR 🥽",
        ),
        "bunty_reply": (
            "Sir, mera avatar Metaverse mein atak gaya hai... aur Chacha Ji ka avatar hawa mein ud raha hai!",
            "सर, मेरा अवतार मेटावर्स में अटक गया है... और चाचा जी का अवतार हवा में उड़ रहा है!",
        ),
        "shruti_burn": (
            "Virtual chai peene se pet nahi bharta sir, asli server bhi 2G pe chal raha hai!",
            "वर्चुअल चाय पीने से पेट नहीं भरता सर, असली सर्वर भी टू-जी पर चल रहा है!",
            "LAG 999 MS 📶",
        ),
        "malik_double": (
            "Jisko salary chahiye wo virtual ATM se Metaverse coins nikaal le!",
            "जिसको सैलरी चाहिए वो वर्चुअल एटीएम से मेटावर्स कॉइन्स निकाल ले!",
            "FAKE MONEY 💸",
        ),
        "chacha_twist": (
            "Maine toh Metaverse mein Malik Ji ka virtual cabin hi delete kar diya!",
            "मैंने तो मेटावर्स में मालिक जी का वर्चुअल केबिन ही डिलीट कर दिया!",
            "CTRL+ALT+DEL 💀",
        ),
    },
    {
        "slug": "blinkit_delivery_boss",
        "title": "10 MINUTE CODE DELIVERY 🛵",
        "youtube_title": "Malik Ji ne developers ko Blinkit rider bana diya 😂 | Malik Ji Pro Max #Shorts",
        "hook": (
            "Blinkit 10 minute mein samaan laata hai... aur Malik Ji ko wahi speed coding mein chahiye!",
            "ब्लिंकिट दस मिनट में सामान लाता है... और मालिक जी को वही स्पीड कोडिंग में चाहिए!",
        ),
        "malik_rule": (
            "Aaj se har feature 10 minute mein live hona chahiye! 11wa minute hua toh fine!",
            "आज से हर फ़ीचर दस मिनट में लाइव होना चाहिए! ग्यारहवाँ मिनट हुआ तो फ़ाइन!",
            "10 MIN CODING ⏱️",
        ),
        "bunty_reply": (
            "Sir, 10 minute mein toh mera VS Code khul ke update hi mangta rehta hai!",
            "सर, दस मिनट में तो मेरा वीएस कोड खुलकर अपडेट ही माँगता रहता है!",
        ),
        "shruti_burn": (
            "10 minute mein app banega toh login dabane pe seedha calculator khul jayega!",
            "दस मिनट में ऐप बनेगा तो लॉगिन दबाने पर सीधा कैलकुलेटर खुल जाएगा!",
            "BUGS EVERYWHERE 🐞",
        ),
        "malik_double": (
            "Bug bhi feature hai! Client ko bol dena yeh mystery box edition hai!",
            "बग भी फ़ीचर है! क्लाइंट को बोल देना यह मिस्ट्री बॉक्स एडिशन है!",
            "MYSTERY BUG 📦",
        ),
        "chacha_twist": (
            "Maine toh 10 minute mein Blinkit se samosa mangwa liya... tum log coding karte raho!",
            "मैंने तो दस मिनट में ब्लिंकिट से समोसा मँगवा लिया... तुम लोग कोडिंग करते रहो!",
            "DELIVERY OP 🛵",
        ),
    },
    {
        "slug": "notice_period_trap",
        "title": "RESIGNATION REJECTED ❌",
        "youtube_title": "Jab Bunty ne resign diya aur Malik Ji ne UNO reverse maar diya 💀 #Shorts",
        "hook": (
            "Bunty ne himmat karke resignation email bheja... aur 2 second mein Malik Ji cabin se nikle!",
            "बंटी ने हिम्मत करके रेज़िग्नेशन ईमेल भेजा... और दो सेकंड में मालिक जी केबिन से निकले!",
        ),
        "malik_rule": (
            "Resign karne se pehle 90 din ka notice period aur ₹5000 farewell tax bharna padega!",
            "रिज़ाइन करने से पहले नब्बे दिन का नोटिस पीरियड और पाँच हज़ार रुपये फ़ेयरवेल टैक्स भरना पड़ेगा!",
            "TRAPPED FOR LIFE 🔒",
        ),
        "bunty_reply": (
            "Sir, meri poori salary hi 8000 hai... jaane ke liye bhi loan lena padega kya?!",
            "सर, मेरी पूरी सैलरी ही आठ हज़ार है... जाने के लिए भी लोन लेना पड़ेगा क्या?!",
        ),
        "shruti_burn": (
            "Hotel California suna tha, yeh toh Malik Ji Pro Max office nikla — check out impossible!",
            "होटल कैलिफ़ोर्निया सुना था, यह तो मालिक जी प्रो मैक्स ऑफ़िस निकला — चेक आउट इम्पॉसिबल!",
            "NO EXIT 🚪",
        ),
        "malik_double": (
            "Hum family hain Bunty! Aur family se koi resign nahi karta!",
            "हम फ़ैमिली हैं बंटी! और फ़ैमिली से कोई रिज़ाइन नहीं करता!",
            "TOXIC FAMILY 💀",
        ),
        "chacha_twist": (
            "Beta maine 1998 mein resign diya tha... aaj tak notice period hi chal raha hai!",
            "बेटा मैंने उन्नीस सौ अट्ठानवे में रिज़ाइन दिया था... आज तक नोटिस पीरियड ही चल रहा है!",
            "28 YEAR NOTICE 👴",
        ),
    },
    {
        "slug": "printer_samosa_jam",
        "title": "PRINTER MEIN SAMOSA JAM 🖨️",
        "youtube_title": "Office ke 1 lakh ke printer mein Chacha Ji ne samosa garam kar diya 💀 #Shorts",
        "hook": (
            "Office mein dhuaan uth raha hai! Naya laser printer ajeeb si khushbu de raha hai!",
            "ऑफ़िस में धुआँ उठ रहा है! नया लेज़र प्रिंटर अजीब सी ख़ुशबू दे रहा है!",
        ),
        "malik_rule": (
            "Kisne ₹1 lakh ke printer ke andar aloo aur dhaniya phansa diya?!",
            "किसने एक लाख के प्रिंटर के अंदर आलू और धनिया फँसा दिया?!",
            "PRINTER JAM 🚨",
        ),
        "bunty_reply": (
            "Sir, maine sirf PDF print diya tha... page ke saath hari chutney nikal ke aayi hai!",
            "सर, मैंने सिर्फ़ पीडीएफ प्रिंट दिया था... पेज के साथ हरी चटनी निकलकर आई है!",
        ),
        "shruti_burn": (
            "Chacha Ji printer ko tandoor samajh ke samosa reheat kar rahe the!",
            "चाचा जी प्रिंटर को तंदूर समझकर समोसा रीहीट कर रहे थे!",
            "TANDOOR PRINTER 🔥",
        ),
        "malik_double": (
            "Sabki salary se ₹500 repair charge katega! Ab se printing bhi haath se likh ke hogi!",
            "सबकी सैलरी से पाँच सौ रुपये रिपेयर चार्ज कटेगा! अब से प्रिंटिंग भी हाथ से लिखकर होगी!",
            "NO PRINTER ✍️",
        ),
        "chacha_twist": (
            "Par dekho toh sahi... samosa kitna crispy nikla hai laser heat se!",
            "पर देखो तो सही... समोसा कितना क्रिस्पी निकला है लेज़र हीट से!",
            "5 STAR CRISPY 🥟",
        ),
    },
    {
        "slug": "kajal_fake_calendar",
        "title": "FAKE BILLIONAIRE SCHEDULE 📅",
        "youtube_title": "Malik Ji ne PA Kajal se fake Dubai meetings book karwayi par pakde gaye 😂 #Shorts",
        "hook": (
            "Malik Ji ne apni personal secretary Kajal ko bulake ek top-secret billionaire calendar banwaya!",
            "मालिक जी ने अपनी पर्सनल सेक्रेटरी काजल को बुलाकर एक टॉप सीक्रेट बिलियनेयर कैलेंडर बनवाया!",
        ),
        "malik_rule": (
            "Kajal! Mere calendar pe 10 AM 'Dubai Sheikhs' aur 2 PM 'Elon Call' daal do! Main busy dikhna chahiye!",
            "काजल! मेरे कैलेंडर पर दस एएम दुबई शेख और दो पीएम एलन कॉल डाल दो! मैं बिज़ी दिखना चाहिए!",
            "FAKE BUSY CEO 📅",
        ),
        "kajal_note": (
            "Noted Sir! Par 12 baje wala 'Doodh-Biscuit Nap' aur 'OLX Sofa Negotiation' delete kar doon kya?",
            "नोटेड सर! पर बारह बजे वाला दूध-बिस्कुट नैप और ओएलएक्स सोफ़ा नेगोशिएशन डिलीट कर दूँ क्या?",
            "SECRET LEAKED 🤭",
        ),
        "bunty_reply": (
            "Sir, maine cabin ke bahar se dekha... aap Dubai Sheikh ke saath Ludo khel rahe the!",
            "सर, मैंने केबिन के बाहर से देखा... आप दुबई शेख के साथ लूडो खेल रहे थे!",
        ),
        "shruti_burn": (
            "Kajal ne galti se poora fake schedule 'Reply All' karke client ko bhej diya, GG!",
            "काजल ने ग़लती से पूरा फ़ेक शेड्यूल रिप्लाई ऑल करके क्लाइंट को भेज दिया, जीजी!",
            "EXPOSED IN 4K 📸",
        ),
        "malik_double": (
            "Kajal! Ab mere calendar pe 'Firing Bunty' add karo — woh bhi high priority mein!",
            "काजल! अब मेरे कैलेंडर पर फ़ायरिंग बंटी ऐड करो — वो भी हाई प्रायोरिटी में!",
            "RAGE MODE 🔥",
        ),
        "chacha_twist": (
            "Mere calendar pe roz 11 se 5 sirf 'Samosa Tasting' book rehta hai — woh bhi paid!",
            "मेरे कैलेंडर पर रोज़ ग्यारह से पाँच सिर्फ़ समोसा टेस्टिंग बुक रहता है — वो भी पेड!",
            "TRUE VIP 🥟",
        ),
    },
    {
        "slug": "kajal_vip_coffee",
        "title": "BOSS KI ₹500 COFFEE ☕",
        "youtube_title": "Malik Ji ne PA Kajal se ₹500 ki coffee mangwayi, par bill dekh ke sab shock 😂 #Shorts",
        "hook": (
            "Subah 10 baje office mein halchal! Malik Ji ki PA Kajal ek chamakti hui luxury coffee laayi!",
            "सुबह दस बजे ऑफ़िस में हलचल! मालिक जी की पीए काजल एक चमकती हुई लक्ज़री कॉफ़ी लाई!",
        ),
        "malik_rule": (
            "Kajal, meri imported caramel latte sirf mere cabin mein aayegi... staff ke liye ₹5 wala paani kaafi hai!",
            "काजल, मेरी इम्पोर्टेड कैरामेल लाटे सिर्फ़ मेरे केबिन में आएगी... स्टाफ़ के लिए पाँच रुपये वाला पानी काफ़ी है!",
            "VIP BOSS ONLY ☕",
        ),
        "kajal_note": (
            "Yes Sir! Waise tapri wale bhaiya bol rahe the aapka ₹1500 ka udhaar aaj clear kar doon?",
            "यस सर! वैसे टपरी वाले भैया बोल रहे थे आपका पंद्रह सौ रुपये का उधार आज क्लियर कर दूँ?",
            "UDHAAR ALERT 💸",
        ),
        "bunty_reply": (
            "Sir, Starbucks ke cup mein Nescafe ka ₹2 wala pouch daal ke flex kar rahe ho aap!",
            "सर, स्टारबक्स के कप में नेस्कैफ़े का दो रुपये वाला पाउच डालकर फ़्लेक्स कर रहे हो आप!",
        ),
        "shruti_burn": (
            "Cup pe naam bhi 'Malik' ki jagah 'Chai-Patti' likha hai... budget check kar lo Sir!",
            "कप पर नाम भी मालिक की जगह चाय-पत्ती लिखा है... बजट चेक कर लो सर!",
            "FAKE STARBUCKS 💀",
        ),
        "malik_double": (
            "Brand cup ka hota hai, andar kya hai farq nahi padta! Kajal, sabko cup dekhne ka ₹20 tax lagao!",
            "ब्रांड कप का होता है, अंदर क्या है फ़र्क़ नहीं पड़ता! काजल, सबको कप देखने का बीस रुपये टैक्स लगाओ!",
            "CUP TAX ₹20",
        ),
        "chacha_twist": (
            "Maine woh luxury cup dho ke usmein apni adrak wali chai aur parle-g bhigo diya!",
            "मैंने वो लक्ज़री कप धोकर उसमें अपनी अदरक वाली चाय और पार्ले-जी भिगो दिया!",
            "DESI UPGRADE 😎",
        ),
    },
    {
        "slug": "ac_remote_custody",
        "title": "AC REMOTE KI SECURITY 🔒",
        "youtube_title": "Malik Ji ne office AC remote ki guard PA Kajal ko bana diya 😭 #Shorts",
        "hook": (
            "Office mein 44 degree garmi hai... aur Malik Ji ne AC remote ko Z-Plus security mein rakh diya!",
            "ऑफ़िस में चौवालीस डिग्री गर्मी है... और मालिक जी ने एसी रिमोट को ज़ेड-प्लस सिक्योरिटी में रख दिया!",
        ),
        "malik_rule": (
            "Kajal! Aaj se AC remote tumhari custody mein rahega! 28 degree se neeche gaya toh firing!",
            "काजल! आज से एसी रिमोट तुम्हारी कस्टडी में रहेगा! अट्ठाईस डिग्री से नीचे गया तो फ़ायरिंग!",
            "28°C ONLY 🥵",
        ),
        "kajal_note": (
            "Ji Sir! Remote pe 3-digit PIN aur biometric lock laga diya hai... sirf aapke cabin mein 18 degree chalega!",
            "जी सर! रिमोट पर तीन डिजिट पिन और बायोमेट्रिक लॉक लगा दिया है... सिर्फ़ आपके केबिन में अठारह डिग्री चलेगा!",
            "LOCKED BY KAJAL 🔐",
        ),
        "bunty_reply": (
            "Sir, 28 degree pe AC hawa nahi, garam hair dryer chala raha hai! Mera laptop pighal gaya!",
            "सर, अट्ठाईस डिग्री पर एसी हवा नहीं, गरम हेयर ड्रायर चला रहा है! मेरा लैपटॉप पिघल गया!",
        ),
        "shruti_burn": (
            "Kajal ne AC remote aise pakda hai jaise nuclear launch button ho... aur bill phir bhi ₹500 hai!",
            "काजल ने एसी रिमोट ऐसे पकड़ा है जैसे न्यूक्लियर लॉन्च बटन हो... और बिल फिर भी पाँच सौ रुपये है!",
            "NUCLEAR AC ☢️",
        ),
        "malik_double": (
            "Garmi lag rahi hai toh Antarctica ka wallpaper dekh lo! Bijli bachana hi desh seva hai!",
            "गर्मी लग रही है तो अंटार्कटिका का वॉलपेपर देख लो! बिजली बचाना ही देश सेवा है!",
            "BIJLI BACHAO ⚡",
        ),
        "chacha_twist": (
            "Mere paas mobile mein universal IR blaster hai... maine chhup ke AC 16 degree turbo pe kar diya!",
            "मेरे पास मोबाइल में यूनिवर्सल आईआर ब्लास्टर है... मैंने छुपकर एसी सोलह डिग्री टर्बो पर कर दिया!",
            "16°C HACKED ❄️",
        ),
    },
    {
        "slug": "kajal_salary_excuse",
        "title": "SALARY DAY KA NATAK 💸",
        "youtube_title": "1 tarikh ko salary maangne aaye toh PA Kajal ne kya bahana maara 😂 #Shorts",
        "hook": (
            "1 tarikh subah 10 baje! Poori team salary maangne aayi... aur gate pe PA Kajal khadi thi!",
            "एक तारीख़ सुबह दस बजे! पूरी टीम सैलरी माँगने आई... और गेट पर पीए काजल खड़ी थी!",
        ),
        "malik_rule": (
            "Kajal! Sabko bol do main Switzerland mein investors se funding le raha hoon... koi andar na aaye!",
            "काजल! सबको बोल दो मैं स्विट्ज़रलैंड में इन्वेस्टर्स से फ़ंडिंग ले रहा हूँ... कोई अंदर न आए!",
            "DO NOT DISTURB 🚫",
        ),
        "kajal_note": (
            "Sorry guys! Sir abhi urgent board meeting mein hain... aur haan, Maggi ki khushbu cabin se nahi aa rahi!",
            "सॉरी गाइज़! सर अभी अर्जेंट बोर्ड मीटिंग में हैं... और हाँ, मैगी की ख़ुशबू केबिन से नहीं आ रही!",
            "MAGGI CABIN 🍜",
        ),
        "bunty_reply": (
            "Kajal ji, Malik Ji ke joote table ke neeche dikh rahe hain! Aur bank server 4 mahine se down nahi hota!",
            "काजल जी, मालिक जी के जूते टेबल के नीचे दिख रहे हैं! और बैंक सर्वर चार महीने से डाउन नहीं होता!",
        ),
        "shruti_burn": (
            "Har mahine ki 1 tarikh ko Malik Ji ka Wi-Fi, bank app aur honesty teeno crash ho jaate hain!",
            "हर महीने की एक तारीख़ को मालिक जी का वाई-फ़ाई, बैंक ऐप और ऑनेस्टी तीनों क्रैश हो जाते हैं!",
            "SALARY 404 💀",
        ),
        "malik_double": (
            "Chup! Kajal, sabko bol do salary next Monday credit hogi — aur calendar mein Monday delete kar do!",
            "चुप! काजल, सबको बोल दो सैलरी नेक्स्ट मंडे क्रेडिट होगी — और कैलेंडर में मंडे डिलीट कर दो!",
            "NEXT MONDAY ♾️",
        ),
        "chacha_twist": (
            "Maine toh Malik Ji ke cabin ka table palat diya... neeche Maggi aur ₹500 ke chhote note nikle!",
            "मैंने तो मालिक जी के केबिन का टेबल पलट दिया... नीचे मैगी और पाँच सौ रुपये के छोटे नोट निकले!",
            "BUSTED 😂",
        ),
    },
    {
        "slug": "office_dresscode_police",
        "title": "DRESS CODE FINE ₹200 👔",
        "youtube_title": "Malik Ji aur PA Kajal ne chappal pehen ke aane pe ₹200 fine laga diya 💀 #Shorts",
        "hook": (
            "Subah gate pe fashion police! Malik Ji aur Kajal checklist leke sabke kapde check kar rahe hain!",
            "सुबह गेट पर फ़ैशन पुलिस! मालिक जी और काजल चेकलिस्ट लेकर सबके कपड़े चेक कर रहे हैं!",
        ),
        "malik_rule": (
            "Aaj se Billionaire Formal Dress Code! Shirt bahar nikli ya chappal pehni toh seedha ₹200 fine!",
            "आज से बिलियनेयर फ़ॉर्मल ड्रेस कोड! शर्ट बाहर निकली या चप्पल पहनी तो सीधा दो सौ रुपये फ़ाइन!",
            "FASHION POLICE 🚨",
        ),
        "kajal_note": (
            "Note kar liya Sir! Bunty ke socks alag-alag color ke hain... ₹400 mismatch penalty add kar rahi hoon!",
            "नोट कर लिया सर! बंटी के सॉक्स अलग-अलग कलर के हैं... चार सौ रुपये मिसमैच पेनाल्टी ऐड कर रही हूँ!",
            "FINE ₹400 📝",
        ),
        "bunty_reply": (
            "Sir, neend mein left-right galat pehen liya! Aur aap khud blazer ke neeche track pant pehne ho!",
            "सर, नींद में लेफ़्ट-राइट ग़लत पहन लिया! और आप ख़ुद ब्लेज़र के नीचे ट्रैक पैंट पहने हो!",
        ),
        "shruti_burn": (
            "Camera thoda neeche karo guys, Malik Ji khud hawai chappal mein Zoom call attend karte hain!",
            "कैमरा थोड़ा नीचे करो गाइज़, मालिक जी ख़ुद हवाई चप्पल में ज़ूम कॉल अटेंड करते हैं!",
            "EXPOSED 🩴",
        ),
        "malik_double": (
            "Woh ergonomic founder footwear hai! Kajal, in dono pe rule question karne ka ₹300 fine aur lagao!",
            "वो एर्गोनॉमिक फ़ाउंडर फ़ुटवियर है! काजल, इन दोनों पर रूल क्वेश्चन करने का तीन सौ रुपये फ़ाइन और लगाओ!",
            "BOSS PRIVILEGE 👑",
        ),
        "chacha_twist": (
            "Main toh aaj kurta-pajama aur gamchha daal ke aaya hoon — mujhe dekh ke Kajal ne salute maara!",
            "मैं तो आज कुर्ता-पाजामा और गमछा डालकर आया हूँ — मुझे देखकर काजल ने सैल्यूट मारा!",
            "DESI SWAG 😎",
        ),
    },
    {
        "slug": "linkedin_award_scam",
        "title": "FAKE CEO AWARD TROPHY 🏆",
        "youtube_title": "Malik Ji ne khud ke paise se 'Best CEO Trophy' khareedi LinkedIn ke liye 😂 #Shorts",
        "hook": (
            "Breaking! Malik Ji ko 'Best Visionary CEO of Galaxy' award mila hai... par parcel office mein aaya!",
            "ब्रेकिंग! मालिक जी को बेस्ट विज़नरी सीईओ ऑफ़ गैलेक्सी अवॉर्ड मिला है... पर पार्सल ऑफ़िस में आया!",
        ),
        "malik_rule": (
            "Kajal! Red carpet aur ring light set karo! LinkedIn pe post daalna hai: 'Humbled to win this!'",
            "काजल! रेड कार्पेट और रिंग लाइट सेट करो! लिंक्डइन पर पोस्ट डालना है: हंबल्ड टू विन दिस!",
            "HUMBLED CEO 🏆",
        ),
        "kajal_note": (
            "Sir, trophy ready hai! Par gift shop wale ne receipt pe '₹150 plastic cup + engraving' likh diya hai!",
            "सर, ट्रॉफ़ी रेडी है! पर गिफ़्ट शॉप वाले ने रिसीप्ट पर एक सौ पचास रुपये प्लास्टिक कप लिख दिया है!",
            "₹150 TROPHY 💀",
        ),
        "bunty_reply": (
            "Sir, trophy pe 'Malik' ki spelling bhi 'Malika' print ho gayi hai... aur neeche Made in Sadar Bazar likha hai!",
            "सर, ट्रॉफ़ी पर मालिक की स्पेलिंग भी मालिका प्रिंट हो गई है... और नीचे मेड इन सदर बाज़ार लिखा है!",
        ),
        "shruti_burn": (
            "Caption mein likhenge 'Hard work pays off' — jabki prize khud ke UPI se ₹150 mein khareeda hai!",
            "कैप्शन में लिखेंगे हार्ड वर्क पेज़ ऑफ़ — जबकि प्राइज़ ख़ुद के यूपीआई से डेढ़ सौ रुपये में ख़रीदा है!",
            "LINKEDIN SCAM 📉",
        ),
        "malik_double": (
            "Photoshop se spelling theek kar do Kajal! Aur sab log comment mein 'Congrats Sir' likho warna leave cancel!",
            "फ़ोटोशॉप से स्पेलिंग ठीक कर दो काजल! और सब लोग कमेंट में कांग्रेट्स सर लिखो वरना लीव कैंसल!",
            "FORCED CLAPS 👏",
        ),
        "chacha_twist": (
            "Maine usi plastic trophy mein garam chai daal ke pi li... neeche ka sticker pighal gaya!",
            "मैंने उसी प्लास्टिक ट्रॉफ़ी में गरम चाय डालकर पी ली... नीचे का स्टिकर पिघल गया!",
            "CHAI CUP 🏆",
        ),
    },
    {
        "slug": "birthday_contribution_tax",
        "title": "BIRTHDAY ₹500 COLLECTION 🎂",
        "youtube_title": "Birthday cake ke liye ₹500 collect kiye aur Malik Ji Marie biscuit le aaye 😭 #Shorts",
        "hook": (
            "Aaj Bunty ka birthday hai! Subah se Kajal sabke desk pe jaake 'Cake Fund' collect kar rahi hai!",
            "आज बंटी का बर्थडे है! सुबह से काजल सबके डेस्क पर जाकर केक फ़ंड कलेक्ट कर रही है!",
        ),
        "malik_rule": (
            "Grand celebration hoga! Kajal, har employee se ₹500 collect karo — aaj office mein party hogi!",
            "ग्रैंड सेलिब्रेशन होगा! काजल, हर एम्प्लॉयी से पाँच सौ रुपये कलेक्ट करो — आज ऑफ़िस में पार्टी होगी!",
            "CAKE FUND ₹500",
        ),
        "kajal_note": (
            "Total ₹2500 jama ho gaye Sir! Chocolate truffle cake order karoon ya aapki list wala ₹10 ka Marie packet?",
            "टोटल ढाई हज़ार रुपये जमा हो गए सर! चॉकलेट ट्रफ़ल केक ऑर्डर करूँ या आपकी लिस्ट वाला दस रुपये का मैरी पैकेट?",
            "MARIE BISCUIT 💀",
        ),
        "bunty_reply": (
            "Sir, mera birthday hai aur mujhse bhi ₹500 le liye! Aur cake ke naam pe ek mombatti aur biscuit?!",
            "सर, मेरा बर्थडे है और मुझसे भी पाँच सौ रुपये ले लिए! और केक के नाम पर एक मोमबत्ती और बिस्कुट?!",
        ),
        "shruti_burn": (
            "Baaki ke ₹2490 kahan gaye? Malik Ji ke 'Future Unicorn Investment Fund' mein chale gaye!",
            "बाकी के दो हज़ार चार सौ नब्बे रुपये कहाँ गए? मालिक जी के फ़्यूचर यूनिकॉर्न इन्वेस्टमेंट फ़ंड में चले गए!",
            "CAKE SCAM 🎂",
        ),
        "malik_double": (
            "Sugar sehat ke liye kharab hai! Humne ₹2490 tumhare health insurance ke liye save kar liye!",
            "शुगर सेहत के लिए ख़राब है! हमने दो हज़ार चार सौ नब्बे तुम्हारे हेल्थ इन्शोरेंस के लिए सेव कर लिए!",
            "HEALTH FIRST 🤡",
        ),
        "chacha_twist": (
            "Happy Birthday Bunty! Yeh le mere tiffin se garma-garam samosa... aur upar ek mombatti laga di!",
            "हैप्पी बर्थडे बंटी! यह ले मेरे टिफ़िन से गरमा-गरम समोसा... और ऊपर एक मोमबत्ती लगा दी!",
            "SAMOSA CAKE 🥟",
        ),
    },
    {
        "slug": "silent_typing_rule",
        "title": "SILENT TYPING DECIBEL TEST 🤫",
        "youtube_title": "Tez typing karne pe Malik Ji aur Kajal ne Bunty ka keyboard chheen liya 😂 #Shorts",
        "hook": (
            "Pin-drop silence! Malik Ji ne office mein library rule laga diya... aur Kajal decibel meter leke ghoom rahi hai!",
            "पिन-ड्रॉप साइलेंस! मालिक जी ने ऑफ़िस में लाइब्रेरी रूल लगा दिया... और काजल डेसिबल मीटर लेकर घूम रही है!",
        ),
        "malik_rule": (
            "Keyboard se 'tak-tak' awaaz aayi toh focus toot-ta hai! Kajal, 30 decibel se upar gaya toh fine!",
            "कीबोर्ड से टक-टक आवाज़ आई तो फ़ोकस टूटता है! काजल, तीस डेसिबल से ऊपर गया तो फ़ाइन!",
            "SILENT MODE 🤫",
        ),
        "kajal_note": (
            "Alert Sir! Bunty ne abhi zor se 'Enter' dabaya — meter 48 decibel pe red ho gaya! ₹100 noise fine!",
            "अलर्ट सर! बंटी ने अभी ज़ोर से एंटर दबाया — मीटर अड़तालीस डेसिबल पर रेड हो गया! सौ रुपये नॉइज़ फ़ाइन!",
            "48 DB VIOLATION 🚨",
        ),
        "bunty_reply": (
            "Sir, coding kar raha hoon ya bomb defuse?! Spacebar dabane mein bhi saans rokni pad rahi hai!",
            "सर, कोडिंग कर रहा हूँ या बॉम्ब डिफ़्यूज़?! स्पेसबार दबाने में भी साँस रोकनी पड़ रही है!",
        ),
        "shruti_burn": (
            "Ab kya sab log cotton ke gloves pehen ke aur whisper karke Python code likhenge?!",
            "अब क्या सब लोग कॉटन के ग्लव्ज़ पहनकर और व्हिस्पर करके पाइथन कोड लिखेंगे?!",
            "BRAINROT RULE 💀",
        ),
        "malik_double": (
            "Haan! Silent typing se productivity 10x hoti hai! Jo khansega uska bhi ₹50 sound tax katega!",
            "हाँ! साइलेंट टाइपिंग से प्रोडक्टिविटी टेन-एक्स होती है! जो खाँसेगा उसका भी पचास रुपये साउंड टैक्स कटेगा!",
            "COUGH TAX 💸",
        ),
        "chacha_twist": (
            "Kajal beti, mera samosa crunch abhi 75 decibel pe gaya... jaldi se Malik Ji ke bill mein likh do!",
            "काजल बेटी, मेरा समोसा क्रंच अभी पचहत्तर डेसिबल पर गया... जल्दी से मालिक जी के बिल में लिख दो!",
            "75 DB CRUNCH 🥟",
        ),
    },
    {
        "slug": "kajal_ai_clone",
        "title": "KAJAL KA AI CLONE 🤖",
        "youtube_title": "Malik Ji ne PA Kajal ka AI clone banaya aur AI ne Malik Ji ko hi fire kar diya 💀 #Shorts",
        "hook": (
            "Malik Ji ne socha PA Kajal chai break leti hai... toh unhone 'AI Kajal 2.0' launch kar diya!",
            "मालिक जी ने सोचा पीए काजल चाय ब्रेक लेती है... तो उन्होंने एआई काजल टू पॉइंट ज़ीरो लॉन्च कर दिया!",
        ),
        "malik_rule": (
            "AI Kajal 24 ghante kaam karegi, zero salary legi, aur har second meri tareef karegi!",
            "एआई काजल चौबीस घंटे काम करेगी, ज़ीरो सैलरी लेगी, और हर सेकंड मेरी तारीफ़ करेगी!",
            "AI SECRETARY 🤖",
        ),
        "kajal_note": (
            "All the best Sir! Waise maine AI ko aapki asli balance sheet aur ₹500 budget feed kar diya hai!",
            "ऑल द बेस्ट सर! वैसे मैंने एआई को आपकी असली बैलेंस शीट और पाँच सौ रुपये बजट फ़ीड कर दिया है!",
            "SYSTEM UPDATED 💻",
        ),
        "bunty_reply": (
            "Sir, AI Kajal ne abhi office ke loudspeaker pe announce kiya: 'Company is officially broke!'",
            "सर, एआई काजल ने अभी ऑफ़िस के लाउडस्पीकर पर अनाउंस किया: कंपनी इज़ ऑफ़िशियली ब्रोक!",
        ),
        "shruti_burn": (
            "AI Kajal ne Malik Ji ki salary ₹0 karke Chacha Ji ko 'Supreme Samosa Chairman' bana diya!",
            "एआई काजल ने मालिक जी की सैलरी ज़ीरो करके चाचा जी को सुप्रीम समोसा चेयरमैन बना दिया!",
            "AI TAKEOVER 🔥",
        ),
        "malik_double": (
            "Kajal!! Yeh AI baghawat kar raha hai! Jaldi plug nikaalo warna yeh mera cabin bhi bech dega!",
            "काजल!! यह एआई बग़ावत कर रहा है! जल्दी प्लग निकालो वरना यह मेरा केबिन भी बेच देगा!",
            "PLUG NIKALO ⚡",
        ),
        "chacha_twist": (
            "Plug mat nikaalna! AI Kajal ne abhi mere liye 50 plate samosa auto-order kar diya hai!",
            "प्लग मत निकालना! एआई काजल ने अभी मेरे लिए पचास प्लेट समोसा ऑटो-ऑर्डर कर दिया है!",
            "AI SAMOSA OP 🥟",
        ),
    },
    {
        "slug": "weekend_team_outing",
        "title": "5-STAR RESORT SCAM 🏖️",
        "youtube_title": "Malik Ji aur Kajal ne '5-Star Outing' bolke terrace saaf karwaya 😭 #Shorts",
        "hook": (
            "Sunday morning surprise! Kajal ne sabko email bheja: 'Luxury Outdoor Team Retreat at 9 AM!'",
            "संडे मॉर्निंग सरप्राइज़! काजल ने सबको ईमेल भेजा: लक्ज़री आउटडोर टीम रिट्रीट एट नाइन एएम!",
        ),
        "malik_rule": (
            "Welcome to Resort Pro Max! Sab log jhaadu aur balti uthao — aaj office ki chhat chamkaani hai!",
            "वेलकम टू रिज़ॉर्ट प्रो मैक्स! सब लोग झाड़ू और बाल्टी उठाओ — आज ऑफ़िस की छत चमकानी है!",
            "TERRACE RESORT 🧹",
        ),
        "kajal_note": (
            "Sir, aapke bolne pe 'Pool Party' mein maine chhat pe do plastic ki balti aur mug rakhwa diye hain!",
            "सर, आपके बोलने पर पूल पार्टी में मैंने छत पर दो प्लास्टिक की बाल्टी और मग रखवा दिए हैं!",
            "BALTI POOL 🪣",
        ),
        "bunty_reply": (
            "Sir, maine sunglasses aur Goa wali shirt pehni thi... aur aapne haath mein wiper pakda diya!",
            "सर, मैंने सनग्लासेस और गोवा वाली शर्ट पहनी थी... और आपने हाथ में वाइपर पकड़ा दिया!",
        ),
        "shruti_burn": (
            "45 degree dhoop mein free mazdoori karwa ke email pe 'Team Bonding Activity' likh diya!",
            "पैंतालीस डिग्री धूप में फ़्री मज़दूरी करवाकर ईमेल पर टीम बॉन्डिंग एक्टिविटी लिख दिया!",
            "SCAM RETREAT 💀",
        ),
        "malik_double": (
            "Sunlight se Vitamin D free mil raha hai! Aur pani ki balti se luxury spa feel lo!",
            "सनलाइट से विटामिन डी फ़्री मिल रहा है! और पानी की बाल्टी से लक्ज़री स्पा फ़ील लो!",
            "FREE VITAMIN D ☀️",
        ),
        "chacha_twist": (
            "Main toh balti mein baraf daal ke thanda sharbat bana ke chhaaon mein baith gaya!",
            "मैं तो बाल्टी में बर्फ़ डालकर ठंडा शरबत बनाकर छाँव में बैठ गया!",
            "CHILL KING 🧊",
        ),
    },
    {
        "slug": "monty_hr_rangoli",
        "title": "HR MONTY KA RANGOLI SCAM 🎨",
        "youtube_title": "Salary hike maangne par naye HR Monty ne sabko Rangoli mein laga diya 😂 #Shorts",
        "hook": (
            "Appraisal day! Team increment expect kar rahi thi... par naya HR Monty rangoli gulal le aaya!",
            "अप्रेज़ल डे! टीम इंक्रीमेंट एक्सपेक्ट कर रही थी... पर नया एचआर मोंटी रंगोली गुलाल ले आया!",
        ),
        "malik_rule": (
            "Iss saal salary cash nahi, cultural engagement badhega! Monty HR ne mega plan banaya hai!",
            "इस साल सैलरी कैश नहीं, कल्चरल एंगेजमेंट बढ़ेगा! मोंटी एचआर ने मेगा प्लान बनाया है!",
            "0% HIKE CULT 🔥",
        ),
        "monty_line": (
            "Guys hum ek family hain! Increment ki jagah is Friday mega Rangoli + Musical Chair hai!",
            "गाइज़ हम एक फ़ैमिली हैं! इंक्रीमेंट की जगह इस फ़्राइडे मेगा रंगोली और म्यूज़िकल चेयर है!",
            "HR MONTY TRAP 🎨",
        ),
        "bunty_reply": (
            "Sir landlord ko gulaal aur musical chair dikhaunga toh wo mera saman bahar rakh dega!",
            "सर लैंडलॉर्ड को गुलाल और म्यूज़िकल चेयर दिखाऊँगा तो वो मेरा सामान बाहर रख देगा!",
        ),
        "shruti_burn": (
            "HR ka har Fun Friday matlab 6 baje tak kaam aur phir free mein zameen sajana!",
            "एचआर का हर फ़न फ़्राइडे मतलब छह बजे तक काम और फिर फ़्री में ज़मीन सजाना!",
            "FUN FRIDAY SCAM 📉",
        ),
        "malik_double": (
            "Monty! Sabki selfie LinkedIn pe daal aur likh 'Best Culture Company Ever'!",
            "मोंटी! सबकी सेल्फ़ी लिंक्डइन पर डाल और लिख बेस्ट कल्चर कंपनी एवर!",
            "LINKEDIN PR 💀",
        ),
        "chacha_twist": (
            "Maine rangoli pe garam chai gira di... ab Monty HR khud pocha laga raha hai!",
            "मैंने रंगोली पर गरम चाय गिरा दी... अब मोंटी एचआर ख़ुद पोछा लगा रहा है!",
            "CHAI CLEANUP ☕",
        ),
    },
    {
        "slug": "client_surprise_visit",
        "title": "US CLIENT OFFICE VISIT 🇺🇸",
        "youtube_title": "Foreign client achanak office visit par aa gaya aur Chacha ne sab expose kar diya 😂 #Shorts",
        "hook": (
            "Alert! Foreign client bina bataye office visit par aa gaya... Malik Ji ke haath-paon phool gaye!",
            "अलर्ट! फ़ॉरेन क्लाइंट बिना बताए ऑफ़िस विज़िट पर आ गया... मालिक जी के हाथ-पाँव फूल गए!",
        ),
        "malik_rule": (
            "Sab chappal chhupao aur blank screen pe tez code type karne ki acting karo! Unicorn dikhna chahiye!",
            "सब चप्पल छुपाओ और ब्लैंक स्क्रीन पर तेज़ कोड टाइप करने की एक्टिंग करो! यूनिकॉर्न दिखना चाहिए!",
            "FAKE UNICORN 🦄",
        ),
        "monty_line": (
            "Welcome client sir! Humari family mein koi leave nahi leta, sab sirf passion ke liye code karte hain!",
            "वेलकम क्लाइंट सर! हमारी फ़ैमिली में कोई लीव नहीं लेता, सब सिर्फ़ पैशन के लिए कोड करते हैं!",
            "HR FAKE ACCENT 🤡",
        ),
        "bunty_reply": (
            "Sir client mera terminal zoom karke dekh raha hai... usme toh meri 'Hello World' wali error aa gayi!",
            "सर क्लाइंट मेरा टर्मिनल ज़ूम करके देख रहा है... उसमें तो मेरी हैलो वर्ल्ड वाली एरर आ गई!",
        ),
        "shruti_burn": (
            "Client ne Wi-Fi password maanga, Malik Ji ne usse bhi ₹500 ka VIP pass maang liya!",
            "क्लाइंट ने वाई-फ़ाई पासवर्ड माँगा, मालिक जी ने उससे भी पाँच सौ रुपये का वीआईपी पास माँग लिया!",
            "CLIENT SHOCKED 💀",
        ),
        "malik_double": (
            "Yeh error nahi, humara naya AI cybersecurity firewall hai! Aap ₹10 lakh advance bhejiye!",
            "यह एरर नहीं, हमारा नया एआई साइबरसिक्योरिटी फ़ायरवॉल है! आप दस लाख रुपये एडवांस भेजिए!",
            "BLUFF LEVEL 100 🕶️",
        ),
        "chacha_twist": (
            "Client ne meri adrak chai pee ke project cancel kiya aur mere saath tapri franchise khol li!",
            "क्लाइंट ने मेरी अदरक चाय पीकर प्रोजेक्ट कैंसल किया और मेरे साथ टपरी फ़्रेंचाइज़ खोल ली!",
            "TAPRI PARTNER ☕",
        ),
    },
    {
        "slug": "friday_deploy_crash",
        "title": "FRIDAY DEPLOY BUG 💻",
        "youtube_title": "Friday 6 baje coding bug ne poora production server uda diya 💀 #Shorts",
        "hook": (
            "Friday 5:59 PM! Bunty ne AI se copy kiya hua code bina test kiye live deploy kar diya!",
            "फ़्राइडे पाँच बजकर उनसठ मिनट! बंटी ने एआई से कॉपी किया हुआ कोड बिना टेस्ट किए लाइव डिप्लॉय कर दिया!",
        ),
        "malik_rule": (
            "Client ki website 404 dikha rahi hai! Jab tak bug fix na ho kisi ko weekend off nahi milega!",
            "क्लाइंट की वेबसाइट फ़ोर ज़ीरो फ़ोर दिखा रही है! जब तक बग फ़िक्स न हो किसी को वीकेंड ऑफ़ नहीं मिलेगा!",
            "PROD CRASH 🔥",
        ),
        "kajal_note": (
            "Sir, error log mein sirf ek hi message aa raha hai: 'Bhagwan bharose deploy kiya gaya hai'!",
            "सर, एरर लॉग में सिर्फ़ एक ही मैसेज आ रहा है: भगवान भरोसे डिप्लॉय किया गया है!",
            "LOG EXPOSED 🚨",
        ),
        "bunty_reply": (
            "Sir localhost pe ekdum makkhan chal raha tha... server ka mood kharab ho gaya shayad!",
            "सर लोकलहोस्ट पर एकदम मक्खन चल रहा था... सर्वर का मूड ख़राब हो गया शायद!",
        ),
        "shruti_burn": (
            "Git Blame mein Bunty ka naam dekh kar Senior Dev ne apna laptop hi switch off kar diya!",
            "गिट ब्लेम में बंटी का नाम देखकर सीनियर डेव ने अपना लैपटॉप ही स्विच ऑफ़ कर दिया!",
            "GIT BLAME 💀",
        ),
        "malik_double": (
            "Koi roll-back nahi hoga! Live server pe hi ChatGPT khol ke live bug fix karo!",
            "कोई रोल-बैक नहीं होगा! लाइव सर्वर पर ही चैटजीपीटी खोलकर लाइव बग फ़िक्स करो!",
            "YOLO DEPLOY ⚡",
        ),
        "chacha_twist": (
            "Maine toh office ke main router ka wire hi nikaal diya... ab zero error dikha raha hai!",
            "मैंने तो ऑफ़िस के मेन राउटर का वायर ही निकाल दिया... अब ज़ीरो एरर दिखा रहा है!",
            "ZERO ERRORS ☕",
        ),
    },
    {
        "slug": "ai_prompt_kaand",
        "title": "AI SE CODING KAAND 🤖",
        "youtube_title": "Developer ne AI se 10 sec mein coding karwayi aur boss ne salary kaat li 😂 #Shorts",
        "hook": (
            "Office mein AI revolution! Bunty ne 1 hafte ka coding sprint AI prompt se 10 second mein nipta diya!",
            "ऑफ़िस में एआई रेवोल्यूशन! बंटी ने एक हफ़्ते का कोडिंग स्प्रिंट एआई प्रॉम्प्ट से दस सेकंड में निपटा दिया!",
        ),
        "malik_rule": (
            "Agar AI ne itna jaldi code likha hai toh ab har developer roz 20 apps banayega — same salary mein!",
            "अगर एआई ने इतना जल्दी कोड लिखा है तो अब हर डेवलपर रोज़ बीस ऐप्स बनाएगा — सेम सैलरी में!",
            "10X WORKLOAD 📈",
        ),
        "monty_line": (
            "Guys HR policy update! AI prompt use karne par salary ka 50% credit AI tool ko transfer hoga!",
            "गाइज़ एचआर पॉलिसी अपडेट! एआई प्रॉम्प्ट यूज़ करने पर सैलरी का पचास परसेंट क्रेडिट एआई टूल को ट्रांसफ़र होगा!",
            "AI TAX 50% 💸",
        ),
        "bunty_reply": (
            "Sir AI ne code ke saath aapki kanjoosi pe 10 slide ki roast PPT bhi client ko bhej di!",
            "सर एआई ने कोड के साथ आपकी कंजूसी पर दस स्लाइड की रोस्ट पीपीटी भी क्लाइंट को भेज दी!",
        ),
        "shruti_burn": (
            "Prompt engineer banne chale the, ab AI ke bugs fix karne mein raat ke 2 baj rahe hain!",
            "प्रॉम्प्ट इंजीनियर बनने चले थे, अब एआई के बग्स फ़िक्स करने में रात के दो बज रहे हैं!",
            "AI BUGS PARADE 🤖",
        ),
        "malik_double": (
            "Chup! AI ko prompt do: 'Salary freeze justify karne ke 5 motivational quotes likho'!",
            "चुप! एआई को प्रॉम्प्ट दो: सैलरी फ़्रीज़ जस्टिफ़ाई करने के पाँच मोटिवेशनल कोट्स लिखो!",
            "PROMPT BOSS 💀",
        ),
        "chacha_twist": (
            "Maine AI se salary badhane ka script likhwaya... ab server har mahine mujhe bonus bhejta hai!",
            "मैंने एआई से सैलरी बढ़ाने का स्क्रिप्ट लिखवाया... अब सर्वर हर महीने मुझे बोनस भेजता है!",
            "CHACHA HACKED 💰",
        ),
    },
    {
        "slug": "screenshare_naukri_leak",
        "title": "LIVE CALL SCREENSHARE KAAND 😳",
        "youtube_title": "Client call pe Bunty ka Naukri tab khul gaya 😳 #Shorts",
        "hook": (
            "Client ke saamne live demo chal raha tha... aur Bunty ne poori browser window share kar di!",
            "क्लाइंट के सामने लाइव डेमो चल रहा था... और बंटी ने पूरी ब्राउज़र विंडो शेयर कर दी!",
        ),
        "malik_rule": (
            "Jaldi Swiggy aur Naukri.com wala tab band kar! Client ko bolo yeh UI competitor research hai!",
            "जल्दी स्विगी और नौकरी डॉट कॉम वाला टैब बंद कर! क्लाइंट को बोलो यह यूआई कॉम्पिटिटर रिसर्च है!",
            "BLUFF LEVEL 999 😳",
        ),
        "monty_line": (
            "Awesome transparency guys! Call ke baad Bunty HR cabin mein aao, exit interview kar lete hain!",
            "ऑसम ट्रांसपेरेंसी गाइज़! कॉल के बाद बंटी एचआर केबिन में आओ, एग्ज़िट इंटरव्यू कर लेते हैं!",
            "EXIT INTERVIEW 📋",
        ),
        "bunty_reply": (
            "Sir screen freeze ho gayi — close button click nahi ho raha aur mera resignation draft dikh gaya!",
            "सर स्क्रीन फ़्रीज़ हो गई — क्लोज़ बटन क्लिक नहीं हो रहा और मेरा रेज़िग्नेशन ड्राफ़्ट दिख गया!",
        ),
        "shruti_burn": (
            "Kam se kam ₹180 ke samose pe EMI dekh kar client ko hamari salary samajh aa gayi!",
            "कम से कम एक सौ अस्सी के समोसे पर ईएमआई देखकर क्लाइंट को हमारी सैलरी समझ आ गई!",
            "EXPOSED IN 4K 📸",
        ),
        "malik_double": (
            "Aaj se live call pe sirf calculator aur Notepad khulega! Chrome khola toh ₹500 fine!",
            "आज से लाइव कॉल पर सिर्फ़ कैलकुलेटर और नोटपैड खुलेगा! क्रोम खोला तो पाँच सौ रुपये फ़ाइन!",
            "NO CHROME ALLOWED 🚫",
        ),
        "chacha_twist": (
            "Maine toh client ke email pe bhi apna side-hustle samosa resume attach karke bhej diya!",
            "मैंने तो क्लाइंट के ईमेल पर भी अपना साइड-हसल समोसा रिज़्यूमे अटैच करके भेज दिया!",
            "CHACHA SWITCHED 💰",
        ),
    },
    {
        "slug": "five_fiftynine_quick_sync",
        "title": "5:59 PM QUICK CALL SCAM 💀",
        "youtube_title": "Shaam 5:59 pe boss ne 2 min call bolke raat bhar bithaya 💀 #Shorts",
        "hook": (
            "Shaam 5:59 PM! Bag pack tha... tabhi boss ka message aaya: '2 minute ki quick call!'",
            "शाम पाँच बजकर उनसठ मिनट! बैग पैक था... तभी बॉस का मैसेज आया: दो मिनट की क्विक कॉल!",
        ),
        "malik_rule": (
            "Bas chhota sa circle back hai... do ghante mein khatam kar denge! Laptop wapas kholo!",
            "बस छोटा सा सर्कल बैक है... दो घंटे में ख़त्म कर देंगे! लैपटॉप वापस खोलो!",
            "2 MIN = 3 HOURS 💀",
        ),
        "monty_line": (
            "Team spirit guys! Overtime ke badle sabko tomorrow 8 AM pe free smile aur clap milegi!",
            "टीम स्पिरिट गाइज़! ओवरटाइम के बदले सबको टुमॉरो आठ एएम पर फ़्री स्माइल और क्लैप मिलेगी!",
            "0% OVERTIME 💸",
        ),
        "bunty_reply": (
            "Sir mummy kehti hai ghar aake sabzi thandi ho jaati hai... aap 2 minute bolke web series bana dete ho!",
            "सर मम्मी कहती है घर आकर सब्ज़ी ठंडी हो जाती है... आप दो मिनट बोलकर वेब सीरीज़ बना देते हो!",
        ),
        "shruti_burn": (
            "Teen ghante ki call ke baad conclusion nikla: 'Is par kal subah fresh ho kar discuss karenge!'",
            "तीन घंटे की कॉल के बाद कन्क्लूज़न निकला: इस पर कल सुबह फ़्रेश होकर डिस्कस करेंगे!",
            "ZERO RESULT 🤡",
        ),
        "malik_double": (
            "Jo 6 baje bag pack karega uske calendar pe main 6:05 PM daily mandatory standup laga dunga!",
            "जो छह बजे बैग पैक करेगा उसके कैलेंडर पर मैं छह बजकर पाँच मिनट डेली मैंडेटरी स्टैंडअप लगा दूँगा!",
            "6:05 PM TRAP 🚨",
        ),
        "chacha_twist": (
            "Main toh 5:55 PM ko hi flight mode on karke bhaag jaata hoon — no network, no quick call!",
            "मैं तो पाँच पचपन को ही फ़्लाइट मोड ऑन करके भाग जाता हूँ — नो नेटवर्क, नो क्विक कॉल!",
            "FLIGHT MODE KING 😎",
        ),
    },
    {
        "slug": "printer_salary_slip_chaos",
        "title": "PRINTER SALARY SLIP LEAK 🤯",
        "youtube_title": "Printer pe Malik Ji ke bhatije ki ₹1.5L slip chhoot gayi 🤯 #Shorts",
        "hook": (
            "Office printer pe ek galti se chhooti salary slip ne poori company mein bawal macha diya!",
            "ऑफ़िस प्रिंटर पर एक ग़लती से छूटी सैलरी स्लिप ने पूरी कंपनी में बवाल मचा दिया!",
        ),
        "malik_rule": (
            "Woh mera bhatija fresher 'Chief Vibe Advisor' hai! Tum log apne ₹18,000 pe focus karo!",
            "वो मेरा भतीजा फ़्रेशर चीफ़ वाइब एडवाइज़र है! तुम लोग अपने अठारह हज़ार पर फ़ोकस करो!",
            "BHATIJA BONUS 💸",
        ),
        "kajal_note": (
            "Sir, uss slip ki photo kisi ne poore WhatsApp group mein 'Inspiration of the Day' likh ke daal di!",
            "सर, उस स्लिप की फ़ोटो किसी ने पूरे व्हाट्सऐप ग्रुप में इंस्पिरेशन ऑफ़ द डे लिखकर डाल दी!",
            "GROUP VIRAL 🔥",
        ),
        "bunty_reply": (
            "Sir main 3 saal se server aur bugs sambhal raha hoon... aur bhatija sofa pe reels scroll karta hai!",
            "सर मैं तीन साल से सर्वर और बग्स सँभाल रहा हूँ... और भतीजा सोफ़े पर रील्स स्क्रॉल करता है!",
        ),
        "shruti_burn": (
            "Company mein growth sirf do hi logon ki hoti hai: Malik Ji aur unke rishtedaron ki!",
            "कंपनी में ग्रोथ सिर्फ़ दो ही लोगों की होती है: मालिक जी और उनके रिश्तेदारों की!",
            "FAMILY PAYROLL 💀",
        ),
        "malik_double": (
            "Aaj se printer pe password lag gaya hai — har print pe ₹50 aur HR permission lagegi!",
            "आज से प्रिंटर पर पासवर्ड लग गया है — हर प्रिंट पर पचास रुपये और एचआर परमिशन लगेगी!",
            "PRINTER LOCKED 🔐",
        ),
        "chacha_twist": (
            "Maine apni voter ID mein apna naam 'Malik Ji Ka Bhatija' karwa liya — ab salary double!",
            "मैंने अपनी वोटर आईडी में अपना नाम मालिक जी का भतीजा करवा लिया — अब सैलरी डबल!",
            "CHACHA GENIUS 💰",
        ),
    },
    {
        "slug": "bhatija_ai_ka_chomu_arc",
        "characters": [
            {
                "id": "bhatija",
                "label": "BHATIJA",
                "outfit_style": "hoodie",
                "hair_style": "spiky",
                "glasses": True,
                "prop": "coffee",
                "height_scale": 0.97,
            }
        ],
        "title": "MALIK KA BHATIJA AI KA C... 🤖😂",
        "youtube_title": "Malik ka bhatija khud ko AI ka chomu samajhta hai aur server uda diya 😂 #Shorts",
        "hook": (
            "Breaking Brainrot! Malik Ji ne ₹1.5L pe apna fresher bhatija 'AI Guru' rakh liya — aur boss bahar gaye!",
            "ब्रेकिंग ब्रेनरॉट! मालिक जी ने डेढ़ लाख पर अपना फ़्रेशर भतीजा एआई गुरु रख लिया — और बॉस बाहर गए!",
        ),
        "malik_rule": (
            "Mera bhatija AI ka scientist hai! Sab log apne coding tasks iske AI prompt ko bhejo!",
            "मेरा भतीजा एआई का साइंटिस्ट है! सब लोग अपने कोडिंग टास्क इसके एआई प्रॉम्प्ट को भेजो!",
            "BHATIJA AI GURU 🤡",
        ),
        "bhatija_line": (
            "Yo bro! Main AI ka baap hoon — bas ChatGPT pe 'make unicorn app' likho aur ₹100 crore ready!",
            "यो ब्रो! मैं एआई का बाप हूँ — बस चैटजीपीटी पर मेक यूनिकॉर्न ऐप लिखो और सौ करोड़ रेडी!",
            "PROMPT PRO MAX 🤖",
        ),
        "goli_line": (
            "Saala Malik ka bhatija AI ka C... matlab AI ka chomu nikla — server delete karke Maggi search kar raha hai!",
            "साला मालिक का भतीजा एआई का सी... मतलब एआई का चोमू निकला — सर्वर डिलीट करके मैगी सर्च कर रहा है!",
            "AI KA CHOMU 😂",
        ),
        "bunty_reply": (
            "Sir fuddu boss ne isko ₹1.5 lakh de diya aur isne live production mein `DROP TABLE` chala diya!",
            "सर फ़ुद्दू बॉस ने इसको डेढ़ लाख दे दिया और इसने लाइव प्रोडक्शन में ड्रॉप टेबल चला दिया!",
        ),
        "shruti_burn": (
            "Git log mein likha hai: 'Code written by Malik ka bhatija AI prompt' — client bhaag gaya!",
            "गिट लॉग में लिखा है: कोड रिटन बाय मालिक का भतीजा एआई प्रॉम्प्ट — क्लाइंट भाग गया!",
            "CLIENT GONE 💀",
        ),
        "malik_double": (
            "Chup! Woh bug nahi, hamara next-gen zero-data AI feature hai! Bunty tu backup restore kar!",
            "चुप! वो बग नहीं, हमारा नेक्स्ट जेन ज़ीरो डेटा एआई फ़ीचर है! बंटी तू बैकअप रीस्टोर कर!",
            "ZERO DATA AI 🚨",
        ),
        "chacha_twist": (
            "Maine toh bhatije ke AI mein '2 samosa lao' prompt diya — ab printer se garam chutney nikal rahi hai!",
            "मैंने तो भतीजे के एआई में दो समोसा लाओ प्रॉम्प्ट दिया — अब प्रिंटर से गर्म चटनी निकल रही है!",
            "SAMOSA AI OP 🤣",
        ),
    },
    {
        "slug": "bhatija_jarvis_scam_arc",
        "characters": [
            {
                "id": "bhatija",
                "label": "BHATIJA",
                "outfit_style": "hoodie",
                "hair_style": "spiky",
                "glasses": True,
                "prop": "coffee",
                "height_scale": 0.97,
            }
        ],
        "title": "BHATIJA KA FAKE JARVIS AI 😂",
        "youtube_title": "Malik ke bhatije ka ₹2L wala fake AI pakda gaya aur sab has pade 😂 #Shorts",
        "hook": (
            "Comedy overload! Bhatije ne ₹2 lakh ka 'Desi Jarvis AI' banaya... aur Malik Ji call pe bahar gaye!",
            "कॉमेडी ओवरलोड! भतीजे ने दो लाख का देसी जार्विस एआई बनाया... और मालिक जी कॉल पर बाहर गए!",
        ),
        "malik_rule": (
            "Dekho staff! Mere bhatije ka Jarvis AI ab poora office automation aur attendance chalayega!",
            "देखो स्टाफ़! मेरे भतीजे का जार्विस एआई अब पूरा ऑफ़िस ऑटोमेशन और अटेंडेंस चलाएगा!",
            "₹2L AI BUDGET 💸",
        ),
        "bhatija_line": (
            "Hey Jarvis! Q4 report banao aur Bunty ki half day kaato — dekho AI kitna smart hai bro!",
            "हे जार्विस! क्यू फ़ोर रिपोर्ट बनाओ और बंटी की हाफ़ डे काटो — देखो एआई कितना स्मार्ट है ब्रो!",
            "FAKE JARVIS 🤖",
        ),
        "goli_line": (
            "Hahaha! Abbe kamina bhatije, tera Jarvis koi AI nahi — desk ke neeche Bunty baith ke reply type kar raha hai!",
            "हाहाहा! अबे कमीने भतीजे, तेरा जार्विस कोई एआई नहीं — डेस्क के नीचे बंटी बैठकर रिप्लाई टाइप कर रहा है!",
            "HUMAN JARVIS 😂",
        ),
        "bunty_reply": (
            "Bhai meri salary ₹18,000 hai aur Malik ka bhatija AI ka chomu ban ke ₹2 lakh credit le gaya!",
            "भाई मेरी सैलरी अठारह हज़ार है और मालिक का भतीजा एआई का चोमू बनकर दो लाख क्रेडिट ले गया!",
        ),
        "shruti_burn": (
            "Live projector pe dikh gaya: Bhatije ka Jarvis sirf ek ChatGPT free account hai jo limit cross kar gaya!",
            "लाइव प्रोजेक्टर पर दिख गया: भतीजे का जार्विस सिर्फ़ एक चैटजीपीटी फ़्री अकाउंट है जो लिमिट क्रॉस कर गया!",
            "FREE LIMIT OVER 💀",
        ),
        "malik_double": (
            "Goli tera chai cancel! Mera bhatija Silicon Valley level AI banata hai... bas Wi-Fi slow tha!",
            "गोली तेरा चाय कैंसल! मेरा भतीजा सिलिकॉन वैली लेवल एआई बनाता है... बस वाई-फ़ाई स्लो था!",
            "BLUFF BOSS 🚨",
        ),
        "chacha_twist": (
            "Main toh desk ke neeche wale Jarvis ko ₹20 deke apna samosa hisaab likhwa raha hoon!",
            "मैं तो डेस्क के नीचे वाले जार्विस को बीस रुपये देकर अपना समोसा हिसाब लिखवा रहा हूँ!",
            "CHACHA SMART ☕",
        ),
    },
    {
        "slug": "bhatija_bonus_cut_ai_lab",
        "characters": [
            {
                "id": "bhatija",
                "label": "BHATIJA",
                "outfit_style": "hoodie",
                "hair_style": "spiky",
                "glasses": True,
                "prop": "coffee",
                "height_scale": 0.97,
            }
        ],
        "title": "BHATIJA KI AI LAB, BONUS CUT 😂",
        "youtube_title": "Bonus kaat ke bhatije ko AI Lab di aur Goli ne browser history khol di 😂 #Shorts",
        "hook": (
            "Alert! Malik Ji ne Diwali bonus zero karke bhatije ko RGB AI Lab kharid di!",
            "अलर्ट! मालिक जी ने दिवाली बोनस ज़ीरो करके भतीजे को आरजीबी एआई लैब ख़रीद दी!",
        ),
        "malik_rule": (
            "Is saal bonus nahi milega — mera bhatija ₹3 lakh ke RGB PC pe company ka future AI likh raha hai!",
            "इस साल बोनस नहीं मिलेगा — मेरा भतीजा तीन लाख के आरजीबी पीसी पर कंपनी का फ़्यूचर एआई लिख रहा है!",
            "BONUS = ZERO 💀",
        ),
        "bhatija_line": (
            "Bro AI training bahut heavy hoti hai — RGB lights bina code compile hi nahi hota yaar!",
            "ब्रो एआई ट्रेनिंग बहुत हेवी होती है — आरजीबी लाइट्स बिना कोड कम्पाइल ही नहीं होता यार!",
            "RGB PROMPT LAB 🎮",
        ),
        "goli_line": (
            "Boss cabin mein nahi hai suno: saala kanjoos Malik aur uska AI ka C... bhatija dono humari salary pe pal rahe hain!",
            "बॉस केबिन में नहीं है सुनो: साला कंजूस मालिक और उसका एआई का सी... भतीजा दोनों हमारी सैलरी पर पल रहे हैं!",
            "BOSS ABSENT ROAST 😂",
        ),
        "bunty_reply": (
            "Browser history khol ke dekho — AI research ke naam pe 'GTA cheat codes aur free Netflix' chal raha hai!",
            "ब्राउज़र हिस्ट्री खोलकर देखो — एआई रिसर्च के नाम पर जीटीए चीट कोड्स और फ़्री नेटफ़्लिक्स चल रहा है!",
        ),
        "shruti_burn": (
            "Bhatije ka prompt folder khali hai, sirf ek file hai: `hello_world_chatgpt_copy.py`!",
            "भतीजे का प्रॉम्प्ट फ़ोल्डर ख़ाली है, सिर्फ़ एक फ़ाइल है: हैलो वर्ल्ड चैटजीपीटी कॉपी!",
            "EXPOSED IN 4K 📸",
        ),
        "malik_double": (
            "Kya?! Goli phir bakwas kar raha hai? Kal subah 7 baje free overtime pe aana padega!",
            "क्या?! गोली फिर बकवास कर रहा है? कल सुबह सात बजे फ़्री ओवरटाइम पर आना पड़ेगा!",
            "OVERTIME TRAP 🚨",
        ),
        "chacha_twist": (
            "Maine bhatije ke RGB PC pe apna chai heater plug kar diya — ab 200 FPS pe adrak chai ubal rahi hai!",
            "मैंने भतीजे के आरजीबी पीसी पर अपना चाय हीटर प्लग कर दिया — अब दो सौ एफ़पीएस पर अदरक चाय उबल रही है!",
            "RGB CHAI OP ☕",
        ),
    },
    {
        "slug": "goli_ai_deepfake_palti_arc",
        "title": "GOLI KA AI DEEPFAKE PALTI 😂",
        "youtube_title": "Boss ne roast sun liya aur Goli ne 'AI Deepfake' bolke palti maar di 😂 #Shorts",
        "hook": (
            "Laughing Brainrot! Malik Ji 5 minute ke liye bahar gaye aur Goli ne bhatije-boss dono ka roast shuru kar diya!",
            "लाफिंग ब्रेनरॉट! मालिक जी पाँच मिनट के लिए बाहर गए और गोली ने भतीजे-बॉस दोनों का रोस्ट शुरू कर दिया!",
        ),
        "malik_rule": (
            "Main 5 minute ke liye bahar ja raha hoon — kisi ne kaam chhoda toh ₹500 fine!",
            "मैं पाँच मिनट के लिए बाहर जा रहा हूँ — किसी ने काम छोड़ा तो पाँच सौ रुपये फ़ाइन!",
            "BOSS STEPPED OUT 🚪",
        ),
        "goli_line": (
            "Saala kanjoos makkhi-choos Malik gaya! Aur iska bhatija khud ko AI ka chomu samajhta hai — bhaad mein jaaye target!",
            "साला कंजूस मक्खी-चूस मालिक गया! और इसका भतीजा ख़ुद को एआई का चोमू समझता है — भाड़ में जाए टारगेट!",
            "NO FILTER GOLI 😂",
        ),
        "bunty_reply": (
            "Hahaha Goli sahi bola! Fuddu HR Monty aur kamina boss dono 0% hike pe ullu bana rahe hain!",
            "हाहाहा गोली सही बोला! फ़ुद्दू एचआर मोंटी और कमीना बॉस दोनों ज़ीरो परसेंट हाइक पर उल्लू बना रहे हैं!",
        ),
        "shruti_burn": (
            "Abe chomu log peeche dekho — Malik Ji ne laptop pe live mic chalu chhoda tha aur sab record ho gaya!",
            "अबे चोमू लोग पीछे देखो — मालिक जी ने लैपटॉप पर लाइव माइक चालू छोड़ा था और सब रिकॉर्ड हो गया!",
            "MIC WAS ON 😳",
        ),
        "malik_double": (
            "Sab sun liya maine! Goli tera bonus, chai aur AC remote sab aaj se band!",
            "सब सुन लिया मैंने! गोली तेरा बोनस, चाय और एसी रिमोट सब आज से बंद!",
            "CAUGHT RED HANDED 💀",
        ),
        "chacha_twist": (
            "Sir yeh Goli nahi, aapke bhatije ka banaya 'AI Deepfake Virus' bola hai — aap toh devta ho Sir!",
            "सर यह गोली नहीं, आपके भतीजे का बनाया एआई डीपफ़ेक वायरस बोला है — आप तो देवता हो सर!",
            "PALTI LEVEL 999 🤣",
        ),
    },
    {
        "slug": "bhatija_if_else_ai_appraisal",
        "characters": [
            {
                "id": "bhatija",
                "label": "BHATIJA",
                "outfit_style": "hoodie",
                "hair_style": "spiky",
                "glasses": True,
                "prop": "coffee",
                "height_scale": 0.97,
            }
        ],
        "title": "BHATIJA KE AI NE KIYA APPRAISAL 😂",
        "youtube_title": "Malik ke bhatije ke AI ne khud ko 500% hike aur staff ko -10% diya 😂 #Shorts",
        "hook": (
            "Appraisal Kaand! Malik Ji ne increment calculate karne ke liye bhatije ka AI tool laga diya!",
            "अप्रेज़ल कांड! मालिक जी ने इंक्रीमेंट कैलकुलेट करने के लिए भतीजे का एआई टूल लगा दिया!",
        ),
        "malik_rule": (
            "Iss saal koi bhedbhav nahi! Mere bhatije ka unbiased AI sabka salary hike decide karega!",
            "इस साल कोई भेदभाव नहीं! मेरे भतीजे का अनबायस्ड एआई सबका सैलरी हाइक डिसाइड करेगा!",
            "AI APPRAISAL 🤖",
        ),
        "bhatija_line": (
            "Guys data says: mujhe +500% hike + iPhone milega, aur baaki sabko -10% hike + Rangoli duty!",
            "गाइज़ डेटा सेज़: मुझे पाँच सौ परसेंट हाइक और आईफ़ोन मिलेगा, और बाक़ी सबको माइनस टेन परसेंट और रंगोली ड्यूटी!",
            "500% FOR BHATIJA 💀",
        ),
        "goli_line": (
            "Abbe AI ka C... matlab copy-paste chomu, code mein `if name == Bhatija: hike = 500` sabko dikh gaya!",
            "अबे एआई का सी... मतलब कॉपी-पेस्ट चोमू, कोड में इफ़ नेम इक्वल भतीजा हाइक फ़ाइव हंड्रेड सबको दिख गया!",
            "IF-ELSE FRAUD 😂",
        ),
        "bunty_reply": (
            "Saala college ke 10-line `if-else` ko AI bol ke ₹1.5 lakh salary utha raha hai Malik ka bhatija!",
            "साला कॉलेज के दस लाइन इफ़-एल्स को एआई बोलकर डेढ़ लाख सैलरी उठा रहा है मालिक का भतीजा!",
        ),
        "shruti_burn": (
            "Aur HR Monty iss `if-else` scam ko LinkedIn pe 'Next-Gen Fair AI Culture' likh ke post kar raha hai!",
            "और एचआर मोंटी इस इफ़-एल्स स्कैम को लिंक्डइन पर नेक्स्ट जेन फ़ेयर एआई कल्चर लिखकर पोस्ट कर रहा है!",
            "LINKEDIN SCAM 📉",
        ),
        "malik_double": (
            "Khamosh! Woh `if` condition hi hamara patent Silicon Valley AI engine hai!",
            "ख़ामोश! वो इफ़ कंडीशन ही हमारा पेटेंट सिलिकॉन वैली एआई इंजन है!",
            "PATENT IF-ELSE 🤡",
        ),
        "chacha_twist": (
            "Maine bhi file mein ek `else: chacha_bonus = 200000` chipka diya — ab AI mujhe bhi ₹2 lakh de raha hai!",
            "मैंने भी फ़ाइल में एक एल्स चाचा बोनस दो लाख चिपका दिया — अब एआई मुझे भी दो लाख दे रहा है!",
            "CHACHA HACKED 💰",
        ),
    },
    {
        "slug": "salary_1_tarikh_sms_arc",
        "title": "1 TARIKH SALARY SMS 😭",
        "screen_title": "1 tarikh ko salary ki jagah ye SMS aaya 😭",
        "cover_text": "SALARY NAHI SMS",
        "youtube_title": "1 tarikh ko salary ki jagah ye SMS aaya 😭 | Malik Ji Pro Max #Shorts",
        "hook": (
            "1 tarikh subah 10 baje! Sab salary SMS ka wait kar rahe the... par phone pe yeh aaya!",
            "एक तारीख़ सुबह दस बजे! सब सैलरी एसएमएस का वेट कर रहे थे... पर फ़ोन पर यह आया!",
        ),
        "malik_rule": (
            "Bank server slow tha isliye maine sabko ₹0 salary aur 1000 motivational quotes bhej diye!",
            "बैंक सर्वर स्लो था इसलिए मैंने सबको ज़ीरो रुपये सैलरी और एक हज़ार मोटिवेशनल कोट्स भेज दिए!",
            "NO SALARY SMS 😭",
        ),
        "bunty_reply": (
            "Sir landlord ko aapka motivational quote bheja... usne meri chappal bahar phenk di!",
            "सर लैंडलॉर्ड को आपका मोटिवेशनल कोट भेजा... उसने मेरी चप्पल बाहर फेंक दी!",
        ),
        "goli_line": (
            "Saala boss salary ke din gayab ho jaata hai aur khud Goa flight book kar raha hai!",
            "साला बॉस सैलरी के दिन ग़ायब हो जाता है और ख़ुद गोवा फ़्लाइट बुक कर रहा है!",
            "BOSS GAYAB 😈",
        ),
        "shruti_burn": (
            "EMI wale roz subah phone karte hain aur Malik Ji kehte hain 'paisa haath ka mail hai'!",
            "ईएमआई वाले रोज़ सुबह फ़ोन करते हैं और मालिक जी कहते हैं पैसा हाथ का मैल है!",
            "EMI BOUNCE 💀",
        ),
        "malik_double": (
            "Paisa temporary hai! Agle mahine se salary 32 tarikh ko credit hogi!",
            "पैसा टेम्परेरी है! अगले महीने से सैलरी बत्तीस तारीख़ को क्रेडिट होगी!",
            "32 TARIKH SALARY 🤡",
        ),
        "chacha_twist": (
            "Maine office ka printer OLX pe bech ke apni salary khud hi cash nikaal li beta!",
            "मैंने ऑफ़िस का प्रिंटर ओएलएक्स पर बेचकर अपनी सैलरी ख़ुद ही कैश निकाल ली बेटा!",
            "CHACHA PAID 💰",
        ),
    },
    {
        "slug": "appraisal_5_percent_arc",
        "title": "5% HIKE YA EXPOSURE 💀",
        "screen_title": "Appraisal mein 5% bola, par end mein ye mila 😭",
        "cover_text": "5% YA EXPOSURE",
        "youtube_title": "Hike mila: 5% ya EXPOSURE? Appraisal meeting ka sach 😭 #Shorts",
        "hook": (
            "Appraisal ka din! Bunty poore saal 14 ghante kaam karke meeting room mein gaya!",
            "अप्रेज़ल का दिन! बंटी पूरे साल चौदह घंटे काम करके मीटिंग रूम में गया!",
        ),
        "malik_rule": (
            "Bunty tu 5% nahi, poora 'Exposure aur Senior Title' deserve karta hai — cash zero!",
            "बंटी तू पाँच परसेंट नहीं, पूरा एक्सपोज़र और सीनियर टाइटल डिज़र्व करता है — कैश ज़ीरो!",
            "0% + EXPOSURE 💀",
        ),
        "bunty_reply": (
            "Sir D-Mart mein 'Senior Exposure' bolne par doodh aur aata free milta hai kya?!",
            "सर डी-मार्ट में सीनियर एक्सपोज़र बोलने पर दूध और आटा फ़्री मिलता है क्या?!",
        ),
        "goli_line": (
            "Hahaha HR Monty ne 5% cut karke Malik ke bhatije ko 500% increment likh diya!",
            "हाहाहा एचआर मोंटी ने पाँच परसेंट कट करके मालिक के भतीजे को पाँच सौ परसेंट इंक्रीमेंट लिख दिया!",
            "EXPOSURE SCAM 😂",
        ),
        "shruti_burn": (
            "Bell curve ka matlab yeh hai: kaam poori team karegi aur bonus sirf boss lega!",
            "बेल कर्व का मतलब यह है: काम पूरी टीम करेगी और बोनस सिर्फ़ बॉस लेगा!",
            "BELL CURVE TRAP 📉",
        ),
        "malik_double": (
            "Kaam se pyaar karo! Is quarter mein sabko naya mug aur extra responsibility milegi!",
            "काम से प्यार करो! इस क्वार्टर में सबको नया मग और एक्स्ट्रा रिस्पॉन्सिबिलिटी मिलेगी!",
            "MUG BONUS ☕",
        ),
        "chacha_twist": (
            "Maine appraisal form mein 2 samosa daily likh ke sign karwa liya — cash se better!",
            "मैंने अप्रेज़ल फ़ॉर्म में दो समोसा डेली लिखकर साइन करवा लिया — कैश से बेटर!",
            "SAMOSA HIKE 🥟",
        ),
    },
    {
        "slug": "monday_901_biometric_arc",
        "title": "MONDAY 9:01 LATE CUT 😭",
        "screen_title": "Monday subah 9:01 pe aate hi Boss ne ye kiya 😭",
        "cover_text": "MONDAY 9:01 TRAP",
        "youtube_title": "Monday morning 9:01 pe office pahunche aur half day lag gaya 😭 #Shorts",
        "hook": (
            "Monday subah 9:01 AM! Metro miss hone ke baad Bunty bhaagta hua office pahuncha!",
            "मंडे सुबह नौ बजकर एक मिनट! मेट्रो मिस होने के बाद बंटी भागता हुआ ऑफ़िस पहुँचा!",
        ),
        "malik_rule": (
            "1 minute late matlab aaj tera half day aur ₹300 Monday laziness penalty!",
            "एक मिनट लेट मतलब आज तेरा हाफ़ डे और तीन सौ रुपये मंडे लेज़ीनेस पेनाल्टी!",
            "9:01 HALF DAY 💀",
        ),
        "bunty_reply": (
            "Sir kal raat 11 baje tak aapka deck banaya tha... tab ghadi band thi kya?!",
            "सर कल रात ग्यारह बजे तक आपका डेक बनाया था... तब घड़ी बंद थी क्या?!",
        ),
        "goli_line": (
            "Saala Monday morning ko alarm se zyada Malik Ji ka 'Good Morning Team' email darawna hota hai!",
            "साला मंडे मॉर्निंग को अलार्म से ज़्यादा मालिक जी का गुड मॉर्निंग टीम ईमेल डरावना होता है!",
            "MONDAY SCARE 😱",
        ),
        "shruti_burn": (
            "Boss khud 11:30 pe aate hain aur status daalte hain 'Rise and Grind at 6 AM'!",
            "बॉस ख़ुद साढ़े ग्यारह पर आते हैं और स्टेटस डालते हैं राइज़ एंड ग्राइंड एट सिक्स एएम!",
            "FAKE 6 AM 🤡",
        ),
        "malik_double": (
            "No excuses! Monday subah sab 8:45 pe gate ke bahar line lagayenge!",
            "नो एक्सक्यूज़ेस! मंडे सुबह सब आठ पैंतालीस पर गेट के बाहर लाइन लगाएंगे!",
            "8:45 LINE UP 🚨",
        ),
        "chacha_twist": (
            "Main toh Sunday raat se hi table ke neeche so jaata hoon — 100% Monday punctual!",
            "मैं तो संडे रात से ही टेबल के नीचे सो जाता हूँ — सौ परसेंट मंडे पंक्चुअल!",
            "OFFICE SOFA KING 😎",
        ),
    },
    {
        "slug": "wfh_shorts_camera_arc",
        "title": "WFH CAMERA ON KAAND 😳",
        "screen_title": "WFH call pe galti se camera on hua aur ye dikha 😳",
        "cover_text": "WFH CAMERA ON",
        "youtube_title": "WFH meeting mein galti se camera on hua aur pol khul gayi 😳 #Shorts",
        "hook": (
            "WFH Zoom call! Sab upar formal shirt pehen ke baithe the... par Boss ne surprise check bol diya!",
            "डब्ल्यूएफ़एच ज़ूम कॉल! सब ऊपर फ़ॉर्मल शर्ट पहनकर बैठे थे... पर बॉस ने सरप्राइज़ चेक बोल दिया!",
        ),
        "malik_rule": (
            "Sab abhi camera on karke poore room ka 360 tour dikhao — mujhe WFH discipline check karna hai!",
            "सब अभी कैमरा ऑन करके पूरे रूम का थ्री सिक्सटी टूर दिखाओ — मुझे डब्ल्यूएफ़एच डिसिप्लिन चेक करना है!",
            "360 WFH CHECK 📸",
        ),
        "bunty_reply": (
            "Sir camera blur hai... upar blazer hai par neeche Chacha ka polka-dot pajama pehna hai!",
            "सर कैमरा ब्लर है... ऊपर ब्लेज़र है पर नीचे चाचा का पोल्का-डॉट पाजामा पहना है!",
        ),
        "goli_line": (
            "Hahaha bhai HR Monty ke peeche beach dikh raha hai aur bolta network issue hai!",
            "हाहाहा भाई एचआर मोंटी के पीछे बीच दिख रहा है और बोलता नेटवर्क इश्यू है!",
            "GOA WFH BUSTED 🤣",
        ),
        "shruti_burn": (
            "Boss ne khud apna virtual background hataya toh peeche Goa ka resort aur coconut dikh gaya!",
            "बॉस ने ख़ुद अपना वर्चुअल बैकग्राउंड हटाया तो पीछे गोवा का रिज़ॉर्ट और कोकोनट दिख गया!",
            "BOSS IN GOA 🏖️",
        ),
        "malik_double": (
            "Kal se WFH band! Sab subah 9 baje office mein aake chai pilayenge!",
            "कल से डब्ल्यूएफ़एच बंद! सब सुबह नौ बजे ऑफ़िस में आकर चाय पिलाएंगे!",
            "BACK TO OFFICE 🚨",
        ),
        "chacha_twist": (
            "Maine toh laptop camera pe apni cardboard photo chipka di — boss ko lag raha main 12 ghante kaam kar raha!",
            "मैंने तो लैपटॉप कैमरा पर अपनी कार्डबोर्ड फ़ोटो चिपका दी — बॉस को लग रहा मैं बारह घंटे काम कर रहा!",
            "CARDBOARD WFH 😎",
        ),
    },
]

DAILY_BRAINROT_ANGLES = [
    "1 tarikh Salary Day: employees checking phone for salary SMS and getting boss's motivational PDF or ₹0 Aura Credit",
    "Appraisal meeting: boss offering 'learning & exposure' or 5% vs massive workload while colleagues tag each other",
    "Monday morning 9:01 AM biometric late mark half-day trap while boss arrives at 11:30 AM",
    "WFH Zoom call camera accidentally turning on revealing blazer + shorts, Goa beach, or wedding buffet",
    "Malik ka fresher bhatija acting like 'AI ka chomu / AI guru' while deleting prod database and Goli roasting him behind boss's back",
    "Bhatija building a ₹2L fake 'Desi Jarvis AI' that is actually Bunty typing replies from under the desk while Goli laughs",
    "Malik cutting Diwali bonus to buy bhatija an RGB AI setup while Goli exposes bhatija's ChatGPT copy-paste search history",
    "Goli roasting kanjoos Malik and his AI-ka-chomu bhatija on office group, then claiming 'AI deepfake' when boss catches him",
    "Bhatija's 'unbiased AI appraisal tool' turning out to be a 2-line if-else giving bhatija +500% hike and team -10%",
    "US client visiting for live AI demo with Malik's bhatija while API bill unpaid error pops up and Chacha pitches chai startup",
    "live Zoom screen share accidentally revealing Naukri.com and resignation draft",
    "developer writing 200 lines vs colleague finishing it with 1 AI prompt",
    "fresher joining 'cool flat-hierarchy startup' only to become AC remote guard",
    "intern deleting production database while HR blames senior dev for 'No Blame Culture'",
    "employees waiting for 1st of month salary SMS and getting HR motivational quote PDF",
    "boss's fresher nephew earning ₹1.5L salary slip left accidentally on printer",
    "boss trapping staff at 5:59 PM for '2-minute quick call' lasting 3 hours",
    "employee taking 104-fever sick leave caught dancing at wedding buffet on Instagram",
    "rented tent-house sofa taken back mid-meeting during ₹5 crore investor demo",
    "Chacha Ji installing QR code on office canteen and out-earning employees",
    "US client visiting office unannounced while staff hides snacks and acts busy",
    "developer pushing AI-copied code directly to production on Friday 5:59 PM",
    "Malik Ji forcing team to use AI tools to 10x work without salary hike",
    "live coding demo crashing in front of foreign investor while Wi-Fi fails",
    "junior dev fixing 1 bug and creating 99 errors right before client meeting",
    "AI chatbot roasting Malik Ji's ₹0 budget and leaking salary spreadsheet",
    "office Wi-Fi bandwidth auction",
    "QR code on the office bathroom door",
    "Monday morning fake motivational speech",
    "AI chatbot replacing the boss",
    "Bunty caught shopping on Blinkit during deploy",
    "boss charging rent for office chair",
    "appraisal in coupons instead of money",
    "power cut during live US client demo",
    "Chacha Ji running a side samosa business from cabin",
    "fake LinkedIn award ceremony in office",
    "mandatory 6 AM standup call",
    "office AC locked in a metal cage",
    "intern accidentally deleting production database",
    "Malik Ji launching a useless crypto coin",
    "biometric scanner rejecting sleepy employees",
    "chai break timer alarm with siren",
    "salary credited in exposure and blessings",
    "WFH employee caught at a wedding buffet",
    "keyboard typing speed tax",
    "printer refusing to print without tip",
    "PA Kajal filling Malik Ji's calendar with fake billionaire meetings",
    "Kajal managing AC remote like nuclear codes",
    "boss ordering ₹500 luxury coffee through Kajal while giving tapri water to staff",
    "Kajal enforcing ₹200 fine for untucked shirts while boss wears slippers",
    "Malik Ji hiding under his desk on salary day while Kajal handles excuses",
    "Kajal collecting ₹500 per head for birthday cake and serving Marie biscuit",
    "AI clone of Kajal taking over the office and firing Malik Ji",
    "5-star weekend retreat email from Kajal turning into office terrace cleaning",
    "HR Monty enforcing mandatory Friday Rangoli instead of salary hike",
    "HR Monty rejecting sick leave for 'We Are One Family' team yoga",
]

KAJAL_SECRETARY_NOTES = [
    (
        "Yes Sir! Memo bhej diya hai... aur haan, aapka ₹500 ka chaiwala bill bhi pending hai!",
        "यस सर! मेमो भेज दिया है... और हाँ, आपका पाँच सौ रुपये का चायवाला बिल भी पेंडिंग है!",
        "PA KAJAL ON DUTY 📋",
    ),
    (
        "Note kar liya Sir! Sabke salary slip mein yeh naya rule fine automatically add ho raha hai!",
        "नोट कर लिया सर! सबके सैलरी स्लिप में यह नया रूल फ़ाइन ऑटोमैटिकली ऐड हो रहा है!",
        "MEMO SENT 📩",
    ),
    (
        "Ji Malik Ji! Maine HR aur canteen dono ko high alert email forward kar diya hai!",
        "जी मालिक जी! मैंने एचआर और कैंटीन दोनों को हाई अलर्ट ईमेल फ़ॉरवर्ड कर दिया है!",
        "HIGH ALERT 🚨",
    ),
    (
        "Noted Sir! Par aapka 2 PM 'Billionaire Nap' thoda delay ho jayega agar meetings badhi toh!",
        "नोटेड सर! पर आपका दो पीएम बिलियनेयर नैप थोड़ा डिले हो जाएगा अगर मीटिंग्स बढ़ीं तो!",
        "SCHEDULE FULL 📅",
    ),
    (
        "Sir, tablet pe sabka penalty record save ho gaya hai... Bunty ka balance minus mein ja raha hai!",
        "सर, टैबलेट पर सबका पेनाल्टी रिकॉर्ड सेव हो गया है... बंटी का बैलेंस माइनस में जा रहा है!",
        "PENALTY LOGGED ✍️",
    ),
    (
        "Right away Sir! Waise landlord ne phir se rent reminder WhatsApp kiya hai, reply kar doon?",
        "राइट अवे सर! वैसे लैंडलॉर्ड ने फिर से रेंट रिमाइंडर व्हाट्सऐप किया है, रिप्लाई कर दूँ?",
        "RENT REMINDER 📱",
    ),
    (
        "Done Sir! Office WhatsApp group pe 'Strict Action' wala PDF pin kar diya hai!",
        "डन सर! ऑफ़िस व्हाट्सऐप ग्रुप पर स्ट्रिक्ट एक्शन वाला पीडीएफ पिन कर दिया है!",
        "PINNED ON GROUP 📌",
    ),
    (
        "Sir, clipboard full ho gaya hai aapke naye rules se... ek aur register mangwa loon kya?",
        "सर, क्लिपबोर्ड फ़ुल हो गया है आपके नए रूल्स से... एक और रजिस्टर मँगवा लूँ क्या?",
        "NEW RULES LOADED 📝",
    ),
]

REMIX_BLACK_CARDS = [
    "3 SECOND BAAD...\nBRAINROT OVERLOAD 🤯",
    "MEANWHILE...\nSYSTEM HANG HO GAYA 💀",
    "2 MINUTE LATER...\nCHACHA JI ENTERED THE CHAT ⚡",
    "PLOT TWIST...\nHR BHI BHAAG GAYA 🏃",
    "URGENT UPDATE...\nAURA LEVEL CRITICAL 🚨",
    "BREAKING MEMO...\nKAJAL NE GROUP PE BHEJ DIYA 📩",
    "HR UPDATE...\nMONTY NE RANGOLI DECLARE KIYA 🎨",
    "2 MINUTES LATER...\nMALIK JI KA PLAN LEAK HO GAYA 💀",
]

REMIX_OUTROS = [
    (
        "1 tarikh ko: SALARY aayi ya SMS? Comment karo!",
        "एक तारीख़ को: सैलरी आई या एसएमएस? कमेंट करो!",
        "SALARY YA SMS? 💸",
    ),
    (
        "Hike mila: 5% ya EXPOSURE? Comment karo!",
        "हाइक मिला: पाँच परसेंट या एक्सपोज़र? कमेंट करो!",
        "5% YA EXPOSURE? 🔥",
    ),
    (
        "Monday mood: KAAM ya CHHUTTI? Comment karo!",
        "मंडे मूड: काम या छुट्टी? कमेंट करो!",
        "KAAM YA CHHUTTI? ⏰",
    ),
    (
        "WFH best ya OFFICE? Comment karo!",
        "डब्ल्यूएफ़एच बेस्ट या ऑफ़िस? कमेंट करो!",
        "WFH YA OFFICE? 💻",
    ),
    (
        "Aap kiske side: BUNTY ya MALIK? Comment karo!",
        "आप किसके साइड: बंटी या मालिक? कमेंट करो!",
        "BUNTY YA MALIK? 👇",
    ),
]

BUNTY_BRAINROT_ACTIONS = ["hype", ""]
MALIK_BRAINROT_ACTIONS = ["sigma_lean", ""]
CHACHA_BRAINROT_ACTIONS = ["sigma_lean", ""]
KAJAL_BRAINROT_ACTIONS = ["sigma_lean", ""]
MONTY_BRAINROT_ACTIONS = ["sigma_lean", ""]
GOLI_BRAINROT_ACTIONS = ["big_head", "hype", ""]

ROAST_SLANG_ROTATION = [
    "'gali chhoda' unfiltered coworker roast (e.g. 'Aaj Goli ne boss ke peeche gali chhoda hai — ₹0 hike pe Sunday kaam!')",
    "'B...C... matlab Bina Chai' cheeky wordplay (e.g. 'Subah se B...C... matlab Bina Chai bitha rakha hai kanjoos!')",
    "'M...C... matlab Monday Chaos / Meeting Cancel' double-meaning corporate pun",
    "'L... lag gaye' playful panic punchline (e.g. '5:59 pe call aa gaya, aaj toh L... matlab Lunch aur Life lag gaye!')",
    "'ghanta' + 'bakchod' desi office roast (e.g. 'Hike ghanta mila aur bakchod boss Elon Musk level kaam maangta hai!')",
    "'G... faad' -> 'G... matlab Gajab faad' workload rant",
    "'fuddu' + 'chhapri' + 'bhaad mein jaaye' no-filter cubicle gossip",
    "'dimag ka B...C... (Budget Cut)' + 'kamina' + 'makkhi-choos' appraisal roast",
]

GOLI_BOSS_ABSENT_BANTER = [
    (
        "Boss bahar gaya! Aaj toh Goli ne gali chhoda hai — saala ₹0 hike pe Sunday kaam karwa raha hai makkhi-choos!",
        "बॉस बाहर गया! आज तो गोली ने गाली छोड़ा है — साला ज़ीरो हाइक पर संडे काम करवा रहा है मक्खी-चूस!",
        "GALI CHHODA 😈",
    ),
    (
        "Subah se B...C... matlab Bina Chai bitha rakha hai boss ne, aur 9:01 pe half-day kaat diya kamina!",
        "सुबह से बी सी... मतलब बिना चाय बिठा रखा है बॉस ने, और नौ एक पर हाफ़-डे काट दिया कमीना!",
        "B...C... SCAM 😂",
    ),
    (
        "5:59 pe call bhej ke bolta hai '2 minute sync' — bhai aaj toh L... matlab Lunch aur Life lag gaye saala!",
        "पाँच उनसठ पर कॉल भेजकर बोलता है दो मिनट सिंक — भाई आज तो एल... मतलब लंच और लाइफ़ लग गए साला!",
        "L... LAG GAYE 😭",
    ),
    (
        "Hike ghanta mila aur ek number ka bakchod boss ₹10 ka dabba deke LinkedIn pe 'Family' likh raha hai!",
        "हाइक घंटा मिला और एक नंबर का बकचोद बॉस दस रुपये का डब्बा देकर लिंक्डइन पर फ़ैमिली लिख रहा है!",
        "BAKCHOD BOSS 🤣",
    ),
    (
        "Weekend pe bhi M...C... matlab Meeting Cancel nahi kiya fuddu HR ne — bhaad mein jaaye target!",
        "वीकेंड पर भी एम सी... मतलब मीटिंग कैंसल नहीं किया फ़ुद्दू एचआर ने — भाड़ में जाए टारगेट!",
        "M...C... TRAP 🤣",
    ),
    (
        "Salary ₹18,000 aur deadline G... matlab Gajab faad maang raha hai chhapri boss — khud 16°C AC mein sota hai!",
        "सैलरी अठारह हज़ार और डेडलाइन जी... मतलब गजब फाड़ माँग रहा है छपरी बॉस — ख़ुद सोलह डिग्री एसी में सोता है!",
        "G... FAAD WORK 🤡",
    ),
    (
        "Dimag ka B...C... matlab Budget Cut kar diya kanjoos Malik ne — aaram se chai piyo jab tak bahar hai!",
        "दिमाग़ का बी सी... मतलब बजट कट कर दिया कंजूस मालिक ने — आराम से चाय पियो जब तक बाहर है!",
        "B...C... CUT 😎",
    ),
]

MONTY_HR_NOTES = [
    (
        "Guys positive vibes rakho! Hike nahi mili toh kya, Friday ko Musical Chair toh hai na!",
        "गाइज़ पॉज़िटिव वाइब्स रखो! हाइक नहीं मिली तो क्या, फ़्राइडे को म्यूज़िकल चेयर तो है ना!",
        "HR MONTY VIBES 📋",
    ),
    (
        "Team ek family hai guys! Aur family mein overtime aur Sunday kaam pe complaint nahi karte!",
        "टीम एक फ़ैमिली है गाइज़! और फ़ैमिली में ओवरटाइम और संडे काम पर कम्प्लेंट नहीं करते!",
        "FAMILY TRAP 💀",
    ),
    (
        "HR survey mein sab 5-star do guys... warna mandatory 2-hour Mindfulness seminar rakhenge!",
        "एचआर सर्वे में सब फ़ाइव स्टार दो गाइज़... वरना मैंडेटरी टू-आवर माइंडफ़ुलनेस सेमिनार रखेंगे!",
        "FORCED 5-STAR ⭐",
    ),
]


_FEMALE_NAME_HINTS = {
    "hr", "priya", "neha", "anjali", "pooja", "riya", "meera", "shreya", "divya",
    "kavita", "sunita", "rekha", "simran", "kiran", "mona", "kajal", "tanvi", "shruti", "sara",
    "emma", "lisa", "sophia", "mam", "maam", "ma'am", "madam", "wife", "biwi",
    "sister", "didi", "bhabhi", "aunty", "lady", "girl", "miss", "mrs", "ms",
    "queen", "bosslady", "receptionist", "secretary", "naina", "aarti", "nidhi",
}

_NON_SPEAKER_PREFIXES = {
    "http", "https", "scene", "location", "setting", "note", "time", "title",
    "camera", "sfx", "action", "budget", "agenda", "q4", "part", "episode",
}

_MEETING_KEYWORDS = (
    "meeting room", "conference room", "boardroom", "board room", "war room",
    "meeting", "मीटिंग रूम", "मीटिंग", "कॉन्फ्रेंस रूम",
)

_OFFICE_KEYWORDS = (
    "cubicle", "main office", "boss cabin", "chai station", "ऑफिस", "केबिन",
)

_DYNAMIC_PALETTES: list[tuple[list[float], list[float], list[float]]] = [
    ([0.92, 0.35, 0.65], [0.22, 0.48, 0.80], [0.14, 0.16, 0.22]),
    ([0.20, 0.78, 0.72], [0.18, 0.56, 0.54], [0.16, 0.18, 0.22]),
    ([0.96, 0.74, 0.22], [0.85, 0.64, 0.16], [0.18, 0.16, 0.14]),
    ([0.56, 0.44, 0.96], [0.42, 0.32, 0.76], [0.14, 0.14, 0.20]),
    ([0.88, 0.32, 0.32], [0.74, 0.24, 0.24], [0.16, 0.16, 0.18]),
    ([0.34, 0.76, 0.38], [0.24, 0.58, 0.28], [0.22, 0.20, 0.18]),
]


def _normalize_char_id(raw_name: str) -> str:
    cleaned = re.sub(r"\([^)]*\)", "", raw_name).strip().lower()
    slug = re.sub(r"[^a-z0-9\u0900-\u097f]+", "_", cleaned).strip("_")
    if not slug:
        slug = f"char_{hashlib.md5(raw_name.encode('utf-8')).hexdigest()[:6]}"
    if not re.match(r"^[a-z0-9_]+$", slug):
        slug = f"char_{hashlib.md5(raw_name.encode('utf-8')).hexdigest()[:6]}"
    return slug[:24]


def _detect_location_from_text(text: str, default: str = "office") -> str:
    lowered = text.lower()
    if any(kw in lowered for kw in _MEETING_KEYWORDS):
        return "meeting_room"
    if any(kw in lowered for kw in _OFFICE_KEYWORDS):
        return "office"
    return default


def _infer_dynamic_character_spec(
    raw_name: str,
    slot_idx: int,
    script_context: str = "",
) -> dict:
    """Create a complete 3D character + voice spec dynamically from a script character name."""
    char_id = _normalize_char_id(raw_name)
    label = re.sub(r"\s+", " ", raw_name.strip()).upper()[:22]
    tokens = set(re.findall(r"[a-z']+", raw_name.lower()))
    ctx_lower = f"{raw_name} {script_context}".lower()

    is_female = bool(tokens & _FEMALE_NAME_HINTS) or any(
        w in raw_name.lower() for w in ("female", "woman", "girl", "madam", "ma'am", "lady")
    )

    low_name = raw_name.lower()
    role_style = "employee"
    if re.search(r"\b(?:robot|bot|gpt|ai\s+robot|ai\s+bot|ai\s+clone|ai\s+assistant)\b", low_name):
        role_style = "robot"
    elif "bhatija" in low_name or "nephew" in low_name:
        role_style = "bhatija"
    elif any(w in low_name for w in ("hr", "recruiter")):
        role_style = "hr"
    elif any(w in low_name for w in ("client", "investor", "shark", "foreign", "john", "alex", "david", "smith")):
        role_style = "client"
    elif any(w in low_name for w in ("guard", "security", "watchman", "police", "inspector")):
        role_style = "guard"
    elif any(w in low_name for w in ("intern", "fresher", "junior", "student")):
        role_style = "intern"
    elif any(w in low_name for w in ("pandit", "baba", "guru", "swami", "astrologer")):
        role_style = "pandit"
    elif any(w in low_name for w in ("manager", "director", "lead", "vp", "sir", "verma", "sharma", "gupta")):
        role_style = "manager"

    seed_int = int(hashlib.sha256(char_id.encode("utf-8")).hexdigest()[:8], 16)
    accent, shirt, pants = _DYNAMIC_PALETTES[(seed_int + slot_idx) % len(_DYNAMIC_PALETTES)]
    skin = [0.89, 0.70, 0.55] if is_female else [0.84, 0.64, 0.49]
    hair = [0.12, 0.09, 0.08]
    shoes = [0.12, 0.10, 0.12]
    hair_style = "ponytail" if is_female else "short"
    outfit_style = "formal"
    glasses = False
    tie = False
    mustache = False
    prop = "none"
    height_scale = 0.96 if is_female else 1.00

    if role_style == "robot":
        skin = [0.76, 0.80, 0.86]
        shirt = [0.22, 0.58, 0.78]
        accent = [0.25, 0.90, 0.98]
        hair = [0.35, 0.42, 0.50]
        outfit_style = "robot"
        hair_style = "robot"
        glasses = True
    elif role_style == "hr":
        shirt = [0.96, 0.96, 0.98]
        accent = [0.94, 0.34, 0.60]
        outfit_style = "blazer"
        hair_style = "bun" if is_female else "short"
        glasses = True
        prop = "clipboard"
    elif role_style == "client":
        skin = [0.93, 0.78, 0.68]
        hair = [0.46, 0.32, 0.16]
        shirt = [0.95, 0.96, 0.98]
        pants = [0.14, 0.16, 0.22]
        accent = [0.22, 0.72, 0.96]
        outfit_style = "blazer"
        tie = not is_female
        glasses = True
        prop = "laptop"
    elif role_style == "guard":
        shirt = [0.72, 0.62, 0.42]
        pants = [0.42, 0.36, 0.24]
        accent = [0.92, 0.68, 0.18]
        outfit_style = "uniform"
        hair_style = "cap"
        mustache = not is_female
        prop = "register"
        height_scale = 1.02
    elif role_style == "bhatija":
        shirt = [0.24, 0.42, 0.92]
        accent = [1.0, 0.80, 0.20]
        outfit_style = "hoodie"
        hair_style = "spiky"
        glasses = True
        height_scale = 0.97
        prop = "coffee"
    elif role_style == "intern":
        outfit_style = "hoodie"
        hair_style = "long" if is_female else "spiky"
        height_scale = 0.94
        prop = "coffee"
    elif role_style == "pandit":
        shirt = [0.96, 0.56, 0.14]
        pants = [0.94, 0.92, 0.86]
        accent = [1.0, 0.72, 0.20]
        outfit_style = "kurta"
        hair_style = "bald_side"
        mustache = True
        prop = "register"
    elif role_style == "manager":
        outfit_style = "blazer"
        tie = not is_female
        glasses = "glasses" in ctx_lower or (seed_int % 2 == 0)
        mustache = (not is_female) and (seed_int % 3 == 0)
        prop = "clipboard" if is_female else "laptop"

    # Natural voice selection: keep pitch within +-3Hz and rate within +2%..+7% to avoid robotic artifacts
    if role_style == "client" and not any(w in raw_name.lower() for w in ("sharma", "verma", "gupta", "patel")):
        voice = "en-IN-NeerjaExpressiveNeural" if is_female else "en-IN-PrabhatNeural"
        pitch_val = (slot_idx % 3 - 1) * 2
        rate_val = 4
    elif is_female:
        voice = "hi-IN-SwaraNeural"
        pitch_val = slot_idx % 3
        rate_val = 3 + (slot_idx % 2) * 2
    else:
        voice = "hi-IN-MadhurNeural"
        pitch_offsets = [-3, 3, -2, 2, 0]
        pitch_val = pitch_offsets[slot_idx % len(pitch_offsets)]
        rate_val = 2 + (slot_idx % 3) * 2

    if role_style == "robot":
        pitch_val = -5
        rate_val = 8

    base_office, office_yaw = EXTRA_OFFICE_SPOTS[slot_idx % len(EXTRA_OFFICE_SPOTS)]
    office_ring = slot_idx // len(EXTRA_OFFICE_SPOTS)
    office_seated = (office_ring == 0)
    if office_ring > 0:
        office_spot = (
            round(base_office[0] + (0.65 if office_ring % 2 else -0.65) * ((office_ring + 1) // 2), 2),
            base_office[1],
            round(base_office[2] + 0.55 * office_ring, 2),
        )
    else:
        office_spot = base_office

    base_meeting, meeting_yaw, meeting_seated = EXTRA_MEETING_SPOTS[slot_idx % len(EXTRA_MEETING_SPOTS)]
    meet_ring = slot_idx // len(EXTRA_MEETING_SPOTS)
    if meet_ring > 0:
        meeting_seated = False
        meeting_spot = (
            round(base_meeting[0] + (-0.55 if base_meeting[0] < 0 else 0.55) * meet_ring, 2),
            base_meeting[1],
            round(base_meeting[2] + 0.45 * meet_ring, 2),
        )
    else:
        meeting_spot = base_meeting

    return {
        "id": char_id,
        "name": label,
        "label": label,
        "color": accent,
        "voice": voice,
        "rate": f"+{rate_val}%",
        "pitch": f"{pitch_val:+d}Hz",
        "role_style": role_style,
        "gender": "female" if is_female else "male",
        "accent": accent,
        "skin": skin,
        "shirt": shirt,
        "pants": pants,
        "shoes": shoes,
        "hair": hair,
        "hair_style": hair_style,
        "outfit_style": outfit_style,
        "glasses": glasses,
        "tie": tie,
        "mustache": mustache,
        "prop": prop,
        "height_scale": height_scale,
        "office_pos": list(office_spot),
        "office_yaw": office_yaw,
        "office_seated": office_seated,
        "meeting_pos": list(meeting_spot),
        "meeting_yaw": meeting_yaw,
        "meeting_seated": meeting_seated,
    }


def _extract_new_characters_from_prompt(prompt_text: str) -> list[str]:
    """Detect new character names mentioned in a descriptive prompt (e.g., 'new char HR Priya')."""
    candidates: list[str] = []
    seen_ids: set[str] = set(SPEAKER_STYLE.keys())

    patterns = [
        r"(?:new\s+char(?:acter)?|add\s+char(?:acter)?|with\s+char(?:acter)?|char(?:acter)?)\s*[:=-]?\s*([A-Z][a-zA-Z]+(?:\s+[A-Z][a-zA-Z]+)?)",
        r"\b(HR\s+[A-Z][a-zA-Z]+|Client\s+[A-Z][a-zA-Z]+|Intern\s+[A-Z][a-zA-Z]+|Manager\s+[A-Z][a-zA-Z]+|Guard\s+[A-Z][a-zA-Z]+|Boss\s+Wife|Pandit\s+Ji|AI\s+Robot|Doctor\s+[A-Z][a-zA-Z]+|Investor\s+[A-Z][a-zA-Z]+)\b",
    ]
    for pat in patterns:
        for m in re.finditer(pat, prompt_text):
            raw = m.group(1).strip(" .,:;!?")
            if not raw:
                continue
            cid = _normalize_char_id(raw)
            if cid in seen_ids or cid in _NON_SPEAKER_PREFIXES:
                continue
            if raw.lower() in ("meeting", "meeting room", "office", "room"):
                continue
            seen_ids.add(cid)
            candidates.append(raw)
    return candidates[:4]


def _get_character_cam_preset(
    speaker_id: str,
    location: str,
    dynamic_chars: dict[str, dict],
    shot_index: int = 1,
) -> dict:
    if speaker_id == "narrator":
        return CAMERA_PRESETS["wide_meeting" if location == "meeting_room" else "wide_office"]

    angle = 20.0 if (shot_index % 2 == 1) else -20.0
    if location == "meeting_room":
        meet_angle = 24.0 if (shot_index % 2 == 1) else -24.0
        if speaker_id in CORE_MEETING_LAYOUT:
            lay = CORE_MEETING_LAYOUT[speaker_id]
            return _char_focus_preset(
                lay["pos"],
                lay["yaw"],
                lay["height_scale"],
                dist_from=1.78,
                dist_to=1.60,
                seated=bool(lay.get("seated", True)),
                angle_offset_deg=meet_angle,
            )
        if speaker_id in dynamic_chars:
            dc = dynamic_chars[speaker_id]
            pos = tuple(dc["meeting_pos"])
            return _char_focus_preset(
                (float(pos[0]), float(pos[1]), float(pos[2])),
                float(dc["meeting_yaw"]),
                float(dc["height_scale"]),
                dist_from=1.78,
                dist_to=1.60,
                seated=bool(dc.get("meeting_seated", True)),
                angle_offset_deg=meet_angle,
            )
        return CAMERA_PRESETS["wide_meeting"]

    if speaker_id in CORE_OFFICE_LAYOUT:
        lay = CORE_OFFICE_LAYOUT[speaker_id]
        return _char_focus_preset(
            lay["pos"],
            lay["yaw"],
            lay["height_scale"],
            seated=bool(lay.get("seated", True)),
            angle_offset_deg=angle,
        )
    if speaker_id in dynamic_chars:
        dc = dynamic_chars[speaker_id]
        pos = tuple(dc["office_pos"])
        return _char_focus_preset(
            (float(pos[0]), float(pos[1]), float(pos[2])),
            float(dc["office_yaw"]),
            float(dc["height_scale"]),
            seated=bool(dc.get("office_seated", True)),
            angle_offset_deg=angle,
        )
    return CAMERA_PRESETS["wide_office"]


def _infer_auto_poses(speaker: str, text: str, expr: dict, index: int) -> dict[str, str]:
    """Choose natural comedic poses for speaker & background cast when none were explicitly specified."""
    poses: dict[str, str] = {}
    if speaker != "narrator":
        sp_expr = expr.get(speaker, "")
        if sp_expr == "angry" or ("!" in text and speaker == "malik"):
            poses[speaker] = "point" if index % 2 == 0 else "scold"
        elif "?" in text or sp_expr in ("tired", "shocked"):
            poses[speaker] = "plead" if speaker == "bunty" else "shrug"
        elif speaker in ("chacha", "monty"):
            poses[speaker] = "hold_register"
        else:
            poses[speaker] = "explain" if index % 2 == 0 else "talk_hands"

    for bg_id, default_pose in (("bunty", "typing"), ("goli", "typing"), ("shruti", "typing"), ("kajal", "hold_register"), ("monty", "hold_register")):
        if bg_id != speaker and bg_id not in poses:
            poses[bg_id] = default_pose
    return poses


def split_subtitle_phrases(text: str, max_words: int = 7, max_chars: int = 42) -> list[str]:
    """Split dialogue into complete short phrases so subtitles never cut off mid-sentence."""
    cleaned = " ".join((text or "").split()).strip()
    if not cleaned:
        return []

    raw_clauses = [c.strip() for c in re.split(r"(?<=[.!?।;:\—\–])\s+|(?<=\.\.\.)\s+|(?<=,)\s+(?![^']*')", cleaned) if c.strip()]
    # Merge single-word comma vocatives (e.g. "Sir,", "Guys,") into the following clause
    merged_clauses: list[str] = []
    carry = ""
    for cl in raw_clauses:
        combined = f"{carry} {cl}".strip() if carry else cl
        carry = ""
        if len(combined.split()) == 1 and combined.endswith((",", ":", ";")):
            carry = combined
            continue
        merged_clauses.append(combined)
    if carry:
        if merged_clauses:
            merged_clauses[-1] = f"{merged_clauses[-1]} {carry}"
        else:
            merged_clauses.append(carry)

    break_before = {
        "aur", "par", "lekin", "kyunki", "magar", "jab", "tab",
        "agar", "ya", "toh", "phir", "warna", "ye", "yeh", "woh", "ab",
    }
    break_after = {"ko", "mein", "pe", "par", "se", "baad", "pehle", "liye", "jagah"}
    never_break_before = {
        "hi", "bhi", "toh", "na", "hai", "hain", "tha", "the", "thi", "ho",
        "ki", "ka", "ke", "ko", "mein", "pe", "se", "par", "tak", "liye",
        "aaya!", "aayi!", "gaya!", "gayi!", "hua!", "hui!", "diya!", "liya!",
    }

    phrases: list[str] = []
    for clause in merged_clauses:
        words = clause.split()
        if len(words) <= max_words and len(clause) <= max_chars:
            if len(words) == 1 and phrases:
                phrases[-1] = f"{phrases[-1]} {clause}"
            else:
                phrases.append(clause)
            continue

        start = 0
        while start < len(words):
            rem = len(words) - start
            if rem <= max_words and len(" ".join(words[start:])) <= max_chars + 4:
                seg = " ".join(words[start:])
                if rem == 1 and phrases:
                    phrases[-1] = f"{phrases[-1]} {seg}"
                else:
                    phrases.append(seg)
                break

            split_at = min(start + max_words - 1, len(words) - 2)
            found_boundary = False
            for cand in range(start + 2, min(start + max_words + 1, len(words) - 1)):
                tok = words[cand].lower().strip("'\",.!?")
                prev_tok = words[cand - 1].lower().strip("'\",.!?")
                seg_len = len(" ".join(words[start:cand]))
                if seg_len > max_chars and cand > start + 2:
                    break
                if tok in never_break_before or words[cand].lower() in never_break_before:
                    continue
                if tok in break_before or prev_tok in break_after:
                    split_at = cand
                    found_boundary = True
                    if cand - start >= 3:
                        break
            if not found_boundary:
                ideal = min(start + max(3, (rem + 1) // 2), start + max_words - 1, len(words) - 2)
                while ideal > start + 2 and (
                    len(" ".join(words[start:ideal])) > max_chars
                    or words[ideal].lower().strip("'\",.!?") in never_break_before
                    or words[ideal].lower() in never_break_before
                ):
                    ideal -= 1
                split_at = ideal

            seg = " ".join(words[start:split_at])
            if len(words[start:split_at]) == 1 and phrases:
                phrases[-1] = f"{phrases[-1]} {seg}"
            else:
                phrases.append(seg)
            start = split_at

    return phrases or [cleaned]


def _derive_curious_screen_title(template: dict, topic: str | None = None) -> str:
    """Return a curious, scroll-stopping Hinglish hook line for on-screen display."""
    explicit = str(template.get("screen_title", "")).strip()
    if explicit:
        return explicit[:64]

    yt = re.sub(r"#\w+", "", str(template.get("youtube_title", ""))).strip()
    yt = re.sub(r"\|\s*Malik Ji Pro\.{0,3}(?:\s*Max)?\s*$", "", yt, flags=re.IGNORECASE).strip(" |-:")
    if yt and len(yt) >= 12:
        if len(yt) <= 58:
            return yt
        return yt[:56].rsplit(" ", 1)[0].rstrip(" ,;:-|") + "..."

    t_str = str(topic or template.get("title", "")).strip()
    if t_str:
        return t_str[:58]
    return "1 tarikh ko salary ki jagah ye SMS aaya 😭"


def _load_topic_weights(root: Path) -> dict[str, float]:
    """Load topic share-performance boost weights generated by ig_insights."""
    perf_path = root / "scenes" / "topic_performance.json"
    if not perf_path.exists():
        return {}
    try:
        raw = json.loads(perf_path.read_text(encoding="utf-8"))
        weights = raw.get("topic_weights") if isinstance(raw, dict) else {}
        if isinstance(weights, dict):
            return {str(k): float(v) for k, v in weights.items()}
    except Exception:
        pass
    return {}


def _resolve_shot(
    raw_shot: dict,
    index: int,
    dynamic_chars: dict[str, dict] | None = None,
    default_location: str = "office",
) -> dict:
    dyn = dynamic_chars or {}
    raw_speaker = str(
        raw_shot.get("speaker")
        or raw_shot.get("character")
        or raw_shot.get("char")
        or "narrator"
    ).strip()
    speaker_low = raw_speaker.lower()
    speaker = _SPEAKER_ALIAS_MAP.get(speaker_low, speaker_low)
    if speaker not in SPEAKER_STYLE and speaker not in dyn:
        norm_sp = _normalize_char_id(raw_speaker)
        speaker = _SPEAKER_ALIAS_MAP.get(norm_sp, norm_sp)
        if speaker not in SPEAKER_STYLE and speaker not in dyn:
            speaker = "narrator"

    style = SPEAKER_STYLE.get(speaker) or dyn.get(speaker) or SPEAKER_STYLE["narrator"]
    location = str(raw_shot.get("location") or default_location or "office").lower()
    if location not in ("office", "meeting_room"):
        location = "office"

    cam_name = str(raw_shot.get("camera", "")).strip()
    if location == "meeting_room":
        if cam_name == "outro_wide":
            cam = CAMERA_PRESETS["outro_meeting"]
        elif cam_name in ("wide_office", "chaos_pan", "wide_meeting"):
            cam = CAMERA_PRESETS["wide_meeting"]
        elif speaker != "narrator":
            cam = _get_character_cam_preset(speaker, "meeting_room", dyn, shot_index=index)
        else:
            cam = CAMERA_PRESETS["wide_meeting"]
    else:
        placements = raw_shot.get("placements", {})
        is_special_cam = (
            cam_name.startswith(("wide_", "chaos_", "outro_", "ots_", "fg_", "insert_", "cubicle_"))
            or bool(raw_shot.get("track_char"))
        )
        if not is_special_cam and isinstance(placements, dict) and speaker in placements and isinstance(placements[speaker], dict):
            pl = placements[speaker]
            pos_arr = pl.get("pos") or list(CORE_OFFICE_LAYOUT.get(speaker, {}).get("pos", (0.0, 0.0, 0.0)))
            yaw_val = float(pl.get("yaw", CORE_OFFICE_LAYOUT.get(speaker, {}).get("yaw", 0.0)))
            h_scale = float(CORE_OFFICE_LAYOUT.get(speaker, dyn.get(speaker, {})).get("height_scale", 1.0))
            seated_val = bool(pl.get("seated", CORE_OFFICE_LAYOUT.get(speaker, {}).get("seated", True)))
            cam = _cinematic_char_focus_preset(
                (float(pos_arr[0]), float(pos_arr[1]), float(pos_arr[2])),
                yaw_val,
                h_scale,
                seated=seated_val,
                angle_offset_deg=(16.0 if index % 2 == 1 else -16.0),
                cam_y_offset=(-0.14 if "low" in cam_name else 0.0),
            )
        elif cam_name in CAMERA_PRESETS and (cam_name != f"{speaker}_closeup" or index % 2 == 1):
            cam = CAMERA_PRESETS[cam_name]
        elif speaker in dyn or speaker in CORE_OFFICE_LAYOUT:
            cam = _get_character_cam_preset(speaker, "office", dyn, shot_index=index)
        else:
            cam = CAMERA_PRESETS.get(cam_name, CAMERA_PRESETS["wide_office"])

    text = str(
        raw_shot.get("text")
        or raw_shot.get("dialogue")
        or raw_shot.get("line")
        or raw_shot.get("caption")
        or ""
    ).strip() or "..."
    voice_text = str(raw_shot.get("voice_text") or text).strip() or text
    words = len(text.split())
    fallback_duration = max(1.6, min(4.0, 0.85 + words * 0.21))

    known_ids = set(SPEAKER_STYLE.keys()) | set(dyn.keys())
    raw_expr = raw_shot.get("expr", {})
    clean_expr: dict[str, str] = {}
    if isinstance(raw_expr, dict):
        for k, v in raw_expr.items():
            if k in known_ids and str(v) in VALID_EXPRS:
                clean_expr[k] = str(v)

    raw_actions = raw_shot.get("actions", {})
    clean_actions: dict[str, str] = {}
    if isinstance(raw_actions, dict):
        for k, v in raw_actions.items():
            act = str(v)
            if k in known_ids and act in VALID_ACTIONS and act:
                clean_actions[k] = act

    raw_poses = raw_shot.get("poses", {})
    clean_poses: dict[str, str] = {}
    if isinstance(raw_poses, dict) and raw_poses:
        for k, v in raw_poses.items():
            ps = str(v)
            if k in known_ids and ps in VALID_POSES and ps:
                clean_poses[k] = ps
    else:
        clean_poses = _infer_auto_poses(speaker, text, clean_expr, index)

    raw_vfx = raw_shot.get("vfx", {})
    clean_vfx: dict[str, str] = {}
    if isinstance(raw_vfx, dict):
        for k, v in raw_vfx.items():
            vf = str(v)
            if k in known_ids and vf in VALID_VFX and vf:
                clean_vfx[k] = vf

    raw_look = raw_shot.get("look_targets", {})
    clean_look: dict[str, str] = {}
    if isinstance(raw_look, dict):
        for k, v in raw_look.items():
            tgt = str(v)
            if k in known_ids and (tgt == "camera" or tgt in known_ids):
                clean_look[k] = tgt
    if speaker != "narrator" and speaker not in clean_look and not cam_name.startswith("ots_"):
        clean_look[speaker] = "camera"

    sfx = str(raw_shot.get("sfx", "")).strip().lower()
    if sfx not in VALID_SFX:
        sfx = ""

    shake = float(raw_shot.get("shake", 0.0))
    fov_from = float(raw_shot.get("fov_from", cam.get("fov_from", 48.0)))
    fov_to = float(raw_shot.get("fov_to", cam.get("fov_to", fov_from)))
    fov_punch = float(raw_shot.get("fov_punch", 0.0))
    tilt = float(raw_shot.get("tilt", 0.0))

    resolved: dict = {
        "index": index,
        "location": location,
        "speaker": speaker,
        "speaker_name": style["name"],
        "color": style["color"],
        "text": text,
        "subtitle_phrases": split_subtitle_phrases(text),
        "voice_text": voice_text,
        "duration": float(raw_shot.get("duration", fallback_duration)),
        "cam_from": cam["cam_from"],
        "cam_to": cam["cam_to"],
        "look_from": cam["look_from"],
        "look_to": cam["look_to"],
        "fov_from": fov_from,
        "fov_to": fov_to,
        "fov_punch": fov_punch,
        "speed_lines": bool(raw_shot.get("speed_lines", False)),
        "lights_dim": bool(raw_shot.get("lights_dim", False)),
        "stamp": str(raw_shot.get("stamp", "")),
        "black_card": str(raw_shot.get("black_card", "")),
        "expr": clean_expr,
        "actions": clean_actions,
        "poses": clean_poses,
        "vfx": clean_vfx,
        "look_targets": clean_look,
        "shake": shake,
        "tilt": tilt,
        "flash": bool(raw_shot.get("flash", False)),
        "sfx": sfx,
    }
    if isinstance(raw_shot.get("stamp_color"), list) and len(raw_shot["stamp_color"]) >= 3:
        resolved["stamp_color"] = raw_shot["stamp_color"][:3]
    if isinstance(raw_shot.get("placements"), dict) and raw_shot["placements"]:
        resolved["placements"] = raw_shot["placements"]
    if isinstance(raw_shot.get("walks"), list) and raw_shot["walks"]:
        resolved["walks"] = raw_shot["walks"]
    elif "walk" in raw_shot and isinstance(raw_shot["walk"], dict):
        resolved["walk"] = raw_shot["walk"]
    if raw_shot.get("track_char"):
        resolved["track_char"] = str(raw_shot["track_char"])
        if isinstance(raw_shot.get("track_offset"), list):
            resolved["track_offset"] = raw_shot["track_offset"]
        if "track_look_y" in raw_shot:
            resolved["track_look_y"] = float(raw_shot["track_look_y"])
    if isinstance(raw_shot.get("laptop_chat"), dict) and raw_shot["laptop_chat"]:
        resolved["laptop_chat"] = raw_shot["laptop_chat"]
    return resolved


def _extract_json_block(raw_text: str) -> dict | None:
    text = raw_text.strip()
    fence = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, flags=re.DOTALL)
    if fence:
        text = fence.group(1)
    else:
        start = text.find("{")
        end = text.rfind("}")
        if start != -1 and end > start:
            text = text[start : end + 1]
    try:
        parsed = json.loads(text)
        return parsed if isinstance(parsed, dict) else None
    except json.JSONDecodeError:
        return None


def _http_post_json(url: str, payload: dict, headers: dict, timeout: int = 35) -> dict:
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def record_upload_history(root: Path, episode: dict, video_id: str = "") -> None:
    """Persist uploaded episode slug & title locally so future runs never repeat content."""
    hist_path = root / "scenes" / "upload_history.json"
    hist_path.parent.mkdir(parents=True, exist_ok=True)
    data: dict = {"uploaded": []}
    if hist_path.exists():
        try:
            loaded = json.loads(hist_path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict) and isinstance(loaded.get("uploaded"), list):
                data = loaded
        except Exception:
            pass
    yt_title = str(episode.get("youtube_title") or "").strip()
    slug = str(episode.get("slug") or "").strip()
    title = str(episode.get("title") or "").strip()
    existing = data["uploaded"]
    if any(
        (video_id and it.get("video_id") == video_id)
        or (yt_title and it.get("youtube_title") == yt_title)
        for it in existing
        if isinstance(it, dict)
    ):
        return
    existing.append({
        "date": str(episode.get("date") or date.today().isoformat()),
        "slug": slug,
        "title": title,
        "youtube_title": yt_title,
        "video_id": video_id,
    })
    data["uploaded"] = existing[-300:]
    hist_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def _load_local_history_titles(root: Path) -> list[str]:
    hist_path = root / "scenes" / "upload_history.json"
    if not hist_path.exists():
        return []
    try:
        raw = json.loads(hist_path.read_text(encoding="utf-8"))
        titles: list[str] = []
        uploaded_list = raw.get("uploaded", []) if isinstance(raw, dict) else []
        for item in reversed(uploaded_list):
            if isinstance(item, dict):
                for key in ("youtube_title", "title", "slug"):
                    val = str(item.get(key, "")).strip()
                    if val and val not in titles:
                        titles.append(val)
        return titles
    except Exception:
        return []


def _compute_run_salt(root: Path, recent_titles: list[str] | None, day_string: str) -> int:
    same_day_count = 0
    hist_path = root / "scenes" / "upload_history.json"
    if hist_path.exists():
        try:
            raw = json.loads(hist_path.read_text(encoding="utf-8"))
            same_day_count = sum(
                1 for it in (raw.get("uploaded") or [])
                if isinstance(it, dict) and str(it.get("date", "")) == day_string
            )
        except Exception:
            same_day_count = 0
    gh_run = int(os.environ.get("GITHUB_RUN_NUMBER", "0") or 0)
    return len(recent_titles or []) + same_day_count + gh_run


def _get_recent_instagram_titles(max_results: int = 40) -> list[str]:
    titles: list[str] = []
    try:
        from upload_instagram import _graph_config, has_graph_api_credentials

        if not has_graph_api_credentials():
            return []
        base, _ver, user_id, token = _graph_config()
        url = f"{base}/{user_id}/media?fields=caption,timestamp&limit={max_results}&access_token={urllib.parse.quote(token)}"
        req = urllib.request.Request(url, method="GET")
        with urllib.request.urlopen(req, timeout=8) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        for item in data.get("data", []) or []:
            cap = str(item.get("caption", "")).strip()
            if not cap:
                continue
            first_line = cap.splitlines()[0].strip()
            if first_line and first_line not in titles:
                titles.append(first_line)
    except Exception:
        pass
    return titles


def _get_recent_youtube_titles(root: Path, max_results: int = 200) -> list[str]:
    local_titles: list[str] = _load_local_history_titles(root)
    ig_titles: list[str] = _get_recent_instagram_titles()
    yt_titles: list[str] = []
    cred_candidates = [
        (root / "token.json", ["https://www.googleapis.com/auth/youtube.readonly"]),
        (root / "token_channel.json", ["https://www.googleapis.com/auth/youtube"]),
    ]
    for token_path, fallback_scopes in cred_candidates:
        if not token_path.exists():
            continue
        try:
            import google_auth_httplib2
            from google.auth.transport.requests import Request
            from google.oauth2.credentials import Credentials
            from googleapiclient.discovery import build
            from googleapiclient.http import build_http

            raw_tok = json.loads(token_path.read_text(encoding="utf-8"))
            tok_scopes = raw_tok.get("scopes") or fallback_scopes
            creds = Credentials.from_authorized_user_file(str(token_path), tok_scopes)
            if not creds or not creds.valid:
                if creds and creds.expired and creds.refresh_token:
                    creds.refresh(Request())
                else:
                    continue
            http_client = build_http()
            http_client.timeout = 8
            yt = build("youtube", "v3", http=google_auth_httplib2.AuthorizedHttp(creds, http=http_client))
            ch = yt.channels().list(part="contentDetails", mine=True).execute()
            items = ch.get("items", [])
            if not items:
                continue
            uploads_id = items[0]["contentDetails"]["relatedPlaylists"]["uploads"]
            page_token = None
            fetched = 0
            while fetched < max_results:
                pl = yt.playlistItems().list(
                    part="snippet",
                    playlistId=uploads_id,
                    maxResults=min(50, max_results - fetched),
                    pageToken=page_token,
                ).execute()
                batch = pl.get("items", [])
                for it in batch:
                    t = str(it.get("snippet", {}).get("title", "")).strip()
                    if t and t not in yt_titles:
                        yt_titles.append(t)
                fetched += len(batch)
                page_token = pl.get("nextPageToken")
                if not page_token or not batch:
                    break
            break
        except Exception:
            continue
    return list(dict.fromkeys([*yt_titles, *ig_titles, *local_titles]))


def _norm_title_tokens(text: str) -> str:
    cleaned = re.sub(r"#\w+", "", text.lower())
    return re.sub(r"[^a-z0-9\s]", "", cleaned).strip()


_ARC_STOPWORDS = {
    "malik", "bunty", "goli", "shruti", "chacha", "kajal", "monty", "chintu", "tanvi", "mona",
    "office", "shorts", "part", "part1", "part2", "mein", "liye", "naam", "aur", "bhi", "par", "toh",
    "hai", "nahi", "kar", "kiya", "diya", "gaya", "gaye", "bana", "wale", "wala", "wali", "comedy",
    "kaand", "max", "pro", "lala", "boss", "employee", "employees", "corporate", "indian", "hindi",
    "hinglish", "viral", "funny", "brainrot", "drama", "story", "video", "subah", "aaj", "kal",
    "sirf", "bola", "bolke", "jab", "tab", "agar", "phir", "kyunki", "kya", "kyun", "sab", "kaam",
    "ghar", "bhai", "time", "late", "free", "best", "real", "twist", "scam", "desk", "cabin",
    "meeting", "salary", "chai", "client", "hoga", "raha", "rahi", "rahe", "mera", "tera", "uska",
    "uski", "apna", "apne", "naya", "naye", "new", "daily", "life", "work", "3d", "cartoon",
    "saala",
}


def _contains_overused_ai_trope(obj) -> bool:
    """Return True when a script/arc leans on the overused 'AI ka C / bhatija AI' bit."""
    if isinstance(obj, str):
        blob = obj.lower()
    elif isinstance(obj, dict):
        parts = [
            str(obj.get("slug", "")),
            str(obj.get("title", "")),
            str(obj.get("screen_title", "")),
            str(obj.get("youtube_title", "")),
            str(obj.get("cover_text", "")),
        ]
        for k in ("hook", "malik_rule", "bhatija_line", "goli_line", "bunty_reply", "shruti_burn", "malik_double", "chacha_twist"):
            if k in obj:
                parts.append(str(obj.get(k, "")))
        for s in obj.get("shots") or []:
            if isinstance(s, dict):
                parts.append(f"{s.get('text', '')} {s.get('stamp', '')}")
        blob = " ".join(parts).lower()
    else:
        blob = str(obj).lower()
    return any(tok in blob for tok in ("ai ka c", "ai ka chomu", "bhatija", "bhatije", "jarvis"))


def _pick_fresh_brainrot_angle(
    day_string: str,
    recent_titles: list[str] | None,
    run_salt: int = 0,
    topic_weights: dict[str, float] | None = None,
) -> str:
    """Rotate daily story angles while avoiding recent topics and overused bhatija/AI tropes."""
    from scripts.trending_seo import classify_episode_topic

    recent = recent_titles or []
    recent_topics = [
        classify_episode_topic(title=t, yt_title=t)["primary"]["id"]
        for t in recent[:4]
        if str(t).strip()
    ]
    cooldown_topics = set(recent_topics[:2])
    fresh: list[str] = []
    for ang in DAILY_BRAINROT_ANGLES:
        if _contains_overused_ai_trope(ang):
            continue
        ang_topic = classify_episode_topic(title=ang, yt_title=ang)["primary"]["id"]
        if ang_topic in cooldown_topics:
            continue
        ang_kw = _arc_keywords(ang)
        overlaps = any(len(ang_kw & _arc_keywords(t)) >= 2 for t in recent[:12])
        if not overlaps:
            fresh.append(ang)
    if not fresh:
        fresh = [ang for ang in DAILY_BRAINROT_ANGLES if not _contains_overused_ai_trope(ang)]
    if not fresh:
        fresh = list(DAILY_BRAINROT_ANGLES)

    day_ord = date.fromisoformat(day_string).toordinal()
    pos = (day_ord + max(0, int(run_salt))) % len(fresh)
    ordered = fresh[pos:] + fresh[:pos]
    if topic_weights:
        def _ang_score(ang: str) -> float:
            tid = classify_episode_topic(title=ang, yt_title=ang)["primary"]["id"]
            if tid in cooldown_topics:
                return -10.0
            return float(topic_weights.get(tid, 0.0))

        return max(ordered, key=_ang_score)
    return ordered[0]


def _arc_keywords(text: str) -> set[str]:
    clean = re.sub(r"#\w+", "", (text or "").lower())
    return {
        w for w in re.findall(r"[a-z0-9]+", clean)
        if (len(w) >= 4 or w.isdigit()) and w not in _ARC_STOPWORDS
    }


def _is_already_uploaded(arc: dict, recent_titles: list[str], min_kw_overlap: int = 2) -> bool:
    arc_yt = _norm_title_tokens(arc.get("youtube_title", ""))
    arc_title = _norm_title_tokens(arc.get("title", ""))
    arc_slug = _norm_title_tokens(str(arc.get("slug", "")).replace("_", " "))
    blob_low = f"{arc_yt} {arc_title} {arc_slug}".lower()
    if "lala" in blob_low:
        return True
    if not recent_titles:
        return False
    cand_kw = _arc_keywords(f"{arc.get('title', '')} {arc.get('youtube_title', '')}")
    needed = max(2, min_kw_overlap)
    for uploaded in recent_titles:
        up = _norm_title_tokens(uploaded)
        if not up:
            continue
        if (arc_yt and arc_yt == up) or (arc_title and arc_title in up) or (arc_slug and arc_slug in up):
            return True
        if len(cand_kw) >= needed and len(cand_kw & _arc_keywords(uploaded)) >= needed:
            return True
    return False


def _pick_non_repeating_arc(
    day_string: str,
    recent_titles: list[str],
    run_salt: int = 0,
    topic_weights: dict[str, float] | None = None,
) -> dict:
    from scripts.trending_seo import classify_episode_topic

    day_ord = date.fromisoformat(day_string).toordinal()
    n = len(BRAINROT_ARCS)
    pos = (day_ord + max(0, int(run_salt))) % n
    indices = list(range(n))
    random.Random("malik-cycle-v2").shuffle(indices)
    ordered = indices[pos:] + indices[:pos]

    recent_topics = [
        classify_episode_topic(title=t, yt_title=t)["primary"]["id"]
        for t in (recent_titles or [])[:4]
        if str(t).strip()
    ]
    cooldown_topics = set(recent_topics[:2])

    def _arc_topic(arc: dict) -> str:
        return classify_episode_topic(
            title=arc.get("title", ""),
            yt_title=arc.get("youtube_title", ""),
            slug=arc.get("slug", ""),
        )["primary"]["id"]

    fresh_non_trope = [
        BRAINROT_ARCS[idx]
        for idx in ordered
        if not _is_already_uploaded(BRAINROT_ARCS[idx], recent_titles)
        and _arc_topic(BRAINROT_ARCS[idx]) not in cooldown_topics
        and not _contains_overused_ai_trope(BRAINROT_ARCS[idx])
    ]
    unused_non_trope = [
        BRAINROT_ARCS[idx]
        for idx in ordered
        if not _is_already_uploaded(BRAINROT_ARCS[idx], recent_titles)
        and not _contains_overused_ai_trope(BRAINROT_ARCS[idx])
    ]
    unused = [BRAINROT_ARCS[idx] for idx in ordered if not _is_already_uploaded(BRAINROT_ARCS[idx], recent_titles)]
    pool = fresh_non_trope or unused_non_trope or unused or [BRAINROT_ARCS[idx] for idx in ordered]
    weights = topic_weights or {}
    if weights:
        def _arc_score(arc: dict) -> float:
            tid = _arc_topic(arc)
            pen = -5.0 if tid in cooldown_topics else 0.0
            return float(weights.get(tid, 0.0)) + pen

        return max(pool, key=_arc_score)
    return pool[0]


def _sanitize_malik_branding(obj):
    """Replace any Lala / Lala Ji / Lala company wording with Malik Ji."""
    if isinstance(obj, str):
        out = re.sub(r"\blala\s*ji\b", "Malik Ji", obj, flags=re.IGNORECASE)
        out = re.sub(r"\blalaji\b", "Malik Ji", out, flags=re.IGNORECASE)
        out = re.sub(r"\blala\s+company\b", "Malik Ji Pvt. Ltd.", out, flags=re.IGNORECASE)
        out = re.sub(r"\blala\b", "Malik", out, flags=re.IGNORECASE)
        out = re.sub(r"लाला\s*जी", "मालिक जी", out)
        out = re.sub(r"लालाजी", "मालिक जी", out)
        out = re.sub(r"लाला\s*कंपनी", "मालिक जी कंपनी", out)
        return out
    if isinstance(obj, list):
        return [_sanitize_malik_branding(x) for x in obj]
    if isinstance(obj, dict):
        return {k: _sanitize_malik_branding(v) for k, v in obj.items()}
    return obj


def _try_generate_ai_episode(
    day_string: str,
    topic: str | None = None,
    recent_titles: list[str] | None = None,
    run_salt: int = 0,
    topic_weights: dict[str, float] | None = None,
) -> dict | None:
    gemini_key = os.environ.get("GEMINI_API_KEY", "").strip()
    groq_key = os.environ.get("GROQ_API_KEY", "").strip()
    openai_key = os.environ.get("OPENAI_API_KEY", "").strip()
    if not (gemini_key or groq_key or openai_key):
        return None

    angle = _pick_fresh_brainrot_angle(
        day_string,
        recent_titles=recent_titles,
        run_salt=run_salt,
        topic_weights=topic_weights,
    )
    recent_block = ""
    if recent_titles:
        joined = "\n".join(f"- {t}" for t in recent_titles[:20])
        recent_block = (
            "\nAlready uploaded videos (DO NOT repeat or reuse these topics/jokes):\n"
            f"{joined}\n"
        )

    topic_line = (
        f"User Reference / Topic to remix: {topic}"
        if topic
        else (
            f"Create a totally fresh, viral, absurd Indian office brainrot story for {day_string}. "
            f"Inspiration angle for today: '{angle}' (make it original and hilarious)."
        )
    )
    top_shared_hint = ""
    if topic_weights:
        top_topics = [k for k, v in sorted(topic_weights.items(), key=lambda kv: kv[1], reverse=True) if v > 0][:3]
        if top_topics:
            top_shared_hint = f"Audience shares show high demand for these topics (prioritize when fitting): {', '.join(top_topics)}.\n"

    day_ord = date.fromisoformat(day_string).toordinal()
    today_slang = ROAST_SLANG_ROTATION[(day_ord + max(0, int(run_salt))) % len(ROAST_SLANG_ROTATION)]
    prompt = (
        "You write grounded, high-retention 3D Hindi/Hinglish Indian corporate comedy Shorts scripts for 'MALIK JI PRO MAX'.\n"
        "Match these two proven viral styles:\n"
        "1) Walk-and-Talk Relatable Office Satire Listicle ('5 Types of ...', '5 Stages of ...', '5 Scams of ...') where Shruti or Bunty walks down the central aisle past an employee sitting area of cubicles, cutting to seated coworkers with deadpan 1-liners (e.g. 'Sir, 5 minute ki call 2 ghante se chal rahi hai!') and ending with a comment-number CTA + funny follow line.\n"
        "2) Fast Multi-Gag Episodic Office Drama ('... • PART 1') with original Malik Ji Pvt. Ltd. corporate/startup comedy (Malik Ji's bizarre office policies, PA Kajal's dramatic memos, HR Monty's Fun-Friday/0%-hike scams, LinkedIn hustle stunts, client call chaos, WFH mixups), seated employees reacting at their cubicle desks, Chacha Ji register twists, WhatsApp laptop screen gags (camera='insert_laptop', unique group name like 'Malik Ji Squad'), floating time-skip cards (black_card='15 MINUTE BAAD\\nHR: Report bhejo!'), and a cliffhanger Part 2 ending.\n"
        "BRAND & COPYRIGHT RULE: NEVER copy or mention 'Lala', 'Lala Ji', or 'Lala company', and NEVER reuse reference phrases/jokes ('Office Family (48)', '9:01', 'Ek Naukri Jaayegi', 'Salary Ki Tareekh', '3 Ghante Baad', 'Passion se ghar') — create 100% original Malik Ji / Malik Ji Pro Max Pvt. Ltd. storylines inspired only by the pacing and editing style.\n"
        "COMEDY & LAUGHING BRAINROT VIBE (DEFAULT FOR EVERY VIDEO): Make every episode super punchy, chaotic, laugh-out-loud Hinglish Laughing Brainrot with `sfx='laugh'` on comedy punchlines (at least 3-4 shots per video!), comic actions (`big_head`, `hype`, `panic`, `sigma_lean`), and savage relatable office gags.\n"
        "BOSS-ABSENT BANTER & SPICY SLANG VARIETY RULE: Whenever Malik Ji is NOT in the room / behind Boss's back, employees (`goli`, `bunty`, `shruti`) roast Malik Ji's cheapskate habits, ₹0 budget, HR traps, or TODAY'S specific office incident using raw, funny, YouTube-safe Hinglish corporate slang & clever censored double-meaning puns (`gali chhoda`, `B...C... matlab Bina Chai`, `M...C... matlab Monday Chaos`, `L... lag gaye`, `G... faad`, `bakchod`, `ghanta`, `saala`, `kamina`, `fuddu`, `chhapri`, `bhaad mein jaaye` — NEVER explicit hate/NSFW slurs). When Malik Ji walks back in, they instantly flip to fake sweet praise ('Sir aap toh Elon Musk / visionary ho!').\n"
        f"TODAY'S FRESH ROAST SLANG FLAVOR (use a different punchy one each video, do NOT repeat 'AI ka C'): {today_slang}.\n"
        "STRICT ANTI-REPETITION RULE: NEVER repeat 'AI ka C', 'AI ka chomu', or 'bhatija' jokes unless the Topic explicitly asks for bhatija/AI — every video MUST explore a completely fresh corporate/office situation and different roast slang!\n\n"
        "Core cast speaker IDs: malik (cheapskate boss Malik Ji, seated behind boss desk), kajal (dramatic PA at her desk), monty (over-dramatic fake-sweet HR manager in left-back cubicle), bunty (Gen-Z employee seated in left cubicle), goli (cheeky unfiltered male coworker next to Bunty who gossips whenever boss is away), shruti (witty colleague seated in right cubicle), chacha (chai/samosa-loving senior uncle at his desk), narrator.\n"
        "Characters sit at their cubicle desks by default in the employee sitting area — only use walks when Shruti/Bunty/Goli/Monty walks down the central aisle (`x = -0.5..0.5`).\n"
        "If the topic/script introduces ANY new character (e.g. Client John, CA Verma), use snake_case speaker ID and include them in optional `characters` list.\n"
        f"Allowed cameras: {', '.join(CAMERA_PRESETS.keys())}.\n"
        f"Allowed expressions: {', '.join(sorted(VALID_EXPRS))}.\n"
        f"Allowed poses (per character dict): {', '.join(sorted(p for p in VALID_POSES if p))}.\n"
        "Allowed actions (per character dict): panic, hype, big_head, sigma_lean, float.\n"
        "Allowed vfx (per character dict): raincloud, sweatdrop, anger_vein.\n"
        f"Allowed sfx: {', '.join(sorted(s for s in VALID_SFX if s))}.\n"
        "INDIAN CORPORATE HINGLISH TALK STYLE: Characters MUST speak like real Gurgaon/Bengaluru/Mumbai corporate & IT colleagues chatting casually — mix everyday Hindi ('yaar', 'bhai', 'arre', 'kasam se', 'scene kya hai', 'chill maar', 'dimag ka dahi') with real corporate buzzwords ('quick sync-up', 'circle back', 'bandwidth', 'deliverables', 'EOD', 'escalation', 'appraisal', 'CTC', 'in-hand', 'notice period', 'WFH', 'townhall', 'weekend stretch', 'manager', 'HR'). NEVER write stiff textbook/shuddh Hindi.\n"
        "For EVERY shot, provide BOTH `text` (Romanized Hinglish for subtitles, e.g. 'Yaar manager ne 5-minute quick sync-up bolke 2 ghante kha liye!') AND `voice_text` (exact same Hinglish sentence with Hindi words in natural Devanagari AND corporate English buzzwords kept in English, e.g. 'यार manager ने five-minute quick sync-up बोलकर दो घंटे खा लिए!'). Always write character names in Devanagari inside voice_text: मालिक जी, काजल, मोंटी, बंटी, गोली, श्रुति, चाचा जी.\n"
        "Also make situations people tag colleagues in (salary day, appraisal, Monday morning, WFH) while keeping full variety across all office comedy themes.\n"
        f"{top_shared_hint}"
        "End every episode with a punchy ONE-WORD either/or 'Comment karo' question (e.g. 'Hike mila: 5% ya EXPOSURE? Comment karo!', NEVER 'Comment mein likho').\n"
        f"{topic_line}\n"
        f"{recent_block}"
        "Return ONLY valid JSON with keys: title (max 34 chars), screen_title (curious mixed-case Hinglish hook line max 56 chars like '1 tarikh ko salary ki jagah ye SMS aaya 😭'), "
        "cover_text (2 to 4 big uppercase words for cover e.g. 'SALARY NAHI SMS'), youtube_title (with #Shorts, max 95 chars), "
        "bgm_mood ('quirky'|'suspense'|'chaos'), location ('office'|'meeting_room'), "
        "optional notice_board, optional laptop_chat ({header, messages:[{text, mine}]}), "
        "optional characters, and shots (10-14 snappy shots using multiple cast speakers like malik/bunty/goli/shruti/monty/kajal/chacha, each 6-14 words with `speaker`, `text`, `voice_text`, `camera`, `poses`, `vfx`, and zero copied jokes)."
    )

    try:
        raw_content = ""
        if gemini_key:
            from scripts.natural_voice import generate_gemini_text

            try:
                raw_content = generate_gemini_text(
                    gemini_key,
                    prompt,
                    temperature=1.0,
                    max_output_tokens=2400,
                    response_mime_type="application/json",
                    timeout=25,
                    explicit_model=os.environ.get("GEMINI_MODEL", "").strip(),
                    max_models=6,
                    log_prefix="[Story]",
                    quiet=False,
                )
            except Exception as gem_exc:
                if not (groq_key or openai_key):
                    raise gem_exc
                raw_content = ""
        if not raw_content and (groq_key or openai_key):
            is_groq = bool(groq_key)
            api_key = groq_key if is_groq else openai_key
            url = (
                "https://api.groq.com/openai/v1/chat/completions"
                if is_groq
                else "https://api.openai.com/v1/chat/completions"
            )
            model = os.environ.get(
                "GROQ_MODEL" if is_groq else "OPENAI_MODEL",
                "llama-3.3-70b-versatile" if is_groq else "gpt-4o-mini",
            )
            resp = _http_post_json(
                url,
                {
                    "model": model,
                    "messages": [{"role": "user", "content": prompt}],
                    "temperature": 1.0,
                    "response_format": {"type": "json_object"},
                },
                {
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {api_key}",
                },
            )
            raw_content = resp["choices"][0]["message"]["content"]

        parsed = _extract_json_block(raw_content)
        if not parsed or not isinstance(parsed.get("shots"), list) or len(parsed["shots"]) < 5:
            return None
        parsed = _sanitize_malik_branding(parsed)
        valid_shots: list[dict] = []
        non_narrator_speakers: set[str] = set()
        total_spoken_words = 0
        for rs in parsed["shots"]:
            if not isinstance(rs, dict):
                continue
            sp_raw = str(rs.get("speaker") or rs.get("character") or rs.get("char") or "narrator").strip()
            sp_low = _SPEAKER_ALIAS_MAP.get(sp_raw.lower(), _normalize_char_id(sp_raw))
            txt = str(rs.get("text") or rs.get("dialogue") or rs.get("line") or "").strip()
            word_tokens = re.findall(r"[A-Za-z0-9\u0900-\u097F]+", txt)
            if len(word_tokens) >= 3:
                rs["speaker"] = sp_low if sp_low in SPEAKER_STYLE else sp_raw
                rs["text"] = txt
                valid_shots.append(rs)
                total_spoken_words += len(word_tokens)
                if rs["speaker"] != "narrator":
                    non_narrator_speakers.add(rs["speaker"])
        if len(valid_shots) < max(5, int(len(parsed["shots"]) * 0.7)) or total_spoken_words < 36 or len(non_narrator_speakers) < 2:
            print(
                f"  [Story] AI script incomplete (valid_shots={len(valid_shots)}/{len(parsed['shots'])}, "
                f"words={total_spoken_words}, cast={len(non_narrator_speakers)}); selecting fresh catalog episode."
            )
            return None
        parsed["shots"] = valid_shots
        if not topic and (_contains_overused_ai_trope(parsed) or _is_already_uploaded(parsed, recent_titles or [], min_kw_overlap=3)):
            print("  [Story] AI script overlapped existing topic or repeated 'AI ka C / bhatija'; selecting fresh catalog episode.")
            return None
        return parsed
    except (urllib.error.URLError, KeyError, IndexError, TimeoutError, ValueError, RuntimeError) as exc:
        print(f"  [Story] AI generator unavailable ({exc}); using procedural brainrot engine.")
        return None


def _build_procedural_brainrot_episode(
    day_string: str,
    episode_idx: int | None = None,
    topic: str | None = None,
    recent_titles: list[str] | None = None,
    run_salt: int = 0,
    topic_weights: dict[str, float] | None = None,
) -> dict:
    location = _detect_location_from_text(topic or "", default="office")
    new_char_names = _extract_new_characters_from_prompt(topic or "")

    # Prefer an unused Format A / B cinematic episode first; if all fixed catalog episodes
    # were already used, fall through to fresh procedural Laughing Brainrot remixes instead of repeating!
    if location != "meeting_room" and not new_char_names and not topic:
        if episode_idx is not None:
            return pick_cinematic_episode(
                day_string=day_string,
                episode_idx=episode_idx,
                recent_titles=recent_titles,
                topic=topic,
                run_salt=run_salt,
                topic_weights=topic_weights,
            )
        cand_ep = pick_cinematic_episode(
            day_string=day_string,
            episode_idx=None,
            recent_titles=recent_titles,
            topic=topic,
            run_salt=run_salt,
            topic_weights=topic_weights,
        )
        if not _is_already_uploaded(cand_ep, recent_titles or []):
            return cand_ep

    seed_hex = hashlib.sha256(f"{day_string}:{run_salt}:{topic or ''}".encode("utf-8")).hexdigest()
    rng = random.Random(int(seed_hex[:16], 16))

    if episode_idx is not None:
        arc = BRAINROT_ARCS[episode_idx % len(BRAINROT_ARCS)]
    else:
        arc = _pick_non_repeating_arc(day_string, recent_titles or [], run_salt=run_salt, topic_weights=topic_weights)
        if topic:
            topic_words = set(re.findall(r"[a-z0-9]+", topic.lower()))
            best_score = 0
            for cand in BRAINROT_ARCS:
                if _is_already_uploaded(cand, recent_titles or []):
                    continue
                cand_blob = f"{cand['slug']} {cand['title']} {cand['youtube_title']}".lower()
                sc = sum(1 for w in topic_words if len(w) >= 3 and w in cand_blob)
                if sc > best_score:
                    best_score = sc
                    arc = cand

    dynamic_chars: dict[str, dict] = {}
    for idx, arc_char in enumerate(arc.get("characters") or []):
        if isinstance(arc_char, dict):
            raw_c = str(arc_char.get("label") or arc_char.get("id") or "").strip()
            if not raw_c:
                continue
            spec = _infer_dynamic_character_spec(raw_c, idx, script_context=topic or "")
            spec.update({k: v for k, v in arc_char.items() if v is not None})
            dynamic_chars[spec["id"]] = spec
    for cname in new_char_names:
        cid_cand = _normalize_char_id(cname)
        if cid_cand not in dynamic_chars:
            spec = _infer_dynamic_character_spec(cname, len(dynamic_chars), script_context=topic or "")
            dynamic_chars[spec["id"]] = spec

    hook_text, hook_voice = arc["hook"]
    rule_text, rule_voice, rule_stamp = arc["malik_rule"]
    bhatija_line = arc.get("bhatija_line")
    kajal_text, kajal_voice, kajal_stamp = arc.get("kajal_note") or rng.choice(KAJAL_SECRETARY_NOTES)
    bunty_text, bunty_voice = arc["bunty_reply"]
    shruti_text, shruti_voice, shruti_stamp = arc["shruti_burn"]
    monty_line = arc.get("monty_line")
    double_text, double_voice, double_stamp = arc["malik_double"]
    chacha_text, chacha_voice, chacha_stamp = arc["chacha_twist"]

    black_card = rng.choice(REMIX_BLACK_CARDS)
    outro_text, outro_voice, outro_stamp = rng.choice(REMIX_OUTROS)
    malik_act = rng.choice(MALIK_BRAINROT_ACTIONS)
    kajal_act = rng.choice(KAJAL_BRAINROT_ACTIONS)
    bunty_act = rng.choice(BUNTY_BRAINROT_ACTIONS)
    monty_act = rng.choice(MONTY_BRAINROT_ACTIONS)
    goli_act = rng.choice(GOLI_BRAINROT_ACTIONS)
    banter_idx = (date.fromisoformat(day_string).toordinal() + max(0, int(run_salt))) % len(GOLI_BOSS_ABSENT_BANTER)
    goli_text, goli_voice, goli_stamp = arc.get("goli_line") or GOLI_BOSS_ABSENT_BANTER[banter_idx]
    chacha_act = rng.choice(CHACHA_BRAINROT_ACTIONS)

    title = arc["title"]
    yt_title = arc["youtube_title"]
    if _is_already_uploaded(arc, recent_titles or []) and not topic:
        remix_angle = _pick_fresh_brainrot_angle(
            day_string,
            recent_titles=recent_titles,
            run_salt=run_salt,
            topic_weights=topic_weights,
        )
        title = f"{remix_angle[:24].upper()} 😂"
        yt_title = f"{remix_angle[:54].capitalize()} 😂"
        hook_text = f"Breaking Brainrot! {remix_angle[:45]} — aur Goli ne sab bol diya!"
        hook_voice = f"ब्रेकिंग ब्रेनरॉट! {hook_voice}"
    meeting_board = "EMERGENCY MEETING\nQ4 TARGET: +500%\nBUDGET: ₹0"
    if topic:
        clean_topic = " ".join(topic.strip().split())
        if clean_topic:
            short_topic = clean_topic[:26].upper()
            title = f"{short_topic} 💀"
            yt_title = f"{clean_topic[:55]} 😂 | Malik Ji Pro Max #Shorts"
            if location == "meeting_room":
                hook_text = f"Emergency Meeting Room mein bawal! {clean_topic[:36]}!"
                hook_voice = f"इमरजेंसी मीटिंग रूम में बवाल! {hook_voice}"
                meeting_board = f"MEETING AGENDA:\n{clean_topic[:28].upper()}\nBUDGET: ₹500"
            else:
                hook_text = f"Breaking Story ({clean_topic[:32]}): {hook_text}"
                hook_voice = f"ब्रेकिंग स्टोरी! {hook_voice}"

    wide_cam = "wide_meeting" if location == "meeting_room" else "wide_office"
    outro_cam = "outro_meeting" if location == "meeting_room" else "outro_wide"

    shots: list[dict] = [
        {
            "speaker": "narrator",
            "location": location,
            "camera": wide_cam,
            "text": hook_text,
            "voice_text": hook_voice,
            "stamp": "MEETING ROOM 🚨" if location == "meeting_room" else "BRAINROT ALERT 🚨",
            "stamp_color": [1.0, 0.85, 0.30],
            "sfx": "boom",
            "flash": True,
            "expr": {"shruti": "tired", "malik": "smug", "kajal": "smug", "monty": "smug"},
        },
        {
            "speaker": "malik",
            "location": location,
            "camera": "malik_closeup",
            "text": rule_text,
            "voice_text": rule_voice,
            "stamp": rule_stamp,
            "stamp_color": [1.0, 0.78, 0.45],
            "sfx": "boom",
            "expr": {"malik": "angry"},
            "actions": {"malik": malik_act} if malik_act else {},
        },
    ]

    if bhatija_line and "bhatija" in dynamic_chars:
        bh_text, bh_voice, bh_stamp = bhatija_line
        shots.append(
            {
                "speaker": "bhatija",
                "location": location,
                "camera": "bhatija_closeup",
                "text": bh_text,
                "voice_text": bh_voice,
                "stamp": bh_stamp,
                "stamp_color": [0.75, 0.92, 1.0],
                "sfx": "laugh",
                "expr": {"bhatija": "smug"},
                "actions": {"bhatija": "sigma_lean"},
            }
        )

    if new_char_names and dynamic_chars:
        for d_idx, (cid, spec) in enumerate(dynamic_chars.items()):
            if cid == "bhatija" and bhatija_line:
                continue
            d_label = spec["label"].title()
            if d_idx == 0:
                d_line = f"Malik Ji, yeh {clean_topic[:24] if topic else 'naya rule'} meeting mein pass nahi ho sakta!"
            else:
                d_line = f"Wait... {d_label} bhi shock mein hai! Yeh company chala kaise rahe ho?!"
            shots.append(
                {
                    "speaker": cid,
                    "location": location,
                    "camera": f"{cid}_closeup",
                    "text": d_line,
                    "voice_text": d_line,
                    "stamp": f"NEW ENTRY: {spec['label'][:14]} ⚡",
                    "stamp_color": [0.75, 0.92, 1.0],
                    "sfx": "glitch",
                    "expr": {cid: "shocked" if d_idx % 2 == 0 else "angry"},
                }
            )
    elif not (bhatija_line and "bhatija" in dynamic_chars):
        use_monty = bool(monty_line) or (rng.random() < 0.5)
        if use_monty and not arc.get("kajal_note"):
            monty_text, monty_voice, monty_stamp = monty_line or rng.choice(MONTY_HR_NOTES)
            shots.append(
                {
                    "speaker": "monty",
                    "location": location,
                    "camera": rng.choice(["monty_closeup", "monty_zoom"]),
                    "text": monty_text,
                    "voice_text": monty_voice,
                    "stamp": monty_stamp,
                    "stamp_color": [0.68, 0.98, 0.90],
                    "sfx": "ding",
                    "expr": {"monty": "smug"},
                    "actions": {"monty": monty_act} if monty_act else {},
                }
            )
        else:
            shots.append(
                {
                    "speaker": "kajal",
                    "location": location,
                    "camera": rng.choice(["kajal_closeup", "kajal_zoom"]),
                    "text": kajal_text,
                    "voice_text": kajal_voice,
                    "stamp": kajal_stamp,
                    "stamp_color": [1.0, 0.80, 0.90],
                    "sfx": "ding",
                    "expr": {"kajal": "smug"},
                    "actions": {"kajal": kajal_act} if kajal_act else {},
                }
            )
            if monty_line:
                monty_text, monty_voice, monty_stamp = monty_line
                shots.append(
                    {
                        "speaker": "monty",
                        "location": location,
                        "camera": rng.choice(["monty_closeup", "monty_zoom"]),
                        "text": monty_text,
                        "voice_text": monty_voice,
                        "stamp": monty_stamp,
                        "stamp_color": [0.68, 0.98, 0.90],
                        "sfx": "ding",
                        "expr": {"monty": "smug"},
                    }
                )

    bunty_shot: dict = {
        "speaker": "bunty",
        "location": location,
        "camera": "bunty_closeup",
        "text": bunty_text,
        "voice_text": bunty_voice,
        "sfx": "glitch",
        "expr": {"bunty": "shocked"},
        "actions": {"bunty": bunty_act} if bunty_act else {},
    }
    shots.append(bunty_shot)

    shots.extend([
        {
            "speaker": "goli",
            "location": location,
            "camera": rng.choice(["goli_closeup", "goli_zoom"]),
            "text": goli_text,
            "voice_text": goli_voice,
            "stamp": goli_stamp,
            "stamp_color": [1.0, 0.76, 0.42],
            "sfx": "laugh",
            "expr": {"goli": "smug"},
            "actions": {"goli": goli_act} if goli_act else {},
        },
        {
            "speaker": "shruti",
            "location": location,
            "camera": rng.choice(["shruti_zoom", "shruti_closeup"]),
            "text": shruti_text,
            "voice_text": shruti_voice,
            "stamp": shruti_stamp,
            "stamp_color": [0.88, 0.76, 1.0],
            "sfx": "laugh",
            "expr": {"shruti": "smug"},
        },
        {
            "speaker": "narrator",
            "location": location,
            "camera": wide_cam,
            "text": "Aur phir poori meeting room ka system hang ho gaya!" if location == "meeting_room" else "Aur phir office ka dimaag poora hang ho gaya!",
            "voice_text": "और फिर पूरी मीटिंग रूम का सिस्टम हैंग हो गया!" if location == "meeting_room" else "और फिर ऑफ़िस का दिमाग़ पूरा हैंग हो गया!",
            "black_card": black_card,
            "sfx": "glitch",
            "flash": True,
        },
        {
            "speaker": "malik",
            "location": location,
            "camera": rng.choice(["malik_closeup", "malik_pan"]),
            "text": double_text,
            "voice_text": double_voice,
            "stamp": double_stamp,
            "stamp_color": [1.0, 0.68, 0.68],
            "sfx": "chaos",
            "flash": True,
            "expr": {"malik": "angry"},
            "actions": {"bunty": "panic", "goli": "panic"},
        },
        {
            "speaker": "chacha",
            "location": location,
            "camera": rng.choice(["chacha_zoom", "chacha_closeup"]),
            "text": chacha_text,
            "voice_text": chacha_voice,
            "stamp": chacha_stamp,
            "stamp_color": [0.70, 1.0, 0.78],
            "sfx": "laugh",
            "expr": {"chacha": "smug", "bunty": "shocked"},
            "actions": {"chacha": chacha_act} if chacha_act else {},
        },
        {
            "speaker": "narrator",
            "location": location,
            "camera": outro_cam,
            "text": outro_text,
            "voice_text": outro_voice,
            "stamp": outro_stamp,
            "sfx": "ding",
        },
    ])

    return {
        "slug": arc.get("slug", ""),
        "title": title,
        "screen_title": arc.get("screen_title", ""),
        "cover_text": arc.get("cover_text", ""),
        "youtube_title": yt_title,
        "location": location,
        "meeting_board": meeting_board,
        "characters": list(dynamic_chars.values()),
        "shots": shots,
    }


_SPEAKER_ALIAS_MAP = {
    "malik": "malik",
    "malik ji": "malik",
    "malikji": "malik",
    "boss": "malik",
    "bansal": "malik",
    "bansal ji": "malik",
    "मालिक": "malik",
    "मालिक जी": "malik",
    "kajal": "kajal",
    "kajal pa": "kajal",
    "kajal (pa)": "kajal",
    "mona": "kajal",
    "mona pa": "kajal",
    "mona (pa)": "kajal",
    "pa": "kajal",
    "secretary": "kajal",
    "काजल": "kajal",
    "मोना": "kajal",
    "monty": "monty",
    "monty hr": "monty",
    "monty (hr)": "monty",
    "hr monty": "monty",
    "hr": "monty",
    "मोंटी": "monty",
    "एचआर": "monty",
    "bunty": "bunty",
    "chintu": "bunty",
    "बंटी": "bunty",
    "चिंटू": "bunty",
    "goli": "goli",
    "गोली": "goli",
    "shruti": "shruti",
    "tanvi": "shruti",
    "श्रुति": "shruti",
    "तन्वी": "shruti",
    "chacha": "chacha",
    "chacha ji": "chacha",
    "chachaji": "chacha",
    "uncle": "chacha",
    "चाचा": "chacha",
    "चाचा जी": "chacha",
    "narrator": "narrator",
    "सूत्रधार": "narrator",
}

_GENERIC_SPEAKER_SPLIT_RE = re.compile(
    r"(?<!\S)([A-Za-z\u0900-\u097F][A-Za-z0-9\u0900-\u097F ._()'-]{0,28}?)\s*:",
    flags=re.UNICODE,
)
_SCENE_SPLIT_RE = re.compile(r"(?<!\S)(Scene\s+\d+\b)", flags=re.IGNORECASE)
_SCENE_LINE_RE = re.compile(r"^Scene\s+\d+\s*(?:[–—\-:]\s*(.*))?$", flags=re.IGNORECASE)
_LOCATION_LINE_RE = re.compile(r"^(?:Location|Setting|Room|Place)\s*:\s*(.+)$", flags=re.IGNORECASE)
_STAGE_CUE_RE = re.compile(r"\(([^)]{1,45})\)")
_TRAILING_STAGE_RE = re.compile(
    r"\s*(?:\(?\s*(?:everyone laughs|all laugh|laughing|end scene|the end)\s*\.?!?\)?)\s*$",
    flags=re.IGNORECASE,
)


def _clean_script_line_formatting(line: str) -> str:
    """Strip markdown bold/headings, list bullets, and timestamps without losing dialogue."""
    cleaned = line.strip()
    cleaned = re.sub(r"^\s*(?:\[\d{1,2}:\d{2}(?::\d{2})?\]|\d{1,2}:\d{2}(?::\d{2})?)\s*[-–—]?\s*", "", cleaned)
    cleaned = re.sub(r"^\s*(?:#{1,6}\s+|[-*•]\s+|\d{1,3}[.)]\s+)", "", cleaned)
    # Convert **Speaker:** or **Speaker**: to Speaker:
    cleaned = re.sub(r"\*\*([^*:]{1,32}?)\*\*\s*:", r"\1:", cleaned)
    cleaned = re.sub(r"\*\*([^*:]{1,32}?):\*\*", r"\1:", cleaned)
    cleaned = re.sub(r"__([^_:]{1,32}?)__\s*:", r"\1:", cleaned)
    return cleaned.strip()


def _split_long_dialogue(dialogue: str, max_words: int = 18) -> list[str]:
    """Split long monologues into readable subtitle-sized chunks without dropping any words."""
    words = dialogue.split()
    if len(words) <= max_words:
        return [dialogue]

    sentences = [s.strip() for s in re.split(r"(?<=[.!?।])\s+", dialogue) if s.strip()]
    chunks: list[str] = []
    current: list[str] = []

    def _flush() -> None:
        if current:
            chunks.append(" ".join(current))
            current.clear()

    for sent in sentences:
        sent_words = sent.split()
        if len(sent_words) <= max_words:
            if current and len(current) + len(sent_words) > max_words:
                _flush()
            current.extend(sent_words)
            continue

        _flush()
        # Break very long single sentence at commas/clauses or max_words boundaries
        clauses = [c.strip() for c in re.split(r"(?<=[,;:])\s+", sent) if c.strip()]
        for clause in clauses:
            cw = clause.split()
            if len(cw) <= max_words:
                if current and len(current) + len(cw) > max_words:
                    _flush()
                current.extend(cw)
            else:
                _flush()
                for idx in range(0, len(cw), max_words):
                    chunks.append(" ".join(cw[idx : idx + max_words]))
        _flush()

    _flush()
    return chunks or [dialogue]


def _split_custom_script_lines(raw_text: str) -> list[str]:
    normalized = raw_text.replace("\r\n", "\n").replace("\r", "\n").strip()
    cleaned_lines = [_clean_script_line_formatting(ln) for ln in normalized.splitlines()]
    normalized = "\n".join(ln for ln in cleaned_lines if ln)
    normalized = _SCENE_SPLIT_RE.sub(r"\n\1", normalized)

    def _split_speaker(match: re.Match) -> str:
        cand = match.group(1).strip()
        cand_low = cand.lower()
        if cand_low in _NON_SPEAKER_PREFIXES or cand_low.isdigit():
            return match.group(0)
        if cand_low in ("location", "setting", "room", "place"):
            return f"\n{cand}:"
        if cand_low in _SPEAKER_ALIAS_MAP or len(cand.split()) <= 3:
            return f"\n{cand}:"
        return match.group(0)

    normalized = _GENERIC_SPEAKER_SPLIT_RE.sub(_split_speaker, normalized)
    return [_clean_script_line_formatting(line) for line in normalized.splitlines() if line.strip()]


def _infer_line_expr(speaker: str, line_text: str, cue_text: str = "") -> dict[str, str]:
    combined = f"{line_text} {cue_text}".lower()
    for expr_name in ("angry", "shocked", "tired", "smug"):
        if expr_name in cue_text.lower():
            return {speaker: expr_name}
    if speaker == "malik":
        if "!" in line_text or "?" in line_text or any(w in combined for w in ("दोगुना", "अरे", "क्या बोला", "कॉमेडी", "खत्म", "fired", "cut")):
            return {"malik": "angry"}
        return {"malik": "smug"}
    if speaker == "bunty":
        if "?" in line_text or any(w in combined for w in ("भाई", "फैमिली", "सैलरी", "दोगुनी", "sir", "kya")):
            return {"bunty": "shocked"}
        return {"bunty": "tired"}
    if speaker in ("shruti", "kajal", "monty", "chacha", "goli"):
        return {speaker: "smug"}
    if "?" in line_text or "!" in line_text:
        return {speaker: "shocked"}
    return {speaker: "smug"}


def _parse_custom_script_episode(script_text: str, day_string: str) -> dict | None:
    """Parse a user-supplied multi-line or flattened Scene/Speaker script (with dynamic chars & rooms) into 3D shots."""
    lines = _split_custom_script_lines(script_text)
    if not lines:
        return None

    camera_by_speaker = {
        "malik": "malik_closeup",
        "kajal": "kajal_closeup",
        "monty": "monty_closeup",
        "bunty": "bunty_closeup",
        "goli": "goli_closeup",
        "shruti": "shruti_closeup",
        "chacha": "chacha_closeup",
        "narrator": "wide_office",
    }

    parsed_shots: list[dict] = []
    dynamic_chars: dict[str, dict] = {}
    current_location = _detect_location_from_text(script_text, default="office")
    pending_scene_stamp = ""
    first_scene_title = ""
    saw_laugh = False
    meeting_board = ""

    for line in lines:
        scene_match = _SCENE_LINE_RE.match(line)
        if scene_match:
            scene_label = (scene_match.group(1) or "").strip(" –—-:")
            current_location = _detect_location_from_text(line, default=current_location)
            if scene_label:
                if not first_scene_title:
                    first_scene_title = scene_label
                pending_scene_stamp = scene_label.upper()[:24]
                if current_location == "meeting_room" and not meeting_board:
                    meeting_board = f"MEETING:\n{scene_label.upper()[:26]}"
            continue

        loc_match = _LOCATION_LINE_RE.match(line)
        if loc_match:
            loc_val = loc_match.group(1).strip()
            current_location = _detect_location_from_text(loc_val, default=current_location)
            if not first_scene_title:
                first_scene_title = loc_val
            if current_location == "meeting_room" and not meeting_board:
                meeting_board = f"MEETING:\n{loc_val.upper()[:26]}"
            continue

        if _TRAILING_STAGE_RE.fullmatch(line):
            saw_laugh = True
            continue

        # Bracketed scene/location cue like [Meeting Room]
        if line.startswith("[") and line.endswith("]"):
            current_location = _detect_location_from_text(line, default=current_location)
            pending_scene_stamp = line.strip("[] ").upper()[:24]
            continue

        sp_match = re.match(r"^([A-Za-z\u0900-\u097F][A-Za-z0-9\u0900-\u097F ._()'-]{0,28}?)\s*:\s*(.+)$", line)
        if not sp_match:
            current_location = _detect_location_from_text(line, default=current_location)
            if parsed_shots:
                combined = f"{parsed_shots[-1]['text']} {line}".strip()
                if len(combined.split()) <= 18:
                    parsed_shots[-1]["text"] = combined
                    parsed_shots[-1]["voice_text"] = combined.replace("Malik Ji", "मालिक जी").replace("malik ji", "मालिक जी")
                    parsed_shots[-1]["duration"] = round(max(1.8, 0.90 + len(combined.split()) * 0.28), 2)
                else:
                    prev = parsed_shots[-1]
                    for part in _split_long_dialogue(line, max_words=18):
                        pw = len(part.split())
                        parsed_shots.append({
                            "speaker": prev["speaker"],
                            "location": current_location,
                            "camera": prev["camera"],
                            "text": part,
                            "voice_text": part.replace("Malik Ji", "मालिक जी").replace("malik ji", "मालिक जी"),
                            "duration": round(max(1.8, 0.90 + pw * 0.28), 2),
                            "expr": dict(prev.get("expr", {})),
                            "actions": {},
                            "sfx": "",
                        })
            continue

        raw_name = sp_match.group(1).strip()
        alias = raw_name.lower()
        if alias in _NON_SPEAKER_PREFIXES:
            continue

        if alias in _SPEAKER_ALIAS_MAP:
            speaker = _SPEAKER_ALIAS_MAP[alias]
        else:
            speaker = _normalize_char_id(raw_name)
            if speaker not in SPEAKER_STYLE and speaker not in dynamic_chars:
                dynamic_chars[speaker] = _infer_dynamic_character_spec(
                    raw_name,
                    len(dynamic_chars),
                    script_context=script_text,
                )

        dialogue = sp_match.group(2).strip()
        if _TRAILING_STAGE_RE.search(dialogue):
            saw_laugh = True
            dialogue = _TRAILING_STAGE_RE.sub("", dialogue).strip()

        cues = " ".join(_STAGE_CUE_RE.findall(dialogue))
        if cues:
            current_location = _detect_location_from_text(cues, default=current_location)
            dialogue = _STAGE_CUE_RE.sub("", dialogue).strip()
        if not dialogue:
            continue

        actions: dict[str, str] = {}
        if "panic" in cues.lower():
            actions[speaker] = "panic"
        elif "sigma" in cues.lower():
            actions[speaker] = "sigma_lean"
        elif "hype" in cues.lower():
            actions[speaker] = "hype"

        dialogue_chunks = _split_long_dialogue(dialogue, max_words=18)
        for chunk_idx, chunk_text in enumerate(dialogue_chunks):
            words = len(chunk_text.split())
            est_duration = max(1.8, 0.90 + words * 0.28)
            shot: dict = {
                "speaker": speaker,
                "location": current_location,
                "camera": camera_by_speaker.get(speaker, f"{speaker}_closeup"),
                "text": chunk_text,
                "voice_text": chunk_text.replace("Malik Ji", "मालिक जी").replace("malik ji", "मालिक जी"),
                "duration": round(est_duration, 2),
                "expr": _infer_line_expr(speaker, chunk_text, cues) if speaker != "narrator" else {},
                "actions": actions if chunk_idx == 0 else {},
                "sfx": (
                    ("boom" if ("!" in chunk_text and speaker == "malik") else ("ding" if "?" in chunk_text else ""))
                    if chunk_idx == 0
                    else ""
                ),
            }
            if pending_scene_stamp:
                shot["stamp"] = pending_scene_stamp
                pending_scene_stamp = ""
            parsed_shots.append(shot)

    # If user gave a long narrative script without Speaker: labels, keep the ENTIRE prose as narrator shots
    if len(parsed_shots) < 2:
        total_words = len(script_text.split())
        sentence_count = len([s for s in re.split(r"[.!?।\n]+", script_text) if s.strip()])
        if total_words >= 18 or sentence_count >= 3:
            prose_loc = _detect_location_from_text(script_text, default="office")
            for ln in lines:
                if _SCENE_LINE_RE.match(ln) or _LOCATION_LINE_RE.match(ln):
                    prose_loc = _detect_location_from_text(ln, default=prose_loc)
                    continue
                for chunk_text in _split_long_dialogue(ln, max_words=18):
                    cw = len(chunk_text.split())
                    parsed_shots.append({
                        "speaker": "narrator",
                        "location": prose_loc,
                        "camera": "wide_meeting" if prose_loc == "meeting_room" else "wide_office",
                        "text": chunk_text,
                        "voice_text": chunk_text.replace("Malik Ji", "मालिक जी").replace("malik ji", "मालिक जी"),
                        "duration": round(max(1.8, 0.90 + cw * 0.28), 2),
                        "expr": {},
                        "actions": {},
                        "sfx": "boom" if not parsed_shots else "",
                    })
        else:
            return None

    if saw_laugh and parsed_shots:
        if not parsed_shots[-1].get("stamp"):
            parsed_shots[-1]["stamp"] = "HAHAHA 😂"
        parsed_shots[-1]["sfx"] = parsed_shots[-1].get("sfx") or "ding"

    any_meeting = any(s.get("location") == "meeting_room" for s in parsed_shots)
    dominant_location = "meeting_room" if any_meeting else "office"
    title_base = first_scene_title or ("MEETING ROOM DRAMA" if dominant_location == "meeting_room" else "MALIK JI OFFICE DRAMA")
    title = f"{title_base[:28].upper()} 😂"
    yt_title = f"{title_base[:55]} 😂 | Malik Ji Pro Max #Shorts"
    return {
        "title": title,
        "youtube_title": yt_title,
        "location": dominant_location,
        "meeting_board": meeting_board or "Q4 MEETING AGENDA\n1. NO SALARY HIKE\n2. MORE CHAI",
        "characters": list(dynamic_chars.values()),
        "shots": parsed_shots,
    }


def resolve_episode_or_topic(
    raw_episode: str | int | None,
    raw_topic: str | None = None,
) -> tuple[int | None, str | None]:
    """Allow --episode to be either an integer template index or a pasted script/topic (or .txt path)."""
    clean_topic = (raw_topic or "").strip() or None
    if clean_topic and len(clean_topic) < 260 and "\n" not in clean_topic:
        cand_path = Path(clean_topic)
        if cand_path.is_file():
            clean_topic = cand_path.read_text(encoding="utf-8").strip() or clean_topic

    if raw_episode is None:
        return None, clean_topic
    if isinstance(raw_episode, int):
        return raw_episode, clean_topic
    text = str(raw_episode).strip()
    if not text:
        return None, clean_topic
    if re.fullmatch(r"[+-]?\d+", text):
        return int(text), clean_topic
    cand_ep_path = Path(text)
    if len(text) < 260 and "\n" not in text and cand_ep_path.is_file():
        text = cand_ep_path.read_text(encoding="utf-8").strip() or text
    return None, (clean_topic or text)


def _build_discovery_metadata(
    ep_title: str,
    yt_title: str,
    shots: list[dict],
    topic: str | None = None,
    slug: str = "",
    notice_board: str = "",
    laptop_chat: dict | None = None,
    youtube=None,
) -> dict:
    """Build episode-specific SEO titles, descriptions, tags, and live 5h trending hashtags."""
    from scripts.trending_seo import build_video_seo_package

    total_dur = sum(float(s.get("duration", 3.0)) for s in (shots or [])) or 40.0
    pkg = build_video_seo_package(
        title=yt_title,
        ep_title=ep_title,
        slug=slug,
        shots=shots,
        notice_board=notice_board,
        laptop_chat=laptop_chat,
        topic_hint=topic,
        duration_sec=total_dur,
        youtube=youtube,
        preserve_title=False,
    )
    return {
        "youtube_title": pkg["youtube_title"],
        "youtube_description": pkg["youtube_description"],
        "youtube_tags": pkg["youtube_tags"],
        "instagram_caption": pkg["instagram_caption"],
        "trending_5h_tags": pkg.get("trending_5h_tags", []),
        "trending_fetched_at_ist": pkg.get("trending_fetched_at_ist", ""),
    }


def _collect_episode_dynamic_characters(template: dict) -> dict[str, dict]:
    """Ensure every character referenced in template['characters'] or shots has a complete dynamic spec."""
    dynamic_chars: dict[str, dict] = {}
    for item in template.get("characters", []) or []:
        if not isinstance(item, dict):
            continue
        raw_name = str(item.get("label") or item.get("name") or item.get("id") or "").strip()
        if not raw_name:
            continue
        cid = _normalize_char_id(str(item.get("id") or raw_name))
        if cid in SPEAKER_STYLE or cid in dynamic_chars:
            continue
        spec = _infer_dynamic_character_spec(raw_name, len(dynamic_chars))
        # Preserve any explicit fields already inferred or provided by AI/script parser
        for key in (
            "voice", "rate", "pitch", "role_style", "gender", "accent", "skin",
            "shirt", "pants", "shoes", "hair", "hair_style", "outfit_style",
            "glasses", "tie", "mustache", "prop", "height_scale",
            "office_pos", "office_yaw", "meeting_pos", "meeting_yaw", "meeting_seated",
        ):
            if key in item and item[key] is not None:
                spec[key] = item[key]
        if item.get("label"):
            spec["label"] = str(item["label"]).upper()[:22]
            spec["name"] = spec["label"]
        dynamic_chars[cid] = spec

    for raw_shot in template.get("shots", []) or []:
        if not isinstance(raw_shot, dict):
            continue
        raw_sp = str(raw_shot.get("speaker", "narrator")).strip()
        low_sp = raw_sp.lower()
        if low_sp in SPEAKER_STYLE or low_sp in dynamic_chars:
            continue
        cid = _normalize_char_id(raw_sp)
        if cid not in SPEAKER_STYLE and cid not in dynamic_chars:
            dynamic_chars[cid] = _infer_dynamic_character_spec(raw_sp, len(dynamic_chars))

    return dynamic_chars


def build_3d_episode(
    day_string: str | None = None,
    episode_idx: int | None = None,
    topic: str | None = None,
    recent_titles: list[str] | None = None,
    root: Path | None = None,
) -> dict:
    day_string = day_string or date.today().isoformat()
    if topic:
        topic = _sanitize_malik_branding(topic)
    repo_root = root or Path(__file__).resolve().parent.parent
    if recent_titles is None and episode_idx is None:
        recent_titles = _get_recent_youtube_titles(repo_root)
    run_salt = _compute_run_salt(repo_root, recent_titles, day_string)

    topic_weights = _load_topic_weights(repo_root)
    template = None
    if topic and episode_idx is None:
        template = _parse_custom_script_episode(topic, day_string)
    if template is None and episode_idx is None:
        template = _try_generate_ai_episode(
            day_string,
            topic=topic,
            recent_titles=recent_titles,
            run_salt=run_salt,
            topic_weights=topic_weights,
        )
    if template is None:
        template = _build_procedural_brainrot_episode(
            day_string,
            episode_idx=episode_idx,
            topic=topic,
            recent_titles=recent_titles,
            run_salt=run_salt,
            topic_weights=topic_weights,
        )
    template = _sanitize_malik_branding(template)

    dynamic_chars = _collect_episode_dynamic_characters(template)
    default_location = str(template.get("location") or _detect_location_from_text(topic or "", "office"))
    if default_location not in ("office", "meeting_room"):
        default_location = "office"

    shots = [
        _resolve_shot(s, i, dynamic_chars=dynamic_chars, default_location=default_location)
        for i, s in enumerate(template["shots"], start=1)
    ]
    if any(s.get("location") == "meeting_room" for s in shots):
        default_location = "meeting_room"

    yt_title = str(template.get("youtube_title") or f"Malik Ji Pro Max {day_string} #Shorts")[:100]
    ep_title = str(template.get("title") or "MALIK JI BRAINROT 💀")[:42]
    screen_title = _derive_curious_screen_title(template, topic=topic)
    from scripts.cover_generator import derive_cover_words

    cover_text = str(template.get("cover_text") or "").strip() or derive_cover_words(
        {"title": ep_title, "screen_title": screen_title, "youtube_title": yt_title}
    )
    notice_board = str(template.get("notice_board") or "NOTICE\nLeave = Half Day\nNo Excuses!")
    laptop_chat = template.get("laptop_chat") if isinstance(template.get("laptop_chat"), dict) else None
    meta = _build_discovery_metadata(
        ep_title=ep_title,
        yt_title=yt_title,
        shots=shots,
        topic=topic,
        slug=str(template.get("slug") or ""),
        notice_board=notice_board,
        laptop_chat=laptop_chat,
    )
    ig_caption = meta["instagram_caption"]
    if screen_title and ig_caption:
        cap_lines = ig_caption.splitlines()
        if cap_lines:
            cap_lines[0] = screen_title
            ig_caption = "\n".join(cap_lines)[:2200]

    episode = {
        "series": "MALIK JI PRO MAX",
        "date": day_string,
        "slug": str(template.get("slug") or ""),
        "title": ep_title,
        "screen_title": screen_title,
        "cover_text": cover_text,
        "bgm_mood": str(template.get("bgm_mood") or "quirky"),
        "location": default_location,
        "meeting_board": str(template.get("meeting_board") or "Q4 BOARD MEETING\nTargets: +500%\nBudget: ₹500"),
        "notice_board": notice_board,
        "characters": list(dynamic_chars.values()),
        "youtube_title": meta["youtube_title"],
        "youtube_description": meta["youtube_description"],
        "youtube_tags": meta["youtube_tags"],
        "instagram_caption": ig_caption,
        "shots": shots,
    }
    if isinstance(template.get("laptop_chat"), dict):
        episode["laptop_chat"] = template["laptop_chat"]
    return optimize_episode_for_algorithm(episode)


async def _synthesize_shot_voice(
    voice_text: str,
    voice: str,
    rate: str,
    pitch: str,
    out_path: Path,
    speaker_id: str = "",
    hinglish_text: str = "",
    emotion_hint: str = "",
) -> str:
    """Synthesize natural human-warm speech with conversational Hinglish and emotion acting."""
    from scripts.natural_voice import synthesize_natural_voice

    return await synthesize_natural_voice(
        voice_text=voice_text,
        edge_voice=voice,
        rate=rate,
        pitch=pitch,
        out_path=out_path,
        speaker_id=speaker_id,
        hinglish_text=hinglish_text,
        emotion_hint=emotion_hint,
    )


async def generate_3d_voices(episode: dict, audio_dir: Path) -> list[Path]:
    from scripts.natural_voice import get_active_voice_provider

    print(f"  [Voice] Engine: {get_active_voice_provider()}")
    audio_dir.mkdir(parents=True, exist_ok=True)
    for old_file in audio_dir.glob("shot_*.mp3"):
        old_file.unlink()

    char_voice_map = {
        str(c["id"]): c
        for c in (episode.get("characters") or [])
        if isinstance(c, dict) and c.get("id")
    }

    generated: list[Path] = []
    for i, shot in enumerate(episode["shots"]):
        if i > 0:
            await asyncio.sleep(0.35)
        idx = int(shot["index"])
        out_path = audio_dir / f"shot_{idx:02d}.mp3"
        sp_id = shot["speaker"]
        style = SPEAKER_STYLE.get(sp_id) or char_voice_map.get(sp_id) or SPEAKER_STYLE["narrator"]
        sp_expr = ""
        if isinstance(shot.get("expr"), dict):
            sp_expr = str(shot["expr"].get(sp_id, ""))
        sp_pose = ""
        if isinstance(shot.get("poses"), dict):
            sp_pose = str(shot["poses"].get(sp_id, ""))
        emotion_hint = f"{sp_expr} {sp_pose}".strip()
        used_voice = await _synthesize_shot_voice(
            shot["voice_text"],
            style["voice"],
            style["rate"],
            style["pitch"],
            out_path,
            speaker_id=sp_id,
            hinglish_text=str(shot.get("text") or ""),
            emotion_hint=emotion_hint,
        )
        generated.append(out_path)
        print(f"  [Audio] {out_path.name} -> {shot['speaker_name']} ({used_voice})")
    return generated


def write_episode_for_godot(
    root: Path,
    day_string: str | None = None,
    episode_idx: int | None = None,
    with_voice: bool = True,
    topic: str | None = None,
) -> dict:
    episode = build_3d_episode(
        day_string=day_string,
        episode_idx=episode_idx,
        topic=topic,
        root=root,
    )
    assets_dir = root / "godot_3d" / "assets"
    audio_dir = assets_dir / "audio"
    assets_dir.mkdir(parents=True, exist_ok=True)

    if with_voice:
        voice_files = asyncio.run(generate_3d_voices(episode, audio_dir))
        ffmpeg_exe = _find_ffmpeg_optional()
        if ffmpeg_exe:
            updated_duration = False
            for shot, mp3_path in zip(episode["shots"], voice_files):
                env = extract_mouth_envelope(mp3_path, ffmpeg_exe=ffmpeg_exe, fps=20)
                if env:
                    shot["mouth_env"] = env
                    audio_sec = len(env) / 20.0
                    if audio_sec > 0.35:
                        shot["duration"] = round(max(audio_sec + 0.14, 1.20), 2)
                        updated_duration = True
            if updated_duration:
                episode["algorithm_report"] = score_episode_for_algorithm(episode)
    generate_shot_sfx(episode, audio_dir)

    from scripts.cover_generator import pick_closeup_cover_shot

    episode["cover_shot_index"] = pick_closeup_cover_shot(episode)["shot_index"]

    episode_path = assets_dir / "episode.json"
    episode_path.write_text(json.dumps(episode, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"  [Episode] Saved {episode_path} (scene={episode.get('location')}, extra_chars={len(episode.get('characters', []))})")
    print(format_algorithm_report(episode))
    return episode
