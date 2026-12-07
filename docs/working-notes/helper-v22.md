# Build helper v22

On 3 December, three real checks stopped with helper v21 even though the projects had built fine. v22 fixes
all three.

We installed v22 on the build repo on 3 December at 10:36 EST (commit `b2fd2c4f`, on top of v21). Only two
files changed, and we checked that every installed file matches our code (`23624a1`). Later that morning
we ran magic_enum and fmt with it. Both passed, with the same results on both machines.

## What it fixes

**1. Results that are too big (magic_enum, fmt).** A run can only keep so much. v21 kept every file the
build made, or stopped. magic_enum builds 90 test programs, so its run stopped after its tests had passed.
fmt's ARM64 run did the same after all 23 of its tests passed.

v22 keeps what we need first: the test programs and the compile records the app reads. Then it keeps the
other build files, smallest first, until there's no room left. Anything left out is listed in
`retained/build-left-out.txt`.

- If even the files we need don't fit, the run still stops, like before.
- A build that already fits is kept exactly the way v21 kept it.
- A build that a later run reuses (`target-build`) is kept whole or not at all, because the later run
  needs every file.

**2. The analysis step stopped on Windows (argh).** On Windows, clang-cl reads `-Wall` as "every warning",
so argh's analysis printed more than a log can hold and got stopped. Now the analysis keeps going and we
keep the start and the end of what it printed. A check still stops if it prints too much, because what a
check prints is what we compare.

**3. A package only Xcode asks for (yyjson).** yyjson asks for XCTest, but only `if(XCODE)`. Our build
machines never use Xcode, and v22 knows that. We still tell CMake not to look for XCTest, so if it's
needed after all, the build stops with an error instead of hiding it. The plan says so in plain words.

## v21 still works

v21 was installed and ran real checks, so we saved it exactly as it was. If you still have v21, you only
need to update for a plan v21 can't run, which today means a package only Xcode asks for. No limits
changed.

## How we checked it

Everything was tested on this computer with stand-ins (`tests/test_helper_v22.py`). No project code ran,
no build ran on GitHub, and no AI was asked anything.

- We ran fake builds of 60 to 90 MB through the helper's own code, and the app accepted every result.
  The same build with v21 stops, so the test shows the difference.
- We broke the code on purpose 26 different ways, one at a time, and a self-test caught every one. Two
  slipped past at first, so we added the tests that were missing.
- We planned all 29 trial libraries again. Only yyjson changed: it now plans to Windows, with two tests.
  That makes 26 of 29 libraries that plan to at least one computer, and 25 to both.
- One older self-test (`test_helper_v18b`) used a big data file to show a run stopping for its size. v22
  now leaves that file out on purpose, so the test uses a file we must keep instead. It checks the stop
  exactly like before. That change has its own commit.

## Not done yet

- **Only two real runs so far.** magic_enum and fmt now work, one run each: same results on both
  machines ([real-projects.md](../real-projects.md)). We don't know yet if argh's Windows analysis
  finishes, or if yyjson builds. Each run uses real GitHub minutes.
- zlib still stops. Its build adds folders through a CMake function we don't read.
- The results page doesn't say yet that build files were left out. The run's files list them.
- What a passing test prints is still cut at 1,024 bytes and not compared. [Build helper v23](helper-v23.md)
  keeps it up to 64 KiB. It is written and self-tested, and not installed.
