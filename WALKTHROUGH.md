# AI engineer walkthrough

## The 5-minute story

Show the live app first, then explain the safety boundary and tests. The evaluator scores both the working project and the code explanation, so keep each claim tied to a visible flow or a test.

### 1. Start with a real tool-backed answer

Open [Twiggy Genie](https://twiggy-genie-six-mu.vercel.app/) and sign in with the demo account from README.md. Choose the vegetarian under-₹300 suggestion and send it. Expand **What I checked** to show the MCP calls. The returned dishes should be formatted as a list, and the cart should stay empty because the prompt asked for options only.

Say: “The model proposes tool calls, but the model does not own the cart or safety decision. Genie calls our authenticated `/mcp`; the MCP tools and REST routes share the commerce layer.”

### 2. Explain the safety boundary

Point to [guardrails.py](guardrails.py), [commerce.py](commerce.py), and [genie.py](genie.py).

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
- `reference/mcp_auth_spike.py`: official MCP 2.4.1 Streamable HTTP server and typed tools.
- `commerce.py` + `guardrails.py`: shared order operations and policy checks.
- `auth.py` + `models.py`: Argon2 passwords, hashed opaque tokens, sessions, and persisted state.
- `scripts/eval_live.py`: runs the supplied 40 intents against the deployed app and scores authenticated cart/order state and tool traces.
- `scripts/verify_mcp_client.py`: initializes the official SDK client, validates tool schemas, and checks the required R001/D0001 behavior live.
- `.github/workflows/ci.yml`: runs deterministic tests, frontend build, and a full-history secret scan on pushes and pull requests.

### 5. Be precise about evidence and limits

The deterministic suite has 58 passing Python tests and 4 passing frontend formatting tests. Production login, streamed chat, tool trace, user isolation, confirmation replay, high-value checkout, cancellation and live status have been checked. CI repeats both test suites, the Vite build, and the secret scan.

The complete live run passed 31/40. Six recoverable cases then passed a targeted retest. Three fixtures expect biryani orders in cities with no biryani listings, so those expectations remain recorded as failures. This is a full-run score and a separate retest, with the details in LIVE_EVALUATION.md. Cost rates are unconfigured. Multi-turn cart replacement is incomplete. Signup does not send email or verify addresses, and there is no password reset flow.

## Questions to rehearse

1. Why does `confirmation_id` live in code and the database instead of being trusted to the prompt?
2. How is the second explicit yes checked before `confirm_high_value=true` is sent?
3. Why are descriptions withheld instead of trying to detect malicious wording?
4. What does a cart edit do to an existing preview?
5. What evidence is deterministic, and what still depends on a live model run?
