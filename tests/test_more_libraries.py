"""Libraries whose tests CTest does not know about, Conan recipes that only publish, and which files are tests.

Each rule here lets a project through that used to be stopped, or keeps a file from being changed. So
most of these tests try to fool it: what is not plain must still stop, and no failed test may pass.
"""

import tempfile
import unittest
from pathlib import Path
from threading import Event
from unittest.mock import patch

import standin_github as github
from test_real_projects import archive
from test_whole_check import PERSON, STAND_IN_ACCOUNT, StandInModel, answer

from mission_control_next import application as app
from mission_control_next.baseline_creation import cmake_reading, guided_checks, observations, planner, real_projects
from mission_control_next.file_handling import policy
from mission_control_next.storage.identities import sha256
from mission_control_next.workflow.guided import journey
from mission_control_next.workflow.runs import execution

MAIN = b"int main(void) { return 0; }\n"
ROOT = """cmake_minimum_required(VERSION 3.16)
project(tally LANGUAGES C)
add_library(tally src/tally.c)
option(TALLY_TESTS "Build the tests" OFF)
if(TALLY_TESTS)
  add_subdirectory(tests)
endif()
"""
TESTS = "add_executable(tally-unit-tests tests.c)\ntarget_link_libraries(tally-unit-tests tally)\n"
PUBLISH = b"""from conans import ConanFile

class TallyConan(ConanFile):
    name = "tally"
    version = "1.0"
    exports_sources = "include/*"

    def package(self):
        self.copy("*.h", dst="include")
"""


def project(root=ROOT, tests=TESTS, **extra):
    files = {
        "CMakeLists.txt": root.encode(),
        "include/tally.h": b"#pragma once\nint tally(int);\n",
        "src/tally.c": b'#include "../include/tally.h"\nint tally(int n) { return n + 1; }\n',
        "tests/CMakeLists.txt": tests.encode(),
        "tests/tests.c": MAIN,
    }
    files.update({name.replace("__", "/").replace("_DOT_", "."): raw for name, raw in extra.items()})
    return {name: raw for name, raw in files.items() if raw is not None}


class Workspace(unittest.TestCase):
    def setUp(self):
        for target, value in (
            ("mission_control_next.ai.codex.connection.codex_binding", dict(return_value=dict(STAND_IN_ACCOUNT))),
            (
                "mission_control_next.github.jobs.github_account.github_binding",
                dict(side_effect=lambda workspace, binding: (binding, None)),
            ),
        ):
            stand_in = patch(target, **value)
            stand_in.start()
            self.addCleanup(stand_in.stop)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.workspace = Path(folder.name)
        app.initialize(self.workspace)

    def imported(self, files):
        return app.import_submission("tally.zip", archive(files), "Tally", self.workspace, draft=True)["project"]["id"]

    def plan(self, files, original="linux-x64", target="windows-x64"):
        return planner.proposal(self.workspace, self.imported(files), platform=original, target=target)[0]


