# jsoncpp: one test program, and two tests a script runs

Branch `claude/one-test-program`, from `main` on 6 December 2026.

## What we measured first

On 6 December we gave Portsmith ten libraries it had never seen. Planning set up two of them on its own.
jsoncpp was one of the eight it did not: its plan stopped at "Select the existing CMake executable target
... multiple or no literal targets were detected", and nothing else was in the way.

jsoncpp declares three tests. We read its build files as text and found two lines we had read wrongly.

**1. CMake's word for an emulator.** Its unit tests are one program:

```cmake
add_test(NAME jsoncpp_test
    COMMAND ${CMAKE_CROSSCOMPILING_EMULATOR} $<TARGET_FILE:jsoncpp_test>
)
```

The first word is CMake's own name for a program that runs a build made for another kind of machine. Our
builds are made on the machine they run on and set no such thing, so CMake drops the word and the test runs
`jsoncpp_test`. We took the word itself for the program, so the test seemed to run something the project
does not build.

**2. A name copied from a package we do not fetch.** The other two tests hand a second program to a Python
script. They sit behind a name of the project's own:

```cmake
find_package(Python3 COMPONENTS Interpreter)
set(PYTHONINTERP_FOUND ${Python3_Interpreter_FOUND})
...
if(PYTHONINTERP_FOUND)
    add_test(NAME jsoncpp_readerwriter COMMAND "${PYTHON_EXECUTABLE}" -B ... $<TARGET_FILE:jsontestrunner_exe> ...)
```

Portsmith does not fetch outside packages unless a person sets that up, and it builds with Python3 kept
off. So `Python3_Interpreter_FOUND` is never true, the copy is never true, and these two tests are never
built on our machines. We already knew that for a test behind `if(Python3_FOUND)`. We did not follow the
copy, so we planned for two tests that would not exist.

Together: three tests that seemed to run two things the project does not build, and no program to keep.

## What changed

Both changes are in how a plan is written. The build helper did not change.

- **The emulator word is dropped** when it is the first word of a test's command, as CMake drops it. Only
  that exact word, and only in front. A project that sets an emulator itself keeps it.
- **A copied found-name is followed.** A test behind a name is set aside as "only built when a package
  Portsmith does not fetch is found" when every build file in the project, read as text, gives that name
  one value only: the found-name of such a package, or of one part of it (`Python3_Interpreter_FOUND`).
  The answer is no when the name gets any other value anywhere, in any build file, reached by the build or
  not; when any other command is handed the name (`option`, `list`, `unset`, a function of the project's);
  when some `set` writes to a name put together from pieces; when the found-name itself is set by the
  project; when the name is the found-name of a package that is found some other way; or when a build file
  cannot be read as text.

What we do not see: a name put together piece by piece inside one variable and then set through that
variable. Such a test would be built and not compared. The plan's note names every test set aside, so a
person can see it.

## What it does on the real ZIPs

No build and no AI request was used. We planned all 39 trial libraries with `main` and with this branch,
for Windows and for ARM Linux, and compared a fingerprint of each whole plan.

- **jsoncpp is now set up**, for both. `jsoncpp_test` is the program that is built, kept and checked. The
  plan says: "2 tests are only built when a package Portsmith does not fetch is found
  (jsoncpp_readerwriter, jsoncpp_readerwriter_json_checker), so they are not among the checks."
- **The other 38 plans are the same, byte for byte**, for both.
- Planned with nothing left to choose, of the 39: for Windows 28 before and 29 after; for ARM Linux 27
  before and 28 after. Of the ten new ones: 2 before and 3 after.

That last count is no longer a fair one for this cause. We read why jsoncpp stopped and then fixed it, so
it is not unseen any more.

## We tried to break it

We planted 32 faults in the two rules, one at a time, and ran the self-tests against each.

- 27 made a self-test fail at once.
- 4 slipped, and each showed a self-test we had not written: a part's found-name of a package that *is*
  fetched; a found-name the project sets itself where planning cannot tell whether that line runs; a name
  the project never sets at all; and jsoncpp's own second way of asking (`find_package(PythonInterp 3)` in
  an `else()`), which our small copy of jsoncpp had left out. We added the four, planted the faults again
  and watched each fail.
- 1 changes nothing a self-test could see: dropping the emulator word anywhere in a command instead of
  only in front. The program a test runs is its first word either way.

## What we found after it was merged

The same evening we planned jsoncpp through the running app, the way a person would, and looked at the
list of checks. The plan was ready, and beside `jsoncpp_test` the list held four checks with made-up input
(`input_1` to `input_4`). Made-up input is for a command-line program. Fed to a test program it means
nothing.

The cause: the list of checks decides by itself whether the program is the project's own test program, by
reading each test's command, and it still took the emulator word for the program. Our self-tests had read
the plan and never the list.

Fixed on branch `claude/jsoncpp-own-tests`: a test's command is now read in one place
(`cmake_reading.command_of`), and the plan and the list of checks both ask there. With it, jsoncpp's list
holds its one test and nothing else.

We then listed the checks all 39 trial libraries would get, with `main` and with the fix. Only jsoncpp's
list changes, all 39 plans are the same byte for byte, and no library has one of its own tests beside
made-up input. Nine faults planted in the fix: eight failed a self-test at once, one slipped (the short
form of `add_test` losing its first word) until we added a self-test for it.

Saved checks, recorded again with `main` and with the fix on copies of the same two workspaces: 573 of
573 the same; 490 of 493 the same, and the 3 that differ are again the plan Portsmith would now write for
jsoncpp, for three targets.

What this says about the first change: "jsoncpp is now set up" was true of the plan and not yet of the
check a person would have started. It would have run, with four checks that mean nothing in it.

## How to run it

```
PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1 python -m unittest discover -s tests -p "test_jsoncpps_tests.py"
```

25 self-tests since the fix above. They load on Python 3.9 and pass there too.

## What is proven and what is not

- Proven by self-tests: both rules, each case listed above, and a whole plan of a small project written
  the way jsoncpp's is, for ARM Linux and for Windows.
- Proven on the real ZIPs: jsoncpp's plan is ready; no other trial library's plan changed.
- Proven on the real ZIPs, since the fix: jsoncpp's list of checks is its one test; no other library's
  list changed.
- Saved checks: we recorded two saved workspaces with `main` and with this branch, on copies, with
  `tests/saved_runs_compare.py`. All 573 entries of one are the same. Of the 493 of the other, 490 are the
  same and 3 differ, and those 3 are what we meant to change: the plan Portsmith would write now for
  jsoncpp, for each of three targets. jsoncpp is in that workspace because we planned it there on
  6 December. Its saved check, which stopped that day, reads as it did.
- **Not proven: a real build.** jsoncpp has not been built or run on GitHub's machines. A plan that is
  ready is not a check that finished; we do not know yet that `jsoncpp_test` builds there or gives the same
  result on two machines.
- **Not done: the two Python tests.** Every build machine has Python. Treating `find_package(Python3)` as
  an outside package is why they are set aside. Letting an interpreter through means changing the commands
  the build helper writes, which is a new helper release, and a real run to prove it.
- **Not done: tests a script runs that *are* built.** A project whose script-run tests are not behind
  anything still stops at the same message. A self-test holds that, so a plan does not pretend.
