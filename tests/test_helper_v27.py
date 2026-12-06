"""Build helper v27: CTest's results are read as UTF-8 on every machine, and the LLVM step goes on past a
file the project's own build did not compile.

On 5 December 2026 we checked 16 real libraries from Linux x64 to Windows x64 with helper v26. Two of the
eight checks that stopped were stopped by the helper itself:

- tinyxml2: the helper read CTest's results with no encoding named, so in the machine's own. On Windows that
  is not UTF-8. It met a byte it could not read (0x81) and stopped with a Python error, and the run left no
  result at all.
- magic_enum: the project built. The helper then compiles each file of CMake's list again, to keep its LLVM.
  The list holds `test_configuration_compile_fail.cpp`, a test that must fail to compile; the project's
  build leaves it out. The helper stopped at it, and the tests never ran.

These self-tests hold v27 to exactly those two things, and try to get more past it: a file the build did
compile that fails here, a compile stopped for time, a file whose object we cannot name, two different
bytes read as one, and a request or a limit that changed.

The runs are played by the stand-in GitHub (standin_github.py), which runs the helper's own code; nothing
is built and nobody is asked.
"""

import contextlib
import difflib
import importlib.util
import io
import json
import pathlib
import shutil
import unittest
from unittest.mock import patch

import standin_github as github
import test_accept_difference as accept
import test_helper_v24 as v24
import test_ir_left_out as kept
from test_remote_build import RUN, SUITE, a_request, fixtures, released
from test_sanitizer_choice import TEST_NAMES

from mission_control_next.github import wire, worker

V27 = "native-results-as-written-v27"
V26 = "native-windows-library-path-v26"
LINUX = wire.PLATFORMS["linux-x64"]
BEYOND_ASCII = "naïve — Ёж 日本"
RESULTS = "existing_ctest_suite-junit.xml"


# The files of v27 as the branch that made it holds them (pull request 22), which is what is installed.
RELEASED_V27 = {
    ".github/workflows/byteorder-repaired-build.yml": "3c628a8c1eed027b46aa5b137eb7c3a2274e4ed7a13070d288fc14a3d91bc42d",
    "backend/app/project_ci.py": "cb49623422a427abd81cdb661dbaa42591027546648171227b9c533b8c9e06b5",
    "backend/app/project_execution_data.py": "d04fd13af72528a4bb62ab44c480287cade6a571fbb074bb0f69a0494426d43f",
    "backend/app/project_suite.py": "448f79ec93f6f6a49481d097dcbe0ba8ba9f672e777b89fe2e7d9658b5b19438",
    "backend/app/worker_data.py": "dafbdbe5affdb5cf0a65cdd98a3df558270990a2790e4fb87b4de6e62f1e5c52",
    "tools/ci/project_execution.py": "959953ab77d4350946c351b8cff5de27c11e1d7fe860c99c9c49b9422a59fa89",
    "tools/ci/project_process.py": "12dfbd9703d668d9be8e621b5ac5cd06273f8110d8aae9f32fd9da18d5eff70e",
}


class TheRelease(unittest.TestCase):
    def test_v27_and_v26_are_archives_and_v27_is_kept_exactly_as_it_was_released(self):
        """When this was written v27 was the newest helper. v28 came after it, so v27 is an archive too."""
        from mission_control_next.storage.identities import sha256

        self.assertIn(V27, worker.ARCHIVES)
        self.assertIn(V26, worker.ARCHIVES)
        self.assertEqual(released(V27).WORKER_RELEASE, V27)
        files = worker.bundle("owner/repo", release=V27)
        files["backend/app/project_ci.py"] = files["backend/app/project_ci.py"].replace(
            b"owner/repo", b"__EXECUTION_REPOSITORY__"
        )
        self.assertEqual({name: sha256(raw) for name, raw in files.items()}, RELEASED_V27)
        with github._worker(github.REPOSITORY["full_name"]) as (module, _):
            self.assertEqual(module.ci.WORKER_RELEASE, wire.WORKER_RELEASE)

    def test_no_limit_changed_and_a_request_made_for_v26_is_the_request_v27_reads(self):
        before, v27 = released(V26), released(V27)
        self.assertEqual(before.LIMITS, v27.LIMITS)
        _, files, config, _ = fixtures()[0]
        for rules, other in ((before, v27), (v27, before)):
            request = a_request(rules, files, config, SUITE + RUN, LINUX)
            other.validate(request, historical=False)
            self.assertEqual(v27.approved_steps(request), before.approved_steps(request))
            # A later helper's app still reads the request, with the limits it was made for.
            wire.validate(request)
            self.assertEqual(wire.approved_steps(request), before.approved_steps(request))

    def test_two_files_of_the_helper_changed_and_one_of_them_only_in_its_name(self):
        old, new = worker.bundle("owner/repo", release=V26), worker.bundle("owner/repo", release=V27)
        self.assertEqual(sorted(old), sorted(new))
        changed = sorted(name for name in new if new[name] != old[name])
        self.assertEqual(changed, ["backend/app/project_ci.py", "tools/ci/project_execution.py"])
        rules = [
            line
            for line in difflib.unified_diff(
                old[changed[0]].decode().splitlines(), new[changed[0]].decode().splitlines(), lineterm="", n=0
            )
            if line[:1] in "+-" and line[:3] not in ("+++", "---")
        ]
        self.assertEqual(rules, ["-WORKER_RELEASE = '%s'" % V26, "+WORKER_RELEASE = '%s'" % V27])


