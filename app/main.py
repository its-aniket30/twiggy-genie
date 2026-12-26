import json,os,asyncio,time
from weakref import WeakValueDictionary
from collections import defaultdict,deque
from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI,Request,Depends,Header,BackgroundTasks,Query
from fastapi.responses import JSONResponse,FileResponse,StreamingResponse
from fastapi.exceptions import RequestValidationError
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.staticfiles import StaticFiles
from dotenv import load_dotenv
load_dotenv(Path(__file__).resolve().parents[1]/".env")
from . import store,agent,password_mail,groups
from .models import *
from .mcp_server import mcp
@asynccontextmanager
async def lifespan(app):
    store.init()
    async with mcp.session_manager.run():
        yield
mcp_app=mcp.streamable_http_app()
app=FastAPI(title="Twiggy Genie Commerce",version="1.0.0",lifespan=lifespan)
@app.exception_handler(store.Problem)
async def problem(req,e):return JSONResponse({"error":e.code,"detail":str(e)},status_code=e.status)
@app.exception_handler(RequestValidationError)
async def validation_error(req,e):
    if req.url.path.startswith("/api/auth/"):
        return JSONResponse({"detail":"Check your email, credentials or recovery code. Passwords must be 8 to 128 characters."},status_code=422)
    return await request_validation_exception_handler(req,e)
rate=defaultdict(deque)
@app.middleware("http")
async def secure(request,call_next):
    path=request.url.path
    if request.method=="POST" and path in ("/api/auth/login","/api/auth/signup","/api/auth/forgot-password","/api/auth/reset-password","/api/auth/recover","/api/auth/change-password","/api/auth/recovery-codes","/api/groups/join","/api/eval/token"):
        key=(request.client.host if request.client else "unknown",path); now=time.monotonic()
        # Bounded per-process abuse protection; use shared gateway limits at scale.
        if len(rate)>10000:rate.clear()
        history=rate[key]
        while history and history[0]<now-60:history.popleft()
        limit=150 if path=="/api/eval/token" else (5 if path in ("/api/auth/forgot-password","/api/auth/recover","/api/auth/recovery-codes","/api/auth/change-password") else 15)
        if len(history)>=limit:return JSONResponse({"detail":"Too many requests; retry in a minute."},status_code=429,headers={"Retry-After":"60"})
        history.append(now)
    response=await call_next(request)
    response.headers["X-Content-Type-Options"]="nosniff"
    response.headers["Referrer-Policy"]="no-referrer"
    response.headers["X-Frame-Options"]="DENY"
    if path=="/" or path.startswith("/assets/"):
        response.headers["Content-Security-Policy"]="default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'"
    if request.url.path.startswith(("/api/","/mcp")):response.headers["Cache-Control"]="no-store"
    return response
def auth(authorization:str|None=Header(None)):
    t=authorization[7:] if authorization and authorization.lower().startswith("bearer ") else None
    uid=store.authenticate(t)
    if not uid:raise store.Problem("Valid bearer token required","UNAUTHORIZED",401)
    return uid,t
def uid(a=Depends(auth)):return a[0]
@app.get("/health")
def health():return {"status":"ok","restaurants":len(store.RESTAURANTS),"dishes":len(store.DISHES),"mcp":"/mcp"}
@app.post("/api/eval/token")
def eval_token(p:Profile):
    if os.getenv("ENABLE_EVAL_TOKEN","true").lower()!="true":raise store.Problem("Eval token endpoint disabled","DISABLED",403)
    return {"token":store.create_user(p)}
@app.post("/api/auth/signup")
def signup(a:Signup):return store.create_user(a.profile,a.email,a.password,include_recovery=True)
@app.post("/api/auth/login")
def login(a:Login):
    store.account_rate_limit("login",a.email,25,900)
    return {"token":store.login(a.email,a.password)}
