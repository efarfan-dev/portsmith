"""Three things real libraries showed on 2 December 2026, and what must not change because of them.

libyaml and fmt choose their programs' folder only when nothing else has: `if(NOT DEFINED
CMAKE_RUNTIME_OUTPUT_DIRECTORY)`. The build machines never pass that variable, so the condition is
true there; read as unknown, it left the plan asking where CMake writes the test program.

cJSON runs its test programs by path, `${CMAKE_CURRENT_BINARY_DIR}/cJSON_test` and `./parse_number`,
not by name, so no test was matched to the program it runs.

Mustache's build failed in mustache.hpp, reached from tests/tests.cpp. The project was too large to
send whole, the request kept only the files on the error lines, and the model asked for tests.cpp.
"""

from io import BytesIO
from pathlib import Path
import shutil
import tempfile
from threading import Event
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from mission_control_next import application
from mission_control_next.baseline_creation import cmake_reading, planner
from mission_control_next.workflow.guided import journey

BASE = b"cmake_minimum_required(VERSION 3.20)\nproject(example CXX)\nenable_testing()\n"
MAIN = b"int main() { return 0; }\n"
TEST = b"add_executable(tests main.cpp)\nadd_test(NAME test-suite COMMAND tests)\n"
GUARD = (
    b'if(NOT DEFINED CMAKE_RUNTIME_OUTPUT_DIRECTORY)\n  set(CMAKE_RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin")\n'
)


def archive(files):
    buffer = BytesIO()
    with ZipFile(buffer, "w") as bundle:
        for name, raw in files.items():
            bundle.writestr(name, raw)
    return buffer.getvalue()


def project(root=b"", test=TEST):
    return {
        "CMakeLists.txt": BASE + root + b"add_subdirectory(test)\n",
        "test/CMakeLists.txt": test,
        "test/main.cpp": MAIN,
    }


