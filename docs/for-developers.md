# Guide for developers

This page is for anyone who wants to work on Portsmith's own code. If you just want to use it, go to the [main page](../README.md).

**What it's made with:** Python, FastAPI and SQLite on the server; plain HTML, CSS and JavaScript in the browser, with no framework; clang and LLVM for reading code; and CMake, CTest and GitHub Actions for building and testing.

If you use an AI coding tool, have it read [AGENTS.md](../AGENTS.md) first.

## Start it from source

You need Python 3.9 or newer. In a terminal, in the project folder:

```sh
python3 install/mission_control.py install
python3 install/mission_control.py dev
```

Then open **http://127.0.0.1:8766/**. On Windows use `py -3` in place of `python3`.

- `install` sets up Portsmith's own Python environment. Run it once, and again after an update. It needs internet access.
- `dev` runs **the files in the project folder**. Change a page or a style, refresh the browser, and you see it. A change to Python code needs a restart: press Ctrl+C, then run `dev` again.
- `python3 install/mission_control.py` with no word after it starts the *installed copy* at http://127.0.0.1:8765/. That copy does not show your edits until you run `install` again. Use it to run Portsmith, not to work on it.

Your project list starts empty. Projects and sign-ins are saved in your own user folder (on macOS, `~/Library/Application Support/Mission Control Next`), never in the project folder.

## What's in the project

| Folder or file | What it is |
| --- | --- |
| `src/mission_control_next/` | The app: the backend, the browser screens in `frontend/`, and the look in `frontend/look/` |
| `examples/` | The two example projects we wrote and the script that packs them |
| `tests/design-previews/` | An optional relay with extras for working on the look |
| `tests/` | Developer checks. Not shipped to users |
| `docs/screenshots/` | The pictures used on this page |
| `install/mission_control.py` | Install, start, stop, `dev` and `test` |
| `install/start-here/` | The file a person opens in a download. The download builder puts it at the top of each ZIP |
| `pyproject.toml` | Version, dependencies and which files are packaged |

The [Portsmith code map](where-things-are.md) explains what each file does and where to start a change. The [working notes](working-notes/index.md) record earlier changes and how we checked them.

## Where to change things

A map for anyone editing Portsmith: find what you want to change on the left, and the file to edit is on the right.

Every path below is inside `src/mission_control_next/`. These are the only copies to edit.

| To change… | Edit this |
| --- | --- |
| The upload page (New check) | `frontend/new-check/index.html` for the words, `frontend/new-check/setup.js` for what it does, `frontend/styles/setup.css` for its look |
| The side navigation and the P logo | `frontend/shared/app-shell.js` builds the navigation. The logo images are `frontend/images/portsmith-mark.png` and `frontend/images/portsmith-wordmark.png`. Look: `frontend/styles/console-shell.css` |
| The desktop and browser tab icons | Change the colours or the glass in `tests/design-previews/app_icon.py` (outside `src`) and run it. It draws all of them, in `install/` and `frontend/images/` |
| The short opening | `frontend/look/opening.js` for what moves and when, `frontend/look/look-opening.css` for how it looks. The desktop app opens New check at `/#opening`, and each browser plays it once. Add `#intro` to the New check address to see it again |
| The project list | `frontend/projects/projects.html`, `frontend/projects/projects.js`, `frontend/projects/library-rows.js`. Look: `frontend/styles/projects.css` |
| The Workbench (a run) | `frontend/workbench/journey.html` and `frontend/workbench/journey-page.js`. Look: `frontend/styles/journey.css` and `frontend/styles/mission-console.css` |
| The terminal | `frontend/workbench/terminal.js`. Look: `frontend/styles/terminal.css` |
| Colours, glass, buttons, the overall look | The `frontend/look/look-….css` files (see "The look" below). Older shared styles: `frontend/styles/style.css`. Fonts: `frontend/fonts/fonts.css` |
| The backend | `web_api/server.py` registers routes, `web_api/reads.py` handles reads, `web_api/actions.py` lists actions, `web_api/requests.py` validates input, and `web_api/answers.py` shapes responses. `application/` exposes the shared operations, `workflow/guided/journey.py` runs a check step by step, and `startup/launcher.py` starts the server |
| Settings and sign-ins | `frontend/settings/settings.html`, `frontend/settings/settings.js`, and `ai/` |

