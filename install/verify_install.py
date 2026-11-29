"""Check an installed, running Portsmith against this source folder. Standard library only.

    python3 install/verify_install.py --port 8799 --python <the environment's python>

It checks that:
  1. every file in src/mission_control_next is in the installed package, byte for byte;
  2. GET /api/state answers with the app's state;
  3. every page loads, with every stylesheet, script, image and font it names (fonts.css too);
  4. every file the app serves from frontend/, the two examples included, comes back byte for byte.
It only talks to 127.0.0.1 on the port given, and changes nothing. Exit status 0 means all passed.
"""

import argparse
import json
from pathlib import Path
import re
import subprocess
import sys
from urllib import error, request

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


def main():
    """Verify the installed package and supported routes against the expected files."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--python", required=True, help="the installed environment's python")
    args = parser.parse_args()
    problems = []

    found = subprocess.run(
        [args.python, "-I", "-c", "import mission_control_next as m, os; print(os.path.dirname(m.__file__))"],
        capture_output=True,
        text=True,
        check=True,
    )
    installed = Path(found.stdout.strip())
    if SOURCE.resolve() in [installed.resolve(), *installed.resolve().parents]:
        problems.append("the installed package is this source folder, not a copy: %s" % installed)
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

    for line in problems:
        print("PROBLEM: " + line)
    print("All checks passed." if not problems else "%d problem(s)." % len(problems))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
