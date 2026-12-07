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
and chat art. Pages load its CSS through `look/upgrades.css`, whose imports keep the cascade
order explicit. `frontend/styles/` holds the page layouts and shared components. Pages link
those sheets directly, and the server derives each generated wide stylesheet from those links.

**Start here**

- Change the upload form or target choices in [`setup.js`](../src/mission_control_next/frontend/new-check/setup.js).
- Change the run controls or stage selection in [`journey-page.js`](../src/mission_control_next/frontend/workbench/journey-page.js).
- Change shared navigation or its chrome in [`app-shell.js`](../src/mission_control_next/frontend/shared/app-shell.js).

### `tests/design-previews`

- Records how to use the optional local preview tooling. [`README.md`](../tests/design-previews/README.md)
- Draws the desktop and browser tab icons. [`app_icon.py`](../tests/design-previews/app_icon.py)
- Relays the running app to the local design preview. [`app_proxy.py`](../tests/design-previews/app_proxy.py)
- Serves local preview assets and optional narration. [`serve.py`](../tests/design-previews/serve.py)

### `src/mission_control_next/frontend`

- Keeps browser assets in the installed Python package. [`__init__.py`](../src/mission_control_next/frontend/__init__.py)
- Identifies Portsmith and its icon to browsers. [`manifest.json`](../src/mission_control_next/frontend/manifest.json)

### `src/mission_control_next/frontend/examples`

- Provides the mio library as its authors publish it. Do not change it. [`mio.zip`](../src/mission_control_next/frontend/examples/mio.zip)
- Provides the downloadable C example. [`shopping-total.zip`](../src/mission_control_next/frontend/examples/shopping-total.zip)
- Provides the downloadable C++ example. [`thermal-drift-cpp.zip`](../src/mission_control_next/frontend/examples/thermal-drift-cpp.zip)

### `src/mission_control_next/frontend/fonts`

- Records the license for Barlow Condensed. [`BarlowCondensed-OFL.txt`](../src/mission_control_next/frontend/fonts/BarlowCondensed-OFL.txt)
- Records the license for IBM Plex Mono. [`IBMPlexMono-OFL.txt`](../src/mission_control_next/frontend/fonts/IBMPlexMono-OFL.txt)
- Records the license for Martian Mono. [`MartianMono-OFL.txt`](../src/mission_control_next/frontend/fonts/MartianMono-OFL.txt)
- Supplies extended Latin glyphs for Martian Mono. [`MartianMono-latin-ext.woff2`](../src/mission_control_next/frontend/fonts/MartianMono-latin-ext.woff2)
- Supplies Latin glyphs for Martian Mono. [`MartianMono-latin.woff2`](../src/mission_control_next/frontend/fonts/MartianMono-latin.woff2)
- Records the license for Onest. [`Onest-OFL.txt`](../src/mission_control_next/frontend/fonts/Onest-OFL.txt)
- Supplies extended Latin glyphs for Onest. [`Onest-latin-ext.woff2`](../src/mission_control_next/frontend/fonts/Onest-latin-ext.woff2)
- Supplies Latin glyphs for Onest. [`Onest-latin.woff2`](../src/mission_control_next/frontend/fonts/Onest-latin.woff2)
- Supplies semibold Barlow Condensed. [`barlow-condensed-latin-600-normal.woff2`](../src/mission_control_next/frontend/fonts/barlow-condensed-latin-600-normal.woff2)
- Supplies bold Barlow Condensed. [`barlow-condensed-latin-700-normal.woff2`](../src/mission_control_next/frontend/fonts/barlow-condensed-latin-700-normal.woff2)
- Declares the self-hosted typefaces used across Portsmith pages. [`fonts.css`](../src/mission_control_next/frontend/fonts/fonts.css)
- Supplies regular IBM Plex Mono. [`ibm-plex-mono-latin-400-normal.woff2`](../src/mission_control_next/frontend/fonts/ibm-plex-mono-latin-400-normal.woff2)
- Supplies medium IBM Plex Mono. [`ibm-plex-mono-latin-500-normal.woff2`](../src/mission_control_next/frontend/fonts/ibm-plex-mono-latin-500-normal.woff2)
- Supplies semibold IBM Plex Mono. [`ibm-plex-mono-latin-600-normal.woff2`](../src/mission_control_next/frontend/fonts/ibm-plex-mono-latin-600-normal.woff2)
- Records the license for Space Mono. [`space-mono-OFL.txt`](../src/mission_control_next/frontend/fonts/space-mono-OFL.txt)
- Supplies regular Space Mono. [`space-mono-latin-400-normal.woff2`](../src/mission_control_next/frontend/fonts/space-mono-latin-400-normal.woff2)
- Supplies bold Space Mono. [`space-mono-latin-700-normal.woff2`](../src/mission_control_next/frontend/fonts/space-mono-latin-700-normal.woff2)
- Records the license for Zalando Sans Expanded. [`zalando-sans-expanded-OFL.txt`](../src/mission_control_next/frontend/fonts/zalando-sans-expanded-OFL.txt)
- Supplies extra-bold Zalando Sans Expanded. [`zalando-sans-expanded-latin-800-normal.woff2`](../src/mission_control_next/frontend/fonts/zalando-sans-expanded-latin-800-normal.woff2)

### `src/mission_control_next/frontend/images`

- Supplies the shared circuit-trace artwork. [`board-traces.png`](../src/mission_control_next/frontend/images/board-traces.png)
- Shows Portsmith's icon on Linux, on a phone's home screen, and as a web app. [`portsmith-icon.png`](../src/mission_control_next/frontend/images/portsmith-icon.png)
- Supplies the Portsmith symbol used by app chrome. [`portsmith-mark.png`](../src/mission_control_next/frontend/images/portsmith-mark.png)
- Shows Portsmith's icon in a browser tab. [`portsmith-tab.png`](../src/mission_control_next/frontend/images/portsmith-tab.png)
- Supplies the full Portsmith logo. [`portsmith-wordmark.png`](../src/mission_control_next/frontend/images/portsmith-wordmark.png)
- Supplies the flat processor illustration. [`processor.webp`](../src/mission_control_next/frontend/images/processor.webp)
- Supplies the animated terminal artwork. [`thermal-terminal-pulses.webp`](../src/mission_control_next/frontend/images/thermal-terminal-pulses.webp)
- Supplies the still version of the terminal artwork. [`thermal-terminal-still.webp`](../src/mission_control_next/frontend/images/thermal-terminal-still.webp)

### `src/mission_control_next/frontend/look`

- Draws the central instruments and voice effects in the shared explanation chat. [`chat-core.js`](../src/mission_control_next/frontend/look/chat-core.js)
- Draws the six live instruments in the shared explanation chat. [`chat-instruments.js`](../src/mission_control_next/frontend/look/chat-instruments.js)
- Draws conversation and session readouts in the shared explanation chat. [`chat-readouts.js`](../src/mission_control_next/frontend/look/chat-readouts.js)
- Draws the background and distant particles in the shared explanation chat. [`chat-space.js`](../src/mission_control_next/frontend/look/chat-space.js)
- Draws the particle sphere, its core, and the near and far orbits in the shared explanation chat. [`chat-sphere.js`](../src/mission_control_next/frontend/look/chat-sphere.js)
- Draws the floating explanation chat used across Portsmith pages. [`chat3d.js`](../src/mission_control_next/frontend/look/chat3d.js)
- Draws the interactive processor on New Check and processor floors in the Workbench. [`cpu3d.js`](../src/mission_control_next/frontend/look/cpu3d.js)
- Applies the shared look before any Portsmith page paints. [`flag.js`](../src/mission_control_next/frontend/look/flag.js)
- Decorates the explanation dialog and its voice controls across app pages. [`look-chat.js`](../src/mission_control_next/frontend/look/look-chat.js)
- Adds inline connection help and account artwork on Settings. [`look-connections.js`](../src/mission_control_next/frontend/look/look-connections.js)
- Styles the earliest glass, lights, and shared layout on all pages. [`look-foundation.css`](../src/mission_control_next/frontend/look/look-foundation.css)
- Styles glass surfaces, the board floor, processor art, and New Check titles. [`look-glass-and-processors.css`](../src/mission_control_next/frontend/look/look-glass-and-processors.css)
- Adds page chrome and New Check intake details. [`look-intake.js`](../src/mission_control_next/frontend/look/look-intake.js)
- Applies responsive sizing and alignment above the base look. [`look-layout.css`](../src/mission_control_next/frontend/look/look-layout.css)
- Coordinates tab and navigation transitions across Portsmith pages. [`look-motion.js`](../src/mission_control_next/frontend/look/look-motion.js)
- Styles the short opening that opening.js plays the first time the desktop app opens. [`look-opening.css`](../src/mission_control_next/frontend/look/look-opening.css)
- Styles the later appearance overrides across the five pages. [`look-overrides.css`](../src/mission_control_next/frontend/look/look-overrides.css)
- Styles page-specific headings, account help, dialogs, and narrow-panel details. [`look-page-details.css`](../src/mission_control_next/frontend/look/look-page-details.css)
- Styles panel finishes, instrument controls, and the project library. [`look-panels-and-controls.css`](../src/mission_control_next/frontend/look/look-panels-and-controls.css)
- Refreshes the look when an app page is open under the preview relay. [`look-preview.js`](../src/mission_control_next/frontend/look/look-preview.js)
- Applies shared typography and priority layout rules above the earlier layers. [`look-priority.css`](../src/mission_control_next/frontend/look/look-priority.css)
- Registers the animated values shared by the look on all pages. [`look-properties.css`](../src/mission_control_next/frontend/look/look-properties.css)
- Styles the Workbench stage and terminal, shared controls, and the chat projection. [`look-stage-and-chat.css`](../src/mission_control_next/frontend/look/look-stage-and-chat.css)
- Mounts lights, titles, processor surfaces, and board art across app pages. [`look-surfaces.js`](../src/mission_control_next/frontend/look/look-surfaces.js)
- Styles comparisons, result dialogs, terminal tools, and final Workbench layout. [`look-workbench-and-dialogs.css`](../src/mission_control_next/frontend/look/look-workbench-and-dialogs.css)
- Fits Workbench and decorates its comparison, controls, and terminal. [`look-workbench.js`](../src/mission_control_next/frontend/look/look-workbench.js)
- Draws the dot-matrix headlines and labels used across Portsmith pages. [`matrix.js`](../src/mission_control_next/frontend/look/matrix.js)
- Plays the short opening the first time the desktop app opens New check. [`opening.js`](../src/mission_control_next/frontend/look/opening.js)
- Moves Portsmith's decoration together, about 30 times a second, so that it does not heat the computer. [`pace.js`](../src/mission_control_next/frontend/look/pace.js)
- Draws the star field shared by the explanation chat and page backdrops. [`space.js`](../src/mission_control_next/frontend/look/space.js)
- Styles the stopped-app page served by the design preview proxy. [`stopped.css`](../src/mission_control_next/frontend/look/stopped.css)
- Loads the look stylesheets in cascade order. [`upgrades.css`](../src/mission_control_next/frontend/look/upgrades.css)
- Mounts lighting, 3D surfaces, and other visual effects across Portsmith pages. [`upgrades.js`](../src/mission_control_next/frontend/look/upgrades.js)

