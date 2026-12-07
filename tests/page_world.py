"""a temp Portsmith for the page self-tests, with runs stopped where a person stops.

it's all stand-ins: the model is `StandInModel` (answers from memory), GitHub is `standin_github`
(Portsmith's own GitHub code answered from memory, the real worker writing results), every "who's
signed in" is answered here, and the chat's weather, the one thing Portsmith asks the internet for
by itself, is answered by `test_weather.Internet`. nothing's built, nothing's sent. the workspace
lives in a temp folder and gets thrown away.

`PageChecks` holds what the page self-tests share: opening a page, waiting for a condition with a
clear message, reading what's shown, and the rule that a page reports no errors.

used by test_workbench_pages.py and test_other_pages.py.
"""

import importlib.util
import json
import shutil
import tempfile
import threading
import time
import urllib.request
from pathlib import Path
from threading import Event
from types import SimpleNamespace
from unittest.mock import patch

import standin_github as github
from browser import find_chrome
from test_real_projects import LIBRARY, archive
from test_remote_build import TEST_NAMES
from test_weather import Internet
from test_whole_check import EXAMPLE, PERSON, STAND_IN_ACCOUNT, StandInModel, answer, the_real_fix

from mission_control_next import application as app
from mission_control_next.web_api import weather
from mission_control_next.storage import settings
from mission_control_next.workflow.guided import journey, journey_execution

try:
    from mission_control_next.web_api.server import Server
except ImportError:  # FastAPI and Uvicorn come with `install/mission_control.py install`
    Server = None

SHOPPING = EXAMPLE.with_name("shopping-total.zip")
NOT_SIGNED_IN = {"connected": False, "ready": False, "state": "disconnected"}
# a project name way too long for one line of any list.
LONG_NAME = "Thermal drift sensor decoder for the north wing cold storage loggers, second revision"
QUESTION = "Which byte order does the logger write the delta in?"
FAILING = TEST_NAMES[:2]  # the target checks that fail in the failed run

# why the page self-tests are skipped here, or None when everything they need is installed.
MISSING = (
    "needs Chrome or Chromium"
    if not find_chrome()
    else (
        "needs the app's installed packages"
        if not (Server and importlib.util.find_spec("reportlab"))
        else ("needs the clang compiler" if not shutil.which("clang") else None)
    )
)


def a_question(context):
    """the model's answer when it has to ask before it can propose anything."""
    reply = answer(context, [], decision="needs_information")
    reply["questions"] = [{"id": "byte_order", "question": QUESTION, "why_required": "The decoder depends on it."}]
    return reply


def stand_ins(internet, connections):
    """answer every "who's signed in" from `connections`, and the weather from `internet`."""

    def check(provider, workspace=None):
        return dict(connections[provider], provider=provider)

    return [
        patch.object(weather, "_fetch", internet),
        patch.dict("os.environ", {"PORTSMITH_WEATHER": ""}),
        patch("mission_control_next.ai.codex.connection.codex_binding", return_value=dict(STAND_IN_ACCOUNT)),
        patch(
            "mission_control_next.github.jobs.github_account.github_binding",
            side_effect=lambda workspace, binding: (binding, None),
        ),
        patch.object(app, "connection_status", lambda workspace=None: {p: check(p) for p in connections}),
        patch.object(app, "connection_check", check),
        patch.object(
            app,
            "comparison_availability",
            lambda refresh=False, workspace=None: {"available": False, "claude": check("claude")},
        ),
    ]


