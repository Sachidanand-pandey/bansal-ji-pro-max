from datetime import date

BOSS = "मालिक जी"
EMPLOYEE = "बंटी"
SMART = "श्रुति"
HR = "मोंटी (HR)"
UNCLE = "चाचा जी"

# Original reusable episode patterns. Day number rotates through combinations.
situations = [
    ("Monday की मीटिंग", "आज सब अपना काम बताओ।", "सर, मेरा काम तो हो गया था... बस काम ने मुझे नहीं देखा।", "बंटी, बहाने में भी तुमने मेहनत कर ली।"),
    ("ऑफिस की चाय", "चाय ब्रेक पाँच मिनट का था, आधा घंटा कैसे हो गया?", "सर, चाय ठंडी थी, इसलिए हम उसे गर्म चर्चा से गर्म कर रहे थे।", "वाह! अब चाय के साथ बहाने भी फ्री हैं।"),
    ("वर्क फ्रॉम ऑफिस", "आज सब टाइम पर क्यों नहीं आए?", "सर, ट्रैफिक में फँसा था।", "मोंटी, पैदल ट्रैफिक में भी चालान कटेगा क्या?"),
    ("डेडलाइन का डर", "प्रोजेक्ट पूरा हुआ या नहीं?", "सर, लगभग पूरा है। बस शुरू करना बाकी है।", "बंटी, तुम्हारा आत्मविश्वास देखकर डेडलाइन भी डर गई।"),
    ("सैलरी की बात", "इस महीने सबको मोटिवेशन मिलेगा।", "सर, मोटिवेशन के साथ सैलरी भी मिल सकती है?", "श्रुति, तुम सीधे मुद्दे पर आती हो!"),
    ("ऑफिस का नया नियम", "आज से ऑफिस में कोई बहाना नहीं चलेगा।", "सर, ये नियम लागू करने के लिए भी एक बहाना चाहिए।", "चाचा जी, आप तो नियम से पहले ही रिटायर हो गए!"),
]

def make_episode(day_string=None):
    day_string = day_string or date.today().isoformat()
    day_num = int(day_string.replace("-", ""))
    title, line1, line2, punch = situations[day_num % len(situations)]
    # Keep six short scenes and a recurring closing line.
    dialogues = [
        ("malik", f"सुप्रभात टीम! आज है {title}।"),
        ("malik", line1),
        ("bunty", line2),
        ("shruti", punch),
        ("chacha", "हमारे ज़माने में बहाने नहीं, सीधे छुट्टी ली जाती थी!"),
        ("malik", "बस बहुत हुआ! कल से सब समय पर काम करेंगे... शायद!"),
    ]
    scenes = []
    for index, (speaker, text) in enumerate(dialogues, start=1):
        scenes.append({
            "number": index,
            "speaker": speaker,
            "speaker_name": {
                "malik": BOSS, "bunty": EMPLOYEE,
                "shruti": SMART, "monty": HR, "chacha": UNCLE
            }[speaker],
            "dialogue": text,
            "seconds": 8
        })
    return {
        "series": "Malik Ji Pro Max",
        "date": day_string,
        "title": f"{title} | Malik Ji Pro Max",
        "format": "1080x1920",
        "scenes": scenes
    }
