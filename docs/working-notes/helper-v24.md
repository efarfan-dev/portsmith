# Build helper v24

Branch `claude/helper-v24`, on top of `claude/helper-v23` (pull request 7), 4 December 2026.

**v24 was installed on the build repository on 4 December 2026, with the owner's yes.** It holds everything
v23 does, so one install was enough. Two real checks have run with it that day, SPSCQueue and fmt: see
"What the real runs showed".

## Why

Some of what a test prints changes from one run to the next on the same machine: a measured time, a random
seed, an address. Compared with the target, it looks like a difference between the two machines.

SPSCQueue's one test prints how long an iteration took. In three real checks it printed "5", "7" and
"7 ns/iter" on Linux x64, and "9", "12" and "9 ns/iter" on ARM64. Each check could only say that numbers
differed, and fail. Of the 21 real-library runs that had not passed by 2 December, 10 differed in ways that
are not about behaviour, and a printed time was one of the three kinds.

A person can accept such a difference (pull request 5), but has to take it on trust. v24 lets the original
show it.

## What v24 changes

**Each check of the original is run a second time, after all of them.** The first run of every check is as
it always was. The second run has the same command and the same input; CTest writes its record to a file of
its own. No build is repeated, only the checks.

**What the original printed differently on its own second run is set aside.** When a target's output
differs from the original's, each line is looked at:

- A *field* is a run of letters, digits and `. _ : + -`. A number, a time of day and an address are each
  one field.
- If the original's two runs have the same fields in a line but for some values, the target may differ in
  those values only. `took 5 ns/iter` and `took 7 ns/iter` allow `took 9 ns/iter`. They do not allow
  `took 9 us/iter`, and they do not allow another answer in the same line.
- If the line had another shape the second time (`took 1 min 3 s` and `took 59 s`), the target must keep
  what both runs begin and end with.
- A line more or less is a difference. So is a line ending, and so is a different exit status.
- A value the original printed the same twice is compared exactly, as before.

A check that differs only in this way **is not counted as different**. It is listed, with the first lines
that show it: the original's first run, its second run, and the target. The result says so in words:

> Part of what SPSCQueueTest printed changes from one run to the next on Linux x86-64 itself ("7 ns/iter",
> then "5 ns/iter"; Linux ARM64 printed "9 ns/iter"). That part was not compared.

The rule is written twice, as the comparison always was: in the helper, which compares a program's output
on GitHub's machine, and in the app, which checks the helper's answer and compares what each CTest test
printed.

**The second run decides nothing else.** Whether a check passed is its first run. A second run that fails,
or is stopped, does not fail the original and does not stop the run; it only proves nothing.

One limit is new in a request: `original_test_runs`. New results are made under comparison rules
`what-changes-by-itself-is-set-aside-v5`.

## What stays as it was

- **Nobody has to update.** v23 and v22 run every check v24 does. With them there is no second run, so
  nothing is set aside, and a time that differs is said as before.
- v23 is archived as it was written (`worker_versions/worker_whole_test_output_v23.zip`). It was never
  installed; if the owner installs it from pull request 7, the app on this branch knows it.
- A request made for v23, or for any helper before it, has no second runs. v24 reads it and does not run it.
- **A plan shows the commands it always did.** The second runs are shown only when the connected helper is
  v24, because only then will they be run.
- **A saved result reads as it did.** It names the rules it was made under, and under those rules a second
  run changes nothing.

## What it costs

The original's checks run twice, so the original run takes longer by the time its tests take. The builds
are not repeated. The 60-minute limit of a run is unchanged.

## How to check it

```sh
PYTHONPATH=src:tests PYTHONDONTWRITEBYTECODE=1 python -m unittest test_helper_v24 test_helper_v23 test_helper_v20 test_numbers_only
```

## What is proven

Everything here ran on this computer with stand-ins. No project code ran, no build ran on GitHub, and no AI
was asked anything.

