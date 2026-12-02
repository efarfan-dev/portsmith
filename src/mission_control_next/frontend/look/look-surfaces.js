/* Mounts lights, titles, processor surfaces, and board art across app pages. */
import { animationOn, chatOn } from "/shared/chat-setting.js";

export function setupSurfaces({ floorStatic, h, matrixStatic, scan, space }) {
  /* ---------- 9 · Light follows the pointer across the glass ---------- */
  let pointer = null;
  addEventListener("pointermove", e => {
    if (pointer) {pointer = e; return;}
    pointer = e;
    requestAnimationFrame(() => {
      // The lights behind the glass lean gently toward the pointer.
      document.documentElement.style.setProperty("--up-mx", (pointer.clientX / innerWidth * 2 - 1).toFixed(3));
      document.documentElement.style.setProperty("--up-my", (pointer.clientY / innerHeight * 2 - 1).toFixed(3));
      for (const host of document.querySelectorAll(".up-host")) {
        const r = host.getBoundingClientRect(), edge = host.querySelector(":scope > .up-edge");
        if (!edge) continue;
        const inside = pointer.clientX >= r.left && pointer.clientX <= r.right && pointer.clientY >= r.top && pointer.clientY <= r.bottom;
        edge.style.setProperty("--up-lit", inside ? 1 : 0);
        if (inside) {edge.style.setProperty("--up-px", (pointer.clientX - r.left) + "px"); edge.style.setProperty("--up-py", (pointer.clientY - r.top) + "px");}
      }
      pointer = null;
    });
  }, {passive: true});

  /* ---------- 9 · Titles scan in. Presentation only: the text itself is never changed. ---------- */
  const seen = new WeakSet();
  function titles() {
    for (const node of document.querySelectorAll("#main-content h1, #main-content h2, dialog[open] h2")) {
      if (seen.has(node)) continue;
      seen.add(node);
      node.classList.add("up-title-in");
      node.addEventListener("animationend", () => node.classList.remove("up-title-in"), {once: true});
    }
  }

  let cpuLoading = false;
  function cpu() {
    // The 3D processor is the one object on New check and in the Workbench's step board.
    const figures = [...document.querySelectorAll("#intake-processor figure.processor, .board-die figure.processor")]
      .filter(f => !f.querySelector(".up-cpu"));
    if (!figures.length || cpuLoading) return;
    cpuLoading = true;
    import("/__up/cpu3d.js").then(m => {figures.forEach(f => m.mountCpu(f)); cpuLoading = false;});
  }

  /* ---------- New check's lower panels: each gets its own visual ---------- */
  const STEP = {setup: 1, active: 2, baseline: 2, baseline_running: 2, analyzing: 3, provider_selection: 3, proposing: 4, changes: 5,
    tests: 6, inspecting_candidate: 6, testing: 6, packaging: 7, complete: 7};
  function lowerPanels() {
    const route = document.querySelector("body[data-page=setup] .route-controls");
    if (route && !route.querySelector(".up-route")) {
      const box = h("div", "up-route"); box.setAttribute("aria-hidden", "true");
      const end = cls => {
        const e = h("div", "end " + cls), chip = h("span", "chip"), text = h("div");
        const small = h("small", null, cls === "target" ? "Target" : "Original"), b = h("b");
        text.append(small, b);
        cls === "target" ? e.append(text, chip) : e.append(chip, text);
        return {e, b};
      };
      const a = end("original"), z = end("target");
      box.append(a.e, h("span", "line"), z.e);
      route.querySelector("h2").after(box);
      const label = id => {
        const os = route.querySelector("#" + id + "-os"), cpu = route.querySelector("#" + id + "-cpu");
        const pick = sel => sel && sel.value ? sel.options[sel.selectedIndex].textContent.trim() : "";
        return [pick(os), pick(cpu)].filter(Boolean).join(" ");
      };
      const paint = () => {
        const o = label("original"), t = label("target");
        a.b.textContent = o || "Not set"; z.b.textContent = t || "Choose a target";
        a.e.classList.toggle("set", Boolean(o)); z.e.classList.toggle("set", Boolean(t));
        box.classList.toggle("ready", Boolean(t));
      };
      route.addEventListener("change", paint);
      new MutationObserver(paint).observe(route.querySelector(".platform-pair"), {childList: true, subtree: true, attributes: true, attributeFilter: ["disabled"]});
      paint();
      setInterval(paint, 1500);   // selections can also be set by the app when a draft is opened
    }
    for (const stage of document.querySelectorAll(".project-record .record-stage:not([data-up])")) {
      stage.dataset.up = "1";
      const step = STEP[stage.dataset.stage];
      if (!step) continue;
      const pips = h("span", "up-steps"); pips.setAttribute("role", "img"); pips.setAttribute("aria-label", "Step " + step + " of 7");
      for (let i = 1; i <= 7; i++) pips.append(h("i", i < step ? "done" : i === step ? "now" : ""));
      stage.prepend(pips);
    }
  }

  /* One board behind the whole page; the panels are glass over it. */
  function pageBoard() {
    if (document.querySelector("body > .up-pageboard")) return;
    if (!floorMod) {
      if (!floorLoading) {floorLoading = true; import("/__up/cpu3d.js").then(m => {floorMod = m; scan();});}
      return;
    }
    space.mountSpace(floorMod.ensurePageBoard());       // the same deep star field as the chat, behind every page
  }
  /* A panel that scrolls keeps its board and edge light in place while its content moves. */
  addEventListener("scroll", e => {
    const host = e.target;
    if (host instanceof Element && host.matches(".up-floor-host, .up-host")) host.style.setProperty("--sy", host.scrollTop + "px");
  }, {capture: true, passive: true});

  /* The side panel: a fine scale down its inner edge and its own "Local workspace" name set
     vertically, like an instrument. No circuit lines. */
  function rail() {
    const panel = document.querySelector("#app-shell .app-rail");
    if (!panel || panel.querySelector(":scope > .up-rail-hud")) return;
    const hud = h("div", "up-rail-hud"); hud.setAttribute("aria-hidden", "true");
    const name = panel.querySelector(".rail-bottom")?.getAttribute("title") || "Local workspace";
    hud.append(h("span", "up-rail-ticks"), h("span", "up-rail-name", name));
    panel.append(hud);
  }

  /* The chat's own button, at the foot of the side panel in place of the terminal mark.
     It opens the app's chat, which exists wherever a project is open (the Workbench). On pages
     with no project there is no chat in the app to open, so the button rests and says so. */
  function coreButton() {
    const panel = document.querySelector("#app-shell .app-rail");
    if (!panel) return;
    let button = panel.querySelector(":scope > .up-core-button");
    /* Turned off in Settings: no button, so its live sphere is not drawn either. */
    if (!chatOn()) {button?.remove(); return;}
    if (!button) {
      button = h("button", "up-core-button"); button.type = "button";
      const NS = "http://www.w3.org/2000/svg", icon = document.createElementNS(NS, "svg");
      icon.setAttribute("viewBox", "0 0 24 24"); icon.setAttribute("aria-hidden", "true");
      const add = (tag, attrs) => {const n = document.createElementNS(NS, tag); for (const k in attrs) n.setAttribute(k, attrs[k]); icon.append(n);};
      add("circle", {class: "shell", cx: 12, cy: 12, r: 8.4});
      add("path", {class: "arc", d: "M12 1.6a10.4 10.4 0 0 1 9 5.2M12 22.4a10.4 10.4 0 0 1-9-5.2"});
      add("ellipse", {class: "orbit", cx: 12, cy: 12, rx: 8.4, ry: 3.2});
      add("circle", {class: "heart", cx: 12, cy: 12, r: 2.6});
      button.append(icon);
      /* The app has two chat entries: one about a specific change (only valid when a change is on
         screen) and one about the stage (always valid). Use one the app is showing; otherwise the
         stage one, which lives on the Terminal tab. Never press a hidden "explain change". */
      const stageWide = t => !/change/i.test(t.textContent);      // anything except the change-specific entry
      const open = () => {
        const all = [...document.querySelectorAll(".explanation-trigger")];
        const shown = all.find(t => !t.hidden && t.getClientRects().length), t = shown || all.find(stageWide);
        if (!t) return false;
        const was = t.hidden; t.hidden = false; t.click(); t.hidden = was;
        return true;
      };
      button.onclick = () => {
        if (open()) return;
        const terminal = document.querySelector('.journey-details-nav button[id$="-workbench-tab-Output"]');
        if (!terminal) return;
        terminal.click();
        let tries = 0;
        const retry = () => {if (!open() && ++tries < 12) setTimeout(retry, 120);};
        setTimeout(retry, 120);
      };
      panel.append(button);
    }
    /* The chat's particle sphere, small and live, in place of the drawn icon. With the chat's
       animation turned off in Settings, the drawn icon stays and holds still. A removed sphere
       stops drawing (space.js). */
    if (animationOn()) space.mountOrb(button);
    else if (button.classList.contains("has-orb")) {button.querySelector(":scope > .up-orb-live")?.remove(); button.classList.remove("has-orb");}
    const ready =!!document.querySelector('.journey-details-nav button[id$="-workbench-tab-Output"]');
    const label = ready ? "Open Portsmith chat" : "Portsmith chat opens once a project is open in the Workbench";
    if (button.getAttribute("aria-label") !== label) {button.setAttribute("aria-label", label); button.title = label;}
    if (button.getAttribute("aria-disabled") !== String(!ready)) button.setAttribute("aria-disabled", String(!ready));
  }

  /* ---------- One scene per panel: a still floor from each panel's focal object ---------- */
  const SCENES = [
    ["#projects-header", ".console-core"],
    ["body[data-page=projects] .library-empty", "svg"],
    ["#connections-header", ".console-core"],
    ["body[data-page=settings] .account-detail :is(.connection-row:not([hidden]), #repository-settings:not([hidden]), .inspector-access:not([hidden]))", ".connection-title .provider-mark"],
    ["body[data-page=settings] .connection-directory", "a[aria-current] .provider-mark"],
    ["#workbench-header", ".console-core"],
    ["body[data-page=workspace] .lane-identity", ".lane-provider-mark"],
  ];
  let floorMod = floorStatic, floorLoading = false;
  function scenes() {
    const todo = SCENES.map(([sel, focal, cx, cy]) => [document.querySelector(sel), focal, cx, cy]).filter(([panel]) => panel);
    if (!todo.length) return;
    if (!floorMod) {
      if (!floorLoading) {floorLoading = true; import("/__up/cpu3d.js").then(m => {floorMod = m; scan();});}
      return;
    }
    for (const [panel, focal, cx, cy] of todo) {
      const floor = floorMod.ensureFloor(panel, {inner: 30, perSide: 5, pitch: 11});
      floor.classList.add("still");
      let x = cx || "50%", y = cy || "50%";
      const at = focal && [...panel.querySelectorAll(focal)].find(e => e.getClientRects().length);
      if (at) {
        const pr = panel.getBoundingClientRect(), fr = at.getBoundingClientRect();
        x = Math.round(fr.left + fr.width / 2 - pr.left) + "px"; y = Math.round(fr.top + fr.height / 2 - pr.top) + "px";
      }
      if (floor.style.getPropertyValue("--cx") !== x) floor.style.setProperty("--cx", x);
      if (floor.style.getPropertyValue("--cy") !== y) floor.style.setProperty("--cy", y);
    }
  }
  addEventListener("resize", scenes);
  addEventListener("click", () => setTimeout(scenes, 60));

  /* ---------- New check titles: one system for the top panel and the two panels below ----------
     The app's own headings stay in the page (for screen readers and for the app's code);
     each gets a sibling that shows the chosen name in the chosen style. A heading whose text
     is not one of the three known titles is shown as the app wrote it, only restyled. */
  const SOURCE = ["Upload your project", "Platform route", "Resume check", "Latest recorded run"];
  const NAME_SETS = [
    ["commands", ["Load project", "Set route", "Resume", "Last run"]],
    ["app", ["New check", "Route", "Drafts", "Last run"]],
    ["plain", ["Start a check", "Platforms", "Continue", "Latest result"]],
    ["nouns", ["Source", "Target", "In progress", "Result"]],
    ["original", SOURCE],
  ];
  const TITLE_AT = [
    ["body[data-page=setup] .upload-invitation #intake-title", "hero"],
    ["body[data-page=setup] .route-controls > h2", "panel"],
    ["body[data-page=setup] #recent-work > h2", "panel"],
    ["body[data-page=setup] #recent-work .up-first-label", "panel"],
    ["body[data-page=setup] #latest-result > h2", "side"],
  ];
  /* The titles and their lettering are fixed: the command names, in dot matrix. They were chosen
     with a preview control that no longer exists. */
  function titlePrefs() {
    return {names: "commands", custom: ["", "", "", ""], style: "matrix"};
  }
  function titleNames(p) {
    if (p.names === "custom") return SOURCE.map((_, i) => p.custom[i].trim() || NAME_SETS[0][1][i]);
    return NAME_SETS.find(([id]) => id === p.names)[1];
  }
  function wrapWords(text, max) {
    const lines = [];
    for (const word of text.split(" ")) {
      const last = lines[lines.length - 1];
      if (last != null && (last + " " + word).length <= max) lines[lines.length - 1] = last + " " + word; else lines.push(word);
    }
    return lines;
  }
  let matrixMod = matrixStatic, matrixLoading = false;
  function retitle() {
    if (document.body.dataset.page !== "setup") return;
    const prefs = titlePrefs(), names = titleNames(prefs);
    if (prefs.style === "matrix" && !matrixMod) {
      if (!matrixLoading) {matrixLoading = true; import("/__up/matrix.js").then(m => {matrixMod = m; retitle();});}
      return;
    }
    for (const [sel, rank] of TITLE_AT) {
      const src = document.querySelector(sel);
      if (!src) continue;
      const own = src.textContent.replace(/\s+/g, " ").trim(), i = SOURCE.indexOf(own), text = i < 0 ? own : names[i];
      const key = prefs.style + "|" + text;
      let box = src.nextElementSibling?.classList.contains("up-t") ? src.nextElementSibling : null;
      if (box && box.dataset.key === key) continue;
      box?.remove();
      if (!text) {src.classList.remove("up-t-src"); continue;}
      box = h("div", "up-t"); box.dataset.rank = rank; box.dataset.key = key; box.setAttribute("aria-hidden", "true");
      let style = prefs.style;
      if (style === "matrix") {
        const upper = text.toUpperCase(), lines = rank === "hero" ? wrapWords(upper, 12) : [upper];
        if (matrixMod.supported(lines)) {
          const svg = matrixMod.buildMatrix(lines);
          svg.style.setProperty("--cols", svg.getAttribute("viewBox").split(" ")[2]);
          box.append(svg);
        } else style = "wide";                 // a character the matrix cannot draw
      }
      if (style !== "matrix") box.append(h("span", "up-t-name", text));
      box.dataset.style = style;
      if (rank === "panel") box.append(h("span", "up-t-rule"));
      src.classList.add("up-t-src");
      src.after(box);
      if (rank === "hero") {
        const prompt = text.toLowerCase() === "new check" ? "> portsmith" : "> portsmith / new check";
        const invite = src.closest(".upload-invitation");
        if (invite && invite.dataset.upPrompt !== prompt) invite.dataset.upPrompt = prompt;
      }
    }
  }
  return { coreButton, cpu, lowerPanels, pageBoard, rail, retitle, scenes, titles };
}
