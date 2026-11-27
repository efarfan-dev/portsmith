"""Serve the real Portsmith app with an Original / Upgraded switch.

Every request is relayed to the running Portsmith backend, so the app works
exactly as usual. HTML pages get one extra stylesheet and two scripts from
design-previews/upgrade/. With the switch on Original, those files do nothing.
Nothing in src/ is changed, and nothing leaves the loopback interface.

    .venv/bin/python design-previews/app_proxy.py --port 57075 --app 56934
"""

import argparse
import http.client
import json
import mimetypes
import re
import sys
import time
import urllib.parse
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import serve  # noqa: E402  (speech rendering and the loopback checks)

# The look is part of the app now. The relay reads the same files, for the "not running" page
# and to tell an open page when one of them has changed.
UPGRADE = Path(__file__).resolve().parents[1] / "src" / "mission_control_next" / "frontend" / "look"
# The overlay script blocks the first paint (blocking="render"), so a page is first shown
# already dressed; that keeps page-to-page crossfades clean instead of popping pieces in late.
INJECT = (
    b'<script src="/__up/flag.js"></script>'
    b'<link rel="stylesheet" href="/__up/wide.css?p=%s">'
    b'<link rel="stylesheet" href="/__up/upgrades.css">'
    b'<link rel="modulepreload" href="/__up/cpu3d.js">'
    b'<link rel="modulepreload" href="/__up/matrix.js">'
    b'<script type="module" src="/__up/upgrades.js" blocking="render"></script>'
)
WIDE = re.compile(r"@media\s*\(\s*min-width\s*:\s*1280px\s*\)\s*\{")
LINK = re.compile(r'<link[^>]+rel="stylesheet"[^>]+href="([^"]+)"|<link[^>]+href="([^"]+)"[^>]+rel="stylesheet"')
_wide_cache = {}

# Weather for the chat's side panel.
# Where: if weather.json in the private data folder (see serve.DEV_DATA) names a place ({"name", "latitude", "longitude", "unit"}) that is
# used. Otherwise the place is found from the internet connection, to city level, by asking a
# public lookup service where this connection is; the answer is remembered for a day.
# What: one request to open-meteo.com (free, no account) with the place's coordinates rounded to
# two decimals, at most once every ten minutes.
# Nothing about the user or the project is sent to either service beyond the connection itself.
PLACE = serve.DEV_DATA / "weather.json"
LOOKUPS = ("https://ipapi.co/json/", "https://get.geojs.io/v1/ip/geo.json")
FAHRENHEIT = {"US", "BS", "KY", "LR", "PW", "FM", "MH"}


def locate():
    """City-level place for this connection, or None."""
    for url in LOOKUPS:
        try:
            request = urllib.request.Request(url, headers={"User-Agent": "portsmith-preview"})
            with urllib.request.urlopen(request, timeout=6) as response:
                found = json.load(response)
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


def place():
    saved = None
    try:
        saved = json.loads(PLACE.read_text())
        float(saved["latitude"])
        float(saved["longitude"])
        str(saved["name"])
    except (OSError, ValueError, KeyError, TypeError):
        saved = None
    # A place the user set by hand has no "found_at" and is never replaced.
    if saved and ("found_at" not in saved or time.time() - float(saved["found_at"]) < 86400):
        return saved
    found = locate()
    if found:
        try:
            PLACE.parent.mkdir(parents=True, exist_ok=True)
            PLACE.write_text(json.dumps(found))
        except OSError:
            pass
        return found
    return saved  # an older found place is better than none when the lookup fails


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
_sky = {"at": 0.0, "key": None, "data": None}


def weather():
    spot = place()
    if not spot:
        return {"set": False}
    name, lat, lon = str(spot["name"])[:60], round(float(spot["latitude"]), 2), round(float(spot["longitude"]), 2)
    imperial = spot.get("unit") == "F"
    key = (name, lat, lon, imperial)
    if _sky["data"] and _sky["key"] == key and time.time() - _sky["at"] < 600:
        return _sky["data"]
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
        with urllib.request.urlopen("https://api.open-meteo.com/v1/forecast?" + query, timeout=8) as response:
            raw = json.load(response)
        now, day = raw["current"], raw["daily"]
        kind, label = SKY.get(int(now["weather_code"]), ("cloud", "Unsettled"))
        data = dict(
            set=True,
            name=name,
            temp=now["temperature_2m"],
            feels=now["apparent_temperature"],
            wind=now["wind_speed_10m"],
            wind_unit="MPH" if imperial else "KM/H",
            high=day["temperature_2m_max"][0],
            low=day["temperature_2m_min"][0],
            kind=kind,
            label=label,
        )
    except (OSError, ValueError, KeyError, TypeError, IndexError):
        return {"set": True, "name": name, "error": True}
    _sky.update(at=time.time(), key=key, data=data)
    return data


