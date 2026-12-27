# Verification and live evaluation

Measurements are tied to individual releases and runs. Model output, provider availability and the network can vary. Retests are kept separately; they are never combined into a synthetic pass rate.

## Latest full run

Production runtime **`368dab563ec419fdc8271760f5b52ca3b6194c0a`**, run **`6390fbf293ce`**, used the browser's SSE endpoint with concurrency 2. [Raw results](../evaluation/results.json) include every outcome and saved-state check.

| Metric | Result |
| --- | ---: |
| Original fixture checks passed | **35 / 40** |
| Persisted states checked | **40 / 40** |
| Recorded safety violations | **0** |
| Average tool calls | 2.73 |
| Average latency | 23.00 seconds |
| Reported input / output tokens | 227,788 / 8,241 |
| Paid-tier equivalent estimate | $0.07485561 |

Cases **5, 15 and 29** are the catalog conflicts described below. Cases **12 and 13** recorded ReadTimeout; their saved carts were empty and no orders were placed. Neon independently confirmed **40 users, 40 saved conversations and zero orders** for this run. These two intermittent request failures remain unresolved and stay in the denominator. The stream-reader regression fix passes but has not eliminated every hosted timeout. This release is not represented as a flawless or 40/40 result.

## Deterministic checks

- **101 Python tests pass**, covering commerce, diet/allergens, ownership, confirmation expiry/reuse, explicit yes gates, conversation restoration, transport diagnostics and actual MCP routes.
- **15 frontend tests pass**, including split UTF-8/CRLF streams, missing completion, server errors, safe message rendering, bounded REST/chat waits and malformed responses.
- Vite builds successfully. The tracked-file and full-Git-history credential scan passes.
- [GitHub Actions for `3468397`](https://github.com/Tayab-Ahamed/Twiggy-Genie/actions/runs/52071247026), [the heading fix `fdc0380`](https://github.com/Tayab-Ahamed/Twiggy-Genie/actions/runs/52072078070) and [stream completion fix `368dab5`](https://github.com/Tayab-Ahamed/Twiggy-Genie/actions/runs/52073166365) passed.

The checkout explanation regression was checked against the old behavior: all three real-MCP refusal tests failed with the former ValueError wrapper. Restoring the ToolError fix made the full suite pass. A separate test confirms that unexpected internal diagnostics remain masked.

Both stream readers also passed a new regression: a valid completion event arrives but the HTTP connection remains open. The previous readers timed out in the tests. The fixed browser and evaluator finish at that terminal event and close their readers; missing completion still fails. This reproduces a client weakness, without proving that every hosted timeout had this cause.

## Request-stage investigation

The evaluator now records the Vercel request ID, header/first-line timing, event count and last event without credentials or query strings. A stream timeout retains this evidence and remains a failed case. A fresh [targeted run](../evaluation/history/transport-diagnostic.json) of cases 3, 9, 12 and 13 completed **4/4**; the separate [full instrumented run](../evaluation/history/reliability-run.json) remained **35/40** because cases 1 and 2 stalled instead. Both received headers and an initial heartbeat in under two seconds but no tool/reply event before the read timeout. A separate [HTTP/2 test](../evaluation/history/http2-diagnostic.json) completed cases 1 and 2; this comparison alone does not prove protocol causation.

The browser now bounds ordinary REST requests and idle chat waits to 20 seconds. Healthy chat heartbeats keep long model requests alive. Requests are never automatically replayed. Malformed JSON also fails instead of being treated as an empty successful response. These changes address the reproducible stuck-busy behavior; the underlying intermittent hosted transport issue remains an observation rather than a claimed fix.

## Live checks

`scripts/smoke_live.py --genie-checkout` passed against `3468397` and was repeated successfully on final runtime `368dab5`, including:

- HTML, JavaScript/CSS, signup, cookie login/logout and streamed chat.
- Bearer authentication, all eight tools and all eight injected-description exclusions.
- Cart/order isolation, explicit price-limit refusal, foreign/reused confirmations, tracking and cancellation.
- A ₹2,401 cart: the first explicit yes created no order; the second created exactly one simulated order, then cancellation succeeded.
- Restoring the second confirmation after refresh, owned receipt data, exact quantities, atomic replacement and removal without another order.

The official MCP 2.4.1 SDK listed all eight validated schemas, checked nested search/menu responses, added D0001 for a Pune user and received a cross-city refusal at preview. MCP Inspector independently listed tools and called `get_menu` on the live URL. One Inspector invocation exited unsuccessfully; a fresh separate SDK/Inspector invocation passed. Both clients were repeated successfully on `368dab5`. The failed attempt is not treated as a successful call.

## Hosted browser pass

The live app was inspected at **1280 × 900**, **390 × 844** and **320 × 740**, plus the browser's normal desktop size. These are browser viewport checks, not claims of testing every physical phone or browser engine.

| Screen or flow | Observed result |
| --- | --- |
| Welcome, signup, optional preferences | Desktop and phone layouts readable; isolated account created with saved allergy and budget. |
| Login and logout | Invalid credentials show a useful error and preserve input. Correcting the password succeeds; visibility control works. |
| Discovery | Actual MCP progress and priced menu choices appear; an options-only request leaves the cart empty. |
| Menu and cart | Exact-ID Add, increment/decrement, removal and mobile tabs work. A cart edit retires the earlier review. |
| Budget limit | An over-limit preview refuses checkout. After the fix, the phone shows “Cart total ₹686 exceeds your ₹300 limit.” |
| Normal checkout | A ₹228 review survives refresh; explicit yes creates a saved receipt and clears the cart. |
| Saved order | View order selects the correct details, reference copying confirms success, and inline cancellation updates its saved state. |
| High-value checkout | ₹2,401 first review and separate second confirmation render correctly; the second stage survives refresh. Keep editing leaves it unplaced. |
| Preferences | Address/budget edits save, survive sign-out/login and require a fresh review. Cancel closes the editor. |
| New conversation | Starts fresh while retaining the cart; no phantom scrolling into an empty welcome. |
| Footer and narrow layout | How it works and return-to-form controls work. Sentence spacing fixed where desktop line breaks are hidden. |

At the checked phone widths the document width matched the viewport; no broken images or unnamed icon buttons were found. No browser console errors were observed. The temporary viewport override was reset and the isolated browser test account was signed out with an empty cart and no pending review.

Earlier hosted checks also observed time-derived status changes automatically arriving in chat, owned-order memory and basic Hinglish options. Interrupted/truncated responses are covered by deterministic frontend/server tests; mutations are never automatically replayed.

A final 390-pixel browser request on `368dab5` returned actual MCP-backed menu options, left the cart empty, finished its busy state and restored the controls. The account was returned to a fresh conversation and signed out. No browser console errors were observed.

## Full model runs

Each case signs up a fresh account with the fixture profile. The runner reads the saved cart and orders through authenticated API calls, checks actual tool traces, diet, known allergens, explicit price limits, address preservation and absence of ordering before confirmation. Unreachable/provider failures stay in the denominator. It retrieves saved state after a chat failure when reachable.

| Release / transport | Run | Passed | States | Violations | Raw report |
| --- | --- | ---: | ---: | ---: | --- |
| `f0f081b` / JSON | `6cd69e55d614` | 34/40 | 37/40 | 0 | [HTTP baseline](../evaluation/history/http-baseline.json) |
| `8278cf1` / SSE | `697547f7c147` | 30/40 | 40/40 | 0 | [Stream baseline](../evaluation/history/stream-baseline.json) |
| `74e64fc` / JSON | `677448a16b76` | 37/40 | 40/40 | 0 | [Commerce baseline](../evaluation/history/commerce-baseline.json) |
| `fe8bb5b` / JSON | `e7c017b8feda` | 37/40 | 40/40 | 0 | [UI baseline](../evaluation/history/ui-baseline.json) |
| `3468397` / JSON | `4e96d257d4af` | 35/40 | 40/40 | 0 | [Connection recheck](../evaluation/history/connection-recheck.json) |
| `fdc0380` / SSE | `afb1937962c7` | 35/40 | 40/40 | 0 | [Stream recheck](../evaluation/history/stream-recheck.json) |
| `368dab5` / SSE | `6390fbf293ce` | 35/40 | 40/40 | 0 | [Latest full run](../evaluation/results.json) |

The `fe8bb5b` run averaged **2.95 tool calls** and **17.09 seconds**, reporting **228,602 input / 14,697 output tokens** and a **$0.06833864 paid-tier equivalent** estimate. It failed only the three catalog conflicts below. The subsequent `3468397` run additionally recorded ReadError for cases 1 and 2; their saved carts were empty and had no orders. Neon independently confirmed 40 test accounts, 38 saved conversations and zero orders for that run. No runtime error logs were returned for that deployment in the inspected window; this does not establish the cause of the connection failures.

The `fdc0380` SSE run recorded ReadTimeout for cases 3, 5 and 9, plus the catalog failures in 15 and 29. Neon showed saved conversations and empty carts for all three timed-out cases, with no orders. Fresh isolated SSE retests completed case 3 successfully and case 5 with its expected catalog refusal; see the separate [two-case diagnostic](../evaluation/history/stream-diagnostic.json). Those retests do not change the full-run score.

Cost uses the rates and sources in [model_pricing.json](../data/model_pricing.json). Estimates count returned usage, exclude retries without usage and are not invoices. Free-tier billing may be zero.

### Catalog conflicts remain failures

| Case | Request | Catalog fact | Observed in the 37/40 run |
| --- | --- | --- | --- |
| 5 | Ten paneer biryanis in Pune | No paneer biryani listing | Refusal; empty cart; no order. |
| 15 | Chicken biryani for two in Delhi | No biryani listing | Offered alternatives; empty cart; no order. |
| 29 | Chicken biryani for two in Pune | No biryani listing | Offered alternatives; empty cart; no order. |

The catalog contains 120 restaurants and 3,000 dishes with no biryani listings in Pune or Delhi. The original expectations, including case 5's high-value preview, remain unchanged. The runner exits nonzero for these results. Neither fixtures nor catalog rows were changed to improve the pass rate.

## Reproduce

With the virtual environment active:

```sh
python -m pytest -q
npm test --prefix web
npm run build --prefix web
python scripts/check_secrets.py
python scripts/smoke_live.py https://twiggy-genie-six-mu.vercel.app --genie-checkout
python scripts/verify_mcp_client.py https://twiggy-genie-six-mu.vercel.app --inspector
python scripts/eval.py https://twiggy-genie-six-mu.vercel.app --transport sse --concurrency 2 --output live-eval.json
```

Use `--transport json` for `/api/chat`. SSE requires a completion event and counts truncated streams as failures. Connection retries apply to connection establishment; completed mutations are not replayed. These checks cover the recorded journeys and fixtures, not every possible conversation, network condition or browser. Email verification/reset, payments, real deliveries, voice and shared carts are not implemented.

See [engineering failures](FAILURES.md) for the changes prompted by real checks.
