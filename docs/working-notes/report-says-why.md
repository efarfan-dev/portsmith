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

A failed build, a stopped step and a sanitizer report keep the words and the quoted lines they had.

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
