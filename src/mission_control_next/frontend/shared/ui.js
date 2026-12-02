/* Supplies DOM elements, controls, and status helpers for all app pages. */
import { readable, present } from "./readable.js";
export const $ = (selector) => document.querySelector(selector);
export function el(tag, text, cls) {
  const node = document.createElement(tag);
  if (text !== undefined && text !== null) node.textContent = String(text);
  if (cls) node.className = cls;
  return node;
}
export function clear(node) {
  node.replaceChildren();
  return node;
}
export function json(value) {
  return readable(value);
}
export function details(title, node) {
  const box = el("details");
  if (!node?.textContent?.trim() && !node?.children?.length) box.hidden = true;
  box.append(el("summary", title), node);
  return box;
}
export function link(text, url) {
  const a = el("a", text);
  a.href = url;
  return a;
}
/* How long a confirmation stays before it leaves on its own. */
export const NOTICE_SECONDS = 5;
let noticeTimer = 0;
export function notice(message, error = false, { keep = error } = {}) {
  const box = $("#notice");
  clearTimeout(noticeTimer);
  box.classList.remove("notice-leaving");
  box.hidden = false;
  box.classList.toggle("error", error);
  // A failure interrupts (screen readers announce it at once); a confirmation waits its turn.
  box.setAttribute("role", error ? "alert" : "status");
  box.setAttribute("aria-live", error ? "assertive" : "polite");
  box.textContent = message;
  /* A confirmation leaves after a few seconds, but not while the pointer or the keyboard is on it,
     so it can be read to the end. A failure, or a warning given `keep`, stays until it is closed
     or replaced. It fades out, unless the computer asks for reduced motion. */
  if (!keep) {
    const leave = () => {
      if (box.hidden || box.textContent !== message) return;
      if (box.matches(":hover, :focus-within")) {
        noticeTimer = setTimeout(leave, 1000);
        return;
      }
      if (!window.matchMedia("(prefers-reduced-motion: no-preference)").matches) {
        box.hidden = true;
        return;
      }
      box.classList.add("notice-leaving");
      noticeTimer = setTimeout(() => {
        box.classList.remove("notice-leaving");
        if (box.textContent === message) box.hidden = true;
      }, 220);
    };
    noticeTimer = setTimeout(leave, NOTICE_SECONDS * 1000);
  }
  // A recovered background read must not erase a newer user-facing message.
  return () => {
    if (box.textContent === message) box.hidden = true;
  };
}
const pendingDialogFocus = new WeakMap();
export async function run(button, fn) {
  if (button?.getAttribute("aria-busy") === "true") return;
  if (button) {
    button.disabled = true;
    button.setAttribute("aria-busy", "true");
  }
  try {
    return await fn(button);
  } catch (error) {
    const body = button?.closest("dialog")?.querySelector(".dialog-body");
    if (body) {
      let box = body.querySelector(".action-error");
      if (!box) {
        box = el("p", null, "action-error error");
        box.setAttribute("role", "alert");
        body.append(box);
      }
      box.textContent = error.message;
      box.scrollIntoView({ block: "nearest" });
    } else notice(error.message, true);
    return null;
  } finally {
    if (button) {
      button.disabled = false;
      button.removeAttribute("aria-busy");
      const previous = pendingDialogFocus.get(button);
      pendingDialogFocus.delete(button);
      const modal = document.querySelector("dialog[open]");
      if (
        previous &&
        document.activeElement === previous &&
        button.isConnected &&
        (!modal || modal.contains(button))
      )
        button.focus({ preventScroll: true });
    }
  }
}
export function button(text, fn, cls = "secondary") {
  const b = el("button", text, cls);
  b.type = "button";
  b.onclick = () => run(b, fn);
  return b;
}
let dialogSequence = 0;
export function dialog(title, { returnFocus = document.activeElement, layout } = {}) {
  const d = el("dialog", null, "mc-dialog");
  if (layout) {
    d.classList.add("utility-dialog");
    d.dataset.layout = layout;
  }
  const lane = returnFocus?.closest?.(".branch-shell, dialog[data-lane]");
  if (lane) d.dataset.lane = lane.dataset.lane || (lane.id === "claude-shell" ? "comparison" : "primary");
  let closing = false;
  function dismiss() {
    if (!d.open || closing) return;
    if (!d.animate || document.hidden || !window.matchMedia("(prefers-reduced-motion: no-preference)").matches) {
      d.close();
      return;
    }
    closing = true;
    d.setAttribute("data-closing", "");
    const animation = d.animate([{opacity:1, transform:"translateY(0)"}, {opacity:0, transform:"translateY(4px)"}],
      {duration:110, easing:"ease-in", fill:"forwards"});
    // A backgrounded WebKit view may suspend the animation before it finishes.
    const fallback = setTimeout(finish, 160);
    function finish() {
      clearTimeout(fallback);
      if (d.open) d.close();
    }
    animation.finished.then(finish, finish);
  }
  d.addEventListener("cancel", event => { event.preventDefault(); dismiss(); });
  d.setAttribute("role", "dialog");
  d.setAttribute("aria-modal", "true");
  const heading = el("div", null, "dialog-heading");
  heading.append(
    el("h2", title),
    button("Close", dismiss, "quiet dialog-close"),
  );
  const body = el("div", null, "dialog-body");
  const id = "dialog-heading-" + ++dialogSequence;
  heading.firstChild.id = id;
  d.setAttribute("aria-labelledby", id);
  d.append(heading, body);
  document.body.append(d);
  d.addEventListener(
    "close",
    () => {
      d.remove();
      const activeDialog = Array.from(document.querySelectorAll("dialog[open]")).at(-1);
      if (
        returnFocus?.isConnected &&
        (!activeDialog || activeDialog.contains(returnFocus))
      ) {
        if (returnFocus.disabled)
          pendingDialogFocus.set(returnFocus, document.activeElement);
        else returnFocus.focus({ preventScroll: true });
      }
    },
    { once: true },
  );
  d.showModal();
  return { dialog: d, body, dismiss };
}
export function platforms(select, values, chosen) {
  clear(select);
  select.append(new Option("Select OS + CPU", ""));
  for (const [id, p] of Object.entries(values))
    select.append(
      new Option(
        `${({ macos: "macOS", linux: "Linux", windows: "Windows" })[p.os] || p.os} · ${p.cpu === "arm64" ? "ARM64" : p.cpu === "x86_64" ? "Intel / AMD 64-bit" : p.cpu}`,
        id,
      ),
    );
  if (chosen) select.value = chosen;
}
export function actorInput(body) {
  const label = el("label", "Your name (saved with this decision)");
  const input = el("input");
  input.placeholder = "Your name";
  input.required = true;
  label.append(input);
  body.append(label);
  return input;
}
export function approvalInput(body, text) {
  const label = el("label", null, "inline");
  const input = el("input");
  input.type = "checkbox";
  label.append(input, el("span", text));
  body.append(label);
  return input;
}
export function stat(label, value) {
  const box = el("div", null, "stat");
  box.append(el("small", label), el("strong", value ?? "Not recorded"));
  return box;
}
