# Portsmith

[![Tests](https://github.com/efarfan-dev/portsmith/actions/workflows/tests.yml/badge.svg)](https://github.com/efarfan-dev/portsmith/actions/workflows/tests.yml)

**Will your C or C++ code act the same on a different computer? Portsmith checks. If it won't, Portsmith helps you fix it and proves the fix worked.**

It runs on your own computer and opens in your browser.

![The New check page: upload a project and pick where it should run](docs/screenshots/new-check.webp)

## Why we built it

Code can pass every test on one machine and still give the wrong answer on another.

Here's a real example. In C, a plain `char` can hold negative numbers on a Windows or Intel machine, but not on an ARM Linux machine. So the same byte reads as -1 on one and 255 on the other. Nothing crashes. Nothing fails to build. The program is just quietly wrong.

Bugs like that are hard to spot by reading code. Portsmith is our way of catching them.

## How it works

You give Portsmith your project and tell it where you want it to run. Then it goes through seven steps:

| Step | What happens |
| --- | --- |
| 1. Inspect | You upload your code. Portsmith looks it over and turns away anything risky, like saved passwords. |
| 2. Baseline | It runs your project's own tests on the machine the code was made for and saves the results. Think of this as the answer key. |
| 3. Analyze | It reads your code, without running it, and looks for spots that would act differently on the other machine. |
| 4. Repair | An AI model (Codex or Claude) suggests a fix. |
| 5. Review | You see the fix line by line. Nothing changes unless you say yes, and you can undo it. |
| 6. Build | Your code is built on a real machine of the kind you're moving to. |
| 7. Verify | The same tests run there, and the results are compared with the answer key. |

You can also put two AI models on the same project and watch them side by side. Same answer key, same tests, so it's a fair comparison:

![Two models working on the same project side by side](docs/screenshots/side-by-side.webp)

And this is what a suggested fix looks like before you accept it:

![A suggested fix, shown line by line](docs/screenshots/reviewed-change.webp)

## Things we made sure it never does

- **It never runs your code on your own computer.** Building and testing happen on GitHub's machines, in a repository you pick. On your computer, Portsmith only reads the code.
- **It never changes your code without a yes from you.** Your uploaded files are never edited. Fixes go into a separate copy.
- **It never lets the AI mark its own homework.** The tests are locked in before any fix is suggested. If a "fix" tries to weaken the tests, Portsmith throws it out.
- **It never loses track of what happened.** Every step is saved with a fingerprint, and nothing gets overwritten.

## Where it's at

Portsmith works, but it's still a prototype.

- **Tested:** 100 automatic checks run every time the code changes, on Linux with Python 3.9 and 3.13.
- **Where it can check your code:** Linux (x64 and ARM64), macOS (Intel and Apple silicon) and Windows (x64 and ARM64). RISC-V Linux gets built but not run.
- **What you bring:** your own Codex or Claude sign-in for the Repair step, and your own GitHub account for Build and Verify.
- **Not a download yet:** for now you start it from the project folder. The steps are in [docs/DEVELOPING.md](docs/DEVELOPING.md).
- **No licence yet:** for now the code is here to read, not to reuse.

For the developers: it's Python, FastAPI and SQLite on the server; plain HTML, CSS and JavaScript in the browser, with no framework; clang and LLVM for reading code; and CMake, CTest and GitHub Actions for building and testing.
