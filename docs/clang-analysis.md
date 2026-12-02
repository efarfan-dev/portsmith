# What the before-build analysis finds in real code

Before any build, Portsmith reads a project with Clang for the target machine and reports likely
problems. Nobody had ever measured how many of those reports were real. On 28 November 2026 we
measured it on nineteen open-source libraries, exactly as their authors publish them, for three
targets each. We read the code behind the reports. Then we changed the analysis, and measured again.

**Nothing was built or run.** Clang only read the code: syntax checks, compiling to Clang's
intermediate form to compare plain `char` signed against unsigned, and Clang's own bug checker.
Nothing was linked or executed, no library's build script was used, and no GitHub machine or AI
model was involved. Clang was Apple clang 21.0.0 on an ARM Mac.

A newer check reads each file as both computers and reports only what is new on the target. It is not
part of the numbers here. See [How many known bugs we find before any build](known-bugs.md).

## Rerun the trial library self-test

The sample self-tests run with the regular suite. To also check the optional
trial archives, point `PORTSMITH_TRIAL_LIBRARIES` at the directory containing
`cwalk.zip`, `cargs.zip`, and `mio.zip`. Run the self-tests from the checkout.

```sh
PORTSMITH_TRIAL_LIBRARIES=/path/to/trial-library-zips PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1 python -m unittest discover -s tests -p test_local_analysis_real_code.py
```

With no directory configured, the archive self-test reports a skip. The rest
of the local analysis self-tests still run.

## The short answer

| | Libraries with at least one file compiled | Findings (57 library × target runs) | Real, and different on the target | True, but the same everywhere | Noise from this computer | False alarm | Unknown |
| --- | --- | --- | --- | --- | --- | --- | --- |
| The analysis as it was | 1 of 19 | 18 | 0 | 0 | 18 | 0 | 0 |
| Same, once spliced lines no longer stop it (see below) | 10 of 19 | 639 | 0 | 18 | 543 (85%) | 63 | 15 |
| **After this change** | 16 of 19 | **219** | **12** | 54 | **0** | 129 | 24 |

The three targets give the same findings for almost every library, so the 219 are 73 distinct
reports, each counted three times. Of those 73: 4 are real portability differences (in three
libraries), 18 are true but the same on every machine, 43 are false alarms and 8 we could not settle.

What this means in plain words:

- **The noise is gone.** Before, 85% of what the analysis reported was "this computer has no
  `<stdio.h>` for Windows", and similar. None of that is reported as a problem any more. It is
  listed as "not checked here", with the header that stopped each file.
- **The analysis now reads far more of each project.** The two checks that produce real findings
  (plain `char` and the bug checker) read 0 files of these libraries before. Now they read 91 and
  109 files.
- **What remains is mostly false alarms from the plain-char check.** 87 of its 102 reports (29 of
  34 distinct functions) are code that gives the same answer either way. That check needs work next (see "What did not work").
- **Later the same night we cut those by thirteen.** The plain-char check now reports 21 functions
  where it reported 34, and the 73 distinct reports are 60. All four real differences are still
  reported. See "A second pass on the plain-char check".
- **The next day we cut seven more, and found one we had misjudged.** The plain-char check now
  reports 14 functions, and the 60 distinct reports are 53. One report we had counted as a false
  alarm is real, so five of the 14 are real differences. See "A third pass on the plain-char check".

## Findings worth showing

These are real, and a developer can check them in a minute.

1. **cwalk, `src/cwalk.c` line 150** (`cwk_path_is_string_equal`). It calls
   `tolower(*first)` with a plain `char`. On x86, Windows and macOS, plain char is signed, so a
   path byte of 128 or more (any accented letter in UTF-8) is passed as a negative number. That is
   undefined for `tolower`. On ARM Linux, char is unsigned and the same call is fine. So the
   Windows-style path comparison can behave differently depending on the machine.
2. **zlib, `contrib/minizip/unzip.c` lines 274–276** (`strcmpcasenosensitive_internal`). It orders
   two file names with `c1 < c2` on plain chars. For a non-ASCII name the answer flips: `é`
   (byte 0xC3) sorts before `A` where char is signed, and after it where char is unsigned.
