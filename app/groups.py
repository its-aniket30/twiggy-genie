"""Scoped, expiring group invitations. Checkout remains exclusively the host's."""
import secrets
import time
from . import store
from .models import AddRequest, GroupView, GroupContribution

def _status(row):
    return "EXPIRED" if row["status"]=="OPEN" and row["expires"]<=time.time() else row["status"]

def _group(c,uid,gid):
    row=c.execute("""SELECT g.* FROM groups g JOIN group_members m ON g.id=m.group_id
                     WHERE g.id=? AND m.user_id=?""",(gid,uid)).fetchone()
    if not row:raise store.Problem("Group not found","NOT_FOUND",404)
    return row

def _open(row):
    if _status(row)!="OPEN":raise store.Problem("This group is no longer open","GROUP_CLOSED",409)

def _view(c,uid,row):
    gid=row["id"]
    host=store.user(c,row["owner_id"])[1]
    members=[m["user_id"] for m in c.execute("SELECT user_id FROM group_members WHERE group_id=? ORDER BY joined,user_id",(gid,))]
    names={m:("Host" if m==row["owner_id"] else f"Friend {i}") for i,m in enumerate(members)}
    items=[]
    for line in c.execute("SELECT * FROM group_items WHERE group_id=? ORDER BY user_id,dish_id",(gid,)):
        d=store.enriched(store.DISHES[line["dish_id"]],host)
        items.append(GroupContribution(dish=d,quantity=line["quantity"],subtotal=d.price*line["quantity"],contributor=names[line["user_id"]],mine=line["user_id"]==uid))
    return GroupView(id=gid,title=row["title"],city=host.city,status=_status(row),expires_at=row["expires"],owner=uid==row["owner_id"],participants=len(members),items=items,total=sum(x.subtotal for x in items))

def create(uid,title):
    raw=secrets.token_urlsafe(32)
    gid=secrets.token_hex(16)
    now=time.time()
    with store.db(True) as c:
        if c.execute("SELECT count(*) FROM groups WHERE owner_id=? AND status='OPEN' AND expires>?",(uid,now)).fetchone()[0]>=5:
            raise store.Problem("Close an existing group first","GROUP_LIMIT",409)
        c.execute("INSERT INTO groups VALUES(?,?,?,?,?,'OPEN')",(gid,uid,title.strip() or "Friends & food",store.hash_token(raw),now+86400))
        c.execute("INSERT INTO group_members VALUES(?,?,?)",(gid,uid,now))
        return {"group":_view(c,uid,_group(c,uid,gid)).model_dump(),"invite":raw}

def join(uid,raw):
    with store.db(True) as c:
        row=c.execute("SELECT * FROM groups WHERE invite_hash=?",(store.hash_token(raw),)).fetchone()
        if not row:raise store.Problem("Invalid or expired invitation","NOT_FOUND",404)
        _open(row)
        if store.user(c,uid)[1].city!=store.user(c,row["owner_id"])[1].city:
            raise store.Problem("Update your profile to the host's delivery city before joining.","CITY_MISMATCH")
        gid=row["id"]
        if not c.execute("SELECT 1 FROM group_members WHERE group_id=? AND user_id=?",(gid,uid)).fetchone():
            if c.execute("SELECT count(*) FROM group_members WHERE group_id=?",(gid,)).fetchone()[0]>=20:
                raise store.Problem("Group is full","GROUP_LIMIT",409)
            c.execute("INSERT INTO group_members VALUES(?,?,?)",(gid,uid,time.time()))
        return _view(c,uid,row)

def list_groups(uid):
    with store.db() as c:
        return [_view(c,uid,row) for row in c.execute("SELECT g.* FROM groups g JOIN group_members m ON g.id=m.group_id WHERE m.user_id=? ORDER BY m.joined DESC LIMIT 30",(uid,))]

def view(uid,gid):
    with store.db() as c:return _view(c,uid,_group(c,uid,gid))

