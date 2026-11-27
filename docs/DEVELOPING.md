# Working on Portsmith

How to start Portsmith from its source, where to change things, and how to check your work. For what Portsmith is, see the [README](../README.md).

## Start it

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

## Where to change things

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
| The backend | `api.py` is the server. `api_reads.py` has one short function per address a page asks for, `api_actions.py` lists the actions a page may send, `api_requests.py` says what each request must look like, and `api_answers.py` words the answers and errors. `application.py` lists what the app can do, `workflow/journey.py` runs a check step by step, `launcher.py` starts the server |
| Settings and sign-ins | `frontend/settings/settings.html`, `frontend/settings/settings.js`, and `providers/` |

The two built-in examples are outside `src`, as ordinary projects you can open and edit:

| Example | Edit this |
| --- | --- |
| Shopping Total (C, Spanish source) | `examples/shopping-total/` |
| Thermal Drift (C++) | `examples/thermal-drift-cpp/` |

After editing an example, run `python3 examples/build_examples.py`. It rebuilds the two ZIP files the app offers under **Try an example** (`src/mission_control_next/frontend/examples/`).

## The look

Portsmith's look (the glass panels, the star field, the 3D chip, the one button style) is part of the app. Every page loads it, and it lives in one folder:

| File | What it is |
| --- | --- |
| `src/mission_control_next/frontend/look/upgrades.css` | The look itself. A rule here wins over the app's older style files, and later rules win over earlier ones |
| `src/mission_control_next/frontend/look/upgrades.js` | Page adjustments the styles cannot do alone. Some headings are replaced here: the upload page reads "Load project" |
| `src/mission_control_next/frontend/look/cpu3d.js`, `chat3d.js`, `space.js`, `matrix.js` | The 3D chip, the chat scene, the star field and the title lettering |

If a style change in `frontend/styles/` does not show, a rule in `look/upgrades.css` is overriding it: change it there. The older style files are being merged into the look, so `look/` is the place to start for anything visual.

`design-previews/` holds an optional relay with a few extras for working on the look (pages reload when a look file changes, and saved earlier states of a run can be replayed). You do not need it to run or change the app. See its README.

## What is in the project folder

| Folder or file | What it is |
| --- | --- |
| `src/mission_control_next/` | The app: the backend, the browser screens in `frontend/`, and the look in `frontend/look/` |
| `examples/` | The two built-in example projects and the script that packs them |
| `design-previews/` | An optional relay with extras for working on the look |
| `tests/` | Developer checks. Not shipped to users |
| `docs/` | This guide, and the pictures used in the README |
| `mission_control.py` | Install, start, stop, `dev` and `test` |
| `pyproject.toml` | Version, dependencies and which files are packaged |

## Check your work

```sh
python3 mission_control.py test
```

It runs every check in `tests/` in about a minute: what uploads are refused, that the source inspection cannot be made to read files outside a project, what a proposed repair may change in a build file, what the server refuses, and a new user's first launch. It also checks the Python itself: one layout (`black .`), no well-known mistakes (`ruff check .`), and long functions that only get shorter. Those two tools are optional; their checks are skipped if you do not have them. Run it before you hand a change to anyone. The same checks run by themselves on GitHub on every push (`.github/workflows/tests.yml`).