3. **xml.c, `test/test-xml-c.c` line 65** (and `test/test-xml-cpp.cpp` line 60), the test helper
   `string_equals`. It compares a `uint8_t` with a plain `char`. For a byte of 128 or more, it says
   "different" where char is signed and "equal" where it is unsigned.

True everywhere, and worth fixing, but not a portability difference:

- **xml.c, `src/xml.c` line 737**: on the failure path of `xml_parse_node`, the `attributes`
  array is never freed.
- **zlib, `contrib/minizip/zip.c` lines 1217–1220**: each `err = zip64local_putValue(...)`
  overwrites the last, so a failed write of the zip64 extra field is lost.

## How we classified each report

- **Real, and different on the target**: a property of the project's code that behaves
  differently on the target. All four come from the plain-char check, and we read each one.
  Whether one matters for a given move depends on the original machine. Plain char is signed on
  x86, Windows and macOS (including Apple ARM) and unsigned on ARM and RISC-V Linux.
- **True, but the same everywhere**: what Clang's bug checker says is right (a leak, a value
  stored and never read), but it is not about the target. The three CMake probe messages count
  here too: base64's `cmake/test-arch.c` stops on purpose with `#error ##arch=arm64##` to tell its
  build which processor it is on.
- **Noise from this computer**: caused by how this computer reads the code, not by the code.
  There are three kinds:
  - system headers this computer does not have for the target (`'stdio.h' file not found`);
  - the project's own headers in a folder that its build adds to the search path
    (`#include <cwalk.h>` lives in `include/`);
  - files written to be `#include`d by another file, compiled on their own. base64 compiles
    `lib/arch/avx2/codec.c`, which includes `dec_reshuffle.c` and other `.c` files; on its own,
    such a file gives "unknown type name 'uint8_t'".
- **False alarm**: we read the code and it gives the same result either way. Typical case: a
  char compared only with ASCII constants (`*p == '='`, `c >= '0' && c <= '9'`), which is false
  for every byte of 128 or more whether char is signed or not. Another: parson's "null pointer
  dereference" at `parson.c` line 644 needs `cells` to be NULL just after it was read.
- **Unknown**: we could not tell without tracing more code. Examples: `realloc(ptr, 0)` in
  minizip's `skipset.h`, where we did not trace whether the size can be 0; headers that are not in
  the upload (`tests.h`, which cargs's and cwalk's tests include but neither upload contains).

We read the code behind every distinct plain-char report and every distinct bug-checker report:
66 places in the code in all. Eight of them we could not settle, and they are counted as unknown.

## Library by library

"Now" is the analysis as it was. "Splices joined" is the same analysis, but with spliced lines
no longer stopping it. "Real" means real and different on the target; "same" means true but the
same everywhere. "Not checked here" counts the files the target syntax check could not read to
the end, out of all the project's translation units.

