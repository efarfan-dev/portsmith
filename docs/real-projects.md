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

Every build ran on a GitHub machine of that kind: twelve builds in all, counting the ones we
repeated after fixing Portsmith. Nothing was run on our own computers.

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

- We added the definition through the plan's settings by hand. The page does not yet have a
  button that turns the model's question into that setting.
- Portsmith builds with Clang on every platform. cwalk's authors build on Windows with
  Microsoft's compiler, where the first failure does not happen. A project that only supports
  Microsoft's compiler on Windows can show failures here that its own users never see.

### Also tried: outside libraries on Windows

Separately from the three libraries, we built a small program of our own that needs two outside
libraries (fmt and nlohmann-json) fetched by vcpkg, on a Windows machine. vcpkg installed both at
the versions the project pins, the program built with Clang, and its test passed. Until now this
had only been tried on Linux, with one library. Conan on Windows is still untried.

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
- **One AI request on a real project.** It went well. One is not a track record.
- **A request the size limit refuses is a dead end for the model step.** The run can go on without
  a fix, but there is nothing to press that makes the request smaller.
- **Up to 2,000 files and 4 MB** of project.
- **Small libraries.** These three are 56 KB to 3 MB. We have not run a large project.
- **Three projects is three projects.** Two of them are by the same author and share a build
  layout. This is a first real test, not a survey.
