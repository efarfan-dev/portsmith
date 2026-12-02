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

- **The 32 KB limit stopped a correct answer**, and is unchanged. (Since 30 November, the model is told
  which files are too large before it answers.) A library that ships an
  all-in-one header larger than that cannot have it fixed by a model here. The person has to tell
  the model to leave it, as we did.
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

- **Ten tests at most.** Portsmith checks up to ten of a project's tests per run: the first ten
  by default, and you can swap others in. cwalk has 180; we ran ten.
- **Tests for one system only are not checked.** A library's tests can run through several
  programs, but a test its build files build for only one of the two systems is left out and
  named in the plan.
- **CMake only**, with tests registered through CTest.
- **Clang on every platform.** On Windows, for a CMake project without outside libraries, it is
  Clang in its Microsoft-compatible mode; Microsoft's own compiler is never used.
- **Nine AI requests on real libraries, on three failures,** with two models. On one of them, mio,
  the fix was then proven on the target machine. They went well. That
  is not a track record.
- **File names in plain ASCII.** A file whose name has other letters is left out and listed.
- **Source in an older encoding is converted, when Portsmith can tell which.** It recognises
  eight encodings. A project whose encoding it cannot tell is still refused at upload. Where the
  text is inside quotes, the program built here prints it as UTF-8; see "Source saved in an
  older encoding".
- **Line endings count as a difference.** Portsmith says when that is the only difference.
- **A project too large to send to a model is cut down, not refused.** If the files a build reads
  do not fit a request, the model gets the build files and the files the failure names, with the
  headers they include. Only when the failure names no file does the model step stop. This is
  self-tested; none of these three libraries was large enough to need it.
- **Up to 2,000 files and 4 MB** of project.
- **Small libraries.** These three are 56 KB to 3 MB. We have not run a large project.
- **Three projects is three projects.** Two of them are by the same author and share a build
  layout. This is a first real test, not a survey.
