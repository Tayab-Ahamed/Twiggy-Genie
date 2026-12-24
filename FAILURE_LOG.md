# Failure and fix

During the first commerce test run, three tests failed with `Dish not found` for D0001. The app created its tables, but the test database had no restaurant or dish rows. The route was behaving correctly; the fixture was incomplete.

I changed the shared test client fixture to run the id-preserving seed before yielding the client. The same route tests then passed with the supplied 120 restaurants and 3,000 dishes. I also replaced fixed conversation IDs in Genie tests with UUIDs after a repeat run hit a database uniqueness error. The full suite now passes repeatedly.

This is why a route test needs to control both schema and reference data, and why persistent local test databases need unique test identifiers.

The first live Vercel smoke test also exposed a production-only startup race: two cold function instances both ran Postgres `create_all`, and one failed with a duplicate `pg_type` entry. I put schema creation and seed initialization under one Postgres transaction advisory lock, and changed the initial dataset load to batched inserts. Later live smoke tests passed.

The homepage then rendered its HTML while the newly built JavaScript and CSS assets returned 404, leaving an empty React root. The FastAPI function could read the Vite build, but Vercel had not published the generated files as static assets. The build now copies the hashed files from `web/dist/assets` into `public/assets`, which Vercel serves from its CDN. I also set `Cache-Control: no-store` on the HTML shell after finding that Vercel's packaged file metadata could leave the ETag unchanged between builds. The new production deployment returned the HTML shell with `Cache-Control: no-store`; its hashed JavaScript and CSS assets and `/health` all returned 200. In Edge, the sign-in page rendered, the documented demo login succeeded, and a vegetarian under-₹300 request returned options without adding anything to the cart.

A full visual pass then caught raw Markdown markers in chat answers: the model returned bold dish names and a bulleted list, but the UI displayed the source text. I added a small React renderer for paragraphs, lists, emphasis, and inline code. The renderer uses normal React text nodes, so model output cannot inject HTML. On the production build, the same safe search answer rendered with bold dish names and a real list; the MCP trace expanded correctly, and the browser console reported no errors.

The first remote CI run stopped before pytest could collect any tests. The workflow installed runtime dependencies only, so I added pytest to its install step. GitHub Actions then passed the Python tests, frontend tests, Vite build and secret scan.

The live evaluation showed that a provider outage could interrupt checkout even when the cart and MCP server were healthy. The cart now has a **Review order** button. It sends Genie a request that calls MCP's `preview_order` directly. Genie displays the returned total and applies the same explicit confirmation rules. A separate regression test verifies that a rejection from `place_order` cannot produce an order success message.