### `src/mission_control_next/frontend/new-check`

- Defines the New Check upload and setup page. [`index.html`](../src/mission_control_next/frontend/new-check/index.html)
- Handles uploads, platform choices, and check creation on New Check. [`setup.js`](../src/mission_control_next/frontend/new-check/setup.js)

### `src/mission_control_next/frontend/projects`

- Renders the project and run rows on New Check and Projects. [`library-rows.js`](../src/mission_control_next/frontend/projects/library-rows.js)
- Defines the saved projects and run history page. [`projects.html`](../src/mission_control_next/frontend/projects/projects.html)
- Loads the Projects library, run history, usage, and project actions. [`projects.js`](../src/mission_control_next/frontend/projects/projects.js)

### `src/mission_control_next/frontend/settings`

- Tracks the pending provider sign-in shown on Settings. [`account-signin.js`](../src/mission_control_next/frontend/settings/account-signin.js)
- Shows the Claude connection options on Settings and the older Workspace. [`claude-settings.js`](../src/mission_control_next/frontend/settings/claude-settings.js)
- Mounts the Settings page and its connection controls. [`settings-page.js`](../src/mission_control_next/frontend/settings/settings-page.js)
- Defines the provider connections and settings page. [`settings.html`](../src/mission_control_next/frontend/settings/settings.html)
- Renders the Settings page's account, model, and repository controls. [`settings.js`](../src/mission_control_next/frontend/settings/settings.js)

### `src/mission_control_next/frontend/shared`

- Sends requests to Portsmith's web API for all app pages. [`api-client.js`](../src/mission_control_next/frontend/shared/api-client.js)
- Mounts navigation and shared page chrome on all app pages. [`app-shell.js`](../src/mission_control_next/frontend/shared/app-shell.js)
- Keeps the Settings choice to hold the background behind every page still. [`background-setting.js`](../src/mission_control_next/frontend/shared/background-setting.js)
- Routes decorative wires around panels through the shared page shell. [`board-wires.js`](../src/mission_control_next/frontend/shared/board-wires.js)
- Draws the canvas projection used by the shared explanation chat. [`chat-hologram.js`](../src/mission_control_next/frontend/shared/chat-hologram.js)
- Mounts the explanation chat and its controls wherever a page opens the explainer. [`chat-presence.js`](../src/mission_control_next/frontend/shared/chat-presence.js)
- Keeps the Settings choices to turn the chat, or only its animation, off. [`chat-setting.js`](../src/mission_control_next/frontend/shared/chat-setting.js)
- Shows the distinct source-sharing approval for model requests in Workspace and Workbench. [`consent.js`](../src/mission_control_next/frontend/shared/consent.js)
- Draws processor and platform connections on New Check and Workbench. [`cpu.js`](../src/mission_control_next/frontend/shared/cpu.js)
- Offers English source preparation and downloads in Workbench. [`english-source.js`](../src/mission_control_next/frontend/shared/english-source.js)
- Presents platform choices and labels for setup and run views. [`environments.js`](../src/mission_control_next/frontend/shared/environments.js)
- Opens the saved-evidence question and answer panel in Workspace and Workbench. [`explainer.js`](../src/mission_control_next/frontend/shared/explainer.js)
- Supplies the line icons for controls and readouts across Portsmith pages. [`icons.js`](../src/mission_control_next/frontend/shared/icons.js)
- Keeps the older Workspace layout module URL available for existing clients. [`layout.js`](../src/mission_control_next/frontend/shared/layout.js)
- Shows the local RAM reading on Workbench and in the shared usage dialog. [`local-ram.js`](../src/mission_control_next/frontend/shared/local-ram.js)
- Shows the selected original and target platforms in Workbench and Workspace. [`platform-route.js`](../src/mission_control_next/frontend/shared/platform-route.js)
- Supplies account and model brand marks for Settings and Workbench. [`provider-marks.js`](../src/mission_control_next/frontend/shared/provider-marks.js)
- Formats saved records for Workspace evidence and the shared details controls. [`readable.js`](../src/mission_control_next/frontend/shared/readable.js)
- Stores the Workbench source-language choice for later visits. [`source-language.js`](../src/mission_control_next/frontend/shared/source-language.js)
- Supplies DOM elements, controls, and status helpers for all app pages. [`ui.js`](../src/mission_control_next/frontend/shared/ui.js)
- Scopes DOM queries and preserves reading position in Workspace and Workbench. [`view-tools.js`](../src/mission_control_next/frontend/shared/view-tools.js)
- Keeps the Settings choice to turn the chat's weather off. [`weather-setting.js`](../src/mission_control_next/frontend/shared/weather-setting.js)

### `src/mission_control_next/frontend/source-workspace`

- Opens the older Workspace's saved build and analysis evidence. [`evidence.js`](../src/mission_control_next/frontend/source-workspace/evidence.js)
- Shows project memory in the older Workspace and in Workbench consent reviews. [`memory.js`](../src/mission_control_next/frontend/source-workspace/memory.js)
- Presents completed project results on the older Workspace page. [`results.js`](../src/mission_control_next/frontend/source-workspace/results.js)
- Shows saved source translations and their review on the older Workspace page. [`translation.js`](../src/mission_control_next/frontend/source-workspace/translation.js)
- Saves settings and dispatches reviewed actions in the older Workspace. [`workspace-actions.js`](../src/mission_control_next/frontend/source-workspace/workspace-actions.js)
- Presents plans, captured output, and execution controls in the older Workspace. [`workspace-execution.js`](../src/mission_control_next/frontend/source-workspace/workspace-execution.js)
- Mounts the older Workspace and loads the selected project and workflow. [`workspace-page.js`](../src/mission_control_next/frontend/source-workspace/workspace-page.js)
- Renders the saved workflow and its visible panels in the older Workspace. [`workspace-render.js`](../src/mission_control_next/frontend/source-workspace/workspace-render.js)
- Shows source and editable plan drafts in the older Workspace. [`workspace-source.js`](../src/mission_control_next/frontend/source-workspace/workspace-source.js)
- Connects the older Workspace form and refresh controls to its saved workflow. [`workspace-start.js`](../src/mission_control_next/frontend/source-workspace/workspace-start.js)
- Renders the manual Workspace step header and active operations. [`workspace-steps.js`](../src/mission_control_next/frontend/source-workspace/workspace-steps.js)
- Defines the older manual project Workspace page. [`workspace.html`](../src/mission_control_next/frontend/source-workspace/workspace.html)
- Runs the manual review and execution controls on the older Workspace page. [`workspace.js`](../src/mission_control_next/frontend/source-workspace/workspace.js)

### `src/mission_control_next/frontend/styles`

