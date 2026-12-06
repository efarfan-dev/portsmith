# A check may go on without a test the original does not have

Branch `claude/tests-the-original-lacks`, from `main` on 5 December 2026.

## Why

A library's own tests are not always the same on every system. optional-lite and span-lite build one more
test where the compiler is Microsoft's, or reads as it does: `test-cpplatest`. Their build files decide that
in a way Portsmith cannot work out by reading them, so a plan for a Windows target names all five tests.

The original runs on Linux, which has four. On 5 December 2026 both checks stopped at the original run:

> Original baseline did not pass. The plan names test-cpplatest, and CTest on the original has no test of
> that name. The 4 it has all passed.

Since that afternoon the check says why. It still could go no further. Nothing was wrong with the four tests
Linux has, and there was no way to say "check those".

## What changed

**When the original lacks tests the plan names, and that is all that is wrong, the check offers to go on
without them.** The message ends "You can go on without it; the result will say so." and the page has one
button for it.

"All that is wrong" is held narrowly:

- every test CTest lists on the original is one the plan names;
- every one of them ran and passed;
- at least one test is left;
- the run kept its results, and the sanitizer did not stop it.

**What the choice does.**

- The plan now names the tests the original has. A note in the plan says which were left out and why.
- The original is built and tested again, by that one choice. It is a new run and is approved as one.
- The target then runs the same tests. A test left out is not run there either, though the target has it:
  there is nothing to compare it with.
- The result says so, and who chose it:

> 1 of the project's tests is not among the checks, at the person's choice: test-cpplatest. The original
> (Linux x86-64) has no test of that name, so there was nothing to compare, and it was not run on the target
> either.

**What it does not do.**

- **A test only the target lacks is not offered.** That is a difference between the two machines, which is
  what a check is for. It stops the check and is named, as before.
- **A test that failed, or did not run, is not offered.** Only a test that does not exist.
- **Not in a check shared with a model comparison**: both runs use one plan.
- **Nothing is chosen for anyone.** The check waits until a person chooses.

## What stays as it was

- **A check that stopped before this reads as it did**, and is offered nothing: the offer is made where the
  state that stopped the check recorded it. The optional-lite and span-lite checks of 5 December keep their
  words.
- **The message of a new check that stops this way** has one sentence more. One older self-test held the
  exact words and holds the new ones now.
- **No helper release.** This is in the app.

## How to check it

```sh
PYTHONPATH=src:tests PYTHONDONTWRITEBYTECODE=1 python -m unittest test_tests_the_original_lacks
```

The whole checks in it need the clang compiler and the app's installed packages, and are skipped without.

## What is proven

**Nothing here has run on a real machine yet.** optional-lite and span-lite from Linux x64 to Windows x64 are
the real runs that would show it: 3 builds each, since each original is run twice.

The rest ran on one computer with the stand-in machines.

- **18 new self-tests** (`tests/test_tests_the_original_lacks.py`).
  - Whole checks of a library from Linux x64 to Windows x64, where the stand-in CTest lists and runs the
    tests it is given by name, as the real one does. The check stops, says why and offers to go on. Going on
    names the other tests, notes it in the plan and runs the original again, with the choice kept beside
    what was offered. The check then finishes, the target was sent the same tests, and the result says what
    was left out and who chose it, also when it is read again. Two tests are left out together.
  - No offer when a test the original has failed; when the original lists a test the plan lacks; when it
    has none of the planned tests; when it passed; for a test only the target lacks. The choice takes no
    reason and no options. A check that stopped before this reads as it did and is offered nothing. Only
    the state that stopped the check keeps the offer.
  - The pieces by themselves: twelve ways the offer no longer holds (a later original run, a plan that no
    longer names the test, a check that is not waiting, and so on), twelve failed runs for which nothing is
    recorded, the sanitizer's report coming first, and the words for one test and for more.
- **35 faults planted, one at a time.** 34 made at least one self-test fail. The other showed a condition
  that could never matter (a run in which every planned test is missing lists no test at all, and is already
  left alone); it was taken out.
- **Saved checks read the same.** `tests/saved_runs_compare.py` on a copy of a real workspace (95 checks):
  all 573 entries are identical under this branch and under `main` as it was before 4 December.
- **Real checks read the same.** The 37 real checks of the trial workspace say, offer and show the same through
  `main` and through this branch. One of them stopped for a test the original lacks, before this; it has no
  offer.
- **Full self-tests:** 1512, OK (4 skipped). ruff, black, and mypy for Linux and for a Mac are clean. The new
  self-tests also load on Python 3.9.

## What is not proven

- **A real run.** See above.
- **The button as drawn.** Which checks are offered it, and what choosing it does, are self-tested. The
  page's own lines for it are not run by a self-test.
- **Why the original lacks the test.** Portsmith does not know. It may be right that Linux has no such
  test, as with optional-lite, or the project's build files may be wrong on Linux. The person who goes on
  decides that, and the result names them.
- **A plan that is wrong the other way**: a test the original has and the plan does not name. That is not
  offered; it stops the check as before.
- **A check shared with a model comparison** still can only stop.
- **Planning it right from the start.** The plan still names the test, and a person meets one stop. Reading
  the build files well enough to know which system has which test is not done here.
