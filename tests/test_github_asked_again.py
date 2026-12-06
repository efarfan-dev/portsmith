"""When GitHub does not answer a question, Portsmith asks again. What starts a build is never sent twice.

On 5 December 2026 GitHub answered 502 to one status read after another while its machines went on running
our builds. Each one stopped a check with "CLI operation stopped without a classified HTTP response", and a
person had to resume it. Three real checks that afternoon needed five resumes between them. Every resume
then found the run where it was: nothing had been wrong with it.

A question changes nothing at GitHub, so it can be asked again. A send is different: one that fails may have
arrived, and a second would start a second build on the owner's minutes. These self-tests hold the two
apart. They try to get a send repeated, a question repeated for ever, and a real refusal (the sign-in, the
permissions, a missing repository) asked again as if it might pass.

GitHub is played by the stand-in (standin_github.py); nothing is built and nobody is asked.
"""

import logging
import re
import unittest
from pathlib import Path
from unittest.mock import patch

import standin_github as github
import test_remote_build as remote

from mission_control_next.github import account, jobs
from mission_control_next.workflow.guided import journey
from mission_control_next.workflow.records import journal

WORKFLOW = Path(github.wire.WORKFLOW).name
RUN_BY_ITS_NUMBER = r"^actions/runs/\d+$"
LIST_OF_RUNS = r"^actions/workflows/" + re.escape(WORKFLOW) + r"/runs\?"
THE_SEND = r"^actions/workflows/" + re.escape(WORKFLOW) + r"/dispatches$"
QUESTIONS = {
    "the run, by its number": RUN_BY_ITS_NUMBER,
    "the list of runs": LIST_OF_RUNS,
    "the list of a run's results": r"^actions/runs/\d+/artifacts\?",
    "the results themselves": r"^actions/artifacts/\d+/zip$",
    "the run's log": r"^actions/runs/\d+/attempts/1/logs$",
}


def failure(said=b"gh: HTTP 502"):
    """What Portsmith's GitHub client raises when the CLI fails saying `said`."""
    return account.GitHubOperationError(["api", "repos/example-owner/portability-tests/x"], 1, said)


def failing(route, *failures):
    """Trouble for the stand-in GitHub: the next times `route` is asked for, it fails, one failure each."""
    left, asked = list(failures), []

    def trouble(*what):
        asked_route = what[-3]  # (route, data, method), after the stand-in itself when it is set for all of them
        if not re.search(route, asked_route):
            return None
        asked.append(asked_route)
        return left.pop(0) if left else None

    trouble.asked = asked
    return trouble


class WhichFailuresMayPass(unittest.TestCase):
    """Only a failure that says nothing about what was asked."""

    def test_a_server_error_a_lost_connection_and_no_answer_at_all_may_pass(self):
        for said in (
            b"gh: HTTP 500",
            b"gh: HTTP 502",
            b"gh: HTTP 503",
            b"gh: HTTP 504",
            b"dial tcp: lookup api.github.com: no such host",
            b"could not resolve host",
            b"network is unreachable",
            b"connection refused",
            b"failed to connect",
            b"",
            b"unexpected end of JSON input",
        ):
            with self.subTest(said):
                self.assertIs(failure(said).may_pass, True)

    def test_an_answer_about_the_request_and_a_fault_on_this_computer_are_final(self):
        for said in (
            b"gh: HTTP 401",
            b"gh: HTTP 403",
            b"gh: HTTP 404",
            b"gh: HTTP 409",
            b"gh: HTTP 422",
            b"gh: HTTP 429",
            b"open /x: permission denied",
            b"operation not permitted",
            b"read-only file system",
            b"x509: certificate signed by unknown authority",
            b"tls handshake failure",
            b"could not read the cache",
            # A status GitHub did give decides, whatever else the CLI printed with it.
            b"gh: HTTP 403 (connection refused)",
            b"gh: HTTP 404: could not resolve to a Repository",
        ):
            with self.subTest(said):
                self.assertIs(failure(said).may_pass, False)

    def test_a_server_error_is_called_one(self):
        said = str(failure(b"gh: HTTP 502"))
        self.assertTrue(
            said.startswith("GitHub GitHub API retrieval failed: GitHub's servers had an error (exit 1, HTTP 502). ")
        )
        self.assertTrue(
            said.endswith("Saved account, review and run retained; no redispatch or automatic account switch.")
        )
        self.assertNotIn("without a classified", said)

    def test_the_other_failures_are_worded_as_they_were(self):
        self.assertIn("failed: sign-in expired or was revoked (exit 1, HTTP 401).", str(failure(b"gh: HTTP 401")))
        self.assertIn("failed: network connection failed (exit 1).", str(failure(b"no such host")))
        self.assertIn(
            "failed: CLI operation stopped without a classified HTTP response (exit 1).", str(failure(b"something"))
        )
        self.assertIn(
            "failed: CLI operation stopped without a classified HTTP response (exit 1, HTTP 418).",
            str(failure(b"gh: HTTP 418")),
        )


