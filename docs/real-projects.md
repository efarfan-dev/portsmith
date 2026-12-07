# Portsmith on three real libraries

We wrote Thermal Drift and Shopping Total, two of the three built-in examples, with a bug planted
on purpose. They show the workflow, not that Portsmith copes with code it has never seen. So on 27
November 2026 we ran it on three small open-source libraries exactly as their authors publish
them: downloaded as a ZIP, uploaded, nothing edited. We tried more after that. One of them, mio,
is now the third built-in example.

This page says what happened, including what did not work.

## The three projects

| Library | What it is | Size as uploaded | Its own tests |
| --- | --- | --- | --- |
| [cargs](https://github.com/likle/cargs) | Command-line argument parser, C | 49 files, 56 KB | 23, run through one test program |
| [cwalk](https://github.com/likle/cwalk) | File path library, C | 76 files, 145 KB | 180, run through one test program |
| [tinyxml2](https://github.com/leethomason/tinyxml2) | XML parser, C++ | 273 files, 3 MB | 1 (a program that runs every case and counts failures) |

## What happened

| Library | Built and tested on | Then on | Result |
| --- | --- | --- | --- |
| cargs | Linux x64: 10 of 10 pass | ARM Linux: 10 of 10 pass | **Same behaviour.** Every result matches |
| tinyxml2 | Linux x64: passes | ARM Linux: passes | **Same behaviour.** The result matches |
| cwalk | Linux x64: 10 of 10 pass | Windows x64: does not build | **A real difference.** See below |
| cwalk, with one build setting added | Linux x64: 10 of 10 pass | Windows x64: 10 of 10 pass | **Same behaviour.** Every result matches |

Every build ran on a GitHub machine of that kind: thirteen builds in all for these three,
counting the ones we repeated after fixing Portsmith. Nothing was run on our own computers.

### cwalk on Windows

The Windows build stopped with five errors, all the same, all in one of cwalk's test files:

```
error: 'strcpy' is deprecated: This function or variable may be unsafe. Consider using strcpy_s
instead. To disable deprecation, use _CRT_SECURE_NO_WARNINGS. [-Werror,-Wdeprecated-declarations]
```

Portsmith reported the failure in the compiler's own words and claimed nothing about the tests.

Then we asked an AI model (Codex, one request, 47 seconds) what to do about it. Its answer, in
short:

- The five `strcpy` calls are in `normalize_test.c`, which is a test and therefore read-only.
- cwalk turns warnings into errors. For Microsoft's compiler its build file also defines
  `_CRT_SECURE_NO_WARNINGS`, which accepts those calls. For Clang it does not.
- The fix belongs in the build settings. It would not edit the test, and it would not put the
  definition in cwalk's public header, because that would change things for everyone who uses the
  library.
- So it proposed no change, and asked one question: do you approve adding
  `-D_CRT_SECURE_NO_WARNINGS` to the Windows build, with warnings-as-errors and every test kept?

That is the behaviour we want: a correct diagnosis, no edit to a test to make it pass, and a
question where the decision is a person's.

We said yes and ran it again with that one definition: cwalk builds on Windows and all ten tests
pass with the same results as on Linux.

Two honest notes on this:

- That first time we added the definition through the plan's settings by hand, because the model
  had no way to propose it. It has one now: in a check between two systems, a model may add a
  compiler definition for the target system alone, as three lines in the project's build file,
  and you review it like any other change. The name must be one the project's own code never
  mentions, so it can only reach the toolchain's headers.
- We then went back to the run where the model was waiting on its question and answered yes
  (28 November, a second request, 87 seconds). It proposed exactly this, and nothing else:

  ```diff
     enable_warnings(cwalktest)
  +if(WIN32)
  +target_compile_definitions(cwalktest PRIVATE _CRT_SECURE_NO_WARNINGS)
  +endif()
  ```

  We approved it in Review and built it on a Windows machine: cwalk builds, and all ten tests
  pass with the same results as on Linux. So the whole path now runs in the page: the failure,
  the model's question, your answer, its change, your approval, the build. Once, on one library.
- Portsmith builds with Clang on every platform. cwalk's authors build on Windows with
  Microsoft's compiler, where the first failure does not happen. A project that only supports
  Microsoft's compiler on Windows can show failures here that its own users never see.

### Also tried: outside libraries on Windows

Separately from the three libraries, we built a small program of our own that needs two outside
libraries (fmt and nlohmann-json) fetched by vcpkg, on a Windows machine. vcpkg installed both at
the versions the project pins, the program built with Clang, and its test passed. Until now this
had only been tried on Linux, with one library. Conan on Windows was tried the next night; see
"Outside libraries, Linux then Windows" below.

## A wider trial, 28 November 2026

We wanted more real failures for the AI step to work on, so we looked for them in two places.
Most of what we learned was about Portsmith, not about the models.

### Sixteen more libraries, planning only

We downloaded sixteen more small open-source libraries as published and asked Portsmith to plan
each one. Planning is local and costs nothing.

| Result | Libraries |
| --- | --- |
| Planned, ready to build | pugixml, libhydrogen |
| Refused: tests spread over several programs, or none Portsmith can find | Mustache, SPSCQueue, argh, argparse, base64, cxxopts, mio, parson, termcolor, utf8.h, xml.c, zlib |
| Refused: more include folders than the limit of 16 | cglm |
| Refused: no CMake build | picohttpparser |

Two of sixteen. Counting the three from the day before, Portsmith can plan five of nineteen real
libraries as published. The usual reason for a refusal is the one already listed under "What is
still true": a library whose tests are spread over several programs is not supported.

### Five cases built on real machines, Linux then Windows

| Case | What happened |
| --- | --- |
| libhydrogen, today's version | **Same behaviour.** Passes on Linux, and the result matches on Windows, with nothing changed |
| cwalk as it was in July 2020, just before its authors fixed a Windows build failure | No baseline: a 2020 version with warnings-as-errors does not build with a 2026 compiler, on Linux either |
| cargs as it was in July 2020, likewise | The same |
| pugixml as it was in September 2020, just before a Windows-only crash was fixed | No baseline: on Linux, the sanitizer Portsmith builds with reported undefined behaviour in that version |
| tinyxml2 as it was in 2019, just before a Windows build fix | Our build helper stopped without a result. See below |

Old versions turned out to be a poor source of test cases: three of four could not give a baseline
with today's tools. In each case Portsmith stopped and said why; it claimed nothing.

### tinyxml2 from 2019: a fault of ours, then a real difference

That version builds a shared library, and a shared library on Linux is built as a file with links
pointing at it. Our build helper refused links outright and stopped without a result. It now
leaves a build's links out of what it keeps and lists them by name; a link in the source folder
is still refused.

With that fixed, the Linux build passes, and the Windows build fails at its first step:

```
CMake Error at CMakeLists.txt:8 (cmake_minimum_required):
  Compatibility with CMake < 3.5 has been removed from CMake.
```

The project's build file asks for a CMake version from 2008. The CMake on GitHub's Linux machine
still accepts that; the newer one on its Windows machine does not. That is a real difference
between the two machines, and it is in the tools, not in the code.

We asked Codex (one request, 33 seconds). This project is too large to send whole, so it was sent
the two build files the failure names, out of 207 files. Its answer:

- The failure is in CMake's configuration step; no code was compiled and no test ran.
- Fixing it means changing the version the build file asks for, and that is outside what it may
  change in a build file. The one thing it may add, a compiler definition, cannot fix this.
- So it proposed no change, and asked: use a CMake that accepts the old declaration, or pass
  CMake's own compatibility setting, leaving the project's files as they are?

That is a correct diagnosis and a correct refusal. Portsmith has no way yet to act on the answer:
it does not pin one CMake version across machines, and it has no setting for CMake's
compatibility option.

### The AI step so far

| Real failure | Model | What it did | Outcome |
| --- | --- | --- | --- |
| cwalk on Windows: deprecated `strcpy` under warnings-as-errors | Codex | Asked first; after a yes, proposed a three-line definition for Windows only | Built on Windows, 10 of 10 match |
| tinyxml2 (2019) on Windows: build file too old for the Windows machine's CMake | Codex | Declined to change what it may not change, and asked | Not fixed: Portsmith cannot yet act on the answer |

Two failures, three requests, one model. Claude was run on both the next night; see "The AI step,
continued" below.

## The night of 28 November 2026

Twenty more builds on GitHub's machines and seven more AI requests. This is what they showed.

### Windows projects are now built the way Windows projects are built

Until this night Portsmith built with the same Clang command on every system. On Windows that is
not how most projects are built: they are written for Microsoft's compiler. cwalk showed the cost:
it failed on Windows for a reason its own users never see.

Now, on Windows, a CMake project that needs no outside libraries is built with `clang-cl`: Clang
in the mode that accepts Microsoft's options and reports itself as Microsoft-compatible, so a
project's `if(MSVC)` branch is the one that runs. We also install one CMake version (3.31.10) on
every machine, so the same build file is read the same way everywhere.

| Case, Linux x64 then Windows x64 | Before | Now |
| --- | --- | --- |
| cwalk as published | Did not build on Windows until a definition was added | **Builds, 10 of 10 match, nothing added** |
| tinyxml2 as it was in 2019 | Stopped at CMake's first step on Windows | Configures, builds, and its test passes on both. See the next section |
| libhydrogen | Matched | Matches |
| Our Thermal Drift example, with Windows as the original | Not tried | Its 6 tests pass on Windows; the ARM Linux target fails the checks we planted a bug for, as designed |
| A program needing a library through vcpkg | Passed | Broke, then fixed the same night. See below |

A project that uses vcpkg or Conan on Windows is still built with plain Clang, as before.

**A fault of ours, found by the last build.** The newer CMake writes the compiler's path on
Windows in its short form (`CLANG_~1.EXE`). Our helper no longer recognised that as Clang, and the
vcpkg project stopped at the step that collects Clang's own evidence. We fixed the helper and ran
it again: every step passes.

### tinyxml2 from 2019: the same output, cut short

With the CMake version settled, this old version builds on Windows and its one test passes on
both systems. Portsmith still called the two runs "different". The cause was ours: CTest keeps
only the first 1,024 bytes of what a passing test prints, and ends it with a note saying how much
was removed. The note is not the same on the two systems, so the comparison saw a difference in
text the program never printed.

Portsmith now recognises output that was kept only in part, does not compare it, and says so in
the result: "what 1 test printed was kept only in part and not compared". The test's pass or fail
is still compared. This is self-tested with the real text from that run. We have not built the
library again since.

### pugixml: a sanitizer report in the project's own test code

Portsmith builds with a sanitizer that stops a program at the first undefined behaviour. On
pugixml, today's version, it stops in the baseline:

```
src/pugixml.cpp:9400:28: runtime error: constructor call on misaligned address
```

The cause is pugixml's own test allocator, which places blocks against a guard page on purpose.
It is not a fault in the library and it is the same on every system. Portsmith used to say only
that the baseline did not pass. It now quotes the sanitizer's message with its file and line, and
offers **Skip sanitizer**, which builds this one check again without it and records that choice
in the result.

With the sanitizer off, 991 of pugixml's 992 tests pass on Linux. The one that fails is our doing:
it reads a file whose name is in Cyrillic (`tests/data/тест.xml`), and Portsmith leaves out files
whose names are not plain ASCII. It lists the file as left out. Not fixed yet.

The Skip sanitizer button is self-tested. The run above was made by changing the setting by hand;
the button itself has not yet been pressed on a real library.

### Outside libraries, Linux then Windows

Two small programs of ours, one needing a library through Conan and one through vcpkg, built on
Linux and then on Windows. Both build and pass on both, and the project's own test matches. This
is the first time Conan ran on Windows.

Four of the extra input checks were called different, and the only difference was the line
ending: Windows wrote `hello\r\n` where Linux wrote `hello\n`. Portsmith still reports that as
different, because it is, and now says what kind of difference it is: "The target's output
differed from the original only in line endings". Treating the two as the same is a choice we have
not offered yet.

### The AI step, continued

| Real failure | Model | What it did | Outcome |
| --- | --- | --- | --- |
| cwalk on Windows, on a fresh copy of the project | Codex | Proposed the three-line Windows definition directly | Passed Portsmith's checks |
| The same | Claude (Sonnet) | Proposed the identical three lines, in 55 seconds | Passed Portsmith's checks |
| tinyxml2 (2019) on Windows, build file too old | Claude (Sonnet) | Diagnosed it correctly, and proposed wrapping the version line in a condition | **Refused by Portsmith**: a model may add a compiler definition to a build file and nothing else |

So on the one failure both models could fix, both proposed the same change. On the one neither was
allowed to fix, Codex asked a question and Claude proposed a change that Portsmith turned down
before anyone saw it as a diff. The rule held either way. Two failures and two models is still
not a track record.

**Project memory, tried and not shown to help.** Portsmith keeps an owner's earlier answers with a
project. We ran a second check of cwalk on the project where the owner had already said yes. The
model proposed the definition directly and cited that decision. Then we ran the control: the same
failure on a copy of the project with no memory. The model proposed the same change. So on this
case memory changed the explanation and not the result. A case where the owner said no is the
real test, and we have not run it.

### The English reading view on three real projects

We ran the reading view on three small real projects whose comments are in Chinese, Russian and
Spanish (74 files, one request each, 21 to 86 seconds). We compared every file before and after:

- every line of comment that was not in English was translated;
- text inside quotes, which a program prints, was left alone;
- with comments removed, the code was identical in all 74 files.

One limit we found while looking for projects: of twelve real projects with comments in another
language, six could not be uploaded at all, because their source is not saved as UTF-8 (older
Chinese and Western European encodings). Portsmith refuses them and says why. That is half of the
projects this view is for.

### What Clang says before anything is built

Portsmith runs Clang's analysis on your computer before a build. We measured it on the nineteen
libraries for the first time. Before this night it could read the files of one library in
nineteen, and everything it reported was noise. After the work described in
[clang-analysis.md](clang-analysis.md) it reads sixteen of nineteen and makes 60 distinct reports:
4 are real portability differences, 18 are true on every system, and most of the rest are false
alarms from one check (down by thirteen during the night). The next day a third pass took the
60 to 53 and found that one report we had dismissed is real, so 5 are real. That page lists
what we found.

### Installing, and other systems

- **One command installs Portsmith.** GitHub's machines ran the install from a clean start on
  Ubuntu with Python 3.9 and 3.13, on macOS and on Windows: all five steps passed on all four.
- **Portsmith's own self-tests on other systems.** macOS: all pass. Windows: 39 of 299 fail. The
  app installs and starts on Windows, but it cannot yet read its own settings there, and the
  before-build analysis finds nothing. Portsmith checks projects *for* Windows on GitHub's
  machines; running the app itself *on* a Windows computer does not work yet.

## 29 November 2026: tests spread over several programs

Until now a library whose tests run through more than one program had to be configured by hand.
We asked Portsmith to plan all nineteen libraries again and read each refusal. Tests spread over
several programs was the only thing stopping two of them (mio and xml.c), and one of two or three
things stopping nine more.

What changed, all in how the plan is written. The build helper did not change: when tests go
through CTest it already builds everything.

- **Every test program is built and run, and one is kept.** The kept one is what the analysis
  reads and what is saved from the build. It is the program built under the fewest conditions, so
  that it exists on both machines. The plan names them all.
- **A folder reached through the file's own folder is followed.** xml.c reaches its tests with
  `add_subdirectory("${CMAKE_CURRENT_LIST_DIR}/test")`. A path that climbs above the project is
  not followed.
- **A test built only for another system is not a check.** See mio below.

| Planning the nineteen, as published | Before | After |
| --- | --- | --- |
| Planned, nothing left to choose | 5 | 7 |
| One thing still in the way | 4 | 6 |
| Two or three things in the way | 10 | 6 |

The one thing still in the way, for those six: outside libraries Portsmith reads the project as
declaring and will not skip (base64, cxxopts, zlib), a folder layout it does not accept (utf8.h),
no test program in the CMake files (parson), and more than 16 include folders (cglm).

### xml.c: four test programs, the same on ARM Linux

xml.c registers six tests through four programs. Two of the six run a program under valgrind,
which GitHub's machines do not have, so we took those two out first, as a person would in the
check editor. The other four were built and run on Linux x64 and on ARM Linux. All four passed
on both, and the results match. Two builds.

### mio: one fault of ours, then a real fault of the library's

mio has one test on Linux and four on Windows: three of its test programs sit under `if(WIN32)`.

The first try stopped on Linux, and that was our fault. The plan had listed all four tests as
checks. The Linux build ran the one that exists there, it passed, and Portsmith refused the
result because the tests that ran were not the reviewed checks. One build, no result.

We changed the plan: a test that the build files build only for another system (under CMake's own
`WIN32`, `UNIX`, `APPLE` or `LINUX`, alone or negated) is left out and named in a note, and the
tests both machines have are named in the check, so the other machine runs the same ones. Any
other condition is not decided, and the test stays.

The second try ran to the end. On Linux x64 the test passed. On Windows the same test was stopped
by the sanitizer:

    include/mio/detail/mmap.ipp:273:31: runtime error: load of value 72, which is not a valid
    value for type 'bool'

Line 273 is `is_handle_internal_ = std::move(other.is_handle_internal_);` in the move assignment.
The field is declared `bool is_handle_internal_;` with no starting value, and the object moved
from here never set it. Reading it is undefined on every system; on Linux the leftover value
happened to be 0 or 1, and on Windows it was 72. Portsmith reported it as the sanitizer's report
of undefined behaviour, not as an ordinary test failure. Two builds.

This is one run on one version of mio. We have not reported it to mio's authors.

mio is now a built-in example, with the same files we used here and the same two computers.
Opening it builds nothing. Repeating this result needs builds on Linux and Windows.

### mio: the fix, proposed by a model and proven on Windows

The same run was then taken through the model step, with Codex.

The first answer was right and Portsmith refused it. The model named the cause, "reads an
uninitialized is_handle_internal_ flag while moving an unmapped basic_mmap", and proposed to
give the field a starting value. It left the plain-char warnings alone and said why. But mio
ships its code twice, as separate headers and as one all-in-one header, and the model fixed
both. The all-in-one header is 59 KB. A file a model may replace is limited to 32 KB here, and an
answer is accepted or refused whole, so a correct fix was refused. Portsmith said so in plain
words and used nothing from the answer.

We asked again, with a note to change only `include/mio/mmap.hpp`, the header the test uses.
The second answer changed one line:

    -    bool is_handle_internal_;
    +    bool is_handle_internal_ = false;

We compared the proposed file with mio's original ourselves; that line is the only difference.
We accepted it, and Portsmith built and ran the test again on Windows with the change. It passed,
and the result matches the original run on Linux. The run's history shows all three: Linux
passing, Windows stopped by the sanitizer, Windows passing with the fix.

Later the same day we ran the fixed code on Linux again, with "Recheck on Linux x86-64": the test
passes there too. The fix is now run on both systems.

That recheck first showed a fault of our own. Pressing the button saved a plan that failed its
own file check, because mio has hidden files (`.gitignore`, `.travis.yml`) that a plan leaves
behind, and the finished check could then not be opened at all. We fixed the check and ran the
recheck for real.

Two model requests and two builds. What this does not show:

- **The 32 KB limit stopped a correct answer.** (Since 30 November, the model is told which files are
  too large before it answers.) When this ran, a library that ships an all-in-one header larger than
  that could not have it fixed by a model here, and the person had to tell the model to leave it, as
  we did. Since 2 December such a file can be changed with exact replacements instead; that is how
  Mustache's 41 KB header was repaired (see "2 December 2026" below).
- **It is one fault in one library.**

### 29 November 2026: a new build helper, tried and held back

We tried a new release of the build helper that lets a project with an optional outside package,
or with up to 20 include folders, be planned. With it cxxopts and cglm, which could not be
planned before, both got a complete plan with nothing configured by hand. Both then failed on
the real machine, one build each:

- **cxxopts** built, and then the helper stopped: the files the build left behind were larger
  than the helper may keep. No result came back.
- **cglm** has its test program put in the top of the build folder by its own build files. The
  plan looked for it in `test/`, the helper did not find it, and stopped.

In both cases the helper ended with an error of its own where it should have said in a sentence
what was wrong. That release was held back. A plan that fails on the real machine is not a
library that works.

### 29 November 2026: the second try, on real machines

A second release fixed all three things: it reads where a project's own build files put a test
program, it keeps what the evidence needs from a build folder and lists what it leaves, and a
missing test program or evidence that is too large ends with a report and a sentence. Six real
builds, one run each:

| Library | Linux x64 | ARM Linux | Outcome |
| --- | --- | --- | --- |
| cglm | passes | passes, results match | Behaves the same. Could not be planned before. |
| cxxopts | passes, 10 tests | all 10 run; 2 print different text | Differs. Could not be planned before. |
| xml.c | passes, 4 tests | not run | Still works with the new release. |

- **cxxopts "differs" was our false alarm.** We read the two tests' output from both machines:
  18 lines each, and the one line that differs is CMake's own "Configuring done (0.3s)" against
  "(0.2s)". All ten tests pass on both and print the same otherwise. Portsmith now leaves that
  number out of the comparison. The saved run keeps its verdict; cxxopts has not been run again
  under the new rule.
- **One of the six builds was our own mistake.** xml.c has two tests that need valgrind, which
  the build machine does not have. The plan says so and offers to take them out; we forgot, and
  the run came back "did not pass", reported cleanly. The run above is the next one, with the
  two taken out.
- **xml.c was not run on ARM Linux with this release.**

Portsmith can now plan nine of the nineteen trial libraries as published, up from seven.

### What this does not do yet

- **mio's three Windows-only tests were not run at all.** There is nothing on Linux to compare
  them with, so they are left out. Running them and reporting what they do would be worth having.
- **The other direction is now handled the same way, but not proven on a real machine.** A test
  the target's system does not build is left out too and named, so checking mio from Windows
  against Linux compares the one test both have. We have only run mio from Linux to Windows.
- **A test that runs something the project does not build** is still run with the suite. When it
  is a plain program such as valgrind, the plan now names the tests and the program, so a person
  can take them out; Portsmith does not take them out itself.

## 29 November 2026: source saved in an older encoding

Of twelve real projects with comments in another language, six could not be uploaded: their
source is saved as GBK or as Windows Western European, not UTF-8, and everything in Portsmith
reads source as UTF-8. Now such a project is converted once, at upload. The upload itself is kept
as it arrived, and the conversion is written into the file list and into the plan.

**Which encoding a file is in cannot be read off the file.** The same bytes are valid Chinese,
valid Cyrillic and valid Western European. So the choice is made for the whole project and only
when exactly one reading looks like a language: the bytes decode with no error in every file, the
characters that come out are the kind that language writes and are laid out the way it writes
them, and enough of them are among its commonest. Each file is judged as well as the project as
a whole. When no reading passes, or two do, nothing is guessed and the upload is refused as
before. Eight encodings are recognised: GBK, Big5, Shift-JIS, EUC-JP, EUC-KR, Windows-1251,
KOI8-R and Windows-1252.

| The twelve real projects | Before | After |
| --- | --- | --- |
| Accepted | 6 | 11 |
| Refused | 6 | 1 |

| Converted project | Files converted | Read as | Files where the text is also inside quotes |
| --- | --- | --- | --- |
| DataStructure (Chinese) | 122 | GBK | 57 |
| datastructure_yanweimin (Chinese) | 198 | GBK | 109 |
| Estrutura-de-Dados-em-C (Portuguese) | 33 | Windows-1252 | 1 |
| Study-Data-Structures-C (Portuguese) | 2 | Windows-1252 | 0 |
| estructuras-datos-c (Spanish) | 3 | Windows-1252 | 0 |

The one still refused has a single non-English byte, a decoration inside printed text, which is a
degree sign in one encoding and a shaded block in another. There is nothing to tell by.

**What conversion changes.** A comment is not part of what a program does, so converting it
changes nothing. Text inside quotes is: the program built here prints that text as UTF-8, where
the author's own build printed it in the older encoding. It is the same converted program on the
original machine and on the target, so the comparison between the two machines still holds. The
plan says how many files this applies to. In the two Chinese projects it is about half of them.

**A fault our own test found.** The first version judged only the project as a whole. A project
with one Chinese file and one Portuguese file was accepted, and the Portuguese comments came out
as Chinese characters: Portuguese text is valid GBK. Each file is now judged too. The figures a
single file has to reach were set from the real projects: the weakest real Chinese file has 34% of
its characters among the commonest, and a Portuguese file read as GBK has none.

**What we did not do.**

- We read a sample of the converted comments ourselves, and they are the right words. We did not
  read all 358 files.
- We did not build a converted project on a real machine or send one through the reading view.
- Portsmith never lets a person choose the encoding. When it cannot tell, the only way in is still
  to save the files as UTF-8.
- The recognition rules were set from these twelve projects, so the count on them flatters it.
  Thirteen faults planted in the rules one at a time each make a self-test fail; the first round
  caught eleven.

## 30 November 2026: four more libraries planned, not yet built

We planned all nineteen libraries again and read what stopped the other ten. Four can now be planned
with nothing left to choose, so thirteen can in all. **These four have not been built on a real machine.**
A plan that fails on the real machine is not a library that works: cxxopts and cglm both showed that.

| Library | What stopped it | What changed |
| --- | --- | --- |
| Mustache, termcolor | Each builds one test program and never lists it in CTest | That program is run as it is, and an error exit is a failed test |
| argparse | The same, its test program is renamed when it is built, and it has a Conan recipe | The same, the name the project gives it is used, and the recipe is left out |
| argh | Its test file was not recognised as a test, and it has two Conan recipes | Its test file is recognised, and the recipes are left out |

- **A test program CTest does not list** is only run when there is exactly one. Its name must say it
  is a test, it must be built from the project's test files, and only the project's own switches may
  decide whether it is built.
- **A Conan recipe** is read as data and never run. It is left out only when it plainly asks for no
  packages and no build file uses Conan. A saved plan is checked against the recipe itself when it
  is opened, so listing a recipe cannot drop one that does ask for packages.
- We compared all 27 plans of the nine libraries that could already be planned (three routes each)
  before and after. They are identical.

**A fault of ours that argh showed us.** Portsmith was meant to know a test by a name that ends in
`_test` or `_tests`, and only looked at the start of the name. Such a file, kept outside a test
folder, was not locked when a model was asked for a fix. A stand-in model that tries to change one
is now refused. What was saved about earlier projects is unchanged; the lock is worked out for each
new request, so it covers them too.

The other six, and why they still stop:

- **base64, SPSCQueue and zlib** name a required package in a part of the build that is off unless
  someone asks for it. The build helper refuses that as well as the app, so it needs a new helper.
  SPSCQueue's CMake presets stop it too.
- **utf8.h** adds tests while it is configured, depending on which sanitizers that machine can run.
  Two machines would list different tests, and that would look like a difference.
- **parson** has its tests in a Makefile and none in CMake.
- **picohttpparser** has no CMake build, and the ZIP does not include `picotest`, a separate project
  its tests need.

## 2 December 2026: real builds overnight, ten more libraries, and repairs that fit real code

Overnight we built eleven libraries on GitHub's machines, from Linux x64 to Linux ARM64, and six of
them again from Linux x64 to Windows x64: 40 GitHub runs in all, the 40 the owner approved. We used
the build helper already installed (v18b, commit 19951d4e; an earlier version of this page said release 19) and sent nothing to a model except where this section says so. Every library came from its authors' own
public GitHub repository, as GitHub's "Download ZIP" of the default branch, and was uploaded as it
came. Each ZIP still names the commit it holds. The libraries' authors had no part in this.

### Ten more libraries

| Library | Commit | As uploaded | Licence |
| --- | --- | --- | --- |
| [argtable3](https://github.com/argtable/argtable3) | 8137dff408a7 | 103 files, 820 KB | MIT |
| [cJSON](https://github.com/DaveGamble/cJSON) | 6d9f2443ab07 | 216 files, 1244 KB | MIT |
| [fmt](https://github.com/fmtlib/fmt) | 50ba042c25e6 | 148 files, 3179 KB | MIT |
| [frozen](https://github.com/serge-sans-paille/frozen) | 6791f856c7ff | 65 files, 1343 KB | Apache |
| [jansson](https://github.com/akheron/jansson) | 02f54e27014e | 375 files, 842 KB | MIT |
| [libyaml](https://github.com/yaml/libyaml) | 1ebd83d894d4 | 70 files, 687 KB | MIT |
| [magic_enum](https://github.com/Neargye/magic_enum) | b63639f3c717 | 108 files, 1247 KB | MIT |
| [optional-lite](https://github.com/martinmoene/optional-lite) | 7d844752e9ed | 42 files, 242 KB | MIT |
| [span-lite](https://github.com/martinmoene/span-lite) | 0e56bba7de60 | 34 files, 266 KB | MIT |
| [yyjson](https://github.com/ibireme/yyjson) | be9bd74bb3c9 | 902 files, 7106 KB | MIT |

### What changed in planning

Five things kept libraries from being planned or from running, and all five are fixed:

- **A folder chosen only when nothing else has chosen one.** libyaml and fmt write their programs to
  a folder of their own `if(NOT DEFINED CMAKE_RUNTIME_OUTPUT_DIRECTORY)`. Our build machines never
  pass that variable, so the condition is true there and its other branches never run. Read as
  unknown, it left the plan asking where CMake writes the test program.
- **A test that runs its program by path.** cJSON writes `${CMAKE_CURRENT_BINARY_DIR}/cJSON_test` and
  `./parse_number`, not the program's name. A path that is exactly where one of the project's
  programs is written now names that program.
- **Which compiler the build machines use.** optional-lite and span-lite choose their test programs by
  compiler, through a variable that Microsoft's branch and Clang's both set to TRUE. The build machines
  always use Clang (Apple's on a Mac, clang-cl on Windows, which also calls itself Clang), so a test such
  as `MATCHES "GNU|Clang|AppleClang"` now holds and `MATCHES "GNU"` does not, a variable every branch able
  to run sets to the same plain value is known, and tests declared only in a branch that never runs
  are left out of the checks and named. `MSVC` is known when the check's two machines are both Windows
  or neither is, and not for Linux to Windows; `STREQUAL "Clang"` is not known, because Apple's Clang
  answers it differently. A chain nothing settles is read exactly as before.
- **What a search found is not a switch.** cJSON runs its tests under valgrind `if(MEMORYCHECK_COMMAND)`,
  which is the program CTest found. It had been turned "on", so every test would have run a program
  called `ON`.
- **Tests behind the project's own valgrind switch.** jansson builds `memcheck__` tests, which run its
  tests under valgrind, only when its own `JANSSON_TEST_WITH_VALGRIND` is on, and it is off by default.
  Portsmith turned it on to build them, so half its first ten checks needed a program the build
  machines do not have. Such tests are now left out of the checks and named in the plan, like tests
  built only for the other system, and the switch stays off.

| Planning the 29 libraries, three routes each | Before | After |
| --- | --- | --- |
| Plans ready to build | 51 of 87 | 60 of 87 |
| Libraries whose plans changed | | cJSON, fmt and libyaml; jansson (it now checks its own ten tests instead of five of them and five memcheck tests); optional-lite and span-lite (they now plan the programs Clang builds); and, in their notes or unplanned tests only, cxxopts and magic_enum |
| Libraries Portsmith can plan, from Linux x64 to Linux ARM64 | 17 of 29 | 20 of 29 |

All other plans are identical, apart from a fingerprint that includes each throwaway project's own ID.

### What the real builds showed

| Library | Linux x64 to Linux ARM64 | Linux x64 to Windows x64 |
| --- | --- | --- |
| termcolor | **Same behaviour.** Its test matches | Runs. Its output differs only in line endings (`\r\n` against `\n`), and the run says so |
| argparse | **Same behaviour** | No result: one LLVM file the build helper keeps as evidence is larger than it may keep |
| argh | **Same behaviour** | Builds, but its build log is larger than the build helper keeps, so the build counts as failed (see cJSON on Windows) |
| libyaml | **Same behaviour**, 3 of 3 tests. Could not be planned before tonight | All 3 tests pass and print the same; the run failed only because CTest lists `test-reader.exe` (see below). Run again after that change, the run says so |
| cJSON | **Same behaviour**, 10 of 10 checks. Could not be planned before tonight | **Does not build.** See below. Run again after that change, the run says why |
| Mustache | **A real difference.** It builds and passes on x64; on ARM64 it does not compile. **Repaired**: after Codex's change, the test matches on ARM64. See below | No result: the same LLVM evidence limit as argparse |
| argtable3 | No baseline: its build runs a script from the project, and an uploaded file is not marked as one that may run (`Error 126`) | not run |
| jansson | First run: no baseline, because the first ten of its tests included memcheck tests, which need valgrind. **After the planning fix (above): same behaviour, 10 of 10 checks** | not run |
| optional-lite, span-lite | No baseline: the plan expected `test/optional-lite.t`, which is built only for a compiler with no standard-version flags. Clang builds `optional-lite-cpp98.t` and the others instead. **After planning learned that the build machines use Clang (above), optional-lite was built again on Linux x64: the planned program built, and 4 of its 5 planned tests passed.** The fifth, `test-cpplatest`, is declared only for Microsoft's compiler; a plan now knows a check between two non-Windows machines has none, and leaves it out. Not built again after that, nor was span-lite | not run |
| fmt | No baseline: one test program is larger than the build helper keeps as evidence | not run |

**Mustache on ARM64.** `wchar_t` is a signed type on x86-64 and an unsigned one on ARM64 Linux.
Mustache passes a `wchar_t` to `std::isspace`, which takes an `int`, and builds its tests with
`-Wconversion -Werror`. On ARM64 the sign conversion is a warning, and the warning is an error. It is
the same kind of difference as the plain `char` in Thermal Drift, found in code we did not write.

**cJSON on Windows.** cJSON's build adds GCC-style warnings (`-Wall -Wextra -Werror` and more) for any
compiler that calls itself Clang. On Windows, Portsmith builds with clang-cl, which calls itself
Clang and reads `-Wall` as "every warning there is". With `-Werror`, hundreds of harmless warnings
stop the build. Anyone building cJSON with clang-cl would meet this. cJSON has its own switch for
it, `ENABLE_CUSTOM_COMPILER_FLAGS`; Portsmith does not yet let a reviewer turn a switch off. A run
stopped this way now says so: that clang-cl reads `-Wall` as every warning, and that some of the
errors may still point at a real problem.

**libyaml on Windows.** The build helper reads past `.exe` on the program a plan runs, but not on a
project's other test programs, so CTest's list of tests differed. As for line endings, the exact
comparison stays the verdict, and the run now says that the `.exe` is all that differs.

Three of these Windows results meet limits in the build helper (v18b): the evidence it keeps and
the length of a build log. clang-cl reads `-Wall` as every warning there is, which is what made argh's
log so long. The helper is not changed tonight.

### Repairs that fit real code

We asked Codex to repair Mustache, and then Claude in a separate check, using four of the ten model requests
the owner approved for the night.

- **It asked before it changed anything.** It found the three `std::isspace` calls and said why it
  would not guess: casting could cut wide characters short, and switching to `std::iswspace` could
  change what counts as whitespace. It also asked for `tests/tests.cpp`, which it had not been sent.
- **Why it had not been sent.** Mustache ships a 658 KB copy of its test framework, so the project was
  too large to send as the files a build reads, and the request kept only the files on the error lines.
  Now it also keeps the file a compiler names on its "In file included from" line (here
  `tests/tests.cpp`), without the headers it includes. And a model's next attempt now gets the files
  the last answer asked for by name, among the files a build reads.
- **The second answer was refused.** It sent back all of `mustache.hpp`, which is 41 KB, and a whole
  replacement file may be at most 32 KB. The same limit refused Codex's first answer for mio. A
  repair may now change a file with exact replacements instead: each old text copied from the file,
  found in it exactly once and not overlapping another. Every other check on an edit is unchanged:
  the file's SHA-256, read-only tests, cited findings, at most 16 files and a 64 KB diff.
- **The third answer was right.** Asked again, with the same answer to its question, Codex changed
  `mustache.hpp` with five exact replacements: a small `is_space` for `char` (through `unsigned char`)
  and one for `wchar_t` (through `std::iswspace`), used in the three places. It passed every check,
  we accepted it as a reviewer would, and GitHub built it for Linux ARM64. **The test matched the
  original.** This is the second real bug, after mio, that Portsmith found and repaired in code we did
  not write, and the first repair made with replacements.
- **Claude, asked once in a separate check of the same upload, proposed nearly the same change** with
  four replacements, and it too matched on Linux ARM64. Its helper sits in Mustache's public namespace,
  where Codex put its own in a `detail` namespace; a reviewer might prefer Codex's for that. Both
  models' replies now carry replacements, each through its own way of being asked.
- **A diff that swelled.** Python's diff treats a line that appears often in a long file as noise, and
  can turn one changed line into most of the file. An edit given as replacements is now diffed
  without that shortcut. A whole-file edit is diffed exactly as before, because saved proposals are
  checked again by making their diff again.

### What we did not do

- **No result was repeated to see whether it holds.** Each is one real run; the libraries run again
  were run again after a change, to try that change.
- **The four libraries planned on 30 November are now built**: three match on Linux ARM64, and
  Mustache shows a real difference, now repaired. On Windows only termcolor gave a result.
- **argtable3 and fmt need the build helper to change** (a script that may run, a larger evidence
  limit), and so do the Windows results above. **optional-lite and span-lite** are now planned with
  the tests Clang builds, but neither was built after the last planning change.
- **cJSON on Windows** needs a reviewer to turn one of its own switches off, which Portsmith does not
  yet allow.

## 3 December 2026: build helper v21, and real runs with v19 and v21

Overnight we worked on what stops Portsmith from checking more projects and bigger ones: outside
packages, size limits, the build helper's own limits, Make projects, and repairs of large code. Planning
is local and costs nothing; the real runs below used all 40 of the GitHub builds the owner approved, and
no AI request.

**The helper installed in the build repository was not one the app on main knew.** Release 19
(`native-larger-projects-v19`) was installed on 1 December and ran two real checks, but its code had
never been committed. It is now in the app, archived, and checked by a self-test against the installed
files. On top of it we wrote v21; see [build helper v21](working-notes/helper-v21.md). **v21 was installed
at 00:55 EST on 3 December**, with the owner's yes. The first twelve runs below used v19; the rest used v21.

### Planning, from Linux x64 to Linux ARM64 and to Windows x64

| | Before | After |
| --- | --- | --- |
| Libraries Portsmith can plan | 20 of 29 | 25 of 29, to either target |
| Newly planned | | base64 and SPSCQueue (a required package only behind a switch that is off), frozen (a package only in a folder that such a switch adds), magic_enum (its switch is only read elsewhere, never set; its tests are now read by their real names), utf8.h (its only CMake build is in `test/` and builds `../utf8.h`; Portsmith now writes a top CMakeLists.txt that adds `test/`) |
| Still not | | zlib (packages Portsmith cannot yet show are unused: its extras are added by a CMake function), parson (its tests are in a Makefile beside a CMake file without tests), picohttpparser (its test needs `picotest`, a git submodule that GitHub's Download ZIP leaves out; the plan now says so), yyjson (see below) |

yyjson was counted as planned for a few hours. The only test its plan could name was `test_fuzzer`, a
libFuzzer run that makes up inputs for up to five minutes; on GitHub it ran out of time. A fuzzer told to
make up inputs is now never a check. yyjson's real tests are named by a CMake loop over a file search,
and turning them on asks for Apple's XCTest under `if(XCODE)`, which is never true on our build
machines; teaching the shared package rule that is a helper change for a v22.

### What the real runs showed (one run each)

| Library | Helper | Linux x64 to Linux ARM64 | Linux x64 to Windows x64 |
| --- | --- | --- | --- |
| optional-lite | v19, v21 | **Same behaviour**, 4 of 4 tests, after the planning fix of 2 December. Run again with v21 and the plan that no longer turns on its tests switch (it is already on for a top project): **same behaviour, 4 of 4** | not run |
| span-lite | v19, v21 | **Same behaviour**, 4 of 4 tests; again with v21 and the plan that no longer turns on its tests switch: **same behaviour, 4 of 4** | not run |
| cwalk | v19 | **Same behaviour**, all **25** chosen tests (more than v18b could run) | not run |
| cJSON | v19 | **Same behaviour**, all 22 tests; what 5 of them printed was kept only in part and not compared, and the result says so | not run |
| fmt | v19 | **Its evidence now fits** (v19 keeps 64 MiB). The first run: 18 of 22 tests passed on Linux x64; the four that failed each build a separate CMake project. Planning now leaves such tests out. The second run: all 22 tests that ran passed, but three planned tests were never built (`cuda-test` and two C++20 module tests), so the baseline still counts as failed. **Third run (v21), with planning fixed: the baseline passed on Linux x64 for the first time, 23 of 23 tests; on Linux ARM64 all 23 passed too, and nothing differed where outputs were compared** (what 16 tests printed was kept only in part). The ARM64 run still counts as failed: its evidence was larger than a run may keep, the helper limit magic_enum also met | not run |
| argparse | v19, v21 | not run | v19: no result, one LLVM file (`unit-11.ll`) was larger than all a run may keep. **v21: the run went through**, keeping 3 `.ll` files and naming 32 as left out. The output **differs only in line endings** (`\r\n` against `\n`), and the result says so |
| Mustache | v21 | not run | **The run went through**, with its one `.ll` file named as left out. The output **differs only in line endings** |
| argh | v21 | not run | **Its build ran to its end** (262 KB of warnings). The LLVM analysis step after it then printed more warnings than a log may hold, because clang-cl reads the project's `-Wall` as every warning there is. The run now says so |
| SPSCQueue | v21 | Built and ran on both machines. Its output **differs only in a measured time** ("5 ns/iter" against "9 ns/iter"). A second run, with the new app, named those lines itself ("7 ns/iter" against "12 ns/iter") | not run |
| frozen | v21 | Built and ran on both machines. Its output **differs only in a random seed** it prints | not run |
| base64 | v21 | Configured and built on Linux x64. Both its tests then stopped with an illegal instruction there, in the project's own processor-specific code, so it never reached ARM64 | not run |
| argtable3 | v21 | First run: **its build ran its own script**, which stopped with Error 126 before; but the plan had turned `BUILD_SHARED_LIBS` on for `test_shared`, so `test_static`, also planned, was never built. With planning fixed, the switch stays off as the project sets it: **same behaviour, 3 of 3 tests** | not run |
| yyjson | v21 | Its only planned test was a fuzzer, which ran out of time. It is no longer planned | not run |
| utf8.h | v21 | **Built from the top with the CMakeLists.txt Portsmith writes**, with its own `-Weverything -Werror`. First run: Portsmith's undefined-behaviour sanitizer stopped its tests on Linux x64 on a real report in its test code, a call through a pointer of the wrong function type (`char8_t*` against `char*`). Run again with the sanitizer off, as the app offers: **both tests passed on both machines**; `utf8_no_malloc_test` differs only in the times it prints ("672ns" against "392ns"), and what `utf8_test` printed was kept only in part and not compared | not run |
| magic_enum | v21 | First run: its plan named a source file as a test, and the run stopped looking for a program of that name. **Second run, with planning fixed: configured, built, and all 25 chosen tests passed on Linux x64.** The run then stopped keeping its evidence: the helper keeps every file a build makes, and magic_enum's 90 test programs are more than a run may keep. Keeping build outputs only while they fit, as v21 does for LLVM files, is a helper change | not run |

"Same behaviour" means every test the plan chose printed the same on both machines and passed on
both. "Differs only in" is still a difference: the run does not pass, and the person decides. A measured
time or a random seed changes from run to run, but a wrong answer can be a number too.

### What changed in Portsmith

- **Packages that only an unused part of the build needs no longer stop a project**, on both sides
  (the app and the helper), with CMake still told not to look for them.
- **Scripts in the project may run** (argtable3), **long build logs no longer stop a build** (argh on
  Windows), and **large LLVM files are left out by name instead of stopping a run** (argparse and Mustache
  on Windows). All three are in v21, and each was seen working on one real run.
- **A run whose output differs only in numbers it printed names the lines** (SPSCQueue, frozen). Results
  made before this read as they did.
- **A Windows run stopped in the LLVM analysis step by clang-cl's `-Wall` says so** (argh).
- **Planning reads magic_enum's tests by their real names**: a quoted list stays one argument to a helper
  function, what a compiler probe found is not turned on as a switch, a test built only with a CMake
  generator one of the two machines does not use is left out, and so is a test in a folder that only
  another test builds as a project of its own.
- **A fuzzer told to make up inputs is not a check** (yyjson).
- **A project whose only CMake build sits below its top folder and uses files above it is planned from the
  top**, with a CMakeLists.txt Portsmith writes there that only adds that folder (utf8.h).
- **A switch the project sets off stays off when other planned tests are built only with it off**; the tests
  that need it on are set aside, with a note (argtable3's `test_shared`).
- **fmt's plan has only tests a build machine builds.** No build machine has a CUDA compiler; a test built
  only when a package Portsmith does not fetch is found is set aside; so is a test behind a switch whose
  default the project works out by itself under conditions planning cannot settle (`FMT_MODULE`). Planning
  now also answers "is this the top project?" and `DEFINED`, which optional-lite, span-lite, cxxopts,
  argparse and fmt use to decide their test switches' defaults.
- **A Makefile that writes its program with `-o $@` is read for that program**, and a file the
  Makefile needs that is not in the upload is named.
- **Tests that build a separate CMake project are left out of the checks** (fmt's five).
- **A repair of a project too large to send** also gets up to eight files that our comparison of the
  two computers' compilers points at, besides the files the failure names. Tried with a stand-in model.

### What we did not do

- **No AI request** was made; the repair change was tried with a stand-in model only.
- **Every result above is one run.** None was repeated to see whether it always comes out the same.
- **fmt still had no result that night**, though its plan was right: its ARM64 evidence did not fit. It
  has one now, with v22 (next section).
- **Helper v22** fixes argh's analysis, yyjson's Xcode package, and results too big to keep (magic_enum,
  fmt). We didn't write it that night. We wrote it later on 3 December and installed it at 10:36 EST
  ([build helper v22](working-notes/helper-v22.md)). We ran magic_enum and fmt with it that morning (next
  section). We haven't run argh or yyjson with it yet.
- **zlib and parson** still stop, for the reasons in the table above.

## 3 December 2026, later: magic_enum and fmt with helper v22

The owner asked us to run magic_enum and fmt with v22. That was 4 builds on GitHub, one check each, from
Linux x64 to Linux ARM64, with no AI request. **Both worked: same results on both machines.**

| Library | Result | What v22 left out |
| --- | --- | --- |
| magic_enum | **All 25 chosen tests passed on both machines, with the same results** | 4 build files on x64 and 8 on ARM64. All were programs for C++20, C++23 and C++26 test variants that weren't among the 25 we chose |
| fmt | **All 23 tests passed on both machines, with the same results.** What 16 tests printed was too long to keep whole, so it wasn't compared | Nothing on x64. On ARM64, one file: `libgtest.a`, the test framework's library |

Last night both runs stopped because their results were too big to keep, even though the tests had passed.
This time every result was made by v22 (`native-results-that-fit-v22`), and the app checked each one. Each
result is one run; we haven't repeated them.

## 4 December 2026: four libraries again, with changes that are not merged yet

We ran four of the same libraries again, to try changes that were still in pull requests: a person can
accept a harmless difference (pull request 5), and a report that says the answer first (pull request 6).
The two were put together on one of our computers, with a workspace of their own. The build helper was
v22, as installed. **9 builds on GitHub and 3 AI requests. Each result is one run.**

| Library | From, to | What happened | Builds |
| --- | --- | --- | --- |
| termcolor | Linux x64 to Windows x64 | Its test passed on both. The output differed only in line endings, the check offered that as a difference a person may accept, and we accepted it with a reason. It finished as "Only line endings differ on Windows x64 · accepted", with the run still recorded as not matching | 2 |
| SPSCQueue | Linux x64 to Linux ARM64 | Its test passed on both. It printed "7 ns/iter" on one and "9 ns/iter" on the other. The check offered that as numbers; we accepted it in the page, where the button stays off until a reason is typed | 2 |
| mio | Linux x64 to Windows x64, twice | **The original stopped on Linux both times.** The sanitizer reported the same line as on 2 December, `mmap.ipp:273:31`, "load of value 255" and then "load of value 141, which is not a valid value for type 'bool'". The Windows run was never reached | 2 |
| Mustache | Linux x64 to Linux ARM64 | The test passed on x64 and the ARM64 build stopped on three errors (`wchar_t` to `int`, as before). A model's change to one header was accepted, and **the test then built and matched on ARM64** | 3 |

**mio's fault now shows on Linux too.** On 2 December the same test passed on Linux and stopped on
Windows. The field it reads was never given a value, so what it holds is whatever was left in memory: 0 or
1 on Linux that day, 72 on Windows, and 255 and 141 on Linux today. Nothing in mio or in Portsmith changed
in between. It is one more reason to say this fault is real, and a reminder that a test with such a
fault can pass or fail by chance. With the original stopped, the check offers only to build again with
the sanitizer off; it cannot ask a model to repair a fault found on the original machine.

**Mustache took three requests to the model, and the first was our fault.**

1. The first answer was thrown away: "assumptions must be a bounded list of nonempty text". The model had
   listed no assumptions. Our instructions said "Explain every assumption", the form allowed an empty
   list, and the app refuses one. The form now says at least one is required, in a pull request of its
   own ("The repair form says what the app requires").
2. Asked again with that change and a note, the model did not guess. It asked whether whitespace for wide
   characters should follow `std::iswspace` or keep `std::isspace`'s range and treat anything outside it
   as not whitespace. We answered: keep the range.
3. Its third answer changed `mustache.hpp` only: one small helper, used in the three places the compiler
   had named. We read it and accepted it.

This is the second time a model's change to Mustache was proven on ARM64, with a different change than on
2 December.

**What the reports said.** We read all three reports that were made. Mustache's leads with "One check
matched on Linux ARM64", quotes the three compiler errors under "What went wrong before the change", and
shows the change line by line. termcolor's showed two faults in the new report, both fixed since in
pull request 6.

**What the before-build check saw.** For SPSCQueue it read none of the four files to the end: each stopped
at a system header we have no stand-in for (`atomic`, `cassert`, `iostream`). We then measured all 29
trial libraries: 295 of their 672 source files are turned away before anything reads them. A pull request
of its own ("The before-build check reads more files") has the numbers and a first change.

### What we did not do

- No run that night used a new build helper: v23 and v24 were written and not installed. v24, v25 and v26
  were installed later the same day. Their real runs (SPSCQueue and fmt; cJSON, cwalk and argh to Windows;
  cJSON to Windows again, where all 22 of its tests then passed and the check still did not match) are in
  their working notes (`helper-v24.md`, `helper-v25.md`, `helper-v26.md`). On 5 December the cJSON check to
  Windows finished, once the name of the build helper's folder was no longer compared
  (`working-notes/build-folder.md`).
- mio was not taken to Windows, and no model was asked about it.
- None of these results was repeated.

## 5 December 2026: sixteen libraries from Linux x64 to Windows x64

We checked 16 of the trial libraries from Linux x64 to Windows x64, one check each, through the merged code
with build helper v26. **31 builds on GitHub, no AI request. Each result is one run.**

Each Windows run was approved with both of "Windows' own way of writing" ticked: its line endings, and the
`.exe` on the project's own test programs. Where Portsmith offered Microsoft's compiler or the build's own
library folders, we chose them. Nothing was accepted after a run: a check that stopped is written down as
stopped.

| Library | What happened | Builds |
| --- | --- | --- |
| libhydrogen | **Same behaviour.** Its test passed on both and the results match | 2 |
| cJSON | Finished: "Only the .exe on test programs differs on Windows x64 · accepted". Microsoft's compiler and the build's libraries were chosen on the way; all 22 tests passed and printed the same | 4 |
| libyaml, jansson, argtable3 | Finished the same way: every test passed and printed the same, and the `.exe` was accepted before the run | 2 each |
| termcolor, argparse, Mustache | Finished: "Only line endings differ on Windows x64 · accepted", accepted before the run | 2 each |
| cargs | **Stopped on a sanitizer's report in the library**: `cargs.c:482`, a call through a pointer of another function type. 3 of its 23 tests stopped there on Windows. It passes on Linux | 2 |
| fmt | **Stopped on a sanitizer's report in a header of Windows itself** (`ucrt\wchar.h:459`, a misaligned load). 5 of its 23 tests stopped there. Not in fmt's code | 2 |
| magic_enum | **Stopped by a fault of ours.** The project built. Our step after the build, which compiles each file again to keep its LLVM, stopped at `test_configuration_compile_fail.cpp`, a test that must fail to compile. The tests never ran. The check said only "The target failed" | 2 |
| tinyxml2 | **Stopped by a fault of ours.** On Windows the build helper read CTest's results in the machine's own encoding, met a byte it could not read, and stopped with no result | 2 |
| cxxopts | **Stopped by a fault of ours.** All 6 tests passed on Windows and printed the same. One test is started by the CMake our helper installs, in a folder that differs between the machines, so the two lists of tests did not match. The check said only "The target failed" | 2 |
| optional-lite, span-lite | **Stopped at the original.** The plan named `test-cpplatest`, which these projects add only on Windows. CTest on Linux had the other 4, and all 4 passed. The check said only "Original baseline did not pass" | 1 each |
| xml.c | **Stopped at the original.** 2 of its 6 tests need valgrind, and our Linux machine has none. The check said only "Original baseline did not pass" | 1 |

**Eight finished and eight stopped.** Of the eight that stopped, one is a report in the library's own code
and one is in Windows' headers. The other six are ours: two faults in the build helper, one in how lists of
tests are compared, two in planning for a system-only test, and a tool our machines lack.

**All seven libraries whose only difference is how Windows writes finished without stopping.** On
2 December ten of 21 target runs that had not passed were differences of this kind, and each could only
fail.

**GitHub did not always answer.** Three checks stopped while Portsmith was only asking how a run was going
(HTTP 502), and were resumed five times in all; each time the run was where it had been. One more check, an
earlier try at cJSON the same day, stopped for good when the request that starts its third build never
arrived: Portsmith does not send a request twice. Its two builds are not in the count above.

What we changed because of these runs is in `working-notes/why-a-check-stopped.md` (a check that stops says
why) and `working-notes/github-asked-again.md` (a question GitHub does not answer is asked again). The
faults themselves are listed in the first of those, and are not fixed yet.

### What we did not do

- 13 of the 29 trial libraries were not run: the approved builds ran out.
- No result was repeated.
- No model was asked.
- Nothing was run to or from a Mac, or to Linux ARM64.

## 5 December 2026, evening: the three libraries our own faults had stopped

Build helpers v27 and v28 were installed in our build repository, and the three libraries that a fault of
ours had stopped that afternoon were checked again from Linux x64 to Windows x64. Both of Windows' ways of
writing were accepted as each run was approved, nothing was accepted after a run, and no model was asked.

| Library | Helper | What happened | Builds |
| --- | --- | --- | --- |
| tinyxml2 | v27 | **Finished and matched**, for the first time. CTest's results are read as UTF-8 on Windows too. One line that changes by itself (a measured time) was set aside | 2 |
| magic_enum | v27 | **All 25 tests ran on Windows**, for the first time: our step after the build went on past 53 files the project's build never compiles. 5 of the 25 stopped on a sanitizer's report in magic_enum's own header, and the check stopped and said so | 2 |
| cxxopts | v28 | **Finished without stopping.** The CMake we install is read as one place, and only the `.exe` on test programs differs, which was accepted before the run | 2 |

Of the six stops that were ours that afternoon, these three are gone. The other three are not fixed: a plan
that names a test only Windows has (optional-lite, span-lite), and tests that need valgrind (xml.c).

The page showed two of cxxopts' tests as "Different" with no reason. That was a fault of the page, found by
opening the finished check, and is corrected.

## 5 December 2026, night: eight libraries a second time, and the first check to a Mac

**The eight libraries that had finished that afternoon were checked a second time**, from Linux x64 to
Windows x64 with helper v28, approved the same way, with no model asked (18 builds).

| Library | The second time | The first time |
| --- | --- | --- |
| libhydrogen | Matched | The same |
| cJSON | Finished: only the `.exe` on test programs differs, accepted before the run. Built with Microsoft's compiler and run with the build's libraries, each chosen when offered (4 builds) | The same |
| libyaml | Finished: only the `.exe` differs, accepted before the run | The same |
| jansson | Finished: only the `.exe` differs, accepted before the run | The same |
| argtable3 | Finished: only the `.exe` differs, accepted before the run | The same |
| termcolor | Finished: only line endings differ, accepted before the run | The same |
| argparse | Finished: only line endings differ, accepted before the run | The same |
| Mustache | Finished: only line endings differ, accepted before the run | The same |

**All eight gave the same result twice.** One of them, libyaml, stopped once on the way: seconds after its
Windows run ended, GitHub answered "not found" (404) to a question about that run. Resumed, the check went on
from where it was, and nothing was sent again. A 404 is not one of the answers we ask again.

**The first library checked to a Mac stopped for a fault of ours.** libhydrogen, from Linux x64 to macOS ARM64
with helper v28 (2 builds), built on the Mac, and its one test passed and printed the same. The check
stopped because the Mac's list of tests named our build folder by its other name: `/tmp/...`, where the
helper knows it as `/private/tmp/...`. No library with CTest tests could finish a check to a Mac. The check
said so in words. The fix is build helper v29 (`working-notes/helper-v29.md`).

## 5 December 2026, midnight: four libraries from Linux x64 to a Mac

With build helper v29 installed, four libraries were checked from Linux x64 to macOS ARM64 (8 builds, no model
asked). These are the first library checks to a Mac that finished.

| Library | Tests | What happened |
| --- | --- | --- |
| libhydrogen | 1 | **Matched.** An hour before, with v28, the same check had stopped for our fault |
| cxxopts | 6 | **Matched.** Two of its tests are started by the CMake we install, which is one place on a Mac too |
| cJSON | 22 | **Matched** |
| tinyxml2 | 1 | **Matched.** One line that changes by itself (a measured time) was set aside |

**Four of four matched outright.** Between Linux and a Mac there is no `.exe` and no other line ending, so
nothing had to be accepted.

Not done: more than four libraries, a second run of each, a Mac with an Intel processor, and a Mac as the
original machine.

## 6 December 2026, night: tests only one system has, valgrind, and a build that fails

Four checks on real machines, with what was added on 5 and 6 December (14 builds, no model asked).

| Library | From Linux x64 to | What happened | Builds |
| --- | --- | --- | --- |
| optional-lite | Windows x64 | The original stopped as before, and the check offered to go on without `test-cpplatest`. Taken: the original then **passed with its 4 tests**. The Windows run stopped: Windows has no `test-cpp11`. Each system has a test the other lacks | 3 |
| span-lite | Windows x64 | The same two stops, with the choice now offered at the target's stop too. **Finished for the first time**: only the `.exe` on test programs differs, accepted. The result names both tests left out and where each was missing | 5 |
| xml.c | Windows x64 | Went on without its two valgrind tests; the original **passed with 4 tests**. The Windows build then failed: a test includes `<alloca.h>`, which Windows does not have. A real difference between the machines | 3 |
| xml.c | Linux ARM64 | With build helper v30, valgrind was installed on both machines (version 3.22; 14 and 24 seconds). **All 6 tests ran and passed on both**, the two under valgrind for the first time. The check then stopped: those two tests print valgrind's own report, which names the machine | 3 |

What they showed:

- **Going on without a test works on real machines**, at the original and at the target. span-lite took 5
  builds for one check, because each stop tests the original again.
- **optional-lite's check cannot be taken up again.** It stopped at its target before the target's choice
  existed, and a stopped check keeps the words and choices it had. It needs a new check.
- **A build that fails said only "The target failed".** The line that said why (`'alloca.h' file not found`)
  was in a log. A failed build now quotes its first error (`working-notes/why-a-check-stopped.md`); that
  has not run on a real machine.
- **valgrind's own lines need a rule.** They name the kernel, the processor, library folders and a process
  number, so they differ between any two machines. Until they are set aside, a check with tests under
  valgrind runs them and still cannot finish.
- **A question GitHub does not answer before a request is sent is not asked again.** span-lite's first
  request met a 502 there. Taken up again by hand, the app sent it once.

## 6 December 2026, morning: the first checks to a 32-bit machine

With build helper v31 installed, two libraries were checked from Linux x64 to Linux x86 32-bit (4 builds, no
model asked). Until then every machine a check could run on was a 64-bit one.

| Library | Tests | What happened |
| --- | --- | --- |
| libhydrogen (C) | 1 | **Matched** |
| cxxopts (C++) | 6 | **All 6 matched** |

The 32-bit build is made and tested on GitHub's 64-bit Linux machine, after two commands the plan shows
install the 32-bit C and C++ libraries. Both worked at the first try. The programs the target runs built are
32-bit x86 programs: we read that from each run's own results.

Not done: a library with a 32-bit mistake in it, which is what such a check is for. And the two sides were
linked with different versions of GCC's libraries (14.2 and 13.3), because Ubuntu gives 32-bit parts for one
version only (`working-notes/helper-v31.md`).

## 6 December 2026, later: a check with tests under valgrind finishes

xml.c was checked again from Linux x64 to Linux ARM64 (3 builds, no model asked), after valgrind's own lines
got a comparison rule that morning.

| Library | Tests | What happened |
| --- | --- | --- |
| xml.c | 6, two of them under valgrind | **All 6 matched.** The night before, the same check had stopped after all six passed |

The original stopped as before for want of valgrind, a person had it installed, and both machines then ran
every test. Valgrind's own report in the two tests was not compared, but for its count of errors, which was
0 on both; the result says so.

This is the first check with valgrind that finished, and the first real check whose report says what
stopped it on the way in the check's own words.

## 6 December 2026: ten libraries we had never used

No build and no model for this. We took ten libraries Portsmith had never seen and measured two steps on them
once, before changing anything (`working-notes/ten-unseen-libraries.md`).

- **Setting up: 2 of 10 planned without help**, against 25 of our own 29. Three were refused at upload for
  something about the ZIP (links, an encoding), one asks for the C90 standard, one is over the size limit,
  and three declare their tests or programs in ways we do not read.
- **The check before any build read 15% of their 626 source files to the end**, 27% in part, and 58% not
  at all.
- **Of the reports we read closely, one may be a real difference** and none is sure. More than half of all
  reports to Windows and to 32-bit Linux come from the bug analyzer and are not about the move.

Our own 29 flattered us on both steps.

## 7 December 2026, night: a model fixes cargs, ten more libraries we had never used

Five builds and three AI requests, with helper v32 installed.

- **cargs on Windows x64: fixed by a model and proven.** The target's tests stopped on the sanitizer: a call to
  `fprintf` through a function pointer of another type (`src/cargs.c:482`). Codex proposed a small adapter that
  calls `vfprintf`, kept the public interface, and touched no test. After the change was accepted, **all 23
  checks matched on Windows x64.** We asked twice, on two checks of the same failure, and got the same fix
  both times. That makes four real failures a model has fixed and we've proven on the target: mio, Mustache,
  cwalk and cargs.
- **The first rebuild of that fix stopped inside our own helper**, not in cargs: the check had been started under
  helper v26, and helper v31 couldn't check a baseline that old. Helper v32 can. The stopped check itself can't
  be run again: after a helper fault on a target run, the app offers no way to run that target again. One
  build spent for nothing.
- **magic_enum on Windows: no request could be made.** Even cut down to the files its failure names, the
  request is 468 KB against a limit of 320 KB. 363 KB of that is the test framework `doctest.h`; the rest of
  the overflow is our own context (the inspection, the failure excerpts, the analysis). The request never
  reached the model. We count it as spent anyway.
- **zip with helper v32:** its C90 setting is now accepted and the build ran. CMake then stopped: zip's tests
  call `add_sanitizers`, from a git submodule that GitHub's Download ZIP leaves out.

We also measured ten more libraries we had never seen (utf8proc, libdeflate, date, semver, PEGTL,
tinyobjloader, yaml-cpp, xxHash, uriparser, cmark), picked by name before we looked at them. No build and no
model for this.

- **Setting up: 0 of 10 planned without help.** Five declare outside packages (CURL, zlib for the tests,
  GoogleTest, OpenGL, Abseil) with no package manager; four are libraries whose tests are made in loops or
  functions, with no single program for us to name; two have a file over 2 MB; one asks for C++23.
- **The check before any build read 8% of their 1,614 source files to the end** (ARM64), 23% at least in part.
- **What it found to Windows and to 32-bit Linux reads as real:** a `long` shifted past 32 bits in
  tinyobjloader, `%ld` given a `size_t`, POSIX-only headers in fuzzers and benchmarks, a file opened as text
  for raw data. Most of it is in code the libraries' own builds don't build by default.

## What these runs made us fix

None of the three could even be planned when we started. Each of these stopped at least one of
them, and each is now fixed and covered by a self-test:

1. **Hidden files stopped the whole upload.** Every real repository has `.github/` and
   `.gitignore`. They are now left out of what is sent to the build machine, and the run says
   which files were left out.
2. **A library has no program of its own.** Portsmith wanted exactly one program to build. It now
   finds the library's test program and builds that.
3. **Tests declared through helper functions were invisible.** cargs writes
   `create_test(DEFAULT option complex)`, not `add_test(...)`. Portsmith now reads those the way a
   person would. It still never runs a build file on your computer.
4. **Tests are often switched off by default.** All three build their tests only when a switch
   such as `ENABLE_TESTS` is on. Portsmith now turns the project's own switch on, and says so.
5. **A build may write a file beside its source.** cargs and cwalk generate a header into their
   test folder. That used to count as "the source changed" and stop the run. A submitted file
   still may never change; a new one is allowed and recorded.
6. **Test data is not always text.** tinyxml2's tests read three XML files that are not valid
   text. Data files now travel as they are. Source and build files must still be text.
7. **A README can mention a package without needing it.** tinyxml2's own install example asks for
   `tinyxml2`. That was read as a missing outside library.
8. **A build's log was cut off at 16 KB, and the build with it.** cwalk on Windows printed more
   than that. The limit is now 256 KB.
9. **A test program was fed made-up input.** Portsmith pads a short list of checks with runs of
   the program on other inputs. That makes sense for a command-line program and none for a test
   runner, so a library's checks are now its own tests and nothing else.
10. **A project with a logo could not be sent to an AI model at all**, and one with a large manual
    was refused for size. The model now gets the files a build reads, and is told the names of
    the rest.

## What is still true after this

- **Up to 25 of a library's own tests per run** with helper v19 or later, and ten otherwise: the first
  ones by default, and you can swap others in. cwalk has 180; on 3 December we ran 25.
- **Tests for one system only are not checked.** A library's tests can run through several
  programs, but a test its build files build for only one of the two systems is left out and
  named in the plan.
- **CMake, with tests registered through CTest**, or a Makefile when the project has no CMake file of
  its own.
- **Clang on every platform.** On Windows, for a CMake project without outside libraries, it is
  Clang in its Microsoft-compatible mode; Microsoft's own compiler is never used.
- **Thirteen AI requests on real libraries, on four failures,** with two models. On two of them, mio
  and Mustache, a fix was then proven on the target machine, for Mustache by both models. That is not
  a track record.
- **File names in plain ASCII.** A file whose name has other letters is left out and listed.
- **Source in an older encoding is converted, when Portsmith can tell which.** It recognises
  eight encodings. A project whose encoding it cannot tell is still refused at upload. Where the
  text is inside quotes, the program built here prints it as UTF-8; see "Source saved in an
  older encoding".
- **Line endings count as a difference**, and so does a `.exe` on a project's own test programs on
  Windows. Portsmith says when one of these is the only difference.
- **A project too large to send to a model is cut down, not refused.** If the files a build reads
  do not fit a request, the model gets the build files and the files the failure names, with the
  headers they include, the file the compiler was compiling when it reached them, up to eight files our comparison of the
  two computers points at, and on a later attempt the files the model asked for. Only when the failure names no file does the model step
  stop. Mustache was the first real library large enough to need it.
- **A large file is changed with exact replacements.** A whole replacement file may be at most
  32 KB; a larger file can only be changed by exact replacements of text it contains once.
- **Up to 4,000 files and 16 MB** of project with helper v19 or later (2,000 files and 4 MB with
  earlier helpers).
- **Small libraries.** These three are 56 KB to 3 MB. We have not run a large project.
- **Three projects is three projects.** Two of them are by the same author and share a build
  layout. This is a first real test, not a survey.
