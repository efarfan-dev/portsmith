# Google Test's times are not compared

Branch `claude/google-test-times`, from `main` on 4 December 2026.

## Why

Google Test prints how long each test, each suite and the whole program took:

```
[       OK ] chrono_test.format_tm (65 ms)
[----------] 42 tests from chrono_test (68 ms total)
[==========] 42 tests from 1 test suite ran. (68 ms total)
```

Those numbers change from run to run and from machine to machine. They say nothing about what the code
does.

Until helper v23, most of what a passing test printed was not kept, so these lines were rarely compared.
On 4 December 2026 we checked fmt from Linux x64 to Linux ARM64 with helper v24, and for the first time all
of what its 23 tests printed was compared. 12 tests differed and the check stopped. Every line shown was one
of these. The original's second run did not help: it had printed the same time twice.

A person could accept the difference as "numbers it printed". But a check should not stop for this at all,
and a person who accepts twelve such tests learns to accept without looking.

## What changed

**New results are made under comparison rules `google-test-times-are-not-compared-v6`.** They are v5 with
one thing more.

For a test that CTest ran, the number in a line of Google Test's that ends with a time is not compared:

- a test's line: `[       OK ]`, `[  FAILED  ]` or `[  SKIPPED ]`, ending in `(N ms)`;
- a suite's line, `[----------]`, or the program's, `[==========]`, ending in `(N ms total)`.

Everything else is compared as before:

- the rest of that line: the result, the test's name, how many tests ran;
- every other line, and how many lines there are;
- line endings, and how the test ended.

A check in which such times differed is listed in the result (`test_times`), whether it then matched or
not. The result says so in words:

> Google Test prints how long each test took. Those times differed in core-test and 12 more and were not
> compared.

The Checks view marks such a check "Matched · times not compared". The report's first line says in how many
checks.

It works together with the second run: a line the original prints differently by itself is still set aside,
next to the times.

## What stays as it was

- **A saved result reads as it did.** It names the rules it was made under, and under v5 and earlier a
  different time is a difference.
- **A program that CTest did not run** is compared whole. The build helper compares such a program's output
  too, and it has no rule for these lines. Giving it one is a helper release.
- **No helper release.** This comparison is made in the app. Helper v24 and earlier run every check as
  before.
- **Any other printed time**, such as SPSCQueue's "7 ns/iter", is still a difference a person may accept.

Three older self-tests named v5 as the rules new results are made under. They name the newest rules now,
and two of them also hold v6 to v5 word for word where no line of Google Test's is involved.

## How to check it

```sh
PYTHONPATH=src:tests PYTHONDONTWRITEBYTECODE=1 python -m unittest test_google_test_times
```

## What is proven

- **One real run.** On 4 December 2026 we checked fmt again from Linux x64 to Linux ARM64 through this
  branch, with helper v24 (2 builds, no AI request). It finished without stopping: "All 23 checks matched on
  Linux ARM64". Everything the 23 tests printed was compared. The result says: "Google Test prints how long
  each test took. Those times differed in core-test and 7 more and were not compared." The report's first
  line says the same for 8 checks. In a browser, the Checks view shows core-test as "Matched · times not
  compared" with its note.
- The check of fmt made a few hours earlier under v5 still reads as it did when we open it now: 12 tests
  different, stopped.

The rest ran on one computer with stand-ins.

- **A replay of the real fmt run.** We read the saved records of that run again under both rules. Under v5
  the replay gives exactly the comparison the run saved: 12 tests different, one line set aside. Under v6 no
  test is different, all 23 are compared, and 13 are listed as having times that were left out. The same
  replay of the real SPSCQueue run still gives a difference under v6, as it should: "7 ns/iter" is not a
  line of Google Test's.
- **20 new self-tests** (`tests/test_google_test_times.py`). They try to get more left out than a time:
  another test's name, another result, another unit, a decimal, another count of tests, another line ending,
  a line more, a line that only looks like one of Google Test's, a program CTest did not run, an earlier
  result. Three are whole checks with stand-in machines: one matches and says what was left out, one with a
  wrong answer beside the times still stops, and one made under v5 stops on the times as the real run did.
- **22 faults planted one at a time. Each made at least one self-test fail.** Two slipped past at first. One
  let a suite's line end the way a test's does; two cases were added for it. The other removed a step that
  turned out not to be needed, so we removed the step.
- **Saved checks read the same.** `tests/saved_runs_compare.py` on a copy of a real workspace (95 checks):
  all 573 entries are identical under this code and under `main` as it was before 4 December.

## What is not proven

- **One real run of one library.** fmt, once. In that run 8 tests had times that differed; in the run
  before it 13 did. How many differ changes from run to run, as the times do.
- **Google Test only.** Catch2, doctest and Boost.Test can print durations too, in other shapes. We have
  not seen one stop a real check, and have no rule for them.
- **Someone could print a line shaped like Google Test's with a real answer where the time goes.** The
  number would not be compared. We think no real program does; the rest of such a line is still compared.
- The mark in the Checks view and its note have no self-test of their own. We looked at them once, in the
  real check above.
- magic_enum, the other library that matched with v22, has not been run with v24.
