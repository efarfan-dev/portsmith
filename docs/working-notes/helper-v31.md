# Build helper v31: a check to 32-bit Linux

Branch `claude/helper-v31`, from `main` on 6 December 2026, on top of [build helper v30](helper-v30.md).

## Why

Every machine Portsmith knew was a 64-bit one. The mistakes that most often break old C and C++ on another
machine are about sizes, and between two 64-bit Linux machines no size differs:

- a `long` that holds milliseconds, or a file's size;
- a pointer kept in an `int`, or a `size_t` printed with `%lu`;
- a structure written to a file as raw bytes.

Such code works on every 64-bit Linux and breaks on a 32-bit one, where `long`, `size_t` and a pointer have
32 bits. No check could run there. Windows shows part of it (`long` has 32 bits there too), and nothing
showed the rest.

## What changed

**There is one more platform: Linux x86 32-bit.** It can be the target of a check, or the original.

**It is built and tested on GitHub's 64-bit x86 Linux machine.** GitHub has no 32-bit machine. A 64-bit x86
Linux machine runs a 32-bit program as it is, with no emulator, so the tests run for real.

- The compiler is told the platform: every compile command has `--target=i686-linux-gnu`. It is the same
  Clang 18 the 64-bit build uses, and the same pinned CMake.
- The plan shows two more commands, first of all:

```
sudo apt-get update
sudo apt-get install -y --no-install-recommends gcc-multilib g++-multilib
```

- They install the 32-bit C and C++ libraries from Ubuntu's own package archive, on GitHub's machine.
  Nothing is downloaded to this computer. The sanitizer's 32-bit library is already there: Ubuntu's Clang 18
  package has it.
- **The helper checks what was made.** Before any test runs it reads the first bytes of each program the
  build made. If one is a 64-bit Linux program, the run stops and says so: a 64-bit result would otherwise
  be reported as a 32-bit one.
- The run is recorded as the 32-bit platform's, and compared as any other.

**The before-build check knows the sizes.** On 32-bit Linux `long`, `size_t`, `ssize_t`, `ptrdiff_t`,
`intptr_t` and a pointer take 4 bytes and `long double` 12. Read from 64-bit Linux, it reports:

- a `size_t` printed with `%lu`;
- a 64-bit value put into a `long` or a `size_t`;
- a number that no longer fits a `long`;
- a shift by more bits than a `long` has;
- a structure saved as raw bytes that takes another number of bytes.

Between two 64-bit Linux machines the same file reports nothing.

**What it does not do.**

- **No project with outside libraries.** Conan and vcpkg would fetch 64-bit ones. Such a project is refused
  for this platform, in words.
- **No valgrind beside it.** The choice of [v30](helper-v30.md) is not offered when either machine is the
  32-bit one.
- **Only x86.** Not 32-bit ARM, and not 32-bit Windows.
- **Not with an earlier helper.** A workspace connected to v30 or before is told, before anything is sent:
  "Your build helper is too old to build for 32-bit Linux. Update it in Settings."

## The release

- The helper is `native-linux-32-bit-v31`.
- v30 is archived exactly as it was installed (`worker_versions/worker_linux_tools_v30.zip`).
- **One limit is new**: `linux_32_bit` (1). **One platform is new.** No command changed on any platform there
  was: a self-test compares every command of every kind of project, on every platform, with v30's.
- A request made for v30 keeps its limits and cannot be for this platform.
- A workspace connected to v30 goes on working and can start new checks between the machines it had.
- Two files of the helper changed: `backend/app/project_ci.py` and `tools/ci/project_execution.py`.

## What stays as it was

- **A saved result reads as it did.**
- **Every check between the machines there were** has the commands it had, and the before-build check says
  what it said: a self-test holds, for every pair of those machines, that the same types count as differing.

## How to check it

```sh
PYTHONPATH=src:tests PYTHONDONTWRITEBYTECODE=1 python -m unittest test_helper_v31
```

The whole checks in it need the clang compiler and the app's installed packages, and are skipped without.

## What is proven

**Two real checks**, on 6 December 2026, after v31 was installed (4 builds, no model asked):

| Library | From Linux x64 to Linux x86 32-bit |
| --- | --- |
| libhydrogen (C, 1 test) | **Matched** |
| cxxopts (C++, 6 tests) | **All 6 matched** |

- The two install commands ran first on GitHub's 64-bit Linux machine and worked: 6 and 7 seconds for
  libhydrogen, 15 and 19 for cxxopts.
- Configure and build passed with `--target=i686-linux-gnu`, and the tests ran.
- **What was built is 32-bit.** We read the first bytes of each program in each run's own results: the
  target's programs are 32-bit x86 programs (8 of them over the two checks) and the original's are 64-bit.
- **Clang found the 32-bit libraries**, as its rule says: of the three versions of GCC's libraries on the
  machine it took the one that has a 32-bit part.

Neither library has a 32-bit mistake to find, so no real check has yet shown a real difference there.

The rest ran on one computer, where the stand-in GitHub runs the helper's own code. Nothing was installed.
The before-build self-tests run this computer's real Clang.

