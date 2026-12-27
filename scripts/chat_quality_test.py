"""Run live regression checks on a test/simulator account, not your real cart."""
import argparse
import httpx
from evaluate import chat

def run(base):
    with httpx.Client(base_url=base,trust_env=False,timeout=60) as c:
        def user(**kwargs):
            profile={"city":"Pune","diet":"veg","budget":500,**kwargs}
            r=c.post("/api/eval/token",json=profile);r.raise_for_status()
            return {"Authorization":"Bearer "+r.json()["token"]}
        def ask(h,s):
            r=chat(c,h,s)[0]
            print(s,"->",r["kind"],flush=True)
            return r
        def cart(h):
            r=c.get("/api/cart",headers=h);r.raise_for_status();return r.json()
        def orders(h):
            r=c.get("/api/orders",headers=h);r.raise_for_status();return r.json()
        h=user()
        for name in ("pizza","sushi","palak paneer","momos"):
            r=ask(h,"I want to order "+name)
            assert r["kind"]=="clarify" and "not available" in r["text"].lower() and name in r["text"].lower(),r
            assert not r.get("suggestions") and not cart(h)["items"] and not orders(h)
        assert ask(h,"vegetarian food without paneer")["kind"]=="clarify"
        assert not cart(h)["items"] and not orders(h)
        r=ask(h,"Paneer Biryani")
        assert r["kind"]=="alternative" and "not listed" in r["text"].lower(),r
        assert all("paneer" in d["name"].lower() or "biryani" in d["name"].lower() for d in r["suggestions"]),r
        assert not cart(h)["items"] and not orders(h)
        h=user(diet="nonveg",allergens=["peanut"])
        r=ask(h,"find me vegetarian food under Rs 300")
        assert r["kind"]=="alternative" and len(r["suggestions"])==8 and r["has_more"],r
        first=r["suggestions"]
        r=ask(h,"more options")
        assert r["kind"]=="alternative" and len(r["suggestions"])==8,r
        second=r["suggestions"]
        assert not ({d["id"] for d in first}&{d["id"] for d in second})
        assert len({d["name"].split(" (")[0] for d in first+second})>=12
        assert all(d["veg_type"]=="veg" and "peanut" not in d["allergens"] and d["price"]<=300 for d in first+second)
        assert not cart(h)["items"] and not orders(h)
        r=ask(h,"add option 8")
        assert r["kind"]=="preview" and cart(h)["items"][0]["id"]==second[7]["id"] and not orders(h),r
        r=ask(h,"more options")
        assert r["kind"]=="alternative"
        assert ask(h,"yes")["kind"]=="clarify" and not orders(h)
        h=user()
        assert ask(h,"इडली संबर")["kind"]=="preview"
        snapshot=cart(h)
        assert ask(h,"पिज्जा")["kind"]=="clarify"
        assert cart(h)==snapshot and not orders(h)
        assert ask(h,"हाँ")["kind"]=="clarify" and not orders(h)
        h=user()
        r=ask(h,"show dosa options")
        assert r["kind"]=="alternative" and all("dosa" in d["name"].lower() for d in r["suggestions"]),r
        assert not cart(h)["items"] and not orders(h)
        print("All chat quality checks passed.")
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--base-url",default="http://127.0.0.1:8000")
    run(p.parse_args().base_url)
