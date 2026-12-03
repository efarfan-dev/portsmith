# Build helper v21

Helper v21 (`native-more-projects-v21`) is the build helper that ships with the "port more, and bigger"
work of 2 and 3 December 2026. It builds on v19, which was already installed, and takes the rules first
written for a v20 that was never installed.

**v21 was installed in the build repository on 3 December at 00:55 EST**, with the owner's yes, as one
commit (`4c56f6a6`) on top of v19. Each of its changes was then seen working on one real run, listed
under [What the real runs showed](#what-the-real-runs-showed). One run each is not proof that it always
works; see [real-projects.md](../real-projects.md) for every result.

## Where v19 and v20 come from

- **v19 (`native-larger-projects-v19`) was installed on 1 December and ran two real checks, but its code
  was never committed.** Its exact files come in now, archived as `worker_larger_projects_v19.zip`, and
  a self-test compares them with what was installed (`test_helper_v20.py`). Before this, the app on
  main did not know the helper installed in the build repository. Its larger limits come with it:
  4,000 files, 16 MiB, and up to 25 chosen tests of a library's own suite ([helper-v19.md](helper-v19.md)).
- **v20 (`native-packages-kept-off-v20`) was written beside v19 and never installed.** Nothing was made
  with it, so there is nothing of it to keep. Its rules ship in v21 ([helper-v20.md](helper-v20.md)).

## What v21 does

| What | Why | Library |
| --- | --- | --- |
| A required package that only a part of the build behind a switch that is off asks for is left off | It never runs, so it is not needed (the v20 rule) | base64, SPSCQueue, yyjson |
| ... and so is one asked for in a folder that only such a switch adds | CMake never reads that folder's CMakeLists.txt | frozen |
| A switch whose value is only read elsewhere (`${NAME}`) is still known to be off | A `${NAME}` can never set NAME | magic_enum |
| A file that starts with `#!` becomes one its owner may run | An upload keeps no file modes; a build that runs the project's own script stopped with Error 126 | argtable3 |
| A build or dependency step that prints more than a log may hold runs to its end | It keeps the start and the end, and says how many bytes were left out between them. A check still stops: what it prints is compared | argh on Windows |
| An LLVM IR file (`.ll`) is kept only while it fits | The app reads only the records, which hold each file's hash; the others are named in `ir-left-out.txt` | argparse and Mustache on Windows |

For packages left off, CMake is still told not to look for them (`-DCMAKE_DISABLE_FIND_PACKAGE_X=TRUE`).
If our reading is wrong and the package is needed after all, CMake stops with an error. The folder rule
is only used when every `add_subdirectory()` writes its folder out, none sits in a `function()`, a
`macro()` or a `.cmake` file, and nothing brings in build files another way (FetchContent,
ExternalProject, `subdirs()`, `cmake_language()`). The app and the helper run the same rule, and
self-tests compare their answers.

A missing `.ll` file is accepted only when `ir-left-out.txt` names it. No earlier helper writes that
file, so in any other run a missing `.ll` is still an integrity error, as before. A unit that was kept
reads exactly as it did; only a unit left out gets `"left_out": true`.

## What the real runs showed

One run each, on GitHub's machines, on 3 December.

| Change | Library | What happened |
| --- | --- | --- |
| Package behind a switch that is off | base64, SPSCQueue | SPSCQueue configured, built and ran on both machines. base64 configured and built on Linux x64, where both its tests then stopped with an illegal instruction, so it never reached ARM64 |
| Package only in a folder such a switch adds | frozen | Configured, built and ran on both machines |
| A switch only read | magic_enum | Configured and built twice. With planning fixed the same night, all 25 chosen tests passed on Linux x64; the run then stopped keeping its evidence, because the helper keeps every file a build makes (see below) |
| Scripts | argtable3 | Its build ran its own script, which had stopped with Error 126 before |
| Long logs | argh to Windows | Its build printed 262 KB of warnings and ran to its end. The LLVM analysis step after it still stops at the log limit: that step is not one that keeps going (see below) |
| Large IR | argparse to Windows | 3 `.ll` files kept, 32 named in `ir-left-out.txt`; the app read the run and compared its checks |

## Who has to update

| Connected helper | Up to 10 chosen tests | 11 to 25 | A package behind a switch or a folder that is off | Scripts, long logs, large IR |
| --- | --- | --- | --- | --- |
| v21 | No | No | No | No |
| v19 | No | No | **Yes** | Not needed to start, but those runs can stop as they did |
| v18b | No | **Yes** | **Yes** | As for v19 |

## How to check it

```sh
PYTHONPATH=src:tests PYTHONDONTWRITEBYTECODE=1 python -m unittest test_helper_v21 test_helper_v20 test_helper_v19 test_folders_kept_off test_switches_and_packages test_ir_left_out
```

Faults planted one at a time, each caught by a self-test before it was trusted:

| Where | Faults |
| --- | --- |
| Folder rule | A switched add counts as read; FetchContent ignored; adds in a function count; worked-out folder names count; the helper differs from the app |
| A switch only read | Reads count as sets again, on both sides or in the helper only; anything with `${` ignored, so a name built with `${...}` no longer counts |
| Scripts | Never called in a run; every file may run; a `#!` after the start counts |
| Long logs | Never asked to keep going; every step keeps going; only the start is kept; the wrong count of bytes left out |
| IR | Every unit kept; the list never written; the largest kept first; the whole room used instead of half; the records not checked; a left-out unit still refused; anything missing counted as left out; the new field on every unit |

Two faults first passed unnoticed, and each showed a missing test, now added: a function written behind
the switch, and the order in which `.ll` files are kept.

## What v21 does not do

[Build helper v22](helper-v22.md) fixes the first three. We installed it on 3 December. magic_enum and fmt now work with it.

- **The LLVM analysis step does not keep going.** argh to Windows built, then the analysis step, which
  compiles each file again with clang-cl and prints every warning `-Wall` turns on there, printed more than a
  log may hold. The run now says so in plain words. Letting that step keep going is a helper change: a v22.
- **It keeps every file a build makes.** magic_enum builds 90 test programs, more than a run may keep, so
  its run stopped after its tests passed; fmt's ARM64 run did the same after all 23 of its tests passed.
  Keeping build outputs only while they fit, and naming the rest, is a v22 change.
- **The package rule does not know that `XCODE` is always false** on the build machines. yyjson's
  `find_package(XCTest REQUIRED)` sits under `if(XCODE)` inside its tests switch, so turning the tests on
  stops the plan. This rule is shared with the helper, so it is a v22 change too.
- zlib still stops: its extras are added through a CMake function with folder names it works out
  (`add_subdirectory(${dir}/)`), which this rule does not try to read.
- A project that needs a library it does not ship and does not manage (no Conan or vcpkg manifest) still
  stops. None of the 29 trial libraries needed one once unused parts were set aside.
