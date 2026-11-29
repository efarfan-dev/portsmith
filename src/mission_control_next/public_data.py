"""Explicit external account contracts; private bindings remain in services/storage.

Account fingerprints identify a saved selection. They are not credentials, and
neither they nor credential locations belong in browser/provider/export payloads.
"""

from typing import Any, Iterator
from pathlib import Path
from typing import List, Optional, Literal
from pydantic import BaseModel, ConfigDict, Field


class PublicModel(BaseModel):
    """Defines the fields a service may include when it exposes account information."""

    model_config = ConfigDict(extra="ignore")


class PublicRepository(PublicModel):
    """Carries the repository identity and helper status safe for the browser."""

    full_name: str
    private: bool
    owner: str
    worker_installed: bool = False


class PublicConnection(PublicModel):
    """Carries the selected provider's public account, model, and readiness."""

    provider: Literal["codex", "github", "claude"]
    selected: bool = False
    identity: Optional[str] = None
    authentication: Optional[str] = None
    state: str = "disconnected"
    connected: bool = False
    ready: bool = False
    message: str = ""
    model: Optional[str] = None
    actions: List[str] = Field(default_factory=list)
    models: List[dict] = Field(default_factory=list)
    inference_verified: bool = False


class PublicSettings(PublicModel):
    """Carries the connection and comparison choices the settings page may show."""

    codex: PublicConnection
    github: PublicConnection
    claude: PublicConnection
    repository: Optional[PublicRepository] = None
    comparison_enabled: bool = False


def repository(selected: Any) -> Any:
    """Extract the selected repository fields the browser is allowed to display."""
    repo = (selected or {}).get("repository")
    if not repo:
        return None
    owner = repo.get("owner") or ""
    return PublicRepository(
        full_name=repo["full_name"],
        private=bool(repo.get("private")),
        owner=owner.get("login", "") if isinstance(owner, dict) else owner,
        worker_installed=bool(selected.get("worker") or repo.get("worker_installed")),
    ).model_dump()


def connection(provider: Any, value: Any = None, selected: Any = None, *, checked: Any = True) -> Any:
    """Project a provider's private state into the browser's public connection view."""
    value = value or {}
    selected = selected if selected is not None else value.get("selection")
    active = bool(selected and selected.get("active"))
    account = (selected or {}).get("account") or {}
    identity = (
        account.get("email")
        if provider == "codex"
        else (
            account.get("login")
            if provider == "github"
            else (account.get("email") or "Anthropic API account") if active else None
        )
    )
    auth = (
        (
            "ChatGPT"
            if account.get("type") == "chatgpt"
            else "OpenAI API key" if account.get("type") == "apiKey" else None
        )
        if provider == "codex"
        else (
            "GitHub CLI"
            if provider == "github" and active
            else (selected.get("auth_method") or "Anthropic API key") if provider == "claude" and active else None
        )
    )
    connected = bool(checked and value.get("connected"))
    state = (
        "connected"
        if connected
        else "selected" if active and not checked else "disconnected" if not active else "unavailable"
    )
    raw = str(value.get("state") or "").lower()
    if active and checked and not connected:
        if value.get("authenticated") is False or "signed out" in raw or raw == "signed_out":
            state = "signed_out"
        elif raw == "expired" or "expired or revoked" in raw:
            state = "expired"
        elif "account changed" in raw or "differs from" in raw:
            state = "changed"
        elif raw in ("offline", "rate_limited", "client_changed"):
            state = raw
    messages = dict(
        connected=(
            "Connection verified. Model access remains unverified."
            if provider != "github"
            else "Account and selected identity verified."
        ),
        client_changed="Review the installed Claude Code version and select your account again.",
        selected="Account selected; connection has not been checked.",
        disconnected="No active account connection.",
        signed_out="Sign in to the selected account.",
        expired="Sign-in expired or was revoked. Reconnect the selected account.",
        changed="The signed-in identity differs from the saved selection. Reconnect explicitly.",
        unavailable="Connection status is unavailable. Your selected account is retained.",
        offline="Provider could not be reached. Your selection is retained.",
        rate_limited="Provider rate limit reached. No retry was started.",
    )
    observed = bool(connected and value.get("inference_verified"))
    if observed:
        messages["connected"] = "Connection verified. A completed proposal used this account and model."
    return PublicConnection(
        provider=provider,
        selected=active,
        identity=identity,
        authentication=auth,
        inference_verified=observed,
        state=state,
        connected=connected,
        ready=bool(connected and (value.get("ready", True))),
        message=messages[state],
        model=value.get("model") or (selected or {}).get("model"),
        models=[
            {"id": m["id"], "name": m.get("name", m["id"])}
            for m in value.get("models", [])
            if isinstance(m, dict) and isinstance(m.get("id"), str)
        ],
        actions=(["check", "change", "disconnect"] if active else ["connect"]),
    ).model_dump()


def settings(value: Any) -> Any:
    """Expose saved account choices before the user asks for a fresh connection check."""
    return PublicSettings(
        **{p: connection(p, selected=value.get(p), checked=False) for p in ("codex", "github", "claude")},
        repository=repository(value.get("github")),
        comparison_enabled=bool(value.get("comparison_enabled")),
    ).model_dump()


