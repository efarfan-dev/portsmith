# A target run after the build helper is updated

Branch `claude/target-after-helper-update` (7 December 2026).

## Why

On the night of 7 December a model's fix for cargs was accepted and the target run went to Windows. Our own
build helper stopped with an error ("Commands, dependencies, configuration or platform changed"), so the run
left no results. Helper v32 fixed that. But the check said "Inspect the retained run logs or review an
updated worker" and offered no way to do it. The only way on was a whole new check, which costs one more
original run.

## What changed

- When a check stopped because its target run left no results, and the same GitHub connection now has another
  build helper, the check offers **Review updated plan**.
- That goes back to the target checks ("The build helper was updated since the target run left no results.
  Review the target checks with it before running them again."). The run itself still needs its own "Test",
  which asks before it starts, like any other build.
- The new run is made with the new helper; the run that left nothing stays on record.

It is offered only when all of these hold:

- the check is stopped at its target run, and its message says to review an updated worker;
- its latest target plan is for the source the check stands on now;
- that plan's run left no results package, and a record of that was kept;
- the connection and the build repo are the same, and the helper is not.

## What stays as it was

- A check that stopped any other way gets nothing new, and no new key in what the page reads.
- Without a new helper, "Test" is still refused at that point, and so is the new choice.

## How to check it

```sh
PYTHONPATH=src:tests PYTHONDONTWRITEBYTECODE=1 python -m unittest test_target_after_helper_update
```

## What is proven

- **7 self-tests** (`tests/test_target_after_helper_update.py`) on the stand-in machines: the helper dies on
  the target with its real error; nothing is offered with the same helper; after an update the target runs
  again with the new helper and matches; another connection is no update; a target that left results, one
  GitHub never started, one whose words say so but whose records don't, and one on other source are not
  offered this.
- **8 faults planted, one at a time; all 8 made a self-test fail** (no helper comparison, no connection
  comparison, no message check, no gate, the wrong stage, not allowed at all, no source check, no record of
  the run that left nothing).
- **The real stuck check** (cargs, run of 7 December) on a copy of its workspace: the page shows "Review updated
  plan"; pressing it goes back to "Test the repair on Windows x64?", with nothing sent.

## What is not proven

- No real build after the review. The cargs check is the one to try (1 build), which needs the owner's yes.
