/* Shows the local RAM reading on Workbench and in the shared usage dialog. */
import { get } from "./api-client.js";
import { icon } from "./icons.js";
import { el } from "./ui.js";

const format = new Intl.NumberFormat(undefined, {maximumFractionDigits:2});
let reading = null, pending = null, state = "idle", confirmationTimer;

function display(control) {
  const failed = state === "failed", busy = state === "scanning";
  const cell = control.closest(".local-ram");
  const description = failed ? (reading ? "Refresh failed. Last reading "+reading+". " : "RAM unavailable. ")+"Retry scan."
    : busy ? "Reading installed RAM on this computer." : reading ? reading+" installed on this computer. Scan again." : "Scan installed RAM on this computer.";
  cell.querySelector(".ram-value").textContent = reading || "—";
  cell.querySelector(".ram-qualifier").textContent = failed ? (reading ? "Last reading" : "Unavailable") : reading ? "Installed" : "";
  control.title = description;
  control.setAttribute("aria-label","RAM scanner. " + description);
  control.setAttribute("aria-busy",String(busy));
  control.setAttribute("aria-disabled",String(busy));
  control.dataset.state = state;
  control.toggleAttribute("data-has-reading",Boolean(reading));
  control.toggleAttribute("data-confirmed",state === "confirmed");
}

function render() {
  document.querySelectorAll(".ram-refresh").forEach(display);
}

function scanHost(control) {
  if (pending) return pending;
  clearTimeout(confirmationTimer);
  state = "scanning";
  const status = control?.closest(".local-ram")?.querySelector(".ram-status");
  if (status) status.textContent = "Reading installed RAM.";
  render();
  const controller = new AbortController();
  const timeout = setTimeout(()=>controller.abort(),10000);
  pending = get("/api/system-info?detect=true",{signal:controller.signal}).then(data => {
    if (!data.detected || !Number.isFinite(data.installed_GiB) || data.installed_GiB <= 0) {
      throw new Error("Installed memory unavailable");
    }
    reading = format.format(data.installed_GiB) + " GiB";
    state = control ? "confirmed" : "ready";
    if (status) status.textContent = reading+" installed on this computer.";
  }).catch(() => {
    state = "failed";
    if (status) status.textContent = reading ? "Refresh failed. Showing the last reading." : "Could not read RAM. Retry the scan.";
  }).finally(() => {
    clearTimeout(timeout);
    pending = null;
    render();
    if (state === "confirmed") confirmationTimer = setTimeout(() => { state = "ready"; render(); },1800);
  });
  return pending;
}

export function mountRamScanner(cell) {
  const control = el("button",null,"ram-refresh");
  control.type = "button";
  const mark = el("span",null,"ram-scan-mark");
  mark.append(icon("refresh"),icon("check"));
  const sample = el("span",null,"ram-sample");
  sample.append(el("span",null,"ram-value"),el("small",null,"ram-qualifier"));
  control.append(mark);
  control.onclick = () => scanHost(control);
  const label = el("dt","RAM scanner");
  label.prepend(icon("memory"));
  label.append(control);
  const row = el("dd"), status = el("span",null,"ram-status");
  status.setAttribute("role","status");
  row.append(sample,status);
  cell.classList.add("local-ram");
  cell.append(label,row);
  if (state === "idle") scanHost();
  display(control);
}
