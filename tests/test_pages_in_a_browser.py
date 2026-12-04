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
from mission_control_next.workflow.guided import journey, journey_execution

try:
    from mission_control_next.web_api.server import Server
except ImportError:  # FastAPI and Uvicorn come with `install/mission_control.py install`
    Server = None

SHOPPING = EXAMPLE.with_name("shopping-total.zip")
NOT_SIGNED_IN = {"connected": False, "ready": False}


# The window sizes the pages are checked at: a narrow side pane, a laptop, a wide pane.
WINDOWS = ((973, 760), (1180, 800), (1395, 860))

# What a person would call a layout fault, found by measuring the page as it is drawn:
# the page is wider than its window, a control hangs off the side or is cut by the box it sits in,
# the words on a button are cut off, or two controls sit on top of each other. Returns one
# sentence for each fault. test_the_layout_check_notices_a_planted_fault shows it can fail.
LAYOUT_FAULTS = """(() => {
  // What part of a control a person can see: its own box, cut down by every box around it that
  // hides what spills out. Nothing left means it is folded away or scrolled out of sight.
  const seen = e => {
    const r = e.getBoundingClientRect();
    if (r.width <= 1 || r.height <= 1 || e.closest('[hidden], [inert], dialog:not([open])')) return null;
    if (e.checkVisibility && !e.checkVisibility({checkOpacity: true, checkVisibilityCSS: true})) return null;
    let box = {left: r.left, top: r.top, right: r.right, bottom: r.bottom, cut: 0};
    for (let a = e.parentElement; a; a = a.parentElement) {
      const s = getComputedStyle(a), q = a.getBoundingClientRect();
      if (s.overflowX !== 'visible') {
        const left = Math.max(box.left, q.left), right = Math.min(box.right, q.right);
        if (s.overflowX === 'hidden' || s.overflowX === 'clip') box.cut = Math.max(box.cut, (box.right - box.left) - (right - left));
        box.left = left; box.right = right;
      }
      if (s.overflowY !== 'visible') { box.top = Math.max(box.top, q.top); box.bottom = Math.min(box.bottom, q.bottom); }
      if (box.right - box.left < 2 || box.bottom - box.top < 2) return null;
    }
    return box.bottom <= 0 || box.top >= innerHeight ? null : box;
  };
  const name = e => ((e.getAttribute('aria-label') || e.textContent || e.title || e.id || e.tagName) + '')
    .trim().replace(/\\s+/g, ' ').slice(0, 40);
  const faults = [];
  const page = document.documentElement;
  if (page.scrollWidth > innerWidth + 1) faults.push('the page is ' + (page.scrollWidth - innerWidth) + 'px wider than its window');
  const controls = [...document.querySelectorAll('button, a.button, a[role=button], [role=tab], select, summary')]
    .map(e => [e, seen(e)]).filter(pair => pair[1]);
  for (const [e, box] of controls) {
    const r = e.getBoundingClientRect();
    if (r.right > innerWidth + 1 || r.left < -1) faults.push('"' + name(e) + '" hangs off the side of the window');
    else if (box.cut > 2) faults.push('"' + name(e) + '" is cut off by the box it sits in');
    // A folded rail shows a sliver of each control on purpose; there are no words to read on it.
    const sliver = box.right - box.left < 24;
    if (!sliver && e.tagName !== 'SELECT' && e.scrollWidth > e.clientWidth + 2 && getComputedStyle(e).textOverflow !== 'ellipsis')
      faults.push('the words on "' + name(e) + '" are cut off');
  }
  for (let i = 0; i < controls.length; i++) for (let j = i + 1; j < controls.length; j++) {
    const [a, p] = controls[i], [b, q] = controls[j];
    if (a.contains(b) || b.contains(a)) continue;
    const across = Math.min(p.right, q.right) - Math.max(p.left, q.left), down = Math.min(p.bottom, q.bottom) - Math.max(p.top, q.top);
    if (across > 3 && down > 3) faults.push('"' + name(a) + '" and "' + name(b) + '" sit on top of each other');
  }
  return faults;
})()"""


