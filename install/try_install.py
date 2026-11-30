"""Install Portsmith from its release ZIP, use it, upgrade it and uninstall it.

    python3 install/try_install.py --scratch [--quick] [--port 8799]

--quick does only install, start, check, stop and uninstall (what a push to the branch runs).

This is the proof the install works on a machine. .github/workflows/install.yml runs it on Linux,
macOS and Windows; on a personal computer, run it only with HOME (or, on Windows, LOCALAPPDATA)
pointing at an empty temporary folder. It refuses to start if Portsmith's data folder already
exists, so it can never touch anyone's saved checks, and it needs --scratch to say you meant it.

It uses the real install and uninstall commands, downloads the pinned packages from PyPI, starts
the app on 127.0.0.1 only, and contacts nothing else: no GitHub build, no AI request.
"""

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from urllib import request
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import portsmith_setup as setup  # noqa: E402
import verify_install as verify  # noqa: E402
from make_download import platform_name  # noqa: E402

STEPS = []
PORT = []  # the port in use, so a failure can stop what it started
RUN_ENV = None
BOOTSTRAP_NAME = "bootstrap-python"
PYTHON_COMMANDS = (
    "py",
    "python",
    "python3",
    "python3.14",
    "python3.13",
    "python3.12",
    "python3.11",
    "python3.10",
    "python3.9",
)


def without_python_on_path(folder):
    """Give the child installer only system tools, while this trial's Python remains available."""
    env = dict(os.environ, PORTSMITH_WEATHER="off")
    env.pop("PORTSMITH_PYTHON", None)
    env.pop("PORTSMITH_NO_BOOTSTRAP", None)
    if os.name == "nt":
        # A plain dict loses the case-insensitive lookup in Windows' os.environ.
        system_root = {name.upper(): value for name, value in env.items()}["SYSTEMROOT"]
        system = Path(system_root) / "System32"
        paths = [system, system / "WindowsPowerShell" / "v1.0"]
    else:
        paths = [folder]
        for name in (
            "sh",
            "dirname",
            "uname",
            "ldd",
            "curl",
            "wget",
            "sha256sum",
            "shasum",
            "tar",
            "gzip",
            "mktemp",
            "mkdir",
            "rm",
            "cat",
            "env",
        ):
            binary = shutil.which(name, path="/usr/bin:/bin")
            if binary:
                (folder / name).symlink_to(binary)
    env["PATH"] = os.pathsep.join(map(str, paths))
    if any(shutil.which(name, path=env["PATH"]) for name in PYTHON_COMMANDS):
        fail("the bootstrap trial still has Python on PATH")
    return env


def step(title):
    """Mark the start of a numbered installer verification step."""
    STEPS.append(title)
    print("\n== %d. %s" % (len(STEPS), title), flush=True)


def run(command, expect_success=True, timeout=None):
    """Run a local verification command and collect its output for diagnosis."""
    print("$ " + " ".join(map(str, command)), flush=True)
    try:
        done = subprocess.run(
            [str(part) for part in command],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=timeout,
            env=RUN_ENV,
        )
    except subprocess.TimeoutExpired:
        fail("the command timed out")
    output = done.stdout + done.stderr
    print(output.rstrip(), flush=True)
    if expect_success and done.returncode != 0:
        fail("the command above exited with %d" % done.returncode)
    if not expect_success and done.returncode == 0:
        fail("the command above should have been refused")
    return output


def fail(reason):
    """Stop the installer trial and identify the failed step."""
    lay = setup.layout(app=setup.default_app())
    log = lay.home / "launcher.log"
    if log.is_file():
        print("\n-- last lines of %s:\n%s" % (log, "\n".join(log.read_text(errors="replace").splitlines()[-40:])))
    if PORT and setup.is_our_command(lay.command):
        for port in setup.running_ports(lay.home):
            subprocess.run([str(p) for p in start_command(lay, "stop", "--port", str(port))], capture_output=True)
    raise SystemExit("FAILED at step %d (%s): %s" % (len(STEPS), STEPS[-1] if STEPS else "-", reason))


def run_packaged(download, action, expect_success=True):
    """Run the installer from a folder with spaces, then remove that entire extraction."""
    with tempfile.TemporaryDirectory(dir=download.parent, prefix="Unzipped Portsmith ") as folder:
        with ZipFile(download) as bundle:
            bundle.extractall(folder)
        install = Path(folder) / "install"
        if os.name == "nt":
            command = [setup.windows_powershell(), "-NoProfile", "-ExecutionPolicy", "Bypass", "-File"]
            command.append(install / f"{action}.ps1")
        else:
            command = ["/bin/sh", install / f"{action}.sh"]
        return run(command, expect_success=expect_success)


def start_command(lay, *args):
    """Build the installed launch command for the host under test."""
    return (["cmd", "/c", lay.command] if os.name == "nt" else [lay.command]) + list(args)


