"""Per-user launcher for the installed loopback application."""

import argparse
import hmac
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import time
from urllib import error, request
import webbrowser

from mission_control_next import __version__
from mission_control_next.startup.processes import desktop_path, module_command

# The folder this copy of Portsmith runs from. A server started from another folder, or from an
# earlier version, may answer on the port while the files it serves are gone or out of date.
PROGRAM = str(Path(__file__).resolve().parent.parent)


def default_home():
    """Choose the desktop app's data directory for the current operating system."""
    if sys.platform == "darwin":
        return Path.home() / "Library/Application Support/Mission Control Next"
    if os.name == "nt":
        return Path(os.environ["LOCALAPPDATA"]) / "Mission Control Next"
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "mission-control-next"


def workspace_for(home):
    """Find the selected workspace or the existing default used by this installation."""
    selected = home / "launcher-workspace.json"
    if selected.is_file() and not selected.is_symlink():
        value = json.loads(selected.read_text(encoding="utf-8"))
        if isinstance(value, str) and Path(value).is_absolute():
            return Path(value)
    legacy = Path.home() / ".mission-control-next"
    return legacy if home == default_home() and legacy.is_dir() else home / "projects"


def remote(port, path, secret=None):
    """Send a local launcher request to the running Portsmith service."""
    opener = request.build_opener(request.ProxyHandler({}))
    headers = {}
    if secret:
        with opener.open(f"http://127.0.0.1:{port}/api/state", timeout=3) as response:
            token = json.loads(response.read(262144))["session_token"]
        headers = {"X-Mission-Control-Session": token, "X-Mission-Control-Launcher": secret}
    req = request.Request(
        f"http://127.0.0.1:{port}/_launcher/{path}", headers=headers, method="POST" if secret else "GET"
    )
    with opener.open(req, timeout=2) as r:
        return json.loads(r.read(2048))


def running(file, port):
    """Find the loopback Portsmith service when its launcher record is still valid."""
    try:
        local = json.loads(file.read_text(encoding="utf-8"))
        actual = remote(port, "identity")
        if local["instance"] == actual.get("instance") and local["pid"] == actual.get("pid"):
            return dict(local, version=actual.get("version"), program=actual.get("program"))
    except (OSError, ValueError, KeyError, error.URLError):
        pass
    return None


def same_program(entry):
    """Tell whether a running server is this version, started from this copy's own folder."""
    return entry.get("version") == __version__ and entry.get("program") == PROGRAM


def replace_old(control, port, entry):
    """Stop a server left by another copy or version so this one can serve the port."""
    remote(port, "stop", entry["secret"])
    for _ in range(100):
        if not running(control, port):
            return True
        time.sleep(0.1)
    return False


def desktop_server(home, workspace, port, entry):
    """Find an already-running server for the selected workspace's desktop entry."""
    if entry and entry["workspace"] == str(workspace):
        return port, entry
    for file in sorted(home.glob("server-*.json")):
        number = file.stem.removeprefix("server-")
        if not number.isascii() or not number.isdecimal() or file.is_symlink():
            continue
        candidate = int(number)
        if candidate == port or not 1 <= candidate <= 65535:
            continue
        managed = running(file, candidate)
        if managed and managed.get("workspace") == str(workspace):
            return candidate, managed
    return port, entry


def serve(home, workspace, port, control):
    """Host a local workspace for the launcher and report its connection details."""
    from fastapi import Request
    from starlette.background import BackgroundTask
    from starlette.responses import JSONResponse
    from starlette.routing import Route
    from mission_control_next.web_api.server import Server

    with Server(("127.0.0.1", port), workspace, initialize=True) as server:
        entry = dict(
            instance=secrets.token_hex(16), secret=secrets.token_urlsafe(32), pid=os.getpid(), workspace=str(workspace)
        )

        async def identity(req: Request):
            if req.headers.get("host") != f"127.0.0.1:{port}":
                return JSONResponse({}, status_code=403)
            return JSONResponse(
                dict(instance=entry["instance"], pid=os.getpid(), version=__version__, program=PROGRAM),
                headers={"Cache-Control": "no-store"},
            )

        async def stop(req: Request):
            if (
                req.headers.get("host") != f"127.0.0.1:{port}"
                or req.headers.get("origin")
                or not hmac.compare_digest(req.headers.get("X-Mission-Control-Launcher", ""), entry["secret"])
            ):
                return JSONResponse({}, status_code=403)
            return JSONResponse({"stopping": True}, background=BackgroundTask(server.shutdown))

        server.app.router.routes[0:0] = [
            Route("/_launcher/identity", identity, methods=["GET"]),
            Route("/_launcher/stop", stop, methods=["POST"]),
        ]
        tmp = control.with_suffix("." + entry["instance"])
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        from mission_control_next.storage.host_files import protect

        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            protect(tmp)
            json.dump(entry, stream)
        os.replace(tmp, control)
        try:
            server.serve_forever()
        finally:
            if (
                control.exists()
                and json.loads(control.read_text(encoding="utf-8")).get("instance") == entry["instance"]
            ):
                control.unlink()


