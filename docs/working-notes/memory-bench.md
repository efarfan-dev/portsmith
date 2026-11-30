# Project memory bench

Run this from the repository root in the app's Python environment.

```sh
PYTHONPATH=src:tests PYTHONDONTWRITEBYTECODE=1 python tests/memory_bench.py
```

The bench creates a disposable workspace. It saves the owner's refusal of a direct signed cast, adds a different refusal on a separate project with the same upload, and records a target run that fails the `minus_one` check. `StandInGitHub` supplies the original and target receipts. Local compiler analysis is stubbed. The workflow then saves the repair request for the target failure through its normal path with `StandInModel`.

The report compares the exact preserved provider payload with a second request built in memory. For the second request, we remove the frozen memory and its appended instructions, then recompute the source-sharing digest. We check that the rest of the serialized payload matches. The two stand-ins read those serialized requests, and the ordinary repair validator turns their replies into diffs. Comparing the requests leaves the saved journal record and payload intact.

## What the bench shows

In the sample run the request was **75,372 bytes with memory** and **70,954 bytes without it**. The memory field added 4,076 bytes and the instructions added 342 bytes. The sharing digest changed at the same length. The report includes both payload hashes, the run and failure record IDs, and the exact memory excerpts with record IDs, kinds, revisions, and hashes. Each item's standalone JSON byte count excludes its nesting in the request. The per-field totals include that nesting.

The request recalled two records from the same project, the owner decision and the earlier repair proposal. Without memory, the stand-in proposed the direct signed cast again. With memory, it cited the refusal and proposed integer arithmetic instead. The two validated diffs are printed in the report.

## Self-tests

```sh
PYTHONPATH=src:tests PYTHONDONTWRITEBYTECODE=1 python -m unittest -v test_memory_bench test_project_memory
```

We planted each fault in a scratch copy and watched the matching self-test fail. All three passed after restoration.

| Planted fault | What the test caught |
| --- | --- |
| Let the memory scan read the other project | The other project's refusal appeared in the request. |
| Ignore the owner decision in the stand-in | The memory-aware proposal repeated the exact refused edit. |
| Substitute live memory when reopening a request after a later review | The reopened payload disagreed with the preserved bytes. |

The runnable bench also completed with an audit hook that refused process launches, network connections, and DNS lookups.

## What this proves

Memory reached the serialized request and changed a stand-in's validated proposal in this saved failure. The test also checks that new history and wording leave that exact saved request intact.

This is a single scripted case. It does not show that a real model would follow the owner decision, produce a better patch, or improve the pass rate. No real model was contacted, and neither proposed patch was built or run.

## Repository checks

- Full self-tests passed (458 tests).
- `ruff check src tests` passed.
- `black --check tests/memory_bench.py tests/test_memory_bench.py` passed.
- `mypy --platform linux` passed (99 files).
- `mypy --platform darwin` passed (99 files).