- Styles Workbench's original baseline review, check list, and source previews. [`baseline-checks.css`](../src/mission_control_next/frontend/styles/baseline-checks.css)
- Styles Workbench's build phases, runner readouts, and build history. [`build-board.css`](../src/mission_control_next/frontend/styles/build-board.css)
- Styles provider comparison panels and verdicts on Projects and Workbench. [`comparison.css`](../src/mission_control_next/frontend/styles/comparison.css)
- Styles Settings connection cards and account controls. [`connections.css`](../src/mission_control_next/frontend/styles/connections.css)
- Styles the shared navigation rail and shell across Portsmith pages. [`console-shell.css`](../src/mission_control_next/frontend/styles/console-shell.css)
- Styles shared dialogs, consent forms, and review panels across pages. [`dialogs.css`](../src/mission_control_next/frontend/styles/dialogs.css)
- Styles Workbench's saved evidence lists, shelves, and case outputs. [`evidence-shelf.css`](../src/mission_control_next/frontend/styles/evidence-shelf.css)
- Styles shared processor, telemetry, and status instruments. [`instruments.css`](../src/mission_control_next/frontend/styles/instruments.css)
- Styles the upload and intake panels on New Check. [`intake-glass.css`](../src/mission_control_next/frontend/styles/intake-glass.css)
- Styles guided-check setup and run layouts on New Check and Workbench. [`journey.css`](../src/mission_control_next/frontend/styles/journey.css)
- Styles the Workbench workflow and activity readouts. [`mission-console.css`](../src/mission_control_next/frontend/styles/mission-console.css)
- Styles panel headings and route labels on Settings, Projects, and Workbench. [`panel-header.css`](../src/mission_control_next/frontend/styles/panel-header.css)
- Styles shared project and porting workflow elements across pages. [`porting.css`](../src/mission_control_next/frontend/styles/porting.css)
- Styles Projects library rows and saved-run history. [`projects.css`](../src/mission_control_next/frontend/styles/projects.css)
- Styles the New Check form, upload area, and platform controls. [`setup.css`](../src/mission_control_next/frontend/styles/setup.css)
- Styles shared panels, surfaces, and status chrome across pages. [`smoked-glass.css`](../src/mission_control_next/frontend/styles/smoked-glass.css)
- Styles Workbench's source tree, file reader, and line annotations. [`source-reader.css`](../src/mission_control_next/frontend/styles/source-reader.css)
- Styles the stage diagrams and animated signals in Workbench. [`stage-art.css`](../src/mission_control_next/frontend/styles/stage-art.css)
- Defines shared fonts, page defaults, forms, and accessibility patterns. [`style.css`](../src/mission_control_next/frontend/styles/style.css)
- Styles Workbench terminal output, commands, and replay controls. [`terminal.css`](../src/mission_control_next/frontend/styles/terminal.css)
- Styles page titles and shared display typography. [`titles.css`](../src/mission_control_next/frontend/styles/titles.css)
- Styles instrument panels and guided-check cards used by Workbench and related pages. [`workbench-design.css`](../src/mission_control_next/frontend/styles/workbench-design.css)
- Styles Workbench's decision, model, and evidence dialogs. [`workbench-dialogs.css`](../src/mission_control_next/frontend/styles/workbench-dialogs.css)
- Styles the Workbench header, layout frame, and narrow layouts. [`workbench-frame.css`](../src/mission_control_next/frontend/styles/workbench-frame.css)
- Styles Workbench results, outcome cards, and finish controls. [`workbench-results.css`](../src/mission_control_next/frontend/styles/workbench-results.css)

### `src/mission_control_next/frontend/workbench`

- Shows the baseline commands, case choices, and approval controls in Workbench. [`baseline-controls.js`](../src/mission_control_next/frontend/workbench/baseline-controls.js)
- Draws dot patterns, plates, and other build-board art in Workbench. [`board-art.js`](../src/mission_control_next/frontend/workbench/board-art.js)
- Shows build stages and recorded runner measurements in Workbench. [`build-board.js`](../src/mission_control_next/frontend/workbench/build-board.js)
- Lets Workbench readers switch between saved build attempts. [`build-history.js`](../src/mission_control_next/frontend/workbench/build-history.js)
- Reads observed case outputs shown by Workbench comparisons and reports. [`check-observations.js`](../src/mission_control_next/frontend/workbench/check-observations.js)
- Opens Workbench's check report with recorded cases and evidence links. [`check-report.js`](../src/mission_control_next/frontend/workbench/check-report.js)
- Pairs original and target checks for Workbench outcome displays. [`check-tracks.js`](../src/mission_control_next/frontend/workbench/check-tracks.js)
- Says what a person may accept as they approve a target run, and what is sent with the approval. [`accept-ahead.js`](../src/mission_control_next/frontend/workbench/accept-ahead.js)
- Renders Workbench's provider comparison and per-run evidence. [`comparison-overview.js`](../src/mission_control_next/frontend/workbench/comparison-overview.js)
- Opens a shared evidence panel for Workbench and explanation views. [`evidence-dialog.js`](../src/mission_control_next/frontend/workbench/evidence-dialog.js)
- Builds Workbench's lists and links for saved run evidence. [`evidence-shelf.js`](../src/mission_control_next/frontend/workbench/evidence-shelf.js)
- Shows the exact execution plan and review controls in Workbench. [`execution-review.js`](../src/mission_control_next/frontend/workbench/execution-review.js)
- Sends reviewed Workbench decisions and shows the request controls. [`journey-actions.js`](../src/mission_control_next/frontend/workbench/journey-actions.js)
- Supplies status and decision text for guided-check views in Workbench. [`journey-copy.js`](../src/mission_control_next/frontend/workbench/journey-copy.js)
- Renders the current Workbench decision and previously recorded stages. [`journey-decisions.js`](../src/mission_control_next/frontend/workbench/journey-decisions.js)
- Mounts the Workbench evidence shelf, terminal, and reading position. [`journey-evidence.js`](../src/mission_control_next/frontend/workbench/journey-evidence.js)
- Presents saved execution history and machine details in Workbench. [`journey-history.js`](../src/mission_control_next/frontend/workbench/journey-history.js)
- Mounts the Workbench and coordinates its saved run state and actions. [`journey-page.js`](../src/mission_control_next/frontend/workbench/journey-page.js)
- Fits and animates the Workbench decisions rail. [`journey-rail.js`](../src/mission_control_next/frontend/workbench/journey-rail.js)
- Polls saved Workbench state and updates its current view. [`journey-refresh.js`](../src/mission_control_next/frontend/workbench/journey-refresh.js)
- Defines the guided run's Workbench page. [`journey.html`](../src/mission_control_next/frontend/workbench/journey.html)
- Opens model selection and provider comparison setup in Workbench. [`model-picker.js`](../src/mission_control_next/frontend/workbench/model-picker.js)
- Shows the proposed file edits and line counts in Workbench. [`patch-readout.js`](../src/mission_control_next/frontend/workbench/patch-readout.js)
- Shows save, discard, and download actions for completed Workbench checks. [`retention.js`](../src/mission_control_next/frontend/workbench/retention.js)
- Shows Workbench review dialogs for source sharing, plans, and decisions. [`reviews.js`](../src/mission_control_next/frontend/workbench/reviews.js)
- Reads the events and timestamps shown in the Workbench activity and terminal views. [`run-activity.js`](../src/mission_control_next/frontend/workbench/run-activity.js)
- Connects processor and stage indicators to Workbench's current run phase. [`run-circuit.js`](../src/mission_control_next/frontend/workbench/run-circuit.js)
- Shows run timing and provider usage on Workbench, Projects, and Settings. [`run-usage.js`](../src/mission_control_next/frontend/workbench/run-usage.js)
- Shows the saved file tree and source contents in Workbench. [`source-reader.js`](../src/mission_control_next/frontend/workbench/source-reader.js)
- Draws and updates the stage diagrams on Workbench. [`stage-art.js`](../src/mission_control_next/frontend/workbench/stage-art.js)
- Opens a replay of saved terminal evidence in Workbench. [`terminal-replay.js`](../src/mission_control_next/frontend/workbench/terminal-replay.js)
- Displays commands, output, and error details in Workbench's terminal. [`terminal.js`](../src/mission_control_next/frontend/workbench/terminal.js)
- Derives display state and safe controls from the saved Workbench run. [`workbench-view.js`](../src/mission_control_next/frontend/workbench/workbench-view.js)
- Summarizes the saved execution stages and next work on Workbench. [`workflow-readout.js`](../src/mission_control_next/frontend/workbench/workflow-readout.js)

## The web API

**Start here**

- Add or change a read endpoint in [`reads.py`](../src/mission_control_next/web_api/reads.py).
- Add a page action or change its input in [`actions.py`](../src/mission_control_next/web_api/actions.py), [`requests.py`](../src/mission_control_next/web_api/requests.py).
- Change status, download responses, or error wording in [`answers.py`](../src/mission_control_next/web_api/answers.py).

### `src/mission_control_next`

- Identifies the Portsmith Python package. [`__init__.py`](../src/mission_control_next/__init__.py)

### `src/mission_control_next/application`

- Exposes app operations across the API, CLI, and test boundary. [`__init__.py`](../src/mission_control_next/application/__init__.py)
- Opens guided checks and provider comparisons for the transports. [`checks.py`](../src/mission_control_next/application/checks.py)
- Exposes provider sign-in, repository, and build-helper operations. [`connections.py`](../src/mission_control_next/application/connections.py)
- Exposes saved reports and source downloads. [`exports.py`](../src/mission_control_next/application/exports.py)
- Exposes model advice, annotations, explanations, and cancellation. [`model_requests.py`](../src/mission_control_next/application/model_requests.py)
- Inspects, saves, and reopens projects and their workspace views. [`project_data.py`](../src/mission_control_next/application/project_data.py)
- Exposes proposal review and candidate promotion operations. [`repairs.py`](../src/mission_control_next/application/repairs.py)
- Exposes plan review, build, verification, and cache operations. [`runs.py`](../src/mission_control_next/application/runs.py)
- Supplies the shared workspace default, database initialization, and status. [`workspace.py`](../src/mission_control_next/application/workspace.py)

### `src/mission_control_next/web_api`

- Groups the HTTP routes, requests, and response tools. [`__init__.py`](../src/mission_control_next/web_api/__init__.py)
- Maps named page actions to application methods. [`actions.py`](../src/mission_control_next/web_api/actions.py)
- Shapes JSON, download, and error responses for callers. [`answers.py`](../src/mission_control_next/web_api/answers.py)
- Prepares JSON-safe public values and sanitizes error details. [`public_data.py`](../src/mission_control_next/web_api/public_data.py)
- Reads the projects, status, files, and evidence requested by pages. [`reads.py`](../src/mission_control_next/web_api/reads.py)
- Defines the accepted input fields for API reads and actions. [`requests.py`](../src/mission_control_next/web_api/requests.py)
- Registers FastAPI routes, middleware, and browser assets. [`server.py`](../src/mission_control_next/web_api/server.py)
- Offers the chat's optional natural voice, and limits what it may be asked. [`voice.py`](../src/mission_control_next/web_api/voice.py)
- Turns text into speech in a process of its own, only when the voice is set up. [`voice_process.py`](../src/mission_control_next/web_api/voice_process.py)
- Supplies optional local weather data to the shared page shell. [`weather.py`](../src/mission_control_next/web_api/weather.py)

## File handling

**Start here**

