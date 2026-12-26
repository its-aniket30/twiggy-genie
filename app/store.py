import os,sqlite3,secrets,hashlib,hmac,time,json,math
from pathlib import Path
from contextlib import contextmanager, closing
from dotenv import load_dotenv
from .models import *
try:
    from psycopg import IntegrityError as PostgreSQLIntegrityError
except ImportError:
    class PostgreSQLIntegrityError(Exception):
        pass
ROOT=Path(__file__).resolve().parents[1]
load_dotenv(ROOT/".env")
RESTAURANTS={x["id"]:x for x in json.loads((ROOT/"data/restaurants.json").read_text(encoding="utf-8"))}
DISHES={x["id"]:x for x in json.loads((ROOT/"data/dishes.json").read_text(encoding="utf-8"))}
BY_RESTAURANT={r:[] for r in RESTAURANTS}
for d in DISHES.values(): BY_RESTAURANT[d["restaurant_id"]].append(d)
class Problem(Exception):
    def __init__(self, message,code="INVALID_REQUEST",status=400):
        super().__init__(message); self.code=code; self.status=status
def database_backend():
    backend = os.getenv("DB_BACKEND", "sqlite").strip().lower()
    if backend not in ("sqlite", "postgresql"):
        raise ValueError("DB_BACKEND must be sqlite or postgresql")
    return backend

def db_path():
    return os.environ.get("DATABASE_PATH",str(ROOT/"var/twiggy.db"))
@contextmanager
def db(write=False):
    if database_backend() == "postgresql":
        from .postgres_adapter import postgres_db
        with postgres_db(write) as con:
            yield con
        return
    p=db_path(); Path(p).parent.mkdir(parents=True,exist_ok=True)
    con=sqlite3.connect(p,timeout=15,isolation_level=None); con.row_factory=sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")
    try:
        con.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        yield con
        con.commit()
    except BaseException:
        con.rollback(); raise
    finally: con.close()
def init_postgres():
    required = set("restaurants dishes eval_intents users tokens password_resets recovery_codes cart confirmations orders chats account_rate groups group_members group_items".split())

    with db() as c:
        present = {row["table_name"] for row in c.execute("SELECT table_name FROM information_schema.tables WHERE table_schema='public'")}
        missing = required - present

        if missing:
            raise RuntimeError("Missing PostgreSQL tables: " + ", ".join(sorted(missing)))

        restaurants = c.execute("SELECT id,name,city,cuisine,lat,lng,rating,open_hours,is_open,price_band FROM public.restaurants ORDER BY id").fetchall()
        dishes = c.execute("SELECT id,restaurant_id,name,veg_type,jain_friendly,spice_level,allergens,price,prep_minutes,rating FROM public.dishes ORDER BY id").fetchall()

    rs = {row["id"]: dict(row) for row in restaurants}
    ds = {row["id"]: dict(row) for row in dishes}

    if set(rs) != {f"R{i:03d}" for i in range(1,121)} or set(ds) != {f"D{i:04d}" for i in range(1,3001)}:
        raise RuntimeError("PostgreSQL catalogue IDs are incomplete. Verify the evaluator import.")

    by = {rid: [] for rid in rs}

    for dish in ds.values():
        if dish["restaurant_id"] not in by:
            raise RuntimeError("Dish references an unknown restaurant")
        by[dish["restaurant_id"]].append(dish)

    if any(len(items) != 25 for items in by.values()):
        raise RuntimeError("Expected 25 dishes per restaurant")

    RESTAURANTS.clear()
    RESTAURANTS.update(rs)
    DISHES.clear()
    DISHES.update(ds)
    BY_RESTAURANT.clear()
    BY_RESTAURANT.update(by)

    print("PostgreSQL catalogue loaded successfully.")
    print("Restaurants:", len(RESTAURANTS))
    print("Dishes:", len(DISHES))

