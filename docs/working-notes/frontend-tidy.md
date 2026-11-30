# Frontend tidy

We cut `codex/frontend-tidy` from `codex/labels` at `c2cd148`. Appearance comparisons use
`main` at `6abf25a5944b`. The frontend tree is byte-identical at the later `main`
tip, `01534ad`. All page and workflow verification uses saved stand-in data.

## Script and stylesheet sizes

| Entry | Lines before | Lines after |
| --- | ---: | ---: |
| `workbench/journey-page.js` | 1,892 | 570 |
| `source-workspace/workspace.js` | 1,511 | 235 |
| `look/chat3d.js` | 1,474 | 475 |
| `look/upgrades.js` | 1,208 | 74 |
| `look/upgrades.css` | 4,062 | 28 |

The script split moved Workbench history, decisions, evidence, and refresh into their own
modules. The older Workspace now has separate step, execution, source, action, render, and
startup modules. Its sections still use the same live project state. The chat's canvas
drawing passes run in their original order. The look entry point still registers its
listeners and runs its scans in the same order. The preview watcher follows the split files
under the preview relay's existing page marker. There are 88 scripts after cleanup, up from
65. The largest is the 587-line older Workspace page controller.

The stylesheet entry point imports ten sheets in order. We compared 2,176 parsed rules and
registrations at the split, including their layer and source order. The ten new sheets bring
the stylesheet count from 28 to 38. The [file map](../where-things-are.md#the-pages) explains
the roles of `look/` and `styles/`. The five generated `wide-*.css` responses match
`main` byte for byte.

## Priority declarations

We removed 73 priority markers whose declarations already lost to a later priority
declaration with the same property, selector, layer, and conditions. We checked that Chrome
recognized the later values. We placed 166 border and text-shadow declarations in the
`look-edges` layer. Their original selector specificity, responsive conditions, and order
within the layer still decide ties. The old border-color animation had no caller. The
remaining 524 markers include rules that compete with inline values, animations, or
related declarations.

| Frontend stylesheet | Before | After |
| --- | ---: | ---: |
| `look/look-foundation.css` | 0 | 8 |
| `look/look-glass-and-processors.css` | 0 | 28 |
| `look/look-page-details.css` | 0 | 63 |
| `look/look-panels-and-controls.css` | 0 | 131 |
| `look/look-stage-and-chat.css` | 0 | 54 |
| `look/look-workbench-and-dialogs.css` | 0 | 188 |
| `look/upgrades.css` | 708 | 0 |
| `styles/build-board.css` | 6 | 6 |
| `styles/comparison.css` | 4 | 4 |
| `styles/connections.css` | 1 | 1 |
| `styles/console-shell.css` | 1 | 1 |
| `styles/dialogs.css` | 2 | 1 |
| `styles/evidence-shelf.css` | 1 | 1 |
| `styles/instruments.css` | 3 | 3 |
| `styles/journey.css` | 2 | 2 |
| `styles/mission-console.css` | 5 | 5 |
| `styles/panel-header.css` | 1 | 1 |
| `styles/porting.css` | 11 | 9 |
| `styles/smoked-glass.css` | 10 | 10 |
| `styles/source-reader.css` | 1 | 1 |
| `styles/style.css` | 2 | 2 |
| `styles/titles.css` | 1 | 1 |
| `styles/workbench-frame.css` | 2 | 2 |
| `styles/workbench-results.css` | 2 | 2 |
| **Total** | **763** | **524** |

Other stylesheets had zero in both revisions.

## Unused code

- No HTML, static or dynamic import, preview route, or self-test referenced
  `workbench/activity-console.js`. Its two exports were used only inside that file.
- The only references to `moreResume`, `mountSettings`, `baselinePreview`,
  `hasBranchWork`, `TITLE_STYLES`, and `waiting0` were their declarations. The
  `resumeSeen` state belonged to `moreResume`.
- The only references to `trace-arrival`, `trace-inspect`, `ram-read`, `stage-confirm`,
  `up-rise`, and `up-power` were their six keyframe declarations.
- No frontend or preview code creates the `up-boot`, `up-chat`, or `up-voice` classes.
  We removed 49 selector branches that mentioned them. The live voice-read control
  is a button, so `button.voice-read` keeps the specificity of its old rule. The
  remaining classes in each chat exclusion keep the original specificity.
- The preview relay serves `look/stopped.css`. The older `shared/layout.js` URL is
  an explicit compatibility endpoint. Both are retained.

The look-fragment self-test checks that every split sheet is imported exactly once after the
layer declaration. Dropping a fragment or moving the layer declaration between imports in
a temporary copy made the self-test fail.

## Appearance verification by step

| Step | Page, layout, and appearance self-tests | Comparison against main |
| --- | --- | --- |
| Script split | 51 passed | Zero differences in the all-pages run |
| Stylesheet split | 52 passed | All samples matched after the isolated chat rerun at 1395 pixels |
| Priority cleanup | 52 passed | Zero differences in the all-pages run |
| Unused-code cleanup | Included in the final suite | Zero differences in the all-pages rerun |

The stylesheet split's first comparison recorded 1,574 differences at `chat@1395` when the
readings captured different chat states. The isolated chat run matched the resting page and
all 44 interaction states. The isolated older Workspace also reported zero differences at
1395 pixels. The unused-code step's first all-pages comparison timed out waiting for
Workbench Review. The second all-pages comparison completed with zero differences.

## Browser click-through

With the browser cache disabled, we chose an example and an analysis-only route on New Check,
opened saved projects, drafts, and run history on Projects, and opened the Codex, Claude, and
GitHub cards on Settings. In Workbench we opened Files, Changes, Checks, Terminal, and Run
history for a finished check, and opened the explanation chat for a check at Review. In the
older Workspace we switched between baseline and inspection. These visits produced zero
console, script, and request errors. The ten look fragments finished loading before first
contentful paint in all six sampled visits.

## Repeat the comparisons

```sh
PYTHONPATH=src:tests python tests/look_compare.py compare --before 6abf25a5944b
PYTHONPATH=src:tests python tests/look_compare.py compare --before 6abf25a5944b --only workspace --widths 1395
```

The comparison checks rendered element styles, boxes, hover states, and focus states in
the fixtures. It excludes canvas pixels and properties that vary in repeated baseline
readings. The Workbench canvas self-test checks the instrument labels that are drawn at
wide and narrow sizes. This is Chrome evidence with stand-ins. No real builds or AI
requests ran.

## Repository checks

- The full rerun passed all 509 self-tests. The first run flagged eight readings of the
  completed run's clock behind the chat and in Workbench. The isolated appearance test and
  the subsequent full-suite appearance test both passed on the same files.
- Ruff passed for `src` and `tests`. Black passed on `tests/test_look.py`.
- mypy passed on Linux and Darwin, with 99 files in each check.
- Node parsed all 88 frontend scripts.
