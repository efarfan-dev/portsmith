# Build helper v19

Helper v19 (`native-larger-projects-v19`) takes larger projects and more of a library's own tests.
It prepares, builds and tests a project with the same commands as v18b.

**No real builds or AI requests ran, and the helper was not published.** Everything below was
tried with stand-ins on one Mac.

## Limits

| What | v18b | v19 |
| --- | --- | --- |
| Files in a project | 2,000 | 4,000 |
| Size of a project | 4 MiB | 16 MiB |
| Size of one file | 1 MiB | 2 MiB |
| Chosen CTest names | 10 | 25 |
| Size of a result | 32 MiB | 64 MiB |
| Files in a result | 2,048 | 8,192 |
| Size of a request | 16 MiB | 32 MiB |
| Size of a request, packed for upload | 8 MiB | 24 MiB |

The last four had to rise with the first four. A result holds the source twice: in the request
inside its report, and as files. A made-up project of 16 MiB made a request of 22 MiB, which packed
to 16.4 MiB when nothing in it could be made smaller. Its result was 38 MiB before anything was
built, more than v18b may keep. The app's own limits for a result (`github/artifacts.py`) are at
least the helper's.

The app also reads more of the list of compile commands that a build leaves: up to 4,000 commands and
4 MiB for a v19 run. Runs made with any earlier helper keep 2,000 commands and 1 MiB.

On this computer, an upload can have 4,096 files and 8,192 items in its ZIP (they were 2,048 and
4,096). Clang's checks take the same project size as the helper and still read at most 64 source
files. On one Mac, made-up code took 13 seconds at 4,000 files and 16 MiB, and 11 seconds at 2,000
files and 4 MiB. Portsmith used 80 MB and 50 MB, and the largest Clang used 36 MB both times.

## Which checks can have 25 tests

Only a new check of a library's own tests, when the connected helper is v19 or no helper is
connected yet. Its plan records the limit as `check_limit`, and only if the library declares more
than ten tests. A plan without it keeps ten, so plans that are already saved do not change. Checks
of a program stay at ten. So do kits for another computer, because the frozen `portable_format.py`
allows five to ten. Asking for a kit with more says so.

All the tests share one results file, which may be 256 KiB. Our tests do not cover that limit.
CTest keeps about 1 KiB from a test that passes and much more from one that fails. If the file is
too large, the run stops and says so. v19 does not change this.

## v18b still works

- The archived ZIP matches the seven files v18b was published with.
- v18b stays allowed for new checks, with its own limits. Up to ten chosen tests need no update.
  Before, any helper except the newest had to be updated before it could run chosen tests.
- v18 and v18b share the same limits. Requests made for either keep them and use today's commands.
  Only helpers up to v17 use the older rules (`_EARLIER_COMMANDS`).
- v19 verifies a result made by v18b, but it does not run a request made for it.

**A saved Clang summary is made again and compared each time its run is opened.** The number and size of
the compile commands it reads are therefore the limits of the helper that run was made for
(`diagnostics.most_contexts`). Reading every run with v19's limit could stop an earlier one from
opening.

## Self-tests

```sh
PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1 python -m unittest discover -s tests -p 'test_helper_v1*.py'
```

`test_helper_v19.py` checks each limit on both sides. It takes 4,000 files and almost 16 MiB that
cannot be packed smaller from a request to a verified result, and runs and saves a check of 25
tests. The helper's own code writes every result. Each of these 19 faults was planted on its own,
and a self-test failed each time:

| Where | Faults |
| --- | --- |
| The helper's limits | The old result size, number of files it collects, number of files in its receipt, request size, or ten chosen tests |
| The app's limits | The old result size, number of files in a result, or packed request size |
| Reading v18b | The rules from before v18, its limits not known to the app, its results not read by v19, or its requests run by v19 |
| Asking for an update | v18b has to be updated for ten tests, or is thought to run more than ten |
| Ten or 25 tests | More than ten in a saved plan, in a program's check or in a kit, or a result with more than ten is refused |
| Saved Clang summaries | Read with today's limit |

Some earlier self-tests named the newest helper or an old limit, so we updated them. None was
removed. The test of earlier helpers now accepts a letter after the number, or it could not read
`v18b`. The upload test now checks both limits, files and ZIP items. `test_clang_analysis.py` checks the
size of the compile command list at both limits. The local Clang size is tested in
`test_local_analysis_real_code.py`, which Windows runs in its part with Clang.

With 10 and with 25 tests, the Workbench panels were the same size at 1440, 1280 and 1000 pixels
wide: waiting, finished and failed. The page did not scroll, and every test could be reached.

## What we don't know yet

- Any real build with v19, on any system. The sizes GitHub accepts were not tried.
- A real project near the new limits, and how long one takes to build.
- The output of 25 real tests, especially when many fail.
- Installing v19 over v18b in a real build repository.

## Left for later

Larger limits do not make more of the nineteen trial libraries ready. base64 needs a rule for a
required package behind an option that is off. Some of zlib's tests install it or need a coverage
tool. SPSCQueue uses CMake presets, utf8.h builds from a subfolder, parson's tests are in its
Makefile, and picohttpparser's ZIP is missing files its tests need.
