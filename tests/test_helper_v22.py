"""Build helper v22: results that fit, an analysis step that keeps going, and a package only Xcode asks for.

Three real checks stopped on 3 December with helper v21, each after the project had built:
- magic_enum builds 90 test programs, and fmt's results with its build were more than a run may keep. v21 keeps
  every build file or stops. v22 keeps the programs a check runs and every compile_commands.json, then the
  other build files smallest first while they fit, and names the rest. A build that a later run uses
  (target-build) is still kept whole or not at all.
- argh's Windows analysis printed more than a log may hold, because clang-cl reads -Wall as every warning.
  v22 lets an analysis step, and each compile it makes, run to its end, keeping the start and the end.
- yyjson asks for XCTest, REQUIRED, under if(XCODE). No build machine uses the Xcode generator, and v22's
  package rule, shared by the app and the helper, knows it.

v21 was installed and ran real checks, so it is archived as it was. It still runs every check it can, and the
app asks for v22 only when a plan needs it. No compiler or build tool is started: the helper's own code writes
every results package, and stand-in steps leave the files a real build would.
"""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import standin_github as github
from test_helper_v19 import PLATFORM, library, suite
from test_helper_v20 import built
from test_remote_build import a_request, by_name, released
from test_switches_and_packages import packed

from mission_control_next import application
from mission_control_next.baseline_creation import planner
from mission_control_next.github import wire, worker
from mission_control_next.github.artifacts import read_archive
from mission_control_next.storage import settings
from mission_control_next.storage.identities import sha256

V22 = "native-results-that-fit-v22"
V21 = "native-more-projects-v21"
MIB = 1048576
# v21's files as installed in the build repository on 3 December (commit 4c56f6a6), before the repository's
# name was written into the first one.
INSTALLED_V21 = {
    "backend/app/project_ci.py": "c1d25e4a04eed99c9775c389150f49ea2841483535feac967ec3df565118b19f",
    "backend/app/project_execution_data.py": "d04fd13af72528a4bb62ab44c480287cade6a571fbb074bb0f69a0494426d43f",
    "backend/app/project_suite.py": "d99907f6631025f82fc1b7f3445749ac86e166ea348820d4970bc36f55de1f0f",
    "backend/app/worker_data.py": "dafbdbe5affdb5cf0a65cdd98a3df558270990a2790e4fb87b4de6e62f1e5c52",
    "tools/ci/project_execution.py": "5dc6581daf25ceaf94e8343d114983ee22ca84011343582f411d82a2c0acba89",
    ".github/workflows/byteorder-repaired-build.yml": "3c628a8c1eed027b46aa5b137eb7c3a2274e4ed7a13070d288fc14a3d91bc42d",
    "tools/ci/project_process.py": "12dfbd9703d668d9be8e621b5ac5cd06273f8110d8aae9f32fd9da18d5eff70e",
}


class TheRelease(unittest.TestCase):
    def test_v22_and_v21_are_kept_exactly_as_they_were_installed(self):
        # v22 was installed on 3 December and ran real checks, so it is kept as it was (v23 came after it).
        self.assertNotEqual(wire.WORKER_RELEASE, V22)
        self.assertIn(V22, worker.ARCHIVES)
        self.assertEqual(released(V22).WORKER_RELEASE, V22)
        files = worker.bundle("owner/repo", release=V21)
        files["backend/app/project_ci.py"] = files["backend/app/project_ci.py"].replace(
            b"owner/repo", b"__EXECUTION_REPOSITORY__"
        )
        self.assertEqual({name: sha256(raw) for name, raw in files.items()}, INSTALLED_V21)
        self.assertEqual(released(V21).WORKER_RELEASE, V21)
        with github._worker(github.REPOSITORY["full_name"]) as (module, _):
            self.assertEqual(module.ci.WORKER_RELEASE, wire.WORKER_RELEASE)
        self.assertEqual(released(V22).LIMITS, released(V21).LIMITS, "v22 changes no limit")


# ---------------------------------------------------------------------------------------------------------------
# Results that fit


def program(name):
    return "test/" + name


