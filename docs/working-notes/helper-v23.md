# Build helper v23

Branch `claude/helper-v23`, from `main` on 4 December 2026.

**v23 was never installed by itself.** v24 holds everything v23 does, and v24 was installed on the build
repository on 4 December 2026 with the owner's yes. See [Build helper v24](helper-v24.md) for its one real
run. No real run has yet had a passing test print more than the earlier 1,024 bytes.

## Why

CTest keeps only the first 1,024 bytes of what a passing test prints. Portsmith does not compare output
that was cut, and says so in the result. That is honest, but it leaves a hole: on 3 December, what 16 of
fmt's 23 tests printed was not compared, and 5 of cJSON's 22. A difference after the first kilobyte of any
of them could not have been seen.

## What v23 changes

- **A passing test's output is kept up to 64 KiB.** The test command gets one more argument,
  `--test-output-size-passed 65536`.
- **The record of one test run may hold 2 MiB**, where it held 256 KiB. 25 tests of 64 KiB each are
  1.6 MiB, so the most a plan can ask for fits. The helper, and every place in the app that reads a record,
  use the new size.

Two limits are new in a request: `passed_output_bytes` and `junit_bytes`. No other limit changed.

A test that prints more than 64 KiB is still cut, still not compared, and the result still says so.

## v22 still works

v22 was installed and ran real checks, so we saved it exactly as it was
(`worker_versions/worker_results_that_fit_v22.zip`). We compared the seven files with the ones in the
build repository at commit `b2fd2c4f`: they are the same byte for byte.

**Nobody has to update.** A v22 helper runs every check a v23 helper does. It keeps 1,024 bytes of what a
passing test prints, so longer output is not compared, as before.

## Saved checks and plans

- A request made for v19 to v22 keeps its limits and its command. v23 reads it, and does not run it:
  like every release, it runs only requests reviewed for it.
- **A plan shows the commands it always did.** The new argument is shown only when the connected helper
  is v23 or later, because only then will it be run. With an earlier helper, or none, the commands are
  word for word what they were.
- A record made by an earlier helper is never larger than 256 KiB, so every reader reads it as it did.
- The older project page makes its own request, for the newest helper only. A plan it makes from now on
  shows the commands that request will run, with the new argument. A plan it saved before is unchanged.

## The recorded look changed in one place

`tests/look_reference.json.gz` holds how every page is drawn. Two pages show the commands of a stand-in
run in a terminal pane (the chat and the finished Workbench), and the test command there is now one
argument longer. We recorded the pages again and compared the two recordings: 104 elements differ, all
inside that pane. At 1201 and 1395 wide it is the command's own text; at 973 the longer command wraps, so
the lines under it sit lower. Nothing else differs, and no style file changed.

**The owner has not looked at this.** The self-test's note asks for that before a recording is replaced.

## How to check it

```sh
PYTHONPATH=src:tests PYTHONDONTWRITEBYTECODE=1 python -m unittest test_helper_v23 test_helper_v22 test_helper_v20 test_remote_build
```

To see that saved checks read as they did, follow [Compare saved runs](../saved-runs-compare.md) with `main`
and this branch.

## What is proven

Everything here ran on this computer with stand-ins. No project code ran, no build ran on GitHub, and no
AI was asked anything.

- **20 new self-tests** (`tests/test_helper_v23.py`). The helper's own code writes each results package,
  and the app checks it. Among them:
  - 25 tests printing a megabyte in all: v23 keeps it and both sides accept the result. v22 stops at the
    same run.
  - Two whole checks, upload to result, with 60,000 bytes from each test. The same output on both machines
    matches, and all of it was compared. A difference in the last line fails the check and names the test.
  - A record larger than 2 MiB still stops the run.
  - A request cannot claim v22's limits with v23's command.
  - The older page's plan shows the command its request runs, and its run is recorded.
- **Saved checks read the same.** We ran `tests/saved_runs_compare.py` on a copy of a real workspace (95
  checks) under `main` and under this branch. All 573 entries are identical: 270 plans, 95 check pages,
  51 reports and the saved analyses. One entry is a check that was never planned; it gives the same
  message on both sides.
- **16 faults planted, one at a time. Each made at least one self-test fail.** One slipped past at first:
  the helper's own reader was not given the new size. The two whole-check tests were added for it, and
  they catch it.
- **The full self-tests found one thing the new ones had missed.** The older page compares a plan's
  commands with its request's, and 26 of its self-tests stopped. The plan now shows what the request runs,
  and a new self-test covers it.
- The full self-tests, ruff, black and mypy for Linux and Mac are clean. The helper self-tests also pass
  on Python 3.9, except the two whole checks, which need a PDF package our Mac's 3.9 does not have.

## What is not proven

- **No real CTest has run with the new argument.** We read CTest's documentation; we have not watched it
  keep 64 KiB on GitHub's machines. The first real run with v23 should be fmt or cJSON, where we know
  output was cut.
- **Whether more output means more harmless differences.** Text that was never compared will now be
  compared. If it holds times, addresses or paths, a check that matched may now differ. We expect some.
  The first real runs will show how many.
- A record writes `<`, `>` and `&` as longer codes. 25 tests that each print 64 KiB of mostly those
  characters could pass 2 MiB, and the run would stop for its size, as a run did before at 256 KiB.
- What a *failing* test prints is kept as CTest always kept it (300 KiB). v23 does not change that.
