/* Mounts navigation and shared page chrome on all app pages. */
import { el, link, notice } from "./ui.js";
import { mountBoardWires } from "./board-wires.js";
import { icon } from "./icons.js";

// A last line of defence. Most failures are caught where they happen and shown next to the
// thing that failed. Anything that slips through used to vanish: the page simply stopped
// updating with nothing on screen. Now it is said out loud, once, in plain words. Messages
// Portsmith wrote itself are shown as they are; a programming error (which would only read as
// jargon) gets a plain sentence, with the detail left in the browser console.
let lastSlip = "";
function slipped(reason) {
  if (!reason || reason.name === "AbortError") return;
  const coded = reason instanceof TypeError || reason instanceof ReferenceError || reason instanceof RangeError || reason instanceof SyntaxError;
  const said = !coded && reason instanceof Error && reason.message
    ? reason.message
    : "Something on this page stopped working. Refresh to carry on; anything already saved is safe.";
  if (said === lastSlip || !document.getElementById("notice")) return;
  lastSlip = said;
  setTimeout(() => { if (lastSlip === said) lastSlip = ""; }, 15000);
  notice(said, true);
}
addEventListener("unhandledrejection", event => slipped(event.reason));
addEventListener("error", event => { if (event.error) slipped(event.error); });

const recentKey = "mc-current-project";
let activeProject;

function saveProjectLocation() {
  if (!activeProject) return;
  const url = new URL(location.href);
  url.searchParams.delete("resume");
  if (url.pathname === "/journey.html") url.searchParams.set("project", activeProject.id);
  const record = JSON.stringify({...activeProject, path:url.pathname + url.search + url.hash});
  for (const area of ["sessionStorage", "localStorage"]) {
    try { window[area].setItem(recentKey, record); } catch { /* Storage is optional. */ }
  }
}

export function rememberProject(id, name) {
  if (!id || !name || (activeProject?.id === id && activeProject.name === name)) return;
  if (!activeProject) {
    addEventListener("pagehide", saveProjectLocation);
    document.addEventListener("visibilitychange", () => { if (document.hidden) saveProjectLocation(); });
    document.addEventListener("click", event => {
      if (event.target.closest?.("a[href]")) saveProjectLocation();
    }, true);
  }
  activeProject = {id, name};
  saveProjectLocation();
}

function mountReturnLink(returnTo) {
  const header = document.querySelector("#projects-header, #connections-header");
  if (!header) return;
  const back = link("", "#");
  back.className = "return-project";
  back.append(icon("arrow"), el("span", "Back to project"));
  header.append(back);
  back.hidden = true;
  let version = 0;
  async function refresh() {
    const current = ++version;
    const candidates = [];
    for (const area of ["sessionStorage", "localStorage"]) {
      try {
        const record = JSON.parse(window[area].getItem(recentKey));
        if (record?.path) candidates.push(record);
      } catch { /* Private browsing may disable storage. */ }
    }
    // A previously open workbench can predate the saved return location.
    if (document.referrer) {
      const from = new URL(document.referrer);
      const id = from.searchParams.get("project") || from.searchParams.get("draft");
      if (id) candidates.unshift({id, path:from.href, name:candidates.find(item => item.id === id)?.name});
    }
    if (returnTo) {
      const url = new URL(returnTo, location.origin);
      let id = url.searchParams.get("project");
      if (!id && url.searchParams.has("journey")) {
        try {
          const journey = await fetch("/api/journey?" + new URLSearchParams({id:url.searchParams.get("journey")}));
          if (journey.ok) id = (await journey.json()).project_id;
        } catch { /* The journey may have been removed. */ }
      }
      if (id) {
        url.searchParams.set("project", id);
        candidates.unshift({id, path:url.href, name:candidates.find(item => item.id === id)?.name});
      }
    }
    for (const record of candidates) {
      try {
        const url = new URL(record.path, location.origin);
        if (url.origin !== location.origin || !["/", "/index.html", "/journey.html", "/workspace.html"].includes(url.pathname)) continue;
        const id = url.searchParams.get("project") || url.searchParams.get("draft");
        if (!id || (record.id && record.id !== id)) continue;
        const endpoint = record.name ? "/api/project-retention" : "/api/project";
        const response = await fetch(endpoint + "?" + new URLSearchParams({id}), {cache:"no-store"});
        if (!response.ok) continue;
        const name = record.name || (await response.json()).project.name;
        if (current !== version) return;
        if (!record.name) {
          try { sessionStorage.setItem(recentKey, JSON.stringify({id,name,path:url.pathname + url.search + url.hash})); } catch {}
        }
        if (url.pathname === "/journey.html") url.searchParams.set("resume", "1");
        back.href = url.href;
        back.title = "Back to project · " + name;
        back.hidden = false;
        return;
      } catch { /* A closed or private workspace can have no recent project. */ }
    }
    if (current === version) back.hidden = true;
  }
  refresh();
  addEventListener("pageshow", event => { if (event.persisted) refresh(); });
  addEventListener("focus", refresh);
  document.addEventListener("project-removed", refresh);
}

