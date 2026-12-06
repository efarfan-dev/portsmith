# Build helper v25

Branch `claude/helper-v25`, from `main` on 4 December 2026.

**v25 was installed on the build repository on 4 December 2026, with the owner's yes.** It holds
everything v24 does. Three real checks ran with it that day: see "What the real runs showed".

## Why

On Windows the build helper uses clang-cl, the Clang that takes Microsoft's options. clang-cl calls itself
Clang. Many projects add `-Wall` for any compiler that says it is Clang, and clang-cl reads `-Wall` as every
warning there is.

Of the 21 real-library runs that had not passed by 2 December, 6 were this: cwalk three times, cJSON twice,
argh once.

- cJSON adds `-Wall -Wextra -Werror` for Clang. Hundreds of warnings became errors and its build stopped.
- argh's build finished and printed more warnings than a log may hold, so it counted as failed.
- cwalk met a warning that its authors, who build on Windows with Microsoft's compiler, never see.

The people who build these projects on Windows use Microsoft's compiler, and none of this happens to them.
Since 3 December such a run says why it stopped. It could still only fail, or go to a model to "repair"
code that is not wrong.

## What v25 changes

**A Windows build can be made with Microsoft's own compiler, `cl`, when a person asks for it.**

When a Windows target build stops because of clang-cl's reading of `-Wall`, the check waits and says so:

> The target did not build. The project passes -Wall to Clang, and clang-cl, the Clang used on Windows,
> reads -Wall as every warning there is, so far more warnings are on than the project's authors meant, and
> the project's -Werror makes each one an error. Some may still point at a real problem. Build it with
> Microsoft's compiler, as the project's own Windows users do. Or connect a provider for a repair proposal,
> or keep this source.

The page shows one main button, "Build with Microsoft's compiler". Choosing it:

- saves a new plan: the same build and checks, with Microsoft's compiler for the Windows build, and a note
  that says so;
- takes the check back to the step before the target run, where a person approves that run as always. It
  is one more build on GitHub. The original is not built again: it was built on another system.

The target is then configured with `-DCMAKE_C_COMPILER=cl -DCMAKE_CXX_COMPILER=cl`. Everything else about
the build is as before: the same generator, the same build type, the same static runtime.

**What such a build does not have, and says:**

- **No sanitizer.** Microsoft's compiler has no undefined-behaviour sanitizer. The run's record says "Not
  available with Microsoft's compiler", and the result says who chose that compiler and that it had no
  sanitizer.
- **No LLVM output.** The step that writes LLVM's form from the build's compile commands is left out: those
  commands are not Clang's.
- **Nothing of ours but the reviewed definitions.** No warning level and no optimization option is handed
  to it. Those are the project's and CMake's, as for the project's own Windows users.

**Where it may be chosen.** Only for a CMake project that gets no libraries through Conan or vcpkg and has
no test harness or build mode of ours: a harness is compiled by Clang, and those setups name Clang
throughout. Only on Windows: on every other system the choice changes no command. Only after such a stop,
and only by a person. A model is not asked to repair such a stop any more; it waits for the person, as a
harmless difference does.

**The helper checks that it really is Microsoft's compiler.** Asked with no argument, `cl` names itself and
its version and compiles nothing. If it does not, the run stops; no other compiler stands in for it.

The rules are written twice, as always: in the app and in the helper. One limit is new in a request,
`windows_compilers`, so the app knows which helper can do this.

## What stays as it was

- **Nobody has to update.** v24 and the helpers before it run every check as before. With one of them
  connected, a build that stops this way says what it always said and offers nothing new.
- **Without the choice, every build is as before.** A Windows CMake build is clang-cl, with the sanitizer
  and the LLVM step.
- v24 is archived exactly as it was installed (`worker_versions/worker_tests_run_twice_v24.zip`), and a
  request made for it still reads.
- **A check that stopped before this reads as it did.** The offer is made only where the state that stopped
  the check recorded it. A saved check that stopped on these warnings has no such record.
- A failed run of unchanged source is still not repeated. A build with another compiler, chosen after the
  failure, is not that run again.

## How to check it

```sh
PYTHONPATH=src:tests PYTHONDONTWRITEBYTECODE=1 python -m unittest test_helper_v25 test_helper_v24 test_clang_cl_wall
```

## What is proven

Everything here ran on one computer with stand-ins. No project code ran, no real compiler was started by
these self-tests, nothing was built on GitHub, and no AI was asked.