@app.post("/api/auth/forgot-password",status_code=202)
def forgot_password(a:ForgotPassword,background_tasks:BackgroundTasks):
    config=password_mail.config()
    # Identical response even when the address is not registered.
    background_tasks.add_task(password_mail.request_reset,a.email,config)
    return {"message":"If an account exists for that email, a password reset link will be sent. Check your inbox."}
@app.post("/api/auth/reset-password")
def reset_password(a:ResetPassword):
    store.reset_password(a.token,a.new_password)
    return {"message":"Password updated. Please sign in again."}
@app.get("/api/auth/recovery-status")
def recovery_status(u=Depends(uid)):return store.recovery_status(u)
@app.post("/api/auth/recovery-codes")
def recovery_codes(a:Reauthenticate,u=Depends(uid)):
    return {"recovery_codes":store.regenerate_recovery(u,a.current_password)}
@app.post("/api/auth/recover")
def recover_password(a:RecoveryReset):
    store.account_rate_limit("recover",a.email,8,900)
    store.recover_password(a.email,a.recovery_code,a.new_password)
    return {"message":"Password updated. Sign in with your new password."}
@app.post("/api/auth/change-password")
def change_password(a:ChangePassword,u=Depends(uid)):
    store.change_password(u,a.current_password,a.new_password)
    return {"message":"Password changed. Sign in again on all devices."}
@app.get("/api/auth/recovery-options")
def recovery_options():
    try:password_mail.config();email=True
    except store.Problem:email=False
    return {"email_reset":email,"recovery_codes":True}
@app.post("/api/auth/logout")
def logout(a=Depends(auth)):
    with store.db(True) as c:c.execute("DELETE FROM tokens WHERE hash=?",(store.hash_token(a[1]),))
    return {"ok":True}
@app.get("/api/profile",response_model=Profile)
def get_profile(u=Depends(uid)):return store.profile(u)
@app.put("/api/profile",response_model=Profile)
def profile_update(p:Profile,u=Depends(uid)):return store.update_profile(u,p)
@app.get("/api/restaurants",response_model=list[Restaurant])
def search_restaurants(query:str|None=None,cuisine:str|None=None,city:str|None=None,max_price:int|None=Query(None,ge=1),min_rating:float=Query(0,ge=0,le=5),max_delivery_minutes:int|None=Query(None,ge=1),veg_type:Literal["veg","egg","nonveg"]|None=None,jain_friendly:bool|None=None,diet:Diet|None=None,min_spice:int|None=Query(None,ge=1,le=5),max_spice:int|None=Query(None,ge=1,le=5),allergens:list[str]=Query(default=[]),limit:int=Query(20,ge=1,le=50),u=Depends(uid)):
    return store.search(u,SearchFilters(query=query,cuisine=cuisine,city=city,max_price=max_price,min_rating=min_rating,max_delivery_minutes=max_delivery_minutes,veg_type=veg_type,jain_friendly=jain_friendly,diet=diet,min_spice=min_spice,max_spice=max_spice,allergens=allergens,limit=limit))