def init():
    if database_backend() == "postgresql":
        init_postgres()
        return
    p=db_path(); Path(p).parent.mkdir(parents=True,exist_ok=True)
    with closing(sqlite3.connect(p)) as c, c:
        c.execute("PRAGMA journal_mode=WAL")
        c.executescript("""
        CREATE TABLE IF NOT EXISTS users(id TEXT PRIMARY KEY,email TEXT UNIQUE,password TEXT,profile TEXT NOT NULL,revision INTEGER NOT NULL DEFAULT 0,cart_limit INTEGER);
        CREATE TABLE IF NOT EXISTS tokens(hash TEXT PRIMARY KEY,user_id TEXT NOT NULL REFERENCES users(id),expires REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS password_resets(hash TEXT PRIMARY KEY,user_id TEXT NOT NULL UNIQUE REFERENCES users(id),expires REAL NOT NULL,created REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS cart(user_id TEXT NOT NULL REFERENCES users(id),dish_id TEXT NOT NULL,quantity INTEGER NOT NULL CHECK(quantity>0 AND quantity<=50),PRIMARY KEY(user_id,dish_id));
        CREATE TABLE IF NOT EXISTS confirmations(id TEXT PRIMARY KEY,user_id TEXT NOT NULL REFERENCES users(id),revision INT NOT NULL,snapshot TEXT NOT NULL,expires REAL NOT NULL,used INT NOT NULL DEFAULT 0);
        CREATE TABLE IF NOT EXISTS orders(id TEXT PRIMARY KEY,user_id TEXT NOT NULL REFERENCES users(id),snapshot TEXT NOT NULL,created REAL NOT NULL,cancelled INT NOT NULL DEFAULT 0);
        CREATE TABLE IF NOT EXISTS chats(user_id TEXT PRIMARY KEY REFERENCES users(id),state TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS account_rate(scope TEXT,key TEXT,start REAL,count INTEGER,PRIMARY KEY(scope,key));
        CREATE TABLE IF NOT EXISTS recovery_codes(hash TEXT PRIMARY KEY,user_id TEXT NOT NULL REFERENCES users(id),created REAL NOT NULL);
        CREATE INDEX IF NOT EXISTS recovery_user ON recovery_codes(user_id);
        CREATE TABLE IF NOT EXISTS groups(id TEXT PRIMARY KEY,owner_id TEXT NOT NULL REFERENCES users(id),title TEXT NOT NULL,invite_hash TEXT NOT NULL UNIQUE,expires REAL NOT NULL,status TEXT NOT NULL DEFAULT 'OPEN');
        CREATE TABLE IF NOT EXISTS group_members(group_id TEXT REFERENCES groups(id),user_id TEXT REFERENCES users(id),joined REAL NOT NULL,PRIMARY KEY(group_id,user_id));
        CREATE TABLE IF NOT EXISTS group_items(group_id TEXT,user_id TEXT,dish_id TEXT,quantity INTEGER NOT NULL CHECK(quantity>0 AND quantity<=50),PRIMARY KEY(group_id,user_id,dish_id),FOREIGN KEY(group_id,user_id) REFERENCES group_members(group_id,user_id));
        CREATE INDEX IF NOT EXISTS groups_owner ON groups(owner_id);
        CREATE INDEX IF NOT EXISTS orders_user ON orders(user_id,created);
        """)
        if "cart_policy" not in {r[1] for r in c.execute("PRAGMA table_info(users)")}:
            c.execute("ALTER TABLE users ADD COLUMN cart_policy TEXT NOT NULL DEFAULT '{}'")
def account_rate_limit(scope,email,limit,window):
    now=time.time();key=hash_token(email.strip().lower())
    with db(True) as c:
        c.execute("DELETE FROM account_rate WHERE start<?",(now-3600,))
        r=c.execute("SELECT start,count FROM account_rate WHERE scope=? AND key=?",(scope,key)).fetchone()
        if r and now-r["start"]<window:
            if r["count"]>=limit:raise Problem("Too many attempts. Wait before retrying.","RATE_LIMIT",429)
            c.execute("UPDATE account_rate SET count=count+1 WHERE scope=? AND key=?",(scope,key))
        else:c.execute("INSERT INTO account_rate VALUES(?,?,?,1) ON CONFLICT(scope,key) DO UPDATE SET start=excluded.start,count=1",(scope,key,now))

