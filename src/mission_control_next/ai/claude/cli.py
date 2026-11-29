"""Run the official Claude Code program. Its own login owns all credentials."""

from typing import Any
from pathlib import Path
import json
import re
import shutil
import tempfile
import time
from uuid import uuid4

from mission_control_next.ai.shared.context_memory import request_bytes
from mission_control_next.ai.shared.usage import amount, claude_metering
from mission_control_next.storage import settings
from mission_control_next.storage.identities import identity, sha256
from mission_control_next.ai.shared.process_io import MODEL_REQUEST_SECONDS, capture, provider_environment

CLIENT = "Anthropic Claude Code"
MODEL = "claude-sonnet-5-5"
FLAGS = (
    "--tools",
    "--strict-mcp-config",
    "--setting-sources",
    "--disable-slash-commands",
    "--no-session-persistence",
    "--system-prompt",
    "--permission-mode",
    "--max-budget-usd",
)
SETTINGS = '{"disableAllHooks":true,"autoMemoryEnabled":false,"disableAutomaticUpdates":true}'


def environment(directory: Any = None) -> Any:
    """Set the Claude Code environment for the workspace's selected login directory."""
    env = provider_environment()
    env.update(
        CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC="1",
        CLAUDE_CODE_DISABLE_AUTO_MEMORY="1",
        CLAUDE_CODE_DISABLE_CLAUDE_MDS="1",
        DISABLE_AUTOUPDATER="1",
    )
    if directory:
        env["CLAUDE_CONFIG_DIR"] = str(directory)
    return env


def executable() -> Any:
    """Find the official Claude Code command needed for sign-in and requests."""
    binary = shutil.which("claude")
    if not binary:
        raise ValueError("Install Claude Code from Anthropic, then check again.")
    return binary


def discover(directory: Any = None, binary: Any = None) -> Any:
    """Read the Claude Code login identity and capabilities without inference."""
    binary = binary or executable()
    env = environment(directory)
    with tempfile.TemporaryDirectory(prefix="mc-claude-status-") as empty:

        def local(args: Any, limit: Any) -> Any:
            code, raw, _ = capture([binary, *args], env=env, cwd=empty, seconds=12, limit=limit)
            return code, raw

        code, raw = local(["auth", "status"], 32768)
        try:
            auth = json.loads(raw)
        except ValueError:
            auth = {}
        if code or auth.get("loggedIn") is not True:
            return {"authenticated": False, "state": "signed_out"}
        code, version = local(["--version"], 4096)
        help_code, flags = local(["--help"], 131072)
    if code or help_code or not all(flag.encode() in flags for flag in FLAGS):
        raise ValueError("Update Claude Code to a version with bounded print mode and tool controls.")
    # Display identity and organization come only from the official status command.
    email = auth.get("email")
    if not isinstance(email, str) or not email or len(email) > 320 or not auth.get("orgId"):
        raise ValueError(
            "This Claude Code login does not expose a verifiable account and organization. Select an identified login or an API connection."
        )
    account = {k: auth.get(k) for k in ("email", "orgId", "authMethod", "apiProvider")}
    return dict(
        authenticated=True,
        identity=email,
        account_key=identity(account),
        authentication=str(auth.get("authMethod") or "Claude Code"),
        version=version.decode().strip(),
        model=MODEL,
        subscription=auth.get("subscriptionType"),
    )


def preview(workspace: Path, directory: Any = None) -> Any:
    """Expose the login details an owner needs before selecting a Claude Code account."""
    result = discover(directory)
    return {
        k: result[k]
        for k in ("authenticated", "state", "identity", "authentication", "model", "version", "subscription")
        if k in result
    }


def connect(
    workspace: Path, expected_identity: Any, actor: Any, directory: Any = None, expected_version: Any = None
) -> Any:
    """Select the Claude Code credentials and verify the recorded account identity."""
    if not isinstance(actor, str) or not actor.strip():
        raise ValueError("Identify who is selecting this connection.")
    binary = executable()
    current = discover(directory, binary)
    if expected_version is not None and current.get("version") != expected_version:
        raise ValueError("The installed client changed during selection. Check the client again.")
    if not current["authenticated"] or current["identity"] != expected_identity:
        raise ValueError("Claude Code sign-in changed. Check the account before selecting it.")
    config = settings.load(workspace)
    old = config.get("claude") or {}
    same = old.get("account_key") == current["account_key"] and old.get("config_dir") == directory
    config["claude"] = dict(
        id=old["id"] if same else uuid4().hex,
        active=True,
        provider="claude",
        transport="official-cli",
        client=CLIENT,
        model=MODEL,
        account_key=current["account_key"],
        executable_path=binary,
        client_version=current["version"],
        account=dict(email=current["identity"]),
        config_dir=directory,
        auth_method=CLIENT + " · " + current["authentication"],
        actor=actor.strip(),
        capabilities_sha256=identity({"flags": FLAGS, "version": current["version"], "model": MODEL}),
    )
    config["comparison_enabled"] = False
    settings.save(workspace, config)
    return dict(provider="claude", connected=True, ready=True, model=MODEL, inference_verified=False)


