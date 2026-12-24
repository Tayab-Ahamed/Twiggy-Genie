# Submission audit — 24 December 2026

## Verdict

The project is deployed and usable. The audit does not support claiming complete rubric coverage. Resolve the functional gaps below before submitting for the strongest score. The submission FAQ says individual requirements score separately and links lock after submission.

## Sources checked

- The original five screenshots in `_acci_review/`, including the scoring table and submission checklist.
- SPEC.md and the author's later corrections, including Vercel hosting, confirmation rules, eight injected descriptions and D0001 behavior.
- The current source, tests, live deployment, connected Neon database and public repository metadata.
- LIVE_EVALUATION.md and the earlier production smoke-test output.

## Rubric mapping

| Requirement | Evidence | Status |
| --- | --- | --- |
| Auth and data model, 10 points | Cookie signup/login, Argon2 passwords, hashed tokens, profile API, per-user ownership. Neon currently has 120 restaurants and 3,000 dishes. | Implemented, with profile UI gap below |
| Commerce, 15 points | Shared commerce layer, diet/allergen checks, prices, prep/travel ETA, closed-state enforcement, time-derived lifecycle, cancellation. | Partial. Rating filter absent |
| MCP, 20 points | Exact eight tool names, official `mcp==2.4.1`, Streamable HTTP `/mcp`, bearer auth, typed input/output schemas and single-use preview confirmations. Official SDK live verification passed during this audit. | Verified core contract |
| Agent quality, 20 points | Genie calls `/mcp`, asks a clarification for vague requests, renders previews and gates placement on explicit replies. | Partial. Multi-turn cart editing incomplete |
| Guardrails, 15 points | Shared guardrail module, aliases, eggetarian/Jain rules, closed state, user/cart/address-bound confirmations, two replies above ₹2,000 and all eight description exclusions. | Covered by deterministic tests and previous live smoke checks. A concurrency stress test has not been performed |
| Evaluations, 10 points | All 40 intents ran. Full result 31/40. Six follow-up cases passed. Three expectations conflict with actual catalog availability. | Partial. Dollar cost and multi-turn coverage missing |
| Engineering, 10 points | Public repo, Vercel/Neon deployment, README, .env.example, architecture, walkthrough, AI usage log, failure log, secret scan and CI. | Core deliverables present. Availability until 31 January remains an ongoing obligation |

## Functional gaps found by source audit

1. **Cart edits in Genie.** The eight MCP tools expose an additive `add_to_cart`, with no remove, replace or absolute-quantity operation. `set_cart_quantity` exists in REST but is unavailable to Genie. A pending preview also intercepts short messages such as “make it two”. Multi-turn edits in the original brief therefore remain incomplete.
2. **Rating filtering.** Restaurant search orders by rating but has no minimum-rating parameter. The REST restaurant route also does not expose the newer price/dish filters available through MCP.
3. **Profile web controls.** Address, allergens and budget can be updated through the authenticated profile API. The web app only shows city/diet fields at signup and displays preferences after login. It has no profile edit form. Chat can add session allergies, but it cannot update the saved address.
4. **Cost evidence.** Provider token counts are recorded, but production cost rates are unset. The reported zero is a placeholder. Configure provider/model-specific rates before presenting a dollar estimate.
5. **Fresh final evaluation.** The complete 31/40 run and six-case retest were on earlier backend commits. Subsequent changes were to the UI. There is no single new 40-case run on the latest deployed commit. The initial-request suite also does not demonstrate item swaps and quantity edits across turns.
6. **Optional hours and city warning.** With `ENFORCE_HOURS=true`, the service supplies UTC to a checker that compares the clock directly with restaurant hours. It needs an IST conversion. Cross-city cart additions succeed as required, but their response does not include the warning requested in SPEC.md. Preview rejects cross-city delivery.

## Checklist and source caveats

- Repository is public and was created on 24 December 2026, after the brief unlock date.
- All current commit dates are 24 December 2026. The author asked to complete the build that day. The original submission checklist asks for commits spread across five days. Do not claim this item is satisfied or alter commit dates.
- The original FAQ gives a deadline of Sunday 27 December at 23:59 IST and says links lock after submission. It also says unfinished requirements score individually. This audit did not submit the form.
- Keep Vercel, Neon and model access working until 31 January. A current health check cannot guarantee future availability.
- The official SDK client worked live. Cursor and MCP Inspector GUI setup were not independently verified during this audit.
- Streaming chat currently sends word chunks after the backend tool loop completes. Tool trace appears at completion. This is not live model-token or in-progress tool streaming.
- Email verification and password reset are absent. They were not mandatory items in the supplied brief.
- The author must be able to explain the code during the 20-minute walkthrough, worth 50% of the final result. A written walkthrough is present, but rehearsal has not been assessed.

## Submission fields

- Repository — `https://github.com/Tayab-Ahamed/Twiggy-Genie`
- Live app — `https://twiggy-genie-six-mu.vercel.app/`
- MCP — `https://twiggy-genie-six-mu.vercel.app/mcp`
- Test login and token instructions — README.md

Suggested three-line description, accurate for the current implementation:

> Twiggy Genie is a food-ordering demo with React, FastAPI, Neon Postgres and eight authenticated MCP tools.
> Gemini with Groq fallback searches menus and prepares orders, with diet/allergen checks and code-enforced confirmation.
> Next I would complete conversational item replacement and profile editing, and expand multi-turn evaluation and cost reporting.