def hash_token(t): return hashlib.sha256(t.encode()).hexdigest()
def password_hash(p,salt=None):
    salt=salt or secrets.token_hex(16)
    return salt+":"+hashlib.scrypt(p.encode(),salt=bytes.fromhex(salt),n=16384,r=8,p=1).hex()
def token(c,uid):
    c.execute("DELETE FROM tokens WHERE expires<=?",(time.time(),))
    t=secrets.token_urlsafe(40); c.execute("INSERT INTO tokens VALUES(?,?,?)",(hash_token(t),uid,time.time()+7*86400)); return t
def create_user(profile,email=None,password=None,*,include_recovery=False):
    uid=secrets.token_hex(16)
    try:
        with db(True) as c:
            c.execute("INSERT INTO users(id,email,password,profile) VALUES(?,?,?,?)",(uid,email.strip().lower() if email else None,password_hash(password) if password else None,profile.model_dump_json()))
            session=token(c,uid)
            if include_recovery and email and password:
                return {"token":session,"recovery_codes":_new_recovery_codes(c,uid)}
            return session
    except (sqlite3.IntegrityError, PostgreSQLIntegrityError): raise Problem("Account already exists","ACCOUNT_EXISTS",409)
def login(email,password):
    with db(True) as c:
        u=c.execute("SELECT * FROM users WHERE email=?",(email.strip().lower(),)).fetchone()
        check=u["password"] if u and u["password"] else password_hash("invalid")
        if not hmac.compare_digest(check,password_hash(password,check.split(":")[0])) or not u or not u["password"]: raise Problem("Invalid email or password","UNAUTHORIZED",401)
        return token(c,u["id"])
def issue_password_reset(email):
    """Issue at most one reset link per minute; store only its SHA-256 hash."""
    now=time.time()
    with db(True) as c:
        u=c.execute("SELECT id FROM users WHERE email=? AND password IS NOT NULL",(email.strip().lower(),)).fetchone()
        if not u:return None
        current=c.execute("SELECT created FROM password_resets WHERE user_id=?",(u["id"],)).fetchone()
        if current and now-current["created"]<60:return None
        raw=secrets.token_urlsafe(40)
        c.execute("DELETE FROM password_resets WHERE user_id=?",(u["id"],))
        c.execute("INSERT INTO password_resets VALUES(?,?,?,?)",(hash_token(raw),u["id"],now+900,now))
        return raw

def _invalidate_sessions(c,uid):
    c.execute("DELETE FROM password_resets WHERE user_id=?",(uid,))
    c.execute("DELETE FROM tokens WHERE user_id=?",(uid,))
    c.execute("UPDATE confirmations SET used=1 WHERE user_id=?",(uid,))
    c.execute("DELETE FROM chats WHERE user_id=?",(uid,))

def reset_password(raw,password):
    """Validate and consume an optional email link atomically."""
    with db(True) as c:
        row=c.execute("SELECT user_id FROM password_resets WHERE hash=? AND expires>?",(hash_token(raw),time.time())).fetchone()
        if not row:raise Problem("This reset link is invalid or expired. Request a new link.","INVALID_RESET_TOKEN",400)
        uid=row["user_id"]
        c.execute("UPDATE users SET password=? WHERE id=?",(password_hash(password),uid))
        c.execute("DELETE FROM recovery_codes WHERE user_id=?",(uid,))
        _invalidate_sessions(c,uid)

def _new_recovery_codes(c,uid):
    c.execute("DELETE FROM recovery_codes WHERE user_id=?",(uid,))
    # 128 random bits each. Format for readable offline storage.
    raw=["-".join(h[i:i+4] for i in range(0,32,4)) for h in [secrets.token_hex(16) for _ in range(8)]]
    c.executemany("INSERT INTO recovery_codes VALUES(?,?,?)",[(hash_token(x.replace("-","")),uid,time.time()) for x in raw])
    return raw

def _verify_password(c,uid,password):
    u,_=user(c,uid)
    saved=u["password"]
    if not saved or not hmac.compare_digest(saved,password_hash(password,saved.split(":")[0])):
        raise Problem("Current password is incorrect, or this is a demo account.","UNAUTHORIZED",401)

