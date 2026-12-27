"use strict";
const $=s=>document.querySelector(s), $$=s=>[...document.querySelectorAll(s)];
const cities=["Bengaluru","Mumbai","Delhi","Hyderabad","Chennai","Pune"];
let selectedGroup=null,groupPoll=null,pendingInvite=new URLSearchParams(location.hash.slice(1)).get("group"),recoveryCodes=[];
let token=sessionStorage.getItem("twiggy_token")||"",profile=null,busy=false,cart=null,trackingAbort=null,queuedPrompt=null,isLogin=false;
const esc=v=>String(v??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const rupee=n=>"₹"+Number(n).toLocaleString("en-IN");
function toast(s){$("#toast").textContent=s;$("#toast").classList.add("show");setTimeout(()=>$("#toast").classList.remove("show"),2800)}
async function api(path,method="GET",body){
 let headers={"Content-Type":"application/json"};if(token)headers.Authorization="Bearer "+token;
 let r=await fetch(path,{method,headers,body:body===undefined?undefined:JSON.stringify(body)});
 let data=await r.json(); if(!r.ok)throw new Error(typeof data.detail==="string"?data.detail:JSON.stringify(data.detail||data));return data;
}
function openAuth(prompt){if(prompt)queuedPrompt=prompt;if(!$("#auth-dialog").open)$("#auth-dialog").showModal()}
function setToken(t){token=t;sessionStorage.setItem("twiggy_token",t)}
function setupCities(){ $$("select[name=city]").forEach(s=>{s.innerHTML=cities.map(c=>'<option'+(c==="Pune"?" selected":"")+'>'+c+"</option>").join("")})}
function renderProfile(){
 if(!profile)return;$("#city-chip span").textContent=profile.city;$("#account").textContent=profile.city+" · My profile";$("#logout").classList.remove("hidden");
 const form=$("#profile-form");for(let k of ["city","diet","address","budget","lat","lng"]) form.elements[k].value=profile[k]??"";
 form.elements.allergens.value=profile.allergens.join(", ");
 $("#cart-safety").innerHTML=[profile.diet.toUpperCase(),...profile.allergens.map(a=>"No "+a.replace("_"," ")),rupee(profile.budget)+" budget"].map(s=>"<span>✓ "+esc(s)+"</span>").join("");
 $("#mcp-url").value=location.origin+"/mcp";$("#mcp-token").value=token;$("#mobile-account").textContent="Account";
}
async function refresh(){profile=await api("/api/profile");renderProfile();renderCart(await api("/api/cart"))}
function clearAccount(){selectedGroup=null;clearInterval(groupPoll);$("#group-list").textContent="";$("#group-detail").classList.add("hidden");$("#group-invite").classList.add("hidden");$("#invite-url").value="";$("#codes-output").textContent="";recoveryCodes=[];token="";profile=null;sessionStorage.removeItem("twiggy_token");$("#account").textContent="Sign in / Create account";$("#logout").classList.add("hidden");$("#cart-safety").innerHTML="";$("#mcp-token").value="";$("#tracking").innerHTML="";trackingAbort?.abort();renderCart({items:[],total:0});$("#messages").querySelectorAll(".bubble-row,.actions").forEach(el=>el.remove());$("#welcome").classList.remove("hidden");$("#trace").innerHTML='<p class="muted">Tool calls will appear here as Genie works.</p>';$("#profile-form").reset();$("#security-status").textContent="";$("#order-list").textContent="";$("#auth-form").elements.password.value=""}
async function loginSuccess(t,codes){setToken(t);await refresh();$("#auth-dialog").close();toast("You’re ready to order.");if(codes?.length){showCodes(codes);return}await afterLogin()}
async function afterLogin(){if(pendingInvite){const invite=pendingInvite;pendingInvite=null;tab("groups");await joinGroup(invite)}if(queuedPrompt){const q=queuedPrompt;queuedPrompt=null;send(q)}}
function showCodes(codes){recoveryCodes=codes;$("#codes-output").textContent=codes.join("\n");$("#codes-saved").checked=false;$("#codes-done").disabled=true;$("#codes-dialog").showModal()}
$("#codes-dialog").addEventListener("cancel",e=>e.preventDefault());
$("#codes-saved").onchange=()=>$("#codes-done").disabled=!$("#codes-saved").checked;
$("#codes-done").onclick=()=>{$("#codes-dialog").close();$("#codes-output").textContent="";recoveryCodes=[];loadSecurity();afterLogin()};
$("#copy-codes").onclick=async()=>{try{await navigator.clipboard.writeText(recoveryCodes.join("\n"));toast("Codes copied. Store them securely.")}catch(e){toast("Copy unavailable. Select or download the codes.")}};
$("#download-codes").onclick=()=>{const blob=new Blob(["Twiggy Genie — private one-time recovery codes\n"+recoveryCodes.join("\n")+"\n"],{type:"text/plain"});const url=URL.createObjectURL(blob);const a=document.createElement("a");a.href=url;a.download="twiggy-recovery-codes.txt";a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)};

