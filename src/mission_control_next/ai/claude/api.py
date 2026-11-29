"""Supported Claude Messages API. No subscription tokens or inherited credentials.

Official API contract checked 2026-11-22: /v1/models, structured outputs and SSE.
Credentials are read only from an explicitly selected private file outside projects.
"""

from typing import Any, Callable, Iterator, Optional, Union, cast
from threading import Event

from copy import deepcopy
import json
import os
from pathlib import Path
import re
import socket
import time
from urllib import request, error
from uuid import uuid4

from mission_control_next.ai.shared.usage import claude_metering
from mission_control_next.storage import settings
from mission_control_next.storage.identities import identity, sha256
from mission_control_next.ai.shared.context_memory import request_bytes
from mission_control_next.ai.shared.process_io import MODEL_REQUEST_SECONDS

API = "https://api.anthropic.com/v1"
VERSION = "2026-10-21"
CLIENT = "Portsmith Claude Messages API v1"
MAX_OUTPUT = 16384


class ProviderError(ValueError):
    """Describe a Claude connection or request failure in terms the workspace can show."""

    def __init__(self, message: str, state: str = "unavailable") -> None:
        super().__init__(message)
        self.state = state


def credential(path: Union[str, Path], workspace: Path) -> tuple[str, str]:
    """Read a Claude API key and an identity for checking later credential changes."""
    if os.name == "nt":
        raise ValueError("Use the system credential store or Claude Code on Windows.")
    p = Path(path).expanduser()
    if not p.is_absolute() or any(x.is_symlink() for x in (p, *p.parents)):
        raise ValueError("Choose an absolute, unlinked private API-key file.")
    settings.credential_home(str(p.parent), workspace)
    stat = p.stat()
    if (
        not p.is_file()
        or stat.st_nlink != 1
        or stat.st_mode & 0o077
        or stat.st_uid != os.getuid()
        or not 8 <= stat.st_size <= 4096
    ):
        raise ValueError("The API-key file must be owned by you, private (0600), regular and at most 4 KiB.")
    raw = p.read_bytes()
    key = raw.decode().strip()
    if not re.fullmatch(r"[A-Za-z0-9_\-]{8,4096}", key):
        raise ValueError("The private file must contain only the Anthropic API key, with no JSON or shell assignment.")
    return key, sha256(raw)


def _open(path: str, key: str, body: Optional[bytes] = None, timeout: float = 10) -> Any:
    # Fixed HTTPS origin, no proxy credentials or redirects to another destination.
    class NoRedirect(request.HTTPRedirectHandler):
        def redirect_request(self, *args: Any, **kwargs: Any) -> None:
            return None

    opener = request.build_opener(request.ProxyHandler({}), NoRedirect())
    # An API key goes in x-api-key. "Authorization: Bearer" is for sign-in tokens, and a key sent
    # that way is refused, which Portsmith would then report as an expired connection.
    headers = {
        "x-api-key": key,
        "anthropic-version": VERSION,
        "Content-Type": "application/json",
        "Accept": "text/event-stream" if body else "application/json",
    }
    try:
        return opener.open(
            request.Request(API + path, data=body, headers=headers, method="POST" if body else "GET"), timeout=timeout
        )
    except error.HTTPError as e:
        code = e.code
        state = "expired" if code in (401, 403) else "rate_limited" if code == 429 else "unavailable"
        raise ProviderError(
            (
                "Claude authentication expired or is not authorized; reconnect your API account."
                if code in (401, 403)
                else (
                    "Claude rate limit reached; the saved attempt will not be retried."
                    if code == 429
                    else "Claude API request failed (HTTP " + str(code) + "); no retry or provider fallback."
                )
            ),
            state,
        ) from None
    except (OSError, error.URLError, socket.timeout):
        raise ProviderError(
            "Claude API could not be reached; check your connection. No request was retried.", "offline"
        ) from None


def inspect_key(path: Union[str, Path], workspace: Path, model: Optional[str] = None) -> dict[str, Any]:
    """Check a local Claude key and discover the models it can use."""
    key, digest = credential(path, workspace)
    return inspect_secret(key, digest, model)


