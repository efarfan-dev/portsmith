/* Opens a shared evidence panel for Workbench and explanation views. */
import { dialog, el } from "../shared/ui.js";
import { icon } from "../shared/icons.js";

export function evidenceDialog(label, opener, className, glyph, context) {
  const modal = dialog(label, {returnFocus:opener});
  modal.dialog.classList.add("evidence-dialog", className);
  const header = modal.dialog.querySelector(".dialog-heading");
  const title = header.querySelector("h2");
  const identity = el("div", null, "evidence-title");
  identity.append(title);
  if (context) {
    const subtitle = el("p", context);
    subtitle.id = title.id + "-scope";
    modal.dialog.setAttribute("aria-describedby", subtitle.id);
    identity.append(subtitle);
  }
  const badge = el("span", null, "evidence-glyph");
  badge.append(icon(glyph));
  header.prepend(badge, identity);
  const close = header.querySelector(".dialog-close");
  close.setAttribute("aria-label", "Close");
  close.title = "Close";
  close.replaceChildren(icon("close"));
  // A resize can collapse the opener's lane while the evidence window is open.
  const lane = opener?.closest(".branch-shell");
  if (lane) modal.dialog.addEventListener("close", () => {
    if (document.activeElement !== document.body || opener.getClientRects().length) return;
    const picker = document.querySelector('.split-run-picker [aria-controls="' + lane.id + '"]');
    if (picker?.getClientRects().length) picker.focus({preventScroll:true});
  }, {once:true});
  return modal;
}
