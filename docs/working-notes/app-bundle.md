# Ready-to-run Portsmith bundles

The Bundle workflow packages Portsmith with PyInstaller 6.22.3. It uses a
directory bundle and uploads a ZIP for each system as a private workflow
artifact. It has read-only repository permissions and does not create a
release. It is started by hand. While it was being made, a push to
`codex/app-bundle` also started it, as the results below say. The
**Release** workflow runs the same jobs on `main` and attaches the four ZIPs
they make to its draft. The installers in that draft have `Installer` in
their names, so no two downloads share one.

| System | ZIP | Open after extracting |
| --- | --- | --- |
| Apple silicon macOS | `Portsmith-macOS-AppleSilicon.zip` | `Portsmith.app` |
| Intel macOS | `Portsmith-macOS-Intel.zip` | `Portsmith.app` |
| Windows | `Portsmith-Windows.zip` | `Portsmith/Portsmith.exe` |
| Linux x86-64 | `Portsmith-Linux.zip` | `Portsmith/Portsmith` or `Portsmith/Portsmith.desktop` |

Apple menu > About This Mac shows "Chip: Apple" or "Processor: Intel".
The Mac jobs use `macos-latest` for Apple silicon and `macos-26-intel`
for Intel. [GitHub-hosted runner labels](https://docs.github.com/en/actions/reference/runners/github-hosted-runners#standard-github-hosted-runners-for--private-repositories)

Each ZIP has a `READ-FIRST.txt` for its system. Keep the Windows and Linux
program beside its `_internal` directory. The portable Linux entry names
`portsmith` and ships the matching `portsmith.png` beside the launcher. A file
manager resolves symbolic icon names through its desktop theme. The Linux
installer uses the managed PNG's absolute path for the menu entry. [Linux installation](desktop-app.md#after-installation) · [Desktop Entry icon field](https://specifications.freedesktop.org/desktop-entry/latest/recognized-keys.html)
The macOS ZIP preserves the app's links and executable permissions. The
bundled app uses the same data folder and workspace selection as the installed
app, including existing saved checks. It starts on loopback and opens its
page in the default browser.

Both Mac apps use a universal entry point for Finder. It checks the Mac's
chip before starting the architecture-specific Portsmith runtime. A wrong
download shows one sentence telling the user which variant to get. The
ZIP name comes from the runtime's Mach-O architecture. The packaged
Python and all supporting files remain in the app.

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

On Mac, the trial checks that the version in the app's `Info.plist`, which
Finder shows, is the one the running app reports.

On Mac, the trial also checks that its own entry accepts the host and
runs a copy of the opposite entry in diagnostic mode on real hardware.
The diagnostic checks the exact sentence and exit before Python starts.
On the local Apple silicon Mac, a two-second test of the Intel entry
also called the native modal alert and returned successfully from it.
This check used the native alert API and a timeout so it could run
unattended. [Apple's modal alert documentation](https://developer.apple.com/documentation/corefoundation/cfusernotificationdisplayalert(_:_:_:_:_:_:_:_:_:_:_:))

## Verification

**Two of six Bundle runs used.** Both were triggered by pushes to
`codex/app-bundle`.

- Push `333310c` passed on Apple silicon, Windows and Linux.
  [Bundle run 46350581210](https://github.com/efarfan-dev/portsmith/actions/runs/46350581210)
- Push `2887d1f` added Intel and passed all four jobs.
  [Bundle run 46354697589](https://github.com/efarfan-dev/portsmith/actions/runs/46354697589)

| System | Latest GitHub job | ZIP size in bytes | Private artifact |
| --- | --- | --- | --- |
| Apple silicon macOS | [Pass](https://github.com/efarfan-dev/portsmith/actions/runs/46354697589/job/141635965530) | 27,298,559 | [Portsmith-macOS-AppleSilicon](https://github.com/efarfan-dev/portsmith/actions/runs/46354697589/artifacts/15347741406) |
| Intel macOS | [Pass](https://github.com/efarfan-dev/portsmith/actions/runs/46354697589/job/141635965608) | 27,931,896 | [Portsmith-macOS-Intel](https://github.com/efarfan-dev/portsmith/actions/runs/46354697589/artifacts/15348510169) |
| Windows x64 | [Pass](https://github.com/efarfan-dev/portsmith/actions/runs/46354697589/job/141635965233) | 30,135,535 | [Portsmith-Windows](https://github.com/efarfan-dev/portsmith/actions/runs/46354697589/artifacts/15348026336) |
| Linux x86-64 | [Pass](https://github.com/efarfan-dev/portsmith/actions/runs/46354697589/job/141635965580) | 52,294,993 | [Portsmith-Linux](https://github.com/efarfan-dev/portsmith/actions/runs/46354697589/artifacts/15347587012) |

Each GitHub job verified seven helper fingerprints, opened 18 archived
helpers, matched 197 resources, and served all five pages. Both examples
finished in source-only mode with ZIP and PDF downloads. The replacement
app opened both saved checks. The downloaded archives passed ZIP integrity
checks, and the Windows executable declares the graphical subsystem.

Both Mac jobs confirmed that the wrong entry exits with status 78 before
starting Portsmith. The Apple silicon runner got “Download the Apple silicon
version of Portsmith for this Mac.” The Intel runner got “Download the Intel
version of Portsmith for this Mac.” The completed Intel ZIP gave the same
Apple silicon instruction when we tried it on the local Apple silicon Mac.
Both downloaded Mac apps passed code signature verification. Each has a
universal launcher and a runtime with the single architecture named on its ZIP.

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

Before the second push, all 559 self-tests passed. Ruff, Black, and mypy
for Linux and Darwin also passed. Planted faults in the filename, release
notes and architecture check were caught locally.

The GitHub runner trials suppress browser opening. Actual double-click launch
from Windows Explorer or a Linux file manager, download warnings on all
three systems, and optional tool discovery on a user's machine remain
unverified. The Mac bundles have ad hoc signatures. Older macOS and glibc
versions, real project builds, and AI sign-in and requests are outside
these results.
[PyInstaller platform details](https://pyinstaller.org/en/stable/usage.html)

The first manual dispatch on `codex/app-bundle` returned
`HTTP 404 Not Found` before creating a run. GitHub requires a manual workflow
file on the default branch, where this file is absent. That request used
zero of the six available runs. The push trigger remains in place. Every
push to `codex/app-bundle` starts a Bundle run, so the final results were
committed locally. The default branch and build helper are untouched.
The repository and artifacts remain private. No release was created.
[GitHub workflow dispatch requirements](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#workflow_dispatch)