| Library | Target | Now | Splices joined: findings | real | same | noise | false alarm | unknown | After: findings | real | same | noise | false alarm | unknown | Not checked here |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Mustache | linux-arm64 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 of 1 |
| Mustache | macos-arm64 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 of 1 |
| Mustache | windows-x64 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 of 1 |
| SPSCQueue | linux-arm64 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 5 of 5 |
| SPSCQueue | macos-arm64 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 5 of 5 |
| SPSCQueue | windows-x64 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 5 of 5 |
| argh | linux-arm64 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 3 of 3 |
| argh | macos-arm64 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 3 of 3 |
| argh | windows-x64 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 3 of 3 |
| argparse | linux-arm64 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 50 of 50 |
| argparse | macos-arm64 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 50 of 50 |
| argparse | windows-x64 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 50 of 50 |
| base64 | linux-arm64 | 0 | 147 | 0 | 2 | 143 | 2 | 0 | 4 | 0 | 2 | 0 | 2 | 0 | 49 of 50 |
| base64 | macos-arm64 | 0 | 147 | 0 | 2 | 143 | 2 | 0 | 4 | 0 | 2 | 0 | 2 | 0 | 49 of 50 |
| base64 | windows-x64 | 0 | 146 | 0 | 2 | 142 | 2 | 0 | 4 | 0 | 2 | 0 | 2 | 0 | 49 of 50 |
| cargs | linux-arm64 | 0 | 4 | 0 | 0 | 2 | 0 | 2 | 3 | 0 | 0 | 0 | 3 | 0 | 4 of 4 |
| cargs | macos-arm64 | 0 | 4 | 0 | 0 | 2 | 0 | 2 | 3 | 0 | 0 | 0 | 3 | 0 | 4 of 4 |
| cargs | windows-x64 | 0 | 4 | 0 | 0 | 2 | 0 | 2 | 3 | 0 | 0 | 0 | 3 | 0 | 4 of 4 |
| cglm | linux-arm64 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 53 of 54 |
| cglm | macos-arm64 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 53 of 54 |
| cglm | windows-x64 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 53 of 54 |
| cwalk | linux-arm64 | 0 | 16 | 0 | 0 | 15 | 0 | 1 | 1 | 1 | 0 | 0 | 0 | 0 | 16 of 16 |
| cwalk | macos-arm64 | 0 | 16 | 0 | 0 | 15 | 0 | 1 | 1 | 1 | 0 | 0 | 0 | 0 | 16 of 16 |
| cwalk | windows-x64 | 0 | 16 | 0 | 0 | 15 | 0 | 1 | 1 | 1 | 0 | 0 | 0 | 0 | 16 of 16 |
| cxxopts | linux-arm64 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 7 of 7 |
| cxxopts | macos-arm64 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 7 of 7 |
| cxxopts | windows-x64 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 7 of 7 |
| libhydrogen | linux-arm64 | 0 | 6 | 0 | 0 | 3 | 3 | 0 | 3 | 0 | 0 | 0 | 3 | 0 | 3 of 3 |
| libhydrogen | macos-arm64 | 0 | 6 | 0 | 0 | 3 | 3 | 0 | 3 | 0 | 0 | 0 | 3 | 0 | 3 of 3 |
| libhydrogen | windows-x64 | 0 | 1 | 0 | 0 | 1 | 0 | 0 | 3 | 0 | 0 | 0 | 3 | 0 | 3 of 3 |
| mio | linux-arm64 | 0 | 2 | 0 | 0 | 0 | 0 | 2 | 3 | 0 | 0 | 0 | 2 | 1 | 2 of 2 |
| mio | macos-arm64 | 0 | 2 | 0 | 0 | 0 | 0 | 2 | 3 | 0 | 0 | 0 | 2 | 1 | 2 of 2 |
| mio | windows-x64 | 0 | 2 | 0 | 0 | 0 | 0 | 2 | 3 | 0 | 0 | 0 | 2 | 1 | 2 of 2 |
| parson | linux-arm64 | 0 | 9 | 0 | 3 | 2 | 4 | 0 | 7 | 0 | 3 | 0 | 4 | 0 | 2 of 2 |
| parson | macos-arm64 | 0 | 9 | 0 | 3 | 2 | 4 | 0 | 7 | 0 | 3 | 0 | 4 | 0 | 2 of 2 |
| parson | windows-x64 | 0 | 9 | 0 | 3 | 2 | 4 | 0 | 7 | 0 | 3 | 0 | 4 | 0 | 2 of 2 |
| picohttpparser | linux-arm64 | 0 | 6 | 0 | 0 | 3 | 3 | 0 | 3 | 0 | 0 | 0 | 3 | 0 | 3 of 3 |
| picohttpparser | macos-arm64 | 0 | 6 | 0 | 0 | 3 | 3 | 0 | 3 | 0 | 0 | 0 | 3 | 0 | 3 of 3 |
| picohttpparser | windows-x64 | 0 | 6 | 0 | 0 | 3 | 3 | 0 | 3 | 0 | 0 | 0 | 3 | 0 | 3 of 3 |
| pugixml | linux-arm64 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | not analysed |
| pugixml | macos-arm64 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | not analysed |
| pugixml | windows-x64 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | not analysed |
| termcolor | linux-arm64 | 6 | 6 | 0 | 0 | 6 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 6 of 6 |
| termcolor | macos-arm64 | 6 | 6 | 0 | 0 | 6 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 6 of 6 |
| termcolor | windows-x64 | 6 | 6 | 0 | 0 | 6 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 6 of 6 |
| tinyxml2 | linux-arm64 | 0 | 13 | 0 | 0 | 3 | 10 | 0 | 10 | 0 | 0 | 0 | 10 | 0 | 3 of 3 |
| tinyxml2 | macos-arm64 | 0 | 13 | 0 | 0 | 3 | 10 | 0 | 10 | 0 | 0 | 0 | 10 | 0 | 3 of 3 |
| tinyxml2 | windows-x64 | 0 | 13 | 0 | 0 | 3 | 10 | 0 | 10 | 0 | 0 | 0 | 10 | 0 | 3 of 3 |
| utf8_h | linux-arm64 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 12 of 12 |
| utf8_h | macos-arm64 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 12 of 12 |
| utf8_h | windows-x64 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 12 of 12 |
| xml_c | linux-arm64 | 0 | 6 | 0 | 1 | 5 | 0 | 0 | 3 | 2 | 1 | 0 | 0 | 0 | 5 of 5 |
| xml_c | macos-arm64 | 0 | 6 | 0 | 1 | 5 | 0 | 0 | 3 | 2 | 1 | 0 | 0 | 0 | 5 of 5 |
| xml_c | windows-x64 | 0 | 6 | 0 | 1 | 5 | 0 | 0 | 3 | 2 | 1 | 0 | 0 | 0 | 5 of 5 |
| zlib | linux-arm64 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 36 | 1 | 12 | 0 | 16 | 7 | 48 of 48 |
| zlib | macos-arm64 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 36 | 1 | 12 | 0 | 16 | 7 | 48 of 48 |
| zlib | windows-x64 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 36 | 1 | 12 | 0 | 16 | 7 | 48 of 48 |

