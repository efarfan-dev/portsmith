"""Explicit GitHub authentication; never switch accounts automatically."""

import json
import re
import shutil
import shlex
import subprocess
from pathlib import Path
from typing import Any, Optional, Protocol, cast
from uuid import uuid4
from mission_control_next.storage.identities import encoded
from mission_control_next.workflow.process_io import capture
from mission_control_next.workflow.process_io import provider_environment
from mission_control_next.storage.settings import load
from mission_control_next.storage.settings import save
from mission_control_next.storage.settings import credential_home
from mission_control_next.storage.identities import sha256

USAGE_NOTICE = "GitHub execution usage follows the selected repository owner and their GitHub plan, policies and spending limits. This application does not change billing or promise free/unlimited usage."


class _IdentityClient(Protocol):
    def identity(self) -> dict[str, Any]: ...


class _AccountClient(_IdentityClient, Protocol):
    def command(self, args: list[str], *, data: Optional[dict[str, Any]] = None, limit: int = ...) -> bytes: ...

    def api(
        self,
        route: str,
        data: Optional[dict[str, Any]] = None,
        *,
        method: Optional[str] = None,
        raw: bool = False,
        limit: int = ...,
    ) -> Any: ...


# On 5 December 2026 GitHub answered 502 to one status read after another while its machines went on running
# our builds. Each one stopped a check until a person resumed it, and the message called it "CLI operation
# stopped without a classified HTTP response".
SERVER_ERRORS = ("500", "502", "503", "504")
SERVER_ERROR = "GitHub's servers had an error"
NETWORK = "network connection failed"
UNCLASSIFIED = "CLI operation stopped without a classified HTTP response"


class GitHubOperationError(ValueError):
    """Classified CLI failure; never expose raw diagnostics or token output."""

    def __init__(self, args: list[str], code: int, diagnostic: bytes) -> None:
        lower = diagnostic.lower()
        match = re.search(rb"HTTP (\d{3})", diagnostic)
        status = match.group(1).decode() if match else None
        stage = (
            "run log retrieval"
            if args[:2] == ["run", "view"]
            else (
                "artifact download"
                if args and args[0] == "api" and args[-1].endswith("/zip")
                else (
                    "account verification"
                    if args[:2] == ["auth", "status"]
                    else (
                        "selected account credential lookup"
                        if args[:2] == ["auth", "token"]
                        else "GitHub API retrieval"
                    )
                )
            )
        )
        reasons: dict[Optional[str], str] = {
            "401": "sign-in expired or was revoked",
            "403": "required permissions or repository policy denied access",
            "404": "selected repository or resource is unavailable or hidden by permissions",
            **{code: SERVER_ERROR for code in SERVER_ERRORS},
        }
        reason = reasons.get(status)
        if not reason:
            if any(x in lower for x in (b"permission denied", b"operation not permitted", b"read-only file system")):
                reason = "local filesystem access was denied"
            elif any(
                x in lower
                for x in (
                    b"no such host",
                    b"could not resolve",
                    b"network is unreachable",
                    b"connection refused",
                    b"failed to connect",
                )
            ):
                reason = NETWORK
            elif any(x in lower for x in (b"certificate", b"tls handshake")):
                reason = "TLS connection validation failed"
            elif b"cache" in lower:
                reason = "local CLI cache could not be used"
            else:
                reason = UNCLASSIFIED
        self.stage, self.exit_code, self.http_status = stage, code, status
        # True when the failure says nothing about what was asked: GitHub's own servers failed, the
        # connection did, or the CLI stopped with no answer from GitHub at all. A question that changes
        # nothing at GitHub may then be asked again (see jobs.GitHub.read). An answer about the request
        # itself (401, 403, 404, any other status) or a fault on this computer is final.
        self.may_pass = reason == SERVER_ERROR or (status is None and reason in (NETWORK, UNCLASSIFIED))
        self.diagnostic_sha256 = sha256(diagnostic)
        super().__init__(
            "GitHub "
            + stage
            + " failed: "
            + reason
            + " (exit "
            + str(code)
            + ((", HTTP " + status) if status else "")
            + "). Diagnostic SHA256: "
            + self.diagnostic_sha256
            + ". Saved account, review and run retained; no redispatch or automatic account switch."
        )


def signin_instructions(workspace: Path) -> dict[str, str]:
    selected = load(workspace)["github"]
    directory = selected.get("config_dir") if selected else None
    prefix = "GH_CONFIG_DIR=" + shlex.quote(str(credential_home(directory, workspace))) + " " if directory else ""
    return dict(command=prefix + "gh auth login --hostname github.com --web --git-protocol https --skip-ssh-key")