def check(selected: Any) -> Any:
    """Report whether the selected Claude Code login is still usable."""
    try:
        current = discover(selected.get("config_dir"), selected.get("executable_path"))
        if not current["authenticated"]:
            return dict(
                connected=False,
                ready=False,
                authenticated=False,
                state="signed_out",
                message="Claude Code is signed out on this computer. Sign in to Claude Code again, then check the Claude connection.",
            )
        if current["account_key"] != selected["account_key"]:
            return dict(
                connected=False,
                ready=False,
                state="Account changed",
                message="Restore or select the signed-in Claude account.",
            )
        capabilities = identity({"flags": FLAGS, "version": current["version"], "model": selected["model"]})
        if capabilities != selected["capabilities_sha256"]:
            return dict(
                connected=False,
                ready=False,
                state="client_changed",
                message="Review the installed Claude Code version to keep using this account.",
            )
        return dict(
            provider="claude",
            connected=True,
            ready=True,
            state="connected",
            model=selected["model"],
            inference_verified=False,
            message="Claude Code sign-in and local controls checked.",
        )
    except (ValueError, OSError) as error:
        return dict(connected=False, ready=False, state="unavailable", message=str(error))


def parse_result(raw: Any, model: Any, *, allow_substitution: Any = False) -> tuple:
    """Recover the structured answer and usage from a Claude Code response stream."""
    messages = [json.loads(line) for line in raw.splitlines() if line.strip()]
    if not messages or not all(isinstance(event, dict) for event in messages):
        raise ValueError("Claude Code returned an invalid event stream.")
    init: Any = next((e for e in messages if e.get("type") == "system" and e.get("subtype") == "init"), {})
    if init.get("model") != model or init.get("tools") != [] or init.get("mcp_servers"):
        raise ValueError("Claude Code reported a different model or enabled tools. Review the connection.")
    for event in messages:
        if event.get("type") == "assistant":
            m = event.get("message", {})
            if (not allow_substitution and m.get("model") != model) or any(
                b.get("type") not in ("text", "thinking", "redacted_thinking") for b in m.get("content", [])
            ):
                raise ValueError("Claude Code returned output outside the selected model and tool scope.")
    end = messages[-1]
    if end.get("type") != "result" or end.get("subtype") != "success" or end.get("is_error"):
        raise ValueError("Claude Code did not finish the reviewed request.")
    reply, raw_reply = _the_one_answer(end.get("result", "").strip())
    if not isinstance(reply, dict):
        raise ValueError("Claude Code returned an incomplete structured response.")
    return reply, raw_reply, claude_metering(end.get("usage"))


def _the_one_answer(text: str) -> tuple:
    """The JSON answer in Claude's final text, and the exact characters it was read from.

    Claude is asked for JSON only, and usually sends just that. Asked to revise after a person's
    feedback it may answer the person first ("Understood, here is the narrower change:") and then
    give the JSON, often inside a code fence. That is still one answer, so it is read: either the
    single fenced block, or everything from the first "{" to the last "}". Two fenced blocks, or
    anything that is not valid JSON, is refused as before. Reading the answer here decides nothing
    about it: every rule a proposal must pass is checked afterwards, exactly as for a bare answer.
    """
    try:
        return json.loads(text), text
    except json.JSONDecodeError as unreadable:
        fenced = re.findall(r"```(?:json)?[ \t]*\n(.*?)\n```", text, re.DOTALL)
        if len(fenced) == 1:
            inside = fenced[0]
        elif not fenced and "{" in text and "}" in text:
            inside = text[text.index("{") : text.rindex("}") + 1]
        else:
            raise unreadable
        try:
            return json.loads(inside), inside
        except json.JSONDecodeError:
            raise unreadable from None


