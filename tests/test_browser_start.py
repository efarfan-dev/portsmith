"""How long the page self-tests wait for Chrome: longer for its start than for any answer after it.

Chrome is not started here. Its answers are stood in for, and the waits the helper asked for are recorded.
"""

import os
import tempfile
import unittest
from unittest.mock import patch

import browser as helper


class Started:
    """Stands in for the Chrome process."""

    def terminate(self):
        pass

    def wait(self, timeout=None):
        return 0

    def kill(self):
        pass


@unittest.skipUnless(os.name == "posix", "the helper talks to Chrome through pipes")
class TheWaits(unittest.TestCase):
    def open(self, answers_after=0):
        """Open the helper against a stand-in. Returns the seconds it was ready to wait for each answer."""
        waits = []

        def read(browser, seconds):
            waits.append(seconds)
            if len(waits) <= answers_after:
                return None  # nothing arrived in that time
            return {"id": browser._next, "result": {"targetId": "t", "sessionId": "s"}}

        profile = tempfile.TemporaryDirectory()  # ours, so a start that fails leaves nothing behind
        self.addCleanup(profile.cleanup)
        with (
            patch.object(helper.tempfile, "mkdtemp", lambda prefix="": os.path.join(profile.name, "profile")),
            patch.object(helper, "find_chrome", lambda: "chrome"),
            patch.object(helper.subprocess, "Popen", lambda *a, **k: Started()),
            patch.object(helper.Browser, "_read", read),
            patch.object(helper.os, "write", lambda pipe, data: len(data)),  # nobody is at the other end
        ):
            with helper.Browser():
                pass
        return waits

    def test_the_start_gets_longer_than_any_answer_after_it(self):
        waits = self.open()
        self.assertEqual(waits[0], helper.STARTING)
        self.assertGreater(len(waits), 4, "the page was set up after the start")
        self.assertEqual(set(waits[1:]), {helper.ANSWERING})
        self.assertGreaterEqual(helper.STARTING, 120, "a start of over 30 seconds was seen twice on GitHub")
        self.assertEqual(helper.ANSWERING, 30, "a page that stops answering is found as quickly as before")

    def test_a_chrome_that_never_starts_still_stops_the_check(self):
        with self.assertRaisesRegex(RuntimeError, "Chrome did not answer Target.createTarget"):
            self.open(answers_after=1)


if __name__ == "__main__":
    unittest.main()
