/*
 * does the chat show the weather. to show it we ask a public service which city this connection is in,
 * then open-meteo.com for that city's forecast (web_api/weather.py). turn it off in Settings and the
 * chat never asks. kept in this browser, starts on. a change in another tab arrives as a "storage"
 * event and is passed on as "portsmith-weather".
 */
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
