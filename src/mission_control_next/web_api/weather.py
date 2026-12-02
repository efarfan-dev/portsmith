"""Weather for the chat's side panel.

This is the one place where Portsmith contacts the internet on its own, so what it sends is kept
small and written down here:

* Where. If `weather.json` in the workspace's private folder names a place
  ({"name", "latitude", "longitude", "unit"}), that place is used and nothing is looked up.
  Otherwise the place is found from the internet connection, to city level, by asking a public
  lookup service where this connection is. The answer is remembered for a day.
* What. One request to open-meteo.com (free, no account) with the place's coordinates rounded to
  two decimals, at most once every ten minutes.

Nothing about the user or their projects is sent to either service: the lookup request has no
content at all, and the forecast request carries only the rounded coordinates and the units.
Setting the environment variable PORTSMITH_WEATHER=off stops both requests. So does turning Weather
off in Settings: that browser's chat then never asks (frontend/shared/weather-setting.js).
"""

import json
import os
import subprocess
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Optional

from mission_control_next.storage.host_files import protect

LOOKUPS = ("https://ipapi.co/json/", "https://get.geojs.io/v1/ip/geo.json")
FORECAST = "https://api.open-meteo.com/v1/forecast?"
FAHRENHEIT = {"US", "BS", "KY", "LR", "PW", "FM", "MH"}
REMEMBER_PLACE_SECONDS = 86400
REMEMBER_SKY_SECONDS = 600
SKY = {
    0: ("clear", "Clear"),
    1: ("clear", "Mostly clear"),
    2: ("cloud", "Partly cloudy"),
    3: ("cloud", "Overcast"),
    45: ("fog", "Fog"),
    48: ("fog", "Freezing fog"),
    51: ("rain", "Light drizzle"),
    53: ("rain", "Drizzle"),
    55: ("rain", "Heavy drizzle"),
    56: ("rain", "Freezing drizzle"),
    57: ("rain", "Freezing drizzle"),
    61: ("rain", "Light rain"),
    63: ("rain", "Rain"),
    65: ("rain", "Heavy rain"),
    66: ("rain", "Freezing rain"),
    67: ("rain", "Freezing rain"),
    71: ("snow", "Light snow"),
    73: ("snow", "Snow"),
    75: ("snow", "Heavy snow"),
    77: ("snow", "Snow grains"),
    80: ("rain", "Light showers"),
    81: ("rain", "Showers"),
    82: ("rain", "Heavy showers"),
    85: ("snow", "Snow showers"),
    86: ("snow", "Heavy snow showers"),
    95: ("storm", "Thunderstorm"),
    96: ("storm", "Thunderstorm, hail"),
    99: ("storm", "Thunderstorm, hail"),
}
_sky: dict[str, Any] = {"at": 0.0, "key": None, "data": None}


def switched_off() -> bool:
    """Read the environment switch that disables the chat's weather display."""
    return os.environ.get("PORTSMITH_WEATHER", "").strip().lower() in ("off", "0", "no", "false")


def place_file(workspace: Path) -> Path:
    """Locate the workspace's retained weather location."""
    return Path(workspace).resolve() / ".local" / "weather.json"


def _fetch(url: str, seconds: float) -> Any:
    request = urllib.request.Request(url, headers={"User-Agent": "portsmith"})
    with urllib.request.urlopen(request, timeout=seconds) as response:
        return json.load(response)


def locate() -> Optional[dict[str, Any]]:
    """City-level place for this connection, or None."""
    for url in LOOKUPS:
        try:
            found = _fetch(url, 6)
            name, country = str(found["city"])[:60], str(found.get("country_code") or "")
            if not name:
                continue
            return dict(
                name=name,
                latitude=round(float(found["latitude"]), 2),
                longitude=round(float(found["longitude"]), 2),
                unit="F" if country in FAHRENHEIT else "C",
                found_at=time.time(),
            )
        except (OSError, ValueError, KeyError, TypeError):
            continue
    return None


def place(workspace: Path) -> Optional[dict[str, Any]]:
    """Load the location used for the chat forecast, reusing the saved location when available."""
    file = place_file(workspace)
    saved: Optional[dict[str, Any]] = None
    try:
        saved = json.loads(file.read_text(encoding="utf-8"))
        float(saved["latitude"])  # type: ignore[index]
        float(saved["longitude"])  # type: ignore[index]
        str(saved["name"])  # type: ignore[index]
    except (OSError, ValueError, KeyError, TypeError):
        saved = None
    # A place the user set by hand has no "found_at" and is never replaced.
    if saved and ("found_at" not in saved or time.time() - float(saved["found_at"]) < REMEMBER_PLACE_SECONDS):
        return saved
    found = locate()
    if found:
        try:
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text(json.dumps(found), encoding="utf-8")
            protect(file)
        except (OSError, subprocess.SubprocessError, KeyError, ValueError):
            # Remembering the place is a convenience. On Windows the file is made private by a
            # system tool, which can fail in its own ways; none of them may cost the weather.
            pass
        return found
    return saved  # an older found place is better than none when the lookup fails


def now(workspace: Path) -> dict[str, Any]:
    """What the chat's weather panel shows. Never raises: no weather is not a fault."""
    if switched_off():
        return {"set": False, "off": True}
    spot = place(workspace)
    if not spot:
        return {"set": False}
    name, lat, lon = str(spot["name"])[:60], round(float(spot["latitude"]), 2), round(float(spot["longitude"]), 2)
    imperial = spot.get("unit") == "F"
    key = (name, lat, lon, imperial)
    if _sky["data"] and _sky["key"] == key and time.time() - _sky["at"] < REMEMBER_SKY_SECONDS:
        return dict(_sky["data"])
    query = urllib.parse.urlencode(
        dict(
            latitude=lat,
            longitude=lon,
            current="temperature_2m,apparent_temperature,weather_code,wind_speed_10m",
            daily="temperature_2m_max,temperature_2m_min",
            forecast_days=1,
            timezone="auto",
            temperature_unit="fahrenheit" if imperial else "celsius",
            wind_speed_unit="mph" if imperial else "kmh",
        )
    )
    try:
        raw = _fetch(FORECAST + query, 8)
        current, day = raw["current"], raw["daily"]
        kind, label = SKY.get(int(current["weather_code"]), ("cloud", "Unsettled"))
        data = dict(
            set=True,
            name=name,
            temp=current["temperature_2m"],
            feels=current["apparent_temperature"],
            wind=current["wind_speed_10m"],
            wind_unit="MPH" if imperial else "KM/H",
            high=day["temperature_2m_max"][0],
            low=day["temperature_2m_min"][0],
            kind=kind,
            label=label,
        )
    except (OSError, ValueError, KeyError, TypeError, IndexError):
        return {"set": True, "name": name, "error": True}
    _sky.update(at=time.time(), key=key, data=data)
    return dict(data)