class WhoHasToUpdate(unittest.TestCase):
    """v26 is the helper every workspace was connected to when v27 was written. A check with tests of the
    project's own must still start there: at first only helpers up to v25 were listed, and it would not."""

    setUp = v24.WhoHasToUpdate.setUp
    connect = v24.WhoHasToUpdate.connect
    start = v24.WhoHasToUpdate.start

    def test_nobody_has_to_update_from_v26(self):
        for release in (None, V26):
            with self.subTest(release or V27):
                self.connect(release)
                value = self.start()
                self.assertTrue(any(c["command"][0] == "{ctest}" for c in value["plan"]["checks"]))
                self.assertFalse(value["execution_scope"]["needs_check_worker"])


@contextlib.contextmanager
def a_machine_whose_own_encoding_is_not_utf8():
    """Read CTest's results as Python on Windows reads a file when no encoding is named: in cp1252, and with
    an error for a byte cp1252 does not have. Every other read is as it is."""
    real = pathlib.Path.read_text

    def read_text(self, encoding=None, errors=None, **more):
        if self.name == RESULTS and encoding is None:
            return self.read_bytes().decode("cp1252", errors or "strict").replace("\r\n", "\n")
        return real(self, encoding=encoding, errors=errors, **more)

    with patch.object(pathlib.Path, "read_text", read_text):
        yield


def prints(text, on_windows=None):
    """Every test passes, and each prints `text` (and `on_windows` on the target, when it is given)."""

    def script(argv, step, plan):
        outcome = accept.PASSING(argv, step, plan)
        if getattr(outcome, "junit", None):
            said = on_windows if on_windows is not None and plan["platform"]["os"] == "windows" else text
            results = outcome.junit.replace('status="run">', 'status="run"><system-out>ok </system-out>').encode()
            # The results file as CTest leaves it, byte for byte: these bytes need not be UTF-8.
            outcome.writes = {RESULTS: results.replace(b"<system-out>ok ", b"<system-out>ok " + said)}
        return outcome

    return script


NEEDS = (
    unittest.skipUnless(shutil.which("clang"), "needs the clang compiler"),
    unittest.skipUnless(
        importlib.util.find_spec("reportlab"),
        "a finished check writes a PDF report; needs the app's installed packages: run `python3 mission_control.py test`",
    ),
)


def whole_check(cls):
    for need in NEEDS:
        cls = need(cls)
    return cls


@whole_check
class CTestsResultsAreReadAsUtf8(unittest.TestCase):
    """From Linux x64 to Windows x64 on the stand-in machines, with the helper's own reading of the results."""

    setUp = accept.AcceptingADifference.setUp
    start = accept.AcceptingADifference.start
    status = accept.AcceptingADifference.status
    decide = accept.AcceptingADifference.decide
    advance = accept.AcceptingADifference.advance
    target = accept.AcceptingADifference.target

    def results(self, run):
        return next(s["ctest_junit"] for s in run["document"]["stages"] if s.get("ctest_junit"))

    def test_text_beyond_ascii_is_read_where_the_machines_own_encoding_is_another(self):
        """tinyxml2's results held a byte cp1252 does not have (0x81), and the helper stopped there."""
        said = BEYOND_ASCII.encode()
        self.assertIn(b"\x81", said, "as the results that stopped v26 did")
        with a_machine_whose_own_encoding_is_not_utf8():
            value = self.start("windows-x64", prints(said))
        self.assertNotEqual(value["state"]["stage"], "attention", value["state"]["message"])
        target = self.target(value)
        self.assertIs(target["document"]["passed"], True)
        self.assertIn(BEYOND_ASCII, self.results(target), "read as it was written")
        self.assertEqual(self.results(target), self.results(value["executions"][0]), "and the same as on the original")

    def test_a_byte_that_is_not_utf8_is_kept_as_its_number(self):
        value = self.start("windows-x64", prints(b"caf\xe9 \x81"))
        self.assertNotEqual(value["state"]["stage"], "attention", value["state"]["message"])
        self.assertIn("ok caf\\xe9 \\x81", self.results(self.target(value)))

    def test_two_different_bytes_still_read_differently(self):
        value = self.start("windows-x64", prints(b"caf\xe9", on_windows=b"caf\xea"))
        self.assertEqual(value["state"]["stage"], "attention")
        target = self.target(value)["document"]
        self.assertIs(target["passed"], False)
        self.assertEqual(sorted(target["output_comparison"]["different"]), sorted(TEST_NAMES))

    def test_the_same_byte_on_both_machines_matches(self):
        value = self.start("windows-x64", prints(b"caf\xe9"))
        self.assertIs(self.target(value)["document"]["passed"], True)

    def test_line_ends_in_the_results_are_read_as_they_always_were(self):
        value = self.start("windows-x64", prints(b"one", on_windows=b"one\r\n"))
        self.assertNotIn("\r", self.results(self.target(value)))
        self.assertIn("ok one\n</system-out>", self.results(self.target(value)))


