# Valgrind's own lines are not compared

Branch `claude/valgrinds-own-lines`, from `main` on 6 December 2026. It follows
[build helper v30](helper-v30.md), which can install valgrind on the Linux build machines.

## Why

On 6 December 2026 valgrind was installed on both machines of a real check for the first time: xml.c, from
Linux x64 to Linux ARM64. All six tests ran and passed on both, two of them under valgrind. The check
stopped all the same.

A test run under valgrind prints valgrind's own report beside what the program prints. That report names the
machine: the process, the kernel, the processor, the folders its libraries are in.

```
==2737== Memcheck, a memory error detector
--2737--   Linux version 7.0.0-1020-azure (buildd@lcy02-amd64-058) (x86_64-linux-gnu-gcc-13 ...
--2737-- Arch and hwcaps: AMD64, LittleEndian, amd64-cx16-lzcnt-rdtscp-sse3-ssse3-avx-avx2-bmi ...
==2737== ERROR SUMMARY: 0 errors from 0 contexts (suppressed: 0 from 0)
```

The x64 machine printed 121 such lines and the ARM64 machine 74. The program itself printed one line, the
same on both. So no two machines could ever match in such a test, and a person could not accept the
difference either.

## What changed

**For a test that CTest ran, valgrind's own lines are not compared, but for one.** (Comparison rules v9.)

- A line of valgrind's own begins with `==123== ` or `--123-- `, where the number is the process.
- **Its count of errors is still compared.** The line `ERROR SUMMARY: 0 errors from 0 contexts ...` must say
  the same on both machines. A memory error valgrind finds on one machine and not on the other is exactly
  what a check is for, and it still stops the check.
- **What the program itself prints is compared as before**, line for line.
- The result says so: "xml-test-c-valgrind and 1 more ran under valgrind, whose own report names the machine
  it ran on. That report was not compared, but for its count of errors, which is the same on both." The page
  marks each such test "Matched · valgrind's report not compared".

It is held narrowly. Nothing is set aside unless:

- both machines printed such lines;
- each report says its count of errors, and the counts are the same, each time the report says one;
- the program printed the same number of lines of its own on both.

**A difference in the program's own lines is now shown as itself.** Before, the first line that differed was
always valgrind's first line, with another process number in it.

## What stays as it was

- **A result made before this reads as it was made**: it keeps the rules it was made under. The xml.c check
  that stopped on 6 December still reads as stopped.
- **Every test without such lines** is compared exactly as under the rules before. A self-test holds it.
- **No helper release.** The comparison of what tests print is in the app.

## How to check it

```sh
PYTHONPATH=src:tests PYTHONDONTWRITEBYTECODE=1 python -m unittest test_valgrinds_own_lines
```

The whole checks in it need the clang compiler and the app's installed packages, and are skipped without.

## What is proven

- **One real check finished.** xml.c from Linux x64 to Linux ARM64 again, on 6 December 2026 after this was
  merged (3 builds): "All 6 checks matched on Linux ARM64". The two tests under valgrind are listed as set
  aside, and the result says so in words. The night before, the same check had stopped.
- **The real check, read again.** We took what xml.c's six tests printed on the two real machines and
  compared it under the new rules: no test differs, the two valgrind tests are listed as set aside, and both
  reports count 0 errors. Under the rules before, the same records give the two differences the check
  stopped for. Nothing was built for this.
- **23 new self-tests** (`tests/test_valgrinds_own_lines.py`), on the lines the two real machines printed.
  - The rules: as xml.c, the two machines match and the result lists what was set aside; under the rules
    before it was a difference; only for a test CTest ran; what the program itself prints is still compared,
    and is the line that is shown; another count of errors is a difference; a report that does not say its
    count, or is on one machine only, is not set aside; another number of the program's own lines is a
    difference; six lines that only look like valgrind's are the program's own; a report on the second
    stream; two reports in one test; together with Google Test's times and the build folder's name; with no
    such line the comparison is the one before, word for word; the words of the result.
  - Whole checks from Linux x64 to Linux ARM64 on the stand-in machines: the check finishes and says what was
    not compared; errors found on one machine only stop it; another line of the program's own stops it; a
    result made under the rules before reads as it was made, stopped.
  - The page's own code, run by node: each such test is marked, and one that differs is not called matched.
- **Five older self-tests said the newest rules are v8.** They say v9 now, and what each of them holds about
  the rules before is unchanged. Two of them caught a mistake in our first version, which had lost what v8
  does about a byte kept as its number.
- **27 faults planted, one at a time.** 26 made at least one self-test fail, one of them only after a
  self-test was added (a report on the second stream). The other showed a condition that could never
  matter; it was taken out.
- **Saved checks read the same.** `tests/saved_runs_compare.py` on a copy of a real workspace (95 checks):
  all 573 entries are identical with `main` as it was before 4 December. On the trial workspace all 451
  entries are identical with `main`, the xml.c check that stopped among them.
- **Full self-tests:** 1691, OK (4 skipped). ruff, black, and mypy for Linux and for a Mac are clean. The new
  self-tests also load on Python 3.9, where the whole checks are skipped for want of the app's packages.

## What is not proven

- **More than one real check**, and one in which valgrind's counts differ. xml.c's are 0 on both machines.
- **Other tools of valgrind's**, and other versions. We read memcheck 3.22's lines.
- **What valgrind counts.** Its count of errors is compared, and with `--leak-check=full` a lost block is
  one. The sizes it reports ("9,312 bytes allocated") are not compared: they differ between processors.
  A leak that valgrind was not asked to count as an error would not be seen.
- **An error valgrind reports in different words on the two machines**, with the same count, is taken as
  the same.
- **A program that prints lines that begin like valgrind's**, with a report of valgrind's around them. Its
  lines would be set aside with valgrind's.
- **A test CTest did not run**, such as a check that starts a program itself under valgrind, is compared
  as before.