class ATestProgramCTestDoesNotList(Workspace):
    def assertStops(self, files, **route):
        plan = self.plan(files, **route)
        self.assertNotIn("test_run", plan)
        self.assertTrue(plan["missing_configuration"])

    def test_it_becomes_the_check_with_its_path_and_its_switch(self):
        plan = self.plan(project())
        self.assertEqual(plan["missing_configuration"], [])
        build = plan["configuration"]["build"]
        self.assertEqual(
            (build["target"], build["executable"], build["options"]),
            ("tally-unit-tests", "tests/tally-unit-tests", ["TALLY_TESTS=ON"]),
        )
        self.assertEqual([check["command"] for check in plan["checks"]], [["{program}"]])
        self.assertTrue(any("does not list it in CTest" in note for note in plan["notes"]))

    def test_a_guided_check_adds_no_made_up_input(self):
        run = app.start_journey(
            self.imported(project()), "linux-x64", "linux-arm64", "", "codex", None, None, self.workspace
        )
        plan = run["plan"]
        self.assertTrue(plan["own_tests_only"])
        self.assertEqual([case["name"] for case in plan["baseline_cases"]], ["project_test_program"])
        self.assertTrue(plan["commands"])
        for operation in ("baseline_generate", "baseline_delete"):
            with self.assertRaises(ValueError):
                guided_checks.prepare(plan, {}, operation, "input:project_test_program")

    def test_an_error_exit_is_a_failed_test(self):
        """A program's exit code is normally just something it did. For a test program it is the result."""
        plan = self.plan(project())
        self.assertEqual(plan["existing_test_files"], ["tally-main/tests/tests.c"])
        capture = dict(
            checks=plan["checks"],
            existing_test_sources=plan["existing_test_files"],
            runner={"config": plan["configuration"]},
        )
        stage = dict(
            name="project_test_program",
            phase="check",
            argv=["program"],
            stdin="",
            stdout="1 failed\n",
            stderr="",
            state="finished",
            reason=None,
            child_reaped=True,
        )

        class Protocol:
            @staticmethod
            def approved_steps(request):
                return [dict(name="project_test_program")]

        def frozen(code, sources):
            request = dict(capture_plan=dict(capture, existing_test_sources=sources))
            report = dict(
                response=dict(stages=[dict(stage, exit_code=code)], cleanup_confirmed=True),
                dependencies={},
                environment={},
            )
            return observations.summarize(request, report, protocol=Protocol)["frozen"]

        sources = plan["existing_test_files"]
        self.assertTrue(frozen(0, sources))
        self.assertFalse(frozen(1, sources), "a failed test program must never become the answer key")
        self.assertTrue(frozen(1, []), "this is what the test files in the plan protect against")

    def test_without_known_test_files_it_is_not_treated_as_tests(self):
        plan = dict(test_run="t", configuration={"build": {"target": "t"}}, existing_test_files=[])
        self.assertFalse(guided_checks.runs_its_test_program(plan))
        self.assertTrue(guided_checks.runs_its_test_program(dict(plan, existing_test_files=["t.c"])))

    def test_two_test_programs_are_a_choice_for_a_person(self):
        self.assertStops(project(tests=TESTS + "add_executable(more_tests more.c)\n", tests__more_DOT_c=MAIN))

    def test_a_program_that_is_not_plainly_a_test_is_not_chosen(self):
        for name in ("tally-demo", "contest", "latest", "benchmark"):
            with self.subTest(name):
                self.assertStops(project(tests=f"add_executable({name} tests.c)\n"))

    def test_a_name_alone_is_not_enough(self):
        root = ROOT + "add_executable(self_test tools/probe.c)\nadd_executable(other tools/other.c)\n"
        files = project(root=root, tests__CMakeLists_DOT_txt=None, tools__probe_DOT_c=MAIN, tools__other_DOT_c=MAIN)
        self.assertStops(files)

    def test_a_program_one_of_the_two_machines_does_not_build_is_not_chosen(self):
        files = project(tests="if(WIN32)\n" + TESTS + "endif()\n")
        self.assertStops(files)
        self.assertStops(files, original="windows-x64", target="linux-arm64")
        for condition in ("NOT WIN32", "UNIX", "APPLE", "LINUX", "MSVC"):
            with self.subTest(condition):
                self.assertStops(project(tests="if(" + condition + ")\n" + TESTS + "endif()\n"))

    def test_a_condition_no_switch_can_meet_stops_it(self):
        self.assertStops(project(tests='if(CMAKE_VERSION VERSION_LESS "3.0")\n' + TESTS + "endif()\n"))

    def test_a_project_that_lists_tests_is_planned_from_them(self):
        plan = self.plan(project(tests=TESTS + "enable_testing()\nadd_test(NAME all COMMAND tally-unit-tests)\n"))
        self.assertNotIn("test_run", plan)
        self.assertEqual([check["command"] for check in plan["checks"]], [["{ctest}"]])

    def test_a_projects_one_product_is_not_replaced_by_its_test_program(self):
        root = ROOT + "add_executable(tally_app src/app.c)\n"
        self.assertStops(project(root=root, src__app_DOT_c=MAIN))


class WhatTheFinishedProgramIsCalled(unittest.TestCase):
    def output(self, text):
        files = {"CMakeLists.txt": b"project(p)\nadd_executable(unit main.c)\n" + text.encode()}
        return cmake_reading.runtime_executable("unit", cmake_reading.read(files).executables["unit"])

    def test_the_name_the_project_gives_it_is_used(self):
        self.assertEqual(self.output(""), "unit")
        self.assertEqual(self.output("set_target_properties(unit PROPERTIES OUTPUT_NAME tests)\n"), "tests")
        self.assertEqual(self.output("set_property(TARGET unit PROPERTY OUTPUT_NAME tests)\n"), "tests")

    def test_a_name_that_is_not_certain_is_not_guessed(self):
        for text in (
            "if(FANCY)\nset_target_properties(unit PROPERTIES OUTPUT_NAME tests)\nendif()\n",
            "set_target_properties(unit PROPERTIES OUTPUT_NAME ${WHAT})\n",
            'set_target_properties(unit PROPERTIES OUTPUT_NAME "../tests")\n',
            "set_target_properties(unit PROPERTIES OUTPUT_NAME $<CONFIG>)\n",
        ):
            with self.subTest(text):
                self.assertIsNone(self.output(text))


