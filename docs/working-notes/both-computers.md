# Reading the code as both computers

Before any build, Clang now reads each file twice: as the original computer and as the target. Only
what is new on the target is reported. [Known bugs](../known-bugs.md) explains why, what it finds
and misses, and how we measured it.

**No real build or AI request ran.** Clang only read code, on one Mac. The check does not need a new
build helper.

## What changed

- `llvm_clang/platform_differences.py` starts Clang, compares the two readings and describes what is new.
  It runs after the checks we already had, with the same limits on time, output and the files Clang
  may open. A reading that opened any other file is thrown away.
- `llvm_clang/stand_in_headers.py` and `stand_in_cpp.py` declare names and types from system headers.
  We wrote them ourselves. They hold nothing that could be built or run.
- `local_analysis.analyze` takes `original`, and the Workbench passes it. Without it, or when both
  computers are the same, nothing is compared. The result is saved as `platform_differences`, and
  its findings are added to the others, with IDs that start with `platform-`.
- **The Workbench shows the findings.** They were sent to the model but not shown. We only noticed by
  looking at the page. If the first stage stopped only because the target's system header is not
  here, and the comparison read that file, the page no longer calls that a failure.
- Explanations on the page and in the PDF turn the new IDs into a file and line. The older kinds of
  IDs that were not turned into one still are not, so saved checks read the same.

## Saved checks

An analysis without `platform_differences` looks as it did before. `page_world.py` keeps one of its
runs like that, so the existing tests still cover it, and
`test_an_earlier_analysis_looks_as_it_did` compares the two on the same project.

## How to check it

```sh
PYTHONPATH=src:tests PYTHONDONTWRITEBYTECODE=1 python -m unittest test_platform_differences test_workbench_pages.WhatTheAnalysisFound
```

They need Clang, and the page tests need Chrome. `test_platform_differences` is on the list of tests
that Windows runs with Clang on (`tests-other-systems.yml`).

## Trying to break it

We planted 62 faults, one at a time: 51 in the check and 11 in what the page shows. The self-tests
noticed 60. The other two showed missing tests. One was the limit on how far we look for a record's name.
The other was a missing declaration of `fileno`, which would only have left files read in part. Both now have
a test that notices them.

We then found two ways to make the check slow by reading it again, not from a test. It went through a
shared header again for every file that includes it: 41 seconds in all for 64 files and 8 MB of headers.
It also looked for the end of the function again for every `fopen`: 35 seconds for 1,500 of them in one
file. Each file is now gone through once, which takes 12 seconds and
less than 2. These are single measurements, and other tests were running during some of them. The
results on real code are the same.

The new check also ran on Python 3.9, the oldest version we support. It found the same number of bugs in
sets 2 and 3, and reported nothing on their fixed versions. That was on the same Mac, with the same Clang.

## Trying the demo at projector sizes

We opened the demo at 1280 by 720, 1366 by 768 and 1920 by 1080. Nothing was cut off, but at the smallest
size the terminal opened at the end of the list, so the start of the first problem was out of sight. With many
problems only the last few would show. Now a list that does not fit opens at "Found N possible
problems." That line has to be a whole line of its own, so a project cannot choose the place by
writing the same words. Live output still follows its newest line. Once a person scrolls, the list's start no
longer decides the position, and "Jump to latest" goes to the end.

A test for that with 30 bugs said "Found 60 possible problems." In a file with no system header in the way,
the older check gives the same message for the same line. Now the new one, which says why it matters, is kept,
and it stays an error if the older one was. A message in a header that several files include was
also listed once for each of them. Other messages about the same line stay. 17 more planted faults were tried:
14 were caught, and the other three showed missing checks in the tests, which catch them now.

## What we learned

- **Two readings can differ for other reasons.** If Clang understands a line in only one reading, the
  message can look new. Unless both readings are complete, it has to name a type that really differs.
- **Other versions of Clang can word the same thing differently.** We accept the other wordings we
  know of, and tests check those as text.
- **Direction matters.** When `long` grows from 32 to 64 bits, nothing that fitted is cut short.
- **Windows still has some older names,** such as `fileno`. Only functions we are sure about are
  reported as missing.
- **Clang can include a project's own `windows.h` again and again** when the system's is not there. A
  stand-in for that name stops it.
- **A project can try to imitate our messages,** for example with `#warning`. Only messages that
  our own declarations cause are accepted.

## What we don't know yet

- Other versions of Clang, or this check on Windows or Linux. Their wording could differ, and then
  something could be missed.
- Other people's bugs, and false alarms on projects we did not use to build it.
- Whether the findings help a model.
- Very narrow windows cut off the message after Analyze, as they did before.
