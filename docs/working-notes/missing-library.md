# A test that cannot find its library says so

Branch `claude/missing-dll-said`, 4 December 2026, on top of build helper v25.

## Why

On 4 December 2026 we checked cJSON from Linux x64 to Windows x64 and built it with Microsoft's compiler
(helper v25). 19 of its 22 tests passed. Three ended with exit code 0xC0000135.

That code is Windows saying that a library (.dll) the program needs was not found. The three tests use a
second library of cJSON's own. The build had put that library in another folder than the test programs, and
on Windows nothing tells a program where else to look. On Linux the build writes that into each program.

The run said only "The target failed". A person reading that would look for a bug in the code, and there
is none to find there.

## What changed

**A Windows target run whose failed checks all ended this way says so, and names them:**

> 3 checks could not start on the target: json_patch_tests, old_utils_tests, misc_utils_tests. Windows did
> not find a library (.dll) that they need (exit code 0xC0000135). The other 19 ran. This is about where
> the build puts the project's own libraries, not about what the code does.

- It is said only when every check that failed ended with that exit code, the build passed, and the target
  is Windows. One check that failed for any other reason, and the run is called what it always was.
- CTest writes the code as the test's failure ("Exit code 0xc0000135"); a program run by itself ends with
  it. Both are read.
- More than three names are cut short: "a, b, c and 2 more".

**The verdict is the same.** The check stops. Nothing is accepted and nothing is set aside: those tests
did not run on the target, so nothing is known about them there.

**With a model chosen, the model is still asked.** Where a build puts a library is something a change to
the project's build files can put right.

## What stays as it was

- A check that stopped before this reads as it did. The words are kept with the state that stopped the
  check, and an earlier state has none.
- No helper release. The helper's record already holds the exit code.

## How to check it

```sh
PYTHONPATH=src:tests PYTHONDONTWRITEBYTECODE=1 python -m unittest test_missing_library
```

## What is proven

Everything here ran on one computer with stand-ins. Nothing was built on GitHub and no AI was asked.

- **A replay of the real cJSON run.** Read from that run's saved records, the new words are the ones quoted
  above. Its original run and its first target run, which Clang's warnings stopped, are not called this.
- **16 new self-tests** (`tests/test_missing_library.py`). They try to get it said of anything else: another
  exit code, the code among other words, a real failure beside it, an error beside it, a build that failed,
  a record that cannot be read, another system. Six are whole checks with stand-in machines.
- **20 faults planted one at a time. Each made at least one self-test fail.** Two slipped past at first,
  both about a test record that cannot be read; one self-test was not doing what it claimed, and one case
  was missing.
- **Saved checks read the same.** `tests/saved_runs_compare.py` on a copy of a real workspace (95 checks):
  all 573 entries are identical under this branch and under `main` as it was before 4 December.

## What is not proven

- **No new real run.** The proof on cJSON is a replay of saved records. A new check would be 3 builds.
- **cJSON still does not pass on Windows.** This change only says why. Putting the build's own library
  folders where a Windows check can find them is a helper release, and a decision: it changes what a check
  can find.
- The report and the result page say what they said. Only the message a person reads when the check stops
  is new.
- Other ways a Windows program fails to start (a missing entry point, a wrong architecture) have other exit
  codes and are not named.
