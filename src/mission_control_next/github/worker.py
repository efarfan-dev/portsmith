"""One generic worker per selected private repository; reviewed publication only."""

import mission_control_next.github.account as github_account
import mission_control_next.github.repository as repository
import mission_control_next.storage.settings as settings

import base64
import functools
import difflib
import json
from pathlib import Path
import re
from urllib.parse import quote
from uuid import uuid4

from mission_control_next.storage.identities import identity
from mission_control_next.storage.identities import sha256
import mission_control_next.github.wire as wire


# Earlier releases that still run new checks. v30 runs every check v31 does, but cannot build for 32-bit
# Linux. v29 also cannot put valgrind on a Linux build machine. v28 also knows its own folder on a Mac by one name only, so a library with CTest
# tests cannot finish a check to a Mac. v27 also compares the CMake it
# installs by its full name on each machine, so a test that a project starts with CMake counts as a
# difference, and it stops with no result when a step prints bytes that are not UTF-8. v26 also stops on Windows with no
# result when CTest's results hold text that is not in the machine's own encoding, and its LLVM step stops at
# a file the project's own build does not compile. v25 also cannot put the build's own
# library folders on the path of a Windows check. v24 also has one compiler on Windows:
# a project that clang-cl's reading of -Wall stops cannot be built there with Microsoft's own. v23 also runs
# each check of the original once, so output that changes by itself is not known. v22 also lets CTest keep 1,024 bytes
# of what a passing test prints, so longer output is not compared. v21 only refuses a project with a required package that only
# CMake's Xcode generator asks for, keeps every build file or stops, and stops an analysis step that prints
# too much. v19 also refuses a project with a required package behind a switch that is off. v18b refuses
# those too, has smaller limits, and runs up to ten chosen tests.
V30 = "native-linux-tools-v30"
V29 = "native-mac-folder-one-place-v29"
V28 = "native-cmake-one-place-v28"
V27 = "native-results-as-written-v27"
V26 = "native-windows-library-path-v26"
V25 = "native-microsoft-compiler-v25"
V24 = "native-tests-run-twice-v24"
V23 = "native-whole-test-output-v23"
V22 = "native-results-that-fit-v22"
V21 = "native-more-projects-v21"
V19 = "native-larger-projects-v19"
V18B = "native-runtime-evidence-v18b"
ARCHIVES = {
    V30: "worker_linux_tools_v30.zip",
    V29: "worker_mac_folder_one_place_v29.zip",
    V28: "worker_cmake_one_place_v28.zip",
    V27: "worker_results_as_written_v27.zip",
    V26: "worker_windows_library_path_v26.zip",
    V25: "worker_microsoft_compiler_v25.zip",
    V24: "worker_tests_run_twice_v24.zip",
    V23: "worker_whole_test_output_v23.zip",
    V22: "worker_results_that_fit_v22.zip",
    V21: "worker_more_projects_v21.zip",
    V19: "worker_larger_projects_v19.zip",
    V18B: "worker_runtime_evidence_v18b.zip",
    "native-optional-packages-v18": "worker_optional_packages_v18.zip",
    "native-compiler-short-names-v17": "worker_compiler_short_names_v17.zip",
    "native-windows-msvc-mode-v16": "worker_windows_msvc_mode_v16.zip",
    "native-build-links-v15": "worker_build_links_v15.zip",
    "native-longer-logs-v14": "worker_longer_logs_v14.zip",
    "native-library-tests-v13": "worker_library_tests_v13.zip",
    "native-large-source-v12": "worker_large_source_v12.zip",
    "native-longer-limits-v11": "worker_longer_limits_v11.zip",
    "native-selected-checks-v10": "worker_selected_checks_v10.zip",
    "native-platforms-v9": "worker_platforms_v9.zip",
    "native-conan-sdk-v8": "worker_conan_sdk_v8.zip",
    "legacy-v1": "worker_legacy_v1.zip",
    "native-windows-optional-tests-v2": "worker_native_v2.zip",
    "native-windows-sdk1444-v3": "worker_sdk_v3.zip",
    "native-windows-sdk1444-staticcrt-v4": "worker_staticcrt_v4.zip",
    "native-windows-sdk1444-staticcrt-deps-v5": "worker_deps_v5.zip",
    "native-package-evidence-v6": "worker_package_v6.zip",
    "native-package-cleanup-v7": "worker_cleanup_v7.zip",
}


