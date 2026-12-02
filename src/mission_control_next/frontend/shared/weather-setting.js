/* Whether the chat shows the weather. To show it, Portsmith asks a public service which city this
   internet connection is in, then asks open-meteo.com for that city's forecast (web_api/weather.py).
   Someone who would rather it did not can turn it off in Settings: then the chat never asks.
   The choice is kept in this browser and starts on. A change made in another tab of this browser
   arrives as a "storage" event, and is passed on here as "portsmith-weather". */
const KEY = "portsmith-weather";

export function weatherOn() {
  try {
    return localStorage.getItem(KEY) !== "off";
  } catch {
    return true;
  }
}

export function setWeatherOn(on) {
  try {
    if (on) localStorage.removeItem(KEY);
    else localStorage.setItem(KEY, "off");
  } catch {}
  dispatchEvent(new Event("portsmith-weather"));
}

addEventListener("storage", (e) => {
  if (e.key === null || e.key === KEY) dispatchEvent(new Event("portsmith-weather"));
});