def a_build(programs, big, *, program_bytes=MIB, big_bytes=20 * MIB):
    """A script whose build leaves `programs` test programs and `big` large build files of zeros.

    Each test of the plan runs one of the programs, as CTest reports it in the inventory.
    """
    names = ["t%02d" % i for i in range(1, programs + 1)]
    workspace = wire.execution_root(PLATFORM)

    def script(argv, step, plan):
        outcome = github.tests(names)(argv, step, plan) or github.Outcome()
        if step["phase"] == "inventory":
            tests = [
                {"name": name, "command": [workspace + "/build/" + program("prog-" + name), name]} for name in names
            ]
            outcome = github.Outcome(stdout=json.dumps({"kind": "ctestInfo", "tests": tests}).encode())
        if step["phase"] == "build" and step["name"].endswith("build"):
            outcome.writes = {"build/" + program("prog-" + name): b"\x7fELF" + b"\0" * program_bytes for name in names}
            outcome.writes.update({"build/lib/libbig-%d.a" % i: b"\0" * big_bytes for i in range(1, big + 1)})
            outcome.writes["build/compile_commands.json"] = b"[]"
            outcome.writes["build/test/input.txt"] = b"a small test input\n"
        return outcome

    return names, script


def produced(request, run_id, script, release=None):
    if release is None:
        raw, _ = github.produce(request, run_id, script, {})
    else:
        bundle = worker.bundle
        with patch.object(worker, "bundle", side_effect=lambda name: bundle(name, release=release)):
            raw, _ = github.produce(request, run_id, script, {})
    returned = read_archive(raw)
    return wire.decode(returned["comparison.json"]), returned


def big_source(count):
    """A library with `count` data files of 2 MiB beside its tests, which a request carries twice."""
    files = library(10)
    files.update({"test/data-%d.bin" % i: bytes([i]) * (2 * MIB) for i in range(count)})
    return files


def a_target_request(files, config, checks, platform, phase):
    """A target request with no original run behind it; target-build names one, which it never opens."""
    import time
    from uuid import uuid4

    now, revision = int(time.time()), uuid4().hex
    source = wire.identity(wire.manifest(files))
    plan = dict(
        id=uuid4().hex,
        revision=revision,
        execution_source_revision=revision,
        original_revision=revision,
        source_sha256=source,
        current_source_sha256=source,
        original_source_sha256=source,
        manifest=wire.manifest(files),
        checks=checks,
        platform=platform,
        nonce=uuid4().hex,
        mode="target",
        created_at=now,
        expires_at=now + 900,
    )
    if phase == "target-build":
        record = uuid4().hex
        plan.update(
            baseline=record,
            baseline_reference=dict(
                record=record,
                run_id="46000000999",
                artifact="project-execution-46000000999-" + "a" * 64,
                artifact_sha256="b" * 64,
                report_sha256="c" * 64,
                source_sha256=source,
                profile=wire.PROFILE,
            ),
        )
    plan["runner"] = wire.describe(files, checks, platform, plan["nonce"], config)
    return wire.request(plan, github.WORKER_COMMIT, phase, repository=github.REPOSITORY["full_name"])


