# The before-build check reads more files

Branch `claude/read-more-files`, 4 December 2026, on top of `claude/compiler-sees-only-the-project`.

**Kept on one computer until 6 December 2026**, with the branch under it: see
[The compiler sees only the project](only-these-folders.md). It needs that branch, and says why below.

## What we measured first

Before any build, Portsmith reads a project's code. Before Clang is started, a rule looks at every
`#include`: nothing may make the compiler open a file outside the project. A file the rule refuses is not
read at all, and neither is any file that can include it.

We counted this on our 29 trial libraries, 672 source files in all. Nothing was built or run; the ZIPs were
read as text, and Clang read the files the rule let through.

- **295 of the 672 files were refused by that rule.** In pugixml it was 63 of 64, in cglm 53 of 54, in fmt
  45, in magic_enum 36, in argparse 35.
- Each library was refused because of one or two lines in a header that almost every file includes.
- Of the files that were read, the comparison of the two computers read 237 in full and 91 in part.

So on real libraries the first limit of this check is not what it looks for. It is how much it never sees.

## What changed

The rule is now more exact in three places. In each, the file can still name nothing outside the project.

**1. A name after `#include`.** pugixml.hpp ends with

```c
#define PUGIXML_SOURCE "pugixml.cpp"
#include PUGIXML_SOURCE
```

and yyjson.h and magic_enum.hpp have `#include SOME_HOOK`, a name that the person who builds the library
may define and the project never does. Both were refused as "computed" includes. A name is now let through
when the whole project shows what it can be:

- the project never defines it, so it can be no file at all; or
- every `#define` of it, anywhere in the project, is one quoted or bracketed file name, and each of those
  names passes the same rule as a file name written directly.

Anything else is refused as before: a name defined as another name, as two pieces, with arguments, with a
path from the root or one that climbs out; a name that is defined harmlessly in one file and otherwise in
another; a name that starts with an underscore, which is the compiler's own; and every name, when any file
of the project cannot be read for its definitions.

**2. A wrapper of the file probe.** fmt has `#define FMT_HAS_INCLUDE(x) __has_include(x)`. When that is the
only way the project defines the name, each use of it is read as a use of `__has_include`, with the same
rule for what it asks about. A wrapper handed on under another name, wrapped again, or asked about anything
but a written file name is refused.

**3. Spaces inside a probe.** `__has_include(<boost/lockfree/spsc_queue.hpp> )`, with a space before the
bracket closes, was refused. It is read as what it asks.

The second check behind this rule is unchanged: Clang is asked which files it opened, and a reading that
opened a file outside the project is thrown away.

## We tried to break it, and could

Before asking anyone else, we attacked the first version of this change ourselves, on 4 December.

- **A name in brackets put together from macros.** With `#define ROOT /etc`, a wrapper asked about
  `<ROOT/passwd>` asked Clang about `/etc/passwd`: reached through a macro, a name in brackets is pieces to
  Clang, and it replaces a piece that is a macro. That told a project whether a file was there. The rule now
  refuses a name in brackets when any piece of it is one of the project's macros, or one of the compiler's
  own names, wherever a macro is on the way to it.
- **A `#define` on a line we did not see.** Clang ends a line at `\r` alone, and reads a NUL as a space.
  Our reading of the project's definitions did neither, so a name defined after one of those counted as
  never defined. Lines are now ended as Clang ends them, and with a NUL in any file nothing is known.
- **A `#define` we still cannot see.** In C, `R"("` is the letter R and a short string. Our reading takes it
  for the start of a raw string and misses a `#define` inside. We did not fix this: reading text exactly
  as Clang does, in both languages and after errors, is more than this change.

That last one decided how the change is built. **The more lenient rule is used only when Clang keeps to its
list of folders.** Then a definition we miss can reach no file outside the project, whatever it says. A
Clang that cannot be told gets the rule `main` has, word for word, and reads what it read before.

## What it gives

Measured the same way, before and after:

| | Before | After |
| --- | --- | --- |
| Files refused before any reading, of 672 | 295 | 231 |
| Files the comparison reads in full | 237 | 293 |
| Things reported, all libraries | 132 | 159 |

All of the gain is pugixml: its 63 refused files are read now, 57 of them in full. **The 27 new reports
are all of one kind**, a plain `char` read as a number. We have not checked them one by one, and reports of
that kind are usually not bugs.

fmt, magic_enum, argparse, cglm and yyjson are still refused, each for another reason (below).

## How to check it

```sh
PYTHONPATH=src:tests PYTHONDONTWRITEBYTECODE=1 python -m unittest test_source_inspection
```

## What is proven

- 13 new self-tests of the rule, and 4 that run the real compiler: eleven small projects each try to reach
  a bait file through a name or a wrapper, on three targets, and none gets it. One project with the three
  harmless shapes is read. Without the list of folders, the harmless project is refused as on `main`, and
  so is every hostile one. The `#define` behind a raw string gets past the rule and reaches nothing.
- 21 faults planted one at a time; each made a self-test fail. Among them: the lenient rule used without
  the list of folders, a name in brackets built from macros let through, a NUL ignored, a line ended only
  at a line feed.
- The 29 libraries were measured again after these fixes: the numbers above are unchanged.
- Four older self-tests switch the rule off to test the second check alone. The rule takes one more
  argument now, so the stand-in they put in its place takes it too. They test what they tested.
- **With `main` of 6 December merged in**: full self-tests 1592, OK (4 skipped). ruff, black, and mypy for
  Linux and for a Mac are clean. The saved checks read the same: all 573 entries of a real workspace's 95
  checks. The changed self-tests also pass on Python 3.9.
- **One conflict was settled by hand in that merge.** `main` had made the reading of comments faster, in
  the lines this branch had moved into a function of their own. The function now has the faster lines. The
  self-tests that time a 2 MB file and the ones of this note both pass on the result.

## What is not proven, and what is left

- **Nobody else has tried to break it.** We found three ways ourselves in one night, which says there may
  be more. With the list of folders on, a way past this rule reaches no outside file; we ask that it is
  reviewed as a security change all the same.
- **An experiment, not part of this change.** With the list on and the include check refusing nothing at
  all, 384 of the 672 files are read in full and 620 at least in part; things reported go from 132 to 280,
  and the reading takes three times as long. cglm goes from 1 file read in full to 54, pugixml to 57,
  yyjson to 22, utf8.h to 12. Whether the include check may step back that far is the owner's decision:
  it would leave the list as the only guard against a project asking whether a file is there.
- **231 files are still refused.** The reasons, by how many files each costs:
  - a test framework shipped inside the project (doctest, Google Test) that builds `_Pragma` or
    `__has_include` with token pasting: argparse, magic_enum, fmt;
  - a header whose `../` include names a file that is not there (cglm: 53 files);
  - a file that uses both `##` and `__has_include`, which the rule cannot tell from a probe glued together
    (magic_enum, frozen, utf8.h, yyjson).
  These need a different answer than a more exact rule, and we have not designed it.
- **91 files are read only in part**, mostly for a header the build writes (`config.h`), a library the
  project uses (`benchmark/benchmark.h`), or a gap in our stand-in system headers. Not touched here.
- The numbers are from our own 29 libraries, which we used to build Portsmith.
