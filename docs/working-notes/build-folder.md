# The build folder's name is not compared

Branch `claude/source-folder-one-place`, 5 December 2026, on top of [build helper v26](helper-v26.md).

## Why

The build helper works in a folder of its own on each machine. It puts the project's source there and builds
it there. The folder has a different name on each system:

| System | Folder |
| --- | --- |
| Linux | `/tmp/mission-control-project` |
| macOS | `/private/tmp/mission-control-project` |
| Windows | `C:\mission-control-project` |

Many test programs print the full name of their own source file with each result. cJSON's do:

```
/tmp/mission-control-project/source/tests/parse_examples.c:283:file_test1_should_be_parsed_and_printed:PASS
C:\mission-control-project\source\tests\parse_examples.c:283:file_test1_should_be_parsed_and_printed:PASS
```

The first line is from Linux and the second from Windows. They say the same thing about the code. What
differs is where we put it.

On 4 December 2026 we checked cJSON from Linux x64 to Windows x64 with helper v26, and all 22 of its tests
ran and passed on Windows for the first time. The check still stopped, and said only "The target failed".
21 of the 22 tests counted as different, and lines like these were the only difference in what they printed.

That folder is ours. The project did not choose it, and someone who builds the project anywhere else gets
another one. A check should not stop for it, and a person should not be asked to accept 21 tests for it.

## What changed

**New results are made under comparison rules `our-build-folder-is-one-place-v7`.** They are v6 with one
thing more.

For a test that CTest ran, in each line it printed:

