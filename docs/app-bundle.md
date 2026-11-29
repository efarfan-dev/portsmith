# Ready-to-run Portsmith bundles

The Bundle workflow packages Portsmith with PyInstaller 6.22.3. It uses a
directory bundle and uploads a ZIP for each system as a private workflow
artifact. It runs by manual dispatch and has read-only repository
permissions. The workflow does not create a release.

| System | Open after extracting the ZIP |
| --- | --- |
| Apple silicon macOS | `Portsmith.app` |
| Windows | `Portsmith/Portsmith.exe` |
| Linux x86-64 | `Portsmith/Portsmith` or `Portsmith/Portsmith.desktop` |

Each ZIP has a `READ-FIRST.txt` for its system. Keep the Windows and Linux
program beside its `_internal` directory. Linux includes Portsmith's PNG
beside the launcher. Its portable desktop entry uses a desktop theme icon.
The macOS ZIP preserves the app's links and executable permissions. The
bundled app uses the same data folder and workspace selection as the installed
app, including existing saved checks. It starts on loopback and opens its
page in the default browser.

## Build and verify on the host

Use the host's Python 3.13 in a disposable packaging environment.

```sh
python -m pip install PyInstaller==6.22.3 .
python install/build_bundle.py build --bundle bundle --work bundle-work
python install/try_bundle.py --bundle bundle
python install/build_bundle.py zip --bundle bundle --output-dir bundle-download
```

The trial uses a short PATH and a throwaway home. It starts the packed copy
from a path with spaces, checks every shipped resource byte for byte, and
requests all five pages and public frontend files over loopback. The packed
program verifies the seven current helper fingerprints and reads all 18
archived helpers. It takes both examples through the source-only path to
a source ZIP and PDF, saves the checks, replaces the app, and opens both
saved checks again. The trial checks that the bundle's file contents and
permissions are unchanged. The examples use neither outside builds nor
model requests.

## Verification

| System | GitHub machine | Run address | ZIP size |
| --- | --- | --- | --- |
| Apple silicon macOS | No run | None | 26,158,994 bytes from the local build |
| Windows | No run | None | No ZIP |
| Linux x86-64 | No run | None | No ZIP |

The local Apple silicon bundle passed the trial both before zipping and
after extracting into a folder with spaces. It served 197 matching resources
and all five pages. Two graphical launch requests opened the same loopback
URL twice through a stand-in browser with the same server identity. The
Linux desktop entry also parsed and launched a stand-in beside it on macOS
with GLib. That check covered paths with spaces.

Five self-tests caught planted faults in the frozen subprocess command,
short PATH, source-only analysis, kit resource list, and ZIP link checks.
A comparison against the parent branch matched all 69 saved-run fingerprints
across six stand-in workspaces.

All 558 self-tests passed. Ruff, Black, and mypy for Linux and Darwin also passed.

Windows and Linux still need native bundle verification, including their
graphical launch and optional tool paths. The macOS bundle has an ad hoc
signature. Gatekeeper on an internet-downloaded copy, the installer warning
flows, and actual third-party sign-in and build work are outside the local
verification. Linux compatibility with older glibc versions is also unproven.
[PyInstaller platform details](https://pyinstaller.org/en/stable/usage.html)

The implementation was pushed as `2d8fde3` on `codex/app-bundle`. GitHub
could read `.github/workflows/bundle.yml` on that branch, but rejected the
single dispatch request with `HTTP 404 Not Found`. GitHub requires a manual
workflow file on the default branch, where this file is absent. The branch
has no workflow runs. **Zero of six Bundle runs started.** The dispatch
stopped before creating a run address or reaching any of the three runners.
The default branch and the build helper are untouched. Nothing was
published or made public.
[GitHub workflow dispatch requirements](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#workflow_dispatch)
