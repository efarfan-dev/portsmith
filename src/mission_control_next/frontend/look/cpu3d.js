/* Draws the interactive processor on New Check and processor floors in the Workbench. */
/* Interactive 3D processor for New check (Upgraded mode only).
   Sits where the flat processor print is. Pointer tilts it, dragging spins it,
   a click (or Enter) separates its layers, and it powers up when a target is chosen.
   The label mirrors the app's own engraving, so it always shows the real target. */
import { beat, idle } from "./pace.js";
const h = (tag, cls) => {const n = document.createElement(tag); if (cls) n.className = cls; return n;};

/* A panel-wide circuit board: traces fan out from the panel's focal object, jog at 45 degrees,
   end in vias, and carry points of light. Clipped to the panel's own shape and fading with
   distance, so each panel is one scene wired to its own object. */
const NS = "http://www.w3.org/2000/svg";
function seeded(text) {
  let a = 2166136261;
  for (const ch of text) a = Math.imul(a ^ ch.charCodeAt(0), 16777619);
  return () => {
    a = a + 0x6D2B79F5 | 0;
    let t = Math.imul(a ^ a >>> 15, 1 | a);
    t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t;
    return ((t ^ t >>> 14) >>> 0) / 4294967296;
  };
}
function board(seedText, {inner = 92, perSide = 13, pitch = 10.6} = {}) {
  const svg = document.createElementNS(NS, "svg");
  svg.setAttribute("viewBox", "-1500 -1500 3000 3000"); svg.setAttribute("class", "up-board");
  const rand = seeded(seedText), r1 = n => Math.round(n * 10) / 10;
  let d = ""; const vias = [], lit = [];
  for (const [dx, dy] of [[0, -1], [1, 0], [0, 1], [-1, 0]]) {
    const px = -dy, py = dx;                              // unit along this side
    for (let i = 0; i < perSide; i++) {
      const idx = i - (perSide - 1) / 2;
      if (rand() < .16) continue;                          // leave gaps, like a real fan-out
      const sx = dx * inner + px * idx * pitch, sy = dy * inner + py * idx * pitch;
      const turn = idx === 0 ? (rand() < .5 ? -1 : 1) : Math.sign(idx);
      const l1 = 24 + ((perSide - 1) / 2 - Math.abs(idx)) * 13 + rand() * 18;   // inner pins run straight for longer
      const l2 = 28 + Math.abs(idx) * 26 + rand() * 70;                          // then fan out on a 45° jog
      const l3 = 110 + rand() * 900;
      const p1 = [sx + dx * l1, sy + dy * l1];
      const p2 = [p1[0] + (dx + px * turn) * l2, p1[1] + (dy + py * turn) * l2];
      const p3 = [p2[0] + dx * l3, p2[1] + dy * l3];
      const seg = `M${r1(sx)} ${r1(sy)}L${r1(p1[0])} ${r1(p1[1])}L${r1(p2[0])} ${r1(p2[1])}L${r1(p3[0])} ${r1(p3[1])}`;
      d += seg; vias.push(p3);
      if (rand() < .24) lit.push(seg);
    }
  }
  const traces = document.createElementNS(NS, "path");
  traces.setAttribute("class", "tr"); traces.setAttribute("d", d); svg.append(traces);
  for (const [x, y] of vias) {
    const via = document.createElementNS(NS, "circle");
    via.setAttribute("class", "via"); via.setAttribute("cx", r1(x)); via.setAttribute("cy", r1(y)); via.setAttribute("r", "4.5");
    svg.append(via);
  }
  for (const seg of lit) {                                 // points of light travelling outward
    const packet = document.createElementNS(NS, "path");
    packet.setAttribute("class", "pk"); packet.setAttribute("d", seg); packet.setAttribute("pathLength", "100");
    packet.style.setProperty("--d", (3.5 + rand() * 5).toFixed(2) + "s");
    packet.style.setProperty("--w", (-rand() * 8).toFixed(2) + "s");
    svg.append(packet);
  }
  return svg;
}
/* A flat board of lanes: traces that run the full width with 45-degree shifts, some ending in a
   contact. Panels in the same row show windows onto one shared field, so the lanes line up
   across the gaps between them and the row reads as a single board. */
