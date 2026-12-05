"""The Workbench as a person sees it, at every stage a run stops at, in a hidden Chrome window.

A temporary Portsmith (page_world.py) holds runs stopped at Baseline, at Review with a proposed
change, at Review with a model's question, right after a failed target run, one step on from
that, and finished. The model and GitHub are stand-ins: nothing here builds anything or asks a
model anything, and no test presses a control that would.

Each test says what a person relies on: the headline and stage, exactly which controls move the
run on, the tabs under the run panel, the check editor, and the chat. Every page must also open
without a script error, a console error or a failed request.

They skip where Chrome, the app's packages or clang are missing.
"""

import io
import json
import shutil
import unittest
import zipfile
from contextlib import nullcontext
from unittest.mock import patch

from browser import Browser
from page_world import FAILING, MISSING, QUESTION, TEST_NAMES, PageChecks, World

from mission_control_next import application
from mission_control_next.workflow.guided import journey
from mission_control_next.workflow.records import journal

# What a person can press to move a run on, wherever it appears. A stage offers some of these
# in its row of actions; none may appear anywhere else, and none the stage does not offer.
# Matched exactly ("Finish without saving" is not "Finish"); an ending of " …" means "and more words".
MOVES_THE_RUN_ON = (
    "Review baseline run",
    "Skip baseline",
    "Accept changes",
    "Reject",
    "Answer questions",
    "Review target build",
    "Share source for repair",
    "Finish",
    "Skip test",
    "Undo repair",
    "Approve and run …",
    "Approve target build",
    "Request Codex repair",
    "Test on ARM64",
)

# The run's row of actions, and every control on the page that carries a decision.
ACTIONS = "#codex-shell .header-choices :is(button, a[href])"
DECISIONS = """[...document.querySelectorAll('[data-decision]')].filter(e => e.getClientRects().length)
    .map(e => e.dataset.decision).sort()"""
MOVERS = """[...document.querySelectorAll('button, a[href], [role=button]')].filter(e => e.getClientRects().length)
    .map(e => e.textContent.trim().replace(/\\s+/g, ' ')).filter(t => %s.some(m => m.endsWith(' …') ? t.startsWith(m.slice(0, -1)) : t === m))"""
# The heading of what the stage asks: its accessible name, which is what it says in words.
HEADING = """(() => { const h = document.querySelector('#codex-shell :is(.journey-decision, .journey-outcome) h2');
    return h ? (h.getAttribute('aria-label') || h.textContent).replace(/\\s+/g, ' ').trim() : null; })()"""
PANEL_AND_PAGE = """(() => { const r = document.querySelector('#codex-shell .step-workbench').getBoundingClientRect();
    const page = document.documentElement;
    return {panel: [Math.round(r.width), Math.round(r.height)],
            scrolls_down: page.scrollHeight > innerHeight, scrolls_across: page.scrollWidth > innerWidth}; })()"""

# Each stage: the run it is shown on, its data-stage, the step and the heading shown, the run's
# row of actions in order, and the decisions those controls carry. A heading of None is not
# compared here (see test_right_after_a_failed_target_run_the_headline_says_so).
STAGES = {
    "waiting at Baseline": dict(
        run="baseline",
        stage="baseline",
        step="Step 2 of 7 · Baseline",
        heading="Record 6 baseline checks",
        actions=["Review baseline run", "Manage checks", "Skip baseline"],
        decisions=[],
    ),
    "Review with a proposed change": dict(
        run="change",
        stage="changes",
        step="Step 5 of 7 · Review",
        heading="Review delta.cpp",
        actions=["Why this change?", "Accept changes", "Reject"],
        decisions=["apply", "original"],
    ),
    "Review with a model's question": dict(
        run="question",
        stage="changes",
        step="Step 5 of 7 · Review",
        heading="Clarification needed",
        actions=["Why this change?", "Answer questions", "Reject"],
        decisions=["original"],
    ),
    "right after a failed target run": dict(
        run="failed",
        stage="attention",
        step="Step 3 of 7 · Analyze",
        heading=None,
        actions=["Review target build"],
        decisions=["keep_after_analysis"],
    ),
    "right after a failed target run, where the local inspection had stopped too": dict(
        run="failed_unread",
        stage="attention",
        step="Step 3 of 7 · Analyze",
        heading=None,
        actions=["View diagnostic", "Review target build"],
        decisions=["keep_after_analysis"],
    ),
    "reviewing a failed target run": dict(
        run="failed_review",
        stage="tests",
        step="Step 5 of 7 · Review",
        heading="2 of 6 checks failed on Linux ARM64",
        actions=["Connect provider", "Failed checks", "Finish", "Recheck on Linux x86-64"],
        decisions=["skip_tests"],
    ),
    "finished with every check matching": dict(
        run="finished",
        stage="complete",
        step="Step 7 of 7 · Verify",
        heading="6/6 target checks passed on Linux ARM64",
        actions=["Download ZIP", "Results", "Recheck on Linux x86-64"],
        decisions=[],
    ),
}


# One temporary Portsmith and one browser for the whole file: making the runs takes half a minute.
# The check editor changes only the two runs kept for it.
SHARED = {}


def setUpModule():
    if MISSING:
        return
    SHARED["world"] = World()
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


class WorkbenchPage(PageChecks):
    @classmethod
    def setUpClass(cls):
        cls.world, cls.browser = SHARED["world"], SHARED["browser"]
        cls.browser.resize(1400, 900)

    def run_of(self, name):
        return getattr(self.world, name)

    def stage(self, name):
        want = STAGES[name]
        page = self.workbench(self.run_of(want["run"]), want["stage"])
        # The row of actions slides in; wait for exactly what the stage offers, not for a time.
        self.until("%s.map(e => e.textContent.trim().replace(/\\s+/g, ' '))" % self.visible(ACTIONS), want["actions"])
        return page

    @staticmethod
    def visible(selector):
        return "[...document.querySelectorAll(%s)].filter(e => e.getClientRects().length)" % json.dumps(selector)

    def tab(self, name):
        self.click_text("#codex-shell [role=tab]", name)
        self.until(
            "document.querySelector('#codex-shell [role=tab][aria-selected=true]')?.textContent.trim()",
            name,
        )

    def panel_text(self):
        return self.browser.evaluate("document.querySelector('#codex-workbench-reader').innerText")

    def panel_and_page(self):
        """Measure after the entrance ends and the look has measured the run lane."""
        self.browser.evaluate("document.fonts.ready.then(() => true)")
        self.browser.wait_for(
            "document.documentElement.matches('.up-settled') && "
            """document.querySelector('#journey-layout[data-up-lanes="1"]')
                ?.style.getPropertyValue('--up-stage')""",
            30,
        )
        return self.browser.evaluate(PANEL_AND_PAGE)


@unittest.skipIf(MISSING, MISSING)
class WorkbenchStages(WorkbenchPage, unittest.TestCase):
    """At each stage: the headline, the step, and exactly the controls that move the run on."""

    def check_stage(self, name):
        want = STAGES[name]
        run = self.run_of(want["run"])
        self.stage(name)
        self.assertEqual(self.text("#journey-name"), run.name, "the headline names the project")
        self.assertEqual(self.text("#codex-shell .workflow-position"), want["step"])
        if want["heading"] is not None:
            self.assertEqual(self.browser.evaluate(HEADING), want["heading"])
        self.assertEqual(self.browser.evaluate(DECISIONS), sorted(want["decisions"]), "controls carrying a decision")
        offered = [words for words in want["actions"] if words in MOVES_THE_RUN_ON]
        self.assertEqual(
            self.browser.evaluate(MOVERS % json.dumps(MOVES_THE_RUN_ON)),
            offered,
            "a control that moves the run on appears that this stage does not offer, or appears twice",
        )
        self.assertNoErrors()

    def test_waiting_at_baseline(self):
        self.check_stage("waiting at Baseline")

    def test_review_with_a_proposed_change(self):
        self.check_stage("Review with a proposed change")
        self.tab("Changes")
        shown = self.panel_text()
        self.assertIn("-\n    const char delta = static_cast<char>(wire_byte);", shown)
        self.assertIn("+\n    const signed char delta = static_cast<signed char>(wire_byte);", shown)
        self.assertNoErrors()

    def test_review_with_a_models_question(self):
        self.check_stage("Review with a model's question")
        # The question is read in "Answer questions". The answer cannot be sent empty; it is never sent here.
        self.click_text(ACTIONS, "Answer questions")
        self.browser.wait_for("document.querySelector('dialog[open].proposal-reason')")
        self.assertIn(QUESTION, self.text("dialog[open].proposal-reason"))
        self.assertEqual(self.texts("dialog[open].proposal-reason button.primary"), ["Send clarification"])
        self.assertTrue(
            self.browser.evaluate("document.querySelector('dialog[open].proposal-reason button.primary').disabled"),
            "an empty clarification cannot be sent",
        )
        self.browser.evaluate("document.querySelector('dialog[open]').close()")
        self.assertNoErrors()

    def test_right_after_a_failed_target_run(self):
        self.check_stage("right after a failed target run")
        # Until 5 December 2026 this began "The target failed." It now names the tests (why_stopped.py).
        self.assertIn(
            "2 of 6 tests failed on the target: steady, warming. "
            "Review the recorded failure before requesting another proposal.",
            self.text("#codex-shell .journey-decision"),
        )
        self.assertNoErrors()

    def test_right_after_a_failed_target_run_the_headline_says_so(self):
        """The headline used to read "Local inspection complete" here.

        A failed target run with "review a failed run" ticked stops at the same stage as a finished
        local inspection (journey-page.js, "attention" with resume_stage "provider_selection"), and
        was given that stage's headline. It now says the target run failed.
        """
        self.stage("right after a failed target run")
        heading = self.browser.evaluate(HEADING)
        self.assertIn("fail", heading.lower(), "the headline says the target run failed")

    def test_a_failed_target_run_is_the_headline_also_when_the_local_inspection_stopped(self):
        """mio on Windows: this computer could not read <windows.h>, and the target's test was stopped by the
        sanitizer. The headline read "Local inspection incomplete", which hid the result."""
        self.stage("right after a failed target run, where the local inspection had stopped too")
        heading = self.browser.evaluate(HEADING)
        self.assertIn("fail", heading.lower(), "the headline says the target run failed")
        self.assertNotIn("inspection", heading.lower())
        self.assertNoErrors()

    def test_reviewing_a_failed_target_run(self):
        self.check_stage("reviewing a failed target run")
        self.click_text(ACTIONS, "Failed checks")
        self.browser.wait_for("document.querySelector('dialog[open] tr .report-case')")
        self.assertEqual(self.text("dialog[open] h2"), "Failed checks")
        listed = self.texts("dialog[open] tr:not([hidden]) .report-case > span")
        self.assertEqual(listed, list(FAILING), "the failed checks, and only those, are listed")
        self.browser.evaluate("document.querySelector('dialog[open]').close()")
        self.assertNoErrors()

    def test_finished_with_every_check_matching(self):
        self.check_stage("finished with every check matching")

    def test_the_run_panel_keeps_one_size_and_the_page_never_scrolls_at_any_stage(self):
        """Two standing design rules, at every stage, in a laptop window and a narrow side pane."""
        try:
            for width, height in ((1400, 900), (973, 760)):
                self.browser.resize(width, height)
                sizes = {}
                for name in STAGES:
                    with self.subTest(stage=name, window="%d by %d" % (width, height)):
                        self.stage(name)
                        seen = self.panel_and_page()
                        sizes[name] = seen.pop("panel")
                        self.assertEqual(seen, {"scrolls_down": False, "scrolls_across": False}, "the page scrolls")
                self.workbench(self.world.library, "baseline")
                sizes["library waiting at Baseline"] = self.panel_and_page()["panel"]
                first = sizes["waiting at Baseline"]
                self.assertEqual(sizes, {name: first for name in sizes}, "the run panel changes size between stages")
        finally:
            self.browser.resize(1400, 900)


