# A report says what stopped each run

Branch `claude/report-says-why`, from `main` on 6 December 2026. It follows
[a report that says the answer first](answer-first-report.md).

## Why

On 6 December 2026 we read the report of span-lite's real check, from Linux x64 to Windows x64. It was the
first real check that went on without tests one machine lacks, twice, and finished with an accepted
difference. **The check had finished, and its report read like a failure.**

Under "Why" it said, three times, only this:

> Original baseline on Linux x86-64 did not pass. Every step ran. What it printed, or which tests it listed,
> is not the same.

The check itself had said why each time, in words: the plan named a test that machine does not have. The
report was written before those words existed and never used them.

Under "What ran" the last run "did not pass". That was the run whose one difference, the `.exe` on test
programs, a person had accepted. And the limits ended "nothing here shows the two behave the same", after
every test had passed on both machines and printed the same.

## What a report says now

For a check started from now on:

- **Each run that did not pass is told in the check's own words.** The same words the check showed when it
  stopped:

> Original baseline on Linux x86-64 did not pass. The plan names test-cpplatest, and CTest on the original has
> no test of that name. The 4 it has all passed.

- **What the person chose then**: "A person then chose to go on without test-cpplatest."
- **The heading fits how the check ended.** "What stopped the check on the way" for a check that ended well
  with no change; "What went wrong before the change" where a change fixed it, as before; "Why" for a check
  that has not ended well.
- **The accepted run is not told as a failure.** It is not under "Why", and "What ran" says of it: "every test
  passed, 3 checks; only the .exe on test programs differs, accepted".
- **A run stopped for a test the machine lacks says so in the list of runs**: "stopped, 4 checks: this machine
  has no test named test-cpplatest".
- **Each test left out has a row in the table**, marked "left out" and "not compared".
- **The first paragraph says the one difference once**, and does not call a project's tests by our own name
  for them (`existing_ctest_suite`).
- **The limits say what was shown.** Where the only difference was accepted: "Every test that ran passed on
  both machines and printed the same. The one difference between the two runs is named above, and a person
  accepted it. Nothing here shows more than those tests do."
- `assessment.json` in the ZIP carries the same for a tool: what stopped each run, which tests that machine
  lacks, which a person went on without, and which run was accepted.

- **A failed build is told as the check tells it**, with its first error: "The project did not build on the
  target. The first error: “…”." The lines the build printed are still quoted under it.
- **Each request to a model says what came back**: "it proposed a change", "it asked a question instead of
  proposing a change", "it said that no change is needed", or the reason nothing of its answer was used. The
  first format said "response received" of each. In Mustache's real report that was said of an answer
  refused for its form and of a question alike.

A stopped step, a sanitizer report and lost evidence keep the words and the quoted lines they had.

## Saved checks

**A check started before this keeps the report it had, word for word.** A check keeps the report format it
started with. The first format (`answer-first-v1`) and its version are untouched; this is a second one
(`answer-first-v2`), given to new checks only.

So span-lite's own report stays as it is. A new check of span-lite would read the new way.

## How to check it

```sh
PYTHONPATH=src:tests PYTHONDONTWRITEBYTECODE=1 python -m unittest test_report_says_why test_answer_first_report
```

The whole checks in them need the clang compiler and the app's installed packages, and are skipped without.

## What is proven

**No real check has been reported this way yet.** A real check that stops and goes on would show it.

The rest ran on one computer with the stand-in machines.

- **20 new self-tests** (`tests/test_report_says_why.py`).
  - Whole checks as span-lite's: the original lacks a test, a person goes on, and the Windows run differs
    only in the `.exe`, accepted before the run. The stop is told in the check's own words with what the
    person chose; the accepted run is not told as a failure; the first paragraph says the difference once;
    the test left out has its row; the limits say what was shown; the ZIP carries the same.
  - Both stops, one after the other: each system lacks a test the other has, and the report tells five runs.
  - What must not be said: a check that stops and is not gone on with says "Why" and no choice; a
    difference nobody accepted is still a run that did not pass; a test that failed is not said to be one
    the machine lacks.
  - The same finished check, read as one of the first format: the words it had.
  - The pieces: the first paragraph of another kind keeps every sentence; which run can be the accepted
    one; a run without its plan keeps the general cause; what a request to a model came back as; the two
    formats and their versions.
- **Every whole check of the first report's self-tests runs under both formats**
  (`tests/test_answer_first_report.py`, 40 self-tests). Where the words differ, each format is held to its
  own.
- **57 faults planted, one at a time. Each made at least one self-test fail in the end**, three of them only
  after a self-test was added. One more showed a choice worth changing: a failed build kept the older words
  although the check has better ones now, so it is told as the check tells it.
- **Saved reports read the same.** `tests/saved_runs_compare.py` makes the report of every saved check
  again with this code. On a copy of a real workspace (95 checks) all 573 entries are identical with `main`
  as it was before 4 December, and on the trial workspace, whose real checks since 4 December are of the
  first format, all 451 entries are identical with `main`.
- **Full self-tests:** 1701, OK (4 skipped). ruff, black, and mypy for Linux and for a Mac are clean. The new
  self-tests also load on Python 3.9, where the whole checks are skipped for want of the app's packages.

## What is not proven

- **A real check reported this way.** Any check started from now on is; none has been yet.
- **A real answer of a model that was refused or was a question**, in a report. The words are self-tested
  on the shape the app records; the whole checks here have a model that proposes a change.
- **The limits are as long as they were**, and still say some things in programmers' words ("A file probe
  assembled from pasted tokens requires explicit review"). Not touched here.
- **The page that shows a check's result** is unchanged. Only the PDF and `assessment.json` say more.
