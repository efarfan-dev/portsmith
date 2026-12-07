# Build helper v32: C90 code

Branch `claude/helper-v32`, on top of [build helper v31](helper-v31.md), the short-comments branch and the
cleanup branch (7 December 2026).

## Why

zip (kuba--/zip), one of the ten libraries we had never seen, stopped at its plan:

```
Unsupported language standard.
```

Two things were in the way:

- **The helper's list of standards.** Its top `CMakeLists.txt` says `set(CMAKE_C_STANDARD 90)`. The plan writes
  that down as `c90`, and every helper up to v31 takes only `c99`, `c11` and `c17`.
- **Which file the plan read it from.** `fuzz/CMakeLists.txt` says `set(CMAKE_C_STANDARD 23)`. That folder is
  added only when `ZIP_BUILD_FUZZ` is on, and it is off. The plan read every build file and kept the last
  value it saw, so zip's plan said `c23`.

## What changed

- **v32 takes `c90`.** For a CMake project the standard is the project's own: nothing of ours repeats it on a
  command line, and the helper only checks it. For a project with no build system it becomes `-std=c90`.
- **The top build file's own setting wins.** When the build root's `CMakeLists.txt` sets the standard, that
  value is the plan's. When it doesn't, the plan reads the others as before. The same goes for the C++
  standard.
- **Nothing else.** `c89`, `c23`, `gnu90` and the rest are still refused, by both sides.

**A second fix, found by a real run the same night.** After a model's fix for cargs on Windows was accepted,
the rebuild stopped inside the helper: "Commands, dependencies, configuration or platform changed." A target
run checks its original's request again, and cargs' original was made on 5 December for v26. Up to v31 the
helper knew only v18's, v19's and v23's limits as earlier ones; the app has always known them all. So a check
started under v24 to v30 couldn't run another target build once the helper was upgraded. v32 knows v24 to v31
too. It still runs only requests made for itself.

## The release

- The helper is `native-c90-v32`.
- v31 is archived exactly as it was installed (`worker_versions/worker_linux_32_bit_v31.zip`; all seven files
  match the fingerprints v31 was published with).
- **One limit is new:** `c_standards` (4). No command changed for any kind of project on any platform: a
  self-test compares every command of every fixture, platform and phase with v31's.
- One file of the helper changed: `backend/app/project_ci.py`.
- A request made for v31 keeps its limits and cannot be for C90 code. A workspace on v31 goes on working;
  a check of C90 code tells the person, before anything is sent: "Your build helper is too old to build C90
  code. Update it in Settings."

## What stays as it was

- **Every other plan.** We planned all 39 trial libraries for Linux ARM64 and for Windows x64 with `main` and
  with this branch: 76 of the 78 plans are the same byte for byte (ids made fresh at each import left out).
  The two that changed are zip's, which is now ready for review (C90, 11 checks).
- **A saved result reads as it did.** Not measured yet on this branch (see below).

## How to check it

```sh
PYTHONPATH=src:tests PYTHONDONTWRITEBYTECODE=1 python -m unittest test_helper_v32
```

## What is proven

- **24 new self-tests** (`tests/test_helper_v32.py`): the release (v32 new, v31 an archive, one limit new,
  the helper's tables the same as the app's, no command changed anywhere, one file changed, a v31 request
  still reads and the new helper doesn't run it); the standards (v31 refuses `c90`, both sides of v32 take
  it, ten other spellings refused by both, a request with v31's limits can't be for C90, a CMake project is
  never told its standard, a direct build gets `-std=c90` and the helper makes the same commands); the
  helper's own code runs a C90 request; the plan (zip's shape, no top setting, top wins, last top setting
  wins, C++ the same, C23 still refused in words); who has to update (C90 on v31 is told to update and
  can't start; nobody updates for another standard or for picked tests; on v32 nothing is asked); a baseline
  from each of v24 to v31 is checked by the new helper, which still won't run such a request, and v31 itself
  refused one, as the real run showed.
- **17 faults planted, one at a time; all 17 made a self-test fail** (the 17th: the helper's old list of
  earlier limits). The two in the helper itself (its
  list without `c90`, its gate gone) are caught by the fingerprint check, since the helper accepts only
  requests with its own limits and such a request never reaches its gate.

## Real runs (7 December 2026, after v32 was installed)

- **cargs, Linux x64 to Windows x64, with a model's fix:** all 23 checks matched. The run that found the
  baseline bug, and the run that proved the fix, are in `docs/real-projects.md`.
- **zip, Linux x64 to Linux ARM64:** the C90 setting was accepted and the build ran; CMake stopped at
  `add_sanitizers`, a command from a git submodule the upload doesn't have. So C90 is accepted on a real machine;
  zip itself doesn't check yet.

## What is not proven

- **zip doesn't check** (see above). No C90 project has finished a real check yet.
- **The stuck check isn't fixed.** A check whose target run hit a helper fault can't be run again; we proved the
  baseline fix on a fresh check instead.

Full self-tests, saved checks and Python 3.9 are in the pull request.
