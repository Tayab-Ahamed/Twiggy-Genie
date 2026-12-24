# Tasks. The author directed that all phases be completed today, 24 Dec 2026. Keep the listed task order; each task still ends in tests and a small commit.

## Phase 1: scaffold, auth, and guardrails
1. Scaffold, .env.example, /health, DB models, seed script from data/. Test: 120 restaurants, 3000 dishes.
2. DEPLOY NOW to Render + Neon with the spike's MCP endpoint. Fix host/env problems today.
3. Signup, login, profile, POST /api/eval/token. Test: user A cannot read user B's cart or order.
4. guardrails.py with unit tests for every rule in SPEC.md.
## Phase 2: commerce and MCP
5. Services + REST: search filters, ETA, menu, cart, preview, place, track, cancel.
6. The 8 MCP tools over the same services. Connect MCP Inspector and Cursor to the LIVE url.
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

## Which tool
Codex: tasks 3-8 (core logic). Antigravity: task 9 (UI). Freebuff: review each diff, tests, docs.

## Walkthrough drill (answer aloud without looking)
- Why does the confirmation id live in code, not the prompt?
- How does the agent decide to ask versus act?
- Which eval failed, why, and what did you change?
- What stops injected restaurant text? What happens if the LLM ignores its prompt?
