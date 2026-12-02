import asyncio
import hashlib
import json
import os
import random
import re
import urllib.error
import urllib.request
from datetime import date
from pathlib import Path

import edge_tts

from scripts.sfx_generator import generate_shot_sfx

SPEAKER_STYLE = {
    "narrator": {
        "name": "NARRATOR",
        "color": [0.95, 0.95, 0.98],
        "voice": "hi-IN-MadhurNeural",
        "rate": "+12%",
        "pitch": "-6Hz",
    },
    "malik": {
        "name": "MALIK JI",
        "color": [0.96, 0.56, 0.24],
        "voice": "hi-IN-MadhurNeural",
        "rate": "+6%",
        "pitch": "-2Hz",
    },
    "chintu": {
        "name": "CHINTU",
        "color": [0.36, 0.76, 1.0],
        "voice": "hi-IN-MadhurNeural",
        "rate": "+14%",
        "pitch": "+12Hz",
    },
    "tanvi": {
        "name": "TANVI",
        "color": [0.76, 0.58, 0.98],
        "voice": "hi-IN-SwaraNeural",
        "rate": "+8%",
        "pitch": "+4Hz",
    },
    "chacha": {
        "name": "CHACHA JI",
        "color": [0.32, 0.86, 0.52],
        "voice": "hi-IN-MadhurNeural",
        "rate": "+2%",
        "pitch": "-12Hz",
    },
}

CAMERA_PRESETS = {
    "wide_office": {
        "cam_from": [-2.8, 2.35, 3.9],
        "cam_to": [2.2, 2.25, 3.6],
        "look_from": [-0.6, 1.15, -1.6],
        "look_to": [0.4, 1.15, -1.4],
    },
    "chaos_pan": {
        "cam_from": [2.8, 2.15, 3.7],
        "cam_to": [-2.6, 2.05, 3.1],
        "look_from": [0.4, 1.20, -1.2],
        "look_to": [-0.5, 1.20, -1.4],
    },
    "malik_closeup": {
        "cam_from": [-0.25, 1.56, -0.55],
        "cam_to": [-0.30, 1.56, -1.02],
        "look_from": [-0.3, 1.43, -2.05],
        "look_to": [-0.3, 1.44, -2.05],
    },
    "malik_sigma_low": {
        "cam_from": [-0.22, 1.36, -0.42],
        "cam_to": [-0.30, 1.44, -0.78],
        "look_from": [-0.3, 1.46, -2.05],
        "look_to": [-0.3, 1.48, -2.05],
    },
    "malik_pan": {
        "cam_from": [-0.55, 1.52, -0.75],
        "cam_to": [-0.05, 1.52, -0.75],
        "look_from": [-0.3, 1.42, -2.05],
        "look_to": [-0.3, 1.42, -2.05],
    },
    "chintu_walk": {
        "cam_from": [-1.15, 1.50, 2.45],
        "cam_to": [-1.35, 1.48, 1.75],
        "look_from": [-1.55, 1.35, -0.95],
        "look_to": [-1.55, 1.35, 0.25],
    },
    "chintu_closeup": {
        "cam_from": [-1.20, 1.48, 1.55],
        "cam_to": [-1.36, 1.48, 1.25],
        "look_from": [-1.55, 1.38, 0.20],
        "look_to": [-1.55, 1.38, 0.20],
    },
    "chintu_zoom": {
        "cam_from": [-1.10, 1.52, 1.85],
        "cam_to": [-1.42, 1.44, 0.92],
        "look_from": [-1.55, 1.40, 0.20],
        "look_to": [-1.55, 1.44, 0.20],
    },
    "tanvi_closeup": {
        "cam_from": [1.25, 1.48, 1.45],
        "cam_to": [1.42, 1.48, 1.22],
        "look_from": [1.65, 1.38, 0.15],
        "look_to": [1.65, 1.38, 0.15],
    },
    "tanvi_zoom": {
        "cam_from": [1.15, 1.50, 1.75],
        "cam_to": [1.50, 1.42, 0.88],
        "look_from": [1.65, 1.40, 0.15],
        "look_to": [1.65, 1.42, 0.15],
    },
    "chacha_closeup": {
        "cam_from": [2.25, 1.50, 1.65],
        "cam_to": [2.55, 1.50, 1.45],
        "look_from": [3.65, 1.38, 0.95],
        "look_to": [3.65, 1.38, 0.95],
    },
    "chacha_zoom": {
        "cam_from": [2.15, 1.46, 1.95],
        "cam_to": [2.95, 1.44, 1.35],
        "look_from": [3.65, 1.42, 0.95],
        "look_to": [3.65, 1.45, 0.95],
    },
    "outro_wide": {
        "cam_from": [0.0, 2.45, 4.4],
        "cam_to": [0.4, 2.65, 5.2],
        "look_from": [0.0, 1.15, -1.2],
        "look_to": [0.0, 1.15, -1.2],
    },
}

