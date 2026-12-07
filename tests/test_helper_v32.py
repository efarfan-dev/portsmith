"""build helper v32: C90 code.

zip (kuba--/zip) says `set(CMAKE_C_STANDARD 90)` at the top of its build. the plan wrote that down as
"c90", and every helper up to v31 refused any C standard but c99, c11 and c17, so the check stopped
before anything ran. two things were in the way:

- the helper's list of standards. v32 adds c90. for a CMake project the standard is the project's own
  and the helper only checks it; for a project with no build system it becomes `-std=c90`.
- the plan read zip's standard from fuzz/CMakeLists.txt too, which says C23 and sits behind an off
  switch. the last one read won. now the top build file's own setting wins.

these self-tests hold v32 to that and try to get more past it: another standard (c89, c23, gnu90, a
capital C), a request with v31's limits, a workspace still on v31, a project with no top setting, and
every command of every kind of project on every platform, which has to be what v31 made.

runs are played by the stand-in GitHub (standin_github.py), which runs the helper's own code;
nothing's built, nobody's asked.
"""

import io
import json
import pathlib
import tempfile
import unittest
import zipfile
from unittest.mock import patch

import standin_github as github
import test_helper_v24 as v24
from test_remote_build import DIRECT, LIKE_CWALK, RUN, SUITE, a_request, config_for, fixtures, released
from test_whole_check import PERSON

from mission_control_next import application
from mission_control_next.github import wire, worker
from mission_control_next.workflow.guided import journey

V32 = "native-c90-v32"
worker_bundle = worker.bundle
V31 = "native-linux-32-bit-v31"
LINUX, ARM = (wire.PLATFORMS[key] for key in ("linux-x64", "linux-arm64"))
NAMES = ["t1", "t2", "t3"]


def c_library(top=b"set(CMAKE_C_STANDARD 90)\n", extra=None):
    """a C library shaped like zip: its standard at the top, its tests in test/."""
    files = {
        "CMakeLists.txt": b"cmake_minimum_required(VERSION 3.20)\nproject(kit C)\n"
        + top
        + b"enable_testing()\nadd_subdirectory(test)\n",
        "test/CMakeLists.txt": b"add_executable(tests main.c)\n"
        + b"".join(b"add_test(NAME %s COMMAND tests %s)\n" % (n.encode(), n.encode()) for n in NAMES),
        "test/main.c": b"int main(void) { return 0; }\n",
    }
    files.update(extra or {})
    return files


def packed(files):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, raw in files.items():
            archive.writestr("kit-main/" + name, raw)
    return buffer.getvalue()


def planned(files, target="linux-arm64"):
    """the plan of a check started from these files. nothing's built or run."""
    with tempfile.TemporaryDirectory() as folder:
        workspace = pathlib.Path(folder)
        application.initialize(workspace)
        view = application.import_submission("kit.zip", packed(files), "kit", workspace, draft=True)
        return application.start_journey(
            view["project"]["id"], "linux-x64", target, "", "codex", None, None, workspace
        )["plan"]


def made(steps, *args):
    """the commands one side makes, or the words it refuses with."""
    try:
        return steps(*args)
    except ValueError as refused:
        return "refused: " + str(refused)


def cmake_c90():
    return LIKE_CWALK, config_for(LIKE_CWALK, build={"c_standard": "c90"})