def inspect_secret(key: str, digest: str, model: Optional[str] = None) -> dict[str, Any]:
    """Verify a Claude API key and identify the selected model's capabilities."""
    with _open("/models?limit=1000", key) as response:
        raw = response.read(262145)
    if len(raw) > 262144:
        raise ProviderError("Claude model capabilities exceeded the bounded readiness response.")
    try:
        value = json.loads(raw)
    except ValueError:
        raise ProviderError("Claude readiness returned invalid JSON.") from None
    if value.get("has_more"):
        raise ProviderError(
            "Claude model list is incomplete; choose a supported connection with a complete capability response."
        )
    models = [
        dict(
            id=m["id"],
            name=m.get("display_name", m["id"]),
            max_tokens=m.get("max_tokens"),
            capabilities=m.get("capabilities"),
        )
        for m in value.get("data", [])
        if isinstance(m, dict)
        and re.fullmatch(r"claude-[A-Za-z0-9._-]{1,100}", m.get("id", ""))
        and m.get("lifecycle", "active") == "active"
        and ((m.get("capabilities") or {}).get("structured_outputs") or {}).get("supported") is True
    ]
    if not models:
        raise ProviderError("This API account reports no active model with supported structured outputs.")
    chosen = next((m for m in models if m["id"] == model), None) if model else models[0]
    if not chosen:
        raise ProviderError(
            "The selected Claude model is unavailable or lacks the required structured-output capability."
        )
    return dict(
        ready=True,
        state="connected",
        model=chosen["id"],
        models=models,
        capabilities_sha256=identity(chosen),
        credential_digest=digest,
        checked_at=time.time(),
        billing="Anthropic API — billed to your API-key account",
        inference_verified=False,
    )


def vault() -> Any:
    """Use the host credential store for a Claude API key."""
    import sys

    if sys.platform == "darwin":
        from keyring.backends.macOS import Keyring

        return Keyring()
    if sys.platform == "win32":
        from keyring.backends.Windows import WinVaultKeyring

        return WinVaultKeyring()
    raise ValueError("Select the official Claude Code login on this host.")


def stored_credential(selected: Any, workspace: Path) -> tuple[str, str]:
    """Recover the key for the configured Claude API connection."""
    if selected.get("transport") != "system-vault":
        return credential(selected["credential_file"], workspace)
    try:
        key = vault().get_password("Mission Control / Anthropic", selected["id"])
    except Exception:
        raise ProviderError("Unlock the system credential store to check Claude.") from None
    if not key:
        raise ProviderError("The selected API credential is unavailable. Reconnect Claude.", "expired")
    return key, sha256(key.encode())


def select_api_key(workspace: Path, api_key: str, model: Optional[str], actor: str) -> dict[str, Any]:
    """Validate a Claude API key and save its connection after credential storage."""
    if not isinstance(api_key, str) or not re.fullmatch(r"[A-Za-z0-9_-]{8,4096}", api_key):
        raise ValueError("Enter an Anthropic API key.")
    if not isinstance(actor, str) or not actor.strip() or not model:
        raise ValueError("Choose the API model and confirm the billed account.")
    checked = inspect_secret(api_key, sha256(api_key.encode()), model)
    selection = dict(
        id=uuid4().hex,
        provider="claude",
        active=True,
        transport="system-vault",
        model=checked["model"],
        client=CLIENT,
        auth_method="Anthropic API key",
        actor=actor,
        capabilities_sha256=checked["capabilities_sha256"],
        credential_digest=checked["credential_digest"],
    )
    try:
        store = vault()
        store.set_password("Mission Control / Anthropic", selection["id"], api_key)
    except Exception:
        raise ValueError("System credential storage is unavailable. Unlock it or choose Claude Code.") from None
    try:
        config = settings.load(workspace)
        config.update(claude=selection, comparison_enabled=False)
        settings.save(workspace, config)
    except Exception:
        store.delete_password("Mission Control / Anthropic", selection["id"])
        raise
    return dict(provider="claude", ready=True, connected=True, state="connected", model=selection["model"])


