# Portsmith on three real libraries

The two built-in examples were written by us, with a bug planted on purpose. That shows the
workflow, not that Portsmith copes with code it has never seen. So on 27 November 2026 we ran it
on three small open-source libraries exactly as their authors publish them: downloaded as a ZIP,
uploaded, nothing edited.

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
had only been tried on Linux, with one library. Conan on Windows is still untried.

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

Two failures, three requests, one model. Claude has not been run on a real library.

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
- **One test program.** A library whose tests are spread over several programs is not supported
  yet.
- **CMake only**, with tests registered through CTest.
- **Clang on every platform**, as the cwalk result shows.
- **Two AI requests on a real project,** both on cwalk. They went well. Two is not a track record.
- **A project too large to send to a model is cut down, not refused.** If the files a build reads
  do not fit a request, the model gets the build files and the files the failure names, with the
  headers they include. Only when the failure names no file does the model step stop. This is
  self-tested; none of these three libraries was large enough to need it.
- **Up to 2,000 files and 4 MB** of project.
- **Small libraries.** These three are 56 KB to 3 MB. We have not run a large project.
- **Three projects is three projects.** Two of them are by the same author and share a build
  layout. This is a first real test, not a survey.
