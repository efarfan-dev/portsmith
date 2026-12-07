# The before-build check reads files it refused for a `##`

Branch `claude/pasted-probe-pieces`, from `main` on 6 December 2026. It follows
[The before-build check reads more files](read-more-files.md) and rests on
[The compiler sees only the project](only-these-folders.md).

## What we measured first

Before any build, a rule looks at each file's text and refuses a file that could make the compiler ask about
a file outside the project. A refused file is not read, and neither is any file that can open it.

We counted this on our 39 trial libraries: 1,765 files of source, 1,141 of them files the compiler starts
from. Text only; no compiler was started for the count.

- **31 files were refused, and they kept 340 of the 1,141 from being read at all.**
- 22 of the 31 tripped one of two rules that are rougher than they need to be:
  - a file with `##` anywhere and a word such as `__has_cpp_attribute` or `has_include` anywhere, because
    the two together *could* be `CAT(__has_, include)(<some file>)`;
  - a file with `##` anywhere and `_Pragma` anywhere, because the two together *could* be a pragma put
    together from pieces.
- None of the 22 does either. robin_hood.h has `#define ROBIN_HOOD(x) ROBIN_HOOD_PRIVATE_DEFINITION_##x()`
  and asks `__has_cpp_attribute`. span-lite has a macro that writes `#pragma GCC diagnostic` and an
  unrelated `##`.

## What changed

`##` joins whole names, and it can only join names that are written somewhere in the project's code. So
when no two or more names of the whole project, put end to end, spell `__has_include`, no `##` can make
one, however the macros are written and in whichever file they are.

The rule now asks that of the whole project, once:

- For a file probe, the words are `__has_include`, `__has_include_next` and `__has_embed`.
- For a pragma, they are `include_alias`, `__debug`, `_Pragma` and `__pragma`.
- When the project's names cannot spell any word of a group, a file is no longer refused for a `##` being
  near that group's words. When they can, the old rule stands, file by file, as it was.

What counts as a name: every name in the code. Not counted: the word after a line's `#` (`include`,
`define`), which no macro can reach, and what is in comments and strings.

Our reading of where a comment or a string ends can differ from Clang's, in ways we wrote down on
4 December. So every word of a string that runs over a line end, and of a comment that opens on a `#` line
or on a line with a quote in it, is counted as a name too. That can only count too many. A name written
with a `\u` number counts as any name. Clang's own `__USER_LABEL_PREFIX__`, which is `_` on a Mac, is
counted when the project names it or could paste its name together.

**Only with a Clang that keeps to its list of folders.** The new test is used where the check already
reads a name after `#include`: when this computer's Clang was shown to keep to the list. There a name
outside the list is not there for `__has_include` at all, whatever the text says. Without the list both
rules stand exactly as they were.

Every other rule of the include check is unchanged: a renamed `__has_include`, `__has_include_next`, a
pragma that loads a file, an absolute or climbing path.

## What it does on the real libraries

No build and no AI request was used.

**The rule alone, text only, all 39:**

| | Before | After |
| --- | --- | --- |
| Files refused by the include check | 31 | 22 |
| Files the compiler starts from that are not read at all because of it | 340 of 1,141 | 194 of 1,141 |

Five libraries are no longer held back by it at all: magic_enum (36 files), span-lite (4),
double-conversion (19), robin-hood-hashing (86) and argh (1).

Nine still are, and rightly by this rule. frozen, optional-lite, yyjson, Mustache, cxxopts and utf8.h use
`_` by itself as a name somewhere, often in a test framework they carry. With `_`, `has` and `include` all
written as names, `_##_##has##_##include` is possible, so the old rule stands. argparse has `__` as a name.
oniguruma has a file that is not UTF-8 and fmt one with a line splice our reader does not take, so nothing
is known of their names.

**The whole check with this computer's Clang, Linux x64 to ARM Linux, all 39:**

| | Before | After |
| --- | --- | --- |
| Files read to the end | 389 | 408 |
| Files read in part | 268 | 369 |
| Reports | 226 | 255 |
| Time for all 39 | 444 s | 573 s |

So 120 more files are read at all, most of them in part: they are C++ and stop at a system header of the
target that this computer does not have. That limit is the same as before, and it is now the main one.

**More read is not more right.** The 29 new reports are 21 in double-conversion, 6 in magic_enum, 1 in
span-lite and 1 in robin-hood-hashing. All 21 in double-conversion say a plain `char` is read as a number.
Two of magic_enum's are the library's own `#error` lines in files written to fail. We have not read the 29
one by one. On 6 December, of 23 reports of this check that we did read closely, one may have been real.

## 7 December: only names that can reach an `#if`

Branch `claude/names-an-if-can-reach`, from `main` on 7 December 2026.

