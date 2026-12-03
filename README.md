# Portsmith

[![Tests](https://github.com/efarfan-dev/portsmith/actions/workflows/tests.yml/badge.svg)](https://github.com/efarfan-dev/portsmith/actions/workflows/tests.yml)

**Will your C or C++ code act the same on a different computer? Portsmith checks. If it doesn't, Portsmith helps you fix it and proves the fix worked.**

It's a desktop app. It runs on your own computer and opens in your browser.

## Download

Pick your computer. You don't need to type any commands.

| Your computer | Download | Then open |
| --- | --- | --- |
| **Windows** (64-bit Intel or AMD) | **[Download for Windows](https://github.com/efarfan-dev/portsmith/releases/latest/download/Portsmith-Windows.zip)** | `Portsmith.exe`, in the `Portsmith` folder |
| **Mac** with Apple silicon | **[Download for Mac (Apple silicon)](https://github.com/efarfan-dev/portsmith/releases/latest/download/Portsmith-macOS-AppleSilicon.zip)** | `Portsmith.app` |
| **Mac** with Intel | **[Download for Mac (Intel)](https://github.com/efarfan-dev/portsmith/releases/latest/download/Portsmith-macOS-Intel.zip)** | `Portsmith.app` |
| **Linux** (64-bit Intel or AMD) | **[Download for Linux](https://github.com/efarfan-dev/portsmith/releases/latest/download/Portsmith-Linux.zip)** | `Portsmith`, in the `Portsmith` folder |

**Not sure which Mac you have?** Click the Apple menu, then About This Mac. It says "Chip: Apple" or "Processor: Intel".

1. **Download** the ZIP for your computer.
2. **Unzip all of it.** On Windows, right-click it and choose Extract All. Don't open the app from inside the ZIP.
3. **Open Portsmith.** It opens in your browser.

### If your computer shows a warning

That can happen the first time, because we haven't paid to have the app signed. Only allow it if you got it from this page.

- **Windows:** if it says "Windows protected your PC", click **More info**, then **Run anyway**.
- **Mac:** try to open it once. Then go to System Settings, **Privacy & Security**, and click **Open Anyway**.
- **Linux:** if it won't open, right-click it, open Properties, and allow it to run as a program.

On a work or school computer, you may need to ask whoever manages it.

Would you rather install it, or use a command? See the [install guide](docs/install.md).

## Try it first

You don't need your own code to see how it works. Portsmith comes with three small projects. We put a bug in the first two on purpose. The third is a real library with a real bug. Open one from **Start here**.

| Example | What it is | The bug |
| --- | --- | --- |
| **Thermal Drift** | A C++ program that reads temperature sensors | On ARM Linux, a drop of one degree comes out as a rise of 255 |
| **Shopping Total** | A C checkout program, written in Spanish | The receipt lines come out in the wrong order. You can also read the Spanish code in English |
| **mio** | A real C++ library for reading and writing files, exactly as its authors publish it | It uses a value it never set. Its test passed on Linux but was stopped on Windows |

You can open all three without using any build minutes. To find mio's bug yourself, you need to build it on Linux and Windows, which uses your GitHub minutes. We ran that check once. [See what happened](docs/real-projects.md#mio-one-fault-of-ours-then-a-real-fault-of-the-librarys).

![The New check page with the built-in Thermal Drift example selected](docs/screenshots/new-check.webp)

## Why we built it

Your code can pass every test on one computer and still give the wrong answer on another.

Here's a real example. In C, a plain `char` can hold negative numbers on a Windows or Intel computer, but not on an ARM Linux one. So the same byte is -1 on one and 255 on the other. Nothing crashes. Nothing fails to build. The answer is just wrong, and nobody notices.

It's hard to find bugs like that just by reading the code. That's why we built Portsmith.

## How it works

Give Portsmith your project and tell it which computer you want it to run on. It goes through seven steps:

| Step | What happens |
| --- | --- |
| 1. Upload | You upload your code. Portsmith turns away anything risky, like saved passwords. |
| 2. Baseline | It runs your tests on the kind of computer your code was made for and saves the results. This is the answer key. |
| 3. Analyze | It reads your code, without running it, and looks for things that could change on the other computer. |
| 4. Repair | Codex or Claude suggests a fix. |
| 5. Review | You see the fix line by line. Nothing changes unless you say yes, and you can undo it. |
| 6. Build | Your code is built on the kind of computer you're moving to. |
| 7. Verify | The same tests run there, and the results are checked against the answer key. |

You can see every change before you say yes:

![A suggested fix, shown line by line](docs/screenshots/reviewed-change.webp)

You can also give Codex and Claude the same project and compare them:

![Two models working on the same project side by side](docs/screenshots/side-by-side.webp)

These pictures use the Thermal Drift example, with stand-ins for the AI models and the computers it was built on.

## What you need

You can open Portsmith and look through the examples without any of these. You only need them for the steps listed.

| To do this | You need |
| --- | --- |
| **Analyze** your code | [Clang](https://releases.llvm.org/download.html). On Windows, you also need the C++ tools from Visual Studio. |
| **Build and verify** on other computers | A GitHub account and the [GitHub CLI](https://cli.github.com/) |
| Get a **suggested fix** | Codex or Claude Code, with your own account. For Codex, it has to be version `0.167.1`. |

If something is missing, Portsmith tells you. To sign in, go to **Settings**.

Portsmith is free. A check uses your own AI account and your own GitHub build minutes. [See what a check uses](docs/good-to-know.md#what-a-check-costs).

## What it never does

- **It never runs your code on your computer.** It's built and tested on GitHub's computers. Portsmith only reads it on yours.
- **It never changes your files without a yes from you.** Your upload is never edited. Fixes go into a separate copy.
- **It never lets the AI grade its own work.** The tests are locked before it suggests a fix. If a fix tries to change the tests, Portsmith throws it out.
- **It never loses track of what happened.** Every step is saved, and nothing gets overwritten.

Want to know what it connects to? [See the full list](docs/good-to-know.md#what-it-contacts-on-the-internet).

## Where it's at

Portsmith works, but it's still a prototype.

**What works**
- We tried it on twenty-nine real open-source libraries, each downloaded from its authors' own GitHub page and uploaded as it was. It can set up a check for twenty-five of them on its own. Not every check it sets up gets a result: of eleven we built on 2 December, four stopped first, at limits in our build helper or in planning. On 3 December, optional-lite, span-lite, cwalk, cJSON and argtable3 gave the same results on both machines, and argparse and Mustache reached Windows and differed there only in line endings. [See each one](docs/real-projects.md).
- **It finds more before any build.** It now reads your code twice, once as each computer would, and shows what's only a problem on the new one. After building that, we wrote 36 small programs, each with a known bug. It found 22. Before, it would have found 6, and a normal compiler found 3. We wrote the bugs and the check ourselves, so we also tried 27 problems from lists by Microsoft, AWS, Alibaba Cloud, Apple and Linaro. It found 9. Before, it would have found 3, and a normal compiler found 2. Many of the others only show up when the program runs, and your code may be different. [See what it finds and what it misses](docs/known-bugs.md).
- **Our best result so far is a real bug in a library called mio.** Its test passed on Linux but was stopped on Windows, because the library used a value it never set. Portsmith found it without any special setup. An AI model suggested a one-line fix, and now the test passes on both.
- **A second real bug, in a library called Mustache.** It builds and passes on Linux x64, but on Linux ARM64 it does not compile, because `wchar_t` is unsigned there and the library treats warnings as errors. Codex proposed a small change to its 41 KB header, and the test then matched on ARM64. We ran it once.
- It can check code for Linux, Mac and Windows, on both Intel/AMD and ARM.
- **It works in the five most used desktop browsers.** We tried Chrome, Edge, Firefox and Opera on a Mac, plus the engine Safari uses. We haven't tried them all on Windows and Linux yet. In Firefox and Safari, the chat may leave out some glow so it stays smooth.

**What doesn't work yet**
- Your project has to use CMake. Its tests should be set up in CTest, or it needs one clear test program that Portsmith can run.
- It can have up to 4,000 files and 16 MB in total, and each file can be up to 2 MB, with the build helper installed on 1 December or later. Each check runs up to 25 of a library's own tests, or ten others, and you can choose which ones.
- It can't set up four of the twenty-nine libraries on its own yet. One asks for packages Portsmith can't yet show are unused, two keep their tests outside CMake (one needs a git submodule that GitHub's ZIP leaves out), and one lists different tests on different machines.
- **The Windows app is new.** We test it on GitHub's Windows computers, but we haven't done a full check on a Windows PC with real GitHub and AI accounts yet.
- For RISC-V Linux, it can only analyze code. We don't have a RISC-V computer to run the tests on.
- We've only run most of our real-library checks once, so we can't promise the same results every time.

The full results, including what went wrong, are in [what happened with real projects](docs/real-projects.md).

## Learn more

| If you want to... | Go here |
| --- | --- |
| Install it, update it, remove it, or find your saved checks | [Install guide](docs/install.md) |
| See what it costs and what it connects to | [Good to know](docs/good-to-know.md) |
| See how it did on real projects | [Real projects](docs/real-projects.md) |
| Change the code | [Guide for developers](docs/for-developers.md) |
| Find a file | [Code map](docs/where-things-are.md) |
| See what's new | [What changed](CHANGELOG.md) |

## Who made it

We are three developers: [Edgard Farfan](https://github.com/efarfan-dev), [Calebe Pereira](https://github.com/CalGPereira) and [Fernanda Quispe](https://github.com/Fernandaquispe123-com).

## License

You can use, change and share Portsmith. It's under the [MIT license](LICENSE). The fonts have their own licenses, which are saved next to the font files. The mio example belongs to [its authors](https://github.com/mandreyel/mio), who also use the MIT license. Its ZIP includes that license, and a separate one for a script that comes with it.