class AQuestionIsAskedAgain(unittest.TestCase):
    """The GitHub client itself, with the stand-in for the network."""

    def setUp(self):
        binding = {"repository": dict(github.REPOSITORY), "worker": {"commit": github.WORKER_COMMIT, "files": {}}}
        self.client = github.StandInGitHub(None, binding, None)
        self.client.runs[7] = {"id": 7, "status": "completed"}
        waited = patch.object(jobs, "wait_before_asking_again")
        self.waited = waited.start()
        self.addCleanup(waited.stop)

    def waits(self):
        return [call.args[0] for call in self.waited.call_args_list]

    def ask(self, *failures):
        self.client.trouble = failing(RUN_BY_ITS_NUMBER, *failures)
        return self.client.read("actions/runs/7")

    def asked(self):
        return len(self.client.trouble.asked)

    def test_nothing_waits_when_github_answers(self):
        self.assertEqual(self.ask(), {"id": 7, "status": "completed"})
        self.assertEqual((self.asked(), self.waits()), (1, []))

    def test_one_failure_and_the_answer_comes_on_the_second_asking(self):
        with self.assertLogs("mission_control_next.github", "WARNING") as log:
            self.assertEqual(self.ask(failure()), {"id": 7, "status": "completed"})
        self.assertEqual((self.asked(), self.waits()), (2, [2]))
        self.assertEqual(
            [record.getMessage() for record in log.records],
            [
                "GitHub did not answer (GitHub API retrieval, HTTP 502). Asking again in 2 seconds; "
                "what starts a build is never repeated."
            ],
        )

    def test_the_log_says_nothing_when_github_answers_or_refuses(self):
        with patch.object(logging.getLogger("mission_control_next.github"), "warning") as written:
            self.ask()
            with self.assertRaises(account.GitHubOperationError):
                self.ask(failure(b"gh: HTTP 403"))
        written.assert_not_called()

    def test_it_is_asked_again_three_times_and_no_more(self):
        self.assertEqual(self.ask(failure(), failure(b"no such host"), failure(b"gh: HTTP 503"))["id"], 7)
        self.assertEqual((self.asked(), self.waits()), (4, [2, 5, 10]))
        last = failure(b"gh: HTTP 504")
        with self.assertRaises(account.GitHubOperationError) as stopped:
            self.ask(failure(), failure(), failure(), last)
        self.assertIs(stopped.exception, last, "the failure that stands is the last one GitHub gave")
        self.assertEqual(self.asked(), 4)
        self.assertEqual(self.waits(), [2, 5, 10, 2, 5, 10])
        self.assertEqual(jobs.ASK_AGAIN_AFTER, (2, 5, 10), "17 seconds in all, and then the run stops as before")

    def test_a_refusal_is_not_asked_again(self):
        for said in (b"gh: HTTP 401", b"gh: HTTP 403", b"gh: HTTP 404", b"x509: certificate has expired"):
            with self.subTest(said):
                with self.assertRaises(account.GitHubOperationError):
                    self.ask(failure(said))
                self.assertEqual((self.asked(), self.waits()), (1, []))

    def test_a_log_that_is_not_there_yet_is_asked_for_again(self):
        """GitHub answers "not found" for the log of a run it has just called finished, until the log is
        there. On 5 December 2026 a check of libyaml stopped on that, seconds after its run ended."""
        self.client.logs_by_run[7] = "PROJECT_EVIDENCE x\n"
        self.client.trouble = failing(QUESTIONS["the run's log"], failure(b"gh: Not Found (HTTP 404)\n"))
        with self.assertLogs("mission_control_next.github", "WARNING") as log:
            self.assertIn(b"PROJECT_EVIDENCE x", self.client.logs(7))
        self.assertEqual((self.asked(), self.waits()), (2, [2]))
        self.assertEqual(
            [record.getMessage() for record in log.records],
            [
                "GitHub does not have it yet (GitHub API retrieval, HTTP 404). Asking again in 2 seconds; "
                "what starts a build is never repeated."
            ],
        )

    def test_a_log_that_never_comes_is_asked_for_three_more_times_and_then_the_answer_stands(self):
        self.client.logs_by_run[7] = "x\n"
        last = failure(b"gh: Not Found (HTTP 404)\n")
        self.client.trouble = failing(QUESTIONS["the run's log"], *[failure(b"gh: Not Found (HTTP 404)\n")] * 3, last)
        with self.assertRaises(account.GitHubOperationError) as stopped:
            self.client.logs(7)
        self.assertIs(stopped.exception, last)
        self.assertIn("unavailable or hidden by permissions (exit 1, HTTP 404)", str(stopped.exception))
        self.assertEqual((self.asked(), self.waits()), (4, [2, 5, 10]))

    def test_only_not_found_and_only_for_the_log(self):
        self.client.logs_by_run[7] = "x\n"
        for said in (b"gh: HTTP 401", b"gh: HTTP 403", b"gh: HTTP 410", b"gh: HTTP 422"):
            with self.subTest(said):
                self.client.trouble = failing(QUESTIONS["the run's log"], failure(said))
                self.waited.reset_mock()
                with self.assertRaises(account.GitHubOperationError):
                    self.client.logs(7)
                self.assertEqual((self.asked(), self.waits()), (1, []))
        for route in ("actions/runs/7", "actions/runs/7/artifacts?per_page=100", "actions/artifacts/9/zip"):
            with self.subTest(route):
                self.client.trouble = failing(re.escape(route), failure(b"gh: Not Found (HTTP 404)\n"))
                self.waited.reset_mock()
                with self.assertRaises(account.GitHubOperationError):
                    self.client.read(route)
                self.assertEqual((self.asked(), self.waits()), (1, []))
        self.assertFalse(failure(b"gh: Not Found (HTTP 404)\n").may_pass, "a 404 by itself is still final")

    def test_any_other_fault_is_not_asked_again(self):
        with self.assertRaisesRegex(ValueError, "not GitHub's"):
            self.ask(ValueError("not GitHub's"))
        self.assertEqual((self.asked(), self.waits()), (1, []))

    def test_what_sends_asks_once_whatever_the_failure(self):
        """`api` is what sends. `read` is only for questions."""
        self.client.trouble = failing(RUN_BY_ITS_NUMBER, failure())
        with self.assertRaises(account.GitHubOperationError):
            self.client.api("actions/runs/7")
        self.assertEqual((self.asked(), self.waits()), (1, []))


