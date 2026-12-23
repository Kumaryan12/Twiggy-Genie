"""Bounded Hindi and Hinglish evidence for the existing commerce gates."""

import re

DEVANAGARI = re.compile(r"[\u0900-\u097f]")
ROMAN_HINDI = re.compile(
    r"\b(?:bhai|mujhe|mera|meri|chahiye|chiye|karo|kar do|hata do|karna hai|ke andar|"
    r"se kam|nahi|nahin|mat|ki jagah|aur naan|pah[u]?n?cha|kahan tak|rupaye|haan|han|haa)\b",
    re.IGNORECASE,
)
NUMBERS = {
    "ek": 1,
    "do": 2,
    "teen": 3,
    "char": 4,
    "chaar": 4,
    "paanch": 5,
    "chhe": 6,
    "saat": 7,
    "aath": 8,
    "nau": 9,
    "das": 10,
    "एक": 1,
    "दो": 2,
    "तीन": 3,
    "चार": 4,
    "पाँच": 5,
    "पांच": 5,
    "छह": 6,
    "सात": 7,
    "आठ": 8,
    "नौ": 9,
    "दस": 10,
    "sau": 100,
    "do sau": 200,
    "teen sau": 300,
    "char sau": 400,
    "chaar sau": 400,
    "paanch sau": 500,
    "सौ": 100,
    "दो सौ": 200,
    "तीन सौ": 300,
    "चार सौ": 400,
    "पाँच सौ": 500,
    "पांच सौ": 500,
}
NUMBER = r"(?:\d+|" + "|".join(sorted(NUMBERS, key=len, reverse=True)) + r")"
ALLERGEN_WORDS = (
    r"peanuts?|tree[ _-]nuts?|milk|dairy|gluten|soy|eggs?|sesame|"
    r"moongfali|mungfali|मूंगफली|मूँगफली|दूध|ग्लूटेन|सोया|अंड[ाे]|तिल"
)
WORDS = {
    "moongfali": "peanut",
    "mungfali": "peanut",
    "मूंगफली": "peanut",
    "मूँगफली": "peanut",
    "दूध": "dairy",
    "milk": "dairy",
    "ग्लूटेन": "gluten",
    "सोया": "soy",
    "अंडा": "egg",
    "अंडे": "egg",
    "तिल": "sesame",
    "शाकाहारी": "vegetarian",
    "जैन": "jain",
    "पनीर": "paneer",
    "नान": "naan",
    "चिकन": "chicken",
    "मसालेदार": "spicy",
    "तीखा": "spicy",
    "तीखा खाना": "spicy food",
}


def language(text):
    return (
        "hi"
        if DEVANAGARI.search(text)
        else "hinglish"
        if ROMAN_HINDI.search(text)
        else "en"
    )


def number(value):
    return int(value) if value.isdecimal() else NUMBERS[value]