- **One fact was looked up, not assumed**: Ubuntu 24.04's `libclang-rt-18-dev` package for 64-bit x86 lists
  `libclang_rt.ubsan_standalone-i386.a` among its files (packages.ubuntu.com, 6 December 2026).
- **53 new self-tests** (`tests/test_helper_v31.py`).
  - The release: v31 is new and v30 an archive; one limit and one platform are new; the helper has the same
    tables as the app; no command changed on any platform there was, for every kind of project and every
    phase; a request made for v30 still reads, and the new helper does not run it; v30 cannot be asked for
    the platform, and a request with v30's limits cannot be for it.
  - The machine: the 32-bit platform is built on the 64-bit x86 Linux machine, with the same Clang and
    CMake and in the same folder; every other platform is built on its own.
  - The commands, by the app's rules and by the helper's: the two install commands come first, and every
    other command is the 64-bit one with the 32-bit target; every compile is told the target; a project
    with outside libraries, and valgrind beside a 32-bit build, are refused by both sides in the same words.
  - The helper's own code carrying out a request: the libraries are installed before anything is
    configured, and the run is recorded as the 32-bit platform's; nothing is installed for a 64-bit build;
    an install that fails stops the run before the build; a machine that is not the 64-bit x86 one is
    refused before anything runs; a 64-bit program stops the run before any test, and a 32-bit one is
    tested.
  - A workspace on v30: nobody has to update for a check between 64-bit machines, and such a check is sent
    with v30's own limits; a check to or from 32-bit Linux says the helper is too old, and is not sent.
  - What a person meets at the start: the plan says where a 32-bit check is built, once; a project with
    outside libraries is refused in words and leaves no check behind; the same when the original is named
    later.
  - Whole checks from Linux x64 to 32-bit Linux on the stand-in machines: the check matches, the target was
    sent the install commands and the 32-bit target, and the original was sent neither; a test that fails
    only there stops the check and is named; nothing changes between two 64-bit Linux machines.
  - What the app knows: between every pair of the machines there were, the same types vary as before; which
    types vary to 32-bit Linux from 64-bit Linux and from Windows; **the sizes the app holds are the ones
    Clang reports, for every platform**; a value cut short counts only where the type got smaller; the
    stand-in system headers; the names a person reads.
  - The before-build check on six mistakes in one file, with this computer's real Clang: each is found from
    64-bit Linux to 32-bit Linux; none between two 64-bit Linux machines; the other way only the saved
    structure; from Windows only what Windows does not already have; the corrected file says nothing.
- **67 faults planted, one at a time.** 66 made at least one self-test fail, three of them only after a
  self-test was added: v30 taken off the list of helpers a check may be sent to, the plan's note added a
  second time, and the processor not passed on to the stand-in system headers. The last is the helper's own
  refusal of a request made for an earlier helper that is for this platform: no such request can be made,
  because the helper accepts only a request with its own limits. The app's same refusal is caught.
- **Saved checks read the same.** `tests/saved_runs_compare.py` on a copy of a real workspace (95 checks):
  all 573 entries are identical under this branch and under `main` as it was before 4 December.
- **Full self-tests:** 1668, OK (4 skipped), run together with that day's `main` and the two pull requests
  then open (a failed build says its first error; the before-build check reads more files). The first full
  run of this branch alone had found six older self-tests that go through every platform and did not know
  this one; each holds the new platform to its own rule now. ruff, black, and mypy for Linux and for a Mac
  are clean. The new self-tests also load on Python 3.9.

## What is not proven

- **More than two real checks**, and one that finds a real difference. See above.
- **The two sides do not use the same version of GCC's libraries. We measured it.** In both real checks the
  64-bit programs were linked with GCC 14.2's parts and the 32-bit programs with GCC 13.3's: Ubuntu gives
  32-bit parts for its own GCC 13 only, and Clang takes the newest version that fits each build. The C++
  headers a program is compiled with differ in the same way. A difference between those two versions would
  look like a difference between the machines. cxxopts' six tests showed none. Closing it means installing
  the 32-bit parts of the newer version too, which is another release.
- **Some 32-bit programs.** In 2024 GitHub's Linux machines could not run 32-bit programs that ask the
  kernel for the time in the old way, for a setting of their kernel; the project that reported it (Zephyr)
  wrote in August 2024 that it was fixed. The tests of two libraries ran here. A change of that setting
  would stop such programs again.
- **A project that asks CMake which processor it is on** is told x86_64, because the machine is one. A
  project that chooses 64-bit assembly by that answer will not build, and that is not a fault of its code.
- **32-bit ARM and 32-bit Windows.** Not here. On Windows the Clang we use has no 32-bit sanitizer library.
- **A person's own 32-bit machine as the original.** The capture kit names a machine by what the machine
  says of itself, and a 32-bit x86 Linux machine says `i686`. Nobody has run a kit on one.
- **Time and file sizes.** On 32-bit Linux `time_t` and `off_t` have 32 bits unless a project asks
  otherwise. The before-build check does not say so by itself; a test that depends on them would show it.
- **A pointer saved as raw bytes** is reported through the structure it is in, not by itself.
- **The page, but for the choice.** A self-test in a real browser chooses "x86 32-bit" for a Linux target and
  for an original. How the page draws the plan's note and the words for a helper that is too old was not run
  by a self-test.
