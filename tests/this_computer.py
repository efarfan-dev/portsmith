"""Print what this computer answers when Portsmith asks it things. For finding faults on one system.

    PYTHONPATH=src python tests/this_computer.py

It reads only the built-in Thermal Drift example and a temporary file of its own. It builds and
runs nobody's code, makes no AI request, and contacts nothing.
"""

import io
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile

from mission_control_next.ai.shared.process_io import capture, provider_environment
from mission_control_next.llvm_clang import local_analysis, only_these_folders, translation_symbols
from mission_control_next.storage import host_files

EXAMPLE = Path(local_analysis.__file__).resolve().parents[1] / "frontend/examples/thermal-drift-cpp.zip"


def title(text):
    print("\n== " + text, flush=True)


def tail(raw, lines=8):
    for line in raw.decode("utf-8", "replace").splitlines()[-lines:]:
        print("     " + line[:300])


def private_files():
    title("Is a protected file private?")
    with tempfile.TemporaryDirectory() as folder:
        file = Path(folder) / "connections.json"
        file.write_text("{}")
        host_files.protect(file)
        for attempt in ("first", "second"):
            started = time.monotonic()
            answer = host_files.is_private(file)
            print("  %s answer: %s, in %.2f seconds" % (attempt, answer, time.monotonic() - started))
        if os.name != "nt":
            return
        system = Path(os.environ["SystemRoot"]) / "System32"
        print("  PSModulePath: " + os.environ.get("PSModulePath", "(not set)"))
        tail(subprocess.run([str(system / "icacls.exe"), str(file)], capture_output=True).stdout)
        shell = str(system / "WindowsPowerShell/v1.0/powershell.exe")
        for name, script in (
            ("Get-Acl, as before", "(Get-Acl -LiteralPath $env:MC_ACL_PATH).Owner"),
            (".NET, as now", "[System.IO.File]::GetAccessControl($env:MC_ACL_PATH).Sddl"),
        ):
            asked = subprocess.run(
                [shell, "-NoProfile", "-NonInteractive", "-Command", script],
                env=dict(os.environ, MC_ACL_PATH=str(file)),
                capture_output=True,
            )
            print("  %s: exit %d" % (name, asked.returncode))
            tail(asked.stdout + asked.stderr)


def headers(compiler):
    title("Where does Clang look for its own headers?")
    for name, env in (
        ("with the settings Portsmith passes on", provider_environment()),
        ("with all", dict(os.environ)),
    ):
        started = time.monotonic()
        try:
            code, _, raw = capture([compiler, "-E", "-x", "c++", "-", "-v"], seconds=60, limit=262144, env=env)
        except (OSError, ValueError) as error:
            print("  %s: %s" % (name, error))
            continue
        print("  %s: exit %d, in %.2f seconds" % (name, code, time.monotonic() - started))
        tail(raw.partition(b"search starts here")[2] or raw, 12)
    print("  Portsmith's own list: %s" % [str(path) for path in local_analysis._system_include_roots(compiler)])
    print("  By the names Clang uses: %s" % [str(path) for path in local_analysis._search_list(compiler)])
    told = only_these_folders.works(compiler)
    print("  Can this Clang be told that only the project's folders exist: %s" % ("yes" if told else "NO"))


def analysis():
    title("What does the analysis of Thermal Drift do?")
    with zipfile.ZipFile(io.BytesIO(EXAMPLE.read_bytes())) as archive:
        files = {name: archive.read(name) for name in archive.namelist() if not name.endswith("/")}
    asked, checked = local_analysis.capture, local_analysis._opened_only_project_files
    shown = []

    def note(kind, argv, raw):
        key = (kind, "--analyze" in argv, "-emit-llvm" in argv, "-fsyntax-only" in argv)
        if key not in shown:
            shown.append(key)
            print("  %s: %s" % (kind, " ".join(str(part) for part in argv[1:6])))
            tail(raw)

    asked_with = {}  # {what a compile printed: how it was started}

    def watched(argv, **options):
        try:
            answer = asked(argv, **options)
        except (OSError, ValueError) as error:
            note("did not finish (%s)" % error, argv, b"")
            raise
        asked_with[answer[2]] = argv
        if answer[0]:
            note("exit %d" % answer[0], argv, answer[2])
        return answer

    def watched_check(raw, *rest):
        try:
            return checked(raw, *rest)
        except ValueError as error:
            opened = b"\n".join(line for line in raw.splitlines() if line.startswith(b"."))
            note("thrown away (%s)" % error, asked_with.get(raw, ["", "?"]), opened)
            raise

    local_analysis.capture, local_analysis._opened_only_project_files = watched, watched_check
    try:
        found = local_analysis.analyze(files, {"os": "linux", "cpu": "arm64"})
    finally:
        local_analysis.capture, local_analysis._opened_only_project_files = asked, checked
    for name in ("char_signedness", "bug_check"):
        report = found.get(name) or {}
        print("  %s: read %s, skipped %s" % (name, report.get("checked_files"), report.get("skipped_files")))
    print("  found: %s" % [(f.get("path"), f.get("id", "").split("-")[0]) for f in found["findings"]])
    for line in found["limitations"][:3]:
        print("  said: " + line[:300])


def names(compiler):
    title("Where is Clang's library, which the name finder needs?")
    code, raw, _ = capture([compiler, "-print-resource-dir"], seconds=10, limit=4096)
    resource = Path(raw.decode("utf-8", "replace").strip())
    print("  resource folder: %s (exit %d)" % (resource, code))
    for folder in (Path(compiler).parent, Path(compiler).resolve().parent, resource.parent.parent.parent / "bin"):
        libraries = sorted(path.name for path in folder.glob("libclang*"))
        print("  in %s: %s" % (folder, libraries or "none"))
    answer = translation_symbols.analyze({"a.c": b"int total(int cantidad) { return cantidad; }\n"})
    print("  name finder: %s %s" % (answer["available"], answer.get("reason", "")))


def main():
    compiler = shutil.which("clang")
    print("%s, Python %s, Clang at %s" % (sys.platform, sys.version.split()[0], compiler))
    private_files()
    if compiler:
        tail(subprocess.run([compiler, "--version"], capture_output=True).stdout, 4)
        for question in (lambda: headers(compiler), analysis, lambda: names(compiler)):
            try:
                question()
            except Exception as error:  # every question is asked, whatever the one before answered
                print("  stopped: %s: %s" % (type(error).__name__, error))


if __name__ == "__main__":
    main()
