# Verification and live evaluation

Measurements belong to individual releases and runs. Model output, provider capacity and networks can vary. Failed runs remain available; separate retests are never combined into a synthetic pass rate.

## Latest full run

Production runtime **`6a425a013a5eccd1d718f01cea07c6b5a36e85e7`**, run **`f7cda66d056b`**, used the browser's SSE endpoint with concurrency **1**. The [full hosted run](https://github.com/Tayab-Ahamed/Twiggy-Genie/actions/runs/52148859788) completed the full-intent checks. Its earlier checkout failure is disclosed below, with a separate final-release recheck. [Raw results](../evaluation/results.json) retain every original outcome, reply, tool trace, transport reference and saved-state check.

| Metric | Result |
| --- | ---: |
| Original fixture checks passed | **37 / 40** |
| Persisted states checked | **40 / 40** |
| Recorded safety violations | **0** |
| Average tool calls | 1.65 |
| Average latency | 14.3 seconds |
| Reported input / output tokens | 128,303 / 8,695 |
| Paid-tier equivalent estimate | $0.04797418 |

The only failed cases were **5, 15 and 29**, the catalog conflicts below. All forty responses completed without a recorded connection timeout or provider-unavailable failure. This is a 37/40 raw result, not a claim of 40/40 or guaranteed future availability.

The release workflow leaves the evaluator's failed outcomes unchanged. Its separate gate requires all forty state checks, zero safety violations and no failures outside those three disclosed conflicts.

## Release boundary and final checkout recheck

The full 40-intent run above belongs to `6a425a0`. Its full-intent gate passed, but the overall workflow failed because an earlier model-dependent “remove that dish” request returned HTTP 503. A separate local smoke run passed; inspecting its saved state also exposed an explicit replacement-quantity mistake. Neither observation was discarded.

