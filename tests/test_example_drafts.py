"""Choosing an example again on New check must not leave a second draft behind.

Every click used to make one: twenty quick clicks on Thermal Drift left twenty drafts. These tests
click a real page in a private Chrome and count the projects in the workspace's own database.
"""

import importlib.util
import sqlite3
import tempfile
import threading
import time
import unittest
import urllib.request
from pathlib import Path
from unittest.mock import patch

from browser import Browser, find_chrome
from test_whole_check import STAND_IN_ACCOUNT

from mission_control_next import application as app

try:
    from mission_control_next.web_api.server import Server
except ImportError:  # FastAPI and Uvicorn come with `install/mission_control.py install`
    Server = None

CHOOSE = """(() => {
  document.querySelector('#example-source').click();
  const choices = [...document.querySelectorAll('dialog.example-picker[open] .example-choice')];
  choices.find(choice => choice.textContent.includes('%s')).click();
})()"""
OPEN = "document.querySelector('#selected-file').textContent === '%s' && !document.querySelector('[data-loading]')"
# Asking whether the draft is still there takes a while, and the answer is that it is gone.
SLOW_AND_GONE = """(() => {
  const real = window.fetch;
  window.asked = 0;
  window.fetch = (address, ...rest) => {
    if (!String(address.url || address).includes('/api/library')) return real(address, ...rest);
    window.asked += 1;
    const answer = new Response('{"drafts":[],"history":[]}', {headers: {'Content-Type': 'application/json'}});
    return new Promise(done => setTimeout(() => done(answer), 900));
  };
})()"""


# The draft is saved at once, and the page hears about it late.
SLOW_ANSWER = """(() => {
  const real = window.fetch;
  window.fetch = async (address, ...rest) => {
    const answer = await real(address, ...rest);
    if (String(address.url || address).includes('/api/import')) await new Promise(done => setTimeout(done, 1200));
    return answer;
  };
})()"""
FAILS_ONCE = """(() => {
  const real = window.fetch;
  let failed = false;
  window.fetch = (address, ...rest) => {
    if (failed || !String(address.url || address).includes('/examples/')) return real(address, ...rest);
    failed = true;
    return Promise.resolve(new Response('', {status: 500}));
  };
})()"""
FAILED = "document.querySelector('#source-help').classList.contains('error')"


