/* lighting, 3D surfaces and other effects across pages. */
import { setupIntake, setupIntakeLabels } from "./look-intake.js";
import { setupConnectionHelp, setupConnectionPlates } from "./look-connections.js";
import { setupTabs, setupNavigationFade } from "./look-motion.js";
import { setupWorkbenchLook } from "./look-workbench.js";
import { setupChatLook } from "./look-chat.js";
import { setupSurfaces } from "./look-surfaces.js";
import { watchPreviewLook } from "./look-preview.js";
import { setupPace } from "./pace.js";
/*
 * Portsmith's look, the part styles alone can't do. display only: edge light on panels, stacked Access
 * plates, the 3D chip and its floor, the dot-matrix titles, the particle field behind the chat. always on.
 */
/*
 * loaded up front (not on demand) so the board, floors and dot titles are there on first paint instead
 * of popping in.
 */
import * as floorStatic from "/__up/cpu3d.js";
import * as matrixStatic from "/__up/matrix.js";
import * as space from "/__up/space.js";
const on = document.documentElement.dataset.upgrades === "on";
const h = (tag, cls, text) => {const n = document.createElement(tag); if (cls) n.className = cls; if (text != null) n.textContent = text; return n;};

if (on) {
  const { dress, firstRun, fitResume, fullNames } = setupIntake({ h, scan });
  const { howTo } = setupConnectionHelp({ h, scan });
  const { tabInk } = setupTabs({ h, scan });
  const { checkSlots, lostContact, noticeClose, overviewBoth, replayLabel, runControls, termBar, toolRow } = setupWorkbenchLook({ h, tabInk });
  const { emptyGuide, exampleLink, shortTimes, uploadLabel } = setupIntakeLabels({ h, scan });
  const { plates } = setupConnectionPlates();
  const { field, topic } = setupChatLook({ h });
  const { coreButton, cpu, lowerPanels, pageBoard, rail, retitle, scenes, titles } = setupSurfaces({ floorStatic, h, matrixStatic, scan, space });
  setupNavigationFade();
  setupPace();
  /* no page scroll: measure the height left for each screen's one scrolling region. */
  function fit() {
    const region = document.querySelector("body[data-page=setup] .intake-grid, body[data-page=projects] #library-content, body[data-page=settings] .connections-layout");
    if (!region) return;
    let avail = Math.floor(innerHeight - region.getBoundingClientRect().top - 16);
    const latest = document.querySelector("body[data-page=setup] #latest-result:not([hidden])");
    if (latest) avail -= Math.ceil(latest.getBoundingClientRect().height) + (parseFloat(getComputedStyle(region).rowGap) || 18);   // latest recorded run stays in view
    document.body.style.setProperty("--up-avail", Math.max(140, avail) + "px");
    document.body.classList.toggle("up-tight", avail < 425);   // not enough height for the route strip
  }
  addEventListener("resize", fit);

  const SCAN_STEPS = [["dress", () => dress()], ["plates", () => plates()], ["titles", () => titles()], ["cpu", () => cpu()], ["lowerPanels", () => lowerPanels()], ["scenes", () => scenes()], ["rail", () => rail()], ["coreButton", () => coreButton()], ["pageBoard", () => pageBoard()], ["retitle", () => retitle()], ["emptyGuide", () => emptyGuide()], ["firstRun", () => firstRun()], ["shortTimes", () => shortTimes()], ["exampleLink", () => exampleLink()], ["uploadLabel", () => uploadLabel()], ["fitResume", () => fitResume()], ["termBar", () => termBar()], ["runControls", () => runControls()], ["toolRow", () => toolRow()], ["checkSlots", () => checkSlots()], ["noticeClose", () => noticeClose()], ["lostContact", () => lostContact()], ["replayLabel", () => replayLabel()], ["tabInk", () => tabInk()], ["overviewBoth", () => overviewBoth()]];
  function scan() {
    {const t = performance.now(); fit(); const c = window.__upScanCost || (window.__upScanCost = {scans: 0}); c.fit = (c.fit || 0) + performance.now() - t;}
    document.querySelectorAll(".lane-identity .header-choices[popover]").forEach(keepRow);
    /* each step is timed to find the slow ones: window.__upScanCost holds total ms per step and the scan count. */
    const cost = window.__upScanCost || (window.__upScanCost = {scans: 0});
    cost.scans++;
    for (const [name, step] of SCAN_STEPS) {const t = performance.now(); step(); cost[name] = (cost[name] || 0) + performance.now() - t;} howTo(); fullNames();
    const dialog = document.querySelector("dialog.explanation-chat");
    if (dialog) {field(dialog); topic(dialog);}
  }
  /*
   * the app folds the action row into an "Actions" menu below 1050px by making it a popover. keep it as the
   * normal row, so the wide layout holds in a narrow window.
   */
  const keepRow = node => {if (node.matches?.(".lane-identity .header-choices[popover]")) node.removeAttribute("popover");};
  new MutationObserver(list => list.forEach(m => keepRow(m.target))).observe(document.documentElement, {attributes: true, subtree: true, attributeFilter: ["popover"]});

  let queued = false;
  /*
   * changes are picked up next frame, or after a short wait if no frame comes (a background tab draws none),
   * so the page is fully dressed even when opened in the background.
   */
  const flush = () => {if (!queued) return; queued = false; scan();};
  const later = () => {if (!queued) {queued = true; requestAnimationFrame(flush); setTimeout(flush, 250);}};
  new MutationObserver(later).observe(document.documentElement, {childList: true, subtree: true});
  /*
   * the app shows and hides some things by flipping "hidden" (Pause and Cancel while a step runs). that adds
   * or removes nothing, so watch it separately.
   */
  /*
   * writing "hidden" again with the same value changes nothing on screen but still arrives as a change (the
   * app used to do it every refresh). only a real flip counts.
   */
  new MutationObserver(list => {if (list.some(m => (m.oldValue !== null) !== m.target.hasAttribute("hidden"))) later();})
    .observe(document.documentElement, {attributes: true, subtree: true, attributeFilter: ["hidden"], attributeOldValue: true});
  addEventListener("portsmith-chat", later);   // the chat turned on or off in Settings
  if (document.readyState !== "loading") scan(); else addEventListener("DOMContentLoaded", scan);

  watchPreviewLook({ h });
}
