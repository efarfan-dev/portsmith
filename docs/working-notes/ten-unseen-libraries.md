# Ten libraries Portsmith had never seen

Written on 6 December 2026. Nothing was built or run for this, and no model was asked.

## Why

Every number we had for setting up a library, and for the check before any build, came from the 29 libraries
we used while building Portsmith. A tool measured on what it was built with looks better than it is. So we
took ten libraries we had never used and measured both steps on them once, before changing anything.

## The ten

Well-known small C and C++ libraries, five of each, that have a CMake file. We named them before looking at
whether Portsmith can set up their tests, and took none by an author of the first 29.

| Library | Language | Source files |
| --- | --- | --- |
| [zip](https://github.com/kuba--/zip) | C | 20 |
| [json-c](https://github.com/json-c/json-c) | C | 74 |
| [oniguruma](https://github.com/kkos/oniguruma) | C | 96 |
| [md4c](https://github.com/mity/md4c) | C | 11 |
| [libexpat](https://github.com/libexpat/libexpat) | C | 99 |
| [double-conversion](https://github.com/google/double-conversion) | C++ | 37 |
| [utfcpp](https://github.com/nemtrif/utfcpp) | C++ | 19 |
| [rapidcsv](https://github.com/d99kris/rapidcsv) | C++ | 133 |
| [robin-hood-hashing](https://github.com/martinus/robin-hood-hashing) | C++ | 111 |
| [jsoncpp](https://github.com/open-source-parsers/jsoncpp) | C++ | 26 |

Each is GitHub's own ZIP of the author's default branch on 6 December 2026, unedited. The authors had no part
in this. The ZIPs were read as data; nothing in them was run on our computer.

## Setting them up: 2 of 10

**Portsmith planned 2 of the 10 without help. On our own 29 it plans 25.**

| Library | Planned | What stopped it |
| --- | --- | --- |
| utfcpp | Yes, 6 tests | |
| rapidcsv | Yes, 25 tests | |
| zip | No | It asks for the C90 standard, which Portsmith does not accept. Its 11 tests were found |
| robin-hood-hashing | No | Its C++ standard is given through a variable, and its tests are declared in a way we do not read |
| json-c | No, refused at upload | The ZIP holds 24 links. Each points at a file inside the project |
| libexpat | No, refused at upload | One link, to a file inside the project |
| oniguruma | No, refused at upload | Two test files are in an encoding Portsmith could not tell |
| double-conversion | No | 19 MB unpacked, over the 16 MB limit; most of it is test data |
| md4c | No | Its tests are Python scripts, and it builds more than one program |
| jsoncpp | No | It builds several programs, and Portsmith could not tell which one to build |

Three of the eight were refused before a plan was tried, for something about the ZIP and not the code.

## The check before any build

We ran it on all ten, from Linux x64 to three targets: Linux ARM64, Windows x64 and 32-bit Linux.

**How much it read.** Of 626 source files:

| | Files | Share |
| --- | --- | --- |
| Read to the end | 96 | 15% |
| Read in part | 169 | 27% |
| Not read at all | 361 | 58% |

(To Linux ARM64. To Windows 78 were read to the end and 187 in part; to 32-bit Linux 97 and 168.) Among the
reasons a file was not read: the rule that keeps the compiler inside the project (double-conversion,
robin-hood-hashing) and the limit of 64 source files (rapidcsv).

**What it reported.**

| Kind of report | To ARM64 | To Windows | To 32-bit Linux |
| --- | --- | --- | --- |
| A plain `char` read as a number | 36 | 0 | 0 |
| From comparing the two computers | 0 | 10 | 7 |
| The bug analyzer: a leak, a value never read | 28 | 28 | 28 |
| An error of our own reading | 3 | 3 | 3 |
| **All** | **67** | **41** | **38** |

**How many are real.** We read the code behind every report from comparing the two computers, and behind six
of the 36 about plain `char`:

- **The 28 from the bug analyzer are not about the move.** They are the same on every target, and 24 of them
  are in test or harness files. They may be real bugs of another kind; they say nothing about porting.
- **The 3 errors are ours.** One file of libexpat is written to be included by another, and read alone it
  does not compile.
- **Of the 10 about Windows:** six say a header does not exist there. One is wrong: the project guards that
  line with a setting. The other five are true as far as they go, and we could not tell by reading whether
  the project's Windows build compiles those files: two are fuzzing harnesses, one is a command-line tool
  the project itself says is not built on Windows, and two are sources of random numbers for other systems.
  Four say an address is kept in too small a type; the project chooses that type from sizes its own build
  measures, which our reading did not have.
- **Of the 7 about 32-bit Linux**, all in zip: a 64-bit place in a file is given to a function that takes 32
  bits. The project asks for the 64-bit function on Linux, in a way our stand-in headers do not show. We
  think these are not real, and did not prove it.
- **Of the six about plain `char`:** one may be real (rapidcsv prints a `char` as a number, which would be
  negative on x86 and positive on ARM above 127). The other five compare a character with ordinary letters
  or digits, where the sign does not matter.

**So on libraries it has not seen, we found one report that may be a real difference**, among the 23 we read
closely, and none we are sure of. Our own measure for this check is that 8 of 10 reports are real.

## What this changes

- **Our scores for these two steps were too high.** We had written about 7 for setting up a library and
  about 6 for the check before a build. On these ten, both are lower.
- **The cheapest gains are in setting up.** Links that point inside the project stop two libraries, the C90
  standard one, a standard given through a variable one. None is about the code.
- **For the check before a build, most of what it says is not about the move.** Reports from the bug
  analyzer are more than half of all reports to Windows and to 32-bit Linux. Keeping them apart from what
  differs between the two computers would change what a person reads first.

## What we don't know yet

- **Ten libraries, chosen by us.** We named them before measuring, but we know which libraries are well
  known. It is fairer than our own 29, not a random sample.
- **Whether a plan that is ready would build.** Nothing was built. The two that planned have not run.
- **Thirty of the 36 reports about plain `char`** were not read one by one.
- **The reports we call not real were judged by reading**, by one reader, once.
- **From now on these ten are not unseen.** Whatever we fix because of them is measured on them as "found
  since", as with our second set of known bugs. A fair measure after that needs new libraries again.