class StreamMeter:
    """Read only metering from complete JSONL records, independently of output validation."""

    def __init__(self, progress: Any) -> None:
        self.progress = progress
        self.pending = bytearray()
        self.messages: dict[Any, Any] = {}
        self.models: set[Any] = set()
        self.final = False
        self.usage: dict[Any, Any] = {}

    def feed(self, chunk: bytes) -> None:
        """Accept a chunk of Claude Code output so its events can be metered."""
        self.pending.extend(chunk)
        lines = self.pending.split(b"\n")
        self.pending = lines.pop()
        for line in lines:
            self.record(line)

    def record(self, raw: Any) -> Any:
        """Collect usage and model evidence from a Claude Code stream event."""
        try:
            event = json.loads(raw)
        except (ValueError, UnicodeDecodeError):
            return
        if not isinstance(event, dict):
            return
        if event.get("type") == "assistant" and not self.final:
            msg = event.get("message")
            if not isinstance(msg, dict) or not isinstance(msg.get("id"), str):
                return
            usage = claude_metering(msg.get("usage"))
            if not usage:
                return
            if isinstance(msg.get("model"), str):
                self.models.add(msg["model"])
            # The CLI may emit several content blocks for the same billed message.
            previous = self.messages.setdefault(msg["id"], {})
            if previous and all(previous.get(k) == v for k, v in usage.items()):
                return
            previous.update(usage)
            counts: dict[Any, Any] = {}
            for message in self.messages.values():
                for key, value in message.items():
                    counts[key] = counts.get(key, 0) + value
            self.usage = counts
            if self.progress:
                self.progress(
                    "Claude Code reported message usage",
                    turn_id=msg["id"],
                    reported_model=self.model,
                    model_source="Claude assistant message",
                    usage=counts,
                    usage_complete=False,
                )
        elif event.get("type") == "result":
            usage = claude_metering(event.get("usage"))
            cost = amount(event.get("total_cost_usd"))
            if not usage and cost is None:
                return
            self.final = "input_tokens" in usage and "output_tokens" in usage
            self.usage.update(usage)
            if self.progress:
                fields = {}
                if cost is not None:
                    fields["estimated_cost_usd"] = cost
                if self.usage:
                    fields.update(usage=dict(self.usage), usage_complete=self.final)
                self.progress("Claude Code reported request billing", **fields)

    @property
    def model(self) -> Any:
        """Identify the assistant model reported by the available stream evidence."""
        if len(self.models) == 1:
            return next(iter(self.models))
        return "Multiple models" if self.models else None