def main():
    """Start, stop, or inspect the workspace service for the desktop launcher."""
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("action", nargs="?", choices=["start", "stop", "status", "_serve"], default="start")
    cli.add_argument("--home", type=Path, default=default_home())
    cli.add_argument("--workspace", type=Path)
    cli.add_argument("--port", type=int, default=8765)
    cli.add_argument("--no-browser", action="store_true")
    cli.add_argument("--desktop", action="store_true", help=argparse.SUPPRESS)
    args = cli.parse_args()
    if not 1 <= args.port <= 65535:
        cli.error("Port must be between 1 and 65535.")
    home = args.home.expanduser().resolve()
    workspace = (args.workspace or workspace_for(home)).expanduser().resolve()
    home.mkdir(mode=0o700, parents=True, exist_ok=True)
    control = home / ("server-" + str(args.port) + ".json")
    if control.is_symlink():
        cli.exit(1, "The launcher record must be a regular file.\n")
    if args.action == "_serve":
        serve(home, workspace, args.port, control)
        return
    entry = running(control, args.port)
    if args.action == "start" and args.desktop:
        args.port, entry = desktop_server(home, workspace, args.port, entry)
        control = home / ("server-" + str(args.port) + ".json")
    if entry and entry["workspace"] != str(workspace):
        cli.exit(1, "This port is serving a different workspace. Choose that workspace or a different port.\n")
    if args.action == "status":
        print("Running" if entry else "No managed server", flush=True)
        return
    if args.action == "stop":
        if entry:
            remote(args.port, "stop", entry["secret"])
            for _ in range(100):
                if not running(control, args.port):
                    break
                time.sleep(0.1)
            else:
                cli.exit(1, "Shutdown is still in progress.\n")
        print("Stopped" if entry else "No managed server")
        return
    if entry and not same_program(entry):
        # An earlier version or another copy of Portsmith still holds the port. Its pages may be
        # gone or out of date, so this copy takes over instead of opening the browser on it.
        try:
            stopped = replace_old(control, args.port, entry)
        except (OSError, ValueError, KeyError):
            stopped = False
        if not stopped:
            cli.exit(
                1,
                "An earlier copy of Portsmith is still running on this port and did not stop. "
                "Quit it or choose a different port.\n",
            )
        entry = None
    if not entry:
        flags = (
            {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.DETACHED_PROCESS}
            if os.name == "nt"
            else {"start_new_session": True}
        )
        child_env = dict(os.environ, PATH=desktop_path())
        cmd = module_command(
            "mission_control_next.launcher",
            "_serve",
            "--home",
            str(home),
            "--workspace",
            str(workspace),
            "--port",
            str(args.port),
        )
        with (home / "launcher.log").open("ab") as log:
            child = subprocess.Popen(
                cmd, stdin=subprocess.DEVNULL, stdout=log, stderr=log, cwd=home, env=child_env, **flags
            )
        for _ in range(150):
            entry = running(control, args.port)
            if entry:
                break
            if child.poll() is not None:
                break
            time.sleep(0.1)
        if not entry or entry["workspace"] != str(workspace):
            cli.exit(1, "Could not start on this port. Check launcher.log or choose a different port.\n")
    if args.workspace:
        selected = home / "launcher-workspace.json"
        tmp = home / (".selected-workspace-" + secrets.token_hex(12))
        from mission_control_next.storage.host_files import protect

        with tmp.open("x") as stream:
            protect(tmp)
            json.dump(str(workspace), stream)
        os.replace(tmp, selected)
    url = f"http://127.0.0.1:{args.port}/"
    print(url, flush=True)
    if not args.no_browser:
        # The desktop app asks for the short opening. The page plays it once (look/opening.js).
        webbrowser.open(url + "#opening" if args.desktop else url)


if __name__ == "__main__":
    main()
