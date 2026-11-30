"""Shared supported user-owned Codex structured connection; no project tools."""

from typing import Any
import json
from pathlib import Path
import shutil
import tempfile
import time

import mission_control_next.github.wire as wire
from mission_control_next.ai.codex.policy import DISABLED
from mission_control_next.storage.host_files import is_private
from mission_control_next.storage.identities import identity
from mission_control_next.storage.identities import sha256
from mission_control_next.ai.shared.process_io import MODEL_REQUEST_SECONDS
from mission_control_next.ai.shared.process_io import capture
from mission_control_next.ai.shared.process_io import provider_environment
from mission_control_next.ai.shared.events import model_request
from mission_control_next.ai.shared.context_memory import request_bytes

MODEL = "gpt-6.1-sol"
CLI_VERSION = "codex-cli 0.167.1"


class CodexConnection:
    """Provide model access bound to the workspace account and its recorded attempts."""

    def __init__(self, workspace: Any) -> None:
        self.workspace = workspace

    @model_request
    def request(
        self, context: Any, *, instructions: Any, response_schema: Any, prompt_version: Any, retain_events: Any = False
    ) -> Any:
        """Send an approved model request under the correct account and operation scope."""
        from mission_control_next.storage import workflow_scope
        from mission_control_next.ai.shared import model_operations

        claude_repair = context.get("journey_id") and context.get("codex_connection", {}).get("provider") == "claude"
        if (
            not workflow_scope.active()
            and not model_operations.current()
            and not (claude_repair or context.get("context", {}).get("journey_id"))
        ):
            return self._codex_request(
                context,
                instructions=instructions,
                response_schema=response_schema,
                prompt_version=prompt_version,
                retain_events=retain_events,
            )
        from mission_control_next.ai.shared.runtime import attempt

        with attempt(self.workspace, context) as (cancel, progress):
            if context["codex_connection"].get("provider") == "claude":
                from mission_control_next.ai.claude.api import complete
                from mission_control_next.ai.shared.pricing import claude_quote

                reply, metadata = complete(
                    self.workspace,
                    context,
                    instructions=instructions,
                    response_schema=response_schema,
                    prompt_version=prompt_version,
                    cancel=cancel,
                    progress=progress,
                )
                metadata["token_cost"] = claude_quote(
                    metadata.get("reported_model") or metadata.get("requested_model"),
                    metadata.get("usage"),
                    metadata.get("estimated_cost_usd"),
                    metadata.get("usage_complete"),
                )
                return reply, metadata
            return self._codex_request(
                context,
                instructions=instructions,
                response_schema=response_schema,
                prompt_version=prompt_version,
                retain_events=retain_events,
                cancel=cancel,
                progress=progress,
            )

    def _codex_request(
        self,
        context: Any,
        *,
        instructions: Any,
        response_schema: Any,
        prompt_version: Any,
        retain_events: bool = False,
        cancel: Any = None,
        progress: Any = None,
    ) -> Any:
        payload = request_bytes(context)
        from mission_control_next.ai.codex.connection import require_codex, runtime_configuration

        selected = require_codex(self.workspace, context["codex_connection"])
        executable = shutil.which("codex")
        if not executable:
            raise ValueError("The reviewed Codex CLI is required; no model fallback.")
        code, version, _ = capture([executable, "--version"], seconds=5)
        if code or version.decode().strip() != CLI_VERSION:
            raise ValueError("The installed Codex client differs from reviewed " + CLI_VERSION)
        # Existing app-specific credential home; credential contents are never read/copied here.
        auth_home = Path(selected["home"])
        auth = auth_home / "auth.json"
        if (
            any(p.is_symlink() for p in (auth, auth_home, *auth_home.parents))
            or not auth.is_file()
            or auth.stat().st_nlink != 1
            or auth.stat().st_size > 65536
            or not is_private(auth)
        ):
            raise ValueError(
                "The selected Codex home has no safe private sign-in. Connect/login explicitly; no credential-home fallback."
            )
        model = context.get("context", {}).get("model") or MODEL
        catalog = json.loads(Path(__file__).with_name("codex_model_policy.json").read_text(encoding="utf-8"))
        effort = context.get("context", {}).get("reasoning_effort") or "high"
        policy = catalog["models"][0]
        policy.update(slug=model, display_name=model)
        if effort != policy["default_reasoning_level"]:
            policy.update(
                default_reasoning_level=effort,
                supported_reasoning_levels=[dict(effort=effort, description="Selected reasoning effort")],
            )
        with tempfile.TemporaryDirectory(prefix="mc-next-advice-") as temporary:
            root = Path(temporary)
            work = root / "workspace"
            work.mkdir()
            (root / "schema.json").write_text(json.dumps(response_schema), encoding="utf-8")
            (root / "models.json").write_text(json.dumps(catalog), encoding="utf-8")
            (root / "instructions.txt").write_text(instructions, encoding="utf-8")
            output = root / "reply.json"
            argv = [
                executable,
                "--no-daemon",
                "exec",
                "--strict-config",
                "--ignore-user-config",
                "--ignore-rules",
                "--ephemeral",
                "--sandbox",
                "read-only",
                "--skip-git-repo-check",
                "--cd",
                str(work),
                "--model",
                model,
                "--json",
                "--output-schema",
                str(root / "schema.json"),
                "--output-last-message",
                str(output),
            ]
            config = [
                'cli_auth_credentials_store="file"',
                'approval_policy="never"',
                "model_reasoning_effort=" + json.dumps(effort),
                "project_doc_max_bytes=0",
                'web_search="disabled"',
                "tools.update_plan.enabled=false",
                "features.skip_host_skill_discovery=true",
                "suppress_unstable_features_warning=true",
                "include_apps_instructions=false",
                "model_catalog_json=" + json.dumps(str(root / "models.json")),
                "model_instructions_file=" + json.dumps(str(root / "instructions.txt")),
            ]
            config += runtime_configuration(root)
            for value in config:
                argv += ["-c", value]
            for feature in DISABLED:
                argv += ["--disable", feature]
            env = provider_environment()
            env.update(HOME=str(root), CODEX_HOME=str(auth_home))
            extra = dict(cancel=cancel, on_output=lambda: progress("Receiving response")) if cancel is not None else {}
            if context.get("journey_id") and "repair" in prompt_version:
                from mission_control_next.ai.codex.repair_session import complete

                server = [executable, "--no-daemon", "app-server", "--stdio"]
                for value in config:
                    server.extend(["-c", value])
                for feature in DISABLED:
                    server.extend(["--disable", feature])
                reply, metadata = complete(
                    server, env, work, model, instructions, response_schema, payload, cancel, progress, effort
                )
                metadata.update(
                    client=CLI_VERSION,
                    prompt_version=prompt_version,
                    catalog_sha256=identity(catalog),
                    schema_sha256=identity(response_schema),
                    tools="disabled",
                    connection=selected,
                    invocation=dict(
                        argv=server,
                        stdin_sha256=sha256(payload),
                        instructions_sha256=sha256(instructions.encode()),
                        sandbox="read-only",
                    ),
                    request_settings=dict(reasoning_effort=effort, tools="disabled", structured_output=True),
                )
                return reply, metadata
            started = time.monotonic()
            code, events, errors = capture(
                argv + ["-"],
                stdin=payload,
                seconds=None if "repair" in prompt_version else MODEL_REQUEST_SECONDS,
                limit=262144,
                env=env,
                cwd=work,
                **extra,
            )
            if code or not output.is_file() or output.stat().st_size > 65536:
                raise ValueError(
                    "Codex did not return bounded structured advice; exit="
                    + str(code)
                    + ", diagnostic_sha256="
                    + sha256(errors)
                    + ". No fallback or retry."
                )
            elapsed = time.monotonic() - started
            usage = None
            thread_id = None
            for line in events.splitlines():
                event = wire.decode(line)
                if event.get("type") == "thread.started":
                    thread_id = event.get("thread_id")
                if event.get("type") == "turn.completed" and isinstance(event.get("usage"), dict):
                    usage = {k: v for k, v in event["usage"].items() if type(v) is int and v >= 0}
                if event.get("type") in ("item.started", "item.completed") and event.get("item", {}).get(
                    "type"
                ) not in ("reasoning", "agent_message"):
                    raise ValueError("Codex attempted a tool; advice rejected.")
            raw = output.read_bytes()
            metadata = {
                "model": model,
                "requested_model": model,
                "reported_model": None,
                "client": CLI_VERSION,
                "prompt_version": prompt_version,
                "catalog_sha256": identity(catalog),
                "raw_reply": raw.decode(),
                "events_sha256": sha256(events),
                "schema_sha256": identity(response_schema),
                "tools": "disabled",
                "connection": selected,
                "invocation": {
                    "argv": argv + ["-"],
                    "stdin_sha256": sha256(payload),
                    "instructions_sha256": sha256(instructions.encode()),
                    "sandbox": "read-only",
                },
            }
            metadata.update(
                elapsed_seconds=elapsed,
                thread_id=thread_id,
                usage=usage,
                request_settings=dict(
                    reasoning_effort=effort, tools="disabled", structured_output=True, max_response_bytes=65536
                ),
            )
            if retain_events:
                metadata["raw_events"] = events.decode()
            return wire.decode(raw), metadata
