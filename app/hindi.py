"""Conservative Devanagari normalization for Twiggy Genie's existing intent parser."""
import re
import unicodedata

_DEV = re.compile(r"[\u0900-\u097f]")
# Longer phrases take priority; do not match a substring inside a Hindi word.
_ALIASES = {
    "पिज्जा": "pizza", "पिज़्ज़ा": "pizza", "पीजा": "pizza", "बर्गर": "burger",
    "सैंडविच": "sandwich", "पास्ता": "pasta", "मोमोज": "momos", "मोमोज़": "momos",
    "समोसा": "samosa", "ढोकला": "dhokla", "कचौड़ी": "kachori", "पालक पनीर": "palak paneer",
    "और विकल्प": "more options", "और दिखाओ": "more options", "अगला पेज": "next page",
    "मुझे": "I", "मेरे लिए": "for me", "मैं": "I", "आप": "you",
    "कृपया": "please", "प्लीज": "please", "चाहिए": "want", "चाहिये": "want",
    "देना चाहिए": "want", "दे दीजिए": "want", "दे दो": "want", "देना": "want",
    "भेज देना": "send", "भेज दो": "send", "मंगवाना है": "want",
    "कोई भी": "any", "कुछ": "some", "अच्छा": "good", "बहुत": "very",
    "दिखाओ": "show me", "बताओ": "suggest", "सुझाव": "suggest", "सुझाओ": "suggest",
    "क्या खाऊं": "what should i eat", "क्या खाऊँ": "what should i eat",
    "आज": "today", "अभी": "now", "खाना": "food", "भोजन": "meal", "डिश": "meal",
    "नाश्ता": "breakfast", "ब्रेकफास्ट": "breakfast", "लंच": "lunch",
    "दोपहर का खाना": "lunch", "रात का खाना": "dinner", "डिनर": "dinner",
    "स्नैक": "snack", "हल्का": "light", "जल्दी": "fast", "फटाफट": "fast",
    "कम तीखा": "less spicy", "ज्यादा तीखा": "spicy", "ज़्यादा तीखा": "spicy",
    "बिना मिर्च": "without chilli", "तीखा नहीं": "not spicy", "तीखा": "spicy",
    "मसालेदार": "spicy", "माइल्ड": "mild",
    "नॉन वेज": "nonveg", "नॉन-वेज": "nonveg", "नॉनवेज": "nonveg",
    "मांसाहारी": "nonveg", "शाकाहारी": "vegetarian", "वेजिटेरियन": "vegetarian",
    "वेजिटेबल": "vegetarian", "वेज": "vegetarian", "जैन": "jain",
    "रुपये": "rupees", "रुपए": "rupees", "रूपए": "rupees", "रुपया": "rupees",
    "रुपीज": "rupees", "बजट": "budget", "के अंदर": "ke andar", "के अन्दर": "ke andar",
    "से कम": "se kam", "तक": "tak", "अधिकतम": "max", "मिनट": "minutes",
    "में": "mein", "मिनटों": "minutes",
    "एक": "one", "दो": "two", "तीन": "three", "चार": "four", "पांच": "five", "पाँच": "five",
    "प्लेट": "plates", "सर्विंग": "servings",
    "दो कर दो": "make it two", "दो कर दीजिए": "make it two",
    "तीन कर दो": "make it three", "एक कर दो": "make it one",
    "कार्ट दिखाओ": "view cart", "कार्ट": "cart", "प्रीव्यू": "preview",
    "ऑर्डर की स्थिति": "order status", "ऑर्डर ट्रैक करो": "track order",
    "दूसरा विकल्प": "another option", "कुछ और": "something else",
    "ऑप्शन": "option", "विकल्प": "option",
    "इडली सांभर": "idli sambar", "इडली सांबर": "idli sambar",
    "इडली संबर": "idli sambar", "इडली सम्बर": "idli sambar", "इडली": "idli", "इड्ली": "idli",
    "मसाला डोसा": "masala dosa", "डोसा": "dosa", "दोसा": "dosa",
    "मेदु वडा": "medu vada", "मेदु वड़ा": "medu vada", "उपमा": "rava upma",
    "रवा उपमा": "rava upma", "आलू पराठा": "aloo paratha", "पराठा": "paratha",
    "वेज बिरयानी": "veg dum biryani", "वेज दम बिरयानी": "veg dum biryani",
    "चिकन बिरयानी": "chicken biryani", "पनीर बिरयानी": "paneer biryani",
    "बिरयानी": "biryani", "बिरियानी": "biryani",
    "जीरा राइस": "jeera rice", "जीरा चावल": "jeera rice", "लेमन राइस": "lemon rice",
    "फ्राइड राइस": "fried rice", "राइस": "rice", "चावल": "rice", "खिचड़ी": "khichdi", "खिचडी": "khichdi",
    "वेज सलाद": "vegetarian salad", "वेजिटेबल सलाद": "vegetarian salad",
    "वेजिटेबल सैलड": "vegetarian salad",
    "सलाद": "salad", "सैलड": "salad", "पनीर टिक्का सलाद": "paneer tikka salad",
    "पनीर बटर मसाला": "paneer butter masala", "कड़ाई पनीर": "kadai paneer",
    "चिली पनीर": "chilli paneer", "पनीर": "paneer", "दाल मखनी": "dal makhani",
    "थाली": "thali", "छोले भटूरे": "chole bhature",
    "पाव भाजी": "pav bhaji", "वड़ा पाव": "vada pav",
    "दाबेली": "dabeli", "भेल पुरी": "bhel puri", "पानी पुरी": "pani puri",
    "नूडल्स": "noodles", "मंचूरियन": "manchurian",
    "चिकन": "chicken", "बटर चिकन": "butter chicken", "मटन": "mutton",
    "फिश": "fish", "मछली": "fish", "फिश फ्राई": "fish fry",
    "गुलाब जामुन": "gulab jamun", "रसमलाई": "rasmalai", "मिठाई": "dessert",
    "मीठा": "dessert", "दक्षिण भारतीय": "south indian", "उत्तर भारतीय": "north indian",
    "चाइनीज": "chinese", "चाइनीज़": "chinese", "स्ट्रीट फूड": "street food",
    "मूंगफली": "peanut", "मूँगफली": "peanut", "पीनट": "peanut",
    "दूध": "dairy", "डेयरी": "dairy", "लैक्टोज": "lactose", "सोया": "soy",
    "अंडा": "egg", "अंडे": "egg", "ग्लूटेन": "gluten", "गेहूं": "wheat", "गेहूँ": "wheat",
    "बादाम": "almond", "काजू": "cashew", "तिल": "sesame", "सरसों": "mustard",
    "नारियल": "coconut", "प्याज": "onion", "प्याज़": "onion", "लहसुन": "garlic",
    "बिना": "without", "एलर्जी": "allergy", "अलर्जी": "allergy",
    "नहीं चाहिए": "not wanted", "मत डालना": "not wanted", "न डालें": "not wanted",
    "और": "and", "है": "", "हैं": "", "का": "", "की": "", "के": "",
    "ऑर्डर": "order", "करना": "make", "कर दो": "make",
    "हाँ": "yes", "हां": "yes", "नहीं": "no", "नही": "no",
}
# Explicit allergy/exclusion phrases. A single unsupported exclusion is rejected.
_RESTRICTIONS = {
    "peanut","dairy","milk","lactose","soy","gluten","wheat","egg","almond","cashew",
    "tree_nut","sesame","mustard","coconut","fish","shellfish","celery","sulfite",
    "onion","garlic","chilli",
}
for _hi, _en in list(_ALIASES.items()):
    if _en in _RESTRICTIONS:
        for _suffix in (" से एलर्जी है", " से एलर्जी", " की एलर्जी है", " नहीं चाहिए",
                        " मत डालना", " के बिना", " से अलर्जी है"):
            _ALIASES[_hi + _suffix] = "without " + _en
