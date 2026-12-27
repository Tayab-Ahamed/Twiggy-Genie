# Twiggy Genie

Food ordering by conversation. Describe a dish, a craving or a budget; Twiggy searches actual catalog entries, checks your preferences and builds a cart for you to review. Every order waits for your explicit confirmation.

[![Quality checks](https://github.com/Tayab-Ahamed/Twiggy-Genie/actions/workflows/ci.yml/badge.svg)](https://github.com/Tayab-Ahamed/Twiggy-Genie/actions/workflows/ci.yml)

**[Open the app](https://twiggy-genie-six-mu.vercel.app/)** · [Architecture](ARCHITECTURE.md) · [Evaluation](docs/EVALUATION.md) · [Development guide](docs/DEVELOPMENT.md)

This is a working simulator with 120 restaurants and 3,000 dishes across Bengaluru, Mumbai, Delhi, Hyderabad, Chennai and Pune. It does not contact restaurants, charge money or arrange delivery.

## Setup and walkthrough video

[![Watch the Twiggy Genie setup and walkthrough](docs/media/walkthrough-poster.jpg)](https://twiggy-genie-six-mu.vercel.app/walkthrough.html)

**[Watch the 3:01 walkthrough](https://twiggy-genie-six-mu.vercel.app/walkthrough.html)** · [Transcript](docs/media/walkthrough-transcript.txt) · [Download MP4](https://twiggy-genie-six-mu.vercel.app/media/twiggy-walkthrough.mp4)

The narrated guide uses real application captures and includes captions. Setup commands are reference panels you can pause; copy the complete commands from the setup section below.

| Chapter | Time |
| --- | --- |
| Install the project | [0:12](https://twiggy-genie-six-mu.vercel.app/walkthrough.html?t=12) |
| Configure and start | [0:36](https://twiggy-genie-six-mu.vercel.app/walkthrough.html?t=36) |
| Find, review and confirm a meal | [1:03](https://twiggy-genie-six-mu.vercel.app/walkthrough.html?t=63) |
| Track and cancel | [1:43](https://twiggy-genie-six-mu.vercel.app/walkthrough.html?t=103) |
| High-value confirmation | [2:01](https://twiggy-genie-six-mu.vercel.app/walkthrough.html?t=121) |
| MCP and verification | [2:19](https://twiggy-genie-six-mu.vercel.app/walkthrough.html?t=139) |
| Phone navigation | [2:43](https://twiggy-genie-six-mu.vercel.app/walkthrough.html?t=163) |

## Try it

Create an account, or use the public demo login:

- Email: `test-twiggy-20261224@example.com`
- Password: `TwiggyDemo!2026-12-24`

The demo account is shared, so its preferences and history can change. Use a new account for an isolated history, and use test details rather than personal information.

1. Ask **“Show me South Indian lunch options under 300. Do not add anything yet.”**
2. Add a verified menu option and adjust its quantity in **Your order**.
3. Review the items, address, estimated arrival and total. Confirm when ready, or keep editing.
4. Open the saved order to follow its progress or cancel while it is still Placed or Accepted.

Orders above ₹2,000 ask for a **second explicit confirmation stating the total**. Refreshing restores your conversation and any review that is still valid. On a phone, Conversation and Your order have separate tabs.

## What it does

- Searches by dish, cuisine, city, price, rating, spice and estimated arrival. Uses stable dish IDs even when names repeat.
- Applies vegetarian, non-vegetarian, Jain and eggetarian preferences, saved allergies and additional allergies mentioned in the conversation.
- Supports additions, exact quantities, replacements and removal, with one restaurant per cart.
- Keeps chat, cart, preferences, confirmation state and orders in Postgres. Remembers only the signed-in user's recent non-cancelled orders.
- Streams replies and real tool progress, displays verified menu choices, and retrieves saved responses after a dropped connection without executing the action twice.
- Provides live status updates, saved item details, reference copying and cancellation. Status advances from elapsed time without a background worker.
- Uses Gemini first, with configured Gemini/Groq model fallbacks and bounded quota handling. Supports English and Hinglish requests.

## How it works

React and Vite build the browser UI. FastAPI serves the UI, REST API and official MCP 2.4.1 server as one deployable service. Neon Postgres holds durable state. Genie's short tool loop calls the same service's authenticated MCP endpoint; REST and MCP share `commerce.py` and `guardrails.py`.

```text
Browser ── cookie ── FastAPI REST / streamed chat
                         │
                         Genie ── Gemini / Groq
                         │ short-lived user token
                         /mcp ── commerce ── guardrails
                                    │
                               Neon Postgres
```

Safety decisions run in code. Diet, allergens and restaurant availability are checked before cart changes and again at checkout. Descriptions never appear in model context or tool responses. A preview creates a random, single-use, ten-minute confirmation bound to the user, cart version, address and total. Cart or profile edits invalidate it. An explicit request limit such as “under 300” blocks an over-limit preview; the profile's usual budget produces a warning.

Web sessions use HttpOnly cookies. Passwords use Argon2; stored session and API tokens are hashed. Genie receives a short-lived MCP token on the server, and the model never sees it. A third-party MCP client must supply a valid preview confirmation and the high-value flag; the explicit human `yes` gate belongs to Genie. See [the full safety boundary](ARCHITECTURE.md).

## Run locally

Use Python 3.11+, Node.js 24 and npm. Production requires Postgres; SQLite is available for a quick local demo and deterministic tests.

PowerShell:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt "pytest>=8,<9"
npm ci --prefix web
Copy-Item .env.example .env
```

macOS or Linux:

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt 'pytest>=8,<9'
npm ci --prefix web
cp .env.example .env
```

Edit `.env`, then build and start:

```sh
npm run build --prefix web
python -m uvicorn app:app --reload --env-file .env
```

Open [localhost:8000](http://localhost:8000). Startup creates tables and seeds an empty database automatically; it does not overwrite existing data. `PUBLIC_URL` must point to this running service so Genie can call `/mcp`. Without a model key, deterministic commerce works but model-backed discovery cannot complete.

| Variable | Purpose |
| --- | --- |
| `DATABASE_URL` | Postgres connection URL, with SSL for Neon. For a local demo use `sqlite:///./twiggy.db`. |
| `PUBLIC_URL` | `http://localhost:8000` locally; your stable HTTPS origin in production. |
| `AI_PROVIDER` | `gemini` by default; `groq` can be the primary provider. |
| `GEMINI_API_KEY`, `GEMINI_MODEL` | Gemini key and model; default `gemini-2.5-flash`. |
| `GROQ_API_KEY_1` … `GROQ_API_KEY_4` | Optional Groq keys tried in order. Configure only the keys you have; production uses three. Legacy `GROQ_API_KEY` also works. |
| `GROQ_MODEL` | Default `openai/gpt-oss-20b`. |
| `ENFORCE_HOURS` | Default `false`. `is_open` is always enforced; `true` also checks IST opening hours, including overnight ranges. |
| `GEMINI_FALLBACK_MODEL`, `GROQ_FALLBACK_MODEL` | Defaults: `gemini-3.5-flash-lite` and `openai/gpt-oss-120b`. Set an empty value to disable that model fallback. |
| `AI_INPUT_USD_PER_MILLION`, `AI_OUTPUT_USD_PER_MILLION` | Optional cost-estimate overrides; otherwise use `data/model_pricing.json`. |

Keep credentials in `.env` locally and environment settings in deployment. Never put them in browser code or commit them. [.env.example](.env.example) contains placeholders only.

## MCP and API access

- [MCP endpoint](https://twiggy-genie-six-mu.vercel.app/mcp): Streamable HTTP with per-user bearer authentication.
- [Health endpoint](https://twiggy-genie-six-mu.vercel.app/health): service health after application startup.
- [Interactive API documentation](https://twiggy-genie-six-mu.vercel.app/docs): REST routes and request schemas.

Create an isolated test user with `POST /api/eval/token`:

```json
{"diet":"veg","allergens":[],"city":"Bengaluru","budget":500}
```

The response contains `{"token":"..."}`. Pass it in `Authorization: Bearer <token>` to `/mcp`. The token is shown once, stored as a hash and expires after 30 days. This public endpoint creates test users; it does not reveal an existing web user's credentials.

| Tool | Action |
| --- | --- |
| `search_restaurants` | Find restaurants and matching dishes using profile and request filters. |
| `get_menu` | Retrieve safe menu entries by restaurant ID. |
| `add_to_cart` | Add, set quantity, remove or atomically replace an exact dish ID. |
| `view_cart` | Read the current user's cart, warnings and total. |
| `preview_order` | Recheck the cart, optional `max_total`, delivery city and confirmation requirements. |
| `place_order` | Consume a valid confirmation; require `confirm_high_value=true` above ₹2,000. |
| `track_order` | Read an owned order and its computed status. |
| `cancel_order` | Cancel an owned order while Placed or Accepted. |

All eight tools have validated nested input/output contracts. A dish from another city can be added with a warning; preview refuses the delivery. No tool can change the address: that requires the signed-in web form.

## Checks and evaluation

With the virtual environment active:

```sh
python -m pytest -q
npm test --prefix web
npm run build --prefix web
python scripts/check_secrets.py
python scripts/smoke_live.py https://twiggy-genie-six-mu.vercel.app --genie-checkout
python scripts/verify_mcp_client.py https://twiggy-genie-six-mu.vercel.app --inspector
python scripts/eval.py https://twiggy-genie-six-mu.vercel.app --transport sse --concurrency 1 --output live-eval.json
```

The deterministic suite passes **113 Python tests and 15 frontend tests**. CI runs those suites, the frontend build and a tracked-file/full-history credential scan on pushes and pull requests. Live checks run separately because they consume model quota and create isolated accounts.

Release-specific live results, raw reports, browser checks and known failures are documented in [docs/EVALUATION.md](docs/EVALUATION.md). The evaluator checks persisted cart/order state and actual tool traces, not just convincing reply text. Original expectations remain unchanged, including three requests for biryani absent from the requested cities. A partial result is never presented as a perfect pass.

The latest complete streaming evaluation passed **37/40**, checked **all 40 persisted states** and recorded **zero safety violations or connection failures**. The three failed fixtures request biryani absent from the requested cities; the original expectations and failures remain visible. Twenty deliberate cart/chat response-loss journeys also recovered without duplicate work. Exact release IDs, a separate checkout failure and its final-release recheck are recorded in [evaluation](docs/EVALUATION.md).

The SDK/Inspector check obtains a fresh token without printing it, lists all eight tools and calls the live service. Inspector uses its `v1-latest` maintenance tag for Node 24 compatibility. The evaluator also supports `--transport sse` for the browser's streaming endpoint; truncated streams count as failures. The browser and Genie can retry response delivery with the same durable request key; this cannot execute a completed cart change or order again.

## Deploy to Vercel and Neon

1. Create a Neon Postgres database and copy its SSL-enabled pooled connection URL.
2. Import this Git repository into Vercel from the repository root. `vercel.json` selects FastAPI and builds the React assets; no second frontend service is needed.
3. Add `DATABASE_URL`, the stable production `PUBLIC_URL`, `AI_PROVIDER` and your provider keys in the project's environment settings. Leave optional keys blank or unset.
4. Deploy, open `/health`, then run the live smoke and MCP client commands above. Test the app on the stable production URL after environment changes are redeployed.

The build copies hashed assets to Vercel's static directory. HTML is served with `no-store` so deployments reference their current asset names. Database initialization uses a Postgres advisory lock to avoid concurrent cold-start races. Live streams are finite and reconnect; hosting duration and provider quotas still apply.

## Source map

| Path | Responsibility |
| --- | --- |
| `api.py`, `auth.py` | REST, account sessions, private chat display and streaming. |
| `mcp_server.py`, `tool_schemas.py` | Official MCP server, authentication and typed tool contracts. |
| `commerce.py`, `guardrails.py` | Shared ordering operations and deterministic policy checks. |
| `genie.py` | Bounded model/tool loop, confirmation gates and provider fallback. |
| `models.py`, `db.py`, `data/` | Persistent state, database setup and seed catalog. |
| `chat_execution.py`, `request_receipts.py` | Non-blocking stream execution and durable response recovery. |
| `web/src/` | Account forms, chat, cart, saved orders and responsive styles. |
| `tests/`, `scripts/`, `evaluation/` | Regression tests, repeatable live checks and raw measurements. |
| `docs/` | Evaluation evidence, code guide and failure notes. |

[SPEC.md](SPEC.md) records the product contract; [TASKS.md](TASKS.md) tracks implementation. [ARCHITECTURE.md](ARCHITECTURE.md) explains the data model, timing and trade-offs.

## Limits and development notes

This is a catalog-backed demonstration. Signup does not send email, verify addresses or offer password reset. There are no payments, real deliveries, voice input or shared group carts. ETA uses city-centre coordinates and a travel-speed estimate; simulated status transitions occur at 1, 3, 8 and 15 minutes. Provider output and availability vary, so deterministic guards remain authoritative. Unknown allergies cannot be verified and are refused rather than guessed.

The open test-token endpoint, public demo login and model-backed chat are designed for a demonstration. Before operating a public commercial service, add abuse controls, account recovery and verified delivery/payment integrations.

AI assistance was used for planning, code changes, debugging and test tooling; the [assistance record](docs/DEVELOPMENT.md#ai-assistance-record) maps that work to its verification. The implementation keeps safety rules explicit and independently testable; [engineering failure notes](docs/FAILURES.md) explain concrete fixes. Photo credit: [Unsplash](https://unsplash.com/photos/a-plate-of-food-5oF7d_hPJG4).