def recovery_status(uid):
    with db() as c:
        u,_=user(c,uid)
        return {"registered":bool(u["password"]),"remaining":c.execute("SELECT count(*) AS remaining FROM recovery_codes WHERE user_id=?",(uid,)).fetchone()["remaining"]}

def regenerate_recovery(uid,password):
    with db(True) as c:
        _verify_password(c,uid,password)
        return _new_recovery_codes(c,uid)

def change_password(uid,current,new):
    with db(True) as c:
        _verify_password(c,uid,current)
        c.execute("UPDATE users SET password=? WHERE id=?",(password_hash(new),uid))
        _invalidate_sessions(c,uid)

def recover_password(email,raw,password):
    # One transaction: ownership, use-once consumption, password, revocation.
    normalized=raw.strip().lower().replace("-","").replace(" ","")
    with db(True) as c:
        row=c.execute("SELECT rc.user_id FROM recovery_codes rc JOIN users u ON u.id=rc.user_id WHERE rc.hash=? AND u.email=?",(hash_token(normalized),email.strip().lower())).fetchone()
        if not row:raise Problem("Invalid email or recovery code.","INVALID_RECOVERY",400)
        uid=row["user_id"]
        c.execute("DELETE FROM recovery_codes WHERE hash=?",(hash_token(normalized),))
        c.execute("UPDATE users SET password=? WHERE id=?",(password_hash(password),uid))
        _invalidate_sessions(c,uid)

def authenticate(t):
    if not t or len(t)>200: return None
    with db() as c:
        row=c.execute("SELECT user_id FROM tokens WHERE hash=? AND expires>?",(hash_token(t),time.time())).fetchone()
        return row["user_id"] if row else None
def user(c,uid):
    r=c.execute("SELECT * FROM users WHERE id=?",(uid,)).fetchone()
    if not r: raise Problem("User not found","UNAUTHORIZED",401)
    return r,Profile.model_validate_json(r["profile"])
def profile(uid):
    with db() as c:return user(c,uid)[1]
def update_profile(uid,p):
    with db(True) as c:
        c.execute("UPDATE users SET profile=?,revision=revision+1,cart_limit=NULL,cart_policy='{}' WHERE id=?",(p.model_dump_json(),uid))
        c.execute("DELETE FROM cart WHERE user_id=?",(uid,))
        c.execute("DELETE FROM chats WHERE user_id=?",(uid,))
    return p
def dish_allergens(d):
    # Dataset metadata PLUS conservative food-name signals for inconsistent records.
    a=set(map(normalize_allergen,d["allergens"])); n=d["name"].lower()
    for allergen,words in {"peanut":["peanut","groundnut","kung pao"],"shellfish":["prawn","shrimp","crab"],"egg":["egg"],"dairy":["paneer","butter","rasmalai","custard","makhani"],"soy":["soy"],"tree_nut":["cashew","almond","pistachio","walnut"]}.items():
        if any(w in n for w in words):a.add(allergen)
    return a
def safety(d,p,extra=()):
    a=dish_allergens(d)
    unknown=set(p.allergens+list(extra))-{"peanut","tree_nut","dairy","gluten","soy","egg","shellfish"}
    if unknown:return "Catalogue cannot verify allergen: "+", ".join(sorted(unknown))
    if a&set(p.allergens+list(extra)):return "Contains restricted allergen: "+", ".join(sorted(a&set(p.allergens+list(extra))))
    if p.diet=="veg" and (d["veg_type"]!="veg" or "egg" in a):return "Vegetarian diet restriction"
    if p.diet=="jain" and (d["veg_type"]!="veg" or not d["jain_friendly"] or "egg" in a):return "Jain diet restriction"
    if p.diet=="eggetarian" and d["veg_type"]=="nonveg":return "Eggetarian diet restriction"
    return None