const G = 26, FIELD = {w: 2600, h: 1508};
const fields = new Map();
function lanesField(key) {
  if (fields.has(key)) return fields.get(key);
  /* Every lane sits on a row of the page's dot grid (26px), three or four rows apart. It runs
     straight for a long way, steps one row over at 45 degrees and later steps back, and where
     it breaks, both ends finish in a contact that lands exactly on a dot. */
  const rand = seeded(key), cols = Math.ceil(FIELD.w / G), rows = Math.floor(FIELD.h / G), at = n => n * G + G / 2;
  let d = ""; const vias = [], lit = [];
  for (let row = 1; row < rows; row += 3 + (rand() < .35 ? 1 : 0)) {
    const home = at(row);
    let col = -2 + Math.floor(rand() * 5), y = home, seg = `M${at(col)} ${y}`;
    while (col < cols) {
      col += 7 + Math.floor(rand() * 12); seg += `L${at(col)} ${y}`;
      if (rand() < .22) {
        vias.push([at(col), y]); d += seg; if (rand() < .3) lit.push(seg);
        col += 2 + Math.floor(rand() * 4); seg = `M${at(col)} ${y}`; vias.push([at(col), y]);
        continue;
      }
      y = y === home ? home + (rand() < .5 ? -G : G) : home; col += 1; seg += `L${at(col)} ${y}`;
    }
    d += seg; if (rand() < .3) lit.push(seg);
  }
  const field = {d, vias, lit, rand};
  fields.set(key, field);
  return field;
}
/* One board behind the whole page. The glass panels sit over it: it shows sharp in the gaps
   between panels and softened through the glass, so no line ever runs through a panel's content. */
export function ensurePageBoard() {
  let layer = document.querySelector("body > .up-pageboard");
  if (layer) return layer;
  const field = lanesField("page-board");
  layer = h("div", "up-pageboard"); layer.setAttribute("aria-hidden", "true");
  layer.append(h("i", "up-orb a"), h("i", "up-orb b"), h("i", "up-orb c"));
  const svg = document.createElementNS(NS, "svg");
  svg.setAttribute("viewBox", `0 0 ${FIELD.w} ${FIELD.h}`); svg.setAttribute("class", "up-board up-page");
  const traces = document.createElementNS(NS, "path"); traces.setAttribute("class", "tr"); traces.setAttribute("d", field.d); svg.append(traces);
  for (const [x, y] of field.vias) {
    const via = document.createElementNS(NS, "circle"); via.setAttribute("class", "via");
    via.setAttribute("cx", x); via.setAttribute("cy", y); via.setAttribute("r", "3.6"); svg.append(via);
  }
  field.lit.forEach((seg, i) => {
    for (const cls of ["pk glow", "pk"]) {
      const packet = document.createElementNS(NS, "path"); packet.setAttribute("class", cls); packet.setAttribute("d", seg); packet.setAttribute("pathLength", "100");
      packet.style.setProperty("--d", (9 + (i * 37 % 80) / 10).toFixed(1) + "s"); packet.style.setProperty("--w", (-(i * 53 % 120) / 10).toFixed(1) + "s");
      svg.append(packet);
    }
  });
  layer.append(svg);
  document.body.prepend(layer);
  return layer;
}

export function ensureFloor(panel, shape) {
  let floor = panel.querySelector(":scope > .up-floor");
  if (!floor) {
    floor = h("div", "up-floor"); floor.setAttribute("aria-hidden", "true");
    const pad = h("div", "up-pad");
    pad.append(board((panel.id || panel.className || "panel") + (shape ? "-s" : "-c"), shape));
    floor.append(pad);
    if (getComputedStyle(panel).position === "static") panel.classList.add("up-rel");
    panel.append(floor);
    panel.classList.add("up-floor-host");
  }
  return floor;
}

