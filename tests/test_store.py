import os,tempfile,time,unittest
from unittest.mock import patch
from app import store
from app.models import Profile,AddRequest,PlaceRequest,SearchFilters
class CommerceTest(unittest.TestCase):
    def setUp(self):
        self.dir=tempfile.TemporaryDirectory()
        self.env=patch.dict(os.environ,{"DATABASE_PATH":self.dir.name+"/db.sqlite"})
        self.env.start();store.init()
        self.uid=store.authenticate(store.create_user(Profile(city="Bengaluru",diet="veg",allergens=["peanut"],budget=1000)))
        self.d=store.search(self.uid,SearchFilters(max_price=200))[0].dishes[0]
    def tearDown(self):self.env.stop();self.dir.cleanup()
    def test_expired(self):
        store.add(self.uid,AddRequest(dish_id=self.d.id));pr=store.preview(self.uid)
        with store.db(True) as c:c.execute("UPDATE confirmations SET expires=? WHERE id=?",(time.time()-1,pr.confirmation_id))
        with self.assertRaises(store.Problem):store.place(self.uid,PlaceRequest(confirmation_id=pr.confirmation_id))
    def test_profile_update_invalidation(self):
        store.add(self.uid,AddRequest(dish_id=self.d.id));pr=store.preview(self.uid);store.update_profile(self.uid,Profile(city="Pune"))
        with self.assertRaises(store.Problem):store.place(self.uid,PlaceRequest(confirmation_id=pr.confirmation_id))
        self.assertEqual(store.view_cart(self.uid).total,0)
    def test_lifecycle_and_late_cancel(self):
        store.add(self.uid,AddRequest(dish_id=self.d.id));order=store.place(self.uid,PlaceRequest(confirmation_id=store.preview(self.uid).confirmation_id))
        for sec,status in [(9,"ACCEPTED"),(13,"PREPARING"),(23,"OUT_FOR_DELIVERY"),(41,"DELIVERED")]:
            with patch("app.store.time.time",return_value=order.created_at+sec):self.assertEqual(store.track(self.uid,order.order_id).status,status)
        with patch("app.store.time.time",return_value=order.created_at+13):
            with self.assertRaises(store.Problem):store.cancel(self.uid,order.order_id)
    def test_profile_auth(self):
        t=store.create_user(Profile(),"test@example.com","longpassword")
        self.assertTrue(store.authenticate(t));self.assertTrue(store.authenticate(store.login("test@example.com","longpassword")))
        with self.assertRaises(store.Problem):store.login("test@example.com","wrongpass")
    def test_quantity_and_replace(self):
        d=self.d;store.add(self.uid,AddRequest(dish_id=d.id));cart=store.add(self.uid,AddRequest(dish_id=d.id,quantity=2,operation="set"))
        self.assertEqual(cart.total,d.price*2)
        other=next(x for r in store.search(self.uid,SearchFilters(max_price=200)) for x in r.dishes if x.id!=d.id)
        cart=store.add(self.uid,AddRequest(dish_id=other.id,operation="replace",replace_dish_id=d.id,quantity=2))
        self.assertEqual([x.id for x in cart.items],[other.id])
if __name__=="__main__":unittest.main()
