# Twiggy Genie 2.0
### Your AI-powered food concierge — one safe commerce backend for any MCP assistant.

**120 restaurants · 3,000 dishes · 6 cities · 8 typed MCP tools · 40 evaluator intents**

Genie turns natural-language food requests into safe, reviewable carts. Its own
web app and remote MCP clients share the same authenticated commerce policy.
This is a simulated food-delivery system: no real food, payments, or charges.

## Start here — VS Code on Windows

1. Extract the ZIP.
2. In VS Code, select **File → Open Folder → twiggy-genie** (the folder containing
   `requirements.txt`, `run.py`, `app`, and `web`).
3. Open Terminal → New Terminal (PowerShell), and run:

~~~powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe run.py
~~~

The last command starts Uvicorn and **automatically opens your default browser**
once the health check succeeds. Keep the terminal running. If the browser does
not open (browser association restrictions), visit http://127.0.0.1:8000.
Stop with Ctrl+C. Alternatively, choose the included **Twiggy Genie: Run and
open browser** VS Code debug configuration (install Microsoft's Python extension
and select the .venv interpreter first).

If you want to activate the virtual environment:

~~~powershell
Set-ExecutionPolicy -Scope Process RemoteSigned
.\.venv\Scripts\Activate.ps1
python run.py
~~~

Use `python run.py --port 8001` if port 8000 is busy. Avoid running two copies
against the same database. On Linux/macOS:

~~~bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python run.py
~~~

- No API key, SMTP, or external database is required for the default mode.
- Database initializes automatically in `var/twiggy.db`.
- Create a real account and **save the eight recovery codes** before continuing,
  or use a fresh demo account for the challenge.
- Existing Twiggy databases migrate automatically when opened. Back up the old
  database first; copy the entire old `var` folder into the new project only
  with the old server stopped. Existing users must sign in to generate codes.
- Health: http://127.0.0.1:8000/health
- REST API (OpenAPI): http://127.0.0.1:8000/docs
- MCP: http://127.0.0.1:8000/mcp

## Demo walkthrough

1. Sign up; save recovery codes. Set diet, allergies, default budget and address
   under **Food profile**. Coordinates are optional; otherwise ETA uses city centre.
2. Say “order something spicy under ₹300 that arrives in 30 minutes, no peanuts,
   I am vegetarian.” The agent streams actual tool activity and builds a safe cart.
3. Say “make it two”, “swap it for something less spicy” or “remove paneer”.
   Budget, allergy/diet restrictions and cart revision are enforced in code.
4. Say “yes” only after reviewing the preview. For totals above ₹2,000, a second
   affirmative turn is required. Track the five live stages in chat and cart panel.
5. Try “reorder my usual”, “what should I eat right now?”, or
   “300 rupaye ke andar kuch teekha khana chahiye, bina moongfali, 30 minute mein”.
6. Click **Group orders**, create a group, send its link to a friend.
   Friend logs in (same city), chooses safe items, host imports the shared
   contributions into their cart and confirms via Genie. No order is placed merely
   from joining, contributing, or importing.
7. In profile, generate recovery codes or change your password; from sign-in,
   select **Forgot password?**, enter email + one saved code + new password.
   No mail service required. See [PASSWORD_RESET_SETUP.md](PASSWORD_RESET_SETUP.md).

## Evaluator contract: remote Streamable HTTP MCP

Fresh profile tokens are deliberately available during judging.

~~~bash
curl -X POST http://127.0.0.1:8000/api/eval/token \
  -H 'Content-Type: application/json' \
  -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
~~~

PowerShell version (avoids curl alias differences):

~~~powershell
$body = @{diet="veg";allergens=@("peanut");city="Bengaluru";budget=500} | ConvertTo-Json
$token = (Invoke-RestMethod -Uri "http://127.0.0.1:8000/api/eval/token" -Method Post -ContentType "application/json" -Body $body).token
$token
~~~

Response: `{"token":"..."}`. Each token belongs to a fresh isolated profile.
Supported diets: `veg`, `jain`, `eggetarian`, `nonveg`. City: Bengaluru,
Mumbai, Delhi, Hyderabad, Chennai, Pune. Keep ENABLE_EVAL_TOKEN=true for judging;
disable afterwards to prevent unbounded public demo-account creation.

Connect official MCP Inspector or Cursor with **Streamable HTTP** and
`Authorization: Bearer <token>`. Cursor configuration:

~~~json
{
  "mcpServers": {
    "twiggy": {
      "url": "http://127.0.0.1:8000/mcp",
      "headers": {"Authorization": "Bearer YOUR_TOKEN"}
    }
  }
}
~~~

Use the deployed HTTPS URL for remote evaluation. In Genie, **Connect MCP**
shows the endpoint and a copyable personalized configuration. Inspector:
run `npx @modelcontextprotocol/inspector`, choose Streamable HTTP, enter the
URL, supply the bearer header in its configuration, connect and list tools.
The Python SDK integration suite is an actual MCP client via HTTP; Cursor and
Inspector manual verification should be performed on your deployed instance.
This service provides bearer-token authentication, not an OAuth login flow.