- Change the accepted types or archive safety checks in [`policy.py`](../src/mission_control_next/file_handling/policy.py), [`validation.py`](../src/mission_control_next/file_handling/validation.py).
- Change what inspection discovers in a project in [`inspection.py`](../src/mission_control_next/project_analysis/inspection.py).
- Change a source export or its saved identity in [`source_export.py`](../src/mission_control_next/file_handling/source_export.py).

### `src/mission_control_next/file_handling`

- Defines the package boundary for upload and export utilities. [`__init__.py`](../src/mission_control_next/file_handling/__init__.py)
- Packages named project files and directories into ZIP bytes. [`archives.py`](../src/mission_control_next/file_handling/archives.py)
- Writes requested downloads to local destinations. [`downloads.py`](../src/mission_control_next/file_handling/downloads.py)
- Recognizes and normalizes supported source text encodings. [`encodings.py`](../src/mission_control_next/file_handling/encodings.py)
- Defines upload limits and which roles paths play in a project. [`policy.py`](../src/mission_control_next/file_handling/policy.py)
- Creates and verifies downloadable source or candidate snapshots. [`source_export.py`](../src/mission_control_next/file_handling/source_export.py)
- Validates uploads and preserves their accepted files and provenance. [`validation.py`](../src/mission_control_next/file_handling/validation.py)

### `src/mission_control_next/project_analysis`

- Groups source inspection and local machine information. [`__init__.py`](../src/mission_control_next/project_analysis/__init__.py)
- Reads optional host memory information for the UI. [`hardware.py`](../src/mission_control_next/project_analysis/hardware.py)
- Recognizes build files, dependency declarations, and test evidence. [`inspection.py`](../src/mission_control_next/project_analysis/inspection.py)

## Clang

**Start here**

- Change what Clang checks on a selected target in [`analysis.py`](../src/mission_control_next/llvm_clang/analysis.py), [`local_analysis.py`](../src/mission_control_next/llvm_clang/local_analysis.py).
- Change a saved diagnostic or its display in [`diagnostics.py`](../src/mission_control_next/llvm_clang/diagnostics.py).
- Change which source edits preserve symbol bindings in [`translation_symbols.py`](../src/mission_control_next/llvm_clang/translation_symbols.py), [`translation_tokens.py`](../src/mission_control_next/llvm_clang/translation_tokens.py).

### `src/mission_control_next/llvm_clang`

- Defines the package for Clang-based analysis and source probes. [`__init__.py`](../src/mission_control_next/llvm_clang/__init__.py)
- Plans Clang runs and binds them to a frozen baseline. [`analysis.py`](../src/mission_control_next/llvm_clang/analysis.py)
- Shapes recorded Clang diagnostics and limitations for review. [`diagnostics.py`](../src/mission_control_next/llvm_clang/diagnostics.py)
- Reads source with locally available LLVM tools and target fixtures. [`local_analysis.py`](../src/mission_control_next/llvm_clang/local_analysis.py)
- Describes target architectures and the toolchain facts used by analysis. [`machine_facts.py`](../src/mission_control_next/llvm_clang/machine_facts.py)
- Works out where a file that Clang named is, without contacting another computer. [`reported_paths.py`](../src/mission_control_next/llvm_clang/reported_paths.py)
- Tells this computer's Clang that nothing exists but the project's folders and its own headers. [`only_these_folders.py`](../src/mission_control_next/llvm_clang/only_these_folders.py)
- Reads each file as the original and the target computer, and reports what is new on the target. [`platform_differences.py`](../src/mission_control_next/llvm_clang/platform_differences.py)
- Restricts the local object inspection process's filesystem access. [`object_probe.py`](../src/mission_control_next/llvm_clang/object_probe.py)
- Declares the most used parts of the C++ library, only for reading. [`stand_in_cpp.py`](../src/mission_control_next/llvm_clang/stand_in_cpp.py)
- Declares the system headers of other computers, only for reading. [`stand_in_headers.py`](../src/mission_control_next/llvm_clang/stand_in_headers.py)
- Reads declarations, references, and macros through libclang. [`symbol_probe.py`](../src/mission_control_next/llvm_clang/symbol_probe.py)
- Checks that translated names preserve their source bindings. [`translation_symbols.py`](../src/mission_control_next/llvm_clang/translation_symbols.py)
- Locates C and C++ tokens and comments by byte span. [`translation_tokens.py`](../src/mission_control_next/llvm_clang/translation_tokens.py)

## AI shared, Codex, and Claude

**Start here**

- Change sign-in or model choices in [`login.py`](../src/mission_control_next/ai/shared/login.py), [`catalog.py`](../src/mission_control_next/ai/shared/catalog.py).
- Change the evidence a model sees in [`context_memory.py`](../src/mission_control_next/ai/shared/context_memory.py), [`repair.py`](../src/mission_control_next/workflow/repairs/repair.py).
- Change usage, cancellation, or delivery tracking in [`runtime.py`](../src/mission_control_next/ai/shared/runtime.py), [`usage.py`](../src/mission_control_next/ai/shared/usage.py).

### `src/mission_control_next/ai`

- Groups provider transports and shared model features. [`__init__.py`](../src/mission_control_next/ai/__init__.py)

### `src/mission_control_next/ai/claude`

- Groups the Claude API and Claude Code transports. [`__init__.py`](../src/mission_control_next/ai/claude/__init__.py)
- Manages Claude API credentials, capabilities, and approved requests. [`api.py`](../src/mission_control_next/ai/claude/api.py)
- Uses the official Claude Code login and reads its response and usage stream. [`cli.py`](../src/mission_control_next/ai/claude/cli.py)

### `src/mission_control_next/ai/codex`

- Defines the package for Codex access and model-assisted source tools. [`__init__.py`](../src/mission_control_next/ai/codex/__init__.py)
- Routes approved model requests to the bound account and transport. [`client.py`](../src/mission_control_next/ai/codex/client.py)
- Records the Codex model selection policy available to the workspace. [`codex_model_policy.json`](../src/mission_control_next/ai/codex/codex_model_policy.json)
- Manages Codex credential roots, account identity, and readiness. [`connection.py`](../src/mission_control_next/ai/codex/connection.py)
- Reads the model policy and checks allowed Codex model selections. [`policy.py`](../src/mission_control_next/ai/codex/policy.py)
- Runs the Codex repair conversation and records delivery evidence. [`repair_session.py`](../src/mission_control_next/ai/codex/repair_session.py)
- Requests structured advice on possible baseline checks. [`test_planner.py`](../src/mission_control_next/ai/codex/test_planner.py)

### `src/mission_control_next/ai/shared`

- Defines the package for shared and Claude-specific provider utilities. [`__init__.py`](../src/mission_control_next/ai/shared/__init__.py)
- Lists model and reasoning options and saves the owner's choice. [`catalog.py`](../src/mission_control_next/ai/shared/catalog.py)
- Binds curated project memory to the exact request approved for sharing. [`context_memory.py`](../src/mission_control_next/ai/shared/context_memory.py)
- Prepares and preserves the English source view and its archive. [`english_source.py`](../src/mission_control_next/ai/shared/english_source.py)
- Keeps live progress available during a model request. [`events.py`](../src/mission_control_next/ai/shared/events.py)
- Approves, records, and validates questions about project evidence. [`explanation.py`](../src/mission_control_next/ai/shared/explanation.py)
- Coordinates workspace-local sign-in flows for the supported providers. [`login.py`](../src/mission_control_next/ai/shared/login.py)
- Schedules and tracks approved model operations in the background. [`model_operations.py`](../src/mission_control_next/ai/shared/model_operations.py)
- Estimates model costs from reported token usage. [`pricing.py`](../src/mission_control_next/ai/shared/pricing.py)
- Supplies bounded provider process output and cancellation. [`process_io.py`](../src/mission_control_next/ai/shared/process_io.py)
- Previews and saves optional model-authored source annotations. [`reading_view.py`](../src/mission_control_next/ai/shared/reading_view.py)
- Tracks model attempts, cancellation, progress, and persisted responses. [`runtime.py`](../src/mission_control_next/ai/shared/runtime.py)
- Prepares, validates, and reopens proposed changes to source language. [`translation.py`](../src/mission_control_next/ai/shared/translation.py)
- Normalizes token counts, credits, and provider allowance evidence. [`usage.py`](../src/mission_control_next/ai/shared/usage.py)

## GitHub builds

**Start here**

- Change an account or repository selection in [`account.py`](../src/mission_control_next/github/account.py), [`repository.py`](../src/mission_control_next/github/repository.py).
- Trace dispatch, status, or downloaded artifacts in [`jobs.py`](../src/mission_control_next/github/jobs.py), [`artifacts.py`](../src/mission_control_next/github/artifacts.py).
- Change a build-helper contract only through the release procedure in [`CONTRIBUTING.md`](../CONTRIBUTING.md), [`wire.py`](../src/mission_control_next/github/wire.py), [`project_ci.py`](../src/mission_control_next/github/worker_template/backend/app/project_ci.py).

### `src/mission_control_next/github`

- Defines the package that talks to GitHub for controlled builds. [`__init__.py`](../src/mission_control_next/github/__init__.py)
- Reads GitHub accounts and binds a workspace to the selected login. [`account.py`](../src/mission_control_next/github/account.py)
- Finds and validates worker artifacts and their transport evidence. [`artifacts.py`](../src/mission_control_next/github/artifacts.py)
- Reads and shapes data returned by GitHub. [`data.py`](../src/mission_control_next/github/data.py)
- Dispatches an approved job and reads its remote status. [`jobs.py`](../src/mission_control_next/github/jobs.py)
- Prepares and verifies the private repository used for build jobs. [`repository.py`](../src/mission_control_next/github/repository.py)
- Defines and validates the app side of the versioned helper contract. [`wire.py`](../src/mission_control_next/github/wire.py)
- Selects current or archived helper source and verifies helper content. [`worker.py`](../src/mission_control_next/github/worker.py)
- Records the current build helper's expected fingerprints. [`worker_provenance.json`](../src/mission_control_next/github/worker_provenance.json)

