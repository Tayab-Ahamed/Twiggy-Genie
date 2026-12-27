# Implementation checklist

Work on one item at a time. Preserve the contracts in SPEC.md, run the relevant checks and make a small commit after each completed change.

## Foundation

- [x] 1. Scaffold FastAPI, database models, environment template and health endpoint. Seed 120 restaurants and 3,000 dishes with stable IDs.
- [x] 2. Deploy the single FastAPI/React service and authenticated `/mcp` endpoint to Vercel with Neon Postgres.
- [x] 3. Add cookie signup/login/logout, editable preferences and fresh evaluation tokens. Enforce user ownership.
- [x] 4. Centralize diet, allergen, availability and confirmation rules in `guardrails.py`.

## Ordering

- [x] 5. Implement shared commerce services and REST routes for search, menus, cart edits, preview, placement, tracking and cancellation.
- [x] 6. Expose the eight typed MCP tools and verify a live official SDK client.
- [x] 7. Test injected descriptions, closed restaurants, diet/allergen conflicts and expired, reused, foreign or stale confirmations.
- [x] 8. Add a short Gemini-first/Groq-fallback tool loop, clarification, persistent conversations and code-enforced explicit confirmation.
- [x] 9. Build streamed chat, visible tool activity, cart controls and time-derived order updates.

## Verification and maintenance

- [x] 10. Run all 40 catalog requests against production. Check saved state and report failures, safety violations, latency, tool calls and estimated cost.
- [x] 11. Fix observed failures and retain regression tests and [engineering notes](docs/FAILURES.md).
- [x] 12. Document setup, environment variables, demo access, architecture, limitations and reproducible checks. Scan tracked files and Git history for secrets.
- [x] 13. Restore private conversation history and valid review stages after refresh without exposing credentials or confirmation IDs.
- [x] 14. Refine account forms, phone navigation, exact menu selection, cart editing, review controls, saved order details and stream recovery.
- [x] 15. Check hosted desktop and phone journeys, including separate high-value confirmation and refusal.
- [x] 16. Complete the final hosted regression pass, organize project documentation and publish the verified fixes with the recorded limitations.

Current release-specific evidence is recorded in [docs/EVALUATION.md](docs/EVALUATION.md). Original fixture conflicts remain visible in raw results; separate retests are never added together into a synthetic pass rate. Preference memory and Hinglish support are implemented. Email delivery, voice and shared carts are future work.

The earlier `368dab5` audit fixed expected checkout explanations, narrow-screen heading spacing and terminal stream handling. Runtime `368dab5` passes 86 Python tests, 8 frontend tests, build/secret checks and the live checkout/SDK/Inspector suite. The full SSE run is 35/40 with all states checked and zero safety violations: three catalog conflicts and two intermittent timeouts remain recorded. Those results are retained as historical evidence; the later reliability tasks below supersede that release.

## Reliability and product walkthrough

- [x] 17. Add safe request-stage diagnostics and bounded recovery for stalled REST/chat requests. Verify no duplicate mutation execution; retain the original hosted transport failures as historical evidence.
- [x] 18. Produce a setup and product walkthrough video from real app screens, verify the exported artifact, and add a working preview/link and chapters to README.md.

The initial walkthrough release passed 88 Python and 13 frontend tests, including video byte-range playback. The hosted player provides captions, a transcript and chapter links; media is served independently of the database.

- [x] 19. Isolate synchronous database work from HTTP streaming, cancel disconnected chat workers, bound Postgres connections and avoid frozen connection reuse. Verify heartbeat and cancellation regressions.
- [x] 20. Repeat the complete live regression, review desktop/phone ordering and video playback, and publish release-specific evidence.

- [x] 21. Persist authenticated request receipts; retrieve lost REST/MCP/chat results using the same key, preserve confirmation gates, and test that cart/order operations execute once.
- [x] 22. Verify the deployed release from an independent hosted runner, archive the complete reports, and repeat the browser/media checks.

- [x] 23. Handle observed provider throttling with supported model fallbacks, bounded Retry-After handling and a provider choice retained within each turn. Test the model routing without bypassing commerce guards.

- [x] 24. Correct a verified live response that stopped at suggestions after an explicit request to choose. Give the model one bounded follow-through attempt only when search has matching dishes; preserve options-only requests and the explicit order confirmation gate.

- [x] 25. Require an actual cart tool call in that follow-through round and reject a provider response that contains only a promise. Do not force substitutes for named dishes or restaurants; retain the complete failed run and regression tests.

- [x] 26. Preserve an explicit replacement quantity and remove a single unambiguous cart item through MCP without a model call. Require the live checkout check to verify the replacement quantity, with provider-independent regressions.

- [x] 27. Add a manual checkout/recovery scope to hosted verification so exact cart-edit fixes can be checked independently without spending another full model-evaluation quota. Preserve full evaluation as the default and keep its original gate.

- [x] 28. Publish the complete full-run report, separate final checkout/recovery evidence, updated setup/architecture notes and verified walkthrough links.

Final evidence: 113 Python tests, 15 frontend tests, build and full-history secret scan pass. Full model runtime `6a425a0` recorded 37/40, all forty states and zero safety violations. Final code `8c79f9c` passed the separate hosted checkout, SDK/Inspector and twenty response-loss journeys. Three catalog conflicts remain in the raw score; historical failures are retained. The published walkthrough was reviewed and played on the live site.
