/* Draws processor and platform connections on New Check and Workbench. */
import { el } from "./ui.js";
import { environmentName } from "./environments.js";

export function architectureName(cpu) {
  return ({arm64:"ARM64",x86_64:"x86-64",riscv64:"RISC-V 64",i686:"x86 32-bit"})[cpu] || cpu || "Unspecified";
}

export function processorConnection({stage, run}) {
  if (!run?.id || !["baseline_running", "testing"].includes(stage)) return "idle";
  if (run.status === "in_progress") return "running";
  return run.status === "queued" ? "queued" : "idle";
}

// Share the ink filter and die reflection across all processors on the page.
function mountProcessorInk() {
  if (document.getElementById("processor-ink")) return;
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("class", "processor-filter-defs");
  svg.setAttribute("width", "0");
  svg.setAttribute("height", "0");
  svg.setAttribute("aria-hidden", "true");
  svg.setAttribute("focusable", "false");
  svg.innerHTML = `<defs><filter id="processor-ink" color-interpolation-filters="sRGB">
    <feColorMatrix type="matrix" values="1 0 0 0 0  0 1 0 0 0  0 0 1 0 0  2 3 2 0 -0.65"/>
  </filter>
  </defs>`;
  document.body.prepend(svg);
}

let processorNumber = 0;

// Each lead starts at a package pin. Draw the travelling charge on the same copper.
const outputLeads = [
  "M40 -25h6l13 -13h24l5 -5h12", "M40 -18h11l11 -11h23",
  "M40 -11h16l8 -8h23l6 6h13", "M40 -4h22l5 -5h28",
  "M40 6.5h22l8 8h23", "M40 13.5h15l10 10h33",
  "M40 20.5h10l13 13h17l5 5h12", "M-11 -40v-6l-11 -11h-28",
  "M-4 -40v-9l-13 -13h-19", "M17 40v5l11 11h27",
  "M24 40v4l8 8h13"
];

// The workbench routes the outer leads between these contacts and the lane frame.
function panelProcessor() {
  const print = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  print.setAttribute("class", "panel-processor");
  print.setAttribute("viewBox", "0 0 260 160");
  print.setAttribute("aria-hidden", "true");
  print.setAttribute("focusable", "false");
  const id = "workbench-die-" + ++processorNumber;
  const face = "M-24 -30H24L30 -24V24L24 30H-24L-30 24V-24Z";
  const rim = "M-28 -34H28L34 -28V28L28 34H-28L-34 28V-28Z";
  let pins = "";
  for (let p=-25; p<=25; p+=3.5) pins += `M${p} -40v6 M${p} 34v6 M-40 ${p}h6 M34 ${p}h6 `;
  print.innerHTML = `
    <defs>
      <linearGradient id="${id}-face" x1="0" y1="0" x2=".92" y2="1">
        <stop stop-color="var(--board-wire)"/><stop offset=".29" stop-color="var(--board-base)"/>
        <stop offset=".67" stop-color="var(--board-rim)"/><stop offset="1" stop-color="var(--board-console)"/>
      </linearGradient>
      <radialGradient id="${id}-bounce">
        <stop stop-color="var(--board-metal)" stop-opacity=".25"/>
        <stop offset=".62" stop-color="var(--board-metal)" stop-opacity=".13"/>
        <stop offset="1" stop-color="var(--board-metal)" stop-opacity="0"/>
      </radialGradient>
      <filter id="${id}-blur" x="-40%" y="-40%" width="180%" height="180%"><feGaussianBlur stdDeviation="3.5"/></filter>
      <clipPath id="${id}-clip"><path d="${face}"/></clipPath>
      <marker id="${id}-via" markerUnits="userSpaceOnUse" markerWidth="4" markerHeight="4" refX="2" refY="2"><circle cx="2" cy="2" r="1.35" fill="var(--board-wire)"/></marker>
    </defs>
    <g class="processor-contacts" fill="none" stroke="none">
      <circle cx="88" cy="59" r="1" data-pin="0"/><circle cx="88" cy="73" r="1" data-pin="1"/>
      <circle cx="88" cy="87" r="1" data-pin="2"/><circle cx="88" cy="101" r="1" data-pin="3"/>
      <circle cx="192" cy="80" r="1" data-pad="edge"/>
    </g>
    <g transform="translate(140 80) scale(1.3)" fill="none" stroke="var(--board-wire)" stroke-linejoin="round">
      <g class="die-reflection">
        <ellipse cy="4" rx="70" ry="56" fill="url(#${id}-bounce)" stroke="none"/>
        <path d="${rim}" stroke="currentColor" stroke-width="4" opacity=".64" filter="url(#${id}-blur)"/>
        <path d="M-31 27l6 6h50l6-6" stroke="var(--board-hi)" stroke-width="2" opacity=".42" transform="translate(0 3)" filter="url(#${id}-blur)"/>
      </g>
      <path d="M-49 -5V-23L-24 -48H9M15 -48h8l24 24v11M48 7v16L23 48H4M-10 48h-13l-25 -25v-9" opacity=".78"/>
      <circle r="49" stroke="currentColor" stroke-width=".65" stroke-dasharray="1 5" opacity=".58"/>
      <g class="die-fanout" stroke-width=".82">
        ${outputLeads.map((d,i) => `<path d="${d}" marker-end="url(#${id}-via)" opacity=".77"/>
          ${i % 3 === 0 ? `<path class="die-current" data-phase="${i/3}" d="${d}" pathLength="100" stroke="var(--board-hi)" stroke-width="1.6" stroke-linecap="round" stroke-dasharray="8 105" opacity="0"/>` : ""}`).join("")}
      </g>
      <path d="${rim}" fill="var(--board-base)" stroke="currentColor" stroke-width="1.25"/>
      <path d="${pins}" stroke="currentColor" stroke-width="1.12" opacity=".86"/>
      <path d="${face}" fill="url(#${id}-face)" stroke="var(--board-hi)" stroke-width="1.1"/>
      <g clip-path="url(#${id}-clip)"><path class="die-sheen" d="M-75 -33h9l-29 66h-9z" fill="var(--board-hi)" stroke="none" opacity="0"/></g>
      <path class="processor-state-rim" d="${rim}" stroke="currentColor" stroke-width="2" opacity="0"/>
      <path d="M-27 -23l4 -4H20L-25 18h-2Z" fill="var(--board-hi)" stroke="none" opacity=".065"/>
      <path d="M-24 -14h9l3 3h7M23 15h-8l-4 4H4" stroke-width=".85"/>
      <circle cx="-22" cy="-22" r="1.35" fill="currentColor" stroke="none"/>
    </g>
    <text class="die-name" x="140" y="81" fill="var(--board-ink)" stroke="none" text-anchor="middle" dominant-baseline="central">CPU</text>`;
  return print;
}