function slab(cls, {w, t, z, lift}) {
  const s = h("div", "up-slab " + cls);
  for (const [k, v] of Object.entries({"--w": w + "px", "--t": t + "px", "--z": z + "px", "--lift": lift + "px"})) s.style.setProperty(k, v);
  const top = h("div", "up-top");
  s.append(top, h("div", "up-side s-front"), h("div", "up-side s-back"), h("div", "up-side s-left"), h("div", "up-side s-right"));
  s.top = top;
  return s;
}

export function mountCpu(figure) {
  const face = figure.querySelector(".processor-face");
  const engraving = figure.querySelector(".processor-engraving");
  if (!face || !engraving || face.querySelector(".up-cpu")) return;

  const cpu = h("div", "up-cpu");
  cpu.tabIndex = 0; cpu.setAttribute("role", "button");
  cpu.setAttribute("aria-label", "Processor model. Drag or use the arrow keys to turn it. Press Enter to separate its layers.");
  cpu.setAttribute("aria-pressed", "false");
  const body = h("div", "up-cpu-body");
  const socket = h("div", "up-socket"), glow = h("div", "up-glow"), ring = h("div", "up-shock");
  const pins = h("div", "up-pins");
  const substrate = slab("l-substrate", {w: 150, t: 9, z: 4, lift: 0});
  const pack = slab("l-package", {w: 122, t: 9, z: 13, lift: 30});
  const bumps = slab("l-bumps", {w: 94, t: 1, z: 22, lift: 62});   // the contact array under the die, seen when opened
  const die = slab("l-die", {w: 80, t: 5, z: 23, lift: 92});
  const lid = h("div", "up-lid");
  /* The die is alive: sixteen core tiles that light in their own rhythm under the glass lid. */
  const cores = h("div", "up-cores");
  for (let i = 0; i < 16; i++) {
    const tile = h("i");
    tile.style.setProperty("--d", (2.3 + ((i * 7) % 5) * .6).toFixed(2) + "s");
    tile.style.setProperty("--w", (-((i * 13) % 16) * .33).toFixed(2) + "s");
    cores.append(tile);
  }
  const label = h("span", "up-label"); die.top.append(h("i", "up-grid"), cores, label);
  for (let i = 0; i < 4; i++) pack.top.append(h("i", "up-corner p" + i));
  /* Around it: lights that run round the pins, a scan plane that passes up through the layers,
     four target brackets hovering over the lid, and sparks that rise once a target is set. */
  const chase = h("i", "up-pin-chase"), scan = h("div", "up-scan"), lock = h("div", "up-lock"), sparks = h("div", "up-sparks");
  for (let i = 0; i < 4; i++) lock.append(h("i", "c" + i));
  for (let i = 0; i < 9; i++) {
    const spark = h("i"), a = i * 2.39996, r = 10 + (i * 17) % 30;
    spark.style.setProperty("--x", (Math.cos(a) * r).toFixed(1) + "px"); spark.style.setProperty("--y", (Math.sin(a) * r).toFixed(1) + "px");
    spark.style.setProperty("--d", (2.6 + (i % 4) * .7).toFixed(1) + "s"); spark.style.setProperty("--w", (-(i * .83)).toFixed(2) + "s");
    sparks.append(spark);
  }
  body.append(ring, pins, chase, substrate, pack, bumps, die, lid, scan, lock, sparks);
  cpu.append(socket, glow, body);
  face.append(cpu);
  // Labels for the opened view. They are flat text placed beside each layer, so they stay sharp.
  const callouts = h("div", "up-callouts"); callouts.setAttribute("aria-hidden", "true");
  const parts = [[lid, "LID"], [die.top, "DIE"], [bumps.top, "CONTACT ARRAY"], [pack.top, "PACKAGE"], [substrate.top, "SUBSTRATE · PINS"]].map(([node, text]) => {
    const call = h("span", "up-call"), name = h("b");
    name.textContent = text; call.append(h("i"), name); callouts.append(call);
    return {node, call, name, text};
  });
  face.append(callouts);
  // The chip stands on a floor that belongs to the whole panel and turns with the chip.
  const panel = figure.closest(".intake-hero, .step-workbench") || face;
  const floor = ensureFloor(panel);
  function place() {
    const pr = panel.getBoundingClientRect(), fr = face.getBoundingClientRect();
    if (!pr.width || !fr.width) return;
    floor.style.setProperty("--cx", (fr.left + fr.width / 2 - pr.left).toFixed(1) + "px");
    floor.style.setProperty("--cy", (fr.top + fr.height / 2 - pr.top).toFixed(1) + "px");
    const m = getComputedStyle(cpu).transform.match(/matrix\(([-\d.]+)/);
    floor.style.setProperty("--k", m ? m[1] : "1");
  }
  new ResizeObserver(place).observe(panel);
  place();
  figure.classList.add("up-has-cpu");

  /* Label and power state follow the app. */
  function sync() {
    const text = engraving.textContent.trim() || "CPU";
    const assigned = figure.dataset.assigned === "true";
    if (cpu.dataset.text === text && cpu.classList.contains("on") === assigned) return;   // nothing changed
    if (label.textContent !== text) label.textContent = text;
    label.classList.toggle("long", text.length > 4);
    cpu.classList.toggle("on", assigned);
    panel.classList.toggle("up-on", assigned);
    if (cpu.dataset.text !== undefined && assigned) {cpu.classList.remove("pulse"); void cpu.offsetWidth; cpu.classList.add("pulse");}
    cpu.dataset.text = text;
  }
  // Watch only the app's own engraving and the figure's own attributes, never this model.
  const watch = new MutationObserver(sync);
  watch.observe(engraving, {childList: true, characterData: true, subtree: true});
  watch.observe(figure, {attributes: true, attributeFilter: ["data-assigned"]});
  sync();

  /* Motion: rest pose, pointer tilt, drag with inertia, gentle float. */
  const rest = {x: 34, y: -22};
  let rx = rest.x, ry = rest.y, vx = 0, vy = 0, tiltX = 0, tiltY = 0, tx = 0, ty = 0;
  let dragging = false, moved = 0, lastX = 0, lastY = 0, released = 0, t0 = performance.now(), ticks = 0;
  /* Reduced motion, or the background turned off in Settings (shared/background-setting.js): the
     chip does not turn or float by itself, but still follows a drag and the pointer. */
  const motion = matchMedia("(prefers-reduced-motion: reduce)");
  const reduce = {get matches() {return motion.matches || document.documentElement.dataset.backgroundAnimation === "off";}};
  const hero = figure.closest(".intake-hero") || face;
  hero.addEventListener("pointermove", e => {
    if (dragging) return;
    const r = face.getBoundingClientRect();
    tx = Math.max(-1, Math.min(1, (e.clientX - (r.left + r.width / 2)) / (r.width / 2)));
    ty = Math.max(-1, Math.min(1, (e.clientY - (r.top + r.height / 2)) / (r.height / 2)));
  });
  hero.addEventListener("pointerleave", () => {tx = 0; ty = 0;});
  cpu.addEventListener("pointerdown", e => {
    dragging = true; moved = 0; lastX = e.clientX; lastY = e.clientY; vx = vy = 0;
    cpu.setPointerCapture(e.pointerId); cpu.classList.add("grabbing");
  });
  cpu.addEventListener("pointermove", e => {
    if (!dragging) return;
    const dx = e.clientX - lastX, dy = e.clientY - lastY;
    lastX = e.clientX; lastY = e.clientY; moved += Math.abs(dx) + Math.abs(dy);
    ry += dx * .45; rx = Math.max(8, Math.min(70, rx - dy * .45));
    vy = dx * .3; vx = -dy * .3;
  });
  const end = () => {
    if (!dragging) return;
    dragging = false; released = performance.now(); cpu.classList.remove("grabbing");
    if (moved < 5) toggle();
  };
  cpu.addEventListener("click", e => e.stopPropagation());   // keep the hero's own click (file picker) from firing
  cpu.addEventListener("pointerup", end);
  cpu.addEventListener("pointercancel", end);
  function toggle() {
    const open = !cpu.classList.contains("exploded");
    cpu.classList.toggle("exploded", open);
    cpu.setAttribute("aria-pressed", String(open));
    panel.classList.toggle("up-open", open);
    callouts.classList.toggle("show", open);
  }
  cpu.addEventListener("keydown", e => {
    const step = {ArrowLeft: [0, -12], ArrowRight: [0, 12], ArrowUp: [12, 0], ArrowDown: [-12, 0]}[e.key];
    if (step) {e.preventDefault(); rx = Math.max(8, Math.min(70, rx + step[0])); ry += step[1]; released = performance.now();}
    else if (e.key === "Enter" || e.key === " ") {e.preventDefault(); toggle();}
  });
  function frame(now) {
    if (!cpu.isConnected) return;
    if (document.documentElement.classList.contains("up-chat-open") || idle()) {frame.last = now; requestAnimationFrame(frame); return;}   // held still under the chat, and when nobody is using the page
    const dt = Math.min((now - (frame.last || now)) / 1000, .05); frame.last = now;
    if (!dragging) {
      rx += vx; ry += vy; vx *= .9; vy *= .9;
      rx = Math.max(8, Math.min(70, rx));
      if (!reduce.matches) {
        // It turns slowly by itself (a little faster when opened), and its tilt breathes.
        ry += dt * (cpu.classList.contains("exploded") ? 3.5 : 1.3);
        if (now - released > 2600) rx += (rest.x + Math.sin((now - t0) / 5200) * 5 + (cpu.classList.contains("exploded") ? 10 : 0) - rx) * .03;
      }
    }
    if (callouts.classList.contains("show")) {
      const fr = face.getBoundingClientRect(), tag = engraving.textContent.trim(), bound = panel.getBoundingClientRect();
      // Labels go on whichever side of the chip has room inside the panel.
      const left = Math.max(...parts.map(p => p.node.getBoundingClientRect().right)) + 190 > bound.right;
      if (callouts.classList.contains("left") !== left) callouts.classList.toggle("left", left);
      let lastY = -Infinity;
      for (const part of parts) {
        const r = part.node.getBoundingClientRect();
        let y = r.top + r.height / 2 - fr.top; if (y - lastY < 19) y = lastY + 19; lastY = y;
        part.call.style.setProperty("--x", Math.round((left ? r.left - 10 : r.right + 10) - fr.left) + "px");
        part.call.style.setProperty("--y", Math.round(y) + "px");
        const text = part.text === "DIE" && tag && tag !== "CPU" ? "DIE · " + tag.toUpperCase() : part.text;
        if (part.name.textContent !== text) part.name.textContent = text;
      }
    }
    tiltX += (ty * -10 - tiltX) * .08; tiltY += (tx * 14 - tiltY) * .08;
    const float = reduce.matches ? 0 : Math.sin((now - t0) / 1400) * 3;
    /* The turn is written to the chip and to its floor, the only two things that use it. It used
       to be written to the whole panel, and because every element inside a panel inherits these
       values, the browser re-worked the styles of the entire run panel on every frame, forever,
       even with the page idle. The slow drift is also written on the shared beat (pace.js) rather
       than at the screen's full rate; dragging, a flick, or the pointer tilt still get every frame. */
    const urgent = dragging || Math.abs(vx) + Math.abs(vy) > .02 || now - released < 600
      || Math.abs(ty * -10 - tiltX) + Math.abs(tx * 14 - tiltY) > .3;
    if (beat(now) || urgent) {
      const values = [["--rx", (rx + tiltX).toFixed(2) + "deg"], ["--ry", (ry + tiltY).toFixed(2) + "deg"],
        ["--float", float.toFixed(2) + "px"], ["--sheen", (50 + (ry + tiltY) * 1.4).toFixed(1) + "%"]];
      const turning = floor.classList.contains("still") ? [cpu] : [cpu, floor];   // a still floor keeps its own flat setting
      for (const node of turning) for (const [name, value] of values)
        if (node.style.getPropertyValue(name) !== value) node.style.setProperty(name, value);
    }
    if (++ticks % 45 === 0) place();
    requestAnimationFrame(frame);
  }
  requestAnimationFrame(frame);
}
