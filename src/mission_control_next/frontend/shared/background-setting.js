/* Whether the background behind every page moves: the star field, the circuit board floor, the
   turning processor and the slow decoration around the panels. Without a graphics card, drawing
   them took about one and a half processor cores on our test Mac, with the chat closed. Turned off
   in Settings, each is drawn once and then holds still, as it does while the chat is open or when
   the computer asks for reduced motion. The chat's own animation is a separate choice
   (shared/chat-setting.js). The choice is kept in this browser and starts on; look/flag.js reads
   it before the first paint, and the drawing scripts read it from the page on every frame. */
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
