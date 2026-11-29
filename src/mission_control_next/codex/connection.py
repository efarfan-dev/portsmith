"""User-owned Codex account and supported sign-in operations."""

from typing import Any, BinaryIO, Optional, Union, cast

import json
import os
from pathlib import Path
import queue
import threading
import shutil
import signal
import shlex
import subprocess
import tempfile
import time
from uuid import uuid4
from mission_control_next.storage.identities import encoded
from mission_control_next.storage.identities import identity
from mission_control_next.storage.identities import sha256
from mission_control_next.workflow.process_io import capture
from mission_control_next.workflow.process_io import provider_environment
from mission_control_next.storage.settings import load
from mission_control_next.storage.settings import save
from mission_control_next.storage.settings import credential_home

CLI_VERSION = "codex-cli 0.167.1"


def prepare_signin(workspace: Path, change: bool = False) -> dict[str, Any]:
    """Issue a workspace sign-in command tied to a single pending attempt."""
    if type(change) is not bool:
        raise ValueError("Choose whether to change the Codex account.")
    value = load(workspace)
    selected = value["codex"]
    pending = value.get("codex_signin")
    if pending and pending.get("home") and pending.get("change") == change:
        selected = pending
    elif not selected or not selected.get("home") or change:
        home = Path.home() / ".mission-control-next-accounts" / "codex" / uuid4().hex
        home.mkdir(mode=0o700, parents=True)
        from mission_control_next.storage.host_files import protect

        protect(home)
        selected = dict(home=str(home), label="My Codex")
    home = credential_home(selected["home"], workspace)
    if not pending or pending.get("home") != str(home) or pending.get("change") != change:
        pending = dict(id=uuid4().hex, home=str(home), label=selected.get("label") or "My Codex", change=change)
        value["codex_signin"] = pending
        save(workspace, value)
    command = (
        "CODEX_HOME="
        + shlex.quote(str(home))
        + " codex --no-daemon -c 'cli_auth_credentials_store=\"file\"' login --device-auth"
    )
    return dict(command=command, id=pending["id"])


def finish_signin(workspace: Path, identifier: str) -> dict[str, Any]:
    """Accept the completed sign-in only for the pending workspace attempt."""
    pending = load(workspace).get("codex_signin")
    if not pending or pending["id"] != identifier:
        raise ValueError("This sign-in request changed. Open Settings and use the current sign-in step.")
    home = credential_home(pending["home"], workspace)
    if not codex_account(home)["authenticated"]:
        raise ValueError(
            "Codex sign-in is not complete. Finish the device sign-in in Terminal, then check again. Your previous connection is unchanged."
        )
    result = connect_codex(workspace, home, pending["label"])
    value = load(workspace)
    value.pop("codex_signin", None)
    save(workspace, value)
    return result


def run_prepared_signin(workspace: Path, identifier: str) -> dict[str, Any]:
    """Terminal-owned official login; opaque request keeps credential paths private."""
    pending = load(workspace).get("codex_signin")
    if not pending or pending["id"] != identifier:
        raise ValueError("Open Settings and use its current sign-in request.")
    home = credential_home(pending["home"], workspace)
    argv = [
        shutil.which("codex") or "codex",
        "--no-daemon",
        "-c",
        'cli_auth_credentials_store="file"',
        "login",
        "--device-auth",
    ]
    result = subprocess.run(argv, env=codex_environment(home), timeout=900)
    if result.returncode:
        raise ValueError("Official Codex sign-in was not confirmed. Previous selection retained.")
    return dict(
        signed_in=True, selected=False, next_action="Return to Settings to finish and explicitly connect this account."
    )


def codex_environment(home: Union[str, Path]) -> dict[str, str]:
    """Point the Codex process at the credentials selected for this workspace."""
    env = provider_environment()
    env["CODEX_HOME"] = str(home)
    return env


def runtime_configuration(directory: Union[str, Path]) -> list[str]:
    """Disposable CLI state, using supported config; credentials stay selected."""
    root = Path(directory)
    return ["sqlite_home=" + json.dumps(str(root / "state")), "log_dir=" + json.dumps(str(root / "log"))]


