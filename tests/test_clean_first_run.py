"""Open the built-in examples with no compiler, GitHub CLI, or model account."""

from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
from threading import Thread
import unittest
from unittest.mock import patch

from browser import Browser, find_chrome
from mission_control_next.web_api.server import Server


@unittest.skipUnless(find_chrome(), "needs Chrome or Chromium")
class FirstRunWithoutTools(unittest.TestCase):
    def test_examples_open_and_missing_tools_have_help_instead_of_a_blank_page(self):
        which = shutil.which
        missing = {"clang", "clang++", "gh", "codex", "claude"}
        with (
            TemporaryDirectory() as folder,
            patch.dict("os.environ", {"PORTSMITH_WEATHER": "off"}),
            patch.object(
                shutil, "which", side_effect=lambda name, *a, **k: None if name in missing else which(name, *a, **k)
            ),
            patch("mission_control_next.workflow.guided.journey_execution.run", side_effect=AssertionError("real run")),
            patch(
                "mission_control_next.workflow.repairs.repair_delivery.launch",
                side_effect=AssertionError("real request"),
            ),
            Server(("127.0.0.1", 0), Path(folder), initialize=True) as server,
            Browser() as browser,
        ):
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                address = "http://127.0.0.1:%d" % server.server_address[1]
                for example in ("Thermal Drift", "Shopping Total"):
                    with self.subTest(example=example):
                        self.exercise_example(browser, address, example)
                browser.goto(
                    address + "/settings.html", "document.querySelector('#github-connection .account-trigger')"
                )
                for provider, product in (("github", "GitHub CLI"), ("codex", "Codex CLI"), ("claude", "Claude Code")):
                    browser.click(f"#{provider}-connection .account-trigger")
                    browser.wait_for(
                        f"document.querySelector('#{provider}-signin').textContent.includes('{product} is missing')"
                    )
                    href = browser.evaluate(f"document.querySelector('#{provider}-signin a').href")
                    self.assertTrue(href.startswith("https://"))
                    browser.click(f"#{provider}-signin .signin-actions button:last-child")
                self.assertEqual(browser.errors, [])
            finally:
                server.shutdown()
                thread.join(timeout=10)

    def exercise_example(self, browser, address, example):
        browser.goto(address + "/", "document.querySelector('#target-os option[value=linux]')")
        browser.click("#example-source")
        browser.wait_for("document.querySelector('dialog[open] .example-choice')")
        browser.evaluate(
            "Array.from(document.querySelectorAll('dialog[open] .example-choice'))"
            f".find(button => button.textContent.includes('{example}')).click()"
        )
        browser.wait_for("!document.querySelector('#import-button').disabled")
        browser.click("#import-button")
        browser.wait_for("location.pathname === '/journey.html' && document.body.textContent.includes('Skip baseline')")
        self.click_text(browser, "Review baseline run")
        browser.wait_for("document.querySelector('dialog[open]').textContent.includes('get the GitHub CLI')")
        browser.evaluate("document.querySelector('dialog[open]').close()")
        self.click_text(browser, "Skip baseline")
        browser.wait_for("document.body.textContent.includes('Clang is missing')")
        self.assertIn("Sign in to Codex or Claude", browser.evaluate("document.body.textContent"))
        self.click_text(browser, "Review target build")
        browser.wait_for("document.querySelector('[data-decision=test]')")
        browser.click("[data-decision=test]")
        browser.wait_for("document.querySelector('dialog[open]').textContent.includes('get the GitHub CLI')")
        browser.evaluate("document.querySelector('dialog[open]').close()")
        self.click_text(browser, "Skip test")
        browser.wait_for("document.body.textContent.includes('Download ZIP')")
        self.assertEqual(browser.evaluate("document.querySelector('#journey-name').textContent"), example)
        self.assertEqual(browser.errors, [])

    def click_text(self, browser, label):
        browser.evaluate(
            f"Array.from(document.querySelectorAll('button')).find(button => button.textContent.trim() === '{label}').click()"
        )
