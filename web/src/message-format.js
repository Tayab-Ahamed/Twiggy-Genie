const TOKEN_PATTERN = /(\*\*[^*]+\*\*|__[^_]+__|`[^`]+`|\*[^*]+\*|_[^_]+_)/g;

function parseInline(text) {
  return text.split(TOKEN_PATTERN).filter(Boolean).map((part) => {
    if ((part.startsWith("**") && part.endsWith("**")) || (part.startsWith("__") && part.endsWith("__"))) {
      return { type: "strong", text: part.slice(2, -2) };
    }
    if (part.startsWith("`") && part.endsWith("`")) return { type: "code", text: part.slice(1, -1) };
    if ((part.startsWith("*") && part.endsWith("*")) || (part.startsWith("_") && part.endsWith("_"))) {
      return { type: "em", text: part.slice(1, -1) };
    }
    return { type: "text", text: part };
  });
}

function tableCells(line) {
  const row = line?.trim();
  if (!row?.startsWith("|") || !row.endsWith("|")) return [];
  return row.slice(1, -1).split("|").map((cell) => cell.trim());
}

export function parseMessage(text) {
  const blocks = [];
  let paragraph = [];
  let list = null;
  const flushParagraph = () => {
    if (paragraph.length) {
      blocks.push({ type: "paragraph", children: parseInline(paragraph.join(" ")) });
      paragraph = [];
    }
  };
  const flushList = () => {
    if (list) {
      blocks.push({ type: list.ordered ? "ordered-list" : "unordered-list", items: list.items.map(parseInline) });
      list = null;
    }
  };

  const lines = text.split("\n");
  for (let index = 0; index < lines.length; index += 1) {
    const line = lines[index];
    const headers = tableCells(line);
    const dividers = tableCells(lines[index + 1]);
    if (headers.length > 1 && headers.length === dividers.length
        && dividers.every((cell) => /^:?-{3,}:?$/.test(cell))) {
      flushParagraph();
      flushList();
      const rows = [];
      index += 1;
      let cells = tableCells(lines[index + 1]);
      while (cells.length === headers.length) {
        rows.push(cells.map(parseInline));
        index += 1;
        cells = tableCells(lines[index + 1]);
      }
      blocks.push({ type: "table", headers: headers.map(parseInline), rows });
      continue;
    }
    const match = line.match(/^\s*(?:(- |\* |\+ )|(\d+[.)]\s+))(.+)$/);
    if (match) {
      flushParagraph();
      const ordered = Boolean(match[2]);
      if (list && list.ordered !== ordered) flushList();
      if (!list) list = { ordered, items: [] };
      list.items.push(match[3]);
      continue;
    }
    flushList();
    if (!line.trim()) flushParagraph();
    else paragraph.push(line.trim());
  }
  flushList();
  flushParagraph();
  return blocks;
}