def bundle(repository, *, legacy=False, release=None):
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository):
        raise ValueError("Explicit repository required to render the generic worker.")
    root = Path(__file__).with_name("worker_template")
    names = json.loads(Path(__file__).with_name("worker_provenance.json").read_text(encoding="utf-8"))
    files = {}
    import zipfile

    if release is not None and release not in ARCHIVES:
        raise ValueError("Unknown archived worker version.")
    archive_name = ARCHIVES.get("legacy-v1" if legacy else release)
    archive = zipfile.ZipFile(Path(__file__).with_name("worker_versions") / archive_name) if archive_name else None
    for name in names:
        target = wire.WORKFLOW if name == "tools/ci/project_execution.workflow.yml" else name
        files[target] = archive.read(target) if archive else (root / target).read_bytes()
    if archive:
        archive.close()
    path = "backend/app/project_ci.py"
    files[path] = files[path].replace(b"__EXECUTION_REPOSITORY__", repository.encode())
    return files


def _compiled(files, release):
    """An archived helper's rules as a module. Only immutable package-owned archives reach compile;
    connection/source text is never executable. The data serializer is identical and local."""
    import types

    raw = files["backend/app/project_ci.py"].decode()
    raw = raw.replace(
        "from backend.app.project_execution_data import encode, decode, sha, identity, manifest",
        "from mission_control_next.github.data import encode, decode, sha, identity, manifest",
    )
    module = types.ModuleType("retained_worker_protocol")
    exec(compile(raw, "package-owned-worker-" + release, "exec"), module.__dict__)
    return module


@functools.lru_cache(maxsize=4)
def archived_rules(release):
    """An earlier helper's own rules, to ask what it would accept before a check is sent to it."""
    if release not in ARCHIVES:
        raise ValueError("Unknown archived worker version.")
    return _compiled(bundle("portsmith/rules", release=release), release)


def protocol(binding):
    """Replay shipped, digest-matched producer rules; never execute uploaded code."""
    repository_name = binding["repository"]["full_name"]
    candidates = [(release, bundle(repository_name, release=release)) for release in (None, *ARCHIVES)]
    for release, files in candidates:
        if binding["worker"]["files"] != {n: sha256(raw) for n, raw in files.items()}:
            continue
        if release is None:
            return wire
        module = _compiled(files, release)
        # Archived producers bind the repository when their template is rendered.
        archived_request = module.request

        def request(plan, commit, phase, *, build=None, repository=None):
            if repository is not None and repository != repository_name:
                raise ValueError("The request must use the reviewed worker repository.")
            # The loop returns on this pass, so the name cannot change under this function.
            return archived_request(plan, commit, phase, build=build)  # noqa: B023

        module.request = request
        return module
    raise ValueError("Retained worker files differ from every supported producer; evidence was not reinterpreted.")


def check(workspace, commit=None, *, client=None, persist=True):
    selected, client = github_account.github_binding(workspace, client=client)
    if not selected.get("repository"):
        raise ValueError("Select a private repository first.")
    repo = repository.repository_access(client, selected["repository"]["full_name"])
    if repo != selected["repository"]:
        raise ValueError("Selected repository identity/owner changed; explicitly select it again.")
    commit = commit or (selected.get("worker") or {}).get("commit")
    if not commit or not re.fullmatch(r"[a-f0-9]{40}", commit):
        raise ValueError("Supply an existing worker producer commit or prepare the one-time worker installation.")
    route = "repos/" + repo["full_name"] + "/"
    ref = client.api(route + "git/ref/tags/" + wire.tag(commit))
    if ref.get("object", {}).get("sha") != commit or ref["object"].get("type") != "commit":
        raise ValueError("The immutable worker producer tag is missing or changed; no dispatch.")
    workflow = client.api(route + "actions/workflows/" + Path(wire.WORKFLOW).name)
    if workflow.get("path") != wire.WORKFLOW or workflow.get("state") != "active":
        raise ValueError("Generic execution workflow is missing/disabled; prepare and review installation first.")
    observed = {}
    current = bundle(repo["full_name"])
    for name in current:
        content = client.api(route + "contents/" + name + "?ref=" + commit)
        observed[name] = sha256(base64.b64decode(content["content"]))
    releases = (current, *(bundle(repo["full_name"], release=name) for name in ARCHIVES))
    if not any(observed == {n: sha256(raw) for n, raw in release.items()} for release in releases):
        raise ValueError("Worker compatibility mismatch. Prepare exact changes for review; nothing was published.")
    worker = {"commit": commit, "tag": wire.tag(commit), "files": observed}
    value = settings.load(workspace)
    value["github"] = dict(selected, worker=worker)
    if persist:
        settings.save(workspace, value)
    return {
        "ready": True,
        "connection": value["github"],
        "usage_notice": github_account.USAGE_NOTICE,
        "permissions_notice": "Read/access and repository write metadata checked. Fine-grained Actions-write authorization is finally enforced by GitHub on a reviewed dispatch; no test job was launched.",
    }


