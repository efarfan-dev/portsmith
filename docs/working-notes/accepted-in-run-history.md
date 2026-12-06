# The run history says when a difference was accepted

Branch `claude/history-says-accepted`, from `main` on 5 December 2026.

## Why

Since 3 December a person may accept a target run's difference when it is one harmless kind: line endings,
the `.exe` on test programs, or printed numbers. The check then finishes, and its result says what differed
and who accepted it.

The run history did not. A check's place there is written once, when the check finishes, and it was written
from the runs alone. The runs do not know what a person decided. So:

- cJSON, the first real check to finish this way on Windows (5 December), stood in the run history as
  "22/22 target checks passed on Windows x64", and its target line read "Passed".
- argh, accepted for its line endings, stood there as "project_test_program differed on Windows x64", and
  its target line read "Output differed · project_test_program".

Neither said that the run differed in one harmless way and that a person accepted that. Someone reading the
first would take it for a clean pass. Someone reading the second would take it for a failure.

## What changed

**A check that finishes with an accepted difference keeps what its result says of it.** Its last state now
holds `difference_accepted`: the kind, the checks, who accepted it, whether that was said before the run,
the short words for the kind, and the result's own sentence. A check that finishes any other way has the
same last state it always had.

**The run history takes it from there**, when it writes the check's place:

- the heading is the result's heading, such as "Only the .exe on test programs differs on Windows x64 ·
  accepted";
- the record of who accepted what is kept with it (`recorded_outcome.accepted_difference`).

Nothing else in the entry changes. The run did not match, and `matched` stays false. What the two machines
printed, and which checks differ, are as the runs gave them.

**The Run history page shows it.**

- In the list and on the check's own page, the target line reads "Only line endings differ · accepted" (or
  the words for the other kinds) where it read "Passed" or "Output differed · …".
- The check's own page has the result's sentence under its heading:

> Ada said before the run that a difference only in the .exe on the project's own test programs is accepted.
> The target differs from the original only in that, in existing_ctest_suite.

A match is still said first: a check that matched reads "22 matched", whatever was ticked.

## What stays as it was

- **A check that finished before this reads as it did.** Its place in the run history was written then, and
  it is not written again. The five real checks we finished with an accepted difference on 4 and 5 December
  keep the headings above. That is less than they could say; changing what a saved check says is the bug we
  do not make.
- **Writing the run history again** (the app does this once, for a workspace from before run histories kept
  their evidence) gives each check the same place: one finished now keeps its acceptance, one finished
  before keeps what it had.
- **The check's own result**, in the workbench and in its report, is untouched. It already said all of this.
- **No helper release.** This is in the app.

## How to check it

```sh
PYTHONPATH=src:tests PYTHONDONTWRITEBYTECODE=1 python -m unittest test_accepted_in_run_history
```

Four of these self-tests run the page's own code with `node`, and are skipped where there is none.

## What is proven

- **One real run, and its place in the run history says what happened.** On 5 December 2026 we checked argh
  from Linux x64 to Windows x64 through this branch, with helper v26 (2 builds, no AI request).
  - The Windows run was approved with line endings accepted before it. It differed from the original only
    in the line endings of its one check, and the check finished without stopping: "Only line endings differ
    on Windows x64 · accepted".
  - Its place in the run history has that same heading. Its target line reads "Only line endings differ ·
    accepted". Under the heading stands the result's sentence, with who accepted it and that it was said
    before the run. `matched` is false, and project_test_program is still listed as the check that differs.
  - We looked at both pages in a browser: the check's own page, and the list of finished checks.
  - In the same list, the two argh checks finished that morning, before this change, still read "Output
    differed · project_test_program", and cJSON still reads "Passed".

The rest ran on one computer with stand-ins.

- **14 new self-tests** (`tests/test_accepted_in_run_history.py`), all whole checks with stand-in machines.
  - The run history's heading and record are the result's, word for word: accepted after a run, accepted
    when the run was approved, the `.exe`, and numbers with their reason.
  - It never says more than happened: an accepted run is not a match in the entry or in the list, its
    comparison is as the runs gave it, a check that matched has nothing accepted, and only the state that
    finished a check is read.
  - A check finished the way it was before this reads as it did, in the run history and on the page, and
    writing the run history again changes neither kind of entry.
  - Four run the page's own code: the target line, the sentence under the heading, a check finished before
    this, a check that matched, and a record that has no words (it is given none).
- **32 faults planted, one at a time. Each made at least one self-test fail**, the first time it was planted.
- **Real finished checks read the same.** We read the run history of two copies of real workspaces under
  `main` and under this branch: 32 finished checks, 5 of them finished with an accepted difference. Every
  entry, every row of the list, and what the page makes of each are identical.
- **Saved checks read the same.** `tests/saved_runs_compare.py` on a copy of a real workspace (95 checks):
  all 573 entries are identical under this branch and under `main` as it was before 4 December.

## What is not proven

- **One real run of one library.** argh, once, with line endings accepted before the run.
- **The `.exe` in a real run, here or when a run is approved.** We tried: cJSON from Linux x64 to Windows
  x64 with the `.exe` ticked at each approval. The build with clang-cl stopped on `-Wall` as it always
  has, which a tick must not hide and did not. We chose Microsoft's compiler and approved again, and that
  request never reached GitHub: the send failed, and the build repository has no run for it. Portsmith does
  not send a request twice, so that check stays stopped. Two builds ran. It is self-tested with stand-ins.
- **A difference accepted after a run, and numbers with a reason,** in a real run through this branch. Both
  are self-tested.
- **The five real checks finished before this** say no more than they did. We chose that; see above.
- **How the page draws it.** What the page shows is self-tested by running its own code with `node`, with
  a small stand-in for the browser's `document`. That `projects.js` puts those lines on the page is not
  self-tested; we looked once, in the real run above.
- **Nothing is remembered.** The next check of the same project asks again.
