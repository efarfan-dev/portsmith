# What changed

The newest changes are at the top. Version numbers match `pyproject.toml`.

## Not released yet (after 0.5.2)

### Real projects

- **Libraries can be checked.** A library has no program of its own, so Portsmith now builds and
  runs its test program. It reads tests declared through the project's own helper functions, and
  turns on the project's own switch (such as `ENABLE_TESTS`) when the tests are only built with it.
  Each of these is written into the run, under Run history, Baseline.
- **Hidden and settings files no longer stop an upload.** `.github/`, `.gitignore` and the like
  are left out of what is sent to the build machine, and the run lists them.
- **Data files travel as they are.** A test's binary input or a logo is sent with the project.
  Source and build files must still be text.
- **A build may write a new file beside its source** (a generated header). A submitted file still
  may never change.
- **A library's checks are its own tests.** Portsmith no longer pads a test program's checks with
  made-up input. In the check editor, "Add next test" selects the project's next test.
- **Project size:** up to 2,000 files and 4 MB (was 64 files and 24 KB), and a build's log may be
  256 KB (was 16 KB).
- **AI requests for real repositories.** A project that holds a file a model cannot read (an
  image) used to fail outright. The model is now sent the files a build reads and told the names
  of the rest. Such a request may be up to 320 KB. A long build log is now cut to its error lines
  and its end, not to its first lines.
- **A model may propose a compiler definition for the target system.** In a check between two
  systems (Linux to Windows, say) a repair may add three lines to the project's build file:
  `if(WIN32)`, `add_compile_definitions(NAME)`, `endif()`. You review it like any other change.
  The name must be one the project's own code never mentions, and nothing else in a build file
  may change. Tried once for real: on cwalk the model proposed it, and the approved change built
  and passed on Windows.
- **A project too large to send to a model is cut down, not refused.** The model gets the build
  files and the files the failure names, with the headers they include.
- **A build that makes links no longer stops the build helper.** A shared library on Linux is
  built as a file with links pointing at it. The helper used to stop without a result; it now
  leaves a build's links out of what it keeps and lists them. A link in the source folder is
  still refused.
- **`if(WIN32)` is no longer mistaken for a project switch.** Portsmith turns on a project's own
  switch for its tests; it took names that describe the machine, or what a probe found, for one.
- **A README that mentions a package**, or an example inside the project that asks for the
  project's own library, is no longer mistaken for a missing outside library.
- **RISC-V is labelled "analysis only"** where the target is chosen.
- We ran three real open-source libraries. See [docs/real-projects.md](docs/real-projects.md).

### Reliability

- **Rewording what Portsmith says to a model can no longer close an earlier saved request.** A
  saved request is compared with the saved source, not with today's wording.
- **A check that could not be planned leaves no run behind**, and one unreadable run can no longer
  stop the app from starting.
- A project with more than one `CMakeLists.txt` is planned from the top-level one.

### For developers

- The build helper that runs on GitHub is at release `native-build-links-v15`. Everyone approves
  the update once, in Settings, before their next build. Earlier releases stay recognised, so
  saved runs open as before.
- New self-tests: libraries from plan to build, layout at three window sizes on five pages, and
  saved requests under reworded instructions. More than 230 in all.
- The self-tests' coverage is measured (49% of the Python code) and printed by the run on GitHub.
- The chat's weather is also written in words for screen readers.

### Looks

- Text below 11px was raised to 11px on every page.
- The Workbench header has two rows; the Projects lists fill the page; the weather panel no longer
  overlaps its temperature.
- The chat's weather is built into the app and adapts to where the computer is.