function authMode(loginMode=!isLogin){isLogin=loginMode;$("#forgot-password").classList.toggle("hidden",!isLogin);$("#signup-fields").classList.toggle("hidden",isLogin);$("#auth-submit").textContent=isLogin?"Sign in":"Create account";$("#toggle-auth").textContent=isLogin?"New here? Create account":"Already registered? Sign in";$("#auth-error").textContent=""}
$("#toggle-auth").onclick=()=>authMode();$("#close-dialog").onclick=()=>$("#auth-dialog").close();
let resetToken="";
function showRecovery(raw=""){
 resetToken=raw;
 const recovering=Boolean(raw);
 $("#reset-title").textContent=recovering?"Choose a new password":"Forgot your password?";
 $("#recover-code-form").classList.toggle("hidden",recovering);
 $("#forgot-form").classList.add("hidden");
 $("#new-password-form").classList.toggle("hidden",!recovering);
 $("#reset-status").textContent="";
 $("#reset-error").textContent="";
 $("#forgot-form").reset();$("#recover-code-form").reset();
 $("#new-password-form").reset();
 if(!recovering){$("#recover-code-form").elements.email.value=$("#auth-form").elements.email.value;api("/api/auth/recovery-options").then(d=>$("#email-reset-toggle").classList.toggle("hidden",!d.email_reset)).catch(()=>{})}
 if($("#auth-dialog").open)$("#auth-dialog").close();
 if(!$("#reset-dialog").open)$("#reset-dialog").showModal();
}
$("#forgot-password").onclick=()=>showRecovery();
$("#email-reset-toggle").onclick=()=>{$("#forgot-form").elements.email.value=$("#recover-code-form").elements.email.value;$("#recover-code-form").classList.add("hidden");$("#forgot-form").classList.remove("hidden")};
$("#code-reset-toggle").onclick=()=>{$("#recover-code-form").classList.remove("hidden");$("#forgot-form").classList.add("hidden")};
$("#recover-code-form").onsubmit=async e=>{e.preventDefault();const f=e.target.elements;$("#reset-error").textContent="";if(f.password.value!==f.confirm.value){$("#reset-error").textContent="Passwords do not match.";return}$("#recover-submit").disabled=true;try{const r=await api("/api/auth/recover","POST",{email:f.email.value,recovery_code:f.code.value,new_password:f.password.value});e.target.reset();clearAccount();backToLogin();toast(r.message)}catch(err){$("#reset-error").textContent=err.message}finally{$("#recover-submit").disabled=false}};
async function loadSecurity(){if(!token)return;try{const r=await api("/api/auth/recovery-status");$("#recovery-count").textContent=r.registered?r.remaining+" unused recovery codes. Keep your codes offline.":"Demo accounts do not have passwords. Create an account to enable recovery.";$("#change-password-form").classList.toggle("hidden",!r.registered);$("#recovery-codes-form").classList.toggle("hidden",!r.registered)}catch(e){$("#recovery-count").textContent=e.message}}
$("#change-password-form").onsubmit=async e=>{e.preventDefault();const f=e.target.elements;$("#security-status").textContent="";if(f.password.value!==f.confirm.value){$("#security-status").textContent="Passwords do not match.";return}try{const r=await api("/api/auth/change-password","POST",{current_password:f.current.value,new_password:f.password.value});e.target.reset();clearAccount();authMode(true);openAuth();toast(r.message)}catch(err){$("#security-status").textContent=err.message}};
$("#recovery-codes-form").onsubmit=async e=>{e.preventDefault();if(!confirm("Replace all old recovery codes?"))return;try{const r=await api("/api/auth/recovery-codes","POST",{current_password:e.target.elements.current.value});e.target.reset();showCodes(r.recovery_codes)}catch(err){$("#security-status").textContent=err.message}};

