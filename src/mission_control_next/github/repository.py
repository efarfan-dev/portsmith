"""Private execution repository selection and saved worker binding."""

from typing import Any
from pathlib import Path
import re
from mission_control_next.storage.settings import load
from mission_control_next.storage.settings import save
from mission_control_next.github.account import github_binding
from mission_control_next.github.account import USAGE_NOTICE


def repository_access(client: Any, name: Any) -> Any:
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", name):
        raise ValueError("Select an explicit owner/private-repository name.")
    repo = client.api("repos/" + name)
    if (
        repo.get("full_name", "").casefold() != name.casefold()
        or repo.get("private") is not True
        or repo.get("archived")
        or repo.get("disabled")
        or not repo.get("permissions", {}).get("push")
    ):
        raise ValueError(
            "Execution requires an accessible private, writable, active repository; no public/developer default is substituted."
        )
    permissions = client.api("repos/" + repo["full_name"] + "/actions/permissions")
    if permissions.get("enabled") is not True:
        raise ValueError(
            "GitHub Actions is disabled or unavailable for this repository. The application does not enable it or change billing."
        )
    client.api("repos/" + repo["full_name"] + "/actions/workflows?per_page=1")
    return {
        "id": repo["id"],
        "full_name": repo["full_name"],
        "owner": {"id": repo["owner"]["id"], "login": repo["owner"]["login"]},
        "private": True,
        "default_branch": repo["default_branch"],
    }


def select_repository(workspace: Path, name: Any, *, client: Any = None) -> Any:
    selected, client = github_binding(workspace, client=client)
    repo = repository_access(client, name)
    value = load(workspace)
    value["github"] = dict(
        selected, repository=repo, worker=selected.get("worker") if selected.get("repository") == repo else None
    )
    save(workspace, value)
    return {
        "connection": value["github"],
        "usage_notice": USAGE_NOTICE,
        "next_action": "Check an existing producer or prepare/review the one-time generic worker installation.",
    }


def execution_binding(workspace: Path, required: bool = True) -> Any:
    # Use saved bindings for planning; recheck accounts before remote work.
    selected = load(workspace)["github"]
    if selected and selected["active"] and selected.get("repository") and selected.get("worker"):
        return selected
    if required:
        raise ValueError(
            "Select your GitHub connection/private repository and check/install its generic worker before execution planning."
        )
    return None


def eligible_repositories(workspace: Path, page: int = 1, *, client: Any = None) -> Any:
    if type(page) is not int or not 1 <= page <= 1000:
        raise ValueError("Choose a valid repository page.")
    _, client = github_binding(workspace, client=client)
    rows = client.api(
        "user/repos?visibility=private&affiliation=owner,collaborator,organization_member"
        "&sort=full_name&per_page=50&page=" + str(page)
    )
    return dict(
        page=page,
        more=len(rows) == 50,
        repositories=[
            row["full_name"]
            for row in rows
            if row.get("private")
            and not row.get("archived")
            and not row.get("disabled")
            and (row.get("permissions") or {}).get("push")
        ],
    )


def create_private_repository(workspace: Path, name: Any, expected_owner: Any, *, client: Any = None) -> Any:
    if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}", name):
        raise ValueError("Use a repository name with letters, numbers, dots, underscores or hyphens.")
    selected, client = github_binding(workspace, client=client)
    if selected["account"]["login"] != expected_owner:
        raise ValueError("The selected GitHub owner changed. Review the repository name again.")
    result = client.api("user/repos", {"name": name, "private": True, "auto_init": True})
    if result.get("private") is not True or result.get("owner", {}).get("id") != selected["account"]["id"]:
        raise ValueError("GitHub returned an unexpected repository identity. Check your repositories before retrying.")
    return dict(repository=result["full_name"], private=True)