def data_fingerprint(lay):
    """Every file in the data folder except the environment and the install record."""
    result = {}
    for path in sorted(lay.home.rglob("*")):
        relative = path.relative_to(lay.home)
        if relative.parts[0] in ("environment", setup.RECORD, BOOTSTRAP_NAME) or not path.is_file():
            continue
        if relative.name in ("launcher.log", "server.lock") or relative.name.startswith("server-"):
            continue  # written by every start and stop
        result[relative.as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
    return result


def get_json(port, path):
    """Read a loopback endpoint while verifying a clean installation."""
    opener = request.build_opener(request.ProxyHandler({}))
    with opener.open("http://127.0.0.1:%d%s" % (port, path), timeout=20) as response:
        return json.loads(response.read())


def main():
    """Exercise an install and launch on a disposable host or home."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--scratch", action="store_true", help="confirm this machine or home folder is throwaway")
    parser.add_argument("--port", type=int, default=8799)
    parser.add_argument("--quick", action="store_true", help="only install, start, check, stop and uninstall")
    parser.add_argument(
        "--no-python-on-path", action="store_true", help="test private Python when the installer cannot find one"
    )
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="portsmith-trial-path-") as folder:
        return exercise(args, Path(folder))


def exercise(args, folder):
    """Run the trial with either the regular or reduced search path."""
    global RUN_ENV
    lay = setup.layout(app=setup.default_app())
    if not args.scratch:
        raise SystemExit("Add --scratch to confirm this is a throwaway machine or a temporary home folder.")
    if lay.home.exists():
        raise SystemExit("%s already exists. This proof only runs where Portsmith has never been." % lay.home)
    RUN_ENV = dict(os.environ, PORTSMITH_WEATHER="off")
    python = setup.environment_python(lay.environment)
    port = str(args.port)
    PORT.append(port)

    step("Package the committed release for this system")
    run([sys.executable, HERE / "make_download.py", "--output-dir", folder])
    (download,) = folder.glob(f"Portsmith-*-{platform_name()}.zip")
    if args.no_python_on_path:
        RUN_ENV = without_python_on_path(folder)

    step("Install from the ZIP and remove the extracted folder")
    run_packaged(download, "install")
    if not setup.is_our_command(lay.command) or not python.is_file():
        fail("the start command or the environment is missing after install")
    if (lay.home / "projects").exists():
        fail("install made the saved-checks folder; only the app should")
    if args.no_python_on_path and not (lay.home / BOOTSTRAP_NAME / "interpreter").is_file():
        fail("the installer did not use its private Python")

    step("Start the installed copy after deleting the extraction")
    problems = verify.desktop_problems(lay, python)
    if problems:
        fail("; ".join(problems))
    run([*verify.desktop_command(lay), "--port", port, "--no-browser"], timeout=60)
    original = get_json(int(port), "/_launcher/identity")
    run([*verify.desktop_command(lay), "--no-browser"], timeout=60)
    if get_json(int(port), "/_launcher/identity") != original or setup.running_ports(lay.home) != [int(port)]:
        fail("the second desktop launch changed the running server")

    step("Check it answers, and serves every page, font and example from the installed package")
    run([sys.executable, HERE / "verify_install.py", "--port", port, "--python", python])

    if args.quick:
        step("Stop it")
        run(start_command(lay, "stop", "--port", port))
        before = data_fingerprint(lay)
        return finish(lay, before, download)

    step("An install while it runs is refused")
    output = run_packaged(download, "install", expect_success=False)
    if "Portsmith is running" not in output:
        fail("the refusal did not say why")

    step("Stop it, and save a check the way Try an example does")
    run(start_command(lay, "stop", "--port", port))
    example = setup.SOURCE / "src/mission_control_next/frontend/examples/thermal-drift-cpp.zip"
    run(
        [
            python,
            "-I",
            "-c",
            "import sys; from pathlib import Path; from mission_control_next import application as app;"
            "from mission_control_next.launcher import default_home, workspace_for;"
            "r = app.import_submission('thermal-drift-cpp.zip', Path(sys.argv[1]).read_bytes(),"
            " 'Saved before the upgrade', workspace_for(default_home()), draft=True);"
            "print('saved', r['project']['id'])",
            example,
        ]
    )
    before = data_fingerprint(lay)
    print("data folder: %d files" % len(before))

    step("Upgrade: run the install again over it")
    output = run_packaged(download, "install")
    if "upgraded" not in output:
        fail("the second install did not say it upgraded")
    if data_fingerprint(lay) != before:
        fail("the upgrade changed the saved checks")
    problems = verify.desktop_problems(lay, python)
    if problems:
        fail("; ".join(problems))

    step("Start again: the saved check is still listed")
    run(start_command(lay, "start", "--port", port, "--no-browser"))
    library = json.dumps(get_json(int(port), "/api/library"))
    if "Saved before the upgrade" not in library:
        fail("the saved check is not listed after the upgrade")
    print("listed: Saved before the upgrade")
    run(start_command(lay, "stop", "--port", port))
    before = data_fingerprint(lay)  # running the app may update its own records; compare from here

    return finish(lay, before, download)


def finish(lay, before, download):
    """Verify uninstall and record which installation evidence remains."""
    step("Uninstall")
    run_packaged(download, "uninstall")
    left = [p for p in (lay.command, lay.environment, lay.home / setup.RECORD, lay.home / BOOTSTRAP_NAME) if p.exists()]
    if left:
        fail("uninstall left %s" % ", ".join(map(str, left)))
    run([sys.executable, HERE / "verify_install.py", "--uninstalled"])
    if data_fingerprint(lay) != before:
        fail("uninstall changed the saved checks")
    print("start command, environment and record are gone; the saved checks are untouched in %s" % lay.home)

    print("\nAll %d steps passed on %s with Python %s." % (len(STEPS), sys.platform, sys.version.split()[0]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
