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

The production demo account is `test-twiggy-20261224@example.com` with password `TwiggyDemo!2026-12-24`. It uses a vegetarian profile in Bengaluru and contains no personal data. You can also create a separate test login from the signup form; signup sets an HttpOnly session cookie and accepts a city and diet. Allergens and address can be updated from the authenticated profile API.

For an MCP test user, create a fresh eval token:

    curl.exe -X POST http://localhost:8000/api/eval/token -H "Content-Type: application/json" -d '{"diet":"veg","allergens":[],"city":"Bengaluru","budget":500}'

Use the returned token as Authorization: Bearer <token> in an MCP client pointed at http://localhost:8000/mcp. Tokens are shown once and stored as hashes.

## Feature status

- Cookie signup, login, logout, profile editing, and fresh evaluation tokens: implemented.
- Search and menu filters, user-owned cart and orders, preview, ETA, confirmation, cancellation, and time-derived tracking: implemented.
- Eight typed MCP tools backed by the shared commerce layer: implemented.
- Genie Gemini-first/Groq-fallback tool loop, MCP calls, chat allergy constraints, and code-enforced confirmation flow: implemented. Gemini and three Groq fallback keys are configured for production.
- React sign-in, streamed chat, MCP tool trace, cart, recent orders, and finite SSE status stream: implemented.
- Live smoke checks and a 40-intent evaluator use isolated accounts on the deployed app. The local evaluator can also read the database directly.

## Tests and evaluation

    .\.venv\Scripts\python.exe -m pytest -q
    npm test --prefix web
    npm run build --prefix web
    .\.venv\Scripts\python.exe scripts\check_secrets.py
    .\.venv\Scripts\python.exe scripts\smoke_live.py https://twiggy-genie-six-mu.vercel.app --genie-checkout
    .\.venv\Scripts\python.exe scripts\eval.py https://twiggy-genie-six-mu.vercel.app --output live-eval.json

The full live run passed **31/40**, averaging **2.25 tool calls** and **18.55 seconds** per case. Zero safety violations were found across the 36 states retrieved. All six recoverable failures passed a separate targeted retest, and three fixtures conflict with available catalog data. Provider usage was 154,601 input and 6,305 output tokens. Dollar cost remains unconfigured. The smoke script also places and cancels simulated orders with fresh accounts and checks the two confirmations required above ₹2,000. [Live evaluation results](LIVE_EVALUATION.md)

The official MCP SDK client can verify the live contract using a fresh token:

    .\.venv\Scripts\python.exe scripts\verify_mcp_client.py https://twiggy-genie-six-mu.vercel.app

The web profile form edits address, diet, allergens, city and budget. The `add_to_cart` MCP tool accepts `operation=add|set|remove|replace`. Replacements use `replace_dish_id` for the old item and roll back if the new dish is unsafe. REST and MCP search support rating, price, spice and ETA filters.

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