def check(workspace: Path, credential_file: Optional[str] = None, model: Optional[str] = None) -> dict[str, Any]:
    """Report whether the selected Claude connection and model are ready."""
    selected = settings.load(workspace).get("claude")
    if not credential_file and selected and selected.get("active") and selected.get("transport") == "official-cli":
        from mission_control_next.ai.claude import cli as claude_code

        return claude_code.check(selected)
    if not credential_file and (not selected or not selected.get("active")):
        return dict(
            provider="claude",
            ready=False,
            connected=False,
            state="disconnected",
            message="Connect your Anthropic API account to compare providers.",
            inference_verified=False,
        )
    model = model or (selected.get("model") if selected else None)
    if not credential_file and (
        not selected.get("id")
        or not selected.get("credential_digest")
        or (selected.get("transport") != "system-vault" and not selected.get("credential_file"))
    ):
        return dict(
            provider="claude",
            ready=False,
            connected=False,
            state="disconnected",
            message="The saved Claude connection is incomplete. Reconnect in Settings.",
            inference_verified=False,
        )
    try:
        if not credential_file and selected.get("transport") == "system-vault":
            value = inspect_secret(*stored_credential(selected, workspace), model)
        else:
            value = inspect_key(credential_file or selected["credential_file"], workspace, model)
        if not credential_file and value["credential_digest"] != selected["credential_digest"]:
            raise ProviderError(
                "The selected API-key file changed. Reconnect explicitly; no account was substituted.", "disconnected"
            )
        value.pop("credential_digest")
        return dict(
            value,
            provider="claude",
            connected=True,
            connection_id=selected["id"] if not credential_file and selected else None,
            message="API authentication and model capability checked. Live model integration remains unverified.",
        )
    except (OSError, ValueError) as e:
        return dict(
            provider="claude",
            ready=False,
            connected=False,
            state=getattr(e, "state", "unavailable"),
            message=str(e) if isinstance(e, ValueError) else "The private API-key file could not be read.",
            inference_verified=False,
        )


def connect(workspace: Path, credential_file: Any, model: Optional[str], actor: str) -> dict[str, Any]:
    """Register a selected Claude credential and model for later use."""
    if not isinstance(actor, str) or not actor.strip():
        raise ValueError("Identify who is selecting this Claude connection.")
    if not isinstance(model, str) or not model.strip():
        raise ValueError("Select an actual supported model returned by the readiness check.")
    checked = inspect_key(credential_file, workspace, model)
    config = settings.load(workspace)
    config["claude"] = dict(
        id=uuid4().hex,
        provider="claude",
        active=True,
        credential_file=str(Path(credential_file).expanduser().resolve()),
        credential_digest=checked["credential_digest"],
        model=checked["model"],
        client=CLIENT,
        auth_method="Anthropic API key",
        actor=actor.strip(),
        capabilities_sha256=checked["capabilities_sha256"],
    )
    # Connection and layout preference are separate. Connecting never enables work.
    config["comparison_enabled"] = False
    settings.save(workspace, config)
    return dict(
        connected=True,
        state="connected_but_off",
        selection=binding(workspace, refresh=False),
        inference_verified=False,
        comparison_enabled=False,
    )


def binding(workspace: Path, refresh: bool = True) -> dict[str, Any]:
    """Return the Claude account and model identity that an approval can bind to."""
    selected = settings.load(workspace).get("claude")
    if not selected or not selected.get("active"):
        raise ProviderError("Connect your Anthropic API account first.", "disconnected")
    if refresh:
        status = check(workspace)
        if not status.get("ready"):
            raise ProviderError(
                status.get("message") or "Claude is not ready. Check the Claude connection, then try again.",
                status.get("state") or "unavailable",
            )
    return {k: selected[k] for k in ("id", "provider", "model", "client", "auth_method", "capabilities_sha256")}


def require(workspace: Path, snapshot: Any) -> tuple[dict[str, Any], str]:
    """Require the active Claude connection to match the one that was approved."""
    current = binding(workspace)
    if current != snapshot:
        raise ProviderError(
            "This request belongs to another Claude selection. Restore it or prepare a new comparison; no request was redirected.",
            "disconnected",
        )
    selected = settings.load(workspace)["claude"]
    key, digest = stored_credential(selected, workspace)
    if digest != selected["credential_digest"]:
        raise ProviderError("Claude credentials changed; reconnect explicitly.", "disconnected")
    return current, key


def envelope(document: Any, instructions: str, schema: dict[str, Any], model: str) -> tuple[dict[str, Any], bytes]:
    """Prepare the exact Claude API message for an approved model request."""
    body: dict[str, Any] = dict(
        model=model,
        max_tokens=MAX_OUTPUT,
        system=instructions,
        messages=[dict(role="user", content=request_bytes(document).decode())],
        stream=True,
        output_config=dict(format=dict(type="json_schema", schema=deepcopy(schema))),
    )
    effort = document.get("context", {}).get("reasoning_effort")
    if effort:
        body["output_config"]["effort"] = effort
    raw = json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode()
    if len(raw) > 524288:
        raise ValueError("The complete Claude request exceeds 512 KiB; no source was truncated.")
    return body, raw