class GitHubAccount:
    def __init__(self, config_dir: Optional[str] = None) -> None:
        self.executable = shutil.which("gh")
        self.config_dir = config_dir
        self._token: Optional[str] = None
        if not self.executable:
            raise ValueError("GitHub CLI is unavailable; local inspection remains available.")

    def command(self, args: list[str], *, data: Optional[dict[str, Any]] = None, limit: int = 8 * 1048576) -> bytes:
        env = provider_environment()  # Never inherit GH_TOKEN/GITHUB_TOKEN or switch accounts.
        if self.config_dir:
            env["GH_CONFIG_DIR"] = self.config_dir
        if self._token is not None and args[:2] not in (["auth", "status"], ["auth", "token"]):
            env["GH_TOKEN"] = self._token
        code, raw, diagnostic = capture(
            [self.executable, *args],
            stdin=encoded(data) if data is not None else None,
            seconds=60,
            limit=limit,
            env=env,
        )
        if code:
            raise GitHubOperationError(args, code, diagnostic)
        return raw

    def pin(self, login: str) -> None:
        # Read credentials through the official CLI.
        # Keep tokens in memory and the child environment only.
        token = (
            self.command(["auth", "token", "--hostname", "github.com", "--user", login], limit=8192).decode().strip()
        )
        if not token or "\n" in token:
            raise ValueError("The selected GitHub account has no supported CLI credential.")
        self._token = token

    def api(
        self,
        route: str,
        data: Optional[dict[str, Any]] = None,
        *,
        method: Optional[str] = None,
        raw: bool = False,
        limit: int = 8 * 1048576,
    ) -> Any:
        args = ["api", "--hostname", "github.com", route]
        if method or data is not None:
            args += ["--method", method or "POST"]
        if data is not None:
            args += ["--input", "-"]
        result = self.command(args, data=data, limit=limit)
        return result if raw else json.loads(result)

    def identity(self) -> dict[str, Any]:
        auth = json.loads(self.command(["auth", "status", "--active", "--hostname", "github.com", "--json", "hosts"]))
        rows = auth.get("hosts", {}).get("github.com", [])
        if len(rows) != 1 or rows[0].get("state") != "success" or not rows[0].get("active"):
            raise ValueError("No valid active GitHub CLI account. Use gh auth login/switch explicitly.")
        user = self.api("user")
        if user.get("login") != rows[0]["login"] or type(user.get("id")) is not int:
            raise ValueError("GitHub CLI authentication and authenticated API identity differ.")
        result = {
            "id": user["id"],
            "login": user["login"],
            "type": user["type"],
            "authentication_method": rows[0].get("tokenSource"),
            "scopes": rows[0].get("scopes"),
        }
        self.last_identity = result
        return result


def connect_github(
    workspace: Path, expected_user: str, config_dir: Optional[str] = None, client: Optional[_IdentityClient] = None
) -> dict[str, Any]:
    if config_dir:
        config_dir = str(credential_home(config_dir, workspace))
    client = client or GitHubAccount(config_dir)
    account = client.identity()
    if account["login"] != expected_user:
        raise ValueError(
            "Authenticated GitHub account differs from --user. Use gh auth switch explicitly; no automatic switch."
        )
    value = load(workspace)
    old = value["github"]
    if old and old["account"]["id"] == account["id"] and old.get("config_dir") == config_dir:
        selected = dict(old, active=True, account=account)
    else:
        selected = dict(
            id=uuid4().hex, active=True, account=account, config_dir=config_dir, repository=None, worker=None
        )
    value["github"] = selected
    save(workspace, value)
    return selected


def github_binding(
    workspace: Path, snapshot: Optional[dict[str, Any]] = None, *, client: Optional[_AccountClient] = None
) -> tuple[dict[str, Any], _AccountClient]:
    selected = load(workspace)["github"]
    if not selected or not selected["active"]:
        raise ValueError("No GitHub connection selected. Connect your own account and private execution repository.")
    client = client or GitHubAccount(selected.get("config_dir"))
    account = client.identity()
    if account["id"] != selected["account"]["id"] or account["login"] != selected["account"]["login"]:
        raise ValueError(
            "The active GitHub account differs from this connection. Reconnect the original account; no fallback."
        )
    if hasattr(client, "pin"):
        client.pin(account["login"])
        pinned = client.api("user")
        if pinned["id"] != account["id"]:
            raise ValueError("Pinned GitHub credential identifies a different account.")
    if snapshot and (
        snapshot["id"] != selected["id"]
        or snapshot["account"]["id"] != account["id"]
        or snapshot.get("repository") != selected.get("repository")
    ):
        raise ValueError(
            "Connection/repository/worker differs from the saved remote attempt. Restore its original selection before resuming."
        )
    if snapshot and snapshot.get("worker") != selected.get("worker"):
        from mission_control_next.github.worker import known_upgrade

        if not known_upgrade(selected["repository"]["full_name"], snapshot.get("worker"), selected.get("worker")):
            raise ValueError(
                "Worker differs from the saved attempt and is not a supported immutable-pin upgrade. No remote request was redirected."
            )
    return selected, client


def github_status(workspace: Path) -> dict[str, Any]:
    selected = load(workspace)["github"]
    if not selected or not selected["active"]:
        return {
            "connected": False,
            "state": "No GitHub connection selected.",
            "selection": selected,
            "usage_notice": USAGE_NOTICE,
        }
    client = None
    try:
        client = GitHubAccount(selected.get("config_dir"))
        binding, _ = github_binding(workspace, client=client)
        return {
            "connected": True,
            "selection": binding,
            "authenticated_identity": getattr(client, "last_identity", None),
            "usage_notice": USAGE_NOTICE,
        }
    except (ValueError, OSError) as error:
        return {
            "connected": False,
            "state": str(error),
            "selection": selected,
            "authenticated_identity": getattr(client, "last_identity", None),
            "usage_notice": USAGE_NOTICE,
        }


def github_login(workspace: Path) -> dict[str, Any]:
    selected = load(workspace)["github"]
    client = GitHubAccount(selected.get("config_dir") if selected else None)
    env = provider_environment()
    if client.config_dir:
        env["GH_CONFIG_DIR"] = client.config_dir
    result = subprocess.run(
        [
            cast(str, client.executable),  # Construction already checked that the CLI path exists.
            "auth",
            "login",
            "--hostname",
            "github.com",
            "--web",
            "--git-protocol",
            "https",
            "--skip-ssh-key",
        ],
        env=env,
        timeout=900,
    )
    if result.returncode:
        raise ValueError("Official GitHub sign-in was not confirmed.")
    return {
        "authenticated_identity": client.identity(),
        "selected": False,
        "next_action": "Connect explicitly with github-connect --user LOGIN, then select a private repository.",
    }
