/* Draws the floating explanation chat used across Portsmith pages. */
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
    skyWords.textContent = !sky ? "" : sky.off ? "Weather is switched off."
      : !sky.set ? "" : sky.error ? "Weather for " + sky.name + " is not available right now."
      : "Weather in " + sky.name + ": " + deg(sky.temp) + ", " + String(sky.label).toLowerCase() + ". Feels like " + deg(sky.feels)
        + ". Wind " + Math.round(sky.wind) + " " + String(sky.wind_unit).toLowerCase() + ". Today " + deg(sky.low) + " to " + deg(sky.high) + ".";
  };
  const readSky = () => {skyAt = performance.now(); fetch("/api/weather").then(r => r.ok ? r.json() : null).then(v => {if (v) {sky = v; saySky();}}).catch(() => {});};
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
       second, which is half the work for the same picture. Any movement brings 60 straight back. */
    const resting = restful && now - activeAt > 3000;
    const gap = quality === 0 || resting ? 31 : 15;
    if (gap && now - last < gap) {requestAnimationFrame(frame); return;}
    const began = performance.now(), nowS = now / 1000;
    const w = c.clientWidth, h = c.clientHeight, dpr = quality === 2 ? Math.min(devicePixelRatio || 1, 1.5) : 1, Q = quality === 2 ? 1 : 0;
    const took = now - last;
    pace += (Math.min(took, 100) - pace) * .06;                   // the usual gap between frames, smoothed
    if (took > 150 || now - settleAt < 2500) {slowFrames = 0; trial = null;}     // a hitch is not a slow machine: opening, resizing the window and coming back from another tab are all ignored
    else {
      /* Step down only when frames keep arriving late for seconds on end. But late frames do not
         always mean a slow machine: a laptop saving power holds every page to about 30 frames a
         second whatever it draws. So a step down is a trial: if the frames come no faster at the
         lower level, the picture was never the cause, and the fuller picture is restored for good. */
      const limit = quality === 0 || resting ? 55 : Math.max(26, heldPace * 1.35);     // once the display is known to be held back, "late" is judged against the pace it allows
      slowFrames = took > limit ? slowFrames + 1 : Math.max(0, slowFrames - 2);
      calm = lastCost < 6 && took <= limit ? calm + 1 : Math.max(0, calm - 20);
      if (trial) {
        if (++trial.n > 100) {
          if (pace > trial.pace * .8) {quality = 2; heldPace = trial.pace; slowFrames = 0; calm = 0;}     // no faster at the lower level: the display is held back, so show the full picture
          keep(); trial = null;
        }
      } else if (slowFrames > 90 && quality > 0 && !locked) {trial = {from: quality, pace, n: 0}; quality--; slowFrames = 0; calm = 0;}
      else if (calm > 300 && quality < 2 && !locked) {quality++; calm = 0; keep();}
    }
    if (dialog.open && w && h) {
      if (c.width !== Math.round(w * dpr) || c.height !== Math.round(h * dpr)) {c.width = Math.round(w * dpr); c.height = Math.round(h * dpr); turnsDirty = true; settleAt = now;}
      const dt = reduce.matches ? 0 : Math.min((now - last) / 1000, .05); t += dt;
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

      /* Deep space, drawn first: clouds of faint colour, then two sheets of distant stars turning at different speeds */
      {
        const open = ease(boot * 1.2);
        for (const [sc, turn, ox, oy, al] of quality ? [[1.55, .006, -.14, -.1, .11], [1.15, -.0045, .24, .17, .075]] : [[1.55, .006, -.14, -.1, .14]]) {
          const size = Math.max(w, h) * sc;
          ctx.save(); ctx.translate(w / 2 + ox * w - px * 24 * sc, h / 2 + oy * h - py * 15 * sc); ctx.rotate(t * turn + sc * 2); ctx.globalAlpha = al * open;
          ctx.drawImage(neb, -size / 2, -size / 2, size, size); ctx.restore();
        }
        if (!deepFill) deepFill = ctx.createPattern(deep, "repeat");
        for (const [sc, par, turn, al] of quality === 2 ? [[1, 9, .007, .8], [1.85, 20, .012, .3]] : [[1, 9, .007, .85]]) {
          deepFill.setTransform(new DOMMatrix().translateSelf(w / 2 - px * par, h * .46 - py * par * .7).rotateSelf((t * turn + sc) * 57.29578).scaleSelf(sc));
          ctx.globalAlpha = al * open; ctx.fillStyle = deepFill; ctx.fillRect(0, 0, w, h);
        }
        for (const [ix, iy, size, turn, squash, al] of islands) {          // other galaxies, far off: they barely move as the view shifts, which is what puts them so far away
          ctx.save(); ctx.translate(ix * w - px * 5, iy * h - py * 3); ctx.rotate(turn); ctx.scale(1, squash); ctx.rotate(t * .03);
          ctx.globalAlpha = al * open; ctx.drawImage(island, -size / 2, -size / 2, size, size); ctx.restore();
        }
        ctx.globalAlpha = 1;
      }

      /* No floor and no flat rings at the base: this is open space, and anything drawn as a floor
         is seen from a different height than the core, which breaks the depth. */
      ctx.lineWidth = 1;

      /* Nothing shines up at the sphere from below: the flat wedge of light that used to stand
         under it was a 2D shape under a 3D object, and gave the trick away. The sphere hangs in
         open space and is lit like everything else in it. */
      if (boot < .5) {                             // opening: a line of light runs out along the base
        const run = ease(boot * 4), half = w * .5 * run, base = ctx.createLinearGradient(ex - half, 0, ex + half, 0);
        base.addColorStop(0, pale(0)); base.addColorStop(.5, pale(.9 * (1 - boot * 2))); base.addColorStop(1, pale(0));
        ctx.fillStyle = base; ctx.fillRect(ex - half, ey - 1, half * 2, 2);
      }
      for (let i = sparks.length - 1; i >= 0; i--) {        // what you type travels up to the core
        const s = sparks[i], q = (t - s.t0) / .7;
        if (q > 1) {sparks.splice(i, 1); continue;}
        const at = k => {const e = 1 - Math.pow(1 - Math.max(0, k), 2); return [ex + s.off * R * .55 * (1 - e) + (cx - ex) * e, ey + (cy + R * .98 - ey) * e];};     // from the message box up to the foot of the sphere
        const a = at(q - .1), b = at(q);
        ctx.strokeStyle = pale((1 - q) * .9); ctx.lineWidth = 1.6; ctx.beginPath(); ctx.moveTo(a[0], a[1]); ctx.lineTo(b[0], b[1]); ctx.stroke();
      }

      /* Stars: drifting, gathered round the core while thinking, drawn into the voice wave while speaking */
      const fx = w / 2 + px * 30, fy = h * .46 + py * 18, shell = R * 1.32, rot = t * .5;
      const near = [];
      /* You are moving: the stars come slowly toward you out of the distance and pass by on every
         side, the near ones faster and drawn out into short streaks. */
      const glide = .04 + mixT * .05, free = mixT < .01 && mixS < .01;
      ctx.strokeStyle = "rgb(214,244,228)"; ctx.lineWidth = 1.2; ctx.lineCap = "round";
      ctx.fillStyle = "rgb(200,238,219)";
      for (let si = 0; si < stars.length; si += quality ? 1 : 2) {
        const s = stars[si];
        s.z -= dt * glide * (.5 + s.u); if (s.z < .06) {s.z = 1; s.x = Math.random() * 2 - 1; s.y = Math.random() * 2 - 1;}
        let sx = fx + s.x / s.z * w * .24, sy = fy + s.y / s.z * h * .24;
        let a = Math.pow(1 - s.z, 1.2) * .7 * boot, size = (1 - s.z) * (1 - s.z) * 3 + .4;
        if (free && s.z < .42) {                       // near enough to streak
          if (sx < -40 || sx > w + 40 || sy < -40 || sy > h + 40) continue;
          const back = s.z * (1.008 + (.42 - s.z) * .032), bx = fx + s.x / back * w * .24, by = fy + s.y / back * h * .24;
          ctx.globalAlpha = a > 1 ? 1 : a; ctx.lineWidth = size * .7; ctx.beginPath(); ctx.moveTo(bx, by); ctx.lineTo(sx, sy); ctx.stroke();
          continue;
        }
        if (mixT > .01) {
          const th = s.th + rot, x3 = Math.sin(s.ph) * Math.cos(th), y3 = Math.cos(s.ph), z3 = Math.sin(s.ph) * Math.sin(th);
          sx += (cx + x3 * shell - sx) * mixT; sy += (cy + y3 * shell * .92 - sy) * mixT;
          a = a * (1 - mixT) + (.2 + (z3 + 1) * .26) * mixT; size = size * (1 - mixT) + (.9 + (z3 + 1) * .5) * mixT;
        }
        if (mixS > .01 && s.band) {
          const wave = Math.sin(s.u * 18 + t * 5) * Math.sin(s.u * 5 - t * 2);
          sx += (s.u * w - sx) * mixS; sy += (waveY + wave * (6 + lvl * h * .06) - sy) * mixS;
          a = a * (1 - mixS) + (.4 + lvl * .6) * mixS; size = size * (1 - mixS) + 1.4 * mixS;
        }
        ctx.globalAlpha = a > 1 ? 1 : a; ctx.fillRect(sx, sy, size, size);
        if (near.length < 28) {const ddx = sx - pointX, ddy = sy - pointY; if (ddx * ddx + ddy * ddy < 13000) near.push(sx, sy);}
      }
      ctx.globalAlpha = 1; ctx.lineCap = "butt";
      if (near.length > 2) {                      // the stars nearest the pointer join up
        ctx.strokeStyle = mint(.34); ctx.lineWidth = 1; ctx.beginPath();
        for (let k = 0; k < near.length; k += 2) {
          ctx.moveTo(pointX, pointY); ctx.lineTo(near[k], near[k + 1]);
          if (k >= 2) {ctx.moveTo(near[k - 2], near[k - 1]); ctx.lineTo(near[k], near[k + 1]);}
        }
        ctx.stroke();
        ctx.fillStyle = "rgb(237,253,244)"; ctx.globalAlpha = .9; ctx.beginPath(); ctx.arc(pointX, pointY, 2.2, 0, TAU); ctx.fill(); ctx.globalAlpha = 1;
      }

      if (!reduce.matches && t > shootAt && boot >= 1) {          // now and then a star crosses the sky
        shootAt = t + 8 + Math.random() * 10;
        const a = (.12 + Math.random() * .3) * (Math.random() < .5 ? 1 : -1), back = Math.random() < .5;
        shoot = {t0: t, x: (back ? .55 + Math.random() * .45 : Math.random() * .45) * w, y: Math.random() * h * .5, nx: Math.cos(a) * (back ? -1 : 1), ny: Math.abs(Math.sin(a))};
      }
      if (shoot) {
        const q = (t - shoot.t0) / .85;
        if (q >= 1) shoot = null;
        else {
          const far = q * 620, tailLen = 170 * Math.sin(q * Math.PI), hx2 = shoot.x + shoot.nx * far, hy2 = shoot.y + shoot.ny * far;
          const tail = ctx.createLinearGradient(hx2, hy2, hx2 - shoot.nx * tailLen, hy2 - shoot.ny * tailLen);
          tail.addColorStop(0, pale(.95 * Math.sin(q * Math.PI))); tail.addColorStop(1, pale(0));
          ctx.strokeStyle = tail; ctx.lineWidth = 1.5; ctx.beginPath(); ctx.moveTo(hx2, hy2); ctx.lineTo(hx2 - shoot.nx * tailLen, hy2 - shoot.ny * tailLen); ctx.stroke();
        }
      }
      const flashNow = Math.max(0, 1 - (t - burst) / 1.2) * .3;       // a new message lifts the picture a little; it used to flash
      if (f.width !== w || f.height !== h) {f.width = w; f.height = h;}
      front.clearRect(0, 0, w, h);
      if (quality) {
        for (const b of bokeh) {
          b.x += b.vx * dt * 10; b.y += b.vy * dt * 10;
          if (b.x < -.1) b.x = 1.1; if (b.x > 1.1) b.x = -.1; if (b.y < -.1) b.y = 1.1; if (b.y > 1.1) b.y = -.1;
          front.globalAlpha = b.a * 1.25 * boot; front.drawImage(disc, b.x * w - px * 70 - b.r, b.y * h - py * 46 - b.r, b.r * 2, b.r * 2);
        }
        if (quality === 2) {                         // a thin wisp of cloud close to the eye, sliding the opposite way to everything far off
          const size = Math.max(w, h) * 2.3;
          front.save(); front.translate(w * .5 - px * 110, h * .62 - py * 70); front.rotate(t * .01 + 2); front.globalAlpha = .06 * boot;
          front.drawImage(neb, -size / 2, -size / 2, size, size); front.restore();
        }
        front.fillStyle = "rgb(237,253,244)";
        for (const d of dust) {
          d.x += d.vx * dt * 10; d.y += d.vy * dt * 10;
          if (d.x < -.05) d.x = 1.05; if (d.x > 1.05) d.x = -.05; if (d.y < -.05) {d.y = 1.05; d.x = Math.random();}
          const size = 1 + d.z * 2;
          front.globalAlpha = (.12 + .3 * d.z) * boot * (.55 + .45 * Math.sin(t * (.6 + d.n) + d.n * 9));
          front.fillRect(d.x * w - px * 64 * d.z, d.y * h - py * 42 * d.z, size, size);
        }
        front.globalAlpha = 1;
      }
      /* The core: its points fly in from the dark and settle on the globe */
      const tilt = .38 + py * .26, cy_ = Math.cos(spin), sy_ = Math.sin(spin), ct = Math.cos(tilt), st = Math.sin(tilt);
      const yaw = px * .24, cyw = Math.cos(yaw), syw = Math.sin(yaw), roll = px * .09, cr = Math.cos(roll), sr = Math.sin(roll);   // look round it: it turns and rolls with the point of view
      const view = (x, y, z) => {
        const xr = x * cyw + z * syw, zr = -x * syw + z * cyw, y1 = y * ct - zr * st, z2 = y * st + zr * ct, p = 2.8 / (2.8 + z2);
        return [cx + (xr * cr - y1 * sr) * R * p, cy + (xr * sr + y1 * cr) * R * p, z2, p];
      };
      const proj = (x, y, z) => view(x * cy_ + z * sy_, y, -x * sy_ + z * cy_);
      /* The galaxy round the core. The far half is drawn here, behind the core; the near half later, in front of it. */
      let nearCount = 0;
      {
        const gal = ease(boot * 1.1 - .1), hurry = 1 + mixT * 1.8;
        const lean2 = tilt + .08, gc = Math.cos(lean2), gs = Math.sin(lean2);            // the same plane as the ball's own rings, so the whole system turns as one
        ctx.save(); ctx.translate(cx, cy); ctx.rotate(roll); ctx.scale(1, gs);          // the faint glow of its disc
        const disc2 = ctx.createRadialGradient(0, 0, R * .8, 0, 0, R * 4.6);
        disc2.addColorStop(0, jade(.085 * gal)); disc2.addColorStop(.5, jade(.035 * gal)); disc2.addColorStop(1, jade(0));
        ctx.fillStyle = disc2; ctx.beginPath(); ctx.arc(0, 0, R * 4.6, 0, TAU); ctx.fill(); ctx.restore();
        /* Depth in the galaxy: its far side is small, dim and a little cooler; its near side is
           large and bright; and the stars nearest the eye go out of focus and pass in front of the words. */
        ctx.fillStyle = "rgb(168,214,204)";
        for (let gi = 0; gi < GAL; gi += quality === 2 ? 1 : quality ? 2 : 3) {
          const sg = galaxy[gi]; sg.a += dt * sg.sp * hurry;
          const x = Math.cos(sg.a + yaw) * sg.r, z = Math.sin(sg.a + yaw) * sg.r, y1 = sg.y * gc - z * gs, z2 = sg.y * gs + z * gc, pp = 7.5 / (7.5 + z2);
          const gx = x * R * pp, gy = y1 * R * pp, sx = cx + gx * cr - gy * sr, sy = cy + gx * sr + gy * cr;
          if (sx < -14 || sx > w + 14 || sy < -14 || sy > h + 14) continue;
          const depth = (1 - z2 / 5) / 2;                                               // 0 far, 1 near
          const a = (.07 + .5 * depth * depth + (sg.big ? .3 : 0)) * gal * (.75 + .25 * Math.sin(t * (1 + sg.n * 2) + sg.n * 30)), size = (sg.big ? 2.1 : 1.15) * pp;
          if (pp > 1.5 && quality === 2) {                                              // close to the eye: out of focus, on the layer in front
            const blur = 2 + (pp - 1.5) * 6.5;
            front.globalAlpha = Math.min(.5, a * .55); front.drawImage(soft, sx - blur, sy - blur, blur * 2, blur * 2);
            continue;
          }
          if (z2 < 0) {nearBuf[nearCount++] = sx; nearBuf[nearCount++] = sy; nearBuf[nearCount++] = size; nearBuf[nearCount++] = a; continue;}
          ctx.globalAlpha = a; ctx.fillRect(sx, sy, size, size);
        }
        ctx.globalAlpha = 1; front.globalAlpha = 1;
      }
      const scan = (t * 2.4) % TAU - Math.PI, band = 1.3 - ((t * .18) % 1) * 2.6, breathe = 1 + Math.sin(t * .9) * .012;
      const live0 = clamp(mixT * .8 + mixS * (.3 + lvl) + energy * .6);
      /* The particle sphere. Every particle is turned with the sphere, pushed in or out from its
         surface, and then drawn by how near it is: near ones large, bright and white, far ones
         small, dim and green, with the side facing the light brighter than the side turned away.
         What pushes a particle out: a slow swell that keeps the whole surface breathing; the voice,
         as waves running from the equator to the poles; thinking, as ripples; and the pointer,
         which raises a bulge under it. The far half is drawn here, the near half after everything
         that is inside the sphere. */
      {
        const ay2 = (reduce.matches ? 0 : dt * (.11 + mixT * .6 + mixS * .1)) + dragVX, ax2 = dragVY, c1 = Math.cos(ay2), s1 = Math.sin(ay2), c2 = Math.cos(ax2), s2 = Math.sin(ax2);
        for (let k = 0; k < 3; k++) {const a0 = rotM[k], a2 = rotM[6 + k]; rotM[k] = a0 * c1 + a2 * s1; rotM[6 + k] = -a0 * s1 + a2 * c1;}
        for (let k = 0; k < 3; k++) {const a1 = rotM[3 + k], a2 = rotM[6 + k]; rotM[3 + k] = a1 * c2 - a2 * s2; rotM[6 + k] = a1 * s2 + a2 * c2;}
        if (tick % 180 === 0) {                      // keep the turning true: tiny errors would otherwise add up and skew the sphere
          let l = Math.hypot(rotM[0], rotM[1], rotM[2]); rotM[0] /= l; rotM[1] /= l; rotM[2] /= l;
          const d = rotM[0] * rotM[3] + rotM[1] * rotM[4] + rotM[2] * rotM[5]; rotM[3] -= d * rotM[0]; rotM[4] -= d * rotM[1]; rotM[5] -= d * rotM[2];
          l = Math.hypot(rotM[3], rotM[4], rotM[5]); rotM[3] /= l; rotM[4] /= l; rotM[5] /= l;
          rotM[6] = rotM[1] * rotM[5] - rotM[2] * rotM[4]; rotM[7] = rotM[2] * rotM[3] - rotM[0] * rotM[5]; rotM[8] = rotM[0] * rotM[4] - rotM[1] * rotM[3];
        }
        const ease2 = dragging ? .55 : .95; dragVX *= ease2; dragVY *= ease2;
      }
      const farA = new Path2D(), farB = new Path2D(), nearA = new Path2D(), nearB = new Path2D(), nearC = new Path2D(), nearQ = new Path2D(), hotP = new Path2D();
      let glowN = 0;
      {
        /* new ripples: every few seconds at rest, more often while thinking, and one for each new message and each burst of typing */
        if (!reduce.matches && t > rippleDue) {
          rippleDue = t + (mixT > .3 ? 1.1 : 3.2 + Math.random() * 2.6);
          const a2 = Math.random() * TAU, yy = Math.random() * 1.6 - .8, rr2 = Math.sqrt(1 - yy * yy);
          ripples.push([Math.cos(a2) * rr2, yy, Math.sin(a2) * rr2, t, .1 + mixT * .05]);
        }
        if (burst !== lastBurst) {lastBurst = burst; if (t - burst < .5) ripples.push([-rotM[6], -rotM[7], -rotM[8], t, .19]);}      // a new message: a strong ripple from the point facing you
        if (energy > .5 && (!ripples.length || t - ripples[ripples.length - 1][3] > .35)) ripples.push([rotM[3], rotM[4], rotM[5], t, .08]);   // typing: ripples rising from the foot of the sphere
        while (ripples.length && (t - ripples[0][3] > 3.4 || ripples.length > 5)) ripples.shift();
        for (let b = 0; b < 64; b++) {const lat = b / 31.5 - 1, a2 = reduce.matches ? 0 : .24 * Math.sin(lat * 2.6 + t * .14) + .11 * Math.sin(lat * 7 - t * .23); shearC[b] = Math.cos(a2); shearS[b] = Math.sin(a2);}
        const every2 = quality === 2 ? 1 : quality === 1 ? 2 : 3, magX = (pointX - cx) / R, magY = (pointY - cy) / R, magOn = magX * magX + magY * magY < 2.4;
        const m0 = rotM[0], m1 = rotM[1], m2 = rotM[2], m3 = rotM[3], m4 = rotM[4], m5 = rotM[5], m6 = rotM[6], m7 = rotM[7], m8 = rotM[8], hl = hist.length - 1;
        const scanY = 1.25 - ((t * .16) % 1) * 2.5, sparkle = tick >> 3, nRip = ripples.length;
        let tapBest = 900;
        tapOn = false;
        for (let i = 0; i < ORB; i += every2) {
          const k = i * 4, j3 = i * 3, by = orb[k + 1], n = orb[k + 3], bin = ((by + 1) * 31.5) | 0;
          const bx = orb[k] * shearC[bin] - orb[k + 2] * shearS[bin], bz = orb[k] * shearS[bin] + orb[k + 2] * shearC[bin];      // slid round by the current at its latitude
          let x, y, z;
          if (mixT > .004) {                           // thinking: each particle heads for its place on the ring, the ones near the waist first
            const go = ease(clamp(mixT * 1.5 - n * .5)), tx3 = ringP[j3] * shearC[bin] - ringP[j3 + 2] * shearS[bin], tz3 = ringP[j3] * shearS[bin] + ringP[j3 + 2] * shearC[bin];
            const ux = bx + (tx3 - bx) * go, uy = by + (ringP[j3 + 1] - by) * go, uz = bz + (tz3 - bz) * go;
            x = m0 * ux + m1 * uy + m2 * uz; y = m3 * ux + m4 * uy + m5 * uz; z = m6 * ux + m7 * uy + m8 * uz;
          } else {x = m0 * bx + m1 * by + m2 * bz; y = m3 * bx + m4 * by + m5 * bz; z = m6 * bx + m7 * by + m8 * bz;}
          let want = .04 * (Math.sin(bx * 3.1 + t * .7) * Math.sin(by * 2.7 - t * .5) + .6 * Math.sin(bz * 5.3 + t * 1.1) * Math.sin(bx * 4.1 - t * .3));
          for (let r = 0; r < nRip; r++) {
            const rp = ripples[r], age = t - rp[3], d = Math.acos(clamp(bx * rp[0] + by * rp[1] + bz * rp[2], -1, 1)) - age * 1.15;
            if (d > -.34 && d < .34) {const f = 1 - d * d / .1156; want += rp[4] * f * f * (1 - age / 3.4);}
          }
          if (mixS > .01) want += mixS * (hist[hl - ((Math.abs(by) * 28) | 0)] || 0) * (.05 + .09 * n);
          if (mixT > .01) want += mixT * .04 * Math.sin(by * 9 - t * 5);
          if (magOn && z * ct + y * st < 0) {const ddx = x - magX, ddy = y * ct - z * st - magY, d2 = ddx * ddx + ddy * ddy; if (d2 < .2) want += .2 * (1 - d2 / .2) * (1 - d2 / .2);}
          const dNow = orbD[i] += (want - orbD[i]) * .16;
          const gIn = ease((boot - n * .32) * 1.8), rr = (1 + dNow) * (1 + (1 - gIn) * (1.2 + n * 3.2));
          const q = view(x * rr, y * rr, z * rr), o = i * 3;
          orbS[o] = q[0]; orbS[o + 1] = q[1]; orbS[o + 2] = q[2];
          if (!(q[3] > 0) || q[3] > 4) {orbS[o + 2] = 9; continue;}             // while flying in, a particle can pass behind or right up against the viewpoint: not drawn until it is in front again
          if (q[2] < 0) {const ddx = q[0] - pointX, ddy = q[1] - pointY, d2 = ddx * ddx + ddy * ddy; if (d2 < tapBest) {tapBest = d2; tapX = bx; tapY = by; tapZ = bz; tapOn = true;}}
          const nearness = clamp((1 - q[2]) * .5), lit = (q[0] - cx) / (R * q[3]) * -.48 + (q[1] - cy) / (R * q[3]) * -.6 + q[2] * -.64;
          const rad = (.42 + 1.25 * nearness * Math.sqrt(nearness)) * q[3] * (n > .93 ? 1.45 : 1);
          if (q[2] > .1) {(q[2] > .55 ? farA : farB).rect(q[0] - rad, q[1] - rad, rad * 2, rad * 2); continue;}       // far: too small for its shape to show, so a plain dot
          const scanned = Math.abs(y - scanY) < .035, bright = dNow > .075 + mixS * .05 || scanned || (i * 13 + sparkle) % 197 === 0;
          const path = bright ? hotP : n < .2 ? nearQ : (q[2] < -.55 ? 2 : q[2] < -.18 ? 1 : 0) - (lit < .05 ? 1 : 0) >= 2 ? nearC : q[2] < -.18 && lit >= .05 || q[2] < -.55 ? nearB : nearA;
          const r2 = bright ? rad * 1.2 : rad;
          path.moveTo(q[0] + r2, q[1]); path.arc(q[0], q[1], r2, 0, TAU);
          if (bright && glowN < 150 && q[2] < -.15) {glowPts[glowN * 2] = q[0]; glowPts[glowN * 2 + 1] = q[1]; glowN++;}
        }
        ctx.fillStyle = "rgb(84,170,158)"; ctx.globalAlpha = .3 * show; ctx.fill(farA);
        ctx.fillStyle = "rgb(112,192,170)"; ctx.globalAlpha = .46 * show; ctx.fill(farB); ctx.globalAlpha = 1;
      }
      /* The comets: where each one is, and the tail behind it. Drawn in two goes like the rest: behind the sphere here, in front later. */
      const cometsOn = front2 => {
        if (quality === 0 || reduce.matches) return;
        for (const [far3, speed, lean3, start] of comets) {
          const cl = Math.cos(lean3), sl = Math.sin(lean3), spot = a2 => {const x0 = Math.cos(a2) * far3, z0 = Math.sin(a2) * far3; return view(x0, z0 * sl * .7, z0 * cl);};
          const a0 = start + t * speed * (1 + mixT * 1.5), head = spot(a0);
          if ((head[2] < 0) !== front2) continue;
          let prev = head;
          for (let j = 1; j <= 14; j++) {
            const q = spot(a0 - Math.sign(speed) * j * .055);
            ctx.strokeStyle = pale(.75 * show * (1 - j / 15)); ctx.lineWidth = Math.max(.6, 2.2 * head[3] * (1 - j / 15)); ctx.beginPath(); ctx.moveTo(prev[0], prev[1]); ctx.lineTo(q[0], q[1]); ctx.stroke();
            prev = q;
          }
          const gs = 11 * head[3];
          ctx.globalAlpha = .9 * show; ctx.drawImage(soft, head[0] - gs, head[1] - gs, gs * 2, gs * 2); ctx.globalAlpha = 1;
          ctx.fillStyle = "#ffffff"; ctx.beginPath(); ctx.arc(head[0], head[1], 1.7 * head[3], 0, TAU); ctx.fill();
        }
      };
      /* The haze outside the sphere: its far half here, its near half later */
      const hazeNear = new Path2D();
      if (quality) {
        const hazeFar = new Path2D(), ha = -t * .035, hc = Math.cos(ha), hs2 = Math.sin(ha), spread = 1 + mixT * .25 + mixS * lvl * .12, gIn = ease(boot * 1.3 - .3);
        for (let i = 0; i < HAZE; i += quality === 2 ? 1 : 2) {
          const k = i * 4, x0 = hazeP[k] * hc + hazeP[k + 2] * hs2, z0 = -hazeP[k] * hs2 + hazeP[k + 2] * hc, lift = Math.sin(t * .4 + hazeP[k + 3] * 20) * .02;
          const q = view(x0 * spread, (hazeP[k + 1] + lift) * spread, z0 * spread), rad = (.35 + (1 - q[2]) * .32) * q[3];
          (q[2] > 0 ? hazeFar : hazeNear).rect(q[0] - rad, q[1] - rad, rad * 2, rad * 2);
        }
        ctx.fillStyle = "rgb(120,255,235)"; ctx.globalAlpha = .26 * show * gIn; ctx.fill(hazeFar); ctx.globalAlpha = 1;
      }
      cometsOn(false);
      const flashNow2 = Math.max(0, 1 - (t - burst) / 1.2) * .3;
      /* The instruments round the core are rings lying in the plane of its equator, seen from the
         same angle as the ball itself. Their far halves are drawn here, before the ball, so the
         ball hides them where they pass behind it; their near halves are drawn after it, across
         its face. That is what makes the ball and its rings one solid thing. */
      const orbit = front2 => {
        const dimB = front2 ? 1 : .42, from = -Math.PI / 2;                     // rings draw themselves in from the point nearest you
        const run = (r, a0, a1, style, wdt, lift = 0) => {                        // the part of a ring, from a0 to a1, that lies on this side of the ball
          const steps = Math.max(3, Math.ceil(Math.abs(a1 - a0) / .08));
          ctx.strokeStyle = style; ctx.lineWidth = wdt; ctx.beginPath();
          let prev = view(Math.cos(a0) * r, lift, Math.sin(a0) * r);
          for (let i = 1; i <= steps; i++) {
            const a = a0 + (a1 - a0) * i / steps, q = view(Math.cos(a) * r, lift, Math.sin(a) * r);
            if ((prev[2] + q[2] < 0) === front2) {ctx.moveTo(prev[0], prev[1]); ctx.lineTo(q[0], q[1]);}
            prev = q;
          }
          ctx.stroke();
        };
        run(1.24, from, from + sweep, mint(.34 * show * dimB), 1.2);
        run(1.245, from, from + sweep, aqua(.14 * show * dimB), 1);
        ctx.strokeStyle = mint(.5 * show * dimB); ctx.lineWidth = 1; ctx.beginPath();        // marks round the ring, every fifth one longer
        for (let i = 0; i < 72; i++) {
          if (i / 72 * TAU > sweep) break;
          const a = from + i / 72 * TAU, far2 = i % 6 ? 1.3 : 1.345, p0 = view(Math.cos(a) * 1.265, 0, Math.sin(a) * 1.265), p1 = view(Math.cos(a) * far2, 0, Math.sin(a) * far2);
          if ((p0[2] < 0) === front2) {ctx.moveTo(p0[0], p0[1]); ctx.lineTo(p1[0], p1[1]);}
        }
        ctx.stroke();
        if (R > 110) for (let i = 0; i < 12; i++) {                                         // degrees, larger where the ring is near you
          if (i / 12 * TAU > sweep) break;
          const a = from + i / 12 * TAU, q = view(Math.cos(a) * 1.45, 0, Math.sin(a) * 1.45);
          if ((q[2] < 0) === front2) text(pad3(i * 30), q[0], q[1], 8.5 * clamp(q[3], .75, 1.5), mint(.5 * show * dimB), "center", 500);
        }
        [[t * (.25 + mixT * 1.2), .7, 1.16], [-t * (.18 + mixT * .9) + 2.4, .45, 1.115], [t * .12 + 4.2, .3, 1.07]].forEach(([a, span, r], k) => {
          run(r, a, a + span * ease(boot * 1.5), k ? mint(.55 * show * dimB) : pale(.9 * show * dimB), front2 ? 2 : 1.4);
        });
        for (let k = 0; k < 3; k++) {                                                        // a heavy outer ring in three pieces, turning the other way
          const a0 = -t * .06 + k * TAU / 3, span = (TAU / 3 - .32) * ease(boot * 1.4 - k * .1);
          run(1.52, a0, a0 + span, mint(.24 * show * dimB), front2 ? 5 : 3);
          run(1.58, a0 + .1, a0 + Math.max(0, span - .2), mint(.5 * show * dimB), 1);
        }
        ctx.strokeStyle = mint((.36 + mixS * .55) * show * dimB); ctx.lineWidth = front2 ? 2 : 1.4; ctx.beginPath();   // the voice: bars standing upright on a ring, all the way round
        for (let i = 0; i < 120; i++) {
          if (i / 120 * TAU > sweep) break;
          const a = from + i / 120 * TAU, n = Math.abs(Math.sin(i * 1.71 + t * 5.2) * Math.sin(i * .37 - t * 2.1)), tall = .012 + (.014 + mixS * lvl * .12 + mixT * .045) * n;
          const p0 = view(Math.cos(a) * 1.38, 0, Math.sin(a) * 1.38);
          if ((p0[2] < 0) !== front2) continue;
          const p1 = view(Math.cos(a) * 1.38, -tall, Math.sin(a) * 1.38);
          ctx.moveTo(p0[0], p0[1]); ctx.lineTo(p1[0], p1[1]);
        }
        ctx.stroke();
        if (mixT > .02) {                                                                    // thinking: pieces of a ring light one after another
          const head = (t * .55) % 1;
          for (let i = 0; i < 48; i++) {
            const lag = ((head - i / 48) % 1 + 1) % 1, a0 = from + i / 48 * TAU;
            run(1.2, a0, a0 + TAU / 48 * .62, pale(Math.max(.08, 1 - lag * 2.6) * mixT * dimB), front2 ? 3.2 : 2);
          }
          if (front2) {const q = view(0, 0, -1.7); text("ANALYSING", q[0], q[1], 10, pale(.85 * mixT * (.6 + .4 * Math.sin(t * 6))), "center");}
        }
      };
      orbit(false);
      {                                            // a thin atmosphere just outside the ball's edge, then the ball's body
        const solid = ease(boot * 1.6) * (1 - mixT * .9), air = ctx.createRadialGradient(cx, cy, R * .96, cx, cy, R * 1.2);     // as it turns into a ring there is no ball left to have a body or an edge
        air.addColorStop(0, jade(.17 * show * (1 - mixT * .9))); air.addColorStop(1, jade(0));
        ctx.fillStyle = air; ctx.beginPath(); ctx.arc(cx, cy, R * 1.2, 0, TAU); ctx.fill();
        ctx.globalCompositeOperation = "source-over";
        const body = ctx.createRadialGradient(cx - R * .34, cy - R * .38, R * .08, cx, cy, R);
        body.addColorStop(0, `rgba(10,30,24,${.2 * solid})`); body.addColorStop(.62, `rgba(3,12,9,${.36 * solid})`); body.addColorStop(1, `rgba(1,6,5,${.5 * solid})`);
        ctx.fillStyle = body; ctx.beginPath(); ctx.arc(cx, cy, R * .99, 0, TAU); ctx.fill();   // a faint dark body: it dims the far side and hides the stars behind the sphere, which is what makes it read as a ball
        ctx.globalCompositeOperation = "lighter";
        const innerPath = new Path2D(), ia = -spin * 1.5 + t * .05, ic = Math.cos(ia), is2 = Math.sin(ia), ib = t * .07, jc = Math.cos(ib), js = Math.sin(ib), ir = .58 + mixS * lvl * .12 + Math.sin(t * .8) * .012;
        for (let i = 0; i < INNER; i += quality === 2 ? 1 : 2) {                // the smaller sphere inside, turning the other way: seen through the outer one, it gives the depth between them
          const x0 = innerP[i * 3], y0 = innerP[i * 3 + 1], z0 = innerP[i * 3 + 2], x1 = x0 * ic + z0 * is2, z1 = -x0 * is2 + z0 * ic, y2 = y0 * jc - z1 * js, z2 = y0 * js + z1 * jc;
          const q = view(x1 * ir, y2 * ir, z2 * ir), size = (.8 + (1 - q[2]) * .7) * q[3];
          innerPath.rect(q[0] - size / 2, q[1] - size / 2, size, size);
        }
        ctx.fillStyle = "rgb(120,255,235)"; ctx.globalAlpha = .34 * show * solid; ctx.fill(innerPath); ctx.globalAlpha = 1;
        if (quality) {                               // the heart: a knot of bright particles, each on its own small orbit, swelling with the voice
          const heartPath = new Path2D(), big = .3 + mixS * lvl * .22 + mixT * .1 + energy * .08;
          for (let i = 0; i < HEART; i++) {
            const k = i * 4, w2 = heartP[k + 3], a2 = t * (1.6 - w2) * 1.3 + i, b2 = t * .7 * w2 + i * .37, ca = Math.cos(a2), sa = Math.sin(a2), cb = Math.cos(b2), sb = Math.sin(b2);
            const x1 = heartP[k] * ca + heartP[k + 2] * sa, z1 = -heartP[k] * sa + heartP[k + 2] * ca, y2 = heartP[k + 1] * cb - z1 * sb, z2 = heartP[k + 1] * sb + z1 * cb;
            const q = view(x1 * w2 * big, y2 * w2 * big, z2 * w2 * big), rad = (.5 + (1 - w2) * 1.1) * q[3];
            heartPath.moveTo(q[0] + rad, q[1]); heartPath.arc(q[0], q[1], rad, 0, TAU);
          }
          ctx.fillStyle = "rgb(240,255,248)"; ctx.globalAlpha = .72 * show * ease(boot * 1.6) * (1 - .6 * coverMix); ctx.fill(heartPath); ctx.globalAlpha = 1;
        }
      }
      const glow = ctx.createRadialGradient(cx, cy, 0, cx, cy, R * 1.25);
      glow.addColorStop(0, jade((.1 + mixS * lvl * .3 + mixT * .08 + energy * .12) * show)); glow.addColorStop(1, jade(0));
      ctx.fillStyle = glow; ctx.beginPath(); ctx.arc(cx, cy, R * 1.25, 0, TAU); ctx.fill();

      if (quality) {
        /* Inside the globe: two slow swirls of light turning against each other, and thin lines of
           interference drifting up through it, as in a projected image */
        ctx.save(); ctx.beginPath(); ctx.arc(cx, cy, R * .97, 0, TAU); ctx.clip();
        for (const [speed, start, strength] of [[.42, 0, .075], [-.29, 2.1, .055]]) {
          const swirl = ctx.createConicGradient(t * speed + start, cx, cy), a = strength * show * (1 + live0 * .4) * (1 - mixT * .9);     // gone while it is a ring: there is no ball then for the light to turn inside
          for (let k = 0; k <= 6; k++) swirl.addColorStop(k / 6, k % 2 ? jade(a) : jade(0));
          ctx.fillStyle = swirl; ctx.fillRect(cx - R, cy - R, R * 2, R * 2);
        }
        ctx.fillStyle = mint(.05 * show * (1 - mixT * .9));
        for (let k = 0; k < 7; k++) {
          const off = ((t * 16 + k * R * .31) % (R * 2)) - R, half = Math.sqrt(Math.max(0, R * R - off * off));
          ctx.fillRect(cx - half, cy - off, half * 2, 1);
        }
        ctx.restore();
      }
      /* The voice throws sparks off the globe; typing adds a few */
      if (!reduce.matches) {
        const rate = mixS * lvl * 5 + energy * 1.5;
        for (let k = 0; k < rate && motes.length < 150; k++) {
          const a = Math.random() * TAU, sp = 40 + Math.random() * 90;
          motes.push({x: Math.cos(a) * R * 1.02, y: Math.sin(a) * R * 1.02, vx: Math.cos(a) * sp, vy: Math.sin(a) * sp, life: 0, span: .7 + Math.random() * .7});
        }
      }
      ctx.fillStyle = "rgb(237,253,244)";
      for (let k = motes.length - 1; k >= 0; k--) {
        const m = motes[k]; m.life += dt / m.span;
        if (m.life >= 1) {motes.splice(k, 1); continue;}
        m.x += m.vx * dt; m.y += m.vy * dt;
        ctx.globalAlpha = (1 - m.life) * .9; ctx.fillRect(cx + m.x, cy + m.y, 2, 2);
      }
      ctx.globalAlpha = 1;
      /* The nucleus turns the other way inside it and beats with the voice */
      const ay = -spin * 1.6 + t * .2, ax = t * .31, ns = (.34 + mixS * lvl * .14 + energy * .07 + Math.sin(t * 1.3) * .012) * ease(boot * 1.8);
      const turn = ([x, y, z], s) => {
        const x1 = x * Math.cos(ay) + z * Math.sin(ay), z1 = -x * Math.sin(ay) + z * Math.cos(ay), y2 = y * Math.cos(ax) - z1 * Math.sin(ax), z2 = y * Math.sin(ax) + z1 * Math.cos(ax);
        return view(x1 * s, y2 * s, z2 * s);
      };
      const nv = verts.map(v => turn(v, ns)), inner = verts.map(v => turn(v, ns * .52));
      /* Filaments of energy leap from the nucleus to the shell while it thinks or speaks */
      const live = clamp(mixT * .8 + mixS * (.3 + lvl) + energy * .6);
      if (live > .04) {
        ctx.lineWidth = 1;
        for (let i = 0; i < 12; i++) {
          const on = Math.sin(t * 1.7 + i * 2.7);                // each one swells and fades over a few seconds: no snapping on and off, no jitter
          if (on < .15) continue;
          const v = verts[i], a = nv[i], b = proj(v[0] + Math.sin(t * 1.1 + i) * .2, v[1] + Math.cos(t * .9 + i) * .2, v[2]);
          const mxp = (a[0] + b[0]) / 2 + Math.sin(t * 2.3 + i * 5) * R * .05, myp = (a[1] + b[1]) / 2 + Math.cos(t * 1.9 + i * 3) * R * .05;
          ctx.strokeStyle = pale(.42 * live * (on - .15) / .85); ctx.beginPath();
          ctx.moveTo(a[0], a[1]); ctx.lineTo(mxp, myp); ctx.lineTo(b[0], b[1]); ctx.stroke();
        }
      }
      ctx.save(); ctx.shadowColor = "rgba(120,255,200,.9)"; ctx.shadowBlur = Q * (12 + (mixS * lvl + energy) * 16);
      ctx.strokeStyle = pale(.5 + mixS * .35 + mixT * .2 + energy * .3); ctx.lineWidth = 1.3; ctx.beginPath();
      for (const [i, j] of edges) {ctx.moveTo(nv[i][0], nv[i][1]); ctx.lineTo(nv[j][0], nv[j][1]);}
      ctx.stroke();
      ctx.strokeStyle = aqua(.35 + live * .4); ctx.lineWidth = 1; ctx.beginPath();
      for (const [i, j] of edges) {ctx.moveTo(inner[i][0], inner[i][1]); ctx.lineTo(inner[j][0], inner[j][1]);}
      ctx.stroke(); ctx.restore();
      ctx.fillStyle = pale(.95 * ease(boot * 1.8)); for (const v of nv) ctx.fillRect(v[0] - 1.5, v[1] - 1.5, 3, 3);
      {                                            // while words lie across the heart of the core, its glare eases off so they stay readable
        let over = 0;
        for (const m of turnList) if (cy > m.t - 14 && cy < m.b + 14 && cx > m.l - 30 && cx < m.r + 70) over = 1;
        coverMix += (over - coverMix) * .06;
      }
      const glare = 1 - .62 * coverMix;
      const heart = ctx.createRadialGradient(cx, cy, 0, cx, cy, R * .2);
      heart.addColorStop(0, pale((.4 + live * .28) * ease(boot * 1.8) * glare)); heart.addColorStop(1, pale(0));
      ctx.fillStyle = heart; ctx.beginPath(); ctx.arc(cx, cy, R * .2, 0, TAU); ctx.fill();

      /* A thin, wide streak of light through the nucleus, the way a bright point flares in a lens */
      {
        const reach = R * (2.3 + live * 1.3) * ease(boot * 1.8), streak = ctx.createLinearGradient(cx - reach, 0, cx + reach, 0);
        streak.addColorStop(0, pale(0)); streak.addColorStop(.5, pale((.42 + live * .5) * glare)); streak.addColorStop(1, pale(0));
        ctx.fillStyle = streak; ctx.fillRect(cx - reach, cy - 1, reach * 2, 2);
        const haze = ctx.createLinearGradient(cx - reach * .6, 0, cx + reach * .6, 0);
        haze.addColorStop(0, jade(0)); haze.addColorStop(.5, jade((.1 + live * .14) * glare)); haze.addColorStop(1, jade(0));
        ctx.fillStyle = haze; ctx.fillRect(cx - reach * .6, cy - 5, reach * 1.2, 10);
      }
      /* Opening: the core comes up with a soft glow and a faint ring that runs out from it (no flash) */
      const ignite = (boot - .28) / .34;
      if (ignite > 0 && ignite < 1) {
        const fl = ctx.createRadialGradient(cx, cy, 0, cx, cy, Rfull * (1 + ignite * 2.2));
        fl.addColorStop(0, pale(.2 * (1 - ignite))); fl.addColorStop(.4, jade(.1 * (1 - ignite))); fl.addColorStop(1, jade(0));
        ctx.fillStyle = fl; ctx.beginPath(); ctx.arc(cx, cy, Rfull * (1 + ignite * 2.2), 0, TAU); ctx.fill();
        ring(cx, cy, Rfull * (.4 + ignite * 2.8), Rfull * (.4 + ignite * 2.8), 0, (1 - ignite) * .28, 1.6);
      }
      /* (While thinking, the particles change shape; no flat beam sweeps round any more: it was a 2D wedge laid over a 3D object.) */
      /* Three flat, broken discs turn in the plane of the equator, like the plates of a reactor */
      [[.5, .23, 5, 2.4], [.66, -.15, 8, 1.6], [.84, .09, 12, 1]].forEach(([rd, speed, parts, wdt], k) => {
        const off = t * speed * (1 + mixT * 2.5) + k, gap = .42 / parts * TAU, g = ease(boot * 1.7 - k * .12);
        for (const front of [false, true]) {
          ctx.beginPath(); ctx.strokeStyle = (k === 1 ? aqua : mint)((front ? .62 : .2) * show * g + (front ? live * .25 : 0)); ctx.lineWidth = wdt;
          for (let p = 0; p < parts; p++) {
            const a0 = off + p / parts * TAU, a1 = a0 + TAU / parts - gap; let prev = null;
            for (let i = 0; i <= 8; i++) {
              const a = a0 + (a1 - a0) * i / 8, q = view(Math.cos(a) * rd, 0, Math.sin(a) * rd);
              if (prev && (q[2] < 0) === front) {ctx.moveTo(prev[0], prev[1]); ctx.lineTo(q[0], q[1]);}
              prev = q;
            }
          }
          ctx.stroke();
        }
      });
      /* The near half of the particle sphere, over everything inside it: a web between neighbouring
         particles, then the particles themselves from dim to bright, then the ones standing proud
         of the surface in white, a few of them with a soft glow. */
      if (quality === 2) {
        ctx.strokeStyle = mint((.12 + mixT * .22 + mixS * lvl * .2) * show); ctx.lineWidth = 1; ctx.beginPath();
        for (let k = 0; k < webE.length; k += 2) {
          const a2 = webE[k] * 3, b2 = webE[k + 1] * 3;
          if (orbS[a2 + 2] < -.1 && orbS[b2 + 2] < -.1) {ctx.moveTo(orbS[a2], orbS[a2 + 1]); ctx.lineTo(orbS[b2], orbS[b2 + 1]);}
        }
        ctx.stroke();
      }
      ctx.fillStyle = "rgb(132,204,182)"; ctx.globalAlpha = .55 * show; ctx.fill(nearA);
      ctx.fillStyle = "rgb(120,255,235)"; ctx.globalAlpha = .7 * show; ctx.fill(nearQ);                   // one in five is a cooler, bluer green, so the surface is not all one colour
      ctx.fillStyle = "rgb(196,236,217)"; ctx.globalAlpha = .84 * show; ctx.fill(nearB);
      ctx.fillStyle = "rgb(232,252,243)"; ctx.globalAlpha = .97 * show; ctx.fill(nearC);
      if (quality) {ctx.globalAlpha = .55 * show; for (let k = 0; k < glowN; k++) ctx.drawImage(soft, glowPts[k * 2] - 8, glowPts[k * 2 + 1] - 8, 16, 16);}
      ctx.fillStyle = "#ffffff"; ctx.globalAlpha = Math.min(1, show * 1.25); ctx.fill(hotP);
      ctx.globalAlpha = 1;
      if (quality) {ctx.fillStyle = "rgb(150,255,238)"; ctx.globalAlpha = .5 * show; ctx.fill(hazeNear); ctx.globalAlpha = 1;}
      cometsOn(true);
      {
        const lit = show * ease(boot * 1.6);
        const shine = ctx.createRadialGradient(cx - R * .4, cy - R * .44, 0, cx - R * .4, cy - R * .44, R * .8);   // light catching the near side
        shine.addColorStop(0, pale(.1 * lit)); shine.addColorStop(.4, jade(.07 * lit)); shine.addColorStop(1, jade(0));
        ctx.fillStyle = shine; ctx.beginPath(); ctx.arc(cx, cy, R * 1.02, 0, TAU); ctx.fill();
      }
      orbit(true);
      /* Poles: the axis it turns on, with a point at each end */
      for (const s of [-1, 1]) {
        const a = view(0, s * 1.02, 0), b = view(0, s * 1.26, 0);
        ctx.strokeStyle = pale(.6 * show); ctx.lineWidth = 1.2; ctx.beginPath(); ctx.moveTo(a[0], a[1]); ctx.lineTo(b[0], b[1]); ctx.stroke();
        ctx.fillStyle = pale(.95 * show); ctx.beginPath(); ctx.arc(b[0], b[1], 2.4, 0, TAU); ctx.fill();
      }

      /* An equator that carries the voice */
      ctx.strokeStyle = pale((.26 + mixS * .44) * show); ctx.lineWidth = 1.1; ctx.beginPath();
      for (let i = 0; i <= 96; i++) {
        const th = i / 96 * TAU, wob = 1.04 + mixS * lvl * .1 * Math.sin(th * 9 + t * 8) * Math.sin(th * 3 - t * 2);
        const q = view(Math.cos(th) * wob, 0, Math.sin(th) * wob);
        i ? ctx.lineTo(q[0], q[1]) : ctx.moveTo(q[0], q[1]);
      }
      ctx.stroke();
      /* Speaking: the voice drawn as a live trace straight across the core */
      if (mixS > .02) {
        ctx.save(); ctx.shadowColor = "rgba(120,255,200,.9)"; ctx.shadowBlur = Q * (10);
        ctx.strokeStyle = pale(.5 * mixS * (1 - .5 * coverMix)); ctx.lineWidth = 1.3; ctx.beginPath();
        for (let i = 0; i <= 140; i++) {
          const u = i / 140, x = cx - B + u * 2 * B, env = Math.pow(Math.sin(u * Math.PI), 1.5);
          const y = cy + Math.sin(u * 38 + t * 12) * Math.sin(u * 9 - t * 3.1) * env * (3 + lvl * R * .5) * mixS;
          i ? ctx.lineTo(x, y) : ctx.moveTo(x, y);
        }
        ctx.stroke(); ctx.restore();
      }
      /* The particle ring: it turns faster while thinking, and swells a little with the voice */
      {
        const gain = ease(boot * 1.5 - .25), hurry = 1 + mixT * 2.2 + mixS * lvl * 1.2, wide = 1 + mixS * lvl * .05;
        ctx.fillStyle = "rgb(200,238,219)";
        for (let k = 0; k < halo.length; k += quality ? 1 : 2) {
          const p = halo[k]; p.a += dt * p.sp * hurry;
          const q = view(Math.cos(p.a) * p.r * wide, p.y, Math.sin(p.a) * p.r * wide);
          ctx.globalAlpha = Math.min(1, (.16 + .5 * (1 - q[2] / p.r) / 2 + (p.n > .9 ? .3 : 0)) * show * gain);
          const s = (p.n > .9 ? 2.2 : 1.3) * q[3];
          ctx.fillRect(q[0], q[1], s, s);
        }
        ctx.globalAlpha = 1;
      }
      /* Three rings turn about the core on their own axes, like a gyroscope; thinking spins them up */
      const angles = [];
      [1.34, 1.52, 1.7].forEach((rk, k) => {
        const a = gyro * (.21 + .07 * k) * (k % 2 ? -1 : 1) + k * 1.1, b = gyro * (.13 + .05 * k) + k * 2.1;
        angles.push(((a % TAU) + TAU) % TAU);
        const ca = Math.cos(a), sa = Math.sin(a), cb = Math.cos(b), sb = Math.sin(b);
        const at = th => {const x = Math.cos(th) * rk, y = -Math.sin(th) * rk * sa, z = Math.sin(th) * rk * ca; return view(x * cb - y * sb, x * sb + y * cb, z);};
        const upto = Math.round(96 * ease(boot * 1.5 - k * .15));
        for (const front of [false, true]) {
          ctx.beginPath(); ctx.strokeStyle = mint((front ? .5 : .14) * show); ctx.lineWidth = front ? 1.3 : 1;
          let prev = at(0);
          for (let i = 1; i <= upto; i++) {
            const q = at(i / 96 * TAU);
            if (i % 8 < 6 && (q[2] < 0) === front) {ctx.moveTo(prev[0], prev[1]); ctx.lineTo(q[0], q[1]);}
            prev = q;
          }
          ctx.stroke();
        }
        const n = at(gyro * (.9 + k * .3) + k * 2);
        ctx.fillStyle = jade(.32 * show); ctx.beginPath(); ctx.arc(n[0], n[1], 7, 0, TAU); ctx.fill();
        ctx.fillStyle = pale(.95 * show); ctx.beginPath(); ctx.arc(n[0], n[1], 2.2, 0, TAU); ctx.fill();
      });
      /* Panes of data drift round it, brighter as they pass in front */
      const flash = Math.max(0, 1 - (t - burst) / 1.2) * .3;
      shards.forEach((s, i) => {
        const a = s.a0 + t * s.sp * (.75 + mixT * 1.6), q = view(Math.cos(a) * s.r, s.y, Math.sin(a) * s.r), g = ease(boot * 3 - .9 - i * .12);
        const al = (.1 + .34 * (1 - q[2] / s.r) / 2 + flash * .3) * (.6 + show * .5) * g, sw = s.w * q[3], sh = s.h * q[3], x0 = q[0] - sw / 2, y0 = q[1] - sh / 2;
        ctx.strokeStyle = mint(al); ctx.lineWidth = 1; ctx.strokeRect(x0, y0, sw, sh);
        ctx.fillStyle = mint(al * .12); ctx.fillRect(x0, y0, sw, sh);
        ctx.fillStyle = pale(al * 1.4); ctx.fillRect(x0 + 4, y0 + 4, 4, 4);
        ctx.beginPath(); s.lines.forEach((len, k) => {const y = y0 + sh * (.42 + k * .2); ctx.moveTo(x0 + 5, y); ctx.lineTo(x0 + 5 + (sw - 10) * len, y);}); ctx.stroke();
      });
      /* A new message sends a wave out from the core; the voice sends rings */
      const wave = (t - burst) / 1.1;
      if (wave >= 0 && wave < 1) for (let k = 0; k < 2; k++) {const q = Math.max(0, wave - k * .16); ring(cx, cy, R * (1 + q * 2.6), R * (1 + q * 2.6), 0, (1 - q) * .22, 1.4);}
      if (wave >= 0 && wave < 1 && quality) {front.strokeStyle = mint((1 - wave) * .14); front.lineWidth = 1.2; front.beginPath(); front.arc(cx, cy, R * (1 + wave * 2.6), 0, TAU); front.stroke();}
      /* Changing state (ready, thinking, speaking) sends one slow, faint ring out from the bezel */
      const stateNow = thinking ? 1 : speaking ? 2 : 0;
      if (stateNow !== lastState) {lastState = stateNow; stateAt = t;}
      const turnOver = (t - stateAt) / 1.3;
      if (turnOver >= 0 && turnOver < 1 && boot >= 1) {
        ring(cx, cy, B * (1 + turnOver * .22), B * (1 + turnOver * .22), 0, (1 - turnOver) * .26, 1.6);
      }
      /* A new message: a beam runs from the core to where it appeared */
      const strike = (t - burst) / .55;
      if (strike >= 0 && strike < 1 && fresh && fresh.isConnected) {
        const m = fresh.getBoundingClientRect(), mine = fresh.classList.contains("from-user");
        const tx2 = (mine ? m.right + 15 : m.left - 15) - frameRect.left, ty2 = m.top - frameRect.top + 17, k = ease(strike * 1.6);
        ctx.strokeStyle = pale((1 - strike) * .38); ctx.lineWidth = 1.2; ctx.beginPath(); ctx.moveTo(cx, cy); ctx.lineTo(cx + (tx2 - cx) * k, cy + (ty2 - cy) * k); ctx.stroke();
        ctx.fillStyle = "rgb(237,253,244)"; ctx.globalAlpha = (1 - strike) * .6; ctx.beginPath(); ctx.arc(cx + (tx2 - cx) * k, cy + (ty2 - cy) * k, 2.6, 0, TAU); ctx.fill(); ctx.globalAlpha = 1;
      }
      /* At rest it still breathes: every few seconds a faint ring leaves the bezel */
      const idle = ((t + 3) % 9) / 2.6;
      if (idle < 1 && boot >= 1) ring(cx, cy, B * (1 + idle * 1.7), B * (1 + idle * 1.7), 0, (1 - idle) * .16, 1);
      if (mixS > .02) for (let k = 0; k < 3; k++) {const p = ((t * .7) + k / 3) % 1; ring(cx, cy, R * (1.05 + p * .95), R * (1.05 + p * .95), 0, (1 - p) * (.1 + lvl * .5) * mixS, 1.2);}

      ctx.fillStyle = "rgb(214,244,228)";                 // the near half of the galaxy passes in front of the core
      for (let k = 0; k < nearCount; k += 4) {ctx.globalAlpha = nearBuf[k + 3]; ctx.fillRect(nearBuf[k], nearBuf[k + 1], nearBuf[k + 2], nearBuf[k + 2]);}
      ctx.globalAlpha = 1;

      /* The conversation hangs on two lines of light that rise from the base: replies on the left
         one, your own messages on the right one. Each message is a node on its line. Light runs
         up the left line from the base and down the right line into it. */
      if (threadBox && boot > .3) {
        const g = ease(boot * 2 - .6), yT = threadBox.t + 4, yB = (based ? box.top - frameRect.top : threadBox.b) - 3;
        for (const dir of [-1, 1]) {
          const list = turnList.filter(m => m.user === dir > 0);
          const x = (list.length ? (dir < 0 ? list[0].l : list[0].r) : dir < 0 ? threadBox.l + 6 : threadBox.r - 6) + (dir < 0 ? .75 : -.75);
          const line = ctx.createLinearGradient(0, yT, 0, yB);
          line.addColorStop(0, mint(0)); line.addColorStop(.14, mint(.2 * g)); line.addColorStop(1, mint(.34 * g));
          ctx.strokeStyle = line; ctx.lineWidth = 1; ctx.beginPath(); ctx.moveTo(x, yT); ctx.lineTo(x, yB); ctx.stroke();
          ctx.fillStyle = pale(.9 * g); ctx.fillRect(x - 2, yB - 2, 4, 4);                       // where the line meets the base
          ctx.strokeStyle = pale(.85 * g); ctx.lineWidth = 1.5; ctx.beginPath();           // the lit stretch beside each message
          for (const m of list) {const a = Math.max(yT, m.t), b = Math.min(yB, m.b); if (b > a) {ctx.moveTo(x, a); ctx.lineTo(x, b);}}
          ctx.stroke();
          ctx.strokeStyle = mint(.6 * g); ctx.lineWidth = 1; ctx.beginPath();
          for (const m of list) {
            const y = Math.round(m.t + 17) + .5;
            if (y < yT + 8 || y > yB - 8) continue;
            ctx.moveTo(x + dir * 3, y); ctx.lineTo(x + dir * 13, y);
            ctx.fillRect(x + dir * 15 - 1.5, y - 1.5, 3, 3);
          }
          ctx.stroke();
          if (!reduce.matches) for (let k = 0; k < 2; k++) {
            const u = (t * .13 + k * .5 + (dir > 0 ? .27 : 0)) % 1, y = dir < 0 ? yB + (yT - yB) * u : yT + (yB - yT) * u, len = dir < 0 ? 52 : -52;
            const tail = ctx.createLinearGradient(0, y, 0, y + len);
            tail.addColorStop(0, pale(.85 * g * Math.sin(u * Math.PI))); tail.addColorStop(1, pale(0));
            ctx.strokeStyle = tail; ctx.lineWidth = 1.5; ctx.beginPath(); ctx.moveTo(x, y); ctx.lineTo(x, Math.max(yT, Math.min(yB, y + len))); ctx.stroke();
          }
        }
      }

      ctx.globalCompositeOperation = "source-over";

      /* Rulers along the top and bottom of the frame, with a marker that follows the pointer */
      for (const y of [72, h - 54]) {
        ctx.strokeStyle = mint(.2 * boot); ctx.lineWidth = 1; ctx.beginPath(); ctx.moveTo(44, y); ctx.lineTo(44 + (w - 88) * ease(boot * 1.6), y); ctx.stroke();
        ctx.beginPath();
        for (let x = 44, i = 0; x < 44 + (w - 88) * ease(boot * 1.6); x += 13, i++) {const len = i % 10 ? (i % 5 ? 3 : 5) : 9; ctx.moveTo(x, y); ctx.lineTo(x, y + (y < h / 2 ? len : -len));}
        ctx.strokeStyle = mint(.3 * boot); ctx.stroke();
        const mk = 44 + (w - 88) * clamp(mx);
        ctx.fillStyle = pale(.9 * boot); ctx.beginPath(); ctx.moveTo(mk, y); ctx.lineTo(mk - 4, y + (y < h / 2 ? -7 : 7)); ctx.lineTo(mk + 4, y + (y < h / 2 ? -7 : 7)); ctx.closePath(); ctx.fill();
      }

      /* Six live instruments down the sides. Each shows something real and moves with it: the sky
         outside, this project's run, the voice, the time, the model at work, and this Mac.
         All six are built on one plan, so they read as a set: a framed plate with its name at the
         top, one drawn instrument filling the middle, and two figures along the foot. Each points
         at the core. They need room beside the conversation. */
      const gutter = (w - colW) / 2, iw = Math.min(204, gutter - 72), topY = 112, room = h - 54 - 16 - topY;
      if (took > 0 && took < 400) {fpsSum += 1000 / took; fpsN++;}
      if (t - fpsAt > .25 && fpsN) {fpsAt = t; if (!fpsHist[fpsHist.length - 1]) fpsHist.fill(fpsSum / fpsN); fpsHist.push(fpsSum / fpsN); fpsHist.shift(); fpsSum = 0; fpsN = 0;}
      if (!(iw >= 150 && room >= 500)) wxRect = null;
      if (iw >= 150 && room >= 500) {
        const now2 = new Date(), up = t - opened, each = room / 3;
        const DIM = "#adcbbd", SOFT = "#d3e7dd", KEY = "#a3ecd0", LIT = "#ffffff";      // brighter, for reading
        const fit = (s, max, size, weight = 600) => {
          ctx.font = `${weight} ${pt(size)}px ${MONO}`;
          if (ctx.measureText(s).width <= max) return s;
          let k = s.length; while (k > 1 && ctx.measureText(s.slice(0, k) + "…").width > max) k--;
          return s.slice(0, k) + "…";
        };
        /* The plate every instrument sits on. draw(bx, by, bw, bh) fills the middle and returns the
           two figures for the foot as [label, value, label, value].
           The plates stand upright and level, so everything on them reads straight; the sphere in
           the middle carries the depth. */
        const ph = Math.round(each - 18), Wf = iw + 4, Hf = ph + 4;
        const ps = quality === 2 ? dpr * 1.25 : dpr, every = quality === 2 ? 1 / 30 : quality === 1 ? 1 / 20 : 1 / 10;
        if (wxDemo >= 0 && nowS - wxDemoAt > 14) wxDemo = -1;
        const panel = (side, slot, title, draw) => {
          const g = ease(boot * 3.4 - 1 - slot * .28);
          if (g <= 0) return;
          const idx = side * 3 + slot, pc = panelC[idx], cw = Math.round(Wf * ps), chh = Math.round(Hf * ps);
          if (pc.cv.width !== cw || pc.cv.height !== chh) {pc.cv.width = cw; pc.cv.height = chh; pc.at = -1;}
          if (pc.at < 0 || nowS >= pc.at) {                                       // redraw the flat plate
            pc.at = pc.at < 0 ? nowS + every * (1 + idx / 6) : Math.max(pc.at + every, nowS);
            const x = 0, y = 0, cut = 10;
            ctx = pc.k; ctx.setTransform(ps, 0, 0, ps, 2 * ps, 2 * ps); ctx.clearRect(-2, -2, iw + 4, ph + 4);
            typing = ease(boot * 3.4 - 1.5 - slot * .28);
            ctx.beginPath(); ctx.moveTo(x + cut, y + .5); ctx.lineTo(x + iw - .5, y + .5); ctx.lineTo(x + iw - .5, y + ph - cut); ctx.lineTo(x + iw - cut, y + ph - .5); ctx.lineTo(x + .5, y + ph - .5); ctx.lineTo(x + .5, y + cut); ctx.closePath();
            ctx.strokeStyle = mint(.3); ctx.lineWidth = 1; ctx.stroke();
            ctx.strokeStyle = pale(.9); ctx.lineWidth = 1.5; ctx.beginPath();     // two lit corners, opposite the two cut ones
            ctx.moveTo(x + iw - 16, y + .5); ctx.lineTo(x + iw - .5, y + .5); ctx.lineTo(x + iw - .5, y + 16);
            ctx.moveTo(x + 16, y + ph - .5); ctx.lineTo(x + .5, y + ph - .5); ctx.lineTo(x + .5, y + ph - 16);
            ctx.stroke(); ctx.lineWidth = 1;
            tag(title, x + 13, y + 15, "left", true, 9.5);
            ctx.fillStyle = pale(.3 + .65 * Math.abs(Math.sin(t * 1.5 + slot * 1.3 + side * 2)));   // it is live: a mark that beats
            ctx.fillRect(x + iw - 19, y + 12, 5, 5);
            const rule = ctx.createLinearGradient(x, 0, x + iw, 0);
            rule.addColorStop(0, pale(.7)); rule.addColorStop(.3, mint(.3)); rule.addColorStop(1, mint(.1));
            ctx.strokeStyle = rule; ctx.beginPath(); ctx.moveTo(x + 13, y + 27.5); ctx.lineTo(x + iw - 13, y + 27.5); ctx.stroke();
            const bx = x + 14, bw = iw - 28, foot = draw(bx, y + 37, bw, ph - 37 - 46);
            if (foot) {
              ctx.strokeStyle = mint(.2); ctx.setLineDash([2, 3]); ctx.beginPath(); ctx.moveTo(bx, y + ph - 38.5); ctx.lineTo(bx + bw, y + ph - 38.5); ctx.stroke(); ctx.setLineDash([]);
              let size = 11.5;                                                     // the two figures share the width: the type steps down before anything is cut short
              for (const tryS of [11.5, 10.5, 9.5, 8.8, 8.2]) {size = tryS; ctx.font = `600 ${pt(tryS)}px ${MONO}`; if (ctx.measureText(String(foot[1])).width + ctx.measureText(String(foot[3])).width <= bw - 12) break;}
              ctx.font = `600 ${pt(size)}px ${MONO}`;
              const w1 = ctx.measureText(String(foot[1])).width, w3 = ctx.measureText(String(foot[3])).width, over = w1 + w3 > bw - 12, share = over ? (bw - 12) * w1 / (w1 + w3) : w1 + 1;
              text(foot[0], bx, y + ph - 27, 8.5, DIM, "left", 500); text(over ? fit(String(foot[1]), share, size) : String(foot[1]), bx, y + ph - 13, size, LIT);
              text(foot[2], bx + bw, y + ph - 27, 8.5, DIM, "right", 500); text(over ? fit(String(foot[3]), bw - 12 - share, size) : String(foot[3]), bx + bw, y + ph - 13, size, foot[4] || LIT, "right");
            }
            typing = 1; ctx = main;
          }
          const rise = (1 - g) * 12, flatX = (side ? w - 44 - iw : 44) - px * 13 - 2, flatY = topY + slot * each - py * 8 - 2 + rise;
          const at = (u, v) => [flatX + u, flatY + v];
          ctx.save(); ctx.globalAlpha = g;
          {                                                                     // the glass itself, in one piece, following the plate's cut corners
            const cut = 12, edge = [];
            for (let i = 0; i <= 6; i++) edge.push(at(cut + (Wf - cut) * i / 6, 0));
            for (let i = 1; i <= 6; i++) edge.push(at(Wf, (Hf - cut) * i / 6));
            for (let i = 0; i <= 6; i++) edge.push(at(Wf - cut - (Wf - cut) * i / 6, Hf));
            for (let i = 1; i <= 6; i++) edge.push(at(0, Hf - (Hf - cut) * i / 6));
            const a0 = at(Wf / 2, 0), a1 = at(Wf / 2, Hf), glass = ctx.createLinearGradient(a0[0], a0[1], a1[0], a1[1]);
            glass.addColorStop(0, "rgba(150,255,215,.075)"); glass.addColorStop(.22, "rgba(4,15,11,.5)"); glass.addColorStop(1, "rgba(2,9,7,.64)");     // darker glass, so the figures stand out from the stars behind
            ctx.beginPath(); edge.forEach((pt, i) => i ? ctx.lineTo(pt[0], pt[1]) : ctx.moveTo(pt[0], pt[1])); ctx.closePath(); ctx.fillStyle = glass; ctx.fill();
          }
          const nU = 1, nV = 1, sw = pc.cv.width / nU, sh = pc.cv.height / nV;
          let row = [], below = [];
          for (let i = 0; i <= nU; i++) row.push(at(Wf * i / nU, 0));
          for (let j = 0; j < nV; j++) {
            below = [];
            for (let i = 0; i <= nU; i++) below.push(at(Wf * i / nU, Hf * (j + 1) / nV));
            for (let i = 0; i < nU; i++) {
              const p0 = row[i], p1 = row[i + 1], p2 = below[i], p3 = below[i + 1];
              /* each tile is set by three of its corners, nudged toward the fourth so neighbours meet */
              const ax = (p1[0] - p0[0] + p3[0] - p2[0]) / 2, ay = (p1[1] - p0[1] + p3[1] - p2[1]) / 2, bx2 = (p2[0] - p0[0] + p3[0] - p1[0]) / 2, by2 = (p2[1] - p0[1] + p3[1] - p1[1]) / 2;
              const ox = (p0[0] + p1[0] + p2[0] + p3[0]) / 4 - (ax + bx2) / 2, oy = (p0[1] + p1[1] + p2[1] + p3[1]) / 4 - (ay + by2) / 2;
              ctx.setTransform(ax * dpr, ay * dpr, bx2 * dpr, by2 * dpr, ox * dpr, oy * dpr);
              ctx.drawImage(pc.cv, i * sw, j * sh, sw, sh, 0, 0, 1.012, 1.012);
            }
            row = below;
          }
          ctx.restore();
          if (idx === 0) {const c0 = at(0, 0), c1 = at(Wf, 0), c2 = at(0, Hf), c3 = at(Wf, Hf), x0 = Math.min(c0[0], c2[0]), y0 = Math.min(c0[1], c1[1]); wxRect = {x: x0, y: y0, w: Math.max(c1[0], c3[0]) - x0, h: Math.max(c2[1], c3[1]) - y0};}
          {                                                                     // a short pointer at the core, with a signal running along it
            const edgeIn = at(side ? 0 : Wf, Hf / 2), inn = edgeIn[0], sy0 = edgeIn[1], dirIn = side ? -1 : 1;
            const ang = Math.atan2(cy - sy0, cx - inn), len = 22 * g, q = (t * .45 + slot * .33 + side * .5) % 1;
            ctx.strokeStyle = mint(.45 * g); ctx.lineWidth = 1; ctx.beginPath(); ctx.moveTo(inn + dirIn * 4, sy0); ctx.lineTo(inn + dirIn * 4 + Math.cos(ang) * len, sy0 + Math.sin(ang) * len); ctx.stroke();
            ctx.fillStyle = pale(.95 * g * Math.sin(q * Math.PI)); ctx.fillRect(inn + dirIn * 4 + Math.cos(ang) * len * q - 1.5, sy0 + Math.sin(ang) * len * q - 1.5, 3, 3);
          }
        };
        /* A window on the sky. It is drawn for every kind of weather: clear by day and by night,
           part cloud, overcast, fog, drizzle, rain, heavy rain, snow, thunder and hail. The name of
           the weather sets how hard it comes down, the wind sets its slant and how fast the cloud moves. */
        const skyScene = (bx, y0, bw, hS, kind, label, wind, day, u) => {
          const lab = String(label).toLowerCase(), power = /light|grains|mostly/.test(lab) ? .55 : /heavy|hail/.test(lab) ? 1.6 : 1;
          const drizzle = /drizzle/.test(lab), hail = /hail/.test(lab), partly = /partly|mostly/.test(lab), wet = kind === "rain" || kind === "storm";
          const heavy = wet || kind === "snow" || (kind === "cloud" && !partly), ground = y0 + hS - 7, slant = clamp(wind / 26, .1, 1.1) * 6;
          ctx.save(); ctx.beginPath(); ctx.rect(bx, y0, bw, hS); ctx.clip();
          const air = ctx.createLinearGradient(0, y0, 0, y0 + hS);
          air.addColorStop(0, day && !heavy ? "rgba(16,52,41,.6)" : "rgba(3,11,9,.66)"); air.addColorStop(1, jade(day ? (heavy ? .16 : .34) : .13));
          ctx.fillStyle = air; ctx.fillRect(bx, y0, bw, hS);
          if (!day && !heavy && kind !== "fog") for (let i = 0; i < 30; i++) {         // stars
            const p = wx[i], sz = p.s > .85 ? 2 : 1.3;
            ctx.fillStyle = pale(.2 + .75 * Math.abs(Math.sin(t * (.5 + p.s) + p.s * 20))); ctx.fillRect(bx + p.u * bw, y0 + p.v * (hS - 18), sz, sz);
          }
          const sunX = bx + 10 + u * (bw - 20), sunY = ground - 3 - Math.sin(u * Math.PI) * (hS - 24), shine = kind === "fog" ? .5 : heavy ? .22 : 1;
          ctx.strokeStyle = mint(.26 * shine + .06); ctx.lineWidth = 1; ctx.setLineDash([2, 4]); ctx.beginPath();     // the path the sun or moon takes across the sky
          for (let i = 0; i <= 24; i++) {const k = i / 24, xx = bx + 10 + k * (bw - 20), yy = ground - 3 - Math.sin(k * Math.PI) * (hS - 24); i ? ctx.lineTo(xx, yy) : ctx.moveTo(xx, yy);}
          ctx.stroke(); ctx.setLineDash([]);
          const halo2 = ctx.createRadialGradient(sunX, sunY, 0, sunX, sunY, 20);
          halo2.addColorStop(0, jade(.6 * shine)); halo2.addColorStop(1, jade(0));
          ctx.fillStyle = halo2; ctx.beginPath(); ctx.arc(sunX, sunY, 20, 0, TAU); ctx.fill();
          if (day) {
            ctx.fillStyle = pale(.97 * shine); ctx.beginPath(); ctx.arc(sunX, sunY, 5, 0, TAU); ctx.fill();
            ctx.strokeStyle = pale(.7 * shine); ctx.lineWidth = 1.2; ctx.beginPath();
            for (let i = 0; i < 12; i++) {const a2 = i / 12 * TAU + t * .18, far2 = i % 2 ? 10 : 12.5; ctx.moveTo(sunX + Math.cos(a2) * 7.5, sunY + Math.sin(a2) * 7.5); ctx.lineTo(sunX + Math.cos(a2) * far2, sunY + Math.sin(a2) * far2);}
            ctx.stroke(); ctx.lineWidth = 1;
          } else {
            ctx.fillStyle = pale(.95 * Math.max(.4, shine)); ctx.beginPath(); ctx.arc(sunX, sunY, 6, 0, TAU); ctx.fill();
            ctx.fillStyle = "rgb(3,12,9)"; ctx.beginPath(); ctx.arc(sunX + 3, sunY - 1.5, 5.2, 0, TAU); ctx.fill();          // the bite that makes it a crescent
          }
          const puff = (ox, oy, sz, a, dark) => {
            ctx.beginPath();
            ctx.arc(ox - sz * .5, oy, sz * .3, Math.PI * .5, Math.PI * 1.5); ctx.arc(ox - sz * .16, oy - sz * .24, sz * .36, Math.PI, Math.PI * 1.85);
            ctx.arc(ox + sz * .24, oy - sz * .12, sz * .3, Math.PI * 1.3, Math.PI * 1.95); ctx.arc(ox + sz * .5, oy + sz * .02, sz * .28, Math.PI * 1.5, Math.PI * .5);
            ctx.closePath(); ctx.fillStyle = dark ? "rgba(5,17,13,.92)" : "rgba(16,42,33,.88)"; ctx.fill();
            ctx.strokeStyle = pale(a); ctx.lineWidth = 1.2; ctx.stroke(); ctx.lineWidth = 1;
          };
          const lit = kind === "storm" && boltPts && nowS < boltPts.until;
          if (kind === "storm" && nowS > boltNext) {                              // a strike: a forked path from the cloud to the ground
            boltNext = nowS + 2.2 + Math.random() * 3.5;
            const pts = [[bx + bw * (.25 + Math.random() * .5), y0 + 20]];
            while (pts[pts.length - 1][1] < ground - 4) {const l = pts[pts.length - 1]; pts.push([l[0] + (Math.random() - .5) * 16, Math.min(ground - 2, l[1] + 6 + Math.random() * 9)]);}
            const from = pts[Math.min(pts.length - 1, 2)];
            boltPts = {until: nowS + .26, pts, fork: [from, [from[0] + 12, from[1] + 9], [from[0] + 15, from[1] + 20]]};
          }
          if (lit) {ctx.fillStyle = mint(.3 * (boltPts.until - nowS) / .26); ctx.fillRect(bx, y0, bw, hS);}
          ctx.beginPath(); ctx.moveTo(bx - 2, y0 + hS + 2);                        // the land along the foot of the window
          for (let i = 0; i <= 28; i++) {const k = i / 28; ctx.lineTo(bx + k * bw, ground - 3 - Math.sin(k * 5.1 + 1) * 3 - Math.sin(k * 11.3) * 1.6);}
          ctx.lineTo(bx + bw + 2, y0 + hS + 2); ctx.closePath(); ctx.fillStyle = "rgba(3,13,10,.95)"; ctx.fill();
          ctx.strokeStyle = kind === "snow" ? pale(.95) : mint(.45); ctx.lineWidth = kind === "snow" ? 2 : 1; ctx.stroke(); ctx.lineWidth = 1;
          const drift = .012 + wind / 700, count = kind === "clear" ? (partly ? 1 : 0) : kind === "cloud" ? (partly ? 2 : 5) : kind === "fog" ? 0 : 4;
          for (let k = 0; k < count; k++) {
            const cu = ((k * .31 + .07 + t * drift * (.7 + (k % 3) * .25)) % 1.5) - .25, big = heavy ? 28 + (k % 2) * 10 : 19 + (k % 2) * 7;
            puff(bx + cu * bw, y0 + (heavy ? 13 + (k % 2) * 6 : 15 + k * 10), big, lit ? 1 : heavy ? .6 : .85, heavy);
          }
          const top = y0 + 18, fall = ground - top;
          if (wet) {
            const farN = Math.min(40, Math.round((drizzle ? 30 : 20) * power)), nearN = drizzle ? 0 : Math.min(26, Math.round(16 * power));
            ctx.strokeStyle = pale(.4); ctx.lineWidth = 1; ctx.beginPath();        // far rain: short and faint
            for (let i = 0; i < farN; i++) {
              const p = wx[i], f2 = (p.v + t * (drizzle ? .45 : .85) * (.7 + p.s * .5)) % 1, yy = top + f2 * fall, xx = bx + ((p.u + 1 - f2 * slant * .012) % 1) * (bw + 12) - 6;
              ctx.moveTo(xx, yy); ctx.lineTo(xx - slant * (drizzle ? .3 : .55), yy + (drizzle ? 3 : 5));
            }
            ctx.stroke();
            ctx.strokeStyle = pale(.9); ctx.lineWidth = 1.3; ctx.beginPath();      // near rain: long, bright, and it splashes
            for (let i = 0; i < nearN; i++) {
              const p = wx[40 + i], f2 = (p.v + t * 1.45 * (.8 + p.s * .5)) % 1, yy = top + f2 * fall, xx = bx + ((p.u + 1 - f2 * slant * .02) % 1) * (bw + 12) - 6;
              ctx.moveTo(xx, yy); ctx.lineTo(xx - slant, yy + 9);
              if (f2 > .9) {const gx = xx - slant; ctx.moveTo(gx - 2, ground - 4); ctx.lineTo(gx - 5, ground - 8); ctx.moveTo(gx + 2, ground - 4); ctx.lineTo(gx + 5, ground - 8);}
            }
            ctx.stroke(); ctx.lineWidth = 1;
            if (hail) {                                                          // hail: stones that fall fast and bounce
              ctx.fillStyle = "#effcf5";
              for (let i = 0; i < 12; i++) {
                const p = wx[26 + i], f2 = (p.v + t * 1.8 * (.8 + p.s * .4)) % 1, hop = f2 > .8 ? Math.sin((f2 - .8) / .2 * Math.PI) * 8 : 0;
                ctx.beginPath(); ctx.arc(bx + p.u * bw + (f2 > .8 ? (f2 - .8) * 34 : 0), f2 > .8 ? ground - 5 - hop : top + f2 / .8 * (fall - 5), 1.8, 0, TAU); ctx.fill();
              }
            }
          } else if (kind === "snow") {
            ctx.fillStyle = pale(.55);
            for (let i = 0; i < Math.min(40, Math.round(26 * power)); i++) {const p = wx[i], f2 = (p.v + t * (.1 + p.s * .07)) % 1; ctx.fillRect(bx + ((p.u + 1 - f2 * slant * .01) % 1) * bw + Math.sin(t * .8 + p.s * 30) * 4, top - 6 + f2 * (fall + 4), 1.5, 1.5);}
            ctx.strokeStyle = pale(.95); ctx.lineWidth = 1.1; ctx.beginPath();     // near flakes: little crosses that turn as they fall
            for (let i = 0; i < Math.min(24, Math.round(13 * power)); i++) {
              const p = wx[40 + i], f2 = (p.v + t * (.16 + p.s * .1)) % 1, xx = bx + ((p.u + 1 - f2 * slant * .014) % 1) * bw + Math.sin(t + p.s * 30) * 6, yy = top - 6 + f2 * (fall + 4), a2 = t * (.6 + p.s) + p.s * 9;
              for (let arm = 0; arm < 3; arm++) {const aa = a2 + arm * Math.PI / 3; ctx.moveTo(xx - Math.cos(aa) * 2.6, yy - Math.sin(aa) * 2.6); ctx.lineTo(xx + Math.cos(aa) * 2.6, yy + Math.sin(aa) * 2.6);}
            }
            ctx.stroke(); ctx.lineWidth = 1;
          } else if (kind === "fog") {
            for (let k = 0; k < 6; k++) {                                         // fog: soft banks sliding past at different speeds, hiding the land
              const off = ((t * (.022 + k * .007) + k * .37) % 1.7) - .5, yy = y0 + 12 + k * (hS - 18) / 5, len = bw * (.6 + (k % 2) * .3), bank = ctx.createLinearGradient(bx + off * bw, 0, bx + off * bw + len, 0);
              bank.addColorStop(0, mint(0)); bank.addColorStop(.5, mint(.34 - k * .025)); bank.addColorStop(1, mint(0));
              ctx.fillStyle = bank; ctx.fillRect(bx + off * bw, yy - 4, len, 8);
            }
          }
          if (lit) {
            ctx.strokeStyle = "#ffffff"; ctx.lineWidth = 1.7; ctx.lineJoin = "round"; ctx.beginPath();
            boltPts.pts.forEach((pt, i) => i ? ctx.lineTo(pt[0], pt[1]) : ctx.moveTo(pt[0], pt[1]));
            boltPts.fork.forEach((pt, i) => i ? ctx.lineTo(pt[0], pt[1]) : ctx.moveTo(pt[0], pt[1]));
            ctx.stroke(); ctx.lineWidth = 1; ctx.lineJoin = "miter";
          }
          if (wind >= 16 && kind !== "fog") {                                     // a strong wind shows as gusts crossing the window
            ctx.lineWidth = 1.1;
            for (let k = 0; k < 3; k++) {
              const off = (t * (.16 + wind / 120) + k * .37) % 1.3, gx = bx + bw * (1.1 - off * 1.2), gy = y0 + hS * (.3 + k * .2);
              ctx.strokeStyle = mint(.5 * Math.sin(Math.min(1, off / 1.3) * Math.PI)); ctx.beginPath(); ctx.moveTo(gx, gy); ctx.quadraticCurveTo(gx - 16, gy - 4, gx - 30, gy + 2); ctx.stroke();
            }
            ctx.lineWidth = 1;
          }
          ctx.restore();
          ctx.strokeStyle = mint(.32); ctx.strokeRect(bx + .5, y0 + .5, bw - 1, hS - 1);
        };

        /* WEATHER: the temperature, a window on the sky that behaves like the sky outside, and where today's temperature sits between its low and its high */
        panel(0, 0, "WEATHER", (bx, by, bw, bh) => {
          if (!sky) {text("FINDING YOUR PLACE", bx, by + 8, 10, "#dff7ec"); return null;}
          if (sky.off) {text("WEATHER IS OFF", bx, by + 8, 10, "#dff7ec"); text("PORTSMITH_WEATHER=OFF", bx, by + 26, 9, DIM, "left", 500); return null;}
          if (sky.set === false) {text("PLACE NOT FOUND", bx, by + 8, 10, "#dff7ec"); text("CHECK THE CONNECTION", bx, by + 26, 9, DIM, "left", 500); return null;}
          if (sky.error) {text(fit(String(sky.name).toUpperCase(), bw, 10), bx, by + 8, 10, KEY); text("NO SIGNAL", bx, by + 30, 12, "#dff7ec"); return null;}
          const demo = wxDemo >= 0 ? DEMOS[wxDemo] : null, hr = now2.getHours() + now2.getMinutes() / 60, dayNow = hr >= 6 && hr < 18;
          const kind = demo ? demo[0] : sky.kind, label = demo ? demo[1] : sky.label, wind = +sky.wind || 0, day = demo ? demo[2] : dayNow;
          /* The number and the words share the panel's width, so each is sized from what the other
             needs (the words used to get a fixed 58%, and a long name such as "Thunderstorm, hail"
             or a three-figure temperature ran into the number):
             - the number keeps its full size whenever the words fit beside it, and gives way (down
               to 20) only as far as the longest single word needs;
             - a name too long for one line breaks into two at the space nearest its middle;
             - "…" is the last resort. */
          const temp = Math.round(sky.temp) + "°";
          const wide = (s, size, weight = 600) => {ctx.font = `${weight} ${pt(size)}px ${MONO}`; return ctx.measureText(s).width;};
          const name = String(label).toUpperCase(), under = demo ? "DEMO " + (wxDemo + 1) + "/" + DEMOS.length : String(sky.name).toUpperCase();
          /* a very long place name is shortened with "…" rather than allowed to shrink the number */
          const need = Math.max(Math.min(wide(under, 8.5, 500), bw * .45), ...name.split(" ").map(word => wide(word.replace(/[,;]$/, ""), 9)));
          let big = clamp(bh * .25, 22, 36);
          while (big > 20 && bw - wide(temp, big) - 8 < need) big -= 1;
          text(temp, bx - 1, by + big / 2 + 1, big, LIT);
          const free = Math.max(24, bw - wide(temp, big) - 8);
          const sized = (s, from, floor, weight = 600) => {let size = from; while (size > floor && wide(s, size, weight) > free) size -= .5; return size;};
          let lines = [name];
          if (wide(name, sized(name, 10.5, 9.5)) > free && name.includes(" ")) {
            const half = name.length / 2, cut = [...name].map((ch, i) => ch === " " ? i : -1).filter(i => i > 0).reduce((a, b) => Math.abs(b - half) < Math.abs(a - half) ? b : a);
            lines = [name.slice(0, cut).replace(/[,;]$/, ""), name.slice(cut + 1)];      // the line break stands in for the comma
          }
          const rows = lines.length + (lines.length === 1 || big >= 28 ? 1 : 0), pitch = big / rows, largest = lines.length > 1 ? 9.5 : 10.5;
          lines.forEach((s, i) => {const size = sized(s, largest, 8); text(fit(s, free, size), bx + bw, by + pitch * (i + .5) + 1, size, "#dff7ec", "right");});
          if (rows > lines.length) {const size = sized(under, 9, 8, 500); text(fit(under, free, size, 500), bx + bw, by + pitch * (rows - .5) + 1, size, KEY, "right", 500);}
          const yr = by + bh - 6, lo = Math.round(sky.low), hi = Math.round(sky.high), x0 = bx + 30, x1 = bx + bw - 30, at = clamp((sky.temp - sky.low) / Math.max(1, sky.high - sky.low));
          text(lo + "°", bx, yr, 9.5, SOFT, "left", 500); text(hi + "°", bx + bw, yr, 9.5, SOFT, "right", 500);
          ctx.fillStyle = mint(.2); ctx.fillRect(x0, yr - 1.5, x1 - x0, 3);
          ctx.fillStyle = pale(.6); ctx.fillRect(x0, yr - 1.5, (x1 - x0) * at, 3);
          ctx.fillStyle = "#effcf5"; ctx.fillRect(Math.round(x0 + (x1 - x0) * at) - 1.5, yr - 5.5, 3, 11);
          const y0 = Math.round(by + big + 9), hS = Math.round(yr - 13 - y0);
          if (hS >= 26) skyScene(bx, y0, bw, hS, kind, label, demo ? demo[3] : wind, day, demo ? (day ? .3 : .7) : dayNow ? (hr - 6) / 12 : ((hr + 6) % 24) / 12);
          return ["WIND", Math.round(wind) + " " + String(sky.wind_unit).toUpperCase(), "FEELS LIKE", Math.round(sky.feels) + "°"];
        });

        /* RUN: the steps as a dial, the one in hand beating */
        panel(0, 1, "RUN", (bx, by, bw, bh) => {
          if (!page.steps) {text("NO RUN OPEN", bx, by + 8, 10.5, DIM); return null;}
          const n = page.steps, r = clamp(Math.min(bw / 2 - 26, (bh - 22) / 2 - 5), 18, 58), ox = bx + bw / 2, oy = by + r + 6, gap = .1;
          ctx.strokeStyle = mint(.3); ctx.lineWidth = 1; ctx.beginPath();                      // an outer ring of marks that turns slowly
          for (let i = 0; i < 48; i++) {const a2 = i / 48 * TAU + t * .05, long = i % 4 ? 2 : 4; ctx.moveTo(ox + Math.cos(a2) * (r + 6), oy + Math.sin(a2) * (r + 6)); ctx.lineTo(ox + Math.cos(a2) * (r + 6 + long), oy + Math.sin(a2) * (r + 6 + long));}
          ctx.stroke();
          for (let i = 0; i < n; i++) {
            const a0 = -Math.PI / 2 + i / n * TAU + gap / 2, a1 = -Math.PI / 2 + (i + 1) / n * TAU - gap / 2, done = i < page.step - 1, cur = i === page.step - 1;
            arc(ox, oy, r, a0, a1, done ? pale(.9) : cur ? pale(.45 + .55 * Math.abs(Math.sin(t * 2))) : mint(.2), cur ? 6 : 4.5);
          }
          arc(ox, oy, r - 10, 0, TAU, mint(.14));
          arc(ox, oy, r - 10, t * .8, t * .8 + .9, mint(.7), 1.5); arc(ox, oy, r - 10, t * .8 + Math.PI, t * .8 + Math.PI + .4, mint(.4), 1.5);
          text(pad2(page.step), ox, oy - r * .08, r * .6, LIT, "center"); if (r > 26) text("OF " + pad2(n), ox, oy + r * .44, 8.5, KEY, "center", 500);
          for (const sgn of [-1, 1]) {                                           // wings either side, so the dial sits in the full width
            const xe = sgn < 0 ? bx : bx + bw;
            ctx.strokeStyle = mint(.28); ctx.beginPath(); ctx.moveTo(ox + sgn * (r + 15), oy + .5); ctx.lineTo(xe, oy + .5); ctx.stroke();
            ctx.fillStyle = pale(.8); ctx.fillRect(xe - (sgn < 0 ? 0 : 3), oy - 1, 3, 3);
          }
          if (page.status) text(fit(page.status.toUpperCase(), bw, 9.5, 500), ox, by + bh - 4, 9.5, KEY, "center", 500);      // the state gets the full width under the dial, so it is never cut short
          return ["STEP", page.step + " OF " + n, "STAGE", String(page.stage || "—").toUpperCase()];
        });

        /* VOICE: what is being said, as it is said, on a scope */
        panel(0, 2, "VOICE", (bx, by, bw, bh) => {
          const mid = Math.round(by + bh / 2) + .5, amp = bh / 2 - 5, n = Math.floor(bw / 5), live2 = lvl > .03 || speaking;
          ctx.strokeStyle = mint(.09); ctx.lineWidth = 1; ctx.beginPath();                      // the scope's grid
          for (let i = 0; i <= 8; i++) {const xx = Math.round(bx + i / 8 * bw) + .5; ctx.moveTo(xx, by); ctx.lineTo(xx, by + bh);}
          for (const k of [-1, -.5, .5, 1]) {ctx.moveTo(bx, Math.round(mid + k * amp) + .5); ctx.lineTo(bx + bw, Math.round(mid + k * amp) + .5);}
          ctx.stroke();
          ctx.strokeStyle = mint(.3); ctx.beginPath(); ctx.moveTo(bx, mid); ctx.lineTo(bx + bw, mid); ctx.stroke();
          const head = bx + ((t * .22) % 1) * bw, trace = ctx.createLinearGradient(head - 46, 0, head, 0);   // the scope's sweep
          trace.addColorStop(0, mint(0)); trace.addColorStop(1, mint(.09));
          ctx.fillStyle = trace; ctx.fillRect(Math.max(bx, head - 46), by, Math.min(46, head - bx), bh);
          if (!live2) {                                                          // silent: three slow ribbons, so it is never dead
            for (let k = 2; k >= 0; k--) {
              ctx.strokeStyle = k ? mint(.6 - k * .18) : pale(.9); ctx.lineWidth = 1.5 - k * .25; ctx.beginPath();
              for (let i = 0; i <= 48; i++) {const u = i / 48, yy = mid + Math.sin(u * (7 + k * 2) + t * (1.1 + k * .5) + k) * amp * (.62 - k * .14) * Math.sin(u * Math.PI); i ? ctx.lineTo(bx + u * bw, yy) : ctx.moveTo(bx + u * bw, yy);}
              ctx.stroke();
            }
          } else for (let i = 0; i < n; i++) {                                    // speaking: the newest sound in the middle, running out to both sides
            const age = Math.round(Math.abs(i - (n - 1) / 2)), v = hist[hist.length - 1 - age] || 0, bar = 1.5 + v * amp * (.75 + .25 * Math.sin(i * 2.1 + t * 9));
            ctx.fillStyle = v > .02 ? pale(.5 + v * .5) : mint(.3); ctx.fillRect(bx + i * (bw / n), mid - bar, Math.max(1.6, bw / n - 1.8), bar * 2);
          }
          ctx.lineWidth = 1;
          return ["STATE", thinking ? "THINKING" : speaking ? "SPEAKING" : "READY", "VOICE", voiceOn ? "ON · " + HERE : "OFF", voiceOn ? KEY : DIM];
        });

        /* CLOCK: a dial with a sweeping second hand, and the figures under it */
        panel(1, 0, "CLOCK", (bx, by, bw, bh) => {
          const hrs = now2.getHours(), mins = now2.getMinutes(), secs = now2.getSeconds() + now2.getMilliseconds() / 1000;
          const r = clamp(Math.min(bw / 2 - 10, (bh - 22) / 2 - 6), 16, 60), ox = bx + bw / 2, oy = by + r + 7, up0 = -Math.PI / 2;
          ctx.lineWidth = 1; ctx.strokeStyle = mint(.36); ctx.beginPath();
          for (let i = 0; i < 60; i++) {if (i % 5 === 0) continue; const a2 = i / 60 * TAU; ctx.moveTo(ox + Math.cos(a2) * (r - 3), oy + Math.sin(a2) * (r - 3)); ctx.lineTo(ox + Math.cos(a2) * r, oy + Math.sin(a2) * r);}
          ctx.stroke();
          ctx.strokeStyle = pale(.9); ctx.lineWidth = 1.6; ctx.beginPath();
          for (let i = 0; i < 12; i++) {const a2 = i / 12 * TAU, long = i % 3 === 0 ? 8 : 5; ctx.moveTo(ox + Math.cos(a2) * (r - long), oy + Math.sin(a2) * (r - long)); ctx.lineTo(ox + Math.cos(a2) * r, oy + Math.sin(a2) * r);}
          ctx.stroke();
          arc(ox, oy, r + 6, up0, up0 + TAU, mint(.16)); arc(ox, oy, r + 6, up0, up0 + secs / 60 * TAU, pale(.9), 1.8);   // the minute filling up
          const hand = (frac, len, wdt, style) => {const a2 = up0 + frac * TAU; ctx.strokeStyle = style; ctx.lineWidth = wdt; ctx.beginPath(); ctx.moveTo(ox - Math.cos(a2) * len * .14, oy - Math.sin(a2) * len * .14); ctx.lineTo(ox + Math.cos(a2) * len, oy + Math.sin(a2) * len); ctx.stroke();};
          ctx.lineCap = "round";
          hand(((hrs % 12) + mins / 60) / 12, r * .5, 2.6, "#effcf5"); hand((mins + secs / 60) / 60, r * .76, 1.7, "#effcf5"); hand(secs / 60, r * .86, 1, "#91dfc0");
          ctx.lineCap = "butt"; ctx.lineWidth = 1;
          const sa = up0 + secs / 60 * TAU;
          ctx.fillStyle = "#effcf5"; ctx.beginPath(); ctx.arc(ox + Math.cos(sa) * (r + 6), oy + Math.sin(sa) * (r + 6), 2.4, 0, TAU); ctx.fill();
          ctx.beginPath(); ctx.arc(ox, oy, 2.6, 0, TAU); ctx.fill();
          for (const sgn of [-1, 1]) {
            const xe = sgn < 0 ? bx : bx + bw;
            ctx.strokeStyle = mint(.28); ctx.beginPath(); ctx.moveTo(ox + sgn * (r + 14), oy + .5); ctx.lineTo(xe, oy + .5); ctx.stroke();
            ctx.fillStyle = pale(.8); ctx.fillRect(xe - (sgn < 0 ? 0 : 3), oy - 1, 3, 3);
          }
          const shown = twelve ? (hrs % 12 || 12) : hrs;
          text((twelve ? String(shown) : pad2(shown)) + ":" + pad2(mins) + ":" + pad2(secs) + (twelve ? (hrs < 12 ? " AM" : " PM") : ""), ox, by + bh - 5, 13, LIT, "center");
          return [now2.toLocaleDateString(undefined, {weekday: "short"}).toUpperCase() + " · " + (zone || "LOCAL"), now2.toLocaleDateString(undefined, {day: "numeric", month: "short"}).toUpperCase(), "CHAT OPEN", pad2(up / 60) + ":" + pad2(up % 60), KEY];
        });

        /* MODEL: its name, and signals passing through it, faster while it is thinking */
        panel(1, 1, "MODEL", (bx, by, bw, bh) => {
          if (!page.model) {text("NO MODEL CHOSEN", bx, by + 8, 10.5, DIM); return null;}
          text(fit(page.model, bw, 13), bx, by + 6, 13, LIT);
          if (page.provider) text(fit(page.provider.toUpperCase(), bw, 9, 500), bx, by + 23, 9, KEY, "left", 500);
          const y0 = by + 36, y1 = by + bh - 2, L = LAYERS.length;
          if (y1 - y0 >= 26) {
            const at = (l, i) => [bx + 6 + l / (L - 1) * (bw - 12), y0 + (y1 - y0) * (i + .5) / LAYERS[l]];
            ctx.strokeStyle = mint(.2); ctx.lineWidth = 1; ctx.beginPath();
            for (let l = 0; l < L - 1; l++) for (let i = 0; i < LAYERS[l]; i++) for (let j = 0; j < LAYERS[l + 1]; j++) {const p0 = at(l, i), p1 = at(l + 1, j); ctx.moveTo(p0[0], p0[1]); ctx.lineTo(p1[0], p1[1]);}
            ctx.stroke();
            if (t > pulseDue && pulses.length < 16) {pulseDue = t + (thinking ? .07 : speaking ? .2 : .55) * (.6 + Math.random()); pulses.push({l: 0, i: (Math.random() * LAYERS[0]) | 0, j: (Math.random() * LAYERS[1]) | 0, q: 0});}
            for (let k = pulses.length - 1; k >= 0; k--) {
              const pu = pulses[k]; pu.q += dt * (thinking ? 3.2 : 1.7);
              if (pu.q >= 1) {
                netGlow[pu.l + 1][pu.j] = 1;
                if (pu.l + 2 < L) {pu.l++; pu.i = pu.j; pu.j = (Math.random() * LAYERS[pu.l + 1]) | 0; pu.q = 0;} else {pulses.splice(k, 1); continue;}
              }
              const p0 = at(pu.l, pu.i), p1 = at(pu.l + 1, pu.j), e = pu.q, e0 = Math.max(0, e - .3);
              ctx.strokeStyle = pale(.95); ctx.lineWidth = 1.6; ctx.beginPath(); ctx.moveTo(p0[0] + (p1[0] - p0[0]) * e0, p0[1] + (p1[1] - p0[1]) * e0); ctx.lineTo(p0[0] + (p1[0] - p0[0]) * e, p0[1] + (p1[1] - p0[1]) * e); ctx.stroke();
            }
            ctx.lineWidth = 1;
            for (let l = 0; l < L; l++) for (let i = 0; i < LAYERS[l]; i++) {
              const p0 = at(l, i), gl = netGlow[l][i]; netGlow[l][i] = gl * .93;
              if (gl > .05) {ctx.fillStyle = jade(.45 * gl); ctx.beginPath(); ctx.arc(p0[0], p0[1], 8, 0, TAU); ctx.fill();}
              ctx.fillStyle = "rgba(4,14,11,.9)"; ctx.beginPath(); ctx.arc(p0[0], p0[1], 3.4, 0, TAU); ctx.fill();
              ctx.strokeStyle = pale(.55 + .45 * gl); ctx.lineWidth = 1.2; ctx.stroke(); ctx.lineWidth = 1;
              if (gl > .25) {ctx.fillStyle = pale(gl); ctx.beginPath(); ctx.arc(p0[0], p0[1], 1.8, 0, TAU); ctx.fill();}
            }
          }
          return ["WORK TIME", page.work || "0s", "REPLIES", pad2(page.replies || 0)];
        });

        /* THIS MAC: the battery as a gauge, the machine's figures, and how smoothly this picture is being drawn */
        panel(1, 2, HERE, (bx, by, bw, bh) => {
          const level = power ? Math.round(power.level * 100) : null, r = clamp(Math.min(bh * .34, bw * .17), 18, 30), ox = bx + r + 4, oy = by + r + 5, a0 = Math.PI * .75, span = Math.PI * 1.5;
          arc(ox, oy, r, a0, a0 + span, mint(.2), 5);
          if (level !== null) {
            arc(ox, oy, r, a0, a0 + span * level / 100, pale(level < 20 ? .5 + .45 * Math.abs(Math.sin(t * 3)) : .9), 5);
            if (power.charging) {const q = (t * .45) % 1, am = a0 + span * level / 100 * q; arc(ox, oy, r, am - .16, am, "#ffffff", 5);}      // charging: light runs up the gauge
          }
          ctx.strokeStyle = mint(.45); ctx.lineWidth = 1; ctx.beginPath();
          for (let i = 0; i <= 6; i++) {const a2 = a0 + span * i / 6; ctx.moveTo(ox + Math.cos(a2) * (r - 6), oy + Math.sin(a2) * (r - 6)); ctx.lineTo(ox + Math.cos(a2) * (r - 10), oy + Math.sin(a2) * (r - 10));}
          ctx.stroke();
          text(level === null ? "—" : String(level), ox, oy - 1, r * .62, LIT, "center"); text("%", ox, oy + r * .58, 8.5, KEY, "center", 500);
          const x2 = ox + r + 14, w2 = bx + bw - x2, rows = [["", power ? (power.charging ? "CHARGING" : "ON BATTERY") : "—"], ["CORES", String(navigator.hardwareConcurrency || "—")], ["MEM", (page.memory || "—").replace(/\s*installed/i, "").toUpperCase()]];
          rows.forEach(([label, value], k) => {
            const yy = oy - 15 + k * 15;
            text(label, x2, yy, 8.5, DIM, "left", 500); text(fit(value, label ? w2 - 30 : w2, 9.5), bx + bw, yy, 9.5, k === 0 && power && power.charging ? KEY : LIT, "right");
          });
          const ys = oy + r + 12, hs = by + bh - 3 - ys, rate = fpsHist[fpsHist.length - 1];
          if (hs >= 14) {                                                        // the picture's own frame rate, traced as it runs
            const peak = Math.max(60, ...fpsHist) * 1.15;
            ctx.strokeStyle = mint(.1); ctx.beginPath();
            for (let i = 0; i <= 6; i++) {const xx = Math.round(bx + i / 6 * bw) + .5; ctx.moveTo(xx, ys); ctx.lineTo(xx, ys + hs);}
            ctx.stroke();
            ctx.strokeStyle = mint(.3); ctx.strokeRect(bx + .5, Math.round(ys) + .5, bw - 1, Math.round(hs) - 1);
            ctx.beginPath(); ctx.moveTo(bx, ys + hs);
            for (let i = 0; i < fpsHist.length; i++) ctx.lineTo(bx + i / (fpsHist.length - 1) * bw, ys + hs - fpsHist[i] / peak * (hs - 3));
            ctx.lineTo(bx + bw, ys + hs); ctx.closePath(); ctx.fillStyle = jade(.16); ctx.fill();
            ctx.strokeStyle = pale(.9); ctx.lineWidth = 1.3; ctx.beginPath();
            for (let i = 0; i < fpsHist.length; i++) {const xx = bx + i / (fpsHist.length - 1) * bw, yy = ys + hs - fpsHist[i] / peak * (hs - 3); i ? ctx.lineTo(xx, yy) : ctx.moveTo(xx, yy);}
            ctx.stroke(); ctx.lineWidth = 1;
            ctx.fillStyle = "#effcf5"; ctx.fillRect(bx + bw - 3, ys + hs - rate / peak * (hs - 3) - 2, 4, 4);
          }
          const link = navigator.connection, on = navigator.onLine;
          return ["PICTURE", rate ? Math.round(rate) + " FPS" : "—", "NETWORK", on ? (link && link.downlink ? link.downlink + " MB/S" : "ONLINE") : "OFFLINE", on ? KEY : "#dff7ec"];
        });
      }

      /* Readouts in the corners of the frame */
      if (w >= 760) {
        ctx.globalAlpha = ease(boot * 3 - 1.4);
        const y = h - 30, stateName = thinking ? "THINKING" : speaking ? "SPEAKING" : phase === "replying" ? "REPLY RECEIVED" : "READY";
        const wd = tag(stateName, 56, y);
        const bars = 14, bw = 5, gap = 3, bx = 56 + wd + 14;
        for (let i = 0; i < bars; i++) {
          const on = lvl * bars > i || (thinking && Math.floor(t * 12) % bars === i);
          ctx.fillStyle = on ? "#a6e6c9" : "rgba(200,238,219,.18)"; ctx.fillRect(bx + i * (bw + gap), y - 4, bw, 9);
        }
        tag(voiceOn ? "VOICE ON · ON " + HERE : "VOICE OFF", w - 56, y, "right", false);
        ctx.globalAlpha = 1;
      }

      /* Glow: a small soft copy of the whole picture laid back over it.
         The picture is copied once, at half size; the glow and the doubled image below are both
         made from that copy. (Each used to copy the full-size picture onto itself, three
         full copies a frame, which was the heaviest thing the graphics card was asked to do.) */
      ctx.setTransform(1, 0, 0, 1, 0, 0);
      if (quality === 2) {
        const hw = Math.max(2, c.width >> 1), hh = Math.max(2, c.height >> 1);
        if (halfC.width !== hw || halfC.height !== hh) {halfC.width = hw; halfC.height = hh;}
        half.globalCompositeOperation = "copy"; half.drawImage(c, 0, 0, hw, hh);
        const bw2 = Math.max(2, Math.round(c.width / 6)), bh2 = Math.max(2, Math.round(c.height / 6));
        if (bloomC.width !== bw2 || bloomC.height !== bh2) {bloomC.width = bw2; bloomC.height = bh2;}
        bloom.clearRect(0, 0, bw2, bh2); bloom.filter = "blur(2px)"; bloom.drawImage(halfC, 0, 0, bw2, bh2); bloom.filter = "none";
        ctx.globalCompositeOperation = "lighter"; ctx.globalAlpha = .42;
        ctx.drawImage(bloomC, 0, 0, c.width, c.height); ctx.globalAlpha = 1; ctx.globalCompositeOperation = "source-over";
      }

      /* What makes it read as projected light rather than a drawing:
         a faint doubled image to either side, a raster of dark lines cut through it, a band of
         weaker signal that drifts down the frame, and an occasional dip in brightness. */
      if (quality === 2 && !reduce.matches) {
        ctx.globalCompositeOperation = "lighter";
        ctx.globalAlpha = .13; ctx.drawImage(halfC, Math.round(2.4 * dpr), 0, c.width, c.height);
        ctx.globalAlpha = .08; ctx.drawImage(halfC, -Math.round(2.4 * dpr), 0, c.width, c.height);
        ctx.globalAlpha = 1;
      }
      /* The scan lines, the drifting band and the dips in brightness are on the sheet over the
         whole chat, so they cross the words as well as the picture. */
      /* (The picture used to dip in brightness at random moments, and tear sideways every few
         seconds. Both read as flashes and were hard on the eyes, so neither happens any more.) */
      if ((t < dimUntil) !== dimmed) {dimmed = t < dimUntil; veil.classList.toggle("dim", dimmed);}
      ctx.globalCompositeOperation = "source-over";

      /* Now and then the projection tears for an instant, the way a hologram does */
      if ((t < glitchEnd) !== tearing) {tearing = t < glitchEnd; dialog.classList.toggle("up-tear", tearing);}
      if (t < glitchEnd) {
        for (let k = 0; k < 3; k++) {
          const sy = Math.round((cy - R * 1.4 + Math.random() * R * 2.8) * dpr), sh = Math.round((5 + Math.random() * 16) * dpr), dx = Math.round((Math.random() * 2 - 1) * 16 * dpr);
          const sx = Math.max(0, Math.round((cx - R * 2) * dpr)), sw = Math.min(c.width - sx, Math.round(R * 4 * dpr));
          if (sw > 0 && sy > 0 && sy + sh < c.height) ctx.drawImage(c, sx, sy, sw, sh, sx + dx, sy, sw, sh);
        }
      }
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
  c.upQuality = q => {quality = q; locked = true; trial = null; slowFrames = 0; calm = 0;};      // for checking each level by hand
  requestAnimationFrame(frame);
}
