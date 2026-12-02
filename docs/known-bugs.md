# How many known bugs we find before any build

Before any build, Portsmith reads a project and looks for things that could change on the other
computer. On 1 December 2026 we asked how good that step really is. The answer was not good, so we
added a new check and measured again.

**Nothing was built or run.** Clang only read the code, on one Mac (Apple clang 21.0.0). No GitHub
machine and no AI model was used. This is about step 3, Analyze. The proof that code works is still
steps 2, 6 and 7, where its tests run on both kinds of computer.

## The short answer

**On 27 problems that Microsoft, AWS, Alibaba Cloud, Apple and Linaro published, it found 9. Before, it found
3, and a normal compiler found 2.** We did not choose those problems, so this is our fairest result.
The details are below. On bugs we wrote ourselves, it does better:

We wrote 72 small programs, each with one portability bug, and a fixed version of each. The first 36
helped us build the new check, so **the fairer result of our own is on the 36 we wrote after it.**

| Found by reading the code | A normal compiler | Portsmith before | Portsmith now |
| --- | --- | --- | --- |
| Set 2: 20 bugs, the first time it was measured | 1 | 4 | **12** |
| Set 3: 16 bugs, measured once | 2 | 2 | **10** |
| **The 36 bugs written after the check** | **3** | **6** | **22** |
| Set 1: 36 bugs that helped us build the check | 8 | 5 | 26 |
| Fixed programs with any report, out of 72 | 0 | 1 | 1 |

"A normal compiler" is `clang -Wall -Wextra` on that Mac. A Mac and Linux x64 agree on almost every type
size and on the sign of `char`, so for most of these bugs it sees what the author's own compiler
would. It is not exact: it looks for a Mac's headers, not Linux's or Windows's.

The one report on a fixed program is in set 1. It comes from the older bug checker, both before and
now. The new check reported nothing on any of the 72 fixed programs.

## Problems that other people chose

Our own bugs have a weakness: we wrote them, and the check too. So we also used six public lists of what goes
wrong when C or C++ code moves to another computer. **We did not choose what is on them.**

