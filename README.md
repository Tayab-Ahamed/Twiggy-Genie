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
    python -m pip install -r requirements.txt
    npm install --prefix web
    Copy-Item .env.example .env

Set DATABASE_URL and PUBLIC_URL in .env. PUBLIC_URL must point to the running service because Genie calls its own /mcp endpoint. Set GEMINI_API_KEY for Gemini and any of GROQ_API_KEY_1 through GROQ_API_KEY_4 for Groq fallback; Genie uses Gemini by default and tries configured Groq keys in order. The live project currently has Gemini and three Groq fallback keys. The legacy single GROQ_API_KEY setting also works.

Seed the 120 restaurants and 3,000 dishes, then start the API:

    python scripts/seed.py
    npm run build --prefix web
    uvicorn app:app --reload

Open http://localhost:8000. Vercel needs DATABASE_URL, PUBLIC_URL, AI_PROVIDER, and whichever model provider keys you use. Set ENFORCE_HOURS=true only when tests should enforce restaurant opening hours.

## Sign-in and test access

The production demo account is `test-twiggy-20261224@example.com` with password `TwiggyDemo!2026-12-24`. It uses a vegetarian profile in Bengaluru and contains no personal data. You can also create a separate test login from the signup form; signup sets an HttpOnly session cookie and accepts a city and diet. Allergens and address can be updated from the authenticated profile API.

For an MCP test user, create a fresh eval token:

    curl.exe -X POST http://localhost:8000/api/eval/token -H "Content-Type: application/json" -d '{"diet":"veg","allergens":[],"city":"Bengaluru","budget":500}'

Use the returned token as Authorization: Bearer <token> in an MCP client pointed at http://localhost:8000/mcp. Tokens are shown once and stored as hashes.

## Feature status

- Cookie signup, login, logout, profile, and fresh evaluation tokens: implemented.
- Search and menu filters, user-owned cart and orders, preview, ETA, confirmation, cancellation, and time-derived tracking: implemented.
- Eight typed MCP tools backed by the shared commerce layer: implemented.
- Genie Gemini-first/Groq-fallback tool loop, MCP calls, chat allergy constraints, and code-enforced confirmation flow: implemented. Gemini and three Groq fallback keys are configured for production.
- React sign-in, streamed chat, MCP tool trace, cart, recent orders, and finite SSE status stream: implemented.
- Forty-intent evaluator: implemented. A full run needs model keys and a DATABASE_URL shared with the PUBLIC_URL MCP server.

## Tests and evaluation

    .\.venv\Scripts\python.exe -m pytest -q
    npm run build --prefix web
    .\.venv\Scripts\python.exe scripts\check_secrets.py
    .\.venv\Scripts\python.exe scripts\eval.py

Latest local checks: 55 Python tests and 3 frontend formatting tests passed; the Vite production build succeeded; the secret scan passed against tracked and untracked project files and Git history. The 40-intent evaluation has not run from this checkout because `scripts/eval.py` needs provider keys and a database URL in its local environment; production secrets stay in Vercel. On a full run, `eval-results.json` reports pass rate, constraint violations, average MCP tool calls, latency, token counts, configured cost estimate, and per-intent database state. Set `AI_INPUT_USD_PER_MILLION` and `AI_OUTPUT_USD_PER_MILLION` to the selected model's current rates to estimate cost.

## AI usage log

AI assistance was used to inspect the supplied brief and data, draft and revise code, and explain test failures. The implementation was reviewed against SPEC.md; deterministic safety checks and tests remain in application code. Restaurant descriptions are excluded from tool responses and are never sent to the model. The public demo login above is intentionally included for reviewers; no API keys or personal account passwords are included. The login-page food photograph is from [Unsplash](https://unsplash.com/photos/a-plate-of-food-5oF7d_hPJG4). Live model evaluation remains pending because the runner needs provider and database credentials locally.

## Walkthrough references

- Five-minute demo and code walkthrough: [WALKTHROUGH.md](WALKTHROUGH.md).
- Guardrails and confirmation behavior: guardrails.py, commerce.py, and genie.py.
- MCP and authentication: reference/mcp_auth_spike.py and auth.py.
- Architecture, data model, and trade-offs: ARCHITECTURE.md.
- A real failure and fix: FAILURE_LOG.md.

## Continuous integration

Every push and pull request runs the Python test suite, the frontend formatting tests, builds Vite from the committed lockfile, and scans the full Git history for secrets. The 40-intent live model evaluation stays manual because it requires a provider key and a database URL shared with the deployed MCP endpoint.
