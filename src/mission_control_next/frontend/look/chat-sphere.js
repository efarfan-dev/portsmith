/* Draws the particle sphere, its core, and the near and far orbits in the shared explanation chat. */

export function drawFarSphere({ GAL, HAZE, ORB, R, TAU, boot, burst, clamp, comets, ctx, cx, cy, dragging, dt, ease, energy, front,
  galaxy, glowPts, h, hazeP, hist, jade, lvl, mixS, mixT, nearBuf, orb, orbD, orbS, pale, pointX, pointY,
  px, py, quality, reduce, ringP, ripples, rotM, shearC, shearS, show, soft, spin, t, tick, w }, state) {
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
    const ay2 = (reduce.matches ? 0 : dt * (.11 + mixT * .6 + mixS * .1)) + state.dragVX, ax2 = state.dragVY, c1 = Math.cos(ay2), s1 = Math.sin(ay2), c2 = Math.cos(ax2), s2 = Math.sin(ax2);
    for (let k = 0; k < 3; k++) {const a0 = rotM[k], a2 = rotM[6 + k]; rotM[k] = a0 * c1 + a2 * s1; rotM[6 + k] = -a0 * s1 + a2 * c1;}
    for (let k = 0; k < 3; k++) {const a1 = rotM[3 + k], a2 = rotM[6 + k]; rotM[3 + k] = a1 * c2 - a2 * s2; rotM[6 + k] = a1 * s2 + a2 * c2;}
    if (tick % 180 === 0) {                      // keep the turning true: tiny errors would otherwise add up and skew the sphere
      let l = Math.hypot(rotM[0], rotM[1], rotM[2]); rotM[0] /= l; rotM[1] /= l; rotM[2] /= l;
      const d = rotM[0] * rotM[3] + rotM[1] * rotM[4] + rotM[2] * rotM[5]; rotM[3] -= d * rotM[0]; rotM[4] -= d * rotM[1]; rotM[5] -= d * rotM[2];
      l = Math.hypot(rotM[3], rotM[4], rotM[5]); rotM[3] /= l; rotM[4] /= l; rotM[5] /= l;
      rotM[6] = rotM[1] * rotM[5] - rotM[2] * rotM[4]; rotM[7] = rotM[2] * rotM[3] - rotM[0] * rotM[5]; rotM[8] = rotM[0] * rotM[4] - rotM[1] * rotM[3];
    }
    const ease2 = dragging ? .55 : .95; state.dragVX *= ease2; state.dragVY *= ease2;
  }
  const farA = new Path2D(), farB = new Path2D(), nearA = new Path2D(), nearB = new Path2D(), nearC = new Path2D(), nearQ = new Path2D(), hotP = new Path2D();
  let glowN = 0;
  {
    /* new ripples: every few seconds at rest, more often while thinking, and one for each new message and each burst of typing */
    if (!reduce.matches && t > state.rippleDue) {
      state.rippleDue = t + (mixT > .3 ? 1.1 : 3.2 + Math.random() * 2.6);
      const a2 = Math.random() * TAU, yy = Math.random() * 1.6 - .8, rr2 = Math.sqrt(1 - yy * yy);
      ripples.push([Math.cos(a2) * rr2, yy, Math.sin(a2) * rr2, t, .1 + mixT * .05]);
    }
    if (burst !== state.lastBurst) {state.lastBurst = burst; if (t - burst < .5) ripples.push([-rotM[6], -rotM[7], -rotM[8], t, .19]);}      // a new message: a strong ripple from the point facing you
    if (energy > .5 && (!ripples.length || t - ripples[ripples.length - 1][3] > .35)) ripples.push([rotM[3], rotM[4], rotM[5], t, .08]);   // typing: ripples rising from the foot of the sphere
    while (ripples.length && (t - ripples[0][3] > 3.4 || ripples.length > 5)) ripples.shift();
    for (let b = 0; b < 64; b++) {const lat = b / 31.5 - 1, a2 = reduce.matches ? 0 : .24 * Math.sin(lat * 2.6 + t * .14) + .11 * Math.sin(lat * 7 - t * .23); shearC[b] = Math.cos(a2); shearS[b] = Math.sin(a2);}
    const every2 = quality === 2 ? 1 : quality === 1 ? 2 : 3, magX = (pointX - cx) / R, magY = (pointY - cy) / R, magOn = magX * magX + magY * magY < 2.4;
    const m0 = rotM[0], m1 = rotM[1], m2 = rotM[2], m3 = rotM[3], m4 = rotM[4], m5 = rotM[5], m6 = rotM[6], m7 = rotM[7], m8 = rotM[8], hl = hist.length - 1;
    const scanY = 1.25 - ((t * .16) % 1) * 2.5, sparkle = tick >> 3, nRip = ripples.length;
    let tapBest = 900;
    state.tapOn = false;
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
      if (q[2] < 0) {const ddx = q[0] - pointX, ddy = q[1] - pointY, d2 = ddx * ddx + ddy * ddy; if (d2 < tapBest) {tapBest = d2; state.tapX = bx; state.tapY = by; state.tapZ = bz; state.tapOn = true;}}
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
  return { cometsOn, glowN, hazeNear, hotP, live0, nearA, nearB, nearC, nearCount, nearQ, proj, view };
}

export function drawNearSphere({ B, Q, R, TAU, boot, burst, cometsOn, coverMix, ctx, cx, cy, dt, ease, frameRect, fresh, front, glowN,
  glowPts, gyro, halo, hazeNear, hotP, jade, lvl, mint, mixS, mixT, nearA, nearB, nearBuf, nearC,
  nearCount, nearQ, orbS, orbit, pale, quality, ring, shards, show, soft, speaking, t, thinking, view,
  webE }, state) {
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
  if (stateNow !== state.lastState) {state.lastState = stateNow; state.stateAt = t;}
  const turnOver = (t - state.stateAt) / 1.3;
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
}