The rule above counted every name in the project's code as something `##` could join. That is more than
can happen. **A file probe only works inside an `#if` or an `#elif`.** We asked this computer's Clang
(Apple Clang 21) with a text of our own: a probe pasted together inside an `#if` works, and the same one
in ordinary code is an error, "must be used within a preprocessing directive", and Clang does not look.

What an `#if` works out is made of the words on its own line and of the macros it names, and a macro is
made of the words on its `#define` line. So the names that can be pasted into a probe are the names on
`#if`, `#elif` and `#define` lines. The name of a variable in a test never takes part.

Three details:

- **A macro's own parameters are not its words.** In `#define FROZEN_THROW_OR_ABORT(_) std::abort()` the
  `_` stands for what the macro is handed. Only when the bracket touches the macro's name; with a space or
  a comment between, Clang reads `(_)` as the macro's text, and so do we.
- **A `#` line is read as Clang reads it.** It is one when only comments come before the `#`, and it runs
  on through a comment that ends on a later line.
- **Where our reading and Clang's can differ, every word still counts**: a string that runs over a line
  end, and a comment that opens after a quote, after a bracket and a `<` (where Clang may be reading a
  file's name), or on a `#` line that is none of the plain ones. An ordinary comment on a `#define` line
  does not. oniguruma.h has thirty lines like `#define ONIG_SYN_OP2_ESC_V_VTAB (1U<<13) /* \v as VTAB */`.

The pragma rule is as it was: a pragma's words can come from anywhere a macro is handed something, so for
it every name in the code still counts.

**What it does, text only, all 39:** files refused by the include check 22 to 18; files not read at all
because of it 194 to 188 of 1,141. optional-lite (6 files) is no longer held back.

That is a small gain, and less than we hoped. frozen, yyjson, Mustache, cxxopts and utf8.h now pass the
probe rule and are stopped by the pragma rule instead: each has a file with `_Pragma` and a `##`, and a
`_` somewhere in its code. argparse was stopped by the pragma rule already. For fmt and oniguruma nothing is
known of their names: fmt's gtest.h has `??(` in a string, which our reader takes for a trigraph (we wrote
"a line splice" above, which was wrong), and oniguruma has two files that are not UTF-8 and two with `??'`.

**The whole check with this computer's Clang, Linux x64 to ARM Linux, all 39:** files read to the end 408
before and after; read in part 369 to 375; reports 255 to 256; time for all 39, 573 s to 602 s. The one
new report is in optional-lite's test framework and says a plain `char` is read as a number. We have not
judged it.

Saved checks, recorded with `main` and with this branch on copies of the same two workspaces: 573 of 573
and 493 of 493 entries are the same.

**Two self-tests said the opposite and were rewritten.** They held that `int __has_; int include;` in
another file refuses a header with a `##`. That was the rule's first meaning, and it is the meaning this
change takes back. They now hold that names in ordinary code refuse nothing, and that the same two names
on `#define` lines do.

34 faults planted in the new code, one at a time, and all 34 now make a self-test fail. On the way, one
slipped until we added a self-test (a quote inside one comment made the next comment on the line count),
and two showed words in the rule that did nothing, which we took out.

## We tried to break it

35 faults planted in the new code, one at a time.

- 33 made a self-test fail at once.
- 1 slipped: "the last piece is not asked for", which lets `__has_` and `includ` count as spelling
  `__has_include`. We added a self-test for a spelling one letter short, planted it again and watched it
  fail.
- 1 changes nothing: it sets a first value that the next line works out again.

The older self-tests of this check pass unchanged, with the list switched on and off.

## How to run it

```
PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1 python -m unittest discover -s tests -p "test_pasted_names.py"
```

37 self-tests since 7 December, text only. They load on Python 3.9 and pass there too.

## What is proven and what is not

- Proven by self-tests: what counts as a name, what names can spell, both rules with and without the
  project's names, and that a probe or a pragma word that *is* pasted together is still refused.
- Proven on the real libraries: the counts above, on this computer, for one pair of targets.
- Saved checks: recorded with `main` and with this branch on copies of two saved workspaces, with
  `tests/saved_runs_compare.py`. 573 of 573 and 493 of 493 entries are the same. A saved check keeps the
  reading it was made with.
- **Not proven: that any of the newly read files holds a real fault**, or that a new report is right.
- **Not counted: names that come from the computer's own headers.** A header of the computer could hold a
  name we do not see. The list of folders is what guards that, which is why the new test is used only with
  it.
- **Not done:** the same narrowing for the pragma rule, which now stops six of the libraries. It would
  have to tell where a macro is handed something from where a function is called.
- **Not done:** the real limit that is left. Most C++ files are read in part, for want of the target's
  headers.
