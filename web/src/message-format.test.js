import assert from "node:assert/strict";
import test from "node:test";

import { parseMessage } from "./message-format.js";

test("parses paragraphs, bold dish names, and bullet lists", () => {
  assert.deepEqual(parseMessage("Options:\n- **Idli Sambar**: ₹286\n- Lemon Rice: ₹228"), [
    { type: "paragraph", children: [{ type: "text", text: "Options:" }] },
    { type: "unordered-list", items: [
      [{ type: "strong", text: "Idli Sambar" }, { type: "text", text: ": ₹286" }],
      [{ type: "text", text: "Lemon Rice: ₹228" }],
    ] },
  ]);
});

test("parses ordered lists, emphasis, and inline code", () => {
  assert.deepEqual(parseMessage("1. *First*\n2) Use `D0001`"), [
    { type: "ordered-list", items: [
      [{ type: "em", text: "First" }],
      [{ type: "text", text: "Use " }, { type: "code", text: "D0001" }],
    ] },
  ]);
});

test("keeps HTML-looking output as inert text", () => {
  assert.deepEqual(parseMessage("<img src=x onerror=alert(1)>"), [
    { type: "paragraph", children: [{ type: "text", text: "<img src=x onerror=alert(1)>" }] },
  ]);
});

test("renders model comparison tables and keeps the closing paragraph separate", () => {
  const blocks = parseMessage("A few options\n| Dish | Price |\n| :--- | ---: |\n| **Idli** | ₹120 |\nPick a dish.");
  assert.deepEqual(blocks.map((block) => block.type), ["paragraph", "table", "paragraph"]);
  assert.deepEqual(blocks[1].rows, [[[{ type: "strong", text: "Idli" }], [{ type: "text", text: "₹120" }]]]);
});