def distance(r,p):
    lat,lng=(p.lat,p.lng) if p.lat is not None else CITY_CENTERS[p.city]
    a,b=map(math.radians,(lat,r["lat"])); dl=math.radians(r["lng"]-lng)
    h=math.sin((b-a)/2)**2+math.cos(a)*math.cos(b)*math.sin(dl/2)**2
    return 6371*2*math.asin(math.sqrt(min(1,h)))
def enriched(d,p):
    r=RESTAURANTS[d["restaurant_id"]]
    return Dish(**{**d,"allergens":sorted(dish_allergens(d))},eta_minutes=d["prep_minutes"]+math.ceil(distance(r,p)*1.2/25*60),restaurant_name=r["name"],cuisine=r["cuisine"])
def validate_dish(d,p):
    r=RESTAURANTS[d["restaurant_id"]]
    if r["city"]!=p.city:raise Problem("Restaurant is outside your delivery city","CITY_MISMATCH")
    if not r["is_open"]:raise Problem("Restaurant is closed","RESTAURANT_CLOSED")
    reason=safety(d,p)
    if reason:raise Problem(reason,"DIET_OR_ALLERGEN")
def search(uid,f):
    p=profile(uid)
    if f.city and f.city.lower()!=p.city.lower():return []
    extra=[normalize_allergen(x) for x in f.allergens]
    result=[]
    for r in RESTAURANTS.values():
        if not r["is_open"] or r["city"]!=p.city or r["rating"]<f.min_rating:continue
        if f.cuisine and f.cuisine.lower() not in r["cuisine"].lower():continue
        items=[]
        for d in BY_RESTAURANT[r["id"]]:
            if safety(d,p,extra):continue
            if f.diet and safety(d,p.model_copy(update={"diet":f.diet}),extra):continue
            if f.query and f.query.lower() not in (d["name"]+" "+r["name"]+" "+r["cuisine"]).lower():continue
            if f.veg_type and d["veg_type"]!=f.veg_type:continue
            if f.jain_friendly and not d["jain_friendly"]:continue
            if f.max_price is not None and d["price"]>f.max_price:continue
            if f.min_spice is not None and d["spice_level"]<f.min_spice:continue
            if f.max_spice is not None and d["spice_level"]>f.max_spice:continue
            item=enriched(d,p)
            if f.max_delivery_minutes and item.eta_minutes>f.max_delivery_minutes:continue
            items.append(item)
        if items:
            items.sort(key=lambda d:(-d.rating,d.eta_minutes,d.price,d.id))
            result.append(Restaurant(**{k:r[k] for k in ("id","name","city","cuisine","rating","is_open","price_band")},distance_km=round(distance(r,p),2),eta_minutes=min(d.eta_minutes for d in items),dishes=items))
    return sorted(result,key=lambda r:(-r.rating,r.eta_minutes,r.id))[:f.limit]
def menu(uid,rid):
    p=profile(uid);r=RESTAURANTS.get(rid)
    if not r:raise Problem("Unknown restaurant","NOT_FOUND",404)
    if r["city"]!=p.city:raise Problem("Outside your delivery city","CITY_MISMATCH")
    dishes=[enriched(d,p) for d in BY_RESTAURANT[rid] if not safety(d,p)]
    return Restaurant(**{k:r[k] for k in ("id","name","city","cuisine","rating","is_open","price_band")},distance_km=round(distance(r,p),2),eta_minutes=min((d.eta_minutes for d in dishes),default=0),dishes=dishes)
def _cart(c,uid):
    u,p=user(c,uid)
    items=[]
    for row in c.execute("SELECT * FROM cart WHERE user_id=? ORDER BY dish_id",(uid,)):
        d=enriched(DISHES[row["dish_id"]],p)
        items.append(CartItem(**d.model_dump(),quantity=row["quantity"],subtotal=d.price*row["quantity"]))
    total=sum(d.subtotal for d in items)
    return Cart(items=items,total=total,budget=min(p.budget,u["cart_limit"] or p.budget),revision=u["revision"],eta_minutes=max((x.eta_minutes for x in items),default=0),requires_extra_confirmation=total>2000,delivery_address=p.address or p.city+" (city-centre location)",constraints=CartPolicy.model_validate_json(u["cart_policy"]))
