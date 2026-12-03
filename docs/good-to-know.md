# Good to know

## What a check costs

Portsmith itself costs nothing. A check uses two things that are yours:

- **AI requests**, on your own Codex or Claude sign-in. Most checks use one: the request that asks for a fix. Each time you send a fix back for changes it uses one more, up to five in all.
- **GitHub build minutes**, on your own GitHub account. Most checks use two builds: one on the machine the code was made for, and one on the machine you are moving to. GitHub counts a build in whole minutes, counts a Windows minute as two, and a macOS minute as ten.

We measured this on the 27 finished checks of Thermal Drift and Shopping Total saved on our own computers: one AI request and two builds for most of them, and 47 seconds for a typical build (the longest took under three minutes). A bigger project takes longer to build.

## How much memory it needs

We suggest a computer with 8 GB of memory, or 16 GB if you also keep a lot of browser tabs open. **This is advice. We haven't tested either size.** Portsmith builds and tests your code on GitHub's computers, so that part doesn't use your memory.

We measured these on one Mac with 24 GB. They don't include the browser:

- Portsmith used 53 to 109 MB while it was open.
- Clang's checks used the most memory. The highest total we measured was about 1.9 GB, for a library called argparse.

## What it contacts on the internet

- **Install and updates.** The one-line installer gets Portsmith from our GitHub releases. If no supported Python is installed, Portsmith downloads a pinned copy of Astral's uv and uses it to get a private Python from Astral's GitHub releases. The installer gets Portsmith's pinned packages from PyPI.
- **GitHub and the AI model you sign in to**, when you start a build or ask for a fix. Nothing is sent before you approve it.
- **The weather in the chat.** When you open the chat, Portsmith asks a public service which city your connection is in, then asks [open-meteo.com](https://open-meteo.com) for that city's weather. Nothing about you or your code is sent. To turn it off, use the Weather switch in Settings, or start Portsmith with `PORTSMITH_WEATHER=off`. Turning the chat, or its animation, off in Settings turns the weather off too.
- **The chat's voice, only if your browser uses an online one.** The chat asks the browser for an English voice that is on your computer. If there is none, the browser chooses, and some browsers have voices that work online. The optional natural voice below is also made on your computer, and its package's reports to Microsoft are switched off.
- **A package tool's documentation, only when you ask.** For a project that uses Conan or vcpkg, the "Get official documentation" button on a saved project's page fetches a few pages from that tool's own site ([docs.conan.io](https://docs.conan.io) or [learn.microsoft.com](https://learn.microsoft.com)). Nothing about you or your code is sent, and nothing is installed.

## The chat's natural voice

The downloads use the computer's own voice. They cannot use the natural voice, because they do not include the Python packages it needs.

If you run Portsmith from its source, you can add it. You need the `kokoro-onnx`, `onnxruntime` and `numpy` packages, and a folder with two files: `model.onnx` (a Kokoro voice model) and `voices.npz` (with the voices `bm_george` and `bm_fable`). Portsmith downloads none of these. The packages and files have their own licenses, and one that `kokoro-onnx` needs, `phonemizer`, uses the GPL. Start Portsmith with `PORTSMITH_VOICE` set to the folder's full path. Leave the setting out to use the computer's own voice.

- The words and the speech stay on your computer. A few recent clips are kept in memory, and Portsmith does not save them to disk.
- onnxruntime sends reports about the computer to Microsoft unless it is told not to. Portsmith sets its off switch (`ORT_DISABLE_TELEMETRY=1`) before it loads the package. We tested version 1.32 on one Mac, with its network blocked: without the switch it made report files and opened web-request files, and with the switch it made none. We have not tested other versions, Windows or Linux.
- It used between 0.7 and 1 GB of memory on our Mac, from the first time it spoke until Portsmith stopped.
- If it fails, the chat uses the computer's own voice for the rest of that reply. After three crashes in a row, it stays off until Portsmith starts again.
