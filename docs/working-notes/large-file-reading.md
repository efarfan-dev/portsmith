# Reading large files without slowing down

Branch `claude/large-file-reading`, from released 0.7.0. This work was written on 30 November and never
saved: it sat as unsaved edits in a work folder (`lanes/together`) while the rest of that folder reached
`main` another way. We found it on 3 December while cleaning up, and carried it over as it was.

## What was wrong

Since build helper v19 a file may be 2 MB and a project 4,000 files and 16 MB. Two pieces of our own
code took time that grew with the square of the size:

- **Reading a file's tokens** (`llvm_clang/translation_tokens.py`). At each place in the text it made
  a copy of the rest of the file before trying a pattern, and for each comment it decoded the file
  again from its start.
- **Finding the folders a project's includes are in** (`llvm_clang/local_analysis.py`,
  `_include_folders`). Each include was compared with every file's name.

Measured on one Mac, with ordinary code, on the released code and on this branch:

| One file of | Released 0.7.0 | This branch |
| --- | --- | --- |
| 256 KB | 0.5 s | 0.1 s |
| 512 KB | 2.0 s | 0.1 s |
| 1 MB | 7.9 s | 0.2 s |
| 2 MB | 68.8 s | 0.5 s |

The include folders of a project of 4,000 files and 16 MB took 86 seconds on the released code. On this
branch the same self-test, with three others, finishes in under 3 seconds.

## What changed

- Each pattern is tried at a place in the text, never on a copy of the rest of it. The patterns are the
  same ones, written once at the top of the file.
- A comment's place is counted on from the comment before it.
- The folders are looked up in a table made once from the project's file names.

Nothing else is different: the same tokens, the same refusals, the same folders.

## How to check it

```sh
PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1 python -m unittest tests.test_source_inspection
```

Four self-tests are new, in `LargeFiles` and beside the token tests: twice the text takes about twice as
long (six kinds of text at 2 MB), every include of the largest project is looked up, a letter written
as a code (`é`) is still one name, and a comment is found wherever it is when letters before it take
several bytes.

## What is proven

- On the released code the two timing self-tests fail: 19 to 82 seconds for each kind of text against a
  limit of 15, and 86 seconds for the includes against a limit of 30. With the change they pass.
- Old and new code were run side by side and gave the same result every time: the tokens and the include
  check on 19 real source files from `examples/` and `tests/` and on 20,000 made-up fragments (raw
  strings, comments, escapes, letters of several bytes, unfinished text that must be refused), and the
  include folders on our example projects and 400 made-up projects.

## What is not proven

- The timings are one run on one Mac.
- We did not trace every page that reads tokens, so we cannot say which ones were slow for a person.
- No real project with a 2 MB file was uploaded to see the difference in the app.
- The side-by-side comparison is a script we ran once, not a self-test.
