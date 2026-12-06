# Build helper v28: our CMake is one place, and a step may print any bytes

Branch `claude/helper-v28`, from `main` on 5 December 2026, on top of [build helper v27](helper-v27.md).
Installed in our build repository the same evening, with the owner's yes, and run on a real machine.

## Why

On 5 December 2026 we checked 16 real libraries from Linux x64 to Windows x64 with helper v26
(see [the real results](../real-projects.md)). cxxopts built on Windows, all six of its tests passed and
printed what they printed on Linux, and the check still stopped.

**cxxopts.** Two of its six tests are started by CMake itself, with a script of the project's:

```
cmake -DPROGRAM=<build>/test/options_test_noexceptions -P <source>/test/check_no_exceptions.cmake
```

CTest lists the full name of the CMake that will run. It is the CMake the build helper installs, and the
helper puts it in a folder of its own, which has a different name on each system:

```
/home/runner/work/_temp/portsmith-cmake/lib/python3.12/site-packages/cmake/data/bin/cmake
D:/a/_temp/portsmith-cmake/Lib/site-packages/cmake/data/bin/cmake.exe
```

So the two machines' lists of tests could not be the same, whatever the project did. That folder is ours,
as the build folder is. Someone who builds cxxopts anywhere else has another one.

The same two tests are handed their program in an argument, and on Windows that program is
`options_test_noexceptions.exe`. That is the `.exe` on one of the project's own test programs, which a person
may accept. We read it only where it was the first word of a test's command.

**A step that prints bytes that are not UTF-8.** The helper and the app both read what a step prints as
UTF-8, strictly. A program that prints a byte in another encoding would have stopped the helper with a Python
error, and the run would have left no result. No real run has met it. It is the same kind of fault as the
one v27 fixed for CTest's results, so we fixed it before one does.

## What changed

**The CMake the build helper installs is one place.** Each run's report already names the CMake the helper
found and ran. When the two lists of tests are compared, a word of a test's command that is exactly that
CMake, in that run's own folder, is read as `{helper-cmake}`. The same holds for `ctest` and `cpack` from the
same folder.

- On Linux and macOS the word must be the name exactly as the report has it.
- On Windows a file is the same in either capitals and with either slash, so it is compared that way.
- Only a whole word is read. Our CMake's name inside a longer argument is compared as it is.
- Nothing is rewritten in what a run recorded. The report and the list CTest gave keep each machine's real
  name; the place is read when they are compared.

Everything else is compared as before: every other word of the command, the test's name, its properties.

**What is not taken for it.**

- Another CMake, such as one the project found for itself (`/usr/bin/cmake`).
- Our CMake on one machine and another on the other.
- `cmake` on one machine and `ctest` on the other.
- A folder beside ours, another drive, or a name that only begins like ours (`cmake.exe.bak`).
- Anything, where a run's report does not say where its CMake is.

**The `.exe` on a built program that is named in an argument** is the `.exe` on one of the project's own test
programs. A run that differs from the original only in that can be accepted by a person, when they approve
the run or after it, exactly as when the program is the first word.

- Only a program in the build folder is read this way: the whole argument, or what follows its first `=`.
- An `.exe` at the end of any other argument is still a difference: a word, a file of the source, a file in
  another folder.

**A step may print bytes that are not UTF-8.** A byte that is not UTF-8 is kept as its number (`\x81`),
as v27 does for CTest's results. The bytes themselves are kept beside it, as always, with their fingerprint.

- Two different bytes read as two different things.
- A program could also print the four characters `\x81`. So where either machine printed such a byte, text
  that reads the same counts as the same only if the two fingerprints are the same too. A check that stops
  for this says so: "input_1 printed text that reads the same on both machines, but not the same bytes."
- The LLVM step keeps what a compiler prints the same way. Microsoft's compiler writes its messages in the
  machine's own encoding.

**Comparison rules v8: a byte kept as its number is not a number.** Two different bytes read as `\x81`
against `\x82`. Under the rules before, that was offered to a person as "only numbers differ". It is not a
number anyone can weigh: the two machines printed different bytes. Under `a-kept-byte-is-not-a-number-v8`
the two digits of such a byte are not a number. Every other number in the line still is. This also covers
CTest's results, where v27 keeps bytes the same way.

## The release

- The helper is `native-cmake-one-place-v28`.
- v27 is archived exactly as pull request 22 holds it (`worker_versions/worker_results_as_written_v27.zip`).
- **One limit is new**: `helper_cmake_places` (1). No command changed. A request made for v26 or v27 keeps
  its limits and is compared as it was: its two lists of tests name each machine's CMake in full.
- A workspace connected to v27 or v26 goes on working and can start new checks. A self-test holds that
  for a check with the project's own tests, which is where we got it wrong for v27 at first.
- Two files of the helper changed: `backend/app/project_ci.py` and `tools/ci/project_execution.py`.

## What stays as it was

- **A saved result reads as it did.** It is read by the rules it was made under.
- **A check that stopped before this reads as it did.** An offer to accept a difference is made where the
  state that stopped the check recorded it, and no saved state gains one.
