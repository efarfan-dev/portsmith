/*
 * does the background move: the star field, the circuit floor, the turning processor and the slow
 * decoration around panels. without a graphics card that took about 1.5 CPU cores on our test Mac,
 * chat closed. turned off in Settings, each is drawn once and holds still, like while the chat is open
 * or the computer asks for reduced motion. the chat's own animation is a separate choice
 * (chat-setting.js). kept in this browser, starts on; look/flag.js reads it before first paint, and
 * the drawing scripts read it from the page every frame.
 */
const KEY = "portsmith-background-animation";

export function backgroundOn() {
  try {
    return localStorage.getItem(KEY) !== "off";
  } catch {
    return true;
  }
}

export function setBackgroundOn(on) {
  try {
    if (on) localStorage.removeItem(KEY);
    else localStorage.setItem(KEY, "off");
  } catch {}
  if (on) delete document.documentElement.dataset.backgroundAnimation;
  else document.documentElement.dataset.backgroundAnimation = "off";
  dispatchEvent(new Event("portsmith-background"));
}