- **32 new self-tests** (`tests/test_helper_v24.py`). The helper's own code writes each results package and
  the app checks it. Among them, four whole checks from Linux x64 to Windows x64 in which six of the
  project's tests and one program each print a time:
  - the time changes on the original's second run, and the check matches, with the lines listed;
  - a wrong answer beside the time still fails the check;
  - a time the original printed the same twice is still a difference;
  - second runs that fail stop nothing, and prove nothing.
- **The helper and the app decide the same** on 14 written cases and 3,000 made-up outputs.
- **24 faults planted, one at a time. Each made at least one self-test fail.** Four slipped past at first
  (a request made for v23 given second runs by the helper; a second run that ended differently still used
  as proof; a failing second run stopping the run; v23 missing from the helpers a check may run on). A
  self-test was added for each.
- **Saved checks read the same.** `tests/saved_runs_compare.py` on a copy of a real workspace (95 checks):
  all 573 entries are identical under `main` and this branch.
- The stand-in for GitHub's machines found a step by its command. A program's second run has the same
  command as its first, so the stand-in now gives the second step the second time. Every other self-test
  uses it as before.

## What the real runs showed

Both ran on 4 December 2026 on GitHub's machines, from Linux x64 to Linux ARM64, with no AI request.

**SPSCQueue (2 builds): nothing set aside.** The second run of its one test ran and passed; each run of the
test took 0.013 seconds. The original printed "7 ns/iter" on both of its runs, and the target printed
"11 ns/iter". A value the original prints the same twice is compared exactly, so the check stopped on the
time as it did before v24, and offered it to a person as numbers.

**fmt (2 builds): one line set aside, and twelve tests that stopped.**

- Everything its 23 tests printed was kept and compared, for the first time. 16 of them print more than
  the earlier 1,024 bytes; the longest printed 15,602. With helper v22 those 16 were not compared.
- The second run set one line aside: os-test printed "(4 ms total)", then "(5 ms total)" on the original, and
  "(3 ms total)" on the target.
- 12 other tests differed, and the check stopped. Every line shown was one of Google Test's own times, such
  as "[       OK ] chrono_test.format_tm (65 ms)" against "(35 ms)". The original had printed each of those
  the same on both runs.
- So fmt, which matched with v22 while most of its output went uncompared, stopped with v24. That is the
  more honest result, and a worse one to meet. The app now leaves Google Test's times out by name: see
  [Google Test's times](google-test-times.md).

**What this says about the second run.** It shows the values that happened to change between two runs made
one after the other on one machine. A time rounded to whole milliseconds or nanoseconds often does not.
Across separate checks the same machine kind printed 5, 7, 7, 8 and 7 ns/iter; inside one check it printed
7 and 7. The second run costs little and is right when it fires, but it is not enough for printed times.

**A mistake of ours that cost 2 more builds.** A first try of SPSCQueue ran on helper v22. A workspace keeps
the helper commit it last checked. We had installed v24 from another workspace, and this one went on asking
for the earlier commit without saying so. Checking the helper again in that workspace moved it to v24.

## What is not proven

- **Two real runs, and one line set aside.** See "What the real runs showed". We have not seen a real check
  that matched only because of its second run.
- **A test that changes what it leaves behind.** A test that writes a file on its first run may behave
  differently on its second. Then the second run proves nothing, or sets aside a line that did not need
  it. We have not looked for such tests in the trial libraries.
- **A real answer in a field that also changes by itself** is not compared, and cannot be by anyone. The
  result names the line and shows all three values, so a person can judge.
- A check with two harmless kinds at once (a time, and line endings) still fails: a line ending is a
  difference here.
- The Checks view marks such a check "Matched · part not compared" and shows the three values. That has no
  self-test of its own, and we have not looked at it in a browser.
- A sanitizer report that appears only on the second run is recorded and not acted on. mio's fault showed
  on Linux on 4 December and not on 2 December, so such a report would be worth showing; it is not yet.
