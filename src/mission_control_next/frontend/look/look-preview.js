/* Refreshes the look when an app page is open under the preview relay. */

const splitLook = [
  "look-chat.js", "look-connections.js", "look-intake.js", "look-motion.js", "look-preview.js",
  "look-surfaces.js", "look-workbench.js", "pace.js", "chat-core.js", "chat-instruments.js",
  "chat-readouts.js", "chat-space.js", "chat-sphere.js",
];

export function watchPreviewLook({ h }) {
  /* ---------- Preview only: pages pick up a changed look by themselves ----------
     While the look is being worked on, an open page keeps the copy it loaded until someone
     reloads it, so changes seemed not to arrive. Every few seconds the page now compares the
     look's files with the ones it loaded. If they have changed it reloads itself, but only when
     that cannot interrupt anything: no pop-up open and nothing pressed or typed in the last eight
     seconds. Otherwise it shows a small "Reload" chip instead. It runs only when the page is shown through the preview relay, which marks the page;
     in the app on its own this does nothing. */
  if (document.querySelector('meta[name="portsmith-preview"]')) {
    let loaded = null, lastTouch = Date.now(), chip = null;
    for (const kind of ["pointerdown", "keydown", "wheel", "input"]) addEventListener(kind, () => {lastTouch = Date.now();}, {passive: true, capture: true});
    const stamp = async () => {
      // The relay stamps only the three entry files. Read their parts so an edit to a moved file still reloads the preview.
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
      /* Never reload into a dead page: if the app itself is not answering, a reload would swap a
         working page (with its "cannot reach" warning) for a bare error. Look again later. */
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