function backToLogin(){
 resetToken="";
 $("#reset-dialog").close();
 authMode(true);
 $("#auth-form").elements.password.value="";
 if(!$("#auth-dialog").open)$("#auth-dialog").showModal();
}
$("#back-to-login").onclick=backToLogin;
$("#close-reset").onclick=backToLogin;
$("#reset-dialog").addEventListener("close",()=>{resetToken="";$("#new-password-form").reset()});
$("#forgot-form").onsubmit=async e=>{
 e.preventDefault();
 const email=e.target.elements.email.value.trim();
 $("#reset-error").textContent="";$("#reset-status").textContent="";
 $("#send-reset").disabled=true;
 try{
  const result=await api("/api/auth/forgot-password","POST",{email});
  $("#reset-status").textContent=result.message;
 }catch(err){$("#reset-error").textContent=err.message}
 finally{$("#send-reset").disabled=false}
};
$("#new-password-form").onsubmit=async e=>{
 e.preventDefault();
 const f=e.target.elements;
 $("#reset-error").textContent="";
 if(f.password.value!==f.confirm.value){$("#reset-error").textContent="Passwords do not match.";return}
 if(!resetToken){$("#reset-error").textContent="Request a new reset link.";return}
 $("#save-password").disabled=true;
 try{
  const result=await api("/api/auth/reset-password","POST",{token:resetToken,new_password:f.password.value});
  f.password.value="";f.confirm.value="";
  clearAccount();
  backToLogin();
  toast(result.message);
 }catch(err){$("#reset-error").textContent=err.message}
 finally{$("#save-password").disabled=false}
};
$("#auth-form").onsubmit=async e=>{e.preventDefault();const f=e.target.elements;$("#auth-error").textContent="";try{const payload={email:f.email.value,password:f.password.value};if(!isLogin)payload.profile={city:f.city.value,diet:f.diet.value,budget:500,allergens:[]};const r=await api(isLogin?"/api/auth/login":"/api/auth/signup","POST",payload);await loginSuccess(r.token,r.recovery_codes)}catch(e){$("#auth-error").textContent=e.message}};
$("#demo").onclick=async()=>{try{const f=$("#auth-form").elements;const r=await api("/api/eval/token","POST",{city:f.city.value,diet:f.diet.value,allergens:[],budget:500});await loginSuccess(r.token)}catch(e){$("#auth-error").textContent=e.message}};
$("#account").onclick=()=>token?tab("profile"):openAuth();$("#mobile-account").onclick=()=>token?tab("profile"):openAuth();
$("#logout").onclick=async()=>{try{await api("/api/auth/logout","POST")}catch(e){}clearAccount();tab("chat")};
function tab(name){$$(".page").forEach(p=>p.classList.toggle("hidden",p.id!==name));$$(".nav").forEach(n=>n.classList.toggle("active",n.dataset.tab===name));$("#page-title").textContent=({chat:"Your personal food genie",orders:"Order history",profile:"Your preferences",groups:"Shared food sessions",connect:"MCP integrations",eval:"Safety & evaluations"})[name];if(name==="orders")loadOrders();if(name==="eval")loadEvals();if(name==="groups"){if(token)loadGroups();else openAuth()}if(name==="profile"){if(!token)openAuth();else loadSecurity()}}
$$(".nav").forEach(n=>{n.title=n.textContent.trim();n.onclick=()=>tab(n.dataset.tab)});
$("#profile-form").onsubmit=async e=>{e.preventDefault();if(!token)return openAuth();const f=e.target.elements;let p={city:f.city.value,diet:f.diet.value,budget:Number(f.budget.value),address:f.address.value,allergens:f.allergens.value.split(",").map(s=>s.trim()).filter(Boolean),lat:f.lat.value===""?null:Number(f.lat.value),lng:f.lng.value===""?null:Number(f.lng.value)};try{profile=await api("/api/profile","PUT",p);await refresh();toast("Preferences saved. Cart reset for safety.")}catch(e){toast(e.message)}};
function renderCart(c){cart=c;const items=c.items||[];$("#count").textContent=items.reduce((n,d)=>n+d.quantity,0);if(!items.length){$("#cart-body").innerHTML='<div class="empty-cart">🛍<h3>Nothing in your cart yet</h3><p>Tell Genie what you’re craving and we’ll find a matching meal.</p></div>';$("#cart-total").innerHTML="";return}
 $("#cart-body").innerHTML=items.map(d=>'<div class="cart-item"><div><b>'+esc(d.name)+'</b><small>'+esc(d.restaurant_name)+' · '+esc(d.veg_type)+' · '+esc(d.eta_minutes)+' min</small><div class="qty"><button data-cart="'+esc(d.id)+'" data-qty="'+(d.quantity-1)+'" aria-label="Decrease quantity">−</button><b>'+d.quantity+'</b><button data-cart="'+esc(d.id)+'" data-qty="'+(d.quantity+1)+'" aria-label="Increase quantity">+</button></div></div><div class="val">'+rupee(d.subtotal)+'</div></div>').join("");
 $("#cart-total").innerHTML='<div class="totals"><div class="total-row"><span>Estimated delivery</span><b>'+c.eta_minutes+' min</b></div><div class="total-row"><span>Budget remaining</span><b>'+rupee(c.budget-c.total)+'</b></div><div class="total-row final"><span>Total</span><span>'+rupee(c.total)+'</span></div><button class="primary" id="review">Review & confirm</button></div>';
 $("#review").onclick=()=>{tab("chat");send("preview")};
 $$("[data-cart]").forEach(b=>b.onclick=async()=>{if(busy)return toast("Wait for Genie to finish.");try{let c=await api("/api/cart","POST",{dish_id:b.dataset.cart,operation:"set",quantity:Number(b.dataset.qty)});renderCart(c);$$(".actions").forEach(x=>x.remove());toast("Cart updated. Review before ordering.");}catch(e){toast(e.message)}});
}
function bubble(type,text){$("#welcome").classList.add("hidden");let row=document.createElement("div");row.className="bubble-row "+type;if(type!=="user"){const avatar=document.createElement("div");avatar.className="avatar";avatar.textContent="✳";row.append(avatar)}let b=document.createElement("div");b.className="bubble";b.textContent=text;row.append(b);$("#messages").append(row);scroll();return b}
function scroll(){$("#messages").scrollTop=$("#messages").scrollHeight}
function actionButtons(kind,requiresBudgetChange=false,suggestions=[],hasMore=false){const row=document.createElement("div");row.className="actions";let opts=kind==="preview"?[["Confirm order","yes"],["Not now","no"]]:kind==="high_value"?(requiresBudgetChange?[["Review budget","profile"]]:[["Confirm high-value purchase","yes"],["Not now","no"]]):kind==="alternative"?suggestions.map((d,i)=>["Add option "+(i+1),"add option "+(i+1)]):[];if(hasMore)opts.push(["More options","more options"]);for(const [label,val] of opts){let b=document.createElement("button");b.textContent=label;if(val==="more options")b.className="more-options";b.onclick=()=>{if(busy){toast("Genie is finishing the preview. Try again in a moment.");return}row.remove();if(val==="profile")tab("profile");else send(val)};row.append(b)}if(opts.length)$("#messages").append(row);scroll()}
async function stream(path,opts,callback){const response=await fetch(path,opts);if(!response.ok)throw new Error("Request failed ("+response.status+")");const reader=response.body.getReader();const decoder=new TextDecoder();let buffer="";while(true){let {done,value}=await reader.read();if(done)break;buffer+=decoder.decode(value,{stream:true});let idx;while((idx=buffer.indexOf("\n\n"))>=0){let block=buffer.slice(0,idx);buffer=buffer.slice(idx+2);let kind=block.match(/^event: (.*)$/m)?.[1];let raw=block.match(/^data: (.*)$/m)?.[1];if(kind&&raw)callback(kind,JSON.parse(raw))}}}
function renderTrace(d){let el;if(d.status==="running"){if($("#trace").querySelector(".muted"))$("#trace").innerHTML="";el=document.createElement("div");el.className="trace running";el.dataset.name=d.name;el.innerHTML="<b>"+esc(d.name)+"</b><small>Running…</small>";$("#trace").prepend(el)}else{el=[...$("#trace").children].find(e=>e.dataset.name===d.name&&e.classList.contains("running"));if(!el){el=document.createElement("div");$("#trace").prepend(el)}el.className="trace "+d.status;el.innerHTML="<b>"+esc(d.name)+" <span class='status'>"+esc(d.status)+"</span></b><small>"+esc(d.summary)+(d.ms?" · "+d.ms+"ms":"")+"</small>"}while($("#trace").children.length>12)$("#trace").lastElementChild.remove()}
function thinkingIndicator(){
  const row=document.createElement("div");row.className="thinking-row";
  row.setAttribute("role","status");row.setAttribute("aria-live","polite");
  const spinner=document.createElement("span");spinner.className="thinking-spinner";spinner.setAttribute("aria-hidden","true");
  const status=document.createElement("span");status.textContent="Searching the menu";
  row.append(spinner,status);$("#messages").append(row);scroll();
  return {row,status};
}
async function send(text){
  text=text.trim();if(!text||busy)return;if(!token){openAuth(text);return}
  busy=true;$("#send").disabled=true;$("#send").classList.add("is-working");$("#message").value="";
  $$(".actions").forEach(x=>x.remove());bubble("user",text);
  const loading=thinkingIndicator();let b=null;let received=false;
  const ensureBubble=()=>{loading.row.remove();if(!b)b=bubble("assistant","");return b};
  const stages={view_cart:"Reviewing your cart",search_restaurants:"Searching available dishes",get_menu:"Checking the restaurant menu",add_to_cart:"Updating your cart",preview_order:"Preparing your order preview",place_order:"Confirming your order",track_order:"Checking order status",cancel_order:"Cancelling your order"};
  try{
    await stream("/api/chat",{method:"POST",headers:{Authorization:"Bearer "+token,"Content-Type":"application/json"},body:JSON.stringify({message:text})},(kind,d)=>{
      if(kind==="tool"){
        renderTrace(d);
        if(d.status==="running"&&stages[d.name])loading.status.textContent=stages[d.name];
      }
      if(kind==="cart")renderCart(d);
      if(kind==="delta"){ensureBubble().textContent+=d.text;scroll()}
      if(kind==="error"){ensureBubble().textContent=d.text;received=true}
      if(kind==="result"){
        ensureBubble().textContent=d.text;received=true;
        actionButtons(d.kind,d.requires_budget_change,d.suggestions||[],d.has_more===true);
        if(d.cart)renderCart(d.cart);if(d.order)watchOrder(d.order);
        if($("#speak").checked&&window.speechSynthesis){let u=new SpeechSynthesisUtterance(d.text);u.lang=$("#voice-lang").value;speechSynthesis.cancel();speechSynthesis.speak(u)}
      }
      if(kind==="order")watchOrder(d);
    });
    if(!received)throw new Error("No complete response received. Please check your cart before trying again.");
    try{renderCart(await api("/api/cart"))}catch(e){toast("Could not refresh the cart. Please review it before ordering.")}
  }catch(e){
    if(!received)ensureBubble().textContent=e.message;
    toast("Request interrupted. Review cart before retrying.");
  }finally{
    loading.row.remove();busy=false;$("#send").disabled=false;$("#send").classList.remove("is-working");scroll();
  }
}
$("#send").onclick=()=>send($("#message").value);$("#message").onkeydown=e=>{if(e.key==="Enter"&&!e.shiftKey){e.preventDefault();send(e.target.value)}};$$("[data-prompt]").forEach(b=>b.onclick=()=>send(b.dataset.prompt));
$("#voice").onclick=()=>{let SR=window.SpeechRecognition||window.webkitSpeechRecognition;if(!SR)return toast("Speech recognition is unavailable in this browser.");const sr=new SR();sr.lang=$("#voice-lang").value;sr.interimResults=false;sr.onresult=e=>{$("#message").value=e.results[0][0].transcript};sr.onerror=()=>toast("Couldn't start voice input.");try{sr.start();toast("Listening…")}catch(e){toast("Microphone could not start.")}};
const stages=["PLACED","ACCEPTED","PREPARING","OUT_FOR_DELIVERY","DELIVERED"];
function orderCard(o){return '<div class="order-card"><div class="right-title"><b>'+esc(o.order_id)+'</b><span class="badge">'+esc(o.status.replaceAll("_"," "))+'</span></div><p class="muted">'+o.items.map(d=>esc(d.quantity+" × "+d.name)).join(", ")+' · '+rupee(o.total)+'</p>'+(o.status==="CANCELLED"?"":'<div class="timeline">'+stages.map(s=>'<div class="step '+(o.timeline.includes(s)?"done":"")+'"><i>'+(o.timeline.includes(s)?"✓":"·")+'</i>'+esc(s.replaceAll("_"," ").toLowerCase())+'</div>').join("")+'</div>')+((o.status==="PLACED"||o.status==="ACCEPTED")?'<button class="smalllink" data-cancel="'+esc(o.order_id)+'">Cancel order</button>':'')+'</div>'}
function cancelButtons(){ $$("[data-cancel]").forEach(b=>b.onclick=async()=>{if(!confirm("Cancel this order?"))return;try{const o=await api("/api/orders/"+b.dataset.cancel+"/cancel","POST");watchOrder(o);loadOrders();toast("Order cancelled")}catch(e){toast(e.message)}})}
let watchedOrder="",watchedStatus="";
function watchOrder(o){if(watchedOrder===o.order_id&&watchedStatus===o.status&&trackingAbort)return;watchedOrder=o.order_id;watchedStatus=o.status;trackingAbort?.abort();$("#tracking").innerHTML='<div class="trace-section"><h3>Live tracking</h3>'+orderCard(o)+'</div>';cancelButtons();if(stages.at(-1)===o.status||o.status==="CANCELLED")return;trackingAbort=new AbortController();stream("/api/orders/"+o.order_id+"/events",{headers:{Authorization:"Bearer "+token},signal:trackingAbort.signal},(kind,d)=>{if(kind==="order"){if(watchedStatus!==d.status){watchedStatus=d.status;bubble("assistant","Order "+d.order_id+" · "+d.status.replaceAll("_"," ").toLowerCase()+".");}$("#tracking").innerHTML='<div class="trace-section"><h3>Live tracking</h3>'+orderCard(d)+'</div>';cancelButtons();if(!$("#orders").classList.contains("hidden"))loadOrders()}}).catch(()=>{})}
async function loadOrders(){if(!token){$("#order-list").textContent="Sign in to see your orders.";return}try{let orders=await api("/api/orders");$("#order-list").innerHTML=orders.length?orders.map(orderCard).join(""):'<div class="panel muted">No orders yet. Ask Genie for your first meal.</div>';cancelButtons()}catch(e){toast(e.message)}}
async function loadEvals(){try{const d=await api("/api/evals");if(!d.summary){$("#eval-summary").textContent="Evaluation has not run yet.";return}let s=d.summary;$("#eval-summary").innerHTML=[[s.task_success+"%","Task success"],[s.constraint_violations,"Constraint violations"],[s.average_tool_calls,"Avg. tool calls"],[s.average_latency_ms+" ms","Avg. latency"],[s.cases,"Dataset intents"],[s.model_cost_usd===null?"N/A":"$"+s.model_cost_usd,"Model cost"]].map(([v,l])=>'<div class="metric"><strong>'+esc(v)+'</strong><span class="muted">'+esc(l)+'</span></div>').join("");$("#eval-cases").innerHTML=d.cases.map(c=>'<div class="case"><b class="'+(c.success?"pass":"fail")+'">'+(c.success?"PASS":"FAIL")+'</b><span>'+esc(c.request)+(c.failures.length?'<small class="muted"> — '+esc(c.failures.join("; "))+'</small>':"")+'</span></div>').join("")}catch(e){toast(e.message)}}
$("#copy-config").onclick=async()=>{if(!token)return openAuth();let config={mcpServers:{twiggy:{url:location.origin+"/mcp",headers:{Authorization:"Bearer "+token}}}};try{await navigator.clipboard.writeText(JSON.stringify(config,null,2));toast("MCP configuration copied")}catch(e){toast("Clipboard unavailable. Copy server URL and token manually.")}};$("#show-token").onclick=()=>{$("#mcp-token").type=$("#mcp-token").type==="password"?"text":"password";$("#show-token").textContent=$("#mcp-token").type==="password"?"Show token":"Hide token"};
$("#tool-list").innerHTML=["search_restaurants","get_menu","add_to_cart","view_cart","preview_order","place_order","track_order","cancel_order"].map(t=>"<span>"+t+"</span>").join("");$("#mcp-url").value=location.origin+"/mcp";setupCities();if(token)refresh().then(afterLogin).catch(clearAccount);else if(pendingInvite){tab("groups");authMode(true);openAuth()}
setInterval(async()=>{if(token&&!busy){try{const c=await api("/api/cart");if(!cart||c.revision!==cart.revision)renderCart(c)}catch(e){}}},8000);
try{
 const h=Number(new Intl.DateTimeFormat("en-IN",{timeZone:"Asia/Kolkata",hour:"numeric",hourCycle:"h23"}).format(new Date()));
 const b=$("[data-prompt='Find me a light Jain lunch']");
 if(b){const meal=h<11?"breakfast":h<16?"lunch":h<20?"snack":"dinner";b.dataset.prompt="Find me a light Jain "+meal;b.querySelector("small").textContent="Fresh "+meal+" ideas";b.onclick=()=>send(b.dataset.prompt)}
}catch(e){}

