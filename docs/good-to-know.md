# Good to know

## What a check costs

Portsmith itself costs nothing. A check uses two things that are yours:

- **AI requests**, on your own Codex or Claude sign-in. Most checks use one: the request that asks for a fix. Each time you send a fix back for changes it uses one more, up to five in all.
- **GitHub build minutes**, on your own GitHub account. Most checks use two builds: one on the machine the code was made for, and one on the machine you are moving to. GitHub counts a build in whole minutes, counts a Windows minute as two, and a macOS minute as ten.

We measured this on the 27 finished checks of the two examples saved on our own computers: one AI request and two builds for most of them, and 47 seconds for a typical build (the longest took under three minutes). A bigger project takes longer to build.

## What it contacts on the internet

- **Install and updates.** The one-line installer fetches Portsmith from the owner's GitHub release. If no supported Python is installed, Portsmith downloads a pinned copy of Astral's uv and uses it to get a private Python from Astral's GitHub releases. The installer gets Portsmith's pinned packages from PyPI.
- **GitHub and the AI model you sign in to**, when you start a build or ask for a fix. Nothing is sent before you approve it.
- **The weather in the chat.** When you open the chat, Portsmith asks a public service which city your connection is in, then asks [open-meteo.com](https://open-meteo.com) for that city's weather. Nothing about you or your code is sent. To turn it off, start Portsmith with `PORTSMITH_WEATHER=off`.
- **A package tool's documentation, only when you ask.** For a project that uses Conan or vcpkg, the "Get official documentation" button on a saved project's page fetches a few pages from that tool's own site ([docs.conan.io](https://docs.conan.io) or [learn.microsoft.com](https://learn.microsoft.com)). Nothing about you or your code is sent, and nothing is installed.