PRIVATE = frozenset(
    (
        "account_key",
        "home",
        "config_dir",
        "executable_path",
        "credential_file",
        "credential_digest",
        "access_token",
        "refresh_token",
        "id_token",
        "accessToken",
        "refreshToken",
        "idToken",
        "api_key",
        "password",
        "raw_authentication",
        "codex_signin",
        "token",
    )
)
CONNECTION_FIELDS = frozenset(
    (
        "codex_connection",
        "connection",
        "connections",
        "selection",
        "authenticated_identity",
        "execution_binding",
        "binding",
    )
)
SOURCE_DATA = frozenset(
    (
        "source_files",
        "source_sha256",
        "generated_files",
        "generated_execution_files",
        "opaque_files",
        "response_schema",
        "content",
        "original",
        "diff",
        "english_text",
    )
)


def binding(value: Any) -> Any:
    """Only attribution needed by source/execution reviews; never a raw account."""
    if not isinstance(value, dict):
        return None
    account = value.get("account") or {}
    provider = value.get("provider") or ("github" if "repository" in value or "config_dir" in value else "codex")
    result = {"provider": provider}
    if value.get("model"):
        result["model"] = value["model"]
    if value.get("client"):
        result["client"] = value["client"]
    if value.get("identity"):
        result["identity"] = value["identity"]
    elif account.get("login"):
        result["identity"] = account["login"]
    elif account.get("email"):
        result["identity"] = account["email"]
    repo = repository(value)
    if repo:
        result["repository"] = repo
    return result


def external(value: Any) -> Any:
    """Defense across nested journal projections, diagnostics and reports."""
    if isinstance(value, (list, tuple)):
        return [external(item) for item in value]
    if not isinstance(value, dict):
        return value
    if "account_key" in value or "config_dir" in value or ("home" in value and "account" in value):
        return binding(value)
    result = {}
    for key, item in value.items():
        if key in SOURCE_DATA:
            result[key] = item
            continue
        if key in PRIVATE:
            continue
        if key == "connections" and isinstance(item, dict):
            result[key] = {p: binding(item[p]) for p in ("codex", "github", "claude") if item.get(p)}
        elif (
            key == "selection"
            and value.get("prompt_version") == "guided-explanation-v2"
            and isinstance(item, dict)
            and set(item) == {"kind", "record", "index"}
            and item["kind"] in ("stage", "hunk", "output")
            and type(item["index"]) is int
            and isinstance(item["record"], str)
            and len(item["record"]) == 32
            and all(c in "0123456789abcdef" for c in item["record"])
        ):
            # Older saved questions used this field for an evidence pointer.
            # Keep their wire serialization frozen while showing the actual pointer.
            result[key] = dict(item)
        elif key in CONNECTION_FIELDS:
            result[key] = binding(item)
        elif key == "account":
            # A safe display identity is a string, never the authentication object.
            result["identity"] = item.get("email") or item.get("login") if isinstance(item, dict) else None
        else:
            result[key] = external(item)
    return result


def provider_payload(value: dict) -> dict:
    """Provider context needs evidence, never account identity or bindings."""

    def private(data: Any) -> Iterator[Any]:
        if isinstance(data, dict):
            for k, v in data.items():
                if k in SOURCE_DATA:
                    continue
                if k in PRIVATE and isinstance(v, str) and v:
                    yield v
                else:
                    yield from private(v)
        elif isinstance(data, list):
            for v in data:
                yield from private(v)

    secrets = sorted(set(private(value)), key=len, reverse=True)

    def project(data: Any) -> Any:
        if isinstance(data, list):
            return [project(v) for v in data]
        if isinstance(data, dict):
            return {
                k: v if k in SOURCE_DATA else project(v)
                for k, v in data.items()
                if k not in PRIVATE | CONNECTION_FIELDS | {"account"}
            }
        if isinstance(data, str):
            for secret in secrets:
                data = data.replace(secret, "[private connection data]")
        return data

    return project(value)


def safe_message(message: Any, workspace: Optional[Path] = None) -> Any:
    """Never expose selected private paths/fingerprints through exception text."""
    import re

    text = str(message)
    if workspace is not None:
        from mission_control_next.storage.settings import load

        try:

            def values(value: Any) -> Iterator[Any]:
                if isinstance(value, dict):
                    for k, v in value.items():
                        if k in PRIVATE and isinstance(v, str) and v:
                            yield v
                        else:
                            yield from values(v)
                elif isinstance(value, list):
                    for v in value:
                        yield from values(v)

            for secret in sorted(set(values(load(workspace))), key=len, reverse=True):
                text = text.replace(secret, "[private connection data]")
        except (OSError, ValueError):
            pass
    return re.sub(
        r"(?i)(bearer\s+|(?:access_token|refresh_token|password|api_key)\s*[=:]\s*)[^\s,;]+", r"\1[redacted]", text
    )[:4096]


def response(value: Any, workspace: Any) -> Any:
    """Redact known private connection values in legacy diagnostics as well."""

    def private_values(data: Any) -> Iterator[Any]:
        if isinstance(data, dict):
            for k, v in data.items():
                if k in SOURCE_DATA:
                    continue
                if k in PRIVATE and isinstance(v, str) and v:
                    yield v
                else:
                    yield from private_values(v)
        elif isinstance(data, list):
            for v in data:
                yield from private_values(v)

    from mission_control_next.storage.settings import load

    try:
        secrets = set(private_values(load(workspace)))
    except (OSError, ValueError):
        secrets = set()
    secrets.update(private_values(value))
    ordered = sorted(secrets, key=len, reverse=True)

    def scrub(data: Any) -> Any:
        if isinstance(data, str):
            for secret in ordered:
                data = data.replace(secret, "[private connection data]")
            return data
        if isinstance(data, list):
            return [scrub(v) for v in data]
        if isinstance(data, dict):
            return {k: v if k in SOURCE_DATA else scrub(v) for k, v in data.items()}
        return data

    return scrub(external(value))
