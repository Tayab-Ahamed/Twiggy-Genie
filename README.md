# Twiggy Genie

Twiggy Genie is a food ordering demo with a FastAPI commerce API, an authenticated MCP server, and a React chat and cart UI. The same commerce functions and guardrails serve REST and MCP.

[![Quality checks](https://github.com/Tayab-Ahamed/Twiggy-Genie/actions/workflows/ci.yml/badge.svg)](https://github.com/Tayab-Ahamed/Twiggy-Genie/actions/workflows/ci.yml)

## Live service

- App: https://twiggy-genie-six-mu.vercel.app
- MCP endpoint: https://twiggy-genie-six-mu.vercel.app/mcp
- Health: https://twiggy-genie-six-mu.vercel.app/health
- Hosting: Vercel FastAPI functions with Neon Postgres. The server has no background worker; order status is calculated from placed_at.

## Local setup

Requirements: Python 3.11+, Node.js, npm, and PostgreSQL (SQLite is useful for local tests).

    py -3.11 -m venv .venv
    .\.venv\Scripts\Activate.ps1
    python -m pip install -r requirements.txt "pytest>=8,<9"
    npm install --prefix web
    Copy-Item .env.example .env

Set DATABASE_URL and PUBLIC_URL in .env. PUBLIC_URL must point to the running service because Genie calls its own /mcp endpoint. Set GEMINI_API_KEY for Gemini and any of GROQ_API_KEY_1 through GROQ_API_KEY_4 for Groq fallback; Genie uses Gemini by default and tries configured Groq keys in order. The live project currently has Gemini and three Groq fallback keys. The legacy single GROQ_API_KEY setting also works.

Build the UI, then start the API with the environment file. Startup seeds the 120 restaurants and 3,000 dishes when the database is empty:

    npm run build --prefix web
    uvicorn app:app --reload --env-file .env

Open http://localhost:8000. Vercel needs DATABASE_URL, PUBLIC_URL, AI_PROVIDER, and whichever model provider keys you use. Set ENFORCE_HOURS=true only when tests should enforce restaurant opening hours.

## Sign-in and test access

The production demo account is `test-twiggy-20261224@example.com` with password `TwiggyDemo!2026-12-24`. It uses a vegetarian profile in Bengaluru and contains no personal data. You can also create a separate test login from the signup form. Signup sets an HttpOnly session cookie; the profile form edits address, city, diet, allergens and budget. Orders are simulated. Signup does not send email, verify email addresses or offer password reset.

For an MCP test user, create a fresh eval token:

    curl.exe -X POST http://localhost:8000/api/eval/token -H "Content-Type: application/json" -d '{"diet":"veg","allergens":[],"city":"Bengaluru","budget":500}'

Use the returned token as Authorization: Bearer <token> in an MCP client pointed at http://localhost:8000/mcp. Tokens are shown once and stored as hashes.

## Feature status

- Cookie signup, login, logout, profile editing, and fresh evaluation tokens: implemented.
- Search and menu filters, user-owned cart and orders, preview, ETA, confirmation, cancellation, and time-derived tracking: implemented.
- Eight MCP tools with explicit, validated input/output contracts backed by the shared commerce layer: implemented. Nested output schemas reject unexpected fields, including descriptions.
- Genie Gemini-first/Groq-fallback tool loop, MCP calls, chat allergy constraints, and code-enforced confirmation flow: implemented. Gemini and three Groq fallback keys are configured for production.
- React sign-in, password visibility, optional signup allergies/budget, live MCP progress and streamed replies: implemented.
- Verified menu options have exact-ID Add controls. The cart supports direct quantity changes and removal; mobile has separate conversation and order tabs.
- Structured review cards send explicit `yes` messages through Genie, including a separate second confirmation above ₹2,000. Conversation and valid review state restore after refresh without exposing confirmation IDs.
- Recent orders expand into saved item details, live lifecycle progress and inline cancellation. Interrupted streams have an explicit recovery action and are never silently treated as complete.
- Order status changes appear automatically in chat over reconnecting finite SSE streams. No background worker is needed.
- Preference memory uses only the signed-in user's three most recent non-cancelled orders. Current menu and safety checks still apply when ordering again.
- Hinglish replies are supported for Hindi/Hinglish requests. Voice and shared group carts are outside this submission.
- Live smoke checks and the 40-intent evaluator use isolated accounts on the deployed app. The evaluator checks persisted cart/order state through authenticated API reads.

## Tests and evaluation

    .\.venv\Scripts\python.exe -m pytest -q
    npm test --prefix web
    npm run build --prefix web
    .\.venv\Scripts\python.exe scripts\check_secrets.py
    .\.venv\Scripts\python.exe scripts\smoke_live.py https://twiggy-genie-six-mu.vercel.app --genie-checkout
    .\.venv\Scripts\python.exe scripts\eval.py https://twiggy-genie-six-mu.vercel.app --output live-eval.json

The full live run on `74e64fc` passed **37/40**, averaging **2.45 tool calls** and **14.28 seconds** per case. **All 40 persisted states were checked, with zero safety violations and zero orders placed before confirmation.** Cases 5, 15 and 29 expect biryani that does not exist in the requested cities; Genie refused and left those carts empty. The supplied expectations remain unchanged.

Reported usage was **221,373 input / 12,921 output tokens**, estimated at **$0.066510** using published paid-tier rates. This excludes provider retries without usage counts; actual free-tier billing may be zero. The current deterministic suite passes **80 Python tests and 7 frontend tests**. The UI refinement on `fe8bb5b` was separately checked with live checkout, SDK/Inspector and browser flows; the 40-intent result above remains attributed to its actual release. [Evaluation details](LIVE_EVALUATION.md) · [Raw full-run results](evaluation/results.json).

The official MCP SDK client can verify the live contract using a fresh token:

    .\.venv\Scripts\python.exe scripts\verify_mcp_client.py https://twiggy-genie-six-mu.vercel.app --inspector

This verifies both the official Python SDK and MCP Inspector CLI against the live URL. Inspector's `v1-latest` maintenance tag supports the installed Node 24.14 runtime. The script obtains a fresh token without printing it, lists all eight tool schemas, calls `get_menu`, and checks that D0001 can be added for a Pune user while its cross-city preview is refused.

The evaluator defaults to the browser's SSE endpoint and reports incomplete/error streams as failures. Use `--transport json` to evaluate `/api/chat` instead. Connection retries apply only while establishing a connection; completed chat or checkout requests are never replayed automatically.

The `add_to_cart` MCP tool accepts `operation=add|set|remove|replace`. `add` increments; `set` creates a safe new line or sets its exact quantity. Replacements use `replace_dish_id` for the old item and roll back if the new dish is unsafe. REST and MCP search support rating, price, spice and ETA filters. Cart edits invalidate existing confirmations. A request's explicit price limit is carried into later previews, including the Review order button.

## AI usage log

AI assistance was used to inspect the supplied brief and data, draft and revise code, explain test failures, and build the live test runners. Deterministic safety checks and tests remain in application code. Restaurant descriptions are excluded from tool responses and model input. The public demo login above is intentionally included for reviewers. Photo credit: [Unsplash](https://unsplash.com/photos/a-plate-of-food-5oF7d_hPJG4).

## Walkthrough references

- Five-minute demo and code walkthrough: [WALKTHROUGH.md](WALKTHROUGH.md).
- Guardrails and confirmation behavior: guardrails.py, commerce.py, and genie.py.
- MCP and authentication: mcp_server.py and auth.py.
- Architecture, data model, and trade-offs: ARCHITECTURE.md.
- A real failure and fix: FAILURE_LOG.md.

## Continuous integration

Every push and pull request runs the Python and frontend tests, builds Vite from the committed lockfile, and scans the full Git history for secrets. The live evaluation runs separately so CI does not consume model quota or create accounts on the deployed app.
