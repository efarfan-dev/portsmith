# Install guide

**Most people don't need this page.** The easiest way to get Portsmith is the [download on the main page](../README.md#download). Just unzip it and open it. There's nothing to install.

Use this page if you want Portsmith in your Applications folder, Start menu or applications menu, or if you'd rather use a command.

## Use the installer

1. Go to the [download page](https://github.com/efarfan-dev/portsmith/releases/latest). Download the ZIP for your computer that has `Installer` in its name.
2. Unzip all of it.
3. Open the file for your computer:

| Your computer | Open this file | Then find Portsmith in |
| --- | --- | --- |
| **Mac** | `Install Portsmith.command` | The Applications folder inside your home folder |
| **Windows** | `Install Portsmith.cmd` | The Start menu |
| **Linux** | `install.sh` (choose Run in Terminal) | Your applications menu |

The installer tells you where Portsmith is and offers to open it. After that, you can delete the unzipped folder.

- **If your computer shows a warning,** open `READ-FIRST.txt` in the same folder. It tells you what to do.
- **You don't need Python.** If you don't have version 3.9 or newer, the installer tells you what it will download, then gets a private copy just for Portsmith.
- **It doesn't need administrator rights,** and it doesn't change your computer's own Python or PATH.
- **It needs the internet** while it runs.

## Use a command

These two commands only work when the project is public.

**Mac and Linux**

```sh
curl -fsSL https://github.com/efarfan-dev/portsmith/releases/latest/download/install-online.sh | sh
```

**Windows PowerShell**

```powershell
irm 'https://github.com/efarfan-dev/portsmith/releases/latest/download/install-online.ps1' -UseBasicParsing | iex
```

If you've already unzipped the installer, you can also open a terminal in that folder and run one of these:

| Your computer | Command |
| --- | --- |
| **Mac or Linux** | `sh install.sh` |
| **Windows** | `powershell -ExecutionPolicy Bypass -File install\install.ps1` |

**Don't want it to download Python?** Add `--no-bootstrap` on Mac or Linux, or `-NoBootstrap` on Windows. For the two online commands, set `PORTSMITH_NO_BOOTSTRAP=1` first.

## Open and stop Portsmith

Open Portsmith like any other app. It opens in your browser. If it's already running, opening it again takes you back to it.

**Want it full screen?** Press **Control+Command+F** on a Mac, or **F11** on Windows and Linux. You can still switch apps with **Command+Tab** or **Alt+Tab**. Press the same keys again to leave full screen.

**Closing the page doesn't stop Portsmith.** To stop it, run the command for your computer:

| Your computer | Command |
| --- | --- |
| **Mac or Linux** | `~/.local/bin/portsmith stop` |
| **Windows PowerShell** | `& "$env:LOCALAPPDATA\Programs\Portsmith\portsmith.cmd" stop` |

## Update it

Stop Portsmith, download the new installer, and run it. Your saved checks, settings and sign-ins stay. If Portsmith is still running, the installer won't continue.

## Remove it

Stop Portsmith, then run the command for your computer from the unzipped installer folder. If you deleted that folder, unzip the installer again.

| Your computer | Command |
| --- | --- |
| **Mac or Linux** | `sh install/uninstall.sh` |
| **Windows** | `powershell -ExecutionPolicy Bypass -File install\uninstall.ps1` |

This removes everything the installer added, including its private copy of Python. **Your checks, settings and sign-ins stay.** If you don't want them, delete their folder yourself.

## Other tools

At the end, the install says which of these it found: Clang, which reads your code before anything is built; the GitHub CLI, which signs you in to GitHub to build and test on real machines; and Codex or Claude Code, the AI sign-in for the Repair step. Portsmith starts without any of them; a missing one only turns off its own step. The install never installs them and signs in to nothing. To connect GitHub or a model later, open Settings.

## Where your checks are saved

In your own user folder: `~/Library/Application Support/Mission Control Next` on macOS, `~/.local/share/mission-control-next` on Linux, `%LOCALAPPDATA%\Mission Control Next` on Windows. Saved checks are in `projects` inside it (or in `~/.mission-control-next`, if an older copy of Portsmith made that folder). The environment sits in the same folder, under `environment`; `python3 install/mission_control.py install` uses that one too.

The download you just unzip and open uses the same folder, so you'll see the same checks either way.

## How we test it

We test the installer on Linux, Mac and Windows. See [how we tested it](working-notes/desktop-app.md).
