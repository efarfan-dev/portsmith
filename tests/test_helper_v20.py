"""Build helper v20: a package behind a switch that is off, and v19 still working.

v19 was installed in a real build repository and ran a real check, so its files can never change again.
The app knows a helper by its exact files. A helper it does not know stops every check that uses it.

No compiler or build tool is started. The helper's own code writes every results package.
"""

from contextlib import contextmanager
from pathlib import Path
import tempfile
from threading import Event
import unittest
from unittest.mock import patch

import standin_github as github
from test_helper_v19 import PLATFORM, ROOT, V18B, library, packed, suite
from test_remote_build import a_request, released

from mission_control_next import application
from mission_control_next.github import wire, worker
from mission_control_next.github.artifacts import read_archive
from mission_control_next.storage import settings
from mission_control_next.storage.identities import sha256
from mission_control_next.workflow.guided import journey, journey_execution

V19 = "native-larger-projects-v19"
# The rules first written for a v20 that was never installed shipped in v21, with more of its own, and every
# helper since has them too. This is the newest helper's name (v23).
V20 = "native-linux-32-bit-v31"
GUARDED = b'option(DOCS "Documents" OFF)\nif(DOCS)\nfind_package(Doxygen REQUIRED)\nendif()\n'
TWENTY_FIVE = ["t%02d" % i for i in range(1, 26)]
# Each file as it was installed, with the repository's name taken out of the first one.
INSTALLED = {
    "backend/app/project_ci.py": "436ac232117248a1ead46fde1d0791ca8470f1a9729ca1206ae17683556299c9",
    "backend/app/project_execution_data.py": "d04fd13af72528a4bb62",
    "backend/app/project_suite.py": "d99907f6631025f82fc1",
    "backend/app/worker_data.py": "dafbdbe5affdb5cf0a65",
    "tools/ci/project_execution.py": "dd5c490d8c446e9f817c",
    ".github/workflows/byteorder-repaired-build.yml": "3c628a8c1eed027b46aa",
    "tools/ci/project_process.py": "67abfdab31eb04757d10",
}


def built(files):
    """The settings of a library's build, as its plan has them."""
    config = wire.inspect(files)["config"]
    config["build"].update(target="tests", executable="test/tests")
    return config