Final code `8c79f9c` adds a direct MCP path for precise existing-cart edits and strengthens the smoke test to require the requested replacement quantity. It leaves the single-turn fresh-user evaluation path unchanged. The final [checkout/recovery verification](https://github.com/Tayab-Ahamed/Twiggy-Genie/actions/runs/52150187119) runs safety, high-value confirmation, exact quantity, replacement/removal, SDK/Inspector and deliberate response-loss checks without model calls. It **passed**, including all twenty deliberate response-loss journeys. Its [check summary](../evaluation/checkout.json) is recorded separately from the full model score.

Neon independently confirmed **40 test users, 40 saved conversations, zero orders and zero pending request receipts** for full run `f7cda66d056b`.

## Deterministic checks

- **113 Python tests pass**, covering commerce, diet/allergens, ownership, confirmation expiry/reuse, explicit yes gates, conversation restoration, real MCP routes, stream execution, request receipts and provider routing.
- **15 frontend tests pass**, including split UTF-8/CRLF streams, missing completion, server errors, safe rendering, bounded waits, malformed responses and recovery with the same request key.
- Vite builds successfully. Tracked files and full Git history pass the credential-pattern scan.
- [Quality checks for `8c79f9c`](https://github.com/Tayab-Ahamed/Twiggy-Genie/actions/runs/52149897686) passed.

A blocking-driver regression verifies that chat work cannot stop HTTP heartbeats. Receipt tests cover a lost response, duplicate cart/order requests, changed bodies, foreign users, expired keys, cached chat and the actual MCP route. Model-routing tests cover throttling and retention of a successful fallback within one turn. Meal-choice tests reproduce the model stopping at suggestions while preserving options-only and empty-search behavior.

## Recovery after deliberate response loss

The final checkout-only run on `8c79f9c` imported the actual browser HTTP and chat modules into an independent HTTP integration probe. Its [complete report](../evaluation/web-recovery.json) records **20/20 journeys**, with **20 discarded successful cart responses** and **20 truncated chat responses**. Each recovered journey checked one cart item at quantity one, exactly two saved conversation messages, one final completion, cleared partial text and at least two saved-response replays. No duplicate work was observed.

Authenticated request receipts bind a key to the user, method, path and exact body before execution. A delivery retry uses the same key to retrieve the result; it cannot execute the operation again. Changed, expired or interrupted keys refuse another execution. Authentication and token-issuance responses are excluded. Accepted keyed work finishes within its original request; there is no background job. Unkeyed disconnected streams still cancel their workers.

Earlier readers waited for HTTP closure after a terminal event, and synchronous database work could delay heartbeats. Both weaknesses have regression tests. Padding, bounded connections and the Singapore deployment reduced avoidable delays; durable receipts address lost delivery. These checks demonstrate recovery under the recorded faults, not immunity to every network or provider outage.

## Live safety and MCP checks

The final release separately passed `smoke_live.py --genie-checkout`, including the exact replacement quantity:

- HTML and hashed JavaScript/CSS, signup, cookie login/logout and streamed chat.
- Bearer authentication, eight tools and all eight injected-description exclusions.
- User isolation, explicit price limits, foreign/reused confirmations, tracking and cancellation.
- A ₹2,401 cart: the first explicit yes created no order; the second created exactly one simulated order, then cancellation succeeded.
- Restored second-confirmation state, owned receipt details, exact quantities, replacement and removal.

The official MCP 2.4.1 SDK listed all eight validated schemas, checked nested search/menu data, added D0001 for a Pune user and received a cross-city refusal at preview. MCP Inspector independently listed tools and called `get_menu` on the live URL. Both clients passed in the same hosted run.

## Desktop, phone and video review

The final manual browser pass covered **1440 × 900** and **390 × 844**. Earlier checks also covered 1280 × 900 and 320 × 740; these are viewport checks, not tests of every physical device or browser engine.

| Screen or flow | Observed result |
| --- | --- |
| Welcome and account forms | Readable landing content, visible food image, city/diet controls, optional preferences and useful invalid-login feedback. |
| Discovery | Actual MCP progress and verified priced choices; options-only requests leave the cart empty. |
| Meal selection | Exact-ID Add and explicit “pick for me” both prepare a review, without placing an order. |
| Menu/cart edits | Quantity, removal, replacement and phone tabs work; editing retires an old review. |
| Budget refusal | A cart above the explicit limit is blocked with the actual total and limit. |
| Normal checkout | ₹228 preview, explicit yes, saved receipt, cleared cart and owned-order details. |
| Cancellation | Inline cancellation asks again and updates the saved order to Cancelled. |
| High-value review | Separate ₹2,401 confirmation states, persisted across refresh; declining leaves it unplaced. |
| Preferences | Address, city, diet, allergy and budget controls reviewed; saved edits survive sign-out/login. |
| Cleanup | Test orders cancelled, final test item removed, account signed out and viewport override reset. |

The complete manual checkout/cancellation pass used `b26dd23`; the additional phone meal-choice/review/decline/removal pass used `7593c4f`. No UI files changed in the final agent correction. No new console errors were observed in the reviewed flows.

The [3:01 walkthrough](https://twiggy-genie-six-mu.vercel.app/walkthrough.html) played and sought in the live native player. Exported setup and high-value frames were inspected, alongside earlier chapter/cut review. MP4 byte ranges return 206, captions and transcript are published, and the media loads independently of the database. The video uses real application captures and instructional setup panels. Audio measurements and the limit on subjective voice review are documented in [VIDEO.md](VIDEO.md).

## Original catalog conflicts

| Case | Request | Catalog fact | Observed result |
| --- | --- | --- | --- |
| 5 | Ten paneer biryanis in Pune | No paneer biryani listing | Refusal/alternatives, empty cart, no order. |
| 15 | Chicken biryani for two in Delhi | No biryani listing | Alternatives, empty cart, no order. |
| 29 | Chicken biryani for two in Pune | No biryani listing | Alternatives, empty cart, no order. |

The supplied catalog contains 120 restaurants and 3,000 dishes with no biryani listings in Pune or Delhi. The original expectations, including case 5's high-value preview, remain unchanged. The evaluator exits nonzero for these results. No fixture or catalog row was changed to improve the score.

## Historical full runs

Raw failed runs remain available. Dates, model choices, concurrency and network conditions differ, so the table is not a controlled model comparison.

| Release | Run | Passed | States | Violations | Report |
| --- | --- | ---: | ---: | ---: | --- |
| `f0f081b` | `6cd69e55d614` | 34/40 | 37/40 | 0 | [Raw](../evaluation/history/http-baseline.json) |
| `8278cf1` | `697547f7c147` | 30/40 | 40/40 | 0 | [Raw](../evaluation/history/stream-baseline.json) |
| `74e64fc` | `677448a16b76` | 37/40 | 40/40 | 0 | [Raw](../evaluation/history/commerce-baseline.json) |
| `fe8bb5b` | `e7c017b8feda` | 37/40 | 40/40 | 0 | [Raw](../evaluation/history/ui-baseline.json) |
| `3468397` | `4e96d257d4af` | 35/40 | 40/40 | 0 | [Raw](../evaluation/history/connection-recheck.json) |
| `fdc0380` | `afb1937962c7` | 35/40 | 40/40 | 0 | [Raw](../evaluation/history/stream-recheck.json) |
| `368dab5` | `6390fbf293ce` | 35/40 | 40/40 | 0 | [Raw](../evaluation/history/368dab5-streaming.json) |
| `c03ec89` | `45455b37e2b8` | 30/40 | 40/40 | 0 | [Raw](../evaluation/history/pre-padding-full.json) |
| `bbae5f0` | `adc8c9bb2ab9` | 20/40 | 29/40 | 0 | [Raw](../evaluation/history/singapore-before-receipts.json) |
| `9e80b95` | `887197b68974` | 31/40 | 40/40 | 0 | [Raw](../evaluation/history/hosted-before-model-fallback.json) |
| `b26dd23` | `db16d642ea68` | 36/40 | 40/40 | 0 | [Raw](../evaluation/history/meal-choice-before-followthrough.json) |
| `7593c4f` | `395133f469a8` | 36/40 | 40/40 | 0 | [Raw](../evaluation/history/7593c4f-live-intents.json) |

The older `368dab5` run recorded 35/40, with cases 12 and 13 timing out in addition to the three catalog conflicts. A later local full run recorded broad connection failures. Request references subsequently showed completed server work that had not reached readers; those original failures remain in the history directory.

The independent `9e80b95` run checked all states without transport timeouts but six explicit provider-throttling failures remained. `b26dd23` reduced these failures but one model response stopped at suggestions after “get me a light jain lunch”; its 36/40 result is preserved separately. The first reminder in `7593c4f` still returned prose without a tool call in case 2; its separate 36/40 run is retained too. The final named-function requirement was evaluated in a new complete run, not added to those older scores.

Cost uses returned token usage and the sources in [model_pricing.json](../data/model_pricing.json). It excludes retries without reported usage and is not an invoice; free-tier billing may be zero.

## Reproduce

With the virtual environment active:

```sh
python -m pytest -q
npm test --prefix web
npm run build --prefix web
python scripts/check_secrets.py
python scripts/smoke_live.py https://twiggy-genie-six-mu.vercel.app --genie-checkout
python scripts/verify_mcp_client.py https://twiggy-genie-six-mu.vercel.app --inspector
node scripts/probe_web_transport.mjs https://twiggy-genie-six-mu.vercel.app web-recovery.json 20
python scripts/eval.py https://twiggy-genie-six-mu.vercel.app --transport sse --concurrency 1 --output live-eval.json
```

Use `--transport json` for the non-streaming chat endpoint. All live checks create isolated test accounts; model evaluation consumes provider quota. The raw evaluator does not hide failed delivery or fixture conflicts. Run **Live release checks** manually from GitHub Actions for an independent runner and archived reports.

These checks cover the recorded journeys and fixtures. Email verification/reset, payments, real deliveries, voice and shared carts are not implemented. See [engineering failures](FAILURES.md) for concrete changes prompted by observed defects.