A library with 0 findings and every file "not checked here" (argh, cxxopts, termcolor) was still
read, at least in part, by the plain-char check and the bug checker, which found nothing to report.
Mustache, utf8_h and pugixml had no file compiled at all (see "What did not work"). The "not checked
here" column is about the target syntax check only.

## What we changed

All in `src/mission_control_next/llvm_clang/local_analysis.py`. New analyses are marked
`profile: local-static-v2`. Saved analyses are not touched and read exactly as before.

1. **What cannot be checked here is said once, plainly, and is not a finding.** A file stopped by
   a system header this computer lacks goes into a new `not_checked` list, with the header, the
   line it stopped at and why. The first limitation now sums it up, for example: "Not checked
   here: 6 of 6 files could not be read to the end for windows-x64. 6 stopped at a system header
   of windows-x64 that this computer does not have (iostream). That is a limit of this computer,
   not a problem found in the project…". Only that one compiler message is moved. Every other
   message in the same file stays a finding, including one before the missing header. The
   compiler's full output is still recorded under the stage, word for word.
2. **Spliced lines no longer stop the analysis.** The include check refuses any file with a
   backslash at the end of a line, because such a "splice" can hide an `#include` from a check
   that reads line by line. That refused 17 of the 19 libraries outright. Now the check is shown
   each file the way Clang reads it, with spliced lines joined by Clang's exact rule, so a hidden
   `#include` becomes an ordinary one and is judged as such. The check itself is unchanged.
3. **One refused file no longer stops the whole project.** Each translation unit is now compiled
   only if every project file it could possibly open has passed the same include check. "Could
   possibly open" is deliberately generous: every project file whose name appears anywhere in its
   text, in any capitalisation, followed from file to file. As a backstop, the compiler's own
   list of the files it entered must fall inside that set, or the whole run is thrown away unread.
   So cxxopts's library files are checked even though its bundled `catch.hpp` is refused.
4. **The project's include folders are searched.** When an `#include` names a project file that
   only one project folder holds, that folder is searched too, as the project's build would. A
   folder holding a file named like a system header is never added (libhydrogen ships its own
   `stdlib.h` for WebAssembly). This is what let the plain-char check and the bug checker read
   termcolor, cwalk and cargs at all. (zlib was let in by the previous change.)
5. **Files written to be included are not judged on their own.** A `.c` file that another
   project file `#include`s, and that does not compile alone, is listed as "read as part of" that
   file. A real error in it still shows when the file that includes it is compiled.
