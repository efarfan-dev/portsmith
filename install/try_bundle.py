"""Exercise the real packed app in a temporary home without external builds or AI."""

import argparse
from contextlib import suppress
import hashlib
import io
import json
import os
from pathlib import Path
import plistlib
import shutil
import socket
import subprocess
import tempfile
import time
from urllib import error, parse, request
from uuid import uuid4
from zipfile import ZipFile

from build_bundle import (
    DATA,
    ENTRY,
    MAC_LABELS,
    PACKAGE,
    build_mac_launcher,
    mac_architecture,
    platform_name,
    resource_files,
)
from verify_install import PAGES, PUBLIC


# Each example with its name and the two computers New check chooses for it.
EXAMPLES = {
    "thermal-drift-cpp.zip": ("Thermal Drift", "windows-x64", "linux-arm64"),
    "shopping-total.zip": ("Shopping Total", "windows-x64", "linux-arm64"),
    "mio.zip": ("mio", "linux-x64", "windows-x64"),
}


class Loopback:
    """Make the same local calls as the browser, with its per-process session token."""

    def __init__(self, port):
        self.base = f"http://127.0.0.1:{port}"
        self.opener = request.build_opener(request.ProxyHandler({}))
        self.token = self.json("/api/state")["session_token"]

    def read(self, path, body=None, kind="application/json"):
        headers = {} if body is None else {"Content-Type": kind, "X-Mission-Control-Session": self.token}
        try:
            with self.opener.open(request.Request(self.base + path, body, headers), timeout=30) as response:
                return response.read()
        except error.HTTPError as exc:
            raise RuntimeError(f"{path} returned HTTP {exc.code}: {exc.read().decode(errors='replace')}") from exc

    def json(self, path):
        return json.loads(self.read(path))

    def action(self, operation, **arguments):
        raw = json.dumps(dict(operation=operation, arguments=arguments)).encode()
        return json.loads(self.read("/api/actions", raw))

    def example(self, filename, name, original, target):
        raw = self.read("/examples/" + filename)
        query = parse.urlencode(
            dict(filename=filename, name=name, draft=1, intake=uuid4().hex, original=original, target=target)
        )
        draft = json.loads(self.read("/api/import?" + query, raw, "application/octet-stream"))
        project = draft["project"]["id"]
        result = self.action(
            "journey-start",
            project=project,
            revision=draft["revision"]["id"],
            original=original,
            target=target,
        )
        identifier = result["id"]
        for stage, decision in (
            ("baseline", "baseline_skip"),
            ("attention", "keep_after_analysis"),
            ("tests", "skip_tests"),
        ):
            view = self.wait(identifier, stage)
            if stage == "attention" and view["state"].get("resume_stage") != "provider_selection":
                raise RuntimeError(f"Local analysis stopped: {view['state']}")
            self.action(
                "journey-decide",
                identifier=identifier,
                decision_hash=view["decision_hash"],
                decision=decision,
                actor="bundle check",
            )
        complete = self.wait(identifier, "complete")
        if complete.get("executions") or complete.get("attempts"):
            raise RuntimeError("The source-only example unexpectedly requested a build or repair.")
        downloads = complete["state"]["downloads"]
        for kind, signature in (("zip", b"PK"), ("pdf", b"%PDF-")):
            data = self.read("/api/journey-artifact?" + parse.urlencode(dict(id=downloads[kind])))
            if not data.startswith(signature):
                raise RuntimeError(f"{name} did not return a valid {kind} download.")
            if kind == "zip":
                with ZipFile(io.BytesIO(data)) as bundle:
                    if not bundle.namelist() or bundle.testzip():
                        raise RuntimeError(f"{name} returned a damaged source ZIP.")
        self.action("save-project", project=project)
        print(f"{name} finished with a source ZIP and PDF. No build or AI request.", flush=True)
        return project, identifier

    def wait(self, identifier, stage):
        deadline = time.monotonic() + 60
        while True:
            view = self.json("/api/journey?" + parse.urlencode(dict(id=identifier)))
            if view["state"]["stage"] == stage and not view.get("active"):
                return view
            if time.monotonic() >= deadline:
                raise RuntimeError(f"Expected {stage} for {identifier}; last state was {view['state']}.")
            time.sleep(0.2)


def tree_fingerprint(root):
    """Detect the creation, deletion, or rewriting of any file inside the app."""
    result = {}
    for path in root.rglob("*"):
        name = path.relative_to(root)
        if path.is_symlink():
            result[name] = os.readlink(path)
        elif path.is_file():
            result[name] = (path.stat().st_mode, hashlib.sha256(path.read_bytes()).hexdigest())
    return result


def scratch_environment(folder):
    """Give the packed program its usual data paths inside a disposable home."""
    home = folder / "User Home"
    home.mkdir()
    search = str(Path(os.environ["SystemRoot"]) / "System32") if os.name == "nt" else "/usr/bin:/bin"
    return dict(
        os.environ,
        HOME=str(home),
        USERPROFILE=str(home),
        LOCALAPPDATA=str(home / "Local"),
        APPDATA=str(home / "Roaming"),
        XDG_DATA_HOME=str(home / "Data"),
        XDG_CONFIG_HOME=str(home / "Config"),
        PATH=search,
        PORTSMITH_WEATHER="off",
        PORTSMITH_SOURCE_ONLY="1",
    )


