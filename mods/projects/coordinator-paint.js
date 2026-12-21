// Replays a terminal's attach paint (hc attach's first bytes) into rows of cells that remember
// whether they were drawn grey: dim, or a grey foreground. Only what the paint uses is handled:
// text, CR/LF, cursor moves, REP, erase and SGR; any other escape is skipped.
const ESC = "\x1b";

function csiEnd(paint, start) {
  for (let i = start; i < paint.length; i++) {
    const code = paint.charCodeAt(i);
    if (code >= 0x40 && code <= 0x7e) return i;
  }
  return paint.length;
}

function stringEnd(paint, start) {
  for (let i = start; i < paint.length; i++) {
    if (paint[i] === "\x07") return i;
    if (paint[i] === ESC && paint[i + 1] === "\\") return i + 1;
  }
  return paint.length;
}

const greyLevel = (level) => level >= 64 && level <= 200;
const greyRgb = ([r, g, b]) => r === g && g === b && greyLevel(r);
const grey256 = (index) => index === 8 || (index >= 236 && index <= 250);

// Colon sub-parameters (38:2::r:g:b) stay inside one parameter; semicolon colors take the next ones.
function applySgr(params, style) {
  const parts = params === "" ? ["0"] : params.split(";");
  const next = { ...style };
  for (let i = 0; i < parts.length; i++) {
    const [code, ...sub] = parts[i].split(":").map((n) => Number(n) || 0);
    if (code === 38 || code === 48 || code === 58) {
      const args = sub.length > 0 ? sub : parts.slice(i + 1, i + 5).map(Number);
      const rgb = args[0] === 2 ? args.slice(-3) : null;
      if (code === 38) next.greyColor = rgb ? greyRgb(rgb) : args[0] === 5 && grey256(args[1]);
      if (sub.length === 0) i += args[0] === 2 ? 4 : 2;
      continue;
    }
    if (code === 0) Object.assign(next, { dim: false, greyColor: false });
    else if (code === 22) next.dim = false;
    else if (code === 2) next.dim = true;
    else if (code === 39) next.greyColor = false;
    else if (code === 90) next.greyColor = true;
    else if ((code >= 30 && code <= 37) || (code >= 91 && code <= 97)) next.greyColor = false;
  }
  return next;
}

export function paintRows(paint) {
  const rows = [];
  let row = 0;
  let col = 0;
  let style = { dim: false, greyColor: false };
  let last = null;
  const put = (text) => {
    rows[row] ??= [];
    rows[row][col] = { text, grey: style.dim || style.greyColor };
    col++;
    last = text;
  };
  const erase = (mode) => {
    if (!rows[row]) return;
    if (mode === 2) rows[row] = [];
    else if (mode === 0) rows[row].length = Math.min(rows[row].length, col);
  };
  for (let i = 0; i < paint.length; i++) {
    const char = paint[i];
    if (char === "\r") col = 0;
    else if (char === "\n") row++;
    else if (char === ESC) {
      const kind = paint[i + 1];
      if (kind === "[") {
        const end = csiEnd(paint, i + 2);
        const params = paint.slice(i + 2, end);
        const final = paint[end];
        const numbers = params.split(";").map((n) => Number(n) || 0);
        if (/^[\d;:]*$/.test(params)) {
          if (final === "m") style = applySgr(params, style);
          else if (final === "H" || final === "f") [row, col] = [Math.max(numbers[0], 1) - 1, Math.max(numbers[1] ?? 1, 1) - 1];
          else if (final === "G") col = Math.max(numbers[0], 1) - 1;
          else if (final === "B") row += Math.max(numbers[0], 1);
          else if (final === "A") row = Math.max(row - Math.max(numbers[0], 1), 0);
          else if (final === "C") col += Math.max(numbers[0], 1);
          else if (final === "b" && last !== null) for (let n = Math.max(numbers[0], 1); n > 0; n--) put(last);
          else if (final === "K") erase(numbers[0]);
          else if (final === "J" && numbers[0] === 2) rows.length = 0;
        }
        i = end;
      } else if (kind === "]" || kind === "P" || kind === "_") i = stringEnd(paint, i + 2);
      else if (kind === "(" || kind === ")") i += 2;
      else i += 1;
    } else if (char.charCodeAt(0) >= 0x20) put(char);
  }
  // Array.from fills the rows the cursor skipped; map would leave them as holes.
  return Array.from(rows, (cells) => cells ?? []);
}

export const rowText = (cells) => Array.from(cells, (cell) => cell?.text ?? " ").join("");
export const typedText = (cells) => Array.from(cells, (cell) => (cell && !cell.grey ? cell.text : " ")).join("");
