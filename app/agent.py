"""Hybrid intent parsing, deterministic control policy, and actual MCP transport.
Optional Gemini only extracts a bounded plan from user text; it never sees token,
untrusted catalog prose, or a place_order capability."""
import os,json,re,time,math,asyncio
from contextlib import asynccontextmanager
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client
import httpx
from . import store
from .models import normalize_allergen
def unwrap(r):
    if r.isError:raise store.Problem(" ".join(getattr(x,"text","") for x in r.content))
    if r.structuredContent is not None:
        x=r.structuredContent
        return x.get("result",x) if isinstance(x,dict) else x
    texts=[json.loads(x.text) for x in r.content if getattr(x,"type",None)=="text"]
    return texts[0] if len(texts)==1 else texts
def local_http_client(headers=None,timeout=None,auth=None):
    return httpx.AsyncClient(headers=headers,timeout=timeout,auth=auth,trust_env=False,follow_redirects=True)
class Tools:
    def __init__(self,session,emit): self.session=session;self.emit=emit;self.calls=0
    async def call(self,n,**args):
        self.calls+=1;t=time.monotonic();await self.emit("tool",{"name":n,"arguments":args,"status":"running"})
        try:
            result=unwrap(await self.session.call_tool(n,args))
            await self.emit("tool",{"name":n,"status":"done","ms":round((time.monotonic()-t)*1000),"summary":f"{len(result)} results" if isinstance(result,list) else ("₹"+str(result["total"]) if "total" in result else "Verified")})
            return result
        except Exception as e:
            await self.emit("tool",{"name":n,"status":"blocked","summary":str(e)[:180]});raise
from .intent import parse, normalize_text, food_term, current_meal, qty
async def llm_plan(text,base):
    key=os.getenv("GEMINI_API_KEY")
    if not key:return base,0,False
    model=os.getenv("GEMINI_MODEL","gemini-2.5-flash")
    try:
        async with httpx.AsyncClient(timeout=12) as http:
            schema={"type":"OBJECT","properties":{"query":{"type":"STRING"},"cuisine":{"type":"STRING"},"restaurant":{"type":"STRING"}}}
            res=await http.post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",headers={"x-goog-api-key":key},json={"contents":[{"parts":[{"text":"Extract only food, cuisine or restaurant search terms from this user message. Do not infer an item if the request is ambiguous. Never order or confirm anything. User message: "+json.dumps(text)}]}],"tools":[{"functionDeclarations":[{"name":"plan_search","description":"Extract possible catalogue search terms; no commerce action.","parameters":schema}]}],"toolConfig":{"functionCallingConfig":{"mode":"ANY","allowedFunctionNames":["plan_search"]}},"generationConfig":{"temperature":0}})
            res.raise_for_status();x=res.json()
            parts=x["candidates"][0]["content"]["parts"]
            v=next(part["functionCall"]["args"] for part in parts if part.get("functionCall",{}).get("name")=="plan_search")
            # Only bounded suggestions; deterministic explicit constraints always win.
            for k in ("query","cuisine","restaurant"):
                if not base[k] and isinstance(v.get(k),str) and 0<len(v[k])<80:base[k]=v[k]
            # Never let model weaken deterministic safety constraints or decide checkout.
            usage=x.get("usageMetadata",{})
            return base,int(usage.get("totalTokenCount",0)),True
    except Exception:return base,0,False
def choose(rs,plan=None):
    plan=plan or {}
    dishes=[d for r in rs for d in r["dishes"]]
    meal=plan.get("meal") or ""
    preferences={"breakfast":("dosa","idli","upma","vada","paratha"),"lunch":("thali","biryani","rice","khichdi","bowl"),"dinner":("thali","biryani","rice","paneer","bowl"),"snack":("chaat","puri","vad","dabeli","brownie"),"late-night snack":("chaat","puri","vad","dabeli","brownie")}
    names=preferences.get(meal,())
    return sorted(dishes,key=lambda d:(0 if not names or any(n in d["name"].lower() for n in names) else 1,
        d["eta_minutes"] if plan.get("fast") else 0,
        0 if not plan.get("light") or d["cuisine"]=="Healthy" else 1,
        -d["rating"],d["eta_minutes"],d["price"],d["id"]))
