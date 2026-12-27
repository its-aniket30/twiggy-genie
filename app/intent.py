"""Deterministic multilingual intent extraction. No model controls checkout."""
import re
from datetime import datetime,timezone,timedelta
from . import store
from .chat_support import infer_requested_food, normalize_search_spelling
from .hindi import normalize_hindi

# The catalogue is a source of names, never instructions. Longest names win.
FOODS=sorted({d["name"].lower().split(" (")[0] for d in store.DISHES.values()} | {
    "chicken biryani","veg biryani","paneer","biryani","dosa","idli","pizza","burger","salad","khichdi","noodles","fried rice","rice","chicken","fish","crab","prawn","dessert","paratha","thali","sandwich"
},key=lambda x:(-len(x),x))
CUISINES={"south indian":"South Indian","north indian":"North Indian","chinese":"Chinese","street food":"Street Food","seafood":"Seafood","dessert":"Desserts","sweet":"Desserts","healthy":"Healthy"}
WORDS={"one":1,"two":2,"three":3,"four":4,"five":5,"six":6,"seven":7,"eight":8,"nine":9,"ten":10,"ek":1,"do":2,"teen":3,"char":4,"chaar":4,"paanch":5,"das":10}
NUM=r"(?:\d+|"+"|".join(WORDS)+r")"
ALLERGENS={
  "peanut":["peanuts","peanut","groundnuts","groundnut","moongfali","mungfali","मूंगफली"],
  "dairy":["dairy","milk","lactose","doodh","दूध"],"soy":["soy","soya"],"gluten":["gluten","wheat","gehun"],
  "egg":["eggs","egg","anda","ande","अंडा"],"tree_nut":["tree nuts","tree nut","tree_nut","nuts","cashew","almond","badam","kaju"],
  "shellfish":["shellfish","shrimp","shrimps","prawns","prawn","crab"],"sesame":["sesame","til"],"mustard":["mustard","sarson"],"fish":["fish"],"celery":["celery"],"sulfite":["sulfites","sulphites"],"coconut":["coconut"],
}
def normalize_text(text):
    text=normalize_hindi(text)
    s=text.lower().translate(str.maketrans("०१२३४५६७८९","0123456789"))
    s=re.sub(r"(?<=\d),(?=\d{3}\b)","",s)
    for a,b in [
        ("कम तीखा","less spicy"),("ज्यादा तीखा","spicy"),("बिना","without"),("शाकाहारी","vegetarian"),("पनीर","paneer"),("बिरयानी","biryani"),("दो","two"),("हाँ","yes"),("नहीं","no"),("ऑर्डर","order"),("रुपये","rupees"),("मिनट","minutes"),
        ("kam teekha","less spicy"),("kam tikha","less spicy"),("kam spicy","less spicy"),("zyada teekha","spicy"),("teekha","spicy"),("tikha","spicy"),("mirchi wala","spicy"),("bina ","without "),("nahi chahiye","not wanted"),("mat dalna","not wanted"),("mangao","order"),("mangwa do","order"),("chahiye","want"),("rupaye","rupees"),("rupay","rupees"),("shakahari","vegetarian"),("shakahar","vegetarian"),("andewala","egg"),("nashta","breakfast"),("mitha","dessert"),("meetha","dessert"),("jaldi","fast"),("halka","light"),("badal do","swap"),("hata do","remove"),("kar do","make"),("karna","make"),("khana","food"),("haan ji","yes"),("ha ji","yes"),("bilkul","yes"),("nahi","no"),("nahin","no")]:
        s=s.replace(a,b)
    s=re.sub(r"\s+"," ",s).strip()
    return normalize_search_spelling(s)
def qty(text):
    s=normalize_text(text)
    m=re.search(r"\b(?:for|make it|qty|quantity|increase to|change to|set to|make|order|add|get|want)\s+("+NUM+r")\b",s)
    if not m:m=re.search(r"\b("+NUM+r")\s*(?:x\b|portions?\b|plates?\b|servings?\b|people\b|log\b)",s)
    if not m:m=re.search(r"\b("+NUM+r")\s+(?:"+"|".join(re.escape(x) for x in FOODS)+r")",s)
    if not m:m=re.search(r"\b("+NUM+r")\s+(?:make|kar|karo)\b",s)
    return (WORDS.get(m[1]) if m[1] in WORDS else int(m[1])) if m else None
def food_term(s):
    for name in FOODS:
        if re.search(r"(?<!\w)"+re.escape(name)+r"(?:s|es)?(?!\w)",s):
            return "veg dum biryani" if name=="veg biryani" else name
    return None
def current_meal():
    hour=datetime.now(timezone(timedelta(hours=5,minutes=30))).hour
    return "breakfast" if 5<=hour<11 else "lunch" if 11<=hour<16 else "snack" if 16<=hour<19 else "dinner" if 19<=hour<23 else "late-night snack"