class TheRelease(unittest.TestCase):
    def test_v32_is_new_and_v31_is_an_archive(self):
        self.assertEqual(wire.WORKER_RELEASE, V32)
        self.assertNotIn(V32, worker.ARCHIVES)
        self.assertIn(V31, worker.ARCHIVES)
        self.assertEqual(released(V31).WORKER_RELEASE, V31)
        with github._worker(github.REPOSITORY["full_name"]) as (module, _):
            self.assertEqual(module.ci.WORKER_RELEASE, V32)

    def test_one_limit_is_new_and_the_helper_has_the_same_tables_as_the_app(self):
        before = released(V31).LIMITS
        self.assertEqual({k: v for k, v in wire.LIMITS.items() if k in before}, before, "no limit of v31 changed")
        self.assertEqual({k: v for k, v in wire.LIMITS.items() if k not in before}, dict(c_standards=4))
        self.assertIn(before, wire.EARLIER_LIMITS, "a request made for v31 is still known")
        self.assertEqual(wire.C_STANDARDS, ("c90", "c99", "c11", "c17"))
        self.assertEqual(len(wire.C_STANDARDS), wire.LIMITS["c_standards"])
        with github._worker(github.REPOSITORY["full_name"]) as (module, _):
            self.assertEqual(module.ci.LIMITS, wire.LIMITS)
            self.assertEqual(module.ci.C_STANDARDS, wire.C_STANDARDS)

    def test_no_command_changed_for_any_kind_of_project_on_any_platform(self):
        before = released(V31)
        for label, files, config, checks in fixtures():
            for key, platform in wire.PLATFORMS.items():
                for phase in wire.PHASES:
                    with self.subTest(project=label, platform=key, phase=phase):
                        self.assertEqual(
                            made(wire.steps, files, config, checks, platform, phase),
                            made(before.steps, files, config, checks, platform, phase),
                        )

    def test_one_file_of_the_helper_changed(self):
        old, new = worker.bundle("owner/repo", release=V31), worker.bundle("owner/repo")
        self.assertEqual(sorted(old), sorted(new))
        self.assertEqual(sorted(name for name in new if new[name] != old[name]), ["backend/app/project_ci.py"])

    def test_a_request_made_for_v31_still_reads_and_the_new_helper_does_not_run_it(self):
        files, config = LIKE_CWALK, config_for(LIKE_CWALK)
        request = a_request(released(V31), files, config, SUITE + RUN, LINUX)
        self.assertEqual(wire.validate(request), files)
        self.assertEqual(wire.approved_steps(request), released(V31).approved_steps(request))
        with self.assertRaisesRegex(ValueError, "earlier build helper|changed"):
            github.produce(request, 46000000032, github.tests([]), {})


class TheStandards(unittest.TestCase):
    def test_v31_refuses_c90_and_both_sides_of_v32_take_it(self):
        files, config = cmake_c90()
        with self.assertRaisesRegex(ValueError, "Unsupported language standard"):
            released(V31).configuration(files, config)
        wire.configuration(files, config)
        with github._worker(github.REPOSITORY["full_name"]) as (module, _):
            module.ci.configuration(files, config)

    def test_every_other_standard_is_still_refused_by_both_sides(self):
        with github._worker(github.REPOSITORY["full_name"]) as (module, _):
            for standard in ("c89", "c23", "gnu90", "gnu99", "C90", "c90 ", "c9", "90", "", "c++98"):
                files, config = LIKE_CWALK, config_for(LIKE_CWALK, build={"c_standard": standard})
                with self.subTest(standard=standard):
                    with self.assertRaisesRegex(ValueError, "Unsupported language standard"):
                        wire.configuration(files, config)
                    with self.assertRaisesRegex(ValueError, "Unsupported language standard"):
                        module.ci.configuration(files, config)

    def test_a_request_with_v31s_limits_cannot_be_for_c90_code(self):
        files, config = cmake_c90()
        self.assertEqual(wire.validate(a_request(wire, files, config, SUITE + RUN, LINUX)), files)
        with patch.object(wire, "LIMITS", dict(released(V31).LIMITS)):
            usual = a_request(wire, files, config_for(LIKE_CWALK), SUITE + RUN, LINUX)
            with self.assertRaisesRegex(ValueError, "C90 code, which its build helper cannot build"):
                a_request(wire, files, config, SUITE + RUN, LINUX)
        self.assertEqual(wire.validate(usual), files, "with another standard, such a request reads")

    def test_a_cmake_project_is_not_told_its_standard(self):
        """the project's own CMakeLists.txt says it; nothing of ours repeats it."""
        files, config = cmake_c90()
        for platform in wire.PLATFORMS.values():
            for phase in wire.PHASES:
                words = [w for s in wire.steps(files, config, SUITE + RUN, platform, phase) for w in s["argv"]]
                self.assertFalse([w for w in words if "std=" in w or "C_STANDARD" in w], (platform, phase))

    def test_a_project_with_no_build_system_is_compiled_as_c90_and_the_helper_agrees(self):
        config = config_for(DIRECT, build={"sources": ["main.c", "util.c"], "c_standard": "c90"})
        sent = wire.steps(DIRECT, config, RUN, LINUX, "original")
        self.assertTrue(any("-std=c90" in s["argv"] for s in sent))
        with github._worker(github.REPOSITORY["full_name"]) as (module, _):
            self.assertEqual(module.ci.steps(DIRECT, config, RUN, LINUX, "original"), sent)


