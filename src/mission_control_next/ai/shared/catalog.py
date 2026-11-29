"""Read model lists from the selected account/client without starting a turn."""

from typing import Any
import json
import re
import tempfile
from pathlib import Path
from mission_control_next.storage import settings
from mission_control_next.ai.shared.process_io import capture


def preferred_effort(levels: Any, fallback: Any = None) -> Any:
    """The reasoning effort a model starts on: high wherever the model offers it, so its answers
    are as careful as it can make them; otherwise the provider's own default, then medium."""
    for choice in ("high", fallback, "medium"):
        if choice and choice in levels:
            return choice
    return None


def read(workspace: Path, provider: Any) -> Any:
    """List the available model choices and controls for the selected provider."""
    if provider not in ("codex", "claude"):
        raise ValueError("Choose Codex or Claude.")
    selected = settings.load(workspace).get(provider) or {}
    if not selected or not selected.get("active", True):
        return []
    if provider == "codex":
        from mission_control_next.ai.codex.connection import codex_account, account_key

        result = codex_account(Path(selected["home"]), models=True)
        if not result.get("authenticated") or account_key(result) != selected["account_key"]:
            return []
        return [
            dict(model, default_effort=preferred_effort(model.get("efforts") or [], model.get("default_effort")))
            for model in result["models"]
        ]
    from mission_control_next.ai.claude import api as claude, cli as claude_code

    if selected.get("client") != claude_code.CLIENT:
        key, digest = claude.stored_credential(selected, workspace)
        models = []
        for entry in claude.inspect_secret(key, digest)["models"]:
            capability = (entry.get("capabilities") or {}).get("effort") or {}
            levels = [
                name
                for name, setting in capability.items()
                if isinstance(setting, dict) and setting.get("supported") is True
            ]
            models.append(
                dict(id=entry["id"], name=entry["name"], efforts=levels, default_effort=preferred_effort(levels))
            )
        return models
    if not claude_code.check(selected).get("ready"):
        return []
    query = dict(type="control_request", request_id="catalog", request={"subtype": "initialize"})
    with tempfile.TemporaryDirectory() as empty:
        code, raw, _ = capture(
            [
                selected.get("executable_path") or claude_code.executable(),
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
            stdin=(json.dumps(query) + "\n").encode(),
            env=claude_code.environment(selected.get("config_dir")),
            cwd=empty,
            seconds=25,
        )
    if code:
        raise ValueError("Claude Code could not read its model catalog.")
    choices = {}
    for line in raw.splitlines():
        msg = json.loads(line)
        response = msg.get("response", {})
        if msg.get("type") != "control_response" or response.get("request_id") != "catalog":
            continue
        for entry in response.get("response", {}).get("models", []):
            model = entry.get("resolvedModel") or entry.get("value", "")
            if re.fullmatch(r"claude-[a-zA-Z0-9._-]{1,100}", model):
                levels = entry.get("supportedEffortLevels", []) if entry.get("supportsEffort") else []
                choices[model] = dict(id=model, name=model, efforts=levels, default_effort=preferred_effort(levels))
    return list(choices.values())


def choose(workspace: Path, provider: Any, model: Any, effort: Any = None) -> Any:
    """Resolve a supported model and reasoning choice before the workspace saves it."""
    option = next((item for item in read(workspace, provider) if item["id"] == model), None)
    if not option:
        raise ValueError("Choose a model listed by the connected provider.")
    pair = dict(provider=provider, model=model)
    if effort is not None:
        if not isinstance(effort, str) or effort not in option.get("efforts", []):
            raise ValueError("Choose an effort level supported by this model.")
        pair["reasoning_effort"] = effort
    elif option.get("default_effort"):
        # Nothing was picked: start on the model's preferred effort (high where it has one).
        pair["reasoning_effort"] = option["default_effort"]
    return pair
