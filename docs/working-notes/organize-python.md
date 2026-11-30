# Organize the Python package

We start from `codex/frontend-tidy` at `3290e30`. Paths in the table are relative to
`src/mission_control_next/`. Each row names a module or resource affected by the move.
The existing GitHub directory, both frozen capture files, the frontend, and the other
domain packages stay at their current paths.

| Current file | New home | Reason |
| --- | --- | --- |
| `api.py` | `web_api/server.py` | Registers the HTTP service, middleware, and routes. |
| `api_actions.py` | `web_api/actions.py` | Dispatches named web actions to the application. |
| `api_answers.py` | `web_api/answers.py` | Shapes HTTP responses and errors. |
| `api_reads.py` | `web_api/reads.py` | Reads the data and assets sent by the HTTP routes. |
| `api_requests.py` | `web_api/requests.py` | Defines and validates the HTTP inputs. |
| `public_data.py` | `web_api/public_data.py` | Projects safe public values and errors for transports. |
| `weather.py` | `web_api/weather.py` | Supplies optional weather to the browser shell. |
| `cli.py` | `startup/cli.py` | Defines the terminal command and dispatches application calls. |
| `launcher.py` | `startup/launcher.py` | Starts and manages the installed loopback service. |
| `container.py` | `startup/container.py` | Starts the application in the container environment. |
| `codex/client.py` | `ai/codex/client.py` | Owns the Codex app-server model adapter and its account policy. |
| `codex/codex_model_policy.json` | `ai/codex/codex_model_policy.json` | Stays beside the client that reads the policy from disk. |
| `codex/connection.py` | `ai/codex/connection.py` | Handles Codex credentials, readiness, and account binding. |
| `codex/context_memory.py` | `ai/shared/context_memory.py` | Binds approved project memory to model requests. |
| `codex/english_source.py` | `ai/shared/english_source.py` | Prepares the retained English source view and archive. |
| `codex/explanation.py` | `ai/shared/explanation.py` | Approves and handles evidence-linked questions for either provider. |
| `codex/policy.py` | `ai/codex/policy.py` | Defines the tools-disabled Codex client policy. |
| `codex/reading_view.py` | `ai/shared/reading_view.py` | Handles optional annotations on the selected source. |
| `codex/repair_session.py` | `ai/codex/repair_session.py` | Runs a tools-disabled turn in the Codex app server. |
| `codex/test_planner.py` | `ai/codex/test_planner.py` | Handles the Codex advice request for input-only checks. |
| `codex/translation.py` | `ai/shared/translation.py` | Reopens and verifies retained source translations. |
| `providers/catalog.py` | `ai/shared/catalog.py` | Lists models across supported connections. |
| `providers/claude.py` | `ai/claude/api.py` | Owns Claude Messages API credentials and requests. |
| `providers/claude_code.py` | `ai/claude/cli.py` | Owns the official Claude Code login and process transport. |
| `providers/login.py` | `ai/shared/login.py` | Coordinates the official sign-in flows. |
| `providers/pricing.py` | `ai/shared/pricing.py` | Estimates model costs across providers. |
| `providers/runtime.py` | `ai/shared/runtime.py` | Preserves model requests and handles their cancellation. |
| `providers/usage.py` | `ai/shared/usage.py` | Normalizes reported provider accounting. |
| `workflow/cancellation.py` | `workflow/runs/cancellation.py` | Reviews and cancels one approved execution. |
| `workflow/comparison.py` | `workflow/workspace/comparison.py` | Coordinates the older Workspace's provider comparisons. |
| `workflow/events.py` | `ai/shared/events.py` | Publishes actual live provider activity. |
| `workflow/execution.py` | `workflow/runs/execution.py` | Submits, reconciles, and reopens execution plans. |
| `workflow/journal.py` | `workflow/records/journal.py` | Persists workflow records and one-use claims. |
| `workflow/journey.py` | `workflow/guided/journey.py` | Coordinates the durable guided check and its owner decisions. |
| `workflow/journey_execution.py` | `workflow/guided/journey_execution.py` | Builds and verifies the guided check's worker requests. |
| `workflow/journey_explanation.py` | `workflow/guided/journey_explanation.py` | Collects the retained evidence a guided question can cite. |
| `workflow/model_operations.py` | `ai/shared/model_operations.py` | Runs and records approved asynchronous model operations. |
| `workflow/original_recheck.py` | `workflow/guided/original_recheck.py` | Prepares a check of the accepted candidate on the original platform. |
| `workflow/portable_baseline.py` | `workflow/guided/portable_baseline.py` | Exchanges guided baseline evidence and assembles the capture kit. |
| `workflow/presentation.py` | `workflow/workspace/presentation.py` | Describes saved state and available actions for the older Workspace. |
| `workflow/process_io.py` | `ai/shared/process_io.py` | Bounds output and cancellation for trusted provider processes. |
| `workflow/repair.py` | `workflow/repairs/repair.py` | Reviews source-sharing evidence and handles repair proposals. |
| `workflow/repair_delivery.py` | `workflow/repairs/repair_delivery.py` | Collects approved repair delivery across restarts. |
| `workflow/reviews.py` | `workflow/runs/reviews.py` | Reviews execution approvals and their renewal. |
| `workflow/revisions.py` | `workflow/repairs/revisions.py` | Promotes approved repairs into immutable revisions. |
| `workflow/run_progress.py` | `workflow/runs/run_progress.py` | Projects approved runner activity into local progress. |
| `workflow/run_usage.py` | `workflow/records/run_usage.py` | Reads run-scoped timing and usage receipts. |
| `workflow/state.py` | `workflow/workspace/state.py` | Assembles configuration and retained state for the older Workspace. |
| `workflow/target.py` | `workflow/runs/target.py` | Plans target builds and verification against frozen evidence. |
| `workflow/verification.py` | `workflow/runs/verification.py` | Recomputes target check comparisons from worker evidence. |
| `application.py` | `application/__init__.py` | Keeps the existing shared application entry points available as one facade. |
| `application.py (workspace)` | `application/workspace.py` | Holds the shared workspace defaults, initialization, and status. |
| `application.py (projects)` | `application/project_data.py` | Inspects, saves, and reopens projects and their retained workspace views. |
| `application.py (checks)` | `application/checks.py` | Starts and manages guided checks and provider comparisons. |
| `application.py (runs)` | `application/runs.py` | Plans, approves, executes, and reopens baseline and target work. |
| `application.py (repairs)` | `application/repairs.py` | Reviews and promotes model-proposed changes. |
| `application.py (model_requests)` | `application/model_requests.py` | Prepares, requests, and reopens model advice, annotations, and explanations. |
| `application.py (exports)` | `application/exports.py` | Prepares reports and downloadable source evidence. |
| `application.py (connections)` | `application/connections.py` | Manages provider sign-ins, repositories, and build-helper selection. |
| `codex/__init__.py` | `ai/codex/__init__.py` | Describes the Codex-specific package. |
| `providers/__init__.py` | `ai/shared/__init__.py` | Describes features shared across providers. |
| `workflow/__init__.py` | `workflow/__init__.py` | Keeps the workflow package and groups its responsibilities in subpackages. |
| `launcher.py (public module)` | `launcher.py` | Forwards the entry points used by installed desktop commands and Python callers. |
| `workflow/process_io.py (protected caller path)` | `workflow/process_io.py` | Forwards the functions the unchanged GitHub account module imports. |
| `New package description` | `ai/__init__.py` | Groups model requests, shared provider plumbing, and provider-specific transports. |
| `New package description` | `ai/claude/__init__.py` | Groups the Claude API and Claude Code transports. |
| `New package description` | `startup/__init__.py` | Groups desktop, container, and command-line entry points. |
| `New package description` | `web_api/__init__.py` | Groups HTTP routing, request validation, and presentation of public data. |
| `New package description` | `workflow/guided/__init__.py` | Groups guided-check and portable baseline orchestration. |
| `New package description` | `workflow/records/__init__.py` | Groups durable journal access and run accounting. |
| `New package description` | `workflow/repairs/__init__.py` | Groups repair proposals, delivery, and candidate revisions. |
| `New package description` | `workflow/runs/__init__.py` | Groups approval, execution, cancellation, and verification. |
| `New package description` | `workflow/workspace/__init__.py` | Groups the older Workspace state and provider comparisons. |

