# Build helper v27: results read as they were written, and a file the project never compiles

Branch `claude/helper-v27`, from `main` on 5 December 2026. Installed in our build repository the same
evening, with the owner's yes, and run on real machines (see "What is proven").

## Why

On 5 December 2026 we checked 16 real libraries from Linux x64 to Windows x64 with helper v26
(see [the real results](../real-projects.md)). Eight checks stopped. Two of them were stopped by the build
helper itself, on Windows, before the project's tests could say anything.

**tinyxml2.** CTest writes its results as a file in UTF-8. The helper read that file with no encoding
named, so in the machine's own. On Linux that is UTF-8. On Windows it is not. tinyxml2's tests print text in
several languages; the helper met a byte Windows' encoding does not have (0x81), stopped with a Python
error, and the run left no result at all. The check said "GitHub finished without a final worker receipt".

Any project whose tests print a letter beyond ASCII was at risk the same way. Where the bytes happened to
be readable in Windows' encoding, they were read as other letters than on Linux, which is a difference
that is not there.

**magic_enum.** After a build the helper compiles each file of CMake's list again, to keep its LLVM for
analysis. magic_enum has tests that must *fail* to compile: CMake's list holds a command for each such
case, and the project's build leaves them out. The build passed. The helper then reached
`test_configuration_compile_fail.cpp` in a case that must not compile, stopped there, and the 25 tests
never ran. The check said "The target failed".

## What changed

**CTest's results are read as UTF-8, on every machine.** A byte that is not UTF-8 is kept as its number
(`\x81`), so two different bytes still read as two different things. Line ends are read as they always
were.

**The LLVM step goes on past a file the project's own build did not compile.** For each compile command in
CMake's list, the helper knows the object file that command writes. If compiling the file again fails, and
the build did not make that object, the file is not part of what was built: its record is kept, marked
`not_built`, with what the compiler said, and the step goes on to the next file.

Everything else stops the step as before:

- a file the build *did* compile must still compile here;
- a compile stopped for time, or for what it printed;
- a command whose object file the helper cannot name.

**The app reads the mark.** In its list of the LLVM files a run kept, such a file is not available, and
says `not_built`.

## The release

- The helper is `native-results-as-written-v27`.
- v26 is archived exactly as it was installed (`worker_versions/worker_windows_library_path_v26.zip`); we
  checked the archive against the fingerprints of the helper installed in the build repository. A workspace
  connected to v26 goes on working, and can start new checks.
- **That last sentence was not true of this branch as it was first pushed.** The app keeps a second list,
  of the helpers that run a project's own tests, and v26 was not on it. A workspace connected to v26, which
  was every workspace, would have been told to update its helper before a check with such tests. We found
  it the same evening, before the branch was merged, while writing the self-tests of the next release. v26
  is on the list now, and a self-test holds it there.
- **No limit and no command changed.** A request made for v26 is the request v27 reads, and the other way
  round. Two files of the helper changed: `tools/ci/project_execution.py`, and the release name in
  `backend/app/project_ci.py`.

## What stays as it was

- **A saved result reads as it did.** Results are saved as they were made.
- **With v26** a check behaves as it did: the two faults above are in the helper, and a workspace gets the
  fix when its owner installs v27.
- **What a step prints** (not CTest's results file) must still be UTF-8: the helper and the app both read
  it strictly, and compare it with the bytes kept beside it. A step that prints other bytes still stops the
  helper. No real run has met that; it is the same kind of fault and is not fixed here.

## How to check it

```sh
PYTHONPATH=src:tests PYTHONDONTWRITEBYTECODE=1 python -m unittest test_helper_v27 test_helper_v26
```

## What is proven

**Two real runs, one for each fault.** On 5 December 2026, with v27 installed, we checked both libraries
again from Linux x64 to Windows x64 (4 builds, no AI request).

- **tinyxml2 finished and matched**, for the first time: "One check matched on Windows x64". CTest's results
  held 30 characters beyond ASCII and were read on Windows as on Linux. One line that changes from run to run
  on Linux itself (a measured time) was set aside, as helper v24 does.
- **magic_enum's tests ran on Windows**, for the first time. The LLVM step kept 139 records and went on past
  53 files the build had not compiled, every one of them `test_configuration_compile_fail.cpp` in a case
  that must not compile. All 25 tests then ran. 20 passed. 5 stopped on a sanitizer's report in magic_enum's
  own header (`magic_enum_switch.hpp:171`), and the check stopped and said so. That is the library's to
  look at, not a fault of ours.
- The record that step printed for magic_enum was 261,039 characters. A log may hold 262,144. A project
  with a few more such files would pass that, and the step would stop again for another reason.

The rest ran on one computer. The stand-in GitHub runs the helper's own code; nothing was built.

- **The real magic_enum run, looked at again.** Its build log shows the project compiling
  `test_configuration_compile_fail.cpp` four times, each in a case that compiles (case 6). The command our
  step stopped at is another one (case 20), whose object the build never made. That is the case v27 passes
  over.
- **18 new self-tests** (`tests/test_helper_v27.py`).
  - A workspace connected to v26 starts a check with the project's own tests and is not told to update.
    This one was added after the others, and failed on the branch as it was first pushed.
  - The release: v27 is new and v26 an archive; no limit changed, and a request made for either is read by
    the other; two files of the helper changed, one of them only in its name.
  - CTest's results, in whole checks from Linux x64 to Windows x64 where the stand-in machines read a file as
    Windows does when no encoding is named: text beyond ASCII (with the very byte that stopped v26) is read
    as it was written and is the same on both machines; a byte that is not UTF-8 is kept as its number; two
    different bytes still read differently, and the check stops; the same byte on both matches; line ends
    are read as they always were.
  - The LLVM step itself, with CMake's list and a stand-in for the compiler: it goes on past a file the
    build did not compile and still does the file after it; a file the build did compile stops it; so does
    a compile stopped for time, and a command that names no object; the object is found by CMake's own
    name for it, after `-o`, joined to `/Fo`, and as a whole path; when every file compiles nothing is
    marked.
  - The app reads the mark, and takes nothing else for it. A whole check whose LLVM step passed with one
    file marked goes on to its tests and is decided by them.
  - v26's self-tests now hold v26 as an archive, byte for byte as it was installed.
- **25 faults planted, one at a time. Each made at least one self-test fail.** One slipped past at first: a
  compile stopped for time was passed over, because our stand-in compiler gave a stopped compile a good
  exit code. The stand-in was corrected.
- **Saved checks read the same.** `tests/saved_runs_compare.py` on a copy of a real workspace (95 checks):
  all 573 entries are identical under this branch and under `main` as it was before 4 December.

## What is not proven

- **More than one real run of each.** tinyxml2 once and magic_enum once.
- **Whether the sanitizer's report in magic_enum is a real fault.** It is in the library's own header, on
  Windows with clang-cl only; on Linux all 25 tests pass with the same sanitizer.
- **A project whose LLVM step prints more than a log may hold** because it has many files that must not
  compile. magic_enum came within 1 KB of it.
- **CTest writing its results in another encoding.** We read them as UTF-8, which is what CTest's file says
  it is. A byte that is not is kept as its number, not guessed.
- **A list of compile commands from a CMake older than 3.20**, which does not name the object file. The
  helper then reads the command itself (`-o`, `/Fo`). The helper installs CMake 3.31, so this is for a
  project that brings its own.
