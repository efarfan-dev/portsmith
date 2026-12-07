# Older project page

We traced the shipped frontend from `workspace.html` through its imports, the server-supplied next actions in `workflow/state.py`, and the action registry in `api_actions.py`. The inventory describes browser callers. CLI commands and internal Python callers may still use the same services.

## What opens the page

| Entry point | When it opens `workspace.html` |
| --- | --- |
| Projects, `frontend/projects/library-rows.js` | A saved project with no guided journey opens `?project=<id>`. A project with a journey opens the guided Workbench. A draft without a journey returns to setup. |
| Older results, `source-workspace/results.js` | The History tab links previous verified source revisions with `?project=<id>&revision=<id>`. The new-attempt flow opens the project ID returned by the server. |
| Back to project, `frontend/shared/app-shell.js` | Projects and Settings can restore an older workspace URL from the referrer, saved recent location, or explicit return location. The shell also supports returning to the guided page. |
| Direct URL | The page registry in `frontend/__init__.py` serves the route. The package includes the HTML and JS through `pyproject.toml`. |

The guided Workbench imports `workbench/reviews.js`, which re-exports its shared execution dialog and imports `source-workspace/memory.js`. Even though the older page mounts the memory search, removing the whole directory would leave the guided Workbench with a broken import. The browser self-tests open the older URL, and the server self-tests read its HTML.

## Features with an older-page-only surface

- The manual seven-step workflow for projects and saved revisions without a journey. It exposes original and target build settings as separate JSON inputs, an optional target memory budget, and independent review and execution of baseline, unchanged-source LLVM analysis, target build, and frozen verification plans.
- The original side-by-side provider comparison. It starts from a shared frozen baseline and completed source-bound target analysis, then opens two separately scoped copies of the manual workflow. It can reopen saved comparisons, show their separate source, repair, build and verification evidence, and export a candidate or verified source per branch. The guided Workbench has a separate journey-based provider comparison.
- Standalone project-memory search and inspection of linked saved requests, earlier accepted source translations and their provenance, and the consent flow for saved English reading annotations. The guided Workbench has its own Files and English reading experience.
- Controls for dependency context and documentation, checking and reusing a successful-build cache entry, viewing individual members of the older execution receipts, and cancelling the older execution or model operations. The guided Workbench has its own run evidence and guided controls.
- The older verified-result history for opening exact prior revisions and creating a new project attempt, plus the controls to generate a report or export verified source directly from that result. The guided Workbench also offers results and downloads through its journey routes.

## Server calls

These `POST /api/actions` operations have a reachable browser caller only in the older page. This includes actions passed dynamically through `workspace.js` and the target-plan cases in the shared execution review dialog.

| Area | Operations |
| --- | --- |
| Comparison | `comparison-mode`, `prepare-comparison`, `create-comparison` |
| Configuration, baseline planning and analysis | `configure-project`, `plan`, `prepare-test-advice`, `suggest-tests`, `plan-analysis`, `execute-analysis` |
| Repair and candidate review | `prepare-repair`, `request-repair`, `open-repair`, `review-repair`, `request-repair-revision`, `promote-repair`, `prepare-candidate-export` |
| Target build and verification | `plan-target-build`, `plan-verification`, `execute-target`, `renew-target-review` |
| Evidence and cancellation | `evidence`, `prepare-execution-cancellation`, `cancel-execution`, `cancel-model-operation` |
| Dependencies, cache and annotations | `dependency-context`, `dependency-documents`, `check-build-cache`, `reuse-build-cache`, `prepare-annotations`, `request-annotations` |
| Results | `prepare-export`, `generate-report`, `new-attempt` |

The guided original-platform recheck also calls `open-execution`, `review-execution`, `execute-baseline`, and `resume`. The Explainer shares `prepare-explanation`, `request-explanation`, and `model-operation`. The guided Workbench downloads execution evidence through `/api/journey-evidence`, while the older page lists exact plan members with `evidence` and fetches them through `/api/evidence`.

Older-page reads also include `/api/workspace`, `/api/project-history`, `/api/comparison-status`, `/api/comparisons`, `/api/comparison`, `/api/events`, `/api/model-operations`, `/api/memory`, and `/api/codex-context`. Comparison adds both session and branch identities to its calls. Some registered operations, such as the POST variants `open-comparison`, `open-translation`, and `open-annotations`, have no shipped browser caller found. Comparison and the saved translation and annotation views read through GET or the workspace payload.

## Self-tests

| Module | New cases |
| --- | --- |
| `workflow/execution.py` | Reject a wrong hash or blank actor before dispatch and after completion. Recover a lost acknowledgment without resubmitting. Refuse a conflicting run ID before lookup. Preserve infrastructure logs when a successful run has no receipt. |
| `workflow/target.py` | Reject a build of unchanged source after compiler failure. Require an actual successful build receipt for verification. Refuse missing or empty binaries and unconfirmed cleanup. Bind verification to the retained build's exact report, artifact and capture-plan hashes. |
| `workflow/comparison.py` | Require the frozen baseline and completed analysis. Reject stale approval and a changed model. Reuse one session and allow each branch to read shared evidence without resubmitting it. Refuse a peer request or a different material source scope. |

We used the GitHub stand-in, controlled the selected Claude binding for comparison, and ran no real builds or model requests. We planted one fault per test in a scratch copy and saw all 12 fail on their respective faults. The new self-tests exercised 80% of the statements in `execution.py`, 81% in `target.py`, and 78% in `comparison.py`. They do not exercise live providers, live cancellation, or every cache, repair and historical receipt path. The dependency inventory comes from the shipped source and does not establish that every older UI control works end to end.

Run the new self-tests with

```sh
PYTHONPATH=src:tests PYTHONDONTWRITEBYTECODE=1 python -m unittest test_older_page_execution test_older_page_target test_older_page_comparison
```

All four checks in `CONTRIBUTING.md` passed. The full suite ran 297 self-tests.