// Reset links contain a fragment so they do not enter HTTP request logs.
const incomingReset=new URLSearchParams(location.hash.slice(1)).get("reset");
if(pendingInvite)history.replaceState(null,"",location.pathname+location.search);
if(incomingReset){
 history.replaceState(null,"",location.pathname+location.search);
 showRecovery(incomingReset);
}

function groupMessage(s){$("#group-feedback").textContent=s}
async function loadGroups(){if(!token)return;try{const gs=await api("/api/groups");$("#group-list").innerHTML=gs.length?gs.map(g=>'<button class="secondary group-selector" data-group="'+esc(g.id)+'">'+esc(g.title)+' · '+esc(g.status)+'</button>').join(""):'<p class="muted">No groups yet.</p>';$$("[data-group]").forEach(b=>b.onclick=()=>openGroup(b.dataset.group));if(selectedGroup)renderGroup(await api("/api/groups/"+selectedGroup))}catch(e){groupMessage(e.message)}}
function renderGroup(g){selectedGroup=g.id;$("#group-detail").classList.remove("hidden");$("#group-title").textContent=g.title;$("#group-status").textContent=g.status;$("#group-meta").textContent=g.city+" · "+g.participants+" participant(s) · "+rupee(g.total)+" total";$("#group-items").innerHTML=g.items.length?g.items.map(x=>'<div class="group-line"><div><b>'+esc(x.dish.name)+'</b><small>'+esc(x.contributor)+' · '+x.quantity+' × '+rupee(x.dish.price)+'</small></div><b>'+rupee(x.subtotal)+'</b>'+(x.mine&&g.status==="OPEN"?'<button class="secondary" data-group-remove="'+esc(x.dish.id)+'">Remove</button>':'')+'</div>').join(""):'<p class="muted">No contributions yet.</p>';$("#group-edit").classList.toggle("hidden",g.status!=="OPEN");$("#group-host").classList.toggle("hidden",!g.owner||g.status!=="OPEN");$$("[data-group-remove]").forEach(b=>b.onclick=()=>setGroupItem(b.dataset.groupRemove,0))}
async function openGroup(id){selectedGroup=id;$("#group-catalogue").textContent="";groupMessage("");try{renderGroup(await api("/api/groups/"+id));clearInterval(groupPoll);groupPoll=setInterval(async()=>{if(!token||!selectedGroup||$("#groups").classList.contains("hidden"))return;try{renderGroup(await api("/api/groups/"+selectedGroup))}catch(e){}},5000)}catch(e){groupMessage(e.message)}}
async function joinGroup(code){try{const raw=code.includes("#group=")?new URLSearchParams(code.split("#")[1]).get("group"):code.trim();const g=await api("/api/groups/join","POST",{invite:raw});await loadGroups();await openGroup(g.id);toast("Joined "+g.title)}catch(e){toast(e.message)}}
$("#group-create").onsubmit=async e=>{e.preventDefault();if(!token)return openAuth();try{const r=await api("/api/groups","POST",{title:e.target.elements.title.value});$("#invite-url").value=location.origin+"/#group="+r.invite;$("#group-invite").classList.remove("hidden");await loadGroups();await openGroup(r.group.id)}catch(err){toast(err.message)}};
$("#copy-invite").onclick=async()=>{try{await navigator.clipboard.writeText($("#invite-url").value);toast("Invite link copied")}catch(e){$("#invite-url").select();toast("Copy the selected link manually.")}};
$("#group-join").onsubmit=e=>{e.preventDefault();if(!token)return openAuth();joinGroup(e.target.elements.invite.value);e.target.reset()};
$("#group-search").onsubmit=async e=>{e.preventDefault();try{const ds=await api("/api/groups/"+selectedGroup+"/catalogue?query="+encodeURIComponent(e.target.elements.query.value));$("#group-catalogue").innerHTML=ds.length?ds.map(d=>'<div class="group-line"><div><b>'+esc(d.name)+'</b><small>'+esc(d.restaurant_name)+' · '+rupee(d.price)+' · '+d.eta_minutes+' min</small></div><input class="group-qty" aria-label="Quantity for '+esc(d.name)+'" type="number" min="1" max="50" value="1"><button class="secondary" data-group-add="'+esc(d.id)+'">Set quantity</button></div>').join(""):'<p class="muted">No dishes fit both profiles and the remaining budget.</p>';$$("[data-group-add]").forEach(b=>b.onclick=()=>setGroupItem(b.dataset.groupAdd,Number(b.previousElementSibling.value)))}catch(err){groupMessage(err.message)}};
async function setGroupItem(id,q){try{if(!Number.isInteger(q)||q<0||q>50)return groupMessage("Choose a quantity from 1 to 50.");renderGroup(await api("/api/groups/"+selectedGroup+"/items","POST",{dish_id:id,quantity:q}));groupMessage("Contribution saved.")}catch(e){groupMessage(e.message)}}
$("#group-import").onclick=async()=>{if(!confirm("Import all contributions into your cart? You will still need to approve checkout."))return;try{renderGroup(await api("/api/groups/"+selectedGroup+"/import","POST"));await refresh();await loadGroups();tab("chat");send("preview")}catch(e){groupMessage(e.message)}};
$("#group-close").onclick=async()=>{if(!confirm("Close this group's invitation?"))return;try{renderGroup(await api("/api/groups/"+selectedGroup+"/close","POST"));await loadGroups()}catch(e){groupMessage(e.message)}};