class World:
    """a temp workspace and a server for it. call `close()` when done.

    with `runs` it also holds a run stopped at each stage a person stops at (about half a minute to
    make); without, only saved projects and a draft. `connections` = what each account reports when
    asked; `chosen` = accounts saved as chosen in Settings (GitHub's always chosen when there are runs:
    they need it).
    """

    def __init__(self, runs=True, connections=None, chosen=()):
        self.internet = Internet()
        self.connections = connections or {name: dict(NOT_SIGNED_IN) for name in ("codex", "github", "claude")}
        self.server = self.folder = None
        self.patches = stand_ins(self.internet, self.connections)
        for one in self.patches:
            one.start()
        try:
            self.folder = tempfile.TemporaryDirectory(prefix="portsmith-pages-")
            self.workspace = Path(self.folder.name) / "workspace"
            self.workspace.mkdir()
            app.initialize(self.workspace)
            if "codex" in chosen:
                account = {"email": "stand-in@example.test", "type": "chatgpt"}
                codex = {"provider": "codex", "active": True, "id": "stand-in-codex", "account": account}
                settings.save(self.workspace, dict(settings.load(self.workspace), codex=codex))
            if "github" in chosen and not runs:
                github.connect(self.workspace)
            if runs:
                self._runs()
            else:
                app.import_submission(
                    EXAMPLE.name, EXAMPLE.read_bytes(), LONG_NAME + " draft", self.workspace, draft=True
                )
            # saved projects never checked, one with a name too long for one line.
            app.import_submission(SHOPPING.name, SHOPPING.read_bytes(), "Shopping Total", self.workspace)
            app.import_submission(EXAMPLE.name, EXAMPLE.read_bytes(), LONG_NAME, self.workspace)
            self._serve()
        except BaseException:
            self.close()
            raise

    def _runs(self):
        workspace = self.workspace
        # one stand-in GitHub for every run: a target run reads the baseline recorded before it.
        client = github.StandInGitHub(workspace, github.connect(workspace), github.tests(TEST_NAMES))

        def advance(run, model=None, failing=()):
            def remote(workspace, root, value, token):
                return journey_execution.run(workspace, root, value, token=token, github=client)

            client.script = github.tests(TEST_NAMES, failing=failing)
            provider = model or StandInModel(the_real_fix)
            return journey.advance(workspace, run.run, provider=provider, token=Event(), remote=remote)

        def decide(run, decision, options=None):
            value = journey.status(workspace, run.run)
            return journey.decide(
                workspace, run.run, value["decision_hash"], decision, PERSON, options=options, defer=True
            )

        def start(name, raw=None, file=EXAMPLE.name, original="linux-x64"):
            raw = EXAMPLE.read_bytes() if raw is None else raw
            project = app.import_submission(file, raw, name, workspace, draft=True)["project"]["id"]
            started = app.start_journey(project, original, "linux-arm64", "", "codex", None, None, workspace)
            return SimpleNamespace(project=project, run=started["root"]["id"], name=name)

        # waiting at Baseline: an ordinary program, nothing decided yet.
        self.baseline = start("Thermal Drift baseline")
        # same, kept apart for the check editor, which changes the run's checks.
        self.editor = start("Thermal Drift checks")
        # a library whose checks are its own tests, waiting at Baseline; and one for the editor.
        self.library = start("Tally library", archive(LIBRARY), "tally.zip")
        self.library_editor = start("Tally library checks", archive(LIBRARY), "tally.zip")

        # at Review with a proposed change.
        self.change = start("Thermal Drift review", original="unknown")
        decide(self.change, "baseline_skip")
        advance(self.change)

        # at Review with a model's question instead of a change.
        self.question = start("Thermal Drift question", original="unknown")
        decide(self.question, "baseline_skip")
        advance(self.question, StandInModel(a_question))

        # after a failed target run: baseline recorded, change accepted, two checks fail on the target, and
        # the person asked to review a failure before anything goes to a model. `failed` is where the run
        # stops; `failed_review` is one step on, where they chose to look at the target checks again and
        # decide what to do.
        def failed_run(name):
            run = start(name)
            decide(run, "baseline_capture")
            advance(run)
            decide(run, "apply")
            decide(run, "test", {"review_failure": True})
            advance(run, failing=FAILING)
            return run

        self.failed = failed_run("Thermal Drift failed")

        # a failed target run with no model, like a real library ran (mio, Linux to Windows): the original
        # builds, the person keeps the source after the local inspection, and the target's tests fail. the
        # local inspection of the same source had stopped at a header this computer doesn't have, so both are
        # true at once.
        def failed_without_a_model(name):
            run = start(name)
            # this one is as saved before the two computers were compared: it has to look the same.
            with patch("mission_control_next.llvm_clang.local_analysis._read_as_both"):
                decide(run, "baseline_capture", {"inspect_only": True})
                advance(run)
            decide(run, "keep_after_analysis")
            decide(run, "test")
            advance(run, failing=FAILING)
            return run

        self.failed_unread = failed_without_a_model("Thermal Drift failed unread")
        self.failed_review = failed_run("Thermal Drift failed review")
        decide(self.failed_review, "keep_after_analysis")

        # finished, every check matching.
        self.finished = start("Thermal Drift")
        decide(self.finished, "baseline_capture")
        advance(self.finished)
        decide(self.finished, "apply")
        decide(self.finished, "test")
        advance(self.finished)

    def _serve(self):
        self.server = Server(("127.0.0.1", 0), self.workspace)
        self.address = "http://127.0.0.1:%d" % self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        for _ in range(200):
            try:
                urllib.request.urlopen(self.address + "/manifest.json", timeout=1).close()
                return
            except OSError:
                time.sleep(0.05)
        raise RuntimeError("The temporary Portsmith did not start.")

    def get(self, path):
        """what the server answers, read without the browser."""
        with urllib.request.urlopen(self.address + path, timeout=30) as reply:
            return json.load(reply)

    def status(self, run):
        """read the guided check status the page gets during a browser test."""
        return self.get("/api/journey?id=" + run.run)

    def close(self):
        """stop the test server and let go of its stand-ins and temp workspace."""
        if self.server:
            self.server.shutdown()
            self.thread.join(timeout=5)
            self.server.server_close()
        for one in reversed(self.patches):
            one.stop()
        if self.folder:
            self.folder.cleanup()