# Draws a run as the app does while a step is running, without starting one: only what the page reads
# about the run is changed. Nothing the page sends reaches the server; it is kept in `sent`.
RUNNING = """(() => {
  const real = window.fetch;
  window.sent = [];
  window.fetch = async (address, options = {}) => {
    if ((options.method || 'GET').toUpperCase() !== 'GET') {
      window.sent.push(JSON.parse(options.body).arguments.action);
      return new Response('{"error": "stopped by the test"}', {status: 409});
    }
    const answer = await real(address, options), stage = new URLSearchParams(location.search).get('pretend');
    if (!stage || !/\\/api\\/journeys?\\?/.test(String(address.url || address))) return answer;
    const change = value => {
      if (!value || !value.state || !value.root) return value;
      const run = {id: 46000000021, status: 'in_progress'};
      return {...value, active: stage !== 'paused', completed: false, state: {...value.state, stage, run}};
    };
    const value = await answer.json();
    return new Response(JSON.stringify(Array.isArray(value) ? value.map(change) : change(value)),
      {headers: {'Content-Type': 'application/json'}});
  };
})()"""
# Each run shown: its panel, Work time and the two buttons, all counted from the panel's own corner.
CONTROLS = """[...document.querySelectorAll('.branch-shell')].filter(s => s.getClientRects().length).map(shell => {
  const from = shell.getBoundingClientRect();
  const box = e => { const r = e.getBoundingClientRect();
    return [r.left - from.left, r.top - from.top, r.width, r.height].map(Math.round); };
  const bar = shell.querySelector('.lane-identity');
  const buttons = [...shell.querySelectorAll('.lane-identity button, .step-workbench button')]
    .filter(b => ['Pause', 'Cancel'].includes(b.textContent.trim()) && b.getClientRects().length);
  const on_top = buttons.every(b => { const r = b.getBoundingClientRect();
    return b.contains(document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2)); });
  return {panel: box(shell.querySelector('.step-workbench')), bar: box(bar), clock: box(bar.querySelector('.lane-clock')),
    name: box(bar.querySelector('.lane-name')), words: buttons.map(b => b.textContent.trim()), buttons: buttons.map(box),
    on_top, whole: buttons.every(b => b.scrollWidth <= b.clientWidth + 1)};
})"""