| Page | Programs we wrote from it |
| --- | --- |
| [Microsoft: common ARM migration issues](https://learn.microsoft.com/en-us/cpp/build/common-visual-cpp-arm-migration-issues) | 5 |
| [Microsoft: common 64-bit migration issues](https://learn.microsoft.com/en-us/cpp/build/common-visual-cpp-64-bit-migration-issues) | 2 |
| [AWS: C/C++ on Graviton](https://github.com/aws/aws-graviton-getting-started/blob/main/c-c++.md) | 6 |
| [Alibaba Cloud: migrate C or C++ code](https://www.alibabacloud.com/help/en/ecs/user-guide/c-or-c-language-migration) | 3 |
| [Apple: architectural differences in macOS code](https://developer.apple.com/documentation/apple-silicon/addressing-architectural-differences-in-your-macos-code) | 7 |
| [Linaro: porting to Windows on Arm](https://www.linaro.org/blog/so-you-want-to-port-your-c-c-project-to-windows-on-arm/) | 4 |

**Out of 27, a normal compiler found 2, Portsmith before found 3, and Portsmith now finds 9.** These companies have not
seen or approved this test. The compiler was set to the original's processor, with a Mac's headers.

- **The rules came first.** We used every problem on the pages unless there was a reason not to, such as
  Objective-C, a build setting or a way to be faster. One that is on several pages counts once. Each thing
  left out, and why, is in the same file as the programs.
- **We wrote the programs ourselves** from the descriptions. No code was copied. That still leaves us some
  choice, so this is fairer than our own bugs but not perfect.
- **They were locked with a fingerprint before the first measurement.** The table's numbers are that first result.
- **There was 1 report on the 27 fixed programs, and it was wrong.** The older check warned about plain `char`
  between two Macs, where `char` is the same. It also did this on Linux x64 to Windows x64: 10 of our 21
  projects had 16 such warnings. mio showed three problems, and two of them were these. When Portsmith knows the original
  computer, it now lists them only if `char` is different there, and says how many it left out. After that
  fix it still finds 9, with no report on the fixed programs. Sets 1 to 3 also find the same bugs as before.

**It missed 18 of the 27, including all 7 from Apple.** Most only show up when the program runs: the order in which
threads see shared data, memory page and cache sizes, the last bit of a decimal number, clocks, and memory
that is both writable and executable. Some are in the text, but Clang has no message for them, such as assembly
code and an `#else` that assumes another processor. A wrong `printf` format is the same on both computers, so
the new check leaves it to the project's own compiler. Running the tests on both computers can find many of these.

## Why it was poor, and what changed

A compiler looks at one computer at a time. On Linux `long` holds 64 bits and the code is fine, so it
says nothing. On Windows `long` holds 32 bits, and the same line loses half of an address. Nobody
sees that until the code has been moved.

Portsmith already read code as the target computer. But it has no system headers for the target, so
it stopped at the first one, such as `<stdio.h>`. In set 1 it found none of the 14 type-size bugs.

**Now each file is read twice: once as the original computer's compiler would, and once as the
target's. Only what is new the second time is reported.** A message that appears both times is left
to the project's own compiler. Small stand-ins for the system headers let Clang read on. They only
declare names and types. Type sizes come from Clang itself.

For example, here is one line of mio's own test. `buf_idx` is a `size_t`. The format matches on
Linux and not on Windows:

```cpp
std::printf("%luth byte mismatch: expected(%d) <> actual(%d)", buf_idx, ...);
```

It finds, on the target only:

- an address, or another 64-bit value, put in a type that is too small there;
- a `printf` or `scanf` format that does not match;
- a shift that is too wide, or a number that does not fit its type;
- a comparison that always gives the same answer, such as a plain `char` below zero on ARM Linux;
- a record or number saved as raw bytes whose size or layout is different;
- a system header, library function, assembly code or built-in function that is not there;
- the project's own `#error`;
- on Windows: a path such as `/tmp/...`, code that only looks for `/`, and raw data in a file opened as text;
- on Linux, from Windows or macOS: the wrong capital letters in an `#include`. From Windows: a backslash.

Code inside an `#if` that already asks which computer it is on is left alone, except for headers and
`#error`.

If Portsmith does not know the original computer, or both are the same kind, nothing is compared.

## How we kept it fair

- **We wrote all 72 bugs ourselves, and the check too.** They are well known kinds of bugs, not a
  sample of all bugs. 22 of 36 is not a score on other people's code.
- **Each set was locked with a fingerprint before it was measured.** A bug counts as found only when
  Portsmith reports the exact line we had marked. Any report on a fixed program counts against it.
- **We knew what the check looks for when we wrote sets 2 and 3.** 21 of those 36 bugs are about type
  sizes, which is what it is best at. Somebody else's 36 bugs would have a different mix.
- **Set 1 was locked before the check was written.** We already planned a check for type sizes, and 14
  of its 36 bugs are about those. It then helped us build the check, so it is the most flattering
  of the three.
- **Set 2 was written to break the finished check.** It scored 12, and that is the number we use. It
  showed general gaps: ordinary C++, records without a name of their own, and a plain `long` that is
  saved. After we fixed those it scores 17. That is no longer a fair measurement, so it is not in the table.
- **Set 3 was measured once, after that.** We did not change the check because of it. Set 3 is the
  fairest of the three. It has 16 bugs, so it is also small.
- **Some finds are for another reason.** One of the 5 in set 1 "before", and one of the 4 "before" and
  the 12 "now" in set 2, were reports from the older bug checker about something else on that line.
  We counted them, because the rule was written first. The same rule counts four bugs as missed that
  were reported on another line: one in set 1, two in set 2 and one in set 3.

Both the bugs and their fingerprints are in
[`known_portability_bugs.json`](../tests/evidence/known_portability_bugs.json). Our self-tests measure
all three sets, and the published problems, with the new check alone. They name every bug it misses.

## What it still misses

In the table, 24 of all 72 bugs are missed. Five of those, all in set 2, have been found since we
fixed the gaps it showed. These 19 are still missed by everything that reads the code before a build:

- **A value that only becomes too large when the program runs:** a hash, or milliseconds or
  nanoseconds, in a `long`, and a number read with `strtol` or `std::stol`. (5)
- **Processor behavior:** data shared between threads, a read from an unaligned address, and a large
  number turned into an `int`. (3)
- **Code that Clang has no message for:** a mask of `~1UL`, a character turned into a `wchar_t`, and
  mixed bit fields. (3)
- **C++ streams:** a record written with `file.write`, and raw data in a stream opened as text. (2)
- **Others:** a path built from pieces, a `fwrite` inside a class, and a written-out character that
  does not fit a `wchar_t`. (3)
- **Reported, but on another line than the one we marked:** a `long` in a union, a missing header that
  another header asks for, and a case label of -1 for a plain `char`. (3)

Running the project's tests on both computers can find many of these. That is what the rest of
Portsmith is for.

## On real code

We ran the new check alone on the nineteen open-source libraries we use for trials, and on two of our
examples, for five routes each. That is 105 runs. We read the code behind every report.

It made 24 different reports:

| What the report is | How many |
| --- | --- |
| The program does something else on the target, in a real library | 3 |
| The same, in our Shopping Total example, where we put bugs on purpose | 3 |
| The code cannot be compiled there, if that file is built there | 16 |
| True, but harmless because of how the value is used | 2 |
| Not true | 0 |

**That 0 is not a fair measure of false alarms, because we used these same projects to remove them.**
The first version had 28 false alarms here: two in mio, from a file that one reading understood
better; one in base64, whose `#error` stops on every computer on purpose; five in zlib, because
Windows does have `fileno`; and 20 more in zlib, where `long` gets bigger and nothing is cut short.
Each one became a general rule with a self-test. We did not hide single reports. Projects the check
has not seen are likely to have some.

**The three in real libraries:**

1. **mio, `test/test.cpp` line 170.** It prints a `size_t` with `%lu`. This is a second bug: the one
   we found earlier is a value that is never set. This line only runs when the test has already
   failed, so it is minor.
2. **zlib, `contrib/puff/pufftest.c` line 146.** It also prints a `size_t` with `%lu`, when part of a
   file is left over.
3. **zlib, `test/minigzip.c` line 516.** It finds its own name by looking for the last `/`. On Windows
   a path can have backslashes, so the name keeps its folders.

All three are in test or extra programs, not in the libraries themselves. Nothing was built to
confirm them, and we have not told the authors. Of the 16 that cannot be compiled, at least four
are in files the project only builds for other computers. Portsmith does not read the build files to
know that, so each of those reports says "if this file is built there".

**Reading more of each file.** Each file counts once for each route, 745 times in all. Before the C++
stand-in, 335 were read in full. Now 502 are, and 243 in part. No file was left unread. The longest run
took under 7 seconds. At the largest project size we accept, made-up code took 13 seconds in all,
against 11 without this check. Some files are never compared: at most 64 source files of a project are read, and
the safety check on includes can refuse a file. So 21 projects is not all of their code.

## What we cannot say

- How it does on bugs in other people's programs. The published lists name kinds of problems, and we wrote
  the programs. A still fairer test needs real bugs that somebody else found and fixed.
- How many false alarms it gives on projects we did not use to build it.
- How it does on large programs, or on code that depends on many other libraries. A file that needs
  a header we do not have is read only up to that header.
- That no report means no problem. The report says how many files could be read in full.
- That it works the same with another Clang, or on Windows or Linux. We only tried it on one Mac. Other
  versions can word the same thing differently. We accept the other wordings we know of and test them as
  text, but no other version has run.
- Whether these reports help a model fix code. No model was asked.

## Where it is

- [`platform_differences.py`](../src/mission_control_next/llvm_clang/platform_differences.py) reads each
  file twice and compares.
- [`stand_in_headers.py`](../src/mission_control_next/llvm_clang/stand_in_headers.py) and
  [`stand_in_cpp.py`](../src/mission_control_next/llvm_clang/stand_in_cpp.py) hold the stand-ins.
- [`test_platform_differences.py`](../tests/test_platform_differences.py) has the self-tests. They need
  Clang.

In the Workbench, the message after Analyze says how many problems were found, and the terminal ends
with the list. Before, the problems were sent to the model but the page did not show them.
Ordinary bugs come last, under "Not about the move:". The bug checker that finds them does not look at either computer.

The result is saved with a new check, as `platform_differences`. Checks saved before this do not
have it and read as they always did.
