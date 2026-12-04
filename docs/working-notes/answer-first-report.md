# A report that says the answer first

Branch `claude/clearer-report`, from `main` on 3 December 2026.

## Why

We read three saved reports the way a user would: mio, Mustache and termcolor. Each was one or two pages,
named the GitHub runs, and did not claim more than was shown. But each hid the answer.

- termcolor's said only **"Tests failed"**. Its one test had passed on both machines, and only the line
  endings differed. A reader would conclude the library fails on Windows.
- mio's, our best result, **never said what the bug was**. It did not quote the failure or show the one
  line that changed; it said "The ZIP contains Codex's changes". It listed "Target tests: failed" and then
  "Target tests: passed" with nothing to say a fix came between them.
- About two thirds of a page was limits, in words such as "check identities" and "JUnit record".

## What a report says now

For a check started from now on, in this order:

1. **The answer**, as the heading: "input_1 differed on Windows x64", "Build failed on Linux ARM64",
   "6/6 target checks passed on Linux ARM64". A run whose target just failed gets the same kind of heading,
   where it used to get "Tests failed".
2. **Why.** For every run that did not pass: what stopped it and the lines that say so. A sanitizer report is
   quoted. A build that stopped quotes its error lines. A failed test is named. Where outputs differ, the
   first line that differs is shown from both machines, with what cannot be seen written out
   (`hello\n` against `hello\r\n`). When a later change fixed it, the heading is "What went wrong before the
   change".
3. **What changed.** The model's explanation and the change itself, line by line, up to 80 lines. Or
   "Nothing. The source is as it was uploaded."
4. **What ran**, in order, each with its machine, how it ended, how many checks, and its GitHub run. A run
   that used the accepted change says so.
5. **Each check** by name: how it ended on each machine, and whether what it printed was the same, was
   different, or could not be compared.
6. **What reading the code found** before any build, up to ten findings with their file and line.
7. **What this does not show.** The same sentences about limits as before, as one section at the end.

Two sentences are left out where they would mislead. A check whose target did run is no longer told "Final
target build/tests were deliberately skipped", which the older report said after "Download so far". And the
page's own prompt ("Connect a provider for a repair proposal ...") is not printed as a limit.

Two more changes came from reading the first real report (below):

- **The first paragraph no longer begins with what each machine printed.** The older report starts a
  difference with up to 140 characters from each machine. In the real report the two starts read the same,
  were cut in the middle of a word, and filled half a page. The line that differs is quoted under "Why".
- **A target that was compared is not said to have no comparison.** The older sentence ends "Passing target
  tests alone does not provide an original comparison", right under the line that was compared. It now
  reads: "The target was compared with the original and is not the same. What differs is given above;
  nothing here shows the two behave the same." A check whose target never ran keeps the older sentence.

**For a tool:** `mission-control/assessment.json` in the ZIP gets a `report` part with every run, the cause of
each that did not pass, each check by name, and the differing lines.

## Saved checks

**A check started before this keeps the report it had, word for word.** The format is kept with a check from
its start (`report` in its root record, set by `journey.start`), and only a check that has it is written the
new way (`reports/answer_first.py`, `applies`). A check that reviews a translation keeps its report too.

The format is added to a check's record after the search for an identical check, so starting the same check
again still opens the one already there.

## How to check it

```sh
PYTHONPATH=src:tests PYTHONDONTWRITEBYTECODE=1 python -m unittest test_answer_first_report
```

To see that saved checks read as they did, follow [Compare saved runs](../saved-runs-compare.md) with `main`
and this branch.

## What is proven

- **Saved checks read the same.** We ran `tests/saved_runs_compare.py` on a copy of a real workspace (95
  checks) under `main` and under this branch: all 573 entries are identical, among them 51 saved reports
  compared paragraph by paragraph. The tool exits 1 on a copy we changed by hand, so it would have noticed.
- 27 new self-tests, with stand-ins for GitHub's machines and for the model. Among them: a check started
  before keeps its report and its version string.
- **One report from a real run, read by us.** On 4 December 2026 we checked termcolor from Linux x64 to
  Windows x64 on GitHub's machines (2 builds, no AI request), with this branch and the accept-a-difference
  branch together. The report led with the answer, quoted the line that differs with its line endings
  written out (`#b58900\n` against `#b58900\r\n`), and listed both GitHub runs. It also showed the two
  faults above, which we fixed and self-tested.
- **Two more reports from real runs, read after the fix** (the same night, the same two branches together):
  - SPSCQueue, Linux x64 to ARM64 (2 builds). Its first paragraph now reads: "Only numbers differ. Linux
    x86-64 printed “7 ns/iter”; Linux ARM64 printed “9 ns/iter”", then who accepted that and why.
  - Mustache, Linux x64 to ARM64, with a model's change (3 builds, 3 AI requests). The heading is "One check
    matched on Linux ARM64". "What went wrong before the change" quotes the three compiler errors that
    stopped the ARM64 build (`implicit conversion changes signedness: 'const wchar_t' to 'int'`). "What
    changed" gives the model's explanation and the change line by line. Both runs are listed, and the
    second is marked as using the change. This is the case mio's saved report told worst.
- Thirteen faults planted one at a time each made at least one self-test fail. The first eight: every check getting the new
  report, a run that happened said to be skipped, a carriage return not written out, code losing its columns,
  the sanitizer not named, no run marked as using the change, a fixed failure still headed "Why", and the
  format making an identical check look new.
- We made five reports from stand-in checks (a match, line endings, a real difference, a failed build, a
  repaired check) and read each one. Seven things we fixed after reading them, such as backslashes written
  twice and a change that had lost its indentation.

## What is not proven

- **Three reports from real runs**, each of a check with one test. A long list of tests, and a failed test
  in a real CTest log, have not been read in a real report.
- In the Mustache report the three requests to the model each read "response received". The first answer
  was refused for its form and the second was a question; the report does not say so.
- The limits still take most of a page, and one sentence in them ("No application was linked or executed.
  Runtime behavior remains untested") is about reading the code before any build. It reads oddly under a
  list of runs.
- The page that shows a check's result is unchanged. Only the PDF and `assessment.json` say more.
- **The older, project-level report is unchanged** (`reports/pdf.py`). It belongs to the older manual page.
  Projects opens the Workbench for a project that has a guided check, so a person does not normally meet
  it there; reached directly, it says "Not run" for every step of a guided check, because it reads only
  the older page's records.
- The whole-check self-tests were not run on Python 3.9 on our Mac, which has no packages for it. The code
  parses as 3.9.
