/* Draws the central instruments and voice effects in the shared explanation chat. */

export function drawCore({ HEART, INNER, Q, R, Rfull, TAU, aqua, boot, clamp, ctx, cx, cy, dt, ease, edges, energy, heartP,
  innerP, jade, live0, lvl, mint, mixS, mixT, motes, pad3, pale, proj, quality, reduce, ring, show, spin,
  sweep, t, text, turnList, verts, view }, state) {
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
      ctx.fillStyle = "rgb(240,255,248)"; ctx.globalAlpha = .72 * show * ease(boot * 1.6) * (1 - .6 * state.coverMix); ctx.fill(heartPath); ctx.globalAlpha = 1;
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
    state.coverMix += (over - state.coverMix) * .06;
  }
  const glare = 1 - .62 * state.coverMix;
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
  return { orbit };
}