class TheLlvmStep(unittest.TestCase):
    """The helper's own step, with CMake's list of compile commands and a stand-in for the compiler."""

    def run_step(self, entries, fails=(), stopped=(), built=()):
        """Run emit_ir on `entries` of CMake's list. `fails` do not compile, `stopped` are stopped for time,
        and the build made an object for each of `built`. Returns (exit code, records, sources compiled)."""
        compiled = []
        with github._worker(github.REPOSITORY["full_name"]) as (module, folder):
            root = folder / "work"
            (root / "source" / "test").mkdir(parents=True)
            (root / "build").mkdir()
            (root / "ir").mkdir()
            database = []
            for name, how in entries:
                source = root / "source" / name
                item = dict(directory=str(root / "build"), file=str(source))
                objects = "CMakeFiles/x.dir/" + name + ".o"
                argv = ["clang++", "-Iinclude", "-c", str(source)]
                if how == "output":
                    item["output"] = objects
                elif how == "-o":
                    argv = ["clang++", "-o", objects, "-c", str(source)]
                elif how == "/Fo":
                    argv = ["clang-cl", "/Fo" + objects, "-c", "--", str(source)]
                elif how == "absolute":
                    item["output"] = str(root / "build" / objects)
                item["arguments"] = argv
                database.append(item)
                if name in built:
                    (root / "build" / objects).parent.mkdir(parents=True, exist_ok=True)
                    (root / "build" / objects).write_bytes(b"object")
            (root / "build" / "compile_commands.json").write_bytes(wire.encode(database))

            def capture(command, **options):
                name = next(pathlib.Path(arg).name for arg in command if arg.endswith(".cpp"))
                compiled.append(name)
                if name not in fails and name not in stopped:
                    out = next(a for a in command if a.endswith(".ll")).replace("/clang:", "")
                    pathlib.Path(out).write_bytes(b"; llvm\n")
                return dict(
                    # A compile that is stopped has no good exit code either.
                    exit_code=1 if name in fails or name in stopped else 0,
                    reason="TIMEOUT" if name in stopped else None,
                    stdout=b"",
                    stderr=b"error: static assertion failed\n" if name in fails else b"",
                    child_reaped=True,
                )

            printed = io.StringIO()
            with patch.object(module, "capture", capture), patch.object(module, "environment", lambda root: {}):
                with contextlib.redirect_stdout(printed):
                    code = module.emit_ir(root)
            written = root / "ir" / "commands.json"
            records = wire.decode(written.read_bytes()) if written.exists() else None
            seen = []
            decoder, rest = json.JSONDecoder(), printed.getvalue().lstrip()
            while rest:
                row, end = decoder.raw_decode(rest)
                seen.append(row)
                rest = rest[end:].lstrip()
            if records is not None:
                self.assertEqual(seen, records, "what the step printed is what it kept")
        return code, seen, compiled

    THREE = (("a.cpp", "output"), ("test/must_not_compile.cpp", "output"), ("c.cpp", "output"))

    def test_it_goes_on_past_a_file_the_build_did_not_compile(self):
        code, records, compiled = self.run_step(self.THREE, fails=["must_not_compile.cpp"], built=["a.cpp", "c.cpp"])
        self.assertEqual(code, 0)
        self.assertEqual(compiled, ["a.cpp", "must_not_compile.cpp", "c.cpp"], "the file after it was still done")
        self.assertEqual([r.get("not_built") for r in records], [None, True, None])
        self.assertEqual([r["exit_code"] for r in records], [0, 1, 0], "its failure is recorded as it was")
        self.assertIsNone(records[1]["llvm_sha256"])
        self.assertIn("static assertion failed", records[1]["stderr"])

    def test_a_file_the_build_did_compile_must_still_compile_here(self):
        code, records, compiled = self.run_step(
            self.THREE, fails=["must_not_compile.cpp"], built=["a.cpp", "test/must_not_compile.cpp", "c.cpp"]
        )
        self.assertEqual(code, 1)
        self.assertEqual(compiled, ["a.cpp", "must_not_compile.cpp"], "it stopped there, as before")
        self.assertNotIn("not_built", records[-1])

    def test_a_compile_stopped_for_time_stops_the_step_whether_the_file_was_built_or_not(self):
        code, records, compiled = self.run_step(self.THREE, stopped=["must_not_compile.cpp"], built=["a.cpp", "c.cpp"])
        self.assertEqual((code, compiled), (1, ["a.cpp", "must_not_compile.cpp"]))
        self.assertNotIn("not_built", records[-1])

    def test_the_object_is_found_however_the_command_names_it(self):
        for how in ("output", "-o", "/Fo", "absolute"):
            entries = (("a.cpp", how), ("b.cpp", how))
            with self.subTest(how, built=False):
                code, records, _ = self.run_step(entries, fails=["a.cpp"], built=["b.cpp"])
                self.assertEqual((code, [r.get("not_built") for r in records]), (0, [True, None]))
            with self.subTest(how, built=True):
                code, records, _ = self.run_step(entries, fails=["a.cpp"], built=["a.cpp", "b.cpp"])
                self.assertEqual((code, len(records)), (1, 1))

    def test_a_file_whose_object_the_command_does_not_name_stops_the_step_as_before(self):
        code, records, compiled = self.run_step((("a.cpp", "nothing"), ("b.cpp", "nothing")), fails=["a.cpp"])
        self.assertEqual((code, compiled), (1, ["a.cpp"]))
        self.assertNotIn("not_built", records[-1])

    def test_when_every_file_compiles_nothing_is_marked(self):
        code, records, _ = self.run_step(self.THREE, built=[])
        self.assertEqual(code, 0)
        self.assertEqual(len(records), 3)
        self.assertFalse(any("not_built" in r for r in records), "not built by the project, and it compiled: no mark")


