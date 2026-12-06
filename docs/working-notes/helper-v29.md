# Build helper v29: on a Mac our folder is one folder by either of its names

Branch `claude/helper-v29`, from `main` on 5 December 2026, on top of [build helper v28](helper-v28.md).
Installed in our build repository the same night, with the owner's yes, and run on real machines.

## Why

On 5 December 2026 we checked a library to a Mac for the first time: libhydrogen, from Linux x64 to macOS
ARM64, with helper v28 (2 builds). It built on the Mac, its one test passed and printed what it printed on
Linux, and the check stopped:

> Every test passed on the target and printed the same as on the original, but the two machines do not list
> the same tests. 1 of 1 tests are started by a different command; hydrogen-tests by “{program}” on the
> original and “/tmp/mission-control-project/build/hydrogen-tests” on the target.

The build helper works in a folder of its own on each machine. On a Mac that folder is
`/private/tmp/mission-control-project`. `/tmp` is a link to `/private/tmp` on every Mac, and CMake and CTest
name the folder by the link: `/tmp/mission-control-project`. So the Mac's list of tests named our own folder
by a name we did not read as ours.

This is not about libhydrogen. Every test CTest lists on a Mac names its program, or its working folder, this
way. **No library with CTest tests could finish a check to a Mac.** We had never run one, so we did not
know.

## What changed

**On a Mac the helper's folder is the same folder by either name.** When the two lists of tests are
compared, `/tmp/mission-control-project` in a Mac's list is read as `/private/tmp/mission-control-project`,
and from there as the helper's folder, as before.

- Only a Mac has the second name. On Linux `/tmp/mission-control-project` is the folder's only name, and it
  is read as it always was.
- Only a whole folder name is read: at the start of a word or after a character that cannot be part of a
  file's name (such as `=` or `:`), and followed by `/` or the end. `/var/tmp/mission-control-project`,
  `/tmp/mission-control-project2` and `/tmp/mission-control-project.bak` are other folders.
- Nothing is rewritten in what a run recorded. The list CTest gave is kept as it was; the name is read when
  the lists are compared.

Everything else is compared as before.

**What a test prints needed no change.** A test on a Mac that prints the name of its source file prints
`/tmp/mission-control-project/...`, which is what the same test prints on Linux. A program that prints the
full name is read past by the rule for our build folder, which has been there since 5 December
(comparison rules v7).

## The release

- The helper is `native-mac-folder-one-place-v29`.
- v28 is archived exactly as it was installed (`worker_versions/worker_cmake_one_place_v28.zip`).
- **One limit is new**: `mac_folder_names` (2). No command changed, and the folder is where it was on
  every system. A request made for v28 keeps its limits and is compared as it was.
- A workspace connected to v28 goes on working and can start new checks, also a check with the project's
  own tests. A self-test holds that, and that such a check is sent with v28's own limits.
- One file of the helper changed: `backend/app/project_ci.py`.

## What stays as it was

- **A saved result reads as it did**, and so does the libhydrogen check that stopped: it was made for v28.
- **Checks between Linux and Windows** are compared exactly as with v28.
- **With v28** a library with CTest tests still cannot finish a check to a Mac. A workspace gets the fix
  when its owner installs v29.

## How to check it

```sh
PYTHONPATH=src:tests PYTHONDONTWRITEBYTECODE=1 python -m unittest test_helper_v29
```

The whole checks in it need the clang compiler and the app's installed packages, and are skipped without.

## What is proven

**Four real checks to a Mac, and all four finished and matched.** On 5 December 2026, with v29 installed, we
checked four libraries from Linux x64 to macOS ARM64 (8 builds, no AI request).

| Library | Tests | Result |
| --- | --- | --- |
| libhydrogen | 1 | Matched. The check that had stopped an hour before |
| cxxopts | 6 | Matched. The two tests that CMake starts are read as our CMake on the Mac too (helper v28's rule) |
| cJSON | 22 | Matched |
| tinyxml2 | 1 | Matched. One line that changes by itself (a measured time) was set aside |

These are the first library checks to a Mac that finished. On a Mac nothing has to be accepted for line
endings or `.exe`: all four matched outright.

The rest ran on one computer, where the stand-in GitHub runs the helper's own code.

- **The real Mac's list of tests, read again.** We took the list CTest gave on the Mac for libhydrogen and
  read it by v29's rule: it is the same as the original's, word for word.
- **20 new self-tests** (`tests/test_helper_v29.py`).
  - The release: v29 is new and v28 an archive; one limit is new; no command changed; a request made for
    v28 still reads, and the new helper does not run it; the folder is where it was on every system; a
    workspace on v28 is not told to update, and a check it starts is sent with v28's limits.
  - The two names, asked of the app's code and of the helper's copy with the same tables: only a Mac has the
    second one; seven shapes in which it is read; nineteen that are other folders and are left alone.
  - Whole checks from Linux x64 to macOS ARM64 on the stand-in machines, where the stand-in Mac lists its
    tests by the link as a real one does. As libhydrogen, the check matches. A Mac that names the folder in
    full matches as well. Another folder on the Mac is still a difference, and the check says so. One
    finished run is compared again in six other shapes by the app and by the helper's code, which must
    agree. A request with v28's limits is compared as v28 did: the first real check to a Mac, as it stopped.
    Between Linux and Windows nothing changes.
- **38 faults planted, one at a time. Each made at least one self-test fail.** One slipped past at first:
  the folder's name after a second `/` (`/var//tmp/...`) was read as ours. A self-test holds it now.
- **Saved checks read the same.** `tests/saved_runs_compare.py` on a copy of a real workspace (95 checks):
  all 573 entries are identical under this branch and under `main` as it was before 4 December.
- **Real checks read the same.** The 37 real checks of the trial workspace, the stopped check to a Mac among
  them, say, offer and show the same through `main` and through this branch.
- **Full self-tests:** 1494, OK (4 skipped). ruff, black, and mypy for Linux and for a Mac are clean. The new
  self-tests also load on Python 3.9.

## What is not proven

- **More than four libraries on a Mac, and more than one run of each.** The first Mac check found a fault at
  once; the next libraries may show others.
- **A real test that prints its own folder on a Mac.** cJSON's tests print their source file's name, and it
  was the same text on both machines, so the rule for our build folder had nothing to do.
- **macOS on Intel**, and a Mac as the original machine.
- **A project that names the folder by the link inside a longer word** that begins with a letter, a dot, a
  dash or a slash. It is then not read as our folder, and the check stops as before.