export function createCPU({panelLeads = false} = {}) {
  mountProcessorInk();
  const box = el("figure", null, "processor");
  const packageFace = el("div", null, "processor-face");
  const dial = el("span", null, "processor-dial");
  dial.setAttribute("aria-hidden", "true");
  const engraving = el("span", "CPU", "processor-engraving");
  engraving.setAttribute("aria-hidden", "true");
  const trace = el("span", null, "processor-trace");
  trace.setAttribute("aria-hidden", "true");
  const legend = el("figcaption");
  const print = panelLeads ? panelProcessor() : null;
  if (print) {
    packageFace.append(print);
  } else {
    const art = el("img");
    art.src = "/images/processor.webp";
    art.alt = "";
    art.width = 1200;
    art.height = 800;
    packageFace.append(art, dial);
  }
  packageFace.append(engraving, trace);
  box.append(packageFace, legend);
  function setPlatform(side, platform, profiles) {
    const cpu = profiles?.[platform]?.cpu;
    const label = cpu ? architectureName(cpu) : "CPU";
    const environment = environmentName(platform, profiles || {});
    const detail = environment && platform !== "unknown" ? environment
      : side === "Target" ? "Select an OS and CPU" : "Architecture unspecified";
    const caption = side + " · " + detail;
    if (legend.textContent === caption) return;
    if (!panelLeads && legend.textContent && cpu && matchMedia("(prefers-reduced-motion: no-preference)").matches) {
      dial.getAnimations().forEach(animation => animation.cancel());
      dial.animate([
        {transform:"rotate(-42deg)", opacity:.35},
        {transform:"rotate(0)", opacity:1}
      ], {duration:420, easing:"cubic-bezier(.18,.76,.24,1)"});
    }
    legend.replaceChildren(el("span",side,"chip-side"),el("span"," · ","chip-divider"),el("span",detail,"chip-platform"));
    if (print) {
      const name = print.querySelector(".die-name");
      name.textContent = label;
      name.classList.toggle("long-architecture", label.length > 5);
    }
    engraving.textContent = label;
    engraving.classList.toggle("long-architecture", label.length > 5);
    box.dataset.assigned = String(Boolean(cpu));
  }
  function update(value, profiles) {
    const stage = value.state.stage === "attention" ? value.state.resume_stage : value.state.stage;
    const original = ["baseline", "baseline_running"].includes(stage);
    setPlatform(original ? "Original" : "Target", original ? value.plan.original : value.root.document.target, profiles);
    const connection = processorConnection(value.state);
    if (box.dataset.connection !== connection) box.dataset.connection = connection;
  }
  return {box, update, setPlatform};
}