function brandHome() {
  const home = link("", "/");
  home.setAttribute("aria-label", "Portsmith home");
  const wordmark = el("img");
  wordmark.src = "/images/portsmith-wordmark.png";
  wordmark.alt = "";
  wordmark.width = 1888;
  wordmark.height = 295;
  home.append(wordmark);
  return home;
}

export function mountShell({ returnTo, mastheadParent } = {}) {
  const rail = el("aside", null, "app-rail");
  const brand = brandHome();
  brand.className = "brand";

  const nav = el("nav");
  nav.setAttribute("aria-label", "Main navigation");
  const destinations = [
    ["rail-create", "New check", "/", "setup"],
    ["rail-projects", "Projects", "/projects.html", "projects"],
    ["rail-settings", "Settings", "/settings.html", "settings"],
  ];
  for (const [image, title, url, section] of destinations) {
    const item = link("", url);
    item.setAttribute("aria-label", title);
    item.append(icon(image), el("span", title, "rail-label"));
    item.dataset.section = section;
    if (section === "settings") item.id = "settings-button";
    nav.append(item);
  }
  // A label stays open while its link or label is hovered, or until Escape.
  for (const item of [brand, ...nav.children]) {
    item.addEventListener("pointerenter", () => item.removeAttribute("data-label-dismissed"));
    item.addEventListener("focus", () => item.removeAttribute("data-label-dismissed"));
  }
  document.addEventListener("keydown", event => {
    if (event.key === "Escape") {
      for (const item of rail.querySelectorAll("a:is(:hover,:focus-visible)")) {
        item.setAttribute("data-label-dismissed", "");
      }
    }
  });
  function markLocation() {
    const section = document.body.dataset.page;
    for (const item of nav.children) {
      if (item.dataset.section === section) item.setAttribute("aria-current", "page");
      else if (section === "workspace" && item.dataset.section === "projects") item.setAttribute("aria-current", "location");
      else item.removeAttribute("aria-current");
    }
    rail.dataset.section = section;
  }
  markLocation();
  if (["projects", "settings"].includes(document.body.dataset.page)) mountReturnLink(returnTo);
  const bottom = el("div", null, "rail-bottom");
  bottom.title = "Local workspace";
  bottom.append(icon("terminal"), el("span", "Local workspace"));
  rail.append(brand, nav, bottom);
  document.querySelector("#app-shell").replaceChildren(rail);
  const main = document.querySelector("main.app-main");
  const header = el("header", null, "product-masthead");
  header.setAttribute("aria-hidden", "true");
  (mastheadParent || main).prepend(header);
  const observer = new IntersectionObserver(([entry]) => {
    brand.classList.toggle("rail-mark-only", !entry.isIntersecting);
  });
  observer.observe(header);
  mountBoardWires(main);
}
