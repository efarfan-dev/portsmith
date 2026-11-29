/* Draws the dot-matrix headlines and labels used across Portsmith pages. */
/* Dot-matrix headline: text drawn as lit contacts on a faint grid, in the app's own display style. */
const GLYPH = {
  A: "01110 10001 10001 11111 10001 10001 10001", B: "11110 10001 10001 11110 10001 10001 11110", C: "01111 10000 10000 10000 10000 10000 01111",
  D: "11110 10001 10001 10001 10001 10001 11110", E: "11111 10000 10000 11110 10000 10000 11111", F: "11111 10000 10000 11110 10000 10000 10000",
  G: "01111 10000 10000 10111 10001 10001 01110", H: "10001 10001 10001 11111 10001 10001 10001", I: "11111 00100 00100 00100 00100 00100 11111",
  J: "00111 00010 00010 00010 00010 10010 01100", K: "10001 10010 10100 11000 10100 10010 10001", L: "10000 10000 10000 10000 10000 10000 11111",
  M: "10001 11011 10101 10101 10001 10001 10001", N: "10001 11001 11001 10101 10011 10011 10001", O: "01110 10001 10001 10001 10001 10001 01110",
  P: "11110 10001 10001 11110 10000 10000 10000", Q: "01110 10001 10001 10001 10101 10010 01101", R: "11110 10001 10001 11110 10100 10010 10001",
  S: "01111 10000 10000 01110 00001 00001 11110", T: "11111 00100 00100 00100 00100 00100 00100", U: "10001 10001 10001 10001 10001 10001 01110",
  V: "10001 10001 10001 10001 10001 01010 00100", W: "10001 10001 10001 10101 10101 10101 01010", X: "10001 10001 01010 00100 01010 10001 10001",
  Y: "10001 10001 01010 00100 00100 00100 00100", Z: "11111 00001 00010 00100 01000 10000 11111", " ": "00000 00000 00000 00000 00000 00000 00000",
};
const FOIL = [[255, 255, 255], [238, 255, 247], [208, 248, 228], [176, 240, 211]];
const foil = t => {
  const f = Math.min(.999, Math.max(0, t)) * (FOIL.length - 1), i = Math.floor(f), k = f - i;
  return "rgb(" + FOIL[i].map((c, n) => Math.round(c + (FOIL[i + 1][n] - c) * k)).join(",") + ")";
};

export function supported(lines) {return lines.length > 0 && lines.every(line => [...line].every(ch => GLYPH[ch]));}
export function buildMatrix(lines) {
  const SVG = "http://www.w3.org/2000/svg", cols = Math.max(...lines.map(l => l.length * 6 - 1)), rows = lines.length * 7 + (lines.length - 1) * 3;
  const svg = document.createElementNS(SVG, "svg"), id = "up-matrix-grid-" + Math.random().toString(36).slice(2, 8);
  svg.setAttribute("viewBox", `-1 -1 ${cols + 2} ${rows + 2}`); svg.setAttribute("class", "up-matrix"); svg.setAttribute("aria-hidden", "true");
  const defs = document.createElementNS(SVG, "defs"), pattern = document.createElementNS(SVG, "pattern"), dot = document.createElementNS(SVG, "circle");
  pattern.setAttribute("id", id); pattern.setAttribute("width", "1"); pattern.setAttribute("height", "1"); pattern.setAttribute("patternUnits", "userSpaceOnUse");
  dot.setAttribute("cx", ".5"); dot.setAttribute("cy", ".5"); dot.setAttribute("r", ".17"); dot.setAttribute("class", "off");
  pattern.append(dot); defs.append(pattern);
  const grid = document.createElementNS(SVG, "rect");
  grid.setAttribute("x", "0"); grid.setAttribute("y", "0"); grid.setAttribute("width", cols); grid.setAttribute("height", rows); grid.setAttribute("fill", `url(#${id})`);
  svg.append(defs, grid);
  lines.forEach((line, n) => [...line].forEach((ch, i) => GLYPH[ch].split(" ").forEach((row, y) => {
    for (let x = 0; x < 5; x++) {
      if (row[x] !== "1") continue;
      const cx = i * 6 + x, lit = document.createElementNS(SVG, "circle");
      lit.setAttribute("cx", cx + .5); lit.setAttribute("cy", n * 10 + y + .5); lit.setAttribute("r", ".4"); lit.setAttribute("class", "on");
      lit.setAttribute("fill", foil(cx / cols * .9 + (n ? .1 : 0)));
      lit.style.setProperty("--x", cx);
      svg.append(lit);
    }
  })));
  return svg;
}
