# Build helper v30: valgrind on the Linux build machines, when a person chooses it

Branch `claude/helper-v30`, from `main` on 6 December 2026, on top of [build helper v29](helper-v29.md) and
of [going on without a test the original lacks](tests-the-original-lacks.md).

## Why

Some projects run part of their own tests under valgrind. xml.c runs two of its six that way. GitHub's Linux
machines do not have valgrind. On 5 December 2026 CTest could not start those two tests, the other four
passed, and the check stopped at its original run:

> Original baseline did not pass. 2 of 6 tests did not run on the original: xml-test-c-valgrind,
> xml-test-cpp-valgrind. CTest could not find the program “valgrind”.

A person can now go on without such tests. That is the only way where the target is Windows or a Mac, which
have no valgrind either. But between two Linux machines the tests could run on both, if valgrind were there.

## What changed

**Where both machines are Linux, the check offers a second choice: have valgrind installed.** The message
ends "Or have valgrind installed on the build machines for this check; the result will say so too.", and the
page has a second button, "Install valgrind".

**What the choice does.**

- The plan asks for valgrind (`build.tools`), with a note that says so and for which tests.
- The plan shows two more commands, first of all, on a Linux machine:

```
sudo apt-get update
sudo apt-get install -y --no-install-recommends valgrind
```

- The original is built and tested again, by that one choice. It is a new run and is approved as one,
  with those commands in view.
- The target, being Linux too, gets the same two commands.
- No test is left out. The result says valgrind was installed, for which tests, and who chose it.

**Where it comes from.** Ubuntu's own package archive, through `apt-get`, on GitHub's machine. Nothing is
downloaded to this computer. The version is whichever Ubuntu 24.04 has that day; the run's log of the
install step names it.

**What it does not do.**

- **Only valgrind.** A plan cannot ask for any other tool, and the helper has no command for one.
- **Only on Linux.** A Windows or Mac machine gets no such command, whatever the plan says.
- **Only for a CMake project**, whose tests are CTest's.
- **Not offered** when the missing program is another one, when either machine is not Linux, when the
  plan already asks for valgrind, or when the connected build helper is older than v30.
- **Nothing is installed unless a person chooses it** for that check.

## The release

- The helper is `native-linux-tools-v30`.
- v29 is archived exactly as it was installed (`worker_versions/worker_mac_folder_one_place_v29.zip`).
- **One limit is new**: `linux_tools` (1). No command changes for a plan that does not ask for valgrind. A
  request made for v29 keeps its limits and cannot ask for it.
- A workspace connected to v29 goes on working and can start new checks; it is not offered the install.
- One file of the helper changed: `backend/app/project_ci.py`.

## What stays as it was

- **A saved result reads as it did**, and so does a check that stopped before this.
- **Every check that does not ask for valgrind** has the commands it had.

## How to check it

```sh
PYTHONPATH=src:tests PYTHONDONTWRITEBYTECODE=1 python -m unittest test_helper_v30
```

The whole checks in it need the clang compiler and the app's installed packages, and are skipped without.

## What is proven

**One real run**, on 6 December 2026, after v30 was installed: xml.c from Linux x64 to Linux ARM64 (3 builds).

- The check stopped at the original as before and offered both choices. Installing was chosen.
- The two commands ran first on each machine and worked: valgrind 1:3.22.0-0ubuntu3, in about 14 seconds on
  x64 and 24 on ARM64.
- **All 6 tests ran and passed on both machines**, the two under valgrind among them, for the first time.
- **The check then stopped.** The two valgrind tests print valgrind's own report, which names the machine
  (kernel, processor, library folders, a process number), so what they print differs between the two
  machines. A person cannot accept that difference today.

So v30 did what it was made for, and such a check still could not finish. Valgrind's own lines needed a
comparison rule, and have one since that day ([Valgrind's own lines](valgrinds-own-lines.md)). **Run again
with it, the same check finished**: "All 6 checks matched on Linux ARM64" (3 builds).

The rest ran on one computer, where the stand-in GitHub runs the helper's own code. Nothing was installed.

- **29 new self-tests** (`tests/test_helper_v30.py`).
  - The release: v30 is new and v29 an archive; one limit is new; a request made for v29 still reads, and
    the new helper does not run it; a workspace on v29 is not told to update and its check is sent with
    v29's limits.
  - The setting, by the app's rules and by the helper's: only valgrind and only for a CMake project (eight
    other values refused); the two commands come first on Linux x64 and ARM64, and every other command is
    as it was; a Windows or Mac machine gets none; without the choice no command changes on any system;
    the helper makes the same commands as the app; v29 cannot be asked for it; the two commands come before a
    project's own libraries are fetched, in every kind of CMake project the self-tests have.
  - The helper's own code carrying out a request: valgrind is installed before anything is configured;
    nothing is installed without the choice or on Windows; an install that fails stops the run before the
    build, and its record says what the install printed.
  - Whole checks of a library from Linux x64 to Linux ARM64: the check stops and offers both choices;
    installing it keeps every test, shows the two commands and runs the original again; the check
    finishes, the target was sent the same, and the result says so; going on without the tests is still
    the other choice; no reason and no options are taken; no offer for another program, with a helper
    before v30, or a second time. To Windows, only going on without them is offered.
  - The question "can it be installed" by itself, in twelve cases where it cannot.
- **36 faults planted, one at a time.** 35 made at least one self-test fail, one of them only after a
  self-test was added (the install placed after a project's own libraries are fetched). The last is the
  helper's own refusal of a request made for an earlier helper that asks for valgrind: no such request can
  be made, because an earlier helper's rules refuse the setting first. The app's same refusal is caught.
- **Saved checks read the same.** `tests/saved_runs_compare.py` on a copy of a real workspace (95 checks):
  all 573 entries are identical under this branch and under `main` as it was before 4 December.
- **Full self-tests:** 1548, OK (4 skipped). ruff, black, and mypy for Linux and for a Mac are clean. The new
  self-tests also load on Python 3.9.

## What is not proven

- **More than one library.** xml.c ran twice; the second time its check finished.
- **Linux ARM64 beyond xml.c.** There is a known report of wrong rounding under valgrind on ARM64; a test
  that depends on exact rounding could differ for that reason. xml.c's tests passed there.
- **Which version is installed.** It is whatever Ubuntu's archive has; two runs weeks apart could get
  different ones. The install step's output names it, and nothing compares it.
- **A project built in several of our modes** installs it once for each mode. That is the same package again
  and changes nothing, but takes the time twice.
- **jansson and cJSON.** Their valgrind tests are behind a switch of the project's own that our plans leave
  off. This release does not turn it on.
- **The button as drawn.**
