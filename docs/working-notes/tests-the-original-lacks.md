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

- **A test only the target lacks was not offered at first.** We took that for a difference between the two
  machines, which is what a check is for. The first real run showed otherwise; see "When it is the target
  that lacks a test" below.
- **A test that failed, or did not run, is not offered.** Only a test that does not exist.
- **Not in a check shared with a model comparison**: both runs use one plan.
- **Nothing is chosen for anyone.** The check waits until a person chooses.

## The same choice for tests that need a program the original lacks

Added on its own branch, `claude/tests-whose-program-is-missing`, the same night.

xml.c runs two of its six tests under valgrind. Our build machines do not have valgrind. CTest could not
start those two, the other four passed, and on 5 December the check stopped at its original run:

> Original baseline did not pass. 2 of 6 tests did not run on the original: xml-test-c-valgrind,
> xml-test-cpp-valgrind. CTest could not find the program “valgrind”.

The same choice is now offered there: go on without those tests. It is held as narrowly:

- CTest itself says, for each test that did not run, that it found no such program
  ("Unable to find executable: valgrind"), and it is the same program for all of them;
- the program is named by a bare name, so it is one the machine is expected to have, and it is not one of
  the project's own programs;
- every planned test is listed and no other, every other test ran and passed, and at least one did.

The result then says which tests were left out and which program they needed:

> 2 of the project's tests are not among the checks, at the person's choice: xml-test-c-valgrind,
> xml-test-cpp-valgrind. They need the program valgrind, which the original (Linux x86-64) does not have, so
> they could not run there, and they were not run on the target either.

This does not put valgrind on our machines. It lets a check of such a project go on with the tests that can
run on both machines, and say so.

## When it is the target that lacks a test

Added on its own branch, `claude/tests-the-target-lacks`, on 6 December 2026, after the first real run.

optional-lite took the choice above on real machines: `test-cpplatest` was left out, and the original then
passed its four tests. The Windows run stopped:

> The plan names test-cpp11, and CTest on the target has no test of that name. The 3 it has all passed.

Windows has no `test-cpp11`, as Linux has no `test-cpplatest`. Each system has a test the other lacks, by the
project's own build files. We had left this case out on purpose, and were wrong: such a check could never
finish.

**The same choice is now offered at the target's stop**, as narrowly held: every test CTest lists on the
target is one the plan names, each ran and passed, the run kept its results, and the sanitizer did not stop
it. The message says what choosing it costs: "You can go on without it: the original is then tested again
without it, and the result will say so."

**What the choice does there.**

- The plan names the tests both machines have, with a note.
- **The original is tested again first.** Its recorded run holds the test that is now left out, and the two
  machines must have run the same tests to be compared.
- The target is then approved and tested again, as any target run is.
- A target run is compared with the latest original run that passed.
- The result names every test left out, where it was missing, and who chose that.

A check may meet both stops, one after the other, as optional-lite does: five runs in all.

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

**Two real checks took the first choice, on 6 December 2026** (Linux x64 to Windows x64, helper v29).

- **optional-lite.** The original stopped as before and the check offered "You can go on without it".
  Chosen, it left `test-cpplatest` out, ran the original again, and the original passed with its four
  tests. The Windows run then stopped for `test-cpp11`, which Windows lacks (3 builds). That stop is what
  the target's choice is for.
- **span-lite.** The same stop and the same offer. We pressed "Go on without it" in the page itself, and the
  original ran again (2 builds). Its Windows run was held back until the target's choice existed.
- **The button as drawn** was seen and pressed in that real check.

The target's choice has not run on a real machine yet: optional-lite and span-lite, taken up where they
stopped, would show it (2 and 3 builds).

The rest ran on one computer with the stand-in machines.

- **18 new self-tests** (`tests/test_tests_the_original_lacks.py`), and 7 more for a missing program (see
  below).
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
- **For tests that need a missing program: 7 more self-tests.** Whole checks as xml.c: the check stops, says
  why and offers to go on; going on leaves the tests out, the check finishes, the target was sent the same
  tests, and the result names the program; one test is worded as one; no offer when another test failed,
  when two programs are missing, when the program is named by a path, or when every test needs it. And the
  pieces: fifteen runs for which nothing is recorded, and a program the project builds itself.
- **23 more faults planted, one at a time.** 22 made at least one self-test fail, two of them only after a
  self-test was added. One changed nothing that can happen, and was replaced by one that does.
- **For the target's choice: 11 more self-tests**, and one older one replaced. Whole checks: the check stops at
  the target, says why and offers to go on; going on tests the original again and then the target, and the
  result says so; as optional-lite, each system lacks a test and the check finishes with those both have,
  in five runs; no offer at the target when a test it has failed, or when it lists a test the plan lacks; a
  check that stopped at its target before this reads as it did. And the pieces: the offer at the target as
  recorded and seven ways it no longer holds, what the state a person meets carries, nine failed target
  runs for which nothing is recorded, and the words.
- **19 more faults planted, one at a time. Each made at least one self-test fail**, four of them only after
  a self-test was added.
- **Saved checks read the same.** `tests/saved_runs_compare.py` on a copy of a real workspace (95 checks):
  all 573 entries are identical under this branch and under `main` as it was before 4 December.
- **Real checks read the same.** The 37 real checks of the trial workspace say, offer and show the same through
  `main` and through this branch. One of them stopped for a test the original lacks, before this; it has no
  offer.
- **Full self-tests:** 1512, OK (4 skipped). ruff, black, and mypy for Linux and for a Mac are clean. The new
  self-tests also load on Python 3.9.
- **Full self-tests with the missing-program choice:** 1519, OK (4 skipped), and the same linters and type
  checks clean.
- **Full self-tests with the target's choice:** 1565, OK (4 skipped), with that day's `main` merged in (build
  helper v30). The same linters and type checks are clean, the saved checks read the same (all 573 entries),
  and the changed self-tests load on Python 3.9.
- **One real check finished through it**: span-lite from Linux x64 to Windows x64 on 6 December 2026, both
  stops met, the button pressed in the real page. The result names both tests left out and where each was
  missing. It took 7 builds in all for that one check.

## What is not proven

- **More real runs than these.** Two libraries of one family, by the same author.
- **The button by a self-test.** It was seen and pressed in a real check. The page's own lines for it are not
  run by a self-test.
- **Why the original lacks the test.** Portsmith does not know. It may be right that Linux has no such
  test, as with optional-lite, or the project's build files may be wrong on Linux. The person who goes on
  decides that, and the result names them.
- **A plan that is wrong the other way**: a test the original has and the plan does not name. That is not
  offered; it stops the check as before.
- **A check shared with a model comparison** still can only stop.
- **Planning it right from the start.** The plan still names the test, and a person meets one stop. Reading
  the build files well enough to know which system has which test is not done here.
