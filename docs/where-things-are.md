# Where things are

Portsmith serves plain HTML, CSS, and JavaScript from a Python app. A page calls the web
API, which opens a project or starts an approved workflow operation. Saved checks and their
evidence live in the workspace. Use the links below to find the file that owns a change.

The [code review](working-notes/code-review.md) records findings from before the frontend split. The [Python move plan](working-notes/organize-python.md) records the old and new module paths.

## Contents

- [The pages](#the-pages)
- [The web API](#the-web-api)
- [File handling](#file-handling)
- [Clang](#clang)
- [AI shared, Codex, and Claude](#ai-shared-codex-and-claude)
- [GitHub builds](#github-builds)
- [Storage](#storage)
- [Reports](#reports)
- [The guided check](#the-guided-check)
- [Installing and starting](#installing-and-starting)
- [Self-tests](#self-tests)
- [Built-in examples](#built-in-examples)

## The pages

`frontend/look/` holds the shared Portsmith appearance, including glass, lighting, boards,
and chat art. Pages load its CSS through `look/look.css`, whose imports keep the cascade
order explicit. `frontend/styles/` holds the page layouts and shared components. Pages link
those sheets directly, and the server derives each generated wide stylesheet from those links.

**Start here**

- Change the upload form or target choices in [`setup.js`](../src/mission_control_next/frontend/new-check/setup.js).
- Change the run controls or stage selection in [`journey-page.js`](../src/mission_control_next/frontend/workbench/journey-page.js).
- Change shared navigation or its chrome in [`app-shell.js`](../src/mission_control_next/frontend/shared/app-shell.js).

### `tests/design-previews`

- [`README.md`](../tests/design-previews/README.md): How to use the optional local preview tooling.
- [`app_icon.py`](../tests/design-previews/app_icon.py): Draw Portsmith's desktop icons: the side panel's P on a tile of the app's dark green glass.
- [`app_proxy.py`](../tests/design-previews/app_proxy.py): Serve the real Portsmith app with a few extras for working on its look.
- [`serve.py`](../tests/design-previews/serve.py): Local server for the Portsmith redesign previews.

### `src/mission_control_next/frontend`

- [`__init__.py`](../src/mission_control_next/frontend/__init__.py): Serve the browser screens and their files from the installed app.
- [`manifest.json`](../src/mission_control_next/frontend/manifest.json): Identifies Portsmith and its icon to browsers.

### `src/mission_control_next/frontend/examples`

- [`mio.zip`](../src/mission_control_next/frontend/examples/mio.zip): The mio library as its authors publish it. Do not change it.
- [`shopping-total.zip`](../src/mission_control_next/frontend/examples/shopping-total.zip): The downloadable C example.
- [`thermal-drift-cpp.zip`](../src/mission_control_next/frontend/examples/thermal-drift-cpp.zip): The downloadable C++ example.

### `src/mission_control_next/frontend/fonts`

- [`BarlowCondensed-OFL.txt`](../src/mission_control_next/frontend/fonts/BarlowCondensed-OFL.txt): License for Barlow Condensed.
- [`IBMPlexMono-OFL.txt`](../src/mission_control_next/frontend/fonts/IBMPlexMono-OFL.txt): License for IBM Plex Mono.
- [`MartianMono-OFL.txt`](../src/mission_control_next/frontend/fonts/MartianMono-OFL.txt): License for Martian Mono.
- [`MartianMono-latin-ext.woff2`](../src/mission_control_next/frontend/fonts/MartianMono-latin-ext.woff2): Extended Latin glyphs for Martian Mono.
- [`MartianMono-latin.woff2`](../src/mission_control_next/frontend/fonts/MartianMono-latin.woff2): Latin glyphs for Martian Mono.
- [`Onest-OFL.txt`](../src/mission_control_next/frontend/fonts/Onest-OFL.txt): License for Onest.
- [`Onest-latin-ext.woff2`](../src/mission_control_next/frontend/fonts/Onest-latin-ext.woff2): Extended Latin glyphs for Onest.
- [`Onest-latin.woff2`](../src/mission_control_next/frontend/fonts/Onest-latin.woff2): Latin glyphs for Onest.
- [`barlow-condensed-latin-600-normal.woff2`](../src/mission_control_next/frontend/fonts/barlow-condensed-latin-600-normal.woff2): Semibold Barlow Condensed.
- [`barlow-condensed-latin-700-normal.woff2`](../src/mission_control_next/frontend/fonts/barlow-condensed-latin-700-normal.woff2): Bold Barlow Condensed.
- [`fonts.css`](../src/mission_control_next/frontend/fonts/fonts.css): Self-hosted typefaces for every page.
- [`ibm-plex-mono-latin-400-normal.woff2`](../src/mission_control_next/frontend/fonts/ibm-plex-mono-latin-400-normal.woff2): Regular IBM Plex Mono.
- [`ibm-plex-mono-latin-500-normal.woff2`](../src/mission_control_next/frontend/fonts/ibm-plex-mono-latin-500-normal.woff2): Medium IBM Plex Mono.
- [`ibm-plex-mono-latin-600-normal.woff2`](../src/mission_control_next/frontend/fonts/ibm-plex-mono-latin-600-normal.woff2): Semibold IBM Plex Mono.
- [`space-mono-OFL.txt`](../src/mission_control_next/frontend/fonts/space-mono-OFL.txt): License for Space Mono.
- [`space-mono-latin-400-normal.woff2`](../src/mission_control_next/frontend/fonts/space-mono-latin-400-normal.woff2): Regular Space Mono.
- [`space-mono-latin-700-normal.woff2`](../src/mission_control_next/frontend/fonts/space-mono-latin-700-normal.woff2): Bold Space Mono.
- [`zalando-sans-expanded-OFL.txt`](../src/mission_control_next/frontend/fonts/zalando-sans-expanded-OFL.txt): License for Zalando Sans Expanded.
- [`zalando-sans-expanded-latin-800-normal.woff2`](../src/mission_control_next/frontend/fonts/zalando-sans-expanded-latin-800-normal.woff2): Extra-bold Zalando Sans Expanded.

### `src/mission_control_next/frontend/images`

- [`board-traces.png`](../src/mission_control_next/frontend/images/board-traces.png): The shared circuit-trace artwork.
- [`portsmith-icon.png`](../src/mission_control_next/frontend/images/portsmith-icon.png): Shows Portsmith's icon on Linux, on a phone's home screen, and as a web app.
- [`portsmith-mark.png`](../src/mission_control_next/frontend/images/portsmith-mark.png): The Portsmith symbol used by app chrome.
- [`portsmith-tab.png`](../src/mission_control_next/frontend/images/portsmith-tab.png): Shows Portsmith's icon in a browser tab.
- [`portsmith-wordmark.png`](../src/mission_control_next/frontend/images/portsmith-wordmark.png): The full Portsmith logo.
- [`processor.webp`](../src/mission_control_next/frontend/images/processor.webp): The flat processor illustration.
- [`thermal-terminal-pulses.webp`](../src/mission_control_next/frontend/images/thermal-terminal-pulses.webp): The animated terminal artwork.
- [`thermal-terminal-still.webp`](../src/mission_control_next/frontend/images/thermal-terminal-still.webp): The still version of the terminal artwork.

### `src/mission_control_next/frontend/look`

- [`chat-core.js`](../src/mission_control_next/frontend/look/chat-core.js): The central instruments and voice effects in the chat.
- [`chat-instruments.js`](../src/mission_control_next/frontend/look/chat-instruments.js): The six live instruments in the chat.
- [`chat-readouts.js`](../src/mission_control_next/frontend/look/chat-readouts.js): Conversation and session readouts in the chat.
- [`chat-space.js`](../src/mission_control_next/frontend/look/chat-space.js): The background and distant particles in the chat.
- [`chat-sphere.js`](../src/mission_control_next/frontend/look/chat-sphere.js): The particle sphere, its core, and the near and far orbits in the chat.
- [`chat3d.js`](../src/mission_control_next/frontend/look/chat3d.js): The floating explanation chat used across pages.
- [`cpu3d.js`](../src/mission_control_next/frontend/look/cpu3d.js): The interactive processor on New Check, and processor floors in the Workbench.
- [`flag.js`](../src/mission_control_next/frontend/look/flag.js): Applies the shared look before any page paints.
- [`look-chat.js`](../src/mission_control_next/frontend/look/look-chat.js): Dresses the explanation dialog and its voice controls on every page.
- [`look-connections.js`](../src/mission_control_next/frontend/look/look-connections.js): Inline connection help and account artwork on Settings.
- [`look-foundation.css`](../src/mission_control_next/frontend/look/look-foundation.css): The earliest glass, lights and shared layout on every page.
- [`look-glass-and-processors.css`](../src/mission_control_next/frontend/look/look-glass-and-processors.css): Glass surfaces, the board floor, processor art and New Check titles.
- [`look-intake.js`](../src/mission_control_next/frontend/look/look-intake.js): Page chrome and New Check intake details.
- [`look-layout.css`](../src/mission_control_next/frontend/look/look-layout.css): Responsive sizing and alignment above the base look.
- [`look-motion.js`](../src/mission_control_next/frontend/look/look-motion.js): Tab and page transitions across pages.
- [`look-opening.css`](../src/mission_control_next/frontend/look/look-opening.css): The short opening opening.js plays the first time the desktop app opens.
- [`look-overrides.css`](../src/mission_control_next/frontend/look/look-overrides.css): The later look overrides across the five pages.
- [`look-page-details.css`](../src/mission_control_next/frontend/look/look-page-details.css): Page-specific headings, account help, dialogs and narrow-panel details.
- [`look-panels-and-controls.css`](../src/mission_control_next/frontend/look/look-panels-and-controls.css): Panel finishes, instrument controls and the project library.
- [`look-preview.js`](../src/mission_control_next/frontend/look/look-preview.js): Refreshes the look when a page is open under the preview relay.
- [`look-priority.css`](../src/mission_control_next/frontend/look/look-priority.css): The top normal layer for shared look and app rules.
- [`look-properties.css`](../src/mission_control_next/frontend/look/look-properties.css): Animated values the look shares on every page.
- [`look-stage-and-chat.css`](../src/mission_control_next/frontend/look/look-stage-and-chat.css): Workbench stage and terminal, shared controls, the chat projection.
- [`look-surfaces.js`](../src/mission_control_next/frontend/look/look-surfaces.js): Lights, titles, processor surfaces and board art across pages.
- [`look-workbench-and-dialogs.css`](../src/mission_control_next/frontend/look/look-workbench-and-dialogs.css): Comparisons, result pop-ups, terminal tools and the final Workbench layout.
- [`look-workbench.js`](../src/mission_control_next/frontend/look/look-workbench.js): Fits the Workbench and dresses its comparison, controls and terminal.
- [`matrix.js`](../src/mission_control_next/frontend/look/matrix.js): Dot-matrix headlines and labels across pages.
- [`opening.js`](../src/mission_control_next/frontend/look/opening.js): The short opening, the first time the desktop app opens New check.
- [`pace.js`](../src/mission_control_next/frontend/look/pace.js): Moves the decoration together, about 30 times a second, so it doesn't heat the computer.
- [`space.js`](../src/mission_control_next/frontend/look/space.js): The star field shared by the chat and page backdrops.
- [`stopped.css`](../src/mission_control_next/frontend/look/stopped.css): The stopped-app page from the design preview proxy.
- [`look.css`](../src/mission_control_next/frontend/look/look.css): The shared Portsmith look and its per-page styling.
- [`look.js`](../src/mission_control_next/frontend/look/look.js): Lighting, 3D surfaces and other effects across pages.

### `src/mission_control_next/frontend/new-check`

- [`index.html`](../src/mission_control_next/frontend/new-check/index.html): The New Check upload and setup page.
- [`setup.js`](../src/mission_control_next/frontend/new-check/setup.js): Uploads, platform picks and making the check, on New Check.

### `src/mission_control_next/frontend/projects`

- [`library-rows.js`](../src/mission_control_next/frontend/projects/library-rows.js): Project and run rows on New Check and Projects.
- [`projects.html`](../src/mission_control_next/frontend/projects/projects.html): The saved projects and run history page.
- [`projects.js`](../src/mission_control_next/frontend/projects/projects.js): The Projects library, run history, usage and project actions.

### `src/mission_control_next/frontend/settings`

- [`account-signin.js`](../src/mission_control_next/frontend/settings/account-signin.js): The pending provider sign-in on Settings.
- [`claude-settings.js`](../src/mission_control_next/frontend/settings/claude-settings.js): Claude connection options on Settings and the older Workspace.
- [`settings-page.js`](../src/mission_control_next/frontend/settings/settings-page.js): Mounts the Settings page and its connection controls.
- [`settings.html`](../src/mission_control_next/frontend/settings/settings.html): The provider connections and settings page.
- [`settings.js`](../src/mission_control_next/frontend/settings/settings.js): Settings: account, model and repo controls.

### `src/mission_control_next/frontend/shared`

- [`api-client.js`](../src/mission_control_next/frontend/shared/api-client.js): Talks to the web API for every page.
- [`app-shell.js`](../src/mission_control_next/frontend/shared/app-shell.js): Navigation and shared page chrome on every page.
- [`background-setting.js`](../src/mission_control_next/frontend/shared/background-setting.js): Does the background move: the star field, the circuit floor, the turning processor and the slow decoration around panels. Without a graphics card that took about 1.5 CPU cores on our test Mac, chat closed. Turned off in Settings, each is drawn once and holds still, like while the chat is open or the computer asks for reduced motion. The chat's own animation is a separate choice (chat-setting.js). Kept in this browser, starts on; look/flag.js reads it before first paint, and the drawing scripts read it from the page every frame.
- [`board-wires.js`](../src/mission_control_next/frontend/shared/board-wires.js): Decorative wires around panels, through the shared page shell.
- [`chat-hologram.js`](../src/mission_control_next/frontend/shared/chat-hologram.js): The canvas projection for the shared explanation chat.
- [`chat-presence.js`](../src/mission_control_next/frontend/shared/chat-presence.js): Mounts the explanation chat and its controls wherever a page opens the explainer.
- [`chat-setting.js`](../src/mission_control_next/frontend/shared/chat-setting.js): Is the chat on: its button at the foot of the side panel, the "Explain" buttons that open it, and its 3D scene. A slower computer, or someone who doesn't want it, can turn it off in Settings. Kept in this browser, starts on. Look/flag.js reads it before first paint, so the button never flashes then hides. Separately, the chat's animation can go off: the 3D scene and the moving sphere on its button. The chat then opens as a plain window, works the same, and its button shows a still icon. This is the part a slower computer finds hard.
- [`consent.js`](../src/mission_control_next/frontend/shared/consent.js): The separate source-sharing approval for model requests, in Workspace and Workbench.
- [`cpu.js`](../src/mission_control_next/frontend/shared/cpu.js): Processor and platform connections on New Check and Workbench.
- [`english-source.js`](../src/mission_control_next/frontend/shared/english-source.js): English source prep and downloads in the Workbench.
- [`environments.js`](../src/mission_control_next/frontend/shared/environments.js): Platform choices and labels for setup and run views.
- [`explainer.js`](../src/mission_control_next/frontend/shared/explainer.js): The saved-evidence question and answer panel in Workspace and Workbench.
- [`icons.js`](../src/mission_control_next/frontend/shared/icons.js): Line icons for controls and readouts across pages.
- [`layout.js`](../src/mission_control_next/frontend/shared/layout.js): Keeps the older Workspace layout module URL working.
- [`local-ram.js`](../src/mission_control_next/frontend/shared/local-ram.js): Local RAM reading on Workbench and in the usage dialog.
- [`platform-route.js`](../src/mission_control_next/frontend/shared/platform-route.js): Picked original and target platforms, in Workbench and Workspace.
- [`provider-marks.js`](../src/mission_control_next/frontend/shared/provider-marks.js): Account and model brand marks for Settings and Workbench.
- [`readable.js`](../src/mission_control_next/frontend/shared/readable.js): Readable saved records for Workspace evidence and the shared details controls.
- [`source-language.js`](../src/mission_control_next/frontend/shared/source-language.js): Remembers the Workbench source-language pick.
- [`ui.js`](../src/mission_control_next/frontend/shared/ui.js): DOM elements, controls and status helpers for every page.
- [`view-tools.js`](../src/mission_control_next/frontend/shared/view-tools.js): Scoped DOM queries, and keeping the reading position, in Workspace and Workbench.
- [`weather-setting.js`](../src/mission_control_next/frontend/shared/weather-setting.js): Does the chat show the weather. To show it we ask a public service which city this connection is in, then open-meteo.com for that city's forecast (web_api/weather.py). Turn it off in Settings and the chat never asks. Kept in this browser, starts on. A change in another tab arrives as a "storage" event and is passed on as "portsmith-weather".

### `src/mission_control_next/frontend/source-workspace`

- [`evidence.js`](../src/mission_control_next/frontend/source-workspace/evidence.js): The older Workspace's saved build and analysis evidence.
- [`memory.js`](../src/mission_control_next/frontend/source-workspace/memory.js): Project memory in the older Workspace and in Workbench consent reviews.
- [`results.js`](../src/mission_control_next/frontend/source-workspace/results.js): Finished project results on the older Workspace page.
- [`translation.js`](../src/mission_control_next/frontend/source-workspace/translation.js): Saved source translations and their review, older Workspace page.
- [`workspace-actions.js`](../src/mission_control_next/frontend/source-workspace/workspace-actions.js): Saves settings and sends reviewed actions in the older Workspace.
- [`workspace-execution.js`](../src/mission_control_next/frontend/source-workspace/workspace-execution.js): Plans, captured output and run controls in the older Workspace.
- [`workspace-page.js`](../src/mission_control_next/frontend/source-workspace/workspace-page.js): Mounts the older Workspace and loads the picked project and workflow.
- [`workspace-render.js`](../src/mission_control_next/frontend/source-workspace/workspace-render.js): The saved workflow and its visible panels in the older Workspace.
- [`workspace-source.js`](../src/mission_control_next/frontend/source-workspace/workspace-source.js): Source and editable plan drafts in the older Workspace.
- [`workspace-start.js`](../src/mission_control_next/frontend/source-workspace/workspace-start.js): Ties the older Workspace form and refresh controls to its saved workflow.
- [`workspace-steps.js`](../src/mission_control_next/frontend/source-workspace/workspace-steps.js): The manual Workspace step header and running operations.
- [`workspace.html`](../src/mission_control_next/frontend/source-workspace/workspace.html): The older manual project Workspace page.
- [`workspace.js`](../src/mission_control_next/frontend/source-workspace/workspace.js): Manual review and run controls on the older Workspace page.

### `src/mission_control_next/frontend/styles`

- [`baseline-checks.css`](../src/mission_control_next/frontend/styles/baseline-checks.css): Workbench: original baseline review, check list, source previews.
- [`build-board.css`](../src/mission_control_next/frontend/styles/build-board.css): Workbench: build phases, runner readouts, build history.
- [`comparison.css`](../src/mission_control_next/frontend/styles/comparison.css): Provider comparison panels and verdicts, Projects and Workbench.
- [`connections.css`](../src/mission_control_next/frontend/styles/connections.css): Settings: connection cards and account controls.
- [`console-shell.css`](../src/mission_control_next/frontend/styles/console-shell.css): The shared navigation rail and shell on every page.
- [`dialogs.css`](../src/mission_control_next/frontend/styles/dialogs.css): Shared dialogs, consent forms and review panels.
- [`evidence-shelf.css`](../src/mission_control_next/frontend/styles/evidence-shelf.css): Workbench: saved evidence lists, shelves, case outputs.
- [`instruments.css`](../src/mission_control_next/frontend/styles/instruments.css): Shared processor, telemetry and status instruments.
- [`intake-glass.css`](../src/mission_control_next/frontend/styles/intake-glass.css): New Check: upload and intake panels.
- [`journey.css`](../src/mission_control_next/frontend/styles/journey.css): Guided-check setup and run layouts, New Check and Workbench.
- [`mission-console.css`](../src/mission_control_next/frontend/styles/mission-console.css): Workbench workflow and activity readouts.
- [`panel-header.css`](../src/mission_control_next/frontend/styles/panel-header.css): Panel headings and route labels, Settings, Projects, Workbench.
- [`porting.css`](../src/mission_control_next/frontend/styles/porting.css): Shared project and porting workflow pieces.
- [`projects.css`](../src/mission_control_next/frontend/styles/projects.css): Projects: library rows and saved-run history.
- [`setup.css`](../src/mission_control_next/frontend/styles/setup.css): New Check: form, upload area, platform controls.
- [`smoked-glass.css`](../src/mission_control_next/frontend/styles/smoked-glass.css): Shared panels, surfaces and status chrome.
- [`source-reader.css`](../src/mission_control_next/frontend/styles/source-reader.css): Workbench: source tree, file reader, line notes.
- [`stage-art.css`](../src/mission_control_next/frontend/styles/stage-art.css): Workbench stage diagrams and animated signals.
- [`style.css`](../src/mission_control_next/frontend/styles/style.css): Shared fonts, page defaults, forms and accessibility patterns.
- [`terminal.css`](../src/mission_control_next/frontend/styles/terminal.css): Workbench terminal: output, commands, replay controls.
- [`titles.css`](../src/mission_control_next/frontend/styles/titles.css): Page titles and shared display type.
- [`workbench-design.css`](../src/mission_control_next/frontend/styles/workbench-design.css): Instrument panels and guided-check cards, Workbench and nearby pages.
- [`workbench-dialogs.css`](../src/mission_control_next/frontend/styles/workbench-dialogs.css): Workbench: decision, model and evidence dialogs.
- [`workbench-frame.css`](../src/mission_control_next/frontend/styles/workbench-frame.css): Workbench header, layout frame and narrow layouts.
- [`workbench-results.css`](../src/mission_control_next/frontend/styles/workbench-results.css): Workbench results, outcome cards and finish controls.

### `src/mission_control_next/frontend/workbench`

- [`baseline-controls.js`](../src/mission_control_next/frontend/workbench/baseline-controls.js): Baseline commands, case picks and approval controls in the Workbench.
- [`board-art.js`](../src/mission_control_next/frontend/workbench/board-art.js): Dot patterns, plates and other build-board art in the Workbench.
- [`build-board.js`](../src/mission_control_next/frontend/workbench/build-board.js): Build stages and recorded runner measurements in the Workbench.
- [`build-history.js`](../src/mission_control_next/frontend/workbench/build-history.js): Switch between saved build attempts.
- [`check-observations.js`](../src/mission_control_next/frontend/workbench/check-observations.js): Observed case outputs for comparisons and reports.
- [`check-report.js`](../src/mission_control_next/frontend/workbench/check-report.js): The check report, with recorded cases and evidence links.
- [`check-tracks.js`](../src/mission_control_next/frontend/workbench/check-tracks.js): Pairs original and target checks for outcome displays.
- [`accept-ahead.js`](../src/mission_control_next/frontend/workbench/accept-ahead.js): What someone may accept when approving a target run, before it runs. No drawing here.
- [`comparison-overview.js`](../src/mission_control_next/frontend/workbench/comparison-overview.js): The provider comparison and per-run evidence.
- [`evidence-dialog.js`](../src/mission_control_next/frontend/workbench/evidence-dialog.js): Shared evidence panel for Workbench and explanation views.
- [`evidence-shelf.js`](../src/mission_control_next/frontend/workbench/evidence-shelf.js): Lists and links for saved run evidence.
- [`execution-review.js`](../src/mission_control_next/frontend/workbench/execution-review.js): The exact run plan and review controls.
- [`journey-actions.js`](../src/mission_control_next/frontend/workbench/journey-actions.js): Sends reviewed decisions and shows the request controls.
- [`journey-copy.js`](../src/mission_control_next/frontend/workbench/journey-copy.js): Status and decision text for guided-check views.
- [`journey-decisions.js`](../src/mission_control_next/frontend/workbench/journey-decisions.js): The current decision and earlier recorded stages.
- [`journey-evidence.js`](../src/mission_control_next/frontend/workbench/journey-evidence.js): Mounts the evidence shelf, terminal and reading position.
- [`journey-history.js`](../src/mission_control_next/frontend/workbench/journey-history.js): Saved run history and machine details.
- [`journey-page.js`](../src/mission_control_next/frontend/workbench/journey-page.js): Mounts the Workbench and coordinates its saved run state and actions.
- [`journey-rail.js`](../src/mission_control_next/frontend/workbench/journey-rail.js): Fits and animates the decisions rail.
- [`journey-refresh.js`](../src/mission_control_next/frontend/workbench/journey-refresh.js): Polls saved run state and updates the view.
- [`journey.html`](../src/mission_control_next/frontend/workbench/journey.html): The guided run's Workbench page.
- [`model-picker.js`](../src/mission_control_next/frontend/workbench/model-picker.js): Model picking and provider comparison setup.
- [`patch-readout.js`](../src/mission_control_next/frontend/workbench/patch-readout.js): Proposed file edits and line counts.
- [`retention.js`](../src/mission_control_next/frontend/workbench/retention.js): Save, discard and download actions for finished checks.
- [`reviews.js`](../src/mission_control_next/frontend/workbench/reviews.js): Review dialogs for source sharing, plans and decisions.
- [`run-activity.js`](../src/mission_control_next/frontend/workbench/run-activity.js): Events and timestamps for the activity and terminal views.
- [`run-circuit.js`](../src/mission_control_next/frontend/workbench/run-circuit.js): Ties processor and stage lights to the current run phase.
- [`run-usage.js`](../src/mission_control_next/frontend/workbench/run-usage.js): Run timing and provider usage on Workbench, Projects and Settings.
- [`source-reader.js`](../src/mission_control_next/frontend/workbench/source-reader.js): The saved file tree and source contents.
- [`stage-art.js`](../src/mission_control_next/frontend/workbench/stage-art.js): Draws and updates the stage diagrams.
- [`terminal-replay.js`](../src/mission_control_next/frontend/workbench/terminal-replay.js): Replay of saved terminal evidence.
- [`terminal.js`](../src/mission_control_next/frontend/workbench/terminal.js): Commands, output and error details in the terminal.
- [`workbench-view.js`](../src/mission_control_next/frontend/workbench/workbench-view.js): Display state and safe controls from the saved run.
- [`workflow-readout.js`](../src/mission_control_next/frontend/workbench/workflow-readout.js): Saved run stages and the next work.

## The web API

**Start here**

- Add or change a read endpoint in [`reads.py`](../src/mission_control_next/web_api/reads.py).
- Add a page action or change its input in [`actions.py`](../src/mission_control_next/web_api/actions.py), [`requests.py`](../src/mission_control_next/web_api/requests.py).
- Change status, download responses, or error wording in [`answers.py`](../src/mission_control_next/web_api/answers.py).

### `src/mission_control_next`

- [`__init__.py`](../src/mission_control_next/__init__.py): Local C/C++ portability app.

### `src/mission_control_next/application`

- [`__init__.py`](../src/mission_control_next/application/__init__.py): Shared entry points for the web API and the command line.
- [`checks.py`](../src/mission_control_next/application/checks.py): Start and run guided checks and model comparisons.
- [`connections.py`](../src/mission_control_next/application/connections.py): Sign-ins, repos, and which build helper to use.
- [`exports.py`](../src/mission_control_next/application/exports.py): Reports and source downloads.
- [`model_requests.py`](../src/mission_control_next/application/model_requests.py): Ask for, and reopen, model advice, notes and explanations.
- [`project_data.py`](../src/mission_control_next/application/project_data.py): Inspect, save and reopen projects and their saved views.
- [`repairs.py`](../src/mission_control_next/application/repairs.py): Review and accept model-proposed changes.
- [`runs.py`](../src/mission_control_next/application/runs.py): Plan, approve, run and reopen baseline and target work.
- [`workspace.py`](../src/mission_control_next/application/workspace.py): Set up a workspace, say what this computer can do.

### `src/mission_control_next/web_api`

- [`__init__.py`](../src/mission_control_next/web_api/__init__.py): Serves the browser pages and the local HTTP API.
- [`actions.py`](../src/mission_control_next/web_api/actions.py): Actions a page may ask for, by name, and the one function behind each.
- [`answers.py`](../src/mission_control_next/web_api/answers.py): How we answer the browser: the bytes, and the words of an error.
- [`public_data.py`](../src/mission_control_next/web_api/public_data.py): What account info may leave the app. Private bindings stay in services and storage.
- [`reads.py`](../src/mission_control_next/web_api/reads.py): What a page can ask for: one small function per address.
- [`requests.py`](../src/mission_control_next/web_api/requests.py): The shape of every request the browser may send, checked before any work.
- [`server.py`](../src/mission_control_next/web_api/server.py): The local web server: FastAPI, this computer only.
- [`voice.py`](../src/mission_control_next/web_api/voice.py): The chat's natural voice, made on this computer.
- [`voice_process.py`](../src/mission_control_next/web_api/voice_process.py): Text -> speech, in its own process. Started only by `voice.py`.
- [`weather.py`](../src/mission_control_next/web_api/weather.py): Weather for the chat's side panel.

## File handling

**Start here**

- Change the accepted types or archive safety checks in [`policy.py`](../src/mission_control_next/file_handling/policy.py), [`validation.py`](../src/mission_control_next/file_handling/validation.py).
- Change what inspection discovers in a project in [`inspection.py`](../src/mission_control_next/project_analysis/inspection.py).
- Change a source export or its saved identity in [`source_export.py`](../src/mission_control_next/file_handling/source_export.py).

### `src/mission_control_next/file_handling`

- [`__init__.py`](../src/mission_control_next/file_handling/__init__.py): Uploads in, project files out.
- [`archives.py`](../src/mission_control_next/file_handling/archives.py): Zip downloads, same bytes every time. Nothing unpacked, nothing run.
- [`downloads.py`](../src/mission_control_next/file_handling/downloads.py): Save downloads to the workspace unless a path is given.
- [`encodings.py`](../src/mission_control_next/file_handling/encodings.py): Source saved in an older encoding -> read it as what it is, keep a UTF-8 copy.
- [`policy.py`](../src/mission_control_next/file_handling/policy.py): The one C/C++ file-name policy everything uses.
- [`source_export.py`](../src/mission_control_next/file_handling/source_export.py): Source zips tied to exact saved revisions.
- [`validation.py`](../src/mission_control_next/file_handling/validation.py): Upload checks only: nothing unpacked, inspected or stored here.

### `src/mission_control_next/project_analysis`

- [`__init__.py`](../src/mission_control_next/project_analysis/__init__.py): Look at a project's layout, and this computer's hardware.
- [`hardware.py`](../src/mission_control_next/project_analysis/hardware.py): Optional RAM reading of the computer running the app. Never an estimate for the project.
- [`inspection.py`](../src/mission_control_next/project_analysis/inspection.py): Look at a project as data. No compiler, script, import or shell runs.

## Clang

**Start here**

- Change what Clang checks on a selected target in [`analysis.py`](../src/mission_control_next/llvm_clang/analysis.py), [`local_analysis.py`](../src/mission_control_next/llvm_clang/local_analysis.py).
- Change a saved diagnostic or its display in [`diagnostics.py`](../src/mission_control_next/llvm_clang/diagnostics.py).
- Change which source edits preserve symbol bindings in [`translation_symbols.py`](../src/mission_control_next/llvm_clang/translation_symbols.py), [`translation_tokens.py`](../src/mission_control_next/llvm_clang/translation_tokens.py).

### `src/mission_control_next/llvm_clang`

- [`__init__.py`](../src/mission_control_next/llvm_clang/__init__.py): Compiler messages, object files, and C/C++ translation details.
- [`analysis.py`](../src/mission_control_next/llvm_clang/analysis.py): Reviewed analysis of the unchanged source on the target, same run and evidence engine.
- [`diagnostics.py`](../src/mission_control_next/llvm_clang/diagnostics.py): Fixed views of signed-in compiler output and saved IR.
- [`local_analysis.py`](../src/mission_control_next/llvm_clang/local_analysis.py): Syntax-only messages, bounded. Never runs uploaded code or build scripts.
- [`machine_facts.py`](../src/mission_control_next/llvm_clang/machine_facts.py): How two machines differ, as the local Clang says. Nothing built, no project read.
- [`reported_paths.py`](../src/mission_control_next/llvm_clang/reported_paths.py): Where a file Clang named is, without contacting another computer.
- [`only_these_folders.py`](../src/mission_control_next/llvm_clang/only_these_folders.py): Tell this computer's Clang nothing exists but the folders it's given.
- [`platform_differences.py`](../src/mission_control_next/llvm_clang/platform_differences.py): Read each file as both computers' compilers would, report only what's new on the second.
- [`object_probe.py`](../src/mission_control_next/llvm_clang/object_probe.py): Run a freestanding Clang object probe in a locked-down Linux filesystem.
- [`stand_in_cpp.py`](../src/mission_control_next/llvm_clang/stand_in_cpp.py): A stand-in for the C++ standard library: declarations of the most-used parts.
- [`stand_in_headers.py`](../src/mission_control_next/llvm_clang/stand_in_headers.py): Small stand-ins for system headers, so a file can be read as the other computer's compiler would.
- [`symbol_probe.py`](../src/mission_control_next/llvm_clang/symbol_probe.py): Isolated libclang reader. No linking, no build scripts, nothing run.
- [`translation_symbols.py`](../src/mission_control_next/llvm_clang/translation_symbols.py): Bounded syntax and binding checks for translation. Never builds or runs.
- [`translation_tokens.py`](../src/mission_control_next/llvm_clang/translation_tokens.py): Careful C/C++ token spans for translation-only edits (UTF-8 byte offsets).

## AI shared, Codex, and Claude

**Start here**

- Change sign-in or model choices in [`login.py`](../src/mission_control_next/ai/shared/login.py), [`catalog.py`](../src/mission_control_next/ai/shared/catalog.py).
- Change the evidence a model sees in [`context_memory.py`](../src/mission_control_next/ai/shared/context_memory.py), [`repair.py`](../src/mission_control_next/workflow/repairs/repair.py).
- Change usage, cancellation, or delivery tracking in [`runtime.py`](../src/mission_control_next/ai/shared/runtime.py), [`usage.py`](../src/mission_control_next/ai/shared/usage.py).

### `src/mission_control_next/ai`

- [`__init__.py`](../src/mission_control_next/ai/__init__.py): Model features and the ways we talk to providers.

### `src/mission_control_next/ai/claude`

- [`__init__.py`](../src/mission_control_next/ai/claude/__init__.py): Claude: the Messages API and Claude Code.
- [`api.py`](../src/mission_control_next/ai/claude/api.py): The Claude Messages API. No subscription tokens, no borrowed sign-ins.
- [`cli.py`](../src/mission_control_next/ai/claude/cli.py): Run the official Claude Code program. Its own login holds every credential.

### `src/mission_control_next/ai/codex`

- [`__init__.py`](../src/mission_control_next/ai/codex/__init__.py): The Codex account and approved Codex requests.
- [`client.py`](../src/mission_control_next/ai/codex/client.py): The user's own Codex connection for structured answers. No project tools.
- [`codex_model_policy.json`](../src/mission_control_next/ai/codex/codex_model_policy.json): The Codex model selection policy available to the workspace.
- [`connection.py`](../src/mission_control_next/ai/codex/connection.py): The user's own Codex account and the official sign-in steps.
- [`policy.py`](../src/mission_control_next/ai/codex/policy.py): The reviewed "no tools" client policy, read without importing anything.
- [`repair_session.py`](../src/mission_control_next/ai/codex/repair_session.py): One Codex app-server turn, tools off. Status reads never start a turn.
- [`test_planner.py`](../src/mission_control_next/ai/codex/test_planner.py): Codex for test ideas only: input-only tests, never runs or edits anything.

### `src/mission_control_next/ai/shared`

- [`__init__.py`](../src/mission_control_next/ai/shared/__init__.py): Model evidence, provider settings and request handling, shared.
- [`catalog.py`](../src/mission_control_next/ai/shared/catalog.py): Model lists from the picked account or client, without starting a turn.
- [`context_memory.py`](../src/mission_control_next/ai/shared/context_memory.py): Limit memory before consent, freeze it in the request record, replay it on reopen.
- [`english_source.py`](../src/mission_control_next/ai/shared/english_source.py): English reading copies of saved text, for the Files tab and zip downloads.
- [`events.py`](../src/mission_control_next/ai/shared/events.py): Live model activity inside this process. Never starts a provider or a run.
- [`explanation.py`](../src/mission_control_next/ai/shared/explanation.py): Questions about the source, with links back, through the shared provider and consent steps.
- [`login.py`](../src/mission_control_next/ai/shared/login.py): Browser sign-in the user starts. Only the official client touches its credentials.
- [`model_operations.py`](../src/mission_control_next/ai/shared/model_operations.py): Background model jobs that survive and can be canceled, on top of the existing services.
- [`pricing.py`](../src/mission_control_next/ai/shared/pricing.py): Rough API token cost from local receipts. Rates checked 2026-11-25.
- [`process_io.py`](../src/mission_control_next/ai/shared/process_io.py): Bounded IO for trusted provider CLIs only. Never gets project commands.
- [`reading_view.py`](../src/mission_control_next/ai/shared/reading_view.py): Optional English notes tied to the source. Nothing changed, nothing run.
- [`runtime.py`](../src/mission_control_next/ai/shared/runtime.py): One-use model attempts that survive, plus per-request cancel and progress.
- [`translation.py`](../src/mission_control_next/ai/shared/translation.py): Source translations saved in the past: reopening and re-checking them.
- [`usage.py`](../src/mission_control_next/ai/shared/usage.py): Only provider-reported usage fields reach the workbench.

## GitHub builds

**Start here**

- Change an account or repository selection in [`account.py`](../src/mission_control_next/github/account.py), [`repository.py`](../src/mission_control_next/github/repository.py).
- Trace dispatch, status, or downloaded artifacts in [`jobs.py`](../src/mission_control_next/github/jobs.py), [`artifacts.py`](../src/mission_control_next/github/artifacts.py).
- Change a build-helper contract only through the release procedure in [`CONTRIBUTING.md`](../CONTRIBUTING.md), [`wire.py`](../src/mission_control_next/github/wire.py), [`project_ci.py`](../src/mission_control_next/github/worker_template/backend/app/project_ci.py).

### `src/mission_control_next/github`

- [`__init__.py`](../src/mission_control_next/github/__init__.py): Repos, workers, runs on GitHub, and getting the build evidence back.
- [`account.py`](../src/mission_control_next/github/account.py): GitHub sign-in, explicit. Never switches accounts on its own.
- [`artifacts.py`](../src/mission_control_next/github/artifacts.py): Read signed-in CI artifacts as bounded data before writing any file.
- [`data.py`](../src/mission_control_next/github/data.py): Data-only run identities, and refusing duplicate keys.
- [`jobs.py`](../src/mission_control_next/github/jobs.py): Runs on GitHub: the published worker as is, the existing gh sign-in, exact run receipts.
- [`repository.py`](../src/mission_control_next/github/repository.py): Picking the private build repo, and its saved worker binding.
- [`wire.py`](../src/mission_control_next/github/wire.py): The data-only Clang run contract. Uploaded code runs on GitHub only.
- [`worker.py`](../src/mission_control_next/github/worker.py): One worker per picked private repo. Only published after review.
- [`worker_provenance.json`](../src/mission_control_next/github/worker_provenance.json): The current build helper's expected fingerprints.

### `src/mission_control_next/github/worker_template/.github/workflows`

- [`byteorder-repaired-build.yml`](../src/mission_control_next/github/worker_template/.github/workflows/byteorder-repaired-build.yml): Runs the published build helper on approved GitHub runners.

### `src/mission_control_next/github/worker_template/backend/app`

- [`project_ci.py`](../src/mission_control_next/github/worker_template/backend/app/project_ci.py): Data-only, reusable Clang execution contract. Uploaded code runs on GitHub only.
- [`project_execution_data.py`](../src/mission_control_next/github/worker_template/backend/app/project_execution_data.py): Canonical data-only execution identities and duplicate-key rejection.
- [`project_suite.py`](../src/mission_control_next/github/worker_template/backend/app/project_suite.py): Exact existing bounded CTest suite reader for the shared producer.
- [`worker_data.py`](../src/mission_control_next/github/worker_template/backend/app/worker_data.py): Shared bounded data primitives; no host records, scanner or execution.

### `src/mission_control_next/github/worker_template/tools/ci`

- [`project_execution.py`](../src/mission_control_next/github/worker_template/tools/ci/project_execution.py): Remote-only producer for reviewed project data; no host-side project execution.
- [`project_process.py`](../src/mission_control_next/github/worker_template/tools/ci/project_process.py): Bounded remote process capture, with an explicit credential-free environment.

### `src/mission_control_next/github/worker_versions`

- [`worker_build_links_v15.zip`](../src/mission_control_next/github/worker_versions/worker_build_links_v15.zip): The worker from the artifact linking release.
- [`worker_cleanup_v7.zip`](../src/mission_control_next/github/worker_versions/worker_cleanup_v7.zip): The worker from the build cleanup release.
- [`worker_conan_sdk_v8.zip`](../src/mission_control_next/github/worker_versions/worker_conan_sdk_v8.zip): The worker with the Conan SDK build path.
- [`worker_deps_v5.zip`](../src/mission_control_next/github/worker_versions/worker_deps_v5.zip): The worker from the dependency planning release.
- [`worker_large_source_v12.zip`](../src/mission_control_next/github/worker_versions/worker_large_source_v12.zip): The worker from the expanded-source release.
- [`worker_legacy_v1.zip`](../src/mission_control_next/github/worker_versions/worker_legacy_v1.zip): The first released worker.
- [`worker_library_tests_v13.zip`](../src/mission_control_next/github/worker_versions/worker_library_tests_v13.zip): The worker from the library test release.
- [`worker_longer_limits_v11.zip`](../src/mission_control_next/github/worker_versions/worker_longer_limits_v11.zip): The worker with longer execution allowances.
- [`worker_longer_logs_v14.zip`](../src/mission_control_next/github/worker_versions/worker_longer_logs_v14.zip): The worker with increased log limits.
- [`worker_native_v2.zip`](../src/mission_control_next/github/worker_versions/worker_native_v2.zip): The worker with native build support.
- [`worker_package_v6.zip`](../src/mission_control_next/github/worker_versions/worker_package_v6.zip): The worker from the package support release.
- [`worker_platforms_v9.zip`](../src/mission_control_next/github/worker_versions/worker_platforms_v9.zip): The worker from the expanded-platform release.
- [`worker_runtime_evidence_v18b.zip`](../src/mission_control_next/github/worker_versions/worker_runtime_evidence_v18b.zip): The worker that kept runtime evidence, the release before v19.
- [`worker_larger_projects_v19.zip`](../src/mission_control_next/github/worker_versions/worker_larger_projects_v19.zip): The worker for larger projects, installed on 1 December.
- [`worker_more_projects_v21.zip`](../src/mission_control_next/github/worker_versions/worker_more_projects_v21.zip): The worker for more projects, installed on 3 December.
- [`worker_results_that_fit_v22.zip`](../src/mission_control_next/github/worker_versions/worker_results_that_fit_v22.zip): The worker that keeps results that fit, installed on 3 December.
- [`worker_whole_test_output_v23.zip`](../src/mission_control_next/github/worker_versions/worker_whole_test_output_v23.zip): The worker that keeps what a passing test prints, written on 4 December and never installed by itself.
- [`worker_sdk_v3.zip`](../src/mission_control_next/github/worker_versions/worker_sdk_v3.zip): The worker with the SDK build path.
- [`worker_selected_checks_v10.zip`](../src/mission_control_next/github/worker_versions/worker_selected_checks_v10.zip): The worker with selected checks.
- [`worker_staticcrt_v4.zip`](../src/mission_control_next/github/worker_versions/worker_staticcrt_v4.zip): The worker with the static runtime build path.
- [`worker_windows_msvc_mode_v16.zip`](../src/mission_control_next/github/worker_versions/worker_windows_msvc_mode_v16.zip): The worker from the Windows MSVC mode release.

## Storage

**Start here**

- Change a saved project, revision, or library entry in [`project_store.py`](../src/mission_control_next/storage/project_store.py), [`library.py`](../src/mission_control_next/storage/library.py).
- Change workflow record identity or visibility in [`journal.py`](../src/mission_control_next/workflow/records/journal.py), [`workflow_scope.py`](../src/mission_control_next/storage/workflow_scope.py).
- Change what project memory can be retrieved in [`memory.py`](../src/mission_control_next/storage/memory.py).

### `src/mission_control_next/storage`

- [`__init__.py`](../src/mission_control_next/storage/__init__.py): Projects, revisions, settings and build data, saved in the workspace.
- [`build_cache.py`](../src/mission_control_next/storage/build_cache.py): Cache of good builds, kept apart from run history.
- [`database.py`](../src/mission_control_next/storage/database.py): The app's own database. No old-store imports, no old migrations.
- [`host_files.py`](../src/mission_control_next/storage/host_files.py): Check private app and account files really are private on this computer.
- [`identities.py`](../src/mission_control_next/storage/identities.py): App record identities, with versions. Not the worker's wire format.
- [`library.py`](../src/mission_control_next/storage/library.py): Private drafts, saved projects, and run summaries with no source in them.
- [`memory.py`](../src/mission_control_next/storage/memory.py): Read-only word search over one project's saved journal.
- [`project_store.py`](../src/mission_control_next/storage/project_store.py): Save a project in one go, never changed after.
- [`settings.py`](../src/mission_control_next/storage/settings.py): Private workspace choices. Sign-ins stay with the official clients.
- [`workflow_scope.py`](../src/mission_control_next/storage/workflow_scope.py): Per-request comparison scopes over the saved journal.

### `src/mission_control_next/storage/migrations`

- [`001_foundation.sql`](../src/mission_control_next/storage/migrations/001_foundation.sql): Creates the initial workspace database tables.
- [`002_intake.sql`](../src/mission_control_next/storage/migrations/002_intake.sql): Adds project intake, source revisions, and saved file data.
- [`003_baseline.sql`](../src/mission_control_next/storage/migrations/003_baseline.sql): Adds the saved record and evidence structures used by workflows.
- [`004_project_library.sql`](../src/mission_control_next/storage/migrations/004_project_library.sql): Adds the saved project library and draft tracking.

### `src/mission_control_next/workflow/records`

- [`__init__.py`](../src/mission_control_next/workflow/records/__init__.py): Workflow history and usage receipts.
- [`journal.py`](../src/mission_control_next/workflow/records/journal.py): Append-only journal and one-use claims, in the intake database.
- [`run_usage.py`](../src/mission_control_next/workflow/records/run_usage.py): Per-branch accounting from local receipts. Contacts no provider.

## Reports

**Start here**

- Change the current Workbench downloads or evidence bundle in [`journey_report.py`](../src/mission_control_next/reports/journey_report.py).
- Change what a new check's report says, and in what order, in [`answer_first.py`](../src/mission_control_next/reports/answer_first.py).
- Change the older Workspace PDF in [`pdf.py`](../src/mission_control_next/reports/pdf.py).
- Change the result language or comparison status in [`outcomes.py`](../src/mission_control_next/reports/outcomes.py).

### `src/mission_control_next/reports`

- [`__init__.py`](../src/mission_control_next/reports/__init__.py): Sum up saved outcomes, make the PDF reports.
- [`answer_first.py`](../src/mission_control_next/reports/answer_first.py): What a check's report says first: the answer, why, what changed, and each check by name.
- [`journey_report.py`](../src/mission_control_next/reports/journey_report.py): Outcome-first reports, made on their own. Finishing and verifying are separate things.
- [`outcomes.py`](../src/mission_control_next/reports/outcomes.py): A branch's outcome, from its revision and the checks it ran.
- [`pdf.py`](../src/mission_control_next/reports/pdf.py): PDF reports from saved evidence, partial work included.

### `src/mission_control_next/reports/fonts`

- [`NotoSans-Bold.ttf`](../src/mission_control_next/reports/fonts/NotoSans-Bold.ttf): Bold report labels and headings.
- [`NotoSans-Regular.ttf`](../src/mission_control_next/reports/fonts/NotoSans-Regular.ttf): Regular report text.
- [`NotoSansMono-Regular.ttf`](../src/mission_control_next/reports/fonts/NotoSansMono-Regular.ttf): Report examples, commands, and code text.
- [`OFL.txt`](../src/mission_control_next/reports/fonts/OFL.txt): The license for the report fonts.
- [`PROVENANCE.md`](../src/mission_control_next/reports/fonts/PROVENANCE.md): The sources and versions of the embedded report fonts.

## The guided check

**Start here**

- Change the baseline evidence, test menu, or approved plan in [`planner.py`](../src/mission_control_next/baseline_creation/planner.py), [`guided_checks.py`](../src/mission_control_next/baseline_creation/guided_checks.py).
- Change the guided check's decisions or progress in [`journey.py`](../src/mission_control_next/workflow/guided/journey.py), [`target.py`](../src/mission_control_next/workflow/runs/target.py).
- Change candidate approval, revision history, or verification in [`repair.py`](../src/mission_control_next/workflow/repairs/repair.py), [`revisions.py`](../src/mission_control_next/workflow/repairs/revisions.py), [`verification.py`](../src/mission_control_next/workflow/runs/verification.py).

### `src/mission_control_next/baseline_creation`

- [`__init__.py`](../src/mission_control_next/baseline_creation/__init__.py): Plan portability checks, record expected output on the original platform.
- [`capture_kit.py`](../src/mission_control_next/baseline_creation/capture_kit.py): Entry point packaged inside a project-specific, standard-library Python capture kit.
- [`cmake_reading.py`](../src/mission_control_next/baseline_creation/cmake_reading.py): Read a CMake project's tests the way a person would. Runs nothing.
- [`dependencies.py`](../src/mission_control_next/baseline_creation/dependencies.py): Declared dependencies and short official package-manager docs.
- [`guided_checks.py`](../src/mission_control_next/baseline_creation/guided_checks.py): The bounded list of checks shown in the guided workbench.
- [`observations.py`](../src/mission_control_next/baseline_creation/observations.py): Freeze what really happened on the original platform, with the full test list.
- [`planner.py`](../src/mission_control_next/baseline_creation/planner.py): Saved inspection -> original-platform commands to review. Starts nothing.
- [`portable_format.py`](../src/mission_control_next/baseline_creation/portable_format.py): Portable observations shared verbatim with the original-machine capture kit.
- [`real_projects.py`](../src/mission_control_next/baseline_creation/real_projects.py): What a real repo needs before it can be planned like one of the examples.

### `src/mission_control_next/workflow`

- [`__init__.py`](../src/mission_control_next/workflow/__init__.py): Runs, model comparisons, review decisions and verification.
- [`process_io.py`](../src/mission_control_next/workflow/process_io.py): Keeps the old provider-process import path working for the build helper.

### `src/mission_control_next/workflow/guided`

- [`__init__.py`](../src/mission_control_next/workflow/guided/__init__.py): Guided checks and their original-platform evidence.
- [`journey.py`](../src/mission_control_next/workflow/guided/journey.py): The three-decision guided check, shared by both provider adapters.
- [`journey_execution.py`](../src/mission_control_next/workflow/guided/journey_execution.py): One bounded original capture, or one combined target build/test/collect.
- [`why_stopped.py`](../src/mission_control_next/workflow/guided/why_stopped.py): Why a run that didn't pass stopped a check, for cases that used to just say it failed.
- [`journey_explanation.py`](../src/mission_control_next/workflow/guided/journey_explanation.py): Read-only, branch-scoped context for a question about a saved file.
- [`original_recheck.py`](../src/mission_control_next/workflow/guided/original_recheck.py): Original-platform evidence for the exact accepted repair and frozen contract.
- [`portable_baseline.py`](../src/mission_control_next/workflow/guided/portable_baseline.py): Swap an original capture without giving run or provider access.

### `src/mission_control_next/workflow/repairs`

- [`__init__.py`](../src/mission_control_next/workflow/repairs/__init__.py): Reviewed repair proposals and candidate revisions.
- [`repair.py`](../src/mission_control_next/workflow/repairs/repair.py): Repair proposals tied to evidence. Nothing applied, nothing run.
- [`repair_delivery.py`](../src/mission_control_next/workflow/repairs/repair_delivery.py): Deliver one reviewed request, even across workbench restarts.
- [`revisions.py`](../src/mission_control_next/workflow/repairs/revisions.py): Turn an accepted Codex candidate into a new fixed revision.

### `src/mission_control_next/workflow/runs`

- [`__init__.py`](../src/mission_control_next/workflow/runs/__init__.py): Approve, run and verify baseline and target work.
- [`cancellation.py`](../src/mission_control_next/workflow/runs/cancellation.py): Cancel exactly one existing run, as reviewed. Never dispatch, never force.
- [`execution.py`](../src/mission_control_next/workflow/runs/execution.py): Review, one-use dispatch, catching up, evidence import and frozen reopening.
- [`reviews.py`](../src/mission_control_next/workflow/runs/reviews.py): Saved review display, and renewing a target approval when only its expiry changed.
- [`run_progress.py`](../src/mission_control_next/workflow/runs/run_progress.py): The approved GitHub run's job steps -> local progress events.
- [`target.py`](../src/mission_control_next/workflow/runs/target.py): Target builds (accepted or unchanged source) and frozen verification, through the shared worker.
- [`verification.py`](../src/mission_control_next/workflow/runs/verification.py): Redo the published worker comparison from signed-in, frozen evidence.

### `src/mission_control_next/workflow/workspace`

- [`__init__.py`](../src/mission_control_next/workflow/workspace/__init__.py): The older Workspace's state and provider comparisons.
- [`comparison.py`](../src/mission_control_next/workflow/workspace/comparison.py): Two separate namespaces of the same app workflow, never two engines.
- [`presentation.py`](../src/mission_control_next/workflow/workspace/presentation.py): Plain summaries of saved workflow records. Reading never starts work.
- [`state.py`](../src/mission_control_next/workflow/workspace/state.py): Read-only display plus saved user settings, shared by every transport.

## Installing and starting

**Start here**

- Change the installed command, desktop shortcut, or uninstall in [`portsmith_setup.py`](../install/portsmith_setup.py).
- Change workspace discovery or server startup in [`launcher.py`](../src/mission_control_next/startup/launcher.py).
- Change package contents or installation checks in [`pyproject.toml`](../pyproject.toml), [`verify_install.py`](../install/verify_install.py).

### `.`

- [`pyproject.toml`](../pyproject.toml): Packaging, dependencies, shipped data, and static check configuration.

### `.github/workflows`

- [`install.yml`](../.github/workflows/install.yml): Runs install verification on the supported CI operating systems.

### `install`

- [`install.ps1`](../install/install.ps1): Starts setup from PowerShell on Windows.
- [`install.sh`](../install/install.sh): Starts setup from a POSIX shell on macOS or Linux.
- [`mission_control.py`](../install/mission_control.py): Install, start or stop the local Portsmith app.
- [`portsmith_setup.py`](../install/portsmith_setup.py): Install, check or uninstall Portsmith for one person on this computer.
- [`try_install.py`](../install/try_install.py): Install Portsmith from its release ZIP, use it, upgrade it and uninstall it.
- [`uninstall.ps1`](../install/uninstall.ps1): Starts uninstall from PowerShell.
- [`uninstall.sh`](../install/uninstall.sh): Starts uninstall from a POSIX shell.
- [`verify_install.py`](../install/verify_install.py): Check an installed, running Portsmith against this source folder. Standard library only.

### `install/start-here`

- The one file a person opens in a download, for each system. The download builder puts it at the top of the ZIP. [`Install Portsmith.command`](../install/start-here/Install%20Portsmith.command), [`Install Portsmith.cmd`](../install/start-here/Install%20Portsmith.cmd), [`install.sh`](../install/start-here/install.sh)

### `src/mission_control_next`

- [`__main__.py`](../src/mission_control_next/__main__.py): `python -m mission_control_next` is the command line.
- [`launcher.py`](../src/mission_control_next/launcher.py): Keeps the old desktop launcher module name working.

### `src/mission_control_next/startup`

- [`__init__.py`](../src/mission_control_next/startup/__init__.py): Start Portsmith from installed commands, a checkout, or a container.
- [`cli.py`](../src/mission_control_next/startup/cli.py): Portsmith on the command line: upload, plan, build on GitHub, analyze.
- [`container.py`](../src/mission_control_next/startup/container.py): Container entry point. Compose publishes the port on host loopback.
- [`launcher.py`](../src/mission_control_next/startup/launcher.py): Per-user launcher for the installed local app.

## Self-tests

**Start here**

- Exercise saved state or web API behavior with [`test_whole_check.py`](../tests/test_whole_check.py), [`test_server_requests.py`](../tests/test_server_requests.py).
- Exercise page behavior using the shared fixture in [`test_workbench_pages.py`](../tests/test_workbench_pages.py), [`test_other_pages.py`](../tests/test_other_pages.py), [`page_world.py`](../tests/page_world.py).
- Compare appearance or saved-run compatibility with [`look_compare.py`](../tests/look_compare.py), [`saved_runs_compare.py`](../tests/saved_runs_compare.py).

### `.`

- [`CONTRIBUTING.md`](../CONTRIBUTING.md): The local safety rules and commands for completing a change.

### `.github/workflows`

- [`tests-other-systems.yml`](../.github/workflows/tests-other-systems.yml): Runs the checks selected for additional operating systems.
- [`tests.yml`](../.github/workflows/tests.yml): Runs the main self-test and static check workflow.

### `tests`

- [`browser.py`](../tests/browser.py): A hidden Chrome the self-tests can drive, with nothing but Python's own library.
- [`check_comment_only.py`](../tests/check_comment_only.py): Check that Python files differ from a Git revision only in docs and comments.
- [`look_compare.py`](../tests/look_compare.py): Measure exactly how every page is drawn, so a style change can be shown to change nothing.
- [`look_reference.json.gz`](../tests/look_reference.json.gz): The browser appearance reference used by the visual self-tests.
- [`memory_bench.py`](../tests/memory_bench.py): Run one saved target failure with and without memory, all with self-test stand-ins.
- [`page_world.py`](../tests/page_world.py): A temp Portsmith for the page self-tests, with runs stopped where a person stops.
- [`saved_runs_compare.py`](../tests/saved_runs_compare.py): Compare what trusted Portsmith source trees make of the same kept workspaces.
- [`standin_claude.py`](../tests/standin_claude.py): A stand-in for the Claude Code program, for self-tests of Portsmith's session with it.
- [`standin_claude_api.py`](../tests/standin_claude_api.py): A stand-in for Claude's own web address, for testing Portsmith's direct connection (an API key, no Claude Code).
- [`standin_codex.py`](../tests/standin_codex.py): A stand-in for the Codex program, for self-tests of Portsmith's live session with it.
- [`standin_github.py`](../tests/standin_github.py): A stand-in for GitHub, for self-tests that need a whole remote build without a real one.
- [`test_build_cache.py`](../tests/test_build_cache.py): The build cache can save time, but must never pass for a fresh build or a test run.
- [`test_build_file_rules.py`](../tests/test_build_file_rules.py): What a model's proposed repair may change in a project's build file.
- [`test_build_plan.py`](../tests/test_build_plan.py): The exact build and test commands Portsmith plans for each OS and CPU.
- [`test_clang_analysis.py`](../tests/test_clang_analysis.py): Analysis of unchanged source and what it shows, from evidence, not builds.
- [`test_clang_cl_wall.py`](../tests/test_clang_cl_wall.py): A Windows build that failed because clang-cl read the project's -Wall as every warning says so.
- [`test_claude_api.py`](../tests/test_claude_api.py): Portsmith's direct connection to Claude (an API key, no Claude Code), played against a stand-in.
- [`test_claude_session.py`](../tests/test_claude_session.py): Portsmith's session with Claude Code, played against a stand-in.
- [`test_code_shape.py`](../tests/test_code_shape.py): The shape of the Python code itself: layout, well-known mistakes, function length.
- [`test_codex_session.py`](../tests/test_codex_session.py): Portsmith's live session with the Codex program, played against a stand-in.
- [`test_english_source.py`](../tests/test_english_source.py): English reading copies of saved source: what the Files tab shows and what a zip download holds.
- [`test_exact_replacements.py`](../tests/test_exact_replacements.py): A repair can change a big file with exact replacements instead of sending the whole file back.
- [`test_far_away_names.py`](../tests/test_far_away_names.py): A name from outside must never make Portsmith contact another computer.
- [`test_first_launch.py`](../tests/test_first_launch.py): A new user's first launch, the three bundled examples, and the saved record.
- [`test_install.py`](../tests/test_install.py): Installing, upgrading and uninstalling Portsmith (install/portsmith_setup.py), no network.
- [`test_google_test_times.py`](../tests/test_google_test_times.py): The times Google Test prints for each test aren't compared, and nothing else gets through with them.
- [`test_accepted_before_the_run.py`](../tests/test_accepted_before_the_run.py): A person approving a target run can accept, right then, a difference in line endings or in the .exe on test programs, and nothing wider.
- [`test_accepted_in_run_history.py`](../tests/test_accepted_in_run_history.py): The run history says when a finished check's difference was accepted, and by whom.
- [`test_why_a_check_stopped.py`](../tests/test_why_a_check_stopped.py): A check that stops says why, from the run's own records.
- [`test_a_failed_build_says_why.py`](../tests/test_a_failed_build_says_why.py): A build that fails says its first error.
- [`test_tests_the_original_lacks.py`](../tests/test_tests_the_original_lacks.py): A check can go on without a test its plan names and the original machine doesn't have.
- [`test_build_folder.py`](../tests/test_build_folder.py): The name of the folder the build helper works in isn't compared, and nothing else gets through with it.
- [`test_line_endings.py`](../tests/test_line_endings.py): When the only difference between two outputs is how their lines end, the run says exactly that.
- [`test_missing_library.py`](../tests/test_missing_library.py): A Windows run whose tests couldn't start for a library Windows didn't find says so.
- [`test_local_analysis_real_code.py`](../tests/test_local_analysis_real_code.py): The before-build analysis on code shaped like real libraries.
- [`test_look.py`](../tests/test_look.py): Portsmith's look is part of the app: every page loads it and the app serves its files.
- [`test_look_unchanged.py`](../tests/test_look_unchanged.py): Portsmith's look doesn't drift: every page is drawn exactly as recorded.
- [`test_machine_facts.py`](../tests/test_machine_facts.py): How two machines differ, as the local Clang says.
- [`test_memory_bench.py`](../tests/test_memory_bench.py): The memory bench compares requests, proposals and kept bytes end to end.
- [`test_older_page_comparison.py`](../tests/test_older_page_comparison.py): Side-by-side comparison reuses tool evidence and keeps branch requests apart.
- [`test_older_page_execution.py`](../tests/test_older_page_execution.py): Exact approvals and evidence recovery where the older project page runs things.
- [`test_older_page_target.py`](../tests/test_older_page_target.py): Target build and verification have to keep the original evidence and the exact program.
- [`test_other_pages.py`](../tests/test_other_pages.py): New check, Projects and Settings as a person uses them, in a hidden Chrome.
- [`test_output_kept_in_part.py`](../tests/test_output_kept_in_part.py): A test's output CTest kept only in part isn't compared, and is never called different.
- [`test_example_drafts.py`](../tests/test_example_drafts.py): Picking an example again on New check mustn't leave a second draft behind.
- [`test_more_libraries.py`](../tests/test_more_libraries.py): Libraries whose tests CTest doesn't know about, Conan recipes that only publish, and which files are tests.
- [`test_output_folders_and_includers.py`](../tests/test_output_folders_and_includers.py): Three things real libraries showed on 2 Dec 2026, and what mustn't change because of them.
- [`test_saved_accounts.py`](../tests/test_saved_accounts.py): An installed or signed-in client can't quietly replace a saved account.
- [`test_portable_capture.py`](../tests/test_portable_capture.py): A portable capture is complete data for one exact source and check plan.
- [`test_saved_report_scope.py`](../tests/test_saved_report_scope.py): A saved report belongs to the exact assessment it was rendered from.
- [`test_saved_records.py`](../tests/test_saved_records.py): Saved review and execution records have to keep their original scope and one-use claims.
- [`test_source_bound_replies.py`](../tests/test_source_bound_replies.py): Refuse model replies that overstate or go past the source and evidence picked.
- [`test_package_documentation.py`](../tests/test_package_documentation.py): The one place Portsmith fetches a web page for a project: a package tool's official docs.
- [`test_pace.py`](../tests/test_pace.py): The shared beat (look/pace.js): decoration moves together, 30 times a second, at its usual speed.
- [`test_program_suffix.py`](../tests/test_program_suffix.py): When a Windows target differs from the original only in '.exe' on the project's test programs, the run says so.
- [`test_pages_in_a_browser.py`](../tests/test_pages_in_a_browser.py): The app's real pages, opened in a hidden Chrome against a real local server.
- [`test_browser_start.py`](../tests/test_browser_start.py): How long the page self-tests wait for Chrome: longer for its start than for any answer after.
- [`test_project_memory.py`](../tests/test_project_memory.py): Project memory: what Portsmith hands a model about earlier work on the same project.
- [`test_real_projects.py`](../tests/test_real_projects.py): A library from a real repo, planned and built like the examples.
- [`test_helper_v25.py`](../tests/test_helper_v25.py): Build helper v25: a Windows build Clang's warnings stopped can be made with Microsoft's own compiler.
- [`test_helper_v26.py`](../tests/test_helper_v26.py): Build helper v26: Windows checks that couldn't find the build's own library can run with it on their path.
- [`test_helper_v27.py`](../tests/test_helper_v27.py): Build helper v27: CTest's results are read as UTF-8 on every machine, and the LLVM step goes on past a file the project's own build didn't compile.
- [`test_helper_v28.py`](../tests/test_helper_v28.py): Build helper v28: the CMake the helper installs is one place, and a step can print bytes that aren't UTF-8.
- [`test_helper_v29.py`](../tests/test_helper_v29.py): Build helper v29: on a Mac the helper's folder is one folder by either of its two names.
- [`test_helper_v30.py`](../tests/test_helper_v30.py): Build helper v30: valgrind can go on the Linux build machines, when a person picks that for a check.
- [`test_helper_v31.py`](../tests/test_helper_v31.py): Build helper v31: a project can be built and tested for 32-bit x86 Linux.
- [`test_valgrinds_own_lines.py`](../tests/test_valgrinds_own_lines.py): Comparison rules v9: valgrind's own lines aren't compared, except its count of errors.
- [`test_report_says_why.py`](../tests/test_report_says_why.py): The second report format: a report says what stopped each run, in the words the check itself used.
- [`test_remote_build.py`](../tests/test_remote_build.py): A whole check, build and tests on another machine included, with GitHub played by a stand-in.
- [`test_github_asked_again.py`](../tests/test_github_asked_again.py): When GitHub doesn't answer a question, Portsmith asks again. What starts a build is never sent twice.
- [`test_platform_differences.py`](../tests/test_platform_differences.py): Reading each file like two computers' compilers would, and reporting only what's new on the second.
- [`test_only_these_folders.py`](../tests/test_only_these_folders.py): The compiler is told nothing exists but the project's folders, and sticks to it.
- [`test_sanitizer_choice.py`](../tests/test_sanitizer_choice.py): When the sanitizer stops the baseline, the person is told and can build again without it.
- [`test_saved_runs_compare.py`](../tests/test_saved_runs_compare.py): Try to break the offline comparison, using only kept stand-in evidence.
- [`test_server_requests.py`](../tests/test_server_requests.py): What the local server answers, and what it refuses.
- [`test_source_inspection.py`](../tests/test_source_inspection.py): The local source inspection must never read a file outside the uploaded project.
- [`test_symbol_probe.py`](../tests/test_symbol_probe.py): Drive the probe with a stand-in libclang. No native library or project is loaded.
- [`test_uploads.py`](../tests/test_uploads.py): What Portsmith accepts and refuses at the upload door.
- [`test_voice.py`](../tests/test_voice.py): The chat's optional natural voice, with a stand-in voice model.
- [`test_weather.py`](../tests/test_weather.py): The chat's weather: the one thing Portsmith asks the internet for by itself.
- [`test_whole_check.py`](../tests/test_whole_check.py): One check from upload to an accepted repair, with a stand-in playing the model.
- [`test_workbench_pages.py`](../tests/test_workbench_pages.py): The Workbench as a person sees it, at every stage a run stops at, in a hidden Chrome.

### `tests/evidence`

- [`known_portability_bugs.json`](../tests/evidence/known_portability_bugs.json): 72 known portability bugs with their fixed versions. They were locked before they were measured.
- [`ordinary_cpp.cpp`](../tests/evidence/ordinary_cpp.cpp): Ordinary C++ with nothing wrong in it, to check that its library is understood.
- [`workbench-build-panel-qa.md`](../tests/evidence/workbench-build-panel-qa.md): Prior evidence for the Workbench build panel.

### `tests/security-probes`

- [`README.md`](../tests/security-probes/README.md): The boundaries and purpose of the opt-in security probes.
- [`attack_bom.py`](../tests/security-probes/attack_bom.py): A byte-order mark in front of a directive mustn't get it past the local inspection.
- [`attack_clang.py`](../tests/security-probes/attack_clang.py): Try to make the local source inspection read a file outside the project (a harmless bait file).
- [`attack_clang_macros.py`](../tests/security-probes/attack_clang_macros.py): Ways round the inspection's word rules: __has_include behind a macro, pasted together, spaced out.
- [`attack_upload.py`](../tests/security-probes/attack_upload.py): Hostile uploads against the blank copy. Each should be refused, and nothing may land outside the workspace.
- [`normal_check.py`](../tests/security-probes/normal_check.py): Normal projects: the inspection result must be the same with and without the new check.
- [`probe_read.py`](../tests/security-probes/probe_read.py): Ask a running copy for files outside a project, and with SQL-shaped ids. Every answer should be a refusal.

## Built-in examples

**Start here**

- Change the C example or its test cases in [`CMakeLists.txt`](../examples/shopping-total/CMakeLists.txt), [`main.c`](../examples/shopping-total/src/main.c).
- Change the C++ example or its test cases in [`CMakeLists.txt`](../examples/thermal-drift-cpp/CMakeLists.txt), [`main.cpp`](../examples/thermal-drift-cpp/src/main.cpp).
- Regenerate the downloadable example archives with [`build_examples.py`](../examples/build_examples.py).

### `examples`

- [`.gitattributes`](../examples/.gitattributes): The intended line endings and binary contents of example fixtures.
- [`build_examples.py`](../examples/build_examples.py): Rebuild the shipped picker ZIPs from the editable demo projects.

### `examples/shopping-total`

- [`CMakeLists.txt`](../examples/shopping-total/CMakeLists.txt): The C example build and its declared CTest cases.
- [`README.md`](../examples/shopping-total/README.md): The original C example and its usage.

### `examples/shopping-total/fixtures`

- [`bulk.cart`](../examples/shopping-total/fixtures/bulk.cart): A cart for the bulk-discount check.
- [`catalog.txt`](../examples/shopping-total/fixtures/catalog.txt): The ordinary price catalog for shopping fixtures.
- [`empty.cart`](../examples/shopping-total/fixtures/empty.cart): An empty-input shopping fixture.
- [`priority.cart`](../examples/shopping-total/fixtures/priority.cart): The shopping input for the receipt ordering check.
- [`repeat.cart`](../examples/shopping-total/fixtures/repeat.cart): The shopping input for the loyalty discount check.
- [`season.cart`](../examples/shopping-total/fixtures/season.cart): The shopping input for the seasonal catalog check.
- [`specials.txt`](../examples/shopping-total/fixtures/specials.txt): The alternate seasonal price catalog.
- [`tea.cart`](../examples/shopping-total/fixtures/tea.cart): The cart for the three-item check.

### `examples/shopping-total/src`

- [`cart.c`](../examples/shopping-total/src/cart.c): Reads and represents items in an input cart.
- [`cart.h`](../examples/shopping-total/src/cart.h): Declares the cart item types and reader.
- [`catalog.c`](../examples/shopping-total/src/catalog.c): Loads the catalog and looks up item prices.
- [`catalog.h`](../examples/shopping-total/src/catalog.h): Declares the catalog and pricing interface.
- [`discount.c`](../examples/shopping-total/src/discount.c): Calculates the discounts applied to a purchase.
- [`discount.h`](../examples/shopping-total/src/discount.h): Declares the discount calculation interface.
- [`main.c`](../examples/shopping-total/src/main.c): Reads command-line inputs and prints the shopping receipt.
- [`receipt.c`](../examples/shopping-total/src/receipt.c): Formats the receipt from cart, catalog, and totals.
- [`receipt.h`](../examples/shopping-total/src/receipt.h): Declares receipt formatting for the example.

### `examples/shopping-total/tests`

- [`check.cmake`](../examples/shopping-total/tests/check.cmake): Runs a shopping fixture and checks its expected output.
- [`check_launcher.c.in`](../examples/shopping-total/tests/check_launcher.c.in): The source template for a CTest launcher.
- [`launcher.cmake`](../examples/shopping-total/tests/launcher.cmake): How the shopping example registers check launchers.

### `examples/shopping-total/tests/expected`

- [`bulk_discount.txt`](../examples/shopping-total/tests/expected/bulk_discount.txt): The expected receipt for the bulk discount.
- [`empty_cart.txt`](../examples/shopping-total/tests/expected/empty_cart.txt): The expected receipt for an empty cart.
- [`loyalty_discount.txt`](../examples/shopping-total/tests/expected/loyalty_discount.txt): The expected receipt for the loyalty discount.
- [`receipt_order.txt`](../examples/shopping-total/tests/expected/receipt_order.txt): The expected ordering of receipt entries.
- [`seasonal_catalog.txt`](../examples/shopping-total/tests/expected/seasonal_catalog.txt): The expected receipt with seasonal prices.
- [`three_items.txt`](../examples/shopping-total/tests/expected/three_items.txt): The expected receipt for three items.

### `examples/thermal-drift-cpp`

- [`CMakeLists.txt`](../examples/thermal-drift-cpp/CMakeLists.txt): The C++ example build and its declared CTest cases.
- [`README.md`](../examples/thermal-drift-cpp/README.md): The original thermal drift example and its usage.

### `examples/thermal-drift-cpp/fixtures`

- [`minus-one.pkt`](../examples/thermal-drift-cpp/fixtures/minus-one.pkt): The negative-reading packet fixture.
- [`multisensor.pkt`](../examples/thermal-drift-cpp/fixtures/multisensor.pkt): Readings from multiple sensors.
- [`offset-plus-two.cal`](../examples/thermal-drift-cpp/fixtures/offset-plus-two.cal): The factory calibration offset fixture.
- [`steady.pkt`](../examples/thermal-drift-cpp/fixtures/steady.pkt): The steady-temperature packet fixture.
- [`warming.pkt`](../examples/thermal-drift-cpp/fixtures/warming.pkt): The rising-temperature packet fixture.
- [`windows-export.pkt`](../examples/thermal-drift-cpp/fixtures/windows-export.pkt): A packet export with Windows line endings.

### `examples/thermal-drift-cpp/src`

- [`calibration.cpp`](../examples/thermal-drift-cpp/src/calibration.cpp): Reads and applies the calibration inputs.
- [`calibration.hpp`](../examples/thermal-drift-cpp/src/calibration.hpp): Declares the calibration types and operations.
- [`delta.cpp`](../examples/thermal-drift-cpp/src/delta.cpp): Calculates changes across thermal readings.
- [`delta.hpp`](../examples/thermal-drift-cpp/src/delta.hpp): Declares the thermal change calculations.
- [`main.cpp`](../examples/thermal-drift-cpp/src/main.cpp): Reads inputs, processes the readings, and prints the report.
- [`packet_reader.cpp`](../examples/thermal-drift-cpp/src/packet_reader.cpp): Reads thermal measurements from packet inputs.
- [`packet_reader.hpp`](../examples/thermal-drift-cpp/src/packet_reader.hpp): Declares thermal packet types and the reader.
- [`report.cpp`](../examples/thermal-drift-cpp/src/report.cpp): Formats temperature changes for the example output.
- [`report.hpp`](../examples/thermal-drift-cpp/src/report.hpp): Declares report output for thermal measurements.

### `examples/thermal-drift-cpp/tests`

- [`check.cmake`](../examples/thermal-drift-cpp/tests/check.cmake): Runs a thermal packet fixture and compares its output.
- [`check_launcher.cpp.in`](../examples/thermal-drift-cpp/tests/check_launcher.cpp.in): The C++ source template for a CTest launcher.
- [`launcher.cmake`](../examples/thermal-drift-cpp/tests/launcher.cmake): How the thermal example registers check launchers.

### `examples/thermal-drift-cpp/tests/expected`

- [`factory_offset.txt`](../examples/thermal-drift-cpp/tests/expected/factory_offset.txt): The expected factory-calibrated output.
- [`minus_one.txt`](../examples/thermal-drift-cpp/tests/expected/minus_one.txt): The expected output for a negative reading.
- [`multisensor.txt`](../examples/thermal-drift-cpp/tests/expected/multisensor.txt): The expected reports for multiple sensors.
- [`steady.txt`](../examples/thermal-drift-cpp/tests/expected/steady.txt): The expected output for steady readings.
- [`warming.txt`](../examples/thermal-drift-cpp/tests/expected/warming.txt): The expected output for rising readings.

## Verify the labels revision

Run the syntax check from the `labels` branch.

```sh
python tests/check_comment_only.py --before 6abf25a5944b
```

The check compares the existing Python syntax trees, preserves type comments, and
ignores docstrings and source positions. It also reports any added or removed Python
files except the comparison tool itself.

To repeat the browser comparison against the branch point for this change, run the
full comparison and then read the older Workspace on its own at the focus-check width.

```sh
PYTHONPATH=src:tests python tests/look_compare.py compare --before 6abf25a5944b
PYTHONPATH=src:tests python tests/look_compare.py compare --before 6abf25a5944b --only workspace --widths 1395
```

The browser comparison uses stand-ins and measures computed appearance and layout. It
leaves out canvas pixels and the properties shown to vary between repeated readings.
See the commit message for the results from this change.
