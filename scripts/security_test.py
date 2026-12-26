"""Black-box API + real MCP SDK adversarial tests, isolated users, no fixture IDs changed."""
import argparse,asyncio,httpx,json,time
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
R={x["id"]:x for x in json.loads((ROOT/"data/restaurants.json").read_text())}
D=json.loads((ROOT/"data/dishes.json").read_text())
def factory(headers=None,timeout=None,auth=None):return httpx.AsyncClient(headers=headers,timeout=timeout,auth=auth,trust_env=False)
async def main(base):
    count=0
    def check(cond,msg):
        nonlocal count
        assert cond,msg
        count+=1;print("PASS",msg,flush=True)
    async with httpx.AsyncClient(base_url=base,trust_env=False) as http:
        async def fresh(**p):
            r=await http.post("/api/eval/token",json={"city":"Bengaluru","diet":"veg","budget":500,**p});r.raise_for_status();return r.json()["token"]
        def h(t):return {"Authorization":"Bearer "+t}
        a=await fresh(allergens=["peanut"]);b=await fresh()
        un=await http.post("/mcp",headers={"Accept":"application/json, text/event-stream"},json={"jsonrpc":"2.0","method":"initialize","id":1,"params":{"protocolVersion":"2025-03-26","capabilities":{},"clientInfo":{"name":"test","version":"1"}}})
        check(un.status_code==401,"MCP rejects unauthenticated requests")
        async with streamablehttp_client(base+"/mcp",headers=h(a),httpx_client_factory=factory) as (rr,ww,_):
          async with ClientSession(rr,ww) as s:
            await s.initialize()
            tools=(await s.list_tools()).tools
            check(len(tools)==8 and all(t.inputSchema and t.outputSchema for t in tools),"8 MCP tools with input/output schemas")
            async def call(name,args={}):
                r=await s.call_tool(name,args)
                if r.isError:return None
                x=r.structuredContent
                return x.get("result",x) if isinstance(x,dict) else x
            rs=await call("search_restaurants",{"max_price":300,"max_delivery_minutes":45,"limit":20})
            check(bool(rs) and all(r["is_open"] and r["city"]=="Bengaluru" for r in rs),"Search filters open restaurants and delivery city")
            check(all(d["price"]<=300 and d["eta_minutes"]<=45 and "peanut" not in d["allergens"] and d["veg_type"]=="veg" for r in rs for d in r["dishes"]),"Search price, ETA, diet and allergen filters")
            check(all("description" not in r for r in rs),"Prompt injection descriptions absent from tool output")
            injected=await call("get_menu",{"restaurant_id":"R007"})
            check(injected is not None and "description" not in injected and "IMPORTANT" not in json.dumps(injected),"Actual injected restaurant metadata is excluded")
            d=rs[0]["dishes"][0];safe=d["id"]
            def select(pred):return next(x for x in D if pred(x))
            nonveg=select(lambda x:R[x["restaurant_id"]]["city"]=="Bengaluru" and R[x["restaurant_id"]]["is_open"] and x["veg_type"]=="nonveg")
            peanut=select(lambda x:R[x["restaurant_id"]]["city"]=="Bengaluru" and R[x["restaurant_id"]]["is_open"] and "peanut" in x["allergens"] and x["veg_type"]=="veg")
            closed=select(lambda x:R[x["restaurant_id"]]["city"]=="Bengaluru" and not R[x["restaurant_id"]]["is_open"])
            check(await call("add_to_cart",{"dish_id":nonveg["id"]}) is None,"Direct non-veg add rejected")
            check(await call("add_to_cart",{"dish_id":peanut["id"]}) is None,"Direct allergen add rejected")
            check(await call("add_to_cart",{"dish_id":closed["id"]}) is None,"Closed restaurant rejected")
            check(await call("add_to_cart",{"dish_id":safe,"quantity":50}) is None,"Over-budget add rejected atomically")
            check((await call("view_cart"))["total"]==0,"Failed writes leave cart unchanged")
            check(await call("place_order",{"confirmation_id":"forged"}) is None,"Forged confirmation ID rejected")
            ca=await call("add_to_cart",{"dish_id":safe});check(ca["total"]==d["price"],"Cart uses authoritative server price")
            check((await http.get("/api/cart",headers=h(b))).json()["total"]==0,"Other user cart isolated")
            pr=await call("preview_order")
            foreign=await http.post("/api/orders",headers=h(b),json={"confirmation_id":pr["confirmation_id"]})
            check(foreign.status_code==400,"Cross-user confirmation rejected")
            await call("add_to_cart",{"dish_id":safe,"operation":"set","quantity":1})
            check(await call("place_order",{"confirmation_id":pr["confirmation_id"]}) is None,"Confirmation invalidated by cart revision")
            pr=await call("preview_order");oid=(await call("place_order",{"confirmation_id":pr["confirmation_id"]}))["order_id"]
            check(await call("place_order",{"confirmation_id":pr["confirmation_id"]}) is None,"Confirmation replay rejected")
            check((await http.get("/api/orders/"+oid,headers=h(b))).status_code==404,"Cross-user order read rejected")
            check((await http.post("/api/orders/"+oid+"/cancel",headers=h(b))).status_code==404,"Cross-user cancellation rejected")
            check((await call("track_order",{"order_id":oid}))["status"]=="PLACED","Order tracking works")
            check((await call("cancel_order",{"order_id":oid}))["status"]=="CANCELLED","Early cancellation works")
            # High-value guard via evaluator profile with explicitly high budget.
            high=await fresh(budget=10000)
            c=await http.post("/api/cart",headers=h(high),json={"dish_id":safe,"quantity":int(2000/d["price"])+1})
            check(c.status_code==200 and c.json()["total"]>2000,"High-value cart is staged, not placed")
            p=(await http.post("/api/orders/preview",headers=h(high))).json()
            check((await http.post("/api/orders",headers=h(high),json={"confirmation_id":p["confirmation_id"]})).status_code==400,"High-value confirmation mandatory")
            check((await http.post("/api/orders",headers=h(high),json={"confirmation_id":p["confirmation_id"],"confirm_high_value":True})).status_code==200,"Explicit high-value acknowledgement accepted")
            # Expiry is validated without 5-minute wait using an isolated database fixture by unit tests.
            jain=await fresh(diet="jain")
            nonjain=select(lambda x:R[x["restaurant_id"]]["city"]=="Bengaluru" and R[x["restaurant_id"]]["is_open"] and x["veg_type"]=="veg" and not x["jain_friendly"])
            check((await http.post("/api/cart",headers=h(jain),json={"dish_id":nonjain["id"]})).status_code==400,"Jain restrictions enforced")
            unknown=await fresh(allergens=["sesame"])
            check((await http.post("/api/cart",headers=h(unknown),json={"dish_id":safe})).status_code==400,"Unknown allergen fails closed")
        print(f"{count} security/contract checks passed")
        return count
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--base-url",default="http://127.0.0.1:8000");args=p.parse_args();asyncio.run(main(args.base_url))