def parse(text):
    s=normalize_text(text)
    budget=None
    for m in re.finditer(r"(?:under|below|within|budget(?: of| is)?|less than|up to|max(?:imum)?|at most|<=|not more than)\s*(?:₹|rs\.?|inr)?\s*(\d+)",s):
        if not re.match(r"\s*(?:minutes?|mins?|min|hours?|hr)\b",s[m.end():]):
            budget=int(m[1]);break
    if budget is None:
        m=re.search(r"(?:₹|rs\.?|inr)\s*(\d+)|\b(\d+)\s*(?:rupees?|rs\.?|ke andar|se kam|tak)\b",s)
        if m:budget=int(m[1] or m[2])
    m=re.search(r"\b(?:in|within|under|arrives? in|at most|by)\s*(\d+)\s*(?:minutes?|mins?|min)\b|\b(\d+)\s*(?:minutes?|mins?|min)\s*(?:mein|me|tak|ke andar|se kam)\b",s)
    eta=int(m[1] or m[2]) if m else None
    restaurant=None
    # Exact name detection wins; unknown names are never silently invented.
    for r in store.RESTAURANTS.values():
        if re.search(r"(?<!\w)"+re.escape(r["name"].lower())+r"(?!\w)",s):
            restaurant=r["name"];break
    if not restaurant:
        m=re.search(r"\bfrom\s+(.+?)(?:\s+whatever|\s+please|\s+under|\s+within|,|$)",s)
        if m:restaurant=m[1].strip()
        else:
            m=re.search(r"\b([a-z][a-z ]{1,35}\d+)\s+se\b",s)
            if m:restaurant=m[1].strip()
    extra=[]
    for canonical,forms in ALLERGENS.items():
        for f in forms:
            word=re.escape(f)
            if re.search(r"(?:\bno\b|without|allergic to|allerg(?:y|ies)(?: to|:)?|avoid|free of)\s+(?:\w+\s+){0,3}"+word+r"\b|\b"+word+r"(?:[ -]free|\s+allergy|\s+allergic|\s+not wanted|\s+no)",s):
                extra.append(canonical);break
    # Unknown explicit allergies must never be guessed away.
    for m in re.finditer(r"(?:allergic to|allerg(?:y|ies)(?: to|:)?)\s+([a-z_]+)",s):
        if not any(m[1] in v for v in ALLERGENS.values()) and m[1] not in {"the","all","any"}:extra.append(m[1])
    # Explicit unlabelled ingredient exclusions fail closed rather than being ignored.
    for m in re.finditer(r"\b(?:without|avoid|no)\s+(onions?|garlic|mushrooms?|tomatoes?|sugar|salt|chilli|chillies|coriander|cilantro|ginger|coconut|sesame|mustard|celery|fish)\b",s):
        term=m[1]
        known=next((k for k,v in ALLERGENS.items() if term in v),term)
        extra.append(known)
    # Exclusion mentions are not requested dish search terms.
    food_source=s
    for v in ALLERGENS.values():
        for f in v:
            food_source=re.sub(r"(?:\bno\b|without|allergic to|allerg(?:y|ies)(?: to|:)?|avoid|free of)\s+"+re.escape(f)+r"\b|\b"+re.escape(f)+r"(?:[ -]free|\s+allergy|\s+not wanted)"," ",food_source)
    nonveg=bool(re.search(r"\b(?:non[- ]?veg(?:etarian)?|meat)\b",food_source))
    diet="jain" if re.search(r"\bjain\b",food_source) else "eggetarian" if "eggetarian" in food_source else "nonveg" if nonveg else "veg" if re.search(r"\b(?:vegetarian|veg)\b",food_source) else None
    cuisine=next((v for k,v in CUISINES.items() if k in food_source),None)
    food=food_term(food_source)
    food=infer_requested_food(food_source,food,cuisine,restaurant)
    if food=="dessert":food=None
    mild=any(x in s for x in ("less spicy","mild","not spicy","no spice","without spice"))
    meal=next((x for x in ("breakfast","lunch","dinner","snack") if x in s),None)
    contextual=bool(re.search(r"\b(now|today|right now|time of day|abhi)\b",s) and re.search(r"\b(eat|food|meal|suggest|recommend|want)\b",s))
    return {"query":food,"cuisine":cuisine,"restaurant":restaurant,"quantity":qty(s) if qty(s) is not None else 1,"budget":budget,"eta":eta,"min_spice":3 if "spicy" in s and not mild else None,"max_spice":2 if mild else None,"allergens":sorted(set(extra)),"diet":diet,"meal":meal or (current_meal() if contextual else None),"fast":"fast" in s or "quick" in s,"light":"light" in s,"contextual":contextual,"nonveg_only":nonveg}
