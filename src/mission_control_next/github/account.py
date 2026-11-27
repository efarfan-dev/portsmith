"""Explicit GitHub authentication; never switch accounts automatically."""

import json
import re
import shutil
import shlex
import subprocess
from uuid import uuid4
from mission_control_next.storage.identities import encoded
from mission_control_next.workflow.process_io import capture
from mission_control_next.workflow.process_io import provider_environment
from mission_control_next.storage.settings import load
from mission_control_next.storage.settings import save
from mission_control_next.storage.settings import credential_home
from mission_control_next.storage.identities import sha256

USAGE_NOTICE = "GitHub execution usage follows the selected repository owner and their GitHub plan, policies and spending limits. This application does not change billing or promise free/unlimited usage."


class GitHubOperationError(ValueError):
    """Classified CLI failure; never expose raw diagnostics or token output."""

    def __init__(self, args, code, diagnostic):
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
        reason = {
            "401": "sign-in expired or was revoked",
            "403": "required permissions or repository policy denied access",
            "404": "selected repository or resource is unavailable or hidden by permissions",
        }.get(status)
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
                reason = "network connection failed"
            elif any(x in lower for x in (b"certificate", b"tls handshake")):
                reason = "TLS connection validation failed"
            elif b"cache" in lower:
                reason = "local CLI cache could not be used"
            else:
                reason = "CLI operation stopped without a classified HTTP response"
        self.stage, self.exit_code, self.http_status = stage, code, status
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


def signin_instructions(workspace):
    selected = load(workspace)["github"]
    directory = selected.get("config_dir") if selected else None
    prefix = "GH_CONFIG_DIR=" + shlex.quote(str(credential_home(directory, workspace))) + " " if directory else ""
    return dict(command=prefix + "gh auth login --hostname github.com --web --git-protocol https --skip-ssh-key")


class GitHubAccount:
    def __init__(self, config_dir=None):
        self.executable = shutil.which("gh")
        self.config_dir = config_dir
        self._token = None
        if not self.executable:
            raise ValueError("GitHub CLI is unavailable; local inspection remains available.")

    def command(self, args, *, data=None, limit=8 * 1048576):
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

    def pin(self, login):
        # Read credentials through the official CLI.
        # Keep tokens in memory and the child environment only.
        token = (
            self.command(["auth", "token", "--hostname", "github.com", "--user", login], limit=8192).decode().strip()
        )
        if not token or "\n" in token:
            raise ValueError("The selected GitHub account has no supported CLI credential.")
        self._token = token

    def api(self, route, data=None, *, method=None, raw=False, limit=8 * 1048576):
        args = ["api", "--hostname", "github.com", route]
        if method or data is not None:
            args += ["--method", method or "POST"]
        if data is not None:
            args += ["--input", "-"]
        result = self.command(args, data=data, limit=limit)
        return result if raw else json.loads(result)

    def identity(self):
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


def connect_github(workspace, expected_user, config_dir=None, client=None):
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


def github_binding(workspace, snapshot=None, *, client=None):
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


def github_status(workspace):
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


def github_login(workspace):
    selected = load(workspace)["github"]
    client = GitHubAccount(selected.get("config_dir") if selected else None)
    env = provider_environment()
    if client.config_dir:
        env["GH_CONFIG_DIR"] = client.config_dir
    result = subprocess.run(
        [
            client.executable,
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
