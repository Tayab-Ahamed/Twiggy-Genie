# Twiggy Genie

Task 1 scaffold for the India AI Open Round 2 build.

## Local setup

1. Copy `.env.example` to `.env` and set `DATABASE_URL`.
2. Install Python dependencies with `python -m pip install -r requirements.txt`.
3. Build the Vite shell with `npm install --prefix web` and `npm run build --prefix web`.
4. Seed the dataset with `python scripts/seed.py`.
5. Run the service with `uvicorn app:app --reload`.

The temporary MCP spike is at `/mcp`. Its task 1 test token is `good` unless `MCP_SPIKE_TOKEN` is set. Task 3 replaces this with per-user short-lived MCP tokens; do not use this temporary token for a production ordering flow.
