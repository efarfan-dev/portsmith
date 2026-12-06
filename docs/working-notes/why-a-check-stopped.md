# A check that stops says why

Branch `claude/says-why-it-stopped`, from `main` on 5 December 2026.

## Why

On 5 December 2026 we checked 16 real libraries from Linux x64 to Windows x64, one check each. Eight
finished. Eight stopped. Two of the eight named a sanitizer's report. The other six said one of these, and
no more:

- "The target failed."
- "Original baseline did not pass. Review the recorded evidence before continuing."
- "GitHub finished without a final worker receipt."

Each time the reason was in the run's own records, and each time we had to dig it out by hand:

| Library | What the check said | What had happened |
| --- | --- | --- |
| optional-lite, span-lite | Original baseline did not pass | The plan named `test-cpplatest`, a test these projects add only on Windows. CTest on Linux had the other 4, and all 4 passed |
| xml.c | Original baseline did not pass | 2 of its 6 tests need valgrind. The Linux machine has none, and CTest did not run them |
| magic_enum | The target failed | The project built on Windows. Our own step after the build, which compiles each file again to keep its LLVM, stopped at a file the project never compiles: a test that must fail to compile |
| cxxopts | The target failed | Every test passed on Windows and printed the same. The two lists of tests differ in the `.exe`, and in where our own helper installed CMake, which one test is started by |
| tinyxml2 | GitHub finished without a final worker receipt | The build helper itself stopped with an error on Windows |

Four of these six are faults of ours, and one more is a limit of our machines. None of the messages told a
person that.

## What changed

A run that did not pass is now read for its reason, where Portsmith had none to give. Each reason is one
sentence made from the run's records.

**An original run** (after "Original baseline did not pass."):

> The plan names test-cpplatest, and CTest on the original has no test of that name. The 4 it has all
> passed.

> 2 of 6 tests did not run on the original: xml-test-c-valgrind, xml-test-cpp-valgrind. CTest could not find
> the program “valgrind”.

Tests that failed are named the same way, beside any that did not run.

**A target run** (in place of "The target failed."), the two above with "on the target", and:

> The project built. The step after the build, which compiles each file again to keep its LLVM for
> Portsmith's analysis, then stopped at test_configuration_compile_fail.cpp (exit 1), and the tests were not
> run. That step is Portsmith's own; it is not part of the project's build.

> Every test passed on the target and printed the same as on the original, but the two machines do not list
> the same tests. 5 of 6 tests are started by a different command; 3 of those differ only in the .exe that
> Windows adds; options_test_noexceptions_errors by “/home/runner/work/_temp/portsmith-cmake/…/cmake” on the
> original and “D:/a/_temp/portsmith-cmake/…/cmake.exe” on the target.

**A run that left no results**, when the helper's log ends in an error of its own:

> GitHub finished without a final worker receipt. Portsmith's build helper stopped with an error of its own:
> “UnicodeDecodeError: 'charmap' codec can't decode byte 0x81 in position 6706: character maps to
> <undefined>”. That is a fault in the helper, not in the project.

More than eight names are cut: the first eight, "and 3 more".

**The state that stops a check keeps the sentence** (`stopped_because`), as it keeps the other reasons, so
the message a check gets one step later, when no model is chosen, says it too.

## What it does not do

- **It changes no result.** A run that did not pass still did not pass. Nothing is offered or accepted
  because of a reason, and no decision opens that was closed.
- **It does not replace a reason Portsmith already gave**: the sanitizer's report, line endings, the `.exe`,
  numbers, clang-cl's reading of `-Wall`, a library a test could not find. Those come first, as before.
- **It does not guess.** A run whose records do not fit one of these cases is worded as it was. A target
  that printed something different still says "The target failed." A build that fails still says what it
  said.
- **It fixes none of the five.** They are written down below.

## What stays as it was

- **A saved check reads as it did.** The message of a check is saved when it stops, and is not made again.
- **No helper release.** This is in the app.

Seven older self-tests held the old words for a run made now. Five of them now hold the new words for the
same run: a test that fails beside a missing library, the same exit code on another system, an ordinary
failing test on the original, one on the target with no model connected, and the page right after a failed
target run. Two make a check "as it was saved before"; they now also leave out these reasons when they make
it, and still hold that it reads the same when opened.

## How to check it

```sh
PYTHONPATH=src:tests PYTHONDONTWRITEBYTECODE=1 python -m unittest test_why_a_check_stopped
```

## What is proven

- **Two real checks stopped with the new words.** On 5 December 2026 we ran optional-lite and xml.c again
  from Linux x64 through this branch, with helper v26 (1 build each, no AI request). Each stopped at its
  original run, as before, and said why:
  - optional-lite: "Original baseline did not pass. The plan names test-cpplatest, and CTest on the original
    has no test of that name. The 4 it has all passed. Review the recorded evidence before continuing."
  - xml.c: "Original baseline did not pass. 2 of 6 tests did not run on the original: xml-test-c-valgrind,
    xml-test-cpp-valgrind. CTest could not find the program “valgrind”. Review the recorded evidence before
    continuing."
