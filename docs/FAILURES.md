# Failures that changed the implementation

Before durable request receipts were added, a capture session reproduced a normal sign-out request remaining busy. REST calls previously had no deadline, and an idle chat reader could also wait indefinitely. REST now has a 20-second deadline through JSON-body parsing; chat has a 20-second connection deadline and a 20-second idle deadline that resets on incoming bytes, including heartbeats. Interrupted or malformed responses never count as successful mutations, and that earlier release did not retry delivery. The recovery message tells customers to reload saved state first. Tests reproduce the stalled-reader and unreadable-response behavior before the fix. This bounds the customer-facing failure without claiming to have eliminated all upstream transport stalls.

The final streaming review found that the browser and evaluator kept reading until HTTP closure even after a complete `done` event. A completed reply could therefore remain busy when a connection stayed open. New tests hold the connection open after sending completion; both readers stalled before the fix and finish promptly afterward. The readers now stop at `done` and close the stream. Truncated responses still fail, and no mutation is replayed. Hosted timeouts are retained in evaluation history because this reproduced weakness does not prove their individual cause.

A final hosted phone check found that an over-budget review was safely blocked but displayed only “Error executing tool preview_order.” The MCP SDK masks unexpected exceptions, and the wrapper had classified deliberate commerce refusals as ordinary ValueError exceptions. It now raises the SDK's ToolError only for known CommerceError refusals. Genie removes the SDK prefix so customers see the actual limit, empty-cart or delivery explanation. Regression checks exercise the real MCP route and verify that unexpected internal diagnostics remain hidden.

The live MCP check caught a parameter collision: the tool's new `operation` argument reached a wrapper whose first parameter was also called `operation`. Direct commerce tests passed while MCP adds failed. Renaming the wrapper parameter to `handler` fixed forwarding. The regression test calls the actual `/mcp` route for add, exact quantity and removal.

Live evaluation then showed the model selecting `operation=set` for a new dish. The service rejected it because the line did not exist, and the agent spent its tool rounds retrying. A positive exact quantity now creates an absent line through the normal add path. Existing lines keep exact-quantity semantics. Tests verify that this route still rejects diet and allergen conflicts.

A browser check found that “cancel order…” reached the food-clarification rule. Order tracking and cancellation now bypass that question and reach the MCP tool loop. Recent-order buttons send a tracking request instead of silently subscribing to an already active stream.

The Review order shortcut originally forgot an earlier “under 300” request. It now passes the conversation's price limit to MCP preview, clears old confirmation state and refuses an over-limit cart. The regression test checks the limit and confirms that no usable preview survives a refusal.

Earlier production checks also caught concurrent cold starts trying to create Postgres tables and missing Vite assets. Startup now uses a Postgres transaction advisory lock; the build publishes hashed assets through Vercel's static directory. The HTML shell is not cached, so a new deployment references its current asset names.

Model availability and local connection failures remain visible in evaluation results. Genie can recover a preview after a successful safe cart add if a later provider call fails. It still waits for the customer's explicit confirmation; recovery never places an order.

The UI review caught automatic layout changes being mistaken for the user scrolling away. A large confirmation card could appear below the visible area, and an empty conversation could start scrolled halfway down its welcome content. Scroll intent now comes from wheel, touch or scrollbar interaction; empty conversations start at the top. The second high-value confirmation also uses a compact total-focused layout. The hosted phone check showed its full warning and controls, and declining it left the order unplaced.

## A slow database call stopped streaming heartbeats

A controlled regression inserted a blocking driver-like wait into a chat turn. On the old implementation, no heartbeat reached the consumer until that work completed. The HTTP event loop was running synchronous SQLAlchemy operations; the async MCP verifier also performed synchronous database work.

Chat now runs in a worker with its own database session. The HTTP loop remains free to send progress and heartbeats. MCP authentication and order-status reads also leave the HTTP loop free. Postgres connections are fresh per session rather than retained across serverless freezes, with connection and broken-socket limits. A disconnect test confirms worker cancellation before a later tool can run. Unexpected driver diagnostics are excluded from stream errors. The original hosted timeout reports remain as historical evidence; this regression establishes a concrete application defect without proving that every historical network failure had the same cause.

## Completed streams failed to reach their readers

Request references separated server completion from client delivery. In two model-free checks, the server logged worker completion, terminal event transmission and stream closure within about two seconds, while readers timed out with no data event. Postgres independently held the completed two-message conversations; there were no active locks or connection exhaustion. Database isolation alone did not eliminate this failure.

SSE updates now include legal comment padding to cross intermediary flush thresholds, with `no-store, no-transform` response headers. A repeatable check exercises signup, model-free streaming, one cart add/read and logout without mutation retries. The initial padded release completed twelve of twelve journeys; original failed runs remain archived. Production was subsequently moved beside Neon in Singapore to remove repeated cross-region database latency. These measures are evaluated with new runs rather than rewriting historical failures.

## Recovering a lost response without executing twice

Comment padding and shorter database paths improved delivery but did not eliminate every interrupted connection. Authenticated request receipts now reserve a user-scoped key in Postgres before a REST or MCP mutation runs. The original request saves the result, and a browser or MCP delivery retry uses the same key to retrieve it. A changed body, another user, expiry or an interrupted execution cannot turn that key into a new operation. Authentication and token-issuance responses are excluded.

The first Postgres deployment exposed another portability bug: an insert reservation trusted driver-dependent `rowcount`. It now uses `INSERT ... RETURNING` and checks the returned key. Real MCP tests cover this boundary. An independent hosted probe imports the actual browser transport and deliberately discards successful cart responses and truncates chat streams. It verifies one cart item, one saved two-message turn and one completion after recovery. Historical failed runs remain in the evaluation directory.

## Free-tier model throttling and incomplete follow-through

A hosted run completed all network requests but six conversations received explicit provider 429 failures. Provider routing now honors bounded Retry-After hints, supports a second configured model per provider, and keeps a successful provider/model for the rest of that turn. The complete evaluation runs serially to avoid exhausting shared free-tier capacity. Multiple keys in one organization do not multiply its quota.

A later full run had no transport failures but one model response offered suggestions after the customer said “get me” a meal. Genie now allows one additional model round when an explicit request to choose has verified matching dishes. Options-only and negative requests do not trigger it; empty searches still refuse or offer alternatives. The existing named-dish, diet, allergy and explicit-confirmation guards remain authoritative. Regression tests cover the observed response and the cases that must not change the cart.

The first follow-through reminder still allowed a model to say “I'll add” without returning a tool call. That complete 36/40 run is also retained. The extra round now requires the named cart function, validates that the provider actually returns it and falls back if it does not. The application never treats that prose promise as an action. Tests reproduce an ignored function requirement and check fallback to a real call.

## Exact edits should not depend on model wording

Inspecting saved state after a passing smoke run showed a missed quantity error: replacing two dosas “with one” idli had sometimes retained quantity two. The smoke check had only asserted the replacement ID. It now checks the exact quantity too. Replacements naming both IDs and single-item removal use a narrow direct MCP path, as exact quantity follow-ups already did. The shared commerce guards still apply, and only a new preview can authorize a later order. Regression tests cover explicit quantity, preserved quantity when unspecified and provider-free removal.

The `6a425a0` hosted run's full forty-intent gate passed at 37/40 with the three catalog conflicts, while its earlier checkout step returned 503 during the model-dependent removal request. That overall workflow remains failed. The final direct-edit path is checked separately on its own deployed revision; a passing retest does not rewrite the failed job or the full-run denominator.
