"""The app's real pages, opened in a hidden Chrome window against a real local server.

The other checks test the server and the workflow. These test what a person actually gets: each
page loads, its scripts run without a single error, no request fails, and the main things on it
are there and respond to a click. The server holds a finished check (made with the stand-in
model and the stand-in GitHub), a check waiting for review, and a saved project.

They skip where Chrome is not installed.
"""

import importlib.util
import json
import shutil
import tempfile
import threading
import time
import unittest
import urllib.request
from pathlib import Path
from threading import Event
from unittest.mock import patch

import standin_github as github
from browser import Browser, find_chrome
from test_remote_build import TEST_NAMES
from test_whole_check import EXAMPLE, PERSON, STAND_IN_ACCOUNT, StandInModel, the_real_fix

from mission_control_next import application as app
from mission_control_next.workflow import journey, journey_execution

try:
    from mission_control_next.api import Server
except ImportError:  # FastAPI and Uvicorn come with `mission_control.py install`
    Server = None

SHOPPING = EXAMPLE.with_name("shopping-total.zip")
NOT_SIGNED_IN = {"connected": False, "ready": False}


@unittest.skipUnless(find_chrome(), "needs Chrome or Chromium")
@unittest.skipUnless(Server and importlib.util.find_spec("reportlab"), "needs the app's installed packages")
@unittest.skipUnless(shutil.which("clang"), "needs the clang compiler")
class PagesInABrowser(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.patches = [
            patch("mission_control_next.codex.connection.codex_binding", return_value=dict(STAND_IN_ACCOUNT)),
            patch(
                "mission_control_next.github.jobs.github_account.github_binding",
                side_effect=lambda workspace, binding: (binding, None),
            ),
            # The Settings page asks who is signed in. Answer "nobody" instead of asking real accounts.
            patch.object(
                app,
                "connection_status",
                lambda workspace=None: {
                    name: dict(NOT_SIGNED_IN, provider=name) for name in ("codex", "github", "claude")
                },
            ),
            patch.object(
                app, "connection_check", lambda provider, workspace=None: dict(NOT_SIGNED_IN, provider=provider)
            ),
            patch.object(
                app,
                "comparison_availability",
                lambda refresh=False, workspace=None: {
                    "available": False,
                    "claude": dict(NOT_SIGNED_IN, provider="claude"),
                },
            ),
        ]
        for one in cls.patches:
            one.start()
        cls.folder = tempfile.TemporaryDirectory()
        workspace = Path(cls.folder.name) / "workspace"
        workspace.mkdir()
        app.initialize(workspace)
        binding = github.connect(workspace)
        client = github.StandInGitHub(workspace, binding, github.tests(TEST_NAMES))

        def remote(workspace, root, value, token):
            return journey_execution.run(workspace, root, value, token=token, github=client)

        def advance(run):
            return journey.advance(workspace, run, provider=StandInModel(the_real_fix), token=Event(), remote=remote)

        # A check taken all the way: baseline, fix accepted, built and tested on the target.
        cls.finished_project = app.import_submission(
            EXAMPLE.name, EXAMPLE.read_bytes(), "Thermal Drift", workspace, draft=True
        )["project"]["id"]
        started = app.start_journey(
            cls.finished_project, "linux-x64", "linux-arm64", "", "codex", None, None, workspace
        )
        cls.finished = started["root"]["id"]
        journey.decide(workspace, cls.finished, started["decision_hash"], "baseline_capture", PERSON, defer=True)
        value = advance(cls.finished)
        journey.decide(workspace, cls.finished, value["decision_hash"], "apply", PERSON, defer=True)
        value = journey.status(workspace, cls.finished)
        journey.decide(workspace, cls.finished, value["decision_hash"], "test", PERSON, defer=True)
        advance(cls.finished)

        # A check stopped where a person reviews the proposed change.
        cls.waiting_project = app.import_submission(
            EXAMPLE.name, EXAMPLE.read_bytes(), "Thermal Drift review", workspace, draft=True
        )["project"]["id"]
        started = app.start_journey(cls.waiting_project, "unknown", "linux-arm64", "", "codex", None, None, workspace)
        cls.waiting = started["root"]["id"]
        journey.decide(workspace, cls.waiting, started["decision_hash"], "baseline_skip", PERSON, defer=True)
        advance(cls.waiting)

        # A project saved to the list, never checked.
        app.import_submission(SHOPPING.name, SHOPPING.read_bytes(), "Shopping Total", workspace)

        cls.server = Server(("127.0.0.1", 0), workspace)
        cls.address = "http://127.0.0.1:%d" % cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        for _ in range(100):
            try:
                urllib.request.urlopen(cls.address + "/manifest.json", timeout=1).close()
                break
            except OSError:
                time.sleep(0.05)
        cls.browser = Browser().__enter__()

    @classmethod
    def tearDownClass(cls):
        cls.browser.__exit__(None, None, None)
        cls.server.shutdown()
        cls.thread.join(timeout=5)
        for one in cls.patches:
            one.stop()
        cls.folder.cleanup()

    def open(self, path, ready):
        self.browser.goto(self.address + path, ready)
        return self.browser

    def workbench(self, project, run, stage):
        return self.open(
            "/journey.html?project=%s&journey=%s" % (project, run),
            "document.querySelector('.branch-shell[data-stage=%s]') && document.querySelectorAll('.branch-shell button').length"
            % stage,
        )

    def assertNoErrors(self, page):
        page.settle(1.0)
        self.assertEqual(page.errors, [], "the page reported errors")
        self.assertEqual(page.evaluate("document.documentElement.dataset.upgrades"), "on", "the look is applied")

    def texts(self, page, selector):
        return page.evaluate(
            "[...document.querySelectorAll(%s)].map(e => e.textContent.trim()).filter(Boolean)" % json.dumps(selector)
        )

    # ----- every page loads clean -----

    def test_new_check_offers_an_upload_and_both_examples(self):
        page = self.open("/", "document.querySelector('input[type=file]')")
        self.assertNoErrors(page)
        seen = " ".join(self.texts(page, "button, a"))
        self.assertIn("Thermal Drift", seen)
        self.assertIn("Shopping Total", seen)

    def test_projects_lists_what_was_saved(self):
        page = self.open("/projects.html", "document.body.textContent.includes('Shopping Total')")
        self.assertNoErrors(page)

    def test_settings_shows_the_three_sign_ins(self):
        page = self.open("/settings.html", "document.querySelectorAll('h2, h3').length >= 3")
        self.assertNoErrors(page)
        headings = " ".join(self.texts(page, "h1, h2, h3"))
        for name in ("Codex", "GitHub", "Claude"):
            self.assertIn(name, headings)

    def test_the_older_source_screen_opens_without_the_translate_first_form(self):
        page = self.open(
            "/workspace.html?project=" + self.waiting_project,
            "document.querySelector('[id$=state-label]') && document.querySelector('[id$=state-label]').textContent.trim()",
        )
        self.assertNoErrors(page)
        self.assertNotEqual(
            page.evaluate("document.querySelector('[id$=state-label]').textContent.trim()"), "Could not open project"
        )
        self.assertFalse(page.evaluate("Boolean(document.querySelector('[id$=translation-prepare]'))"))

    # ----- the Workbench -----

    def test_a_finished_check_shows_its_result_and_every_view_opens(self):
        page = self.workbench(self.finished_project, self.finished, "complete")
        self.assertNoErrors(page)
        shown = page.evaluate("document.querySelector('.branch-shell').textContent")
        self.assertIn("Step 7 of 7", shown)
        self.assertIn("6/6", shown)
        tabs = self.texts(page, ".branch-shell [role=tab]")
        for name in ("Terminal", "Files", "Changes", "Checks"):
            self.assertIn(name, tabs)
        for name in ("Files", "Changes", "Checks", "Terminal"):
            page.evaluate(
                "[...document.querySelectorAll('.branch-shell [role=tab]')].find(t => t.textContent.trim() === %s).click()"
                % json.dumps(name)
            )
            page.settle(1.0)
            self.assertEqual(page.errors, [], "opening " + name + " reported errors")
        self.assertNoErrors(page)

    def test_the_accepted_change_is_shown_line_by_line(self):
        page = self.workbench(self.finished_project, self.finished, "complete")
        page.evaluate(
            "[...document.querySelectorAll('.branch-shell [role=tab]')].find(t => t.textContent.trim() === 'Changes').click()"
        )
        page.wait_for("document.querySelector('.branch-shell').textContent.includes('static_cast<signed char>')")
        self.assertNoErrors(page)

    def test_download_asks_for_the_original_language_or_english(self):
        page = self.workbench(self.finished_project, self.finished, "complete")
        page.evaluate(
            "[...document.querySelectorAll('a')].find(a => a.textContent.trim().startsWith('Download ZIP')).click()"
        )
        page.wait_for("document.querySelector('dialog[open]')")
        self.assertEqual(self.texts(page, "dialog[open] footer button"), ["Original language", "In English"])
        self.assertIn("after the checks", page.evaluate("document.querySelector('dialog[open]').textContent"))
        self.assertNoErrors(page)

    def test_the_files_view_offers_english_as_a_reading_view(self):
        page = self.workbench(self.finished_project, self.finished, "complete")
        page.evaluate(
            "[...document.querySelectorAll('.branch-shell [role=tab]')].find(t => t.textContent.trim() === 'Files').click()"
        )
        page.wait_for("document.querySelector('.reader-language')")
        self.assertEqual(
            page.evaluate("document.querySelector('.reader-language').textContent.trim()"), "Read in English"
        )
        self.assertNoErrors(page)

    def test_a_check_waiting_for_review_offers_accept_and_reject(self):
        page = self.workbench(self.waiting_project, self.waiting, "changes")
        self.assertNoErrors(page)
        buttons = self.texts(page, ".branch-shell button")
        self.assertIn("Accept changes", buttons)
        self.assertIn("Reject", buttons)

    def test_everything_a_person_can_use_has_a_name(self):
        """A button, link or field with no text, label or tooltip cannot be used with a screen reader."""
        unnamed = """[...document.querySelectorAll('button, a[href], input, select, textarea')].filter(e => {
            if (e.type === 'hidden' || e.getBoundingClientRect().width === 0) return false;
            const labelled = e.textContent.trim() || e.getAttribute('aria-label') || e.title || e.getAttribute('aria-labelledby')
                || e.closest('label') || (e.id && document.querySelector('label[for="' + e.id + '"]'));
            return !labelled;
        }).map(e => e.outerHTML.slice(0, 120))"""
        pages = {
            "New check": lambda: self.open("/", "document.querySelector('input[type=file]')"),
            "Projects": lambda: self.open("/projects.html", "document.body.textContent.includes('Shopping Total')"),
            "Settings": lambda: self.open("/settings.html", "document.querySelectorAll('h2, h3').length >= 3"),
            "Workbench": lambda: self.workbench(self.finished_project, self.finished, "complete"),
        }
        for name, load in pages.items():
            with self.subTest(name):
                self.assertEqual(load().evaluate(unnamed), [])


if __name__ == "__main__":
    unittest.main()
