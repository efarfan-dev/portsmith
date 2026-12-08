# Build helper v20

Helper v20 (`native-packages-kept-off-v20`) does what v19 does. It also takes a project that asks for an
outside package only behind a switch that is off. base64 and SPSCQueue are two.

**No real build ran with v20, and it is not installed anywhere.** Everything below was tried with
stand-ins on one Mac.

## Why it is its own release

We first put this rule into v19, because we thought that v19 had never been used. It had already been installed
and had run a real check. The app knows a helper by its exact files, so the changed app no longer knew the
installed one. We found this by reading a saved check before starting anything, and nothing was
sent. The installed files are now archived and checked by a self-test, and the rule is v20.

**Before changing a helper, check whether it has been installed anywhere.** A new name costs little.

## A required package behind a switch that is off

v18b and v19 refuse any project whose build files have `find_package(X ... REQUIRED)`, even inside an `if()`
for a switch that is off. v20 leaves that package off, as it already did for optional ones. The rule
is the same on both sides (`_cmake_switches_off` and `_cmake_package_calls` in `github/wire.py` and the
helper's `project_ci.py`), and [real-projects.md](../real-projects.md) explains it.

- **Only a project that would be refused is read for switches.** For every other project, the
  packages and commands are worked out by the same code as before. Saved requests for helpers up to
  v17 also keep their own rules.
- **A safety net the project cannot change:** the configure step still has
  `-DCMAKE_DISABLE_FIND_PACKAGE_X=TRUE`. CMake stops with an error if a required package is switched
  off that way, so a wrong answer from our rule ends the build. It does not fetch anything.
- **A plan that needs this has `packages_kept_off`,** with each package and its switch. No other plan
  has the field, so saved plans do not change. With it, any helper older than v20 has to be updated
  first. A self-test confirms that v18b and v19 refuse such a project.
- A switch whose name contains `${PROJECT_NAME}` is only trusted in the file that declares it.
- `test_switches_and_packages.py` tries each case on both sides. A self-test found one fault of ours: a switch
  passed on as `-DSWITCH=ON` was not recognised. All 31 planted faults in this and the library
  rules were caught.
- **Our first version could be made very slow.** A build file with 8,000 switches whose names hold `${...}`
  (183 KB) took over 4 seconds, and four times as long for twice the text. Many open `if()` blocks did the same.
  We found this by reading the code again. Both are fixed on both sides. We then tried 16 ways to slow
  the rule down, and the time now grows in step with the size of the file. Another 16 planted faults
  (8 in this rule and 8 in who has to update) were caught. One of them first showed a missing test.

## Who has to update

| Connected helper | Up to 10 chosen tests | 11 to 25 | A package behind a switch that is off |
| --- | --- | --- | --- |
| v20 | No | No | No |
| v19 | No | No | **Yes** |
| v18b | No | **Yes** | **Yes** |
| Older | **Yes** | **Yes** | **Yes** |

"Chosen tests" means that some are picked by name. A library's whole test suite has no such limit.
v19 and v20 have the same limits. For a project that both take, they also use the same commands, and each side
reads the other's results.

## How to check it

```sh
PYTHONPATH=src:tests PYTHONDONTWRITEBYTECODE=1 python -m unittest test_helper_v20 test_switches_and_packages
```

`test_helper_v20.py` checks each archived v19 file by its fingerprint. It also runs a whole check with
v19's own code, from the plan to the saved result.

## What we don't know yet

- Any real build with v20, of base64, SPSCQueue or anything else.
- Installing v20 over v19 in a real build repository.
