# Build helper v22

Helper v22 (`native-results-that-fit-v22`) answers the three things that stopped real checks with v21 on
3 December, after each project had built. **It is written and self-tested, and not installed.** No build
has been run with it on GitHub. Installing it in the build repository needs the owner's yes, like every
helper before it.

## What v22 does

| What | Why | Library |
| --- | --- | --- |
| When a build makes more than a run may keep, the programs a check runs and every `compile_commands.json` are kept first, then the other build files, smallest first, while they fit. The rest are named in `retained/build-left-out.txt` and in the report's `build_files_left_out`, with the reason "more than a run may keep" | v21 kept every build file or stopped. magic_enum builds 90 test programs, so its run stopped after its 25 chosen tests had passed; fmt's ARM64 run stopped after all 23 of its tests passed, because its results with its build did not fit beside the report | magic_enum, fmt |
| ... unless what must be kept does not fit either: then the run stops for its size, as before | A check needs its programs, and the app reads the compile records | |
| ... and never for a build that a later run uses (`target-build`): it is kept whole or not at all | The verifying run restores those files and runs the checks from them | |
| An analysis step, and each compile it makes to write LLVM files, runs to its end however much it prints. It keeps the start and the end, and says how many bytes were left out between them | clang-cl reads `-Wall` as every warning Clang has, and argh's Windows analysis stopped for what it printed. A check still stops: what it prints is compared | argh on Windows |
| The shared package rule knows that `XCODE` is never set | CMake sets it only for its Xcode generator, and the build machines use Ninja or Unix Makefiles. yyjson asks for XCTest, `REQUIRED`, under `if(XCODE)` inside its tests switch | yyjson |

The size rule only comes into play where v21 would have stopped. A build that fits is kept exactly as v21
kept it (a self-test compares the two, file by file). Which files to keep is decided by their names and
sizes alone, so the same build keeps the same files.

`XCODE` is off by the same rule as a project's own switch: not when the project declares, sets or builds a
name like it, nor when the plan turns it on, nor in the `else()` of `if(XCODE)`. CMake is still told not to
look for a package it keeps off (`-DCMAKE_DISABLE_FIND_PACKAGE_XCTest=TRUE`), so a wrong answer stops the
build with an error instead of going unnoticed. The plan says so in words: "CMake package XCTest is only
asked for when CMake makes an Xcode project, which the build machines never do."

## v21 keeps working

v21 was installed and ran real checks, so it is archived as it was installed
(`worker_more_projects_v21.zip`). A self-test compares every file with the installed one. Nobody has to
update for a check v21 can run: the app asks for v22 only when v21's own archived rules would stop the plan,
which today means a package only Xcode asks for. It asks v21's rules directly rather than guessing, so a
package behind both an ordinary switch and `if(XCODE)` is judged the way v21 would judge it.

No limit changes, so no earlier limits are added. Every request made for v21 gives the same commands with
v22's rules: the generator rule only adds packages v21 refused, and a self-test checks a request made with
v21.

## How it was checked

All with stand-ins on this computer (`tests/test_helper_v22.py`). Nothing of a project ran, no build ran on
GitHub, and no model was asked anything.

- The size rule end to end, through the helper's own code: a build of 90 MB (magic_enum's case) and one whose
  files fit but not beside a report holding 8 MiB of source twice (fmt's case). The app verified each
  result. The first case also runs with v21, which stops, so the self-test shows the change.
- The order in which files are kept, the file count, the room left for LLVM files, and the stop when what
  must be kept does not fit.
- That an analysis step and each of its compiles may keep going on a Windows run, and a check still may not.
- The `XCODE` rule in the app and in the helper, which must always give the same answer, and the ways it must
  not apply.
- Who has to update: with v21 connected, a package behind a switch runs, and one only Xcode asks for asks for
  v22. With v19 connected, both ask.

Faults planted one at a time, each caught by a self-test before it was trusted:

| Where | Faults |
| --- | --- |
| What is kept first | Programs not first; largest first; the file count ignored; no room left for LLVM files, or more than half; never stopping when what must be kept does not fit |
| When it applies | Never on a build folder that is too large; never on a receipt that is too large; a receipt fitted without ever keeping less; a build a later run uses fitted, either way |
| What is said | No list of left-out files; no rows in the report; no room set aside for what is kept after the build |
| Analysis | The step stops again; each compile stops again; a check keeps going too |
| `XCODE` | Forgotten by the helper only, or by the app only; a `set(XCODE ...)` ignored; a name built with `${...}` ignored; the plan turning it on ignored |
| Who updates | v21 never enough; v21 always enough; a plan that never needs v22; the plan's words lost |

Two faults first passed unnoticed, and each showed a missing self-test, now added: a build a later run uses
whose files fit but not beside its report, and room for files kept after the build (the analysis records of
a Windows run).

One earlier self-test changed, for a reason, and should be its own commit: `test_helper_v18b` planted a single
build data file larger than a whole run to show a run that stops for its size. Since v22 that file is left
out and named, which is the point of v22, so the planted file is now one a run must keep
(`compile_commands.json`). The stop and its failure receipt are checked exactly as before, and the old case
is a v22 self-test of its own (`test_one_build_file_larger_than_a_whole_run_is_left_out`). The release names
in `test_helper_v20`, `test_helper_v21` and `test_remote_build` moved to v22, as v21's release did.

Planning all 29 trial libraries again, to both targets, changed one plan: yyjson to Windows now has two
tests (`test_compile_ansi_c`, `test_compile_ansi_cpp`), with XCTest left off. Its ARM64 plan still stops, as
it did, for a reason of its own (no single program to build). So 26 of 29 libraries now plan to at least one
target, and 25 to both.

## What v22 does not do

- **It has not run on GitHub.** Whether magic_enum's and fmt's results now fit, whether argh's Windows
  analysis finishes, and whether yyjson builds will only be known from real runs, which need the owner's
  yes for the install and for each build.
- zlib still stops: its extras are added through a CMake function with folder names it works out.
- A Windows analysis that keeps going takes as long as it takes, within the step's time limit. The LLVM
  files and their records are kept by v21's rules.
- The app does not yet say on the results page that build files were left out; the run's files and report
  name them.
