/* conversation and session readouts in the chat. */

export function drawConversation({ based, boot, box, clamp, ctx, ease, frameRect, h, mint, mx, pale, reduce, t, threadBox, turnList, w }) {
  /*
   * the conversation hangs on two lines of light rising from the base: replies on the left, yours on the
   * right. each message is a node on its line. light runs up the left line and down the right one.
   */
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

  /* rulers along the frame's top and bottom, with a marker following the pointer */
  for (const y of [72, h - 54]) {
    ctx.strokeStyle = mint(.2 * boot); ctx.lineWidth = 1; ctx.beginPath(); ctx.moveTo(44, y); ctx.lineTo(44 + (w - 88) * ease(boot * 1.6), y); ctx.stroke();
    ctx.beginPath();
    for (let x = 44, i = 0; x < 44 + (w - 88) * ease(boot * 1.6); x += 13, i++) {const len = i % 10 ? (i % 5 ? 3 : 5) : 9; ctx.moveTo(x, y); ctx.lineTo(x, y + (y < h / 2 ? len : -len));}
    ctx.strokeStyle = mint(.3 * boot); ctx.stroke();
    const mk = 44 + (w - 88) * clamp(mx);
    ctx.fillStyle = pale(.9 * boot); ctx.beginPath(); ctx.moveTo(mk, y); ctx.lineTo(mk - 4, y + (y < h / 2 ? -7 : 7)); ctx.lineTo(mk + 4, y + (y < h / 2 ? -7 : 7)); ctx.closePath(); ctx.fill();
  }
}

export function finishProjection({ HERE, R, bloom, bloomC, boot, c, ctx, cx, cy, dialog, dimUntil, dpr, ease, glitchEnd, h, half, halfC,
  lvl, phase, quality, reduce, speaking, t, tag, thinking, veil, voiceOn, w }, state) {
  /* readouts in the frame's corners */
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

  /*
   * glow: a small soft copy of the whole picture laid back over it. copied once at half size; the glow and
   * the doubled image below both come from that copy. (each used to copy the full picture onto itself,
   * three full copies a frame, the heaviest thing we asked of the graphics card.)
   */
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

  /*
   * what makes it read as projected light, not a drawing: a faint doubled image each side, dark raster
   * lines, a weaker band drifting down, and an occasional brightness dip.
   */
  if (quality === 2 && !reduce.matches) {
    ctx.globalCompositeOperation = "lighter";
    ctx.globalAlpha = .13; ctx.drawImage(halfC, Math.round(2.4 * dpr), 0, c.width, c.height);
    ctx.globalAlpha = .08; ctx.drawImage(halfC, -Math.round(2.4 * dpr), 0, c.width, c.height);
    ctx.globalAlpha = 1;
  }
  /*
   * scan lines, the drifting band and brightness dips are on the sheet over the whole chat, so they cross
   * the words as well as the picture.
   */
  /*
   * (it used to dip in brightness at random and tear sideways every few seconds. both read as flashes and
   * were hard on the eyes, so neither happens anymore.)
   */
  if ((t < dimUntil) !== state.dimmed) {state.dimmed = t < dimUntil; veil.classList.toggle("dim", state.dimmed);}
  ctx.globalCompositeOperation = "source-over";

  /* now and then the projection tears for an instant, like a hologram */
  if ((t < glitchEnd) !== state.tearing) {state.tearing = t < glitchEnd; dialog.classList.toggle("up-tear", state.tearing);}
  if (t < glitchEnd) {
    for (let k = 0; k < 3; k++) {
      const sy = Math.round((cy - R * 1.4 + Math.random() * R * 2.8) * dpr), sh = Math.round((5 + Math.random() * 16) * dpr), dx = Math.round((Math.random() * 2 - 1) * 16 * dpr);
      const sx = Math.max(0, Math.round((cx - R * 2) * dpr)), sw = Math.min(c.width - sx, Math.round(R * 4 * dpr));
      if (sw > 0 && sy > 0 && sy + sh < c.height) ctx.drawImage(c, sx, sy, sw, sh, sx + dx, sy, sw, sh);
    }
  }
}
