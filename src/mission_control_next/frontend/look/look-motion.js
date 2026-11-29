/* Coordinates tab and navigation transitions across Portsmith pages. */

export function setupTabs({ h, scan }) {
  /* ---------- Switching tabs ----------
     Every set of tabs switches the same way: the panels on show fade out (a tenth of a second),
     the app switches, and the new panels fade in (about a fifth). Short, with nothing sliding and
     nothing shown through anything else, as the usual guidance for tab switches recommends.
     Each glass panel is faded by itself. An earlier version let the browser animate a picture of
     the whole area instead ("view transitions"); looking at it frame by frame showed the glass
     losing its blur and turning see-through for the length of the switch, then snapping back.
     Fading the panels themselves keeps the glass whole, and works in every browser.
     The tab sets: Terminal/Files/Changes/Checks, the comparison views (Overview, Primary run,
     Comparison run, Side by side), the Projects lists, and the Connections accounts. */
  const TABSETS = [
    {tab: ".working-bar .journey-details-nav > button", parts: tab => [tab.closest(".working-area")?.querySelector(".shelf-panel")]},
    {tab: ".comparison-toolbar button:not(.replay-launch)", parts: () => [...document.querySelectorAll("#comparison-overview :is(.comparison-verdict, .comparison-panel), #journey-layout > .branch-shell > :is(.step-workbench, .lane-identity, .working-area)")]},
    {tab: ".library-nav a, .library-nav button", parts: () => [...document.querySelectorAll("#library-content > *")]},
    {tab: ".connection-directory a, .inspector-switch button", parts: () => [...document.querySelectorAll(".account-detail > :not(.inspector-switch)")]},
  ];
  const calm = matchMedia("(prefers-reduced-motion: reduce)");
  const OUT = 90, IN = 190;
  let switching = false, passing = false;
  const shown = parts => parts.filter(part => part && part.isConnected && part.getClientRects().length);
  const settled = roots => new Promise(done => {
    /* The app may finish the switch a moment after the click: wait until things stop changing. */
    let quiet, limit;
    const finish = () => {watch.disconnect(); clearTimeout(quiet); clearTimeout(limit); try {scan();} catch {} done();};
    const watch = new MutationObserver(() => {clearTimeout(quiet); quiet = setTimeout(finish, 40);});
    for (const root of roots) watch.observe(root, {childList: true, subtree: true, attributes: true, attributeFilter: ["hidden", "aria-selected", "data-active-run"]});
    quiet = setTimeout(finish, 60); limit = setTimeout(finish, 260);
  });
  addEventListener("click", event => {
    if (passing || switching || calm.matches || event.button || event.metaKey || event.ctrlKey || event.shiftKey) return;
    if (document.documentElement.dataset.upgrades !== "on" || !Element.prototype.animate) return;
    const set = TABSETS.find(entry => event.target.closest?.(entry.tab));
    if (!set) return;
    const tab = event.target.closest(set.tab);
    if (tab.disabled || tab.getAttribute("aria-disabled") === "true" || tab.getAttribute("aria-selected") === "true" || tab.getAttribute("aria-pressed") === "true" || tab.getAttribute("aria-current")) return;
    const leaving = shown(set.parts(tab));
    if (!leaving.length) return;
    event.preventDefault(); event.stopImmediatePropagation();
    switching = true;
    const fades = leaving.map(part => part.animate([{opacity: 1}, {opacity: 0}], {duration: OUT, easing: "ease-in", fill: "forwards"}));
    setTimeout(async () => {
      passing = true; try {tab.click();} finally {passing = false;}
      try {await settled([document.querySelector("#main-content") || document.body]);} catch {}
      for (const fade of fades) fade.cancel();
      for (const part of shown(set.parts(tab))) part.animate([{opacity: 0}, {opacity: 1}], {duration: IN, easing: "cubic-bezier(.2,.7,.2,1)"});
      switching = false;
    }, OUT);
  }, true);
  /* Once a page has arrived, panels that appear later (by switching tabs) are not faded in a
     second time by the page's own slower entrance: the switch above is the one transition. */
  setTimeout(() => document.documentElement.classList.add("up-settled"), 1400);

  /* The lit marker under the Workbench tabs: one marker that glides to the chosen tab. */
  function tabInk() {
    if (document.body.dataset.page !== "workspace") return;
    const jobs = [];
    for (const nav of document.querySelectorAll(".working-bar .journey-details-nav")) {
      let ink = nav.querySelector(":scope > .up-tab-ink");
      if (!ink) {ink = h("span", "up-tab-ink"); ink.setAttribute("aria-hidden", "true"); nav.append(ink); nav.classList.add("up-inked");}
      const tabs = [...nav.querySelectorAll(":scope > button")], on = tabs.find(tab => tab.getAttribute("aria-selected") === "true");
      jobs.push([ink, on, on ? on.offsetWidth : 0, on ? on.offsetLeft : 0]);
    }
    /* Measure every tab bar first, then move the underlines, and write only what is different:
       measuring after a write makes the browser lay the whole page out again each time. */
    for (const [ink, on, width, left] of jobs) {
      if (!on) {setStyle(ink, "opacity", "0"); continue;}
      if (!width) continue;
      setStyle(ink, "opacity", "1"); setStyle(ink, "width", width + "px"); setStyle(ink, "transform", "translateX(" + left + "px)");
    }
  }
  const setStyle = (node, name, value) => {if (node.style.getPropertyValue(name) !== value) node.style.setProperty(name, value);};
  function placeInk(nav, tab) {
    const ink = nav.querySelector(":scope > .up-tab-ink");
    if (!ink || !tab.offsetWidth) return;
    const width = tab.offsetWidth, left = tab.offsetLeft;
    setStyle(ink, "opacity", "1"); setStyle(ink, "width", width + "px"); setStyle(ink, "transform", "translateX(" + left + "px)");
  }
  addEventListener("click", event => {
    const tab = event.target.closest?.(".working-bar .journey-details-nav > button");
    if (tab && !tab.disabled) placeInk(tab.parentElement, tab);
  }, true);
  return { tabInk };
}

export function setupNavigationFade() {

  /* Tabs inside a page fade in with CSS alone (see "Tabs inside a page" in upgrades.css), so a
    click is never held or lost while something is fading. */

  /* Moving to another page: the panels fade out, the browser goes to the page, and that page's
    panels fade in (CSS). Nothing here ever holds input: a second link clicked while the first
    fade is running simply becomes the destination. Links the app handles itself are left alone. */
  let leavingTo = null;
  document.addEventListener("click", e => {
   if (e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
   if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;
   const link = e.target instanceof Element && e.target.closest("a[href]");
   if (!link || (link.target && link.target !== "_self") || link.hasAttribute("download")) return;
   let url; try {url = new URL(link.href, location.href);} catch {return;}
   if (url.origin !== location.origin || url.pathname.startsWith("/__up/")) return;
   if (url.pathname === location.pathname && url.search === location.search) return;      // same page, only its # part
   if (window.__upCarry) return;                 // this browser carries one page into the next by itself (flag.js, upgrades.css)
   e.preventDefault();
   const first = !leavingTo; leavingTo = url.href;
   document.documentElement.classList.add("up-leaving");
   if (!first) return;
   setTimeout(() => {location.href = leavingTo;}, 90);
   setTimeout(() => {leavingTo = null; document.documentElement.classList.remove("up-leaving");}, 3000);   // if the page never left
  });
}
