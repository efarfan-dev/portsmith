"""The exact build and test commands Portsmith plans for each operating system and CPU.

Portsmith never builds a project on this computer: it plans a list of commands, a person reviews
it, and a GitHub runner of the right kind carries it out. These tests look at that list. They
show that a project's own CMake and CTest files are used as they are on every platform, and that
a library a project needs (through vcpkg or Conan) is fetched at the exact version it pins.

Nothing is built and nobody is contacted. Whether a real runner then succeeds is a separate
question that only a real remote run answers.
"""

import io
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from mission_control_next import application as app
from mission_control_next.github import wire
from mission_control_next.storage import project_store

EXAMPLES = Path(__file__).resolve().parents[1] / "src/mission_control_next/frontend/examples"
STAND_IN_ACCOUNT = {"provider": "codex", "model": "gpt-6.1-sol", "account": "stand-in", "connected": True}

CMAKE_WITH_A_LIBRARY = (
    "cmake_minimum_required(VERSION 3.20)\nproject(greeter CXX)\nfind_package(fmt CONFIG REQUIRED)\n"
    "add_executable(greeter src/main.cpp)\ntarget_link_libraries(greeter PRIVATE fmt::fmt)\n"
    "enable_testing()\nadd_test(NAME says_hello COMMAND greeter)\n"
)
MAIN_WITH_A_LIBRARY = '#include <fmt/core.h>\nint main() { fmt::print("hello\\n"); return 0; }\n'
VCPKG_PIN = "a" * 40
VCPKG_MANIFEST = json.dumps(
    {"name": "greeter", "version": "1.0.0", "dependencies": ["fmt"], "builtin-baseline": VCPKG_PIN}
)
CONAN_MANIFEST = "[requires]\nfmt/10.2.1\n\n[generators]\nCMakeDeps\nCMakeToolchain\n"


def greeter(**extra_files):
    """A tiny project that needs the fmt library, as a ZIP, plus any extra files."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("greeter/CMakeLists.txt", CMAKE_WITH_A_LIBRARY)
        archive.writestr("greeter/src/main.cpp", MAIN_WITH_A_LIBRARY)
        for name, text in extra_files.items():
            archive.writestr("greeter/" + name, text)
    return buffer.getvalue()


class PlannedCommands(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory()
        cls.workspace = Path(cls.folder.name)
        app.initialize(cls.workspace)
        cls.account = patch(
            "mission_control_next.ai.codex.connection.codex_binding", return_value=dict(STAND_IN_ACCOUNT)
        )
        cls.account.start()
        cls.plans = {}

    @classmethod
    def tearDownClass(cls):
        cls.account.stop()
        cls.folder.cleanup()

    def plan(self, label, name, raw):
        """The reviewed plan for a project and the project's files exactly as they will be sent."""
        if label not in self.plans:
            project = app.import_submission(name, raw, label, self.workspace, draft=True)["project"]["id"]
            run = app.start_journey(project, "unknown", "linux-arm64", "", "codex", None, None, self.workspace)
            plan = run["plan"]
            _, stored, _ = project_store._load(self.workspace, project, run["root"]["revision_id"])
            files = {sent: stored[original] for sent, original in plan["source_mapping"].items()}
            self.plans[label] = (plan, files)
        return self.plans[label]

    def example(self, name):
        return self.plan(name, name, (EXAMPLES / name).read_bytes())

    def steps(self, plan, files, platform):
        return wire.steps(files, plan["configuration"], plan["checks"], wire.PLATFORMS[platform], "original")


