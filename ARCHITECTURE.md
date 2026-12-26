# Twiggy Genie 2.0 — Engineering architecture

## Topology

One FastAPI process serves the HTML/CSS/JS UI, typed Commerce REST API,
official SDK MCP Streamable HTTP and server-sent events. Genie uses the same
MCP tools through a real loopback HTTP connection authenticated with the user's
bearer token. No privileged alternative path for agent checkout.

~~~mermaid
flowchart TD
    Web[Web UI] -->|HTTPS SSE| Genie[Genie intent parser and state machine]
    Genie -->|MCP SDK with user bearer| MCP[Streamable HTTP MCP]
    Other[Cursor / Inspector / other assistant] -->|Bearer| MCP
    MCP --> Policy[Commerce service and policy]
    Web -->|REST| API[Profile, account, group, commerce API]
    API --> Policy
    Genie -. optional bounded search plan .-> Model[Gemini function calling]
    Policy --> Data[Immutable catalogue JSON]
    Policy --> DB[(SQLite WAL)]
    DB --> Sim[Time-derived order simulator]
    Sim -->|SSE| Web
~~~

Deploy one worker/replica with a persistent disk. Read-only catalogue IDs are
preserved. The database migrates existing users by adding cart policy and new
tables at startup. For horizontally scaled production, move the transactional
state to Postgres and use a shared event bus/lock/rate limiter.

## Data model

| Table | Fields / responsibility |
|---|---|
| users | unique email, scrypt hash, profile JSON, revision, cart_limit, cart_policy |
| tokens | SHA-256 hashed random bearer, user FK, expiry |
| recovery_codes | SHA-256 digest of 128-bit recovery code, user FK, creation |
| password_resets | optional 15-min hashed email token, user FK, creation/expiry |
| account_rate | digest of normalized email, attempt bucket and operation |
| cart | user FK + dish id, quantity |
| confirmations | random ID, user FK, revision, snapshot, expiry, used |
| orders | order id, user FK, immutable cart snapshot, creation, cancelled |
| chats | user FK, JSON pending preview, high-value stage, clarifications, options, last order |
| groups | random id, owner FK, title, invitation hash, expiry, status |
| group_members | group FK + user FK, join time |
| group_items | group/member/dish tuple, quantity |

## Transaction and trust boundaries

- Prices, ratings, allergens, locations, diet labels and restaurant open flags
  come exclusively from the seed catalogue. All SQL is parameterized; cart
  and order operations are scoped to authenticated identity, not caller IDs.
- Restaurant descriptions are untrusted. They do not appear in MCP projection
  or model context. Frontend values are escaped or rendered as text.
- Every mutation, preview and checkout validates profile diet and allergens,
  restaurant open flag and city. Unknown allergens/ingredients fail closed.
  Additional cart-specific restrictions (diet, allergens, ETA) can only tighten
  the existing cart policy. Price limits cannot override the profile budget.
  Every failed cart mutation rolls back. Explicit new carts may reset a tighter
  per-cart price cap, never the profile. Genie carries restrictions through
  follow-ups; empty carts and profile edits clear the cart policy.
- ETA = preparation + ceil(1.2 × Haversine distance / 25 km/h × 60);
  coordinates default to city centre. Multi-restaurant ETA is the maximum
  item ETA (parallel assumption). Price is integer INR; no fabricated fees.
- Preview creates a random confirmation ID, exact serialized snapshot/address,
  revision and 300-second expiry, revoking earlier IDs. Place checks ownership,
  expiry, unused flag, cart revision, snapshot, current policy and high-value
  acknowledgement in the same BEGIN IMMEDIATE transaction that consumes the
  ID, inserts the order and clears cart. Confirmations cannot be forged or reused.
- Genie only places after an explicit affirmative response to an active
  preview. Over ₹2,000, it asks again and waits for a second affirmative turn.
  Unrelated new instructions revoke the pending approval. API and MCP enforce
  valid confirmation and explicit high-value flag; hostile external clients
  could claim consent, so they must implement their own human approval layer.
