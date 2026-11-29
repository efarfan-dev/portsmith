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
