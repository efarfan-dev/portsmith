/* Moves Portsmith's decoration together, about 30 times a second, so that it does not heat the computer. */
/* Left alone, a browser moves every endless animation as often as the screen allows: 60 or 120
   times a second, and it may blur the glass again each time. The pictures also drew about 30 times
   a second, but each at its own moments. A page nobody was using kept more than one processor core
   busy. Now everything that never ends moves on one shared beat, at the same speed as before:
     - beat:  true on the frames when slow pictures should draw; every picture gets the same answer
     - follow: the chat keeps its own time, and the beat follows it
     - idle:  true when nobody has touched the page for two minutes; decoration then holds still
     - setupPace: moves the endless CSS animations on the beat
   Animations that end, such as a panel opening, are left to the browser at the screen's full rate.
   Presentation only. */
const GAP = 31;                  // a little under 1/30 of a second, so a 60 Hz screen uses every second frame and a 120 Hz screen every fourth
const IDLE = 120000;
const root = document.documentElement;

let seen = -1, due = false, last = -Infinity;
/* Every frame callback in one frame is given the same time, so the first to ask decides for all. */
export function beat(now) {
  if (now !== seen) {
    seen = now; due = now < last || now - last >= GAP;
    if (due) last = now;
  }
  return due;
}

/* The chat keeps its own time, because it judges from it how fast the computer is. It says when it
   has drawn slowly, and the beat follows, so the two still share their frames. */
export function follow(now) {seen = last = now; due = true;}

let usedAt = performance.now();
for (const kind of ["pointermove", "pointerdown", "keydown", "wheel", "input", "focus"])
  addEventListener(kind, () => {usedAt = performance.now();}, {passive: true, capture: true});
export const idle = () => performance.now() - usedAt > IDLE;

/* Only decoration stops when nobody is there. Anything that says work is going on, or that blinks
   to mark a place, keeps moving: a check that is still running must never look stuck. */
const decoration = name => /^(up-|workbench-dial-|chip-|pin-discharge)/.test(name) && !/^up-(caret|prompt|status-beat|scan-wait|flow|packet)$/.test(name);

/* The longest part of one round in which nothing changes, as [from, to] between 0 and 1. Each of
   the hundreds of dots in a title moves for 6% of its round, so for the rest it is left alone. */
function stillPart(effect) {
  if (effect.getComputedTiming().direction !== "normal") return null;
  const frames = effect.getKeyframes().map(({offset, computedOffset, easing, composite, ...look}) => [computedOffset, JSON.stringify(Object.entries(look).sort())]);
  let best = null;
  for (let from = 0, i = 1; i < frames.length; i++) {
    if (frames[i][1] !== frames[from][1]) from = i;
    else if (!best || frames[i][0] - frames[from][0] > best[1] - best[0]) best = [frames[from][0], frames[i][0]];
  }
  return best;
}

export function setupPace() {
  /* Each animation moved here: the time it has reached, the time last written to it, the still part
     of its round, and whether the styles hold it. */
  const paced = new Map();
  let dirty = true, steps = 0, before = 0;
  addEventListener("animationstart", () => {dirty = true;}, true);
  const collect = () => {
    dirty = false;
    const parts = new Map();                     // the same animation is often on hundreds of things, so its still part is worked out once
    for (const a of document.getAnimations()) {
      if (paced.has(a) || !a.animationName || a.playState !== "running") continue;
      const timing = a.effect?.getComputedTiming(), at = a.currentTime;
      if (timing?.iterations !== Infinity || at === null) continue;
      const kind = a.animationName + " " + timing.direction;
      if (!parts.has(kind)) parts.set(kind, stillPart(a.effect));
      a.pause(); a.currentTime = at;
      paced.set(a, {at, wrote: a.currentTime, delay: timing.delay, round: timing.duration, part: parts.get(kind), was: false, held: false, rest: decoration(a.animationName)});
    }
  };
  const inStillPart = ({at, delay, round, part}) => {
    if (!part || at < delay) return false;
    const reached = (at - delay) % round / round;
    return reached >= part[0] && reached <= part[1];
  };
  const step = now => {
    const took = Math.min(now - before, 100); before = now;      // after a hidden tab it goes on from where it was
    /* Held still behind an open chat, and while the background is turned off in Settings (shared/background-setting.js). */
    const look = steps++ % 15 === 0, unused = idle();
    const chat = root.classList.contains("up-chat-open") || root.dataset.backgroundAnimation === "off";
    if (dirty || look) collect();               // twice a second as well, for one that a script starts again: that sends no event
    for (const [a, state] of paced) {
      /* Gone, or started, stopped or moved by something else: it is no longer ours to move. */
      if (a.playState !== "paused" || Math.abs(a.currentTime - state.wrote) > .01) {paced.delete(a); continue;}
      const node = a.effect.target;
      /* An animation paused by a script no longer follows the style that pauses it, so that style is read here. */
      if (look) state.held = getComputedStyle(node, a.effect.pseudoElement).animationPlayState.includes("paused");
      if (state.held || (unused && state.rest) || (chat && !node.closest("dialog"))) continue;
      state.at += took;
      const still = inStillPart(state);
      if (!still || !state.was) {               // the first time in the still part is written, so it stops in the right place
        a.currentTime = state.at; state.wrote = a.currentTime;      // read back, because Firefox rounds the times it gives
      }
      state.was = still;
    }
  };
  const tick = now => {
    requestAnimationFrame(tick);
    if (!document.hidden && beat(now)) step(now);
  };
  requestAnimationFrame(tick);
}
