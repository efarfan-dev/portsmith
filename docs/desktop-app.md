# Portsmith desktop launch

The one-command installer now adds a per-user **Portsmith** Start menu shortcut
on Windows. It uses a hidden Windows PowerShell launcher to start the installed
Python environment. The shortcut, its launcher, and its icon are recorded by
path and digest. Install and uninstall leave a replaced shortcut alone. The
icon is a 256 × 256 PNG-backed ICO derived from `portsmith-mark.png` with macOS
`sips` and Python's standard library. The installer copies it as a bundled file.
[Windows shortcut fields](https://learn.microsoft.com/en-us/troubleshoot/windows-client/admin-development/create-desktop-shortcut-with-wsh) · [PowerShell window styles](https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.core/about/about_powershell_exe?view=powershell-5.1)

All three entries use the installed launcher. A second click opens the workspace's
already-running server, including when the server is on a different port. The
entry shows a plain repair message if the Python environment cannot start.
The Linux menu entry quotes paths according to the desktop entry format.
[Desktop Entry command format](https://specifications.freedesktop.org/desktop-entry/latest/exec-variables.html)

## Make the download

From a Git checkout, run the following command. It packages the committed
source, examples, and installers in `portsmith-<version>.zip`. The archive
uses fixed metadata and includes only the distribution paths. Workspaces,
credentials, and untracked changes stay outside it. Two exports of the same
source produced byte-identical 386-file ZIPs.

```sh
python3 install/make_download.py --output-dir /path/to/downloads
```

## Verification

The installer self-tests use stand-ins for environment preparation, Windows
shortcut operations, and missing-Python alerts. They check the commands,
paths, icon, install record, cleanup, and preservation of a replaced shortcut.
Deleting each platform's expected launch setting caused its corresponding
self-test to fail. Other planted faults covered losing the visible error,
removing a replaced shortcut, missing the running server, and including a
credential file. All eight planted faults caused the selected self-test to fail.

We also ran the macOS bundle's launcher and the Linux entry's shell command
on macOS with a scratch copy of Portsmith and existing dependencies. Each
served all five pages on loopback, reused the original process on a second
launch, and was removed by uninstall. We started no browser during that check.
The saved-run comparison also matched all 69 fingerprints across six stand-in
workspaces against `main`.

`install/try_install.py` and `install/verify_install.py` now check the desktop
entry on each runner, start the installed copy through its launch command,
check reuse, and verify removal. **Nothing has been tried on a real Windows
or Linux machine.** The owner can run the Install workflow for that proof.
We did not start that workflow, run any real build or AI request, or publish
the download.

All 544 repository self-tests passed. The 30 installer self-tests also passed
on their own. Ruff, Black on the six changed Python files, and mypy for Linux
and Darwin passed.

## Install on a machine without Python

Unpack the ZIP somewhere you can write, then follow `READ-FIRST.txt`. macOS
opens `Install Portsmith.command`, Windows opens `Install Portsmith.cmd`, and
Linux runs `install.sh`. On Linux, `sh install.sh` from the unzipped folder
also works when the file manager only offers to open the script as text.
[Apple's guide to download warnings](https://support.apple.com/en-us/102445) ·
[Microsoft's SmartScreen guide](https://learn.microsoft.com/windows/apps/package-and-deploy/smartscreen-reputation) ·
[GNOME's guide to file permissions](https://help.gnome.org/gnome-help/nautilus-file-properties-permissions.html)

When the installer finds no Python 3.9 or newer, it announces where it will
download Python from. It checks uv 0.13.10 against the reviewed SHA-256 for
the OS and CPU before running it. uv installs a private Python 3.13 under the
Portsmith data folder. The install leaves system Python and PATH alone, and
uninstall removes the private interpreter after stopping the installed copy.
Pass `--no-bootstrap` on macOS and Linux or `-NoBootstrap` in PowerShell to
decline the Python download. `PORTSMITH_NO_BOOTSTRAP=1` works with either
script, including the one-line install.
On Linux, the bootstrap uses the system's curl or wget.
[Pinned uv release](https://github.com/astral-sh/uv/releases/tag/0.13.10) ·
[Astral's Python storage documentation](https://docs.astral.sh/uv/reference/storage/)

### Prepare the download

```sh
python3 install/make_download.py --output-dir /path/to/downloads --online-installers
```

This writes `portsmith-<version>.zip` and both one-line entry scripts. Each
script has the SHA-256 of that exact ZIP and uses the repository location in
`install/release-location.txt`. The commands in the README can install only
after the owner makes the release and its assets public. Use a fresh version
for a new draft.

The **Release** workflow runs only when the owner starts it by hand. It
attaches the three files to a draft. The **Install** workflow has three
additional manual jobs that hide Python from the installer and check that
Portsmith uses its private copy, launches, upgrades and removes it. Both
workflows still need an owner-run verification.
[GitHub CLI draft release](https://cli.github.com/manual/gh_release_create)

### What we verified

- Installer self-tests run from a path with spaces. They check that the
  installer refuses a mismatched checksum, honors the download opt-out, reuses
  its private interpreter, leaves saved files alone, and removes the
  interpreter on uninstall. The two generated entry scripts name the same
  versioned ZIP and contain its checksum.
- A browser self-test opens Thermal Drift and Shopping Total with no Clang,
  GitHub CLI or model sign-in. It reaches the untested download and checks
  guidance on Workbench and Settings. Neither example's C or C++ code ran.
- One Apple silicon Mac check used the reviewed uv archive to download and
  start Python 3.13.18 in a scratch folder, then removed it. This covered
  Python provisioning only.
- Two exports produced identical 395-file ZIPs. With a stand-in downloader,
  the online shell entry opened the right ZIP and refused wrong bytes
  before setup. PowerShell parsed all four scripts and honored the opt-out
  and checksum checks with a stand-in downloader. A stand-in for the GitHub
  CLI received all three assets and the `--draft` flag.
- All 69 saved-run fingerprints across six stand-in workspaces still match
  `main`. Six faults planted in isolated copies were caught by the
  corresponding self-tests. They covered the uv checksum, opt-out,
  uninstall cleanup, a download during uninstall, the online ZIP
  checksum, and missing GitHub CLI guidance.
- All 550 self-tests passed. Ruff, Black on the five changed Python files,
  and mypy for Linux and Darwin also passed.

We have yet to try the new installer on real Windows or Linux, complete a
no-Python Portsmith install on any of the three systems, or test a public
one-line URL. Neither workflow was started. We published nothing and ran no
real project build or AI request.