class TheAppReadsTheMark(unittest.TestCase):
    def test_a_file_that_was_not_built_is_not_available_and_says_why(self):
        went = kept.record(0, kept.SMALL)
        not_built = dict(kept.record(1, kept.LARGE), exit_code=1, llvm_sha256=None, not_built=True)
        found = kept.units({"retained/ir/unit-0.ll": kept.SMALL}, [went, not_built])
        self.assertEqual([unit["available"] for unit in found], [True, False])
        self.assertNotIn("not_built", found[0])
        self.assertIs(found[1]["not_built"], True)
        self.assertEqual(found[1]["exit_code"], 1)

    def test_only_true_is_a_mark(self):
        for value in ("yes", 1, None, False):
            row = dict(kept.record(1, kept.LARGE), exit_code=1, llvm_sha256=None, not_built=value)
            found = kept.units({"retained/ir/unit-0.ll": kept.SMALL}, [kept.record(0, kept.SMALL), row])
            self.assertNotIn("not_built", found[1], value)


@whole_check
class ACheckWhoseLlvmStepWentPastAFile(unittest.TestCase):
    """As magic_enum would go with v27: the step passes with one file marked, and the tests then run."""

    setUp = accept.AcceptingADifference.setUp
    start = accept.AcceptingADifference.start
    status = accept.AcceptingADifference.status
    decide = accept.AcceptingADifference.decide
    advance = accept.AcceptingADifference.advance
    target = accept.AcceptingADifference.target

    def test_the_tests_run_and_the_check_is_decided_by_them(self):
        def script(argv, step, plan):
            if step["phase"] == "analysis":
                went = dict(argv=["clang-cl", "--", "C:\\x\\source\\a.cpp"], exit_code=0, reason=None, stderr="")
                marked = dict(
                    argv=["clang-cl", "--", "C:\\x\\source\\no.cpp"],
                    exit_code=1,
                    reason=None,
                    stderr="",
                    not_built=True,
                )
                return github.Outcome(stdout=(json.dumps(went) + "\n" + json.dumps(marked) + "\n").encode())
            return accept.PASSING(argv, step, plan)

        value = self.start("windows-x64", script)
        self.assertNotEqual(value["state"]["stage"], "attention", value["state"]["message"])
        stages = self.target(value)["document"]["stages"]
        self.assertEqual([s["state"] for s in stages if s["phase"] == "analysis"], ["passed"])
        self.assertTrue(any(s["phase"] == "check" and s["state"] == "passed" for s in stages), "the tests ran")
        self.assertIs(self.target(value)["document"]["passed"], True)


if __name__ == "__main__":
    unittest.main()
