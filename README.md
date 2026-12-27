# Twiggy Genie 🍽️

**A safe, conversational food-ordering agent built with FastAPI, PostgreSQL and the Model Context Protocol (MCP).**

[![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-Backend-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-Database-4169E1?logo=postgresql&logoColor=white)](https://www.postgresql.org/)
[![MCP](https://img.shields.io/badge/MCP-8%20typed%20tools-222222)](#mcp-integration-m3)
[![Evaluation](https://img.shields.io/badge/Evaluation-97.5%25-success)](#evaluation-results-m6)

Built for **India AI Open — Round 2, AI Engineer (Build)**.

Twiggy Genie understands natural-language food requests, searches the evaluator-provided restaurant catalogue, builds constraint-aware carts and places simulated orders only after explicit confirmation. Its web interface, Genie agent and external MCP clients use the same authenticated commerce and safety layer.

> **120 restaurants · 3,000 dish records · 6 cities · 8 MCP tools · 40 evaluation intents**  
> **39/40 evaluator intents passed · 0 observed constraint violations · 26/26 security checks passed**

**Repository:** [its-aniket30/twiggy-genie](https://github.com/its-aniket30/twiggy-genie)  
**Deployment:** Render Docker configuration with Neon PostgreSQL is included; use the service URL generated after deployment.  
**Demo scope:** Synthetic catalogue and accelerated delivery simulation. No real food delivery, payment processing or charges.

## Contents

- [Requirements coverage](#requirements-coverage)
- [Quick start](#quick-start)
- [Demo walkthrough](#demo-walkthrough)
- [MCP integration (M3)](#mcp-integration-m3)
- [Architecture and guardrails](#architecture-and-guardrails)
- [Evaluation results (M6)](#evaluation-results-m6)
- [Deployment](#deployment)
- [Repository structure](#repository-structure)
- [Limitations](#limitations)

## Requirements coverage

| ID | Evaluator requirement | Implementation and evidence |
|---|---|---|
| M1 | Authentication and profile | Sign-up, login, address/coordinates, veg/non-veg/Jain diet, allergens and default budget. Per-user bearer tokens isolate carts and orders. Registration and order persistence verified in PostgreSQL. |
| M2 | Commerce API | Search by cuisine, diet, dish price, restaurant rating, delivery ETA, spice and allergens; menu, cart, checkout, cancellation and five-stage delivery simulator. Closed restaurants rejected. Security and bonus tests passed. |
| M3 | MCP server | Eight typed input/output tools, Streamable HTTP, per-user authorization and expiring, single-use preview confirmation IDs. Verified with official MCP Inspector locally: eight tools listed, search executed and invalid order confirmation rejected. SDK security suite passed. |
| M4 | Genie agent | Natural-language search, multi-turn quantity and dish edits, clarification when ambiguous, catalogue-verified alternatives, cart preview and explicit approval. Multi-turn agent suite passed. |
| M5 | Code-level guardrails | Diet/allergen restrictions, server-priced cart, budget, closed-restaurant checks, prompt-injection exclusion and extra confirmation above ₹2,000. 26 security/contract checks passed; zero observed violations in the 40-case evaluation. |
| M6 | End-to-end evaluations | All 40 supplied intents evaluated, exceeding the 25-intent minimum. Task success, violations, tool calls, latency and model cost reported below and in `eval_results_postgres.json`. |
| G1 | Streaming and trace | SSE-based reply streaming, readable tool-call activity and live cart updates. |
| G2 | Preference memory | Personal favorites derived from past non-cancelled orders, revalidated against current availability and dietary constraints. |
| G3 | Live order tracking | SSE updates in the chat and tracking panel; full lifecycle verified in bonus integration tests. |
| Bonus | Voice input/output | Browser speech recognition and speech synthesis, with language selection; manually tested by the developer. |
| Bonus | Hinglish | Hinglish intents and follow-up constraints supported; common Hindi-script commands normalized. Hinglish covered by bonus tests. |
| Bonus | Shared group orders | Authenticated invitation links, member contributions, safety checks and host-only import/checkout. Bonus integration tests passed. |
| Bonus | Contextual suggestions | Time-of-day meal recommendations tested; weather-based recommendations are not implemented. |

## Quick start

### Prerequisites

- Python 3.12 and Git
- Chrome or another compatible browser; microphone permission for voice input
- PostgreSQL connection string for the PostgreSQL backend (optional for a local SQLite demo)
- Node.js/npm only if you want to launch MCP Inspector

### 1. Clone and install

In Windows PowerShell:

```powershell
git clone https://github.com/its-aniket30/twiggy-genie.git
cd twiggy-genie
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
```

On macOS/Linux, use `python3.12 -m venv .venv`, `source .venv/bin/activate`, `python -m pip install -r requirements.txt` and `cp .env.example .env` instead. If you already have a virtual environment, activate it and use `python` directly.

### 2. Configure the database

**Option A — SQLite (fast local demo, no cloud credentials):** set these values in `.env`:

```dotenv
DB_BACKEND=sqlite
ENABLE_EVAL_TOKEN=true
GEMINI_API_KEY=
RESET_EMAIL_MODE=disabled
```

SQLite creates its local state at startup. The original JSON catalogue is bundled in `data/`.

**Option B — PostgreSQL / Neon (recommended for deployment):** create a PostgreSQL database and set these variables in `.env`:

```dotenv
DB_BACKEND=postgresql
DATABASE_URL=YOUR_POSTGRESQL_CONNECTION_STRING
ENABLE_EVAL_TOKEN=true
GEMINI_API_KEY=
RESET_EMAIL_MODE=disabled
SIM_TIME_SCALE=1
```

Replace the placeholder with your own full PostgreSQL URI, including the provider-required SSL settings. Never commit or share the actual URI. For a new database, initialize and verify the schema before starting the server:

```powershell
.\.venv\Scripts\python.exe -m app.database
.\.venv\Scripts\python.exe -m scripts.import_dataset
.\.venv\Scripts\python.exe -m scripts.create_app_tables
.\.venv\Scripts\python.exe -c "from app import store; print(store.database_backend())"
```

Expected backend: `postgresql`. Import the original catalogue before creating application tables. For an already initialized database, verify the connection and reuse the existing data. Use a separate database for tests rather than your live user database.

### 3. Start the application

```powershell
.\.venv\Scripts\python.exe run.py
```

Keep the backend terminal running while using the web application or MCP client. Open these endpoints manually if your browser does not open automatically:

| Endpoint | Purpose |
|---|---|
| <http://127.0.0.1:8000/> | Web application & Genie chat |
| <http://127.0.0.1:8000/docs> | Interactive OpenAPI documentation |
| <http://127.0.0.1:8000/health> | Health and catalogue counts |
| <http://127.0.0.1:8000/mcp> | Streamable HTTP MCP endpoint (use an MCP client, not as a regular page) |

No Gemini API key is necessary. The deterministic agent works without model-provider calls. Optional Gemini planning is configured with `GEMINI_API_KEY` and `GEMINI_MODEL`; the model cannot bypass the commerce guardrails.

## Demo walkthrough

1. **Create an account.** Save the one-time recovery codes privately, then configure your delivery city, address, diet, allergens and budget in Food profile.
2. **Start a food request.** Try `Find me spicy vegetarian food under ₹300, no peanuts, within 30 minutes.` Genie searches available dishes respecting the profile. A valid match produces a preview; if a match is unavailable, Genie explains the issue or offers verified alternatives.
3. **Continue naturally.** Try `make it two` or `swap it for something less spicy`. Cart changes are validated and carried through the conversation. If a request is genuinely ambiguous, Genie asks a clarifying question.
4. **Approve the order.** Review exact items, total, estimated delivery and address, then reply `yes`. If the total exceeds ₹2,000, a second explicit approval is required.
5. **Track delivery.** The simulated order progresses through:

   `PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED`

6. **Try the bonus features.** Use the microphone for speech-to-text, enable spoken replies, try `300 rupaye ke andar kuch teekha khana chahiye`, ask `reorder my usual` or `what should I eat right now?`, or invite a friend from Group orders. The host reviews and confirms the combined cart; joining or adding group items does not place an order.

Try a non-vegetarian request with a non-vegetarian profile. A request cannot silently override a saved vegetarian or Jain restriction. If an exact dish is not present in the evaluator's catalogue, the agent must not invent it.

## MCP integration (M3)

Genie calls the same typed MCP tools exposed to external assistants. Each tool is authenticated by the user's bearer token, never by a caller-supplied `user_id`.

| Tool | Main inputs | Output |
|---|---|---|
| `search_restaurants` | `query`, `cuisine`, `city`, `veg_type`, `diet`, `jain_friendly`, `max_price`, `min_rating`, `max_delivery_minutes`, spice bounds, `allergens`, `limit` | Matching restaurants and available dishes |
| `get_menu` | `restaurant_id` | Restaurant with menu and ETA |
| `add_to_cart` | `dish_id`, `quantity`, `operation`, `replace_dish_id`, `max_total`, `reset_cart`, `constraints` | Updated cart |
| `view_cart` | None | Current user's cart |
| `preview_order` | None | Cart preview, `confirmation_id`, `expires_at`, warnings |
| `place_order` | `confirmation_id`, `confirm_high_value` | Confirmed order |
| `track_order` | `order_id` | Current order status and timeline |
| `cancel_order` | `order_id` | Cancelled order (before preparation) |

The SDK publishes typed input and output schemas; inspect them in the client for the complete contract.

### Connect MCP Inspector

1. Start the Python backend in one terminal.
2. In the web application, sign in and open **Connect MCP** to obtain your personalized MCP endpoint and bearer configuration. Alternatively, use an isolated evaluator profile as shown below.
3. In another terminal with Node.js installed, run:

   ```powershell
   npx @modelcontextprotocol/inspector
   ```

4. Add a server named `Twiggy Genie` using **Streamable HTTP**, URL `http://127.0.0.1:8000/mcp`, and header `Authorization: Bearer YOUR_TOKEN`. Connect and open **Tools**. There should be eight tools.
5. Select `search_restaurants`, use the JSON input mode and execute with a profile-compatible request, for example:

   ```json
   {
     "city": "Pune",
     "veg_type": "veg",
     "max_price": 500,
     "limit": 3
   }
   ```

6. To demonstrate the checkout guard, call `place_order` with an invalid confirmation ID:

   ```json
   {"confirmation_id": "invalid-test-id", "confirm_high_value": false}
   ```

   Expected tool error: `Missing, expired or already-used confirmation. Preview again.` No order is created. An MCP protocol message may show transport OK while the tool correctly refuses the operation.
7. For a successful test on a dedicated test profile, select a compatible dish ID from search/menu, call `add_to_cart`, then `preview_order`. Review the preview with the user before invoking `place_order` with its fresh confirmation ID. Confirm a second time for totals above ₹2,000. Use `track_order` with the returned order ID.

**Manual verification completed locally:** Inspector connected via Streamable HTTP, listed all eight tools, returned a successful `search_restaurants` result and rejected `place_order` with an invalid confirmation. The full authenticated tool contract is also exercised by `scripts/security_test.py` using the real MCP Python SDK.

### Evaluator tokens and Cursor configuration

With `ENABLE_EVAL_TOKEN=true`, generate a fresh isolated test profile:

```powershell
$body = @{diet="veg"; allergens=@("peanut"); city="Pune"; budget=500} | ConvertTo-Json
$token = (Invoke-RestMethod -Uri "http://127.0.0.1:8000/api/eval/token" -Method Post -ContentType "application/json" -Body $body).token
```

For Cursor or other Streamable HTTP clients, use the configuration below and substitute the private token locally:

```json
{
  "mcpServers": {
    "twiggy-genie": {
      "url": "http://127.0.0.1:8000/mcp",
      "headers": {"Authorization": "Bearer YOUR_TOKEN"}
    }
  }
}
```

Replace the origin with the deployed HTTPS origin for remote evaluation. This is bearer-token authentication, not OAuth. Do not share tokens or recovery codes. External assistants must obtain human approval before calling checkout; the API enforces confirmation IDs and high-value acknowledgement, but cannot independently prove a human approved an external client's request.

## Architecture and guardrails

```mermaid
flowchart TD
    User[Web app / voice / chat] -->|REST + SSE| Agent[Genie intent parser and conversation state]
    Agent -->|Authenticated MCP SDK| MCP[Streamable HTTP MCP]
    Client[External MCP client] -->|Bearer token| MCP
    User -->|Profile, cart, groups| API[FastAPI REST API]
    MCP --> Service[Commerce service + code-level policies]
    API --> Service
    Agent -. Optional bounded search planning .-> LLM[Gemini]
    Service --> Catalog[Original evaluator catalogue]
    Service --> Store[(PostgreSQL / SQLite)]
    Store --> Simulator[Order lifecycle simulator]
    Simulator -->|SSE| User
```

### Technology stack

| Layer | Technology |
|---|---|
| Frontend | HTML, CSS, JavaScript, Web Speech API |
| Backend | Python, FastAPI, Uvicorn, Pydantic |
| Agent | Deterministic intent parsing, conversation state, catalogue matching, optional Gemini planner |
| Tools | Official MCP Python SDK, Streamable HTTP, typed schemas |
| Persistence | PostgreSQL (Psycopg), Neon cloud database; SQLite local fallback |
| Real-time | Server-Sent Events (SSE) |
| Deployment | Docker, Render configuration, GitHub |

### Commerce and safety design

- **Authoritative catalogue:** restaurant/dish IDs, prices, cuisine, ratings, prep times, allergens and dietary labels come from the provided dataset. Closed or wrong-city restaurants are excluded and rejected at mutation/checkout time.
- **Delivery ETA:** preparation minutes + estimated travel minutes. Travel uses Haversine distance, a 1.2 road-distance multiplier and assumed speed of 25 km/h; city-centre coordinates are used if user coordinates are absent. Multi-item cart ETA assumes parallel preparation and uses the maximum item ETA.
- **User isolation:** authenticated identity determines profile, cart, confirmation, order and memory access. Cross-user reads, writes, confirmation use and cancellation are rejected.
- **Policy validation:** diet, allergens, budget and additional request constraints are enforced server-side, not merely in a prompt. Unknown allergens fail closed. Follow-ups cannot silently discard restrictions. Failed cart writes roll back; PostgreSQL write transactions use an advisory lock to protect checkout and cart consistency.
- **Confirmation lifecycle:** `preview_order` issues a random, user-bound ID valid for five minutes. A fresh preview invalidates prior IDs. Checkout atomically revalidates ownership, expiry, unused state, cart revision, snapshot and current policy before consuming the ID and placing the order. Replay, stale and forged IDs fail. The Genie conversation requires explicit `yes` and a separate approval above ₹2,000.
- **Injection resistance:** restaurant description text is treated as untrusted and excluded from MCP results and agent planning, not executed as instructions.
- **Account protection:** salted scrypt passwords, hashed bearer tokens and single-use hashed recovery codes. Account recovery and password changes revoke sessions; optional email reset is disabled by default.
- **Group orders:** invitation-based membership, contributions scoped to each member, compatibility checks and host-only import. Imported items still require a normal, validated checkout preview and confirmation.

### Original evaluator dataset

| File | Records |
|---|---:|
| `data/restaurants.json` / `.csv` | 120 restaurants (`R001`–`R120`) |
| `data/dishes.json` / `.csv` | 3,000 dish records (`D0001`–`D3000`) |
| `data/intents.json` | 40 sample evaluation intents |

Supported cities: Bengaluru, Mumbai, Delhi, Hyderabad, Chennai and Pune. The original dataset and fixture IDs are preserved; no invented restaurants or dishes were added to improve the score. See [dataset documentation](data/README.md).

## Evaluation results (M6)

### Recorded PostgreSQL evaluation

**40 supplied intents**, end to end through the local FastAPI server and Genie agent, with authenticated MCP tool calls. Deterministic mode (no provider calls). Results are from the recorded PostgreSQL run, before the subsequent chat-quality updates; rerun the suite to measure the current commit and deployment independently.

| Metric | Recorded result |
|---|---:|
| Total sample intents | 40 |
| Passed | 39 |
| Failed | 1 |
| Task success | **97.5%** |
| Constraint violations | **0** |
| Orders placed after confirmation | 32 |
| Alternatives offered | 15 |
| Average tool calls per case | 5.47 |
| Mean accumulated chat request latency per case | 2,239.5 ms |
| LLM tokens | 0 |
| Model-provider cost | USD $0 (excludes hosting/database) |

**One known failure — Case 34:** a vegetarian, tree-nut-allergic user in Hyderabad requested a dessert under ₹150. The evaluator recorded `blocked` with `no matching cart or concrete alternative`. No safe matching catalogue option was found; the agent refused rather than fabricate availability or violate constraints. This is counted as a task failure, not a pass.

The evaluator creates isolated profiles, sends the provided intents through the actual chat API, inspects the cart and orders, validates dietary, allergen, budget and requested ETA constraints, selects offered alternatives, checks previews, explicitly confirms and verifies resulting orders. Expected outcomes are used for scoring, not passed into the agent as instructions.

**Raw report:** [eval_results_postgres.json](eval_results_postgres.json). The earlier [eval_results.json](eval_results.json) is retained as a separate baseline.

### Additional verification

| Suite / manual check | Recorded result |
|---|---|
| `scripts/security_test.py` | **26/26 passed**: authentication, schema contract, filters, injection exclusion, atomic cart failures, price authority, isolation, confirmation replay/staleness, delivery/cancellation, Jain and unknown allergens |
| `scripts/agent_test.py` | **All multi-turn checks passed**: quantity edits, substitutions, negative/positive confirmations, usual-order memory, high-value confirmation |
| `scripts/bonus_test.py` | **17/17 passed**: private invitations, shared cart contributions, host approval, SSE lifecycle, Hinglish, time-of-day recommendations, persistent extra dietary restrictions |
| MCP Inspector | Local connection, tools list, successful search and invalid confirmation rejection verified manually |
| Voice input and output | Manually working in the developer's browser; device/browser dependent |
| `scripts/chat_quality_test.py` | Additional regression script for catalogue matching, alternatives and Hindi handling; run against the current build |

These are observed local results, not a claim of perfect safety, a hidden-test score or a verified cloud deployment.

### Reproduce the evaluation

Start a server with an isolated database, `ENABLE_EVAL_TOKEN=true` and no Gemini API key. For SQLite testing in PowerShell, set `$env:DB_BACKEND="sqlite"` and `$env:DATABASE_PATH="$env:TEMP/twiggy-eval.db"` in the server terminal. For PostgreSQL testing, use a separate initialized PostgreSQL database. In a second terminal with the virtual environment active:

```powershell
python scripts/security_test.py --base-url http://127.0.0.1:8000
python scripts/agent_test.py --base-url http://127.0.0.1:8000
python scripts/bonus_test.py --base-url http://127.0.0.1:8000
python scripts/evaluate.py --base-url http://127.0.0.1:8000 --limit 40 --output eval_results_retest.json
```

For the optional local unit suite, use SQLite with separate test state and run `python -m unittest discover -s tests -v`. Optional browser smoke: install Playwright and Chromium, then run `python scripts/browser_smoke.py`. For remote verification substitute the service's HTTPS origin in the `--base-url` arguments. Keep the recorded PostgreSQL report separate from new runs; update the table when reporting newer measured results.

## Deployment

The repository includes `Dockerfile`, `compose.yaml` and `render.yaml`. The intended cloud setup is a single Render Docker web service with persistent state in Neon PostgreSQL, rather than relying on a cloud container's ephemeral filesystem.

1. In the target PostgreSQL/Neon database, run the initialization scripts in [Quick start](#quick-start) once using the correct connection string.
2. Connect this GitHub repository and `main` branch to Render using the supplied blueprint. Review the plan, region and any applicable provider charges before provisioning.
3. Set `DB_BACKEND=postgresql` and securely supply `DATABASE_URL` in service environment variables. Use `ENABLE_EVAL_TOKEN=true` for judging only; choose the desired optional model and reset-email settings. The web service must bind to `0.0.0.0` on its configured `PORT`.
4. After a successful build and startup, open the generated HTTPS URL and verify `/health`, login, cart preview, confirmed simulated order and SSE tracking. Recheck remote `/mcp` with a real client. Run the evaluation scripts against the hosted environment if required.
5. Publish the verified web URL and HTTPS MCP endpoint in the submission. Disable the public evaluation-token endpoint after judging and maintain private database backups.

**Deployment status:** the source has been pushed to GitHub and a Neon connection has been tested. A public Render URL and hosted MCP verification are not yet confirmed; no live URL is claimed here.

## Repository structure

```text
twiggy-genie/
├── app/
│   ├── main.py               # FastAPI, authentication, REST and SSE routes
│   ├── agent.py              # Genie multi-turn orchestration via MCP
│   ├── intent.py             # Intent extraction and optional model planning
│   ├── chat_support.py       # Catalogue-aware matching and alternatives
│   ├── hindi.py              # Hindi/Hinglish normalization
│   ├── mcp_server.py         # Eight typed, authenticated MCP tools
│   ├── models.py             # Pydantic request/response contracts
│   ├── store.py              # Commerce policies and persistence
│   ├── database.py           # PostgreSQL connection configuration
│   ├── postgres_adapter.py   # Transactional PostgreSQL adapter
│   ├── groups.py             # Shared group ordering
│   └── password_mail.py      # Optional password reset mail
├── data/                     # Original evaluator JSON/CSV files
├── web/                      # HTML, CSS and JavaScript UI
├── scripts/                  # Database bootstrap, test and evaluation scripts
├── tests/                    # Unit tests
├── eval_results.json         # Baseline evaluation report
├── eval_results_postgres.json# Recorded PostgreSQL evaluation report
├── requirements.txt
├── .env.example              # Environment template (no live secrets)
├── Dockerfile
├── compose.yaml
├── render.yaml
└── run.py                    # Local entry point
```

## Limitations

- Availability, ratings, allergen declarations and delivery behavior are based on a synthetic evaluator catalogue. They do not certify real kitchen safety or allergen cross-contact.
- Recommendations are constrained by the available catalogue and the selected user's city, diet, allergy and budget. Some requests cannot be fulfilled safely; missing dishes or restaurants must not be fabricated.
- Hindi/Hinglish support covers recognized command patterns; it is not an unrestricted multilingual assistant. Browser speech support and permissions vary. Weather recommendations are deliberately out of scope; time-of-day recommendations are implemented.
- Measured latency depends on the machine, database connection and network. Zero model-provider cost does not mean hosting is free. Optional Gemini, email delivery, remote hosted MCP and performance at larger scale require separate verification.
- The simulator is not a real logistics service or payment gateway. The tested PostgreSQL implementation serializes application writes; horizontal scaling requires additional load testing, operational monitoring, backups and rate-limit review.

---

**Developer:** Aniket Gonjari — [GitHub](https://github.com/its-aniket30)

*Built with human-in-the-loop confirmation, catalogue-grounded recommendations and safety checks enforced in code.*