- **The six real checks of that afternoon, read again.** We read their saved records through this branch,
  without building anything. Each gets the sentence quoted above for it: optional-lite, span-lite, xml.c,
  magic_enum, cxxopts, and tinyxml2 from its run's log on GitHub. Opened through this branch, the fifteen
  checks of that afternoon that are in the workspace say what they said when they were saved.

The rest ran on one computer with stand-ins.

- **29 new self-tests** (`tests/test_why_a_check_stopped.py`).
  - 22 are whole checks on the stand-in machines, one for each case above and for what must not happen: a
    reason Portsmith already gave is not replaced (line endings, the sanitizer, numbers, the `.exe`); a run
    that printed something different, a build that fails and a run with no results and no error are worded
    as they were; a run that matched has no reason; naming a reason opens no decision and offers nothing; a
    check that stopped before this reads as it did, for the original and for the target.
  - 7 hold each reader to its case on small records: which steps, which tests, which lists, and which
    line of a log.
- **45 faults planted, one at a time. Each made at least one self-test fail.** Four slipped past at first:
  a later build step that failed was called a step after the build; an original run whose list of tests
  could not be made was not named; a sanitizer's report or printed numbers on the target were replaced by
  the names of the failed tests; and an error line with no Python traceback before it was quoted. A
  self-test was added for each. Two more planted faults changed nothing, because the code they changed did
  nothing; that code is gone.
- **Saved checks read the same.** `tests/saved_runs_compare.py` on a copy of a real workspace (95 checks):
  all 573 entries are identical under this branch and under `main` as it was before 4 December.

## What is not proven

- **A real target run that stops with these words.** The two real runs above stopped at the original.
  magic_enum and cxxopts, which stop at the target, were read again, not run again: 2 builds each.
- **The helper's own error in a real message.** tinyxml2's was read from its run's log, not run again.
- **Other shapes of the same troubles.** A step of ours other than the LLVM step is named by its step name
  only. A list of tests that differs in its properties is said to, and no more.
- **Whether the words are clear to someone who was not there.** We wrote them for the cases we had dug out.

## A build that fails says its first error

Added on its own branch, `claude/a-failed-build-says-why`, on 6 December 2026.

That night we checked xml.c from Linux x64 to Windows x64. Its tests include `<alloca.h>`, which Windows does
not have, and the Windows build stopped there. That is exactly what a check is for. The check said only "The
target failed", and the line that said why was in a log.

A build that fails now quotes the first error the compiler, the linker or CMake printed:

> The project did not build on the target. The first error: “C:\mission-control-project\source\test\test-xml-c.c(23,10):
> fatal error: 'alloca.h' file not found”.

- **An error as each tool writes one**: Clang, GCC, clang-cl, Microsoft's compiler and linker (with their
  error numbers), LLVM's linker. A warning, a note, and a line that only has the word in it are not quoted.
- **CMake's first error** is quoted, with the two lines after it, when it is the step that sets the project
  up that failed.
- **Only a step that failed by itself.** A build stopped for time, or for what it printed, keeps the words it
  had. So does a build that printed no error line we know.
- The line is cut at 300 characters.
- The same holds for the original run.

A check that stopped before this reads as it did: the words are kept with the state that stops a check.

**Proven** on one computer with stand-in machines, on the real lines xml.c's Windows build printed: 12 new
self-tests (`tests/test_a_failed_build_says_why.py`); 19 faults planted one at a time, 18 caught (one after a
self-test was added) and one that showed a part of the pattern doing nothing, which was removed. One older
self-test held that a failed build is worded as it was; it holds the new words now.
Full self-tests: 1577, OK (4 skipped), on top of the branch for a test the target lacks. ruff, black, and mypy
for Linux and for a Mac are clean; the saved checks read the same (all 573 entries); the new self-tests load
on Python 3.9.

**Not proven**: a real run. A compiler in another language than English. An error printed only after more
than a log holds.

## What these runs showed that is still open

1. **The build helper reads CTest's results in the machine's own encoding.** On Windows that is not UTF-8,
   and tinyxml2's results stopped it. Needs a helper release.
2. **The helper's LLVM step stops at a file the project itself does not compile.** magic_enum has tests that
   must fail to compile. Needs a helper release.
3. **A test started by the CMake we install** counts as a difference between the machines (cxxopts). The
   folder we install it in is ours, like the build folder.
4. **A plan for Windows can name a test only Windows has** (optional-lite, span-lite), and the original on
   Linux then cannot pass. Planning.
5. **Tests that need valgrind** cannot run: our machines have none (xml.c).
6. **A sanitizer's report in a header of Windows itself** stopped fmt (`ucrt\wchar.h`). It is named
   correctly; it is not in the project's code.
