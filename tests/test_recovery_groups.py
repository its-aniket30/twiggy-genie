"""Isolated security and business tests for real recovery and shared carts."""
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
from app import store,groups
from app.main import app,rate
from app.models import Profile,GroupItemRequest,AddRequest,CartPolicy,PlaceRequest,SearchFilters

class RecoveryAndGroups(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.env=patch.dict(os.environ,{"DATABASE_PATH":str(Path(self.tmp.name)/"test.db")})
        self.env.start();store.init();rate.clear()
        self.client=TestClient(app)
        self.p=Profile(city="Bengaluru",diet="veg",budget=3000,allergens=["peanut"])
        self.host=store.authenticate(store.create_user(self.p))
        self.friend=store.authenticate(store.create_user(self.p))
        self.outsider=store.authenticate(store.create_user(self.p))
        self.d=store.search(self.host,SearchFilters(max_price=200))[0].dishes[0]
    def tearDown(self):
        self.client.close();self.env.stop();self.tmp.cleanup()
    def signup(self,email):
        r=self.client.post("/api/auth/signup",json={"email":email,"password":"Original123!","profile":self.p.model_dump()})
        self.assertEqual(r.status_code,200);return r.json()
    def test_recovery_code_hash_one_use_and_revocation(self):
        a=self.signup("one@example.com")
        self.assertEqual(len(a["recovery_codes"]),8)
        uid=store.authenticate(a["token"]);code=a["recovery_codes"][0]
        store.add(uid,AddRequest(dish_id=self.d.id));preview=store.preview(uid)
        with store.db() as c:
            hashes=[x[0] for x in c.execute("SELECT hash FROM recovery_codes WHERE user_id=?",(uid,))]
        self.assertIn(store.hash_token(code.replace("-","")),hashes)
        self.assertNotIn(code,hashes)
        payload={"email":"wrong@example.com","recovery_code":code,"new_password":"Changed123!"}
        self.assertEqual(self.client.post("/api/auth/recover",json=payload).status_code,400)
        payload["email"]="one@example.com"
        self.assertEqual(self.client.post("/api/auth/recover",json=payload).status_code,200)
        self.assertIsNone(store.authenticate(a["token"]))
        self.assertEqual(store.recovery_status(uid)["remaining"],7)
        with self.assertRaises(store.Problem):store.place(uid,PlaceRequest(confirmation_id=preview.confirmation_id))
        self.assertEqual(self.client.post("/api/auth/recover",json=payload).status_code,400)
        self.assertEqual(self.client.post("/api/auth/login",json={"email":"one@example.com","password":"Original123!"}).status_code,401)
        self.assertEqual(self.client.post("/api/auth/login",json={"email":"one@example.com","password":"Changed123!"}).status_code,200)
    def test_change_password_and_regeneration(self):
        a=self.signup("two@example.com");h={"Authorization":"Bearer "+a["token"]}
        r=self.client.post("/api/auth/recovery-codes",headers=h,json={"current_password":"Wrong123!"});self.assertEqual(r.status_code,401)
        r=self.client.post("/api/auth/recovery-codes",headers=h,json={"current_password":"Original123!"})
        self.assertEqual(r.status_code,200);self.assertNotEqual(a["recovery_codes"],r.json()["recovery_codes"])
        with self.assertRaises(store.Problem):store.recover_password("two@example.com",a["recovery_codes"][0],"Changed123!")
        r=self.client.post("/api/auth/change-password",headers=h,json={"current_password":"Original123!","new_password":"NewPassword123!"});self.assertEqual(r.status_code,200)
        self.assertIsNone(store.authenticate(a["token"]))
        self.assertEqual(self.client.get("/api/profile",headers=h).status_code,401)
    def test_recovery_rate_limit(self):
        payload={"email":"none@example.com","recovery_code":"f"*32,"new_password":"NewPassword123!"}
        for _ in range(5):self.assertEqual(self.client.post("/api/auth/recover",json=payload).status_code,400)
        self.assertEqual(self.client.post("/api/auth/recover",json=payload).status_code,429)
    def test_group_host_only_atomic_and_private(self):
        data=groups.create(self.host,"Team lunch");gid=data["group"]["id"]
        with self.assertRaises(store.Problem):groups.view(self.outsider,gid)
        self.assertEqual(groups.join(self.friend,data["invite"]).participants,2)
        groups.set_item(self.friend,gid,GroupItemRequest(dish_id=self.d.id,quantity=2))
        groups.set_item(self.host,gid,GroupItemRequest(dish_id=self.d.id,quantity=1))
        self.assertEqual(groups.view(self.host,gid).total,self.d.price*3)
        self.assertEqual(store.view_cart(self.host).total,0)
        with self.assertRaises(store.Problem):groups.finish(self.friend,gid,True)
        groups.finish(self.host,gid,True)
        self.assertEqual(store.view_cart(self.host).total,self.d.price*3)
        self.assertEqual(store.view_cart(self.friend).total,0)
        self.assertEqual(store.orders(self.host),[])
        with self.assertRaises(store.Problem):groups.finish(self.host,gid,True)
        with self.assertRaises(store.Problem):groups.join(self.outsider,data["invite"])
        order=store.place(self.host,PlaceRequest(confirmation_id=store.preview(self.host).confirmation_id))
        with self.assertRaises(store.Problem):store.track(self.friend,order.order_id)
    def test_group_rechecks_changed_member_profile(self):
        data=groups.create(self.host,"Lunch");gid=data["group"]["id"];groups.join(self.friend,data["invite"])
        groups.set_item(self.friend,gid,GroupItemRequest(dish_id=self.d.id,quantity=1))
        store.update_profile(self.friend,self.p.model_copy(update={"city":"Pune"}))
        with self.assertRaises(store.Problem):groups.finish(self.host,gid,True)
        self.assertEqual(store.view_cart(self.host).total,0)
        self.assertEqual(groups.view(self.host,gid).status,"OPEN")
    def test_group_expiry_and_dual_safety(self):
        data=groups.create(self.host,"Lunch");gid=data["group"]["id"];groups.join(self.friend,data["invite"])
        unsafe=next(d for d in store.DISHES.values() if store.RESTAURANTS[d["restaurant_id"]]["city"]=="Bengaluru" and "peanut" in store.dish_allergens(d))
        with self.assertRaises(store.Problem):groups.set_item(self.friend,gid,GroupItemRequest(dish_id=unsafe["id"],quantity=1))
        with store.db(True) as c:c.execute("UPDATE groups SET expires=? WHERE id=?",(time.time()-1,gid))
        self.assertEqual(groups.view(self.host,gid).status,"EXPIRED")
        with self.assertRaises(store.Problem):groups.set_item(self.friend,gid,GroupItemRequest(dish_id=self.d.id))
    def test_cart_request_constraints_persist_for_direct_mcp_or_rest_edits(self):
        # Pick a safe profile dish with a labelled allergen that isn't in the profile.
        unsafe=next(d for r in store.search(self.host,SearchFilters()) for d in r.dishes if "dairy" in d.allergens)
        safe=next(d for r in store.search(self.host,SearchFilters(allergens=["dairy"])) for d in r.dishes)
        store.add(self.host,AddRequest(dish_id=safe.id,constraints=CartPolicy(allergens=["dairy"])))
        with self.assertRaises(store.Problem):store.add(self.host,AddRequest(dish_id=unsafe.id))
        self.assertEqual(store.view_cart(self.host).constraints.allergens,["dairy"])
        self.assertEqual(len(store.view_cart(self.host).items),1)
        store.add(self.host,AddRequest(dish_id=safe.id,operation="remove",quantity=0))
        self.assertEqual(store.view_cart(self.host).constraints.allergens,[])
if __name__=="__main__":unittest.main()
