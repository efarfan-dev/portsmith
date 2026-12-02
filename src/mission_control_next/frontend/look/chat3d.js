/* Draws the floating explanation chat used across Portsmith pages. */
import { drawDeepSpace } from "./chat-space.js";
import { drawFarSphere, drawNearSphere } from "./chat-sphere.js";
import { drawCore } from "./chat-core.js";
import { drawConversation, finishProjection } from "./chat-readouts.js";
import { drawInstruments } from "./chat-instruments.js";
import { follow, idle } from "./pace.js";
import { weatherOn } from "/shared/weather-setting.js";
/* The chat's projection, as one picture, in the manner of a film hologram.
   The conversation sits in the middle of a single field. Behind it hangs the core: a globe of
   points with a glowing nucleus, gyroscope rings and a ring of instruments. The message box is
   the projector's base, with a cone of light rising from it. Down each side are small instruments
   that show real things about this session: the thread, the voice, the rings' angles, the time,
   the state, and how much you are typing. Everything assembles itself when the chat opens.
   It reads the dialog's real state (ready / thinking / speaking) and the real voice level.
   Presentation only: it never changes the conversation. */
const TAU = Math.PI * 2;
const mint = a => `rgba(200,238,219,${a})`, pale = a => `rgba(237,253,244,${a})`, jade = a => `rgba(101,198,163,${a})`, aqua = a => `rgba(120,255,235,${a})`;
const clamp = (v, a = 0, b = 1) => Math.max(a, Math.min(b, v)), ease = v => 1 - Math.pow(1 - clamp(v), 3);
const MONO = '"Martian Mono", "IBM Plex Mono", ui-monospace, monospace';

