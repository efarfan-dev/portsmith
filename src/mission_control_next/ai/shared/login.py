"""User-initiated browser login. Only the official client handles its credentials."""

from typing import Any
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import threading
from urllib.parse import urlsplit
from uuid import uuid4

from mission_control_next.ai.codex import connection as codex
from mission_control_next.github import account as github
from mission_control_next.ai.claude import cli as claude_code
from mission_control_next.storage import settings
from mission_control_next.ai.shared.process_io import provider_environment

_lock = threading.RLock()
_flows: dict[Any, Any] = {}


def _public(flow: Any) -> Any:
    result = {k: flow[k] for k in ("id", "provider", "state", "message")}
    if flow["state"] == "connecting":
        result.update({k: flow[k] for k in ("device_code", "verification_url") if k in flow})
    return result


def _private_directory(provider: Any, workspace: Path) -> Any:
    path = Path.home() / ".mission-control-next-accounts" / provider / uuid4().hex
    path = settings.credential_home(path, workspace)
    path.mkdir(mode=0o700, parents=True, exist_ok=False)
    from mission_control_next.storage.host_files import protect

    protect(path)
    return str(path)


def _finish(workspace: Path, flow: Any, directory: Any) -> None:
    p = flow["provider"]
    # A later connection action wins over an older, delayed browser callback.
    if settings.load(workspace).get(p) != flow["previous"]:
        raise ValueError("The selected account changed during sign-in. Try again to use the current account.")
    if p == "codex":
        codex.finish_signin(workspace, flow["request"])
    elif p == "github":
        account = github.GitHubAccount(directory).identity()
        github.connect_github(workspace, account["login"], directory)
    else:
        account = claude_code.discover(directory)
        if not account.get("authenticated"):
            raise ValueError("Anthropic has not confirmed this sign-in.")
        claude_code.connect(workspace, account["identity"], "Local account owner", directory)


_CLIENTS = {"codex": "codex", "github": "gh", "claude": "claude"}
_AUTH_PAGES = {
    "codex": {("auth.openai.com", "/oauth/authorize")},
    "claude": {(host, "/oauth/authorize") for host in ("claude.ai", "console.anthropic.com", "platform.claude.com")},
}