### `src/mission_control_next/github/worker_template/.github/workflows`

- Runs the published build helper on approved GitHub runners. [`byteorder-repaired-build.yml`](../src/mission_control_next/github/worker_template/.github/workflows/byteorder-repaired-build.yml)

### `src/mission_control_next/github/worker_template/backend/app`

- Validates build requests and worker evidence on the worker side. [`project_ci.py`](../src/mission_control_next/github/worker_template/backend/app/project_ci.py)
- Handles worker execution data and stage evidence. [`project_execution_data.py`](../src/mission_control_next/github/worker_template/backend/app/project_execution_data.py)
- Defines the worker's accepted build and check recipes. [`project_suite.py`](../src/mission_control_next/github/worker_template/backend/app/project_suite.py)
- Handles wire encoding and safe data paths on the worker. [`worker_data.py`](../src/mission_control_next/github/worker_template/backend/app/worker_data.py)

### `src/mission_control_next/github/worker_template/tools/ci`

- Runs approved phases on the remote runner and records their results. [`project_execution.py`](../src/mission_control_next/github/worker_template/tools/ci/project_execution.py)
- Runs bounded subprocesses and captures their output on the runner. [`project_process.py`](../src/mission_control_next/github/worker_template/tools/ci/project_process.py)

### `src/mission_control_next/github/worker_versions`

- Preserves the worker from the artifact linking release. [`worker_build_links_v15.zip`](../src/mission_control_next/github/worker_versions/worker_build_links_v15.zip)
- Preserves the worker from the build cleanup release. [`worker_cleanup_v7.zip`](../src/mission_control_next/github/worker_versions/worker_cleanup_v7.zip)
- Preserves the worker with the Conan SDK build path. [`worker_conan_sdk_v8.zip`](../src/mission_control_next/github/worker_versions/worker_conan_sdk_v8.zip)
- Preserves the worker from the dependency planning release. [`worker_deps_v5.zip`](../src/mission_control_next/github/worker_versions/worker_deps_v5.zip)
- Preserves the worker from the expanded-source release. [`worker_large_source_v12.zip`](../src/mission_control_next/github/worker_versions/worker_large_source_v12.zip)
- Preserves the first released worker. [`worker_legacy_v1.zip`](../src/mission_control_next/github/worker_versions/worker_legacy_v1.zip)
- Preserves the worker from the library test release. [`worker_library_tests_v13.zip`](../src/mission_control_next/github/worker_versions/worker_library_tests_v13.zip)
- Preserves the worker with longer execution allowances. [`worker_longer_limits_v11.zip`](../src/mission_control_next/github/worker_versions/worker_longer_limits_v11.zip)
- Preserves the worker with increased log limits. [`worker_longer_logs_v14.zip`](../src/mission_control_next/github/worker_versions/worker_longer_logs_v14.zip)
- Preserves the worker with native build support. [`worker_native_v2.zip`](../src/mission_control_next/github/worker_versions/worker_native_v2.zip)
- Preserves the worker from the package support release. [`worker_package_v6.zip`](../src/mission_control_next/github/worker_versions/worker_package_v6.zip)
- Preserves the worker from the expanded-platform release. [`worker_platforms_v9.zip`](../src/mission_control_next/github/worker_versions/worker_platforms_v9.zip)
- Preserves the worker that kept runtime evidence, the release before v19. [`worker_runtime_evidence_v18b.zip`](../src/mission_control_next/github/worker_versions/worker_runtime_evidence_v18b.zip)
- Preserves the worker for larger projects, installed on 1 December. [`worker_larger_projects_v19.zip`](../src/mission_control_next/github/worker_versions/worker_larger_projects_v19.zip)
- Preserves the worker for more projects, installed on 3 December. [`worker_more_projects_v21.zip`](../src/mission_control_next/github/worker_versions/worker_more_projects_v21.zip)
- Preserves the worker that keeps results that fit, installed on 3 December. [`worker_results_that_fit_v22.zip`](../src/mission_control_next/github/worker_versions/worker_results_that_fit_v22.zip)
- Preserves the worker that keeps what a passing test prints, written on 4 December and never installed by itself. [`worker_whole_test_output_v23.zip`](../src/mission_control_next/github/worker_versions/worker_whole_test_output_v23.zip)
- Preserves the worker with the SDK build path. [`worker_sdk_v3.zip`](../src/mission_control_next/github/worker_versions/worker_sdk_v3.zip)
- Preserves the worker with selected checks. [`worker_selected_checks_v10.zip`](../src/mission_control_next/github/worker_versions/worker_selected_checks_v10.zip)
- Preserves the worker with the static runtime build path. [`worker_staticcrt_v4.zip`](../src/mission_control_next/github/worker_versions/worker_staticcrt_v4.zip)
- Preserves the worker from the Windows MSVC mode release. [`worker_windows_msvc_mode_v16.zip`](../src/mission_control_next/github/worker_versions/worker_windows_msvc_mode_v16.zip)

## Storage

**Start here**

- Change a saved project, revision, or library entry in [`project_store.py`](../src/mission_control_next/storage/project_store.py), [`library.py`](../src/mission_control_next/storage/library.py).
- Change workflow record identity or visibility in [`journal.py`](../src/mission_control_next/workflow/records/journal.py), [`workflow_scope.py`](../src/mission_control_next/storage/workflow_scope.py).
- Change what project memory can be retrieved in [`memory.py`](../src/mission_control_next/storage/memory.py).

### `src/mission_control_next/storage`

- Defines the package for persistent workspace state. [`__init__.py`](../src/mission_control_next/storage/__init__.py)
- Stores and explicitly associates verified build archives with plans. [`build_cache.py`](../src/mission_control_next/storage/build_cache.py)
- Opens the workspace SQLite database and applies numbered migrations. [`database.py`](../src/mission_control_next/storage/database.py)
- Handles private local file permissions and locking. [`host_files.py`](../src/mission_control_next/storage/host_files.py)
- Produces content identities for records, files, and source trees. [`identities.py`](../src/mission_control_next/storage/identities.py)
- Tracks saved projects, drafts, footprints, and library lifecycle actions. [`library.py`](../src/mission_control_next/storage/library.py)
- Stores curated project memory and selects evidence for approved model requests. [`memory.py`](../src/mission_control_next/storage/memory.py)
- Saves and verifies uploads, source revisions, and consistent read snapshots. [`project_store.py`](../src/mission_control_next/storage/project_store.py)
- Keeps private per-workspace connection settings. [`settings.py`](../src/mission_control_next/storage/settings.py)
- Enforces provider-branch isolation and approved historical reads. [`workflow_scope.py`](../src/mission_control_next/storage/workflow_scope.py)

### `src/mission_control_next/storage/migrations`

- Creates the initial workspace database tables. [`001_foundation.sql`](../src/mission_control_next/storage/migrations/001_foundation.sql)
- Adds project intake, source revisions, and saved file data. [`002_intake.sql`](../src/mission_control_next/storage/migrations/002_intake.sql)
- Adds the saved record and evidence structures used by workflows. [`003_baseline.sql`](../src/mission_control_next/storage/migrations/003_baseline.sql)
- Adds the saved project library and draft tracking. [`004_project_library.sql`](../src/mission_control_next/storage/migrations/004_project_library.sql)

### `src/mission_control_next/workflow/records`

- Groups the retained workflow journal and usage records. [`__init__.py`](../src/mission_control_next/workflow/records/__init__.py)
- Persists workflow records and evidence and checks access to them. [`journal.py`](../src/mission_control_next/workflow/records/journal.py)
- Reports per-run timing, model usage, cost, and wider account allowance. [`run_usage.py`](../src/mission_control_next/workflow/records/run_usage.py)

## Reports

**Start here**

- Change the current Workbench downloads or evidence bundle in [`journey_report.py`](../src/mission_control_next/reports/journey_report.py).
- Change what a new check's report says, and in what order, in [`answer_first.py`](../src/mission_control_next/reports/answer_first.py).
- Change the older Workspace PDF in [`pdf.py`](../src/mission_control_next/reports/pdf.py).
- Change the result language or comparison status in [`outcomes.py`](../src/mission_control_next/reports/outcomes.py).

### `src/mission_control_next/reports`

- Defines the package that produces reports from saved evidence. [`__init__.py`](../src/mission_control_next/reports/__init__.py)
- Says a new check's answer first: why, what changed, what ran and each check by name. [`answer_first.py`](../src/mission_control_next/reports/answer_first.py)
- Generates guided-check PDFs, evidence archives, and logs. [`journey_report.py`](../src/mission_control_next/reports/journey_report.py)
- Describes confirmed outcomes and their limitations. [`outcomes.py`](../src/mission_control_next/reports/outcomes.py)
- Snapshots and renders the older Workspace PDF report. [`pdf.py`](../src/mission_control_next/reports/pdf.py)

### `src/mission_control_next/reports/fonts`

- Supplies bold report labels and headings. [`NotoSans-Bold.ttf`](../src/mission_control_next/reports/fonts/NotoSans-Bold.ttf)
- Supplies regular report text. [`NotoSans-Regular.ttf`](../src/mission_control_next/reports/fonts/NotoSans-Regular.ttf)
- Supplies report examples, commands, and code text. [`NotoSansMono-Regular.ttf`](../src/mission_control_next/reports/fonts/NotoSansMono-Regular.ttf)
- Contains the license for the report fonts. [`OFL.txt`](../src/mission_control_next/reports/fonts/OFL.txt)
- Records the sources and versions of the embedded report fonts. [`PROVENANCE.md`](../src/mission_control_next/reports/fonts/PROVENANCE.md)

