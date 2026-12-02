/* Mounts the Settings page and its connection controls. */
import { mountShell } from "../shared/app-shell.js";
import { button, el } from "../shared/ui.js";
import { mountSettingsPage } from "./settings.js";
import { animationOn, chatOn, setAnimationOn, setChatOn } from "../shared/chat-setting.js";
import { setWeatherOn, weatherOn } from "../shared/weather-setting.js";
import { backgroundOn, setBackgroundOn } from "../shared/background-setting.js";

/* App: the chat, its animation, its weather and the background behind every page, each on or off,
   kept in this browser. The animation matters only while the chat is on, and the weather only while
   the animation is on (it is drawn in the scene), so a switch that would change nothing is greyed out. */
const chatSwitch = document.getElementById("chat-switch");
const animationSwitch = document.getElementById("animation-switch");
const weatherSwitch = document.getElementById("weather-switch");
const backgroundSwitch = document.getElementById("background-switch");
function showSwitches() {
  if (chatSwitch) chatSwitch.checked = chatOn();
  if (backgroundSwitch) backgroundSwitch.checked = backgroundOn();
  if (animationSwitch) {
    animationSwitch.checked = animationOn();
    animationSwitch.disabled = !chatOn();
  }
  if (weatherSwitch) {
    weatherSwitch.checked = weatherOn();
    weatherSwitch.disabled = !chatOn() || !animationOn();
  }
}
if (chatSwitch) chatSwitch.onchange = () => setChatOn(chatSwitch.checked);
if (animationSwitch) animationSwitch.onchange = () => setAnimationOn(animationSwitch.checked);
if (weatherSwitch) weatherSwitch.onchange = () => setWeatherOn(weatherSwitch.checked);
if (backgroundSwitch) backgroundSwitch.onchange = () => setBackgroundOn(backgroundSwitch.checked);
showSwitches();
addEventListener("portsmith-chat", showSwitches);   // changed here, or in another tab
addEventListener("portsmith-weather", showSwitches);
addEventListener("portsmith-background", showSwitches);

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
