# What changed

The newest changes are at the top. Version numbers match `pyproject.toml`.

## After 0.6.0

Not in a published release yet. The 0.6.0 download made on 2 December has only the three entries
that follow the first fourteen.

- **The app knows the build helper that is installed.** Release 19, installed on 1 December, comes in
  with its larger limits: 4,000 files, 16 MB, and up to 25 of a library's own tests per run.
- **Build helper v21, installed on 3 December.** A package that only a part of the build behind a switch that
  is off needs, or only a folder such a switch adds, no longer stops a project (base64, SPSCQueue,
  frozen, magic_enum). A project may run its own scripts (argtable3). A build that prints more than a log holds runs
  to its end (argh on Windows). A large LLVM file is left out by name instead of stopping the run (argparse on
  Windows). Each was seen working on one real run.
- **Build helper v22, written and not installed.** When a build makes more than a run may keep, the programs a
  check runs and the compile records are kept, then the other build files that fit, and the rest are named
  (magic_enum, fmt). An analysis step runs to its end however much it prints (argh on Windows). A package
  only CMake's Xcode generator asks for no longer stops a project (yyjson). v21 still runs every check it can.
  Self-tested only: nothing has run on GitHub with it.
- **Planning: 25 of 29 real libraries, up from 20.** yyjson is no longer counted: the one test its plan could
  name was a fuzzer.
- **A project whose only CMake build is in a folder below the top, and uses files above it, can be planned**
  (utf8.h). Portsmith writes a CMakeLists.txt at the top that only adds that folder; no file of the project
  is changed.
- **A run whose output differs only in numbers it printed names the lines**, such as "5 ns/iter" against
  "9 ns/iter" (SPSCQueue) or a random seed (frozen). The result is still a difference: a wrong answer can be a
  number too. Results made before this read as they did.
- **A Windows run stopped in the LLVM analysis step by clang-cl's reading of `-Wall` says so** (argh), where it
  said only "The target failed".
- **A fuzzer told to make up its own inputs is not a check** (yyjson), with a note.
- **A switch the project sets off is not turned on when other planned tests are built only with it off**
  (argtable3: `test_static` sits in the `else()` of `if(BUILD_SHARED_LIBS)`). The tests that need it on are
  set aside, with a note.
- **fmt's plan has only tests a build machine builds** (no `cuda-test`, no module tests). Planning knows no build
  machine has a CUDA compiler, sets aside a test that needs a package Portsmith does not fetch, and one behind
  a switch whose default the project decides by itself under conditions planning cannot settle. It now also
  answers "is this the top project?" and `DEFINED`.
- **magic_enum's tests are read by their real names.** A quoted list passed to a helper function stays one
  argument; what a compiler probe found is not turned on as a switch; a test built only with a CMake generator
  one of the two machines does not use is left out; and a test in a folder that only another test builds,
  as a project of its own, is left out.
- **A Makefile's program is found when it is written with `-o $@`**, and a file the Makefile needs that
  is not in the upload, such as a git submodule's, is named.
- **Tests that build a separate CMake project are left out of the checks**, with a note (fmt).
- **A repair of a project too large to send also gets the files the two computers' compilers disagree
  about**, up to eight, besides the files the failure names.
- **Three more libraries can be planned.** A program folder chosen `if(NOT DEFINED
  CMAKE_RUNTIME_OUTPUT_DIRECTORY)` is now known (libyaml, fmt), a test that runs its program by path
  is matched to it (cJSON), and what a search found, such as valgrind, is no longer turned on as if
  it were the project's own switch.
- **The self-tests' browser counts its page as in sight**, so the movement tests can run on a Mac
  with no screen.
- **A repair sees the file a failing header was reached from.** For a project too large to send whole,
  the model also gets the file the compiler was compiling when it reached the header.
- **A repair's next attempt gets the files the model asked for** by name, among the files a build reads.
- **A repair can change a large file with exact replacements.** A whole replacement file may be at
  most 32 KB, which refused right answers for mio and Mustache. Every other check on an edit is the
  same. With this, a real bug in Mustache was repaired and proven on Linux ARM64.
- **A Windows run says when only the `.exe` on a project's test programs differs**, as it does for
  line endings.