- **Output that is UTF-8** reads back to exactly its bytes, and nothing changes for it.
- **With v27 or v26** a test started by our CMake still counts as a difference, and a step that prints
  other bytes still stops the helper. A workspace gets both fixes when its owner installs v28.

## How to check it

```sh
PYTHONPATH=src:tests PYTHONDONTWRITEBYTECODE=1 python -m unittest test_helper_v28 test_program_suffix
```

The whole checks in it need the clang compiler and the app's installed packages, and are skipped without.

## What is proven

**One real run, and it finished.** On 5 December 2026, with v28 installed, we checked cxxopts again from
Linux x64 to Windows x64 (2 builds, no AI request), with the `.exe` accepted as the run was approved.

- Both machines' lists of tests name `{helper-cmake}` where, earlier that day, each named its own folder.
- The lists then differ only in the `.exe`: on three test programs, and on the program handed to each of
  the two tests that CMake starts.
- The check went from the run to its downloads and finished: "Only the .exe on test programs differs on
  Windows x64 · accepted". It is not said to have matched.
- **The page was wrong about two tests, and is corrected.** It showed the two tests that CMake starts as
  "Different" with no reason: the page read the `.exe` only on a command's first word, as the app did before
  this change. It reads a built program named in an argument now, by the same rule, and two self-tests run
  the page's own code on such a check.

The rest ran on one computer, where the stand-in GitHub runs the helper's own code.

- **cxxopts' real lists of tests, read again.** We took the two lists CTest gave on 5 December, and the
  CMake each run's report names, from the saved check. With both parts of this change they differ only in the
  `.exe` on the project's own test programs. Before, they were not the same and nothing could be accepted.
- **42 self-tests** (`tests/test_helper_v28.py`): 40 when the release was merged (this note first said 41,
  a miscount) and two more for the page.
  - The release: v28 is new and v27 an archive; one limit is new; no command changed; a request made for
    v27 still reads, and the new helper does not run it; a workspace on v27 or v26 is not told to update, and
    a check it starts is sent with that helper's own limits.
  - Which words are our CMake, asked of the app's code and of the helper's copy with the same table: the
    exact name on Linux; either slash and capitals on Windows; and about forty words that are not it.
  - Whole checks from Linux x64 to Windows x64. A test started by our CMake matches. As cxxopts, the check
    finishes when the `.exe` was accepted as the run was approved, and stops and offers it when it was not.
    Another CMake is still a difference; so is ours on one machine only; so is everything where a report
    does not name its CMake. One finished run is compared again in fourteen other shapes, each by the app
    and by the helper's code, which must agree. A request with v27's limits is compared as v27 did.
  - The `.exe` in an argument: three shapes that are a built program, and fourteen that are not. The first
    word of a command is read as it always was.
  - Bytes that are not UTF-8, in whole checks: the run has a result and the bytes are kept; two different
    bytes are a difference and are not offered as numbers; a byte against its own number written out is a
    difference whichever machine printed the byte, for the app and for the helper alike; UTF-8 reads as it
    always did; line endings are still offered where they are all that differs; a record with no fingerprint
    of its own is compared by its text, as before. The LLVM step keeps what a compiler printed.
  - Comparison rules v8: seven pairs of lines that are no longer numbers only, five that still are, seven
    kinds of output with no such byte that read under v8 as under v7, and a result made under an earlier
    rule read as it was made.
- **84 faults planted, one at a time. Each made at least one self-test fail.** Three slipped past at first,
  and each got a self-test: the guard against a byte and its number written out asked only one machine; the
  first word of a command could have been held to the build folder, which it never was; and a workspace on
  v27 could have been refused when its check was sent, which starting a check does not show. A fourth
  showed a condition that could never matter, and it was taken out.
- **Saved checks read the same.** `tests/saved_runs_compare.py` on a copy of a real workspace (95 checks):
  all 573 entries are identical under this branch and under `main` as it was before 4 December.
- **Real checks read the same.** We read the 27 real checks of the trial workspace (the sixteen of
  5 December among them, cxxopts as it stopped) through `main` and through this branch: what each says,
  what it offers, its result and its target runs are identical.
- **Full self-tests:** 1472, OK (4 skipped), with the corrected v27 branch merged in. ruff, black, and mypy for
  Linux and for a Mac are clean. The new self-tests also load on Python 3.9.

## What is not proven

- **More than one real run.** cxxopts, once.
- **macOS.** No library has been checked on a Mac yet. If CTest there names our CMake by another path than
  the report does (through a link, say), nothing is read past and the check stops as it does today.
- **Our CMake's name inside a longer argument**, such as `-DCMAKE_COMMAND=<our cmake>`, is still a
  difference. No real project has shown it.
- **A built program named some other way**: by a relative name, after a second `=`, or in a list of
  names. Its `.exe` is still a difference.
- **A real program that prints bytes that are not UTF-8.** None of our 29 trial libraries has, in a run that
  got that far.
- **CTest's own results.** CTest's file has no fingerprint for each test. A byte kept as its number and
  those four characters written out read the same there, as with v27.
- **What a person is shown.** The verdict holds a byte and its number written out apart, and the check
  says so in words when it stops. The page's list of which checks printed something different is made from
  the text, and does not name such a check.
- **An original brought from another computer** (a capture kit) is compared by its own code, which this
  does not change.