class TheInstalledV19(unittest.TestCase):
    def setUp(self):
        self.older = released(V19)
        self.files = library(25)
        self.request = a_request(self.older, self.files, built(self.files), suite(TWENTY_FIVE), PLATFORM)

    def test_the_saved_copy_is_the_one_that_was_installed(self):
        files = worker.bundle("owner/repo", release=V19)
        files["backend/app/project_ci.py"] = files["backend/app/project_ci.py"].replace(
            b"owner/repo", b"__EXECUTION_REPOSITORY__"
        )
        self.assertEqual(set(files), set(INSTALLED))
        for name, start in INSTALLED.items():
            with self.subTest(name):
                self.assertTrue(sha256(files[name]).startswith(start), "v19 is in use: it must never change")
        self.assertEqual(self.older.WORKER_RELEASE, V19)

    def test_the_newest_helper_has_its_own_name_and_files(self):
        self.assertEqual(wire.WORKER_RELEASE, V20)
        self.assertNotIn(V20, worker.ARCHIVES)
        seen = {}
        for release in (None, *worker.ARCHIVES):
            files = worker.bundle("owner/repo", release=release)
            mark = tuple(sorted((name, sha256(raw)) for name, raw in files.items()))
            self.assertNotIn(mark, seen, "two releases have the same files")
            seen[mark] = release or V20

    def test_the_app_knows_it_by_its_files(self):
        files = worker.bundle(github.REPOSITORY["full_name"], release=V19)
        binding = {
            "repository": dict(github.REPOSITORY),
            "worker": {"files": {name: sha256(raw) for name, raw in files.items()}},
        }
        self.assertEqual(worker.protocol(binding).WORKER_RELEASE, V19)
        changed = dict(binding["worker"]["files"], **{"backend/app/project_ci.py": sha256(b"changed")})
        with self.assertRaisesRegex(ValueError, "differ from every supported producer"):
            worker.protocol({**binding, "worker": {"files": changed}})

    def test_its_requests_keep_their_limits_and_its_commands_differ_from_the_newest_by_one_argument(self):
        """Up to v22 this said v19's limits and commands were the newest helper's own. v23 keeps what a passing
        test prints up to 64 KiB: two limits are new and the test command has one more argument. So v19's
        limits are an earlier set the app still knows, and its commands are the newest's without that argument."""
        self.assertIn(self.older.LIMITS, wire.EARLIER_LIMITS)
        self.assertEqual({k: v for k, v in wire.LIMITS.items() if k in self.older.LIMITS}, self.older.LIMITS)
        self.assertEqual(
            set(wire.LIMITS) - set(self.older.LIMITS),
            {
                "passed_output_bytes",
                "junit_bytes",
                "original_test_runs",
                "windows_compilers",
                "windows_library_folders",
                "helper_cmake_places",
                "mac_folder_names",
                "linux_tools",
                "linux_32_bit",
            },
        )
        self.assertEqual(wire.validate(self.request), self.files)
        self.assertEqual(wire.approved_steps(self.request), self.older.approved_steps(self.request))
        newer = a_request(wire, self.files, built(self.files), suite(TWENTY_FIVE), PLATFORM)
        with self.assertRaises(ValueError):
            self.older.validate(newer)  # made for the newest helper: v19 is never sent it
        kept = ["--test-output-size-passed", str(wire.LIMITS["passed_output_bytes"])]
        # v24 also runs each check of the original a second time, after all of them.
        once = [step for step in wire.approved_steps(newer) if step["phase"] != "repeat"]
        without = [dict(step, argv=[a for a in step["argv"] if a not in kept]) for step in once]
        self.assertEqual(without, wire.approved_steps(self.request))
        self.assertNotEqual(wire.approved_steps(newer), wire.approved_steps(self.request))

    def test_both_sides_read_its_results(self):
        bundle = worker.bundle
        with patch.object(worker, "bundle", side_effect=lambda name: bundle(name, release=V19)):
            raw, _ = github.produce(self.request, 46000000022, github.tests(TWENTY_FIVE), {})
        evidence = read_archive(raw)
        report = wire.decode(evidence["comparison.json"])
        self.assertEqual(report["environment"]["worker_release"], V19)
        self.assertTrue(self.older.verify_response(self.request, report, evidence))
        self.assertTrue(wire.verify_response(self.request, report, evidence))
        with github._worker(github.REPOSITORY["full_name"]) as (module, _):
            self.assertEqual(module.ci.WORKER_RELEASE, V20)
            self.assertTrue(module.ci.verify_response(self.request, report, evidence))

    def test_it_refuses_a_package_behind_a_switch_and_v20_does_not(self):
        files = dict(library(2), **{"CMakeLists.txt": ROOT + GUARDED})
        config = built(files)
        wire.configuration(files, config)
        for release in (V19, V18B):
            with self.subTest(release), self.assertRaisesRegex(ValueError, "cannot be silently skipped"):
                released(release).configuration(files, config)