def complete(
    workspace: Path,
    document: dict,
    *,
    instructions: str,
    response_schema: dict,
    prompt_version: str,
    cancel: Any = None,
    progress: Any = None,
) -> tuple:
    """Run the approved request through Claude Code and preserve the answer and metering."""
    from mission_control_next.ai.claude.api import binding

    selected = settings.load(workspace)["claude"]
    bound = binding(workspace)
    if bound != document["codex_connection"]:
        raise ValueError("This request belongs to another Claude connection.")
    payload = request_bytes(document)
    system = (
        instructions
        + "\nReturn only a JSON object matching this schema:\n"
        + json.dumps(response_schema, ensure_ascii=False, separators=(",", ":"))
    )
    model = document.get("context", {}).get("model") or bound["model"]
    effort = document.get("context", {}).get("reasoning_effort") or "high"
    args = [
        "--print",
        "--verbose",
        "--output-format",
        "stream-json",
        "--model",
        model,
        "--effort",
        effort,
        "--max-budget-usd",
        "1",
        "--max-turns",
        "1",
        "--no-session-persistence",
        "--permission-mode",
        "dontAsk",
        "--tools",
        "",
        "--strict-mcp-config",
        "--mcp-config",
        '{"mcpServers":{}}',
        "--disable-slash-commands",
        "--setting-sources",
        "",
        "--settings",
        SETTINGS,
        "--system-prompt",
        system,
    ]
    started = time.monotonic()
    journey_id = document.get("journey_id") or document.get("context", {}).get("journey_id")
    meter = StreamMeter(progress if journey_id else None)
    with tempfile.TemporaryDirectory(prefix="mc-claude-advice-") as empty:
        try:
            code, raw, diagnostic = capture(
                [selected.get("executable_path") or executable(), *args],
                stdin=payload,
                env=environment(selected.get("config_dir")),
                cwd=empty,
                seconds=None if "repair" in prompt_version else MODEL_REQUEST_SECONDS,
                limit=524288,
                cancel=cancel,
                on_stdout=meter.feed,
                on_output=(lambda: progress("Claude Code process is running")) if progress else None,
            )
        finally:
            if meter.pending:
                meter.record(meter.pending)
    if code:
        raise ValueError(
            "Claude Code stopped (exit "
            + str(code)
            + ", diagnostic "
            + sha256(diagnostic)[:16]
            + "). Check account and model access before making a new request."
        )
    supplied = [json.loads(line) for line in raw.splitlines() if line.strip()]
    if not all(isinstance(event, dict) for event in supplied):
        raise ValueError("Claude Code returned an invalid event stream.")
    result: Any = next((e for e in reversed(supplied) if e.get("type") == "result"), {})
    cost = amount(result.get("total_cost_usd"))
    identities = {e.get("message", {}).get("model") for e in supplied if e.get("type") == "assistant"} - {None}
    actual = next(iter(identities)) if len(identities) == 1 else ("Multiple models" if identities else meter.model)
    if progress and journey_id:
        progress(
            "Claude Code stream collected",
            reported_model=actual,
            model_source="Claude assistant message",
            stream_bytes=len(raw),
            stderr_bytes=len(diagnostic),
        )
    reported_session = next((e.get("model") for e in supplied if e.get("subtype") == "init"), None)
    try:
        reply, raw_reply, usage = parse_result(
            raw,
            reported_session if document.get("journey_id") else model,
            allow_substitution=bool(document.get("journey_id")),
        )
    except json.JSONDecodeError as error:
        from mission_control_next.ai.claude.api import ProviderError

        raise ProviderError(
            (
                "Claude Code completed its turn but returned an empty answer"
                if not error.doc.strip()
                else "Claude Code completed its turn but returned invalid JSON at character "
                + str(error.pos)
                + " of "
                + str(len(error.doc))
            )
            + " (stream bytes "
            + str(len(raw))
            + ", SHA-256 "
            + sha256(raw)
            + ").",
            "invalid_output",
        ) from error
    final = "input_tokens" in usage and "output_tokens" in usage
    usage = {**meter.usage, **usage}
    return reply, dict(
        model=actual,
        requested_model=model,
        reported_model=actual,
        model_source="Claude assistant message",
        provider="claude",
        client=CLIENT,
        prompt_version=prompt_version,
        usage=usage,
        usage_complete=final,
        estimated_cost_usd=cost,
        raw_reply=raw_reply,
        client_version=selected.get("client_version"),
        events_sha256=sha256(raw),
        schema_sha256=identity(response_schema),
        tools="disabled",
        connection=bound,
        elapsed_seconds=time.monotonic() - started,
        request_settings=dict(
            reasoning_effort=effort, max_turns=1, max_budget_usd=1, structured_output="application schema validation"
        ),
        invocation=dict(
            argv=["claude", *args],
            stdin_sha256=sha256(payload),
            instructions_sha256=sha256(system.encode()),
            sandbox="Empty working directory; no Claude tools or MCP servers.",
        ),
    )


def account_allowance(selected: Any) -> Any:
    """Read Claude Code's quota windows without starting a model turn."""
    from datetime import datetime
    from mission_control_next.ai.shared.usage import amount

    requests = [
        dict(type="control_request", request_id=kind, request=dict(subtype=kind))
        for kind in ("initialize", "get_usage")
    ]
    with tempfile.TemporaryDirectory(prefix="mc-claude-usage-") as work:
        code, raw, _ = capture(
            [
                selected.get("executable_path") or executable(),
                "-p",
                "--verbose",
                "--input-format",
                "stream-json",
                "--output-format",
                "stream-json",
                "--no-session-persistence",
                "--tools",
                "",
                "--strict-mcp-config",
                "--mcp-config",
                '{"mcpServers":{}}',
                "--setting-sources",
                "",
            ],
            stdin=b"".join((json.dumps(item) + "\n").encode() for item in requests),
            cwd=work,
            env=environment(selected.get("config_dir")),
            seconds=12,
        )
    if code:
        raise ValueError("Claude Code usage is unavailable.")
    for line in raw.splitlines():
        response = json.loads(line).get("response") or {}
        if response.get("request_id") != "get_usage" or response.get("subtype") != "success":
            continue
        limits = (response.get("response") or {}).get("rate_limits") or {}
        windows = []
        for name, minutes in (("five_hour", 300), ("seven_day", 10080)):
            window = limits.get(name) or {}
            used = amount(window.get("utilization"))
            if used is None or used > 100:
                continue
            try:
                reset = int(datetime.fromisoformat(window["resets_at"].replace("Z", "+00:00")).timestamp())
            except (KeyError, TypeError, AttributeError, ValueError):
                reset = None
            windows.append(dict(minutes=minutes, used_percent=used, resets_at=reset))
        return dict(windows=windows)
    raise ValueError("Claude Code did not return an account usage snapshot.")
