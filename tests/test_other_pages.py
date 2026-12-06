"""New check, Projects and Settings as a person uses them, in a hidden Chrome window.

A temporary Portsmith (page_world.py) holds two saved projects, one with a name too long for one
line, and a draft. Each account answers "who is signed in" from a stand-in: Codex is chosen and
connected, GitHub is chosen but its sign-in has expired, Claude was never chosen. Nothing is
built, no model is asked anything, and no test presses Inspect (which would start a run).

They skip where Chrome, the app's packages or clang are missing.
"""

import json
import unittest

from browser import Browser
from page_world import LONG_NAME, MISSING, NOT_SIGNED_IN, PageChecks, World

CONNECTIONS = {
    "codex": {"connected": True, "ready": True, "state": "connected"},
    "github": {"connected": False, "ready": False, "state": "expired", "message": "The GitHub sign-in expired."},
    "claude": dict(NOT_SIGNED_IN),
}
SHARED = {}


def setUpModule():
    if MISSING:
        return
    SHARED["world"] = World(runs=False, connections=CONNECTIONS, chosen=("codex", "github"))
    try:
        SHARED["browser"] = Browser().__enter__()
    except BaseException:
        SHARED.pop("world").close()
        raise


def tearDownModule():
    if "browser" in SHARED:
        SHARED.pop("browser").__exit__(None, None, None)
    if "world" in SHARED:
        SHARED.pop("world").close()


class Page(PageChecks):
    @classmethod
    def setUpClass(cls):
        cls.world, cls.browser = SHARED["world"], SHARED["browser"]
        cls.browser.resize(1400, 900)

    def choose(self, selector, value):
        """Pick an entry in a list box the way a person does: it changes, and the page hears it."""
        self.browser.evaluate(
            "(() => { const s = document.querySelector(%s); s.value = %s;"
            " s.dispatchEvent(new Event('change', {bubbles: true})); })()" % (json.dumps(selector), json.dumps(value))
        )
        self.browser.settle(0.3)

    def options(self, selector):
        return self.browser.evaluate(
            "[...document.querySelector(%s).options].map(o => o.textContent.trim())" % json.dumps(selector)
        )


