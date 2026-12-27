"""Catalogue-aware request parsing and recommendation paging helpers.

All actual menu rows and prices still come from the authenticated MCP search.
The text parser never creates a dish or an order.
"""
import re

PAGE_SIZE = 8
MORE_REQUESTS = {
    "more", "more options", "show more", "show more options", "next page",
    "another option", "something else", "anything else", "show alternatives",
    "other options", "give me more options", "try another", "show other options",
}
# Common speech/spelling variants; map only to catalogue search terms.
SPELLINGS = {"idly": "idli", "sambhar": "sambar", "sambaar": "sambar",
             "biriyani": "biryani", "briyani": "biryani", "biriani": "biryani",
             "manchurian": "manchurian", "chole bhature": "chole bhature",
             "szechuan": "schezwan", "schezwan": "schezwan"}
GENERIC = set("""a an the my me i you your some something anything any whatever
food foods dish dishes meal meals breakfast lunch dinner snacks snack options
option recommendation recommendations choice choices nice good great tasty delicious
best popular quick fast light spicy mild hot cold fresh hungry hunger please just
want need order ordering find suggest recommend show get give have like love looking
craving for to eat tell what should could would can do is are am be it this that
there now today tonight right under below within budget rupees rs inr minutes mins
minute min less more than max maximum time weather based vegetarian veg nonveg non
jain eggetarian healthy type cuisine cuisines indian chinese south north seafood
street dessert desserts sweet make quantity change increase decrease two one three
four five six seven eight nine ten people servings plates plate office party
and or with in at on by from without no not allergen allergies allergy allergic free
avoid wanted less than yes no hello hi hey namaste okay ok thanks thank
help hungry surprise usual reorder cart checkout review preview cancel track status
alternative alternatives select choose add remove swap replace confirm clear empty
kuch ke andar mein me se kam tak aur mujhe mujko hai ji wala wali karo kar chahiye
bas sirf thoda chalo khao khane rupay rupaye
log ek do teen char chaar paanch das kya ka ki ko aaj abhi
dine delivery deliver send arrives arrive ready menu price rating
""".split())
AMBIGUOUS = re.compile(r"\b(?:something nice|anything nice|something good|whatever|surprise me|what should i eat|i am hungry|i'm hungry|help me choose)\b")
def normalize_search_spelling(text):
    for old,new in SPELLINGS.items():
        text=re.sub(r"\b"+re.escape(old)+r"\b",new,text)
    return text

def infer_requested_food(text, known, cuisine=None, restaurant=None):
    """Recover a clear dish phrase outside the finite known-food vocabulary.

    A short bare dish name and explicit ordering/search verbs qualify. Broad
    meal requests and ambiguous chatter do not become fabricated dish names.
    """
    text=normalize_search_spelling(text.lower()).strip()
    if restaurant or re.search(r"\b(?:swap|replace|remove|quantity|make it|increase to|change to|set to|track|cancel|weather)\b",text):
        return known
    if AMBIGUOUS.search(text) and not known:
        return None
    if cuisine and not known:
        return None
    # Remove explicit filter expressions, not dish words.
    s=re.sub(r"\b(?:without|allergic to|allerg(?:y|ies)(?: to|:)?)\s+[^,;]+?(?=\s+(?:under|below|within|budget|for|and i |please|want)\b|[,;]|$)"," ",text)
    s=re.sub(r"\b(?:under|below|within|budget(?: of| is)?|less than|up to|max(?:imum)?|at most|not more than|in)\s*(?:₹|rs\.?|inr)?\s*\d+(?:\s*(?:rupees?|rs\.?|minutes?|mins?|min))?"," ",s)
    s=re.sub(r"(?:₹|\brs\.?|\binr)\s*\d+|\b\d+\s*(?:rupees?|minutes?|mins?|ke andar|se kam|tak)\b"," ",s)
    s=re.sub(r"\b(?:for\s+(?:the\s+)?(?:office|party|family)|for\s+(?:\d+|one|two|three|four|five|six|seven|eight|nine|ten)(?:\s+people)?)\b"," ",s)
    s=re.sub(r"\b(?:i'd|i'm|don't|can't|couldn't|let's)\b"," ",s)
    # For a full catalogue name prefer the existing canonical name, unless
    # additional non-generic words make it a more specific requested dish.
    words=re.findall(r"[a-z][a-z'-]*",s)
    phrase_words=[w for w in words if w not in GENERIC]
    phrase=" ".join(phrase_words)
    if not phrase or len(phrase_words)>6 or len(phrase)>80:
        return known
    if known:
        # Canonical plural/singular and aliases (e.g. veg biryani).
        key=known.lower().split(" (")[0]
        plain=" ".join(w for w in key.split() if w not in GENERIC)
        if phrase==plain or phrase==plain+"s" or phrase==plain+"es":
            return known
        variant = next((v for v in ("regular","large","combo","special") if v in phrase_words and v not in plain.split()),None)
        if variant and " ".join(w for w in phrase_words if w!=variant)==plain:
            return key+" ("+variant+")"
        if known=="veg dum biryani" and phrase=="biryani":
            return known
        # The original known exact name wins when its words are retained and
        # extra text consists only of filter/politeness words.
        if re.search(r"\b"+re.escape(key)+r"(?:s|es)?\b",text) and set(phrase_words)<=set(key.split()):
            return known
    explicit=bool(re.search(r"\b(?:order|want|need|craving|find|show|suggest|recommend|get|give|have|like|add|looking for)\b",text))
    # Do not interpret arbitrary long natural-language sentences as menu names.
    bare=len(words)<=6 and not re.search(r"[?!]",text)
    if explicit or bare or known:
        return phrase
    return known

def base_name(d):
    return d["name"].lower().split(" (")[0]

def diverse_order(candidates):
    """One of every distinct dish first, then other restaurants, then variants."""
    first,other_places,variants=[],[],[]
    names=set();places=set();ids=set()
    for d in candidates:
        if d["id"] in ids:
            continue
        ids.add(d["id"])
        name=base_name(d); place=(name,d["restaurant_id"])
        if name not in names:
            first.append(d);names.add(name);places.add(place)
        elif place not in places:
            other_places.append(d);places.add(place)
        else:
            variants.append(d)
    return first+other_places+variants

def related_candidates(candidates, cuisines, requested):
    # Similarity is based on actual catalogue cuisine or shared dish words.
    words=set(re.findall(r"[a-z]+",requested or ""))-GENERIC
    related=[d for d in candidates if d["cuisine"] in cuisines or
             words.intersection(re.findall(r"[a-z]+",base_name(d)))]
    # Rank shared dish words before a mere cuisine match.
    return sorted(related,key=lambda d:-len(words.intersection(re.findall(r"[a-z]+",base_name(d)))))

def unverified_exclusion(text, known_forms):
    """Unknown explicit exclusions must not turn into requested dish terms."""
    if re.search(r"\b(?:don't want|do not want|not wanted|not vegetarian|not jain)\b",text):
        return True
    safe=set(known_forms)|{"spice","spicy","onion","onions","garlic","mushroom","mushrooms",
        "tomato","tomatoes","sugar","salt","chilli","chillies","coriander","cilantro","ginger"}
    for m in re.finditer(r"\b(?:without|avoid|no)\s+(?:any\s+)?",text):
        rest=text[m.end():]
        if not any(re.match(re.escape(f)+r"(?![a-z_])",rest) for f in safe):
            return True
    return False