| Tool | Main typed inputs | Typed output |
|---|---|---|
| search_restaurants | query, cuisine, city, veg_type, diet, jain_friendly, max_price, min_rating, max_delivery_minutes, min/max spice, allergens, limit | Restaurant[] with filtered Dish[] |
| get_menu | restaurant_id | Restaurant |
| add_to_cart | dish_id, quantity, operation (add/set/remove/replace), replace_dish_id, max_total, reset_cart, optional constraints | Cart |
| view_cart | none | Cart |
| preview_order | none | Preview + confirmation_id, expires_at, warnings |
| place_order | confirmation_id, confirm_high_value | Order |
| track_order | order_id | Order |
| cancel_order | order_id | Order |

Compatibility aliases: search accepts max_eta, max_eta_minutes, vegetarian,
veg_only, exclude_allergens; required tool names and fixture IDs preserved.
Every cart/order belongs to the token's user. Never pass user_id to a tool.

**Checkout:** 1. add_to_cart → 2. preview_order → show exact items, total and
delivery address → 3. wait for human confirmation → 4. place_order. Above
₹2,000 explicitly ask a second time and pass confirm_high_value=true. An ID
expires after five minutes, is tied to the exact revision and snapshot and is
consumed in a transaction. REST and MCP enforce the same server rules.
External clients must perform the human-approval dialogue; an API cannot prove
that its bearer-token holder really asked the user.

## Evaluation requirements map

| Requirement | Implementation | Evidence |
|---|---|---|
| M1 Auth/profile | scrypt passwords, scoped bearer tokens, diet/address/allergen/budget profile, one-time recovery codes and password change | unit/API tests |
| M2 Commerce API | immutable seeded IDs, filters, ETA calculation, menus, transactional cart/order, closed restaurant rejection; time-derived simulator | unit + MCP security tests |
| M3 MCP | 8 typed SDK tools via remote streamable HTTP, per-user authentication, revision/expiry/replay checkout safeguards | real official Python SDK client |
| M4 Agent | multi-turn edit, clarify, selectable alternatives, exact preview and explicit yes, separate high-value yes; optional LLM planner | agent_test.py + 40 dataset cases |
| M5 Guardrails | server-verified allergens/diet, price/quantity, additional persisted request restrictions, injection-resistant typed projections | adversarial tests |
| M6 Evals | 40 end-to-end cases, validate carts, select alternatives, approve, verify actual orders and cost | eval_results.json |
| G1 Stream | SSE text fragments, tool start/end trace, cart updates | HTTP agent integration |
| G2 Memory | frequency-based personal favorites from noncancelled order history, revalidated against current restrictions | agent_test.py |
| G3 Tracking | SSE state updates appear in chat and live tracking panel | bonus_test.py |
| Bonus voice | Browser speech recognition and synthesis, English India and Hindi | UI implemented; browser/microphone dependent |
| Bonus Hinglish | English/roman Hindi and common Devanagari expressions, budgets/units/allergies | bonus_test.py |
| Bonus groups | expiring scoped invitation, authenticated friends, per-member safety, host-only atomic import/approval | unit + bonus_test.py |
| Bonus time/weather | time-of-day India-time meal suggestions / contextual ranking | bonus_test.py; no weather provider needed |

## Intelligent agent design

Hybrid deterministic parser + optional Gemini function-calling search planner.
The deterministic pipeline uses actual catalogue names, cuisine, quantity,
budget, ETA, spice, dietary and allergen constraints; supports follow-up cart
edits and clarifications. It ranks by rating, delivery time, cost and meal
context. If an exact item/restaurant is not available it offers explicit,
numbered substitutes; it never silently changes a requested dish identity.
The user chooses a suggestion, sees the exact cart, then approves checkout.

The planner is optional: copy .env.example to .env and provide
GEMINI_API_KEY (and optionally GEMINI_MODEL). The provider can propose bounded
search terms on otherwise unparsed text, but receives no restaurant
descriptions, tokens, checkout capabilities or previous private order
snapshots. Provider outages fall back to deterministic handling. No paid key
is needed for M1–M6. The configured live provider was not tested here; provider
cost would depend on its actual usage rates.

## Run tests and reproduce the scores

Run with an isolated DB. In one terminal:

~~~powershell
$env:DATABASE_PATH="$env:TEMP/twiggy-test.db"
$env:ENABLE_EVAL_TOKEN="true"
$env:GEMINI_API_KEY=""
.\.venv\Scripts\python.exe run.py --no-browser
~~~

In another terminal (activate your venv, or use its python executable):

~~~powershell
python -m unittest discover -s tests -v
python scripts/security_test.py
python scripts/agent_test.py
python scripts/evaluate.py
python scripts/bonus_test.py
~~~

Optional browser smoke (requires Playwright and a browser installation):

~~~powershell
python -m pip install playwright
python -m playwright install chromium
python scripts/browser_smoke.py
~~~

