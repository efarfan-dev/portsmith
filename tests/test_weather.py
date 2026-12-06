"""The chat's weather: the one thing Portsmith asks the internet for on its own.

Nothing here touches the internet. The two outside services are replaced by a stand-in that
records every address asked for, so the tests can say exactly what would have been sent: the
place lookup carries nothing, the forecast carries only rounded coordinates and units, a place
set by hand is never looked up, and the off switch sends nothing at all.
"""

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from mission_control_next.web_api import weather

LOOKUP = {"city": "Lisbon", "country_code": "PT", "latitude": 38.71667, "longitude": -9.13333}
FORECAST = {
    "current": {"temperature_2m": 18.4, "apparent_temperature": 17.9, "weather_code": 2, "wind_speed_10m": 11.0},
    "daily": {"temperature_2m_max": [21.0], "temperature_2m_min": [14.2]},
}


class Internet:
    """Stands in for the two services; `asked` is every address Portsmith would have contacted."""

    def __init__(self, lookup=LOOKUP, forecast=FORECAST):
        self.lookup, self.forecast, self.asked = lookup, forecast, []

    def __call__(self, url, seconds):
        self.asked.append(url)
        answer = self.forecast if url.startswith(weather.FORECAST) else self.lookup
        if isinstance(answer, Exception):
            raise answer
        return answer


class Weather(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.workspace = Path(folder.name)
        weather._sky.update(at=0.0, key=None, data=None)
        clean = patch.dict(os.environ, {"PORTSMITH_WEATHER": ""})
        clean.start()
        self.addCleanup(clean.stop)

    def ask(self, internet):
        with patch.object(weather, "_fetch", internet):
            return weather.now(self.workspace)

    def test_the_city_comes_from_the_connection_and_the_forecast_from_its_coordinates(self):
        internet = Internet()
        shown = self.ask(internet)
        self.assertEqual(
            (shown["name"], shown["temp"], shown["label"], shown["wind_unit"]),
            ("Lisbon", 18.4, "Partly cloudy", "KM/H"),
        )
        lookup, forecast = internet.asked
        self.assertEqual(lookup, weather.LOOKUPS[0], "the lookup is a bare address: nothing is sent with it")
        sent = dict(pair.split("=") for pair in forecast.split("?", 1)[1].split("&"))
        self.assertEqual(
            (sent["latitude"], sent["longitude"]), ("38.72", "-9.13"), "coordinates rounded to two decimals"
        )
        self.assertEqual(
            set(sent),
            {
                "latitude",
                "longitude",
                "current",
                "daily",
                "forecast_days",
                "timezone",
                "temperature_unit",
                "wind_speed_unit",
            },
            "the forecast request carries the place and the units, and nothing else",
        )

    def test_the_place_is_remembered_for_a_day_and_the_sky_for_ten_minutes(self):
        internet = Internet()
        self.ask(internet)
        self.ask(internet)
        self.assertEqual(len(internet.asked), 2, "asked again at once, nothing more is sent")
        weather._sky["at"] -= weather.REMEMBER_SKY_SECONDS + 1
        self.ask(internet)
        self.assertEqual(len(internet.asked), 3)
        self.assertTrue(internet.asked[2].startswith(weather.FORECAST), "a new forecast, but no new place lookup")

    def test_a_place_set_by_hand_is_never_looked_up(self):
        file = weather.place_file(self.workspace)
        file.parent.mkdir(parents=True)
        file.write_text(json.dumps({"name": "Oslo", "latitude": 59.91, "longitude": 10.75, "unit": "C"}))
        internet = Internet()
        shown = self.ask(internet)
        self.assertEqual(shown["name"], "Oslo")
        self.assertEqual(len(internet.asked), 1)
        self.assertTrue(internet.asked[0].startswith(weather.FORECAST))

    def test_fahrenheit_where_people_use_it(self):
        internet = Internet(lookup={"city": "Austin", "country_code": "US", "latitude": 30.27, "longitude": -97.74})
        shown = self.ask(internet)
        self.assertEqual(shown["wind_unit"], "MPH")
        self.assertIn("temperature_unit=fahrenheit", internet.asked[1])

    def test_switched_off_it_contacts_nothing(self):
        internet = Internet()
        with patch.dict(os.environ, {"PORTSMITH_WEATHER": "off"}):
            shown = self.ask(internet)
        self.assertEqual(shown, {"set": False, "off": True})
        self.assertEqual(internet.asked, [])

    def test_no_connection_is_not_a_fault(self):
        self.assertEqual(self.ask(Internet(lookup=OSError("offline"))), {"set": False})
        shown = self.ask(Internet(forecast=OSError("offline")))
        self.assertEqual(shown, {"set": True, "name": "Lisbon", "error": True})

    def test_the_remembered_place_is_private_to_the_user(self):
        self.ask(Internet())
        file = weather.place_file(self.workspace)
        self.assertEqual(json.loads(file.read_text())["name"], "Lisbon")
        if os.name != "nt":
            self.assertEqual(file.stat().st_mode & 0o077, 0, "only the user can read it")

    def test_failing_to_make_the_place_file_private_does_not_cost_the_weather(self):
        import subprocess

        # On Windows the file is made private by a system tool, which can fail in its own ways.
        for failure in (subprocess.CalledProcessError(5, "icacls"), KeyError("SystemRoot"), OSError("read-only")):
            weather._sky.update(at=0.0, key=None, data=None)
            weather.place_file(self.workspace).unlink(missing_ok=True)
            with patch.object(weather, "protect", side_effect=failure):
                self.assertEqual(self.ask(Internet())["name"], "Lisbon")

    def test_the_app_answers_at_its_own_address(self):
        import threading
        import urllib.request

        try:
            from mission_control_next.web_api.server import Server
        except ImportError:  # FastAPI and Uvicorn come with `install/mission_control.py install`
            self.skipTest("needs the app's installed packages")
        server = Server(("127.0.0.1", 0), self.workspace, initialize=True)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(lambda: (server.shutdown(), thread.join(timeout=5)))
        address = "http://127.0.0.1:%d/api/weather" % server.server_address[1]
        with patch.object(weather, "_fetch", Internet()):
            for _ in range(100):
                try:
                    with urllib.request.urlopen(address, timeout=2) as answer:
                        shown = json.load(answer)
                    break
                except OSError:
                    __import__("time").sleep(0.05)
        self.assertEqual(shown["name"], "Lisbon")
