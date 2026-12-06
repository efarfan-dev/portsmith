"""A stand-in for GitHub, for checks that need a whole remote build without a real one.

Portsmith never builds a project on this computer: it sends reviewed commands to GitHub, a runner
there carries them out, and Portsmith downloads and verifies the results. This module plays
GitHub's side of that conversation from memory.

Two things keep it honest:

* Portsmith's own GitHub code (github/jobs.py) is used unchanged. Only the lowest layer, the
  call that would reach api.github.com, is answered here.
* The results package is written by the real worker (github/worker_template), the same code a
  GitHub runner executes. Only the single function that would start a program is replaced, by a
  script that says what each command "printed" and how it ended. No compiler, build tool or
  project code is ever started.
"""

import base64
import contextlib
import hashlib
import importlib
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from mission_control_next.github import wire, worker
from mission_control_next.github.jobs import GitHub
from mission_control_next.storage import settings
from mission_control_next.storage.identities import sha256

REPOSITORY = {
    "full_name": "example-owner/portsmith-builds",
    "id": 1001,
    "private": True,
    "owner": {"id": 2002, "login": "example-owner"},
}
WORKER_COMMIT = "c" * 40
# What each platform's build machine says it is. 32-bit x86 Linux is built on the 64-bit x86 Linux machine
# (helper v31), which says x86_64, as GitHub's does.
MACHINES = {"x86_64": "x86_64", "arm64": "arm64", "i686": "x86_64"}
SYSTEMS = {"linux": "Linux", "macos": "Darwin", "windows": "Windows"}


def connect(workspace):
    """Save a GitHub connection that names the stand-in repository and the current worker."""
    files = worker.bundle(REPOSITORY["full_name"])
    binding = {
        "provider": "github",
        "active": True,
        "id": "stand-in-connection",
        "account": {"id": 2002, "login": "example-owner"},
        "repository": dict(REPOSITORY),
        "worker": {"commit": WORKER_COMMIT, "files": {name: sha256(raw) for name, raw in files.items()}},
    }
    settings.save(workspace, dict(settings.load(workspace), github=binding))
    return binding


def tests(names, failing=(), build_fails=False):
    """A script for one remote run: the build works (or not) and CTest reports these tests.

    `names` are the project's test names, `failing` the ones that fail. CTest's two answers are
    written the way the real tool writes them: the inventory as JSON, the results as JUnit XML.
    """
    failing = [name for name in names if name in failing]

    def script(argv, step, plan):
        if build_fails and step["phase"] == "build" and step["name"].endswith("build"):
            return Outcome(exit_code=2, stderr=b"delta.cpp:6:5: error: stand-in build failure\n")
        if step["phase"] == "inventory":
            return Outcome(
                stdout=json.dumps({"kind": "ctestInfo", "tests": [{"name": name} for name in names]}).encode()
            )
        if "--output-junit" in argv:
            cases = "".join(
                '<testcase name="%s" classname="%s" status="run">%s</testcase>'
                % (name, name, '<failure message="Failed"/>' if name in failing else "")
                for name in names
            )
            passed = len(names) - len(failing)
            outcome = Outcome(
                exit_code=8 if failing else 0,
                stdout=(
                    "%d%% tests passed, %d tests failed out of %d\n"
                    % (round(100 * passed / len(names)), len(failing), len(names))
                ).encode(),
            )
            outcome.junit = (
                '<?xml version="1.0" encoding="UTF-8"?>\n<testsuite name="stand-in" tests="%d" failures="%d" errors="0" disabled="0" skipped="0">%s</testsuite>\n'
                % (
                    len(names),
                    len(failing),
                    cases,
                )
            )
            return outcome
        return Outcome()

    return script


class Outcome(SimpleNamespace):
    """Hold the simulated output and exit state of a stand-in job step."""

    def __init__(self, exit_code=0, stdout=b"", stderr=b"", reason=None):
        super().__init__(exit_code=exit_code, stdout=stdout, stderr=stderr, reason=reason)


class _Found:
    """The helper's `shutil`, with `which` answered by the script."""

    def __init__(self, real, which):
        self._real, self.which = real, which

    def __getattr__(self, name):
        return getattr(self._real, name)


@contextlib.contextmanager
def _worker(repository):
    """The worker exactly as it would be checked out on a runner, imported from a scratch folder."""
    with tempfile.TemporaryDirectory(prefix="standin-runner-") as folder:
        checkout = Path(folder) / "checkout"
        for name, raw in worker.bundle(repository).items():
            target = checkout / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(raw)
        before = set(sys.modules)
        sys.path.insert(0, str(checkout))
        try:
            yield importlib.import_module("tools.ci.project_execution"), Path(folder)
        finally:
            sys.path.remove(str(checkout))
            for name in set(sys.modules) - before:
                del sys.modules[name]


