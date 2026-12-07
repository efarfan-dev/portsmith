/* refreshes the look when a page is open under the preview relay. */

const splitLook = [
  "look-chat.js", "look-connections.js", "look-intake.js", "look-motion.js", "look-preview.js",
  "look-surfaces.js", "look-workbench.js", "pace.js", "chat-core.js", "chat-instruments.js",
  "chat-readouts.js", "chat-space.js", "chat-sphere.js",
];

export function watchPreviewLook({ h }) {
  /*
   * ---------- preview only: pages pick up a changed look by themselves ----------
   * an open page keeps the look it loaded until reloaded, so changes seemed not to arrive. every few seconds
   * the page compares the look's files with what it loaded; changed -> it reloads, but only when that can't
   * interrupt anything (no pop-up open, nothing pressed or typed in the last eight seconds), else it shows a
   * small "Reload" chip. only runs under the preview relay, which marks the page; in the app it does nothing.
   */
  if (document.querySelector('meta[name="portsmith-preview"]')) {
    let loaded = null, lastTouch = Date.now(), chip = null;
    for (const kind of ["pointerdown", "keydown", "wheel", "input"]) addEventListener(kind, () => {lastTouch = Date.now();}, {passive: true, capture: true});
    const stamp = async () => {
      // the relay stamps only the three entry files. read their parts so an edit to a moved file still reloads.
      const quick = await fetch("/__up/stamp", {cache: "no-store"}).catch(() => null);
      const entry = [...document.styleSheets].find(sheet => sheet.href?.endsWith("/__up/upgrades.css"));
      const cssParts = [...(entry?.cssRules || [])].filter(rule => rule instanceof CSSImportRule).map(rule => rule.href);
      const parts = [...splitLook, ...cssParts];
      const names = quick?.ok ? parts : ["upgrades.js", "upgrades.css", "chat3d.js", ...parts];
      const texts = await Promise.all(names.map(name => fetch(new URL(name, import.meta.url), {cache: "no-store"}).then(r => r.ok ? r.text() : "")));
      return JSON.stringify([quick?.ok ? await quick.text() : "", ...texts]);
    };
    const look = async () => {
      if (document.hidden) return;
      let now;
      try {now = await stamp();} catch {return;}
      if (loaded === null) {loaded = now; return;}
      if (now === loaded) return;
      const busy = document.querySelector("dialog[open]") || Date.now() - lastTouch < 8000;
      /*
       * never reload into a dead page: if the app isn't answering, a reload would swap a working page (with its
       * "cannot reach" warning) for a bare error. look again later.
       */
      let alive = false;
      try {alive = (await fetch("/manifest.json", {cache: "no-store"})).ok;} catch {}
      if (!alive) return;
      if (!busy) {location.reload(); return;}
      if (!chip) {
        chip = h("button", "up-reload-chip", "Updated look ready \u00b7 Reload"); chip.type = "button";
        chip.addEventListener("click", () => location.reload());
        document.body.append(chip);
      }
    };
    setInterval(look, 4000); look();
  }
}