class AConanRecipeThatOnlyPublishes(Workspace):
    def left_out(self, files):
        return [row["path"] for row in self.plan(files).get("left_out", [])]

    def test_it_is_left_out_said_and_the_saved_plan_opens_again(self):
        github.connect(self.workspace)
        files = project(conanfile_DOT_py=PUBLISH)
        saved = planner.prepare(self.workspace, self.imported(files), platform="linux-x64")
        document = saved["document"]
        self.assertEqual([row["path"] for row in document["left_out"]], ["conanfile.py"])
        self.assertTrue(any("Conan recipe that asks for no packages" in note for note in document["notes"]))
        self.assertEqual(execution.reopen(self.workspace, saved["id"])["plan"]["id"], saved["id"])

    def test_every_way_to_ask_for_a_package_keeps_it(self):
        body = PUBLISH.decode()
        asks = [
            '    requires = "zlib/1.3"\n',
            '    build_requires = "cmake/3.30"\n',
            '    tool_requires = "cmake/3.30"\n',
            '    test_requires = "gtest/1.15"\n',
            '    python_requires = "base/1.0"\n',
            '    python_requires_extend = "base.Base"\n',
            '    def requirements(self):\n        self.requires("zlib/1.3")\n',
            "    def build_requirements(self):\n        pass\n",
            "    def system_requirements(self):\n        pass\n",
            '    def init(self):\n        setattr(self, "req" + "uires", "zlib/1.3")\n',
            '    def init(self):\n        self.__dict__["x"] = "zlib/1.3"\n',
            '    def init(self):\n        exec("pass")\n',
            '    locals()["req" + "uires"] = "zlib/1.3"\n',
            '    table = {"requires": "zlib/1.3"}\n',
        ]
        for extra in asks:
            with self.subTest(extra):
                self.assertFalse(real_projects.asks_for_no_packages((body + extra).encode()))
        for changed in (
            body.replace("TallyConan(ConanFile)", "TallyConan(Base)"),
            body.replace("TallyConan(ConanFile)", "TallyConan(ConanFile, Extra)"),
            body.replace("TallyConan(ConanFile)", "TallyConan(ConanFile, metaclass=Extra)"),
            body.replace("from conans import ConanFile", "from helper import ConanFile"),
            body.replace("from conans import ConanFile", "from .conan import ConanFile"),
            body.replace("from conans import ConanFile", "from conans import *"),
            "import importlib\n" + body,
            body.replace("class Tally", "@change\nclass Tally"),
            "not python at all (",
            "",
            "#" * 70000 + "\n" + body,
        ):
            with self.subTest(changed[:60]):
                self.assertFalse(real_projects.asks_for_no_packages(changed.encode()))
        self.assertTrue(real_projects.asks_for_no_packages(PUBLISH))

    def test_a_recipe_is_read_and_never_run(self):
        marker = self.workspace / "ran"
        raw = PUBLISH + ("\nimport os\nos.mkdir(%r)\n" % str(marker)).encode()
        real_projects.asks_for_no_packages(raw)
        self.left_out(project(conanfile_DOT_py=raw))
        self.assertFalse(marker.exists())

    def test_it_stays_when_the_build_uses_conan_or_another_list_is_beside_it(self):
        uses = project(root=ROOT + "include(${CMAKE_BINARY_DIR}/conanbuildinfo.cmake)\n", conanfile_DOT_py=PUBLISH)
        self.assertNotIn("conanfile.py", self.left_out(uses))
        beside = {"conanfile.py": PUBLISH, "conanfile.txt": b"[requires]\nzlib/1.3\n", "src/a.c": MAIN}
        self.assertFalse(real_projects.recipes_only_publish(beside))
        second = {"conanfile.py": PUBLISH, "tool/conanfile.py": PUBLISH + b'    requires = "zlib/1.3"\n'}
        self.assertFalse(real_projects.recipes_only_publish(second))
        trial = {"conanfile.py": PUBLISH, "test_package/CMakeLists.txt": b"conan_basic_setup()\n"}
        self.assertTrue(real_projects.recipes_only_publish(trial))

    def test_a_plan_cannot_drop_a_recipe_that_asks_for_packages_by_listing_it(self):
        value = dict(source_mapping={"a.c": "a.c"}, left_out=[dict(path="conanfile.py", reason="anything")])
        asking = PUBLISH + b'    requires = "zlib/1.3"\n'
        self.assertEqual(execution._not_accounted_for(value, {"a.c": b"", "conanfile.py": asking}), {"conanfile.py"})
        self.assertEqual(execution._not_accounted_for(value, {"a.c": b"", "conanfile.py": PUBLISH}), set())