def produce(request, run_id, script, artifacts):
    """Have the real worker write a results package for `request`. Returns (zip bytes, log text)."""
    plan = request["capture_plan"]
    target = plan["platform"]
    root = plan["runner"]["workspace"]
    with _worker(request["repository"]) as (module, folder):
        real_path = module.Path

        def mapped(*parts):
            """The runner's fixed work folder and its results folder live inside the scratch folder."""
            text = real_path(*parts).as_posix() if parts else "."  # the worker's own names, on Windows too
            if text == root or text.startswith(root + "/"):
                return folder / "work" / text[len(root) :].lstrip("/")
            if text == "project-evidence" or text.startswith("project-evidence/"):
                return folder / text
            return real_path(text)

        asked = {}

        def invoke(argv, env, stdin="", seconds=180, keep_going=False):
            # Since helper v24 a program's check is run twice with the same command: the second time it is
            # asked for, it is the second step that has it.
            same = [s for s in module.ci.approved_steps(request) if s["argv"] == argv]
            times = asked[tuple(argv)] = asked.get(tuple(argv), 0) + 1
            step = same[min(times, len(same)) - 1] if same else None
            if step is not None:
                # So a script can see how the helper asked for it, and the path it gave the step (helper v26).
                step = dict(step, keep_going=keep_going, path=env.get("PATH", ""))
            outcome = _tool_answer(argv, plan) if step is None else _play(argv, step, plan, mapped, script)
            return dict(
                exit_code=outcome.exit_code,
                reason=outcome.reason,
                stdout=outcome.stdout,
                stderr=outcome.stderr,
                child_reaped=True,
                elapsed_seconds=0.01,
            )

        def directory_of(run):
            """An earlier run's results, unpacked, as the workflow would download them."""
            if not run:
                return None
            target_folder = folder / ("earlier-" + str(run))
            with zipfile.ZipFile(io.BytesIO(artifacts[int(run)])) as archive:
                archive.extractall(target_folder)
            return target_folder

        module.Path = mapped
        module.invoke = invoke
        found = getattr(script, "found", None)
        if found:
            # Where this runner's own tools are. The helper asks `shutil.which`; a script that has `found`
            # answers for the runner it plays (helper v28 knows the CMake it installed by where it is).
            module.shutil = _Found(module.shutil, lambda name: found(name, plan))
        module.platform = SimpleNamespace(
            system=lambda: SYSTEMS[target["os"]],
            machine=lambda: MACHINES[target["cpu"]],
            platform=lambda: "stand-in runner",
        )
        (folder / "work").parent.mkdir(exist_ok=True)
        baseline = plan.get("baseline_reference") if request["phase"] in ("target-verify", "target-check") else None
        environment = dict(
            GITHUB_ACTIONS="true",
            GITHUB_REPOSITORY=request["repository"],
            GITHUB_RUN_ID=str(run_id),
            GITHUB_RUN_ATTEMPT="1",
            GITHUB_SHA=request["source_revision"],
            RUNNER_NAME="stand-in",
        )
        printed = io.StringIO()
        start = subprocess.Popen

        def refuse(argv, *rest, **options):
            # While the run goes on, the app may ask Windows whether its own connections file is
            # private, which starts one of these three tools of Windows itself. Nothing else is started.
            if os.name == "nt":
                system = Path(os.environ["SystemRoot"]) / "System32"
                tools = ("whoami.exe", "icacls.exe", "WindowsPowerShell/v1.0/powershell.exe")
                if not isinstance(argv, str) and Path(argv[0]) in [system / tool for tool in tools]:
                    return start(argv, *rest, **options)
            raise AssertionError("the stand-in must never start a program")

        no_programs = patch("subprocess.Popen", side_effect=refuse)
        with patch.dict(os.environ, environment), contextlib.redirect_stdout(printed), no_programs:
            module.run(
                request,
                directory_of(request["build"]["run_id"] if request.get("build") else None) or folder / "none",
                directory_of(baseline["run_id"] if baseline else None),
            )
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
            for path in sorted((folder / "project-evidence").rglob("*")):
                if path.is_file():
                    archive.write(path, path.relative_to(folder / "project-evidence").as_posix())
        return buffer.getvalue(), printed.getvalue()


CL_BANNER = (
    b"Microsoft (R) C/C++ Optimizing Compiler Version 19.44.35207 for x64\r\n"
    b"Copyright (C) Microsoft Corporation.  All rights reserved.\r\n\r\n"
)


