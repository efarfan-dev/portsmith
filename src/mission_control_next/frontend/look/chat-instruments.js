/* Draws the six live instruments in the shared explanation chat. */

export function drawInstruments({ DEMOS, HERE, LAYERS, MONO, TAU, arc, boot, clamp, colW, cx, cy, dpr, dt, ease, fpsHist, h, hist, jade,
  lvl, main, mint, netGlow, nowS, opened, pad2, page, pale, panelC, power, pt, pulses, px, py, quality,
  sky, speaking, t, tag, text, thinking, took, twelve, voiceOn, w, wx, wxDemoAt, zone }, state) {
  /* Six live instruments down the sides. Each shows something real and moves with it: the sky
     outside, this project's run, the voice, the time, the model at work, and this Mac.
     All six are built on one plan, so they read as a set: a framed plate with its name at the
     top, one drawn instrument filling the middle, and two figures along the foot. Each points
     at the core. They need room beside the conversation. */
  const gutter = (w - colW) / 2, iw = Math.min(204, gutter - 72), topY = 112, room = h - 54 - 16 - topY;
  if (took > 0 && took < 400) {state.fpsSum += 1000 / took; state.fpsN++;}
  if (t - state.fpsAt > .25 && state.fpsN) {state.fpsAt = t; if (!fpsHist[fpsHist.length - 1]) fpsHist.fill(state.fpsSum / state.fpsN); fpsHist.push(state.fpsSum / state.fpsN); fpsHist.shift(); state.fpsSum = 0; state.fpsN = 0;}
  if (!(iw >= 150 && room >= 500)) state.wxRect = null;
  if (iw >= 150 && room >= 500) {
    const now2 = new Date(), up = t - opened, each = room / 3;
    const DIM = "#adcbbd", SOFT = "#d3e7dd", KEY = "#a3ecd0", LIT = "#ffffff";      // brighter, for reading
    const fit = (s, max, size, weight = 600) => {
      state.ctx.font = `${weight} ${pt(size)}px ${MONO}`;
      if (state.ctx.measureText(s).width <= max) return s;
      let k = s.length; while (k > 1 && state.ctx.measureText(s.slice(0, k) + "…").width > max) k--;
      return s.slice(0, k) + "…";
    };
    /* The plate every instrument sits on. draw(bx, by, bw, bh) fills the middle and returns the
       two figures for the foot as [label, value, label, value].
       The plates stand upright and level, so everything on them reads straight; the sphere in
       the middle carries the depth. */
    const ph = Math.round(each - 18), Wf = iw + 4, Hf = ph + 4;
    const ps = quality === 2 ? dpr * 1.25 : dpr, every = quality === 2 ? 1 / 30 : quality === 1 ? 1 / 20 : 1 / 10;
    if (state.wxDemo >= 0 && nowS - wxDemoAt > 14) state.wxDemo = -1;
    const panel = (side, slot, title, draw) => {
      const g = ease(boot * 3.4 - 1 - slot * .28);
      if (g <= 0) return;
      const idx = side * 3 + slot, pc = panelC[idx], cw = Math.round(Wf * ps), chh = Math.round(Hf * ps);
      if (pc.cv.width !== cw || pc.cv.height !== chh) {pc.cv.width = cw; pc.cv.height = chh; pc.at = -1;}
      if (pc.at < 0 || nowS >= pc.at) {                                       // redraw the flat plate
        pc.at = pc.at < 0 ? nowS + every * (1 + idx / 6) : Math.max(pc.at + every, nowS);
        const x = 0, y = 0, cut = 10;
        state.ctx = pc.k; state.ctx.setTransform(ps, 0, 0, ps, 2 * ps, 2 * ps); state.ctx.clearRect(-2, -2, iw + 4, ph + 4);
        state.typing = ease(boot * 3.4 - 1.5 - slot * .28);
        state.ctx.beginPath(); state.ctx.moveTo(x + cut, y + .5); state.ctx.lineTo(x + iw - .5, y + .5); state.ctx.lineTo(x + iw - .5, y + ph - cut); state.ctx.lineTo(x + iw - cut, y + ph - .5); state.ctx.lineTo(x + .5, y + ph - .5); state.ctx.lineTo(x + .5, y + cut); state.ctx.closePath();
        state.ctx.strokeStyle = mint(.3); state.ctx.lineWidth = 1; state.ctx.stroke();
        state.ctx.strokeStyle = pale(.9); state.ctx.lineWidth = 1.5; state.ctx.beginPath();     // two lit corners, opposite the two cut ones
        state.ctx.moveTo(x + iw - 16, y + .5); state.ctx.lineTo(x + iw - .5, y + .5); state.ctx.lineTo(x + iw - .5, y + 16);
        state.ctx.moveTo(x + 16, y + ph - .5); state.ctx.lineTo(x + .5, y + ph - .5); state.ctx.lineTo(x + .5, y + ph - 16);
        state.ctx.stroke(); state.ctx.lineWidth = 1;
        tag(title, x + 13, y + 15, "left", true, 9.5);
        state.ctx.fillStyle = pale(.3 + .65 * Math.abs(Math.sin(t * 1.5 + slot * 1.3 + side * 2)));   // it is live: a mark that beats
        state.ctx.fillRect(x + iw - 19, y + 12, 5, 5);
        const rule = state.ctx.createLinearGradient(x, 0, x + iw, 0);
        rule.addColorStop(0, pale(.7)); rule.addColorStop(.3, mint(.3)); rule.addColorStop(1, mint(.1));
        state.ctx.strokeStyle = rule; state.ctx.beginPath(); state.ctx.moveTo(x + 13, y + 27.5); state.ctx.lineTo(x + iw - 13, y + 27.5); state.ctx.stroke();
        const bx = x + 14, bw = iw - 28, foot = draw(bx, y + 37, bw, ph - 37 - 46);
        if (foot) {
          state.ctx.strokeStyle = mint(.2); state.ctx.setLineDash([2, 3]); state.ctx.beginPath(); state.ctx.moveTo(bx, y + ph - 38.5); state.ctx.lineTo(bx + bw, y + ph - 38.5); state.ctx.stroke(); state.ctx.setLineDash([]);
          let size = 11.5;                                                     // the two figures share the width: the type steps down before anything is cut short
          for (const tryS of [11.5, 10.5, 9.5, 8.8, 8.2]) {size = tryS; state.ctx.font = `600 ${pt(tryS)}px ${MONO}`; if (state.ctx.measureText(String(foot[1])).width + state.ctx.measureText(String(foot[3])).width <= bw - 12) break;}
          state.ctx.font = `600 ${pt(size)}px ${MONO}`;
          const w1 = state.ctx.measureText(String(foot[1])).width, w3 = state.ctx.measureText(String(foot[3])).width, over = w1 + w3 > bw - 12, share = over ? (bw - 12) * w1 / (w1 + w3) : w1 + 1;
          text(foot[0], bx, y + ph - 27, 8.5, DIM, "left", 500); text(over ? fit(String(foot[1]), share, size) : String(foot[1]), bx, y + ph - 13, size, LIT);
          text(foot[2], bx + bw, y + ph - 27, 8.5, DIM, "right", 500); text(over ? fit(String(foot[3]), bw - 12 - share, size) : String(foot[3]), bx + bw, y + ph - 13, size, foot[4] || LIT, "right");
        }
        state.typing = 1; state.ctx = main;
      }
      const rise = (1 - g) * 12, flatX = (side ? w - 44 - iw : 44) - px * 13 - 2, flatY = topY + slot * each - py * 8 - 2 + rise;
      const at = (u, v) => [flatX + u, flatY + v];
      state.ctx.save(); state.ctx.globalAlpha = g;
      {                                                                     // the glass itself, in one piece, following the plate's cut corners
        const cut = 12, edge = [];
        for (let i = 0; i <= 6; i++) edge.push(at(cut + (Wf - cut) * i / 6, 0));
        for (let i = 1; i <= 6; i++) edge.push(at(Wf, (Hf - cut) * i / 6));
        for (let i = 0; i <= 6; i++) edge.push(at(Wf - cut - (Wf - cut) * i / 6, Hf));
        for (let i = 1; i <= 6; i++) edge.push(at(0, Hf - (Hf - cut) * i / 6));
        const a0 = at(Wf / 2, 0), a1 = at(Wf / 2, Hf), glass = state.ctx.createLinearGradient(a0[0], a0[1], a1[0], a1[1]);
        glass.addColorStop(0, "rgba(150,255,215,.075)"); glass.addColorStop(.22, "rgba(4,15,11,.5)"); glass.addColorStop(1, "rgba(2,9,7,.64)");     // darker glass, so the figures stand out from the stars behind
        state.ctx.beginPath(); edge.forEach((pt, i) => i ? state.ctx.lineTo(pt[0], pt[1]) : state.ctx.moveTo(pt[0], pt[1])); state.ctx.closePath(); state.ctx.fillStyle = glass; state.ctx.fill();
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
          state.ctx.setTransform(ax * dpr, ay * dpr, bx2 * dpr, by2 * dpr, ox * dpr, oy * dpr);
          state.ctx.drawImage(pc.cv, i * sw, j * sh, sw, sh, 0, 0, 1.012, 1.012);
        }
        row = below;
      }
      state.ctx.restore();
      if (idx === 0) {const c0 = at(0, 0), c1 = at(Wf, 0), c2 = at(0, Hf), c3 = at(Wf, Hf), x0 = Math.min(c0[0], c2[0]), y0 = Math.min(c0[1], c1[1]); state.wxRect = {x: x0, y: y0, w: Math.max(c1[0], c3[0]) - x0, h: Math.max(c2[1], c3[1]) - y0};}
      {                                                                     // a short pointer at the core, with a signal running along it
        const edgeIn = at(side ? 0 : Wf, Hf / 2), inn = edgeIn[0], sy0 = edgeIn[1], dirIn = side ? -1 : 1;
        const ang = Math.atan2(cy - sy0, cx - inn), len = 22 * g, q = (t * .45 + slot * .33 + side * .5) % 1;
        state.ctx.strokeStyle = mint(.45 * g); state.ctx.lineWidth = 1; state.ctx.beginPath(); state.ctx.moveTo(inn + dirIn * 4, sy0); state.ctx.lineTo(inn + dirIn * 4 + Math.cos(ang) * len, sy0 + Math.sin(ang) * len); state.ctx.stroke();
        state.ctx.fillStyle = pale(.95 * g * Math.sin(q * Math.PI)); state.ctx.fillRect(inn + dirIn * 4 + Math.cos(ang) * len * q - 1.5, sy0 + Math.sin(ang) * len * q - 1.5, 3, 3);
      }
    };
    /* A window on the sky. It is drawn for every kind of weather: clear by day and by night,
       part cloud, overcast, fog, drizzle, rain, heavy rain, snow, thunder and hail. The name of
       the weather sets how hard it comes down, the wind sets its slant and how fast the cloud moves. */
    const skyScene = (bx, y0, bw, hS, kind, label, wind, day, u) => {
      const lab = String(label).toLowerCase(), power = /light|grains|mostly/.test(lab) ? .55 : /heavy|hail/.test(lab) ? 1.6 : 1;
      const drizzle = /drizzle/.test(lab), hail = /hail/.test(lab), partly = /partly|mostly/.test(lab), wet = kind === "rain" || kind === "storm";
      const heavy = wet || kind === "snow" || (kind === "cloud" && !partly), ground = y0 + hS - 7, slant = clamp(wind / 26, .1, 1.1) * 6;
      state.ctx.save(); state.ctx.beginPath(); state.ctx.rect(bx, y0, bw, hS); state.ctx.clip();
      const air = state.ctx.createLinearGradient(0, y0, 0, y0 + hS);
      air.addColorStop(0, day && !heavy ? "rgba(16,52,41,.6)" : "rgba(3,11,9,.66)"); air.addColorStop(1, jade(day ? (heavy ? .16 : .34) : .13));
      state.ctx.fillStyle = air; state.ctx.fillRect(bx, y0, bw, hS);
      if (!day && !heavy && kind !== "fog") for (let i = 0; i < 30; i++) {         // stars
        const p = wx[i], sz = p.s > .85 ? 2 : 1.3;
        state.ctx.fillStyle = pale(.2 + .75 * Math.abs(Math.sin(t * (.5 + p.s) + p.s * 20))); state.ctx.fillRect(bx + p.u * bw, y0 + p.v * (hS - 18), sz, sz);
      }
      const sunX = bx + 10 + u * (bw - 20), sunY = ground - 3 - Math.sin(u * Math.PI) * (hS - 24), shine = kind === "fog" ? .5 : heavy ? .22 : 1;
      state.ctx.strokeStyle = mint(.26 * shine + .06); state.ctx.lineWidth = 1; state.ctx.setLineDash([2, 4]); state.ctx.beginPath();     // the path the sun or moon takes across the sky
      for (let i = 0; i <= 24; i++) {const k = i / 24, xx = bx + 10 + k * (bw - 20), yy = ground - 3 - Math.sin(k * Math.PI) * (hS - 24); i ? state.ctx.lineTo(xx, yy) : state.ctx.moveTo(xx, yy);}
      state.ctx.stroke(); state.ctx.setLineDash([]);
      const halo2 = state.ctx.createRadialGradient(sunX, sunY, 0, sunX, sunY, 20);
      halo2.addColorStop(0, jade(.6 * shine)); halo2.addColorStop(1, jade(0));
      state.ctx.fillStyle = halo2; state.ctx.beginPath(); state.ctx.arc(sunX, sunY, 20, 0, TAU); state.ctx.fill();
      if (day) {
        state.ctx.fillStyle = pale(.97 * shine); state.ctx.beginPath(); state.ctx.arc(sunX, sunY, 5, 0, TAU); state.ctx.fill();
        state.ctx.strokeStyle = pale(.7 * shine); state.ctx.lineWidth = 1.2; state.ctx.beginPath();
        for (let i = 0; i < 12; i++) {const a2 = i / 12 * TAU + t * .18, far2 = i % 2 ? 10 : 12.5; state.ctx.moveTo(sunX + Math.cos(a2) * 7.5, sunY + Math.sin(a2) * 7.5); state.ctx.lineTo(sunX + Math.cos(a2) * far2, sunY + Math.sin(a2) * far2);}
        state.ctx.stroke(); state.ctx.lineWidth = 1;
      } else {
        state.ctx.fillStyle = pale(.95 * Math.max(.4, shine)); state.ctx.beginPath(); state.ctx.arc(sunX, sunY, 6, 0, TAU); state.ctx.fill();
        state.ctx.fillStyle = "rgb(3,12,9)"; state.ctx.beginPath(); state.ctx.arc(sunX + 3, sunY - 1.5, 5.2, 0, TAU); state.ctx.fill();          // the bite that makes it a crescent
      }
      const puff = (ox, oy, sz, a, dark) => {
        state.ctx.beginPath();
        state.ctx.arc(ox - sz * .5, oy, sz * .3, Math.PI * .5, Math.PI * 1.5); state.ctx.arc(ox - sz * .16, oy - sz * .24, sz * .36, Math.PI, Math.PI * 1.85);
        state.ctx.arc(ox + sz * .24, oy - sz * .12, sz * .3, Math.PI * 1.3, Math.PI * 1.95); state.ctx.arc(ox + sz * .5, oy + sz * .02, sz * .28, Math.PI * 1.5, Math.PI * .5);
        state.ctx.closePath(); state.ctx.fillStyle = dark ? "rgba(5,17,13,.92)" : "rgba(16,42,33,.88)"; state.ctx.fill();
        state.ctx.strokeStyle = pale(a); state.ctx.lineWidth = 1.2; state.ctx.stroke(); state.ctx.lineWidth = 1;
      };
      const lit = kind === "storm" && state.boltPts && nowS < state.boltPts.until;
      if (kind === "storm" && nowS > state.boltNext) {                              // a strike: a forked path from the cloud to the ground
        state.boltNext = nowS + 2.2 + Math.random() * 3.5;
        const pts = [[bx + bw * (.25 + Math.random() * .5), y0 + 20]];
        while (pts[pts.length - 1][1] < ground - 4) {const l = pts[pts.length - 1]; pts.push([l[0] + (Math.random() - .5) * 16, Math.min(ground - 2, l[1] + 6 + Math.random() * 9)]);}
        const from = pts[Math.min(pts.length - 1, 2)];
        state.boltPts = {until: nowS + .26, pts, fork: [from, [from[0] + 12, from[1] + 9], [from[0] + 15, from[1] + 20]]};
      }
      if (lit) {state.ctx.fillStyle = mint(.3 * (state.boltPts.until - nowS) / .26); state.ctx.fillRect(bx, y0, bw, hS);}
      state.ctx.beginPath(); state.ctx.moveTo(bx - 2, y0 + hS + 2);                        // the land along the foot of the window
      for (let i = 0; i <= 28; i++) {const k = i / 28; state.ctx.lineTo(bx + k * bw, ground - 3 - Math.sin(k * 5.1 + 1) * 3 - Math.sin(k * 11.3) * 1.6);}
      state.ctx.lineTo(bx + bw + 2, y0 + hS + 2); state.ctx.closePath(); state.ctx.fillStyle = "rgba(3,13,10,.95)"; state.ctx.fill();
      state.ctx.strokeStyle = kind === "snow" ? pale(.95) : mint(.45); state.ctx.lineWidth = kind === "snow" ? 2 : 1; state.ctx.stroke(); state.ctx.lineWidth = 1;
      const drift = .012 + wind / 700, count = kind === "clear" ? (partly ? 1 : 0) : kind === "cloud" ? (partly ? 2 : 5) : kind === "fog" ? 0 : 4;
      for (let k = 0; k < count; k++) {
        const cu = ((k * .31 + .07 + t * drift * (.7 + (k % 3) * .25)) % 1.5) - .25, big = heavy ? 28 + (k % 2) * 10 : 19 + (k % 2) * 7;
        puff(bx + cu * bw, y0 + (heavy ? 13 + (k % 2) * 6 : 15 + k * 10), big, lit ? 1 : heavy ? .6 : .85, heavy);
      }
      const top = y0 + 18, fall = ground - top;
      if (wet) {
        const farN = Math.min(40, Math.round((drizzle ? 30 : 20) * power)), nearN = drizzle ? 0 : Math.min(26, Math.round(16 * power));
        state.ctx.strokeStyle = pale(.4); state.ctx.lineWidth = 1; state.ctx.beginPath();        // far rain: short and faint
        for (let i = 0; i < farN; i++) {
          const p = wx[i], f2 = (p.v + t * (drizzle ? .45 : .85) * (.7 + p.s * .5)) % 1, yy = top + f2 * fall, xx = bx + ((p.u + 1 - f2 * slant * .012) % 1) * (bw + 12) - 6;
          state.ctx.moveTo(xx, yy); state.ctx.lineTo(xx - slant * (drizzle ? .3 : .55), yy + (drizzle ? 3 : 5));
        }
        state.ctx.stroke();
        state.ctx.strokeStyle = pale(.9); state.ctx.lineWidth = 1.3; state.ctx.beginPath();      // near rain: long, bright, and it splashes
        for (let i = 0; i < nearN; i++) {
          const p = wx[40 + i], f2 = (p.v + t * 1.45 * (.8 + p.s * .5)) % 1, yy = top + f2 * fall, xx = bx + ((p.u + 1 - f2 * slant * .02) % 1) * (bw + 12) - 6;
          state.ctx.moveTo(xx, yy); state.ctx.lineTo(xx - slant, yy + 9);
          if (f2 > .9) {const gx = xx - slant; state.ctx.moveTo(gx - 2, ground - 4); state.ctx.lineTo(gx - 5, ground - 8); state.ctx.moveTo(gx + 2, ground - 4); state.ctx.lineTo(gx + 5, ground - 8);}
        }
        state.ctx.stroke(); state.ctx.lineWidth = 1;
        if (hail) {                                                          // hail: stones that fall fast and bounce
          state.ctx.fillStyle = "#effcf5";
          for (let i = 0; i < 12; i++) {
            const p = wx[26 + i], f2 = (p.v + t * 1.8 * (.8 + p.s * .4)) % 1, hop = f2 > .8 ? Math.sin((f2 - .8) / .2 * Math.PI) * 8 : 0;
            state.ctx.beginPath(); state.ctx.arc(bx + p.u * bw + (f2 > .8 ? (f2 - .8) * 34 : 0), f2 > .8 ? ground - 5 - hop : top + f2 / .8 * (fall - 5), 1.8, 0, TAU); state.ctx.fill();
          }
        }
      } else if (kind === "snow") {
        state.ctx.fillStyle = pale(.55);
        for (let i = 0; i < Math.min(40, Math.round(26 * power)); i++) {const p = wx[i], f2 = (p.v + t * (.1 + p.s * .07)) % 1; state.ctx.fillRect(bx + ((p.u + 1 - f2 * slant * .01) % 1) * bw + Math.sin(t * .8 + p.s * 30) * 4, top - 6 + f2 * (fall + 4), 1.5, 1.5);}
        state.ctx.strokeStyle = pale(.95); state.ctx.lineWidth = 1.1; state.ctx.beginPath();     // near flakes: little crosses that turn as they fall
        for (let i = 0; i < Math.min(24, Math.round(13 * power)); i++) {
          const p = wx[40 + i], f2 = (p.v + t * (.16 + p.s * .1)) % 1, xx = bx + ((p.u + 1 - f2 * slant * .014) % 1) * bw + Math.sin(t + p.s * 30) * 6, yy = top - 6 + f2 * (fall + 4), a2 = t * (.6 + p.s) + p.s * 9;
          for (let arm = 0; arm < 3; arm++) {const aa = a2 + arm * Math.PI / 3; state.ctx.moveTo(xx - Math.cos(aa) * 2.6, yy - Math.sin(aa) * 2.6); state.ctx.lineTo(xx + Math.cos(aa) * 2.6, yy + Math.sin(aa) * 2.6);}
        }
        state.ctx.stroke(); state.ctx.lineWidth = 1;
      } else if (kind === "fog") {
        for (let k = 0; k < 6; k++) {                                         // fog: soft banks sliding past at different speeds, hiding the land
          const off = ((t * (.022 + k * .007) + k * .37) % 1.7) - .5, yy = y0 + 12 + k * (hS - 18) / 5, len = bw * (.6 + (k % 2) * .3), bank = state.ctx.createLinearGradient(bx + off * bw, 0, bx + off * bw + len, 0);
          bank.addColorStop(0, mint(0)); bank.addColorStop(.5, mint(.34 - k * .025)); bank.addColorStop(1, mint(0));
          state.ctx.fillStyle = bank; state.ctx.fillRect(bx + off * bw, yy - 4, len, 8);
        }
      }
      if (lit) {
        state.ctx.strokeStyle = "#ffffff"; state.ctx.lineWidth = 1.7; state.ctx.lineJoin = "round"; state.ctx.beginPath();
        state.boltPts.pts.forEach((pt, i) => i ? state.ctx.lineTo(pt[0], pt[1]) : state.ctx.moveTo(pt[0], pt[1]));
        state.boltPts.fork.forEach((pt, i) => i ? state.ctx.lineTo(pt[0], pt[1]) : state.ctx.moveTo(pt[0], pt[1]));
        state.ctx.stroke(); state.ctx.lineWidth = 1; state.ctx.lineJoin = "miter";
      }
      if (wind >= 16 && kind !== "fog") {                                     // a strong wind shows as gusts crossing the window
        state.ctx.lineWidth = 1.1;
        for (let k = 0; k < 3; k++) {
          const off = (t * (.16 + wind / 120) + k * .37) % 1.3, gx = bx + bw * (1.1 - off * 1.2), gy = y0 + hS * (.3 + k * .2);
          state.ctx.strokeStyle = mint(.5 * Math.sin(Math.min(1, off / 1.3) * Math.PI)); state.ctx.beginPath(); state.ctx.moveTo(gx, gy); state.ctx.quadraticCurveTo(gx - 16, gy - 4, gx - 30, gy + 2); state.ctx.stroke();
        }
        state.ctx.lineWidth = 1;
      }
      state.ctx.restore();
      state.ctx.strokeStyle = mint(.32); state.ctx.strokeRect(bx + .5, y0 + .5, bw - 1, hS - 1);
    };

    /* WEATHER: the temperature, a window on the sky that behaves like the sky outside, and where today's temperature sits between its low and its high */
    panel(0, 0, "WEATHER", (bx, by, bw, bh) => {
      if (!sky) {text("FINDING YOUR PLACE", bx, by + 8, 10, "#dff7ec"); return null;}
      if (sky.off) {text("WEATHER IS OFF", bx, by + 8, 10, "#dff7ec"); text(sky.settings ? "OFF IN SETTINGS" : "PORTSMITH_WEATHER=OFF", bx, by + 26, 9, DIM, "left", 500); return null;}
      if (sky.set === false) {text("PLACE NOT FOUND", bx, by + 8, 10, "#dff7ec"); text("CHECK THE CONNECTION", bx, by + 26, 9, DIM, "left", 500); return null;}
      if (sky.error) {text(fit(String(sky.name).toUpperCase(), bw, 10), bx, by + 8, 10, KEY); text("NO SIGNAL", bx, by + 30, 12, "#dff7ec"); return null;}
      const demo = state.wxDemo >= 0 ? DEMOS[state.wxDemo] : null, hr = now2.getHours() + now2.getMinutes() / 60, dayNow = hr >= 6 && hr < 18;
      const kind = demo ? demo[0] : sky.kind, label = demo ? demo[1] : sky.label, wind = +sky.wind || 0, day = demo ? demo[2] : dayNow;
      /* The number and the words share the panel's width, so each is sized from what the other
         needs (the words used to get a fixed 58%, and a long name such as "Thunderstorm, hail"
         or a three-figure temperature ran into the number):
         - the number keeps its full size whenever the words fit beside it, and gives way (down
           to 20) only as far as the longest single word needs;
         - a name too long for one line breaks into two at the space nearest its middle;
         - "…" is the last resort. */
      const temp = Math.round(sky.temp) + "°";
      const wide = (s, size, weight = 600) => {state.ctx.font = `${weight} ${pt(size)}px ${MONO}`; return state.ctx.measureText(s).width;};
      const name = String(label).toUpperCase(), under = demo ? "DEMO " + (state.wxDemo + 1) + "/" + DEMOS.length : String(sky.name).toUpperCase();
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
      state.ctx.fillStyle = mint(.2); state.ctx.fillRect(x0, yr - 1.5, x1 - x0, 3);
      state.ctx.fillStyle = pale(.6); state.ctx.fillRect(x0, yr - 1.5, (x1 - x0) * at, 3);
      state.ctx.fillStyle = "#effcf5"; state.ctx.fillRect(Math.round(x0 + (x1 - x0) * at) - 1.5, yr - 5.5, 3, 11);
      const y0 = Math.round(by + big + 9), hS = Math.round(yr - 13 - y0);
      if (hS >= 26) skyScene(bx, y0, bw, hS, kind, label, demo ? demo[3] : wind, day, demo ? (day ? .3 : .7) : dayNow ? (hr - 6) / 12 : ((hr + 6) % 24) / 12);
      return ["WIND", Math.round(wind) + " " + String(sky.wind_unit).toUpperCase(), "FEELS LIKE", Math.round(sky.feels) + "°"];
    });

    /* RUN: the steps as a dial, the one in hand beating */
    panel(0, 1, "RUN", (bx, by, bw, bh) => {
      if (!page.steps) {text("NO RUN OPEN", bx, by + 8, 10.5, DIM); return null;}
      const n = page.steps, r = clamp(Math.min(bw / 2 - 26, (bh - 22) / 2 - 5), 18, 58), ox = bx + bw / 2, oy = by + r + 6, gap = .1;
      state.ctx.strokeStyle = mint(.3); state.ctx.lineWidth = 1; state.ctx.beginPath();                      // an outer ring of marks that turns slowly
      for (let i = 0; i < 48; i++) {const a2 = i / 48 * TAU + t * .05, long = i % 4 ? 2 : 4; state.ctx.moveTo(ox + Math.cos(a2) * (r + 6), oy + Math.sin(a2) * (r + 6)); state.ctx.lineTo(ox + Math.cos(a2) * (r + 6 + long), oy + Math.sin(a2) * (r + 6 + long));}
      state.ctx.stroke();
      for (let i = 0; i < n; i++) {
        const a0 = -Math.PI / 2 + i / n * TAU + gap / 2, a1 = -Math.PI / 2 + (i + 1) / n * TAU - gap / 2, done = i < page.step - 1, cur = i === page.step - 1;
        arc(ox, oy, r, a0, a1, done ? pale(.9) : cur ? pale(.45 + .55 * Math.abs(Math.sin(t * 2))) : mint(.2), cur ? 6 : 4.5);
      }
      arc(ox, oy, r - 10, 0, TAU, mint(.14));
      arc(ox, oy, r - 10, t * .8, t * .8 + .9, mint(.7), 1.5); arc(ox, oy, r - 10, t * .8 + Math.PI, t * .8 + Math.PI + .4, mint(.4), 1.5);
      text(pad2(page.step), ox, oy - r * .08, r * .6, LIT, "center"); if (r > 26) text("OF " + pad2(n), ox, oy + r * .44, 8.5, KEY, "center", 500);
      for (const sgn of [-1, 1]) {                                           // wings either side, so the dial sits in the full width
        const xe = sgn < 0 ? bx : bx + bw;
        state.ctx.strokeStyle = mint(.28); state.ctx.beginPath(); state.ctx.moveTo(ox + sgn * (r + 15), oy + .5); state.ctx.lineTo(xe, oy + .5); state.ctx.stroke();
        state.ctx.fillStyle = pale(.8); state.ctx.fillRect(xe - (sgn < 0 ? 0 : 3), oy - 1, 3, 3);
      }
      if (page.status) text(fit(page.status.toUpperCase(), bw, 9.5, 500), ox, by + bh - 4, 9.5, KEY, "center", 500);      // the state gets the full width under the dial, so it is never cut short
      return ["STEP", page.step + " OF " + n, "STAGE", String(page.stage || "—").toUpperCase()];
    });

    /* VOICE: what is being said, as it is said, on a scope */
    panel(0, 2, "VOICE", (bx, by, bw, bh) => {
      const mid = Math.round(by + bh / 2) + .5, amp = bh / 2 - 5, n = Math.floor(bw / 5), live2 = lvl > .03 || speaking;
      state.ctx.strokeStyle = mint(.09); state.ctx.lineWidth = 1; state.ctx.beginPath();                      // the scope's grid
      for (let i = 0; i <= 8; i++) {const xx = Math.round(bx + i / 8 * bw) + .5; state.ctx.moveTo(xx, by); state.ctx.lineTo(xx, by + bh);}
      for (const k of [-1, -.5, .5, 1]) {state.ctx.moveTo(bx, Math.round(mid + k * amp) + .5); state.ctx.lineTo(bx + bw, Math.round(mid + k * amp) + .5);}
      state.ctx.stroke();
      state.ctx.strokeStyle = mint(.3); state.ctx.beginPath(); state.ctx.moveTo(bx, mid); state.ctx.lineTo(bx + bw, mid); state.ctx.stroke();
      const head = bx + ((t * .22) % 1) * bw, trace = state.ctx.createLinearGradient(head - 46, 0, head, 0);   // the scope's sweep
      trace.addColorStop(0, mint(0)); trace.addColorStop(1, mint(.09));
      state.ctx.fillStyle = trace; state.ctx.fillRect(Math.max(bx, head - 46), by, Math.min(46, head - bx), bh);
      if (!live2) {                                                          // silent: three slow ribbons, so it is never dead
        for (let k = 2; k >= 0; k--) {
          state.ctx.strokeStyle = k ? mint(.6 - k * .18) : pale(.9); state.ctx.lineWidth = 1.5 - k * .25; state.ctx.beginPath();
          for (let i = 0; i <= 48; i++) {const u = i / 48, yy = mid + Math.sin(u * (7 + k * 2) + t * (1.1 + k * .5) + k) * amp * (.62 - k * .14) * Math.sin(u * Math.PI); i ? state.ctx.lineTo(bx + u * bw, yy) : state.ctx.moveTo(bx + u * bw, yy);}
          state.ctx.stroke();
        }
      } else for (let i = 0; i < n; i++) {                                    // speaking: the newest sound in the middle, running out to both sides
        const age = Math.round(Math.abs(i - (n - 1) / 2)), v = hist[hist.length - 1 - age] || 0, bar = 1.5 + v * amp * (.75 + .25 * Math.sin(i * 2.1 + t * 9));
        state.ctx.fillStyle = v > .02 ? pale(.5 + v * .5) : mint(.3); state.ctx.fillRect(bx + i * (bw / n), mid - bar, Math.max(1.6, bw / n - 1.8), bar * 2);
      }
      state.ctx.lineWidth = 1;
      return ["STATE", thinking ? "THINKING" : speaking ? "SPEAKING" : "READY", "VOICE", voiceOn ? "ON · " + HERE : "OFF", voiceOn ? KEY : DIM];
    });

    /* CLOCK: a dial with a sweeping second hand, and the figures under it */
    panel(1, 0, "CLOCK", (bx, by, bw, bh) => {
      const hrs = now2.getHours(), mins = now2.getMinutes(), secs = now2.getSeconds() + now2.getMilliseconds() / 1000;
      const r = clamp(Math.min(bw / 2 - 10, (bh - 22) / 2 - 6), 16, 60), ox = bx + bw / 2, oy = by + r + 7, up0 = -Math.PI / 2;
      state.ctx.lineWidth = 1; state.ctx.strokeStyle = mint(.36); state.ctx.beginPath();
      for (let i = 0; i < 60; i++) {if (i % 5 === 0) continue; const a2 = i / 60 * TAU; state.ctx.moveTo(ox + Math.cos(a2) * (r - 3), oy + Math.sin(a2) * (r - 3)); state.ctx.lineTo(ox + Math.cos(a2) * r, oy + Math.sin(a2) * r);}
      state.ctx.stroke();
      state.ctx.strokeStyle = pale(.9); state.ctx.lineWidth = 1.6; state.ctx.beginPath();
      for (let i = 0; i < 12; i++) {const a2 = i / 12 * TAU, long = i % 3 === 0 ? 8 : 5; state.ctx.moveTo(ox + Math.cos(a2) * (r - long), oy + Math.sin(a2) * (r - long)); state.ctx.lineTo(ox + Math.cos(a2) * r, oy + Math.sin(a2) * r);}
      state.ctx.stroke();
      arc(ox, oy, r + 6, up0, up0 + TAU, mint(.16)); arc(ox, oy, r + 6, up0, up0 + secs / 60 * TAU, pale(.9), 1.8);   // the minute filling up
      const hand = (frac, len, wdt, style) => {const a2 = up0 + frac * TAU; state.ctx.strokeStyle = style; state.ctx.lineWidth = wdt; state.ctx.beginPath(); state.ctx.moveTo(ox - Math.cos(a2) * len * .14, oy - Math.sin(a2) * len * .14); state.ctx.lineTo(ox + Math.cos(a2) * len, oy + Math.sin(a2) * len); state.ctx.stroke();};
      state.ctx.lineCap = "round";
      hand(((hrs % 12) + mins / 60) / 12, r * .5, 2.6, "#effcf5"); hand((mins + secs / 60) / 60, r * .76, 1.7, "#effcf5"); hand(secs / 60, r * .86, 1, "#91dfc0");
      state.ctx.lineCap = "butt"; state.ctx.lineWidth = 1;
      const sa = up0 + secs / 60 * TAU;
      state.ctx.fillStyle = "#effcf5"; state.ctx.beginPath(); state.ctx.arc(ox + Math.cos(sa) * (r + 6), oy + Math.sin(sa) * (r + 6), 2.4, 0, TAU); state.ctx.fill();
      state.ctx.beginPath(); state.ctx.arc(ox, oy, 2.6, 0, TAU); state.ctx.fill();
      for (const sgn of [-1, 1]) {
        const xe = sgn < 0 ? bx : bx + bw;
        state.ctx.strokeStyle = mint(.28); state.ctx.beginPath(); state.ctx.moveTo(ox + sgn * (r + 14), oy + .5); state.ctx.lineTo(xe, oy + .5); state.ctx.stroke();
        state.ctx.fillStyle = pale(.8); state.ctx.fillRect(xe - (sgn < 0 ? 0 : 3), oy - 1, 3, 3);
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
        state.ctx.strokeStyle = mint(.2); state.ctx.lineWidth = 1; state.ctx.beginPath();
        for (let l = 0; l < L - 1; l++) for (let i = 0; i < LAYERS[l]; i++) for (let j = 0; j < LAYERS[l + 1]; j++) {const p0 = at(l, i), p1 = at(l + 1, j); state.ctx.moveTo(p0[0], p0[1]); state.ctx.lineTo(p1[0], p1[1]);}
        state.ctx.stroke();
        if (t > state.pulseDue && pulses.length < 16) {state.pulseDue = t + (thinking ? .07 : speaking ? .2 : .55) * (.6 + Math.random()); pulses.push({l: 0, i: (Math.random() * LAYERS[0]) | 0, j: (Math.random() * LAYERS[1]) | 0, q: 0});}
        for (let k = pulses.length - 1; k >= 0; k--) {
          const pu = pulses[k]; pu.q += dt * (thinking ? 3.2 : 1.7);
          if (pu.q >= 1) {
            netGlow[pu.l + 1][pu.j] = 1;
            if (pu.l + 2 < L) {pu.l++; pu.i = pu.j; pu.j = (Math.random() * LAYERS[pu.l + 1]) | 0; pu.q = 0;} else {pulses.splice(k, 1); continue;}
          }
          const p0 = at(pu.l, pu.i), p1 = at(pu.l + 1, pu.j), e = pu.q, e0 = Math.max(0, e - .3);
          state.ctx.strokeStyle = pale(.95); state.ctx.lineWidth = 1.6; state.ctx.beginPath(); state.ctx.moveTo(p0[0] + (p1[0] - p0[0]) * e0, p0[1] + (p1[1] - p0[1]) * e0); state.ctx.lineTo(p0[0] + (p1[0] - p0[0]) * e, p0[1] + (p1[1] - p0[1]) * e); state.ctx.stroke();
        }
        state.ctx.lineWidth = 1;
        for (let l = 0; l < L; l++) for (let i = 0; i < LAYERS[l]; i++) {
          const p0 = at(l, i), gl = netGlow[l][i]; netGlow[l][i] = gl * .93;
          if (gl > .05) {state.ctx.fillStyle = jade(.45 * gl); state.ctx.beginPath(); state.ctx.arc(p0[0], p0[1], 8, 0, TAU); state.ctx.fill();}
          state.ctx.fillStyle = "rgba(4,14,11,.9)"; state.ctx.beginPath(); state.ctx.arc(p0[0], p0[1], 3.4, 0, TAU); state.ctx.fill();
          state.ctx.strokeStyle = pale(.55 + .45 * gl); state.ctx.lineWidth = 1.2; state.ctx.stroke(); state.ctx.lineWidth = 1;
          if (gl > .25) {state.ctx.fillStyle = pale(gl); state.ctx.beginPath(); state.ctx.arc(p0[0], p0[1], 1.8, 0, TAU); state.ctx.fill();}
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
      state.ctx.strokeStyle = mint(.45); state.ctx.lineWidth = 1; state.ctx.beginPath();
      for (let i = 0; i <= 6; i++) {const a2 = a0 + span * i / 6; state.ctx.moveTo(ox + Math.cos(a2) * (r - 6), oy + Math.sin(a2) * (r - 6)); state.ctx.lineTo(ox + Math.cos(a2) * (r - 10), oy + Math.sin(a2) * (r - 10));}
      state.ctx.stroke();
      text(level === null ? "—" : String(level), ox, oy - 1, r * .62, LIT, "center"); text("%", ox, oy + r * .58, 8.5, KEY, "center", 500);
      const x2 = ox + r + 14, w2 = bx + bw - x2, rows = [["", power ? (power.charging ? "CHARGING" : "ON BATTERY") : "—"], ["CORES", String(navigator.hardwareConcurrency || "—")], ["MEM", (page.memory || "—").replace(/\s*installed/i, "").toUpperCase()]];
      rows.forEach(([label, value], k) => {
        const yy = oy - 15 + k * 15;
        text(label, x2, yy, 8.5, DIM, "left", 500); text(fit(value, label ? w2 - 30 : w2, 9.5), bx + bw, yy, 9.5, k === 0 && power && power.charging ? KEY : LIT, "right");
      });
      const ys = oy + r + 12, hs = by + bh - 3 - ys, rate = fpsHist[fpsHist.length - 1];
      if (hs >= 14) {                                                        // the picture's own frame rate, traced as it runs
        const peak = Math.max(60, ...fpsHist) * 1.15;
        state.ctx.strokeStyle = mint(.1); state.ctx.beginPath();
        for (let i = 0; i <= 6; i++) {const xx = Math.round(bx + i / 6 * bw) + .5; state.ctx.moveTo(xx, ys); state.ctx.lineTo(xx, ys + hs);}
        state.ctx.stroke();
        state.ctx.strokeStyle = mint(.3); state.ctx.strokeRect(bx + .5, Math.round(ys) + .5, bw - 1, Math.round(hs) - 1);
        state.ctx.beginPath(); state.ctx.moveTo(bx, ys + hs);
        for (let i = 0; i < fpsHist.length; i++) state.ctx.lineTo(bx + i / (fpsHist.length - 1) * bw, ys + hs - fpsHist[i] / peak * (hs - 3));
        state.ctx.lineTo(bx + bw, ys + hs); state.ctx.closePath(); state.ctx.fillStyle = jade(.16); state.ctx.fill();
        state.ctx.strokeStyle = pale(.9); state.ctx.lineWidth = 1.3; state.ctx.beginPath();
        for (let i = 0; i < fpsHist.length; i++) {const xx = bx + i / (fpsHist.length - 1) * bw, yy = ys + hs - fpsHist[i] / peak * (hs - 3); i ? state.ctx.lineTo(xx, yy) : state.ctx.moveTo(xx, yy);}
        state.ctx.stroke(); state.ctx.lineWidth = 1;
        state.ctx.fillStyle = "#effcf5"; state.ctx.fillRect(bx + bw - 3, ys + hs - rate / peak * (hs - 3) - 2, 4, 4);
      }
      const link = navigator.connection, on = navigator.onLine;
      return ["PICTURE", rate ? Math.round(rate) + " FPS" : "—", "NETWORK", on ? (link && link.downlink ? link.downlink + " MB/S" : "ONLINE") : "OFFLINE", on ? KEY : "#dff7ec"];
    });
  }
}
