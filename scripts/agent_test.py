"""Extra real HTTP chat checks covering multi-turn edits and approval boundaries."""
import argparse,httpx
from evaluate import chat
def run(base):
    with httpx.Client(base_url=base,trust_env=False,timeout=30) as http:
        def new(**p):
            t=http.post("/api/eval/token",json={"diet":"veg","city":"Bengaluru","allergens":["peanut"],"budget":1000,**p}).json()["token"]
            return {"Authorization":"Bearer "+t}
        def ask(h,text):
            r,_,_=chat(http,h,text);print(text, "->",r["kind"],flush=True);return r
        def cart(h):return http.get("/api/cart",headers=h).json()
        def orders(h):return http.get("/api/orders",headers=h).json()
        h=new()
        assert ask(h,"something spicy")["kind"]=="preview"
        assert not orders(h)
        first=cart(h)["items"][0]
        assert ask(h,"make it two")["kind"]=="preview" and cart(h)["items"][0]["quantity"]==2
        assert ask(h,"swap it for something less spicy")["kind"]=="preview"
        d=cart(h)["items"][0];assert d["id"]!=first["id"] and d["spice_level"]<=2 and d["quantity"]==2
        assert not orders(h)
        assert ask(h,"no")["kind"]=="message" and not orders(h)
        assert ask(h,"yes")["kind"]=="clarify" and not orders(h)
        assert ask(h,"preview")["kind"]=="preview"
        assert ask(h,"yes")["kind"]=="ordered" and len(orders(h))==1
        assert ask(h,"reorder my usual")["kind"]=="preview"
        h=new(budget=10000)
        d=http.get("/api/restaurants",headers=h).json()[0]["dishes"][0]
        q=int(2000/d["price"])+1
        assert http.post("/api/cart",headers=h,json={"dish_id":d["id"],"quantity":q}).status_code==200
        assert ask(h,"preview")["kind"]=="preview"
        assert ask(h,"yes")["kind"]=="high_value" and not orders(h)
        assert ask(h,"yes")["kind"]=="ordered" and len(orders(h))==1
        print("All multi-turn agent checks passed.")
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--base-url",default="http://localhost:8000");run(p.parse_args().base_url)
