/* Draws the star field shared by the explanation chat and page backdrops. */
/* What the rest of the app shares with the chat.
   The chat is set in deep space with a sphere of particles at its heart. These two pieces carry
   that into every page, so the app and the chat are one place:
     - mountSpace: the same field of stars, drifting slowly toward you, behind every page
     - mountOrb:   the particle sphere itself, small and live, as the button that opens the chat
   Both are light: they draw on the shared beat (pace.js), about 30 times a second, at plain
   resolution. They stop while the chat is open, the tab is hidden or nobody is using the page,
   and hold still for anyone who has asked for less motion.
   Presentation only. */
import { beat, idle } from "./pace.js";
const TAU = Math.PI * 2;
const reduce = matchMedia("(prefers-reduced-motion: reduce)");
const root = document.documentElement;
const resting = () => root.classList.contains("up-chat-open") || document.hidden || idle();
/* The background turned off in Settings (shared/background-setting.js) is drawn as for reduced motion: once, and still. */
const still = () => reduce.matches || root.dataset.backgroundAnimation === "off";
/* The sky is the same on every page and carries on across a change of page: everything in it is
   placed by fixed numbers and by the clock, never by chance, so a new page draws exactly the frame
   the last one would have drawn next. */
const seeded = seed => () => {seed = seed + 0x6D2B79F5 | 0; let t = Math.imul(seed ^ seed >>> 15, 1 | seed); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296;};
const place = (i, cycle, salt) => {let v = Math.imul(i * 2 + salt + 1, 2654435761) ^ Math.imul(cycle + 7, 40503); v ^= v >>> 15; v = Math.imul(v, 2246822519); v ^= v >>> 13; return ((v >>> 0) / 4294967296) * 2 - 1;};

export function mountSpace(layer) {
  if (!layer || layer.querySelector(":scope > .up-space")) return;
  const c = document.createElement("canvas");
  c.className = "up-space"; c.setAttribute("aria-hidden", "true");
  layer.prepend(c);
  const ctx = c.getContext("2d");
  const rnd = seeded(20261126);
  const stars = Array.from({length: 460}, () => ({phase: rnd() * .93, n: rnd()}));
  /* Faint clouds of colour, drawn once and reused */
  const cloud = document.createElement("canvas"); cloud.width = cloud.height = 256;
  {
    const n = cloud.getContext("2d"), tints = ["101,198,163", "120,255,235", "44,132,120", "74,150,186"];
    n.globalCompositeOperation = "lighter";
    for (let i = 0; i < 40; i++) {
      const a = rnd() * TAU, d = Math.pow(rnd(), .7) * 100, x = 128 + Math.cos(a) * d, y = 128 + Math.sin(a) * d * .7, r = 16 + rnd() * 52;
      const g = n.createRadialGradient(x, y, 0, x, y, r), tint = tints[(rnd() * tints.length) | 0];
      g.addColorStop(0, `rgba(${tint},${.05 + rnd() * .07})`); g.addColorStop(1, `rgba(${tint},0)`);
      n.fillStyle = g; n.fillRect(x - r, y - r, r * 2, r * 2);
    }
    n.globalCompositeOperation = "destination-in";
    const e = n.createRadialGradient(128, 128, 30, 128, 128, 128); e.addColorStop(0, "#000"); e.addColorStop(1, "rgba(0,0,0,0)");
    n.fillStyle = e; n.fillRect(0, 0, 256, 256);
  }
  /* A sheet of far, still stars */
  const far = document.createElement("canvas"); far.width = far.height = 512;
  {
    const k = far.getContext("2d");
    for (let i = 0; i < 380; i++) {k.fillStyle = `rgba(200,238,219,${.1 + Math.pow(rnd(), 2.4) * .6})`; const s = rnd() > .93 ? 1.6 : 1; k.fillRect(rnd() * 512, rnd() * 512, s, s);}
  }
  let farFill = null, t = 0, mx = 0, my = 0, tx = 0, ty = 0, drawn = false;
  let away = 0, since = 0;                                // time spent holding still because nobody was here: the sky's clock leaves it out, so the stars go on from where they were
  try {const kept = JSON.parse(sessionStorage.getItem("up-sky") || "null"); if (kept) {mx = tx = +kept[0] || 0; my = ty = +kept[1] || 0; away = +kept[2] || 0;}} catch {}     // where the view was leaning on the last page
  addEventListener("pointermove", e => {tx = e.clientX / innerWidth * 2 - 1; ty = e.clientY / innerHeight * 2 - 1;}, {passive: true});
  addEventListener("pagehide", () => {try {sessionStorage.setItem("up-sky", JSON.stringify([mx, my, away + (since && Date.now() - since)]));} catch {}});
  const draw = () => {
    const w = c.clientWidth, h = c.clientHeight;
    if (!w || !h) return;                                   // hidden in the Original and Clean looks
    if (c.width !== w || c.height !== h) {c.width = w; c.height = h;}
    t = (Date.now() - away) / 1000 % 86400; mx += (tx - mx) * .04; my += (ty - my) * .04;      // the clock, so every page agrees on the frame
    ctx.setTransform(1, 0, 0, 1, 0, 0); ctx.clearRect(0, 0, w, h); ctx.globalCompositeOperation = "lighter";
    for (const [scale, turn, ox, oy, alpha] of [[1.5, .004, -.16, -.12, .17], [1.1, -.003, .26, .2, .11]]) {
      const size = Math.max(w, h) * scale;
      ctx.save(); ctx.translate(w / 2 + ox * w - mx * 16 * scale, h / 2 + oy * h - my * 10 * scale); ctx.rotate(t * turn + scale * 2); ctx.globalAlpha = alpha;
      ctx.drawImage(cloud, -size / 2, -size / 2, size, size); ctx.restore();
    }
    if (!farFill) farFill = ctx.createPattern(far, "repeat");
    farFill.setTransform(new DOMMatrix().translateSelf(w / 2 - mx * 7, h / 2 - my * 5).rotateSelf(t * .25));
    ctx.globalAlpha = .85; ctx.fillStyle = farFill; ctx.fillRect(0, 0, w, h);
    const fx = w / 2 + mx * 22, fy = h * .46 + my * 14;
    ctx.fillStyle = "rgb(214,244,228)";
    for (let i = 0; i < stars.length; i++) {                // the nearer stars come slowly toward you and pass by, as they do in the chat
      const s = stars[i], gone = t * .016 * (.5 + s.n) + s.phase, cycle = Math.floor(gone / .93);
      s.z = 1 - (gone - cycle * .93);
      const x = place(i, cycle, 0), y = place(i, cycle, 1);
      const sx = fx + x / s.z * w * .26, sy = fy + y / s.z * h * .26;
      if (sx < -4 || sx > w + 4 || sy < -4 || sy > h + 4) continue;
      const near = 1 - s.z, size = near * near * 2.6 + .7;
      ctx.globalAlpha = Math.min(.9, Math.pow(near, 1.1) * .85 * (.7 + .3 * Math.sin(t * (.8 + s.n) + s.n * 30)));
      ctx.fillRect(sx, sy, size, size);
    }
    ctx.globalAlpha = 1; drawn = true;
  };
  const tick = now => {
    requestAnimationFrame(tick);
    if (!beat(now)) return;
    if (idle()) since ||= Date.now();
    else if (since) {away += Date.now() - since; since = 0;}
    if (resting()) return;
    if (still()) {if (!drawn || c.width !== c.clientWidth || c.height !== c.clientHeight) draw(); return;}
    draw();
  };
  requestAnimationFrame(tick);
}