def _local_directory(workspace: Path, provider: Any) -> Any:
    if provider not in _CLIENTS:
        raise ValueError("Choose a supported provider.")
    saved = settings.load(workspace).get(provider) or {}
    key = "home" if provider == "codex" else "config_dir"
    # A disconnected account can still be signed in to its original client.
    if not saved.get("active") and saved.get(key):
        return str(settings.credential_home(saved[key], workspace))
    if provider == "codex":
        return str(settings.credential_home(Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex"), workspace))
    return None


def local_account(workspace: Path, provider: str) -> dict[str, Any]:
    """Offer a named official-client account without changing any selection."""
    if provider not in _CLIENTS:
        raise ValueError("Choose a supported provider.")
    installed = bool(shutil.which(_CLIENTS[provider]))
    identity = None
    if installed:
        try:
            directory = _local_directory(workspace, provider)
            if provider == "codex" and Path(directory).is_dir():
                account = codex.codex_account(directory)
                identity = (account.get("account") or {}).get("email") if account.get("authenticated") else None
            elif provider == "github":
                identity = github.GitHubAccount(directory).identity()["login"]
            elif provider == "claude":
                identity = claude_code.discover(directory).get("identity")
        except (OSError, ValueError, subprocess.SubprocessError):
            pass  # Browser sign-in is also available when local discovery fails.
    return {"installed": installed, "identity": identity}


def use_local(workspace: Path, provider: str, expected_identity: str) -> dict[str, Any]:
    """Select a discovered local login only if its identity matches the owner's choice."""
    if not isinstance(expected_identity, str) or not expected_identity.strip():
        raise ValueError("Choose a signed-in account.")
    directory = _local_directory(workspace, provider)
    if provider == "codex":
        codex.connect_codex(workspace, directory, "My Codex", expected_email=expected_identity)
    elif provider == "github":
        github.connect_github(workspace, expected_identity, directory)
    else:
        claude_code.connect(workspace, expected_identity, "Local account owner", directory)
    return {"selected": True}


def _read_prompt(stream: Any, flow: Any) -> None:
    """Expose only the provider's authorization page or its short device code."""
    provider = flow["provider"]
    for raw in iter(lambda: stream.readline(16384), b""):
        line = re.sub(rb"\x1b\[[0-9;]*[a-zA-Z]", b"", raw)
        prompt = {}
        if provider == "github" and b"code" in line.lower():
            match = re.search(rb"\b[A-Z0-9]{4}-[A-Z0-9]{4}\b", line)
            if match:
                prompt = dict(device_code=match.group().decode(), verification_url="https://github.com/login/device")
        elif provider in _AUTH_PAGES:
            for match in re.findall(rb"https://[^\s<>\x1b]+", line):
                url = match.decode("ascii", "ignore")
                try:
                    parts = urlsplit(url)
                except ValueError:
                    continue
                if (parts.netloc, parts.path) in _AUTH_PAGES[provider] and parts.query and not parts.fragment:
                    prompt = {"verification_url": url}
                    break
        with _lock:
            if flow["state"] != "connecting":
                return
            flow.update(prompt)


def _launch(workspace: Path, flow: Any, change: Any) -> Any:
    provider = flow["provider"]
    directory = None
    if provider == "codex":
        flow["request"] = codex.prepare_signin(workspace, change)["id"]
        directory = settings.load(workspace)["codex_signin"]["home"]
        env = codex.codex_environment(directory)
        args = ["--no-daemon", "-c", 'cli_auth_credentials_store="file"', "login"]
    elif provider == "claude":
        directory = _private_directory(provider, workspace) if change else (flow["previous"] or {}).get("config_dir")
        env = claude_code.environment(directory)
        args = ["auth", "login"]
    else:
        directory = _private_directory(provider, workspace)
        env = provider_environment()
        env["GH_CONFIG_DIR"] = directory
        args = ["auth", "login", "--hostname", "github.com", "--web", "--git-protocol", "https", "--skip-ssh-key"]
    binary = shutil.which(_CLIENTS[provider])
    if not binary:
        raise ValueError("Install the provider’s command-line app, then try again.")
    process = subprocess.Popen(
        [binary, *args],
        env=env,
        cwd=Path.home(),
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        start_new_session=os.name != "nt",
    )
    return process, directory


def _stop_client(process: Any) -> None:
    # CLI launchers can spawn a child that owns the browser callback listener.
    if process.poll() is None:
        if os.name == "nt":
            subprocess.run(
                ["taskkill", "/PID", str(process.pid), "/T", "/F"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                check=False,
            )
            if process.poll() is None:
                process.kill()
        else:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
    process.wait()


def _run(workspace: Path, flow: Any, change: Any) -> None:
    process = None
    try:
        with _lock:
            if flow["state"] != "connecting":
                return
            process, directory = _launch(workspace, flow, change)
            flow["process"] = process
        reader = threading.Thread(target=_read_prompt, args=(process.stdout, flow), daemon=True)
        reader.start()
        if process.wait(timeout=480):
            raise ValueError("The provider closed sign-in before confirming the account.")
        with _lock:
            if flow["state"] == "connecting":
                _finish(workspace, flow, directory)
                flow.update(state="connected", message="Account connected.")
    except Exception as error:
        with _lock:
            if flow["state"] == "connecting":
                message = "Sign-in expired. Start a new attempt."
                if not isinstance(error, subprocess.TimeoutExpired):
                    message = (
                        str(error) if isinstance(error, ValueError) else "The provider could not finish signing in."
                    )
                flow.update(state="action_needed", message=message)
    finally:
        if process:
            _stop_client(process)
            process.stdout.close()
        with _lock:
            for key in ("device_code", "verification_url", "previous", "process"):
                flow.pop(key, None)


def cancel(workspace: Path, provider: str, identifier: str) -> dict[str, Any]:
    """Only stop the attempt displayed in the requesting tab."""
    with _lock:
        flow = _flows.get((str(Path(workspace).resolve()), provider))
        if not flow or flow["id"] != identifier:
            return {"state": "ended"}
        if flow["state"] == "connecting":
            flow.update(state="canceled", message="Sign-in canceled.")
            process = flow.get("process")
            if process:
                _stop_client(process)
            flow.pop("device_code", None)
            flow.pop("verification_url", None)
        return _public(flow)


def begin(workspace: Path, provider: str, change: Any = False) -> dict[str, Any]:
    """Start the provider's sign-in flow for this workspace."""
    if provider not in ("codex", "github", "claude") or type(change) is not bool:
        raise ValueError("Choose a supported provider.")
    key = (str(Path(workspace).resolve()), provider)
    with _lock:
        prior = _flows.get(key)
        if prior and prior["state"] == "connecting":
            return _public(prior)
        flow = dict(
            id=uuid4().hex,
            provider=provider,
            state="connecting",
            message="Finish signing in with the provider, then return here.",
            previous=settings.load(workspace).get(provider),
        )
        _flows[key] = flow
        threading.Thread(target=_run, args=(workspace, flow, change), daemon=True).start()
        return _public(flow)


def poll(workspace: Path, provider: str, identifier: str) -> dict[str, Any]:
    """Report the status of the pending sign-in for a workspace and provider."""
    with _lock:
        flow = _flows.get((str(Path(workspace).resolve()), provider))
        if not flow or flow["id"] != identifier:
            return dict(state="action_needed", message="The local sign-in session ended. Start a new attempt.")
        return _public(flow)