class TheQuestionsJustBeforeASend(unittest.TestCase):
    """On 6 December 2026 a real check (span-lite) stopped with nothing sent: GitHub answered a question with a
    server error (502), and it was one of the questions asked just before a build is sent, which were not yet
    asked again. They only read: which account this is, and whether the build helper in the repository is the
    one the run was reviewed for."""

    BINDING = {"repository": dict(github.REPOSITORY), "worker": {"commit": github.WORKER_COMMIT, "files": {}}}

    def setUp(self):
        waited = patch.object(jobs, "wait_before_asking_again")
        self.waited = waited.start()
        self.addCleanup(waited.stop)

    def waits(self):
        return [call.args[0] for call in self.waited.call_args_list]

    def answers(self, name, *results):
        """Have `name` in jobs' own modules give these results in turn: a failure is raised, anything else
        returned. Gives the stand-in that counts how often it was asked."""
        asked = patch(name, side_effect=list(results))
        stand_in = asked.start()
        self.addCleanup(asked.stop)
        return stand_in

    def real(self):
        """Portsmith's own GitHub client, with no network behind it."""
        client = object.__new__(jobs.GitHub)
        client.workspace, client.binding = None, self.BINDING
        client.repository, client.commit = self.BINDING["repository"]["full_name"], github.WORKER_COMMIT
        client.client = object()
        return client

    ACCOUNT = "mission_control_next.github.jobs.github_account.github_binding"
    HELPER = "mission_control_next.github.jobs.worker_setup.check"

    # ---- which account this is ----

    def test_the_account_is_asked_again_when_a_client_is_made(self):
        asked = self.answers(self.ACCOUNT, failure(), (self.BINDING, "the client"))
        client = jobs.GitHub(None, self.BINDING)
        self.assertEqual((client.selected, client.client), (self.BINDING, "the client"))
        self.assertEqual((asked.call_count, self.waits()), (2, [2]))

    def test_it_is_asked_three_more_times_and_then_the_failure_stands(self):
        asked = self.answers(self.ACCOUNT, *[failure() for _ in range(4)])
        with self.assertRaises(account.GitHubOperationError):
            jobs.GitHub(None, self.BINDING)
        self.assertEqual((asked.call_count, self.waits()), (4, list(jobs.ASK_AGAIN_AFTER)))

    def test_another_account_is_final_at_once(self):
        asked = self.answers(self.ACCOUNT, ValueError("The active GitHub account differs from this connection."))
        with self.assertRaisesRegex(ValueError, "account differs"):
            jobs.GitHub(None, self.BINDING)
        self.assertEqual((asked.call_count, self.waits()), (1, []))

    def test_a_refusal_is_final_at_once(self):
        asked = self.answers(self.ACCOUNT, failure(b"gh: Bad credentials (HTTP 401)"))
        with self.assertRaises(account.GitHubOperationError):
            jobs.GitHub(None, self.BINDING)
        self.assertEqual((asked.call_count, self.waits()), (1, []))

    # ---- the build helper in the repository ----

    def test_the_helper_is_asked_for_again(self):
        asked = self.answers(self.HELPER, failure(), dict(connection=self.BINDING))
        told = self.real().published()
        self.assertEqual((told["commit"], told["repository"]), (github.WORKER_COMMIT, github.REPOSITORY["full_name"]))
        self.assertEqual((asked.call_count, self.waits()), (2, [2]))
        self.assertTrue(all(call.kwargs["persist"] is False for call in asked.call_args_list), "it only reads")

    def test_a_helper_that_keeps_failing_stops_after_three_more_askings(self):
        asked = self.answers(self.HELPER, *[failure() for _ in range(4)])
        with self.assertRaises(account.GitHubOperationError):
            self.real().published()
        self.assertEqual((asked.call_count, self.waits()), (4, list(jobs.ASK_AGAIN_AFTER)))

    def test_a_helper_that_changed_is_final_at_once(self):
        other = dict(self.BINDING, worker={"commit": "d" * 40, "files": {}})
        asked = self.answers(self.HELPER, dict(connection=other))
        with self.assertRaisesRegex(ValueError, "binding changed since plan review"):
            self.real().published()
        self.assertEqual((asked.call_count, self.waits()), (1, []))

    def test_a_helper_that_is_not_there_is_final_at_once(self):
        for final in (failure(b"gh: Not Found (HTTP 404)"), ValueError("The immutable worker producer tag is missing")):
            with self.subTest(final=str(final)[:40]):
                self.setUp()
                asked = self.answers(self.HELPER, final)
                with self.assertRaises(type(final)):
                    self.real().published()
                self.assertEqual((asked.call_count, self.waits()), (1, []))

    # ---- the send itself, and a cancellation ----

    def sending(self, client):
        """`client` with its send recorded and everything about the request itself taken as right."""
        sent = []
        client.api = lambda route, **given: sent.append((route, given.get("method")))
        for name in ("validate", "fits_the_dispatch_message", "encode"):
            patched = patch.object(jobs.wire, name, return_value=b"x" if name == "encode" else True)
            patched.start()
            self.addCleanup(patched.stop)
        return sent

    REQUEST = dict(repository=github.REPOSITORY["full_name"], source_revision=github.WORKER_COMMIT, review_sha256="r")

    def test_the_account_is_asked_again_before_a_send_and_the_send_goes_once(self):
        asked = self.answers(self.ACCOUNT, failure(), (self.BINDING, None))
        client = self.real()
        sent = self.sending(client)
        client.dispatch(dict(self.REQUEST))
        self.assertEqual((asked.call_count, self.waits()), (2, [2]))
        self.assertEqual(len(sent), 1)
        self.assertRegex(sent[0][0], THE_SEND)

    def test_nothing_is_sent_when_the_account_cannot_be_asked(self):
        asked = self.answers(self.ACCOUNT, *[failure() for _ in range(4)])
        client = self.real()
        sent = self.sending(client)
        with self.assertRaises(account.GitHubOperationError):
            client.dispatch(dict(self.REQUEST))
        self.assertEqual((asked.call_count, sent), (4, []))

    def test_a_send_that_fails_is_not_sent_again(self):
        self.answers(self.ACCOUNT, (self.BINDING, None))
        client = self.real()
        self.sending(client)
        tried = []

        def fails(route, **given):
            tried.append(route)
            raise failure()

        client.api = fails
        with self.assertRaises(account.GitHubOperationError):
            client.dispatch(dict(self.REQUEST))
        self.assertEqual((len(tried), self.waits()), (1, []))

    def test_the_account_is_asked_again_before_a_cancellation_and_that_goes_once(self):
        asked = self.answers(self.ACCOUNT, failure(), (self.BINDING, None))
        client = self.real()
        posted = []
        client.client = type(
            "Network", (), {"api": lambda self, route, **given: posted.append((route, given.get("method")))}
        )()
        client.observe = lambda request, run_id: dict(status="in_progress")
        told = client.cancel(dict(self.REQUEST), 7)
        self.assertEqual(told, dict(cancellation_requested=True, run_id=7, terminal_state="Not assumed"))
        self.assertEqual((asked.call_count, self.waits()), (2, [2]))
        self.assertEqual(posted, [("repos/" + github.REPOSITORY["full_name"] + "/actions/runs/7/cancel", "POST")])

    def test_a_cancellation_that_fails_is_not_sent_again(self):
        self.answers(self.ACCOUNT, (self.BINDING, None))
        client = self.real()
        tried = []

        def fails(self, route, **given):
            tried.append(route)
            raise failure()

        client.client = type("Network", (), {"api": fails})()
        client.observe = lambda request, run_id: dict(status="in_progress")
        with self.assertRaises(account.GitHubOperationError):
            client.cancel(dict(self.REQUEST), 7)
        self.assertEqual((len(tried), self.waits()), (1, []))