class Planned(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.workspace = Path(folder.name)
        application.initialize(self.workspace)

    def plan(self, files):
        view = application.import_submission("library.zip", archive(files), "Library", self.workspace, draft=True)
        plan, _ = planner.proposal(self.workspace, view["project"]["id"], platform="linux-x64", options={})
        return plan

    def executable(self, files):
        return self.plan(files)["configuration"]["build"].get("executable")


class AFolderChosenOnlyWhenNothingElseHasChosen(Planned):
    def test_the_projects_own_folder_is_where_its_program_is_written(self):
        for guard in (GUARD, GUARD.replace(b"NOT DEFINED", b"NOT")):
            with self.subTest(guard=guard):
                plan = self.plan(project(guard + b"endif()\n"))
                self.assertEqual(plan["configuration"]["build"]["executable"], "bin/tests")
                self.assertEqual(plan["missing_configuration"], [])

    def test_the_other_branch_never_runs(self):
        other = b'else()\n  set(CMAKE_RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/never")\n'
        self.assertEqual(self.executable(project(GUARD + other + b"endif()\n")), "bin/tests")
        # Nothing in that branch is declared: not a program, not a function, not a loop's programs.
        never = b"  add_executable(phantom main.cpp)\n  function(made)\n  endfunction()\n"
        never += b"  foreach(n IN ITEMS one two)\n    add_executable(${n} main.cpp)\n  endforeach()\n"
        reading = cmake_reading.read(project(GUARD + other + never + b"endif()\n"))
        self.assertEqual(set(reading.executables), {"tests"})
        self.assertNotIn("made", reading.functions)

    def test_a_folder_set_before_the_condition_is_not_replaced_by_it(self):
        """In CMake the condition is false then: the first folder stands."""
        first = b'set(CMAKE_RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/first")\n'
        self.assertNotEqual(self.executable(project(first + GUARD + b"endif()\n")), "bin/tests")

    def test_anything_else_is_still_not_known(self):
        for guard in (
            GUARD.replace(b"NOT DEFINED", b"not defined"),  # CMake's words are upper case; this is not one
            # A name of the project's own that may or may not be set when the condition is read. (This was a
            # name nothing sets; on the build machines that one is never defined, so its branch is known to run.)
            b"if(FAST)\n  set(OUR_OUTPUT_DIRECTORY x)\nendif()\n"
            + GUARD.replace(b"CMAKE_RUNTIME_OUTPUT_DIRECTORY)", b"OUR_OUTPUT_DIRECTORY)"),
            GUARD.replace(b"CMAKE_RUNTIME_OUTPUT_DIRECTORY)", b"CMAKE_RUNTIME_OUTPUT_DIRECTORY AND FAST)"),
        ):
            with self.subTest(guard=guard):
                plan = self.plan(project(guard + b"endif()\n"))
                self.assertIn("Where does CMake write the tests executable", " ".join(plan["missing_configuration"]))
                self.assertNotIn("executable", plan["configuration"]["build"])


class ATestThatRunsItsProgramByPath(Planned):
    BY_NAME = TEST + b"add_executable(other main.cpp)\n"

    def program(self, command, extra=b""):
        test = b"add_executable(tests main.cpp)\nadd_executable(other main.cpp)\n" + (
            b"add_test(NAME test-suite COMMAND " + command + extra + b")\n"
        )
        reading = cmake_reading.read(project(test=test))
        declared = reading.tests[0]
        return cmake_reading.test_program(declared["arguments"], reading.executables, declared.get("binary"))

    def test_a_path_to_where_the_program_is_written_names_it(self):
        self.assertEqual(self.program(b'"${CMAKE_CURRENT_BINARY_DIR}/tests"'), "tests")
        self.assertEqual(self.program(b"./tests"), "tests")

    def test_a_path_anywhere_else_is_left_as_written(self):
        self.assertEqual(self.program(b'"${CMAKE_BINARY_DIR}/tests"'), "/portsmith-build/tests")
        self.assertEqual(self.program(b"./tests", b" WORKING_DIRECTORY ${CMAKE_BINARY_DIR}"), "./tests")
        self.assertEqual(self.program(b"../tests"), "../tests")
        self.assertEqual(
            self.program(b'"${CMAKE_CURRENT_BINARY_DIR}/../test/tests"'), "/portsmith-build/test/../test/tests"
        )

    def test_the_plan_runs_the_suite_through_the_program_the_path_names(self):
        for command in (b'"${CMAKE_CURRENT_BINARY_DIR}/tests"', b"./tests"):
            with self.subTest(command=command):
                test = b"add_executable(tests main.cpp)\nadd_executable(other main.cpp)\n"
                plan = self.plan(project(test=test + b"add_test(NAME test-suite COMMAND " + command + b")\n"))
                self.assertEqual(plan["missing_configuration"], [])
                self.assertEqual(plan["configuration"]["build"]["target"], "tests")


class WhatASearchFoundIsNotASwitch(Planned):
    def test_a_program_ctest_found_is_not_turned_on(self):
        test = (
            b"add_executable(tests main.cpp)\n"
            b"if(MEMORYCHECK_COMMAND)\n  add_test(NAME test-suite COMMAND ${MEMORYCHECK_COMMAND} ./tests)\n"
            b"else()\n  add_test(NAME test-suite COMMAND ./tests)\nendif()\n"
        )
        options = self.plan(project(test=test))["configuration"]["build"].get("options", [])
        self.assertFalse([o for o in options if o.startswith(("MEMORYCHECK_COMMAND", "VALGRIND_PROGRAM"))], options)

    def test_a_projects_own_switch_is_still_turned_on(self):
        test = b"if(EXAMPLE_TESTS)\n" + TEST + b"endif()\n"
        self.assertIn("EXAMPLE_TESTS=ON", self.plan(project(test=test))["configuration"]["build"].get("options", []))


class TestsBehindTheProjectsOwnValgrindSwitch(Planned):
    """jansson builds memcheck__ tests, which run its tests under valgrind, only with its own switch on."""

    def build_file(self, declared=b"OFF", condition=b"EXAMPLE_TEST_WITH_VALGRIND"):
        option = b'option(EXAMPLE_TEST_WITH_VALGRIND "Run the tests under valgrind." ' + declared + b")\n"
        return (
            option
            + b"add_executable(tests main.cpp)\nadd_test(NAME plain COMMAND tests)\n"
            + b"if("
            + condition
            + b")\n  add_test(NAME memcheck__plain COMMAND valgrind ./tests)\nendif()\n"
        )

    def cases(self, plan):
        from mission_control_next.baseline_creation import guided_checks

        return [row["name"] for row in guided_checks.cases(plan)]

    def test_they_are_not_checks_and_the_switch_stays_off(self):
        plan = self.plan(project(test=self.build_file()))
        self.assertEqual(self.cases(plan), ["plain"])
        self.assertFalse(plan["configuration"]["build"].get("options"))
        self.assertIn(
            "built only when the project's own switch EXAMPLE_TEST_WITH_VALGRIND is on", " ".join(plan["notes"])
        )

    def test_a_switch_the_project_turns_on_itself_is_left_as_it_is(self):
        self.assertIn("memcheck__plain", self.cases(self.plan(project(test=self.build_file(declared=b"ON")))))

    def test_a_condition_that_is_not_the_projects_own_switch_is_not_this(self):
        plan = self.plan(project(test=self.build_file(condition=b"HAVE_VALGRIND")))
        self.assertIn("memcheck__plain", self.cases(plan))
        self.assertNotIn("is on, to run under valgrind", " ".join(plan["notes"]))


class WhatTheBuildMachinesCompilerSettles(Planned):
    """optional-lite and span-lite build per-standard test programs for Clang and one plain program for any
    other compiler, chosen through HAS_STD_FLAGS, which both Microsoft's branch and Clang's set to TRUE.
    The build machines always use Clang: Apple's Clang on a Mac, clang-cl on Windows."""

    CHAIN = (
        b"set(HAS_FLAGS FALSE)\n"
        b"if(MSVC)\n  set(HAS_FLAGS TRUE)\n"
        b'elseif(CMAKE_CXX_COMPILER_ID MATCHES "GNU|Clang|AppleClang")\n  set(HAS_FLAGS TRUE)\n'
        b"else()\n  set(HAS_FLAGS FALSE)\nendif()\n"
    )
    PROGRAMS = (
        b"if(HAS_FLAGS)\n  add_executable(fast main.cpp)\n  add_test(NAME fast COMMAND fast)\n"
        b"else()\n  add_executable(slow main.cpp)\n  add_test(NAME slow COMMAND slow)\nendif()\n"
    )

    def reading(self, test):
        return cmake_reading.read(project(test=test))

    def test_a_value_every_possible_branch_sets_is_known(self):
        reading = self.reading(self.CHAIN + self.PROGRAMS)
        self.assertEqual(set(reading.executables), {"fast"})
        self.assertEqual(reading.never_built, ["slow"])
        plan = self.plan(project(test=self.CHAIN + self.PROGRAMS))
        self.assertEqual(plan["configuration"]["build"]["target"], "fast")
        from mission_control_next.baseline_creation import guided_checks

        self.assertEqual([row["name"] for row in guided_checks.cases(plan)], ["fast"])
        self.assertIn(
            "declared only for a compiler that neither of this check's build machines uses (slow)",
            " ".join(plan["notes"]),
        )

    def test_a_value_that_depends_on_the_machine_is_not(self):
        for chain in (
            b"set(HAS_FLAGS FALSE)\nif(MSVC)\n  set(HAS_FLAGS TRUE)\nendif()\n",  # one branch may not run
            b"if(MSVC)\n  set(HAS_FLAGS TRUE)\nelse()\n  set(HAS_FLAGS FALSE)\nendif()\n",  # the branches differ
            b"if(MSVC)\n  set(HAS_FLAGS TRUE)\nelseif(A)\n  set(HAS_FLAGS FALSE)\nelse()\n  set(HAS_FLAGS TRUE)\nendif()\n",
            b'if(CMAKE_CXX_COMPILER_ID STREQUAL "Clang")\n  set(HAS_FLAGS TRUE)\nelse()\n  set(HAS_FLAGS FALSE)\nendif()\n',
            b'if(CMAKE_CXX_COMPILER_ID MATCHES "AppleClang")\n  set(HAS_FLAGS TRUE)\nelse()\n  set(HAS_FLAGS FALSE)\nendif()\n',
        ):
            with self.subTest(chain=chain):
                reading = self.reading(chain + self.PROGRAMS)
                self.assertEqual(set(reading.executables), {"fast", "slow"})
                self.assertEqual(reading.never_built, [])

    def test_a_compiler_none_of_the_machines_use_never_builds(self):
        test = b'if(CMAKE_CXX_COMPILER_ID MATCHES "GNU")\n  add_executable(gnu main.cpp)\n  add_test(NAME gnu COMMAND gnu)\nendif()\n'
        reading = self.reading(TEST + test)
        self.assertNotIn("gnu", reading.executables)
        self.assertEqual(reading.never_built, ["gnu"])

    def test_microsofts_compiler_is_known_only_from_both_machines(self):
        chain = (
            b"set(LATEST FALSE)\nif(MSVC)\n  set(LATEST TRUE)\nendif()\n"
            b"if(LATEST)\n  add_executable(latest main.cpp)\n  add_test(NAME latest COMMAND latest)\nendif()\n"
        )
        files = project(test=TEST + chain)
        self.assertNotIn("latest", cmake_reading.read(files, {"linux"}).executables)
        self.assertEqual(cmake_reading.read(files, {"linux", "macos"}).never_built, ["latest"])
        self.assertIn("latest", cmake_reading.read(files, {"windows"}).executables)
        from mission_control_next.baseline_creation import guided_checks

        plan = self.plan(files)  # planned for Linux x64
        self.assertEqual([row["name"] for row in guided_checks.cases(plan)], ["test-suite"])
        for systems in ({"linux", "windows"}, ()):
            with self.subTest(systems=systems):
                reading = cmake_reading.read(files, systems)
                self.assertIn("latest", reading.executables)
                self.assertEqual(reading.never_built, [])

    def test_a_chain_nothing_settles_is_read_as_it_always_was(self):
        test = (
            b"if(A)\n  add_executable(one main.cpp)\nelseif(B)\n  add_executable(two main.cpp)\n"
            b"elseif(C)\n  add_executable(three main.cpp)\nelse()\n  add_executable(four main.cpp)\nendif()\n"
        )
        reading = self.reading(test)
        self.assertEqual(
            {name: reading.executables[name]["conditions"] for name in ("one", "two", "three", "four")},
            {
                "one": ["A"],
                "two": ["not (A)", "B"],
                "three": ["not (not (A))", "C"],
                "four": ["not (not (not (A)))"],
            },
        )


class TheFileAFailingHeaderWasReachedFrom(unittest.TestCase):
    TEXTS = {
        "p/CMakeLists.txt": "project(p C)\n",
        "p/tests/tests.c": '#include "framework.h"\n#include "lib.h"\n',
        "p/tests/framework.h": "/* a test framework */\n",
        "p/include/lib.h": '#include "base.h"\n',
        "p/include/base.h": "\n",
        "p/src/other.c": "\n",
    }
    VIEW = {
        "inspection": {
            "files": [
                {"path": name, "roles": ["build_file"] if name.endswith(".txt") else ["source"]} for name in TEXTS
            ],
            "includes": [
                {
                    "path": "p/tests/tests.c",
                    "form": "quoted",
                    "requested": "framework.h",
                    "resolved": "p/tests/framework.h",
                },
                {"path": "p/tests/tests.c", "form": "quoted", "requested": "lib.h", "resolved": None},
                {"path": "p/include/lib.h", "form": "quoted", "requested": "base.h", "resolved": "p/include/base.h"},
            ],
        }
    }
    SCOPE = {"policy": "files-a-build-reads-v1", "sent": 6, "not_sent": ["p/README.md"], "total": 7}
    CLANG = (
        "In file included from /home/runner/source/tests/tests.c:2:\n/home/runner/source/include/lib.h:1:1: error: x\n"
    )
    GCC = (
        "In file included from /home/runner/source/include/lib.h:1,\n"
        "                 from /home/runner/source/tests/tests.c:2:\n"
        "/home/runner/source/include/base.h:1:1: error: x\n"
    )

    def choose(self, output, texts=None):
        failed = {"document": {"stages": [{"exit_code": 1, "stdout": "", "stderr": output}]}}
        return journey._files_the_failure_names(self.VIEW, texts or self.TEXTS, self.SCOPE, [], failed)

    def test_it_is_sent_without_the_headers_it_includes(self):
        for output in (self.CLANG, self.GCC, self.CLANG.replace("/", "\\")):
            with self.subTest(output=output):
                sent, scope = self.choose(output)
                self.assertIn("p/tests/tests.c", sent)
                self.assertNotIn("p/tests/framework.h", sent, "the file's own headers stay behind")
                self.assertNotIn("p/src/other.c", sent)
                self.assertEqual(scope["policy"], "files-the-failure-names-v2")

    def test_a_large_one_is_not_sent(self):
        texts = dict(self.TEXTS, **{"p/tests/tests.c": "x" * (journey.INCLUDING_BYTES + 1)})
        sent, scope = self.choose(self.CLANG, texts)
        self.assertNotIn("p/tests/tests.c", sent)
        self.assertEqual(scope["policy"], "files-the-failure-names-v1")

    def test_without_such_a_line_the_choice_is_as_it_was(self):
        sent, scope = self.choose("/home/runner/source/include/lib.h:1:1: error: x\n")
        self.assertEqual(set(sent), {"p/CMakeLists.txt", "p/include/lib.h", "p/include/base.h"})
        self.assertEqual(scope["policy"], "files-the-failure-names-v1")

    def test_only_an_error_makes_the_line_count(self):
        """A warning reached the same way names no file; nothing beyond the old choice is sent."""
        output = "In file included from /home/runner/source/tests/tests.c:2:\nwarning: unused\n"
        output += "/home/runner/source/src/other.c:1:1: error: y\n"
        sent, scope = self.choose(output)
        self.assertIn("p/tests/tests.c", sent)  # it is on an "In file included from" line of the failed build
        output = "/home/runner/source/src/other.c:1:1: warning: y\nmake: *** [all] Error 2\n"
        self.assertNotIn("p/tests/tests.c", (self.choose(output) or ({},))[0])


class TheFilesTheLastAnswerAskedFor(TheFileAFailingHeaderWasReachedFrom):
    ERROR = "/home/runner/source/include/lib.h:1:1: error: x\n"

    def ask(self, *questions, texts=None):
        failed = {"document": {"stages": [{"exit_code": 1, "stdout": "", "stderr": self.ERROR}]}}
        return journey._files_the_failure_names(self.VIEW, texts or self.TEXTS, self.SCOPE, [], failed, questions)

    def test_a_file_asked_for_by_its_listed_name_is_sent_without_its_headers(self):
        sent, scope = self.ask("Please supply p/tests/tests.c and p/README.md.")
        self.assertIn("p/tests/tests.c", sent)
        self.assertNotIn("p/tests/framework.h", sent)
        self.assertNotIn("p/README.md", sent, "only the files a build reads can be sent")
        self.assertEqual(scope["policy"], "files-the-failure-names-v2")

    def test_a_large_file_asked_for_is_not_sent(self):
        texts = dict(self.TEXTS, **{"p/tests/tests.c": "x" * (journey.INCLUDING_BYTES + 1)})
        sent, scope = self.ask("Please supply p/tests/tests.c.", texts=texts)
        self.assertNotIn("p/tests/tests.c", sent)
        self.assertEqual(scope["policy"], "files-the-failure-names-v1")

    def test_nothing_asked_changes_nothing(self):
        self.assertEqual(self.ask(), self.choose(self.ERROR))
        self.assertEqual(self.ask("What should whitespace mean for wide strings?"), self.choose(self.ERROR))

    def test_only_a_question_from_an_answer_that_asked_counts(self):
        def run(response):
            result = {"document": {"response": response}}
            with (
                patch.object(journey, "_saved", return_value=[{"id": "request"}]),
                patch.object(journey.journal, "child", return_value=result),
            ):
                return journey._files_asked_for(Path("."), {"id": "run"})

        questions = [{"id": "q", "question": "Please supply p/tests/tests.c.", "why_required": "callers"}]
        self.assertEqual(
            run({"decision": "needs_information", "questions": questions}), ["Please supply p/tests/tests.c."]
        )
        self.assertEqual(run({"decision": "patch", "questions": questions}), [])
        self.assertEqual(run({"decision": "needs_information", "questions": [{"id": "q"}, "text"]}), [])
        with patch.object(journey, "_saved", return_value=[]):
            self.assertEqual(journey._files_asked_for(Path("."), {"id": "run"}), [])


@unittest.skipUnless(shutil.which("clang"), "needs the clang compiler")
class TheNextAttemptSendsWhatTheLastAnswerAskedFor(unittest.TestCase):
    """End to end, on a project too large to send even as the files a build reads."""

    def setUp(self):
        import test_real_projects as real
        from test_whole_check import PERSON, STAND_IN_ACCOUNT, StandInModel, answer

        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.workspace = Path(folder.name)
        application.initialize(self.workspace)
        account = patch("mission_control_next.ai.codex.connection.codex_binding", return_value=dict(STAND_IN_ACCOUNT))
        account.start()
        self.addCleanup(account.stop)
        files = real.AProjectTooLargeToSendEvenAsTheFilesABuildReads.FILES
        view = application.import_submission("tally.zip", archive(files), "Tally", self.workspace, draft=True)
        run = application.start_journey(
            view["project"]["id"], "unknown", "linux-arm64", "", "codex", None, None, self.workspace
        )
        self.run_id = run["root"]["id"]
        journey.decide(self.workspace, self.run_id, run["decision_hash"], "baseline_skip", PERSON, defer=True)

        def asks(context):
            reply = answer(context, [], decision="needs_information")
            reply["questions"] = [
                {"id": "callers", "question": "Please supply test/main.c.", "why_required": "callers"}
            ]
            return reply

        self.model = StandInModel(asks)
        value = journey.advance(self.workspace, self.run_id, provider=self.model, token=Event())
        self.assertEqual(value["state"]["stage"], "changes")
        journey.decide(self.workspace, self.run_id, value["decision_hash"], "revise", PERSON, "Here it is.", defer=True)
        journey.advance(self.workspace, self.run_id, provider=self.model, token=Event())

    def test_the_file_asked_for_is_in_the_next_request_and_not_the_first(self):
        first, second = (request["context"] for request in self.model.requests[:2])
        self.assertNotIn("test/main.c", first["source_files"])
        self.assertIn("test/main.c", second["source_files"])
        self.assertEqual(second["source_scope"]["policy"], "files-the-failure-names-v2")
        self.assertIn("the files the previous answer asked for by name", second["instructions"])
        self.assertNotIn("test/main.c", second["editable_paths"], "a test stays read-only")


@unittest.skipUnless(shutil.which("clang"), "needs the clang compiler")
class WhenTheFilesAskedForDoNotFit(unittest.TestCase):
    """The next attempt is sent as it would have been before they were added, not refused."""

    def test_the_request_goes_without_them(self):
        import test_real_projects as real
        from test_whole_check import PERSON, STAND_IN_ACCOUNT, StandInModel, answer
        from mission_control_next.github import wire

        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        workspace = Path(folder.name)
        application.initialize(workspace)
        account = patch("mission_control_next.ai.codex.connection.codex_binding", return_value=dict(STAND_IN_ACCOUNT))
        account.start()
        self.addCleanup(account.stop)
        files = real.AProjectTooLargeToSendEvenAsTheFilesABuildReads.FILES
        view = application.import_submission("tally.zip", archive(files), "Tally", workspace, draft=True)
        run = application.start_journey(
            view["project"]["id"], "unknown", "linux-arm64", "", "codex", None, None, workspace
        )
        identifier = run["root"]["id"]
        journey.decide(workspace, identifier, run["decision_hash"], "baseline_skip", PERSON, defer=True)

        def asks(context):
            reply = answer(context, [], decision="needs_information")
            reply["questions"] = [
                {"id": "unused", "question": "Please supply include/unused_00.h.", "why_required": "x"}
            ]
            return reply

        model = StandInModel(asks)
        value = journey.advance(workspace, identifier, provider=model, token=Event())
        first = model.requests[0]["context"]
        journey.decide(workspace, identifier, value["decision_hash"], "revise", PERSON, "Here it is.", defer=True)
        # Room for the second request as it was, and not for an 11 KB header more.
        with patch.object(journey, "SCOPED_REQUEST_BYTES", len(wire.encode(first)) + 3000):
            journey.advance(workspace, identifier, provider=model, token=Event())
        second = model.requests[1]["context"]
        self.assertNotIn("include/unused_00.h", second["source_files"])
        self.assertEqual(set(second["source_files"]), set(first["source_files"]))
        self.assertEqual(second["source_scope"]["policy"], "files-the-failure-names-v1")


if __name__ == "__main__":
    unittest.main()