class WhoHasToUpdate(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.workspace = Path(folder.name)
        application.initialize(self.workspace)

    def connect(self, release=None):
        binding = github.connect(self.workspace)
        if release:
            files = worker.bundle(github.REPOSITORY["full_name"], release=release)
            binding["worker"]["files"] = {name: sha256(raw) for name, raw in files.items()}
            settings.save(self.workspace, dict(settings.load(self.workspace), github=binding))

    def start(self, count, build=ROOT):
        files = dict(library(count), **{"CMakeLists.txt": build})
        view = application.import_submission("library.zip", packed(files), "Library", self.workspace, draft=True)
        return application.start_journey(
            view["project"]["id"], "linux-x64", "linux-arm64", "", "codex", None, None, self.workspace
        )

    def test_nobody_on_v19_has_to_for_anything_v19_can_run(self):
        self.connect(V19)
        for count in (30, 11):
            value = self.start(count)
            self.assertEqual(value["plan"]["check_limit"], 25)
            self.assertFalse(value["execution_scope"].get("needs_check_worker"), count)
        self.assertEqual(len(value["plan"]["baseline_cases"]), 11)
        self.assertFalse(self.start(3)["execution_scope"].get("needs_check_worker"))

    def test_ten_tests_chosen_with_v18b_run_with_any_of_the_three(self):
        """They are named one by one. A plan that runs all of a project's tests names none."""
        self.connect(V18B)
        value = self.start(30)
        named = [len(check["command"]) - 1 for check in value["plan"]["checks"] if check["command"][0] == "{ctest}"]
        self.assertEqual(named, [10])
        for release in (V18B, V19, None):
            self.connect(release)
            shown = journey.status(self.workspace, value["id"])
            self.assertFalse(shown["execution_scope"]["needs_check_worker"], release or V20)

    def test_only_a_package_behind_a_switch_asks_for_v20(self):
        for release, asks in ((None, False), (V19, True), (V18B, True)):
            with self.subTest(release or V20):
                self.connect(release)
                value = self.start(2, ROOT + GUARDED)
                self.assertEqual(value["plan"]["packages_kept_off"], {"Doxygen": "DOCS"})
                self.assertEqual(value["execution_scope"]["needs_check_worker"], asks)
                if asks:
                    with self.assertRaisesRegex(ValueError, "too old for this check"):
                        journey.decide(
                            self.workspace,
                            value["id"],
                            value["decision_hash"],
                            "baseline_capture",
                            "owner",
                            defer=True,
                        )

    def test_a_check_chosen_with_v19_still_has_its_tests_after_a_change_of_helper(self):
        self.connect()
        value = self.start(30)
        for release, asks in ((V19, False), (V18B, True), (None, False)):
            self.connect(release)
            shown = journey.status(self.workspace, value["id"])
            self.assertEqual(len(shown["plan"]["baseline_cases"]), 25)
            self.assertEqual(shown["execution_scope"]["needs_check_worker"], asks, release or V20)

    def test_a_whole_check_runs_with_v19(self):
        """From the plan to the saved result, with v19 connected and v19's own code writing the results."""
        self.connect(V19)
        value = self.start(11)
        journey.decide(
            self.workspace,
            value["id"],
            value["decision_hash"],
            "baseline_capture",
            "owner",
            options={"inspect_only": True},
            defer=True,
        )
        names = [case["name"] for case in value["plan"]["baseline_cases"]]
        client = github.StandInGitHub(self.workspace, settings.load(self.workspace)["github"], github.tests(names))
        bundle, newest = worker.bundle, github._worker

        @contextmanager
        def installed(repository):
            with patch.object(worker, "bundle", side_effect=lambda name: bundle(name, release=V19)):
                with newest(repository) as made:
                    yield made

        def run(workspace, root, current, token):
            return journey_execution.run(workspace, root, current, token=token, github=client)

        with (
            patch.object(github, "_worker", installed),
            patch.object(github.GitHub, "release", client.release),
            patch(
                "mission_control_next.github.jobs.github_account.github_binding",
                side_effect=lambda workspace, saved: (saved, None),
            ),
        ):
            journey.advance(self.workspace, value["id"], remote=run, token=Event())
        document = journey.status(self.workspace, value["id"])["executions"][-1]["document"]
        self.assertTrue(document["authenticated"])
        self.assertTrue(document["passed"], document.get("message"))
        self.assertEqual(document["environment"]["worker_release"], V19)
        self.assertEqual(len(names), 11)

    def test_v19_is_allowed_for_new_checks(self):
        source = Path(journey_execution.__file__).read_text(encoding="utf-8")
        self.assertIn('"%s",\n' % V19, source)


if __name__ == "__main__":
    unittest.main()