def _tool_answer(argv, plan):
    """What the runner's own tools print when asked for their version (or, for Clang, its folder).

    The build helper installs the CMake its requests name; an earlier request named none.
    """
    toolchain = plan["runner"]["toolchain"]
    major = toolchain["clang_major"]
    cmake = toolchain.get("cmake", "3.31.0")
    if argv[1:] == ["-print-resource-dir"]:
        return Outcome(stdout=b"C:/Program Files/LLVM/lib/clang/%d\n" % major)
    if argv == ["cl"]:
        # Microsoft's compiler, asked with no argument: its name and version go to the error stream.
        return Outcome(stdout=b"usage: cl [ option... ] filename... [ /link linkoption... ]\n", stderr=CL_BANNER)
    names = {
        "clang": "clang version %d.1.0" % major,
        "clang++": "clang version %d.1.0" % major,
        "clang-cl": "clang version %d.1.0" % major,
        "cmake": "cmake version " + cmake,
        "ctest": "ctest version " + cmake,
    }
    return Outcome(stdout=(names.get(argv[0], argv[0] + " 1.0") + "\n").encode())


def _play(argv, step, plan, mapped, script):
    """Carry out one approved step the way the script says, leaving behind the files a real one would."""
    outcome = script(argv, step, plan) or Outcome()
    config = plan["runner"]["config"]
    if step["phase"] == "build" and step["name"].endswith("build") and outcome.exit_code == 0:
        names = getattr(outcome, "executables", None)
        if names is None:
            names = [config["build"]["executable"], *["harness-" + h["name"] for h in config.get("test_harnesses", [])]]
        for name in names:
            binary = mapped(plan["runner"]["workspace"]) / "build" / wire.executable_name(name, plan["platform"])
            binary.parent.mkdir(parents=True, exist_ok=True)
            binary.write_bytes(b"stand-in executable: never run\n")
    if "--output-junit" in argv and getattr(outcome, "junit", None) is not None:
        receipt = mapped(argv[-1])
        receipt.parent.mkdir(parents=True, exist_ok=True)
        receipt.write_text(outcome.junit)
    # Files this step leaves in the runner's work folder, such as a header a build generates
    # beside its source ("source/test/tests.h"), or a submitted file it overwrites.
    for name, raw in getattr(outcome, "writes", {}).items():
        written = mapped(plan["runner"]["workspace"]) / name
        written.parent.mkdir(parents=True, exist_ok=True)
        written.write_bytes(raw)
    # Links this step leaves behind, as a build does for a shared library: libname.so -> libname.so.1
    for name, target in getattr(outcome, "links", {}).items():
        link = mapped(plan["runner"]["workspace"]) / name
        link.parent.mkdir(parents=True, exist_ok=True)
        link.symlink_to(target)
    return outcome