@unittest.skipIf(MISSING, MISSING)
class PauseAndCancel(WorkbenchPage, unittest.TestCase):
    """While a step runs they stand just right of Work time, and nothing in the panel moves for them."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        run = cls.world.baseline
        parent = journal.get(cls.world.workspace, run.run, "journey")
        peer = journey.start(
            cls.world.workspace,
            run.project,
            "linux-x64",
            "linux-arm64",
            provider="claude",
            comparison_parent=parent,
            model="claude-opus-5-5",
        )
        address = "%s/journey.html?project=%s&journey=%s" % (cls.world.address, run.project, run.run)
        cls.views = {1: address, 2: address + "&compare=1&peer=%s&pane=split" % peer.get("root", peer)["id"]}
        cls.script = cls.browser.before_every_page(RUNNING)
        cls.addClassCleanup(cls.browser.stop_before_every_page, cls.script)
        cls.addClassCleanup(cls.browser.resize, cls.browser.width, cls.browser.height)

    def controls(self, runs, stage=""):
        self.browser.goto("about:blank", "true")
        address = self.views[runs] + ("&pretend=" + stage if stage else "")
        self.browser.goto(
            address, "document.querySelectorAll('.branch-shell:not([hidden]) .lane-clock').length >= %d" % runs
        )
        self.browser.settle(2.0)
        shown = self.browser.evaluate(CONTROLS)
        self.assertEqual(len(shown), runs)
        return shown

    def check(self, runs, width, beside):
        self.browser.resize(width, 825)
        still = self.controls(runs)
        for stage in ("testing", "proposing", "paused"):
            for before, now in zip(still, self.controls(runs, stage)):
                with self.subTest(runs=runs, width=width, stage=stage):
                    for part in ("panel", "bar", "clock", "name"):
                        self.assertEqual(now[part], before[part], part + " moved or changed size")
                    self.assertEqual(now["words"], [] if stage == "paused" else ["Pause", "Cancel"])
                    if stage == "paused":
                        continue
                    self.assertTrue(now["on_top"], "something covers a button")
                    self.assertTrue(now["whole"], "a button's words are cut")
                    (left, top, wide, high), (second, *_rest) = now["buttons"]
                    clock_left, clock_top, clock_wide, clock_high = now["clock"]
                    self.assertGreaterEqual(second, left + wide, "Cancel comes after Pause")
                    if beside:
                        self.assertTrue(0 < left - clock_left - clock_wide <= 16, "not just right of Work time")
                        self.assertAlmostEqual(top + high / 2, clock_top + clock_high / 2, delta=2)
                        self.assertLessEqual(second + _rest[1], now["bar"][0] + now["bar"][2])
                    else:
                        self.assertGreaterEqual(top, now["bar"][1], "not in the row under the run")

    def test_beside_work_time_in_one_run_and_in_both_side_by_side(self):
        self.check(1, 1440, beside=True)
        self.check(1, 640, beside=True)
        self.check(2, 1440, beside=True)
        self.check(2, 1180, beside=True)  # here the action row the app takes away is taller

    def test_in_the_row_below_where_there_is_no_room(self):
        self.check(2, 1000, beside=False)

    def test_each_presses_the_apps_own_button_once(self):
        self.browser.resize(1440, 825)
        self.controls(1, "testing")
        for words, asked in (("Pause", "pause"), ("Cancel", "cancel")):
            self.browser.evaluate("window.sent.length = 0")
            self.click_text(".lane-identity > .up-run-controls button", words)
            self.browser.wait_for("window.sent.length")
            self.browser.settle(0.5)
            self.assertEqual(self.browser.evaluate("window.sent"), [asked])


# What a connected Codex account might list. Nothing here asks a model anything.
MODELS = [
    {"id": "gpt-6.1-sol", "name": "GPT-6.1-Sol", "efforts": ["medium", "high"], "default_effort": "high"},
    {"id": "gpt-6-sol", "name": "GPT-6-Sol", "efforts": ["medium", "high"], "default_effort": "high"},
]
# Every answer about the run is read from the server at once and reaches the page much later.
LATE_ANSWERS = """(() => {
  const real = window.fetch;
  window.late = 0;
  window.fetch = async (address, options = {}) => {
    const answer = await real(address, options);
    if (!String(address.url || address).includes('/api/journey?')) return answer;
    window.late += 1;
    await new Promise(done => setTimeout(done, 1500));
    window.late -= 1;
    return answer;
  };
})()"""


# A small program with two things that go wrong only on Windows. Every file needs a system header, which
# the first stage of the analysis does not have.
SENSOR_LOG = {
    "src/main.c": "#include <stdio.h>\n#include <string.h>\nint main(int count, char **names) {\n"
    '    size_t length = strlen(names[count - 1]);\n    printf("%lu letters\\n", length);\n    return 0;\n}\n',
    "src/store.c": "#include <stdio.h>\nstruct entry {\n    int sensor;\n    long time;\n};\n"
    "int save(FILE *file, struct entry *entry) {\n    return fwrite(entry, sizeof *entry, 1, file) == 1;\n}\n",
}


@unittest.skipIf(MISSING, MISSING)
class ResumeBesideTheExamples(WorkbenchPage, unittest.TestCase):
    """A third example hid the last unfinished check from anyone with a recorded run, at common laptop sizes."""

    SEEN = """(() => {
        const panel = document.querySelector('#recent-work'), shown = e => Boolean(e && e.getClientRects().length);
        const rows = [...panel.querySelectorAll(':scope > .project-record')].filter(shown);
        const small = [...panel.querySelectorAll('.up-first-choice')].filter(choice => {
            const box = choice.getBoundingClientRect();
            return [...choice.querySelectorAll('strong, small')].some(e => {
                const r = e.getBoundingClientRect();
                return r.top < box.top + 1 || r.bottom > box.bottom - 1;
            });
        });
        const last = document.querySelector('#latest-result');
        return {
            rows: rows.length,
            title: [...panel.querySelectorAll('.up-first-label, .up-first > .up-t')].some(shown),
            choices: panel.querySelectorAll('.up-first-choice').length,
            small: small.length,
            cut: Math.max(0, panel.scrollHeight - panel.clientHeight - 1),
            last: shown(last),
            page: Math.max(0, document.documentElement.scrollHeight - innerHeight),
        };
    })()"""
    WHOLE = {"rows": 1, "title": True, "choices": 3, "small": 0, "cut": 0, "last": True, "page": 0}

    def tearDown(self):
        self.browser.resize(1400, 900)

    def test_it_is_there_in_every_window_where_it_was_with_two_examples(self):
        for width, height in (
            (1024, 780),
            (1024, 800),
            (1201, 825),
            (1280, 825),
            (1280, 864),
            (1395, 825),
            (1440, 850),
            (1440, 864),
            (1440, 900),
            (1440, 901),
            (1920, 825),
            (1920, 864),
            (1920, 982),
        ):
            with self.subTest(width=width, height=height):
                self.browser.resize(width, height)
                self.open("/", "document.querySelector('#recent-work .up-first-choice')")
                self.until("Boolean(document.querySelector('#latest-result:not([hidden])'))", True)
                self.browser.settle(1.2)
                seen = [self.browser.evaluate(self.SEEN)]
                self.browser.settle(1.5)
                seen.append(self.browser.evaluate(self.SEEN))
                self.assertEqual(seen, [self.WHOLE, self.WHOLE], "it must also stay there")


@unittest.skipIf(MISSING, MISSING)
class NewCheckInAShortWindow(WorkbenchPage, unittest.TestCase):
    """At 1366 by 650, a small laptop's browser, all of Target platform was out of sight below Original."""

    SEEN = """(() => {
        const shown = e => e && e.getClientRects().length;
        const boxes = [...document.querySelectorAll('.route-controls select')].filter(shown);
        const row = document.querySelector('.inspect-actions').getBoundingClientRect();
        const pen = document.createElement('canvas').getContext('2d');
        const cut = boxes.flatMap(box => {
            const s = getComputedStyle(box);
            pen.font = s.font;
            const room = box.clientWidth - parseFloat(s.paddingLeft) - parseFloat(s.paddingRight);
            // The closed box shows a name without what follows the dot.
            return [...box.options].map(o => o.textContent.trim().split(' \u00b7 ')[0])
                .filter(name => pen.measureText(name).width > room + 0.5);
        });
        return {
            boxes: boxes.length,
            room: Math.round(row.top - Math.max(...boxes.map(b => b.getBoundingClientRect().bottom))),
            cut,
            labels: Math.max(...[...document.querySelectorAll('.route-controls label')].filter(shown)
                .map(e => Math.round(e.getBoundingClientRect().height))),
            beside: new Set(boxes.map(b => Math.round(b.getBoundingClientRect().top))).size === 1,
            last: Boolean(shown(document.querySelector('#latest-result'))),
            page: [document.documentElement.scrollHeight - innerHeight, document.documentElement.scrollWidth - innerWidth],
        };
    })()"""

    def tearDown(self):
        self.browser.resize(1400, 900)

    def seen(self, width, height):
        self.browser.resize(width, height)
        self.open("/", "document.querySelector('#target-os option[value=linux]')")
        self.until("Boolean(document.querySelector('#latest-result:not([hidden])'))", True)
        self.browser.evaluate(
            """(() => { for (const id of ['original', 'target']) {
                const box = document.querySelector('#' + id + '-os');
                box.value = 'linux';
                box.dispatchEvent(new Event('change', {bubbles: true}));
            } document.querySelector('.route-controls').scrollTop = 0; })()"""
        )
        self.browser.settle(0.8)
        return self.browser.evaluate(self.SEEN)

    def test_both_platforms_are_in_sight_with_whole_names(self):
        for width, height in (
            (1024, 640),
            (1100, 700),
            (1279, 640),
            (1280, 590),
            (1280, 640),
            (1280, 720),
            (1366, 600),
            (1366, 650),
            (1440, 700),
            (1536, 730),
            (1920, 600),
        ):
            with self.subTest(width=width, height=height):
                seen = self.seen(width, height)
                self.assertEqual((seen["boxes"], seen["cut"], seen["page"]), (4, [], [0, 0]))
                self.assertGreaterEqual(seen["room"], 0, "the row with the button covers a box")
                self.assertLess(seen["labels"], 25, "a label takes two lines")
                self.assertEqual(seen["beside"], width >= 1280)
                self.assertEqual(seen["last"], width >= 1280 and height > 630)
        self.assertNoErrors()

    def test_a_window_with_room_is_as_it_was(self):
        for width, height in ((1280, 800), (1366, 790), (1440, 900), (1920, 1080)):
            with self.subTest(width=width, height=height):
                seen = self.seen(width, height)
                self.assertEqual((seen["boxes"], seen["beside"], seen["last"]), (4, False, True))
                self.assertGreater(seen["room"], 0)


@unittest.skipIf(MISSING, MISSING)
class TheHeadingFits(WorkbenchPage, unittest.TestCase):
    """The result of a finished check ended in "Lin..." in every window from 1100 to 1600 wide, a laptop's included."""

    SIZE = """(() => {
        const title = [...document.querySelectorAll('#codex-shell .board-input h2')].find(e => e.clientWidth);
        const style = getComputedStyle(title), panel = document.querySelector('.step-workbench').getBoundingClientRect();
        return {
            text: title.textContent, cut: title.scrollWidth - title.clientWidth, size: parseFloat(style.fontSize),
            high: Math.round(title.getBoundingClientRect().height), panel: Math.round(panel.height),
            own: title.style.cssText,
        };
    })()"""

    def tearDown(self):
        self.browser.resize(1400, 900)

    def measured(self, width, height=800):
        self.browser.resize(width, height)
        self.browser.settle(0.9)
        self.panel_and_page()
        return self.browser.evaluate(self.SIZE)

    def test_the_whole_result_is_in_sight_and_nothing_else_changes(self):
        self.workbench(self.world.finished, "complete")
        wide = self.measured(1920, 1080)
        self.assertEqual((wide["cut"], wide["own"]), (0, ""), "one that fits is left alone")
        self.assertEqual(wide["text"], "6/6 target checks passed on Linux ARM64")
        for width in (1100, 1280, 1366, 1440, 1536, 1600):
            with self.subTest(width):
                fitted = self.measured(width)
                self.assertEqual((fitted["cut"], fitted["text"]), (0, wide["text"]))
                self.assertGreater(fitted["size"], 20)
                # The same page without our fit: the same panel and the same row.
                plain = self.browser.evaluate(
                    """(() => {
                    const title = [...document.querySelectorAll('#codex-shell .board-input h2')].find(e => e.clientWidth);
                    const own = title.style.cssText;
                    title.style.cssText = '';
                    const found = %s;
                    title.style.cssText = own;
                    return found;
                })()"""
                    % self.SIZE
                )
                self.assertGreater(plain["cut"], 0, "it fits here anyway, so this proves nothing")
                self.assertAlmostEqual(fitted["high"], plain["high"], delta=1)
                self.assertEqual(fitted["panel"], plain["panel"])
        # It gets its own size back when there is room again.
        again = self.measured(1920, 1080)
        self.assertEqual((again["size"], again["own"]), (wide["size"], ""))
        self.assertNoErrors()

    def test_a_very_long_one_stays_readable(self):
        """It is never smaller than 70% of its size. What is still too long is cut off as before."""
        self.workbench(self.world.finished, "complete")
        wide = self.measured(1920, 1080)
        self.browser.evaluate(
            "[...document.querySelectorAll('#codex-shell .board-input h2')].find(e => e.clientWidth)"
            ".textContent = 'a very long heading '.repeat(12)"
        )
        long = self.measured(1900, 1080)
        self.assertGreater(long["cut"], 0)
        self.assertAlmostEqual(long["size"], wide["size"] * 0.7, delta=0.2)
        self.assertEqual(long["panel"], wide["panel"])