## The guided check

**Start here**

- Change the baseline evidence, test menu, or approved plan in [`planner.py`](../src/mission_control_next/baseline_creation/planner.py), [`guided_checks.py`](../src/mission_control_next/baseline_creation/guided_checks.py).
- Change the guided check's decisions or progress in [`journey.py`](../src/mission_control_next/workflow/guided/journey.py), [`target.py`](../src/mission_control_next/workflow/runs/target.py).
- Change candidate approval, revision history, or verification in [`repair.py`](../src/mission_control_next/workflow/repairs/repair.py), [`revisions.py`](../src/mission_control_next/workflow/repairs/revisions.py), [`verification.py`](../src/mission_control_next/workflow/runs/verification.py).

### `src/mission_control_next/baseline_creation`

- Defines the package that prepares original-platform baseline evidence. [`__init__.py`](../src/mission_control_next/baseline_creation/__init__.py)
- Provides the frozen entry point for a portable baseline capture kit. [`capture_kit.py`](../src/mission_control_next/baseline_creation/capture_kit.py)
- Reads supported CMake declarations and their conditions. [`cmake_reading.py`](../src/mission_control_next/baseline_creation/cmake_reading.py)
- Collects dependency documentation and evidence for the owner's review. [`dependencies.py`](../src/mission_control_next/baseline_creation/dependencies.py)
- Assembles the case choices for an approved original-platform plan. [`guided_checks.py`](../src/mission_control_next/baseline_creation/guided_checks.py)
- Explains which approved steps ran and what their evidence shows. [`observations.py`](../src/mission_control_next/baseline_creation/observations.py)
- Proposes, prepares, and identifies a baseline plan for a project. [`planner.py`](../src/mission_control_next/baseline_creation/planner.py)
- Defines the frozen portable baseline format and comparison rules. [`portable_format.py`](../src/mission_control_next/baseline_creation/portable_format.py)
- Classifies real-project inputs that can be left out of the build. [`real_projects.py`](../src/mission_control_next/baseline_creation/real_projects.py)

### `src/mission_control_next/workflow`

- Defines the package coordinating saved checks and review decisions. [`__init__.py`](../src/mission_control_next/workflow/__init__.py)
- Keeps the provider-process imports used by the GitHub account service available. [`process_io.py`](../src/mission_control_next/workflow/process_io.py)

### `src/mission_control_next/workflow/guided`

- Groups the guided check and portable baseline workflows. [`__init__.py`](../src/mission_control_next/workflow/guided/__init__.py)
- Records owner decisions and advances the guided check through its stages. [`journey.py`](../src/mission_control_next/workflow/guided/journey.py)
- Builds execution requests and verifies evidence from guided worker runs. [`journey_execution.py`](../src/mission_control_next/workflow/guided/journey_execution.py)
- Says why a run that did not pass stopped a check, from the run's own records. [`why_stopped.py`](../src/mission_control_next/workflow/guided/why_stopped.py)
- Selects the saved run evidence available to answer questions. [`journey_explanation.py`](../src/mission_control_next/workflow/guided/journey_explanation.py)
- Plans an original-platform check of the accepted candidate. [`original_recheck.py`](../src/mission_control_next/workflow/guided/original_recheck.py)
- Exports, imports, and compares portable original-platform evidence. [`portable_baseline.py`](../src/mission_control_next/workflow/guided/portable_baseline.py)

### `src/mission_control_next/workflow/repairs`

- Groups proposals, delivery, and candidate revisions. [`__init__.py`](../src/mission_control_next/workflow/repairs/__init__.py)
- Prepares, validates, and records model proposals and their owner reviews. [`repair.py`](../src/mission_control_next/workflow/repairs/repair.py)
- Starts deferred repair delivery and recovers its local receipt. [`repair_delivery.py`](../src/mission_control_next/workflow/repairs/repair_delivery.py)
- Promotes approved source edits and verifies the resulting revision ancestry. [`revisions.py`](../src/mission_control_next/workflow/repairs/revisions.py)

### `src/mission_control_next/workflow/runs`

- Groups approved execution, cancellation, and verification. [`__init__.py`](../src/mission_control_next/workflow/runs/__init__.py)
- Prepares scoped cancellation approval and preserves the observed result. [`cancellation.py`](../src/mission_control_next/workflow/runs/cancellation.py)
- Reopens execution evidence and runs or reconciles approved plans. [`execution.py`](../src/mission_control_next/workflow/runs/execution.py)
- Maintains approved decisions and related evidence for manual workflow actions. [`reviews.py`](../src/mission_control_next/workflow/runs/reviews.py)
- Reads remote stage progress for the matching worker attempt. [`run_progress.py`](../src/mission_control_next/workflow/runs/run_progress.py)
- Plans target builds and verification linked to original-platform evidence. [`target.py`](../src/mission_control_next/workflow/runs/target.py)
- Compares recorded target behavior against the approved baseline. [`verification.py`](../src/mission_control_next/workflow/runs/verification.py)

### `src/mission_control_next/workflow/workspace`

- Groups the older Workspace view and its provider comparisons. [`__init__.py`](../src/mission_control_next/workflow/workspace/__init__.py)
- Maintains isolated provider branches under common comparison conditions. [`comparison.py`](../src/mission_control_next/workflow/workspace/comparison.py)
- Derives the progress and next actions shown by the older Workspace. [`presentation.py`](../src/mission_control_next/workflow/workspace/presentation.py)
- Presents the saved project settings and evidence for the older Workspace. [`state.py`](../src/mission_control_next/workflow/workspace/state.py)

## Installing and starting

**Start here**

- Change the installed command, desktop shortcut, or uninstall in [`portsmith_setup.py`](../install/portsmith_setup.py).
- Change workspace discovery or server startup in [`launcher.py`](../src/mission_control_next/startup/launcher.py).
- Change package contents or installation checks in [`pyproject.toml`](../pyproject.toml), [`verify_install.py`](../install/verify_install.py).

### `.`

- Defines packaging, dependencies, shipped data, and static check configuration. [`pyproject.toml`](../pyproject.toml)

### `.github/workflows`

- Runs install verification on the supported CI operating systems. [`install.yml`](../.github/workflows/install.yml)

### `install`

- Starts setup from PowerShell on Windows. [`install.ps1`](../install/install.ps1)
- Starts setup from a POSIX shell on macOS or Linux. [`install.sh`](../install/install.sh)
- Bootstraps the checkout environment and starts development or installed Portsmith. [`mission_control.py`](../install/mission_control.py)
- Manages installation, shortcuts, verification, and uninstallation. [`portsmith_setup.py`](../install/portsmith_setup.py)
- Exercises a disposable installation from start through uninstall. [`try_install.py`](../install/try_install.py)
- Starts uninstall from PowerShell. [`uninstall.ps1`](../install/uninstall.ps1)
- Starts uninstall from a POSIX shell. [`uninstall.sh`](../install/uninstall.sh)
- Checks the deployed files and loopback web routes. [`verify_install.py`](../install/verify_install.py)

### `install/start-here`

- The one file a person opens in a download, for each system. The download builder puts it at the top of the ZIP. [`Install Portsmith.command`](../install/start-here/Install%20Portsmith.command), [`Install Portsmith.cmd`](../install/start-here/Install%20Portsmith.cmd), [`install.sh`](../install/start-here/install.sh)

### `src/mission_control_next`

- Runs the package's command-line entry point. [`__main__.py`](../src/mission_control_next/__main__.py)
- Keeps the desktop launcher's saved module command working. [`launcher.py`](../src/mission_control_next/launcher.py)

### `src/mission_control_next/startup`

- Groups the installed launcher, terminal commands, and container startup. [`__init__.py`](../src/mission_control_next/startup/__init__.py)
- Exposes project, connection, and evidence operations on the command line. [`cli.py`](../src/mission_control_next/startup/cli.py)
- Provides application capabilities and workspace dependencies. [`container.py`](../src/mission_control_next/startup/container.py)
- Starts and stops Portsmith and chooses its persistent workspace. [`launcher.py`](../src/mission_control_next/startup/launcher.py)

## Self-tests

**Start here**

- Exercise saved state or web API behavior with [`test_whole_check.py`](../tests/test_whole_check.py), [`test_server_requests.py`](../tests/test_server_requests.py).
- Exercise page behavior using the shared fixture in [`test_workbench_pages.py`](../tests/test_workbench_pages.py), [`test_other_pages.py`](../tests/test_other_pages.py), [`page_world.py`](../tests/page_world.py).
- Compare appearance or saved-run compatibility with [`look_compare.py`](../tests/look_compare.py), [`saved_runs_compare.py`](../tests/saved_runs_compare.py).

### `.`

- Records the local safety rules and commands for completing a change. [`CONTRIBUTING.md`](../CONTRIBUTING.md)

### `.github/workflows`

- Runs the checks selected for additional operating systems. [`tests-other-systems.yml`](../.github/workflows/tests-other-systems.yml)
- Runs the main self-test and static check workflow. [`tests.yml`](../.github/workflows/tests.yml)

### `tests`