@unittest.skipUnless(find_chrome(), "needs Chrome or Chromium")
@unittest.skipUnless(Server and importlib.util.find_spec("reportlab"), "needs the app's installed packages")
@unittest.skipUnless(shutil.which("clang"), "needs the clang compiler")
class PagesInABrowser(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.patches = [
            patch("mission_control_next.ai.codex.connection.codex_binding", return_value=dict(STAND_IN_ACCOUNT)),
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

    # ----- nothing on a page runs the computer hard for no reason -----

    ENDLESS = """(state => document.getAnimations().filter(a => a.playState === state
        && a.animationName && a.effect.getComputedTiming().iterations === Infinity))"""

    def test_the_page_is_in_sight(self):
        """Pages hold still while they are hidden. In a test browser that counts its page as hidden,
        the tests of movement, the stars and the chat all fail, and this says why."""
        page = self.open("/", "document.querySelector('input[type=file]')")
        page.settle(2)
        self.assertEqual(
            page.evaluate("[document.visibilityState, document.hidden]"),
            ["visible", False],
            "the test browser counts the page as hidden, so the tests of movement cannot be trusted here",
        )

    def test_every_endless_animation_moves_on_the_shared_beat(self):
        """Left to the browser, they kept more than one processor core busy (look/pace.js)."""
        run = "/journey.html?project=%s&journey=%s" % (self.finished_project, self.finished)
        for path, ready in (
            ("/", "document.querySelector('input[type=file]')"),
            ("/projects.html", "document.querySelector('#library-content')"),
            ("/settings.html", "document.querySelector('.connections-layout')"),
            (run, "document.querySelector('.branch-shell[data-stage=complete] .terminal-output')"),
        ):
            with self.subTest(path.split("?")[0]):
                page = self.open(path, ready)
                page.wait_for("%s('paused').length && !%s('running').length" % (self.ENDLESS, self.ENDLESS), 30)
                page.evaluate("window.before = %s('paused').map(a => [a, a.currentTime]), true" % self.ENDLESS)
                page.wait_for("before.some(([a, at]) => a.currentTime > at + 100)")
                self.assertNoErrors(page)

    def test_the_stars_go_on_from_where_they_were_when_someone_comes_back(self):
        """The sky follows the clock. Nobody was here for an hour; the stars must not jump an hour ahead."""
        watch = self.browser.before_every_page(
            """(() => {
              const now = performance.now.bind(performance), date = Date.now, turn = DOMMatrix.prototype.rotateSelf;
              window.later = {page: 0, clock: 0}; window.sky = {drawn: 0, seconds: 0};
              performance.now = () => now() + later.page; Date.now = () => date() + later.clock;
              // Only the sky turns a picture by a quarter of its own clock.
              DOMMatrix.prototype.rotateSelf = function (angle) {sky.drawn++; sky.seconds = angle * 4; return turn.call(this, angle);};
            })()"""
        )
        self.addCleanup(self.browser.stop_before_every_page, watch)
        page = self.open(
            "/",
            "document.querySelector('input[type=file]') && sky.drawn > 5 && document.querySelector('.up-cpu')?.style.getPropertyValue('--ry')",
        )
        page.evaluate("later.page = 130000, true")
        page.settle(1.0)
        still = "[sky.drawn, sky.seconds, document.querySelector('.up-cpu').style.getPropertyValue('--ry')]"
        before = page.evaluate(still)
        page.settle(1.0)
        self.assertEqual(page.evaluate(still), before, "nobody is there, so the sky and the processor hold still")
        page.evaluate("later.clock = 3600000, true")
        page.evaluate("dispatchEvent(new PointerEvent('pointermove', {clientX: 5, clientY: 5}))")
        page.wait_for("sky.drawn > %d" % (before[0] + 3))
        moved = (page.evaluate("sky.seconds") - before[1]) % 86400
        self.assertLess(moved, 60, "the stars jumped ahead by the time nobody was there")
        page.goto(self.address + "/projects.html", "document.querySelector('#library-content')")
        kept = page.evaluate("JSON.parse(sessionStorage.getItem('up-sky'))[2]")
        self.assertAlmostEqual(kept / 1000, 3600, delta=60, msg="the next page must agree on the frame")
        page.evaluate("sessionStorage.removeItem('up-sky')")

    # ----- every page loads clean -----

    def test_new_check_offers_an_upload_and_every_example(self):
        page = self.open("/", "document.querySelector('input[type=file]')")
        self.assertNoErrors(page)
        seen = " ".join(self.texts(page, "button, a"))
        self.assertIn("Thermal Drift", seen)
        self.assertIn("Shopping Total", seen)
        self.assertIn("mioC++ library", seen)

    def test_projects_lists_what_was_saved(self):
        page = self.open("/projects.html", "document.body.textContent.includes('Shopping Total')")
        self.assertNoErrors(page)

    # The app's message: shown, and whether it is still there.
    SHOW = "import('/shared/ui.js').then(ui => (ui.notice(%s, %s, %s), true))"
    SHOWN = "!document.querySelector('#notice').hidden"

    def point_at(self, page, selector):
        """Move the mouse onto the middle of an element, or to the window's corner."""
        x, y = page.evaluate(
            "(() => { const e = document.querySelector(%s); if (!e) return [1, 1]; const r = e.getBoundingClientRect();"
            " return [r.left + r.width / 2, r.top + r.height / 2]; })()" % json.dumps(selector)
        )
        page._command("Input.dispatchMouseEvent", type="mouseMoved", x=x, y=y)

    def test_a_message_floats_over_the_page_and_a_confirmation_leaves_on_its_own(self):
        """It used to push the whole page down, and stayed until the next one replaced it."""
        page = self.open("/projects.html", "document.querySelector('#library-content article')")
        top = "Math.round(document.querySelector('#library-content').getBoundingClientRect().top)"
        before = page.evaluate(top)
        page.evaluate(self.SHOW % ('"Project renamed."', "false", "{}"))
        page.wait_for("document.querySelector('#notice > .up-notice-close')")
        self.assertEqual(page.evaluate("getComputedStyle(document.querySelector('#notice')).position"), "fixed")
        self.assertEqual(page.evaluate(top), before, "the page did not move")
        page.settle(4.0)
        self.assertTrue(page.evaluate(self.SHOWN), "a confirmation can be read for a few seconds")
        page.settle(2.0)
        self.assertFalse(page.evaluate(self.SHOWN), "then it leaves on its own")

        # While the mouse is on it, it waits, so it can be read to the end.
        page.evaluate(self.SHOW % ('"Project renamed again."', "false", "{}"))
        page.settle(0.5)
        self.point_at(page, "#notice")
        page.settle(6.5)
        self.assertTrue(page.evaluate(self.SHOWN), "it waits while the mouse is on it")
        self.point_at(page, "#no-such-element")
        page.settle(2.5)
        self.assertFalse(page.evaluate(self.SHOWN))

        # A failure, and a warning given `keep`, stay until they are closed.
        for words, error, options in (
            ('"It failed."', "true", "{}"),
            ('"Claude is not connected."', "false", "{keep: true}"),
        ):
            with self.subTest(words):
                page.evaluate(self.SHOW % (words, error, options))
                page.wait_for("document.querySelector('#notice > .up-notice-close')")
                page.settle(6.0)
                self.assertTrue(page.evaluate(self.SHOWN), "it stays")
                page.click("#notice > .up-notice-close")
                self.assertFalse(page.evaluate(self.SHOWN), "closed")
        self.assertNoErrors(page)

    def rename_on_projects(self, section, project, name):
        """Press a row's pencil in Projects, write a name and press Enter. Gives what the box then says."""
        page = self.open("/projects.html#" + section, "document.querySelector('[data-project=\"%s\"]')" % project)
        page.click('[data-project="%s"] .rename-project' % project)
        page.wait_for("document.querySelector('dialog[open] .rename-input')")
        page.evaluate(
            "(() => { const box = document.querySelector('dialog[open] .rename-input'); box.value = %s;"
            " box.form.requestSubmit(); return true; })()" % json.dumps(name)
        )
        page.settle(1.0)
        return page

    def test_a_project_and_a_draft_can_be_renamed_and_their_runs_still_open(self):
        """Only the name changes: runs point to their project by its ID, so each still opens, and shows
        the new name. Run history keeps the name a run had when it finished."""
        workspace = Path(self.folder.name) / "workspace"
        library = lambda: self.browser.evaluate("fetch('/api/library').then(r => r.json())")  # noqa: E731
        self.open("/projects.html", "document.querySelector('#library-content article')")
        before = library()
        names = {row["id"]: row["name"] for key in ("projects", "drafts") for row in before[key]}
        for project, name in names.items():
            self.addCleanup(app.rename_project, project, name, workspace)
        shopping = next(row["id"] for row in before["projects"] if row["name"] == "Shopping Total")
        self.assertIn(self.waiting_project, [row["id"] for row in before["drafts"]])
        self.assertIn(self.finished_project, names)

        # A name of spaces is refused, in words, and nothing changes.
        page = self.rename_on_projects("saved", shopping, "   ")
        self.assertEqual(
            page.evaluate("document.querySelector('dialog[open] .rename-problem:not([hidden])')?.textContent"),
            "Use a readable project name of at most 160 characters.",
        )
        self.assertEqual({row["id"]: row["name"] for row in library()["projects"]}[shopping], "Shopping Total")
        page.evaluate("document.querySelector('dialog[open] .rename-form button.secondary').click(), true")  # Cancel
        page.wait_for("!document.querySelector('dialog[open]')")

        # A saved project.
        page = self.rename_on_projects("saved", shopping, "  Grocery receipt totals ")
        self.assertFalse(page.evaluate("Boolean(document.querySelector('dialog[open]'))"))
        self.assertEqual(
            page.evaluate("document.querySelector('[data-project=\"%s\"] .record-identity a').textContent" % shopping),
            "Grocery receipt totals",
        )
        self.assertEqual(
            page.evaluate("document.activeElement.getAttribute('aria-label')"), "Rename Grocery receipt totals"
        )
        self.assertNoErrors(page)

        # A draft stopped at Review: its run still opens at Review, under the new name.
        self.rename_on_projects("drafts", self.waiting_project, "Delta decoder review")
        page = self.workbench(self.waiting_project, self.waiting, "changes")
        self.assertEqual(
            page.evaluate("document.querySelector('#journey-name').textContent.trim()"), "Delta decoder review"
        )
        self.assertNoErrors(page)

        # A project whose run finished: the run opens under the new name; Run history keeps the old one.
        section = "drafts" if self.finished_project in [row["id"] for row in before["drafts"]] else "saved"
        self.rename_on_projects(section, self.finished_project, "Delta decoder")
        page = self.workbench(self.finished_project, self.finished, "complete")
        self.assertEqual(page.evaluate("document.querySelector('#journey-name').textContent.trim()"), "Delta decoder")
        self.assertNoErrors(page)
        history = [row["name"] for row in library()["history"] if row.get("project") == self.finished_project]
        self.assertEqual(history, ["Thermal Drift"])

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

    def test_the_terminal_stays_at_the_newest_line_unless_a_person_scrolls(self):
        """On a slow computer the page's layout could move the output a few pixels while it loaded.
        That was taken for a person scrolling up, so the newest lines stayed out of sight."""
        page = self.workbench(self.finished_project, self.finished, "complete")
        page.settle(1.5)
        page.evaluate(
            """(() => {
            window.out = [...document.querySelectorAll('.terminal-output')].find(e => e.clientHeight);
            window.jump = out.closest('.terminal-pane').querySelector('.jump-latest');
            window.above = document.createElement('span');
            above.style.cssText = 'display: block; height: 60px';
            out.prepend(above);
            window.tall = out.offsetHeight;
            window.shorten = by => out.style.setProperty('max-height', tall - by + 'px', 'important');
            out.scrollTop = out.scrollHeight;
        })()"""
        )
        page.settle(0.4)
        state = "({short: Math.round(out.scrollHeight - out.clientHeight - out.scrollTop), jump: !jump.hidden})"
        at_the_end = {"short": 0, "jump": False}
        self.assertEqual(page.evaluate(state), at_the_end)
        self.assertGreater(page.evaluate("out.scrollTop"), 150, "there must be enough output to scroll")

        # The output goes to its newest line. The browser reports that a moment later, and on a slow
        # computer the layout has moved it by then: the lines above and its own box are now shorter.
        before, moved = page.evaluate(
            """(() => {
            out.scrollTop -= 100;
            jump.click();
            const before = out.scrollTop;
            above.style.height = '30px';
            const moved = out.scrollTop;
            shorten(20);
            return [before, Math.max(moved, out.scrollTop)];
        })()"""
        )
        self.assertLess(moved, before, "the layout did not move the output, so this proves nothing")
        page.settle(0.6)
        self.assertEqual(page.evaluate(state), at_the_end, "the page's own layout was taken for a person scrolling")

        # A person scrolls up: it stops following, and the layout no longer moves it.
        x, y = page.evaluate("(r => [r.x + r.width / 2, r.y + r.height / 2])(out.getBoundingClientRect())")
        page._command("Input.dispatchMouseEvent", type="mouseWheel", x=x, y=y, deltaX=0, deltaY=-90)
        page.settle(0.8)
        scrolled = page.evaluate(state)
        self.assertTrue(scrolled["jump"], "a person's own scrolling must still stop it following")
        self.assertGreater(scrolled["short"], 40)
        top = page.evaluate("out.scrollTop")
        page.evaluate("shorten(40)")
        page.settle(0.6)
        self.assertEqual(page.evaluate("out.scrollTop"), top, "it moved a person away from what they were reading")
        page.evaluate("jump.click()")
        page.settle(0.6)
        self.assertEqual(page.evaluate(state), at_the_end)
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

    # ----- nothing is cut off, overlapping or off the page, at three window sizes -----

    def layout_pages(self):
        return {
            "New check": lambda: self.open("/", "document.querySelector('input[type=file]')"),
            "Projects": lambda: self.open("/projects.html", "document.body.textContent.includes('Shopping Total')"),
            "Settings": lambda: self.open("/settings.html", "document.querySelectorAll('h2, h3').length >= 3"),
            "Workbench, finished": lambda: self.workbench(self.finished_project, self.finished, "complete"),
            "Workbench, reviewing": lambda: self.workbench(self.waiting_project, self.waiting, "changes"),
        }

    def test_no_page_has_a_layout_fault_at_any_of_three_window_sizes(self):
        try:
            for width, height in WINDOWS:
                self.browser.resize(width, height)
                for name, load in self.layout_pages().items():
                    with self.subTest(page=name, window="%d by %d" % (width, height)):
                        page = load()
                        page.settle(1.2)  # entrance movement ends before anything is measured
                        self.assertEqual(page.evaluate(LAYOUT_FAULTS), [])
        finally:
            self.browser.resize(1400, 900)

    def test_the_layout_check_notices_a_planted_fault(self):
        """A check that cannot fail proves nothing. Each fault is planted in the open page, never in a file."""
        plant = """(() => { const sheet = [...document.styleSheets].filter(s => { try { return s.cssRules; } catch { return false; } }).at(-1);
            if (window.__planted != null) sheet.deleteRule(window.__planted);
            window.__planted = sheet.insertRule(%s, sheet.cssRules.length); })()"""
        faults = {
            "are cut off": ".branch-shell [role=tab] {max-width: 46px !important; overflow: hidden !important;}",
            "sit on top of each other": ".branch-shell [role=tab] + [role=tab] {margin-left: -40px !important;}",
            "hangs off the side": "#main-content {min-width: 1700px !important;}",
        }
        page = self.workbench(self.finished_project, self.finished, "complete")
        page.settle(1.2)
        self.assertEqual(page.evaluate(LAYOUT_FAULTS), [], "the page is clean before anything is planted")
        for expected, rule in faults.items():
            with self.subTest(fault=expected):
                page.evaluate(plant % json.dumps(rule))
                page.settle(0.6)
                found = page.evaluate(LAYOUT_FAULTS)
                self.assertTrue(any(expected in fault for fault in found), found)

    def test_the_workbench_never_scrolls_and_its_run_panel_keeps_one_size(self):
        """The run panel is the same size waiting for review as it is finished, and the page fits its window."""
        measure = """(() => { const r = document.querySelector('.branch-shell .step-workbench').getBoundingClientRect();
            return {width: Math.round(r.width), height: Math.round(r.height),
                    scrolls: document.documentElement.scrollHeight - innerHeight}; })()"""
        try:
            for width, height in WINDOWS:
                self.browser.resize(width, height)
                with self.subTest(window="%d by %d" % (width, height)):
                    sizes = {}
                    for name in ("Workbench, finished", "Workbench, reviewing"):
                        page = self.layout_pages()[name]()
                        page.settle(1.2)
                        sizes[name] = page.evaluate(measure)
                        self.assertLessEqual(sizes[name].pop("scrolls"), 0, name + " scrolls")
                    self.assertEqual(sizes["Workbench, finished"], sizes["Workbench, reviewing"])
        finally:
            self.browser.resize(1400, 900)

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
