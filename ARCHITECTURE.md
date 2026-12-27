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

## Web interaction boundary

- `web/src/main.jsx` owns request state and subscriptions. Account forms, the order panel and display components are separate React modules. No UI framework or agent framework was added.
- `GET /api/chat/latest` restores only the current user's bounded conversation and a display-only review summary. It checks expiry, cart version and address before showing a confirmation control. Neither the bearer token nor the confirmation ID is returned. `POST /api/chat/new` starts a persisted conversation and keeps the cart.
- Server-sent search events expose at most three menu choices through an explicit field whitelist. Names are rendered as text. Descriptions and raw tool payloads are not forwarded to the browser.
- A menu Add button uses the exact dish ID through REST, just as the cart's quantity controls do. Both call the shared commerce service. The following review calls Genie, which uses MCP. All actions initiated by Genie's tool loop still use MCP.
- Review buttons send the literal user message `yes` or `no`; they do not call place_order directly. High-value review remains a separate two-message flow enforced by Genie. Placement retains its database confirmation checks.
- The browser accepts a streamed response only after its done event and closes the reader immediately rather than waiting for HTTP closure. On interruption it retrieves a saved response using the same authenticated request key, so delivery retries do not execute a mutation again. Scrolling follows new content until the user deliberately scrolls back.
- REST requests have a 20-second deadline through body parsing. Chat has separate 20-second connection and idle deadlines; heartbeat bytes reset the idle deadline. A keyed request first attempts bounded delivery recovery; if it cannot retrieve a complete response, it releases busy controls and directs the customer to inspect saved state before repeating an action.
- Order receipts are enriched from owned database orders, not invented from model text. Details and lifecycle tracking are available without waiting for a model call; cancellation uses the same service guard as MCP.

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
- `scripts/eval.py` checks the 40 catalog regression requests against the deployed app. `scripts/smoke_live.py --genie-checkout` checks multi-turn edits and checkout confirmation. See [evaluation results](docs/EVALUATION.md).
- Vercel function duration limits apply to tool and SSE requests. The UI can reconnect to status streams; production behavior should be checked with the target plan and deployment limits.

## Public walkthrough media

The build copies the walkthrough player to `public/walkthrough.html` and its MP4, poster, captions and transcript to `public/media`. Vercel serves these static files without a database or model request. Local FastAPI exposes the same media and player. Native video controls support byte-range seeking; chapter links and selectable English captions provide alternate ways to follow the guide. See [video details](docs/VIDEO.md).

## Streaming and database isolation

A chat request releases its authentication session before starting a worker. The worker owns a fresh SQLAlchemy session and runs the existing async model/MCP loop; the HTTP loop only streams events. Progress crosses threads using `call_soon_threadsafe`, rather than sharing an asyncio queue across threads. Disconnect cancellation is forwarded to the worker task and its session closes on exit. A 75-second turn budget bounds provider/tool waiting. Accepted keyed requests finish within that original request and record their result; duplicate delivery attempts cannot execute them again.

MCP token verification and status queries run in the thread pool. Each status read closes its database session before waiting for the next update. For Postgres, SQLAlchemy uses NullPool and Neon supplies server-side pooling. Driver connection timeout is ten seconds; TCP keepalive and a fifteen-second TCP user timeout bound broken sockets on the Linux host. This avoids retaining TCP sockets across frozen function instances. SQLite keeps its normal local configuration.

Production functions use `sin1` (Singapore), matching the existing Neon `aws-ap-southeast-1` database. This avoids a cross-region round trip for every database operation; static assets and video remain on the CDN. Each Postgres transaction sets a local fifteen-second statement limit and five-second lock limit, compatible with transaction pooling.

## Retrying delivery safely

`request_receipts.py` reserves an authenticated (user, request key) in Postgres before executing a keyed POST/PATCH. Its fingerprint binds the exact method, path and body. A completed response is saved before final delivery. Repeating the same key retrieves that response; an in-progress key returns 202 and a changed, expired or interrupted key cannot execute again. Keys expire after ten minutes. Password, session-cookie and API-token issuance responses are excluded. Receipt responses are private to the authenticated user; bearer tokens and passwords are never recorded.

The browser reuses one key for a bounded delivery retry and clears partial chat text before reading the saved response. Genie similarly reuses a key when an MCP connection resets. Accepted keyed operations finish within their original request even if its first reader disconnects; no background job is created. Unkeyed streaming requests still cancel their workers on disconnect. Responses over four MiB are marked non-replayable, incoming keyed bodies are limited to 64 KiB, and cached SSE comments are removed to keep receipts compact. Expired receipt storage can be pruned as operational maintenance; expiry never permits an old mutation to run again.

## Provider capacity

The configured primary model is tried first for each chat turn. A successful fallback is reused for the rest of that turn, avoiding repeated calls to a throttled primary. Gemini can fall back to 3.5 Flash-Lite; Groq can fall back to GPT-OSS 120B. Both names are configurable and an empty fallback setting disables it. GPT-OSS requests use low reasoning effort with a 2,048-token completion cap. Numeric Retry-After values up to ten seconds are respected; longer waits fall through to another configured model. The original 75-second turn budget remains authoritative. Keys from the same organization may share quotas and are not represented as additive capacity. All tool and order guardrails remain in application code.

## Explicitly delegated meal choices

When a customer says “get me” or “pick for me,” verified search results may authorize preparing a cart, but never placing an order. If the model stops at suggestions, one additional round requires an `add_to_cart` tool call using the provider's named-function choice. A prose promise is rejected rather than presented as a completed action. The normal shared commerce guards still validate the call, and preview/yes gates still control placement.

This follow-through does not run for options-only/negative requests, explicit restaurant anchors or searches without matching dishes. A named dish must intersect the verified matches; the existing substitution guard checks the selected ID again. Tool schemas and the bounded eight-round loop remain unchanged. The named-function choice follows the [provider API contract](https://console.groq.com/docs/api-reference).

Exact quantity follow-ups, replacements naming both dish IDs and an unambiguous single-item removal use a small direct intent path. They still call `view_cart` and `add_to_cart` through authenticated MCP, with the same commerce guards and a fresh preview after non-empty edits. An explicit replacement quantity wins; otherwise the old quantity is preserved. Ambiguous multi-item edits ask which item rather than guessing.