- Drives hidden Chrome through its local debugging interface. [`browser.py`](../tests/browser.py)
- Checks existing Python syntax trees against a Git revision while ignoring docstrings. [`check_comment_only.py`](../tests/check_comment_only.py)
- Compares browser readings between two source trees or records a reference. [`look_compare.py`](../tests/look_compare.py)
- Stores the browser appearance reference used by the visual self-tests. [`look_reference.json.gz`](../tests/look_reference.json.gz)
- Compares project requests with and without saved memory using a stand-in model. [`memory_bench.py`](../tests/memory_bench.py)
- Hosts a stand-in app and shared helpers for browser self-tests. [`page_world.py`](../tests/page_world.py)
- Fingerprints saved workspace behavior using offline source trees. [`saved_runs_compare.py`](../tests/saved_runs_compare.py)
- Simulates a local Claude Code login and response stream. [`standin_claude.py`](../tests/standin_claude.py)
- Simulates Claude API responses without network requests. [`standin_claude_api.py`](../tests/standin_claude_api.py)
- Simulates the Codex app server and its responses. [`standin_codex.py`](../tests/standin_codex.py)
- Simulates build dispatch, stages, and evidence without GitHub jobs. [`standin_github.py`](../tests/standin_github.py)
- Checks cache identities, compatible artifacts, and explicit association. [`test_build_cache.py`](../tests/test_build_cache.py)
- Checks what a proposed repair may change in a build file. [`test_build_file_rules.py`](../tests/test_build_file_rules.py)
- Checks planning constraints, evidence, and approval requirements. [`test_build_plan.py`](../tests/test_build_plan.py)
- Checks Clang plan and diagnostic behavior. [`test_clang_analysis.py`](../tests/test_clang_analysis.py)
- Checks that a Windows build stopped by clang-cl's reading of `-Wall` says so. [`test_clang_cl_wall.py`](../tests/test_clang_cl_wall.py)
- Checks Claude API binding and response handling with a stand-in. [`test_claude_api.py`](../tests/test_claude_api.py)
- Checks Claude Code session and usage handling. [`test_claude_session.py`](../tests/test_claude_session.py)
- Checks repository size and architectural boundaries. [`test_code_shape.py`](../tests/test_code_shape.py)
- Checks Codex session progress, replies, and cancellation. [`test_codex_session.py`](../tests/test_codex_session.py)
- Checks approved English source edits and downloads. [`test_english_source.py`](../tests/test_english_source.py)
- Checks that a repair may change a large file with exact replacements, and the diff each kind of edit gets. [`test_exact_replacements.py`](../tests/test_exact_replacements.py)
- Checks that names from web addresses and from Clang never reach another computer. [`test_far_away_names.py`](../tests/test_far_away_names.py)
- Checks startup and workspace selection behavior. [`test_first_launch.py`](../tests/test_first_launch.py)
- Checks setup and uninstallation behavior with temporary locations. [`test_install.py`](../tests/test_install.py)
- Checks that the times Google Test prints for each test are left out of a comparison, and nothing else with them. [`test_google_test_times.py`](../tests/test_google_test_times.py)
- Checks that line endings or the .exe on test programs can be accepted when a target run is approved, and nothing wider. [`test_accepted_before_the_run.py`](../tests/test_accepted_before_the_run.py)
- Checks that the run history says when a finished check's difference was accepted, and by whom, and that a check finished before this reads as it did. [`test_accepted_in_run_history.py`](../tests/test_accepted_in_run_history.py)
- Checks that a check which stops says why, from the run's own records, and that the words change no result. [`test_why_a_check_stopped.py`](../tests/test_why_a_check_stopped.py)
- Checks that a build that fails says its first error, as each compiler writes one, and quotes nothing else. [`test_a_failed_build_says_why.py`](../tests/test_a_failed_build_says_why.py)
- Checks that a check may go on without a test its plan names and the original does not have, only then, and that the result says so. [`test_tests_the_original_lacks.py`](../tests/test_tests_the_original_lacks.py)
- Checks that the name of the folder the build helper works in is left out of a comparison, and nothing else with it, and what the Checks view then says of each check. [`test_build_folder.py`](../tests/test_build_folder.py)
- Checks line-ending normalization at supported comparison boundaries. [`test_line_endings.py`](../tests/test_line_endings.py)
- Checks that a Windows run whose tests could not start for a missing library says so, and that no other run does. [`test_missing_library.py`](../tests/test_missing_library.py)
- Checks static analysis findings on representative C and C++ source. [`test_local_analysis_real_code.py`](../tests/test_local_analysis_real_code.py)
- Checks that the shared visual modules and assets are installed and served. [`test_look.py`](../tests/test_look.py)
- Checks computed appearance against the recorded browser reference. [`test_look_unchanged.py`](../tests/test_look_unchanged.py)
- Checks supported target, compiler, and host facts. [`test_machine_facts.py`](../tests/test_machine_facts.py)
- Checks the offline memory bench and saved request boundaries. [`test_memory_bench.py`](../tests/test_memory_bench.py)
- Checks provider comparison isolation for the older Workspace. [`test_older_page_comparison.py`](../tests/test_older_page_comparison.py)
- Checks manual execution records and validation. [`test_older_page_execution.py`](../tests/test_older_page_execution.py)
- Checks the older Workspace's target build and verification planning. [`test_older_page_target.py`](../tests/test_older_page_target.py)
- Checks New Check, Projects, and Settings in Chrome. [`test_other_pages.py`](../tests/test_other_pages.py)
- Checks what is preserved when model delivery returns only partial output. [`test_output_kept_in_part.py`](../tests/test_output_kept_in_part.py)
- Checks that choosing an example again leaves one draft. [`test_example_drafts.py`](../tests/test_example_drafts.py)
- Checks unlisted test programs, publishing-only Conan recipes, locked test files, and files too large to replace whole. [`test_more_libraries.py`](../tests/test_more_libraries.py)
- Checks program folders chosen only when unset, tests that run their program by path, valgrind switches, and the extra files a repair request sends. [`test_output_folders_and_includers.py`](../tests/test_output_folders_and_includers.py)
- Checks provider catalog, binding, sign-in, and progress edge cases. [`test_overnight_account_state.py`](../tests/test_overnight_account_state.py)
- Checks portable kit integrity and baseline comparison. [`test_overnight_portable_baseline.py`](../tests/test_overnight_portable_baseline.py)
- Checks that saved reports respect evidence and preserve their contents. [`test_overnight_reports.py`](../tests/test_overnight_reports.py)
- Checks that cached builds and revision transitions preserve saved records. [`test_overnight_saved_records.py`](../tests/test_overnight_saved_records.py)
- Checks the boundaries of model source-sharing contexts. [`test_overnight_source_context.py`](../tests/test_overnight_source_context.py)
- Checks that dependency documentation fetches stay within supported official sources. [`test_package_documentation.py`](../tests/test_package_documentation.py)
- Checks that decoration moves together, at its usual speed, and stops when nobody is there. [`test_pace.py`](../tests/test_pace.py)
- Checks that a Windows run says when only the `.exe` on a project's test programs differs. [`test_program_suffix.py`](../tests/test_program_suffix.py)
- Checks browser layouts across pages and viewport widths. [`test_pages_in_a_browser.py`](../tests/test_pages_in_a_browser.py)
- Checks that the page self-tests wait longer for Chrome's start than for any later answer. [`test_browser_start.py`](../tests/test_browser_start.py)
- Checks project memory isolation and approval binding. [`test_project_memory.py`](../tests/test_project_memory.py)
- Checks real-project planning and stand-in build evidence. [`test_real_projects.py`](../tests/test_real_projects.py)
- Checks that a Windows build stopped by Clang's warnings can be made with Microsoft's compiler when a person asks, and nowhere else. [`test_helper_v25.py`](../tests/test_helper_v25.py)
- Checks that Windows checks which could not find the build's own library can be run with it on their path when a person asks, and nowhere else. [`test_helper_v26.py`](../tests/test_helper_v26.py)
- Checks build helper v27: CTest's results are read as UTF-8 on every machine, and the LLVM step goes on past a file the project's own build did not compile. [`test_helper_v27.py`](../tests/test_helper_v27.py)
- Checks build helper v28: the CMake the helper installs is one place in a test's command, a step may print bytes that are not UTF-8, and a byte kept as its number is not a number. [`test_helper_v28.py`](../tests/test_helper_v28.py)
- Checks build helper v29: on a Mac the helper's folder is one folder by either of its two names. [`test_helper_v29.py`](../tests/test_helper_v29.py)
- Checks build helper v30: valgrind can be installed on the Linux build machines for a check, only when a person chooses it and only there. [`test_helper_v30.py`](../tests/test_helper_v30.py)
- Checks build helper v31: a project can be built and tested for 32-bit x86 Linux, on the 64-bit Linux build machine. [`test_helper_v31.py`](../tests/test_helper_v31.py)
- Checks that valgrind's own report in what a test prints is not compared, but for its count of errors. [`test_valgrinds_own_lines.py`](../tests/test_valgrinds_own_lines.py)
- Checks that a new check's report says what stopped each run in the check's own words, and that an earlier check keeps its report. [`test_report_says_why.py`](../tests/test_report_says_why.py)
- Checks remote execution contracts with the GitHub stand-in. [`test_remote_build.py`](../tests/test_remote_build.py)
- Checks that a question GitHub does not answer is asked again, and that what starts a build is never sent twice. [`test_github_asked_again.py`](../tests/test_github_asked_again.py)
- Checks what only the target computer's compiler would say, with three sets of known bugs. [`test_platform_differences.py`](../tests/test_platform_differences.py)
- Checks that a project cannot read a file outside it, or learn whether one is there, with the include check switched off. [`test_only_these_folders.py`](../tests/test_only_these_folders.py)
- Checks when sanitizer flags are accepted and carried into plans. [`test_sanitizer_choice.py`](../tests/test_sanitizer_choice.py)
- Checks the offline saved-run comparison and its difference reporting. [`test_saved_runs_compare.py`](../tests/test_saved_runs_compare.py)
- Checks the FastAPI boundary, request validation, and saved responses. [`test_server_requests.py`](../tests/test_server_requests.py)
- Checks project and build metadata read from uploaded source. [`test_source_inspection.py`](../tests/test_source_inspection.py)
- Checks libclang symbol readings and translation safety. [`test_symbol_probe.py`](../tests/test_symbol_probe.py)
- Checks upload safety, file roles, and archive validation. [`test_uploads.py`](../tests/test_uploads.py)
- Checks the optional natural voice with a stand-in, and that its reports stay off. [`test_voice.py`](../tests/test_voice.py)
- Checks optional weather handling with stand-in data. [`test_weather.py`](../tests/test_weather.py)
- Checks the guided check end to end with stand-in services. [`test_whole_check.py`](../tests/test_whole_check.py)
- Checks Workbench stage, control, and evidence behavior in Chrome. [`test_workbench_pages.py`](../tests/test_workbench_pages.py)

