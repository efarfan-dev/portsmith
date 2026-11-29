"""Manages provider sign-ins, repositories, and build-helper selection."""

from typing import Optional
import mission_control_next.ai.codex.connection as codex_connection
import mission_control_next.github.account as github_account
from pathlib import Path
from mission_control_next.application.workspace import Json, WORKSPACE


def disconnect_connection(provider: str, workspace: Path = WORKSPACE) -> Json:
    """Clear the workspace's active selection for a provider."""
    from mission_control_next.storage.settings import disconnect as disconnect

    if provider not in ("codex", "github", "claude"):
        raise ValueError("Choose Codex, Claude or GitHub.")
    return disconnect(workspace, provider)


def check_worker(producer: Optional[str] = None, workspace: Path = WORKSPACE) -> Json:
    """Verify that the selected repository has the expected build helper at its producer revision."""
    from mission_control_next.github.worker import check

    return check(workspace, producer)


def connection_status(workspace: Path = WORKSPACE) -> Json:
    """Check the state of each provider the workspace can use."""
    return {p: connection_check(p, workspace) for p in ("codex", "github", "claude")}


def connection_check(provider: str, workspace: Path = WORKSPACE) -> Json:
    """Check one provider's selected identity and readiness for this workspace."""
    if provider == "codex":
        value = codex_connection.codex_status(workspace)
    elif provider == "github":
        return github_account.github_status(workspace)
    elif provider == "claude":
        value = claude_status(workspace=workspace)
    else:
        raise ValueError("Select Codex, Claude or GitHub.")
    from mission_control_next.storage.workflow_scope import active

    if active() and active()["provider"] == provider and value.get("connected"):
        try:
            codex_connection.codex_binding(workspace)
        except ValueError as error:
            return dict(
                provider=provider,
                connected=False,
                ready=False,
                state="Selection changed or unavailable",
                message=str(error),
            )
    if value.get("connected"):
        from mission_control_next.ai.codex.client import MODEL
        from mission_control_next.storage.settings import load
        from mission_control_next.workflow.records.journal import observed_model

        selection = load(workspace).get(provider) or {}
        model = MODEL if provider == "codex" else selection.get("model")
        value = dict(value, model=model, inference_verified=observed_model(workspace, selection.get("id"), model))
    return value


def prepare_codex_signin(change: Json = False, workspace: Path = WORKSPACE) -> Json:
    """Prepare the Codex sign-in session the person will complete."""
    return codex_connection.prepare_signin(workspace, change=change)


def finish_codex_signin(identifier: str, workspace: Path = WORKSPACE) -> Json:
    """Record the selected Codex account after its sign-in has completed."""
    return codex_connection.finish_signin(workspace, identifier)


def discover_github_account(workspace: Path = WORKSPACE) -> Json:
    """Preview the identity available from the local GitHub client."""
    from mission_control_next.storage.settings import load

    selected = load(workspace)["github"]
    client = github_account.GitHubAccount(selected.get("config_dir") if selected else None)
    return dict(account=client.identity(), selected=False)


def github_signin_instructions(workspace: Path = WORKSPACE) -> Json:
    """Tell the person how to sign in through the GitHub client."""
    return github_account.signin_instructions(workspace)


def connect_codex(home: Optional[str] = None, label: str = "My Codex", workspace: Path = WORKSPACE) -> Json:
    """Associate a Codex credential home and display label with the workspace."""
    from uuid import uuid4

    chosen = home or Path.home() / ".mission-control-next-accounts" / "codex" / uuid4().hex
    return codex_connection.connect_codex(workspace, chosen, label)


def connect_github(user: str, config_dir: Optional[str] = None, workspace: Path = WORKSPACE) -> Json:
    """Select the GitHub identity the workspace will use for reviewed builds."""
    from mission_control_next.github.account import connect_github as connect

    return connect(workspace, user, config_dir)


def eligible_repositories(page: int = 1, workspace: Path = WORKSPACE) -> Json:
    """List a page of private repositories available to the selected GitHub account."""
    from mission_control_next.github.repository import eligible_repositories as eligible

    return eligible(workspace, page)


def create_private_repository(name: str, expected_owner: str, workspace: Path = WORKSPACE) -> Json:
    """Create a private build repository for the confirmed account owner."""
    from mission_control_next.github.repository import create_private_repository as create

    return create(workspace, name, expected_owner)


def select_claude_api_key(api_key: str, model: Optional[str], actor: str, workspace: Path = WORKSPACE) -> Json:
    """Save the reviewed Claude API credential choice and model."""
    from mission_control_next.ai.claude.api import select_api_key

    return select_api_key(workspace, api_key, model, actor)


def select_execution_repository(repository: str, workspace: Path = WORKSPACE) -> Json:
    """Choose the repository that will host approved remote executions."""
    from mission_control_next.github.repository import select_repository as select_repository

    return select_repository(workspace, repository)


def execution_preflight(workspace: Path = WORKSPACE) -> Json:
    """Check whether the selected GitHub account, repository, and helper are ready."""
    from mission_control_next.github.worker import preflight

    return preflight(workspace)


def prepare_worker(workspace: Path = WORKSPACE) -> Json:
    """Prepare the repository changes for a person to review before helper publication."""
    from mission_control_next.github.worker import prepare

    return prepare(workspace)


def publish_worker(review_sha256: str, workspace: Path = WORKSPACE) -> Json:
    """Apply the exact approved helper changes to the selected repository."""
    from mission_control_next.github.worker import publish

    return publish(workspace, review_sha256)


# Provider/comparison operations use the same services and immutable source store.
def claude_status(
    credential_file: Optional[str] = None, model: Optional[str] = None, workspace: Path = WORKSPACE
) -> Json:
    """Check the Anthropic credential and model selected for this workspace."""
    from mission_control_next.ai.claude.api import check

    return check(workspace, credential_file, model)


def connect_claude(
    credential_file: Optional[str], model: Optional[str], actor: str, workspace: Path = WORKSPACE
) -> Json:
    """Connect the reviewed Anthropic credential file and model for the workspace."""
    from mission_control_next.ai.claude.api import connect

    return connect(workspace, credential_file, model, actor)


def claude_code_account(workspace: Path = WORKSPACE) -> Json:
    """Preview the local Claude Code identity before the person selects it."""
    from mission_control_next.ai.claude import cli as claude_code

    return claude_code.preview(workspace)


def select_claude_code(
    expected_identity: str, actor: str, workspace: Path = WORKSPACE, expected_version: Optional[str] = None
) -> Json:
    """Connect the reviewed local Claude Code identity and client version."""
    from mission_control_next.ai.claude import cli as claude_code

    return claude_code.connect(workspace, expected_identity, actor, expected_version=expected_version)