@app.get("/api/restaurants/{rid}/menu",response_model=Restaurant)
def menu(rid:str,u=Depends(uid)):return store.menu(u,rid)
@app.get("/api/cart",response_model=Cart)
def cart(u=Depends(uid)):return store.view_cart(u)
@app.post("/api/cart",response_model=Cart)
def add(a:AddRequest,u=Depends(uid)):return store.add(u,a)
@app.post("/api/orders/preview",response_model=Preview)
def preview(u=Depends(uid)):return store.preview(u)
@app.post("/api/orders",response_model=Order)
def place(a:PlaceRequest,u=Depends(uid)):return store.place(u,a)
@app.get("/api/orders",response_model=list[Order])
def orders(u=Depends(uid)):return store.orders(u)
@app.get("/api/orders/{oid}",response_model=Order)
def order(oid:str,u=Depends(uid)):return store.track(u,oid)
@app.post("/api/orders/{oid}/cancel",response_model=Order)
def cancel(oid:str,u=Depends(uid)):return store.cancel(u,oid)
@app.post("/api/groups")
def group_create(a:GroupCreate,u=Depends(uid)):return groups.create(u,a.title)
@app.get("/api/groups",response_model=list[GroupView])
def group_list(u=Depends(uid)):return groups.list_groups(u)
@app.post("/api/groups/join",response_model=GroupView)
def group_join(a:GroupJoin,u=Depends(uid)):return groups.join(u,a.invite)
@app.get("/api/groups/{gid}",response_model=GroupView)
def group_view(gid:str,u=Depends(uid)):return groups.view(u,gid)
@app.get("/api/groups/{gid}/catalogue",response_model=list[Dish])
def group_catalogue(gid:str,query:str="",u=Depends(uid)):return groups.catalogue(u,gid,query)
@app.post("/api/groups/{gid}/items",response_model=GroupView)
def group_item(gid:str,a:GroupItemRequest,u=Depends(uid)):return groups.set_item(u,gid,a)
@app.post("/api/groups/{gid}/import",response_model=GroupView)
def group_import(gid:str,u=Depends(uid)):return groups.finish(u,gid,True)
@app.post("/api/groups/{gid}/close",response_model=GroupView)
def group_close(gid:str,u=Depends(uid)):return groups.finish(u,gid,False)
@app.get("/api/orders/{oid}/events")
async def order_events(oid:str,request:Request,a=Depends(auth)):
    u,t=a
    store.track(u,oid)
    async def events():
        last=None
        for _ in range(1800):
            if await request.is_disconnected() or store.authenticate(t)!=u:break
            o=store.track(u,oid)
            if o.status!=last:
                yield "event: order\ndata: "+o.model_dump_json()+"\n\n";last=o.status
            if last in ("DELIVERED","CANCELLED"):break
            await asyncio.sleep(1)
    return StreamingResponse(events(),media_type="text/event-stream",headers={"X-Accel-Buffering":"no"})
# One in-flight conversation per user per replica. Deploy single replica with SQLite.
locks=WeakValueDictionary()
@app.post("/api/chat")
async def chat(r:ChatRequest,a=Depends(auth)):
    u,t=a
    async def events():
        queue=asyncio.Queue()
        async def emit(kind,data):await queue.put((kind,data))
        async def work():
            try:
                lock=locks.setdefault(u,asyncio.Lock())
                async with lock:
                    if store.authenticate(t)!=u:raise store.Problem("Session expired","UNAUTHORIZED",401)
                    result=await agent.run(u,t,r.message,emit)
                # Stream reply fragments. Checkout actions already completed or safely blocked.
                chunks=result["text"].split(" ")
                for i in range(0,len(chunks),5):
                    await emit("delta",{"text":(" " if i else "")+" ".join(chunks[i:i+5])})
                    await asyncio.sleep(.012)
                await emit("result",result)
            except Exception as e:
                await emit("error",{"text":"I could not complete this request. Please review your cart and order history before retrying."})
            finally:await queue.put(None)
        task=asyncio.create_task(work())
        try:
            while True:
                item=await queue.get()
                if item is None:break
                kind,data=item
                yield f"event: {kind}\ndata: {json.dumps(data,ensure_ascii=False)}\n\n"
        finally:
            if not task.done():task.cancel()
            await asyncio.gather(task,return_exceptions=True)
    return StreamingResponse(events(),media_type="text/event-stream",headers={"X-Accel-Buffering":"no"})
@app.get("/api/evals")
def evals():
    p=Path(__file__).resolve().parents[1]/"eval_results.json"
    return json.loads(p.read_text()) if p.exists() else {"status":"not_run"}
web=Path(__file__).resolve().parents[1]/"web"
@app.get("/")
def index():return FileResponse(web/"index.html")
app.mount("/assets",StaticFiles(directory=web),name="assets")
app.mount("/",mcp_app)