- Passwords use salted scrypt, constant-time comparison, opaque expiring hashed
  bearer tokens; recovery uses high-entropy 128-bit random codes, stored only
  as hashes. The raw codes are shown once at generation. A reset atomically
  consumes the code, changes password, invalidates every bearer token/pending
  order confirmation and clears chat state. Regeneration requires current
  password and replaces old codes. Current-password change also revokes
  sessions. Account + IP throttles mitigate guessing. The optional email flow
  uses 15-minute single-use hashed links, SMTP TLS, and generic request responses.
  No email/reset-code logs. HTTPS required publicly. No verified email until
  mail service actually configured; email is a unique login identifier.
- Group invites are 256-bit bearer capabilities stored as digests and expire
  after 24h. Joining requires authenticated user and same delivery city. Group
  data is only visible to members; not the host's address, email, or private
  orders. Contributing is scoped to one's own lines, validated by both profiles
  and host cart restrictions, member and host budgets. Host-only import
  revalidates every member/profile and all prices atomically, closes the group,
  and updates host cart revision. It never places an order. No group split
  payments. Host can close the invite/session. Guests cannot modify host
  private carts or orders.

## Genie conversation control

1. Normalize English/Hinglish/common Hindi phrases, resolve confirmation,
   decline, order status/cancel, cart/quantity edits.
2. Extract specific catalogue terms, cuisines, budget, eta, quantities,
   allergy/diet/spice constraints, and time-of-day cues. Ambiguous requests
   ask one clarifying question; partial constraints carry into response.
3. Optionally ask a Gemini function-calling planner to suggest bounded search
   text only. It cannot perform checkout or weaken programmatic constraints.
4. Search through MCP, rank filtered results, validate menu before writing.
   Unavailable exact matches may get explicitly labeled alternatives; select
   only after the user agrees. Similar restaurant names are alternatives.
5. Add/replace/set/remove with real tools, issue authoritative preview and
   stream trace; explicit user yes is needed for place. Out-of-date preview fails.
6. Read past user order history to rank favorites, revalidate all choices.
7. Order states are derived from creation time, not an in-memory job: PLACED
   at 0s, ACCEPTED 8s, PREPARING 12s, OUT_FOR_DELIVERY 22s, DELIVERED 40s.
   Cancel before preparation. SSE emits state changes and terminates at
   delivered/cancelled; the UI displays activity in chat and tracking panel.
   SIM_TIME_SCALE adjusts simulator speed; default 1. Tracking checks
   authentication and stops when token is revoked.
8. Speech-in/out uses supported browser APIs; roman Hinglish is parsed on
   server and time suggestions are based on IST regardless of server timezone.

## Verification

- Unit tests isolate each SQLite database and check security, recovery,
  transactional constraints, group permissions and lifecycle.
- SDK black-box suite exercises real MCP initialization, typed schemas,
  authentication, injected restaurant projection and adversarial mutations.
- Dataset evaluator creates a fresh account per case, calls actual streamed chat,
  follows selectable alternatives, verifies carts, confirmation and orders,
  reports measured tool counts, latency and provider token cost.
- Bonus tests cover group checkout, Hinglish + persisted constraints, context
  suggestions and actual five-stage SSE stream.
- CI includes Playwright browser smoke; local execution was blocked by the
  missing Chromium binary in the workspace. Voice APIs are browser-dependent.
- Optional Gemini/SMTP, hosted MCP and cloud container build need live
  deployment verification.

## Scaling trade-offs

Challenge-scale, single-instance simulation with SQLite WAL. Opaque 7-day
sessions in sessionStorage are convenient for the demo and CSP reduces
injection risk. Production should add OAuth/OIDC, verified emails, rotation,
security notifications, stronger multi-factor/recovery assurance, shared
abuse controls, monitoring and retention, audited backups, address geocoding,
live merchant inventory and real payment processing. Dataset allergen labels
are not actual kitchen cross-contact assurances. The simulator does not
order food or transfer money.