@unittest.skipIf(MISSING, MISSING)
class WhatTheAnalysisFound(WorkbenchPage, unittest.TestCase):
    """What was found was sent to the model and shown to nobody. The page said that Clang had stopped at <stdio.h>."""

    def analyzed(self, files, earlier=False):
        """A check that waits after Analyze, with no model. `earlier` is one saved before the two computers were compared."""
        raw = io.BytesIO()
        with zipfile.ZipFile(raw, "w") as archive:
            for name, text in files.items():
                archive.writestr("sensor-log/" + name, text)
        build = "cmake_minimum_required(VERSION 3.16)\nproject(log C)\nadd_executable(log src/main.c)\n"
        with zipfile.ZipFile(raw, "a") as archive:
            archive.writestr("sensor-log/CMakeLists.txt", build)
        workspace = self.world.workspace
        view = application.import_submission("sensor-log.zip", raw.getvalue(), self.id(), workspace, draft=True)
        project = view["project"]["id"]
        run = journey.start(workspace, project, "linux-x64", "windows-x64", self.id() + str(earlier))
        identifier = run.get("root", run)["id"]
        shown = journey.status(workspace, identifier)
        journey.decide(
            workspace,
            identifier,
            shown["decision_hash"],
            "baseline_skip",
            "owner",
            options={"inspect_only": True},
            defer=True,
        )
        old = patch("mission_control_next.llvm_clang.local_analysis._read_as_both")
        with old if earlier else nullcontext():
            journey.advance(workspace, identifier)
        self.browser.goto(
            "%s/journey.html?project=%s&journey=%s" % (self.world.address, project, identifier),
            "document.querySelector('#codex-shell .journey-decision h2')",
        )
        self.browser.settle(1.5)
        self.said = self.text("#codex-shell .journey-decision p")
        # Its lines matter here, so the text is read as it is.
        self.terminal = self.browser.evaluate("document.querySelector('#codex-shell .terminal-output').innerText")
        self.signal = self.browser.evaluate("document.querySelector('#codex-shell .terminal-pane').dataset.signal")
        return self.browser.evaluate(HEADING)

    def test_what_was_found_is_said_and_listed_last(self):
        self.assertEqual(self.analyzed(SENSOR_LOG), "Local inspection complete")
        self.assertEqual(
            self.said,
            "Found 2 possible problems. Connect a provider for a repair proposal or continue with this source.",
        )
        self.assertNotIn("View diagnostic", self.texts(ACTIONS))
        self.assertEqual(self.signal, "recorded", "a system header of the target that is not here is no failure")
        last = self.terminal.rstrip().split("\n")[-3:]
        self.assertEqual(last[0], "Found 2 possible problems.")
        self.assertTrue(last[1].startswith("• sensor-log/src/main.c line 5: The format and the value do not match"))
        self.assertTrue(last[2].startswith("• sensor-log/src/store.c line 4: 'entry' is saved or read as raw bytes"))
        self.assertIn("read all 2 files in full", self.terminal)
        # The newest lines are the ones in sight, and nothing on the page grew for them.
        in_sight = """(() => { const box = document.querySelector('#codex-shell .terminal-output');
            return box.scrollHeight - box.scrollTop - box.clientHeight; })()"""
        self.assertLess(self.browser.evaluate(in_sight), 4)
        sizes = self.browser.evaluate(PANEL_AND_PAGE)
        self.assertFalse(sizes["scrolls_down"] or sizes["scrolls_across"], sizes)
        self.assertNoErrors()

    def where_it_opens(self):
        """Where the list's first line is below the top of the output, and how far the output is from its end."""
        return self.browser.evaluate(
            """(() => {
            const box = document.querySelector('#codex-shell .terminal-output'), all = document.createRange();
            all.selectNodeContents(box);
            let first = null;
            const walker = document.createTreeWalker(box, NodeFilter.SHOW_TEXT);
            while (walker.nextNode()) {
                const node = walker.currentNode, at = /^Found [0-9]+ possible problems[.]$/m.exec(node.data);
                if (at) { first = document.createRange(); first.setStart(node, at.index); first.setEnd(node, at.index + 1); }
            }
            return {
                below: Math.round(first.getBoundingClientRect().top - box.getBoundingClientRect().top),
                left: Math.round(box.scrollHeight - box.scrollTop - box.clientHeight),
                jump: !box.closest('.terminal-pane').querySelector('.jump-latest').hidden,
            };
        })()"""
        )

    def test_a_list_that_does_not_fit_opens_where_it_starts(self):
        """On a projector only the end of it was in sight: half of the first problem, or the last few of many."""
        many = "".join("long f%d(int *p) { return (long)p; }\n" % n for n in range(30))
        self.analyzed({"src/main.c": many + "int main(void) { return 0; }\n"})
        self.assertTrue(self.said.startswith("Found 30 possible problems."), self.said)
        opened = self.where_it_opens()
        self.assertTrue(0 <= opened["below"] <= 20, opened)
        self.assertGreater(opened["left"], 200, "there must be more of it than fits")
        self.assertFalse(opened["jump"], "nobody scrolled")
        sizes = self.browser.evaluate(PANEL_AND_PAGE)
        self.assertFalse(sizes["scrolls_down"] or sizes["scrolls_across"], sizes)

        # The page's own layout does not move it away from there.
        box = "document.querySelector('#codex-shell .terminal-output')"
        shorten = box + ".style.setProperty('max-height', (%s.offsetHeight - %%d) + 'px', 'important')" % box
        self.browser.evaluate(shorten % 30)
        self.browser.settle(0.6)
        after = self.where_it_opens()
        self.assertAlmostEqual(after["below"], opened["below"], delta=3)
        self.assertFalse(after["jump"])

        # A person scrolls down. It stays where they put it, and the button to the end is there.
        x, y = self.browser.evaluate("(r => [r.x + r.width / 2, r.y + r.height / 2])(%s.getBoundingClientRect())" % box)
        self.browser._command("Input.dispatchMouseEvent", type="mouseWheel", x=x, y=y, deltaX=0, deltaY=90)
        self.browser.settle(0.8)
        scrolled = self.where_it_opens()
        self.assertLess(scrolled["below"], -40)
        self.assertTrue(scrolled["jump"])
        self.browser.evaluate(shorten % 10)
        self.browser.settle(0.6)
        self.assertEqual(
            self.where_it_opens()["below"], scrolled["below"], "it moved a person away from what they read"
        )
        self.browser.evaluate(box + ".closest('.terminal-pane').querySelector('.jump-latest').click()")
        self.browser.settle(0.6)
        self.assertLess(self.where_it_opens()["left"], 4, "the button goes to the end")
        self.browser.evaluate(shorten % 10)
        self.browser.settle(0.6)
        self.assertLess(self.where_it_opens()["left"], 4, "and it stays there")
        self.assertNoErrors()

    def test_what_is_not_about_the_move_is_listed_apart(self):
        """Most of what is found in real projects is an ordinary bug, found without looking at either computer."""
        leak = "#include <stdlib.h>\nint leak(void) { char *p = malloc(4); if (!p) return 1; p[0] = 1; return p[0]; }\n"
        bug = "long address(int *p) { return (long)p; }\n"
        end = "int main(void) { return 0; }\n"
        for code, about, others in ((leak + bug + end, 1, 1), (leak + end, 0, 1), (bug + end, 1, 0)):
            with self.subTest(about=about, others=others):
                self.analyzed({"src/main.c": code})
                count = about + others
                first = "Found %d possible problem%s." % (count, "" if count == 1 else "s")
                self.assertTrue(self.said.startswith(first), self.said)
                rows = self.terminal.rstrip().split("\n")
                rows = [row for row in rows[len(rows) - 1 - rows[::-1].index(first) :] if row.strip()]
                self.assertEqual(rows[0], first)
                if about:
                    self.assertIn("This type is too small for an address", rows[1])
                if others:
                    self.assertEqual(rows[1 + about], "Not about the move:")
                    self.assertIn("Possible bug at line", rows[2 + about])
                self.assertEqual(len(rows), 1 + about + (1 + others if others else 0), rows)
        self.assertNoErrors()

    def test_only_our_own_line_decides_where_it_opens(self):
        """A tool or a project can write the same words, before our list or quoted inside it."""
        self.analyzed(SENSOR_LOG)
        rows = ["$ clang main.c", "Found 2 possible problems."] + ["older line %d" % n for n in range(60)]
        rows += ["", "Found 2 possible problems.", "\u2022 a.c line 1: first"]
        rows += ["\u2022 a.c line %d: it says: Found 2 possible problems." % n for n in range(2, 60)]
        show = """(async () => {
            const url = performance.getEntriesByType('resource').map(r => r.name).find(n => n.includes('/terminal.js'));
            const area = document.querySelector('#codex-shell .working-area').cloneNode(false), host = document.createElement('div');
            area.style.cssText = 'position: fixed; inset: 0; z-index: 99; display: block';
            host.innerHTML = '<div class="output-picker" hidden></div>';
            document.body.append(area); area.append(host);
            const terminal = (await import(url)).createTerminal(host);
            terminal.update(%s, true, 'Recorded', {local: true, opensAt: %s});
            const box = host.querySelector('.terminal-output');
            box.style.cssText = 'display: block; height: 200px; max-height: 200px; overflow: auto; flex: none';
            await new Promise(done => setTimeout(done, 400));
            const r = box.getBoundingClientRect(), left = () => Math.round(box.scrollHeight - box.scrollTop - box.clientHeight);
            const line = new Set();
            for (let y = 10; y < 70; y += 4) line.add(document.caretRangeFromPoint(r.x + 40, r.y + y).startContainer.data.trim());
            const before = left();
            host.querySelector('.jump-latest').click();
            await new Promise(done => setTimeout(done, 400));
            const after = left();
            terminal.destroy(); area.remove();
            return [[...line].filter(Boolean).slice(0, 2), before, after];
        })()"""
        text = json.dumps("\n".join(rows))
        seen, left, after = self.browser.evaluate(show % (text, json.dumps("Found 2 possible problems.")))
        self.assertEqual(
            seen, ["Found 2 possible problems.", "\u2022 a.c line 1: first"], "not an older or a quoted one"
        )
        self.assertGreater(left, 800)
        self.assertLess(after, 4, "the button goes to the end, also before anyone scrolls")
        for nothing in ("", "Found 3 possible problems."):
            self.assertLess(self.browser.evaluate(show % (text, json.dumps(nothing)))[1], 4, "it rests at the end")
        self.assertNoErrors()

    def test_an_earlier_analysis_looks_as_it_did(self):
        self.assertEqual(self.analyzed(SENSOR_LOG, earlier=True), "Local inspection incomplete")
        self.assertIn("could not find <stdio.h>", self.said)
        self.assertIn("View diagnostic", self.texts(ACTIONS))
        self.assertEqual(self.signal, "error")
        self.assertNotIn("Found", self.terminal)
        self.assertNotIn("•", self.terminal)
        self.assertNoErrors()

    def test_nothing_found_does_not_claim_there_is_nothing(self):
        clean = {"src/main.c": '#include <stdio.h>\nint main(void) { return puts("ready") < 0; }\n'}
        self.assertEqual(self.analyzed(clean), "Local inspection complete")
        self.assertTrue(self.said.startswith("Found nothing to report. Connect a provider"))
        self.assertTrue(
            self.terminal.rstrip().endswith("Found nothing to report.\nThat does not mean there is nothing to find.")
        )
        self.assertNoErrors()

    def test_a_real_error_is_still_an_error(self):
        broken = {"src/main.c": "int main(void) { return undeclared_name; }\n"}
        self.assertEqual(self.analyzed(broken), "Local inspection incomplete")
        self.assertIn("View diagnostic", self.texts(ACTIONS))
        self.assertEqual(self.signal, "error")
        self.assertIn("undeclared_name", self.terminal)
        self.assertNoErrors()


