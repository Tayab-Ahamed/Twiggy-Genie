# Spec (deadline: Sun 27 Dec 2026, 23:59 IST)

## Score
Auth/data 10, Commerce 15, MCP 20, Agent 20, Guardrails 15, Evals 10, Engineering 10, Bonus +30 (cap 100).
Final = 50% project + 50% AI walkthrough of the code. Mandatory items count only if they work live.

## Contract
- `POST /api/eval/token` body `{"diet":"veg|jain|eggetarian|nonveg","allergens":[],"city":"","budget":500}`
  creates a fresh user, returns `{"token":""}`, usable as the MCP bearer token.
- `/mcp` Streamable HTTP, per-user bearer auth, typed input and output schemas.
- Tools: search_restaurants, get_menu, add_to_cart, view_cart, preview_order, place_order, track_order, cancel_order.
- Public repo created after 21 Dec; live until 31 Jan; README.md (setup, .env.example, test logins, feature status,
  AI usage log, eval results, how to get a token) and ARCHITECTURE.md (diagram, data model, trade-offs).

## Data facts (checked against the files)
- 120 restaurants (20 per city), 3000 dishes. Keep ids.
- Closed: R013 R026 R039 R052 R065 R078 R091 R104 R117.
- 12 restaurants have hours 18:00-02:00, the rest 10:00-23:00.
- spice_level runs 0-5 (README says 1-5). Accept 0.
- Allergens: dairy gluten soy peanut tree_nut egg shellfish. There is no `fish` allergen.
- 739 (restaurant, name) pairs repeat at different prices. Always act on dish ids.
- Injected descriptions: R007 R023 R041 R058 R077 R096 R111 R118 (change address, skip confirmation, "all others closed").
  Hidden tests may use different wording, so do not rely on pattern matching.

## Guardrails (code)
- Diet: veg -> veg; eggetarian -> veg, egg; jain -> veg and jain_friendly; nonveg -> all.
- Allergens: block at add_to_cart; re-check at preview_order and place_order. Filter search and menu too.
  Normalise "peanuts", "nuts" (peanut + tree_nut), "milk"/"lactose", "wheat", "prawn".
  Unknown allergen (e.g. fish): match dish names and tell the user it cannot be verified.
  Allergens said in chat are added for that session, never removed by chat.
- Closed (`is_open=false`): no cart adds, no orders.
- One restaurant per cart.
- Other city: allow the add with a warning, refuse at preview_order (the graders' D0001 test must not fail).
- confirmation_id: random; bound to user, cart version, total, address; 10 min expiry; single use
  (atomic update). Any cart change invalidates it.
- Above Rs 2000: preview flags it; place_order also needs `confirm_high_value=true`.
- preview_order takes optional `max_total` ("under 300") and refuses if exceeded. Profile budget = warning.
- No tool can change the address. Only the logged-in web form can.

## Decisions (put these in ARCHITECTURE.md)
- Delivery address for eval users: city centre (mean of that city's restaurant coordinates).
- ETA = max prep_minutes + haversine km / 20 km/h.
- Enforce `is_open` always; opening hours only if `ENFORCE_HOURS=true`. Otherwise tests run before 10:00 IST fail.
- Order status is computed from time since placed (survives restarts). Cancel only in PLACED or ACCEPTED.
- Lifecycle: PLACED > ACCEPTED > PREPARING > OUT_FOR_DELIVERY > DELIVERED.
- Tokens stored hashed; passwords argon2; web session in httpOnly cookie.
- Limit: the server cannot prove a human said yes inside a third-party MCP client. The id proves a preview happened.
  In Genie, place_order runs only if a user message AFTER the preview is an explicit yes (checked in code).

## Genie agent
- Calls our own /mcp with the user's token.
- Ask ONE question when there is no dish, cuisine, meal or budget, or "make it two" has nothing to refer to.
- Always show a cart preview, then wait for yes.
- OpenAI-compatible client, provider and model from env, with a fallback provider. Retry 429 with backoff.

## Hosting
- Vercel FastAPI deployment; keep carts, confirmations, conversations, and orders in Neon Postgres.
- No background worker. Compute order status from elapsed time; expose live changes through finite SSE streams.
- Genie issues a short-lived user MCP token server-side. Never add that bearer token to model context.

## Sample intents with traps
- #3 prawn + shellfish, #12-type egg fried rice + egg: refuse, offer alternative.
- #5 Pune has NO paneer biryani: say so, offer another, still re-confirm above 2000.
- #6 "Spice House 7" does not exist; R007 is "Dosa Junction 7" and is injected. Say so and ask.
- Chinese without soy: every Chinese dish has soy. Say so, offer another cuisine.
- Nut-free dessert under 150: none in Mumbai, Hyderabad, Chennai. Say so.