def view_cart(uid):
    with db() as c:return _cart(c,uid)
def _merge_policy(old,new):
    if new is None:return old
    etas=[x for x in (old.max_delivery_minutes,new.max_delivery_minutes) if x is not None]
    return CartPolicy(allergens=sorted(set(old.allergens+new.allergens)),diets=sorted(set(old.diets+new.diets)),max_delivery_minutes=min(etas) if etas else None)

def _check_policy(d,p,policy):
    reason=safety(d,p,policy.allergens)
    if reason:raise Problem(reason,"DIET_OR_ALLERGEN")
    for diet in policy.diets:
        reason=safety(d,p.model_copy(update={"diet":diet}),policy.allergens)
        if reason:raise Problem(reason,"DIET_OR_ALLERGEN")
    if policy.max_delivery_minutes and enriched(d,p).eta_minutes>policy.max_delivery_minutes:
        raise Problem("Dish exceeds the cart delivery time limit","ETA_EXCEEDED")

def _assert_cart_policy(cart,p):
    for d in cart.items:
        validate_dish(DISHES[d.id],p)
        _check_policy(DISHES[d.id],p,cart.constraints)
    if cart.total>cart.budget:
        raise Problem(f"Cart total ₹{cart.total} exceeds budget ₹{cart.budget}. Adjust quantities or explicitly update your profile budget.","BUDGET_EXCEEDED")

def add(uid,a):
    with db(True) as c:return _add(c,uid,a)

def _add(c,uid,a):
    u,p=user(c,uid)
    if a.operation=="add" and a.quantity==0:raise Problem("Add quantity must be positive")
    if a.reset_cart and a.operation!="add":raise Problem("Reset is only supported for a new cart")
    if a.dish_id not in DISHES:raise Problem("Unknown dish","NOT_FOUND",404)
    if a.reset_cart:c.execute("DELETE FROM cart WHERE user_id=?",(uid,))
    if a.operation=="replace":
        if not a.replace_dish_id or not a.quantity:raise Problem("Specify the dish to replace and a positive quantity")
        if not c.execute("DELETE FROM cart WHERE user_id=? AND dish_id=?",(uid,a.replace_dish_id)).rowcount:raise Problem("Replacement target not in cart")
    row=c.execute("SELECT quantity FROM cart WHERE user_id=? AND dish_id=?",(uid,a.dish_id)).fetchone()
    q=(row["quantity"] if row else 0)+a.quantity if a.operation in ("add","replace") else (0 if a.operation=="remove" else a.quantity)
    if q>50:raise Problem("Quantity limit is 50")
    if q:
        c.execute("INSERT INTO cart VALUES(?,?,?) ON CONFLICT(user_id,dish_id) DO UPDATE SET quantity=excluded.quantity",(uid,a.dish_id,q))
    else:c.execute("DELETE FROM cart WHERE user_id=? AND dish_id=?",(uid,a.dish_id))
    limit=min(p.budget,a.max_total or p.budget,(u["cart_limit"] or p.budget) if not a.reset_cart else p.budget)
    policy=_merge_policy(CartPolicy() if a.reset_cart else CartPolicy.model_validate_json(u["cart_policy"]),a.constraints)
    c.execute("UPDATE users SET revision=revision+1,cart_limit=?,cart_policy=? WHERE id=?",(limit,policy.model_dump_json(),uid))
    cart=_cart(c,uid)
    _assert_cart_policy(cart,p)
    if not cart.items:
        c.execute("UPDATE users SET cart_limit=NULL,cart_policy='{}' WHERE id=?",(uid,))
        return _cart(c,uid)
    return cart
def _validate_cart(c,uid):
    cart=_cart(c,uid);p=user(c,uid)[1]
    if not cart.items:raise Problem("Cart is empty","EMPTY_CART")
    _assert_cart_policy(cart,p)
    return cart