class ThroughTheHelpersOwnCode(unittest.TestCase):
    def test_the_helper_runs_a_c90_request_and_says_it_was_v32(self):
        files, config = cmake_c90()
        request = a_request(wire, files, config, SUITE, LINUX)
        archive, _ = github.produce(request, 46000000032, github.tests(NAMES), {})
        with zipfile.ZipFile(io.BytesIO(archive)) as package:
            report = json.loads(package.read("comparison.json"))
        self.assertEqual(report["environment"]["worker_release"], V32)
        self.assertEqual(report["request"]["capture_plan"]["runner"]["config"]["build"]["c_standard"], "c90")
        self.assertTrue(report["response"]["stages"], "the steps ran")


class ABaselineFromAnEarlierHelper(unittest.TestCase):
    """a target run checks its original's request again. on 7 Dec 2026 cargs' rebuild on Windows, after a
    model's fix, stopped there: its baseline was from v26, and v31 only knew v18, v19 and v23."""

    EARLIER = (
        "native-tests-run-twice-v24",
        "native-microsoft-compiler-v25",
        "native-windows-library-path-v26",
        "native-results-as-written-v27",
        "native-cmake-one-place-v28",
        "native-mac-folder-one-place-v29",
        "native-linux-tools-v30",
        V31,
    )

    def test_the_helper_checks_a_baseline_any_of_them_made(self):
        files, config = LIKE_CWALK, config_for(LIKE_CWALK)
        with github._worker(github.REPOSITORY["full_name"]) as (module, _):
            for release in self.EARLIER:
                with self.subTest(release):
                    request = a_request(released(release), files, config, SUITE + RUN, LINUX)
                    self.assertEqual(wire.validate(request), files, "the app knows it")
                    self.assertEqual(module.ci.validate(request), files, "and now the helper does too")

    def test_the_helper_still_runs_only_its_own_requests(self):
        files, config = LIKE_CWALK, config_for(LIKE_CWALK)
        with github._worker(github.REPOSITORY["full_name"]) as (module, _):
            for release in self.EARLIER:
                with self.subTest(release):
                    request = a_request(released(release), files, config, SUITE + RUN, LINUX)
                    with self.assertRaisesRegex(ValueError, "earlier build helper"):
                        module.ci.validate(request, historical=False)

    def test_v31_itself_refused_such_a_baseline(self):
        """so the self-test above can fail: what the real run met."""
        files, config = LIKE_CWALK, config_for(LIKE_CWALK)
        request = a_request(released("native-windows-library-path-v26"), files, config, SUITE + RUN, LINUX)
        with patch.object(worker, "bundle", lambda repository: worker_bundle(repository, release=V31)):
            with github._worker(github.REPOSITORY["full_name"]) as (module, _):
                self.assertEqual(module.ci.WORKER_RELEASE, V31)
                with self.assertRaisesRegex(ValueError, "Commands, dependencies, configuration or platform changed"):
                    module.ci.validate(request)