def _profiles(c,uid,row):
    host=store.user(c,row["owner_id"])[1]
    member=store.user(c,uid)[1]
    if host.city!=member.city:raise store.Problem("Group profiles must use the same delivery city","CITY_MISMATCH")
    return host,member

def _check(c,uid,row,d):
    host,member=_profiles(c,uid,row)
    store.validate_dish(d,host)
    store.validate_dish(d,member)
    store._check_policy(d,host,store._cart(c,row["owner_id"]).constraints)
    return host

def catalogue(uid,gid,query=""):
    with store.db() as c:
        row=_group(c,uid,gid);_open(row)
        host,member=_profiles(c,uid,row)
        cart=store._cart(c,row["owner_id"])
        remaining=min(host.budget,cart.budget)-cart.total-_view(c,uid,row).total
        results=[]
        for d in store.DISHES.values():
            r=store.RESTAURANTS[d["restaurant_id"]]
            if r["city"]!=host.city or not r["is_open"] or d["price"]>min(remaining,member.budget):continue
            if query.lower().strip() not in (d["name"]+" "+r["name"]+" "+r["cuisine"]).lower():continue
            if store.safety(d,host) or store.safety(d,member):continue
            try:store._check_policy(d,host,cart.constraints)
            except store.Problem:continue
            results.append(store.enriched(d,host))
        return sorted(results,key=lambda d:(-d.rating,d.eta_minutes,d.price,d.id))[:40]

def set_item(uid,gid,a):
    with store.db(True) as c:
        row=_group(c,uid,gid);_open(row)
        if a.dish_id not in store.DISHES:raise store.Problem("Unknown dish","NOT_FOUND",404)
        if a.quantity:
            _check(c,uid,row,store.DISHES[a.dish_id])
            c.execute("INSERT INTO group_items VALUES(?,?,?,?) ON CONFLICT(group_id,user_id,dish_id) DO UPDATE SET quantity=excluded.quantity",(gid,uid,a.dish_id,a.quantity))
            member=store.user(c,uid)[1]
            total=sum(store.DISHES[x["dish_id"]]["price"]*x["quantity"] for x in c.execute("SELECT dish_id,quantity FROM group_items WHERE group_id=? AND user_id=?",(gid,uid)))
            if total>member.budget:raise store.Problem("Your contributions exceed your budget","BUDGET_EXCEEDED")
            cart=store._cart(c,row["owner_id"])
            if _view(c,uid,row).total+cart.total>cart.budget:raise store.Problem("Group exceeds the host's remaining budget","BUDGET_EXCEEDED")
        else:c.execute("DELETE FROM group_items WHERE group_id=? AND user_id=? AND dish_id=?",(gid,uid,a.dish_id))
        return _view(c,uid,row)

def finish(uid,gid,import_items):
    with store.db(True) as c:
        row=_group(c,uid,gid)
        if uid!=row["owner_id"]:raise store.Problem("Only the host can close or import this group","FORBIDDEN",403)
        _open(row)
        if import_items:
            lines=list(c.execute("SELECT * FROM group_items WHERE group_id=?",(gid,)))
            if not lines:raise store.Problem("Group has no items","EMPTY_GROUP")
            # Recheck all participant diets, allergens and budgets immediately before atomic import.
            totals={}
            for x in lines:
                d=store.DISHES[x["dish_id"]];_check(c,x["user_id"],row,d)
                totals[x["user_id"]]=totals.get(x["user_id"],0)+d["price"]*x["quantity"]
            for member,total in totals.items():
                if total>store.user(c,member)[1].budget:raise store.Problem("A member budget changed; review contributions","BUDGET_EXCEEDED")
            for x in lines:store._add(c,uid,AddRequest(dish_id=x["dish_id"],quantity=x["quantity"]))
            c.execute("UPDATE groups SET status='IMPORTED' WHERE id=?",(gid,))
        else:c.execute("UPDATE groups SET status='CLOSED' WHERE id=?",(gid,))
        return _view(c,uid,_group(c,uid,gid))