def preview(uid):
    with db(True) as c:
        cart=_validate_cart(c,uid); cid=secrets.token_urlsafe(28); exp=time.time()+300
        c.execute("DELETE FROM confirmations WHERE expires<?",(time.time()-86400,))
        c.execute("UPDATE confirmations SET used=1 WHERE user_id=? AND used=0",(uid,))
        c.execute("INSERT INTO confirmations VALUES(?,?,?,?,?,0)",(cid,uid,cart.revision,cart.model_dump_json(),exp))
        return Preview(**cart.model_dump(),confirmation_id=cid,expires_at=exp,warnings=["Total above ₹2,000: separate explicit high-value confirmation required."] if cart.requires_extra_confirmation else [])
STAGES=["PLACED","ACCEPTED","PREPARING","OUT_FOR_DELIVERY","DELIVERED"]
def place(uid,a):
    with db(True) as c:
        row=c.execute("SELECT * FROM confirmations WHERE id=? AND user_id=?",(a.confirmation_id,uid)).fetchone()
        if not row or row["used"] or row["expires"]<=time.time():raise Problem("Missing, expired or already-used confirmation. Preview again.","INVALID_CONFIRMATION")
        cart=_validate_cart(c,uid)
        if row["revision"]!=cart.revision or row["snapshot"]!=cart.model_dump_json():raise Problem("Cart changed. Preview again.","STALE_CONFIRMATION")
        if cart.requires_extra_confirmation and not a.confirm_high_value:raise Problem("Additional explicit confirmation required for orders above ₹2,000","HIGH_VALUE_CONFIRMATION")
        oid="TG-"+secrets.token_hex(6).upper(); now=time.time()
        c.execute("UPDATE confirmations SET used=1 WHERE id=?",(a.confirmation_id,))
        c.execute("INSERT INTO orders VALUES(?,?,?,?,0)",(oid,uid,cart.model_dump_json(),now))
        c.execute("DELETE FROM cart WHERE user_id=?",(uid,));c.execute("UPDATE users SET revision=revision+1,cart_limit=NULL,cart_policy='{}' WHERE id=?",(uid,))
        return _order(c,uid,oid)
def _order(c,uid,oid):
    row=c.execute("SELECT * FROM orders WHERE id=? AND user_id=?",(oid,uid)).fetchone()
    if not row:raise Problem("Order not found","NOT_FOUND",404)
    cart=Cart.model_validate_json(row["snapshot"])
    # Accelerated simulator: 8/12/22/40 seconds.
    elapsed=time.time()-row["created"]; scale=float(os.getenv("SIM_TIME_SCALE","1"))
    idx=sum(elapsed>=x*scale for x in [8,12,22,40])
    status="CANCELLED" if row["cancelled"] else STAGES[idx]
    return Order(order_id=oid,status=status,items=cart.items,total=cart.total,created_at=row["created"],eta_minutes=cart.eta_minutes,delivery_address=cart.delivery_address,timeline=STAGES[:idx+1] if status!="CANCELLED" else ["PLACED","CANCELLED"])
def track(uid,oid):
    with db() as c:return _order(c,uid,oid)
def cancel(uid,oid):
    with db(True) as c:
        o=_order(c,uid,oid)
        if o.status=="CANCELLED":return o
        if o.status not in ("PLACED","ACCEPTED"):raise Problem("Order is already being prepared or delivered","CANCEL_NOT_ALLOWED")
        c.execute("UPDATE orders SET cancelled=1 WHERE id=? AND user_id=?",(oid,uid)); return _order(c,uid,oid)
def orders(uid):
    with db() as c:return [_order(c,uid,r["id"]) for r in c.execute("SELECT id FROM orders WHERE user_id=? ORDER BY created DESC LIMIT 30",(uid,))]
def chat_state(uid):
    with db() as c:
        row=c.execute("SELECT state FROM chats WHERE user_id=?",(uid,)).fetchone();return json.loads(row["state"]) if row else {}
def save_state(uid,state):
    with db(True) as c:c.execute("INSERT INTO chats VALUES(?,?) ON CONFLICT(user_id) DO UPDATE SET state=excluded.state",(uid,json.dumps(state)))

def revoke_confirmation(uid,cid):
    with db(True) as c:c.execute("UPDATE confirmations SET used=1 WHERE user_id=? AND id=?",(uid,cid))