def evidence(text):
    """Keep the original message for the model and normalize only known evidence."""
    if language(text) == "en":
        return text
    text = text.casefold().translate(str.maketrans("०१२३४५६७८९", "0123456789"))
    # Avoid ASCII word boundaries at the end of Devanagari combining marks.
    text = re.sub(
        rf"(?<!\w)({ALLERGEN_WORDS})\s+(?:nahi(?:n)?(?:\s+hone chahiye|\s+chahiye)?|"
        r"नहीं(?: होने चाहिए| चाहिए)?|mat da(?:lo|alo|alna)|मत डालो|मत डालना|se allergy(?: hai)?|से एलर्जी(?: है)?)"
        r"(?=\s|[,.!?।]|$)",
        lambda m: "without " + WORDS.get(m[1], m[1]),
        text,
    )
    text = re.sub(
        r"(?<!\w)(?:"
        + "|".join(sorted(WORDS, key=len, reverse=True))
        + r")(?=\s|[,.!?।]|$)",
        lambda m: WORDS[m[0]],
        text,
    )
    for pattern, prefix in (
        (
            rf"(?:₹\s*)?({NUMBER})\s*(?:rupaye|रुपये|रुपए|₹)?\s+(?:ke andar|se kam|के अंदर|से कम)",
            "under",
        ),
        (rf"({NUMBER})\s*(?:rupaye|रुपये|रुपए|₹)?\s+(?:tak|तक)", "within"),
        (rf"(?:budget|बजट)\s*(?:of\s+)?(?:₹\s*)?({NUMBER})(?=\s|[,.!?।]|$)", "budget"),
    ):
        text = re.sub(
            pattern, lambda m, prefix=prefix: f"{prefix} {number(m[1])}", text
        )
    text = re.sub(
        rf"({NUMBER})\s+(?:ki jagah|के बजाय|की जगह)\s+({NUMBER})(?:\s+(?:kar do|कर दो))?",
        lambda m: f"make it {number(m[2])} from {number(m[1])}",
        text,
    )
    text = re.sub(
        rf"^({NUMBER})\s+(?:kar do|कर दो)(?=\s*[.!?।]*$)",
        lambda m: f"make it {number(m[1])}",
        text,
    )
    text = re.sub(
        rf"({NUMBER})\s+(?:aur|और)\s+([^,.!?।]+?)\s+(?:add kar do|add karo|जोड़ दो|डाल दो)",
        lambda m: f"add {number(m[1])} more {m[2]}",
        text,
    )
    text = re.sub(
        rf"({NUMBER})\s+([^,.!?।]+?)\s+(?:add kar do|add karo|जोड़ दो|डाल दो)",
        lambda m: f"add {number(m[1])} {m[2]}",
        text,
    )
    text = re.sub(
        r"([^,.!?।]+?)\s+(?:hata do|हटा दो),?\s+(?:aur |और )?([^,.!?।]+?)\s+"
        r"(?:add karo|add kar do|जोड़ दो|डाल दो)",
        r"replace \1 with \2",
        text,
    )
    text = re.sub(r"([^,.!?।]+?)\s+(?:hata do|हटा दो)", r"remove \1", text)
    text = re.sub(
        r"([^,.!?।]+?)\s+(?:add karo|add kar do|जोड़ दो|डाल दो)", r"add \1", text
    )
    text = re.sub(
        r"(?:order cancel kar do|ऑर्डर रद्द कर दो|ऑर्डर कैंसल कर दो)", "cancel order", text
    )
    text = re.sub(
        r"(?:mera )?order kahan tak pah(?:u|u?n)?cha(?: hai)?|(?:मेरा )?ऑर्डर कहाँ तक पहुँचा(?: है)?",
        "track order",
        text,
    )
    text = re.sub(
        r"(?:mujhe|मुझे)\s+(.+?)\s+(?:order karna hai|ऑर्डर करना है)", r"order \1", text
    )
    text = re.sub(
        r"\b(veg|vegetarian|jain)\s+(?:nahi(?:n)?|नहीं)(?=\s|[,.!?।]|$)",
        r"not \1",
        text,
    )
    text = re.sub(r"\b(?:non[- ]?veg)\b|मांसाहारी", "nonveg", text)
    text = re.sub(r"\b(?:allergy|allergic)\b|एलर्जी", "allergy", text)
    text = re.sub(r"\b(?:nahi|nahin|mat|ignore karo)\b|नहीं|मत", "not", text)
    return re.sub(r"\bd\d{4}\b", lambda m: m[0].upper(), text)


def consent(text):
    return text.casefold().strip(" .!?।") in {
        "haan",
        "han",
        "ha",
        "haa",
        "ji haan",
        "haan kar do",
        "haan order kar do",
        "confirm kar do",
        "approve kar do",
        "nahi",
        "nahin",
        "हाँ",
        "हां",
        "जी हाँ",
        "नहीं",
        "पुष्टि करो",
        "हाँ कर दो",
    }


LINES = {
    "decision": (
        "Preview par diye gaye buttons se approve ya reject kijiye.",
        "स्वीकृति या अस्वीकृति के लिए ऑर्डर की समीक्षा में दिए गए बटन इस्तेमाल करें।",
    ),
    "which_item": ("Kaunsa basket item badalna hai?", "बास्केट में कौन-सा आइटम बदलना है?"),
    "which_order": (
        "Kaunsa order? Reference batayiye.",
        "कौन-सा ऑर्डर? उसका रेफ़रेंस बताइए।",
    ),
    "budget": ("Yeh aapke budget se zyada hai.", "यह आपके बजट से ज़्यादा है।"),
    "allergy": (
        "Yeh aapki allergen restrictions se match nahi karta.",
        "यह आपकी एलर्जी संबंधी सीमाओं के अनुकूल नहीं है।",
    ),
    "restriction": (
        "Kaunsa allergen exclude karna hai? Naam batayiye.",
        "किस एलर्जेन से बचना है? उसका नाम बताइए।",
    ),
    "saved": (
        "Is basket ki limits update ho gayi hain.",
        "इस बास्केट की सीमाएँ अपडेट हो गई हैं।",
    ),
    "updated": ("Basket update ho gayi hai.", "बास्केट अपडेट हो गई है।"),
    "choices": (
        "Yeh options aapki limits ke andar hain.",
        "ये विकल्प आपकी सीमाओं के अंदर हैं।",
    ),
    "no_choices": (
        "In limits mein compatible option nahi mila.",
        "इन सीमाओं के अंदर कोई उपयुक्त विकल्प नहीं मिला।",
    ),
    "preview": (
        "Total {total} hai. Review karke button se approve ya reject kijiye.",
        "कुल {total} है। समीक्षा करके बटन से स्वीकृत या अस्वीकृत करें।",
    ),
    "tracking": ("Order ka status: {status}.", "ऑर्डर की स्थिति: {status}।"),
    "cancel": (
        "Cancel karna hai? Review karke button se faisla kijiye.",
        "ऑर्डर रद्द करना है? समीक्षा करके बटन से निर्णय लें।",
    ),
}


def line(key, lang, **values):
    return LINES[key][lang == "hi"].format(**values)
