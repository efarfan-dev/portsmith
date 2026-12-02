/* Mounts the Settings page and its connection controls. */
import { mountShell } from "../shared/app-shell.js";
import { button, el } from "../shared/ui.js";
import { mountSettingsPage } from "./settings.js";
import { chatOn, setChatOn } from "../shared/chat-setting.js";

/* App · Portsmith chat: on or off, kept in this browser. */
const chatSwitch = document.getElementById("chat-switch");
if (chatSwitch) {
  chatSwitch.checked = chatOn();
  chatSwitch.onchange = () => setChatOn(chatSwitch.checked);
  addEventListener("portsmith-chat", () => {chatSwitch.checked = chatOn();});   // changed in another tab
}

const idPattern=/^[0-9a-f]{32}$/;
const requested=new URLSearchParams(location.search).get("journey");
const previous=document.referrer ? new URL(document.referrer) : null;
const previousId=previous?.searchParams.get("journey");
let destination;
if (previous?.origin===location.origin && previous.pathname==="/journey.html" &&
    idPattern.test(previousId) && (!requested || requested===previousId)) {
  destination=previous.pathname+previous.search;
} else if (idPattern.test(requested)) {
  destination="/journey.html?"+new URLSearchParams({journey:requested});
}
mountShell({ returnTo: destination });

async function loadConnections() {
  try {
    await mountSettingsPage();
  } catch (error) {
    const signals = document.querySelector(".connection-signals");
    signals.hidden = true;
    signals.replaceChildren();
    const host=document.getElementById("connection-settings");
    const recovery=el("section",null,"connection-row");
    const message=el("p",error.message,"connection-message");
    message.setAttribute("role","alert");
    recovery.append(message,button("Retry loading connections",loadConnections,"secondary"));
    host.replaceChildren(recovery);
  }
}
loadConnections();