def codex_account(home, refresh=False, *, models=False, usage_threads=None, expected_key=None):
    # type: (Union[str, Path], bool, bool, Optional[list[str]], Optional[str]) -> dict[str, Any]
    """Read the selected account and requested catalog or usage data without starting a turn."""
    executable = shutil.which("codex")
    if not executable:
        raise ValueError("Install the supported Codex CLI; local inspection remains available.")
    with tempfile.TemporaryDirectory(prefix="mc-account-") as directory, tempfile.TemporaryFile() as errors:
        env = codex_environment(home)
        env["HOME"] = directory
        code, raw, _ = capture([executable, "--version"], seconds=5, env=env, cwd=directory)
        if code or raw.decode().strip() != CLI_VERSION:
            raise ValueError("Codex requires reviewed client " + CLI_VERSION + "; no fallback.")
        argv = [executable, "--no-daemon", "app-server", "--stdio", "-c", 'cli_auth_credentials_store="file"']
        for value in runtime_configuration(directory):
            argv += ["-c", value]
        process = subprocess.Popen(
            argv,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=errors,
            cwd=directory,
            env=env,
            start_new_session=os.name != "nt",
        )
        buffer = b""
        chunks: queue.Queue[bytes] = queue.Queue(maxsize=5)
        stopped = threading.Event()

        def read_pipe() -> None:
            while not stopped.is_set():
                try:
                    chunk = os.read(cast(BinaryIO, process.stdout).fileno(), 65536)
                except (OSError, ValueError):
                    chunk = b""
                while not stopped.is_set():
                    try:
                        chunks.put(chunk, timeout=0.1)
                        break
                    except queue.Full:
                        continue
                if not chunk:
                    break

        reader = threading.Thread(target=read_pipe, daemon=True)
        reader.start()

        def unavailable() -> ValueError:
            # Keep raw CLI diagnostics private; only classify known startup failures.
            errors.seek(0)
            diagnostic = errors.read(65536)
            detail = (
                "Codex could not initialize its local SQLite runtime. Check write access to "
                "the configured CLI runtime directory; this does not establish that the "
                "selected account is signed out."
                if b"failed to initialize sqlite state runtime" in diagnostic
                else "Codex account check stopped before replying. Check the supported CLI installation "
                "and its runtime access; the selected account was not changed."
            )
            return ValueError(detail + " Diagnostic SHA256: " + sha256(diagnostic))

        def send(value: Any) -> None:
            try:
                cast(BinaryIO, process.stdin).write(encoded(value))
                cast(BinaryIO, process.stdin).flush()
            except BrokenPipeError:
                raise unavailable() from None

        def response(identifier: int, timeout: float = 20) -> Any:
            nonlocal buffer
            deadline = time.monotonic() + timeout
            while time.monotonic() < deadline:
                while b"\n" in buffer:
                    line, buffer = buffer.split(b"\n", 1)
                    try:
                        value = json.loads(line)
                    except (ValueError, UnicodeError):
                        raise ValueError(
                            "Official Codex account response was invalid JSON; no alternate account was used."
                        ) from None
                    if not isinstance(value, dict):
                        raise ValueError("Official Codex account response was not an object.")
                    if value.get("id") == identifier:
                        if "error" in value:
                            raise ValueError("Official Codex account operation failed; reconnect the selected account.")
                        if not isinstance(value.get("result"), dict):
                            raise ValueError("Official Codex account response had no valid result.")
                        return value["result"]
                try:
                    block = chunks.get(timeout=0.2)
                except queue.Empty:
                    continue
                if not block:
                    raise unavailable()
                if len(buffer) + len(block) > 262144:
                    raise ValueError("Official Codex account response exceeded its bound.")
                buffer += block
            raise ValueError("Codex account status timed out; local inspection remains available.")

        try:
            init: dict[str, Any] = {"clientInfo": {"name": "mission_control_next", "version": "0.1.0"}}
            if usage_threads is not None:
                init["capabilities"] = {"experimentalApi": True}
            send({"id": 1, "method": "initialize", "params": init})
            response(1)
            send({"method": "initialized", "params": {}})
            send({"id": 2, "method": "account/read", "params": {"refreshToken": refresh}})
            result = response(2)
            account = result.get("account")
            if not account:
                return {"authenticated": False, "state": "Signed out", "account": None}
            if not isinstance(account, dict) or account.get("type") not in ("chatgpt", "apiKey"):
                raise ValueError(
                    "This Codex authentication method is not supported by the reviewed advice integration."
                )
            if usage_threads is not None:
                from mission_control_next.providers.usage import allowance, thread_credits

                if not expected_key or expected_key != account_key({"account": account}):
                    raise ValueError("The selected Codex account changed. Reconnect it to read usage.")
                send({"id": 3, "method": "account/rateLimits/read", "params": {"excludeResetCreditDetails": True}})
                try:
                    limits = allowance(response(3, 4))
                except ValueError:
                    limits = None
                receipts = {}
                deadline = time.monotonic() + 5
                for ident, thread in enumerate(dict.fromkeys(usage_threads if account["type"] == "chatgpt" else []), 4):
                    remain = deadline - time.monotonic()
                    if remain <= 0:
                        break
                    send({"id": ident, "method": "account/usage/read", "params": {"threadId": thread}})
                    try:
                        credits = thread_credits(response(ident, remain), thread)
                    except ValueError:
                        continue
                    if credits is not None:
                        receipts[thread] = credits
                return dict(authenticated=True, allowance=limits, receipts=receipts)
            if models:
                catalog: list[dict[str, Any]]
                catalog, cursor = [], None
                while True:
                    send({"id": 3, "method": "model/list", "params": {"limit": 100, "cursor": cursor}})
                    page = response(3)
                    catalog.extend(
                        {
                            "id": m["model"],
                            "name": m.get("displayName") or m["model"],
                            "efforts": [
                                e["reasoningEffort"]
                                for e in m.get("supportedReasoningEfforts", [])
                                if isinstance(e, dict) and e.get("reasoningEffort")
                            ],
                            "default_effort": m.get("defaultReasoningEffort"),
                        }
                        for m in page["data"]
                        if m.get("model") and not m.get("hidden")
                    )
                    cursor = page.get("nextCursor")
                    if not cursor:
                        break
                return {"authenticated": True, "models": catalog, "account": account}
            visible = {k: account[k] for k in ("type", "email", "workspaceName", "planType") if k in account}
            return {
                "authenticated": True,
                "state": "Signed in",
                "account": visible,
                "identity_notice": (
                    "API-key identity is not exposed by the supported account API."
                    if account["type"] == "apiKey"
                    else None
                ),
                "access_notice": "Account status does not prove model access, available usage or unlimited service.",
            }
        finally:
            stopped.set()
            if process.poll() is None:
                if os.name == "nt":
                    process.terminate()
                else:
                    os.killpg(process.pid, signal.SIGTERM)
            try:
                process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                if os.name == "nt":
                    process.kill()
                else:
                    os.killpg(process.pid, signal.SIGKILL)
                process.wait()
            reader.join(timeout=1)
            try:
                cast(BinaryIO, process.stdin).close()
            except BrokenPipeError:
                pass
            cast(BinaryIO, process.stdout).close()


