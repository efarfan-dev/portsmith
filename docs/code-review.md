# Code review

These are candidates for later changes. The links point to the lines on this branch.
We counted physical lines from each function definition through its closing line, including
comments and blank lines. The Python count covers all existing tracked Python files, including
helpers, installers, previews, and self-tests. The JavaScript count covers all browser scripts
under `frontend/`, including methods and nested callbacks. Nested spans are included in the
enclosing function's count. The four shell and PowerShell setup wrappers are all under 30 lines.

We checked the unused candidates against imports, registered routes, and in-repository name
references as applicable. The findings do not cover calls from another checkout or an installed
client using a legacy URL. The duplicate and naming findings are examples with specific next
changes.

## Python functions over 100 lines (59)

| Location | Function | Lines | What we would do |
| --- | --- | ---: | --- |
| [`application.py:81`](../src/mission_control_next/application.py#L81) | `open_project` | 124 | Extract run selection and the older Workspace projection so each can be checked on its own. |
| [`baseline_creation/observations.py:59`](../src/mission_control_next/baseline_creation/observations.py#L59) | `summarize` | 110 | Project each stage kind independently and keep the final freeze decision in one place. |
| [`baseline_creation/planner.py:97`](../src/mission_control_next/baseline_creation/planner.py#L97) | `proposal` | 180 | Separate root and target selection, check selection, and the review document. |
| [`baseline_creation/real_projects.py:134`](../src/mission_control_next/baseline_creation/real_projects.py#L134) | `library_tests` | 135 | Separate CTest declaration discovery from creating the execution files. |
| [`codex/client.py:84`](../src/mission_control_next/codex/client.py#L84) | `CodexConnection._codex_request` | 183 | Separate transport setup, conversation lifecycle, and reply metering. |
| [`codex/connection.py:110`](../src/mission_control_next/codex/connection.py#L110) | `codex_account` | 195 | Separate app-server dialogue and account response interpretation. |
| [`codex/explanation.py:41`](../src/mission_control_next/codex/explanation.py#L41) | `prepare` | 129 | Build guided and manual evidence references independently before hashing the consent context. |
| [`codex/explanation.py:197`](../src/mission_control_next/codex/explanation.py#L197) | `request` | 102 | Separate approval and replay checks from delivery and validation. |
| [`codex/test_planner.py:96`](../src/mission_control_next/codex/test_planner.py#L96) | `suggest` | 193 | Separate validating owner answers, recording the request, and accepting the model's check advice. |
| [`codex/translation.py:56`](../src/mission_control_next/codex/translation.py#L56) | `prepare` | 103 | Separate file eligibility and protected-symbol evidence from assembling source consent. |
| [`codex/translation.py:417`](../src/mission_control_next/codex/translation.py#L417) | `reopen` | 111 | Separate record lookup, provenance validation, and the final review view. |
| [`file_handling/validation.py:146`](../src/mission_control_next/file_handling/validation.py#L146) | `validate_upload` | 117 | Give ZIP intake and individual-file intake separate validation paths with the same final inventory. |
| [`github/wire.py:178`](../src/mission_control_next/github/wire.py#L178) | `dependency_metadata` | 134 | Separate manifest reading from the CMake declaration scan and manager choice. |
| [`github/wire.py:372`](../src/mission_control_next/github/wire.py#L372) | `configuration` | 155 | Extract common path and build-option validation from profile-specific settings. |
| [`github/wire.py:1106`](../src/mission_control_next/github/wire.py#L1106) | `validate` | 153 | Validate the envelope, source tree, and phase bindings in distinct steps. |
| [`github/wire.py:1318`](../src/mission_control_next/github/wire.py#L1318) | `verify_response` | 109 | Separate worker identity checks from stage result and artifact verification. |
| [`github/worker_template/tools/ci/project_execution.py:260`](../src/mission_control_next/github/worker_template/tools/ci/project_execution.py#L260) | `run` | 133 | Separate staging, phase dispatch, and evidence writing in a later helper release. |
| [`llvm_clang/analysis.py:53`](../src/mission_control_next/llvm_clang/analysis.py#L53) | `prepare` | 121 | Separate target validation and baseline binding from assembly of the execution plan. |
| [`llvm_clang/diagnostics.py:24`](../src/mission_control_next/llvm_clang/diagnostics.py#L24) | `summarize` | 195 | Keep version-specific projections at the boundary and separate classification from result assembly. |
| [`llvm_clang/local_analysis.py:1111`](../src/mission_control_next/llvm_clang/local_analysis.py#L1111) | `char_signedness` | 185 | Separate the matched syntax patterns from the evidence each pattern permits. |
| [`llvm_clang/local_analysis.py:1572`](../src/mission_control_next/llvm_clang/local_analysis.py#L1572) | `analyze` | 181 | Give each analysis stage an input and output contract and leave orchestration here. |
| [`llvm_clang/symbol_probe.py:33`](../src/mission_control_next/llvm_clang/symbol_probe.py#L33) | `run` | 157 | Separate libclang binding setup, tree traversal, and symbol serialization. |
| [`llvm_clang/translation_symbols.py:245`](../src/mission_control_next/llvm_clang/translation_symbols.py#L245) | `catalogue` | 111 | Separate protected-name policy from merging declaration and reference evidence. |
| [`project_analysis/inspection.py:400`](../src/mission_control_next/project_analysis/inspection.py#L400) | `_build_descriptions` | 136 | Separate root discovery from the description of supported and missing build declarations. |
| [`project_analysis/inspection.py:604`](../src/mission_control_next/project_analysis/inspection.py#L604) | `_project_level_findings` | 101 | Give dependency, test, and build-shape findings separate producers. |
| [`providers/claude.py:444`](../src/mission_control_next/providers/claude.py#L444) | `complete` | 179 | Separate API stream handling and error classification from reply usage accounting. |
| [`providers/claude_code.py:308`](../src/mission_control_next/providers/claude_code.py#L308) | `complete` | 152 | Separate process invocation, stream interpretation, and reported model metadata. |
| [`providers/runtime.py:60`](../src/mission_control_next/providers/runtime.py#L60) | `attempt` | 149 | Separate in-flight registration and cancellation from final outcome recording. |
| [`reports/journey_report.py:96`](../src/mission_control_next/reports/journey_report.py#L96) | `_generate` | 156 | Generate the evidence inventory and report sections separately before packaging. |
| [`reports/outcomes.py:126`](../src/mission_control_next/reports/outcomes.py#L126) | `describe` | 122 | Separate observed baseline and target outcomes from wording the conclusion. |
| [`reports/pdf.py:177`](../src/mission_control_next/reports/pdf.py#L177) | `render` | 173 | Extract independently rendered report sections and preserve their exact order. |
| [`storage/library.py:322`](../src/mission_control_next/storage/library.py#L322) | `_remove_project` | 125 | Separate scope validation, draft deletion, and shared-blob cleanup under the same transaction. |
| [`storage/memory.py:115`](../src/mission_control_next/storage/memory.py#L115) | `_candidates` | 181 | Give each source of memory candidates an independent collector and retain a single ranking policy. |
| [`workflow/comparison.py:147`](../src/mission_control_next/workflow/comparison.py#L147) | `prepare` | 118 | Separate common source and plan evidence from provider eligibility and consent presentation. |
| [`workflow/execution.py:143`](../src/mission_control_next/workflow/execution.py#L143) | `reopen` | 142 | Separate loading journal evidence, verifying its bindings, and projecting the reopened state. |
| [`workflow/execution.py:356`](../src/mission_control_next/workflow/execution.py#L356) | `reconcile` | 105 | Separate locating the remote run from verifying and saving its terminal outcome. |
| [`workflow/journal.py:125`](../src/mission_control_next/workflow/journal.py#L125) | `append` | 145 | Separate key and visibility checks from persisting records and blobs within the same transaction. |
| [`workflow/journey.py:411`](../src/mission_control_next/workflow/journey.py#L411) | `_status` | 164 | Separate journal reads from the saved run view supplied to the page. |
| [`workflow/journey.py:862`](../src/mission_control_next/workflow/journey.py#L862) | `_decide` | 157 | Route the reviewed choices through handlers for each stage while retaining the common approval check. |
| [`workflow/journey.py:1142`](../src/mission_control_next/workflow/journey.py#L1142) | `_transition` | 163 | Give each stage a transition handler with one invariant check at the boundary. |
| [`workflow/journey.py:1556`](../src/mission_control_next/workflow/journey.py#L1556) | `_context` | 173 | Separate which evidence may be shared from the prompt and source consent assembly. |
| [`workflow/journey.py:1943`](../src/mission_control_next/workflow/journey.py#L1943) | `advance` | 194 | Keep the advance loop distinct from the dispatch and outcome logic for each phase. |
| [`workflow/journey.py:2389`](../src/mission_control_next/workflow/journey.py#L2389) | `control` | 145 | Use small handlers for pause, resume, cancel, and collect with one shared owner check. |
| [`workflow/journey_execution.py:17`](../src/mission_control_next/workflow/journey_execution.py#L17) | `prepare` | 171 | Separate original and target execution preparation from common provenance checks. |
| [`workflow/journey_execution.py:190`](../src/mission_control_next/workflow/journey_execution.py#L190) | `run` | 120 | Separate repository and dispatch setup from polling and reconciliation. |
| [`workflow/journey_execution.py:356`](../src/mission_control_next/workflow/journey_execution.py#L356) | `_verify_and_record` | 147 | Split worker receipt verification and projection before one final record write. |
| [`workflow/journey_explanation.py:83`](../src/mission_control_next/workflow/journey_explanation.py#L83) | `prepare` | 157 | Collect run, file, and decision references separately before assembling the consent view. |
| [`workflow/portable_baseline.py:141`](../src/mission_control_next/workflow/portable_baseline.py#L141) | `validate` | 103 | Separate envelope parsing, binding checks, and observation checks. |
| [`workflow/presentation.py:149`](../src/mission_control_next/workflow/presentation.py#L149) | `describe` | 188 | Separate stage facts, available actions, and copy for the older Workspace. |
| [`workflow/repair.py:142`](../src/mission_control_next/workflow/repair.py#L142) | `prepare` | 118 | Separate admissible evidence from the repair consent and prompt construction. |
| [`workflow/repair.py:424`](../src/mission_control_next/workflow/repair.py#L424) | `_proposal` | 141 | Separate decision parsing, patch validation, and evidence for the proposed edits. |
| [`workflow/repair.py:614`](../src/mission_control_next/workflow/repair.py#L614) | `request` | 103 | Keep consent and resume logic apart from starting or collecting delivery. |
| [`workflow/repair.py:797`](../src/mission_control_next/workflow/repair.py#L797) | `reopen` | 145 | Separate old record selection, integrity checks, and owner review state. |
| [`workflow/revisions.py:38`](../src/mission_control_next/workflow/revisions.py#L38) | `promote` | 140 | Separate approval and patch validation from writing and reopening the promoted revision. |
| [`workflow/revisions.py:254`](../src/mission_control_next/workflow/revisions.py#L254) | `save_candidate` | 101 | Separate candidate construction from save and ancestry recording. |
| [`workflow/run_usage.py:62`](../src/mission_control_next/workflow/run_usage.py#L62) | `snapshot` | 105 | Read the usage events independently from the time and cost aggregation. |
| [`workflow/state.py:101`](../src/mission_control_next/workflow/state.py#L101) | `present` | 193 | Build project settings, manual execution state, and available actions as separate projections. |
| [`workflow/state.py:296`](../src/mission_control_next/workflow/state.py#L296) | `_next_action` | 142 | Separate the older Workspace's stage rules from the text returned for each decision. |
| [`tests/test_source_inspection.py:507`](../tests/test_source_inspection.py#L507) | `CharSignedness.test_following_a_char_reads_only_what_it_was_written_for` | 103 | Group the independent cases by evidence rule and retain the same distinction between matching and unproven reads. |

## JavaScript functions over 100 lines (33)

| Location | Function | Lines | What we would do |
| --- | --- | ---: | --- |
| [`look/chat3d.js:15`](../src/mission_control_next/frontend/look/chat3d.js#L15) | `mountChat` | 1460 | Separate dialog lifecycle, pointer state, and canvas rendering so closing the chat has one clear cleanup path. |
| [`look/chat3d.js:298`](../src/mission_control_next/frontend/look/chat3d.js#L298) | `mountChat.frame` | 1172 | Extract the independent drawing passes and keep frame timing and visibility in one coordinator. |
| [`look/chat3d.js:1108`](../src/mission_control_next/frontend/look/chat3d.js#L1108) | `mountChat.frame.skyScene` | 109 | Give each weather scene a small renderer with shared canvas bounds and time inputs. |
| [`look/cpu3d.js:141`](../src/mission_control_next/frontend/look/cpu3d.js#L141) | `mountCpu` | 175 | Separate geometry, pointer controls, and animation cleanup. |
| [`look/flag.js:5`](../src/mission_control_next/frontend/look/flag.js#L5) | `startup callback` | 129 | Separate first-paint look selection from the read-aloud interception. |
| [`settings/account-signin.js:27`](../src/mission_control_next/frontend/settings/account-signin.js#L27) | `signIn` | 159 | Separate starting and polling an attempt from rendering its status and recovery controls. |
| [`settings/settings.js:37`](../src/mission_control_next/frontend/settings/settings.js#L37) | `mountSettingsPage` | 438 | Give provider connections and repository settings separate page sections with shared refresh state. |
| [`settings/settings.js:291`](../src/mission_control_next/frontend/settings/settings.js#L291) | `mountSettingsPage.renderRepository` | 140 | Separate repository readiness, selection, and helper publication prompts. |
| [`shared/board-wires.js:24`](../src/mission_control_next/frontend/shared/board-wires.js#L24) | `mountBoardWires` | 320 | Separate the observed layout geometry from creating and disposing of SVG wires. |
| [`shared/board-wires.js:62`](../src/mission_control_next/frontend/shared/board-wires.js#L62) | `mountBoardWires.draw` | 205 | Compute wire paths before writing SVG so geometry changes can be checked independently. |
| [`shared/explainer.js:56`](../src/mission_control_next/frontend/shared/explainer.js#L56) | `openExplainer` | 162 | Separate displaying saved answers, reviewing new evidence, and submitting a question. |
| [`source-workspace/evidence.js:17`](../src/mission_control_next/frontend/source-workspace/evidence.js#L17) | `openEvidence` | 127 | Split the run summary, stage outputs, and downloadable evidence into small renderers. |
| [`source-workspace/results.js:8`](../src/mission_control_next/frontend/source-workspace/results.js#L8) | `createResults` | 489 | Separate the result summary, run evidence, and provider comparison controls. |
| [`source-workspace/workspace-page.js:226`](../src/mission_control_next/frontend/source-workspace/workspace-page.js#L226) | `renderResults` | 173 | Separate reading comparison state from attaching each result view. |
| [`source-workspace/workspace.js:36`](../src/mission_control_next/frontend/source-workspace/workspace.js#L36) | `createWorkflow` | 1476 | Split route setup, plan execution, and review into components with an explicit shared model. |
| [`source-workspace/workspace.js:320`](../src/mission_control_next/frontend/source-workspace/workspace.js#L320) | `createWorkflow.execution` | 235 | Separate build and verification controls from status and evidence rendering. |
| [`source-workspace/workspace.js:816`](../src/mission_control_next/frontend/source-workspace/workspace.js#L816) | `createWorkflow.render` | 361 | Give each manual stage its own view and keep stage selection in the controller. |
| [`source-workspace/workspace.js:1213`](../src/mission_control_next/frontend/source-workspace/workspace.js#L1213) | `createWorkflow.start` | 274 | Separate project loading, shell setup, and event binding. |
| [`workbench/build-board.js:124`](../src/mission_control_next/frontend/workbench/build-board.js#L124) | `createBuildBoard` | 104 | Separate constructing the board from loading recorded measurements and focusing an active stage. |
| [`workbench/comparison-overview.js:57`](../src/mission_control_next/frontend/workbench/comparison-overview.js#L57) | `createComparisonOverview` | 369 | Give comparison summaries, case details, and usage controls independent renderers. |
| [`workbench/comparison-overview.js:246`](../src/mission_control_next/frontend/workbench/comparison-overview.js#L246) | `createComparisonOverview.update` | 178 | Separate paired receipt projection from updating comparison panels. |
| [`workbench/journey-page.js:70`](../src/mission_control_next/frontend/workbench/journey-page.js#L70) | `createWorkbench` | 1628 | Give decisions, run progress, and evidence panels independent controllers around one saved-run view. |
| [`workbench/journey-page.js:717`](../src/mission_control_next/frontend/workbench/journey-page.js#L717) | `createWorkbench.renderDecision` | 372 | Render each approval stage through a dedicated function with one shared action contract. |
| [`workbench/journey-page.js:1174`](../src/mission_control_next/frontend/workbench/journey-page.js#L1174) | `createWorkbench.drawOutput` | 106 | Compute terminal groups independently from updating the terminal and restoring its position. |
| [`workbench/journey-page.js:1484`](../src/mission_control_next/frontend/workbench/journey-page.js#L1484) | `createWorkbench.refresh` | 158 | Separate polling and request guards from applying the new run state and view. |
| [`workbench/journey-page.js:1698`](../src/mission_control_next/frontend/workbench/journey-page.js#L1698) | `main` | 173 | Separate initial route selection, comparison setup, and Workbench mounting. |
| [`workbench/reviews.js:33`](../src/mission_control_next/frontend/workbench/reviews.js#L33) | `createReviewDialogs` | 305 | Separate source consent, patch review, and validation dialogs behind the existing controls. |
| [`workbench/reviews.js:43`](../src/mission_control_next/frontend/workbench/reviews.js#L43) | `createReviewDialogs.patchReview` | 138 | Split the per-file patch view from the controls that save the owner's decision. |
| [`workbench/run-circuit.js:17`](../src/mission_control_next/frontend/workbench/run-circuit.js#L17) | `mountRunCircuit` | 312 | Separate stage geometry, animated signals, and the resize observer lifecycle. |
| [`workbench/run-circuit.js:83`](../src/mission_control_next/frontend/workbench/run-circuit.js#L83) | `mountRunCircuit.draw` | 149 | Compute route segments and anchors before updating their SVG representation. |
| [`workbench/run-usage.js:152`](../src/mission_control_next/frontend/workbench/run-usage.js#L152) | `breakdown` | 110 | Separate usage evidence selection from rendering its cards and units. |
| [`workbench/source-reader.js:37`](../src/mission_control_next/frontend/workbench/source-reader.js#L37) | `createSourceReader` | 252 | Separate tree navigation, file loading, and English-view state from text presentation. |
| [`workbench/terminal.js:176`](../src/mission_control_next/frontend/workbench/terminal.js#L176) | `createTerminal` | 269 | Make transcript state, search, selection, and follow mode independently testable. |

## Python code with no in-repository caller found

| Location | What we found and what we would do |
| --- | --- |
| [`codex/translation.py:369`](../src/mission_control_next/codex/translation.py#L369) | `Translator` is defined but never constructed or imported here. Confirm that no downstream integration calls the class, then remove the adapter with the saved-translation reopening self-tests in place. |
| [`storage/project_store.py:281`](../src/mission_control_next/storage/project_store.py#L281) | `original_upload` has no caller. Current code can read the upload through the loaded project. Confirm whether the wrapper is a supported export before removing it. |
| [`storage/workflow_scope.py:179`](../src/mission_control_next/storage/workflow_scope.py#L179) | `historical_reads` has no caller. Confirm that the documented historical-access policy is covered through the ordinary read path before removing the unused context manager. |
| [`github/worker_template/backend/app/worker_data.py:21`](../src/mission_control_next/github/worker_template/backend/app/worker_data.py#L21) | `safe_source_name` has no reference in the checked-in worker template. Verify the packaged helper's entry points before removing it in a versioned release. |

## Similar Python code

| Locations | What we would do |
| --- | --- |
| [`codex/explanation.py:197`](../src/mission_control_next/codex/explanation.py#L197), [`codex/reading_view.py:128`](../src/mission_control_next/codex/reading_view.py#L128) | Both recover prior context, require source consent, save the request, preserve the reply, and append a validated result or failure. Extract that common record lifecycle while keeping each consent policy and record format local. |
| [`github/wire.py:178`](../src/mission_control_next/github/wire.py#L178), [`github/worker_template/backend/app/project_ci.py:107`](../src/mission_control_next/github/worker_template/backend/app/project_ci.py#L107) | Dependency declarations are interpreted on both sides of the helper boundary. Keep enforcement in both places and run the same behavioral cases against both release implementations so they cannot silently diverge. |
| [`storage/identities.py:8`](../src/mission_control_next/storage/identities.py#L8), [`github/data.py:8`](../src/mission_control_next/github/data.py#L8), [`worker_data.py:15`](../src/mission_control_next/github/worker_template/backend/app/worker_data.py#L15) | All three produce canonical JSON for content identities. Add parity checks for the formats on their shared inputs and confirm old digests before considering reuse between local modules. Keep the packaged worker independent. |

## Misleading Python names

| Location | What we would do |
| --- | --- |
| [`storage/library.py:294`](../src/mission_control_next/storage/library.py#L294) | `release` removes the unsaved draft's data while preserving run history. Use a name such as `remove_draft_after_run` in Python and retain the wire action for existing callers. |
| [`providers/claude.py:277`](../src/mission_control_next/providers/claude.py#L277) | `connect` validates and registers a local API key, with comparison disabled and inference unverified. Name the Python operation for registering the credential. |
| [`workflow/comparison.py:558`](../src/mission_control_next/workflow/comparison.py#L558) | `material` filters the provider, client, and comparison keys out of a request context. Name it for the common request material it returns. |
| [`workflow/portable_baseline.py:107`](../src/mission_control_next/workflow/portable_baseline.py#L107) | `receipt` specifically reads and decodes `comparison.json` from saved execution evidence. Use a name that identifies the comparison receipt. |

## JavaScript with no in-repository caller found

| Location | What we found and what we would do |
| --- | --- |
| [`look/upgrades.js:635`](../src/mission_control_next/frontend/look/upgrades.js#L635) | `moreResume` is a private, unreferenced renderer that fetches more New Check drafts. Remove the dormant renderer and its private tracking state after checking the current draft list. |
| [`settings/settings.js:17`](../src/mission_control_next/frontend/settings/settings.js#L17) | `mountSettings` has no importer. The page calls `mountSettingsPage` and the app shell already exposes Settings navigation. Check legacy imports before removing the old export. |
| [`shared/layout.js:3`](../src/mission_control_next/frontend/shared/layout.js#L3), [line 20](../src/mission_control_next/frontend/shared/layout.js#L20) | `composition` and `mountLayout` have no in-repository caller. The module declares a legacy URL, so verify that compatibility commitment before retiring it. |
| [`workbench/activity-console.js:28`](../src/mission_control_next/frontend/workbench/activity-console.js#L28) | `activityConsole` is unimported, but the module's `compactActivity` is used. Remove only the unused renderer and account for any styles that become unused in a separate review. |
| [`workbench/journey-copy.js:10`](../src/mission_control_next/frontend/workbench/journey-copy.js#L10) | `baselinePreview` is unimported. Verify the current baseline review still presents the approved cases before deleting the alternate copy. |
| [`workbench/workbench-view.js:47`](../src/mission_control_next/frontend/workbench/workbench-view.js#L47) | `hasBranchWork` is unimported. Check the present branch-state controls before removing this unused predicate. |

## Similar JavaScript code

| Locations | What we would do |
| --- | --- |
| [`shared/readable.js:41`](../src/mission_control_next/frontend/shared/readable.js#L41), [`workbench/workbench-view.js:60`](../src/mission_control_next/frontend/workbench/workbench-view.js#L60) | Both turn argv into copyable text, with different sets of characters allowed unquoted. Define a shared quoting contract and verify that copies preserve argument boundaries, including empty strings and single quotes. |
| [`workbench/source-reader.js:100`](../src/mission_control_next/frontend/workbench/source-reader.js#L100), [line 222](../src/mission_control_next/frontend/workbench/source-reader.js#L222) | The language toggle and file loader both prepare and publish the English view. Share the preparation so both paths reject responses for a stale file or language selection. |
| [`shared/board-wires.js:62`](../src/mission_control_next/frontend/shared/board-wires.js#L62), [`workbench/run-circuit.js:83`](../src/mission_control_next/frontend/workbench/run-circuit.js#L83) | Both measure live element bounds and translate those measurements into SVG coordinates. Share bounds and coordinate helpers while keeping the pages' different routing rules. |

## Misleading JavaScript names

| Location | What we would do |
| --- | --- |
| [`shared/readable.js:31`](../src/mission_control_next/frontend/shared/readable.js#L31) | `present` is a predicate that filters null values and empty containers. Name it `hasDisplayValue` to distinguish it from the renderer. |
| [`workbench/workbench-view.js:35`](../src/mission_control_next/frontend/workbench/workbench-view.js#L35) | `localDiagnostic` picks the first failed stage of the latest analysis for the current revision. Make that selected failure explicit in its name. |
| [`workbench/build-board.js:100`](../src/mission_control_next/frontend/workbench/build-board.js#L100) | `buildReading` can return planned inputs, live progress, or a recorded measurement. Name it for preparing the board's build state so a caller does not equate every value with an observation. |
| [`workbench/terminal.js:41`](../src/mission_control_next/frontend/workbench/terminal.js#L41) | `outputHasError` guesses from human-readable diagnostic lines. Name it for recognizing error text and use receipt values when an actual execution outcome is required. |