class StillRunning(github.StandInGitHub):
    """A stand-in GitHub whose run is still going the first time Portsmith looks, as a real one is. Portsmith
    then asks for that run by its number, which is the question GitHub failed to answer on 5 December."""

    looked = False

    def api(self, route, *, data=None, raw=False, limit=8 * 1048576, method=None):
        answer = super().api(route, data=data, raw=raw, limit=limit, method=method)
        if re.search(LIST_OF_RUNS, route) and answer["workflow_runs"] and not self.looked:
            self.looked = True
            return {
                "workflow_runs": [dict(run, status="in_progress", conclusion=None) for run in answer["workflow_runs"]]
            }
        return answer


class NoWaiting(remote.Event):
    """Portsmith waits six seconds between two looks at a run. Here it does not."""

    def wait(self, timeout=None):
        return self.is_set()


@unittest.skipUnless(remote.shutil.which("clang"), "needs the clang compiler")
class InAWholeRun(unittest.TestCase):
    """One build on the stand-in machines, from its approval to its recorded result."""

    PASSED = [("Original baseline", True, len(remote.TEST_NAMES))]

    def setUp(self):
        remote.ProjectsOfRealSize.setUp(self)
        waited = patch.object(jobs, "wait_before_asking_again")
        self.waited = waited.start()
        self.addCleanup(waited.stop)

    def waits(self):
        return [call.args[0] for call in self.waited.call_args_list]

    def start(self, trouble=None, large=False):
        """Approve the original run and take the check on. The steps of ProjectsOfRealSize.baseline, keeping
        the check and the stand-in GitHub for a run that stops before it returns."""
        name, raw = (
            ("thermal-drift-bigger.zip", remote.bigger_than_the_start_message())
            if large
            else (remote.EXAMPLE.name, remote.EXAMPLE.read_bytes())
        )
        project = remote.app.import_submission(name, raw, "Asked again", self.workspace, draft=True)["project"]["id"]
        started = remote.app.start_journey(project, "linux-x64", "linux-arm64", "", "codex", None, None, self.workspace)
        self.check = started["root"]["id"]
        journey.decide(
            self.workspace,
            self.check,
            started["decision_hash"],
            "baseline_capture",
            remote.PERSON,
            options={"inspect_only": True},
            defer=True,
        )
        self.client = StillRunning(self.workspace, self.binding, github.tests(remote.TEST_NAMES))
        self.client.trouble = trouble
        return self.go_on()

    def go_on(self):
        def run_remote(workspace, root, value, token):
            return remote.journey_execution.run(workspace, root, value, token=token, github=self.client)

        return journey.advance(
            self.workspace, self.check, provider=remote.StandInModel(None), token=NoWaiting(), remote=run_remote
        )

    def test_one_failed_answer_to_any_question_changes_nothing(self):
        clean = self.start()
        self.assertEqual(remote.results(clean), self.PASSED)
        for name, route in QUESTIONS.items():
            with self.subTest(name):
                self.setUp()
                trouble = failing(route, failure())
                value = self.start(trouble)
                self.assertGreaterEqual(len(trouble.asked), 2, "it was asked, it failed, and it was asked again")
                self.assertEqual(remote.results(value), self.PASSED)
                self.assertEqual(value["state"]["stage"], clean["state"]["stage"])
                self.assertEqual(self.client.dispatches, 1, "one build, sent once")
                self.assertEqual(self.waits(), [2])

    def test_a_log_that_is_not_there_at_first_changes_nothing(self):
        clean = self.start()
        self.setUp()
        trouble = failing(QUESTIONS["the run's log"], failure(b"gh: Not Found (HTTP 404)\n"))
        value = self.start(trouble)
        self.assertEqual(len(trouble.asked), 2, "it was asked for, it was not there, and it was asked for again")
        self.assertEqual(remote.results(value), self.PASSED)
        self.assertEqual(value["state"]["stage"], clean["state"]["stage"])
        self.assertEqual((self.client.dispatches, self.waits()), (1, [2]))

    def test_anything_else_that_is_not_found_stops_the_run_at_once(self):
        for name, route in QUESTIONS.items():
            if name == "the run's log":
                continue
            with self.subTest(name):
                self.setUp()
                trouble = failing(route, failure(b"gh: Not Found (HTTP 404)\n"))
                with self.assertRaises(account.GitHubOperationError):
                    self.start(trouble)
                self.assertEqual((len(trouble.asked), self.waits()), (1, []))
                self.assertLessEqual(self.client.dispatches, 1)

    def test_a_question_that_keeps_failing_stops_the_run_and_taking_it_up_again_sends_nothing(self):
        trouble = failing(RUN_BY_ITS_NUMBER, failure(), failure(), failure(), failure())
        with self.assertRaises(account.GitHubOperationError) as stopped:
            self.start(trouble)
        self.assertIn("GitHub's servers had an error (exit 1, HTTP 502)", str(stopped.exception))
        self.assertEqual((len(trouble.asked), self.waits()), (4, [2, 5, 10]))
        self.assertEqual(self.client.dispatches, 1)
        # GitHub has the run. Taking the check up again collects that run; nothing is sent a second time.
        self.assertEqual(remote.results(self.go_on()), self.PASSED)
        self.assertEqual(self.client.dispatches, 1)

    def test_a_refusal_stops_the_run_at_once(self):
        trouble = failing(RUN_BY_ITS_NUMBER, failure(b"gh: HTTP 403"))
        with self.assertRaises(account.GitHubOperationError):
            self.start(trouble)
        self.assertEqual((len(trouble.asked), self.waits()), (1, []))

    def test_the_send_that_starts_a_build_is_never_repeated(self):
        trouble = failing(THE_SEND, failure())
        with self.assertRaises(account.GitHubOperationError):
            self.start(trouble)
        self.assertEqual((len(trouble.asked), self.waits()), (1, []), "sent once, though this failure may pass")
        self.assertEqual((self.client.dispatches, self.client.runs), (0, {}))
        # The run is reserved all the same: a send that failed may have arrived.
        root = journal.get(self.workspace, self.check, "journey")
        plan = journey._saved(self.workspace, root, "journey-execution-plan")[-1]
        self.assertIsNotNone(journal.child(self.workspace, plan, "journey-execution-claim"))

    def test_storing_a_large_request_is_done_again_and_its_build_is_still_sent_once(self):
        for name, route in (("the file", r"^git/blobs$"), ("its folder", r"^git/trees$"), ("its name", r"^git/refs$")):
            with self.subTest(name):
                self.setUp()
                trouble = failing(route, failure())
                value = self.start(trouble, large=True)
                self.assertEqual(len(trouble.asked), 2)
                self.assertEqual(remote.results(value), self.PASSED)
                self.assertEqual((self.client.dispatches, self.client.fetches, len(self.client.blobs)), (1, 1, 1))
                self.assertEqual(self.client.refs, {}, "the stored copy was removed once the results were collected")

    def test_storing_a_large_request_is_not_done_again_when_github_says_not_found(self):
        """ "Not found" may pass for a run's log only. For storing a request it is about the repository."""
        for name, route in (("the file", r"^git/blobs$"), ("its folder", r"^git/trees$"), ("its name", r"^git/refs$")):
            with self.subTest(name):
                self.setUp()
                trouble = failing(route, failure(b"gh: Not Found (HTTP 404)\n"))
                with self.assertRaises(account.GitHubOperationError):
                    self.start(trouble, large=True)
                self.assertEqual((len(trouble.asked), self.waits()), (1, []))
                self.assertEqual(self.client.dispatches, 0)

    def test_a_large_request_whose_send_fails_is_not_stored_or_sent_again(self):
        trouble = failing(THE_SEND, failure())
        with self.assertRaises(account.GitHubOperationError):
            self.start(trouble, large=True)
        self.assertEqual((len(trouble.asked), self.waits()), (1, []))
        self.assertEqual((self.client.dispatches, len(self.client.blobs)), (0, 1))


if __name__ == "__main__":
    unittest.main()