_ALIASES["प्याज लहसुन के बिना"] = "without onion without garlic"
_ALIASES["बिना प्याज लहसुन"] = "without onion without garlic"
_ALIASES["बिना प्याज़ लहसुन"] = "without onion without garlic"
# Do not allow deletion of surrounding words to manufacture an affirmative.
_EXACT = {"हाँ":"yes","हां":"yes","हाँ जी":"yes","हां जी":"yes","जी हाँ":"yes","जी हां":"yes",
          "नहीं":"no","नही":"no","नहीं धन्यवाद":"no"}
_PATTERN = re.compile(r"(?<![\w\u0900-\u097f])(?:" +
    "|".join(re.escape(k) for k in sorted(_ALIASES, key=len, reverse=True)) +
    r")(?![\w\u0900-\u097f])")

def normalize_hindi(text):
    if not _DEV.search(text):
        return text
    text = unicodedata.normalize("NFC", text).translate(str.maketrans("०१२३४५६७८९", "0123456789"))
    text = re.sub(r"\s+", " ", text).strip().replace("।", ".")
    if text.rstrip(".!?") in _EXACT:
        return _EXACT[text.rstrip(".!?")]
    text = _PATTERN.sub(lambda m: " " + _ALIASES[m[0]] + " ", text)
    return re.sub(r"\s+", " ", text).strip()

def hindi_needs_clarification(text):
    if not _DEV.search(text):
        return False
    normalized = normalize_hindi(text).lower().rstrip(".!?").strip()
    if _DEV.search(normalized):
        return True
    # Only supported explicit yes/no forms are interpreted as confirmation.
    if normalized in {"yes", "no", "confirm", "place order", "confirm order", "confirm high-value purchase"} or re.search(r"\byes\b", normalized):
        original = unicodedata.normalize("NFC", text).replace("।", ".").strip().rstrip(".!?")
        return original not in _EXACT
    if re.search(r"\b(?:no|not wanted|allerg(?:y|ic|ies))\b", normalized):
        return True
    for m in re.finditer(r"\bwithout\s+([a-z_]+)", normalized):
        if m[1] not in _RESTRICTIONS and m[1] != "spice":
            return True
    # Guard against "without" lacking a recognized argument.
    if re.search(r"\bwithout\b(?!\s+[a-z_]+)", normalized):
        return True
    return False