class ResultsThatFit(unittest.TestCase):
    def check_kept(self, report, returned, names):
        self.assertNotIn("evidence_failure", report["response"])
        self.assertTrue(wire.verify_response(self.request, report, returned))
        kept = {n for n in returned if n.startswith("retained/")}
        for name in names:
            self.assertIn("retained/build/" + program("prog-" + name), kept, "a program a check runs")
        self.assertIn("retained/build/compile_commands.json", kept)
        self.assertIn("retained/build/test/input.txt", kept, "small files are kept before large ones")
        left = returned["retained/build-left-out.txt"].decode().split()
        self.assertTrue(left)
        self.assertTrue(all(name.startswith("build/lib/libbig-") for name in left), left)
        for name in left:
            self.assertNotIn("retained/" + name, kept)
        rows = [r for r in report["build_files_left_out"] if r["reason"] == "more than a run may keep"]
        self.assertEqual(sorted(r["path"] for r in rows), sorted(left))
        everything = sum(map(len, returned.values()))
        self.assertLessEqual(everything, wire.LIMITS["artifact_bytes"])
        return left

    def test_a_build_folder_larger_than_a_run_may_keep(self):
        """magic_enum: the build files alone are more than a run may keep."""
        files = library(10)
        names, script = a_build(10, 4)
        self.request = a_request(wire, files, built(files), suite(names), PLATFORM)
        report, returned = produced(self.request, 46000000301, script)
        left = self.check_kept(report, returned, names)
        self.assertEqual(len(left), 2, "two of the four large files fit beside the rest")
        self.assertEqual(report["environment"]["worker_release"], wire.WORKER_RELEASE)

    def test_v21_stopped_where_v22_keeps_going(self):
        files = library(10)
        names, script = a_build(10, 4)
        request = a_request(released(V21), files, built(files), suite(names), PLATFORM)
        report, returned = produced(request, 46000000302, script, release=V21)
        self.assertEqual(report["response"]["evidence_failure"]["kind"], "storage_bound")
        self.assertFalse([n for n in returned if n.startswith("retained/")])

    def test_build_files_that_fit_but_not_beside_the_receipt(self):
        """fmt: the files fit, but not beside the report, which holds the request and its source again."""
        files = big_source(4)
        names, script = a_build(10, 2)
        self.request = a_request(wire, files, built(files), suite(names), PLATFORM)
        report, returned = produced(self.request, 46000000303, script)
        left = self.check_kept(report, returned, names)
        self.assertEqual(left, ["build/lib/libbig-2.a"])
        for name, raw in files.items():
            self.assertEqual(returned["retained/source/" + name], raw, "the source is always kept whole")

    def test_a_build_that_fits_is_kept_exactly_as_v21_kept_it(self):
        files = library(10)
        names, script = a_build(10, 1)
        self.request = a_request(wire, files, built(files), suite(names), PLATFORM)
        report, returned = produced(self.request, 46000000304, script)
        older, kept = produced(
            a_request(released(V21), files, built(files), suite(names), PLATFORM), 46000000305, script, V21
        )
        self.assertNotIn("retained/build-left-out.txt", returned)
        self.assertEqual(
            {n: sha256(r) for n, r in returned.items() if n.startswith("retained/")},
            {n: sha256(r) for n, r in kept.items() if n.startswith("retained/")},
        )
        self.assertNotIn("more than a run may keep", json.dumps(report.get("build_files_left_out", [])))

    def test_a_build_a_later_run_uses_is_kept_whole_or_not_at_all(self):
        files = library(10)
        names, script = a_build(10, 4)
        self.request = a_target_request(files, built(files), suite(names), PLATFORM, "target-build")
        report, returned = produced(self.request, 46000000306, script)
        self.assertEqual(report["response"]["evidence_failure"]["kind"], "storage_bound")
        self.assertFalse([n for n in returned if n.startswith("retained/")])
        self.assertTrue(wire.verify_response(self.request, report, returned))
        # ... also when its files fit, but not beside the report
        files = big_source(4)
        names, script = a_build(10, 2)
        self.request = a_target_request(files, built(files), suite(names), PLATFORM, "target-build")
        report, returned = produced(self.request, 46000000307, script)
        self.assertEqual(report["response"]["evidence_failure"]["kind"], "storage_bound")
        self.assertFalse([n for n in returned if n.startswith("retained/")])

    def test_one_build_file_larger_than_a_whole_run_is_left_out(self):
        """Until v22 this stopped the run (test_helper_v18b planted it); it is not a file the app needs."""
        files = library(10)
        names, build = a_build(10, 0)

        def script(argv, step, plan):
            outcome = build(argv, step, plan)
            if step["phase"] == "build" and step["name"].endswith("build"):
                outcome.writes["build/required.data"] = b"x" * (wire.LIMITS["artifact_bytes"] + 1)
            return outcome

        self.request = a_request(wire, files, built(files), suite(names), PLATFORM)
        report, returned = produced(self.request, 46000000309, script)
        self.assertNotIn("evidence_failure", report["response"])
        self.assertTrue(wire.verify_response(self.request, report, returned))
        self.assertEqual(returned["retained/build-left-out.txt"], b"build/required.data\n")
        self.assertIn("retained/build/test/input.txt", returned)

    def test_room_is_set_aside_for_what_is_kept_after_the_build(self):
        """On Windows the analysis writes its records after the build files are chosen; they must still fit."""
        files = library(10)
        names, build = a_build(10, 4)

        def script(argv, step, plan):
            outcome = build(argv, step, plan)
            if step["name"] == "llvm-evidence":
                outcome.writes = {"ir/commands.json": b"[" + b" " * (15 * MIB) + b"]"}
            return outcome

        self.request = a_target_request(files, built(files), suite(names), WINDOWS, "target-check")
        report, returned = produced(self.request, 46000000308, script)
        left = self.check_kept(report, returned, names)
        self.assertEqual(len(returned["retained/ir/commands.json"]), 15 * MIB + 2)
        self.assertEqual(len(left), 3, "only one large file fits beside the records")