### `tests/evidence`

- Holds 72 known portability bugs with their fixed versions. They were locked before they were measured. [`known_portability_bugs.json`](../tests/evidence/known_portability_bugs.json)
- Holds ordinary C++ with nothing wrong in it, to check that its library is understood. [`ordinary_cpp.cpp`](../tests/evidence/ordinary_cpp.cpp)
- Records prior evidence for the Workbench build panel. [`workbench-build-panel-qa.md`](../tests/evidence/workbench-build-panel-qa.md)

### `tests/security-probes`

- Records the boundaries and purpose of the opt-in security probes. [`README.md`](../tests/security-probes/README.md)
- Contains the opt-in text-encoding safety probe. [`attack_bom.py`](../tests/security-probes/attack_bom.py)
- Contains an opt-in Clang isolation probe. [`attack_clang.py`](../tests/security-probes/attack_clang.py)
- Contains a second opt-in Clang isolation probe. [`attack_clang2.py`](../tests/security-probes/attack_clang2.py)
- Contains the opt-in upload safety probe. [`attack_upload.py`](../tests/security-probes/attack_upload.py)
- Provides the ordinary-project control for the opt-in probes. [`normal_check.py`](../tests/security-probes/normal_check.py)
- Provides a manual reader for probe results. [`probe_read.py`](../tests/security-probes/probe_read.py)

## Built-in examples

**Start here**

- Change the C example or its test cases in [`CMakeLists.txt`](../examples/shopping-total/CMakeLists.txt), [`main.c`](../examples/shopping-total/src/main.c).
- Change the C++ example or its test cases in [`CMakeLists.txt`](../examples/thermal-drift-cpp/CMakeLists.txt), [`main.cpp`](../examples/thermal-drift-cpp/src/main.cpp).
- Regenerate the downloadable example archives with [`build_examples.py`](../examples/build_examples.py).

### `examples`

- Preserves the intended line endings and binary contents of example fixtures. [`.gitattributes`](../examples/.gitattributes)
- Packs the two checked-in projects as the browser's example uploads. [`build_examples.py`](../examples/build_examples.py)

### `examples/shopping-total`

- Defines the C example build and its declared CTest cases. [`CMakeLists.txt`](../examples/shopping-total/CMakeLists.txt)
- Describes the original C example and its usage. [`README.md`](../examples/shopping-total/README.md)

### `examples/shopping-total/fixtures`

- Provides a cart for the bulk-discount check. [`bulk.cart`](../examples/shopping-total/fixtures/bulk.cart)
- Provides the ordinary price catalog for shopping fixtures. [`catalog.txt`](../examples/shopping-total/fixtures/catalog.txt)
- Provides an empty-input shopping fixture. [`empty.cart`](../examples/shopping-total/fixtures/empty.cart)
- Provides the shopping input for the receipt ordering check. [`priority.cart`](../examples/shopping-total/fixtures/priority.cart)
- Provides the shopping input for the loyalty discount check. [`repeat.cart`](../examples/shopping-total/fixtures/repeat.cart)
- Provides the shopping input for the seasonal catalog check. [`season.cart`](../examples/shopping-total/fixtures/season.cart)
- Provides the alternate seasonal price catalog. [`specials.txt`](../examples/shopping-total/fixtures/specials.txt)
- Provides the cart for the three-item check. [`tea.cart`](../examples/shopping-total/fixtures/tea.cart)

### `examples/shopping-total/src`

- Reads and represents items in an input cart. [`cart.c`](../examples/shopping-total/src/cart.c)
- Declares the cart item types and reader. [`cart.h`](../examples/shopping-total/src/cart.h)
- Loads the catalog and looks up item prices. [`catalog.c`](../examples/shopping-total/src/catalog.c)
- Declares the catalog and pricing interface. [`catalog.h`](../examples/shopping-total/src/catalog.h)
- Calculates the discounts applied to a purchase. [`discount.c`](../examples/shopping-total/src/discount.c)
- Declares the discount calculation interface. [`discount.h`](../examples/shopping-total/src/discount.h)
- Reads command-line inputs and prints the shopping receipt. [`main.c`](../examples/shopping-total/src/main.c)
- Formats the receipt from cart, catalog, and totals. [`receipt.c`](../examples/shopping-total/src/receipt.c)
- Declares receipt formatting for the example. [`receipt.h`](../examples/shopping-total/src/receipt.h)

### `examples/shopping-total/tests`

- Runs a shopping fixture and checks its expected output. [`check.cmake`](../examples/shopping-total/tests/check.cmake)
- Provides the source template for a CTest launcher. [`check_launcher.c.in`](../examples/shopping-total/tests/check_launcher.c.in)
- Defines how the shopping example registers check launchers. [`launcher.cmake`](../examples/shopping-total/tests/launcher.cmake)

### `examples/shopping-total/tests/expected`

- Records the expected receipt for the bulk discount. [`bulk_discount.txt`](../examples/shopping-total/tests/expected/bulk_discount.txt)
- Records the expected receipt for an empty cart. [`empty_cart.txt`](../examples/shopping-total/tests/expected/empty_cart.txt)
- Records the expected receipt for the loyalty discount. [`loyalty_discount.txt`](../examples/shopping-total/tests/expected/loyalty_discount.txt)
- Records the expected ordering of receipt entries. [`receipt_order.txt`](../examples/shopping-total/tests/expected/receipt_order.txt)
- Records the expected receipt with seasonal prices. [`seasonal_catalog.txt`](../examples/shopping-total/tests/expected/seasonal_catalog.txt)
- Records the expected receipt for three items. [`three_items.txt`](../examples/shopping-total/tests/expected/three_items.txt)

### `examples/thermal-drift-cpp`

- Defines the C++ example build and its declared CTest cases. [`CMakeLists.txt`](../examples/thermal-drift-cpp/CMakeLists.txt)
- Describes the original thermal drift example and its usage. [`README.md`](../examples/thermal-drift-cpp/README.md)

### `examples/thermal-drift-cpp/fixtures`

- Provides the negative-reading packet fixture. [`minus-one.pkt`](../examples/thermal-drift-cpp/fixtures/minus-one.pkt)
- Provides readings from multiple sensors. [`multisensor.pkt`](../examples/thermal-drift-cpp/fixtures/multisensor.pkt)
- Provides the factory calibration offset fixture. [`offset-plus-two.cal`](../examples/thermal-drift-cpp/fixtures/offset-plus-two.cal)
- Provides the steady-temperature packet fixture. [`steady.pkt`](../examples/thermal-drift-cpp/fixtures/steady.pkt)
- Provides the rising-temperature packet fixture. [`warming.pkt`](../examples/thermal-drift-cpp/fixtures/warming.pkt)
- Provides a packet export with Windows line endings. [`windows-export.pkt`](../examples/thermal-drift-cpp/fixtures/windows-export.pkt)

### `examples/thermal-drift-cpp/src`

- Reads and applies the calibration inputs. [`calibration.cpp`](../examples/thermal-drift-cpp/src/calibration.cpp)
- Declares the calibration types and operations. [`calibration.hpp`](../examples/thermal-drift-cpp/src/calibration.hpp)
- Calculates changes across thermal readings. [`delta.cpp`](../examples/thermal-drift-cpp/src/delta.cpp)
- Declares the thermal change calculations. [`delta.hpp`](../examples/thermal-drift-cpp/src/delta.hpp)
- Reads inputs, processes the readings, and prints the report. [`main.cpp`](../examples/thermal-drift-cpp/src/main.cpp)
- Reads thermal measurements from packet inputs. [`packet_reader.cpp`](../examples/thermal-drift-cpp/src/packet_reader.cpp)
- Declares thermal packet types and the reader. [`packet_reader.hpp`](../examples/thermal-drift-cpp/src/packet_reader.hpp)
- Formats temperature changes for the example output. [`report.cpp`](../examples/thermal-drift-cpp/src/report.cpp)
- Declares report output for thermal measurements. [`report.hpp`](../examples/thermal-drift-cpp/src/report.hpp)

### `examples/thermal-drift-cpp/tests`

- Runs a thermal packet fixture and compares its output. [`check.cmake`](../examples/thermal-drift-cpp/tests/check.cmake)
- Provides the C++ source template for a CTest launcher. [`check_launcher.cpp.in`](../examples/thermal-drift-cpp/tests/check_launcher.cpp.in)
- Defines how the thermal example registers check launchers. [`launcher.cmake`](../examples/thermal-drift-cpp/tests/launcher.cmake)

### `examples/thermal-drift-cpp/tests/expected`

- Records the expected factory-calibrated output. [`factory_offset.txt`](../examples/thermal-drift-cpp/tests/expected/factory_offset.txt)
- Records the expected output for a negative reading. [`minus_one.txt`](../examples/thermal-drift-cpp/tests/expected/minus_one.txt)
- Records the expected reports for multiple sensors. [`multisensor.txt`](../examples/thermal-drift-cpp/tests/expected/multisensor.txt)
- Records the expected output for steady readings. [`steady.txt`](../examples/thermal-drift-cpp/tests/expected/steady.txt)
- Records the expected output for rising readings. [`warming.txt`](../examples/thermal-drift-cpp/tests/expected/warming.txt)

## Verify the labels revision

Run the syntax check from the `codex/labels` worktree.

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
