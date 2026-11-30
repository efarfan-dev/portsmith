"""Check an installed, running Portsmith against this source folder. Standard library only.

    python3 install/verify_install.py --port 8799 --python <the environment's python>

It checks that:
  1. every file in src/mission_control_next is in the installed package, byte for byte;
  2. GET /api/state answers with the app's state;
  3. every page loads, with every stylesheet, script, image and font it names (fonts.css too);
  4. every file the app serves from frontend/, the two examples included, comes back byte for byte;
  5. the desktop entry points at this installation and declares its graphical launch settings.
With --uninstalled it checks that the entry and its installed companions are gone.
It only talks to 127.0.0.1 on the port given, and changes nothing. Exit status 0 means all passed.
"""

import argparse
import configparser
import json
from pathlib import Path
import plistlib
import shlex
import re
import subprocess
import sys
from urllib import error, request

import portsmith_setup as setup

SOURCE = Path(__file__).resolve().parents[1] / "src" / "mission_control_next"
FRONTEND = SOURCE / "frontend"
PUBLIC = {".html", ".js", ".css", ".json", ".txt", ".woff2", ".webp", ".png", ".zip"}
PAGES = ["/", "/projects.html", "/settings.html", "/journey.html", "/workspace.html"]
NAMED = re.compile(r'(?:href|src)="(/[^"#?]*)|url\(\s*["\']?(/?[^"\')]+)')


def files_under(root):
    """List deployed files so the installation can be compared with its manifest."""
    return sorted(
        p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file() and "__pycache__" not in p.parts
    )


def fetch(port, path):
    """Read a response from the local installed application under test."""
    opener = request.build_opener(request.ProxyHandler({}))
    try:
        with opener.open("http://127.0.0.1:%d%s" % (port, path), timeout=20) as response:
            return response.status, response.read(), response.headers.get("Content-Type", "")
    except error.HTTPError as failure:
        return failure.code, b"", ""


def desktop_command(lay):
    """The click target, with extra arguments available for the local no-browser trial."""
    if lay.app.suffix == ".app":
        return [lay.app / "Contents" / "MacOS" / "Portsmith"]
    if lay.app.suffix == ".lnk":
        script, _ = setup.windows_companions(lay.command)
        return [setup.windows_powershell(), *setup.windows_launch_options(script)]
    return [lay.command, "start", "--desktop"]


def desktop_problems(lay, python):
    """Read the target the operating system will use, and verify it stays in the installation."""
    app = lay.app
    record = setup.read_record(lay.home)
    if not record or record.get("app") != str(app) or not setup.is_our_app(app, record):
        return ["the desktop entry is missing or does not match the install record: %s" % app]
    if Path(python).absolute() != setup.environment_python(lay.environment).absolute():
        return ["the interpreter under test is outside this installation"]
    command = desktop_command(lay)
    try:
        if app.suffix == ".app":
            with (app / "Contents" / "Info.plist").open("rb") as stream:
                details = plistlib.load(stream)
            if details.get("CFBundleExecutable") != command[0].name or not command[0].stat().st_mode & 0o111:
                return ["the Mac bundle does not point to an executable launcher"]
            if setup.unix_desktop_start(Path(python), mac=True) not in command[0].read_text():
                return ["the Mac bundle does not start the installed environment"]
        elif app.suffix == ".lnk":
            script, icon = setup.windows_companions(lay.command)
            fields = json.loads(
                setup.powershell(
                    "$shell = New-Object -ComObject WScript.Shell; "
                    f"$link = $shell.CreateShortcut({setup.ps_string(str(app))}); "
                    "$link | Select-Object TargetPath, Arguments, WorkingDirectory, IconLocation, Description | ConvertTo-Json"
                )
            )
            icon_path, separator, index = fields["IconLocation"].rpartition(",")
            if (
                Path(fields["TargetPath"]) != command[0]
                or fields["Arguments"] != subprocess.list2cmdline(command[1:])
                or Path(fields["WorkingDirectory"]) != script.parent
                or fields["Description"] != setup.APP_MARKER
                or not separator
                or Path(icon_path) != icon
                or index.strip() != "0"
            ):
                return ["the Start menu shortcut does not point to the hidden installed launcher and icon"]
            if not all(setup.recorded_file(path, record) for path in (script, icon)):
                return ["the installed Windows launcher or icon differs from the install record"]
            if script.read_text(encoding="utf-8-sig") != setup.windows_launcher_text(Path(python)):
                return ["the Windows launcher does not start the installed environment"]
        else:
            entry = configparser.ConfigParser(interpolation=None)
            entry.read_string(app.read_text(encoding="utf-8"))
            section = entry["Desktop Entry"]
            if (
                section.get("Exec") != setup.desktop_exec(command[0]) + " start --desktop"
                or section.get("Name") != "Portsmith"
                or section.get("Terminal") != "false"
            ):
                return ["the Linux menu entry does not point to the installed graphical command"]
            icon = setup.linux_icon(lay)
            if (
                section.get("Icon") != setup.desktop_value(str(icon))
                or icon.read_bytes() != (setup.SOURCE / setup.ICON).read_bytes()
            ):
                return ["the Linux menu entry does not point to the installed Portsmith mark"]
            wired = "exec %s -I -m mission_control_next.launcher" % shlex.quote(str(python))
            if not setup.is_our_command(command[0]) or wired not in command[0].read_text():
                return ["the Linux command does not start the installed environment"]
    except (OSError, ValueError, KeyError, subprocess.SubprocessError, configparser.Error) as failure:
        return ["could not read the installed desktop entry: %s" % failure]
    return []