# Replays: how a run looked at an earlier point in its own history, for looking at states that
# are otherwise gone (a failed check, a clang error) without running anything. The snapshots are
# rebuilt from the run's recorded history into replays/<name>.json in the private data folder (never in git).
# A page opened with ?replay=<name> gets that snapshot in place of the run's current state, and
# its actions are refused here, so nothing can be triggered from a replay.
REPLAYS = serve.DEV_DATA / "replays"
REPLAY = re.compile(r"[?&]replay=([a-z0-9-]{1,40})(?:&|$)")


def replay(headers):
    """The snapshot named by the page that made this request, or None."""
    found = REPLAY.search(headers.get("Referer") or "")
    if not found:
        return None
    target = (REPLAYS / (found.group(1) + ".json")).resolve()
    if REPLAYS not in target.parents or not target.is_file():
        return None
    try:
        return json.loads(target.read_text())
    except (OSError, ValueError):
        return None


# Shown when a page is opened while the app is not running. It tries again every four seconds, so
# the real page appears by itself once the app is back.
STOPPED = (
    b'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta http-equiv="refresh" content="4">'
    b'<meta name="viewport" content="width=device-width, initial-scale=1"><title>Portsmith is not running</title>'
    b'<link rel="stylesheet" href="/__up/stopped.css"></head><body><main><h1>Portsmith is not running</h1>'
    b"<p>The page cannot reach the app on this computer. Start Portsmith again; this page keeps trying and will open by itself.</p>"
    b'<p class="quiet">Nothing you saved is affected.</p></main></body></html>'
)
PASS_REQUEST = ("Content-Type", "X-Mission-Control-Session", "Accept", "Range", "If-None-Match")
PASS_RESPONSE = (
    "Content-Type",
    "Content-Disposition",
    "Content-Security-Policy",
    "X-Content-Type-Options",
    "Content-Range",
    "Accept-Ranges",
    "ETag",
)