def account_key(status: Any) -> str:
    """Identify the signed-in account so an approval cannot follow an account switch."""
    a = status.get("account") or {}
    return identity({k: a.get(k) for k in ("type", "email", "workspaceName")})


def connect_codex(
    workspace: Path, home: Union[str, Path], label: str, *, expected_email: Optional[str] = None
) -> dict[str, Any]:
    """Select a Codex credential directory and report the resulting connection."""
    home = credential_home(home, workspace)
    cast(Path, home).mkdir(mode=0o700, parents=True, exist_ok=True)
    status = codex_account(home)
    if expected_email is not None and (
        not status["authenticated"] or (status.get("account") or {}).get("email") != expected_email
    ):
        raise ValueError("The signed-in Codex account changed. Check the account again.")
    value = load(workspace)
    old = value["codex"]
    same = old and old.get("id") and old.get("home") == str(home) and old.get("account_key") == account_key(status)
    value["codex"] = dict(
        id=old["id"] if same else uuid4().hex,
        home=str(home),
        label=label,
        active=True,
        account_key=account_key(status) if status["authenticated"] else None,
        account=status.get("account"),
    )
    save(workspace, value)
    return codex_status(workspace)


def codex_status(workspace: Path, refresh: bool = False) -> dict[str, Any]:
    """Report whether the selected Codex account is still available and signed in."""
    selected = load(workspace).get("codex")
    if not selected or not selected.get("active"):
        return {
            "connected": False,
            "state": "No Codex connection selected; local inspection is available.",
            "selection": selected,
        }
    if not isinstance(selected.get("home"), str) or not selected["home"]:
        return {
            "connected": False,
            "state": "The saved Codex connection is incomplete. Reconnect in Settings.",
            "selection": selected,
        }
    try:
        home = credential_home(selected["home"], workspace)
        status = codex_account(home, refresh)
        matches = status["authenticated"] and selected.get("account_key") == account_key(status)
        return dict(
            status,
            connected=bool(matches),
            selection=selected,
            state=(
                status["state"]
                if matches or not status["authenticated"]
                else "Account changed; explicitly reconnect this credential home before online advice."
            ),
        )
    except (OSError, ValueError) as error:
        return {"connected": False, "state": str(error), "selection": selected}


