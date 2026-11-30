# Portsmith desktop launch

The one-command installer now adds a per-user **Portsmith** Start menu shortcut
on Windows. It uses a hidden Windows PowerShell launcher to start the installed
Python environment. The shortcut, its launcher, and its icon are recorded by
path and digest. Install and uninstall leave a replaced shortcut alone. The
installer copies a PNG-backed ICO with sixteen sizes from 16 to 256 pixels.
Every icon is the side panel's P on a dark green glass tile. The sizes below
48 pixels have a larger P and no fine lines. `design-previews/app_icon.py`
draws them.
[Windows shortcut fields](https://learn.microsoft.com/en-us/troubleshoot/windows-client/admin-development/create-desktop-shortcut-with-wsh) · [PowerShell window styles](https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.core/about/about_powershell_exe?view=powershell-5.1)

All three entries use the installed launcher. A second click opens the workspace's
already-running server, including when the server is on a different port. The
entry shows a plain repair message if the Python environment cannot start.
The Linux menu entry quotes its launch command and points to a copy of the
Portsmith mark inside the managed environment. Uninstall removes the icon
with the environment. On macOS the app carries the mark in its ICNS across
standard and Retina sizes.
[Desktop Entry command format](https://specifications.freedesktop.org/desktop-entry/latest/exec-variables.html)

## Make the downloads

From a Git checkout, export the committed source and installers.

```sh
python3 install/make_download.py --output-dir /path/to/downloads --online-installers
```

| Download | Open after extracting | Portsmith appears in |
| --- | --- | --- |
| `Portsmith-<version>-Installer-macOS.zip` | `Install Portsmith.command` | Your Applications folder |
| `Portsmith-<version>-Installer-Windows.zip` | `Install Portsmith.cmd` | The Start menu |
| `Portsmith-<version>-Installer-Linux.zip` | `install.sh` | Your applications menu |

Each ZIP has its own `READ-FIRST.txt` at the top level beside its installer.
It contains Portsmith's source, bundled examples, and the files needed to
install and uninstall on that system. The exporter fixes the file order,
timestamps, and permissions. It leaves workspaces, credentials, and
untracked files out of the downloads.

The optional flag also writes release notes and the two one-line scripts.
The shell script checks the operating system and fetches the macOS or Linux
ZIP. PowerShell uses the Windows ZIP. Each checks the SHA-256 for that file
before extracting it. Both get their URLs from `install/release-location.txt`.
The README commands require a public release and public assets.

The **Release** workflow is manual and runs from `main` only. It builds and
tries the four [ready-to-run apps](app-bundle.md), makes the three
installers and the two one-line scripts from the same commit, and attaches
all nine files to one draft. It makes no draft if an app fails its trial, or
if a file is missing or has an unexpected name. Only the owner publishes it.
Use a fresh version for a new draft.

The installers have `Installer` in their names because the ready-to-run
Windows and Linux apps have the plain ones. Both kinds shared a name until 30 November 2026:
the README sent people to `Portsmith.exe` in a ZIP that held the installer.
A self-test now fails if any two downloads share a name.
[GitHub CLI draft release](https://cli.github.com/manual/gh_release_create)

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

## After installation

The installer prints where Portsmith appears and asks whether to open it
when you run it in a terminal. Press Enter to leave it closed. You can
delete the extracted folder. Keep the ZIP if you want to extract just the
installer again and run the uninstall command in `READ-FIRST.txt`.

`install/try_install.py` now makes the release ZIPs and extracts the one for
its own system into a folder with spaces. It deletes the extraction before
starting the desktop entry, then checks the installed pages, fonts, and
examples. It makes a new extraction for upgrade or uninstall and checks
that saved data survives. The **Install** workflow runs all seven cases
when dispatched with `only` left at `all`. To run just the Windows case
that hides Python from the installer, select `windows-latest-no-python`.

## Verification

The self-tests cover ZIP contents and reproducibility, wrong-system downloads,
and the completion prompt. They check the installed Mac launch command after
deleting the original folder. The installer tests also check private Python
reuse and cleanup, preservation of a replaced shortcut, and visible errors
for a missing interpreter. The browser self-test opens both built-in examples
and shows how to get missing optional tools.

Two exports produced three matching pairs of ZIPs. The macOS and Linux ZIPs
each held 327 files. The Windows ZIP held 328. A stand-in for the GitHub CLI
received all five assets, the generated notes, and the draft flag. Removing
one ZIP stopped the release step before it reached the stand-in. Seven
planted faults were caught by self-tests, including an extra installer, the
wrong guide or checksum, and a launcher that still needed its extraction.

All 553 repository self-tests passed, including 38 installer self-tests.
Ruff, Black on the five changed Python files, and mypy for Linux and Darwin
also passed.

On an Apple silicon Mac we extracted and installed from the actual macOS ZIP
with a stand-in for building the Python package. After deleting the
extraction, the installed bundle served all five pages and 158 frontend
files. A fresh extraction uninstalled it. This check used existing Python
dependencies and skipped opening a real browser.

On an earlier check, the pinned uv archive installed and started Python
3.13.18 on an Apple silicon Mac, then the bootstrap removed it. That covered
Python provisioning. One earlier saved-run comparison matched all 69
fingerprints across six stand-in workspaces against `main`.

The owner's run at `2793872` passed six cases. The Windows no-Python trial
stopped before it reached the installer because the copied environment
held `SYSTEMROOT` in uppercase. The self-test reproduces that failure
and passes with the case-independent lookup. The workflow linter passed,
and a local evaluation selected one job for each of the seven choices,
seven for all or omitted input, and four quick jobs for an install-branch
push.

The owner's Windows-only rerun at `e9f888e` got past the environment-key
error and reached step 2. Windows PowerShell 5.1 then failed at
`Get-FileHash`. The Python trial had passed along PowerShell 7's
`PSModulePath`, so Windows PowerShell could not load its own Utility
module. [Install run 46363395727](https://github.com/efarfan-dev/portsmith/actions/runs/46363395727) · [Microsoft's explanation of module lookup](https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.core/about/about_psmodulepath#starting-windows-powershell-from-powershell-7)

Both Windows installers now use .NET to download, hash, and unpack the
verified ZIPs. The bootstrap loads its remaining cmdlets from the running
PowerShell's own modules. The installer gives its Windows PowerShell children
their own module directory. Restoring `Get-FileHash` makes the script
self-test fail. With autoloading disabled in PowerShell 7 on macOS, a local
ZIP downloaded, verified, and unpacked. A mismatched digest stopped before
launch, and a stand-in child received the Windows module path while the
caller kept its original path. The Windows fix remains unproven on a real
Windows machine until the owner runs `windows-latest-no-python` again. The public one-line
URLs also need verification after the owner makes a download public.
We started no workflow, published nothing, and ran no real project build
or AI request.