class CMakeNinjaCTest(PlannedCommands):
    def test_the_projects_own_build_and_test_files_are_used_on_every_platform(self):
        for name in ("thermal-drift-cpp.zip", "shopping-total.zip"):
            plan, files = self.example(name)
            for platform in wire.PLATFORMS:
                with self.subTest(example=name, platform=platform):
                    root = wire.execution_root(wire.PLATFORMS[platform])
                    by_name = {step["name"]: step["argv"] for step in self.steps(plan, files, platform)}

                    configure = by_name["configure"]
                    self.assertEqual(configure[:5], ["cmake", "-S", root + "/source", "-B", root + "/build"])
                    # On Windows a CMake project with no vcpkg or Conan is built with clang-cl, Clang's
                    # Microsoft-compatible driver, so CMake sets MSVC as it does for the project's own users.
                    if platform.startswith("windows"):
                        self.assertIn("-DCMAKE_C_COMPILER=clang-cl", configure)
                        self.assertIn("-DCMAKE_CXX_COMPILER=clang-cl", configure)
                    else:
                        self.assertIn("-DCMAKE_C_COMPILER=clang", configure)
                        self.assertIn("-DCMAKE_CXX_COMPILER=clang++", configure)
                    generator = configure[configure.index("-G") + 1]
                    self.assertEqual(generator, "Ninja" if platform.startswith("windows") else "Unix Makefiles")

                    self.assertEqual(by_name["build"][:3], ["cmake", "--build", root + "/build"])

                    suite = by_name["existing_ctest_suite"]
                    self.assertEqual(suite[:3], ["ctest", "--test-dir", root + "/build"])
                    self.assertIn("--no-tests=error", suite, "a project whose tests vanish must not pass")
                    self.assertTrue(suite[suite.index("--output-junit") + 1].startswith(root + "/"))

    def test_nothing_is_added_to_or_changed_in_the_project(self):
        for name in ("thermal-drift-cpp.zip", "shopping-total.zip"):
            with self.subTest(name):
                plan, files = self.example(name)
                self.assertEqual(plan.get("generated_files", {}), {})
                archive = zipfile.ZipFile(EXAMPLES / name)
                top = archive.namelist()[0].split("/")[0] + "/"
                self.assertEqual(files["CMakeLists.txt"], archive.read(top + "CMakeLists.txt"))

    def test_every_command_is_a_plain_program_call_inside_the_work_folder(self):
        plan, files = self.example("thermal-drift-cpp.zip")
        for platform in wire.PLATFORMS:
            root = wire.execution_root(wire.PLATFORMS[platform])
            steps = self.steps(plan, files, platform)
            if platform in wire.BUILT_ON:
                # A 32-bit build (helper v31) begins with the two commands that install the 32-bit libraries
                # from Ubuntu's packages. They are plain program calls too, and the only ones outside the folder.
                self.assertEqual([step["argv"] for step in steps[:2]], [list(argv) for argv in wire.LINUX_32_BIT])
                steps = steps[2:]
            for step in steps:
                with self.subTest(platform=platform, step=step["name"]):
                    self.assertIn(step["argv"][0], ("cmake", "ctest"))
                    for word in step["argv"]:
                        self.assertNotIn(word, ("&&", "||", ";", "|", "sh", "bash", "cmd.exe"))
                        if word.startswith(("/", "C:/")):
                            self.assertTrue(word.startswith(root + "/"), word)

    def test_the_steps_run_in_order_and_the_build_comes_before_the_tests(self):
        plan, files = self.example("thermal-drift-cpp.zip")
        for platform in wire.PLATFORMS:
            with self.subTest(platform):
                phases = [step["phase"] for step in self.steps(plan, files, platform)]
                self.assertEqual(phases, sorted(phases, key=["dependency", "build", "inventory", "check"].index))

    def test_a_project_with_cmake_presets_is_refused_rather_than_quietly_rewritten(self):
        plan, files = self.example("thermal-drift-cpp.zip")
        with_presets = dict(files, **{"CMakePresets.json": b'{"version": 3}'})
        with self.assertRaises(ValueError) as refused:
            wire.configuration(with_presets, plan["configuration"])
        self.assertIn("preset", str(refused.exception))


