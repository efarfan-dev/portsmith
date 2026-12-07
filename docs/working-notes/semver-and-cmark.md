# semver's and cmark's plans

Branch `claude/planning-escapes-and-parts` (7 December 2026).

## Why

Of the ten libraries we picked blind on 7 December, none planned without help. Four stopped at "multiple or
no literal targets". Two of those were our own reading, not the libraries:

- **semver.** Its test folder says `SEMVER_CONFIG_FILE=\"semver_test_config.hpp\"`. Outside quotes, `\"` is
  CMake's escape for a quote. We read it as the start of a string, so the rest of the file, every test with
  it, was hidden. The same file starts with a byte-order mark, which also cost us its first command.
- **cmark.** One test program, `api_test`, beside nine tests run by Python behind
  `if(Python3_Interpreter_FOUND)`. We don't fetch Python3, and the build is told not to find it, so those
  nine are never built. We only knew `Python3_FOUND`.

## What changed

- Reading CMake: a backslash outside quotes escapes the next character (`\"` is no string, `\(` is no
  parenthesis); a single quote is only text, since CMake has no single-quoted strings; a byte-order mark at the
  start hides nothing. C and C++ are read as before.
- `<Package>_<Part>_FOUND` for a package we don't fetch counts like `<Package>_FOUND`: tests behind it are
  never built, and the plan says so.
- **New:** tests built only when the compiler knows a standard (`if("cxx_std_23" IN_LIST
  CMAKE_CXX_COMPILE_FEATURES)`) are not among the checks. Each machine's compiler decides, which nobody can know
  before the build. The plan names them.

## What the plans say now

- semver: ready, 2 checks (`semver-cpp17.t`, `semver-config-cpp17.t`); its C++20, 23 and 26 tests are named and
  left out.
- cmark: ready, 1 check (`api_test`); its nine Python tests are named and left out.

## How to check it

```sh
PYTHONPATH=src:tests PYTHONDONTWRITEBYTECODE=1 python -m unittest test_semver_and_cmark
```

## What is proven

- **15 self-tests** (`tests/test_semver_and_cmark.py`): the escapes, the quote, the mark, and C read as before;
  small copies of semver and cmark planned for ARM64 Linux and Windows x64, with the checks a person would
  start; a condition on another list, a name the project sets itself, a package that is fetched or has another
  name, and an `OR` are not taken for it.
- **6 faults planted, one at a time; all 6 made a self-test fail.**
- **Every other plan is the same.** All 49 libraries we keep for this (39 trial, 10 fresh) planned for ARM64 Linux
  and Windows x64 with `main` and with this branch: 94 of 98 plans are the same byte for byte. The four that
  changed are semver's and cmark's, now ready. Ready plans: 29 to 31 (ARM64), 30 to 32 (Windows).
- Saved checks: two copied workspaces read the same with `main` and with this branch.
- Full self-tests: 1,873 OK (4 skipped).

## What is not proven

- No real build of semver or cmark yet (2 builds each).
- The other two of the four (date, PEGTL) still stop: date makes its tests by globbing a folder inside a
  function and needs CURL for them; PEGTL asks for C++23.