VALID_EXPRS = {"normal", "angry", "tired", "shocked", "smug"}
VALID_ACTIONS = {"", "panic", "hype", "big_head", "sigma_lean", "float"}
VALID_SFX = {"", "boom", "glitch", "ding", "chaos"}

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
            "stamp": "OHIO OFFICE 💀",
            "sfx": "boom",
            "flash": True,
            "shake": 0.04,
        },
        {
            "speaker": "malik",
            "camera": "malik_sigma_low",
            "text": "Is mahine salary nahi... sirf Aura Points milenge! Chintu, tera aura minus nine thousand hai!",
            "voice_text": "इस महीने सैलरी नहीं... सिर्फ़ ऑरा पॉइंट्स मिलेंगे! चिंटू, तेरा ऑरा माइनस नौ हज़ार है!",
            "stamp": "AURA -9000",
            "speed_lines": True,
            "sfx": "boom",
            "fov_punch": 36.0,
            "tilt": -6.0,
            "expr": {"malik": "smug"},
            "actions": {"malik": "sigma_lean"},
        },
    ],
}

# Modular Brainrot Story Arcs: each arc has a unique setup, escalation & twist,
# then gets remixed with daily hooks, time-skip cards, Chintu excuses, Tanvi roasts,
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
            "Aaj se salary rupaye mein nahi, Aura Points mein milegi! Chintu, tera aura minus 9999 hai!",
            "आज से सैलरी रुपये में नहीं, ऑरा पॉइंट्स में मिलेगी! चिंटू, तेरा ऑरा माइनस नौ हज़ार नौ सौ निन्यानवे है!",
            "AURA -9999 💀",
        ),
        "chintu_reply": (
            "Sir, landlord ko Aura Points bheje the... usne mera tiffin aur Wi-Fi dono block kar diya!",
            "सर, लैंडलॉर्ड को ऑरा पॉइंट्स भेजे थे... उसने मेरा टिफ़िन और वाई-फ़ाई दोनों ब्लॉक कर दिया!",
        ),
        "tanvi_burn": (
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
        "chintu_reply": (
            "Sir, maine AI se leave maangi... AI ne mera resignation khud hi type karke bhej diya!",
            "सर, मैंने एआई से लीव माँगी... एआई ने मेरा रेज़िग्नेशन ख़ुद ही टाइप करके भेज दिया!",
        ),
        "tanvi_burn": (
            "AI ne office ka code dekh ke server ko khud hi formatting pe laga diya hai, GG!",
            "एआई ने ऑफ़िस का कोड देखकर सर्वर को ख़ुद ही फ़ॉर्मेटिंग पर लगा दिया है, जीजी!",
            "404 BRAIN NOT FOUND",
        ),
        "malik_double": (
            "Error 404 nahi chalega! Chintu, tu AI ka backup ban ke keyboard pe haath chala!",
            "एरर चार सौ चार नहीं चलेगा! चिंटू, तू एआई का बैकअप बनकर कीबोर्ड पर हाथ चला!",
            "DELULU PRO MAX",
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
        "chintu_reply": (
            "Sir, maine free trial liya tha... teesri chuski pe 30 second ka unskippable ad chal gaya!",
            "सर, मैंने फ़्री ट्रायल लिया था... तीसरी चुस्की पर तीस सेकंड का अनस्किपेबल ऐड चल गया!",
        ),
        "tanvi_burn": (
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
        "slug": "ohio_client_call",
        "title": "OHIO CLIENT KI CALL 📞",
        "youtube_title": "Jab client Zoom call pe Malik Ji ka scam pakad le 💀 | Malik Ji Pro Max #Shorts",
        "hook": (
            "Alert! US client ke saamne Malik Ji ka fake accent glitch hone wala hai!",
            "अलर्ट! यूएस क्लाइंट के सामने मालिक जी का फ़ेक एक्सेंट ग्लिच होने वाला है!",
        ),
        "malik_rule": (
            "Hello broskie! Our 500-engineer team is coding in Ohio... Chintu, camera pe mask pehen ke baith!",
            "हेलो ब्रोस्की! आवर फाइव हंड्रेड इंजीनियर टीम इज़ कोडिंग इन ओहायो... चिंटू, कैमरा पर मास्क पहन के बैठ!",
            "OHIO MODE ON",
        ),
        "chintu_reply": (
            "Sir, galti se meri screen share ho gayi... client ne mera Ludo King leaderboard dekh liya!",
            "सर, ग़लती से मेरी स्क्रीन शेयर हो गई... क्लाइंट ने मेरा लूडो किंग लीडरबोर्ड देख लिया!",
        ),
        "tanvi_burn": (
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
        "chintu_reply": (
            "Sir, Samosa Coin itna crash hua ki ab isse asli chutney bhi nahi khareed sakte!",
            "सर, समोसा कॉइन इतना क्रैश हुआ कि अब इससे असली चटनी भी नहीं ख़रीद सकते!",
        ),
        "tanvi_burn": (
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
        "youtube_title": "Work From Home bolke Goa pahuncha Chintu, par Malik Ji ne pakad liya 😂 #Shorts",
        "hook": (
            "Chintu ne bola 'Sir ghar pe network issue hai'... par peeche samundar ki awaaz aa rahi hai!",
            "चिंटू ने बोला सर घर पर नेटवर्क इश्यू है... पर पीछे समंदर की आवाज़ आ रही है!",
        ),
        "malik_rule": (
            "Chintu! Tere Zoom background mein beach aur coconut tree kaise aa rahe hain?!",
            "चिंटू! तेरे ज़ूम बैकग्राउंड में बीच और कोकोनट ट्री कैसे आ रहे हैं?!",
            "CAUGHT IN 4K 📸",
        ),
        "chintu_reply": (
            "Sir, yeh toh mera naya 3D wallpaper hai... aur jo hawa chal rahi hai wo table fan hai!",
            "सर, यह तो मेरा नया थ्रीडी वॉलपेपर है... और जो हवा चल रही है वो टेबल फ़ैन है!",
        ),
        "tanvi_burn": (
            "Table fan mein pichhe se DJ aur 'Goa Police' ki gaadi kabse bajne lagi Chintu?",
            "टेबल फ़ैन में पीछे से डीजे और गोवा पुलिस की गाड़ी कब से बजने लगी चिंटू?",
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
        "youtube_title": "Chintu ne 500 rupaye mein Malik Ji ki company khareed li 😂 | Malik Ji Pro Max #Shorts",
        "hook": (
            "Plot twist! Office ka budget 500 rupaye tha... aur Chintu ne 501 rupaye bid kar diye!",
            "प्लॉट ट्विस्ट! ऑफ़िस का बजट पाँच सौ रुपये था... और चिंटू ने पाँच सौ एक रुपये बिड कर दिए!",
        ),
        "malik_rule": (
            "Ruko! Tum ek intern ho... tum mere cabin ke chair pe sigma pose mein kaise baithe ho?!",
            "रुको! तुम एक इंटर्न हो... तुम मेरे केबिन की चेयर पर सिग्मा पोज़ में कैसे बैठे हो?!",
            "WHO IS THE BOSS?",
        ),
        "chintu_reply": (
            "Malik Ji, 9 baj ke 1 minute pe aaye ho... aaj aapka half day aur chai band!",
            "मालिक जी, नौ बज के एक मिनट पर आए हो... आज आपका हाफ़ डे और चाय बंद!",
        ),
        "tanvi_burn": (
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
        "chintu_reply": (
            "Sir, bina internet ke Excel sheet kaise bhejoon? Kabootar ke gale mein USB baandh doon?!",
            "सर, बिना इंटरनेट के एक्सेल शीट कैसे भेजूँ? कबूतर के गले में यूएसबी बाँध दूँ?!",
        ),
        "tanvi_burn": (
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
        "chintu_reply": (
            "Sir, main pichhle 47 ghante se same Monday mein baitha hoon... mera dimaag skibidi ho gaya!",
            "सर, मैं पिछले सैंतालीस घंटे से सेम मंडे में बैठा हूँ... मेरा दिमाग़ स्किबिडी हो गया!",
        ),
        "tanvi_burn": (
            "Weekend cancel karne ke liye Malik Ji ne universe ka code hi edit kar diya!",
            "वीकेंड कैंसल करने के लिए मालिक जी ने यूनिवर्स का कोड ही एडिट कर दिया!",
            "SKIBIDI MONDAY",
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
        "chintu_reply": (
            "Sir, mere laptop se itni garmi nikal rahi hai ki uspe Chacha Ji papad sek rahe hain!",
            "सर, मेरे लैपटॉप से इतनी गर्मी निकल रही है कि उसपर चाचा जी पापड़ सेक रहे हैं!",
        ),
        "tanvi_burn": (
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
]

REMIX_BLACK_CARDS = [
    "3 SECOND BAAD...\nBRAINROT OVERLOAD 🤯",
    "MEANWHILE...\nSYSTEM HANG HO GAYA 💀",
    "2 MINUTE LATER...\nCHACHA JI ENTERED THE CHAT ⚡",
    "PLOT TWIST...\nHR BHI BHAAG GAYA 🏃",
    "URGENT UPDATE...\nAURA LEVEL CRITICAL 🚨",
]

REMIX_OUTROS = [
    (
        "Aapka boss bhi aisa hi hai kya? Comment mein tag karo, Part 2 kal 8 baje!",
        "आपका बॉस भी ऐसा ही है क्या? कमेंट में टैग करो, पार्ट टू कल आठ बजे!",
        "PART 2 KAL 8 BAJE!",
    ),
    (
        "Chintu bachega ya Chacha Ji CEO banenge? Subscribe for Part 2!",
        "चिंटू बचेगा या चाचा जी सीईओ बनेंगे? सब्सक्राइब फ़ॉर पार्ट टू!",
        "SUBSCRIBE FOR PART 2 🔥",
    ),
    (
        "Is video ko apne office group mein bhejo aur Malik Ji ko tag karo! Like & Subscribe!",
        "इस वीडियो को अपने ऑफ़िस ग्रुप में भेजो और मालिक जी को टैग करो! लाइक एंड सब्सक्राइब!",
        "TAG YOUR BOSS 💀",
    ),
    (
        "Brainrot level 1000! Kal aur khatarnak kaand hoga — Subscribe abhi karo!",
        "ब्रेनरॉट लेवल एक हज़ार! कल और ख़तरनाक कांड होगा — सब्सक्राइब अभी करो!",
        "SUBSCRIBE NOW 🚀",
    ),
]

CHINTU_BRAINROT_ACTIONS = ["panic", "hype", "big_head"]
MALIK_BRAINROT_ACTIONS = ["sigma_lean", "big_head", "hype"]
CHACHA_BRAINROT_ACTIONS = ["float", "hype", "sigma_lean"]


def _resolve_shot(raw_shot: dict, index: int) -> dict:
    speaker = str(raw_shot.get("speaker", "narrator")).lower()
    if speaker not in SPEAKER_STYLE:
        speaker = "narrator"
    style = SPEAKER_STYLE[speaker]

    cam_name = str(raw_shot.get("camera", "wide_office"))
    cam = CAMERA_PRESETS.get(cam_name, CAMERA_PRESETS["wide_office"])

    text = str(raw_shot.get("text", "")).strip() or "..."
    voice_text = str(raw_shot.get("voice_text", text)).strip() or text
    words = len(text.split())
    fallback_duration = max(2.2, min(4.8, 1.2 + words * 0.23))

    raw_expr = raw_shot.get("expr", {})
    clean_expr = {}
    if isinstance(raw_expr, dict):
        for k, v in raw_expr.items():
            if k in SPEAKER_STYLE and str(v) in VALID_EXPRS:
                clean_expr[k] = str(v)

    raw_actions = raw_shot.get("actions", {})
    clean_actions = {}
    if isinstance(raw_actions, dict):
        for k, v in raw_actions.items():
            if k in SPEAKER_STYLE and str(v) in VALID_ACTIONS and str(v):
                clean_actions[k] = str(v)

    sfx = str(raw_shot.get("sfx", "")).strip().lower()
    if sfx not in VALID_SFX:
        sfx = ""

    resolved = {
        "index": index,
        "speaker": speaker,
        "speaker_name": style["name"],
        "color": style["color"],
        "text": text,
        "voice_text": voice_text,
        "duration": float(raw_shot.get("duration", fallback_duration)),
        "cam_from": cam["cam_from"],
        "cam_to": cam["cam_to"],
        "look_from": cam["look_from"],
        "look_to": cam["look_to"],
        "speed_lines": bool(raw_shot.get("speed_lines", False)),
        "stamp": str(raw_shot.get("stamp", "")),
        "black_card": str(raw_shot.get("black_card", "")),
        "expr": clean_expr,
        "actions": clean_actions,
        "shake": float(raw_shot.get("shake", 0.0)),
        "fov_punch": float(raw_shot.get("fov_punch", 0.0)),
        "tilt": float(raw_shot.get("tilt", 0.0)),
        "flash": bool(raw_shot.get("flash", False)),
        "sfx": sfx,
    }
    if isinstance(raw_shot.get("stamp_color"), list) and len(raw_shot["stamp_color"]) >= 3:
        resolved["stamp_color"] = raw_shot["stamp_color"][:3]
    if "walk" in raw_shot and isinstance(raw_shot["walk"], dict):
        resolved["walk"] = raw_shot["walk"]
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


def _try_generate_ai_episode(day_string: str, topic: str | None = None) -> dict | None:
    gemini_key = os.environ.get("GEMINI_API_KEY", "").strip()
    groq_key = os.environ.get("GROQ_API_KEY", "").strip()
    openai_key = os.environ.get("OPENAI_API_KEY", "").strip()
    if not (gemini_key or groq_key or openai_key):
        return None

    topic_line = (
        f"User Reference / Topic to remix: {topic}"
        if topic
        else f"Create a totally fresh, viral, absurd Indian office brainrot topic for date {day_string}."
    )
    prompt = (
        "You write 3D YouTube Shorts scripts for 'MALIK JI PRO MAX'.\n"
        "Cast (ONLY use these speaker IDs): malik (toxic sigma cheapskate boss Malik Ji), "
        "chintu (panicking Gen-Z employee), tanvi (savage witty colleague), "
        "chacha (chaotic samosa-loving uncle), narrator (fast meme storyteller).\n"
        f"Allowed cameras: {', '.join(CAMERA_PRESETS.keys())}.\n"
        f"Allowed expressions: {', '.join(sorted(VALID_EXPRS))}.\n"
        "Allowed character actions: panic, hype, big_head, sigma_lean, float (never spin backwards).\n"
        f"Allowed sfx: boom, glitch, ding, chaos.\n"
        "Always write Malik Ji in Devanagari voice_text as 'मालिक जी'.\n"
        f"Style reference JSON (match structure, fast Hinglish on-screen `text` + Devanagari `voice_text`):\n"
        f"{json.dumps(REFERENCE_EXAMPLE, ensure_ascii=False)}\n\n"
        f"{topic_line}\n"
        "Return ONLY valid JSON with keys: title (max 34 chars), youtube_title (with #Shorts, max 95 chars), "
        "and shots (list of 8-10 shots, each <= 18 words, punchy Hindi/Hinglish brainrot comedy, "
        "ending with a narrator cliffhanger shot)."
    )

    try:
        raw_content = ""
        if gemini_key:
            model = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={gemini_key}"
            resp = _http_post_json(
                url,
                {
                    "contents": [{"parts": [{"text": prompt}]}],
                    "generationConfig": {
                        "temperature": 1.0,
                        "responseMimeType": "application/json",
                    },
                },
                {"Content-Type": "application/json"},
            )
            raw_content = resp["candidates"][0]["content"]["parts"][0]["text"]
        elif groq_key or openai_key:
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
        return parsed
    except (urllib.error.URLError, KeyError, IndexError, TimeoutError, ValueError) as exc:
        print(f"  [Story] AI generator unavailable ({exc}); using procedural brainrot engine.")
        return None


def _build_procedural_brainrot_episode(
    day_string: str,
    episode_idx: int | None = None,
    topic: str | None = None,
) -> dict:
    seed_hex = hashlib.sha256(f"{day_string}:{topic or ''}".encode("utf-8")).hexdigest()
    rng = random.Random(int(seed_hex[:16], 16))

    if episode_idx is not None:
        arc = BRAINROT_ARCS[episode_idx % len(BRAINROT_ARCS)]
    else:
        day_num = int(day_string.replace("-", ""))
        # Combine day_num rotation with deterministic shuffle so daily runs don't repeat immediately
        arc = BRAINROT_ARCS[(day_num + rng.randrange(len(BRAINROT_ARCS))) % len(BRAINROT_ARCS)]

    hook_text, hook_voice = arc["hook"]
    rule_text, rule_voice, rule_stamp = arc["malik_rule"]
    chintu_text, chintu_voice = arc["chintu_reply"]
    tanvi_text, tanvi_voice, tanvi_stamp = arc["tanvi_burn"]
    double_text, double_voice, double_stamp = arc["malik_double"]
    chacha_text, chacha_voice, chacha_stamp = arc["chacha_twist"]

    black_card = rng.choice(REMIX_BLACK_CARDS)
    outro_text, outro_voice, outro_stamp = rng.choice(REMIX_OUTROS)
    malik_act = rng.choice(MALIK_BRAINROT_ACTIONS)
    chintu_act = rng.choice(CHINTU_BRAINROT_ACTIONS)
    chacha_act = rng.choice(CHACHA_BRAINROT_ACTIONS)

    title = arc["title"]
    yt_title = arc["youtube_title"]
    if topic:
        clean_topic = " ".join(topic.strip().split())
        if clean_topic:
            short_topic = clean_topic[:26].upper()
            title = f"{short_topic} 💀"
            yt_title = f"{clean_topic[:55]} 😂 | Malik Ji Pro Max #Shorts"
            hook_text = f"Breaking Brainrot ({clean_topic[:32]}): {hook_text}"
            hook_voice = f"ब्रेकिंग ब्रेनरॉट! {hook_voice}"

    shots = [
        {
            "speaker": "narrator",
            "camera": "wide_office",
            "text": hook_text,
            "voice_text": hook_voice,
            "stamp": "BRAINROT ALERT 🚨",
            "stamp_color": [1.0, 0.85, 0.30],
            "sfx": "boom",
            "flash": True,
            "expr": {"tanvi": "tired", "malik": "smug"},
        },
        {
            "speaker": "malik",
            "camera": "malik_sigma_low",
            "text": rule_text,
            "voice_text": rule_voice,
            "stamp": rule_stamp,
            "stamp_color": [1.0, 0.78, 0.45],
            "speed_lines": True,
            "sfx": "boom",
            "fov_punch": 43.0,
            "tilt": -2.5,
            "shake": 0.03,
            "expr": {"malik": "angry"},
            "actions": {"malik": malik_act},
        },
        {
            "speaker": "chintu",
            "camera": "chintu_walk",
            "text": chintu_text,
            "voice_text": chintu_voice,
            "walk": {"char": "chintu", "from": [-1.55, 0.0, -1.35], "to": [-1.55, 0.0, 0.20]},
            "sfx": "glitch",
            "fov_punch": 45.0,
            "expr": {"chintu": "shocked"},
            "actions": {"chintu": chintu_act},
        },
        {
            "speaker": "tanvi",
            "camera": rng.choice(["tanvi_zoom", "tanvi_closeup"]),
            "text": tanvi_text,
            "voice_text": tanvi_voice,
            "stamp": tanvi_stamp,
            "stamp_color": [0.88, 0.76, 1.0],
            "sfx": "ding",
            "tilt": 2.5,
            "expr": {"tanvi": "smug"},
        },
        {
            "speaker": "narrator",
            "camera": "wide_office",
            "text": "Aur phir office ka dimaag poora hang ho gaya!",
            "voice_text": "और फिर ऑफ़िस का दिमाग़ पूरा हैंग हो गया!",
            "black_card": black_card,
            "sfx": "glitch",
            "flash": True,
        },
        {
            "speaker": "malik",
            "camera": rng.choice(["malik_closeup", "malik_pan"]),
            "text": double_text,
            "voice_text": double_voice,
            "speed_lines": True,
            "stamp": double_stamp,
            "stamp_color": [1.0, 0.68, 0.68],
            "sfx": "chaos",
            "flash": True,
            "shake": 0.04,
            "fov_punch": 42.0,
            "tilt": -3.0,
            "expr": {"malik": "angry"},
            "actions": {"malik": "big_head", "chintu": "panic"},
        },
        {
            "speaker": "chacha",
            "camera": rng.choice(["chacha_zoom", "chacha_closeup"]),
            "text": chacha_text,
            "voice_text": chacha_voice,
            "stamp": chacha_stamp,
            "stamp_color": [0.70, 1.0, 0.78],
            "sfx": "boom",
            "fov_punch": 44.0,
            "tilt": 2.5,
            "expr": {"chacha": "smug", "chintu": "shocked"},
            "actions": {"chacha": chacha_act},
        },
        {
            "speaker": "narrator",
            "camera": "outro_wide",
            "text": outro_text,
            "voice_text": outro_voice,
            "stamp": outro_stamp,
            "sfx": "ding",
        },
    ]

    return {
        "title": title,
        "youtube_title": yt_title,
        "shots": shots,
    }


def build_3d_episode(
    day_string: str | None = None,
    episode_idx: int | None = None,
    topic: str | None = None,
) -> dict:
    day_string = day_string or date.today().isoformat()

    template = None
    if episode_idx is None:
        template = _try_generate_ai_episode(day_string, topic=topic)
    if template is None:
        template = _build_procedural_brainrot_episode(
            day_string,
            episode_idx=episode_idx,
            topic=topic,
        )

    shots = [_resolve_shot(s, i) for i, s in enumerate(template["shots"], start=1)]
    yt_title = str(template.get("youtube_title") or f"Malik Ji Pro Max {day_string} #Shorts")[:100]
    ep_title = str(template.get("title") or "MALIK JI BRAINROT 💀")[:42]

    return {
        "series": "MALIK JI PRO MAX",
        "date": day_string,
        "title": ep_title,
        "youtube_title": yt_title,
        "youtube_description": (
            f"{yt_title}\n\n"
            "Daily Hindi Office Brainrot 3D Shorts — Malik Ji, Chintu, Tanvi aur Chacha Ji!\n"
            "#MalikJiProMax #Brainrot #OfficeComedy #HindiShorts #CorporateMemes #Shorts"
        ),
        "youtube_tags": [
            "Malik Ji Pro Max",
            "Malik Ji",
            "Hindi Brainrot",
            "Office Comedy",
            "Hindi Shorts",
            "Corporate Memes",
            "Shorts",
        ],
        "shots": shots,
    }


async def generate_3d_voices(episode: dict, audio_dir: Path) -> list[Path]:
    audio_dir.mkdir(parents=True, exist_ok=True)
    for old_file in audio_dir.glob("shot_*.mp3"):
        old_file.unlink()

    generated: list[Path] = []
    for shot in episode["shots"]:
        idx = int(shot["index"])
        out_path = audio_dir / f"shot_{idx:02d}.mp3"
        style = SPEAKER_STYLE[shot["speaker"]]
        communicate = edge_tts.Communicate(
            shot["voice_text"],
            style["voice"],
            rate=style["rate"],
            pitch=style["pitch"],
        )
        await communicate.save(str(out_path))
        generated.append(out_path)
        print(f"  [Audio] {out_path.name} -> {shot['speaker_name']} ({style['voice']})")
    return generated


def write_episode_for_godot(
    root: Path,
    day_string: str | None = None,
    episode_idx: int | None = None,
    with_voice: bool = True,
    topic: str | None = None,
) -> dict:
    episode = build_3d_episode(day_string=day_string, episode_idx=episode_idx, topic=topic)
    assets_dir = root / "godot_3d" / "assets"
    audio_dir = assets_dir / "audio"
    assets_dir.mkdir(parents=True, exist_ok=True)

    if with_voice:
        asyncio.run(generate_3d_voices(episode, audio_dir))
    generate_shot_sfx(episode, audio_dir)

    episode_path = assets_dir / "episode.json"
    episode_path.write_text(json.dumps(episode, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"  [Episode] Saved {episode_path}")
    return episode
