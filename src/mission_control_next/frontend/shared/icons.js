/* Supplies the line icons for controls and readouts across Portsmith pages. */
// One authored 20px line-icon family.
const paths = {
  speaker: "M2 8h4l4-4v12l-4-4H2zM13 7a4 4 0 0 1 0 6m2-9a8 8 0 0 1 0 12",
  pencil: "m3 13 9-9 4 4-9 9-5 1zM10 6l4 4",
  undo: "M3 8h8a5 5 0 0 1 0 10M3 8l4-4M3 8l4 4",
  chat: "M3 3h14v10H9l-5 4v-4H3zM6 7h8M6 10h5",
  sensor: "M2 10h3l2-5 4 11 2-8 2 2h3",
  mapped: "M3 3h6v14H3zM3 8h6M3 12h6M12 6h5v8h-5zM9 8l3-2M9 12l3 2",
  receipt: "M5 2l2 1 2-1 2 1 2-1 2 1v15l-2-1-2 1-2-1-2 1-2-1zM8 6h4M8 9h4M8 13h2",
  history: "M3 9a7 7 0 1 1 1 5M2 4v5h5m3-4v5l3 2",
  appWindow: "M2 5a2 2 0 0 1 2-2h12a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2zM2 7h16M6 4v2M9 4v2",
  terminal: "M3 5l5 5-5 5m7 0h7",
  diff: "M4 6h6M7 3v6m4 5h6",
  upload: "M10 13V3m-4 4 4-4 4 4M3 13v4h14v-4",
  download: "M10 2v10m-4-4 4 4 4-4M3 13v4h14v-4",
  lock: "M5 9h10v8H5zM7 9V6a3 3 0 0 1 6 0v3m-3 3v2",
  mark: "M2 6h5v8H2zM13 6h5v8h-5zM7 10h6M4 3v3m0 8v3m12-14v3m0 8v3",
  plus: "M10 4v12M4 10h12",
  projects: "M2 5h6l2 2h8v10H2z",
  trash: "M3 5h14M7 5V3h6v2M5 5l.8 12h8.4L15 5M8.5 8v6m3-6v6",
  settings: "M3 5h14M3 15h14M7 2v6M13 12v6",
  operations: "M2 15h16M4 15V6h5v9M12 15V3h4v12M6 9h1M14 6h1",
  more: "M4 9v2M10 9v2M16 9v2",
  refresh: "M16 7a6 6 0 1 0 0 7M16 3v4h-4",
  memory: "M2 5h16v9H2zM5 8h3v3H5zm7 0h3v3h-3zM4 14v2m3-2v2m3-2v2m3-2v2m3-2v2",
  search: "M14 9a5 5 0 1 1-10 0 5 5 0 0 1 10 0zm-1 4 4 4",
  chevron: "m7 4 6 6-6 6",
  arrow: "M4 10h12M12 6l4 4-4 4",
  close: "M5 5l10 10M15 5L5 15",
  file: "M5 2h7l4 4v12H5zM12 2v5h4M8 11h5M8 14h5",
  expand: "M3 7V3h4M13 3h4v4M17 13v4h-4M7 17H3v-4",
  check: "M4 10l4 4 8-8",
};
// The rail glyphs have independently moving parts. Other icons use one stroke.
const railGlyphs = {
  "rail-create": '<path d="M10 3.5v13"/><path d="M3.5 10h13"/>',
  "rail-projects": '<path d="M2 15.5V5a1 1 0 0 1 1-1h4.5L10 6.5h6.5a1 1 0 0 1 1 1V9"/><path class="folder-lid" d="M2.3 9h15.8l-1.5 7H3.8z"/>',
  "rail-settings": '<path d="M2.5 6h15m-15 8h15"/><rect class="slider-top" x="5" y="3.5" width="3.5" height="5" rx="1"/><rect class="slider-bottom" x="11.5" y="11.5" width="3.5" height="5" rx="1"/>',
};
export function icon(name) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", "0 0 20 20");
  svg.setAttribute("aria-hidden", "true");
  svg.innerHTML = railGlyphs[name] || `<path d="${paths[name] || paths.file}"/>`;
  return svg;
}