class LibrariesThroughVcpkgAndConan(PlannedCommands):
    def test_the_top_level_build_is_the_project_when_others_sit_inside_it(self):
        # A real repository (cargs) has its own CMakeLists.txt and another under demo/.
        def repository(*folders):
            buffer = io.BytesIO()
            with zipfile.ZipFile(buffer, "w") as archive:
                for folder in folders:
                    archive.writestr(
                        folder + "CMakeLists.txt",
                        "cmake_minimum_required(VERSION 3.20)\nproject(p C)\nadd_executable(p main.c)\n",
                    )
                    archive.writestr(folder + "main.c", "int main(void) { return 0; }\n")
            return buffer.getvalue()

        plan, _ = self.plan("Nested builds", "nested.zip", repository("lib/", "lib/demo/", "lib/tests/unit/"))
        self.assertEqual(plan["build_root"], "lib")
        with self.assertRaises(ValueError) as refused:
            self.plan("Side by side", "two.zip", repository("one/", "two/"))
        self.assertIn("Several build roots", str(refused.exception))

    def test_a_project_that_cannot_be_planned_leaves_no_run_behind(self):
        from mission_control_next.workflow.records import journal
        from mission_control_next.workflow.guided import journey

        def two_projects():
            buffer = io.BytesIO()
            with zipfile.ZipFile(buffer, "w") as archive:
                for folder in ("one/", "two/"):
                    archive.writestr(
                        folder + "CMakeLists.txt",
                        "cmake_minimum_required(VERSION 3.20)\nproject(p C)\nadd_executable(p main.c)\n",
                    )
                    archive.writestr(folder + "main.c", "int main(void) { return 0; }\n")
            return buffer.getvalue()

        project = app.import_submission("two.zip", two_projects(), "Unplannable", self.workspace, draft=True)["project"]
        with self.assertRaises(ValueError):
            app.start_journey(project["id"], "unknown", "linux-arm64", "", "codex", None, None, self.workspace)
        self.assertEqual(journey.roots(self.workspace, project["id"]), [])
        # A bare record left by an earlier version is passed over: it is in no list, the app
        # still starts with it there, and opening it gives a plain reason.
        _, _, _ = project_store._load(self.workspace, project["id"], None)
        revision = project_store.open_project(self.workspace, project["id"], None)["revision"]["id"]
        leftover = journal.append(
            self.workspace,
            revision,
            "journey",
            {"project_id": project["id"], "original": "unknown", "target": "linux-arm64", "provider": "codex"},
            key="journey:leftover",
        )[0]
        self.assertEqual(journey.roots(self.workspace, project["id"]), [])
        self.assertIsInstance(journey.recover(self.workspace), list)
        with self.assertRaises(ValueError) as refused:
            journey.status(self.workspace, leftover["id"])
        self.assertIn("never planned", str(refused.exception))

    def refused_for_32_bit(self, plan, files, platform):
        """A project that needs outside libraries is not built for 32-bit Linux (helper v31): Conan and vcpkg
        would fetch 64-bit ones."""
        with self.assertRaisesRegex(ValueError, "outside libraries cannot be built for 32-bit Linux"):
            self.steps(plan, files, platform)

    def test_a_project_without_a_manifest_fetches_nothing(self):
        plan, files = self.example("thermal-drift-cpp.zip")
        self.assertEqual(plan["configuration"]["dependencies"]["manager"], "none")
        for platform in wire.PLATFORMS:
            with self.subTest(platform):
                fetched = [step["name"] for step in self.steps(plan, files, platform) if step["phase"] == "dependency"]
                # Nothing of the project's is fetched. A 32-bit build installs the 32-bit libraries (v31).
                ours = ["32-bit-libraries-list", "32-bit-libraries"] if platform in wire.BUILT_ON else []
                self.assertEqual(fetched, ours)

    def test_vcpkg_is_checked_out_at_exactly_the_version_the_project_pins(self):
        plan, files = self.plan("Greeter with vcpkg", "greeter.zip", greeter(**{"vcpkg.json": VCPKG_MANIFEST}))
        self.assertEqual(
            plan["configuration"]["dependencies"],
            {"manager": "vcpkg", "manifest": "vcpkg.json", "tool_version": VCPKG_PIN},
        )
        self.assertEqual(plan["missing_configuration"], [])
        for platform in wire.PLATFORMS:
            with self.subTest(platform):
                if platform in wire.BUILT_ON:
                    self.refused_for_32_bit(plan, files, platform)
                    continue
                steps = self.steps(plan, files, platform)
                by_name = {step["name"]: step["argv"] for step in steps}
                root = wire.execution_root(wire.PLATFORMS[platform])
                self.assertEqual(
                    by_name["dependency-pin"], ["git", "-C", root + "/vcpkg", "checkout", "--detach", VCPKG_PIN]
                )
                phases = [step["phase"] for step in steps]
                self.assertLess(
                    max(i for i, phase in enumerate(phases) if phase == "dependency"),
                    phases.index("build"),
                    "the library is fetched before the project is configured",
                )
                # A project whose libraries come through vcpkg keeps clang, on Windows too.
                self.assertIn("-DCMAKE_C_COMPILER=clang", by_name["configure"])
                self.assertIn("-DCMAKE_CXX_COMPILER=clang++", by_name["configure"])
        windows = {step["name"]: step["argv"] for step in self.steps(plan, files, "windows-x64")}
        self.assertIn("--triplet=x64-windows-static", windows["dependency-package-install"])

    def test_conan_is_installed_at_a_pinned_version_and_told_the_platforms_real_compiler(self):
        plan, files = self.plan("Greeter with Conan", "greeter.zip", greeter(**{"conanfile.txt": CONAN_MANIFEST}))
        dependencies = plan["configuration"]["dependencies"]
        self.assertEqual((dependencies["manager"], dependencies["manifest"]), ("conan", "conanfile.txt"))
        self.assertRegex(dependencies["tool_version"], r"^\d+\.\d+\.\d+$")
        for platform in wire.PLATFORMS:
            with self.subTest(platform):
                if platform in wire.BUILT_ON:
                    self.refused_for_32_bit(plan, files, platform)
                    continue
                steps = self.steps(plan, files, platform)
                by_name = {step["name"]: step["argv"] for step in steps}
                root = wire.execution_root(wire.PLATFORMS[platform])
                self.assertEqual(by_name["dependency-tool-install"][-1], "conan==" + dependencies["tool_version"])
                install = by_name["dependencies"]
                self.assertEqual(install[1:3], ["install", root + "/source/conanfile.txt"])
                self.assertEqual(install[install.index("--profile:host") + 1], root + "/conan-profile")
                # The Conan profile names clang, so the project keeps clang, on Windows too.
                self.assertIn("-DCMAKE_C_COMPILER=clang", by_name["configure"])
                self.assertIn("-DCMAKE_CXX_COMPILER=clang++", by_name["configure"])

    def test_the_conan_settings_name_each_platforms_own_compiler_and_cpu(self):
        plan, _ = self.plan("Greeter with Conan", "greeter.zip", greeter(**{"conanfile.txt": CONAN_MANIFEST}))
        expected = {
            "linux-x64": ("Linux", "x86_64", "clang", "compiler.libcxx=libstdc++11"),
            "linux-arm64": ("Linux", "armv8", "clang", "compiler.libcxx=libstdc++11"),
            "macos-arm64": ("Macos", "armv8", "apple-clang", "compiler.libcxx=libc++"),
            "windows-x64": ("Windows", "x86_64", "clang", "compiler.runtime=static"),
        }
        for platform, (system, cpu, compiler, runtime) in expected.items():
            with self.subTest(platform):
                lines = wire.conan_profile(wire.PLATFORMS[platform], plan["configuration"], 18).splitlines()
                for line in ("os=" + system, "arch=" + cpu, "compiler=" + compiler, runtime, "compiler.version=18"):
                    self.assertIn(line, lines)


if __name__ == "__main__":
    unittest.main()
