/* Plays the short opening the first time the desktop app opens New check. */
/* The desktop app opens New check at /#opening. This browser remembers when the opening has
   played, so it plays once. Going to /#intro plays it again at any time. Any other address never
   plays it. The page loads underneath as usual and is never held back by it.

   What it shows: a laser engraves x64 on a titanium processor. Its light lights the P and
   carries on to a second processor, where the laser engraves ARM64. The light then runs back into
   the P, which carries it to its place in the side panel as the page appears behind it.

   It runs before the page's first paint, so the page is not seen and then covered. It does not
   play when the person has asked for less motion. Any click or key skips it, and that click or
   key does nothing else. If anything goes wrong, it is taken away and the page is as usual. */
(function () {
  const FIRST = "#opening", AGAIN = "#intro", SEEN = "portsmith-opening";
  const SOFT = "cubic-bezier(.16,1,.3,1)", TRAVEL = "cubic-bezier(.45,0,.3,1)", EVEN = "cubic-bezier(.4,0,.6,1)", DRAW = "cubic-bezier(.42,0,.35,1)";
  const LIMIT = 6000;   // however it goes, the opening is gone by then
  const root = document.documentElement;
  let playing = null;

  function add(parent, name, tag = "div") {
    const node = document.createElement(tag);
    node.className = name;
    return parent.appendChild(node);
  }
  /* Every drawing uses the same board: 1440 across and 900 down, with the P at 720, 405. */
  function shape(parent, name, values) {
    const node = document.createElementNS("http://www.w3.org/2000/svg", name);
    for (const key in values) node.setAttribute(key, values[key]);
    return parent.appendChild(node);
  }
  const drawing = (parent, name, view = "0 0 1440 900") => shape(parent, "svg", {viewBox: view, class: name});
  function metal(svg, id, colors, turn = 0) {
    const node = shape(svg, "linearGradient", {id: "opening-" + id, gradientTransform: `rotate(${turn} .5 .5)`});
    colors.forEach((color, i) => shape(node, "stop", {offset: i / (colors.length - 1), "stop-color": color}));
  }
  /* The lines between the processors and the P. The right half is the left half the other way round. */
  function wires(parent) {
    const svg = drawing(parent, "opening-wires");
    for (const turn of ["", "translate(1440 0) scale(-1 1)"]) {
      const side = shape(svg, "g", turn ? {transform: turn} : {});
      shape(side, "path", {d: "M369 405H596", class: "opening-main"});
      shape(side, "path", {d: "M369 379H478L504 353H548M369 431H478L504 457H548M369 353H432L458 327H496M369 457H432L458 483H496"});
      for (const [cx, cy, r] of [[603, 405, 7], [553, 353, 5], [553, 457, 5], [501, 327, 5], [501, 483, 5]]) shape(side, "circle", {cx, cy, r});
    }
  }
  /* Grooves cut in the metal, from one processor to the other, over and under the P. They stay the
     same distance apart all the way round. Each has a lit line, and the middle ones a brighter end. */
  function grooves(parent) {
    const svg = drawing(parent, "opening-grooves"), lit = [], heads = [];
    for (const down of [1, -1]) for (let i = 0; i < 3; i++) {
      const x = 227 + i * 28, corner = 96 - i * 16.4, end = 405 - down * 114, far = down > 0 ? 92 + i * 28 : 808 - i * 28, turn = far + down * corner;
      const d = `M${x} ${end}V${turn}L${x + corner} ${far}H${1440 - x - corner}L${1440 - x} ${turn}V${end}`;
      shape(svg, "path", {d, class: "opening-cut"});
      shape(svg, "path", {d, class: "opening-cut-edge", transform: "translate(0 2.5)"});
      lit.push(shape(svg, "path", {d, class: "opening-groove" + (i === 1 ? " opening-main" : ""), pathLength: 100, "stroke-dasharray": "100 100", "stroke-dashoffset": 100}));
      if (i === 1) heads.push(shape(svg, "path", {d, class: "opening-head", pathLength: 100, "stroke-dasharray": "3 200", "stroke-dashoffset": 4}));
    }
    return {lit, heads};
  }
  /* The processor's metal lid, with two small parts in each of its eight notches. */
  function lid() {
    const corners = [[-86, -98], [-56, -98], [-56, -84], [-24, -84], [-24, -98], [24, -98], [24, -84], [56, -84], [56, -98], [86, -98]], points = [];
    for (let turn = 0; turn < 4; turn++) for (const [x, y] of corners) points.push([[x, y], [-y, x], [-x, -y], [y, -x]][turn]);
    const between = (p, q, far) => {const k = Math.min(far / Math.hypot(q[0] - p[0], q[1] - p[1]), .5); return [p[0] + (q[0] - p[0]) * k, p[1] + (q[1] - p[1]) * k].join(" ");};
    return points.map((p, i) => `${i ? "L" : "M"}${between(p, points.at(i - 1), 2.5)}Q${p.join(" ")} ${between(p, points[(i + 1) % points.length], 2.5)}`).join("") + "Z";
  }
  function chip(parent, side, name, role) {
    const node = add(parent, "opening-chip opening-" + side), halo = add(node, "opening-halo"), ring = add(node, "opening-ring"), d = lid();
    add(node, "opening-base");
    const svg = drawing(node, "opening-metal", "-114 -114 228 228");
    if (side === "left") {
      metal(svg, "titanium", ["#dfe7e3", "#b3beb9", "#c6d0cb", "#919d97", "#6d7974", "#87938d", "#58635e"], 52);
      metal(svg, "edge", ["#ffffff", "#d5dfda", "#55615b", "#1b2420"], 52);
      metal(svg, "plate", ["#0a100e", "#161f1b", "#202b26"], 90);
      const brushed = shape(svg, "pattern", {id: "opening-brushed", width: 228, height: 9, patternUnits: "userSpaceOnUse"});
      shape(brushed, "path", {d: "M0 .5H228M0 4H228M0 6.5H228", class: "opening-brush-dark"});
      shape(brushed, "path", {d: "M0 2H228M0 7.8H228", class: "opening-brush-light"});
      metal(svg, "pressed", ["#020504", "#26322d", "#d7e4dd"], 90);
    }
    shape(svg, "rect", {x: -107, y: -107, width: 214, height: 214, rx: 6, class: "opening-contacts"});
    shape(svg, "path", {d: "M-109 -98V-105Q-109 -109 -105 -109H-98Z", class: "opening-corner"});
    for (const along of [-47, -33, 33, 47]) for (const out of [-91.5, 91.5]) for (const [x, y, w, h] of [[along, out, 5, 9], [out, along, 9, 5]]) {
      shape(svg, "rect", {x: x - w / 2, y: y - h / 2, width: w, height: h, rx: 1, class: "opening-part"});
      shape(svg, "rect", {x: x - w / 2 + (w > h ? 2.4 : 0), y: y - h / 2 + (h > w ? 2.4 : 0), width: w > h ? w - 4.8 : w, height: h > w ? h - 4.8 : h, class: "opening-part-body"});
    }
    shape(svg, "path", {d, class: "opening-lid-shadow", transform: "translate(0 4)"});
    shape(svg, "path", {d, class: "opening-lid"});
    shape(svg, "path", {d, class: "opening-brushed"});
    shape(svg, "rect", {x: -76, y: -48, width: 152, height: 96, rx: 9, class: "opening-plate"});
    const lit = drawing(node, "opening-lit", "-114 -114 228 228");
    shape(lit, "path", {d, class: "opening-lit-lid"});
    shape(lit, "rect", {x: -76, y: -48, width: 152, height: 96, rx: 9, class: "opening-lit-plate"});
    const label = kind => {
      const box = add(node, "opening-label " + kind);
      add(box, "opening-name").textContent = name;
      add(box, "opening-role").textContent = role;
      return box;
    };
    label("opening-unlit");
    return {halo, ring, lit, engraved: label("opening-engraved"), laser: add(add(node, "opening-laser"), "opening-beam").parentElement};
  }

  function play() {
    if (playing || matchMedia("(prefers-reduced-motion: reduce)").matches || document.hidden || !root.animate) return false;
    const cover = document.createElement("div");
    cover.id = "portsmith-opening";
    cover.setAttribute("aria-hidden", "true");
    const back = add(cover, "opening-back"), dark = add(back, "opening-dark"), stage = add(cover, "opening-stage");
    const groove = grooves(dark);
    wires(stage);
    /* Each lit half sits in a box, and the box is uncovered as the pulse goes by. */
    const litLeft = add(stage, "opening-live"), litRight = add(stage, "opening-live");
    wires(litLeft);
    wires(litRight);
    const left = chip(stage, "left", "x64", "ORIGINAL"), right = chip(stage, "right", "ARM64", "TARGET");
    const pulseIn = add(add(stage, "opening-run opening-left"), "opening-pulse");
    const pulseOut = add(add(stage, "opening-run opening-right"), "opening-pulse");
    const mark = add(cover, "opening-mark"), glow = add(mark, "opening-glow");
    const reveal = add(mark, "opening-reveal"), glare = add(add(add(reveal, "opening-glass"), "opening-shine"), "opening-glare");
    const word = add(cover, "opening-word");
    word.textContent = "PORTSMITH";

    let over = false, heldKey = null;
    const move = (node, frames, delay, duration, easing = SOFT) => node.animate(frames, {delay, duration, easing, fill: "both"});
    /* The same light passes over the P and then the name. */
    const sweep = {maskPosition: ["100% 0", "0% 0"], webkitMaskPosition: ["100% 0", "0% 0"]};
    /* The laser crosses the processor, and its name is there once the laser has gone by. */
    function engrave({halo, ring, lit, engraved, laser}, at, time) {
      move(engraved, {clipPath: ["inset(0 100% 0 0)", "inset(0 0% 0 0)"]}, at, time, "linear");
      move(laser, {transform: ["none", "translateX(100%)"]}, at, time, "linear");
      move(laser, [{opacity: 0}, {opacity: 1, offset: .08}, {opacity: 1, offset: .92}, {opacity: 0}], at, time, "linear");
      for (const light of [halo, lit]) move(light, {opacity: [0, 1]}, at + time * .45, 460, "ease-out");
      move(ring, {opacity: [0, .5, 0], transform: ["none", "scale(1.1)", "scale(1.4)"]}, at + time * .75, 900);
    }
    function remove() {
      if (over) return;
      over = true;
      playing = null;
      clearTimeout(limit);
      cover.remove();
      root.classList.remove("opening-landing");
      document.removeEventListener("visibilitychange", remove);
      if (heldKey === null) stopKeys();
    }
    /* A key that skipped the opening is still being held down: it must not go on to press
       something on the page. */
    function stopKeys() {
      removeEventListener("keydown", key, true);
      removeEventListener("keyup", keyUp, true);
    }
    function swallow(event) {
      event.preventDefault();
      event.stopImmediatePropagation();
    }
    /* The page clicks some of its own controls while it loads. Those clicks are not a person's, so
       only a click on the opening itself, or a key a person pressed, can skip it. */
    function skip(event) {
      if (!event.isTrusted) return;
      swallow(event);
      if (cover.classList.contains("opening-skipped")) return;
      cover.classList.add("opening-skipped");
      root.classList.remove("opening-landing");
      move(cover, {opacity: [1, 0]}, 0, 180, "ease-out").finished.then(remove, remove);
    }
    function key(event) {
      if (!event.isTrusted) return;
      if (over) {
        if (event.repeat && event.key === heldKey) swallow(event); else stopKeys();
      } else if (!(event.metaKey || event.ctrlKey || event.altKey)) {
        heldKey = event.key;
        skip(event);
      }
    }
    function keyUp(event) {
      if (!event.isTrusted || event.key !== heldKey) return;
      heldKey = null;
      swallow(event);
      if (over) stopKeys();
    }

    /* The light runs back along the lines into the P, and the P carries its glow to its place in
       the side panel. The dark behind it is drawn off to the left after the P, with a wide
       soft edge, so the screen is never empty and the P does not cross the page's words. Going
       sideways starts a little later than going up, which bends the path slightly. Where there is
       no P to land on, the P fades instead. */
    function land() {
      if (over || cover.classList.contains("opening-skipped")) return;
      const place = document.querySelector("#app-shell .app-rail .brand")?.getBoundingClientRect();
      const from = mark.getBoundingClientRect();
      move(word, {opacity: [1, 0]}, 0, 340, EVEN);
      for (const light of [left.lit, left.halo, right.lit, right.halo, ...groove.lit]) move(light, {opacity: [1, 0]}, 0, 340, EVEN);
      move(litLeft, {clipPath: ["inset(0 50% 0 0)", "inset(0 50% 0 50%)"]}, 0, 360, TRAVEL);
      move(litRight, {clipPath: ["inset(0 25.6% 0 50%)", "inset(0 50% 0 50%)"]}, 0, 360, TRAVEL);
      for (const part of [dark.firstElementChild, stage]) move(part, {opacity: [1, 0]}, 70, 300, EVEN);
      /* The soft edge moves and the dark itself stays still: the two moves cancel out exactly. */
      const cleared = move(back, {transform: ["none", "translateX(-100%)"]}, 90, 1120, DRAW).finished;
      move(dark, {transform: ["none", "translateX(160%)"]}, 90, 1120, DRAW);
      if (!place || place.width < 12 || place.height < 12) {
        move(mark, {opacity: [1, 0]}, 260, 460, EVEN);
        cleared.then(remove, remove);
        return;
      }
      root.classList.add("opening-landing");
      const size = Math.min(place.width, place.height) - 8;   // the P sits 4px inside its button
      const x = place.x + place.width / 2 - (from.x + from.width / 2), y = place.y + place.height / 2 - (from.y + from.height / 2);
      move(glow, {opacity: [1, 0]}, 350, 700, EVEN);
      const across = move(mark, {translate: ["0px", `${x}px`]}, 70, 980, "cubic-bezier(.52,0,.16,1)").finished;
      const up = move(mark, {transform: ["none", `translateY(${y}px) scale(${size / from.width})`]}, 70, 980, "cubic-bezier(.44,0,.16,1)").finished;
      Promise.all([across, up, cleared]).then(() => {
        root.classList.remove("opening-landing");
        return move(mark, {opacity: [1, 0]}, 0, 160, "ease-out").finished;
      }).then(remove, remove);
    }

    function begin() {
      if (over || cover.classList.contains("opening-skipped")) return;
      /* Without its styles it would be loose boxes at the end of the page. */
      if (getComputedStyle(cover).position !== "fixed") return remove();
      const run = pulseIn.parentElement.getBoundingClientRect().width;
      const cross = {transform: ["translateX(-120%)", `translateX(${run + 30}px)`]};
      for (const part of [dark.firstElementChild, stage]) move(part, {opacity: [0, 1]}, 0, 320, "ease-out");
      engrave(left, 120, 520);
      move(pulseIn, cross, 480, 620, TRAVEL);
      move(litLeft, {clipPath: ["inset(0 74.4% 0 0)", "inset(0 50% 0 0)"]}, 480, 560, TRAVEL);
      groove.lit.forEach((line, i) => move(line, {strokeDashoffset: [100, 0]}, 480 + i % 3 * 50, 1240, TRAVEL));
      for (const head of groove.heads) move(head, {strokeDashoffset: [4, -101]}, 530, 1240, TRAVEL);
      move(glow, {opacity: [0, 1], transform: ["scale(.6)", "none"]}, 920, 620);
      move(reveal, {opacity: [0, 1], transform: ["scale(.94)", "none"], ...sweep}, 940, 680);
      move(glare, {transform: ["translateX(-130%)", "translateX(230%)"]}, 1000, 820, "cubic-bezier(.4,0,.2,1)");
      move(word, {opacity: [0, 1], transform: ["translateY(8px)", "none"], ...sweep}, 1120, 760);
      move(pulseOut, cross, 1260, 620, TRAVEL);
      move(litRight, {clipPath: ["inset(0 50% 0 50%)", "inset(0 25.6% 0 50%)"]}, 1320, 560, TRAVEL);
      engrave(right, 1720, 520);
      move(cover, {}, 0, 2560).finished.then(land).catch(remove);
    }

    const limit = setTimeout(remove, LIMIT);
    playing = remove;
    cover.addEventListener("click", skip);
    addEventListener("keydown", key, true);
    addEventListener("keyup", keyUp, true);
    document.addEventListener("visibilitychange", remove);
    root.append(cover);
    /* It starts once the page has been built and the lettering has arrived, so that work does not
       make it stutter. It does not wait long for either. */
    const built = new Promise(done => document.readyState === "loading" ? addEventListener("DOMContentLoaded", done, {once: true}) : done());
    const ready = built.then(() => Promise.all([
      document.fonts.load('800 40px "Zalando Sans Expanded"', "PORTSMITH x64 ARM64"), document.fonts.load('500 11px "Martian Mono"', "ORIGINAL TARGET")
    ]));
    const enough = new Promise(done => setTimeout(done, 1200));
    Promise.race([ready, enough]).catch(() => {})
      .then(() => new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done))))
      .then(begin).catch(remove);
    return true;
  }

  function asked() {
    const mark = location.hash;
    if (mark !== FIRST && mark !== AGAIN) return;
    history.replaceState(history.state, "", location.pathname + location.search);
    let seen = null;
    try {seen = localStorage.getItem(SEEN);} catch {}
    if (mark === FIRST && seen) return;
    if (play()) try {localStorage.setItem(SEEN, "seen");} catch {}
  }
  function open() {
    try {asked();} catch {if (playing) playing(); else document.getElementById("portsmith-opening")?.remove();}
  }
  addEventListener("hashchange", open);
  open();
})();