class PageChecks:
    """what the page self-tests share. a test class sets `world` and `browser` in setUpClass."""

    world = browser = None
    allowed = ()  # errors a test expects: one containing any of these words isn't counted

    def setUp(self):
        """start a browser test with an empty list of allowed extra requests."""
        self.allowed = []

    def open(self, path, ready, seconds=40):
        """open a fixture page once its ready condition is true."""
        self.browser.goto(self.world.address + path, ready, seconds)
        return self.browser

    def workbench(self, run, stage):
        """open the Workbench on a run and wait till it shows that stage with its controls drawn."""
        return self.open(
            "/journey.html?project=%s&journey=%s" % (run.project, run.run),
            "document.querySelector('#codex-shell[data-stage=%s] .header-choices :is(button, a)')" % stage,
        )

    def until(self, script, expected, seconds=30, message=""):
        """wait till `script` gives `expected`; fail with what was seen last if it never does."""
        deadline, seen = time.monotonic() + seconds, None
        while True:
            self.browser.settle(0.2)
            try:
                seen = self.browser.evaluate(script)
            except RuntimeError as error:
                seen = "script failed: %s" % error
            if seen == expected or time.monotonic() > deadline:
                break
        self.assertEqual(seen, expected, message or ("waited %ds for: %s" % (seconds, script)))
        return seen

    def text(self, selector):
        """the words in the element as written (not as styled: capitals drawn by a style stay small)."""
        return self.browser.evaluate(
            "(() => { const e = document.querySelector(%s); if (!e) return null;"
            " const words = n => n.nodeType === 3 ? n.textContent : [...n.childNodes].map(words).join(' ');"
            " return words(e).replace(/\\s+/g, ' ').trim(); })()" % json.dumps(selector)
        )

    def texts(self, selector):
        """collect visible text or accessible labels for browser assertions."""
        return self.browser.evaluate(
            "[...document.querySelectorAll(%s)].filter(e => e.getClientRects().length)"
            ".map(e => (e.textContent.trim() || e.getAttribute('aria-label') || '').replace(/\\s+/g, ' '))"
            % json.dumps(selector)
        )

    def click_text(self, selector, words):
        """press the visible control under `selector` whose words are exactly `words`."""
        found = self.browser.evaluate(
            "(() => { const e = [...document.querySelectorAll(%s)].find(e => e.getClientRects().length &&"
            " (e.textContent.trim() || e.getAttribute('aria-label')) === %s); if (e) e.click(); return Boolean(e); })()"
            % (json.dumps(selector), json.dumps(words))
        )
        self.assertTrue(found, "nothing to press called %r under %s" % (words, selector))
        self.browser.settle(0.3)

    def assertNoErrors(self):
        """no script error, console error or failed request since the page opened."""
        self.browser.settle(1.0)
        unexpected = [e for e in self.browser.errors if not any(words in e for words in self.allowed)]
        self.assertEqual(unexpected, [], "the page reported errors")