- **Tests behind a project's own valgrind switch are left out of the checks**, and the switch stays
  off, instead of being turned on and failing (jansson).
- **A Windows build stopped by clang-cl's reading of `-Wall` says so** (cJSON, argh), instead of only
  "The target failed".
- **Planning knows the build machines use Clang**, so a project that chooses its test programs by
  compiler (optional-lite, span-lite) is planned with the programs Clang builds.
- **Two gaps in tonight's repair changes, found in review, are closed**: a reduced request whose extra
  files do not fit is sent as it was before, not refused, and an answer that gives neither a whole file
  nor replacements is refused instead of read as an empty file.
- **Settings can turn the Portsmith chat off**, for a computer too slow for it (Fernanda Quispe).
  Then no button that opens the chat is shown, and its 3D scene is never fetched.
- **Settings can turn off only the chat's animation.** The chat then opens as a plain window and
  works the same, and its button shows its still icon instead of the moving sphere.
- **Settings can turn the chat's weather off.** Then the chat never asks, so neither the city lookup
  nor the forecast service is contacted.
- **Settings can hold the background still**: the stars, the circuit board floor, the turning
  processor and the slow decoration around the panels are drawn once. In Chrome with no graphics
  card on our test Mac, with the chat closed, Chrome used about 160% of a processor core with
  everything moving, about 62% with the background off, and about 8% with the chat's animation off too.
  With the chat open, its animation off took Chrome from about 178% to 13%. Each was measured three
  times for ten seconds, on one computer.
- **A saved project or a draft can be renamed in Projects**, with the pencil beside its name. Only
  the name changes: its runs and reports still open, under the new name. An entry in Run history
  keeps the name its run had when it finished.
- **The app's message floats at the foot of every page**, as it already did in the Workbench,
  instead of pushing the page down. A confirmation leaves after five seconds, and waits while the
  pointer or the keyboard is on it; a failure or a warning stays until it is closed.

## 0.6.0

### Getting Portsmith

- **Portsmith is a desktop app you can download.** There is one ZIP each for Windows, Macs with
  Apple silicon, Macs with Intel, and Linux. Unzip it and open it: there is nothing to install and
  no command to type. Each one was built, opened and tried by a script on GitHub's own computers.
- **The desktop and browser tab icons match the app:** the side panel's P on a dark green glass
  tile. They were the flat green logo. Very small sizes have a larger P so it can be read.
- **A short opening plays the first time the desktop app opens** (about four seconds). A laser
  engraves x64 on a titanium processor. Its light reaches the P, then a second processor, where
  the laser engraves ARM64. The page appears as the P moves to its place in the side panel. Any click or key skips
  it. It does not play if your computer is set to show less motion. To see it again, add `#intro`
  to the New check address.
- **The main page starts with the downloads**, one link for each computer, and is short. Commands
  and notes for developers moved to guides in `docs/`. It now says which Codex version is needed.
- **The installer works without Python**, on Windows, Mac and Linux. It tells you what it will
  download first, and you can say no.

### Portsmith on Windows

The self-tests had not been run on Windows since 28 November. Running them there showed that real
checks could not work. These are the faults we found and fixed:

- **No GitHub connection could be read**, because Portsmith decided its own connections file was
  not private. Python 3.13 adds an "owner rights" entry that the check did not know. Another
  account's access is still refused.
- **Files Clang could not read were not reported**, and neither were real errors in them, so the
  result could look clean. Clang also could not find the Windows and Visual Studio headers.
- **The name finder and the Codex sign-in check** only worked on a Mac and on Linux. The sign-in
  fix has not been tried on Windows with a real account.
- Text is always read and written as UTF-8, and ZIPs are the same bytes on every system.

- **A web address or an uploaded file could make Portsmith contact another computer.** A website
  open in the browser could ask Portsmith for a page file with a name like `\\host\share\x.png`. An
  uploaded file could put such a name in a `#line` directive. Portsmith worked out where the name
  was before it checked it. On Windows that contacts the other computer, and Windows may send
  sign-in details along. Now a web address never becomes a path, and a name from Clang is checked
  as text first. Our self-tests record every path that Portsmith's own code looks at. We found this
  by reading the code, and have not tried an attack on Windows. No download had been published.

### On every system

