# Architecture

## Runtime shape

    Browser (React/Vite static build)
       ├── cookie-authenticated REST /api
       └── streamed chat /api/chat/stream
                └── Genie tool loop (Gemini primary, Groq fallback)
                     └── short-lived per-user bearer token
                           └── same-service /mcp (MCP 2.4.1)
                                  └── commerce.py
                                        ├── guardrails.py
                                        └── Neon Postgres

FastAPI serves the no-store HTML shell, API, and MCP endpoints as one Vercel deployment. Hashed Vite assets are copied into Vercel's `public/assets/` directory and served from its CDN, while the local FastAPI app serves `web/dist`. The MCP server uses the official MCPServer API and Streamable HTTP. There is no agent framework or background worker.

`tool_schemas.py` declares the nested MCP response fields. Pydantic validates the service result before the SDK sends it; unexpected fields are rejected. The generated output schemas describe menu dishes, cart lines, confirmation details and order states rather than an unrestricted object.

## Data model

- Restaurant has stable dataset ID, city, cuisine, coordinates, open state, hours, and menu relationship. Its description is never returned from REST/MCP tools and is not added to LLM context.
- Dish has stable ID, restaurant ID, diet tags, allergen labels, price, prep time, spice, and rating. Operations use IDs, not dish names.
- User stores the profile, Argon2 password hash (web users), city-centre address, diet, allergens, and budget.
- AuthSession and ApiToken store SHA-256 hashes of opaque credentials. Web session secrets remain in HttpOnly cookies. Evaluation tokens are returned once.
- Cart is keyed by user and has one restaurant ID plus a monotonically increasing version. CartItem is unique per user and dish.
- Confirmation stores user, cart version, total, address, expiry, and used time. The raw random ID is returned once in a preview and only retained in server-side conversation state when Genie needs it across turns. Placement uses a conditional database update to consume it once.
- Order and OrderItem are durable records. Order status is computed from placed_at and cancelled_at, so it survives function restarts.
- Conversation stores one user's bounded message history, chat-mentioned allergens, and short-lived confirmation state. MCP tokens issued for a chat turn have an associated hashed-token constraint row; the LLM never sees the bearer token.

## Request and safety flow

1. The web login cookie authenticates REST calls. MCP clients send a per-user bearer token.
2. Genie issues a short-lived MCP token server-side, adds session allergy constraints, and calls the MCP endpoint. It does not place orders through a direct service shortcut.
3. MCP tools resolve the token's user and call the same functions as REST.
4. Search and menu filter out diet/allergen mismatches. Restaurant descriptions never enter tool results.
5. add_to_cart checks the dish's diet and allergens, restaurant is_open, optional opening hours, and the one-restaurant cart rule. It allows an item from another city, including the required D0001 test behavior.
6. preview_order rechecks the cart, rejects other-city delivery, enforces optional max_total, warns above profile budget, and issues a 10-minute confirmation bound to user/cart version/total/address.
7. place_order requires that confirmation ID. For totals above ₹2,000 it also requires confirm_high_value=true. MCP enforces the boolean; Genie code requires an explicit yes after the preview, then asks for a second explicit yes naming the total before sending true.
8. Any cart edit changes its version. A previous confirmation then fails. Confirmation consumption is atomic and single-use.

Unknown allergens fail closed with an explanation that the dish cannot be verified. Known aliases normalize peanuts, nuts, milk/lactose, wheat, and prawn. Chat allergy constraints are additive for that conversation and cannot be removed by later chat turns.

## Hosting and timing decisions

- Neon Postgres is the source of truth for carts, conversations, confirmations, and orders because Vercel functions are stateless.
- On first cold start, table creation and the empty-database seed run under a Postgres transaction advisory lock. The dataset seed uses batched inserts; repeated starts skip it once restaurants exist.
- The seed data has six cities. Evaluation-user delivery addresses use the arithmetic mean of restaurant coordinates in the user's city.
- ETA is max dish prep minutes plus haversine distance to the restaurant divided by 20 km/h.
- is_open is always enforced. Opening-hour checks run only when ENFORCE_HOURS=true; overnight ranges such as 18:00–02:00 are supported.
- Status sequence is PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED. The simulator transitions at 1, 3, 8, and 15 minutes after placement. Cancellation is allowed only while PLACED or ACCEPTED.
- Status is computed on read; there is no worker or cron dependency. SSE streams are finite and the browser reconnects automatically, deduplicates statuses and appends changes to chat.

## Trade-offs and limits

- SQLite is used for local tests; production uses Neon Postgres. The atomic confirmation update is exercised in local tests and relies on normal Postgres row-update semantics in deployment.
- The HTTPX OpenAI-compatible tool loop is bounded to eight model rounds. Provider keys stay in environment variables. Rate-limit responses are retried with exponential backoff; a provider error falls through to the configured second provider. If a safe cart add succeeded before a later provider error, code can still request an MCP preview and wait for confirmation.
- A preview ID proves a preview happened and is bound to the order state. A remote MCP client cannot prove a human typed yes; the web Genie can gate its own call in code.
- Paid-tier equivalent cost uses per-model rates in `data/model_pricing.json`. Environment variables can override rates. Estimates exclude provider retries with no usage response and may differ from free-tier billing.
- `scripts/eval.py` checks the 40 supplied requests against the deployed app. `scripts/smoke_live.py --genie-checkout` checks multi-turn edits and checkout confirmation. See LIVE_EVALUATION.md for results.
- Vercel function duration limits apply to tool and SSE requests. The UI can reconnect to status streams; production behavior should be checked with the target plan and deployment limits.