class Handler(serve.Handler):
    def _app(self, body=None):
        connection = http.client.HTTPConnection("127.0.0.1", self.server.app_port, timeout=120)
        headers = {"Host": "127.0.0.1:%d" % self.server.app_port}
        for name in PASS_REQUEST:
            if self.headers.get(name):
                headers[name] = self.headers[name]
        try:
            connection.request(self.command, self.path, body=body, headers=headers)
            response = connection.getresponse()
            data = response.read()
        except TimeoutError:
            # The app is there but took longer than this relay waits. Say that, not "not running".
            return self._send(
                504,
                json.dumps(
                    {
                        "error": "TimedOut",
                        "message": "Portsmith took too long to answer. It may still be working: refresh to check the saved status before trying again.",
                    }
                ).encode(),
                "application/json; charset=utf-8",
            )
        except OSError:
            # A page being opened gets a small page that says so and tries again by itself; data
            # requests get the app's own JSON shape so the open page can show the sentence,
            # rather than reporting an "unreadable" reply.
            if (
                self.command in ("GET", "HEAD")
                and not self.path.startswith("/api/")
                and "text/html" in (self.headers.get("Accept") or "")
            ):
                return self._send(502, STOPPED, "text/html; charset=utf-8")
            return self._send(
                502,
                json.dumps(
                    {
                        "error": "NotRunning",
                        "message": "Cannot reach Portsmith. Check that the local app is running, then try again.",
                    }
                ).encode(),
                "application/json; charset=utf-8",
            )
        finally:
            connection.close()
        kind = response.getheader("Content-Type", "application/octet-stream")
        if kind.startswith("text/html") and b"<head>" in data:
            page = urllib.parse.quote(self.path.split("?", 1)[0], safe="/").encode()
            # The app carries the look itself; the relay only marks the page as a preview, which
            # switches on the preview-only extras (reload on change). An older build that does
            # not carry the look still gets it added here.
            marker = b'<meta name="portsmith-preview" content="relay">'
            if b"/__up/upgrades.js" in data:
                data = data.replace(b"<head>", b"<head>" + marker, 1)
            else:
                data = data.replace(b"<head>", b"<head>" + marker + INJECT % page, 1)
        extra = {name: response.getheader(name) for name in PASS_RESPONSE[1:] if response.getheader(name)}
        self._send(response.status, data, kind, extra)

    def _fetch(self, path):
        connection = http.client.HTTPConnection("127.0.0.1", self.server.app_port, timeout=30)
        try:
            connection.request("GET", path, headers={"Host": "127.0.0.1:%d" % self.server.app_port})
            response = connection.getresponse()
            return response.read().decode("utf-8", "replace") if response.status == 200 else ""
        except OSError:
            return ""
        finally:
            connection.close()

    def _wide(self, page):
        """The app's own wide-screen rules (its min-width:1280px blocks) for one page,
        re-issued without the width condition so the side panel layout holds at any width.
        Scoped to Upgraded and Clean; Original is untouched."""
        key = (self.server.app_port, page)
        if key not in _wide_cache:
            out = []
            for a, b in LINK.findall(self._fetch(page)):
                href = a or b
                if not href.startswith("/") or href.startswith("/__up/"):
                    continue
                css, i = self._fetch(href), 0
                while True:
                    m = WIDE.search(css, i)
                    if not m:
                        break
                    j, depth = m.end(), 1
                    while depth and j < len(css):
                        depth += {"{": 1, "}": -1}.get(css[j], 0)
                        j += 1
                    out.append("/* %s */\n%s" % (href, css[m.end() : j - 1]))
                    i = j
            _wide_cache[key] = 'html[data-upgrades="on"] {\n%s\n}\n' % "\n".join(out)
        return _wide_cache[key]

    def do_GET(self):
        if not self._trusted():
            return
        path = self.path.split("?", 1)[0]
        if path == "/__up/wide.css":
            page = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query).get("p", ["/"])[0]
            if not re.fullmatch(r"/[A-Za-z0-9._/-]*", page) or ".." in page:
                return self._send(400, b"Bad page", "text/plain")
            return self._send(200, self._wide(page).encode(), "text/css; charset=utf-8")
        if path == "/api/library" and "fresh=1" in (self.headers.get("Referer") or ""):
            # Preview only: a page opened with ?fresh=1 is shown as a first-time visitor would see
            # it, with nothing saved, drafted or run. The request never reaches the app, and
            # nothing in the workspace is touched.
            return self._send(200, b'{"projects": [], "drafts": [], "history": []}', "application/json")
        if path == "/api/journey":
            snapshot = replay(self.headers)
            asked = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query).get("id", [""])[0]
            if snapshot and snapshot.get("id") == asked:
                return self._send(200, json.dumps(snapshot).encode(), "application/json; charset=utf-8")
        if path == "/__up/stamp":
            # The open page asks every few seconds whether the look's files changed. It used to
            # download all three files each time (about 700 KB); this answers in a few bytes.
            parts = []
            for name in ("upgrades.js", "upgrades.css", "chat3d.js"):
                try:
                    info = (UPGRADE / name).stat()
                    parts.append("%s:%d:%d" % (name, info.st_size, info.st_mtime_ns))
                except OSError:
                    parts.append(name + ":missing")
            return self._send(200, "|".join(parts).encode(), "text/plain; charset=utf-8")
        if path == "/__up/weather":
            return self._send(200, json.dumps(weather()).encode(), "application/json")
        if path.startswith("/__up/"):
            target = (UPGRADE / path[6:]).resolve()
            if UPGRADE not in target.parents or not target.is_file():
                return self._app()  # the app builds some of the look's files itself (wide-<page>.css)
            kind = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
            if target.suffix == ".js":
                kind = "text/javascript"
            return self._send(200, target.read_bytes(), kind + "; charset=utf-8")
        if path == "/tts/voices":
            return super().do_GET()
        self._app()

    def do_POST(self):
        if not self._trusted():
            return
        path = self.path.split("?", 1)[0]
        if path == "/tts":
            return super().do_POST()
        if replay(self.headers) is not None:
            return self._send(
                409,
                json.dumps(
                    {
                        "error": "Replay",
                        "message": "This page replays an earlier state of the run, so its actions are switched off.",
                    }
                ).encode(),
                "application/json; charset=utf-8",
            )
        length = int(self.headers.get("Content-Length") or 0)
        if length > 256 * 1024 * 1024:
            return self._send(413, b"Too large", "text/plain")
        self._app(self.rfile.read(length))


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--port", type=int, default=57075)
    cli.add_argument("--app", type=int, default=56934, help="Port of the running Portsmith backend")
    args = cli.parse_args()
    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    server.port, server.app_port = args.port, args.app
    print("Portsmith with upgrades on http://127.0.0.1:%d/" % args.port, flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
