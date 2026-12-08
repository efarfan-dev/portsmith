# Report, account and saved-record self-tests

We added 15 self-tests to five new files, starting with stale PDFs, changed sign-in identity, and altered saved records. GitHub builds, provider replies, login callbacks and capture commands used stand-ins. Each test failed under one fault injected into a separate Python process. The frozen files and all other app files stayed byte-identical.

## Statement coverage

Both measurements run the full suite with coverage.py on the same host, starting from `main` at `2f14a1d`. Counts show executed statements over executable statements.

| File | Before | After | Fault exercised |
| --- | ---: | ---: | --- |
| `reports/pdf.py` | 51/274 (18.6%) | 221/274 (80.7%) | An older PDF cannot stand in for the current assessment. |
| `codex/connection.py` | 33/274 (12.0%) | 43/274 (15.7%) | The same email in another workspace cannot count as connected. |
| `codex/translation.py` | 26/230 (11.3%) | 104/230 (45.2%) | A valid translation cannot edit a read-only path. |
| `codex/explanation.py` | 21/127 (16.5%) | 52/127 (40.9%) | An explanation cannot cite an unselected record. |
| `codex/reading_view.py` | 19/96 (19.8%) | 39/96 (40.6%) | A real quote on the wrong source line is refused. |
| `providers/login.py` | 32/197 (16.2%) | 35/197 (17.8%) | A delayed sign-in callback cannot replace a newer selection. |
| `providers/catalog.py` | 0/64 (0.0%) | 30/64 (46.9%) | A different account cannot supply the selected account's catalog. |
| `providers/runtime.py` | 0/74 (0.0%) | 57/74 (77.0%) | Cancellation signals the active attempt and prevents another invocation. |
| `github/account.py` | 31/141 (22.0%) | 41/141 (29.1%) | A pinned credential for another account is refused. |
| `storage/build_cache.py` | 30/146 (20.5%) | 75/146 (51.4%) | A valid archive is a miss for a different cache key. |
| `workflow/revisions.py` | 57/160 (35.6%) | 69/160 (43.1%) | Matching candidate bytes cannot excuse a substituted review. |
| `workflow/portable_baseline.py` | 25/165 (15.2%) | 53/165 (32.1%) | A correctly sealed file cannot bind different build settings. |
| `workflow/model_operations.py` | 15/83 (18.1%) | 56/83 (67.5%) | A repeated one-use operation reopens without starting another thread. |
| `baseline_creation/portable_format.py` | 16/94 (17.0%) | 77/94 (81.9%) | Two truncated CTest outputs cannot count as a match. |
| `baseline_creation/capture_kit.py` | 0/103 (0.0%) | 51/103 (49.5%) | A stand-in check that changes source invalidates the capture. |

## Limits

The tests establish the behavior of these cases under controlled evidence. They do not verify live builds or model requests, official sign-in, native translation bindings, capture on another machine, or PDF layout. The fixtures cover selected failure paths in each file.

Run the new cases with

```sh
PYTHONPATH=src:tests PYTHONDONTWRITEBYTECODE=1 python -m unittest test_saved_accounts test_portable_capture test_saved_report_scope test_saved_records test_source_bound_replies
```

The before run passed 300 self-tests. The after run passed 315, with and without coverage. Ruff, Black, and mypy also passed.
