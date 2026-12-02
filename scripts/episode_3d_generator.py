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
    {
        "slug": "lunchbox_gst",
        "title": "TIFFIN OPENING TAX 🍱",
        "youtube_title": "Malik Ji ne office mein tiffin kholne pe bhi tax laga diya 💀 | Malik Ji Pro Max #Shorts",
        "hook": (
            "Lunch time! Par jaise hi Chintu ne tiffin khola, Malik Ji calculator leke aa gaye!",
            "लंच टाइम! पर जैसे ही चिंटू ने टिफ़िन खोला, मालिक जी कैलकुलेटर लेकर आ गए!",
        ),
        "malik_rule": (
            "Office ke microwave aur khushbu ka bill kaun dega? Har roti pe ₹20 platform fee!",
            "ऑफ़िस के माइक्रोवेव और ख़ुशबू का बिल कौन देगा? हर रोटी पर बीस रुपये प्लैटफ़ॉर्म फ़ी!",
            "ROTI TAX 🫓",
        ),
        "chintu_reply": (
            "Sir, meri maa ne bhindi bheji hai... ispe bhi GST lagega toh main hawa kha ke kaam karoon?!",
            "सर, मेरी माँ ने भिंडी भेजी है... इसपर भी जीएसटी लगेगा तो मैं हवा खाकर काम करूँ?!",
        ),
        "tanvi_burn": (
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
            "Bigg Boss chahte hain ki Chintu apni neend tyag ke turant Excel sheet complete kare!",
            "बिग बॉस चाहते हैं कि चिंटू अपनी नींद त्यागकर तुरंत एक्सेल शीट कंप्लीट करे!",
            "MALIK BOSS 👁️",
        ),
        "chintu_reply": (
            "Sir, washroom ke bahar bhi mic laga diya! Ab chhup ke reels bhi nahi dekh sakta!",
            "सर, वॉशरूम के बाहर भी माइक लगा दिया! अब छुपकर रील्स भी नहीं देख सकता!",
        ),
        "tanvi_burn": (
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
        "chintu_reply": (
            "Sir, mere resume mein 5-star Python skill hai... par pandit ji bole mujhe chai ka yog hai!",
            "सर, मेरे रिज़्यूमे में फ़ाइव-स्टार पाइथन स्किल है... पर पंडित जी बोले मुझे चाय का योग है!",
        ),
        "tanvi_burn": (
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
        "chintu_reply": (
            "Sir, is dabbe pe toh mera hi purana naam likha hai... yeh pichhle saal maine hi return kiya tha!",
            "सर, इस डब्बे पर तो मेरा ही पुराना नाम लिखा है... यह पिछले साल मैंने ही रिटर्न किया था!",
        ),
        "tanvi_burn": (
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
        "chintu_reply": (
            "Sir, Monday subah mera face machine dekh ke khud hi 'Error: Dead Inside' bol raha hai!",
            "सर, मंडे सुबह मेरा फ़ेस मशीन देखकर ख़ुद ही एरर डेड इनसाइड बोल रहा है!",
        ),
        "tanvi_burn": (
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
            "Chintu ne office socket mein apna phone lagaya... aur Malik Ji meter leke khade ho gaye!",
            "चिंटू ने ऑफ़िस सॉकेट में अपना फ़ोन लगाया... और मालिक जी मीटर लेकर खड़े हो गए!",
        ),
        "malik_rule": (
            "Personal phone aur powerbank office ki bijli se charge karna chori hai! ₹50 per 10% battery!",
            "पर्सनल फ़ोन और पावरबैंक ऑफ़िस की बिजली से चार्ज करना चोरी है! पचास रुपये पर टेन परसेंट बैटरी!",
            "BIJLI CHORI ⚡",
        ),
        "chintu_reply": (
            "Sir, aap hi ke WhatsApp message padh-padh ke toh meri battery 100 se 2% pe aayi hai!",
            "सर, आप ही के व्हाट्सएप मैसेज पढ़-पढ़कर तो मेरी बैटरी सौ से दो परसेंट पर आई है!",
        ),
        "tanvi_burn": (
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
        "chintu_reply": (
            "Sir, 4 baje main neend mein kharaate le raha tha... aapne mujhe meeting host bana diya!",
            "सर, चार बजे मैं नींद में खर्राटे ले रहा था... आपने मुझे मीटिंग होस्ट बना दिया!",
        ),
        "tanvi_burn": (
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
        "youtube_title": "Client meeting ke beech Chintu viral reel shoot karte pakda gaya 😂 #Shorts",
        "hook": (
            "Badi presentation chal rahi thi... par Chintu desk ke peeche ring light laga ke naach raha hai!",
            "बड़ी प्रेज़ेंटेशन चल रही थी... पर चिंटू डेस्क के पीछे रिंग लाइट लगाकर नाच रहा है!",
        ),
        "malik_rule": (
            "Chintu! Q4 revenue report kahan hai? Tu camera ke saamne 'Moy Moy' kyun kar raha hai?!",
            "चिंटू! क्यू-फ़ोर रेवेन्यू रिपोर्ट कहाँ है? तू कैमरा के सामने मोय मोय क्यों कर रहा है?!",
            "MOY MOY 💀",
        ),
        "chintu_reply": (
            "Sir, hamari company ka reach zero tha... main office ko viral karke marketing cost bacha raha hoon!",
            "सर, हमारी कंपनी का रीच ज़ीरो था... मैं ऑफ़िस को वायरल करके मार्केटिंग कॉस्ट बचा रहा हूँ!",
        ),
        "tanvi_burn": (
            "Chintu ke dance pe 2 lakh views aa gaye, aur Malik Ji ke LinkedIn post pe sirf 2 likes!",
            "चिंटू के डांस पर दो लाख व्यूज़ आ गए, और मालिक जी के लिंक्डइन पोस्ट पर सिर्फ़ दो लाइक्स!",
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
        "youtube_title": "Jab Malik Ji ne Chintu ko chhod ke gali ke Tommy ko Manager bana diya 😂 #Shorts",
        "hook": (
            "Badi news! Chintu 3 saal se promotion maang raha tha... par Malik Ji ne Tommy ko cabin de diya!",
            "बड़ी न्यूज़! चिंटू तीन साल से प्रमोशन माँग रहा था... पर मालिक जी ने टॉमी को केबिन दे दिया!",
        ),
        "malik_rule": (
            "Tommy na salary maangta hai, na leave leta hai, aur late aane walon pe bhaunkta bhi hai!",
            "टॉमी न सैलरी माँगता है, न लीव लेता है, और लेट आने वालों पर भौंकता भी है!",
            "DOG MANAGER 🐶",
        ),
        "chintu_reply": (
            "Sir, kya ab mujhe apni chhutti approve karwane ke liye Tommy ko Parle-G khilana padega?!",
            "सर, क्या अब मुझे अपनी छुट्टी अप्रूव करवाने के लिए टॉमी को पार्ले-जी खिलाना पड़ेगा?!",
        ),
        "tanvi_burn": (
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
        "chintu_reply": (
            "Sir, meri kamar mein 'Q4 deadline' atki hai... main toh zameen se chipak gaya hoon!",
            "सर, मेरी कमर में क्यू-फ़ोर डेडलाइन अटकी है... मैं तो ज़मीन से चिपक गया हूँ!",
        ),
        "tanvi_burn": (
            "Pizza party maangi thi, inhone shavasana bol ke sabko zameen pe lita diya!",
            "पिज़्ज़ा पार्टी माँगी थी, इन्होंने शवासन बोलकर सबको ज़मीन पर लिटा दिया!",
            "SCAMMED 🍕",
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
            "500 CRORE DELULU",
        ),
        "chintu_reply": (
            "Sir, pitch deck mein aapne revenue ke aage 'Coming Soon' aur emoji laga rakha hai!",
            "सर, पिच डेक में आपने रेवेन्यू के आगे कमिंग सून और इमोजी लगा रखा है!",
        ),
        "tanvi_burn": (
            "Sharks ne slide dekhte hi bol diya: 'For that reason, main is room se hi out hoon!'",
            "शार्क्स ने स्लाइड देखते ही बोल दिया: फ़ॉर दैट रीज़न, मैं इस रूम से ही आउट हूँ!",
            "ALL SHARKS OUT 🦈",
        ),
        "malik_double": (
            "Unko vision samajh nahi aaya! Chalo wapas office, aaj raat sab pitch deck redesign karenge!",
            "उनको विज़न समझ नहीं आया! चलो वापस ऑफ़िस, आज रात सब पिच डेक रिडिज़ाइन करेंगे!",
            "DELUSION MAX 🤡",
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
        "chintu_reply": (
            "Sir, mera avatar Metaverse mein atak gaya hai... aur Chacha Ji ka avatar hawa mein ud raha hai!",
            "सर, मेरा अवतार मेटावर्स में अटक गया है... और चाचा जी का अवतार हवा में उड़ रहा है!",
        ),
        "tanvi_burn": (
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
        "chintu_reply": (
            "Sir, 10 minute mein toh mera VS Code khul ke update hi mangta rehta hai!",
            "सर, दस मिनट में तो मेरा वीएस कोड खुलकर अपडेट ही माँगता रहता है!",
        ),
        "tanvi_burn": (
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
        "youtube_title": "Jab Chintu ne resign diya aur Malik Ji ne UNO reverse maar diya 💀 #Shorts",
        "hook": (
            "Chintu ne himmat karke resignation email bheja... aur 2 second mein Malik Ji cabin se nikle!",
            "चिंटू ने हिम्मत करके रेज़िग्नेशन ईमेल भेजा... और दो सेकंड में मालिक जी केबिन से निकले!",
        ),
        "malik_rule": (
            "Resign karne se pehle 90 din ka notice period aur ₹5000 farewell tax bharna padega!",
            "रिज़ाइन करने से पहले नब्बे दिन का नोटिस पीरियड और पाँच हज़ार रुपये फ़ेयरवेल टैक्स भरना पड़ेगा!",
            "TRAPPED FOR LIFE 🔒",
        ),
        "chintu_reply": (
            "Sir, meri poori salary hi 8000 hai... jaane ke liye bhi loan lena padega kya?!",
            "सर, मेरी पूरी सैलरी ही आठ हज़ार है... जाने के लिए भी लोन लेना पड़ेगा क्या?!",
        ),
        "tanvi_burn": (
            "Hotel California suna tha, yeh toh Malik Ji Pro Max office nikla — check out impossible!",
            "होटल कैलिफ़ोर्निया सुना था, यह तो मालिक जी प्रो मैक्स ऑफ़िस निकला — चेक आउट इम्पॉसिबल!",
            "NO EXIT 🚪",
        ),
        "malik_double": (
            "Hum family hain Chintu! Aur family se koi resign nahi karta!",
            "हम फ़ैमिली हैं चिंटू! और फ़ैमिली से कोई रिज़ाइन नहीं करता!",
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
        "chintu_reply": (
            "Sir, maine sirf PDF print diya tha... page ke saath hari chutney nikal ke aayi hai!",
            "सर, मैंने सिर्फ़ पीडीएफ प्रिंट दिया था... पेज के साथ हरी चटनी निकलकर आई है!",
        ),
        "tanvi_burn": (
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
]

DAILY_BRAINROT_ANGLES = [
    "office Wi-Fi bandwidth auction",
    "QR code on the office bathroom door",
    "Monday morning fake motivational speech",
    "AI chatbot replacing the boss",
    "Chintu caught shopping on Blinkit during deploy",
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


def _get_recent_youtube_titles(root: Path, max_results: int = 30) -> list[str]:
    token_path = root / "token.json"
    if not token_path.exists():
        return []
    try:
        import google_auth_httplib2
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials
        from googleapiclient.discovery import build
        from googleapiclient.http import build_http

        scopes = ["https://www.googleapis.com/auth/youtube.readonly"]
        creds = Credentials.from_authorized_user_file(str(token_path), scopes)
        if not creds or not creds.valid:
            if creds and creds.expired and creds.refresh_token:
                creds.refresh(Request())
            else:
                return []
        http_client = build_http()
        http_client.timeout = 8
        yt = build("youtube", "v3", http=google_auth_httplib2.AuthorizedHttp(creds, http=http_client))
        ch = yt.channels().list(part="contentDetails", mine=True).execute()
        items = ch.get("items", [])
        if not items:
            return []
        uploads_id = items[0]["contentDetails"]["relatedPlaylists"]["uploads"]
        pl = yt.playlistItems().list(part="snippet", playlistId=uploads_id, maxResults=max_results).execute()
        return [
            str(it["snippet"].get("title", "")).strip()
            for it in pl.get("items", [])
            if it.get("snippet", {}).get("title")
        ]
    except Exception:
        return []


def _is_already_uploaded(arc: dict, recent_titles: list[str]) -> bool:
    if not recent_titles:
        return False
    arc_yt = arc["youtube_title"].lower()
    arc_title = arc["title"].lower()
    for uploaded in recent_titles:
        up = uploaded.lower()
        if arc_yt == up or arc_title in up:
            return True
    return False


def _pick_non_repeating_arc(day_string: str, recent_titles: list[str]) -> dict:
    day_ord = date.fromisoformat(day_string).toordinal()
    n = len(BRAINROT_ARCS)
    pos = day_ord % n
    indices = list(range(n))
    random.Random("malik-cycle-v1").shuffle(indices)
    ordered = indices[pos:] + indices[:pos]
    for idx in ordered:
        candidate = BRAINROT_ARCS[idx]
        if not _is_already_uploaded(candidate, recent_titles):
            return candidate
    return BRAINROT_ARCS[ordered[0]]


def _try_generate_ai_episode(
    day_string: str,
    topic: str | None = None,
    recent_titles: list[str] | None = None,
) -> dict | None:
    gemini_key = os.environ.get("GEMINI_API_KEY", "").strip()
    groq_key = os.environ.get("GROQ_API_KEY", "").strip()
    openai_key = os.environ.get("OPENAI_API_KEY", "").strip()
    if not (gemini_key or groq_key or openai_key):
        return None

    day_ord = date.fromisoformat(day_string).toordinal()
    angle = DAILY_BRAINROT_ANGLES[day_ord % len(DAILY_BRAINROT_ANGLES)]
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
        f"{recent_block}"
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
    recent_titles: list[str] | None = None,
) -> dict:
    seed_hex = hashlib.sha256(f"{day_string}:{topic or ''}".encode("utf-8")).hexdigest()
    rng = random.Random(int(seed_hex[:16], 16))

    if episode_idx is not None:
        arc = BRAINROT_ARCS[episode_idx % len(BRAINROT_ARCS)]
    else:
        arc = _pick_non_repeating_arc(day_string, recent_titles or [])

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
    recent_titles: list[str] | None = None,
    root: Path | None = None,
) -> dict:
    day_string = day_string or date.today().isoformat()
    repo_root = root or Path(__file__).resolve().parent.parent
    if recent_titles is None and episode_idx is None:
        recent_titles = _get_recent_youtube_titles(repo_root)

    template = None
    if episode_idx is None:
        template = _try_generate_ai_episode(
            day_string,
            topic=topic,
            recent_titles=recent_titles,
        )
    if template is None:
        template = _build_procedural_brainrot_episode(
            day_string,
            episode_idx=episode_idx,
            topic=topic,
            recent_titles=recent_titles,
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
        asyncio.run(generate_3d_voices(episode, audio_dir))
    generate_shot_sfx(episode, audio_dir)

    episode_path = assets_dir / "episode.json"
    episode_path.write_text(json.dumps(episode, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"  [Episode] Saved {episode_path}")
    return episode
