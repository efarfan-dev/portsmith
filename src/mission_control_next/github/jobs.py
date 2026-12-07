"""runs on GitHub: the published worker as is, the existing gh sign-in, exact run receipts."""

from typing import Any, Optional
import mission_control_next.github.account as github_account

import base64
import logging
from pathlib import Path
import re
from time import sleep as wait_before_asking_again

import mission_control_next.github.wire as wire
import mission_control_next.github.worker as worker_setup
from mission_control_next.github.artifacts import EmptyArchive, read_archive
from mission_control_next.storage.identities import sha256


# how long to wait before asking GitHub the same thing again, and so how many times.
ASK_AGAIN_AFTER = (2, 5, 10)


def log_archive_text(raw: bytes) -> bytes:
    """a short readable view of the log. the original signed-in zip is kept too."""
    files = read_archive(raw)
    if sum(len(v) + len(k.encode()) + 12 for k, v in files.items()) > 8 * 1048576:
        raise ValueError("GitHub log archive exceeds the bounded readable log size.")
    return b"\n".join(b"--- " + name.encode() + b" ---\n" + data for name, data in sorted(files.items()))


class GitHub:
    def __init__(self, workspace: Any, binding: Any) -> None:
        if binding is None:
            raise ValueError(
                "Historical attempt has no account binding. Its saved evidence opens offline; no connection is inferred for remote resume."
            )
        self.workspace, self.binding = workspace, binding
        # "which account is this" is a question: no answer from GitHub -> ask again, like the rest.
        self.selected, self.client = self.again(lambda: github_account.github_binding(workspace, binding))
        self.repository = binding["repository"]["full_name"]
        self.commit = binding["worker"]["commit"]

    def command(self, arguments: Any, *, stdin: Any = None, limit: Any = 8 * 1048576) -> Any:
        return self.client.command(arguments, data=wire.decode(stdin) if stdin else None, limit=limit)

    def api(
        self, route: Any, *, data: Any = None, raw: bool = False, limit: Any = 8 * 1048576, method: Any = None
    ) -> Any:
        return self.client.api("repos/" + self.repository + "/" + route, data, method=method, raw=raw, limit=limit)

    def read(self, route: Any, *, raw: bool = False, limit: Any = 8 * 1048576, not_there_yet: bool = False) -> Any:
        """ask GitHub something that changes nothing there; ask again if it doesn't answer.

        a server error or dropped connection says nothing about our run. GitHub has answered 502 to
        status reads while still building, and each one stopped a check. so: short wait, a few tries,
        then the failure stands.

        only questions go through here. what starts a build goes through `api`, once, never repeated:
        a failed send may still have arrived.

        `not_there_yet` is for the one question GitHub may not have an answer to yet: the log of a run it
        just called finished. until the log exists it says 404. for that question a 404 is retried like
        no answer; for every other one it's final.
        """
        return self.again(lambda: self.api(route, raw=raw, limit=limit), not_there_yet=not_there_yet)

    @staticmethod
    def again(ask: Any, *, not_there_yet: bool = False) -> Any:
        """do `ask`, and again after each wait while it fails in a way that may pass. `ask` must be safe to
        repeat. with `not_there_yet`, a 404 may pass too.
        """
        for pause in (*ASK_AGAIN_AFTER, None):
            try:
                return ask()
            except github_account.GitHubOperationError as error:
                later = not_there_yet and error.http_status == "404"
                if pause is None or not (error.may_pass or later):
                    raise
                # in the app log, so a run that had to retry stands out.
                logging.getLogger("mission_control_next.github").warning(
                    (
                        "GitHub does not have it yet (%s%s). Asking again in %s seconds; what starts a build is"
                        " never repeated."
                        if later
                        else "GitHub did not answer (%s%s). Asking again in %s seconds; what starts a build is never"
                        " repeated."
                    ),
                    error.stage,
                    ", HTTP " + error.http_status if error.http_status else "",
                    pause,
                )
                wait_before_asking_again(pause)

    def published(self) -> Any:
        """the build helper in the repo right now, checked against the one this run was reviewed for.

        last thing asked before a build is sent, read-only. it used to be the one question not retried,
        and a 502 there once stopped a real check with nothing sent.
        """
        result = self.again(lambda: worker_setup.check(self.workspace, self.commit, client=self.client, persist=False))
        if result["connection"] != self.binding:
            raise ValueError("Repository/account/worker binding changed since plan review.")
        return dict(
            repository=self.repository,
            workflow=wire.WORKFLOW,
            commit=self.commit,
            tag=wire.tag(self.commit),
            files=self.binding["worker"]["files"],
        )

    def logs(self, run_id: int) -> bytes:
        wire.require(bool(re.fullmatch(r"[1-9][0-9]*", str(run_id))), "Invalid saved run ID for log retrieval.")
        # same pinned account and repo, first attempt; no gh file cache.
        # a log is only asked for once GitHub calls the run finished, and may not be there at once.
        raw = self.read(
            "actions/runs/" + str(run_id) + "/attempts/1/logs", raw=True, limit=8 * 1048576, not_there_yet=True
        )
        try:
            text = log_archive_text(raw)
        except EmptyArchive:
            text = b""  # nothing ran, nothing written; never counts as a result
        self.log_archive = raw
        return text

    def not_started(self, run: dict) -> Optional[str]:
        """why GitHub never started a failed run, in GitHub's words. None if any of it started.

        a job that never started has no steps and no machine. GitHub puts the reason (a spending limit,
        say) in a note on the job. can't read it -> make nothing up.
        """
        if run.get("conclusion") not in ("failure", "startup_failure"):
            return None
        try:
            jobs = self.read("actions/runs/" + str(run["id"]) + "/attempts/1/jobs?per_page=100")["jobs"]
            if not jobs or any(job.get("steps") or job.get("runner_name") for job in jobs):
                return None
            notes = [
                note["message"]
                for job in jobs
                if job.get("conclusion") == "failure" and type(job.get("id")) is int
                for note in self.read("check-runs/" + str(job["id"]) + "/annotations?per_page=10")
                if note.get("annotation_level") == "failure" and isinstance(note.get("message"), str)
            ]
        except (ValueError, KeyError, TypeError, AttributeError, OSError):
            return None
        words = " ".join("".join(c if c.isprintable() else " " for c in notes[0]).split()) if notes else ""
        return f"GitHub says: “{words[:400]}”" if words else "GitHub gave no reason."

    def dispatch(self, request: dict) -> None:
        # retried when GitHub doesn't answer. the send below isn't: it goes once.
        self.again(lambda: github_account.github_binding(self.workspace, self.binding))
        if request["repository"] != self.repository or request["source_revision"] != self.commit:
            raise ValueError("Request differs from selected connection/repository/worker.")
        wire.validate(request, historical=False)
        # storing the request is safe to repeat (see upload). the dispatch below goes once.
        carried = request if wire.fits_the_dispatch_message(request) else self.again(lambda: self.upload(request))
        self.api(
            "actions/workflows/" + Path(wire.WORKFLOW).name + "/dispatches",
            data={
                "ref": wire.tag(self.commit),
                "inputs": {
                    "request_base64": base64.b64encode(wire.encode(carried)).decode(),
                    "review_sha256": request["review_sha256"],
                    "approve_reviewed_checks": "true",
                },
            },
            raw=True,
        )

    def upload(self, request: dict) -> dict:
        """put a reviewed request too big for the dispatch message into the build repo.

        the dispatch message holds about 60 KiB, a few small files. a bigger request goes into the user's
        own private build repo as one packed file, under its own name so GitHub keeps it; the message only
        says where it is and its fingerprint. the worker fetches it, checks the fingerprint, unpacks it,
        and checks the request and its review hash as if it came in the message. the same request gives
        the same file, so a retry is harmless.
        """
        raw = wire.packed(request)
        blob = self.api("git/blobs", data={"encoding": "base64", "content": base64.b64encode(raw).decode()})["sha"]
        tree = self.api(
            "git/trees",
            data={"tree": [{"path": "reviewed-request.bin", "mode": "100644", "type": "blob", "sha": blob}]},
        )["sha"]
        commit = self.api(
            "git/commits",
            data={
                "message": "Portsmith reviewed request " + request["review_sha256"] + " [skip ci]",
                "tree": tree,
                "parents": [],
            },
        )["sha"]
        name = wire.upload_ref(request)
        if not self.read("git/matching-refs/" + name[len("refs/") :]):
            self.api("git/refs", data={"ref": name, "sha": commit})
        return wire.reference(blob, raw)

    def release(self, request: dict) -> bool:
        """remove an uploaded request once its run is collected. says whether one was removed.

        nothing depends on this: a leftover is just a packed copy of an already-approved request,
        in the owner's own private repo.
        """
        if wire.fits_the_dispatch_message(request):
            return False
        name = wire.upload_ref(request)
        try:
            if not self.read("git/matching-refs/" + name[len("refs/") :]):
                return False
            self.api("git/" + name, method="DELETE", raw=True)
            return True
        except (ValueError, OSError):
            return False

    @staticmethod
    def check_run(request: dict, run: dict) -> dict:
        wire.require(
            type(run.get("id")) is int
            and run["id"] > 0
            and run.get("head_sha") == request["source_revision"]
            and run.get("path") == wire.WORKFLOW
            and run.get("event") == "workflow_dispatch"
            and run.get("run_attempt") == 1
            and run.get("display_title") == wire.PREFIX + request["review_sha256"]
            and run.get("html_url")
            == "https://github.com/" + request["repository"] + "/actions/runs/" + str(run["id"]),
            "Run differs from the exact reviewed workflow, producer, request or attempt.",
        )
        return run

    def observe(self, request: dict, run_id: Any = None) -> Any:
        if run_id:
            wire.require(bool(re.fullmatch(r"[1-9][0-9]*", str(run_id))), "Invalid run ID.")
            return self.check_run(request, self.read("actions/runs/" + str(run_id)))
        # page back to the request's creation date, not just the newest runs.
        import datetime

        found, finished = [], False
        for page in range(1, 101):
            result = self.read(
                "actions/workflows/"
                + Path(wire.WORKFLOW).name
                + "/runs?event=workflow_dispatch&per_page=100&page="
                + str(page)
            )
            runs = result["workflow_runs"]
            found += [r for r in runs if r.get("display_title") == wire.PREFIX + request["review_sha256"]]
            oldest = min(
                (datetime.datetime.fromisoformat(r["created_at"].replace("Z", "+00:00")).timestamp() for r in runs),
                default=0,
            )
            if len(runs) < 100 or oldest < request["created_at"] - 60:
                finished = True
                break
        wire.require(
            finished and len(found) <= 1, "Run reconciliation is incomplete or ambiguous. No redispatch is allowed."
        )
        return self.check_run(request, found[0]) if found else None

    def cancel(self, request: Any, run_id: Any) -> Any:
        wire.require(
            request["repository"] == self.repository and request["source_revision"] == self.commit,
            "Cancellation differs from the reviewed repository/worker.",
        )
        self.again(lambda: github_account.github_binding(self.workspace, self.binding))
        run = self.observe(request, run_id)
        if run["status"] == "completed":
            return dict(already_completed=True, run_id=run_id)
        self.client.api(
            "repos/" + self.repository + "/actions/runs/" + str(run_id) + "/cancel", method="POST", raw=True
        )
        return dict(cancellation_requested=True, run_id=run_id, terminal_state="Not assumed")

    def collect(self, request: dict, run: dict) -> Any:
        self.check_run(request, run)
        wire.require(run["status"] == "completed", "Run is not complete.")
        metadata = self.read("actions/runs/" + str(run["id"]) + "/artifacts?per_page=100")
        wire.require(metadata.get("total_count", 0) <= 100, "Artifact inventory exceeds its bound.")
        matches = [a for a in metadata["artifacts"] if a["name"] == wire.artifact(request, run["id"])]
        if not matches:
            return None
        wire.require(
            len(matches) == 1
            and matches[0].get("expired") is False
            and type(matches[0].get("size_in_bytes")) is int
            and 0 <= matches[0]["size_in_bytes"] <= wire.LIMITS["artifact_bytes"],
            "Artifact missing, ambiguous, expired or oversized.",
        )
        artifact = matches[0]
        wire.require(type(artifact.get("id")) is int and artifact["id"] > 0, "Invalid artifact ID.")
        archive = self.read(
            "actions/artifacts/" + str(artifact["id"]) + "/zip", raw=True, limit=wire.LIMITS["artifact_bytes"]
        )
        digest = artifact.get("digest")
        if digest:
            wire.require(digest == "sha256:" + sha256(archive), "Artifact archive differs from GitHub's digest.")
        files = read_archive(archive)
        if "comparison.json" not in files:
            self.partial_evidence = {"archive": archive, "artifact": artifact}
            return None
        report = wire.decode(files["comparison.json"])
        wire.require(
            report.get("ci")
            == dict(
                repository=request["repository"],
                run_id=str(run["id"]),
                run_attempt="1",
                commit=request["source_revision"],
            ),
            "Receipt identifies another run/attempt/producer.",
        )
        worker_setup.protocol(self.binding).verify_response(request, report, files)
        logs = self.logs(run["id"])
        wire.require(
            ("PROJECT_EVIDENCE " + report["record_sha256"]).encode() in logs,
            "Receipt checksum is missing from authenticated GitHub logs.",
        )
        return {
            "report": report,
            "archive": archive,
            "logs": logs,
            "log_archive": self.log_archive,
            "artifact": artifact,
            "manifest": wire.manifest(files),
        }
