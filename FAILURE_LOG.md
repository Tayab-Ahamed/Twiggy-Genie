# Failures that changed the implementation

The live MCP check caught a parameter collision: the tool's new `operation` argument reached a wrapper whose first parameter was also called `operation`. Direct commerce tests passed while MCP adds failed. Renaming the wrapper parameter to `handler` fixed forwarding. The regression test calls the actual `/mcp` route for add, exact quantity and removal.

Live evaluation then showed the model selecting `operation=set` for a new dish. The service rejected it because the line did not exist, and the agent spent its tool rounds retrying. A positive exact quantity now creates an absent line through the normal add path. Existing lines keep exact-quantity semantics. Tests verify that this route still rejects diet and allergen conflicts.

A browser check found that “cancel order…” reached the food-clarification rule. Order tracking and cancellation now bypass that question and reach the MCP tool loop. Recent-order buttons send a tracking request instead of silently subscribing to an already active stream.

The Review order shortcut originally forgot an earlier “under 300” request. It now passes the conversation's price limit to MCP preview, clears old confirmation state and refuses an over-limit cart. The regression test checks the limit and confirms that no usable preview survives a refusal.

Earlier production checks also caught concurrent cold starts trying to create Postgres tables and missing Vite assets. Startup now uses a Postgres transaction advisory lock; the build publishes hashed assets through Vercel's static directory. The HTML shell is not cached, so a new deployment references its current asset names.

Model availability and local connection failures remain visible in evaluation results. Genie can recover a preview after a successful safe cart add if a later provider call fails. It still waits for the customer's explicit confirmation; recovery never places an order.

The UI review caught automatic layout changes being mistaken for the user scrolling away. A large confirmation card could appear below the visible area, and an empty conversation could start scrolled halfway down its welcome content. Scroll intent now comes from wheel, touch or scrollbar interaction; empty conversations start at the top. The second high-value confirmation also uses a compact total-focused layout. The hosted phone check showed its full warning and controls, and declining it left the order unplaced.