def desktop_leftovers(lay):
    """Find launch files that were left behind when this clean trial uninstalled."""
    paths = [lay.app]
    if lay.app.suffix == ".lnk":
        paths.extend(setup.windows_companions(lay.command))
    return [path for path in paths if path.exists() or path.is_symlink()]


def main():
    """Verify the installed package and supported routes against the expected files."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--port", type=int)
    parser.add_argument("--python", help="the installed environment's python")
    parser.add_argument("--uninstalled", action="store_true", help="check that the desktop entry was removed")
    args = parser.parse_args()
    lay = setup.layout(app=setup.default_app())
    if args.uninstalled:
        left = desktop_leftovers(lay)
        for path in left:
            print("PROBLEM: uninstall left %s" % path)
        if not left:
            print("The desktop entry and its companions are gone.")
        return int(bool(left))
    if args.port is None or args.python is None:
        parser.error("--port and --python are required for a running installation")
    problems = []

    found = subprocess.run(
        [args.python, "-I", "-c", "import mission_control_next as m, os; print(os.path.dirname(m.__file__))"],
        capture_output=True,
        text=True,
        check=True,
    )
    installed = Path(found.stdout.strip())
    if lay.environment.resolve() not in installed.resolve().parents:
        problems.append("Portsmith was not imported from the installed environment: %s" % installed)
    source_files = files_under(SOURCE)
    for name in source_files:
        copy = installed / name
        if not copy.is_file():
            problems.append("not installed: %s" % name)
        elif copy.read_bytes() != (SOURCE / name).read_bytes():
            problems.append("installed copy differs: %s" % name)
    print(
        "1. Installed package at %s: %d of %d source files present and identical"
        % (
            installed,
            len(source_files) - sum(p.startswith(("not installed", "installed copy")) for p in problems),
            len(source_files),
        )
    )

    status, body, kind = fetch(args.port, "/api/state")
    try:
        state = json.loads(body)
        answered = status == 200 and "session_token" in state and "status" in state
    except ValueError:
        answered = False
    if not answered:
        problems.append("GET /api/state did not answer with the app's state (HTTP %s)" % status)
    print("2. GET /api/state: HTTP %s, %s" % (status, "the app's state" if answered else "NOT the app's state"))

    named = set()
    for page in PAGES:
        status, body, kind = fetch(args.port, page)
        if status != 200 or "html" not in kind:
            problems.append("page %s: HTTP %s %s" % (page, status, kind))
            continue
        for first, _ in NAMED.findall(body.decode("utf-8", "replace")):
            if first.startswith("/") and not first.startswith("/api/") and first != "/":
                named.add(first)
    fonts_css = (FRONTEND / "fonts" / "fonts.css").read_text()
    for _, second in NAMED.findall(fonts_css):
        named.add("/fonts/" + second.split("/")[-1])
    loaded = 0
    for path in sorted(named):
        status, body, kind = fetch(args.port, path)
        if status != 200 or not body:
            problems.append("named by a page but did not load: %s (HTTP %s)" % (path, status))
        else:
            loaded += 1
    fonts = sorted(p for p in named if p.endswith(".woff2"))
    print("3. %d pages; %d files they name loaded of %d (%d fonts)" % (len(PAGES), loaded, len(named), len(fonts)))

    served = [n for n in files_under(FRONTEND) if Path(n).suffix in PUBLIC]
    same = 0
    for name in served:
        status, body, kind = fetch(args.port, "/" + name)
        if status != 200:
            problems.append("served file missing: /%s (HTTP %s)" % (name, status))
        elif body != (FRONTEND / name).read_bytes():
            problems.append("served file differs: /%s" % name)
        else:
            same += 1
    print("4. Files the app serves from frontend/: %d of %d came back byte for byte" % (same, len(served)))

    desktop = desktop_problems(lay, args.python)
    print("5. Desktop entry %s: %s" % (lay.app, "points to the installed copy" if not desktop else "check failed"))
    problems.extend(desktop)

    for line in problems:
        print("PROBLEM: " + line)
    print("All checks passed." if not problems else "%d problem(s)." % len(problems))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
