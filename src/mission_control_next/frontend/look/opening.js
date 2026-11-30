/* Plays the short opening the first time the desktop app opens New check. */
/* The desktop app opens New check at /#opening. This browser remembers when the opening has
   played, so it plays once. Going to /#intro plays it again at any time. Any other address never
   plays it. The page loads underneath as usual and is never held back by it.

   What it shows: one pulse leaves a processor on the left, lights the P, and carries on to a
   processor on the right. The P then moves to its place in the side panel.

   It runs before the page's first paint, so the page is not seen and then covered. It does not
   play when the person has asked for less motion. Any click or key skips it, and that click or
   key does nothing else. If anything goes wrong, it is taken away and the page is as usual. */
(function () {
  const FIRST = "#opening", AGAIN = "#intro", SEEN = "portsmith-opening";
  const SOFT = "cubic-bezier(.16,1,.3,1)", TRAVEL = "cubic-bezier(.45,0,.3,1)", LAND = "cubic-bezier(.6,0,.12,1)";
  const LIMIT = 6000;   // however it goes, the opening is gone by then
  const root = document.documentElement;
  let playing = null;

  function add(parent, name, tag = "div") {
    const node = document.createElement(tag);
    node.className = name;
    return parent.appendChild(node);
  }
  /* The board is drawn 1080 across and 300 down, with the P in the middle. The right half is the
     left half the other way round. */
  function board(parent) {
    const NS = "http://www.w3.org/2000/svg", svg = parent.appendChild(document.createElementNS(NS, "svg"));
    svg.setAttribute("viewBox", "0 0 1080 300");
    svg.setAttribute("class", "opening-board");
    for (const turn of ["", "translate(1080 0) scale(-1 1)"]) {
      const side = svg.appendChild(document.createElementNS(NS, "g"));
      if (turn) side.setAttribute("transform", turn);
      const draw = (shape, values, kind) => {
        const node = side.appendChild(document.createElementNS(NS, shape));
        for (const key in values) node.setAttribute(key, values[key]);
        node.setAttribute("class", kind);
      };
      draw("path", {d: "M128 150H423"}, "opening-main");
      draw("path", {d: "M128 136H196L222 110H342M128 164H196L222 190H342M128 122H176L214 84H274M128 178H176L214 216H274"}, "opening-side");
      for (const [x, y, r] of [[430, 150, 7], [347, 110, 5], [347, 190, 5], [279, 84, 5], [279, 216, 5]]) draw("circle", {cx: x, cy: y, r}, "opening-pad");
    }
  }
  function chip(parent, side) {
    const node = add(parent, "opening-chip opening-" + side);
    add(node, "opening-core");
    return add(node, "opening-lit");
  }

  function play() {
    if (playing || matchMedia("(prefers-reduced-motion: reduce)").matches || document.hidden || !root.animate) return false;
    const cover = document.createElement("div");
    cover.id = "portsmith-opening";
    cover.setAttribute("aria-hidden", "true");
    const back = add(cover, "opening-back"), stage = add(cover, "opening-stage");
    board(stage);
    /* Each lit half sits in a box, and the box is uncovered as the pulse goes by. */
    const litLeft = add(stage, "opening-live"), litRight = add(stage, "opening-live");
    board(litLeft);
    board(litRight);
    const leftLight = chip(stage, "left"), rightLight = chip(stage, "right");
    const pulseIn = add(add(stage, "opening-run opening-left"), "opening-pulse");
    const pulseOut = add(add(stage, "opening-run opening-right"), "opening-pulse");
    const glow = add(stage, "opening-glow"), mark = add(cover, "opening-mark");
    const reveal = add(mark, "opening-reveal"), glare = add(add(reveal, "opening-glass"), "opening-glare");
    const word = add(cover, "opening-word");
    word.textContent = "PORTSMITH";

    let over = false, heldKey = null;
    const move = (node, frames, delay, duration, easing = SOFT) => node.animate(frames, {delay, duration, easing, fill: "both"});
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

    /* The P moves to its place in the side panel and the page appears around it. Where there is
       no P to land on, everything fades instead. */
    function land() {
      if (over || cover.classList.contains("opening-skipped")) return;
      const place = document.querySelector("#app-shell .app-rail .brand")?.getBoundingClientRect();
      const from = mark.getBoundingClientRect();
      move(word, {opacity: [1, 0], transform: ["none", "translateY(8px)"]}, 0, 180, "ease-in");
      move(stage, {opacity: [1, 0]}, 0, 180, "ease-in");
      const cleared = move(back, {opacity: [1, 0]}, 260, 460, "ease-in-out");
      if (!place || place.width < 12 || place.height < 12) {
        move(mark, {opacity: [1, 0]}, 60, 300, "ease-in");
        cleared.finished.then(remove, remove);
        return;
      }
      root.classList.add("opening-landing");
      const size = Math.min(place.width, place.height) - 8;   // the P sits 4px inside its button
      const x = place.x + place.width / 2 - (from.x + from.width / 2), y = place.y + place.height / 2 - (from.y + from.height / 2);
      move(mark, {transform: ["none", `translate(${x}px, ${y}px) scale(${size / from.width})`]}, 0, 620, LAND).finished.then(() => {
        root.classList.remove("opening-landing");
        move(mark, {opacity: [1, 0]}, 0, 140, "ease-out").finished.then(remove, remove);
      }).catch(remove);
    }

    function begin() {
      if (over || cover.classList.contains("opening-skipped")) return;
      /* Without its styles it would be loose boxes at the end of the page. */
      if (getComputedStyle(cover).position !== "fixed") return remove();
      const run = pulseIn.parentElement.getBoundingClientRect().width;
      const cross = {transform: ["translateX(-120%)", `translateX(${run + 30}px)`]};
      move(stage, {opacity: [0, 1]}, 0, 260, "ease-out");
      move(leftLight, {opacity: [0, 1]}, 40, 240, "ease-out");
      move(pulseIn, cross, 140, 620, TRAVEL);
      move(litLeft, {clipPath: ["inset(0 100% 0 0)", "inset(0 50% 0 0)"]}, 140, 560, TRAVEL);
      move(glow, {opacity: [0, 1], transform: ["scale(.6)", "none"]}, 600, 620);
      move(reveal, {opacity: [0, 1], transform: ["scale(.9)", "none"], maskPosition: ["100% 0", "0% 0"], webkitMaskPosition: ["100% 0", "0% 0"]}, 620, 620);
      move(glare, {transform: ["translateX(-130%)", "translateX(230%)"]}, 680, 820, "cubic-bezier(.4,0,.2,1)");
      move(word, {opacity: [0, 1], transform: ["translateY(14px)", "none"]}, 860, 560);
      move(pulseOut, cross, 1060, 620, TRAVEL);
      move(litRight, {clipPath: ["inset(0 50% 0 50%)", "inset(0 0 0 50%)"]}, 1120, 560, TRAVEL);
      move(rightLight, {opacity: [0, 1]}, 1560, 260, "ease-out").finished.then(() => move(cover, {}, 0, 180).finished).then(land).catch(remove);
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
    const ready = built.then(() => document.fonts.load('800 40px "Zalando Sans Expanded"', "PORTSMITH"));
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
