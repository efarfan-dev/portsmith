"""Portsmith's look does not drift: every page is drawn exactly as recorded.

Each page (New check, Projects, Settings, the Workbench on a finished check and on a check waiting
at Review, the chat opened from the side panel, and the older project page) is opened in a hidden
Chrome at four window sizes (973, 1201 and 1395 wide, and 870, where the chat's side panels are not
drawn), against the same temporary app the other browser self-tests use. Every element's computed
style (every property Chrome reports, for the element and its ::before, ::after, ::backdrop,
::placeholder and ::marker) and the box it occupies are reduced to one short digest each, and
compared with tests/look_reference.json.gz.

Held still: every CSS animation and transition (finished, or stopped at its first frame when it
repeats forever), the page's timers and frame callbacks, Math.random, the page's clock (always
1 January 2026, 10:05 UTC) and the temporary app's clock (starting at 10:00), so dates and "minutes
ago" read the same on any day. Each page starts with nothing saved in the browser. Left out: the
pixels drawn on canvases (the star field, the chat scene), and the properties found to move on
their own between loads of the same page (the chip and the board floor turning, which scripts
drive); the reference lists them under "moving". Hovered and focused controls are not part of this
self-test (they take too long); `look_compare.py compare` covers them.

When this fails, first find out whether the look changed or the page did:

    PYTHONPATH=src:tests python tests/look_compare.py compare --before <last good commit>

lists every property that differs between that commit's style files and these, in one go (and,
with each control hovered and keyboard-focused, at the widths given by --interact). If the
change is wanted (the owner has looked at it), record the pages again:

    PYTHONPATH=src:tests python tests/look_compare.py record

The reference was recorded with one Chrome on macOS. Text is drawn slightly differently on other
systems, so the check is skipped elsewhere; a newer Chrome can also draw differently, and the
failure message says when the Chrome is not the recorded one.
"""

import importlib.util
import json
import shutil
import sys
import unittest

import look_compare
from browser import find_chrome

try:
    from mission_control_next.web_api.server import Server
except ImportError:  # FastAPI and Uvicorn come with `install/mission_control.py install`
    Server = None

REFERENCE = look_compare.read_reference() if look_compare.REFERENCE.exists() else None
PLANT = """(() => { const sheet = [...document.styleSheets].filter(s => { try { return s.cssRules; } catch { return false; } }).at(-1);
    sheet.insertRule(%s, sheet.cssRules.length); })()"""


@unittest.skipUnless(find_chrome(), "needs Chrome or Chromium")
@unittest.skipUnless(Server and importlib.util.find_spec("reportlab"), "needs the app's installed packages")
@unittest.skipUnless(shutil.which("clang"), "needs the clang compiler")
@unittest.skipUnless(REFERENCE, "no recorded reference")
@unittest.skipUnless(
    REFERENCE and sys.platform == REFERENCE["platform"], "the reference was recorded on another system"
)
class LookUnchanged(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fixture = look_compare.Fixture().__enter__()
        agent = cls.fixture.browser.evaluate("navigator.userAgent")
        cls.chrome = agent.split("Chrome/")[1].split(".")[0]

    @classmethod
    def tearDownClass(cls):
        cls.fixture.__exit__(None, None, None)

    def explain(self, found):
        lines = ["%s  %s  %s" % one for one in found[:40]]
        if len(found) > 40:
            lines.append("... and %d more" % (len(found) - 40))
        if self.chrome != REFERENCE["chrome"]:
            lines.append(
                "This is Chrome %s; the reference was recorded with Chrome %s." % (self.chrome, REFERENCE["chrome"])
            )
        lines.append("See the note at the top of tests/test_look_unchanged.py for what to do.")
        return "\n".join(lines)

    def test_every_page_is_drawn_as_recorded(self):
        readings = look_compare.read_all(self.fixture, self.fixture.browser)
        found = look_compare.against_reference(readings, REFERENCE)
        if found:
            # Something that moves on its own and was still at recording time is not a change in the
            # look: read again, and keep only what differs from the reference both times.
            again = look_compare.read_all(self.fixture, self.fixture.browser)
            twice = set(look_compare.against_reference(again, REFERENCE))
            found = [one for one in found if one in twice]
        self.assertEqual(found, [], self.explain(found))

    def test_a_one_pixel_change_is_noticed(self):
        """A check that cannot fail proves nothing. The change is planted in the open page, never in a file."""
        fixture, browser = self.fixture, self.fixture.browser
        _, path, ready, then = [p for p in look_compare.pages(fixture) if p[0] == "projects"][0]
        key = "projects@1201"
        browser.resize(1201, 825)
        try:
            clean = look_compare.read_page(browser, fixture.address + path, ready, then)
            self.assertEqual(
                look_compare.against_reference({key: clean}, {**REFERENCE, "pages": {key: REFERENCE["pages"][key]}}), []
            )
            # Each plant names the element it changes and the property that must change there, so a
            # plant that some stronger rule overrides cannot pass for a check that noticed nothing.
            for where, change, prop, named in (
                ("#app-shell .app-rail .brand", "translate: 1px 0", "translate", "a.brand"),
                ("#projects-header h1", "outline: 1px solid rgb(1, 2, 3)", "outline", "h1"),
            ):
                rule = "%s {%s}" % (where, change)
                with self.subTest(rule=rule):
                    look_compare.read_page(browser, fixture.address + path, ready, then)
                    read = "getComputedStyle(document.querySelector(%s)).%s" % (json.dumps(where), prop)
                    was = browser.evaluate(read)
                    browser.evaluate(PLANT % json.dumps(rule))
                    self.assertNotEqual(browser.evaluate(read), was, "the plant did not take effect: " + rule)
                    planted = browser.evaluate(look_compare.READ)
                    found = look_compare.against_reference(
                        {key: planted}, {**REFERENCE, "pages": {key: REFERENCE["pages"][key]}}
                    )
                    self.assertTrue(found, "a planted change went unnoticed: " + rule)
                    self.assertTrue(any(one[1].rsplit(">", 1)[-1].startswith(named) for one in found), found)
        finally:
            browser.resize(1400, 900)


if __name__ == "__main__":
    unittest.main()