export function mountChat(dialog) {
  if (dialog.querySelector(".up-field")) return;
  const c = document.createElement("canvas");
  c.className = "up-field"; c.setAttribute("aria-hidden", "true");
  dialog.prepend(c);
  /* One sheet over the whole chat, words and picture alike: the scan lines, the drifting band of
     weaker signal and the dips in brightness. Because it covers both, they read as one projection. */
  const veil = document.createElement("div");
  veil.className = "up-veil"; veil.setAttribute("aria-hidden", "true");
  /* A second, sparse layer in front of the words: soft lights and dust close to the eye. With
     light passing both behind and in front of the conversation, it sits inside the projection. */
  const f = document.createElement("canvas");
  f.className = "up-field-front"; f.setAttribute("aria-hidden", "true");
  const front = f.getContext("2d");
  dialog.append(f, veil);
  const main = c.getContext("2d");
  let ctx = main;                  // what the drawing helpers draw on: the picture, or one panel's own plate while that panel is being redrawn
  const bloomC = document.createElement("canvas"), bloom = bloomC.getContext("2d");   // a small soft copy, laid back over the picture as glow
  const halfC = document.createElement("canvas"), half = halfC.getContext("2d");      // one half-size copy of each finished frame; the glow and the doubled image are both made from it
  const reduce = matchMedia("(prefers-reduced-motion: reduce)");

  /* Stars: each also knows a place on a shell round the core (thinking) and on the voice wave (speaking). */
  const stars = Array.from({length: 1000}, (_, i) => ({x: Math.random() * 2 - 1, y: Math.random() * 2 - 1, z: Math.random() * .9 + .1,
    th: Math.random() * TAU, ph: Math.acos(Math.random() * 2 - 1), band: i % 5 < 2, u: Math.random()}));
  const N = 1100, core = [];
  /* The core is a sphere of particles. They are spread evenly over it by stepping round a spiral
     at the golden angle (the pattern of seeds in a sunflower), so there are no rows, clumps or
     poles. Each particle remembers how far it is pushed out from the surface, and moves there
     with a little give, so the surface ripples instead of jumping. A second, smaller sphere of
     particles turns the other way inside it. */
  const ORB = 2800, orb = new Float32Array(ORB * 4), orbD = new Float32Array(ORB), orbS = new Float32Array(ORB * 3);
  for (let i = 0; i < ORB; i++) {const y = 1 - (i + .5) / ORB * 2, r = Math.sqrt(1 - y * y), th = i * 2.399963229728653; orb[i * 4] = Math.cos(th) * r; orb[i * 4 + 1] = y; orb[i * 4 + 2] = Math.sin(th) * r; orb[i * 4 + 3] = Math.random();}
  /* The shape the particles flow into while it is thinking: a ring. Each particle has its own
     place on the ring, worked out once from where it sits on the sphere, so the sphere's poles sink
     inward and its waist swells out, and the whole thing turns into a ring without tearing. */
  const ringP = new Float32Array(ORB * 3);
  for (let i = 0; i < ORB; i++) {
    const lon = Math.atan2(orb[i * 4 + 2], orb[i * 4]), v = Math.asin(orb[i * 4 + 1]) * 2, tube = .8 + .33 * Math.cos(v);
    ringP[i * 3] = Math.cos(lon) * tube; ringP[i * 3 + 1] = .33 * Math.sin(v); ringP[i * 3 + 2] = Math.sin(lon) * tube;
  }
  /* A thin haze of particles a little way outside the sphere, drifting the other way, and a knot of
     bright particles swirling at its heart: three depths of particles in all, each moving against
     the next, which is what lets the eye judge the space between them. */
  const HAZE = 460, hazeP = new Float32Array(HAZE * 4);
  for (let i = 0; i < HAZE; i++) {const y = Math.random() * 2 - 1, r = Math.sqrt(1 - y * y), th = Math.random() * TAU, far4 = 1.1 + Math.pow(Math.random(), 1.6) * .3; hazeP[i * 4] = Math.cos(th) * r * far4; hazeP[i * 4 + 1] = y * far4; hazeP[i * 4 + 2] = Math.sin(th) * r * far4; hazeP[i * 4 + 3] = Math.random();}
  const HEART = 240, heartP = new Float32Array(HEART * 4);
  for (let i = 0; i < HEART; i++) {const y = Math.random() * 2 - 1, r = Math.sqrt(1 - y * y), th = Math.random() * TAU; heartP[i * 4] = Math.cos(th) * r; heartP[i * 4 + 1] = y; heartP[i * 4 + 2] = Math.sin(th) * r; heartP[i * 4 + 3] = .25 + Math.pow(Math.random(), 1.5) * .75;}
  let tapX = 0, tapY = 0, tapZ = 0, tapOn = false;      // the particle under the pointer, for the shockwave when you click
  const INNER = 640, innerP = new Float32Array(INNER * 3);
  for (let i = 0; i < INNER; i++) {const y = 1 - (i + .5) / INNER * 2, r = Math.sqrt(1 - y * y), th = i * 2.399963229728653; innerP[i * 3] = Math.cos(th) * r; innerP[i * 3 + 1] = y; innerP[i * 3 + 2] = Math.sin(th) * r;}
  /* A web joining some of the particles to their nearest neighbours, worked out once */
  const webE = [];
  {
    const pick2 = []; for (let i = 0; i < ORB; i += 9) pick2.push(i);
    const seen = new Set();
    for (const a of pick2) {
      let b1 = -1, b2 = -1, d1 = 9, d2 = 9;
      for (const b of pick2) {
        if (b === a) continue;
        const d = (orb[a * 4] - orb[b * 4]) ** 2 + (orb[a * 4 + 1] - orb[b * 4 + 1]) ** 2 + (orb[a * 4 + 2] - orb[b * 4 + 2]) ** 2;
        if (d < d1) {d2 = d1; b2 = b1; d1 = d; b1 = b;} else if (d < d2) {d2 = d; b2 = b;}
      }
      for (const b of [b1, b2]) {const key = a < b ? a * 4096 + b : b * 4096 + a; if (b >= 0 && !seen.has(key)) {seen.add(key); webE.push(a, b);}}
    }
  }
  /* Which way the sphere is turned. It turns slowly by itself; dragging on any empty part of the
     chat turns it by hand, and it carries on a little after you let go. */
  const rotM = new Float32Array([1, 0, 0, 0, 1, 0, 0, 0, 1]);
  let dragVX = 0, dragVY = 0, dragging = false, dragX = 0, dragY = 0;
  const glowPts = new Float32Array(300);
  /* Ripples that spread over the sphere from a point, like a stone dropped in water: [x, y, z of the point, when it began, how strong] */
  const ripples = [];
  let rippleDue = 2.5, lastBurst = -9;
  const shearC = new Float32Array(64), shearS = new Float32Array(64);        // the surface currents: how far each band of latitude has slid round, this frame
  /* A few bright bodies in orbit close round the sphere, each on its own tilted path, each drawing a tail behind it */
  const comets = [[1.16, .9, .5, 0], [1.24, -.7, 1.9, 2.1], [1.32, .55, 3.4, 4.2], [1.2, -1.05, 4.6, 1.2]];     // [how far out, how fast, the tilt of its path, where it starts]
  dialog.addEventListener("pointerdown", e => {
    if (e.button !== 0 || e.target.closest?.(".chat-turn, button, textarea, input, a, select, .dialog-heading, .chat-composer")) return;
    dragging = true; dragX = e.clientX; dragY = e.clientY; dialog.classList.add("up-turning");
    if (tapOn) ripples.push([tapX, tapY, tapZ, t, .26]);                    // clicking the sphere sends a shockwave out from that spot
  });
  addEventListener("pointerup", () => {if (dragging) {dragging = false; dialog.classList.remove("up-turning");}});
  for (let i = 0; i < N; i++) {           // even spread of points over a sphere; each starts scattered and gathers on opening
    const y = 1 - (i / (N - 1)) * 2, r = Math.sqrt(1 - y * y), th = i * 2.399963;
    core.push({x: Math.cos(th) * r, y, z: Math.sin(th) * r, n: Math.random(), lon: Math.atan2(Math.sin(th), Math.cos(th)),
      sx: (Math.random() * 2 - 1) * 4, sy: (Math.random() * 2 - 1) * 3, d: Math.random() * .5});
  }
  /* The nucleus: a twenty-sided frame at the heart of the core */
  const G = (1 + Math.sqrt(5)) / 2, norm = Math.hypot(1, G);
  const verts = [[0, 1, G], [0, 1, -G], [0, -1, G], [0, -1, -G], [1, G, 0], [1, -G, 0], [-1, G, 0], [-1, -G, 0], [G, 0, 1], [G, 0, -1], [-G, 0, 1], [-G, 0, -1]].map(v => v.map(n => n / norm));
  const edges = [];
  for (let i = 0; i < 12; i++) for (let j = i + 1; j < 12; j++) if (Math.abs(Math.hypot(verts[i][0] - verts[j][0], verts[i][1] - verts[j][1], verts[i][2] - verts[j][2]) - 2 / norm) < .01) edges.push([i, j]);
  /* A faceted shell round the globe: the twenty-sided frame with every face split in four */
  const shellV = verts.map(v => v.slice()), shellE = [], seenE = new Set(), midOf = new Map();
  const mid = (i, j) => {
    const key = i < j ? i + "_" + j : j + "_" + i;
    if (!midOf.has(key)) {const m = [0, 1, 2].map(n => shellV[i][n] + shellV[j][n]), l = Math.hypot(...m); shellV.push(m.map(n => n / l)); midOf.set(key, shellV.length - 1);}
    return midOf.get(key);
  };
  const link = (i, j) => {const key = i < j ? i + "_" + j : j + "_" + i; if (!seenE.has(key)) {seenE.add(key); shellE.push([i, j]);}};
  const joined = (i, j) => edges.some(([a, b]) => (a === i && b === j) || (a === j && b === i));
  for (let i = 0; i < 12; i++) for (let j = i + 1; j < 12; j++) for (let k = j + 1; k < 12; k++) if (joined(i, j) && joined(j, k) && joined(i, k)) {
    const a = mid(i, j), b = mid(j, k), d = mid(i, k);
    for (const [p, q] of [[i, a], [a, j], [j, b], [b, k], [k, d], [d, i], [a, b], [b, d], [d, a]]) link(p, q);
  }
  /* Soft out-of-focus lights drifting close to the eye, for depth */
  const bokeh = Array.from({length: 12}, (_, i) => ({x: Math.random(), y: Math.random(), r: 22 + Math.random() * 46, vx: (Math.random() - .5) * .006, vy: (Math.random() - .5) * .004, a: .025 + Math.random() * .035}));
  /* Endless space. The core sits at the heart of a wide spiral of stars that turns slowly round it
     and runs out past the edges of the frame; behind that, clouds of faint colour and two sheets
     of distant stars turn at their own speeds, so the eye reads depth without end. */
  const GAL = 1900, galaxy = [], nearBuf = new Float32Array(GAL * 4);
  for (let i = 0; i < GAL; i++) {
    const u = Math.pow(Math.random(), .8), r = 2.35 + u * 2.6;
    galaxy.push({r, a: (i % 3) * TAU / 3 + Math.log(r / 2.35) * 3.1 + (Math.random() - .5) * (.34 + u * .5), y: (Math.random() - .5) * (.08 + .3 * (1 - u)),
      sp: .045 / Math.pow(r / 2.35, 1.3), n: Math.random(), big: Math.random() > .93});
  }
  const neb = document.createElement("canvas"); neb.width = neb.height = 384;
  {
    const n = neb.getContext("2d"), tints = ["101,198,163", "120,255,235", "44,132,120", "186,232,160", "74,150,186", "101,198,163"];
    n.globalCompositeOperation = "lighter";
    for (let i = 0; i < 54; i++) {
      const a = Math.random() * TAU, d = Math.pow(Math.random(), .7) * 150, x = 192 + Math.cos(a) * d * 1.15, y = 192 + Math.sin(a) * d * .8, r = 22 + Math.random() * 78;
      const g = n.createRadialGradient(x, y, 0, x, y, r), tint = tints[(Math.random() * tints.length) | 0];
      g.addColorStop(0, `rgba(${tint},${.045 + Math.random() * .07})`); g.addColorStop(1, `rgba(${tint},0)`);
      n.fillStyle = g; n.fillRect(x - r, y - r, r * 2, r * 2);
    }
    n.globalCompositeOperation = "destination-in";            // no edge to the cloud
    const e = n.createRadialGradient(192, 192, 50, 192, 192, 192); e.addColorStop(0, "#000"); e.addColorStop(1, "rgba(0,0,0,0)");
    n.fillStyle = e; n.fillRect(0, 0, 384, 384);
  }
  const deep = document.createElement("canvas"); deep.width = deep.height = 512;
  {
    const k = deep.getContext("2d");
    for (let i = 0; i < 560; i++) {
      k.fillStyle = `rgba(${Math.random() > .8 ? "237,253,244" : "200,238,219"},${.1 + Math.pow(Math.random(), 2.4) * .75})`;
      const size = Math.random() > .93 ? 1.6 : 1; k.fillRect(Math.random() * 512, Math.random() * 512, size, size);
    }
  }
  let deepFill = null, shootAt = 5, shoot = null, lx = 0, ly = 0;
  /* For the six instruments: weather particles, the model's signal paths, and this picture's own frame rate */
  const wx = Array.from({length: 72}, () => ({u: Math.random(), v: Math.random(), s: Math.random()}));
  /* Every kind of sky the weather panel can show. Clicking the panel steps through them as a
     preview; it goes back to the real sky by itself. [kind, name, daytime, wind] */
  const DEMOS = [["clear", "Clear", true, 6], ["clear", "Clear night", false, 4], ["cloud", "Partly cloudy", true, 10], ["cloud", "Overcast", true, 12], ["fog", "Fog", true, 3],
    ["rain", "Light drizzle", true, 8], ["rain", "Rain", true, 14], ["rain", "Heavy rain", true, 26], ["snow", "Light snow", true, 5], ["snow", "Heavy snow", true, 16],
    ["storm", "Thunderstorm", false, 22], ["storm", "Thunderstorm, hail", false, 28]];
  let wxDemo = -1, wxDemoAt = 0, wxRect = null, overSky = false, boltNext = 0, boltPts = null;
  const LAYERS = [3, 5, 5, 2], netGlow = LAYERS.map(n => new Float32Array(n)), pulses = [];
  const fpsHist = new Array(44).fill(0);
  let fpsSum = 0, fpsN = 0, fpsAt = 0, boltUntil = 0, pulseDue = 0;
  const soft = document.createElement("canvas"); soft.width = soft.height = 48;            // a point of light out of focus, for whatever passes close to the eye
  {
    const k = soft.getContext("2d"), g = k.createRadialGradient(24, 24, 0, 24, 24, 24);
    g.addColorStop(0, "rgba(232,252,243,.95)"); g.addColorStop(.45, "rgba(190,240,220,.5)"); g.addColorStop(.8, "rgba(150,225,200,.16)"); g.addColorStop(1, "rgba(150,225,200,0)");
    k.fillStyle = g; k.fillRect(0, 0, 48, 48);
  }
  const island = document.createElement("canvas"); island.width = island.height = 96;      // another galaxy, very far away
  {
    const k = island.getContext("2d"), g = k.createRadialGradient(48, 48, 0, 48, 48, 46);
    g.addColorStop(0, "rgba(237,253,244,.85)"); g.addColorStop(.12, "rgba(170,235,210,.4)"); g.addColorStop(.5, "rgba(101,198,163,.1)"); g.addColorStop(1, "rgba(101,198,163,0)");
    k.fillStyle = g; k.fillRect(0, 0, 96, 96);
    k.fillStyle = "rgb(220,246,233)";
    for (let i = 0; i < 300; i++) {
      const r = 5 + Math.pow(Math.random(), .8) * 39, a = (i % 2) * Math.PI + Math.log(r / 5) * 2.4 + (Math.random() - .5) * .7;
      k.globalAlpha = .2 + Math.random() * .6; k.fillRect(48 + Math.cos(a) * r, 48 + Math.sin(a) * r, 1, 1);
    }
  }
  const islands = [[.1, .2, 54, .5, .42, .5], [.86, .13, 34, -.7, .6, .42], [.72, .8, 70, 1.1, .3, .34], [.2, .74, 30, 2.2, .7, .4], [.5, .07, 24, .2, .5, .32], [.93, .52, 44, -1.6, .36, .36], [.36, .9, 22, .9, .55, .3]];
  const dust = Array.from({length: 34}, () => ({x: Math.random(), y: Math.random(), z: .35 + Math.random() * .65, vx: (Math.random() - .5) * .004, vy: -(.002 + Math.random() * .005), n: Math.random()}));
  /* Small panes of data that circle the core */
  /* A ring of particles circling the core in the plane of its equator; the nearer ones move faster */
  const halo = Array.from({length: 320}, () => {const r = 1.82 + Math.pow(Math.random(), 1.6) * .5; return {a: Math.random() * TAU, r, y: (Math.random() - .5) * .05, sp: .32 / Math.pow(r, 1.5), n: Math.random()};});
  const shards = Array.from({length: 8}, (_, i) => ({r: 1.95 + (i % 3) * .3, y: -.78 + i * .22, a0: i * .83, sp: (.09 + (i % 4) * .03) * (i % 2 ? -1 : 1),
    w: 42 + (i % 3) * 16, h: 24 + (i % 2) * 12, lines: [.85 - (i % 3) * .12, .5 + (i % 2) * .2, .66]}));

  let t = 0, last = performance.now(), spin = 0, gyro = 0, mixT = 0, mixS = 0, lvl = 0, px = 0, py = 0, tx = 0, ty = 0, mx = .5;
  let glitchAt = 4, glitchEnd = 0, energy = 0, burst = -9, opened = 0, wasOpen = false, turns = 0, tick = 0, histAt = 0;
  const sparks = [], hist = new Array(64).fill(0);
  /* How much is drawn adapts to the machine: 2 = everything, 1 = no glow passes, 0 = fewer points
     and a plain-resolution picture. It steps down if frames run slow and back up when they run fast. */
  let quality = 2, slowFrames = 0, calm = 0, locked = false, lastCost = 0, costSum = 0, costN = 0, running = true, settleAt = performance.now(), pace = 16, trial = null, heldPace = 0;
  document.addEventListener("visibilitychange", () => {settleAt = performance.now();});
  try {                            // start where this machine settled last time; failing that, guess from its processor and memory
    const saved = localStorage.getItem("portsmith-chat-quality");
    quality = saved !== null && saved !== "" && +saved >= 0 && +saved <= 2 ? +saved : ((navigator.hardwareConcurrency || 8) <= 4 || (navigator.deviceMemory || 8) <= 4 ? 1 : 2);
  } catch {}
  const keep = () => {try {localStorage.setItem("portsmith-chat-quality", String(quality));} catch {}};
  /* Each side panel is drawn on its own small plate a few times a second, and the plate is then
     wrapped into the picture every frame. Redrawing six panels of text and lines on every frame
     was a large share of the work for no visible gain. */
  const panelC = Array.from({length: 6}, () => {const cv = document.createElement("canvas"); return {cv, k: cv.getContext("2d"), at: -1};});
  let composerEl = null, boxC = null, frameC = null;
  const disc = document.createElement("canvas"); disc.width = disc.height = 128;       // one soft light, drawn once and reused
  {
    const d = disc.getContext("2d"), g = d.createRadialGradient(64, 64, 0, 64, 64, 64);
    g.addColorStop(0, "rgba(101,198,163,1)"); g.addColorStop(.6, "rgba(101,198,163,.5)"); g.addColorStop(1, "rgba(101,198,163,0)");
    d.fillStyle = g; d.fillRect(0, 0, 128, 128);
  }
  /* Real things for the side panels: this project's run and model (read from the page behind the
     chat), this Mac's battery and connection, and the weather for this connection's city (or the place set in weather.json). */
  let page = {}, power = null, sky = null, skyAt = -1e9;
  const readPage = () => {
    const shell = [...document.querySelectorAll(".branch-shell")].find(s => s.getClientRects().length) || document;
    const pos = shell.querySelector(".workflow-position")?.textContent.trim() || "", m = pos.match(/Step\s+(\d+)\s+of\s+(\d+)\s*·\s*(.+)/i);
    const words = s => (s || "").replace(/\s+/g, " ").trim();
    page = {step: m ? +m[1] : 0, steps: m ? +m[2] : 0, stage: m ? m[3] : pos, status: words(shell.querySelector(".workflow-detail .sr-only")?.textContent),
      project: words(document.querySelector("#journey-name")?.textContent), model: words(shell.querySelector('.lane-name [id$="-model"]')?.textContent),
      provider: words(shell.querySelector(".lane-name small")?.textContent), work: words(shell.querySelector('[id$="-time-value"]')?.textContent),
      memory: words(document.querySelector("#project-ram .ram-sample")?.textContent),
      replies: dialog.querySelectorAll(".chat-turn:not(.from-user)").length};
  };
  navigator.getBattery?.().then(b => {power = b;}).catch(() => {});
  /* The app runs on Windows and Linux as well as on a Mac, so the machine is named for what it is. */
  const HERE = (() => {const name = (navigator.userAgentData?.platform || navigator.platform || "").toLowerCase(); return name.includes("mac") ? "THIS MAC" : name.includes("win") ? "THIS PC" : "THIS COMPUTER";})();
  /* The clock uses this computer's own time zone; this is its short name, such as EST or CET. */
  let zone = "", twelve = false;
  try {twelve = new Intl.DateTimeFormat(undefined, {hour: "numeric"}).resolvedOptions().hour12 === true;} catch {}
  try {zone = new Intl.DateTimeFormat(undefined, {timeZoneName: "short"}).formatToParts(new Date()).find(p => p.type === "timeZoneName")?.value || "";} catch {}
  /* The side panels are a picture. Run, model and clock repeat what the page already says in words;
     the weather is only in the picture, so it is also written here for a screen reader. */
  const skyWords = document.createElement("p");
  skyWords.className = "up-sr"; skyWords.dataset.role = "weather-in-words";
  dialog.append(skyWords);
  const saySky = () => {
    const deg = v => Math.round(v) + "°";
    skyWords.textContent = !sky ? "" : sky.settings ? "Weather is turned off in Settings." : sky.off ? "Weather is switched off."
      : !sky.set ? "" : sky.error ? "Weather for " + sky.name + " is not available right now."
      : "Weather in " + sky.name + ": " + deg(sky.temp) + ", " + String(sky.label).toLowerCase() + ". Feels like " + deg(sky.feels)
        + ". Wind " + Math.round(sky.wind) + " " + String(sky.wind_unit).toLowerCase() + ". Today " + deg(sky.low) + " to " + deg(sky.high) + ".";
  };
  /* Turned off in Settings, the chat never asks, so neither service is contacted. An answer that
     arrives after it was turned off is dropped. Turned on or off, here or in another tab, it is read again. */
  const readSky = () => {
    skyAt = performance.now();
    if (!weatherOn()) {sky = {set: false, off: true, settings: true}; saySky(); return;}
    fetch("/api/weather").then(r => r.ok ? r.json() : null).then(v => {if (v && weatherOn()) {sky = v; saySky();}}).catch(() => {});
  };
  addEventListener("portsmith-weather", () => {if (dialog.isConnected) readSky();});
  let pointX = -1e4, pointY = -1e4, fresh = null, lastState = 0, stateAt = -9, typing = 1;
  let activeAt = performance.now(), restful = false;        // when the person last did something here, and whether the picture itself is at rest
  for (const kind of ["pointermove", "pointerdown", "keydown", "input", "wheel"]) dialog.addEventListener(kind, () => {activeAt = performance.now();}, {passive: true, capture: true});
  let dimUntil = 0;
  const motes = [];          // sparks thrown off the globe by the voice
  /* Where the messages are on screen, so the picture can join onto them. Read again only when
     something moves: a new message, a scroll, a change of size. */
  let turnList = [], threadBox = null, turnsDirty = true, dimmed = false, tearing = false, focusMix = 0, coverMix = 0, threadEl = null, leanX = 0, leanY = 0;
  dialog.addEventListener("scroll", () => {turnsDirty = true;}, true);
  let links = [];            // pairs of points on the globe that light up together while it thinks
  dialog.addEventListener("pointermove", e => {
    const r = dialog.getBoundingClientRect();
    mx = (e.clientX - r.left) / r.width; tx = mx * 2 - 1; ty = (e.clientY - r.top) / r.height * 2 - 1;
    pointX = e.clientX - r.left; pointY = e.clientY - r.top;
    if (dragging) {dragVX = clamp((e.clientX - dragX) * .009, -.4, .4); dragVY = clamp((e.clientY - dragY) * .009, -.4, .4); dragX = e.clientX; dragY = e.clientY;}
    const over = !!wxRect && pointX >= wxRect.x && pointX <= wxRect.x + wxRect.w && pointY >= wxRect.y && pointY <= wxRect.y + wxRect.h;
    if (over !== overSky) {overSky = over; dialog.classList.toggle("up-over-sky", over);}
  });
  dialog.addEventListener("click", () => {          // preview only: step through the other skies
    if (!overSky) return;
    wxDemo = (wxDemo + 1) % DEMOS.length; wxDemoAt = performance.now() / 1000; panelC[0].at = -1;
  });
  dialog.addEventListener("pointerleave", () => {tx = 0; ty = 0; pointX = pointY = -1e4;});
  const MARKS = "01<>/\\[]{}=+*#%";
  /* It reacts to you: every keystroke sends a spark up the cone, every new message sends a wave out. */
  dialog.addEventListener("input", e => {
    if (!e.target.matches?.(".chat-composer textarea")) return;
    energy = Math.min(.6, energy + .1);       // typing stirs the core gently; each key used to make it pulse brightly
    if (sparks.length < 28) sparks.push({t0: t, off: Math.random() * 2 - 1});
  });
  new MutationObserver(list => {
    turnsDirty = true;
    for (const m of list) for (const n of m.addedNodes) if (n.nodeType === 1 && n.classList.contains("chat-turn")) {burst = t; fresh = n;}
  }).observe(dialog, {childList: true, subtree: true});

  const ring = (x, y, rx, ry, rot, a, w = 1) => {ctx.strokeStyle = mint(a); ctx.lineWidth = w; ctx.beginPath(); ctx.ellipse(x, y, rx, ry, rot, 0, TAU); ctx.stroke();};
  const arc = (x, y, r, a0, a1, style, w = 1) => {ctx.strokeStyle = style; ctx.lineWidth = w; ctx.beginPath(); ctx.arc(x, y, r, a0, a1); ctx.stroke();};
  const pt = size => ctx === main || size >= 16 ? size : Math.max(9.2, size * 1.1);       // on the side panels, small type is drawn a little larger and never below a readable size
  const text = (s, x, y, size, style, align = "left", weight = 600) => {
    if (typing < 1) {const keep = Math.floor(s.length * typing); s = s.slice(0, keep) + [...s.slice(keep)].map(ch => ch === " " ? " " : MARKS[(Math.random() * MARKS.length) | 0]).join("");}
    ctx.font = `${weight} ${pt(size)}px ${MONO}`; ctx.textAlign = align; ctx.textBaseline = "middle"; ctx.fillStyle = style; ctx.fillText(s, x, y);};
  const tag = (s, x, y, align = "left", strong = true, size = 11) => {
    ctx.font = `600 ${pt(size)}px ${MONO}`; ctx.textBaseline = "middle";
    const full = "[//  " + s + "  ]", wd = ctx.measureText(full).width, x0 = align === "left" ? x : align === "center" ? x - wd / 2 : x - wd;
    ctx.textAlign = "left";
    ctx.fillStyle = "#91dfc0"; ctx.fillText("[//  ", x0, y);
    ctx.fillStyle = strong ? "#effcf5" : "#b9d3c6"; ctx.fillText(s, x0 + ctx.measureText("[//  ").width, y);
    ctx.fillStyle = "#91dfc0"; ctx.fillText("  ]", x0 + ctx.measureText("[//  " + s).width, y);
    return wd;
  };
  const pad2 = n => String(Math.floor(n)).padStart(2, "0"), pad3 = n => String(Math.round(n)).padStart(3, "0");

  function frame(now) {
    if (!dialog.isConnected) {running = false; return;}
    if (!dialog.open) {            // closed: nothing to draw, so the loop stops; it starts again when the chat opens
      running = false; wasOpen = false; turnsDirty = true;
      if (tearing) {tearing = false; dialog.classList.remove("up-tear");}
      if (dimmed) {dimmed = false; veil.classList.remove("dim");}
      return;
    }
    /* 60 pictures a second is plenty for motion this slow, and half the work of 120; a machine
       that is struggling gets a steady 30. So does the chat at rest: when nothing is being said,
       thought, typed, dragged or pointed at for a few seconds, the slow drift is drawn 30 times a
       second, which is half the work for the same picture. Any movement brings 60 straight back.
       While frames are arriving late it does not rest until that has been dealt with. */
    const judging = trial || (slowFrames > 0 && quality > 0 && !locked);
    const resting = restful && !judging && now - activeAt > 3000;
    /* When nobody has used the page for two minutes the picture holds still and is drawn once a
       second, which keeps its clock right. It goes on from the same place when they come back. */
    const asleep = restful && !judging && idle();
    const gap = asleep ? 1000 : quality === 0 || resting ? 31 : 15;
    if (now - last < gap) {requestAnimationFrame(frame); return;}
    if (gap === 31) follow(now);
    const began = performance.now(), nowS = now / 1000;
    const w = c.clientWidth, h = c.clientHeight, dpr = quality === 2 ? Math.min(devicePixelRatio || 1, 1.5) : 1, Q = quality === 2 ? 1 : 0;
    const took = now - last;
    pace += (Math.min(took, 100) - pace) * .06;                   // the usual gap between frames, smoothed
    if (took > 150 || now - settleAt < 2500) {slowFrames = 0; trial = null;}     // a hitch is not a slow machine: opening, resizing the window and coming back from another tab are all ignored
    else {
      /* Step down only when frames keep arriving late for seconds on end. But late frames do not
         always mean a slow machine: a laptop saving power holds every page to about 30 frames a
         second whatever it draws. So a step down is a trial: if the frames come no faster at the
         lower level, the picture was never the cause, and the fuller picture is restored for good.
         A chat at rest is drawn slowly on purpose, so it says nothing about the machine: it is
         never counted as slow, and never as fast enough for more. */
      const limit = quality === 0 ? 55 : Math.max(26, heldPace * 1.35);     // once the display is known to be held back, "late" is judged against the pace it allows
      if (!resting) {
        slowFrames = took > limit ? slowFrames + 1 : Math.max(0, slowFrames - 2);
        calm = lastCost < 6 && took <= limit ? calm + 1 : Math.max(0, calm - 20);
      }
      if (trial) {
        if (++trial.n > 100) {
          if (pace > trial.pace * .8) {quality = trial.from; heldPace = trial.pace; slowFrames = 0; calm = 0;}     // no faster at the lower level: the display is held back, so show the full picture
          keep(); trial = null;
        }
      } else if (slowFrames > 90 && quality === 1 && pace < 40 && !locked) {heldPace = pace; slowFrames = 0;}     // level 0 draws about 30 a second, so it would be no faster than this
      else if (slowFrames > 90 && quality > 0 && !locked) {trial = {from: quality, pace, n: 0}; quality--; slowFrames = 0; calm = 0;}
      else if (calm > 300 && quality < 2 && !locked) {quality++; calm = 0; keep();}
    }
    if (dialog.open && w && h) {
      if (c.width !== Math.round(w * dpr) || c.height !== Math.round(h * dpr)) {c.width = Math.round(w * dpr); c.height = Math.round(h * dpr); turnsDirty = true; settleAt = now;}
      const dt = reduce.matches || asleep ? 0 : Math.min((now - last) / 1000, .05); t += dt;
      if (!wasOpen) {wasOpen = true; opened = t;}
      const boot = reduce.matches ? 1 : clamp((t - opened) / 3.2);           // 0 to 1 while it assembles
      const phase = dialog.dataset.voicePhase, speaking = phase === "speaking" || window.__upVoice?.speaking, thinking = phase === "thinking";
      const voiceOn = dialog.dataset.upVoice !== "off";
      lvl += ((speaking ? (window.__upVoice?.level || .3) : 0) - lvl) * .25;
      mixT += ((thinking ? 1 : 0) - mixT) * .05; mixS += ((speaking ? 1 : 0) - mixS) * .08;
      lx += (tx - lx) * .05; ly += (ty - ly) * .05;
      px = lx + (reduce.matches ? 0 : Math.sin(t * .1) * .34); py = ly + (reduce.matches ? 0 : Math.sin(t * .073 + 1.3) * .24);   // the view drifts a little on its own
      spin += dt * (.085 + mixT * .7 + mixS * .12); gyro += dt * (.7 + mixT * 2.8 + energy * 1.2); energy *= .94;
      if (t - histAt > .07) {histAt = t; hist.push(lvl); hist.shift();}
      if (tick++ % 60 === 0) readPage();
      if (performance.now() - skyAt > 600000) readSky();
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0); ctx.clearRect(0, 0, w, h); ctx.globalAlpha = 1;
      ctx.globalCompositeOperation = "lighter";

      /* One centre for everything. The message box is the projector's base. */
      if (!threadEl || !threadEl.isConnected) threadEl = dialog.querySelector(".chat-thread");
      if (threadEl && !reduce.matches) {            // the words lean with the picture as the pointer moves, in half-pixel steps so they stay sharp
        const ox = Math.round(lx * 5) / 2, oy = Math.round(ly * 3) / 2;
        if (ox !== leanX || oy !== leanY) {leanX = ox; leanY = oy; threadEl.style.setProperty("--up-px", ox); threadEl.style.setProperty("--up-py", oy); turnsDirty = true;}
      }
      const reread = turnsDirty || !frameC || t - burst < 1.2 || tick % 30 === 0 || t < glitchEnd + .2;     // places on the page are measured only when something has moved
      if (reread) {composerEl = dialog.querySelector(".chat-composer"); boxC = composerEl ? composerEl.getBoundingClientRect() : null; frameC = c.getBoundingClientRect();}
      const composer = composerEl, box = boxC, frameRect = frameC;
      focusMix += ((composer?.matches(":focus-within") ? 1 : 0) - focusMix) * .1;
      const based = box && box.width > 0;
      if (reread) {
        turnsDirty = false; turnList = [];
        const thread = threadEl, tb = thread?.getBoundingClientRect();
        threadBox = tb && tb.height ? {t: tb.top - frameRect.top, b: tb.bottom - frameRect.top, l: tb.left - frameRect.left, r: tb.right - frameRect.left} : null;
        if (threadBox) for (const el of thread.querySelectorAll(".chat-turn")) {
          const r = el.getBoundingClientRect();
          if (r.bottom > tb.top && r.top < tb.bottom) turnList.push({user: el.classList.contains("from-user"), l: r.left - frameRect.left, r: r.right - frameRect.left, t: r.top - frameRect.top, b: r.bottom - frameRect.top});
        }
      }
      const ex = based ? box.left + box.width / 2 - frameRect.left : w / 2, colW = based ? box.width : Math.min(760, w * .7);
      const ey = based ? box.bottom - frameRect.top + 2 : h - 40, waveY = based ? box.top - frameRect.top - 20 : h * .82;
      const cyBase = Math.min(h * .44, ey - h * .38);
      const cx = ex + px * 16, cy = cyBase + py * 10;
      const Rfull = Math.max(60, Math.min(w * .235, h * .315, (ey - cy) * .7)), R = Rfull * (.55 + .45 * ease(boot * 1.4));
      const B = R * 1.2, show = (.66 + mixT * .08 + mixS * .06) * ease(boot * 1.6);
      const sweep = TAU * ease(boot * 1.25);                                  // rings draw themselves in as it opens

      drawDeepSpace({ R, TAU, bokeh, boot, burst, ctx, cx, cy, deep, disc, dt, dust, ease, ex, ey, f, front, h, island,
        islands, lvl, mint, mixS, mixT, neb, pale, pointX, pointY, px, py, quality, reduce, sparks,
        stars, t, w, waveY }, {
        get deepFill() { return deepFill; },
        set deepFill(value) { deepFill = value; },
        get shoot() { return shoot; },
        set shoot(value) { shoot = value; },
        get shootAt() { return shootAt; },
        set shootAt(value) { shootAt = value; },
      });
      const { cometsOn, glowN, hazeNear, hotP, live0, nearA, nearB, nearC, nearCount, nearQ, proj, view } = drawFarSphere({ GAL, HAZE, ORB, R, TAU, boot, burst, clamp, comets, ctx, cx, cy, dragging, dt, ease, energy, front,
        galaxy, glowPts, h, hazeP, hist, jade, lvl, mixS, mixT, nearBuf, orb, orbD, orbS, pale, pointX,
        pointY, px, py, quality, reduce, ringP, ripples, rotM, shearC, shearS, show, soft, spin, t, tick,
        w }, {
        get dragVX() { return dragVX; },
        set dragVX(value) { dragVX = value; },
        get dragVY() { return dragVY; },
        set dragVY(value) { dragVY = value; },
        get lastBurst() { return lastBurst; },
        set lastBurst(value) { lastBurst = value; },
        get rippleDue() { return rippleDue; },
        set rippleDue(value) { rippleDue = value; },
        get tapOn() { return tapOn; },
        set tapOn(value) { tapOn = value; },
        get tapX() { return tapX; },
        set tapX(value) { tapX = value; },
        get tapY() { return tapY; },
        set tapY(value) { tapY = value; },
        get tapZ() { return tapZ; },
        set tapZ(value) { tapZ = value; },
      });
      const { orbit } = drawCore({ HEART, INNER, Q, R, Rfull, TAU, aqua, boot, clamp, ctx, cx, cy, dt, ease, edges, energy, heartP,
        innerP, jade, live0, lvl, mint, mixS, mixT, motes, pad3, pale, proj, quality, reduce, ring, show,
        spin, sweep, t, text, turnList, verts, view }, {
        get coverMix() { return coverMix; },
        set coverMix(value) { coverMix = value; },
      });
      drawNearSphere({ B, Q, R, TAU, boot, burst, cometsOn, coverMix, ctx, cx, cy, dt, ease, frameRect, fresh, front, glowN,
        glowPts, gyro, halo, hazeNear, hotP, jade, lvl, mint, mixS, mixT, nearA, nearB, nearBuf, nearC,
        nearCount, nearQ, orbS, orbit, pale, quality, ring, shards, show, soft, speaking, t, thinking,
        view, webE }, {
        get lastState() { return lastState; },
        set lastState(value) { lastState = value; },
        get stateAt() { return stateAt; },
        set stateAt(value) { stateAt = value; },
      });
      drawConversation({ based, boot, box, clamp, ctx, ease, frameRect, h, mint, mx, pale, reduce, t, threadBox, turnList, w });
      drawInstruments({ DEMOS, HERE, LAYERS, MONO, TAU, arc, boot, clamp, colW, cx, cy, dpr, dt, ease, fpsHist, h, hist, jade,
        lvl, main, mint, netGlow, nowS, opened, pad2, page, pale, panelC, power, pt, pulses, px, py,
        quality, sky, speaking, t, tag, text, thinking, took, twelve, voiceOn, w, wx, wxDemoAt, zone }, {
        get boltNext() { return boltNext; },
        set boltNext(value) { boltNext = value; },
        get boltPts() { return boltPts; },
        set boltPts(value) { boltPts = value; },
        get ctx() { return ctx; },
        set ctx(value) { ctx = value; },
        get fpsAt() { return fpsAt; },
        set fpsAt(value) { fpsAt = value; },
        get fpsN() { return fpsN; },
        set fpsN(value) { fpsN = value; },
        get fpsSum() { return fpsSum; },
        set fpsSum(value) { fpsSum = value; },
        get pulseDue() { return pulseDue; },
        set pulseDue(value) { pulseDue = value; },
        get typing() { return typing; },
        set typing(value) { typing = value; },
        get wxDemo() { return wxDemo; },
        set wxDemo(value) { wxDemo = value; },
        get wxRect() { return wxRect; },
        set wxRect(value) { wxRect = value; },
      });
      finishProjection({ HERE, R, bloom, bloomC, boot, c, ctx, cx, cy, dialog, dimUntil, dpr, ease, glitchEnd, h, half, halfC,
        lvl, phase, quality, reduce, speaking, t, tag, thinking, veil, voiceOn, w }, {
        get dimmed() { return dimmed; },
        set dimmed(value) { dimmed = value; },
        get tearing() { return tearing; },
        set tearing(value) { tearing = value; },
      });
    }
    restful = !(dialog.dataset.voicePhase === "thinking" || dialog.dataset.voicePhase === "speaking" || window.__upVoice?.speaking || dragging || energy > .05 || mixT > .02 || mixS > .02
      || Math.abs(dragVX) + Math.abs(dragVY) > .002 || now - settleAt < 4500 || t < glitchEnd + .2);
    lastCost = performance.now() - began; costSum += lastCost; costN++;
    if (costN >= 90) {c.upStats = {quality, ms: +(costSum / costN).toFixed(2), pace: +pace.toFixed(1), heldPace: +heldPace.toFixed(1), resting}; costSum = 0; costN = 0;}     // for checking: how much work a frame is, and at which level
    last = now;
    requestAnimationFrame(frame);
  }
  new MutationObserver(() => {if (dialog.open && !running) {running = true; last = settleAt = performance.now(); requestAnimationFrame(frame);}}).observe(dialog, {attributes: true, attributeFilter: ["open"]});
  c.upFrame = frame;      // lets the picture be stepped by hand when checking it in a tab that is not in front
  c.upLevel = () => quality;      // for checking which level it has chosen
  c.upQuality = q => {quality = q; locked = true; trial = null; slowFrames = 0; calm = 0;};      // for checking each level by hand
  requestAnimationFrame(frame);
}