@unittest.skipIf(MISSING, MISSING)
class ChoosingAModel(WorkbenchPage, unittest.TestCase):
    """The run panel kept the old model for up to ten seconds, and the old review code with it."""

    def setUp(self):
        super().setUp()
        listed = patch(
            "mission_control_next.ai.shared.catalog.read",
            lambda workspace, provider: [dict(model) for model in MODELS] if provider == "codex" else [],
        )
        listed.start()
        self.addCleanup(listed.stop)
        project = self.world.baseline.project
        started = journey.start(
            self.world.workspace, project, "linux-x64", "linux-arm64", "Choosing a model: " + self.id()
        )
        self.run_id = started.get("root", started)["id"]
        self.browser.goto(
            "%s/journey.html?project=%s&journey=%s" % (self.world.address, project, self.run_id),
            "document.querySelector('#codex-shell .lane-name')?.textContent.includes('gpt-6.1-sol')",
        )
        self.browser.settle(1.5)

    def choose(self, model):
        self.browser.click("#select-primary-model")
        self.browser.wait_for("document.querySelector('dialog[open] option[value=\"%s\"]')" % model)
        self.browser.evaluate(
            """(() => { const pick = document.querySelector('dialog[open] option[value="%s"]').closest('select');
                pick.value = '%s'; pick.dispatchEvent(new Event('change', {bubbles: true})); })()"""
            % (model, model)
        )
        self.click_text("dialog[open] button", "Use model")
        self.browser.wait_for("!document.querySelector('dialog[open]')")

    def shown(self):
        return [self.text("#codex-shell .lane-name"), self.text("#codex-shell .terminal-provider")]

    def test_the_run_panel_names_the_chosen_model_at_once(self):
        for model in ("gpt-6-sol", "gpt-6.1-sol", "gpt-6-sol"):
            self.choose(model)
            self.assertEqual(journey.status(self.world.workspace, self.run_id)["selected_model"], model)
            name, tag = self.shown()
            self.assertIn(model, name)
            self.assertEqual(tag, model)
            self.assertIn("not asked yet", name, "nothing has been requested from it")
            self.assertNotIn("requested", name)
        self.assertNoErrors()

    def test_an_answer_read_before_the_choice_does_not_bring_the_old_model_back(self):
        self.browser.evaluate(LATE_ANSWERS)
        self.browser.wait_for("window.late > 0", seconds=20)
        self.choose("gpt-6-sol")
        self.browser.wait_for("window.late === 0", seconds=20)
        self.browser.settle(0.5)
        self.assertIn("gpt-6-sol", self.shown()[0])
        self.assertNoErrors()

    def test_the_next_step_works_straight_after_a_choice(self):
        before = len(journey.status(self.world.workspace, self.run_id)["plan"]["baseline_cases"])
        self.choose("gpt-6-sol")
        self.click_text(ACTIONS, "Manage checks")
        self.browser.wait_for("document.querySelector('dialog[open] .case-actions')")
        self.browser.evaluate(
            "[...document.querySelectorAll('dialog[open] .case-actions button')]"
            ".find(button => button.textContent.trim() === 'Remove').click()"
        )
        self.browser.settle(2.0)
        after = len(journey.status(self.world.workspace, self.run_id)["plan"]["baseline_cases"])
        self.assertEqual(after, before - 1, "the page sent the review code from before the choice")
        self.assertNoErrors()
        self.browser.evaluate("document.querySelector('dialog[open]')?.close()")


@unittest.skipIf(MISSING, MISSING)
class WorkbenchTabs(WorkbenchPage, unittest.TestCase):
    """The tabs under the run panel open, and show this run."""

    def test_each_tab_opens_and_shows_this_run(self):
        run = self.world.finished
        recorded = {
            r["document"]["label"]: str(r["document"]["run"]["id"]) for r in self.world.status(run)["executions"]
        }
        self.stage("finished with every check matching")
        expect = {
            "Terminal": ["Target tests · Run " + recorded["Target tests"], "$ cmake -S", "existing_ctest_suite"],
            "Files": ["thermal-drift-cpp", "delta.cpp", "CMakeLists.txt", "25 files"],
            "Changes": ["const signed char delta = static_cast<signed char>(wire_byte);"],
            "Checks": ["Linux x86-64 → Linux ARM64", *TEST_NAMES],
            "Run history": [
                "7 / 7 completed",
                "GitHub run " + recorded["Target tests"],
                "GitHub run " + recorded["Original baseline"],
            ],
        }
        for name, words in expect.items():
            with self.subTest(tab=name):
                self.tab(name)
                tab_id = self.browser.evaluate(
                    "document.querySelector('#codex-shell [role=tab][aria-selected=true]').id"
                )
                self.assertEqual(
                    self.browser.evaluate(
                        "document.querySelector('#codex-workbench-reader').getAttribute('aria-labelledby')"
                    ),
                    tab_id,
                    "the panel is labelled by the open tab",
                )
                self.browser.wait_for(
                    "document.querySelector('#codex-workbench-reader').innerText.includes(%s)" % json.dumps(words[-1])
                )
                shown = self.panel_text()
                for word in words:
                    self.assertIn(word, shown)
        self.assertEqual(self.panel_text().count("6 / 6 passed"), 0, "the history is not the check panel")
        self.tab("Checks")
        self.assertEqual(self.panel_text().count("6 / 6 passed"), 2, "six of six passed on both platforms")
        self.assertNoErrors()

    def test_the_files_tab_shows_this_runs_project_and_no_other(self):
        self.workbench(self.world.library, "baseline")
        self.tab("Files")
        self.browser.wait_for("document.querySelector('#codex-workbench-reader').innerText.includes('tally.c')")
        shown = self.panel_text()
        self.assertIn("sum_test.c", shown)
        self.assertNotIn("delta.cpp", shown)
        self.assertNoErrors()

    def steps(self):
        return self.browser.evaluate(
            "[...document.querySelectorAll('#codex-shell .history-stage-list li')].map(li =>"
            " li.innerText.split('\\n').map(s => s.trim()).filter(Boolean).slice(0, 2))"
        )

    def test_run_history_lists_every_step_with_its_state(self):
        steps = ["Upload", "Baseline", "Analyze", "Repair", "Review", "Build", "Verify"]
        self.stage("finished with every check matching")
        self.tab("Run history")
        self.assertEqual(self.steps(), [[step, "Completed"] for step in steps])
        self.stage("waiting at Baseline")
        self.tab("Run history")
        self.assertEqual(
            self.steps(),
            [["Upload", "Completed"], ["Baseline", "Needs your review"]] + [[s, "Upcoming"] for s in steps[2:]],
        )
        self.assertNoErrors()

    def test_a_librarys_notes_are_listed_under_run_history_baseline(self):
        notes = self.world.status(self.world.library)["plan"]["notes"]
        self.assertEqual(len(notes), 4, "left out, tests read, test program, switch")
        self.workbench(self.world.library, "baseline")
        self.tab("Run history")
        self.click_text("#codex-shell .history-stage-list button", "Baseline")
        self.until("document.querySelector('#codex-shell .history-step-reading h4')?.textContent", "Baseline")
        self.assertEqual(self.texts("#codex-shell .history-step-reading .history-notes li"), notes)
        self.assertNoErrors()

    @unittest.skipUnless(shutil.which("clang"), "needs the clang compiler")
    def test_run_history_analyze_says_how_the_two_machines_differ(self):
        """Under Run history, Analyze: Clang's own facts about the two machines, and under no other step."""
        from mission_control_next.llvm_clang import machine_facts

        asked = machine_facts.differences("linux-x64", "linux-arm64")
        sentences = [item["sentence"].replace("`", "") for item in asked["differences"]]
        self.assertIn("A plain char is unsigned on ARM64 Linux and signed on Linux x64.", sentences)
        self.stage("finished with every check matching")
        self.tab("Run history")
        self.click_text("#codex-shell .history-stage-list button", "Analyze")
        self.browser.wait_for("document.querySelector('#codex-shell .history-machines li')", 30)
        self.assertEqual(self.texts("#codex-shell .history-machines li"), sentences)
        self.assertEqual(
            self.texts("#codex-shell .history-machines li code")[0], "char", "a type name is shown as code"
        )
        self.assertEqual(self.text("#codex-shell .history-machines p"), asked["summary"])
        said = self.text("#codex-shell .history-machines small")
        self.assertIn("not findings about a project", said)
        self.assertIn(asked["target"]["clang"], said, "which Clang answered")
        self.click_text("#codex-shell .history-stage-list button", "Baseline")
        self.until("document.querySelector('#codex-shell .history-step-reading h4')?.textContent", "Baseline")
        self.assertEqual(self.texts("#codex-shell .history-machines"), [], "only the Analyze step carries it")
        self.assertNoErrors()


