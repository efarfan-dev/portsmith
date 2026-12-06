# The compiler sees only the project

Branch `claude/compiler-sees-only-the-project`, from `main` on 4 December 2026.

**Kept on one computer until 6 December 2026.** The repository is public, and this note says how the
released app (0.7.0) can be asked a question it should not answer. The owner decided when the note and the
fix went up, and said so on 5 December.

## What we found

Before any build, Portsmith reads a project with this computer's own Clang. Two checks keep that reading
inside the project:

1. **The include check** reads the text first and refuses anything that could name a file outside.
2. **The opened-files check** asks Clang afterwards which files it opened, and throws the reading away if
   one was outside.

The first check has to agree with Clang about what is a comment, a string and a line. On 4 December we tried
to make them disagree, and could, in seven ways on `main`:

| What the source does | What Clang reads | What the include check reads |
| --- | --- | --- |
| `#error x /*` or `#warning x /*` | the rest of the line is the message; no comment opens | a comment opens, and hides the lines after it |
| a string or a character left open at the end of a line | it ends with the line | it runs on into the next lines |
| `__has_include(<a/*b>)` | a header named `a/*b` | a comment opens |
| `0'0'/*'` in C++ | the number `0'0`, then the character `'/*'` | the number `0'0'`, then a comment |
| `#define CHECK __has_include(<ROOT/x>)`, with `ROOT` a macro | `ROOT` is replaced when `CHECK` is used | the name `ROOT/x`, inside the project |

Behind each of these, a project can put `#if __has_include("/some/file")` and an `#error` under it.

**What that gives away: whether a file of that name is there. Never what is in it.** `__has_include` opens
nothing, so the opened-files check cannot see it. Every try to *read* an outside file the same way was
stopped by the opened-files check, as it is meant to be.

**The check of names used for translations gives away a little more.** It parses the project too, with only
the include check in front of it. A hidden `#include` of an outside file was parsed, and the answer said
which of the names the project used were declared in that file. It did not give the file's text or values.

Who can use this: someone who gets a person to check a project they wrote for the purpose. The answer is in
the result on that person's own computer. Nothing sends it back to whoever wrote the project. It goes where
the person sends the result: a report they share, or a repair request to a model, which lists the findings
and which the person sees before agreeing to it. We have not traced every other place such a line can reach.

## What changed

**Clang is told that nothing exists on the computer but the folders it is given.** It has a switch for
this, `-ivfsoverlay`, with a list of folders and no fall-through. The list is the project's temporary
folder and the header folders that reading uses. A name outside the list is not there: for `#include`, for
`__has_include`, for `#embed`, for a pragma. This does not depend on reading the text as Clang does.

Every reading gets the list: the syntax reading, the plain-char check, the bug check, the comparison of the
two computers, and the check of names used for translations.

Nothing was taken away. The include check and the opened-files check run as before, and nothing in them
changed.

Three details:

- **A folder is listed by the name Clang uses and by its real one.** On a Mac, `MacOSX.sdk` is a link. With
  only the real name on the list, `<stdio.h>` was not found. A self-test found that before anything else.
- **A file keeps the name the source gave it.** With the switch's usual setting, a file included as
  `contrib/crc32vx/../../zconf.h` was called `zconf.h` in every message, and two of 58 results read
  differently. We turned that setting off.
- **The list's own file is in a temporary folder.** A saved command shows `{only-these-folders}` in its
  place, so no path of this computer is saved.

**A Clang that cannot be told is used as before.** Each compiler is tried once, with two files of our own:
it must find the one on the list and must not find the one off it. If it does not, the switch is not used,
and the result says: "This computer's Clang could not be told that only the project's folders exist. Other
files are guarded by the include check and the check of which files were opened, as before." We expect Clang 14 and later to keep to the list; we
tried one, Apple Clang 21.

## How to check it

```sh
PYTHONPATH=src:tests PYTHONDONTWRITEBYTECODE=1 python -m unittest test_only_these_folders test_source_inspection
PYTHONPATH=src python tests/this_computer.py      # says whether this computer's Clang keeps to the list
```

## What is proven

Everything here ran on this Mac. Hostile source was written by us and read as text by Clang. Nothing was
built or run.

- **Each of the seven ways gave the answer on `main`, and none does now.** We wrote them down as self-tests
  before the fix: on `main` every one printed that the bait file was there.
- **21 new self-tests** (`tests/test_only_these_folders.py`). The ones with the real compiler switch the
  include check off, and the opened-files check too, so only the list stands between a source and the bait:
  - 8 sources that ask whether the bait is there, as C and as C++, for three targets: none learns it.
  - 12 sources that try to read it, the same way: none does.
  - With the list off as well, the same sources do reach it. So these self-tests can fail.
  - The check of names: a hidden include does not tell which names the file has, and a hidden question is
    answered no.
- **Honest code reads the same.** We read our 29 trial libraries for two targets, with `main` and with this
  branch: all 58 results are the same byte for byte, once the switch itself is taken out of the saved
  commands. It took 380 seconds where `main` took 376. A small project and the two bundled examples are
  compared the same way in a self-test, for three targets.
- **23 faults planted, one at a time. Each made at least one self-test fail.** One slipped past at first: with
  the project left off the list, the self-tests of the check of names skipped themselves, because they asked
  the broken check whether it was available. They ask without the list now.
- **Four older self-tests switch the list off.** They prove the opened-files check alone, by switching the
  include check off and watching it throw a reading away. With the list on, Clang never opens the file and
  there is nothing to throw away: two of them failed, and two would have passed without testing anything.
  Their assertions are unchanged. A fault planted in the opened-files check still makes one of them fail.
- The full self-tests found one thing more: `analyze` had grown past the longest function we allow. Two
  pieces of it are functions of their own now.
- **With `main` of 6 December merged in** (build helper v30): full self-tests 1575, OK (4 skipped). ruff,
  black, and mypy for Linux and for a Mac are clean. The saved checks read the same: all 573 entries of a
  real workspace's 95 checks. The changed self-tests also pass on Python 3.9.

## What is not proven

- **Only this Mac** (Apple Clang 21). The self-tests run the real compiler, so GitHub's Linux machines will
  try it when the branch is pushed. Nothing here ran on Windows. There the list holds folders such as
  `C:\Program Files\...`; if Clang on Windows does not keep to such a list, the trial says so and the app
  works as it does today.
- **The RISC-V reading**, which also compiles an object on Linux, has the switch and was not run.
- **The include check still has the seven gaps.** They matter only where Clang cannot be told. Closing
  them means reading text exactly as Clang does, also after an error, and we did not start on that.
- **Other compilers' rules.** We tried what we could think of in one night. Nobody else has tried.
- The check of names uses a library (libclang), and the trial asks the `clang` program. They come together,
  but if they ever differ and the library does not know the switch, that check stops and says it could not
  parse; it does not read on without the list.