- **The plain char check and the bug check say how many files they could not read.** They only
  wrote it down before, and with nothing found the result looked clean.
- **More test files are locked when a model is asked for a fix.** A code file whose name ends in
  `_test` or `_tests`, kept outside a test folder, was not recognised as a test, so a model was
  allowed to change it. It is now read-only in every new request, including for projects saved
  before this. If it would be the only code in the project, it can still be repaired.
- **A build that GitHub never started says why.** When GitHub gave a build no machine, for example
  because of a spending limit, Portsmith stopped with "entry count exceeds its bound". It now gives
  GitHub's own reason, and a build cancelled before it started finishes cancelling.
- **The terminal stays at the newest line.** On a slow computer, the page's own layout could move
  the output as it loaded. That was taken for a person scrolling up, so the newest lines stayed out
  of sight. Scrolling up yourself still stops it, until you go back to the end.
- **Tried in the five most used desktop browsers** (Chrome, Edge, Firefox, Safari's engine and
  Opera), on a Mac. In Firefox and Safari's engine, a long result title pushed the icon beside it
  under the processor picture in a small window. It now lines up the same way in all five.
- **The chat can use a natural British voice, made on your own computer.** It is optional: the
  downloads do not include it, and the chat uses the computer's own voice without it. See
  `docs/good-to-know.md`. It is made in a separate process, so if the voice fails, checks keep
  running. Portsmith doesn't save the words or the speech to disk.
- **The natural voice reads on from one sentence to the next.** Every sentence used to be its own
  recording, so its tone started over each time, and "test.cpp" was read as two sentences.
  Sentences are now joined into passages, and the next one is made while he speaks. Our sample
  reply went from about 29 seconds and six recordings to about 25 seconds and three. File names,
  times and arrows are read the way a person would say them. If the voice fails partway, the
  computer's voice reads the rest, where it used to start over.
- **That voice's reports to Microsoft are switched off.** onnxruntime, the package that runs the
  voice, sends reports about the computer to Microsoft unless it is told not to. Our development
  preview links used it without switching that off, and at least one request to Microsoft was
  made. The downloads never had the package. The app now switches the reports off before it loads
  the package, and the voice does not load otherwise. The preview links switch them off too. On
  our Mac with version 1.32, that stopped its report files and web requests.
- **The chat is smoother in Firefox and Safari.** It is meant to leave out some glow when it is
  choppy, but it rested before it could decide to. Resting could also look like a fast computer,
  so it could keep changing its mind. Chrome, Edge and Opera keep the full picture.
- **Portsmith keeps a computer much less busy.** A laptop got hot while the chat was open. We have
  not tested that laptop, but endless decoration kept more than one processor core busy on a page
  nobody was using. It now moves together about 30 times a second, at the same speed as before,
  and holds still behind the chat. After two minutes with nobody there, decoration stops and the
  chat is drawn once a second. Spinners and status lights never stop. In Chrome on one Mac, as a
  share of one core: New check went from 249% to 70%, the Workbench from 166% to 45%, the chat
  from 107% to 34% (138% to 97% in use), and an unused page or chat from 102-218% to 5-20%.
  We have not measured how hot a computer gets, or how hard its graphics chip works.
- **Portsmith finds many more problems before any build.** It stopped reading a file at its first system
  header, so it missed most bugs about type sizes. Now it reads each file twice, as the compiler of
  each computer would, and reports only what is new on the target. This includes cut-off
  addresses and numbers, wrong `printf` formats, saved records with another layout, and headers and functions
  the target does not have. After building it, we wrote 36 small programs, each with a known bug. It
  found 22. Before, Portsmith found 6, and a normal compiler found 3. It reported nothing on the 36 fixed
  versions. We wrote both the bugs and the check. In real code it made 24 different reports, and we read the
  code behind each one. Three are real differences in mio and zlib, and two are harmless. None was
  untrue, but we had used the same projects to remove false alarms. See
  [what it finds and misses](docs/known-bugs.md). It only compares when it knows the original computer.
