// A small markdown renderer for specs and agent messages: headings, lists, code, quotes,
// paragraphs, and inline code, bold, italics and http links. Text is escaped first.
const escape = (text) => text.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");

function inline(text) {
  return escape(text)
    .replace(/`([^`]+)`/g, "<code>$1</code>")
    .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
    .replace(/(^|[\s(])\*([^*\s][^*]*)\*/g, "$1<em>$2</em>")
    .replace(/\[([^\]]+)\]\((https?:\/\/[^)\s]+)\)/g, '<a href="$2" target="_blank" rel="noopener">$1</a>');
}

function list(lines, ordered) {
  const tag = ordered ? "ol" : "ul";
  const items = lines.map((line) => `<li>${inline(line.replace(/^\s*(?:[-*]|\d+\.)\s+(\[[ x]\]\s+)?/, (_m, box) => (box ? (box.includes("x") ? "☑ " : "☐ ") : "")))}</li>`);
  return `<${tag}>${items.join("")}</${tag}>`;
}

export function markdown(source) {
  const lines = String(source ?? "").replace(/\r\n/g, "\n").split("\n");
  const out = [];
  let index = 0;
  while (index < lines.length) {
    const line = lines[index];
    if (/^```/.test(line)) {
      const body = [];
      index += 1;
      while (index < lines.length && !/^```/.test(lines[index])) body.push(lines[index++]);
      out.push(`<pre><code>${escape(body.join("\n"))}</code></pre>`);
      index += 1;
      continue;
    }
    const heading = line.match(/^(#{1,4})\s+(.*)$/);
    if (heading) {
      const level = Math.min(heading[1].length + 1, 5);
      out.push(`<h${level}>${inline(heading[2])}</h${level}>`);
      index += 1;
      continue;
    }
    for (const [pattern, ordered] of [[/^\s*[-*]\s+/, false], [/^\s*\d+\.\s+/, true]]) {
      if (!pattern.test(line)) continue;
      const items = [];
      while (index < lines.length && pattern.test(lines[index])) items.push(lines[index++]);
      out.push(list(items, ordered));
    }
    if (index < lines.length && /^>\s?/.test(lines[index])) {
      const quote = [];
      while (index < lines.length && /^>\s?/.test(lines[index])) quote.push(lines[index++].replace(/^>\s?/, ""));
      out.push(`<blockquote>${inline(quote.join(" "))}</blockquote>`);
      continue;
    }
    if (index >= lines.length || /^(```|#{1,4}\s|\s*[-*]\s+|\s*\d+\.\s+|>)/.test(lines[index])) continue;
    const paragraph = [];
    while (index < lines.length && lines[index].trim() && !/^(```|#{1,4}\s|\s*[-*]\s+|\s*\d+\.\s+|>)/.test(lines[index])) paragraph.push(lines[index++]);
    if (paragraph.length) out.push(`<p>${inline(paragraph.join(" "))}</p>`);
    else index += 1;
  }
  return out.join("");
}
