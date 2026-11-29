/* Shows the selected original and target platforms in Workbench and Workspace. */
import { el } from "./ui.js";

export function renderPlatformRoute(host, original, target) {
  original = original || "Unspecified";
  target = target || "Unspecified";
  if (host.dataset.original === original && host.dataset.target === target) return;
  host.dataset.original = original;
  host.dataset.target = target;
  const endpoints = [["Original", original], ["Target", target]].map(([label, value]) => {
    const endpoint = el("span", null, "platform-endpoint");
    endpoint.append(el("small", label), el("strong", value));
    return endpoint;
  });
  const bus = el("span", null, "route-bus");
  bus.setAttribute("aria-hidden", "true");
  bus.append(el("i", null, "route-signal"));
  host.replaceChildren(endpoints[0], bus, endpoints[1]);
}
