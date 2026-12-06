# Line endings and the .exe can be accepted when a run is approved

Branch `claude/chosen-once`, from `main` on 5 December 2026.

## Why

Two differences between Windows and the other systems are not about what code does:

- **Line endings.** A program on Windows writes `\r\n` where Linux writes `\n`.
- **The `.exe` on a program's name.** CTest lists `test-reader.exe` where Linux lists `test-reader`.

Since 3 December a person may accept either, after a run stopped on it. It is still one stop for every
Windows run of such a project, and the person can only say the same thing each time.

- Of the 21 real-library target runs that had not passed by 2 December, 10 were differences of this harmless
  sort.
- On 5 December cJSON was the first real check to finish on Windows after a person chose Microsoft's
  compiler and the build's libraries. It still took a third stop after the run: the `.exe` on its test
  programs, which every Windows run of cJSON will have.

A person who knows this about Windows should be able to say so once, when they approve the run.

## What changed

**The step that approves a target run has two new choices**, shown when one of the two machines is Windows:

> If Windows' own way of writing is the only difference
>
> - Its line endings (\r\n against \n)
> - The .exe on the project's own test programs

Neither is ticked unless the person ticks it.

**What a tick does.** If the run then differs from the original only in a kind that was ticked, the check
does not stop. It goes on to its downloads, as it does when a person accepts the difference after the run.
No model is asked, and a review of a failed run is not waited for.

**The comparison is as exact as before.**

- The run did not match, and nothing says it did. `matched` stays false.
- The result has the same heading as a difference accepted after the run, such as "Only line endings differ
  on Windows x64 · accepted".
- The result says who accepted it and when:

> Ada said before the run that a difference only in its line endings (\r\n against \n) is accepted. The
> target differs from the original only in that, in input_1.

**What a tick does not do.**

- **Anything else in the run still stops it.** A real difference beside the line endings is a real
  difference, and the check stops as it always did.
- **Another kind is not covered.** If line endings were ticked and the run differs only in the `.exe`, the
  check stops and offers the `.exe`, as before.
- **It covers one run.** The approval of a later run of the same check says for itself what it accepts.
- **Numbers cannot be ticked.** A printed number may be a time or a wrong answer. A person has to see it
  and give a reason, as before.
- **Not in a check shared with a model comparison**, where nothing can be accepted after a run either.

## What stays as it was

- **An approval that ticks nothing** is what it always was: a run that differs only in line endings stops
  and offers them.
- **A saved check reads as it did.** No approval saved before this names a kind, so no saved run is read
  as accepted.
- **A check saved while it waited to be approved** shows the two choices when its approval step is opened.
  Its run is still to be made, and nothing is ticked.
- **A difference accepted after a run** reads as it did, word for word.
- **No helper release.** This is in the app.

## How to check it

```sh
PYTHONPATH=src:tests PYTHONDONTWRITEBYTECODE=1 python -m unittest test_accepted_before_the_run test_accept_difference
```

Five of these self-tests run the page's own code with `node`, and are skipped where there is none.

## What is proven

- **Two real runs, and neither stopped.** On 5 December 2026 we checked argh from Linux x64 to Windows x64
  through this branch, twice, with helper v26 (2 builds each, no AI request). The first:
  - We approved the Windows run in the page itself. The two choices were there, neither ticked. We ticked
    line endings and approved.
  - The run differed from the original only in the line endings of its one check.
  - The check went from the run straight to its downloads and finished: "Only line endings differ on Windows
    x64 · accepted". It never waited.
  - The result says: "Local user · interactive browser said before the run that a difference only in its
    line endings (\r\n against \n) is accepted. The target differs from the original only in that, in
    project_test_program." It does not say the run matched.
  - The day before, the same library stopped at this point and waited for a person.
- **The first run showed a gap, and the second is on the code that closed it.** In the Checks view the
  finished check's one check said "Different" and no more. A run that stops a check records which checks
  differ only in line endings, and the view reads that record. A run that does not stop recorded nothing.
  It keeps the same record now. The second run, approved through the app's own decision with line endings
  named, finished the same way, and the view shows its check as "Line endings differ" with the note. The
  first run reads as it was made.

The rest ran on one computer with stand-ins.

- **30 new self-tests** (`tests/test_accepted_before_the_run.py`).
  - 14 are whole checks from Linux x64 to Windows x64: the run keeps the record the Checks view reads, and
    that view's own code then marks each check; line endings ticked and the check finishes; the
    `.exe` ticked and it finishes; both ticked; a model is not asked and a review is not waited for; a real
    difference still stops; another kind than the one ticked stops and is offered as before; nothing ticked
    is as it always was; a run with no difference has nothing accepted; numbers, unknown kinds, a kind named
    twice and other shapes are refused; so is naming a kind with any other decision.
  - 12 hold the pieces to which approval counts: the latest one, of this source, of a target run, that
    named the kind, in a check not shared with a model comparison, for a run whose results are confirmed.
    They also hold what a check shows to the approval itself, not to the state that points at it.
  - 4 run the approval step's own code: where the choices are shown, and what is sent with the approval.
- **40 faults planted, one at a time. Each made at least one self-test fail**, the first time it was
  planted. One was mistyped, changed nothing, and was planted again.
- **Saved checks read the same.** `tests/saved_runs_compare.py` on a copy of a real workspace (95 checks):
  all 573 entries are identical under this branch and under `main` as it was before 4 December.

## What is not proven

- **One real library.** argh, twice, with line endings.
- **The `.exe` choice in a real run.** It is self-tested. cJSON is the real project that has it, and a run of
  cJSON to Windows is 4 builds.
- **The choices as drawn.** Which choices are shown and what is sent are self-tested. How they look is not;
  we looked once, in the real run above.
- **Whether a tick will be thought about.** Nothing is ticked for anyone, and the result names who ticked.
- **Nothing is remembered.** The next check of the same project asks again.
- The project's run history does not say that a difference was accepted. That page is older than this
  change.