def known_upgrade(repository_name, old, current):
    """A supported worker upgrade retains old immutable attempt pins."""
    if not old or not current:
        return False

    def digests(release):
        return {n: sha256(raw) for n, raw in bundle(repository_name, release=release).items()}

    return current.get("files") == digests(None) and any(old.get("files") == digests(name) for name in ARCHIVES)


def preflight(workspace, *, client=None):
    try:
        return check(workspace, client=client)
    except (ValueError, OSError) as error:
        return {
            "ready": False,
            "state": str(error),
            "selection": settings.load(workspace)["github"],
            "usage_notice": github_account.USAGE_NOTICE,
        }


def prepare(workspace, *, client=None):
    selected, client = github_account.github_binding(workspace, client=client)
    if not selected.get("repository"):
        raise ValueError("Select your initialized private execution repository first.")
    repo = repository.repository_access(client, selected["repository"]["full_name"])
    if repo != selected["repository"]:
        raise ValueError("Repository identity/owner changed.")
    route = "repos/" + repo["full_name"] + "/"
    head = client.api(route + "git/ref/heads/" + quote(repo["default_branch"], safe=""))["object"]["sha"]
    base = client.api(route + "git/commits/" + head)
    tree = client.api(route + "git/trees/" + base["tree"]["sha"] + "?recursive=1")
    if tree.get("truncated"):
        raise ValueError(
            "Repository tree exceeds bounded setup review; use a dedicated initialized execution repository."
        )
    existing = {r["path"]: r for r in tree["tree"]}
    changes = []
    for name, raw in bundle(repo["full_name"]).items():
        before = b""
        if name in existing:
            if existing[name]["type"] != "blob" or existing[name]["mode"] not in ("100644", "100755"):
                raise ValueError("Worker setup path conflicts with a special member: " + name)
            old = client.api(route + "git/blobs/" + existing[name]["sha"])
            if old.get("size", 0) > 131072:
                raise ValueError("Existing worker file too large for setup review.")
            before = base64.b64decode(old["content"])
        if before != raw:
            changes.append(
                {
                    "path": name,
                    "before_sha256": sha256(before),
                    "after_sha256": sha256(raw),
                    "before_mode": existing.get(name, {}).get("mode"),
                    "after_mode": "100644",
                    "content": raw.decode(),
                    "diff": "".join(
                        difflib.unified_diff(
                            before.decode().splitlines(True),
                            raw.decode().splitlines(True),
                            fromfile="a/" + name,
                            tofile="b/" + name,
                        )
                    ),
                }
            )
    plan = {
        "id": uuid4().hex,
        "operation": "install_or_update_generic_worker",
        "connection": selected,
        "base_commit": head,
        "base_tree": base["tree"]["sha"],
        "branch": repo["default_branch"],
        "changes": changes,
        "notice": "Publish only these reviewed worker files to the selected existing repository. No repository/project creation, job execution, billing or Actions-setting change.",
    }
    review = identity(plan)
    directory = Path(workspace).resolve() / ".local" / "worker-setup"
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    file = directory / (review + ".json")
    if not file.exists():
        with file.open("x") as output:
            json.dump(plan, output, indent=2)
            output.write("\n")
        file.chmod(0o600)
    return {"review_sha256": review, "plan": plan, "saved_path": str(file), "published": False}