@unittest.skipIf(MISSING, MISSING)
class CheckEditor(WorkbenchPage, unittest.TestCase):
    """ "Manage checks": what it says, adding and removing, and the limits, kept by the page."""

    COUNT = "Number(document.querySelector('dialog[open] .check-manager-tools h3 strong')?.textContent)"
    NAMES = "[...document.querySelectorAll('dialog[open] .baseline-case > strong')].map(e => e.textContent.trim())"
    REMOVES = """[...document.querySelectorAll('dialog[open] .case-actions button')]
        .filter(b => b.getAttribute('aria-label').startsWith('Remove '))"""

    def open_editor(self, run):
        self.workbench(run, "baseline")
        self.until("%s.length" % self.visible(ACTIONS), 3)
        self.click_text(ACTIONS, "Manage checks")
        self.browser.wait_for("document.querySelector('dialog[open].baseline-review .baseline-check-list li')")
        self.assertEqual(self.text("dialog[open] h2"), "Manage checks")

    def count(self):
        return self.browser.evaluate(self.COUNT)

    def server_count(self, run):
        return len(self.world.status(run)["plan"]["baseline_cases"])

    def add(self, words):
        before = self.count()
        self.click_text("dialog[open] .generate-check", words)
        self.until(self.COUNT, before + 1, message="pressing %s adds one check" % words)

    def remove(self, name=None):
        before = self.count()
        pressed = self.browser.evaluate(
            "(() => { const b = %s.find(b => !b.disabled && (%s === null || b.getAttribute('aria-label') === 'Remove ' + %s));"
            " if (b) b.click(); return Boolean(b); })()" % (self.REMOVES, json.dumps(name), json.dumps(name))
        )
        self.assertTrue(pressed, "a check can be removed")
        self.until(self.COUNT, before - 1, message="pressing Remove takes one check away")

    def removes_disabled(self):
        return self.browser.evaluate("%s.map(b => [b.disabled, b.title])" % self.REMOVES)

    def test_an_ordinary_program_keeps_five_to_ten_checks(self):
        run = self.world.editor
        self.open_editor(run)
        helper = self.text("dialog[open] .review-checks .helper")
        self.assertTrue(helper.startswith("Keep 5–10 checks."), helper)
        self.assertEqual(self.texts("dialog[open] .generate-check"), ["Generate a check"])
        self.assertEqual(self.count(), 6)
        while self.count() < 10:
            self.add("Generate a check")
        self.assertEqual(self.browser.evaluate(self.NAMES + ".length"), 10, "ten checks are listed")
        self.assertTrue(
            self.browser.evaluate("document.querySelector('dialog[open] .generate-check').disabled"),
            "at ten checks, Generate a check cannot be pressed",
        )
        self.assertEqual(self.server_count(run), 10, "the server holds what the page shows")
        while self.count() > 5:
            self.remove()
        self.assertEqual(self.removes_disabled(), [[True, "A baseline needs at least five checks."]] * 5)
        self.assertFalse(
            self.browser.evaluate("document.querySelector('dialog[open] .generate-check').disabled"),
            "below ten, a check can be added again",
        )
        self.assertEqual(self.server_count(run), 5)
        self.assertNoErrors()

    def test_a_library_keeps_one_to_ten_of_its_own_tests(self):
        run = self.world.library_editor
        self.open_editor(run)
        helper = self.text("dialog[open] .review-checks .helper")
        self.assertTrue(helper.startswith("These checks are the project's own tests. Keep 1–10."), helper)
        self.assertEqual(self.texts("dialog[open] .generate-check"), ["Add next test"])
        tests = ["sum_small", "sum_empty", "sum_negative", "sum_wraps", "mean_small", "mean_empty"]
        self.assertEqual(self.browser.evaluate(self.NAMES), tests)
        # Every declared test is already a check: asking for one more is refused, in plain words.
        self.allowed = ["/api/actions", "status of 400"]
        self.click_text("dialog[open] .generate-check", "Add next test")
        self.until(
            "document.querySelector('dialog[open] .action-error')?.textContent",
            "Every one of the project's tests is already a check.",
        )
        self.assertEqual(self.count(), 6)
        self.assertEqual(
            len(self.browser.errors), 2, "the refusal is the server's one answer: %s" % self.browser.errors
        )
        self.remove("sum_wraps")
        self.assertNotIn("sum_wraps", self.browser.evaluate(self.NAMES))
        self.add("Add next test")
        self.assertIn("sum_wraps", self.browser.evaluate(self.NAMES), "the test taken out is the one put back")
        while self.count() > 1:
            self.remove()
        self.assertEqual(self.removes_disabled(), [[True, "Keep at least one of the project's tests."]])
        self.assertEqual(self.server_count(run), 1)
        self.assertNoErrors()