@unittest.skipIf(MISSING, MISSING)
class NewCheck(Page, unittest.TestCase):
    READY = "document.querySelector('#target-os option[value=linux]') && document.querySelector('#original-os option[value=linux]')"

    def open_new_check(self):
        return self.open("/", self.READY)

    def test_choosing_a_target_offers_risc_v_for_analysis_only(self):
        self.open_new_check()
        self.choose("#target-os", "linux")
        self.assertEqual(
            self.options("#target-cpu"),
            ["Choose CPU", "ARM64", "RISC-V 64-bit · analysis only", "x86-64", "x86 32-bit"],
        )
        # 32-bit Linux is built and tested (helper v31), so it is not "analysis only".
        self.choose("#target-cpu", "i686")
        self.assertEqual(self.browser.evaluate("document.querySelector('#target').value"), "linux-x86")
        self.choose("#target-cpu", "arm64")
        self.assertEqual(self.browser.evaluate("document.querySelector('#target').value"), "linux-arm64")
        self.assertIn("RISC-V 64-bit · analysis only", self.options("#target-cpu"), "still said in the open list")
        self.choose("#target-cpu", "riscv64")
        self.assertEqual(self.browser.evaluate("document.querySelector('#target').value"), "linux-riscv64")
        # The chosen one shows its plain name, which fits the closed box.
        self.assertEqual(
            self.browser.evaluate("document.querySelector('#target-cpu').selectedOptions[0].textContent.trim()"),
            "RISC-V 64-bit",
        )
        # Where a project comes from is never "analysis only": the words belong to targets.
        self.choose("#original-os", "linux")
        self.assertEqual(
            self.options("#original-cpu"), ["Choose CPU", "ARM64", "RISC-V 64-bit", "x86-64", "x86 32-bit"]
        )
        self.assertNoErrors()

    def test_with_a_project_chosen_risc_v_says_analysis_only_and_can_still_be_inspected(self):
        self.open_new_check()
        self.browser.click("#example-source")
        self.browser.wait_for("document.querySelector('dialog[open].example-picker .example-choice')")
        self.click_text("dialog[open] .example-choice", "Thermal DriftC++ sensor monitor · English")
        self.until("document.querySelector('#selected-file').textContent", "Thermal Drift")
        self.until("document.querySelector('#import-button').disabled", False)
        self.assertEqual(self.browser.evaluate("document.querySelector('#target').value"), "linux-arm64")
        self.assertEqual(self.text("#inspect-hint"), "")
        self.choose("#target-cpu", "riscv64")
        self.assertEqual(self.text("#inspect-hint"), "Analysis only: no machine runs tests for this target.")
        self.assertFalse(self.browser.evaluate("document.querySelector('#import-button').disabled"))
        self.assertNoErrors()

    def library(self):
        found = self.world.get("/api/library")
        return {name: sorted(row["id"] for row in rows) for name, rows in found.items() if isinstance(rows, list)}

    def refuse(self, filename, content, kind):
        """Hand the page a file the way a person picks one, and wait for the page's answer."""
        self.browser.evaluate(
            "(() => { const input = document.querySelector('#source-file'), files = new DataTransfer();"
            " files.items.add(new File([%s], %s, {type: %s})); input.files = files.files;"
            " input.dispatchEvent(new Event('change', {bubbles: true})); })()"
            % (json.dumps(content), json.dumps(filename), json.dumps(kind))
        )
        # Choosing a file clears the last answer at once (setup.js, before it waits for anything),
        # so the answer waited for here is the answer to this file.
        self.browser.wait_for(
            "document.querySelector('#source-help[role=alert]') && document.querySelector('#source-help').textContent.trim()",
            30,
        )
        return self.text("#source-help")

    def test_a_refused_upload_says_why_in_plain_words_and_leaves_nothing_behind(self):
        before = self.library()
        self.assertTrue(before, "the library is read")
        self.open_new_check()
        # The refused upload's own answer is expected; nothing else may fail.
        self.allowed = ["/api/import?", "status of 422"]
        cases = {
            "notes.txt": (
                "just some words\n",
                "text/plain",
                "That is not a C or C++ file. Choose a C or C++ file, or put the whole project in a ZIP.",
            ),
            "broken.zip": (
                "not a zip at all",
                "application/zip",
                "That ZIP is damaged or could not be read. Nothing was added. Make the ZIP again and try once more.",
            ),
            "empty.c": ("", "text/x-c", "That file is empty: empty.c. Choose a C or C++ file that has code in it."),
        }
        for filename, (content, kind, said) in cases.items():
            with self.subTest(upload=filename):
                self.assertEqual(self.refuse(filename, content, kind), said)
                self.assertTrue(self.browser.evaluate("document.querySelector('.selected-project').hidden"))
                self.assertTrue(self.browser.evaluate("document.querySelector('#import-button').disabled"))
        self.assertEqual(self.library(), before, "a refused upload leaves no project, draft or run behind")
        self.assertNoErrors()
        refused = [e for e in self.browser.errors if "/api/import?" in e]
        self.assertEqual(len(refused), len(cases), "each refusal was the server's answer to one upload")

    def test_the_chat_button_rests_where_no_project_is_open(self):
        for path, ready in (
            ("/", self.READY),
            ("/projects.html", "document.body.textContent.includes('Shopping Total')"),
            ("/settings.html", "document.querySelectorAll('.connection-signals a').length >= 4"),
        ):
            with self.subTest(page=path):
                self.open(path, ready + " && document.querySelector('.up-core-button')")
                self.assertEqual(
                    self.browser.evaluate(
                        "[...document.querySelectorAll('.up-core-button')].map(b => [b.getAttribute('aria-disabled'), b.title])"
                    ),
                    [["true", "Portsmith chat opens once a project is open in the Workbench"]],
                )
                self.browser.click(".up-core-button")
                self.assertFalse(self.browser.evaluate("Boolean(document.querySelector('dialog[open]'))"))
                self.assertNoErrors()