class WhatIsKeptFirst(unittest.TestCase):
    def fit(self, sizes, room, count=100, protected=(), reserve=0):
        with github._worker(github.REPOSITORY["full_name"]) as (module, _), tempfile.TemporaryDirectory() as folder:
            for name, size in sizes.items():
                (Path(folder) / name).parent.mkdir(parents=True, exist_ok=True)
                (Path(folder) / name).write_bytes(b"x" * size)
            try:
                kept, left = module.fitted(Path(folder), sizes, room, count, protected, reserve)
            except module.EvidenceFailure as error:
                return error.detail
        return sorted(kept), left

    def test_programs_and_compile_records_first_then_the_smallest(self):
        sizes = {"prog": 50, "sub/compile_commands.json": 30, "a.txt": 5, "b.txt": 10, "big.a": 40, "mid.a": 20}
        kept, left = self.fit(sizes, 110, protected={"prog"})  # 30 bytes left beside what must be kept
        self.assertEqual(kept, ["a.txt", "b.txt", "prog", "sub/compile_commands.json"])
        self.assertEqual(left, ["big.a", "mid.a"], "mid.a no longer fits once a.txt and b.txt are kept")

    def test_a_file_is_never_cut(self):
        kept, left = self.fit({"prog": 10, "x": 11}, 20, protected={"prog"})
        self.assertEqual((kept, left), (["prog"], ["x"]))

    def test_room_is_left_for_llvm_files_but_never_more_than_half(self):
        sizes = {"prog": 10, "a": 30, "b": 30}  # 90 bytes beside the program
        self.assertEqual(self.fit(sizes, 100, protected={"prog"}, reserve=30), (["a", "b", "prog"], []))
        self.assertEqual(self.fit(sizes, 100, protected={"prog"}, reserve=31), (["a", "prog"], ["b"]))
        self.assertEqual(self.fit(sizes, 100, protected={"prog"}, reserve=1000), (["a", "prog"], ["b"]))
        self.assertEqual(self.fit(sizes, 100, protected={"prog"}), (["a", "b", "prog"], []))

    def test_no_more_files_than_a_run_may_hold(self):
        kept, left = self.fit({"prog": 1, "a": 1, "b": 1, "c": 1}, 100, count=3, protected={"prog"})
        self.assertEqual((kept, left), (["a", "b", "prog"], ["c"]))

    def test_when_what_must_be_kept_does_not_fit_the_run_stops_as_before(self):
        failure = self.fit({"prog": 50, "other": 1}, 40, protected={"prog"})
        self.assertEqual(failure["kind"], "storage_bound")
        self.assertEqual(failure["path"], "retained/build/prog")
        failure = self.fit({"p1": 30, "p2": 30}, 40, protected={"p1", "p2"})
        self.assertEqual(failure["path"], "retained/build")
        self.assertEqual(self.fit({"p1": 1, "p2": 1}, 40, count=1, protected={"p1", "p2"})["kind"], "storage_bound")


# ---------------------------------------------------------------------------------------------------------------
# An analysis step that keeps going


WINDOWS = wire.PLATFORMS["windows-x64"]