@unittest.skipIf(MISSING, MISSING)
class WorkbenchChat(WorkbenchPage, unittest.TestCase):
    """The chat opens from the rail and names what it is about. No message is ever sent here."""

    CHAT = "dialog.explanation-chat[open]"

    def open_chat(self):
        self.workbench(self.world.change, "changes")
        self.browser.wait_for("document.querySelector('.up-core-button[aria-disabled=false]')")
        self.assertEqual(
            self.browser.evaluate("document.querySelector('.up-core-button').getAttribute('aria-label')"),
            "Open Portsmith chat",
        )
        self.browser.click(".up-core-button")
        self.browser.wait_for("document.querySelector('%s .chat-composer .up-topic')" % self.CHAT, 30)

    def test_the_chat_opens_from_the_rail_and_names_its_topic_above_the_message_box(self):
        self.open_chat()
        self.assertEqual(self.text(self.CHAT + " .evidence-title h2"), "Explanation chat")
        self.assertEqual(self.text(self.CHAT + " .up-topic-tag"), "About Change delta.cpp")
        above = self.browser.evaluate(
            "(() => { const t = document.querySelector('%s .up-topic').getBoundingClientRect(),"
            " box = document.querySelector('%s .chat-composer textarea').getBoundingClientRect();"
            " return t.bottom <= box.top + 1 && t.height > 0; })()" % (self.CHAT, self.CHAT)
        )
        self.assertTrue(above, "the topic is named above the message box")
        self.assertEqual(self.browser.evaluate("document.querySelector('%s textarea').value" % self.CHAT), "")
        self.assertTrue(
            self.browser.evaluate("document.querySelector('%s .chat-send button').disabled" % self.CHAT),
            "nothing can be sent before something is written",
        )
        self.assertNoErrors()

    def test_six_side_panels_are_drawn_beside_a_wide_chat_and_not_beside_a_narrow_one(self):
        """Watch the wide chat draw its panels and step the narrow chat through its entrance."""
        record = """(() => { window.__drawn = new Set(); window.__chatReady = false;
            const fill = CanvasRenderingContext2D.prototype.fillText;
            CanvasRenderingContext2D.prototype.fillText = function (text, ...rest) {
                window.__drawn.add(String(text));
                if (text === 'READY' && this.globalAlpha === 1 && this.canvas.matches('.up-field')) {
                    window.__chatReady = true;
                }
                return fill.call(this, text, ...rest);
            };
        })()"""
        # The chat exposes upFrame for stepping its picture. Its entrance uses 3.2 seconds
        # of animation time and caps a step at 50 ms. Advance through it even if Chrome
        # would normally deliver frames slowly or skip drawing some of its callbacks.
        finish_entrance = """(() => {
            const frame = document.querySelector('dialog.explanation-chat[open] canvas.up-field').upFrame;
            const next = window.requestAnimationFrame, start = performance.now();
            window.__chatReady = false;
            window.requestAnimationFrame = step => step === frame ? 0 : next.call(window, step);
            try {
                for (let ms = 0; ms <= 4000; ms += 50) frame(start + ms);
            } finally {
                window.requestAnimationFrame = next;
            }
        })()"""
        titles = {"WEATHER", "RUN", "VOICE", "CLOCK", "MODEL"}
        here = {"THIS MAC", "THIS PC", "THIS COMPUTER"}
        all_six = "(%s.every(t => window.__drawn.has(t)) && %s.some(t => window.__drawn.has(t)))" % (
            json.dumps(sorted(titles)),
            json.dumps(sorted(here)),
        )
        recording = self.browser.before_every_page(record)
        try:
            drawn = {}
            for width in (1201, 870):
                self.browser.resize(width, 900)
                self.open_chat()
                if width == 1201:
                    try:
                        self.browser.wait_for(all_six + " && window.__chatReady", 120)
                    except AssertionError:
                        pass  # what was drawn is compared below, so the failure names the panels that are missing
                else:
                    self.browser.wait_for("document.querySelector('dialog[open] canvas.up-field')?.upFrame")
                    self.browser.evaluate(finish_entrance)
                seen = set(self.browser.evaluate("[...window.__drawn]"))
                drawn[width] = sorted(seen & titles) + sorted(seen & here)[:1]
                self.assertTrue(
                    self.browser.evaluate("window.__chatReady"), "the main picture drew READY at %d" % width
                )
                self.assertNoErrors()
            self.assertEqual(len(drawn[1201]), 6, drawn[1201])
            self.assertEqual(drawn[870], [], "no side panel is drawn beside a narrow chat")
        finally:
            self.browser.stop_before_every_page(recording)
            self.browser.resize(1400, 900)
        self.assertTrue(self.world.internet.asked, "the weather was asked of the stand-in, never the internet")

    # Stand in for a browser: each level takes the time given, and nothing is really drawn. The
    # page's own clock is replaced, so a busy computer cannot change the answer.
    PRETEND = """(() => {
        const c = document.querySelector('dialog.explanation-chat[open] canvas.up-field'), frame = c.upFrame;
        const next = window.requestAnimationFrame, pen = CanvasRenderingContext2D.prototype;
        window.requestAnimationFrame = step => step === frame ? 0 : next.call(window, step);
        for (const name of ['fill', 'stroke', 'drawImage', 'fillText', 'fillRect', 'strokeRect', 'arc', 'ellipse'])
            pen[name] = () => {};
        let at = performance.now() + 100, n = 0;
        performance.now = () => at;
        window.pretend = (frames, times, used) => {
            const levels = new Set();
            for (let i = 0; i < frames; i++) {
                const time = times[c.upLevel()];
                at += Array.isArray(time) ? time[n++ % time.length] : time;
                if (used) c.closest('dialog').dispatchEvent(new PointerEvent('pointermove', {clientX: 600, clientY: 400}));
                frame(at);
                if (i >= frames - 200) levels.add(c.upLevel());
                if (pretend.path.at(-1) !== c.upLevel()) pretend.path.push(c.upLevel());
            }
            return {levels: [...levels], resting: c.upStats.resting};
        };
        pretend.path = [c.upLevel()];
    })()"""

    def pretend(self, frames, times, used=False):
        """Run that many frames. Gives each level seen in the last 200, and whether the chat was resting."""
        return self.browser.evaluate(
            "pretend(%d, %s, %s)" % (frames, json.dumps(dict(enumerate(times))), json.dumps(used))
        )

    def pretend_browser(self, cores=8, starts_at=2):
        """Open a new chat on a computer with this many cores and 8 GB of memory. The chat looks at
        both to choose its first level, so the test must not use the real computer's: GitHub's Linux
        runners started at level 1, and these tests failed there before they had begun."""
        computer = self.browser.before_every_page(
            "for (const [name, value] of [['hardwareConcurrency', %d], ['deviceMemory', 8]])"
            " Object.defineProperty(Navigator.prototype, name, {configurable: true, get: () => value});" % cores
        )
        self.addCleanup(self.browser.stop_before_every_page, computer)
        self.workbench(self.world.change, "changes")
        self.browser.evaluate("localStorage.removeItem('portsmith-chat-quality')")
        self.open_chat()
        self.browser.wait_for("document.querySelector('dialog[open] canvas.up-field')?.upFrame")
        self.assertEqual(self.browser.evaluate("[navigator.hardwareConcurrency, navigator.deviceMemory]"), [cores, 8])
        self.assertEqual(self.browser.evaluate("document.querySelector('canvas.up-field').upLevel()"), starts_at)
        self.browser.evaluate(self.PRETEND)

    def test_the_chat_draws_less_where_it_is_choppy_and_does_not_keep_changing(self):
        """In Firefox and Safari the full picture was choppy. The chat never drew less, because it
        rested first, and resting counts slow frames as normal. The times (in milliseconds, for
        levels 0, 1 and 2) are what we measured in those browsers on 30 November 2026."""
        steady = {"levels": [1], "resting": True}
        for name, times in (("Firefox", [33, 31, 49]), ("Safari", [33, [17, 33], 40])):
            with self.subTest(name):
                self.pretend_browser()
                self.assertEqual(self.pretend(500, times), steady, "nobody is using it, and it must still draw less")
                self.assertEqual(self.pretend(1500, times), steady, "resting must not look like a fast computer")
                self.assertEqual(self.pretend(600, times, used=True)["levels"], [1])
                self.assertEqual(self.browser.evaluate("localStorage.getItem('portsmith-chat-quality')"), "1")

    def test_a_small_computer_starts_with_less_and_draws_more_once_it_proves_fast(self):
        for cores, starts_at in ((4, 1), (5, 2)):
            with self.subTest(cores=cores):
                self.pretend_browser(cores, starts_at)
        self.pretend_browser(4, 1)
        fast = [33, 17, 17]
        self.assertEqual(self.pretend(900, fast), {"levels": [1], "resting": True}, "resting proves nothing")
        self.assertEqual(self.pretend(900, fast, used=True)["levels"], [2])

    def test_the_chat_is_drawn_once_a_second_when_nobody_is_there(self):
        self.open_chat()
        self.browser.wait_for("document.querySelector('dialog[open] canvas.up-field')?.upFrame")
        self.browser.evaluate(
            """(() => {
              const c = document.querySelector('dialog[open] canvas.up-field'), now = performance.now.bind(performance);
              const pen = c.getContext('2d'), clear = pen.clearRect;
              c.upQuality(1);      // held at one level: a slow computer stays awake while the chat chooses its level
              window.drawn = 0; window.later = 0; performance.now = () => now() + later;
              pen.clearRect = function (...box) {window.drawn++; return clear.apply(this, box);};
            })()"""
        )
        # Nothing else in the chat or behind it is left to the browser either.
        self.browser.wait_for(
            "!document.getAnimations().some(a => a.playState === 'running' && a.effect.getComputedTiming().iterations === Infinity)",
            30,
        )
        self.browser.settle(5)  # the chat counts as opening for its first few seconds
        self.browser.evaluate("later = 130000, true")
        self.browser.settle(1.5)
        count = "(drawn = 0, new Promise(done => setTimeout(() => done(drawn), 3000)))"
        self.assertIn(self.browser.evaluate(count), (2, 3, 4), "its clock must stay right, and no more than that")
        self.browser.evaluate(
            "document.querySelector('%s').dispatchEvent(new PointerEvent('pointermove', {clientX: 9, clientY: 9}))"
            % self.CHAT
        )
        self.assertGreater(self.browser.evaluate(count), 8, "it must start again at once")

    def test_the_chat_keeps_its_full_picture_where_drawing_less_would_not_help(self):
        saving_power, fast = [33, 33, 33], [33, 17, 17]
        very_slow = [36, 49, 88]  # drawing as Firefox does, on a computer 1.8 times slower
        for name, times in (("saving power", saving_power), ("fast", fast)):
            with self.subTest(name):
                self.pretend_browser()
                self.assertEqual(self.pretend(900, times), {"levels": [2], "resting": True})
                self.assertEqual(self.pretend(600, times, used=True)["levels"], [2])
        with self.subTest("level 1 helps, and level 0 does not"):
            self.pretend_browser()
            self.assertEqual(self.pretend(1500, [55, 60, 90]), {"levels": [1], "resting": True})
            path = self.browser.evaluate("pretend.path")
            self.assertEqual(path, [2, 1, 0, 1], "it must go back one level, not to the full picture")
        with self.subTest("very slow, then fast again"):
            self.pretend_browser()
            self.assertEqual(self.pretend(900, very_slow)["levels"], [0])
            self.assertEqual(self.pretend(900, [17, 17, 17], used=True)["levels"], [2])