6. **One slow or noisy file no longer ends the analysis.** A file that runs out of time or prints
   too much is listed as not checked, and the files after it are still checked. The syntax
   check's output limit went from 16 KB to 256 KB, the same as the bug checker's. On Windows,
   libhydrogen's `impl/random/windows.h` includes `<windows.h>`. With no Windows headers here,
   Clang found that file itself again, 200 levels deep, and the list of entered files alone
   passed 16 KB.
7. **A gap in the include check is closed.** The check splits lines the way Python does, which
   also ends a line at a form feed. Clang does not. So `#<form feed>include "/some/file"` passed
   the check and reached the compiler. It was then stopped by the second line of defence (the
   compiler's list of entered files), so nothing leaked. The text the check reads now has those
   characters turned into spaces.

The self-tests in `tests/test_local_analysis_real_code.py` hold both sides. Some would fail if a
real finding were hidden; others would fail if the noise came back. Some try to get round the
include check. We planted twelve faults one at a time (missing headers back as findings,
splices not joined, the reachable set too small, capitals ignored, and others) and watched a
self-test fail for each.

## A second pass on the plain-char check

We ran the check again on the nineteen libraries and looked at the compiler's text behind each of
its 34 reports. Two causes accounted for thirteen of them.

1. **Debug records were compared as if they were code** (ten reports: eight in tinyxml2, one in
   zlib's minizip, one in mio). The check compiles each file twice and compares the two results function by
   function. With the Clang on this computer, each result carries debug records, and their
   numbering shifts between the two compilations. A function whose code was identical both ways
   was reported because its records were numbered differently. Debug records are now left out of
   the comparison. This was a plain fault, not a judgement call.
2. **A char handed to a routine that converts it straight back** (three reports: cargs, parson,
   tinyxml2). `strchr(set, c)`, `memchr` and `fputc(c, f)` take the character as an `int` and the C
   standard has them convert it back to a char. The two compilations differ only in how the char
   is widened on the way in, and the result cannot depend on it. The check now sets a function
   aside when that widening is the only difference and every use of the widened value is one of:
   equality with an ASCII constant, narrowing back to a char, keeping the low byte, or one of
   twelve C library routines that convert it back, in the argument that is the character. If
   the project defines such a routine itself, it is not trusted.

| Plain-char check, 19 libraries, one target | Before | After |
| --- | --- | --- |
| Functions reported | 34 | 21 |
| Of which real differences (cwalk, zlib's minizip, xml.c's two test helpers) | 4 | 4 |
| tinyxml2 | 10 | 1 |
| zlib | 9 | 8 |
| cargs | 3 | 2 |
| mio | 3 | 2 |
| parson | 1 | 0 |

What it does not do. Seventeen of the 21 are still not real differences, or ones we could not
settle (the third pass, below, takes seven of them and finds one of them real). The ones we looked at:
a char passed to a printing function through a pointer (cargs), a char passed to one of the
project's own functions that only compares it with ASCII (picohttpparser's `decode_hex`, zlib's
`update_keys` and `bits`), and range checks written as two separate comparisons. Clearing those
safely means following the value into the project's own functions, which this pass does not do.

Each rule has self-tests that try to get round it: a table index, `tolower`, an ordered
comparison, equality with 200 and with EOF, the length argument of `memset`, a project that
defines its own `putchar`. We planted eight faults in the rules one at a time and a self-test
failed for each.

## A third pass on the plain-char check

On 29 November we read the compiler's text behind each of the 21 remaining reports. The second
pass stops at the first use of a widened char that it does not know. In seven reports, following
the char a little further shows that the difference cannot reach a result. There were four kinds.

1. **The project's own function keeps only the low byte** (four reports, all in zlib's minizip:
   `init_keys` twice, `unzOpenCurrentFile3`, `unzReadCurrentFile`). Each hands a char to
   `update_keys`, which uses it only as `(key ^ c) & 0xff`, and none of them uses what
   `update_keys` hands back. The check now follows a char into the project's own functions, up to
   three deep, and keeps track of which bits can differ between the two compilations. A value
   that reaches memory, a branch, an index or a call it cannot follow keeps the report.
2. **The project's own function gives the same answer for every byte** (one report:
   picohttpparser's `phr_decode_chunked`, which calls `decode_hex`). For a function of one number
   made only of arithmetic, comparisons and branches, the check works out the answer from the
   compiler's text for every byte from 128 to 255, widened each way, and compares. `decode_hex`
   answers -1 for all of them, both ways. Nothing is run.