def stream_lines(
    key: str,
    raw: bytes,
    cancel: Optional[Event],
    progress: Optional[Callable[..., None]],
    repair: Any,
    on_request_id: Optional[Callable[[str], None]] = None,
) -> Iterator[bytes]:
    """Keep collecting the original SSE response while the UI can cancel or reopen."""
    import queue
    import threading

    packets: queue.Queue[Union[bytes, tuple[str, str], Exception, None]] = queue.Queue(maxsize=16)
    done = threading.Event()

    def put(value: Any) -> None:
        while not done.is_set():
            try:
                packets.put(value, timeout=0.25)
                return
            except queue.Full:
                continue

    def receive() -> None:
        try:
            with _open("/messages", key, raw, timeout=900 if repair else 180) as response:
                headers = getattr(response, "headers", {})
                request_id = headers.get("request-id")
                if (
                    on_request_id
                    and isinstance(request_id, str)
                    and re.fullmatch(r"[A-Za-z0-9_.:-]{1,200}", request_id)
                ):
                    put(("request-id", request_id))
                while not done.is_set():
                    line = response.readline(262145)
                    if not line:
                        break
                    put(line)
        except Exception as exc:
            put(exc)
        finally:
            put(None)

    if cancel and cancel.is_set():
        raise ProviderError("The operator canceled the Claude API request.", "canceled")
    reader = threading.Thread(target=receive, daemon=True)
    reader.start()
    last_probe = time.monotonic()
    try:
        while True:
            canceled = cancel and cancel.is_set()
            if canceled:
                # Retain metering already received before cancellation, then close the original stream.
                done.set()
            try:
                packet = packets.get_nowait() if canceled else packets.get(timeout=0.4)
            except queue.Empty:
                if canceled:
                    raise ProviderError("The operator canceled the Claude API request.", "canceled") from None
                if time.monotonic() - last_probe >= 30:
                    if not reader.is_alive():
                        raise ProviderError("The original Claude response stream closed.", "connection_lost") from None
                    if progress:
                        progress("Awaiting Claude stream status. The original connection is still open.")
                    last_probe = time.monotonic()
                continue
            if packet is None:
                if canceled:
                    raise ProviderError("The operator canceled the Claude API request.", "canceled")
                return
            if isinstance(packet, (TimeoutError, socket.timeout)):
                raise ProviderError(
                    "Claude stopped sending data. Check the saved request in Run history.", "connection_lost"
                ) from None
            if isinstance(packet, Exception):
                raise packet
            last_probe = time.monotonic()
            if isinstance(packet, tuple):
                cast(Callable[[str], None], on_request_id)(packet[1])
                continue
            yield packet
    finally:
        done.set()