class AnalysisKeepsGoing(unittest.TestCase):
    def test_an_analysis_step_may_keep_going_and_a_check_still_may_not(self):
        files = library(3)
        config = built(files)
        request = a_target_request(files, config, suite(["t01"]), WINDOWS, "target-check")
        self.assertIn("llvm-evidence", by_name(wire.approved_steps(request)))
        seen = {}
        base = github.tests(["t01"])

        def script(argv, step, plan):
            seen.setdefault(step["phase"], set()).add(step["keep_going"])
            return base(argv, step, plan)

        produced(request, 46000000311, script)
        self.assertEqual(seen["analysis"], {True})
        self.assertEqual(seen["build"], {True})
        self.assertEqual(seen["check"], {False})
        self.assertEqual(seen["inventory"], {False})

    def test_each_compile_of_the_analysis_keeps_going(self):
        asked = []
        with github._worker(github.REPOSITORY["full_name"]) as (module, _), tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for name in ("source", "build", "ir"):
                (root / name).mkdir()
            (root / "source/kit.c").write_text("int kit(void) { return 0; }\n")
            database = [
                {
                    "file": str(root / "source/kit.c"),
                    "directory": str(root / "build"),
                    "arguments": ["clang", "-c", str(root / "source/kit.c"), "-o", "kit.o"],
                }
            ]
            (root / "build/compile_commands.json").write_text(json.dumps(database))

            def capture(argv, **options):
                asked.append(options)
                Path(argv[argv.index("-o") + 1]).write_text("; stand-in IR\n")
                warning = "kit.c:1:1: warning: stand-in\n" * 20000  # about 600 KB, more than a log may hold
                return dict(
                    exit_code=0,
                    reason=None,
                    stdout=b"",
                    stderr=warning.encode()[:262144],
                    child_reaped=True,
                    elapsed_seconds=0.01,
                )

            with patch.object(module, "capture", capture), patch("builtins.print"):
                self.assertEqual(module.emit_ir(root), 0)
        self.assertEqual([options.get("keep_going") for options in asked], [True])


# ---------------------------------------------------------------------------------------------------------------
# A package only CMake's Xcode generator asks for


HEAD = (
    'cmake_minimum_required(VERSION 3.20)\nproject(kit C)\noption(KIT_TESTS "Tests" OFF)\n' "add_library(kit kit.c)\n"
)
XCODE_TESTS = (
    "if(KIT_TESTS)\n  enable_testing()\n  if(XCODE)\n    find_package(XCTest REQUIRED)\n  else()\n"
    "    add_executable(kit-test test.c)\n    add_test(NAME basics COMMAND kit-test)\n  endif()\nendif()\n"
)
REFUSED = "Declared dependencies cannot be silently skipped"


def answers(text, options=("KIT_TESTS=ON",)):
    files = {"CMakeLists.txt": text.encode(), "kit.c": b"int kit(void) { return 0; }\n"}
    app = wire.dependency_metadata(files, options=options)
    with github._worker(github.REPOSITORY["full_name"]) as (module, _):
        helper = module.ci.dependency_metadata(files, options=options)
    return app, helper