3. **The char comes from a constant table of small numbers** (one report: `decomp` in zlib's
   `contrib/blast`, whose table `extra` holds 0 to 8). A number below 128 is the same either way.
4. **The char is read as a number only after a test that only an ASCII character passes** (one
   report: `h2b` in zlib's `test/infcover.c`, which adds a char to a total only inside
   `if (c >= '0' && c <= '9')` and the like). The test is tried on all 256 values. It must be on
   the same char, and the code must be reachable only when the test passes.

One thing we did not expect. A function that only its own file calls is shaped by the optimiser
around how it is called, so `update_keys` came out as `(c ^ k) & 255` in one compilation and
`(k & 255) ^ c` in the other, each right only for its own caller. Neither text can be trusted for
the other's values. When that happens the file is compiled once more, both ways, with the
function's address taken, which stops the shaping. This is compiled, never run.

| Plain-char check, 19 libraries, one target | Second pass | Third pass |
| --- | --- | --- |
| Functions reported | 21 | 14 |
| Of which real differences | 4 (as we counted then) | 5 |
| zlib | 8 | 2 |
| picohttpparser | 3 | 2 |
| Time for the nineteen libraries on this computer | 93 seconds | 95 seconds |

**One report we had wrong.** mio's test helper `test_at_offset` (`test/test.cpp`, line 168) prints
two bytes with `%d` when they do not match: "expected(%d) <> actual(%d)". For a byte of 128 or
more that prints a negative number where char is signed and a positive one where it is unsigned.
We had counted it as a false alarm. It is a real difference, though only in what a failing test
prints. The five real ones are now cwalk, zlib's minizip, xml.c's two test helpers, and this.

**What is left.** Nine of the 14 are still not real differences, or ones we could not settle:

- cargs, two: a char handed with `%c` to a printing function that the caller supplies through a
  pointer. We cannot know what that function does.
- libhydrogen, two: its own `strchr` and `strrchr` for WebAssembly compare with `(char)c`. The
  answer is the same, but the two compilations are written differently, not just widened differently.
- picohttpparser's `parse_http_version` and `parse_response`, and tinyxml2's `GetCharacterRef`:
  a digit is subtracted after a digit check, and the compiler writes the two versions in a
  different order or width.
- mio's `main` in `test/test.cpp`: a counter the code keeps between 33 and 125, which the
  optimiser cannot see.
- zlib's `minizip.c` `main`: not settled.

**How we tried to break the rules.** Five small programs of the four kinds are set aside.
Eighteen near misses stay reported: nine bits kept, the number stored, the number handed back and
added up, a function another file may replace, a function that answers differently from 128 up,
a table with an entry of 200, a table that can be written, a test that lets values above 127
through, a test on another char, two different chars compared. More tests give the follower
compiler text directly. We then planted faults in the rules one at a time. The first round caught
11 of 18, which showed seven conditions that no test reached. We added tests for those and for
five more conditions, and now each of the 23 faults makes a self-test fail.

**What this does not show.** The rules were written from these nineteen libraries, so the count
on them flatters the check. Another library can have kinds we have not seen. The table rule trusts
that an index stays inside the table, which C requires of the program anyway.

## Three rules that refused too much

Some libraries are still mostly unread because a check that runs before the compiler refuses
their files. On 29 November we looked at the three refusals that cost the most and found that each
was wider than the danger it guards against.

1. **Two question marks.** The compiler rewrites nine three-character sequences before it reads
   anything else (`??=` becomes `#`, `??/` becomes a backslash), so one can hide an `#include` or
   a line splice. The check refused any file with `??` in it. cglm has a comment that ends in
   "???" and utf8.h a test string "A???B"; neither is one of the nine. Now only the nine are
   refused. A self-test asks the compiler itself which sequences it converts, for every printable
   character, and requires that list and ours to be the same.
2. **A long file.** The check borrowed the reading view's limit of 20,000 tokens per file, which
   exists because the reading view sends tokens to a model. `pugixml.cpp` has 69,698. The check
   now reads any file a project can hold; the reading view keeps its limit.