def check_resources(app, directory, names):
    """Compare bundled resources with source and read every public frontend file over HTTP."""
    for name in names:
        shipped = directory / name
        expected = (PACKAGE / name).read_bytes()
        if shipped.read_bytes() != expected:
            raise RuntimeError(f"The bundled file differs from the checkout: {name}")
        if name.startswith("frontend/") and shipped.suffix in PUBLIC:
            url = "/" + parse.quote(name.removeprefix("frontend/"))
            if app.read(url) != expected:
                raise RuntimeError(f"The app served different bytes for {url}")
    for path in PAGES:
        if b"<!doctype html" not in app.read(path).lower():
            raise RuntimeError(f"{path} did not return a page.")
    print(f"All {len(names)} resources match; {len(PAGES)} pages and all public assets respond.", flush=True)


def check_mac_launchers(entry, root, env):
    """Prove the real entry agrees with this host and its opposite gives the download instruction."""
    architecture = mac_architecture()
    subprocess.run([str(entry), "--check-architecture"], cwd=root, env=env, check=True, timeout=30)
    other = "x86_64" if architecture == "arm64" else "arm64"
    wrong = root / "Wrong Portsmith download"
    build_mac_launcher(wrong, other)
    checked = subprocess.run(
        [str(wrong), "--check-architecture"], cwd=root, env=env, capture_output=True, text=True, timeout=30
    )
    expected = f"Download the {MAC_LABELS[architecture]} version of Portsmith for this Mac."
    if checked.returncode != 78 or checked.stderr.strip() != expected:
        raise RuntimeError(
            f"The wrong Mac entry did not explain the mismatch: exit {checked.returncode}, {checked.stderr}"
        )
    print(f"Wrong Mac download exits before the runtime and says: {expected}", flush=True)


def check_mac_version(entry, running):
    """Require the version Finder shows to be the one the running app reports."""
    details = plistlib.loads((entry.parents[1] / "Info.plist").read_bytes())
    for name in ("CFBundleShortVersionString", "CFBundleVersion"):
        if details.get(name) != running:
            raise RuntimeError(f"The Mac app's {name} is {details.get(name)}, but the running app is {running}.")
    print(f"Finder and the running app both say version {running}.", flush=True)


def run(bundle):
    """Launch, exercise, replace, and stop a bundle without touching the user's home."""
    system = platform_name()
    with tempfile.TemporaryDirectory(prefix="Portsmith bundle check ") as scratch:
        root = Path(scratch)
        installed = root / "App With Spaces"
        env = scratch_environment(root)
        shutil.copytree(bundle, installed, symlinks=True)
        entry = installed / ENTRY[system]
        if system == "macOS":
            check_mac_launchers(entry, root, env)
        fingerprint = tree_fingerprint(installed)
        with socket.socket() as reservation:
            reservation.bind(("127.0.0.1", 0))
            port = reservation.getsockname()[1]

        def launch(*args):
            completed = subprocess.run(
                [str(entry), *args], cwd=root, env=env, capture_output=True, text=True, timeout=60
            )
            if completed.returncode:
                logs = "\n".join(path.read_text(errors="replace")[-8000:] for path in root.rglob("launcher.log"))
                raise RuntimeError(
                    f"Portsmith {args}: exit {completed.returncode}\n{completed.stdout}{completed.stderr}{logs}"
                )
            return completed.stdout.strip()

        start = ("--port", str(port), "--no-browser")
        stop = ("stop", "--port", str(port))
        try:
            print(launch("--verify-worker"), flush=True)
            launch(*start)
            app = Loopback(port)
            identity = app.json("/_launcher/identity")
            if system == "macOS":
                check_mac_version(entry, identity["version"])
            launch(*start)
            if app.json("/_launcher/identity") != identity:
                raise RuntimeError("Launching the same app twice started another server.")
            check_resources(app, installed / DATA[system], resource_files())
            saved = [app.example(filename, *rest) for filename, rest in EXAMPLES.items()]
            launch(*stop)
            if tree_fingerprint(installed) != fingerprint:
                raise RuntimeError("Portsmith wrote inside the app.")
            shutil.rmtree(installed)
            shutil.copytree(bundle, installed, symlinks=True)
            launch(*start)
            app = Loopback(port)
            if app.json("/_launcher/identity") == identity:
                raise RuntimeError("The first app was still running after replacement.")
            listed = {project["id"] for project in app.json("/api/library")["projects"]}
            for project, identifier in saved:
                if (
                    project not in listed
                    or not app.json("/api/journey?" + parse.urlencode(dict(id=identifier)))["completed"]
                ):
                    raise RuntimeError("The replacement could not open a saved check.")
            print("The replacement opened every saved check.", flush=True)
        except BaseException:
            with suppress(OSError, RuntimeError, subprocess.TimeoutExpired):
                launch(*stop)
            raise
        launch(*stop)
        if tree_fingerprint(installed) != fingerprint:
            raise RuntimeError("The replacement wrote inside the app.")


def main():
    """Run the platform's verification against a built bundle directory."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", required=True, type=Path)
    args = parser.parse_args()
    run(args.bundle.resolve())


if __name__ == "__main__":
    main()