@unittest.skipUnless(find_chrome(), "needs Chrome or Chromium")
@unittest.skipUnless(Server and importlib.util.find_spec("reportlab"), "needs the app's installed packages")
class ChoosingAnExampleAgain(unittest.TestCase):
    def setUp(self):
        account = patch("mission_control_next.ai.codex.connection.codex_binding", return_value=dict(STAND_IN_ACCOUNT))
        account.start()
        self.addCleanup(account.stop)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.workspace = Path(folder.name) / "workspace"
        self.workspace.mkdir()
        app.initialize(self.workspace)
        server = Server(("127.0.0.1", 0), self.workspace)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(thread.join, 5)
        self.addCleanup(server.shutdown)
        address = "http://127.0.0.1:%d" % server.server_address[1]
        for _ in range(100):
            try:
                urllib.request.urlopen(address + "/manifest.json", timeout=1).close()
                break
            except OSError:
                time.sleep(0.05)
        self.page = Browser().__enter__()
        self.addCleanup(self.page.__exit__, None, None, None)
        self.page.goto(
            address + "/", "document.querySelector('#target-os') && document.querySelector('#example-source')"
        )
        self.page.settle(1.5)

    def projects(self):
        database = next((self.workspace / ".local").glob("*.sqlite3"))
        connection = sqlite3.connect(database)
        try:
            return [row[0] for row in connection.execute("SELECT id FROM projects ORDER BY created_at_utc")]
        finally:
            connection.close()

    def choose(self, name, wait=True):
        self.page.evaluate(CHOOSE % name)
        if wait:
            self.page.wait_for(OPEN % name)

    def test_many_quick_choices_leave_one_draft(self):
        for _ in range(8):
            self.choose("Thermal Drift", wait=False)
        self.page.wait_for(OPEN % "Thermal Drift")
        for _ in range(8):
            self.choose("Thermal Drift", wait=False)
            self.page.settle(0.2)
        self.page.settle(1.5)
        self.assertEqual(len(self.projects()), 1)
        self.assertEqual(self.page.errors, [])

    def test_the_other_example_still_opens_and_so_does_the_first_again(self):
        for count, name in enumerate(("Thermal Drift", "Shopping Total", "Thermal Drift"), 1):
            self.choose(name)
            self.assertEqual(len(self.projects()), count)

    def test_each_example_sets_its_own_two_computers(self):
        chosen = """['original', 'target'].map(side => document.querySelector('#' + side).value).join(' to ')"""
        for name, route in (("mio", "linux-x64 to windows-x64"), ("Thermal Drift", "windows-x64 to linux-arm64")):
            self.choose(name)
            self.assertEqual(self.page.evaluate(chosen), route, name)
        self.assertEqual(self.page.errors, [])

    def test_every_example_fits_on_a_first_visit(self):
        """A third example once pushed the steps below it out of the Start here panel."""
        cut = "(panel => panel.scrollHeight - panel.clientHeight)(document.querySelector('#recent-work'))"
        for width, height in ((1440, 900), (1280, 760), (1100, 800), (820, 900), (390, 844)):
            with self.subTest(width=width):
                self.page.resize(width, height)
                self.page.goto(self.page.evaluate("location.origin") + "/", "document.querySelector('.up-first-steps')")
                self.page.settle(1.5)
                self.assertEqual(self.page.evaluate("document.querySelectorAll('.up-first-choice').length"), 3)
                self.assertLessEqual(self.page.evaluate(cut), 1)

    def test_when_its_check_was_started_elsewhere_the_example_opens_again(self):
        self.choose("Thermal Drift")
        first = self.projects()
        app.start_journey(first[0], "unknown", "linux-arm64", "", "codex", None, None, self.workspace)
        self.choose("Thermal Drift", wait=False)
        self.page.wait_for("new URL(location.href).searchParams.get('draft') !== '%s'" % first[0])
        self.assertEqual(len(self.projects()), 2)

    def test_a_newer_choice_made_while_it_is_checked_wins(self):
        self.choose("Thermal Drift")
        self.page.evaluate(SLOW_AND_GONE)
        self.choose("Thermal Drift", wait=False)
        self.choose("Shopping Total")
        self.page.settle(2.5)
        self.assertEqual(self.page.evaluate("window.asked"), 1)
        self.assertEqual(self.page.evaluate("document.querySelector('#selected-file').textContent"), "Shopping Total")
        self.assertEqual(len(self.projects()), 2)

    def test_choices_made_while_its_draft_is_being_saved_make_no_more(self):
        self.page.evaluate(SLOW_ANSWER)
        for _ in range(4):
            self.choose("Thermal Drift", wait=False)
            self.page.settle(0.25)
        self.page.wait_for(OPEN % "Thermal Drift")
        self.page.settle(1.5)
        self.assertEqual(len(self.projects()), 1)

    def test_an_example_that_could_not_be_loaded_can_be_tried_again(self):
        self.page.evaluate(FAILS_ONCE)
        self.choose("Thermal Drift", wait=False)
        self.page.wait_for(FAILED)
        self.assertEqual(self.projects(), [])
        self.choose("Thermal Drift")
        self.assertEqual(len(self.projects()), 1)

    def test_so_can_one_that_failed_while_another_was_open(self):
        self.choose("Thermal Drift")
        self.page.evaluate(FAILS_ONCE)
        self.choose("Shopping Total", wait=False)
        self.page.wait_for(FAILED)
        self.assertEqual(len(self.projects()), 1)
        self.choose("Shopping Total")
        self.assertEqual(len(self.projects()), 2)


if __name__ == "__main__":
    unittest.main()
