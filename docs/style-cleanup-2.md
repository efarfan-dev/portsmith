# Frontend style cleanup, second pass

Branch `codex/style-cleanup-2` starts at `main` commit `832f061`. This pass removes 571 `!important` declarations. It moves typography, text color and fill, grid, selected widths, overflow, container settings, and animation and transition controls into the shared `look-priority` cascade layer. App sheets with competing declarations put those declarations in the same layer. Order within each stylesheet, the order of the stylesheet links, media and container conditions, and selector specificity still determine which declaration wins. Moved selectors use `:root` in place of the retired Clean mode qualifier where that specificity is needed.

The generated wide stylesheets match byte for byte. The existing stylesheet links are unchanged. Remaining priorities include display and height rules that compete with inline styles, animated properties such as shadows and transforms, and background and border shorthands that still compete with important rules. The headline's background clipping stays important with its background shorthand.

## Override counts

Counts are individual CSS declarations, including multiple declarations on the same line. Frontend CSS files omitted from the table had zero in both revisions.

| Frontend file | Before | After |
| --- | ---: | ---: |
| `look/upgrades.css` | 1,240 | 708 |
| `styles/build-board.css` | 7 | 6 |
| `styles/comparison.css` | 6 | 4 |
| `styles/connections.css` | 1 | 1 |
| `styles/console-shell.css` | 1 | 1 |
| `styles/dialogs.css` | 4 | 2 |
| `styles/evidence-shelf.css` | 1 | 1 |
| `styles/instruments.css` | 3 | 3 |
| `styles/journey.css` | 13 | 2 |
| `styles/mission-console.css` | 6 | 5 |
| `styles/panel-header.css` | 1 | 1 |
| `styles/porting.css` | 20 | 11 |
| `styles/smoked-glass.css` | 14 | 10 |
| `styles/source-reader.css` | 1 | 1 |
| `styles/style.css` | 4 | 2 |
| `styles/titles.css` | 3 | 1 |
| `styles/workbench-frame.css` | 5 | 2 |
| `styles/workbench-results.css` | 4 | 2 |
| **Total** | **1,334** | **763** |

## Computed styles, layout, and first paint

Chrome on macOS compared the seven standard views and four comparison views at 1400, 1100, and 870 pixels wide. The same-document check read 702 computed properties per element, including authored custom properties, along with rendered pseudo-elements, element boxes, and document and element scroll dimensions.

Three of the 33 samples initially read moving decoration at different times. At 1100, the chat's corner decoration reported one different internal scroll width. At 870, the peer comparison pane reported one such width, and the split pane reported 316 differences from its script-driven floor. The split pane also produced those 316 differences when the original stylesheets were restored. Switching and reading all the changed sheets in one browser task gave zero differences on all three reruns. Eight reduced-motion and forced-colors samples also matched, including a rerun of the split pane at 870.

In 42 cache-disabled navigations, both revisions finished loading the look and app stylesheets before first paint and first contentful paint. The body and viewport dimensions matched. Independent loads delivered some existing layout-shift events at different times. The paint checks cover a flash of unstyled content in these samples. Coverage is limited to the stand-in data, sampled states, and Chrome on macOS. It does not cover live animation frame sequences, canvas pixels, or other browser engines. No real builds or AI requests ran.

## Independent comparison against main

The repository comparison reported **zero differences** across 28 page readings and 321 hover or keyboard-focus states. It sampled widths 973, 1201, 1395, and 870, with interaction checks at 1395. It excludes properties that vary on repeated baseline loads. The same-document checks above included those properties. The isolated older-workspace run at 1395 also reported zero differences, including all 67 interaction states.

```sh
PYTHONPATH=src:tests PYTHONDONTWRITEBYTECODE=1 python tests/look_compare.py compare --before 832f061
```

## Repository checks

- **Self-tests.** All 499 passed, including the workbench, other page and layout tests, and the recorded appearance check.
- **Ruff.** `ruff check src tests` passed.
- **Black.** The five Python files used to verify the page styles passed the named-file check. The branch changes no Python files.
- **mypy, Linux.** Passed on all 99 configured files.
- **mypy, macOS.** Passed on all 99 configured files.
