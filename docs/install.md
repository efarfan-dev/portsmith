# Install guide

**Most people don't need this page.** The easiest way to get Portsmith is the [download on the main page](../README.md#download). There's nothing to install: unzip it and open it.

Use this page if you want Portsmith in your Applications folder, Start menu or applications menu, or if you'd rather use a command.

## Use the installer

Download the ZIP for your system with `Installer` in its name, unzip it, and follow `READ-FIRST.txt`. The installer uses an existing Python 3.9 or newer if it finds one. Otherwise it announces a download and puts Python in your Portsmith data folder. It needs internet access and runs without administrator rights or changes to your system Python or PATH.

| System | Open from the download | Run in a terminal from the unzipped folder | Click after install |
| --- | --- | --- | --- |
| macOS | **Install Portsmith.command** | `sh install.sh` | **Portsmith** in your user's Applications folder |
| Linux | **install.sh** (Run in Terminal) | `sh install.sh` | **Portsmith** in your applications menu |
| Windows | **Install Portsmith.cmd** | `powershell -ExecutionPolicy Bypass -File install\install.ps1` | **Portsmith** in the Start menu |

Once the owner makes the GitHub download public, the one-line installer fetches the ZIP for your system.

**macOS and Linux**

```sh
curl -fsSL https://github.com/efarfan-dev/portsmith/releases/latest/download/install-online.sh | sh
```

**Windows PowerShell**

```powershell
irm 'https://github.com/efarfan-dev/portsmith/releases/latest/download/install-online.ps1' -UseBasicParsing | iex
```

To refuse a private Python download, use `sh install.sh --no-bootstrap` or add `-NoBootstrap` to the Windows terminal command. For either online command, set `PORTSMITH_NO_BOOTSTRAP=1` in the environment first.

The installer tells you where Portsmith is and offers to open it. You can delete the extracted folder when it finishes.
The desktop entry opens Portsmith in your browser. Clicking it again opens the running copy.
The installer uses a separate Python environment and writes a `portsmith` command
(`%LOCALAPPDATA%\Programs\Portsmith\portsmith.cmd` on Windows, `~/.local/bin/portsmith` elsewhere).
Closing the page leaves Portsmith running. Add `stop` to the command to stop it.
Run `sh install/uninstall.sh` on macOS or Linux, or
`powershell -ExecutionPolicy Bypass -File install\uninstall.ps1` on Windows, to remove it.
If you removed the extracted folder, extract the ZIP again to run the uninstall command.

- **What you bring.** At the end, the install says which of these it found: Clang, which reads your code before anything is built; the GitHub CLI, which signs you in to GitHub to build and test on real machines; and Codex or Claude Code, the AI sign-in for the Repair step. Portsmith starts without any of them; a missing one only turns off its own step. The install never installs them and signs in to nothing. To connect GitHub or a model later, open Settings.
- **Where your checks are kept.** In your own user folder: `~/Library/Application Support/Mission Control Next` on macOS, `~/.local/share/mission-control-next` on Linux, `%LOCALAPPDATA%\Mission Control Next` on Windows. Saved checks are in `projects` inside it (or in `~/.mission-control-next`, if an older copy of Portsmith made that folder). The environment sits in the same folder, under `environment`; `python3 mission_control.py install` uses that one too.
- **Upgrading.** Get the new source and run the install again. It replaces Portsmith in the environment and touches nothing else, so your saved checks stay as they are. Stop Portsmith first: the install refuses while it runs.
- **Uninstalling** removes the desktop entry it installed, the `portsmith` command, the environment, the install's own record, and any private Python it fetched. Your checks, settings and sign-ins stay. Delete the folder yourself if you want them gone.
- **Installer verification.** The Install workflow runs `install/try_install.py` on Linux, macOS, and Windows when the owner starts it. See the [desktop installer verification](desktop-app.md).