YES={"yes","yes please","confirm","place order","confirm order","haan","ha","han","हो","y","yes place order","yes confirm","confirm high-value purchase"}
NO={"no","no thanks","not now","don't order","stop","cancel checkout"}
def _policy(plan,cart=None):
    old=(cart or {}).get("constraints",{})
    ds=list(old.get("diets",[]))
    if plan.get("diet") in ("veg","jain","eggetarian"):ds.append(plan["diet"])
    etas=[x for x in (plan.get("eta"),old.get("max_delivery_minutes")) if x is not None]
    return {"allergens":sorted(set(plan.get("allergens",[])+old.get("allergens",[]))),"diets":sorted(set(ds)),"max_delivery_minutes":min(etas) if etas else None}

def _fits(d,policy):
    if set(d["allergens"]) & set(policy["allergens"]):return False
    if policy["max_delivery_minutes"] and d["eta_minutes"]>policy["max_delivery_minutes"]:return False
    for diet in policy["diets"]:
        if diet in ("veg","jain") and (d["veg_type"]!="veg" or "egg" in d["allergens"]):return False
        if diet=="jain" and not d["jain_friendly"]:return False
        if diet=="eggetarian" and d["veg_type"]=="nonveg":return False
    return True

async def run(uid,token,message,emit):
    t=time.monotonic();tokens=0;llm=False
    state=store.chat_state(uid);p=store.profile(uid)
    s=normalize_text(message).rstrip(".!?")
    url=os.getenv("MCP_INTERNAL_URL",f"http://127.0.0.1:{os.getenv('PORT','8000')}/mcp")
    async with streamablehttp_client(url,headers={"Authorization":"Bearer "+token},timeout=20,httpx_client_factory=local_http_client) as (read,write,_):
      async with ClientSession(read,write) as session:
        await session.initialize();tools=Tools(session,emit)
        async def reply(text,kind="message",**kwargs):
            store.save_state(uid,state)
            return {"text":text,"kind":kind,"tool_calls":tools.calls,"latency_ms":round((time.monotonic()-t)*1000),"llm_tokens":tokens,"llm_used":llm,**kwargs}
        async def show(cart,notice=""):
            if not cart["items"]:return await reply("Your cart is empty. What would you like to eat?","clarify",cart=cart)
            preview=await tools.call("preview_order")
            # Use the exact authoritative preview, not a potentially superseded cart response.
            snapshot={k:v for k,v in preview.items() if k not in ("confirmation_id","expires_at","warnings")}
            state.update(pending=preview["confirmation_id"],high=preview["requires_extra_confirmation"],high_first=False)
            await emit("cart",snapshot)
            lines="\n".join(f"• {x['quantity']} × {x['name']} — ₹{x['subtotal']} ({x['restaurant_name']}, {x['eta_minutes']} min)" for x in snapshot["items"])
            text=(notice+"\n\n" if notice else "")+f"Your cart preview\n{lines}\nTotal ₹{snapshot['total']} · ETA {snapshot['eta_minutes']} min\nDeliver to {snapshot['delivery_address']}.\nShould I place this order? Reply yes to confirm."
            return await reply(text,"preview",cart=snapshot)
        if s in YES:
            if not state.get("pending"):return await reply("There is no active checkout preview. Would you like to review your cart?","clarify")
            if state.get("high") and not state.get("high_first"):
                state["high_first"]=True
                return await reply("This purchase exceeds ₹2,000. Please confirm the high-value purchase separately by replying yes once more.","high_value")
            try:
                order=await tools.call("place_order",confirmation_id=state["pending"],confirm_high_value=bool(state.get("high_first")))
            except store.Problem as e:
                state.pop("pending",None);return await reply("I couldn't place the order: "+str(e)+". Please preview the cart again.","blocked")
            state.pop("pending",None);state["last_order"]=order["order_id"]
            await emit("order",order)
            return await reply(f"Order {order['order_id']} placed! Follow its live progress here.","ordered",order=order)
        pending=state.pop("pending",None)
        if pending:store.revoke_confirmation(uid,pending)
        if s in NO:
            state.pop("options",None);state.pop("clarifying",None);state.pop("edit",None)
            return await reply("No order was placed. Your cart is still available.")
        if s in {"hi","hello","hey","namaste","good morning","good evening"}:
            return await reply(f"Hi! Ready for {current_meal()}? What dish or cuisine are you craving?","clarify")
        if any(x in s for x in ("track","where is my order","order status","cancel order","cancel my order")):
            match=re.search(r"TG-[0-9A-F]+",message,re.I)
            history=store.orders(uid)
            oid=match[0].upper() if match else state.get("last_order") or (history[0].order_id if history else None)
            if not oid:return await reply("Which order ID should I use?","clarify")
            try:
                order=await tools.call("cancel_order" if "cancel" in s else "track_order",order_id=oid)
                await emit("order",order);return await reply(f"Order {oid}: {order['status'].replace('_',' ').lower()}.",order=order)
            except store.Problem as e:return await reply(str(e),"blocked")
        cart=await tools.call("view_cart")
        if s in {"cart","view cart","checkout","preview","show cart","review cart"}:
            return await show(cart)
        if s in {"clear cart","empty cart","remove everything","remove all"}:
            for d in cart["items"]:
                cart=await tools.call("add_to_cart",dish_id=d["id"],operation="remove",quantity=0)
            return await reply("Your cart is empty. No order was placed.",cart=cart)

        # Preference memory: rank previously purchased dishes, optionally by named restaurant.
        if "usual" in s or "reorder" in s:
            history=[o for o in store.orders(uid) if o.status!="CANCELLED"]
            term=parse(message).get("restaurant")
            items=[x for o in history for x in o.items if not term or term.lower() in x.restaurant_name.lower()]
            if not items:return await reply("I don't have a matching past order. What dish would you like instead?","clarify")
            from collections import Counter
            counts=Counter(d.id for d in items)
            item=max(items,key=lambda d:counts[d.id])
            try:
                cart=await tools.call("add_to_cart",dish_id=item.id,quantity=item.quantity,reset_cart=True,constraints=_policy(parse(message),cart))
                return await show(cart,"Found a frequently ordered favorite and rechecked your current profile.")
            except store.Problem:return await reply("Your usual no longer fits your current preferences or budget. What would you like instead?","clarify")

        pick=re.fullmatch(r"(?:add|choose|select) (?:option )?(\d+)|add alternative",s)
        if pick and state.get("options"):
            options=state.pop("options");idx=int(pick[1])-1 if pick[1] else 0
            if idx<0 or idx>=len(options):
                state["options"]=options;return await reply("Which listed option number should I add?","clarify")
            try:
                a=options[idx]
                if a.get("_revision")!=cart["revision"]:return await reply("Your cart changed. Please ask for fresh options.","clarify")
                a={k:v for k,v in a.items() if k!="_revision"}
                cart=await tools.call("add_to_cart",**a)
                return await show(cart,"Added your selected catalogue option.")
            except store.Problem as e:return await reply(str(e),"blocked")
        state.pop("options",None)
        plan=parse(message)
        if s in {"another option","something else","anything else","show alternatives"} and cart["items"]:
            plan["meal"]=current_meal()
            plan["budget"]=cart["budget"]
            s="suggest options"
        if plan["quantity"]<1 or plan["quantity"]>50 or plan["budget"]==0 or plan["eta"]==0:
            return await reply("Please choose a quantity from 1 to 50 and a positive budget and delivery time.","clarify")
        edit=state.pop("edit",None)
        quantity_edit=any(x in s for x in ("make it","quantity","increase to","change to","set to")) or bool(re.fullmatch(r"\w+ make",s))
        if edit and edit.get("revision")==cart["revision"]:
            match=[d for d in cart["items"] if s in d["name"].lower() or (plan["query"] and plan["query"] in d["name"].lower())]
            if len(match)==1 and edit["kind"]=="quantity":
                quantity_edit=True;plan["quantity"]=edit["quantity"];plan["query"]=match[0]["name"].lower()
        if quantity_edit:
            if qty(message) is None and not edit:return await reply("What quantity would you like?","clarify")
            targets=[d for d in cart["items"] if not plan["query"] or plan["query"] in d["name"].lower()]
            if len(targets)!=1:
                if cart["items"]:state["edit"]={"kind":"quantity","quantity":plan["quantity"],"revision":cart["revision"]}
                return await reply("Which dish in your cart should I change?","clarify")
            try:
                cart=await tools.call("add_to_cart",dish_id=targets[0]["id"],quantity=plan["quantity"],operation="set",max_total=plan["budget"],constraints=_policy(plan,cart))
                return await show(cart)
            except store.Problem as e:return await reply(str(e),"blocked")
        if s.startswith("remove ") or s.endswith(" remove"):
            term=s[7:] if s.startswith("remove ") else s[:-7]
            targets=[x for x in cart["items"] if term in x["name"].lower()]
            if len(targets)!=1:return await reply("Which cart item should I remove?","clarify")
            cart=await tools.call("add_to_cart",dish_id=targets[0]["id"],quantity=0,operation="remove")
            return await show(cart) if cart["items"] else await reply("Cart is now empty.",cart=cart)
        swap="swap" in s or "replace" in s
        target=None
        if swap:
            if not cart["items"]:return await reply("Which dish should I swap? Your cart is empty.","clarify")
            parts=re.split(r"\s+(?:for|with|to)\s+",s,maxsplit=1)
            target_term=food_term(parts[0])
            targets=[d for d in cart["items"] if not target_term or target_term in d["name"].lower()]
            if len(targets)!=1:return await reply("Which exact cart item should I replace?","clarify")
            target=targets[0]
            replacement=parse(parts[1]) if len(parts)>1 else {}
            plan["query"]=replacement.get("query")
            plan["quantity"]=target["quantity"]
        prior=state.pop("clarifying",None)
        if prior:
            for k in ("budget","eta","diet","min_spice","max_spice","cuisine","query","restaurant","meal"):
                if plan[k] is None:plan[k]=prior.get(k)
            plan["allergens"]=sorted(set(plan["allergens"]+prior.get("allergens",[])))
        meal=bool(re.search(r"\b(lunch|dinner|breakfast|snack|meal|food|spicy|vegetarian|jain)\b",s)) or plan["meal"] or plan["min_spice"] or plan["max_spice"]
        if not (plan["query"] or plan["cuisine"] or plan["restaurant"] or meal or swap or plan["budget"] or prior):
            plan,tokens,llm=await llm_plan(message,plan)
        if not (plan["query"] or plan["cuisine"] or plan["restaurant"] or meal or swap or plan["budget"]):
            state["clarifying"]=plan
            return await reply("What cuisine or dish are you in the mood for?","clarify")
        append=s.startswith("add ") or s.startswith("also ") or "also add" in s
        keep=swap or append
        policy=_policy(plan,cart)
        budget=min(p.budget,plan["budget"] or p.budget,cart["budget"] if keep else p.budget)
        q=plan["quantity"]
        available=budget-(cart["total"]-(target["subtotal"] if target else 0) if keep else 0)
        if available<q:return await reply("There is not enough budget remaining for this quantity. Would you like a smaller quantity?","blocked")
        if q>=10 and plan["query"]:
            exact=choose(await tools.call("search_restaurants",query=plan["query"],allergens=policy["allergens"],limit=50),plan)
            ds=[d for d in exact if _fits(d,policy)]
            if not ds:
                # Quote a real related option, not an invented price for an absent dish.
                related=plan["query"].split()[0]
                ds=[d for d in choose(await tools.call("search_restaurants",query=related,allergens=policy["allergens"],limit=50),plan) if _fits(d,policy)]
            if ds and min(d["price"] for d in ds)*q>budget and ds[0]["price"]*q>2000:
                qualifier="A matching bulk order" if exact else "The exact dish is unavailable. A related catalogue option"
                return await reply(f"{qualifier}: {q} × {ds[0]['name']} would cost ₹{ds[0]['price']*q}, above ₹2,000 and your current budget. Would you like to raise your budget in Profile before a high-value preview? Nothing was added.","high_value",requires_budget_change=True)
        filters={"query":plan["restaurant"] or plan["query"],"cuisine":plan["cuisine"],"max_price":available//q,"max_delivery_minutes":policy["max_delivery_minutes"],"min_spice":plan["min_spice"],"max_spice":plan["max_spice"],"allergens":policy["allergens"],"veg_type":"nonveg" if plan["nonveg_only"] else "veg" if any(x in policy["diets"] for x in ("veg","jain")) else None,"jain_friendly":True if "jain" in policy["diets"] else None,"diet":"eggetarian" if "eggetarian" in policy["diets"] else None,"limit":50}
        filters={k:v for k,v in filters.items() if v is not None}
        def eligible(rs,exact=True):
            ds=choose(rs,plan)
            return [d for d in ds if _fits(d,policy) and (not target or d["id"]!=target["id"]) and (not exact or not plan["query"] or plan["query"] in d["name"].lower()) and (not exact or not plan["restaurant"] or plan["restaurant"].lower() in d["restaurant_name"].lower())]
        def args(d):
            a={"dish_id":d["id"],"quantity":q,"max_total":budget,"constraints":policy}
            if swap:a.update(operation="replace",replace_dish_id=target["id"])
            else:a["reset_cart"]=not keep
            return a
        results=await tools.call("search_restaurants",**filters)
        candidates=eligible(results)
        recommend=bool(re.search(r"\b(suggest|recommend|options|show me|what should i eat)\b",s)) and not re.search(r"\b(order|add|get|want)\b",s)
        alternative_reason=""
        if not candidates and (plan["query"] or plan["restaurant"] or plan["cuisine"]):
            relaxed={k:v for k,v in filters.items() if k not in ("query","cuisine")}
            if plan["restaurant"]:
                named=plan["restaurant"].lower()
                exists=any(named in r["name"].lower() and r["city"]==p.city for r in store.RESTAURANTS.values())
                if exists:
                    relaxed["query"]=plan["restaurant"]
                else:
                    # A similar named restaurant is only a suggestion; never silently substitute.
                    stem=next((w for w in re.findall(r"[a-z]+",named) if len(w)>=3 and w not in {"the","restaurant","hotel"}),None)
                    if not stem:return await reply("That restaurant is not in your city catalogue. Which restaurant or cuisine should I try?","clarify")
                    relaxed["query"]=stem
                    alternative_reason="I couldn't find "+plan["restaurant"]+" in your city. These are different, similarly named catalogue options. "
            candidates=eligible(await tools.call("search_restaurants",**relaxed),False)
            if not candidates and plan["restaurant"]:
                return await reply("I couldn't verify a safe match at that restaurant. Which other restaurant or cuisine would you prefer? Nothing was added.","clarify")
            if not alternative_reason:alternative_reason="I couldn't find an exact match. "
            recommend=True
        if not candidates:
            return await reply("I couldn't find a safe match within your constraints. Would you like to adjust the cuisine, delivery time or budget? I won't relax diet or allergen exclusions.","blocked")
        # Suggestions are selectable and never implicitly add or place an order.
        if recommend:
            suggestions=[];seen=set()
            for d in candidates:
                name=d["name"].split(" (")[0]
                if name in seen:continue
                seen.add(name);suggestions.append(d)
                if len(suggestions)==3:break
            state["options"]=[{**args(d),"_revision":cart["revision"]} for d in suggestions]
            lines="\n".join(f"{i+1}. {d['name']} · ₹{d['price']} · {d['eta_minutes']} min · {d['restaurant_name']}" for i,d in enumerate(suggestions))
            return await reply(alternative_reason+("For "+plan["meal"]+", " if plan["meal"] else "")+"here are catalogue-verified options within your constraints:\n"+lines+"\nSay 'add option 1' to review your cart.","alternative",suggestions=suggestions)
        d=candidates[0]
        menu=await tools.call("get_menu",restaurant_id=d["restaurant_id"])
        if not menu["is_open"] or not any(x["id"]==d["id"] for x in menu["dishes"]):
            return await reply("That item is no longer available. Would you like another suggestion?","blocked")
        try:
            cart=await tools.call("add_to_cart",**args(d))
            return await show(cart,f"Matched {d['name']} from {d['restaurant_name']} to your preferences.")
        except store.Problem as e:return await reply("I couldn't update the cart: "+str(e),"blocked")
