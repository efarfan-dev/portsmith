"""A project whose only CMake build sits below its top folder and builds files above it.

utf8.h keeps its one CMakeLists.txt in test/ and compiles ../utf8.h from there. With test/ as the build
root, the plan left utf8.h out and said "Selected build root excludes saved files". Portsmith now writes a
CMakeLists.txt at the top that only adds test/, the way it writes one for a Make project, and changes no
file of the project. Everything here is read as text; nothing is built or run.
"""

import tempfile
import unittest
from pathlib import Path

from test_switches_and_packages import packed

from mission_control_next import application as app
from mission_control_next.baseline_creation import planner

TEST_BUILD = b"""cmake_minimum_required(VERSION 3.15)
project(kit C)
include(CTest)
include_directories(${CMAKE_CURRENT_SOURCE_DIR}/..)
add_executable(kit_test main.c ../kit.h)
add_test(NAME kit_test COMMAND $<TARGET_FILE:kit_test>)
"""
FILES = {
    "kit-main/kit.h": b"static int kit(int n) { return n + 1; }\n",
    "kit-main/README.md": b"kit\n",
    "kit-main/test/CMakeLists.txt": TEST_BUILD,
    "kit-main/test/main.c": b'#include "kit.h"\nint main(void) { return kit(1) == 2 ? 0 : 1; }\n',
}


def upload(files):
    """The same files as the ZIP holds them: packed() puts them in its own kit-main/ folder."""
    return {name.removeprefix("kit-main/"): raw for name, raw in files.items()}


def start(files):
    """The plan a check started from these files would use. Nothing is built or run."""
    with tempfile.TemporaryDirectory() as folder:
        workspace = Path(folder)
        app.initialize(workspace)
        view = app.import_submission("kit.zip", packed(upload(files)), "kit", workspace, draft=True)
        value = app.start_journey(view["project"]["id"], "linux-x64", "linux-arm64", "", "codex", None, None, workspace)
        return value["plan"]


class TheTopWrapper(unittest.TestCase):
    def test_it_adds_the_one_folder_and_nothing_else(self):
        top, text, note = planner._top_wrapper(FILES, "kit-main/test")
        self.assertEqual(top, "kit-main")
        self.assertIn("only CMake build is in test/", note)
        self.assertIn("add_subdirectory(test)\n", text)
        self.assertEqual(text.count("add_subdirectory("), 1)
        self.assertIn("enable_testing()", text)

    def test_not_when_the_top_has_a_build_of_its_own(self):
        files = dict(FILES, **{"kit-main/CMakeLists.txt": b"project(kit C)\n"})
        self.assertIsNone(planner._top_wrapper(files, "kit-main/test"))

    def test_not_when_the_build_is_already_at_the_top(self):
        self.assertIsNone(planner._top_wrapper(FILES, "kit-main"))
        flat = {name.removeprefix("kit-main/"): raw for name, raw in FILES.items()}
        self.assertIsNone(planner._top_wrapper(flat, "."))

    def test_from_an_upload_with_no_common_folder(self):
        flat = {name.removeprefix("kit-main/"): raw for name, raw in FILES.items()}
        self.assertEqual(planner._top_wrapper(flat, "test")[0], ".")


class AWholePlan(unittest.TestCase):
    def test_the_whole_upload_is_built_and_no_file_is_left_behind(self):
        plan = start(FILES)
        self.assertEqual(plan["missing_configuration"], [])
        self.assertEqual(plan["build_root"], "kit-main")
        self.assertEqual(set(plan["source_mapping"].values()), set(FILES))
        self.assertIn("add_subdirectory(test)", plan["generated_files"]["CMakeLists.txt"])
        self.assertNotIn("CMakeLists.txt", plan["source_mapping"], "the written file never replaces one uploaded")
        self.assertEqual(plan["configuration"]["build"]["executable"], "test/kit_test")
        self.assertEqual([c["name"] for c in plan["baseline_cases"]], ["kit_test"])
        self.assertTrue([n for n in plan["notes"] if "Portsmith adds a CMakeLists.txt at the top" in n])

    def test_a_root_chosen_by_a_person_is_kept_as_it_was(self):
        with tempfile.TemporaryDirectory() as folder:
            workspace = Path(folder)
            view = app.import_submission("kit.zip", packed(upload(FILES)), workspace=workspace)
            proposal, _ = planner.proposal(
                workspace,
                view["project"]["id"],
                platform="linux-x64",
                target="linux-arm64",
                options={"build_root": "kit-main/test"},
            )
        self.assertNotIn("CMakeLists.txt", proposal["generated_files"])
        self.assertTrue([m for m in proposal["missing_configuration"] if "excludes saved files" in m])


if __name__ == "__main__":
    unittest.main()
