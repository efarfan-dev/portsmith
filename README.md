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

### What it contacts on the internet

Only what you connect, plus two small extras:

- **GitHub and the AI model you sign in to**, when you start a build or ask for a fix. Nothing is sent before you approve it.
- **The weather in the chat.** When you open the chat, Portsmith asks a public service which city your connection is in, then asks [open-meteo.com](https://open-meteo.com) for that city's weather. Nothing about you or your code is sent. To turn it off, start Portsmith with `PORTSMITH_WEATHER=off`.
- **A package tool's documentation, only when you ask.** For a project that uses Conan or vcpkg, the "Get official documentation" button on a saved project's page fetches a few pages from that tool's own site ([docs.conan.io](https://docs.conan.io) or [learn.microsoft.com](https://learn.microsoft.com)). Nothing about you or your code is sent, and nothing is installed.

### What a check costs

Portsmith itself costs nothing. A check uses two things that are yours:

- **AI requests**, on your own Codex or Claude sign-in. Most checks use one: the request that asks for a fix. Each time you send a fix back for changes it uses one more, up to five in all.
- **GitHub build minutes**, on your own GitHub account. Most checks use two builds: one on the machine the code was made for, and one on the machine you are moving to. GitHub counts a build in whole minutes, counts a Windows minute as two, and a macOS minute as ten.

We measured this on the 27 finished checks of the two examples saved on our own computers: one AI request and two builds for most of them, and 47 seconds for a typical build (the longest took under three minutes). A bigger project takes longer to build.

## Try it with the built-in examples

Portsmith comes with two small projects. Each one has a bug planted in it on purpose, so you can watch a whole check from start to finish without bringing your own code.

| Example | What it is | What Portsmith catches |
| --- | --- | --- |
| **Thermal Drift** | A C++ program that reads temperature sensors | A temperature change is read through a plain `char`. On ARM Linux, a drop of one degree comes out as a rise of 255. |
| **Shopping Total** | A C checkout program, written in Spanish | The same kind of bug, in how the receipt lines are put in order. It also shows how you can read Spanish code in English. |

Both are on the New check page, under "Start here". Their source is in `examples/`, as ordinary projects you can open and edit.

## The checks run by themselves

Every time code is sent to GitHub, more than 400 checks run automatically, on two versions of Linux and two versions of Python. Nobody has to type anything. The badge at the top of this page shows the latest result.

They cover the things that protect people: what uploads get turned away, that reading your code can't be tricked into reading other files, what a suggested fix is allowed to change, what the server refuses, and a brand-new user's first launch. They also play a whole check from upload to finished download, with a stand-in for the AI model and a stand-in for GitHub, so every step is tested without contacting anyone. And they open every page in a hidden browser at three window sizes and look for anything cut off, overlapping or off the page.

Together they run about two thirds of Portsmith's Python code (66% when we last measured, up from 49%). What they don't reach is mostly the sign-in steps, the launcher and parts of the older screens. The run on GitHub prints the figure every time.

Want to run them on your own computer before you send anything? That's optional, and it takes about a minute:

```sh
python3 mission_control.py test
```

## Where it's at

Portsmith works, but it's still a prototype.

- **Tested:** more than 400 checks run by themselves every time the code changes. More on that just above.
- **Tried on real code:** seven small open-source libraries, exactly as their authors publish them, each built and tested on a second machine. Five behave the same there (ARM Linux for three, Windows for two). On the sixth, the sanitizer we build with stops inside the library's own test code; with it off, 991 of its 992 tests pass, and the one that fails is our doing. On the seventh, mio, the same test passes on Linux and is stopped on Windows, where the library reads a value it never set: a real fault, found with nothing configured by hand. A model then proposed a one-line fix, and with it the test passes on Windows and on Linux. We also asked two AI models, Codex and Claude, about two real build failures. Two more libraries, cglm and cxxopts, were built on both machines after a new build helper: cglm behaves the same on ARM Linux. cxxopts passes all ten of its tests on both; Portsmith first reported it as different because of a timing CMake prints, which it now leaves out. Of nineteen libraries we tried, Portsmith can plan nine as published; each of the others needs something it does not read yet. What worked and what did not is in [docs/real-projects.md](docs/real-projects.md); what Clang's analysis found in nineteen libraries is in [docs/clang-analysis.md](docs/clang-analysis.md).
- **What kind of project:** a CMake project whose tests are registered with CTest, up to 2,000 files and 4 MB. It can be a program, or a library whose tests run through one test program or several. A run checks up to ten of its tests.
- **Where it can check your code:** Linux (x64 and ARM64), macOS (Intel and Apple silicon) and Windows (x64 and ARM64). RISC-V Linux is analysis only: Portsmith finds and compiles a fix, but has no machine to run the tests on.
- **What you bring:** your own Codex or Claude sign-in for the Repair step, and your own GitHub account for Build and Verify.
- **Install:** one command, run from a copy of this project: `sh install/install.sh` on macOS and Linux, `install\install.ps1` on Windows. It is not on PyPI or a download page yet. A run on GitHub installs it from a clean start on Ubuntu, macOS and Windows, and all three pass. Portsmith itself runs on macOS and Linux; on a Windows computer it installs and starts, but it is not usable there yet. The steps are in [For developers](#for-developers), below.
- **Licence:** MIT. You may use, change and share Portsmith; the terms are in [LICENSE](LICENSE). The fonts that come with it keep their own licence, which sits beside the font files.

For the developers: it's Python, FastAPI and SQLite on the server; plain HTML, CSS and JavaScript in the browser, with no framework; clang and LLVM for reading code; and CMake, CTest and GitHub Actions for building and testing.

## What's in the project

| Folder or file | What it is |
| --- | --- |
| `src/mission_control_next/` | The app: the backend, the browser screens in `frontend/`, and the look in `frontend/look/` |
| `examples/` | The two built-in example projects and the script that packs them |
| `design-previews/` | An optional relay with extras for working on the look |
| `tests/` | Developer checks. Not shipped to users |
| `docs/screenshots/` | The pictures used on this page |
| `mission_control.py` | Install, start, stop, `dev` and `test` |
| `pyproject.toml` | Version, dependencies and which files are packaged |

The [Portsmith code map](docs/where-things-are.md) explains what each file does and where to start a change.

## For developers

Everything below is for people working on Portsmith's own code.

### Install it

You need Python 3.9 or newer and a copy of this project. In a terminal, in the project folder:

```sh
sh install/install.sh
```

On Windows, in PowerShell:

```powershell
powershell -ExecutionPolicy Bypass -File install\install.ps1
```

It puts Portsmith and its pinned packages in an environment of its own, never in your system Python, and writes one command, `portsmith`. It needs internet access to download those packages.

On a Mac it also puts **Portsmith** in the Applications folder inside your home folder, and on Linux in your applications menu. Opening it does what the `portsmith` command does: it starts Portsmith and opens it in your browser. It is written on your own computer, so macOS does not warn about where it came from. Portsmith keeps running after you close the page; `portsmith stop` stops it.

| To… | macOS and Linux | Windows |
| --- | --- | --- |
| Start it and open it in your browser | open Portsmith from Applications or the menu, or `~/.local/bin/portsmith` | `& "$env:LOCALAPPDATA\Programs\Portsmith\portsmith.cmd"` |
| Stop it | `~/.local/bin/portsmith stop` | the same, with `stop` after it |
| Remove it | `sh install/uninstall.sh` | `powershell -ExecutionPolicy Bypass -File install\uninstall.ps1` |

If `~/.local/bin` is on your PATH, `portsmith` alone is enough; the install tells you if it isn't. Portsmith opens at http://127.0.0.1:8765/, and `portsmith start --port 9000` picks another port.

- **What you bring.** At the end, the install says which of these it found: Clang, which reads your code before anything is built; the GitHub CLI, which signs you in to GitHub to build and test on real machines; and Codex or Claude Code, the AI sign-in for the Repair step. Portsmith starts without any of them; a missing one only turns off its own step. The install never installs them and signs in to nothing. To ask again later: `python3 install/portsmith_setup.py check`.
- **Where your checks are kept.** In your own user folder: `~/Library/Application Support/Mission Control Next` on macOS, `~/.local/share/mission-control-next` on Linux, `%LOCALAPPDATA%\Mission Control Next` on Windows. Saved checks are in `projects` inside it (or in `~/.mission-control-next`, if an older copy of Portsmith made that folder). The environment sits in the same folder, under `environment`; `python3 mission_control.py install` uses that one too.
- **Upgrading.** Get the new source and run the install again. It replaces Portsmith in the environment and touches nothing else, so your saved checks stay as they are. Stop Portsmith first: the install refuses while it runs.
- **Uninstalling** removes the `portsmith` command, the environment, the install's own record, and any folder the install made that is now empty. Your checks, settings and sign-ins stay; delete the folder yourself if you want them gone.
- **What we have tried.** On a Mac, from scratch, with Python 3.9 and 3.13: install, start, every page, font and example served from the installed copy, an install refused while it runs, an upgrade over a saved check, and uninstall. The script that does all of that is `install/try_install.py`. Linux and Windows are not tried yet: `.github/workflows/install.yml` runs the same script on Ubuntu, macOS and Windows when someone starts it by hand from the Actions tab, and a shorter version of it when an install work branch is pushed.

### Start it from source

You need Python 3.9 or newer. In a terminal, in the project folder:

```sh
python3 mission_control.py install
python3 mission_control.py dev
```

Then open **http://127.0.0.1:8766/**. On Windows use `py -3` in place of `python3`.

- `install` sets up Portsmith's own Python environment. Run it once, and again after an update. It needs internet access.
- `dev` runs **the files in the project folder**. Change a page or a style, refresh the browser, and you see it. A change to Python code needs a restart: press Ctrl+C, then run `dev` again.
- `python3 mission_control.py` with no word after it starts the *installed copy* at http://127.0.0.1:8765/. That copy does not show your edits until you run `install` again. Use it to run Portsmith, not to work on it.

Your project list starts empty. Projects and sign-ins are saved in your own user folder (on macOS, `~/Library/Application Support/Mission Control Next`), never in the project folder.

### Where to change things

A map for anyone editing Portsmith: find what you want to change on the left, and the file to edit is on the right.

Every path below is inside `src/mission_control_next/`. These are the only copies to edit.

| To change… | Edit this |
| --- | --- |
| The upload page (New check) | `frontend/new-check/index.html` for the words, `frontend/new-check/setup.js` for what it does, `frontend/styles/setup.css` for its look |
| The side navigation and the P logo | `frontend/shared/app-shell.js` builds the navigation. The logo images are `frontend/images/portsmith-mark.png` and `frontend/images/portsmith-wordmark.png`. Look: `frontend/styles/console-shell.css` |
| The project list | `frontend/projects/projects.html`, `frontend/projects/projects.js`, `frontend/projects/library-rows.js`. Look: `frontend/styles/projects.css` |
| The Workbench (a run) | `frontend/workbench/journey.html` and `frontend/workbench/journey-page.js`. Look: `frontend/styles/journey.css` and `frontend/styles/mission-console.css` |
| The terminal | `frontend/workbench/terminal.js`. Look: `frontend/styles/terminal.css` |
| Colours, glass, buttons, the overall look | `frontend/look/upgrades.css` (see "The look" below). Older shared styles: `frontend/styles/style.css`. Fonts: `frontend/fonts/fonts.css` |
| The backend | `web_api/server.py` registers routes, `web_api/reads.py` handles reads, `web_api/actions.py` lists actions, `web_api/requests.py` validates input, and `web_api/answers.py` shapes responses. `application/` exposes the shared operations, `workflow/guided/journey.py` runs a check step by step, and `startup/launcher.py` starts the server |
| Settings and sign-ins | `frontend/settings/settings.html`, `frontend/settings/settings.js`, and `ai/` |

The two built-in examples are outside `src`, as ordinary projects you can open and edit:

| Example | Edit this |
| --- | --- |
| Shopping Total (C, Spanish source) | `examples/shopping-total/` |
| Thermal Drift (C++) | `examples/thermal-drift-cpp/` |

After editing an example, run `python3 examples/build_examples.py`. It rebuilds the two ZIP files the app offers under **Try an example** (`src/mission_control_next/frontend/examples/`).

### The look

Portsmith's look (the glass panels, the star field, the 3D chip, the one button style) is part of the app. Every page loads it, and it lives in one folder:

| File | What it is |
| --- | --- |
| `src/mission_control_next/frontend/look/upgrades.css` | The look itself. A rule here wins over the app's older style files, and later rules win over earlier ones |
| `src/mission_control_next/frontend/look/upgrades.js` | Page adjustments the styles cannot do alone. Some headings are replaced here: the upload page reads "Load project" |
| `src/mission_control_next/frontend/look/cpu3d.js`, `chat3d.js`, `space.js`, `matrix.js` | The 3D chip, the chat scene, the star field and the title lettering |

If a style change in `frontend/styles/` does not show, a rule in `look/upgrades.css` is overriding it: change it there. The older style files are being merged into the look, so `look/` is the place to start for anything visual.

`design-previews/` holds an optional relay with a few extras for working on the look (pages reload when a look file changes, and saved earlier states of a run can be replayed). You do not need it to run or change the app. See its README.
