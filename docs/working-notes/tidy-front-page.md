# A shorter front page

Branch `claude/tidy-front-page`, from `main` at the launcher fix (3 December 2026).

The project's front page on GitHub showed 18 entries. Five of them did not have to be at the top, and are
now inside folders that were already there. The page shows 13: six folders and seven files.

## What moved

| Before | Now |
| --- | --- |
| `Install Portsmith.command`, `Install Portsmith.cmd`, `install.sh` | `install/start-here/` |
| `mission_control.py` | `install/mission_control.py` |
| `design-previews/` | `tests/design-previews/` |

Nothing was renamed, and no file's contents changed except where it names one of these paths.

## What a person downloading Portsmith sees

The same as before. The three files in `install/start-here/` are the one file a person opens in a
download. The download builder (`install/make_download.py`) puts the right one at the top of each ZIP,
beside the `install` folder it starts, the way it already puts `READ-FIRST.txt` there.

A copy of the project from GitHub is not a download. In it, run `sh install/install.sh` (Mac or Linux) or
`powershell -ExecutionPolicy Bypass -File install\install.ps1` (Windows): the files in
`install/start-here/` look for an `install` folder beside themselves, which only a download has.

## What a developer types now

```sh
python3 install/mission_control.py install
python3 install/mission_control.py dev
python3 install/mission_control.py test
```

The command is longer by `install/`. It finds the project from its own place, so it works from any folder.

## What is proven

- **The three installer ZIPs are the same.** We built them from `main` before the change and from this
  branch, and compared them file by file: the same 346, 347 and 347 files, the same names in the same
  order, the same permissions. One file differs, `install/portsmith_setup.py`, by two comment lines that
  name the moved paths.
- A fault planted in the builder (taking the file from the top, where it no longer is) makes six
  self-tests fail.
- `mission_control.py` finds `src`, `tests` and `pyproject.toml` from its new place.
- The self-tests, `ruff`, `black` and `mypy`: see the pull request for the counts from the run on this
  branch.

## What is not proven

- **No real install was run.** The install check on GitHub's machines (Windows, Mac and Linux, from the
  release ZIPs) was not started: it uses the owner's minutes. The ZIPs it would use are the same but for
  those two comment lines.
- `tests/design-previews/app_icon.py` and the preview relay were not run from their new place. Each finds
  the project by counting folders up from itself, and that count was changed by one.
- The ready-to-run apps (`install/build_bundle.py`) were not built. Nothing in them names the moved files.
- Earlier working notes and the changelog still name the old places, as a record of what was true then.
