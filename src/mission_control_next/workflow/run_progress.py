"""Project the already approved GitHub run's job steps into local UI events."""

from typing import Any, Optional
import re

STATES = {"queued", "in_progress", "completed"}
TIMESTAMP = re.compile(r"^\d{4}-\d{2}-\d{2}T[\d:.+\-Z]{6,30}$")


def _timestamp(value: Any) -> Any:
    return value if isinstance(value, str) and TIMESTAMP.fullmatch(value) else None


def published_run(client: Any, run: dict, previous: Optional[dict] = None) -> Any:
    """Read trustworthy job-step progress for the matching GitHub run attempt."""
    run_id = run.get("id")
    if (
        type(run_id) is not int
        or run_id < 1
        or run.get("run_attempt") != 1
        or run.get("status") not in {"in_progress", "completed"}
        or not callable(getattr(client, "api", None))
    ):
        return run
    previous = previous or {}
    same_attempt = previous.get("id") == run_id and previous.get("run_attempt") == 1
    prior_steps = previous.get("workflow_steps", []) if same_attempt else []
    try:
        result = client.api(f"actions/runs/{run_id}/attempts/1/jobs?per_page=100", limit=1024 * 1024)
        steps = []
        for job in result["jobs"]:
            if job.get("run_id") != run_id or job.get("run_attempt", 1) != 1 or type(job.get("id")) is not int:
                continue
            name = str(job.get("name") or "Runner")[:120]
            for step in job.get("steps", []):
                if type(step.get("number")) is not int or step.get("status") not in STATES:
                    continue
                steps.append(
                    dict(
                        job_id=job["id"],
                        job=name,
                        number=step["number"],
                        name=str(step.get("name") or "Workflow step")[:160],
                        status=step["status"],
                        conclusion=str(step.get("conclusion") or "")[:40],
                        started_at=_timestamp(step.get("started_at")),
                        completed_at=_timestamp(step.get("completed_at")),
                    )
                )
                if len(steps) >= 300:
                    break
            if len(steps) >= 300:
                break
    except (KeyError, TypeError, ValueError, AttributeError, OSError, TimeoutError, RuntimeError):
        # A log read never changes the execution result or its retry policy.
        steps = prior_steps
    return {**run, "workflow_steps": steps} if steps else run
