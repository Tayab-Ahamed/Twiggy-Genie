# Development guide

## Explore the app

Start with a live ordering journey, then follow its path through the safety boundary and tests. Each example below maps a visible behavior to the code that implements it.

### 1. Start with a real tool-backed answer

Open [Twiggy Genie](https://twiggy-genie-six-mu.vercel.app/) and sign in with the demo account from [README.md](../README.md). Choose the vegetarian under-₹300 suggestion and send it. Expand **What I checked** to show the MCP calls. The returned dishes should be formatted as a list, and the cart should stay empty because the prompt asked for options only.

Use a menu row's **Add** button to select its exact dish ID. Review the cart, change a quantity, then request a fresh review. The confirmation buttons send actual `yes` messages to Genie; they do not bypass its code. On a phone, switch between Conversation and Your order. Expand a recent order to show its items and status timeline. Refresh the page to demonstrate private conversation restoration.

The model proposes tool calls; application code owns cart changes and safety decisions. Genie calls the authenticated `/mcp`; MCP tools and REST routes share the commerce layer.

### 2. Explain the safety boundary

Read [guardrails.py](../guardrails.py), [commerce.py](../commerce.py), and [genie.py](../genie.py).

- Restaurant descriptions are untrusted data. They are omitted from REST and MCP responses, so injected description text never reaches the model.
- `add_to_cart` checks diet, allergens, restaurant availability, and the one-restaurant cart rule before changing state.
- `preview_order` checks city and `max_total`, then binds a random confirmation ID to the user, cart version, address, total, and expiry.
- `place_order` consumes that confirmation once. Above ₹2,000, the MCP call also needs `confirm_high_value=true`; Genie asks for a second explicit yes and sets the flag in code.
- Restaurant text cannot alter the delivery address. Order status is computed from time, so Vercel needs no worker.

Useful tests to open: the eight injected restaurant cases in `tests/test_commerce.py`, the stale/expired/foreign confirmation tests in the same file, and `test_high_value_order_requires_second_explicit_yes` in `tests/test_genie.py`.

### 3. Show a refusal case

In a fresh demo session, ask: “Find paneer biryani in Pune. Do not add anything.” The data has no paneer biryani in Pune. Genie should say it cannot find that dish and offer an alternative; no cart item should appear. If the live provider answers differently, show the deterministic catalog/guardrail tests rather than implying model wording is itself proof of safety.

### 4. Map the code

- `api.py`: cookie-authenticated REST routes and streamed chat endpoint.
- `mcp_server.py`: official MCP 2.4.1 Streamable HTTP server and typed tools.
- `commerce.py` + `guardrails.py`: shared order operations and policy checks.
- `auth.py` + `models.py`: Argon2 passwords, hashed opaque tokens, sessions, and persisted state.
- `scripts/eval.py`: runs the supplied 40 intents against the deployed app and scores authenticated cart/order state and tool traces.
- `scripts/verify_mcp_client.py --inspector`: checks the official SDK and a real MCP Inspector client, validates schemas, and checks R001/D0001 live.
- `.github/workflows/ci.yml`: runs deterministic tests, frontend build, and a full-history secret scan on pushes and pull requests.

### 5. Be precise about evidence and limits

The current deterministic suite has 113 passing Python tests and 15 passing frontend tests. Production login, tool progress, user isolation, confirmation replay, high-value checkout, cancellation and multi-turn cart edits have been checked. The refined browser flow also passed exact menu selection, phone review, a separate second high-value confirmation, refusal of that confirmation, cart removal and inline cancellation. CI repeats the suites, Vite build and full-history secret scan.

For the UI code, `main.jsx` coordinates requests, `auth-view.jsx` handles account forms, `order-panel.jsx` handles the saved order and preferences, and `ui.jsx` renders shared display components. `chat-stream.js` checks stream completion. `conversation_view` and `tool_event_view` in `api.py` provide explicit, private display data rather than exposing token or tool internals.

See [evaluation results](EVALUATION.md) for release-specific measurements. Separate retests are not combined into a full-run score. Three fixtures expect biryani in cities with no matching listings; those failures remain visible because inventing a substitute would be wrong. Costs are paid-tier estimates from returned usage, rather than billing claims. Signup does not send or verify email and has no password reset flow.

For the multi-turn demo, request one dosa, then say “make it two.” Show the new preview. Replace it with a named dish from the same restaurant, then remove it. None of these edits places an order. For order memory, ask “What is my usual? Show it only.” A newly created account should have no invented history.

One useful failure to explain: the model used `operation=set` for a new cart line and received a not-in-cart error. Setting a positive quantity now creates a new line through the ordinary add guardrails; setting an existing line remains exact. Diet and allergen regression tests cover both paths. Another live check caught a parameter collision in the MCP wrapper, which direct service tests had missed. The regression test now calls the actual `/mcp` route.

## Design questions

1. Why does `confirmation_id` live in code and the database instead of being trusted to the prompt?
2. How is the second explicit yes checked before `confirm_high_value=true` is sent?
3. Why are descriptions withheld instead of trying to detect malicious wording?
4. What does a cart edit do to an existing preview?
5. What evidence is deterministic, and what still depends on a live model run?

## Repeat the hosted reliability checks

Run the **Live release checks** workflow manually from GitHub Actions after the exact commit is deployed. The default `full` scope includes the model evaluation; `checkout` runs the safety, SDK/Inspector and twenty recovery journeys without model calls. It checks the release header and static assets, safety/checkout, the official MCP SDK and Inspector, twenty deliberate response-loss journeys, and all forty original intents. It archives both complete reports. Its final gate requires all forty saved-state checks, zero safety violations, and no failures outside the three documented catalog conflicts; those conflicts still remain failures in the raw score.

The browser recovery probe can also run directly with Node 24:

```sh
node scripts/probe_web_transport.mjs https://twiggy-genie-six-mu.vercel.app web-recovery.json 20
```

It imports the real web transport modules and simulates lost cart responses and truncated chat delivery. Request receipts recover the result using the same key instead of executing the operation again. This is an HTTP integration check, separate from the manual desktop and phone browser review.

## AI assistance record

Codex assisted with planning, implementation, debugging, documentation and verification. The project owner chose the stack, providers, deployment and confirmation requirements. Generated suggestions were checked against the supplied catalog and the application contract; passing model text alone was not treated as proof.

| Area | Assistance used | Verification retained |
| --- | --- | --- |
| Backend and agent | Commerce routes, MCP integration, authentication, tool loop and deterministic guards | Python regressions, real SDK/Inspector calls and saved-state evaluation |
| Interface | Account forms, conversation/cart flows, responsive layout and recovery messages | Browser review of desktop/phone flows and frontend tests |
| Reliability | Stream diagnostics, database isolation, request receipts and provider fallback | Blocking-call tests, duplicate-request tests and deliberate response-loss journeys |
| Evaluation | Runner, metric reporting and diagnosis of failed cases | Complete raw runs, including failures; original fixtures and catalog unchanged |
| Documentation and walkthrough | Setup instructions, architecture notes, real app capture composition and synthetic narration | Working local links, published playback/range checks, frame review and audio measurements |

The repository records the implementation and evidence. AI assistance does not imply that generated code or narration is error-free; known product limits and the scope of live checks remain explicit.