The third built-in example, mio, is its authors' own ZIP, in `src/mission_control_next/frontend/examples/`. A self-test checks its fingerprint, so do not edit or repack it. The two examples we wrote are outside `src`, as ordinary projects you can open and edit:

| Example | Edit this |
| --- | --- |
| Shopping Total (C, Spanish source) | `examples/shopping-total/` |
| Thermal Drift (C++) | `examples/thermal-drift-cpp/` |

After editing an example, run `python3 examples/build_examples.py`. It rebuilds the two ZIP files the app offers under **Try an example** (`src/mission_control_next/frontend/examples/`).

## The look

Portsmith's look (the glass panels, the star field, the 3D chip, the one button style) is part of the app. Every page loads it, and it lives in one folder:

| File | What it is |
| --- | --- |
| `src/mission_control_next/frontend/look/upgrades.css` | Loads the look's style files, the ones named `look-….css`, in order. Their rules win over the app's older style files, and later ones win over earlier ones. The top of the file explains how |
| `src/mission_control_next/frontend/look/upgrades.js` | Page adjustments the styles cannot do alone. Some headings are replaced here: the upload page reads "Load project" |
| `src/mission_control_next/frontend/look/cpu3d.js`, `chat3d.js`, `space.js`, `matrix.js` | The 3D chip, the chat scene, the star field and the title lettering |
| `src/mission_control_next/frontend/look/pace.js` | The shared beat that moves all endless decoration together. A new endless CSS animation joins it by itself. If it shows that work is going on, make sure `decoration` in that file does not count it, or it will stop when nobody is there |

If a style change in `frontend/styles/` does not show, a rule in one of the `look/look-….css` files is overriding it: change it there. The older style files are being merged into the look, so `look/` is the place to start for anything visual.

`tests/design-previews/` holds an optional relay with a few extras for working on the look (pages reload when a look file changes, and saved earlier states of a run can be replayed). You do not need it to run or change the app. See its README.

## The checks run by themselves

Every time code is sent to GitHub, more than 500 checks run automatically, on two versions of Linux and two versions of Python. Nobody has to type anything. The badge at the top of this page shows the latest result.

They cover the things that protect people: what uploads get turned away, that reading your code can't be tricked into reading other files, what a suggested fix is allowed to change, what the server refuses, and a brand-new user's first launch. They also play a whole check from upload to finished download, with a stand-in for the AI model and a stand-in for GitHub, so every step is tested without contacting anyone. And they open every page in a hidden browser at three window sizes and look for anything cut off, overlapping or off the page.

Together they run about two thirds of Portsmith's Python code (66% when we last measured, up from 49%). What they don't reach is mostly the sign-in steps, the launcher and parts of the older screens. The run on GitHub prints the figure every time.

Want to run them on your own computer before you send anything? That's optional, and it takes about a minute:

```sh
python3 install/mission_control.py test
```

## What we tried on real code

seven small open-source libraries, exactly as their authors publish them, each built and tested on a second machine. Five behave the same there (ARM Linux for three, Windows for two). On the sixth, the sanitizer we build with stops inside the library's own test code; with it off, 991 of its 992 tests pass, and the one that fails is our doing. On the seventh, mio, the same test passes on Linux and is stopped on Windows, where the library reads a value it never set: a real fault, found with nothing configured by hand. A model then proposed a one-line fix, and with it the test passes on Windows and on Linux. We also asked two AI models, Codex and Claude, about two real build failures. Two more libraries, cglm and cxxopts, were built on both machines after a new build helper: cglm behaves the same on ARM Linux. cxxopts passes all ten of its tests on both; Portsmith first reported it as different because of a timing CMake prints, which it now leaves out. Of nineteen libraries we tried, Portsmith can plan thirteen as published. We have not built the four newest of those on real machines. Each of the other six needs something it does not read yet. What worked and what did not is in [docs/real-projects.md](real-projects.md); what Clang's analysis found in nineteen libraries is in [docs/clang-analysis.md](clang-analysis.md).