def publish(workspace, review, *, client=None):
    from mission_control_next.storage.host_files import lock_exclusive

    if not re.fullmatch(r"[a-f0-9]{64}", review):
        raise ValueError("Approve the exact prepared worker setup hash.")
    lock = Path(workspace).resolve() / ".local" / "worker-setup" / (review + ".lock")
    if lock.is_symlink():
        raise ValueError("Worker publication lock must not be linked.")
    with lock.open("a") as handle:
        lock.chmod(0o600)
        try:
            lock_exclusive(handle)
        except (BlockingIOError, PermissionError):
            raise ValueError("This worker setup is already being published; inspect/reconcile its journal.") from None
        return _publish(workspace, review, client=client)


def _publish(workspace, review, *, client=None):
    if not re.fullmatch(r"[a-f0-9]{64}", review):
        raise ValueError("Approve the exact prepared worker setup hash.")
    directory = Path(workspace).resolve() / ".local" / "worker-setup"
    plan = json.loads((directory / (review + ".json")).read_text(encoding="utf-8"))
    if identity(plan) != review:
        raise ValueError("Prepared worker changes differ from their approved hash.")
    if any("before_mode" not in change or change.get("after_mode") != "100644" for change in plan["changes"]):
        raise ValueError("Prepare a current worker review including exact file modes before publication.")
    selected, client = github_account.github_binding(workspace, client=client)
    reviewed = plan["connection"]
    if (
        selected["id"] != reviewed["id"]
        or selected["account"]["id"] != reviewed["account"]["id"]
        or selected["repository"] != reviewed["repository"]
    ):
        raise ValueError("Worker setup belongs to another connection/repository; nothing was published.")
    repo = repository.repository_access(client, selected["repository"]["full_name"])
    if repo != selected["repository"]:
        raise ValueError("Repository/owner changed since setup review.")
    route = "repos/" + repo["full_name"] + "/"
    receipt = directory / (review + ".publication.json")
    state = json.loads(receipt.read_text(encoding="utf-8")) if receipt.exists() else {}

    def record(**values):
        state.update(values)
        # Atomic publication journal contains identifiers only, never credentials.
        temporary = receipt.with_suffix(".tmp")
        temporary.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
        temporary.chmod(0o600)
        temporary.replace(receipt)

    if state.get("uncertain"):
        raise ValueError(
            "Worker publication was interrupted before its commit was confirmed. Preserve the setup journal and inspect GitHub before retrying; no automatic publication retry."
        )
    head = client.api(route + "git/ref/heads/" + quote(plan["branch"], safe=""))["object"]["sha"]
    commit = state.get("commit")
    if head not in (plan["base_commit"], commit):
        raise ValueError("Repository branch changed after review; prepare new exact changes.")
    if not commit:
        if not plan["changes"]:
            commit = plan["base_commit"]
        else:
            record(uncertain=True)
            tree = []
            for change in plan["changes"]:
                blob = client.api(route + "git/blobs", {"encoding": "utf-8", "content": change["content"]})
                tree.append(
                    {
                        "path": change["path"],
                        "mode": change.get("after_mode", "100644"),
                        "type": "blob",
                        "sha": blob["sha"],
                    }
                )
            created = client.api(route + "git/trees", {"base_tree": plan["base_tree"], "tree": tree})
            commit = client.api(
                route + "git/commits",
                {
                    "message": "Install reviewed Portsmith worker " + review + " [skip ci]",
                    "tree": created["sha"],
                    "parents": [plan["base_commit"]],
                },
            )["sha"]
        record(commit=commit, uncertain=False)
    if head != commit:
        client.api(
            route + "git/refs/heads/" + quote(plan["branch"], safe=""), {"sha": commit, "force": False}, method="PATCH"
        )
    refs = client.api(route + "git/matching-refs/tags/" + wire.tag(commit))
    exact = [r for r in refs if r["ref"] == "refs/tags/" + wire.tag(commit)]
    if exact:
        if len(exact) != 1 or exact[0]["object"]["sha"] != commit:
            raise ValueError("Immutable producer tag conflicts; it was not overwritten.")
    else:
        client.api(route + "git/refs", {"ref": "refs/tags/" + wire.tag(commit), "sha": commit})
    record(published=True)
    return check(workspace, commit, client=client)