- **We also tried problems that we did not choose.** Out of 27 from lists by Microsoft, AWS, Alibaba Cloud,
  Apple and Linaro, Portsmith now finds 9. It found 3 before, and a normal compiler finds 2. See
  [what it finds and misses](docs/known-bugs.md#problems-that-other-people-chose).
- **No more warnings about plain `char` where it cannot change.** It is the same on Linux x64, Windows and
  macOS, but 10 of our 21 projects had warnings about it on Linux x64 to Windows x64. When Portsmith
  knows the original computer, it only lists them if `char` is different on the target, and says how many it left out. mio now
  shows its one real difference, not three. What the move itself changes is now listed
  first. Ordinary bugs come after it, under "Not about the move:". Saved checks
  do not change.
- **New check shows the target platform in short windows.** At 1366 by 650, a small laptop's browser, all
  of Target platform was hidden below Original. In short windows at least 1280 wide, they are now side by
  side. In narrower or very short windows, the last run makes room for them. Most windows do not change.
- **Settings no longer says "Everything needed is connected" when a check got no answer.** With no
  internet it said that beside "Offline". It now says the account is chosen but could not be checked.
- **The Workbench shows what Analyze found.** The problems were sent to the model, but the page did not
  show them. For most C projects it said "Local inspection incomplete", because this computer does
  not have the target's `<stdio.h>`. That is not a problem in your project. Now it says how many
  problems it found, and the terminal ends with each one. A list that does not fit opens where it starts.
  Each problem is listed once: two checks could report the same one. A real error is
  still shown as one. Checks saved before this look as they did.
- **The whole result of a finished check is in sight.** "6/6 target checks passed on Linux ARM64" was cut
  off in windows from 1100 to 1600 pixels wide, which includes most laptops. A heading that does not
  fit on its line now gets smaller until it fits, down to 70% of its size. The run panel keeps its size.
- **The Codex or Claude model you choose shows at once.** It was saved and used, but the run panel kept
  the old name for up to about ten seconds. It also kept the review code from before the choice, so the
  next step could fail. If an answer was already on its way, the page also skipped the newer update.
  It now updates again afterwards. Before anything is sent, the panel says "not asked yet" instead of
  "requested". Settings now calls its model the default, and says that each check can use another.
- **Pause and Cancel are just to the right of Work time.** While a step runs, the app takes the
  action row away. Our two buttons were in that row, so the app's own showed near the processor
  instead. Their room is now always kept, so Work time stays in one place. A narrow run panel has no
  room there, so they are in the row below. The run panel also keeps its height when a run starts:
  it used to get 1 pixel shorter, or 13 in some side-by-side windows. In some windows the page
  header still gets shorter when a run starts, and the panel moves up.
- **Choosing an example again leaves one draft.** Every click on Thermal Drift or Shopping Total made
  another one, so quick clicks left many. Choosing it again now does nothing while its draft is
  loading or open. If that draft is gone or its check was started, the example opens again.
- **A model is told which files are too large for it to replace.** Before, one of them in an answer
  meant that the whole answer was refused and the request was wasted.

### Larger projects

- **A project can have up to 4,000 files and 16 MB in total, and each file can be up to 2 MB.** The
  limits were 2,000 files, 4 MB and 1 MB. A result holds the source twice, so 16 MB of source is
  about 38 MB before anything is built. Results can now be up to 64 MB (it was 32) and 8,192 files
  (it was 2,048), and requests can be larger too. Clang's checks on your computer take the same
  sizes. They still read at most 64 source files and say how many they read.
- **A new check of a library's own tests can run up to 25 of them.** Planned now: 23 for cargs, 25
  for cwalk and 11 for cxxopts, instead of ten each. Programs, kits for another computer, and
  plans that are already saved stay at ten.
- **This needs build helper v19** (`native-larger-projects-v19`). You do not have to update from
  v18b: it keeps its own limits and still runs up to ten chosen tests. Portsmith asks for v19 only
  when you choose more. Saved checks are read with the limits they were made with.
- **Not tried on a real build machine yet.** The helper's own code has run with stand-ins, with a
  project of 4,000 files and almost 16 MB and with a check of 25 tests. See
  [helper-v19.md](docs/working-notes/helper-v19.md).

### Real projects

- **mio is a third built-in example.** It is a real C++ library, exactly as its authors publish it, with
  its licenses. It starts with Linux x64 as the original computer and Windows x64 as the target,
  which is where we found its bug. Opening it builds nothing. Finding the bug needs real builds.
  Each example now chooses its own target, and the rows in Start here are shorter so all three fit.
- **Four more of the nineteen trial libraries can be planned** (argh, argparse, Mustache and
  termcolor), thirteen in all. They have not been built on real machines yet. Portsmith now runs a
  project's one test program when CTest does not list it, uses the name the project gives a
  finished program, and leaves out a Conan recipe that asks for no packages. Nothing changed in
  the plans of the other nine. See [docs/real-projects.md](docs/real-projects.md).

- **One real fault, found and fixed end to end.** On mio, as published: the test passes on Linux,
  the sanitizer stops it on Windows at a field the library never set, a model proposes a one-line
  fix, and with it the Windows test passes, and so does the Linux one when run again. The model's
  first answer was correct and was refused, because it also edited a header larger than the 32 KB
  a model may replace. See
  [docs/real-projects.md](docs/real-projects.md).
- **A library's tests can run through several programs.** xml.c has four test programs and mio up
  to four; each used to need a person to pick one. Portsmith now builds and runs all of them and
  keeps one for analysis, the one built under the fewest conditions. A test the project builds
  only for another system (mio has three for Windows alone) is left out of the checks and named
  in the plan. It also follows a tests folder reached through `${CMAKE_CURRENT_LIST_DIR}`. On real
  machines xml.c behaves the same on ARM Linux, and mio's test is stopped on Windows by the
  sanitizer at a value the library never set. See [docs/real-projects.md](docs/real-projects.md).
- **Source saved in an older encoding is accepted.** A project saved as GBK, Big5, Shift-JIS,
  EUC-JP, EUC-KR, Windows-1251, KOI8-R or Windows-1252 is converted to UTF-8 at upload, when
  Portsmith can tell which it is; otherwise it is refused as before. The upload is kept as it
  arrived, and the plan says what was converted and in how many files the text is inside quotes,
  where the program now prints it as UTF-8. Of twelve real projects with comments in another
  language, eleven can now be uploaded; six could before.
- **A test that needs a tool is named in the plan.** When a project's test runs a program its build
  files do not show being built (xml.c runs two under valgrind), the plan says which tests and
  which program, so a person can take them out before a build machine without it fails them.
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
- **On Windows, a CMake project is built the way Windows projects are built.** A project that
  needs no outside libraries is built with `clang-cl`, Clang's Microsoft-compatible mode, so its
  `if(MSVC)` branch runs. cwalk as published now builds on Windows and matches Linux with nothing
  added. A project that uses vcpkg or Conan is built with plain Clang, as before.
- **One CMake version on every machine** (3.31.10). GitHub's Windows and Linux machines came with
  different ones, and an old build file was accepted by one and refused by the other.
- **A sanitizer report is quoted, and you can skip the sanitizer.** When the sanitizer stops the
  original run, Portsmith shows its message with the file and line, and offers "Skip sanitizer"
  for that check. The choice is written into the result and the report.
- **A difference that is only line endings is named as one.** The verdict is still "different".
- **Test output that CTest cut short is not compared.** CTest keeps the first 1,024 bytes of what
  a passing test prints and adds a note that differs between systems. Portsmith used to call that
  a difference. It now says the output was kept only in part and compares pass or fail alone.
  Results saved before this read exactly as they did.
- **Portsmith says how the two machines differ.** Under Run history, Analyze, a check between two
  machines lists what your computer's Clang states about them: whether a plain `char` is signed,
  how many bytes a `long` or a `wchar_t` has, how precise a `long double` is. Linux x64 to
  Windows x64 differ in five of the fifteen facts asked. These are facts about the machines, not
  findings about your project. Nothing is built to get them.
- **Three checks that refused too much are narrower.** Before the compiler runs, a file with any
  two question marks was refused; now only the nine real trigraphs are. A file of more than
  20,000 tokens was refused; now it is read. A project of more than 64 source files got no
  analysis; now its first 64 are read and the rest are listed. On the nineteen trial libraries
  this lets Portsmith read two more files, and pugixml for the first time; each library these
  rules were holding back is stopped by another rule behind them, which we have not relaxed.
- **The before-build Clang analysis reads real libraries.** It could read the files of one real
  library in nineteen; it now reads sixteen, and reports what it could not check instead of
  reporting noise. Its plain-char check reported 34 functions across those libraries, most of
  them false alarms; it now reports 14. Five of those are real differences: the four we had,
  and one we had wrongly dismissed. See
  [docs/clang-analysis.md](docs/clang-analysis.md).
- We ran three real open-source libraries, then a wider trial with two AI models. See
  [docs/real-projects.md](docs/real-projects.md), including what did not work.

### Reliability

- **A timing CMake prints is not a different result.** A test that runs CMake itself prints
  "Configuring done (0.3s)", and the number changes from machine to machine. On cxxopts that
  alone made Portsmith report a failed target. That number is now left out of the comparison;
  every other difference still counts. Results saved earlier keep the verdict they were given.
- **A finished check stays openable after "Recheck on the original".** For a project with hidden
  files (a `.gitignore`, for one), the recheck saved a plan that failed its own file check, and the
  finished check could then not be opened at all. Found on mio. The check now accepts a missing
  file only when the plan lists it as left behind and the rule itself leaves it behind; a plan
  still cannot drop a source file.
- **Rewording what Portsmith says to a model can no longer close an earlier saved request.** A
  saved request is compared with the saved source, not with today's wording.
- **A check that could not be planned leaves no run behind**, and one unreadable run can no longer
  stop the app from starting.
- A project with more than one `CMakeLists.txt` is planned from the top-level one.

### For developers

- **The code is grouped by what it does, and there is a map.** `ai/` (shared, codex, claude),
  `web_api/`, `startup/`, `application/`, and `workflow/` split into the guided check, runs and
  records. [docs/where-things-are.md](docs/where-things-are.md) says what every file is for and
  where to start a change. Every function and every page file says what it does. The old start
  command still works, and saved checks read the same.
- **Page code in readable pieces.** No script is longer than 587 lines, the look stylesheet is
  ten files, and the style files force 524 values where they forced 763, with every page
  measuring the same.
- **A tool that shows saved runs still read the same.** `tests/saved_runs_compare.py` reads every
  saved plan, upload, run page and report with the code before a change and the code after it, and
  lists what differs. It works on copies, offline, and runs nothing. On our own saved data: 1,003
  items, no difference between two readings with the same code, and a planted one-character change
  is found in exactly the plans or reports it touches. See
  [docs/saved-runs-compare.md](docs/saved-runs-compare.md).
- The style files force 763 values where they forced 1,334, and the pages measure the same,
  property by property, on stand-in pages in Chrome. See
  [the second style cleanup notes](docs/working-notes/style-cleanup-2.md).
- The build helper that runs on GitHub is at release `native-runtime-evidence-v18b`. A project
  with an optional outside package, or with up to 20 include folders, can be planned; a test
  program is found where the project's own build files put it; and a missing program or
  oversized evidence ends with a sentence saying so. Nine of nineteen trial libraries now plan
  as published. Tried with six real builds; see [docs/real-projects.md](docs/real-projects.md).
  Everyone approves the update once, in Settings, before their next build. Earlier releases stay
  recognised, so saved runs open as before.
- New self-tests: libraries from plan to build, layout at three window sizes on five pages, and
  saved requests under reworded instructions, the Workbench and the other pages driven in a real
  browser at each stage of a run, and Clang's own answers about each machine. More than 400 in all.
- On a Mac the install also writes Portsmith.app into the Applications folder in your home folder,
  with the Portsmith icon, and on Linux an entry in the applications menu. Opening it runs the same
  start command. Uninstall removes it, and neither ever touches one it did not write.
- Portsmith installs with one command (`install/`), checked from a clean start on Ubuntu, macOS
  and Windows by a run on GitHub.
- `AGENTS.md` holds the rules for anyone working on Portsmith with an AI coding tool.
- The self-tests' coverage is measured (49% of the Python code) and printed by the run on GitHub.
- The chat's weather is also written in words for screen readers.

### Looks

- After a failed target run, the Workbench headline says the target checks failed. It used to
  read "Local inspection complete".
- In Settings, an account whose sign-in expired no longer also says it is connected.
- Text below 11px was raised to 11px on every page.
- The Workbench header has two rows; the Projects lists fill the page; the weather panel no longer
  overlaps its temperature.
- The chat's weather is built into the app and adapts to where the computer is.