3. **More than 64 source files.** A project over the limit got no analysis at all. Now the first
   64 are read, the project's own code before its tests and examples, and the rest are listed as
   not checked here. A project within the limit is read exactly as before.

**What it bought, measured on the nineteen libraries: very little yet.**

| | Before | After |
| --- | --- | --- |
| Files the plain-char check reads | 91 | 93 |
| Files the bug checker reads | 109 | 111 |
| Libraries with at least one file read by them | 15 | 16 |
| Plain-char reports | 14 | 14 |

pugixml is read for the first time, but only one file of 69, and zlib gains one. Behind each
refusal we removed stood another rule, and these are real safety rules:

- **pugixml:** `pugixml.hpp` has `#define PUGIXML_SOURCE "pugixml.cpp"` followed by
  `#include PUGIXML_SOURCE`. An include written through a macro is refused, because what it
  names is not known until the compiler has run. 63 files can reach that header.
- **cglm:** one of its headers has `#include "../common.h"`, and no such file sits there. A real
  build finds it through its search folders. Here the same search would look one folder above the
  project, so it is refused. 53 files can reach it.
- **utf8.h:** its test framework pastes names together in a file that also mentions
  `__has_include`. A file probe assembled from pasted pieces is refused.

We have not relaxed these three. Each can be done safely only with care, and each needs its own
attack tests.

**How we tried to break the changes.** For each of the nine sequences: at the start of a line as
a hidden `#include`, inside a comment, inside a string, and after one or two extra question
marks. A long file with a bad include, an alternative `%:include`, a trigraph or a file-loading
pragma after its 30,000th token. Nine faults planted one at a time; the first round caught eight,
and a test now covers the ninth.

## What did not work

- **The target syntax check still reads almost nothing to the end.** Without the target's system
  headers, every file stops at its first `#include <...>` of one. Of 168 files compiled, one was
  read to the end. The analysis now says so honestly, but it is not yet a useful check. Giving
  it real headers would change that: the macOS SDK on a Mac for macOS targets, Clang's own
  freestanding headers for every target, or a downloaded sysroot.
- **The plain-char check is mostly false alarms on real code.** 87 of its 102 reports are
  functions that compare a char only with ASCII constants, or hand it to `strchr` or `fputc`,
  which convert it back. Its own "try every value from 128 to 255" step clears such functions
  only when they take a single number, and it did not clear tinyxml2's one-number member
  functions such as `XMLUtil::IsUTF8Continuation`. We think its probe calls them by their bare
  name and fails to compile; we did not confirm that. (It turned out to be the debug records;
  see "A second pass on the plain-char check", which removed thirteen of these reports.)
- **Some libraries are still mostly refused by the include check.** That check is not ours to
  change tonight (it lives in `translation_tokens.py`).
  - pugixml is not analysed at all: 69 translation units against a limit of 64. Its
    `pugixml.cpp` is also over the include check's limit of 20,000 tokens per file.
  - cglm: 53 of 54 files are refused. One comment in `simd/arm.h` contains `???`, which the
    check refuses as a possible trigraph, and every file reaches it.
  - utf8_h: all 12 are refused, for a test string `"A???B"` and a token-pasting macro near the
    word "include" in `utest.h`.
  - argparse (35 of 50 files), cxxopts (2 of 7), argh (1 of 3) and Mustache (its one test file)
    are refused for bundled test frameworks over 20,000 tokens. So is zlib's `crc32.c`, for its `crc32.h` table, and one SPSCQueue benchmark,
    for a computed `#include`.
- **The bug checker reads with this computer's headers, whatever the target.** For a Windows
  target it reads the POSIX side of each `#ifdef`. Its reports are about the code, not the target.
- **The Workbench's Analyze step shows only findings.** The new "not checked here" summary
  appears in the compiler output view and in the report's limitations, but not in that step.
  Showing it there is a change in `frontend/`, outside this work.

## How to measure it again

The script that ran the analyses lives outside the repository. It imports each library ZIP into
a fresh workspace made with `application.initialize`, loads it back from the project store, and
calls `local_analysis.analyze(files, wire.PLATFORMS[target])`, as the Workbench does. It ran with
`python -I`, and the libraries were read as data only.