class StandInGitHub(GitHub):
    """Portsmith's own GitHub class with only the network call replaced."""

    def __init__(self, workspace, binding, script):
        self.workspace, self.binding = workspace, binding
        self.repository = binding["repository"]["full_name"]
        self.commit = binding["worker"]["commit"]
        self.script = script
        self.runs, self.artifacts, self.logs_by_run, self.requests = {}, {}, {}, {}
        self.dispatches = 0
        # What a build repository holds for requests too large for the dispatch message: the
        # uploaded files by GitHub's own identity for them, and the names that keep them.
        self.blobs, self.refs, self.fetches, self.messages = {}, {}, 0, []
        # For checks of what Portsmith refuses: a function that alters the finished results
        # package (return None for "the run left no package at all"), and whether GitHub's own
        # checksum is recomputed afterwards (a careful forger would do that; a corrupted
        # download would not).
        self.spoil, self.spoiled_checksum_matches = None, True
        self.checksums = {}

    def published(self):
        """Describe the pretend published helper bound to the simulated repository."""
        return dict(
            repository=self.repository,
            workflow=wire.WORKFLOW,
            commit=self.commit,
            tag=wire.tag(self.commit),
            files=self.binding["worker"]["files"],
        )

    # For checks of what Portsmith does when GitHub does not answer: a function given this stand-in and
    # what is asked (route, data, method), which returns the failure to raise, or None to answer as usual.
    trouble = None

    def api(self, route, *, data=None, raw=False, limit=8 * 1048576, method=None):
        """Serve the recorded GitHub behavior expected by the build operation under test."""
        failure = self.trouble(route, data, method) if self.trouble else None
        if failure:
            raise failure
        workflow = Path(wire.WORKFLOW).name
        if route == "git/blobs":
            raw_file = base64.b64decode(data["content"])
            name = hashlib.sha1(b"blob %d\0" % len(raw_file) + raw_file).hexdigest()
            self.blobs[name] = raw_file
            return {"sha": name}
        if route in ("git/trees", "git/commits"):
            return {"sha": hashlib.sha1(json.dumps(data, sort_keys=True).encode()).hexdigest()}
        if route.startswith("git/matching-refs/"):
            name = "refs/" + route[len("git/matching-refs/") :]
            return [{"ref": name, "object": {"sha": self.refs[name]}}] if name in self.refs else []
        if route == "git/refs":
            self.refs[data["ref"]] = data["sha"]
            return {"ref": data["ref"]}
        if route.startswith("git/refs/") and method == "DELETE":
            del self.refs[route[len("git/") :]]
            return b""
        if route == "actions/workflows/" + workflow + "/dispatches":
            return self._dispatched(data)
        if route.startswith("actions/workflows/" + workflow + "/runs?"):
            return {"workflow_runs": list(self.runs.values())}
        found = re.fullmatch(r"actions/runs/(\d+)", route)
        if found:
            return self.runs[int(found[1])]
        found = re.fullmatch(r"actions/runs/(\d+)/artifacts\?per_page=100", route)
        if found:
            run = int(found[1])
            archive = self.artifacts.get(run)
            listed = (
                []
                if archive is None
                else [
                    {
                        "id": run + 500000,
                        "name": wire.artifact(self.requests[run], run),
                        "expired": False,
                        "size_in_bytes": len(archive),
                        "digest": "sha256:" + self.checksums[run],
                    }
                ]
            )
            return {"total_count": len(listed), "artifacts": listed}
        found = re.fullmatch(r"actions/artifacts/(\d+)/zip", route)
        if found:
            return self.artifacts[int(found[1]) - 500000]
        found = re.fullmatch(r"actions/runs/(\d+)/attempts/1/logs", route)
        if found:
            buffer = io.BytesIO()
            with zipfile.ZipFile(buffer, "w") as archive:
                archive.writestr("0_run.txt", self.logs_by_run[int(found[1])])
            return buffer.getvalue()
        found = re.fullmatch(r"actions/runs/(\d+)/attempts/1/jobs\?per_page=100", route)
        if found:
            return {"jobs": []}
        raise AssertionError("The stand-in GitHub was asked for something it does not play: " + route)

    def _reviewed(self, inputs):
        """The request a run would work from, read the way the real worker reads it."""
        self.messages.append(len(inputs["request_base64"]))
        carried = wire.decode(base64.b64decode(inputs["request_base64"]))
        if set(carried) != {"reference"}:
            return carried
        self.fetches += 1

        def github_answers(asked, timeout=None):
            file = self.blobs[asked.full_url.rsplit("/", 1)[1]]
            answer = {"encoding": "base64", "size": len(file), "content": base64.b64encode(file).decode()}
            return io.BytesIO(json.dumps(answer).encode())

        with _worker(self.repository) as (module, folder):
            module.FETCHED = folder / "reviewed-request.bin"
            environment = {"REQUEST_BASE64": inputs["request_base64"], "GH_TOKEN": "stand-in"}
            with patch.dict(os.environ, environment), patch("urllib.request.urlopen", github_answers):
                return module.reviewed_request()

    def _dispatched(self, data):
        self.dispatches += 1
        request = self._reviewed(data["inputs"])
        assert request["review_sha256"] == data["inputs"]["review_sha256"], "the worker refuses a mismatched review"
        run = 46000000000 + self.dispatches
        archive, printed = produce(request, run, self.script, self.artifacts)
        self.checksums[run] = sha256(archive)
        if self.spoil:
            archive = self.spoil(archive)
            if archive is not None and self.spoiled_checksum_matches:
                self.checksums[run] = sha256(archive)
        self.requests[run], self.artifacts[run], self.logs_by_run[run] = request, archive, printed
        self.runs[run] = dict(
            id=run,
            head_sha=request["source_revision"],
            path=wire.WORKFLOW,
            event="workflow_dispatch",
            run_attempt=1,
            display_title=wire.PREFIX + request["review_sha256"],
            html_url="https://github.com/" + request["repository"] + "/actions/runs/" + str(run),
            status="completed",
            conclusion="success",
            created_at="2026-01-01T00:00:00Z",
        )
        return b""


def rewrite(archive, change):
    """A results package with its files altered by `change(files)`: a dict of name -> bytes."""
    with zipfile.ZipFile(io.BytesIO(archive)) as source:
        files = {name: source.read(name) for name in source.namelist()}
    change(files)
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as target:
        for name, raw in files.items():
            target.writestr(name, raw)
    return buffer.getvalue()
