/* Draws the background and distant particles in the shared explanation chat. */

export function drawDeepSpace({ R, TAU, bokeh, boot, burst, ctx, cx, cy, deep, disc, dt, dust, ease, ex, ey, f, front, h, island,
  islands, lvl, mint, mixS, mixT, neb, pale, pointX, pointY, px, py, quality, reduce, sparks, stars, t,
  w, waveY }, state) {
  /* Deep space, drawn first: clouds of faint colour, then two sheets of distant stars turning at different speeds */
  {
    const open = ease(boot * 1.2);
    for (const [sc, turn, ox, oy, al] of quality ? [[1.55, .006, -.14, -.1, .11], [1.15, -.0045, .24, .17, .075]] : [[1.55, .006, -.14, -.1, .14]]) {
      const size = Math.max(w, h) * sc;
      ctx.save(); ctx.translate(w / 2 + ox * w - px * 24 * sc, h / 2 + oy * h - py * 15 * sc); ctx.rotate(t * turn + sc * 2); ctx.globalAlpha = al * open;
      ctx.drawImage(neb, -size / 2, -size / 2, size, size); ctx.restore();
    }
    if (!state.deepFill) state.deepFill = ctx.createPattern(deep, "repeat");
    for (const [sc, par, turn, al] of quality === 2 ? [[1, 9, .007, .8], [1.85, 20, .012, .3]] : [[1, 9, .007, .85]]) {
      state.deepFill.setTransform(new DOMMatrix().translateSelf(w / 2 - px * par, h * .46 - py * par * .7).rotateSelf((t * turn + sc) * 57.29578).scaleSelf(sc));
      ctx.globalAlpha = al * open; ctx.fillStyle = state.deepFill; ctx.fillRect(0, 0, w, h);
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

  if (!reduce.matches && t > state.shootAt && boot >= 1) {          // now and then a star crosses the sky
    state.shootAt = t + 8 + Math.random() * 10;
    const a = (.12 + Math.random() * .3) * (Math.random() < .5 ? 1 : -1), back = Math.random() < .5;
    state.shoot = {t0: t, x: (back ? .55 + Math.random() * .45 : Math.random() * .45) * w, y: Math.random() * h * .5, nx: Math.cos(a) * (back ? -1 : 1), ny: Math.abs(Math.sin(a))};
  }
  if (state.shoot) {
    const q = (t - state.shoot.t0) / .85;
    if (q >= 1) state.shoot = null;
    else {
      const far = q * 620, tailLen = 170 * Math.sin(q * Math.PI), hx2 = state.shoot.x + state.shoot.nx * far, hy2 = state.shoot.y + state.shoot.ny * far;
      const tail = ctx.createLinearGradient(hx2, hy2, hx2 - state.shoot.nx * tailLen, hy2 - state.shoot.ny * tailLen);
      tail.addColorStop(0, pale(.95 * Math.sin(q * Math.PI))); tail.addColorStop(1, pale(0));
      ctx.strokeStyle = tail; ctx.lineWidth = 1.5; ctx.beginPath(); ctx.moveTo(hx2, hy2); ctx.lineTo(hx2 - state.shoot.nx * tailLen, hy2 - state.shoot.ny * tailLen); ctx.stroke();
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
}
