# Build helper v26

Branch `claude/helper-v26`, 4 December 2026, on top of [a test that cannot find its library](missing-library.md).

**v26 is written and self-tested. It is not installed, and no real build has run with it.** Installing it on
the build repository needs the owner's yes. v26 holds everything v25 does.

## Why

On Linux a build writes into each program where its libraries are. On Windows nothing does: a program finds
a library (.dll) only in its own folder or on the path.

On 4 December 2026 cJSON was built on Windows with Microsoft's compiler (helper v25). 19 of its 22 tests
passed. Three could not start, with exit code 0xC0000135: they use a DLL of cJSON's own that the build had
put in another folder. The check stopped, and since the change before this one it says why.

Nothing in that is about what cJSON's code does. But the check could only stop, or go to a model.

## What v26 changes

**A Windows check can be run with the build's own library folders on its path, when a person asks for it.**

When a Windows target run stops because checks could not start for a library Windows did not find, the
check waits and offers it:

> 3 checks could not start on the target: json_patch_tests, old_utils_tests, misc_utils_tests. Windows did
> not find a library (.dll) that they need (exit code 0xC0000135). The other 19 ran. This is about where
> the build puts the project's own libraries, not about what the code does. Run them again with the build's
> own library folders on their path. Or connect a provider for a repair proposal, or keep this source.

The page shows one main button, "Run with the build's libraries". Choosing it:

- saves a new plan: the same build and checks, with the build's own library folders on the path of the
  Windows checks, and a note that says so;
- takes the check back to the step before the target run, where a person approves that run as always. It
  is one more build on GitHub. The original is not run again.

On the build machine, after the build, the helper looks in the build folder for folders that hold a `.dll`
the build made. It puts those folders first on the path of each check. Nothing else changes: no command is
different, and the build's own steps run with the path they had.

**What is said, and what is kept:**

- The run's record names the folders that were added (`build_library_path`).
- The result says so, with the folders and who chose it:

> The Windows checks ran with the build's own library folders on their path (build, build/tests), which
> Ana chose after 3 checks could not start for a library Windows did not find.

**Where it may be chosen.** Only folders inside the build folder, at most 32 of them. Only for a CMake
project. Only on Windows: on every other system the choice does nothing. Only after such a stop, and only
by a person. With a model chosen, the model is no longer asked to repair such a stop; the check waits for
the person, who can still ask for a change.

**Why a person chooses, and it is not done for them.** The project's own Windows users may meet the same
thing when they run its tests. A check that passed silently here would hide that.

It works after the choice of Microsoft's compiler too. That is the whole of what cJSON met: Clang's
warnings stop the build, Microsoft's compiler builds it, three tests cannot find a library, and with the
build's folders on their path every test can start.

One limit is new in a request, `windows_library_folders`, so the app knows which helper can do this.

## What stays as it was

- **Nobody has to update.** v25 and the helpers before it run every check as before. With one of them
  connected, a run that stops this way says why and offers nothing new.
- **Without the choice, every step runs as before**, with the path it had.
- v25 is archived exactly as it was installed (`worker_versions/worker_microsoft_compiler_v25.zip`), and a
  request made for it still reads.
- **A check that stopped before this reads as it did.** The offer is made only where the state that stopped
  the check recorded it.
- A failed run of unchanged source is still not repeated. A run with the build's libraries on the path,
  chosen after the failure, is not that run again.

## How to check it

```sh
PYTHONPATH=src:tests PYTHONDONTWRITEBYTECODE=1 python -m unittest test_helper_v26 test_missing_library test_helper_v25
```

## What is proven

Everything here ran on one computer with stand-ins. No project code ran, nothing was built on GitHub, and
no AI was asked.

- **23 new self-tests** (`tests/test_helper_v26.py`). The stand-in for GitHub's machines runs the helper's
  own code, and leaves libraries in the build folder as a real build would.
  - Through the helper's code: a Windows check gets the build's library folders first on its path, in a
    fixed order, with the path it had after them; the build's own steps do not; without the choice, and on
    Linux, nothing changes; a library named in capitals is found; no more than 32 folders are added; the
    run records which folders.
  - Where it is refused: any folder but the build's, a request with an earlier helper's limits, and v25
    itself.
  - Whole checks from Linux x64 to Windows x64: two tests cannot start and the check offers the choice; a
    person chooses, approves the run, and the check finishes "All checks matched" with the result naming the
    folders and who chose; the original is not run again; with a model chosen the model is not asked; a run
    that failed for more than this is offered nothing; a check saved before this reads as it did.
  - **What cJSON met, from end to end:** Clang's warnings stop the build, a person chooses Microsoft's
    compiler, two tests cannot find a library, a person chooses the build's libraries, and every test
    passes. Three target runs and two choices, and the result says both.
- **37 faults planted, one at a time. Each made at least one self-test fail**, on the first pass.
- **Saved checks read the same.** `tests/saved_runs_compare.py` on a copy of a real workspace (95 checks):
  all 573 entries are identical under this branch and under `main` as it was before 4 December.
- v25 is held to the bytes that were installed.
- Older self-tests that named v25 as the newest helper name v26 now, the way they were moved before. Two
  self-tests of the change before this one expected a run that stops this way to offer nothing; with v26
  connected it offers the choice, and they hold the earlier behaviour for a helper before v26.
- The stand-in now shows a script the path the helper gave each step.

## What is not proven

- **No real run.** The first should be cJSON from Linux x64 to Windows x64: the original, the clang-cl build
  that stops, the build with Microsoft's compiler, and the run with the build's libraries. That is 4 builds.
- **Whether the three tests then pass.** They should be able to start. What they do after that is theirs.
- **A library the build did not make.** A program that needs a DLL from somewhere else still cannot start,
  and the run says so as before.
- **A program that picks up the wrong library.** If two folders of the build hold a DLL of the same name,
  the first folder in name order wins. We have not seen a project where that matters.
- **Windows on ARM64** was not tried.
- The button on the page has no self-test of its own, and we have not looked at it in a browser.