- **27 new self-tests** (`tests/test_helper_v25.py`). The stand-in for GitHub's machines runs the helper's
  own code, with tools that are played.
  - The commands: with the choice a Windows build is configured with `cl` and nothing of Clang's; without it
    every command is as v24 made it; on Linux and macOS the choice changes nothing; the helper and the app
    give the same commands.
  - Where it is refused: with a test harness, with build modes, with Conan or vcpkg, with any other compiler
    name, in a request that has an earlier helper's limits, and by v24 itself.
  - Through the helper's code: the run records what `cl` said of itself, and stops when `cl` does not name
    itself.
  - Whole checks from Linux x64 to Windows x64: the Clang build stops and the check offers the choice; a
    person chooses, approves the run, and the check finishes "All checks matched" with the result saying
    who chose Microsoft's compiler; the original is not built again; with a model chosen the model is not
    asked; a build that failed for a real reason is offered nothing; a helper without the compiler is not
    asked for it; a check saved before this reads as it did.
- **46 faults planted, one at a time. Each made at least one self-test fail.** Six slipped past at first and
  one was mistyped. Among the six: a request with an earlier helper's limits naming the compiler; a
  workspace on v24 told to update; a failed run of unchanged source repeated. That last one had no self-test
  anywhere before. A self-test was added for each.
- **Saved checks read the same.** `tests/saved_runs_compare.py` on a copy of a real workspace (95 checks):
  all 573 entries are identical under this branch and under `main` as it was before 4 December.
- v24 is held to the bytes that were installed: its archive has the fingerprints of the files on the build
  repository.
- The full self-tests found one mistake of ours: a result made for one of the first helpers names no
  toolchain at all, and the new wording for a run's sanitizer assumed one. It reads such a result as before
  now. An older self-test caught it; we did not need a new one.
- Seven older self-tests named v24 as the newest helper, or its limits as the newest limits. They name v25
  now, the way they were moved for v24, and the v24 ones hold v24 to what was installed.

## What the real runs showed

All three ran on 4 December 2026 on GitHub's machines, from Linux x64 to Windows x64, with no AI request:
7 builds in all.

**cJSON (3 builds): Microsoft's compiler built what Clang's warnings had stopped.**

- The clang-cl build stopped in under a second, as on 2 December, and the check said why and offered
  Microsoft's compiler.
- We chose it. The commands shown were a build with `cl`, and we approved that one run.
- `cl` named itself as written here: "Microsoft (R) C/C++ Optimizing Compiler Version 19.44.35230 for x64".
- cJSON configured and built, in 15 seconds. The run's record says "Not available with Microsoft's
  compiler" for the sanitizer.
- **19 of its 22 tests passed. The other 3 could not start**: json_patch_tests, old_utils_tests and
  misc_utils_tests ended with exit code 0xC0000135, which is Windows saying a DLL was not found. Those three
  use cJSON's second library, built as a DLL in another folder; the other 19 compile cJSON in.
- So the check still stopped, and said only "The target failed". That is a gap: see below.

**cwalk (2 builds): matched, with no choice needed.** All 25 tests matched with the usual clang-cl build.
cwalk's three failures in the saved checks were with earlier helpers.

**argh (2 builds): no choice needed either.** With the helpers since v22 its clang-cl build and the LLVM
step both go through. Its one check then differs only in line endings, which a person may accept.

**What this says.**

- The choice works on a real machine, end to end, and `cl` answers as we wrote.
- Of the six saved runs this was aimed at, only cJSON's two still needed it. cwalk's three and argh's one
  had already been dealt with by earlier helpers.
- cJSON does not pass yet. What stops it now is not the code and not the compiler: three test programs
  cannot find a DLL of the project's own. On Linux the build writes into each program where its libraries
  are; on Windows nothing does.

## What is not proven

- **A real check that passed because of this choice.** cJSON got from "does not build" to 19 of 22 tests.
  We have not seen one go all the way.
- **Two things the cJSON run showed are not done:**
  - A test that cannot start for a missing DLL (0xC0000135) is called only "The target failed". It should
    say so in words.
  - The helper could put the build's own DLL folders on the path of a Windows check, as the build does for
    a Linux program. That is a helper release, and a decision: it changes what a Windows check can find.
- **Microsoft's compiler has its own warnings.** A project that turns its own warnings into errors can
  stop there too. Then the build fails for a reason its Windows users would also meet.
- The compiler a build starts for a project of its own (`CC` and `CXX` in the build's environment) is set
  to `cl` too, and no self-test looks at it.
- **Windows on ARM64.** The commands are the same and are self-tested; the machine was not tried.
- The button on the page has no self-test of its own, and we have not looked at it in a browser.
- Line endings and `.exe` still need a person each time. v25 does not touch them.