- how the build helper's folder is named is not compared;
- on Windows, a `\` in the file name that follows the folder is read as `/`.

Everything else is compared as before:

- the file name after the folder, part by part: another file, another folder inside ours, or an `.exe` at
  its end is a difference;
- the rest of the line: the line number, the test's name, its result;
- every other line, and how many lines there are;
- line endings, and how the test ended.

**Which folder.** Each run's request names the folder its machine worked in, and that is the folder read
past in that machine's output, and no other. On Windows a program may write it with either slash and with
the drive letter in either case. On Linux and macOS it is found only as it is written.

**What is not taken for it.**

- A folder whose name only begins like ours, such as `C:\mission-control-project2`.
- Another drive, or the folder's name in other capitals.
- A relative name. `tests\a.c` against `tests/a.c` follows no folder of ours and is still a difference.
- A word. Nothing is written in the folder's place before comparing, so a program that prints
  `{workspace}` on one machine does not match the real folder on the other.

**Where the file name ends.** At white space, and at a character no Windows file name can hold
(`: * ? " < > |`). So in `a.c:283:tests\x` only `a.c` is the name; the `\` after it is compared as printed.
A name with a space in it ends at the space. If a `\` follows the space, that line still counts as
different. That is the safe side, and we say so here.

**The result says so.** A check in which the folder's name differed is listed (`source_folder`), whether it
then matched or not, and the two folders are kept with the result (`folders`). In words:

> parse_examples and 20 more printed the name of the folder the build ran in, which is a different folder on
> each machine. That name was not compared.

The report's first line says in how many checks.

**The Checks view says why each check reads as it does.**

- A check that named the folder and matched is marked "Matched · folder name not compared", with a note.
- A check that named the folder and counts as different for another reason keeps its mark, and its note
  says the folder is not why.
- New with this change: a check whose only difference is the `.exe` on its own test program is marked "Only
  the .exe differs", with a note. Until now it said "Different" and gave no reason. The mark is shown only
  where the run itself recorded that the `.exe` is all that differs.

The full report of a check uses the same words.

**It works with the rules before it**, in the same check and in the same line: Google Test's times are
still left out, and what the original prints differently on its own second run is still set aside.

## What cJSON meets now

With the folder read past, one difference is left in the real cJSON run: the `.exe` on the test programs in
the list of tests. That is one kind of difference, and a person may already accept it. So the same run now
stops with "the list of tests differs only in the .exe that Windows adds", offers that, and finishes when a
person accepts.

## What stays as it was

- **A saved result reads as it did.** It names the rules it was made under, and under v6 and earlier the
  folder's name is a difference. The cJSON check of 4 December still says "The target failed".
- **A program that CTest did not run** is compared whole. The build helper compares such a program's output
  too, and it has no rule for this folder. Giving it one is a helper release.
- **An original from a capture kit** ran in a folder of its owner's, which we do not know. What it printed
  is compared as it is.
- **No helper release.** This comparison is made in the app. Every helper runs every check as before.
- **Two machines with the same folder**, such as Linux x64 and Linux ARM64: nothing changes for them.
- **A check saved before runs recorded the `.exe`** still says "Different" in the Checks view, as it did.

Four older self-tests named v6 as the rules new results are made under. They name v7 now, and hold v7 to
v6 word for word where no line names the folder.

## How to check it

```sh
PYTHONPATH=src:tests PYTHONDONTWRITEBYTECODE=1 python -m unittest test_build_folder test_google_test_times
```

Eight of these self-tests run the Checks view's own code with `node`, and are skipped where there is none.

## What is proven

- **One real run, and it finished.** On 5 December 2026 we checked cJSON from Linux x64 to Windows x64
  through this branch, with helper v26 (4 builds, no AI request).
  - As the day before: the clang-cl build stopped and we chose Microsoft's compiler; 3 tests could not start
    and we chose the build's libraries; then all 22 tests ran and passed.
  - This time no test counted as printing something different. All 22 were compared. 21 are listed as
    having named the folder, with the two folders: `/tmp/mission-control-project` and
    `C:/mission-control-project`.
  - The check stopped with one thing: "Every test passed on the target and printed the same as on the
    original; the list of tests differs only in the .exe that Windows adds to the project's own test
    programs". It offered that. We accepted.
  - It finished: "Only the .exe on test programs differs on Windows x64 · accepted". The result says:
    "parse_examples and 20 more printed the name of the folder the build ran in, which is a different folder
    on each machine. That name was not compared." It also says who chose the compiler, who chose the
    library folders, and who accepted the `.exe`.
  - **This is the first real check to finish after the choice of Microsoft's compiler (v25) or of the
    build's libraries (v26).**
  - In a browser, the Checks view shows parse_examples as "Only the .exe differs" with both notes, and the
    full report shows the same words.
- The cJSON check made an hour earlier under v6 reads as it did when we open it through this branch: its
  state, its runs and its plan are identical, and it still says "The target failed".

The rest ran on one computer with stand-ins.

- **A replay of the real cJSON run of 4 December.** We read its saved records again under v7. With the two
  folders its machines used, none of the 22 tests is different and 21 are listed as having named the folder.
  With no folders, with another drive, and with a shorter folder name, all 21 are still different.
- **45 new self-tests** (`tests/test_build_folder.py`). They try to get more read past than the folder:
  another file, another line number, another result, an `.exe`, another line ending, a slash more, a folder
  that only looks like ours, a folder on one machine only, a word in the folder's place, a `\` on Linux, a
  line more, a program CTest did not run, a folder we do not know, an earlier result. Five are whole checks
  with stand-in machines, from Linux x64 to Windows x64:
  - one differs only in that folder, matches, and says what was read past;
  - one with a wrong answer beside the folder still stops;
  - one made under v6 stops on the folder, as the real run did, and reads the same when opened again;
  - one is what cJSON met: the folder, and `.exe` on the test programs. It offers the `.exe`, a person
    accepts, and it finishes saying both;
  - the same under v6 offers nothing, as the real run did.

  Eight more run the Checks view's own code on those whole checks: what each row is marked and what its
  note says, for a check that matched, one with a wrong answer, one with only the `.exe`, one saved before
  the `.exe` was recorded, one with Google Test's times, and one whose output was not recorded. These are
  the first self-tests of any of the marks in that view.
- **62 faults planted, one at a time, 13 of them in the page's code. Each made at least one self-test
  fail.** Four slipped past at first: a longer folder name counted as ours on two Windows machines; a `\`
  after the colon was read as `/`; so was one after a quote; and the page marked the `.exe` in a check that
  had not recorded it. A self-test was added for each. One fault was mistyped and planted again.
- **Saved checks read the same.** `tests/saved_runs_compare.py` on a copy of a real workspace (95 checks):
  all 573 entries are identical under this branch and under `main` as it was before 4 December.

## What is not proven

- **One real run of one library.** cJSON, once.
- **"Matched · folder name not compared" on a real check.** In the real run every test that named the folder
  also had the `.exe`, so the view showed the other mark. That mark was seen only with stand-ins.
- **The `.exe` still needs a person each time.** cJSON took three choices by a person besides the usual
  approvals: the compiler, the library folders, the `.exe`.
- **The project's run history still heads that check "22/22 target checks passed on Windows x64"**, with no
  word that a difference was accepted. That page is older than this change, and we did not touch it.
- **macOS.** The rule is self-tested for its folder. No real run to or from a Mac has printed it.
- **A program that prints its folder in another form.** A short Windows name (`C:\MISSIO~1`), a network
  name, or a folder reached through a link would not be found, and the line would still count as different.
- **A test of path handling.** A library whose own work is to turn `\` into `/` could print a name under our
  folder wrongly on Windows, and the `\` would be read as `/`. We read past it only directly after our own
  folder, and the result lists each check concerned. cwalk, the path library among the trial libraries,
  matched before this change.
- The page self-tests run the view's code with `node`. The browser's own reading of a results file is
  played by a small stand-in there. Drawing the view is not self-tested.