@unittest.skipIf(MISSING, MISSING)
class ProjectsAndSettings(Page, unittest.TestCase):
    NAMES = "[...document.querySelectorAll('#library-content .project-record .record-identity a')].map(a => a.textContent.trim())"

    def listed(self, section):
        """The names the server holds in a section of the library, newest first, as the page orders them."""
        rows = sorted(self.world.get("/api/library")[section], key=lambda row: row["updated_at"], reverse=True)
        return [row["name"] for row in rows]

    def test_projects_lists_the_saved_projects_and_the_drafts(self):
        saved = self.listed("projects")
        self.assertEqual(sorted(saved), sorted([LONG_NAME, "Shopping Total"]))
        self.open("/projects.html", "document.querySelectorAll('#library-content .project-record').length")
        self.until(self.NAMES, saved)
        self.browser.click(".library-nav a[href$='#drafts']")
        drafts = self.listed("drafts")
        self.assertIn(LONG_NAME + " draft", drafts)
        self.until(self.NAMES, drafts)
        self.assertNoErrors()

    def test_a_long_name_stays_on_one_line_ends_in_an_ellipsis_and_can_be_read_in_full(self):
        name = """(() => { const a = [...document.querySelectorAll('#library-content .record-identity a')]
            .find(a => a.textContent.trim() === %s); const s = getComputedStyle(a), r = a.getBoundingClientRect();
            return {lines: Math.round(r.height / parseFloat(s.lineHeight)), ellipsis: s.textOverflow,
                    cut: a.scrollWidth > a.clientWidth, title: a.title}; })()""" % json.dumps(
            LONG_NAME
        )
        try:
            for width, height in ((973, 760), (1395, 860)):
                with self.subTest(window="%d by %d" % (width, height)):
                    self.browser.resize(width, height)
                    self.open("/projects.html", "document.querySelectorAll('#library-content .project-record').length")
                    expected = {"lines": 1, "ellipsis": "ellipsis", "cut": True, "title": LONG_NAME}
                    self.until(name, expected, message="the long name, at %d wide" % width)
                    self.assertNoErrors()
        finally:
            self.browser.resize(1400, 900)

    SIGNALS = "[...document.querySelectorAll('.connection-signals a')].map(a => a.getAttribute('aria-label'))"

    def test_settings_shows_each_connection_in_the_state_its_account_reports(self):
        self.open("/settings.html", "document.querySelectorAll('.connection-signals a').length >= 4")
        self.until(
            self.SIGNALS,
            ["Codex · Connected", "Claude · Not connected", "GitHub · Expired", "GitHub Actions · Configured"],
        )
        for card, heading, status in (
            ("Codex", "Codex", "Connected"),
            ("Claude", "Claude", "Not connected"),
            ("GitHub", "GitHub", "Expired"),
        ):
            with self.subTest(card=card):
                self.click_text(".connection-signals a strong", card)
                shown = "#%s-connection" % card.lower()
                self.until("Boolean(document.querySelector(%s).getClientRects().length)" % json.dumps(shown), True)
                self.assertEqual(self.text(shown + " .connection-title h2"), heading)
                self.assertEqual(self.text(shown + " .connection-status"), status)
        self.assertIn(
            "Sign-in expired or was revoked. Reconnect the selected account.", self.text("#github-connection")
        )
        self.assertEqual(self.texts("#github-connection .account-trigger"), ["Reconnect"])
        self.assertNoErrors()

    def test_an_expired_connection_never_also_says_it_is_connected(self):
        """The expired GitHub card used to say "GitHub is connected." as well.

        The "how to connect" block that look/upgrades.js adds under a card (howTo) counted an
        account as set up as soon as it was chosen. It now goes by the card's own status: an
        expired, changed or signed-out account is not connected.
        """
        self.open("/settings.html", "document.querySelectorAll('.connection-signals a').length >= 4")
        self.until(self.SIGNALS + "[2]", "GitHub · Expired")
        self.click_text(".connection-signals a strong", "GitHub")
        self.browser.wait_for("document.querySelector('#github-connection .up-howto')", 20)
        self.assertNotIn("GitHub is connected", self.text("#github-connection"))

    def codex_says(self, github, **codex):
        """What the help block says about Codex when the accounts answer like this."""
        before = {name: dict(CONNECTIONS[name]) for name in ("codex", "github")}
        self.addCleanup(CONNECTIONS.update, before)
        CONNECTIONS.update(codex=codex, github=github)
        self.open("/settings.html", "document.querySelectorAll('.connection-signals a').length >= 4")
        self.click_text(".connection-signals a strong", "Codex")
        self.browser.wait_for("document.querySelector('#codex-connection .up-howto footer')", 20)
        return "#codex-connection .up-howto"

    def test_a_connection_that_cannot_be_checked_is_not_called_connected(self):
        """With no internet, Settings said "Offline" and also "Everything needed is connected."."""
        good = {"connected": True, "ready": True, "state": "connected"}
        for state, status in (
            ("offline", "Offline"),
            ("rate_limited", "Rate limited"),
            ("client_changed", "Client changed"),
            ("no answer", "Status unavailable"),
        ):
            with self.subTest(state):
                block = self.codex_says(good, connected=False, ready=False, state=state)
                self.until("document.querySelector('#codex-connection .connection-status').textContent.trim()", status)
                self.until("document.querySelector('%s header small').textContent" % block, "Chosen")
                said = self.text(block)
                self.assertIn("Codex is chosen. Its connection could not be checked.", said)
                self.assertNotIn("is connected", said)
        # With both connected it is said, and the heading is as it was.
        block = self.codex_says(good, **good)
        self.until("document.querySelector('%s footer em')?.textContent" % block, "Everything needed is connected.")
        self.assertEqual(self.text(block + " header small"), "Connected")
        # GitHub goes away while the page is open. What the Codex card says has to change too, with no reload.
        CONNECTIONS["github"] = {"connected": False, "ready": False, "state": "offline"}
        self.click_text(".connection-signals a strong", "GitHub")
        self.click_text("#github-connection button", "Check connection")
        self.until(self.SIGNALS + "[2]", "GitHub \u00b7 Offline")
        self.until("Boolean(document.querySelector('%s footer em'))" % block, False)
        self.click_text(".connection-signals a strong", "Codex")
        # The connection goes away while the page is open. The next check changes what is said, with no reload.
        CONNECTIONS["codex"] = {"connected": False, "ready": False, "state": "offline"}
        self.click_text("#codex-connection button", "Check connection")
        self.until("document.querySelector('%s header small').textContent" % block, "Chosen")
        self.assertNotIn("is connected", self.text(block))
        # Another account that cannot be checked does not change what is said about this one.
        block = self.codex_says({"connected": False, "ready": False, "state": "offline"}, **good)
        self.until("document.querySelector('%s header small').textContent" % block, "Connected")
        self.assertIn("Codex is connected.", self.text(block))
        self.assertNotIn("Everything needed is connected", self.text(block))


if __name__ == "__main__":
    unittest.main()