class ThePlanReadsTheTopFilesStandard(unittest.TestCase):
    def test_zip_shape_the_top_file_says_c90_and_an_off_folder_says_c23(self):
        files = c_library(
            top=b'set(CMAKE_C_STANDARD 90)\noption(KIT_FUZZ "fuzz" OFF)\nif(KIT_FUZZ)\nadd_subdirectory(fuzz)\nendif()\n',
            extra={
                "fuzz/CMakeLists.txt": b"set(CMAKE_C_STANDARD 23)\nadd_executable(fuzz f.c)\n",
                "fuzz/f.c": b"int x;\n",
            },
        )
        plan = planned(files)
        self.assertEqual(plan["configuration"]["build"]["c_standard"], "c90")
        self.assertEqual(plan["missing_configuration"], [])

    def test_with_no_top_setting_a_folders_setting_is_read_as_before(self):
        files = c_library(top=b"")
        files["test/CMakeLists.txt"] = b"set(CMAKE_C_STANDARD 11)\n" + files["test/CMakeLists.txt"]
        self.assertEqual(planned(files)["configuration"]["build"]["c_standard"], "c11")

    def test_the_top_file_wins_over_a_folder_it_reads(self):
        files = c_library(top=b"set(CMAKE_C_STANDARD 99)\n")
        files["test/CMakeLists.txt"] = b"set(CMAKE_C_STANDARD 11)\n" + files["test/CMakeLists.txt"]
        self.assertEqual(planned(files)["configuration"]["build"]["c_standard"], "c99")

    def test_the_last_setting_of_the_top_file_wins(self):
        files = c_library(top=b"set(CMAKE_C_STANDARD 99)\nset(CMAKE_C_STANDARD 17)\n")
        self.assertEqual(planned(files)["configuration"]["build"]["c_standard"], "c17")

    def test_the_cxx_standard_follows_the_same_rule(self):
        files = c_library(top=b"set(CMAKE_CXX_STANDARD 14)\n")
        files["test/CMakeLists.txt"] = b"set(CMAKE_CXX_STANDARD 20)\n" + files["test/CMakeLists.txt"]
        self.assertEqual(planned(files)["configuration"]["build"]["cxx_standard"], "c++14")

    def test_a_standard_still_not_taken_says_so(self):
        plan = planned(c_library(top=b"set(CMAKE_C_STANDARD 23)\n"))
        self.assertIn("Unsupported language standard.", plan["missing_configuration"])


class WhoHasToUpdate(unittest.TestCase):
    setUp = v24.WhoHasToUpdate.setUp
    connect = v24.WhoHasToUpdate.connect

    def start(self, top=b"set(CMAKE_C_STANDARD 90)\n"):
        view = application.import_submission("kit.zip", packed(c_library(top)), "Kit", self.workspace, draft=True)
        return application.start_journey(
            view["project"]["id"], "linux-x64", "linux-arm64", "", "codex", None, None, self.workspace
        )

    def test_a_c90_check_needs_v32(self):
        self.connect(V31)
        value = self.start()
        self.assertTrue(value["execution_scope"]["needs_check_worker"])
        self.assertEqual(value["execution_scope"]["helper_cannot"], "build C90 code")
        with self.assertRaisesRegex(ValueError, "too old for this check"):
            journey.decide(
                self.workspace,
                value["id"],
                value["decision_hash"],
                "baseline_capture",
                PERSON,
                options={"inspect_only": True},
                defer=True,
            )

    def test_nobody_has_to_update_from_v31_for_another_standard(self):
        for release in (None, V31):
            with self.subTest(release or V32):
                self.connect(release)
                value = self.start(b"set(CMAKE_C_STANDARD 99)\n")
                self.assertFalse(value["execution_scope"].get("needs_check_worker"))
                self.assertNotIn("helper_cannot", value["execution_scope"])

    def test_nobody_has_to_update_from_v31_for_picked_tests(self):
        self.connect(V31)
        view = application.import_submission(
            "library.zip", v24.packed(v24.library(30)), "Library", self.workspace, draft=True
        )
        value = application.start_journey(
            view["project"]["id"], "linux-x64", "linux-arm64", "", "codex", None, None, self.workspace
        )
        self.assertTrue(any(c["command"][0] == "{ctest}" and len(c["command"]) > 1 for c in value["plan"]["checks"]))
        self.assertIs(value["execution_scope"]["needs_check_worker"], False)

    def test_with_v32_a_c90_check_needs_no_update(self):
        self.connect(None)
        value = self.start()
        self.assertFalse(value["execution_scope"].get("needs_check_worker"))
        self.assertNotIn("helper_cannot", value["execution_scope"])


if __name__ == "__main__":
    unittest.main()
