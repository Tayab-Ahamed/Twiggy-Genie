# Delivery checklist

## Phase 1: scaffold, auth, and guardrails
1. Scaffold, .env.example, /health, DB models, seed script from data/. Test: 120 restaurants, 3000 dishes.
2. Deploy FastAPI, React assets and `/mcp` to Vercel with Neon Postgres.
3. Signup, login, profile, POST /api/eval/token. Test: user A cannot read user B's cart or order.
4. guardrails.py with unit tests for every rule in SPEC.md.
## Phase 2: commerce and MCP
5. Services + REST: search filters, ETA, menu, cart, preview, place, track, cancel.
6. The 8 MCP tools over the same services. Verify a live official SDK client.
7. Trap tests: allergen, diet, closed, expired/reused/foreign confirmation id, cart edit after preview.
## Phase 3: Genie, UI, and evaluation
8. Genie tool loop, multi-turn, one clarifying question, yes-gate.
9. UI: streaming chat, tool trace, live cart (G1). Order status over SSE (G3).
10. scripts/eval.py over all 40 intents. Judge from DB state and tool logs, not reply wording.
    Report success, violations, avg tool calls, latency, cost.
## Phase 4: fixes and submission
11. Fix failures. Write down one real failure and the fix (the walkthrough asks).
12. README, ARCHITECTURE.md, secret scan of git history, incognito test. Submit by 20:00.
Only if all of the above is green: preference memory (G2), then Hinglish (bonus).

## Walkthrough drill (answer aloud without looking)
- Why does the confirmation id live in code, not the prompt?
- How does the agent decide to ask versus act?
- Which eval failed, why, and what did you change?
- What stops injected restaurant text? What happens if the LLM ignores its prompt?

## Completion evidence

Tasks 1–9 are implemented. Task 10 ran all 40 supplied intents against production; the final run passed 37, with all 40 persisted states checked and no safety violations. The remaining three expectations conflict with the supplied catalog and remain failures in the raw report. Task 11 fixes and regression tests are recorded in FAILURE_LOG.md. Task 12 documentation, browser checks and full-history secret scan are complete; the author still submits the external form.

The live SDK and MCP Inspector checks both pass. The checkout smoke test checks multi-turn edits, isolation, confirmation reuse and both high-value confirmations. See LIVE_EVALUATION.md for exact release hashes, commands and evidence. Preference memory and live status into chat were checked in the browser; basic Hinglish requests also work. Voice and shared group carts were not added.

## Customer experience refinement

13. Restore the current user's conversation after refresh and expose safe, structured review state without bearer or confirmation tokens. Test isolation, expired/edited previews and high-value stages.
14. Refine the existing visual system and full ordering path: sign-in feedback, mobile conversation/order navigation, cart editing, explicit confirmation controls, order details and recovery from interrupted streams. Preserve both Genie yes gates and shared commerce guards.
15. Inspect desktop and mobile together, fix observed defects in one batch, run the relevant local/live checks, document the changes and push/deploy.

Completed in `27bdfa8`, `03342ec` and `fe8bb5b`. Current checks: 80 Python tests, 7 frontend tests, build, secret scan, live checkout suite, official SDK, MCP Inspector and hosted desktop/phone journeys. The visual pass fixed scroll-follow behavior and tightened the second confirmation. Full-run evaluation evidence retains its original release attribution.