`__main__.py` will follow the relocated CLI. The installed commands keep their names.
The launcher module name remains valid for direct `-m` calls, the installer, and the Mac
app's generated command. The rewrite will follow imports, standalone analysis helpers,
the package-data declaration for the Codex policy, and the existing mypy file list.

The saved-run comparison tool must be able to import both source layouts in its isolated
process. Its compatibility handling will only select import paths. The fingerprints and
record formats will stay the same.

Before committing, we will run all repository checks, compare retained stand-in workspaces
with `main`, open the five pages through the relocated app, and plant a wrong import in a
scratch checkout to verify the self-tests catch it.

## Compatibility at the old paths

- `mission_control_next.application` now resolves to a package and re-exports the same
  application entry points. The CLI command in `pyproject.toml` points to the relocated
  implementation. The package entry point still accepts the same commands.
- `mission_control_next.launcher` still accepts `_serve`, `start`, `status`, and `stop`.
  The installer and the Mac app's generated command still call that module.
- The protected GitHub account code still imports `workflow.process_io`. The forwarding
  module supplies the same functions from their new home in `ai/shared/`. The moved
  guided-check recovery logger keeps its original name.
- We found no relocated module references in 82 stand-in record documents or the
  saved fixture settings. The portable kit still embeds its own `__main__.py` and
  `portable_format.py`. Its complete bytes matched when repacked from the same
  saved check on both revisions. All 34 protected files match the branch point byte
  for byte.

## Verification

The [saved-run comparison](../saved-runs-compare.md) reported zero differences across 31
fingerprints, with no record errors. The same three workspaces were recorded against
`main` at `01534ad` and this branch. They contain a retained target failure, both report
formats, a retained older analysis, and saved uploads. The tool's two output files also
matched byte for byte.

The syntax trees of 49 relocated modules and all 105 application functions match their
originals after resolving the moved imports and retaining the recovery logger name. The
FastAPI schema matches the parent branch byte for byte. Both Python module commands retained
their help, and both console entry points returned the same saved workspace status. The
old launcher module served a copied stand-in workspace on loopback and shut down normally.

Chrome loaded New Check, Projects, Settings, Workbench at both completion and review, and
the older Workspace from the relocated server. All six loads reported zero console,
script, and request errors. The installer self-tests checked packaging and verified the
Mac app's generated command with a stand-in interpreter.

In a scratch source copy, we changed the project-opening import of `project_baselines`
to point at `workflow.runs.target`. The self-test
`FirstLaunch.test_a_saved_project_is_still_there_when_the_workspace_is_opened_again`
failed with `ImportError`. It passed against the original import.

All 509 self-tests passed. Run them with
`PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1 python -m unittest discover -s tests`.
Ruff and Black passed, and mypy passed for Linux and Darwin across 107 files.

Verification used stand-ins. We exercised the installer and the command it writes
through self-tests and a loopback launch. No installed Mac bundle was opened, and
no real builds or AI requests ran.