class WhichFilesAreTestsByName(Workspace):
    @staticmethod
    def rows(*names):
        return [dict(path=name, roles=policy.classify(name)["roles"]) for name in names]

    def test_a_name_that_ends_in_test_is_one(self):
        found = policy.tests_by_name(
            self.rows("src/a.c", "src/a_test.c", "b_tests.cpp", "c_Test.cc", "latest.c", "contest.c", "x_test.md")
        )
        self.assertEqual(found, {"src/a_test.c", "b_tests.cpp", "c_Test.cc"})

    def test_the_only_code_in_an_upload_can_still_be_repaired(self):
        self.assertEqual(policy.tests_by_name(self.rows("char_test.c", "README.md")), set())
        self.assertEqual(policy.tests_by_name(self.rows("char_test.c", "more_test.c")), set())

    def test_what_is_saved_about_a_file_is_unchanged(self):
        self.assertNotIn("test", policy.classify("src/a_test.c")["roles"])

    def test_a_model_is_not_offered_it_and_its_edit_is_refused(self):
        files = project(tests__CMakeLists_DOT_txt=None, tests__tests_DOT_c=None, src__tally_test_DOT_c=MAIN)

        def change_the_test(context):
            path = next(name for name in context["source_files"] if name.endswith("tally_test.c"))
            original = context["source_files"][path]
            found = context["target_analysis"]["findings"]
            edit = dict(
                path=path,
                source_sha256=sha256(original.encode()),
                content=original.replace("return 0", "return 0 * 1"),
                reason="Make it pass.",
                finding_ids=[found[0]["id"]] if found else [],
            )
            return answer(context, [edit])

        run = app.start_journey(self.imported(files), "unknown", "linux-arm64", "", "codex", None, None, self.workspace)
        identifier = run["root"]["id"]
        journey.decide(self.workspace, identifier, run["decision_hash"], "baseline_skip", PERSON, defer=True)
        model = StandInModel(change_the_test)
        with self.assertRaisesRegex(ValueError, "Edit path is read-only"):
            journey.advance(self.workspace, identifier, provider=model, token=Event())
        context = model.requests[0]["context"]
        self.assertTrue(any(name.endswith("tally_test.c") for name in context["source_files"]), "it can be read")
        self.assertFalse([name for name in context["editable_paths"] if name.endswith("_test.c")])
        self.assertTrue([name for name in context["editable_paths"] if name.endswith("src/tally.c")])
        stage = journey.status(self.workspace, identifier)["state"]["stage"]
        self.assertNotEqual(stage, "changes", "an edit to a test must never reach Review")


class FilesTooLargeForAModelToReplace(Workspace):
    """A model fixed mio in two files. One was 59 KB, so the whole answer, which was right, was refused.

    Until 2 December 2026 such a file was made read-only and named to the model. Now it is offered for
    exact replacements only (test_exact_replacements.py): a whole replacement of it would still be refused.
    """

    BIG = b"/* " + b"x" * 40000 + b" */\nint big(void);\n"
    TOLD = "These files are larger than 32 KB. Edit them only with replacements, never by giving the whole file: "

    def context(self, files):
        run = app.start_journey(self.imported(files), "unknown", "linux-arm64", "", "codex", None, None, self.workspace)
        identifier = run["root"]["id"]
        journey.decide(self.workspace, identifier, run["decision_hash"], "baseline_skip", PERSON, defer=True)

        def stop(context):
            raise ValueError("seen")

        model = StandInModel(stop)
        with self.assertRaisesRegex(ValueError, "seen"):
            journey.advance(self.workspace, identifier, provider=model, token=Event())
        return model.requests[0]["context"]

    def test_the_model_can_read_it_is_told_and_is_offered_it_for_replacements_only(self):
        context = self.context(project(include__all_in_one_DOT_h=self.BIG))
        big = "tally-main/include/all_in_one.h"
        self.assertIn(big, context["source_files"])
        self.assertIn(big, context["editable_paths"])
        self.assertIn("tally-main/src/tally.c", context["editable_paths"])
        told = context["instructions"].partition(self.TOLD)[2]
        self.assertTrue(told.startswith(big), "the large file is named, and only it")
        self.assertNotIn("tally-main/src/tally.c", told)

    def test_when_it_is_the_only_file_it_is_still_named(self):
        context = self.context({"one.c": self.BIG + MAIN})
        self.assertEqual(context["editable_paths"], ["tally-main/one.c"])
        self.assertIn(self.TOLD + "tally-main/one.c", context["instructions"])

    def test_a_project_with_no_large_file_gets_the_same_instructions(self):
        self.assertNotIn(self.TOLD, self.context(project())["instructions"])


if __name__ == "__main__":
    unittest.main()