class ChatTurnedOffInSettings(WorkbenchPage, unittest.TestCase):
    """Settings can turn the Portsmith chat off, or only its animation, its weather, and the background.

    Chat off, no control that opens the chat is shown on any page, and its 3D scene is never fetched.
    Animation off, the chat opens and works without its scene, and its button holds still. Weather
    off, the chat never asks for the weather. Background off, what is behind a page is drawn once and
    holds still. Turned back on, each is back. The choices are kept in the browser, so each test ends
    by putting them back as a browser starts: on.
    """

    # Every control that opens the chat, by what it says to a person (its label, else its words).
    WAYS_IN = ["Open Portsmith chat", "Ask for explanation", "Why this change?", "Ask the Explainer"]
    SHOWN = """[...document.querySelectorAll('button, a[href], [role=button]')].filter(e => e.getClientRects().length)
        .map(e => e.getAttribute('aria-label') || e.textContent.trim().replace(/\\s+/g, ' '))
        .filter(t => %s.includes(t) || t.startsWith('Explain ')).sort()"""
    FETCHED = "performance.getEntriesByType('resource').some(e => new URL(e.name).pathname === %s)"
    # The older project page shows its button only for some projects; shown or not, a style must hide it.
    OLDER_BUTTON = """(() => { const b = document.querySelector('#explainer-button'); b.hidden = false;
        return getComputedStyle(b).display; })()"""
    CHAT = "dialog.explanation-chat[open]"
    GREYED = "['#animation-switch', '#weather-switch'].map(s => document.querySelector(s).disabled)"
    SPHERE = "Boolean(document.querySelector('.up-core-button > .up-orb-live'))"
    WEATHER_WORDS = "document.querySelector('%s [data-role=weather-in-words]')?.textContent" % CHAT

    def tearDown(self):
        for key in (
            "portsmith-chat",
            "portsmith-chat-animation",
            "portsmith-weather",
            "portsmith-background-animation",
        ):
            self.browser.evaluate("localStorage.removeItem('%s')" % key)

    def fetched(self, path):
        return self.browser.evaluate(self.FETCHED % json.dumps(path))

    def ways_in(self, stage, off=False):
        """What opens the chat at this stage, once the page has had time to fetch the chat's scene.
        Off, the stage's row of actions is the same less any way into the chat."""
        want = STAGES[stage]
        self.workbench(self.run_of(want["run"]), want["stage"])
        actions = [a for a in want["actions"] if not (off and a in self.WAYS_IN)]
        self.until("%s.map(e => e.textContent.trim().replace(/\\s+/g, ' '))" % self.visible(ACTIONS), actions)
        self.browser.settle(5.0)  # the scene is fetched once the page is idle, within four seconds
        self.assertNoErrors()
        return self.browser.evaluate(self.SHOWN % json.dumps(self.WAYS_IN)), self.fetched("/__up/chat3d.js")

    def older_page(self):
        self.open("/workspace.html?project=" + self.world.change.project, "document.querySelector('#explainer-button')")
        return self.browser.evaluate(self.OLDER_BUTTON)

    def flip(self, switch, now):
        """Turn a switch under App in Settings on or off, from the other position.

        The switch is in the page before the page's script has read the saved choice and listens to it,
        so the click waits for that: on a slow machine (GitHub's Linux ones) an earlier click was lost."""
        self.open("/settings.html", "document.querySelector('#%s')?.onchange" % switch)
        self.assertEqual(self.browser.evaluate("document.querySelector('#%s').checked" % switch), not now)
        self.browser.click("#" + switch)
        self.assertEqual(self.browser.evaluate("document.querySelector('#%s').checked" % switch), now)
        self.assertNoErrors()

    def open_chat(self):
        self.workbench(self.world.change, "changes")
        self.browser.wait_for("document.querySelector('.up-core-button[aria-disabled=false]')")
        self.browser.click(".up-core-button")
        self.browser.wait_for("document.querySelector('%s canvas.up-field')?.upFrame" % self.CHAT, 30)

    def test_off_hides_every_way_into_the_chat_and_on_brings_each_back(self):
        stages = ("Review with a proposed change", "waiting at Baseline")
        on = {stage: self.ways_in(stage) for stage in stages}
        # On (as a browser starts), the chat's ways in are there and its scene is fetched, so the
        # checks below would see each of them if it were wrongly left on.
        shown_on = sorted({way for ways, _ in on.values() for way in ways})
        self.assertIn("Open Portsmith chat", shown_on)
        self.assertIn("Why this change?", shown_on)
        self.assertTrue(all(scene for _, scene in on.values()), "the chat's scene was not fetched")
        self.assertNotEqual(self.older_page(), "none")

        self.flip("chat-switch", False)
        self.assertEqual(self.browser.evaluate("localStorage.getItem('portsmith-chat')"), "off")
        # With no chat, its animation and its weather would change nothing, so they are greyed out.
        self.assertEqual(self.browser.evaluate(self.GREYED), [True, True])
        for stage in stages:
            with self.subTest(stage):
                self.assertEqual(self.ways_in(stage, off=True), ([], False))
                self.assertFalse(self.browser.evaluate("Boolean(document.querySelector('.up-core-button'))"))
        self.assertEqual(self.older_page(), "none")

        self.flip("chat-switch", True)
        self.assertIsNone(self.browser.evaluate("localStorage.getItem('portsmith-chat')"))
        self.assertEqual({stage: self.ways_in(stage) for stage in stages}, on)
        self.assertNotEqual(self.older_page(), "none")

    def test_weather_off_means_the_chat_never_asks_for_it(self):
        # On (as a browser starts), the chat asks, and says the weather in words for a screen reader.
        self.open_chat()
        self.until("(%s || '').startsWith('Weather in Lisbon: ')" % self.WEATHER_WORDS, True)
        self.assertTrue(self.fetched("/api/weather"))
        # Turned off while the chat is open (as from Settings in another tab), it says so at once.
        self.browser.evaluate("import('/shared/weather-setting.js').then(m => m.setWeatherOn(false))")
        self.until(self.WEATHER_WORDS, "Weather is turned off in Settings.")
        # And back on, it asks again.
        self.browser.evaluate("import('/shared/weather-setting.js').then(m => m.setWeatherOn(true))")
        self.until("(%s || '').startsWith('Weather in Lisbon: ')" % self.WEATHER_WORDS, True)

        self.flip("weather-switch", False)
        self.assertEqual(self.browser.evaluate("localStorage.getItem('portsmith-weather')"), "off")
        asked = len(self.world.internet.asked)
        self.open_chat()
        self.until(self.WEATHER_WORDS, "Weather is turned off in Settings.")
        self.browser.settle(3.0)
        self.assertFalse(self.fetched("/api/weather"), "the chat asked for the weather while it was off")
        self.assertEqual(len(self.world.internet.asked), asked)
        self.assertNoErrors()

        self.flip("weather-switch", True)
        self.open_chat()
        self.until("(%s || '').startsWith('Weather in Lisbon: ')" % self.WEATHER_WORDS, True)
        self.assertTrue(self.fetched("/api/weather"))

    def test_animation_off_keeps_the_chat_and_leaves_out_its_scene(self):
        # On (as a browser starts), the chat's button is the moving sphere, and the chat has its scene.
        self.open_chat()
        self.assertTrue(self.browser.evaluate(self.SPHERE))

        self.flip("animation-switch", False)
        self.assertEqual(self.browser.evaluate("localStorage.getItem('portsmith-chat-animation')"), "off")
        # The weather is drawn in the scene, so with no scene it would change nothing.
        self.assertEqual(self.browser.evaluate(self.GREYED), [False, True])
        self.workbench(self.world.change, "changes")
        self.browser.wait_for("document.querySelector('.up-core-button[aria-disabled=false]')")
        self.assertFalse(self.browser.evaluate(self.SPHERE))
        self.assertEqual(
            self.browser.evaluate(
                "[...document.querySelectorAll('.up-core-button svg :is(.arc, .heart)')]"
                ".map(e => e.getClientRects().length > 0 && getComputedStyle(e).animationName)"
            ),
            ["none", "none"],
            "the button shows its drawn icon, holding still",
        )
        # The chat opens, and can be written in, as before.
        self.browser.click(".up-core-button")
        self.browser.wait_for("document.querySelector('%s .chat-composer textarea')" % self.CHAT, 30)
        self.assertEqual(self.text(self.CHAT + " .evidence-title h2"), "Explanation chat")
        self.browser.settle(5.0)  # long enough for the scene to be fetched and drawn, were it still on
        self.assertFalse(self.browser.evaluate("Boolean(document.querySelector('%s canvas.up-field'))" % self.CHAT))
        self.assertFalse(self.fetched("/__up/chat3d.js"), "the scene was fetched")
        self.assertFalse(self.fetched("/api/weather"), "the weather was asked for")
        self.assertNoErrors()

        self.flip("animation-switch", True)
        self.assertEqual(self.browser.evaluate(self.GREYED), [False, False])
        self.open_chat()
        self.assertTrue(self.browser.evaluate(self.SPHERE))

    # What moves behind a page: the star field's pixels (a sample of them, folded into one number)
    # and the turn of the processor chip.
    BACKGROUND = """(() => { const c = document.querySelector('canvas.up-space'), cpu = document.querySelector('.up-cpu');
        let sum = 0;
        if (c && c.width) { const d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data;
            for (let i = 0; i < d.length; i += 97) sum = (sum * 31 + d[i]) % 1000000007; }
        return {stars: c ? sum : null, chip: cpu ? cpu.style.getPropertyValue('--ry') : null}; })()"""

    def background(self):
        """Two readings of what is behind the Workbench, two seconds apart."""
        self.workbench(self.world.change, "changes")
        self.browser.settle(3.0)
        first = self.browser.evaluate(self.BACKGROUND)
        self.browser.settle(2.0)
        self.assertNoErrors()
        return first, self.browser.evaluate(self.BACKGROUND)

    def test_background_off_draws_it_once_and_holds_it_still(self):
        # On (as a browser starts), the stars move and the processor turns, so the check below
        # would see either of them move if it were wrongly left on.
        first, second = self.background()
        self.assertNotEqual(first["stars"], second["stars"], "the stars move while the background is on")
        self.assertNotEqual(first["chip"], second["chip"], "the processor turns while the background is on")

        self.flip("background-switch", False)
        self.assertEqual(self.browser.evaluate("localStorage.getItem('portsmith-background-animation')"), "off")
        first, second = self.background()
        self.assertNotIn(first["stars"], (None, 0), "the stars are drawn once")
        self.assertEqual(first, second, "the background holds still")

        self.flip("background-switch", True)
        first, second = self.background()
        self.assertNotEqual(first["stars"], second["stars"])
        self.assertNotEqual(first["chip"], second["chip"])


if __name__ == "__main__":
    unittest.main()