export function mountOrb(button) {
  if (!button || button.querySelector(":scope > .up-orb-live")) return;
  const c = document.createElement("canvas");
  c.className = "up-orb-live"; c.setAttribute("aria-hidden", "true");
  button.prepend(c); button.classList.add("has-orb");
  const ctx = c.getContext("2d"), N = 230, pts = new Float32Array(N * 3);
  for (let i = 0; i < N; i++) {const y = 1 - (i + .5) / N * 2, r = Math.sqrt(1 - y * y), th = i * 2.399963229728653; pts[i * 3] = Math.cos(th) * r; pts[i * 3 + 1] = y; pts[i * 3 + 2] = Math.sin(th) * r;}
  let last = 0, t = 0, drawn = false, hover = 0, over = false;
  button.addEventListener("pointerenter", () => {over = true;});
  button.addEventListener("pointerleave", () => {over = false;});
  const draw = dt => {
    const size = c.clientWidth;
    if (!size) return;
    const dpr = Math.min(devicePixelRatio || 1, 2), px = Math.round(size * dpr);
    if (c.width !== px) {c.width = c.height = px;}
    const off = button.getAttribute("aria-disabled") === "true";
    hover += ((over && !off ? 1 : 0) - hover) * .12;
    t += dt * (off ? .25 : .8 + hover * 1.6);
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0); ctx.clearRect(0, 0, size, size); ctx.globalCompositeOperation = "lighter";
    const cx = size / 2, cy = size / 2, R = size * (.36 + hover * .03), ca = Math.cos(t), sa = Math.sin(t), ct = Math.cos(.42), st = Math.sin(.42), dim = off ? .45 : 1;
    const heart = ctx.createRadialGradient(cx, cy, 0, cx, cy, R * .7);
    heart.addColorStop(0, `rgba(237,253,244,${(.55 + hover * .3) * dim})`); heart.addColorStop(.5, `rgba(101,198,163,${.2 * dim})`); heart.addColorStop(1, "rgba(101,198,163,0)");
    ctx.fillStyle = heart; ctx.beginPath(); ctx.arc(cx, cy, R * .7, 0, TAU); ctx.fill();
    for (let i = 0; i < N; i++) {
      const x0 = pts[i * 3], y0 = pts[i * 3 + 1], z0 = pts[i * 3 + 2], swell = 1 + .05 * Math.sin(x0 * 3 + t * 1.3) * Math.sin(y0 * 2.6 - t);
      const x = (x0 * ca + z0 * sa) * swell, z1 = (-x0 * sa + z0 * ca) * swell, y = y0 * swell * ct - z1 * st, z = y0 * swell * st + z1 * ct, p = 3 / (3 + z);
      const near = (1 - z) / 2, s = (.45 + near * 1.15) * p;
      ctx.fillStyle = near > .6 ? "rgb(236,253,245)" : "rgb(128,204,180)";
      ctx.globalAlpha = (.18 + .8 * near * near) * dim;
      ctx.fillRect(cx + x * R * p - s / 2, cy + y * R * p - s / 2, s, s);
    }
    ctx.globalAlpha = 1; drawn = true;
  };
  const tick = now => {
    if (!c.isConnected) return;
    requestAnimationFrame(tick);
    if (!beat(now)) return;
    const dt = Math.min((now - last) / 1000, .1); last = now;
    if (resting()) return;
    if (reduce.matches) {if (!drawn) draw(0); return;}
    draw(dt);
  };
  requestAnimationFrame(tick);
}
