"""Live authenticated group API, Hinglish, time-aware suggestions and SSE tests."""
import argparse,concurrent.futures,json,time
import httpx
from evaluate import chat
def run(base):
    n=0
    def ck(ok,msg):
        nonlocal n
        assert ok,msg
        n+=1;print("PASS",msg,flush=True)
    with httpx.Client(base_url=base,trust_env=False,timeout=70) as c:
        def user(**p):
            r=c.post("/api/eval/token",json={"city":"Bengaluru","diet":"veg","budget":1000,"allergens":["peanut"],**p});r.raise_for_status()
            return {"Authorization":"Bearer "+r.json()["token"]}
        host,friend,outsider=user(),user(),user()
        r=c.post("/api/groups",headers=host,json={"title":"Office lunch"});r.raise_for_status();g=r.json()
        gid=g["group"]["id"];path="/api/groups/"+gid
        ck(c.get(path,headers=outsider).status_code==404,"Group is private without invitation")
        ck(c.post("/api/groups/join",headers=friend,json={"invite":g["invite"]}).json()["participants"]==2,"Friend joins with invitation")
        d=c.get(path+"/catalogue",headers=friend).json()[0]
        ck(c.post(path+"/items",headers=friend,json={"dish_id":d["id"],"quantity":1}).status_code==200,"Friend contributes safe item")
        ck(c.post(path+"/import",headers=friend).status_code==403,"Friend cannot import/checkout host order")
        ck(c.post(path+"/import",headers=host).status_code==200,"Host imports contributions")
        ck(c.get("/api/orders",headers=host).json()==[],"Import does not place")
        ck(chat(c,host,"preview")[0]["kind"]=="preview","Imported cart uses Genie MCP preview")
        r=chat(c,host,"yes")[0];ck(r["kind"]=="ordered","Host confirms imported cart")
        oid=r["order"]["order_id"]
        with c.stream("GET","/api/orders/"+oid+"/events",headers=host) as stream:
            stream.raise_for_status();statuses=[]
            for line in stream.iter_lines():
                if line.startswith("data: "):statuses.append(json.loads(line[6:])["status"])
        ck(statuses[-1]=="DELIVERED" and len(statuses)>=2,"Live SSE lifecycle to delivered: "+str(statuses))
        h=user()
        r=chat(c,h,"300 rupaye ke andar kuch teekha khana chahiye, bina moongfali, 30 minute mein")[0]
        ck(r["kind"]=="preview","Hinglish recognized")
        cart=c.get("/api/cart",headers=h).json()
        ck(cart["total"]<=300 and cart["eta_minutes"]<=30 and all(d["spice_level"]>=3 and "peanut" not in d["allergens"] for d in cart["items"]),"Hinglish constraints enforced")
        ck(chat(c,h,"make it two")[0]["kind"] in ("preview","blocked"),"Multi-turn quantity with original budget")
        r=chat(c,user(),"what should I eat right now?")[0]
        ck(r["kind"]=="alternative" and bool(r["suggestions"]),"Time-of-day catalogue recommendations")
        h=user(diet="nonveg",allergens=[])
        r=chat(c,h,"a vegetarian meal without dairy under 500")[0]
        ck(r["kind"]=="preview","User-requested diet and allergy in nonveg profile")
        ca=c.get("/api/cart",headers=h).json()
        ck(ca["constraints"]["allergens"]==["dairy"] and ca["constraints"]["diets"]==["veg"],"Additional restrictions persisted in backend")
        ck(chat(c,h,"add chicken")[0]["kind"] in ("alternative","blocked","clarify"),"Follow-up cannot silently abandon diet")
        ck(not c.get("/api/orders",headers=h).json(),"No unconfirmed order")
    print(f"{n} bonus/integration checks passed")
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--base-url",default="http://localhost:8000");run(p.parse_args().base_url)