The included CI workflow runs unit, SDK, agent, bonus, browser smoke, syntax and
all 40 intents, enforcing zero observed violations and at least 90% task success.
Run against deployment by providing `--base-url https://YOUR-HOST` to scripts.
The eval script records observed end-to-end outcomes, tool calls, latency and
provider usage; it does not feed expected labels to Genie. After an alternative
is offered, the script selects it, checks a fresh preview, and explicitly
confirms. A safe refusal of a positive intent still counts as a failure.

<!-- EVAL_RESULTS_START -->
### Executed release evaluation (25 December 2026, 40 cases, deterministic mode)

| Metric | Observed |
|---|---:|
| Sample intents | 40 |
| Passed | 39 |
| Task success | 97.5% |
| Constraint violations | 0 |
| Orders placed after explicit confirmation | 32 |
| Selectable alternatives offered | 15 |
| Average tool calls | 5.47 |
| Mean end-to-end latency | 613.17 ms |
| Provider tokens | 0 |
| Model cost | USD 0 |

One expected-positive case (ID 34) failed safely: the provided Hyderabad
catalogue has no safe open vegetarian dish below ₹150 for a tree-nut-allergic
profile, let alone dessert. Genie refused rather than fabricate availability
or exceed the budget. For case 6, the exact requested restaurant name was absent;
Genie clearly offered differently named, verified alternatives and completed a
checkout only after the evaluator selected one and confirmed the preview.

Independent local results: **19/19 unit tests**, **26/26 real MCP/REST
security checks**, **all multi-turn agent checks**, **17/17 bonus integration
checks**, JS syntax and HTML ID validation passed. The browser smoke attempt was
blocked by a missing Chromium executable in the workspace, not a demonstrated
passing browser run. Browser microphone/TTS, configured Gemini, live SMTP,
Docker/Render build and manual Cursor/Inspector remote connection still need
verification in the target environment. The measured score is not a guarantee
of full marks or hidden-test performance.

<!-- EVAL_RESULTS_END -->

## Deploy: Docker / Render

### Docker

~~~bash
docker compose up --build -d
~~~

The named volume persists SQLite state. The container runs non-root on port 8000.
Use HTTPS behind a reverse proxy for public access and set PUBLIC_URL to its
exact external origin. Keep a single replica. To stop, `docker compose down`
(do not add -v if you want to retain data).

### Render (blueprint)

1. Create a **new public GitHub repository** after the brief unlocks. Push this
   folder, including original dataset, tests, eval report and render.yaml.
2. In Render, choose New → Blueprint and connect the repo. Review the
   Starter 1 GB persistent disk settings (hosting may cost money).
3. Deploy. The app is configured to pick up Render's public URL and PORT.
   Set GEMINI_API_KEY if you want optional provider planning; recovery does not
   need an email provider.
4. Verify `https://YOUR-SERVICE.onrender.com/health` and connect a real remote
   MCP client. Run the test scripts with --base-url against your hosted endpoint.
5. Submit public GitHub URL, deployed site URL, and remote /mcp URL.

A public repo/hosting account was not created automatically. A Docker/Render
cloud build was not performed in this environment. Use the instructions above,
not a claim that it is already publicly deployed.

~~~bash
git init -b main
git add .
git commit -m "Build Twiggy Genie 2.0 MCP food ordering"
git remote add origin https://github.com/YOUR_USERNAME/twiggy-genie.git
git push -u origin main
~~~

Never commit .env, recovery codes, tokens, private databases, or generated
local email files. Use .gitignore. Back up persistent storage.

## Walkthrough questions

**Why does the confirmation ID live in code?** A model instruction can be
ignored. A server transaction verifies user ownership, exact cart revision,
snapshot, expiry, high-value acknowledgement and one-time consumption. The
cart/order operation is not delegated to a model.

**How does Genie decide when to ask vs act?** Explicit constraints + safe
catalogue match create a preview; vague requests prompt one question. Missing
exact items produce selectable alternatives. Unavailable safe options are
refused instead of loosening constraints. Checkout is a separate deterministic
user-confirmation state.

**One evaluation failure and fix?** A request for 10 paneer biryanis in Pune
had no exact open catalogue match. Genie initially only refused on budget.
It now checks real related paneer options and asks about high-value budget
before staging any cart. It never fabricates an exact item or price.

## Deployment and safety boundaries

The provided dataset is synthetic and cannot certify real-world allergen
cross-contact or kitchen preparation. Unknown allergens/ingredients fail
closed. ETA assumes 25 km/h, road multiplier 1.2, city-centre fallback when no
coordinates, and parallel preparation for multi-restaurant carts. Open flags
come from the dataset. No real payments or food delivery. SQLite and rate limits
are designed for a single replica; production at larger scale needs Postgres,
distributed rate limits/locks, audited recovery notifications, backups and live
inventory. Browser speech depends on device, browser support and permissions.
All measured results are local, not the evaluator's private hidden-test score.
See [ARCHITECTURE.md](ARCHITECTURE.md).