def codex_binding(workspace: Path) -> dict[str, Any]:
    """Resolve the approved account identity for the current operation."""
    # Legacy field name is retained; new branch bindings identify their provider.
    from mission_control_next.storage import workflow_scope

    scope = workflow_scope.active()
    if scope and scope["provider"] == "claude":
        from mission_control_next.providers.claude import binding

        selected = binding(workspace)
        if selected != scope["connections"]["claude"]:
            raise ValueError("Claude selection changed; review a new comparison before sending source.")
        return selected
    status = codex_status(workspace)
    if not status["connected"]:
        # A bare state such as "Signed out" says neither which account nor what to do next.
        state = str(status.get("state") or "").strip()
        if state.lower() == "signed out":
            raise ValueError(
                "Codex is signed out on this computer. Sign in to Codex again, then check the Codex connection."
            )
        if not state:
            raise ValueError("Codex is not ready. Check the Codex connection, then try again.")
        raise ValueError(
            state
            if state.endswith(".")
            else "Codex is not ready: " + state + ". Check the Codex connection, then try again."
        )
    if scope and status["selection"] != scope["connections"]["codex"]:
        raise ValueError("Codex selection changed; review a new comparison before sending source.")
    return status["selection"]


def require_codex(workspace: Path, snapshot: Any) -> dict[str, Any]:
    """Check that the active connection still matches the saved account approval."""
    current = codex_binding(workspace)
    if current["id"] != snapshot["id"] or current["account_key"] != snapshot["account_key"]:
        raise ValueError("The model request belongs to a different Codex connection; no account was substituted.")
    return current


def codex_login(workspace: Path, logout: bool = False) -> dict[str, Any]:
    """Run the sign-in process for the workspace's selected Codex credentials."""
    selected = load(workspace)["codex"]
    if not selected:
        raise ValueError("Select/create an explicit Codex credential home first.")
    home = credential_home(selected["home"], workspace)
    # Official foreground device sign-in owns the prompts, tokens and refresh.
    argv = [
        shutil.which("codex") or "codex",
        "--no-daemon",
        "-c",
        'cli_auth_credentials_store="file"',
        "logout" if logout else "login",
    ]
    if not logout:
        argv += ["--device-auth"]
    result = subprocess.run(argv, env=codex_environment(home), timeout=900)
    if result.returncode:
        raise ValueError("Official Codex sign-in/out was not confirmed; no fallback was used.")
    return connect_codex(workspace, home, selected["label"])