class OnlyXcodeAsks(unittest.TestCase):
    def test_no_build_machine_uses_xcode(self):
        app, helper = answers(HEAD + XCODE_TESTS)
        self.assertEqual(app, helper, "the app and the helper disagree")
        self.assertEqual(app["missing"], [])
        self.assertEqual(app["packages_kept_off"], {"XCTest": "XCODE"})
        files = {"CMakeLists.txt": (HEAD + XCODE_TESTS).encode()}
        v21 = worker.archived_rules(V21).dependency_metadata(files, options=("KIT_TESTS=ON",))
        self.assertTrue(v21["missing"], "v21 does not know it, so a plan like this needs v22")

    def test_cmake_is_told_not_to_look_for_it(self):
        files = {
            "CMakeLists.txt": (HEAD + XCODE_TESTS).encode(),
            "kit.c": b"int kit(void) { return 0; }\n",
            "test.c": b"int main(void) { return 0; }\n",
        }
        config = wire.inspect(files)["config"]
        config["build"].update(target="kit-test", executable="kit-test", options=["KIT_TESTS=ON"])
        request = a_request(wire, files, config, suite(["basics"]), PLATFORM)
        self.assertIn("-DCMAKE_DISABLE_FIND_PACKAGE_XCTest=TRUE", by_name(wire.approved_steps(request))["configure"])

    def test_anything_that_could_set_it_keeps_the_package_needed(self):
        for change in (
            "set(XCODE ON)\n",
            'option(XCODE "x" ON)\n',
            "set(${PREFIX}CODE ON)\n",
            'list(APPEND FLAGS "-DXCODE=1")\n',
        ):
            with self.subTest(change):
                app, helper = answers(HEAD + change + XCODE_TESTS)
                self.assertEqual(app, helper)
                self.assertTrue(app["missing"])
                self.assertNotIn("packages_kept_off", app)
        app, helper = answers(HEAD + XCODE_TESTS, options=("KIT_TESTS=ON", "XCODE=ON"))
        self.assertTrue(app["missing"], "turned on by the plan itself")

    def test_only_inside_if_xcode(self):
        for written in (
            XCODE_TESTS.replace("if(XCODE)", "if(NOT XCODE)"),
            XCODE_TESTS.replace("if(XCODE)", "if(XCODE OR APPLE)"),
            # in the else() of if(XCODE), CMake does look for it
            XCODE_TESTS.replace(
                "    find_package(XCTest REQUIRED)\n  else()\n",
                "    add_executable(x x.c)\n  else()\n    find_package(XCTest REQUIRED)\n",
            ),
        ):
            with self.subTest(written):
                app, helper = answers(HEAD + written)
                self.assertEqual(app, helper)
                self.assertTrue(app["missing"])

    def test_a_package_behind_an_ordinary_switch_still_names_its_switch(self):
        text = (
            HEAD
            + 'option(KIT_DOCS "Docs" OFF)\nif(KIT_DOCS)\n  if(XCODE)\n    find_package(Doxygen REQUIRED)\n  endif()\nendif()\n'
        )
        app, helper = answers(text)
        self.assertEqual(app, helper)
        self.assertEqual(app["packages_kept_off"], {"Doxygen": "KIT_DOCS"}, "the outermost switch that is off")

    def test_requests_made_for_v21_are_read_as_before(self):
        # Every switch v21 knew to be off gives the same commands now: the generator rule only adds packages
        # v21 refused, so no request v21 could make reads differently.
        guarded = 'option(DOCS "Documents" OFF)\nif(DOCS)\nfind_package(Doxygen REQUIRED)\nendif()\n'
        files = dict(library(2), **{"CMakeLists.txt": library(2)["CMakeLists.txt"] + guarded.encode()})
        older = released(V21)
        request = a_request(older, files, built(files), suite(["t01", "t02"]), PLATFORM)
        self.assertEqual(wire.validate(request), files)
        self.assertEqual(wire.approved_steps(request), older.approved_steps(request))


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

    def start(self, build):
        files = dict(library(2), **{"CMakeLists.txt": build})
        view = application.import_submission("library.zip", packed(files), "Library", self.workspace, draft=True)
        return application.start_journey(
            view["project"]["id"], "linux-x64", "linux-arm64", "", "codex", None, None, self.workspace
        )

    def test_v21_runs_a_package_behind_a_switch_and_only_v22_one_only_xcode_asks_for(self):
        root = library(2)["CMakeLists.txt"]
        switch = root + b'option(DOCS "Documents" OFF)\nif(DOCS)\nfind_package(Doxygen REQUIRED)\nendif()\n'
        xcode = root + b"if(XCODE)\nfind_package(XCTest REQUIRED)\nendif()\n"
        for build, kept_off, v21_asks in ((switch, {"Doxygen": "DOCS"}, False), (xcode, {"XCTest": "XCODE"}, True)):
            for release, asks in ((None, False), (V21, v21_asks), ("native-larger-projects-v19", True)):
                with self.subTest(kept_off=kept_off, release=release or V22):
                    self.connect(release)
                    value = self.start(build)
                    self.assertEqual(value["plan"]["packages_kept_off"], kept_off)
                    self.assertEqual(bool(value["plan"].get("packages_need_v22")), v21_asks)
                    self.assertEqual(value["execution_scope"]["needs_check_worker"], asks)

    def test_the_plan_says_why_the_package_is_not_fetched(self):
        root = library(2)["CMakeLists.txt"] + b"if(XCODE)\nfind_package(XCTest REQUIRED)\nendif()\n"
        with tempfile.TemporaryDirectory() as folder:
            workspace = Path(folder)
            application.initialize(workspace)
            files = dict(library(2), **{"CMakeLists.txt": root})
            view = application.import_submission("kit.zip", packed(files), workspace=workspace)
            plan, _ = planner.proposal(workspace, view["project"]["id"], platform="linux-x64", target="linux-arm64")
        notes = "\n".join(plan.get("notes", []))
        self.assertIn("CMake package XCTest is only asked for when CMake makes an Xcode project", notes)
        self.assertNotIn("switch that is off (XCODE)", notes)


if __name__ == "__main__":
    unittest.main()