def complete(
    workspace: Path,
    document: Any,
    *,
    instructions: str,
    response_schema: dict[str, Any],
    prompt_version: str,
    cancel: Optional[Event] = None,
    progress: Optional[Callable[..., None]] = None,
) -> tuple[Any, dict[str, Any]]:
    """Send the bound request to Claude and capture its response and usage evidence."""
    if document["codex_connection"].get("client") == "Anthropic Claude Code":
        from mission_control_next.ai.claude import cli as claude_code

        return claude_code.complete(
            workspace,
            document,
            instructions=instructions,
            response_schema=response_schema,
            prompt_version=prompt_version,
            cancel=cancel,
            progress=progress,
        )
    selected, key = require(workspace, document["codex_connection"])
    model = document.get("context", {}).get("model") or selected["model"]
    body, raw = envelope(document, instructions, response_schema, model)
    started = time.monotonic()
    events = []
    text = []
    usage = {}
    actual_model = None
    stop = None
    ended = False
    total = 0
    scope = document.get("journey_id") or document.get("context", {}).get("journey_id")
    meter = progress if scope else None
    final_usage = False
    rejected = None
    reasoning_blocks = set()

    def record_id(identifier: str) -> None:
        cast(Callable[..., None], meter)("Claude accepted the API request", provider_request_id=identifier)

    for line in stream_lines(key, raw, cancel, progress, "repair" in prompt_version, record_id if meter else None):
        if "repair" not in prompt_version and time.monotonic() - started > MODEL_REQUEST_SECONDS:
            raise ProviderError("Claude response exceeded the operation time limit.", "stale")
        total += len(line)
        if total > 524288 or len(line) > 262144:
            raise ProviderError(
                "Claude application stream limit (524288 total or 262144 per event) exceeded at "
                + str(total)
                + " bytes.",
                "output_limit",
            )
        if not line.startswith(b"data:"):
            continue
        try:
            event = json.loads(line[5:])
        except ValueError:
            rejected = rejected or "Claude stream contained invalid JSON."
            continue
        if not isinstance(event, dict):
            rejected = rejected or "Claude stream contained an invalid event."
            continue
        kind = event.get("type")
        index = event.get("index")
        if kind == "message_start":
            message = event.get("message", {})
            actual_model = message.get("model")
            usage.update(claude_metering(message.get("usage")))
            if meter:
                meter(
                    "Claude acknowledged this message",
                    reported_model=actual_model,
                    model_source="Claude message_start",
                    turn_id=message.get("id"),
                    usage=dict(usage),
                    usage_complete=False,
                )
            if any(not isinstance(block, dict) or block.get("type") != "text" for block in message.get("content", [])):
                rejected = "Claude returned an unsupported content/tool block."
        elif kind == "message_delta":
            counts = claude_metering(event.get("usage"))
            usage.update(counts)
            stop = event.get("delta", {}).get("stop_reason") or stop
            if counts:
                final_usage = bool(stop and "output_tokens" in counts)
                if meter:
                    meter("Claude reported message usage", usage=dict(usage), usage_complete=final_usage)
        elif kind == "message_stop":
            ended = True
        elif kind == "error":
            raise ProviderError(
                rejected or "Claude reported a stream error; the original attempt was preserved.",
                "invalid_output" if rejected else "failed",
            )
        # Once content is rejected, only consume accounting on the same bounded stream.
        # No rejected block enters the proposal, event archive or tool execution.
        if rejected:
            continue
        if kind == "content_block_start":
            block = event.get("content_block", {})
            if block.get("type") in ("thinking", "redacted_thinking"):
                reasoning_blocks.add(index)
                continue
            if block.get("type") != "text":
                rejected = "Claude returned an unsupported content/tool block. Request a new text proposal."
                continue
            text.append(block.get("text", ""))
        if index in reasoning_blocks:
            if kind == "content_block_delta" and event.get("delta", {}).get("type") in (
                "thinking_delta",
                "signature_delta",
            ):
                continue
            if kind == "content_block_stop":
                reasoning_blocks.remove(index)
                continue
            rejected = "Claude returned an unexpected reasoning stream event."
            continue
        if kind == "content_block_delta":
            delta = event.get("delta", {})
            if delta.get("type") != "text_delta":
                rejected = "Claude attempted an unsupported stream/tool delta; advice rejected."
                continue
            text.append(delta.get("text", ""))
        events.append(event)
        if progress:
            progress("Receiving response")
    if rejected:
        raise ProviderError(rejected, "invalid_output")
    if actual_model != model and not document.get("journey_id"):
        raise ProviderError("Claude reported a different model than the reviewed selection.")
    if not ended or stop != "end_turn":
        raise ProviderError(
            "Claude stream closed before message_stop." if not ended else "Claude stopped with " + str(stop) + ".",
            "connection_lost" if not ended else "provider_incomplete",
        )
    reply = "".join(text)
    event_text = "".join(json.dumps(e, ensure_ascii=False) + "\n" for e in events)
    metadata = dict(
        provider="claude",
        model=actual_model,
        requested_model=model,
        reported_model=actual_model,
        client=CLIENT,
        prompt_version=prompt_version,
        raw_reply=reply,
        raw_events=event_text,
        events_sha256=sha256(event_text.encode()),
        schema_sha256=identity(response_schema),
        tools="disabled",
        connection=selected,
        usage=claude_metering(usage),
        usage_complete=final_usage,
        elapsed_seconds=time.monotonic() - started,
        request_settings=dict(
            max_output_tokens=MAX_OUTPUT,
            stream=True,
            structured_output=True,
            reasoning_effort=body["output_config"].get("effort", "Provider default"),
            reasoning=body["output_config"].get("effort", "Provider default; not equivalent to Codex medium reasoning"),
        ),
        invocation=dict(
            endpoint=API + "/messages",
            api_version=VERSION,
            stdin_sha256=sha256(request_bytes(document)),
            transport_body_sha256=sha256(raw),
            instructions_sha256=sha256(instructions.encode()),
            transport_body=body,
            sandbox="No tools; source-bound proposal only",
        ),
    )
    try:
        return json.loads(reply), metadata
    except ValueError:
        raise ProviderError(
            "Claude returned unreadable proposal JSON. Request a new proposal.", "invalid_output"
        ) from None
