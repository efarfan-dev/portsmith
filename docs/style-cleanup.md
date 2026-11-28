# Frontend style cleanup

On `codex/style-cleanup`, cut from `main` at `e355aff`, we removed 267 priority declarations from `look/upgrades.css`. The affected rules cover padding, margins, gaps, minimum height, corner radii, flex direction and wrapping, and alignment. The new `look-layout` cascade layer puts those declarations after `base` and `look-overrides` in normal cascade priority. The moved declarations keep their values, source order, and media and container conditions. We dropped the retired Clean mode qualifier from the moved copies of selectors. The existing self-test still limits use of that qualifier.

We kept the other priority declarations. In particular, grid placement still competes with an important rule in `styles/smoked-glass.css`, and normal author rules cannot beat inline styles or keyframe animations. The five page templates still load the same render-blocking stylesheet URL. We kept the stylesheet together so this pass would add no stylesheet requests.

## Override counts

The first pair counts individual CSS declarations. The second pair counts lines containing `!important`, which is how we get the original total of 928. A line can contain more than one override, and comments count only in the line totals. Other frontend files had zero in both snapshots.

| Frontend file | Declarations before | Declarations after | Lines before | Lines after |
| --- | ---: | ---: | ---: | ---: |
| `look/upgrades.css` | 1,507 | 1,240 | 849 | 754 |
| `styles/build-board.css` | 7 | 7 | 6 | 6 |
| `styles/comparison.css` | 6 | 6 | 5 | 5 |
| `styles/connections.css` | 1 | 1 | 1 | 1 |
| `styles/console-shell.css` | 1 | 1 | 1 | 1 |
| `styles/dialogs.css` | 4 | 4 | 4 | 4 |
| `styles/evidence-shelf.css` | 1 | 1 | 1 | 1 |
| `styles/instruments.css` | 3 | 3 | 3 | 3 |
| `styles/journey.css` | 13 | 13 | 10 | 10 |
| `styles/mission-console.css` | 6 | 6 | 6 | 6 |
| `styles/panel-header.css` | 1 | 1 | 1 | 1 |
| `styles/porting.css` | 20 | 20 | 12 | 12 |
| `styles/smoked-glass.css` | 14 | 14 | 13 | 13 |
| `styles/source-reader.css` | 1 | 1 | 1 | 1 |
| `styles/style.css` | 4 | 4 | 4 | 4 |
| `styles/titles.css` | 3 | 3 | 2 | 2 |
| `styles/workbench-frame.css` | 5 | 5 | 5 | 5 |
| `styles/workbench-results.css` | 4 | 4 | 4 | 4 |
| **Total** | **1,601** | **1,334** | **928** | **833** |

## Browser evidence

We used Chrome 158 on macOS with the existing self-test workspace and no real build or model request. We measured all rendered DOM branches at 1400, 1100, and 870 CSS pixels wide, each 825 pixels high. In every case, we swapped the two stylesheets in the same frozen document and reread 480 computed properties, the element boxes, and the document and element scroll metrics. We also reverted the swap and read the baseline again.

| View | 1400 elements / pseudos | 1100 elements / pseudos | 870 elements / pseudos | Differences |
| --- | ---: | ---: | ---: | ---: |
| New Check | 1,077 / 49 | 1,077 / 49 | 1,077 / 49 | 0 |
| Projects | 173 / 26 | 173 / 26 | 173 / 26 | 0 |
| Settings | 253 / 33 | 253 / 33 | 253 / 33 | 0 |
| Workbench, finished | 696 / 46 | 696 / 45 | 681 / 44 | 0 |
| Workbench, Review | 713 / 38 | 713 / 38 | 693 / 37 | 0 |
| Chat | 743 / 60 | 743 / 59 | 728 / 58 | 0 |
| Older project workspace | 1,961 / 404 | 1,961 / 404 | 1,950 / 397 | 0 |
| Comparison, overview | 386 / 45 | 386 / 45 | 386 / 44 | 0 |
| Comparison, primary run | 705 / 47 | 705 / 46 | 690 / 45 | 0 |
| Comparison, peer run | 843 / 67 | 843 / 67 | 825 / 66 | 0 |
| Comparison, both runs | 1,318 / 91 | 1,187 / 90 | 1,030 / 78 | 0 |

The independent reload comparison also found zero differences across all seven standard view states and 943 hover and keyboard-focus states. It omits fields that vary across unchanged baseline loads, including animation transforms, background images, and boxes. The same-document comparisons in the table establish the layout result with those fields included. The four saved comparison views also matched on independent loads after baseline variation was excluded.

A second same-document pass also checked 222 custom property names found in the frontend. The older workspace at 870 picked up a pending-operation row between readings, producing 1,753 differences. Reapplying the original sheet produced the exact same differences. Giving the workspace longer to settle on a fresh load and repeating the comparison gave zero differences, including the custom properties.

We also checked New Check, Settings, and the finished Workbench at 740 pixels high at each width. The nine comparisons matched, including the compact-height rules.

The frozen screenshot pairs hid the canvases and showed identical pixels in 27 of the 33 pairs. At each width the chat differed by the 21 pixels of its blinking text caret. Settings differed by 4, 21, and 2 pixels at 1400, 1100, and 870 respectively, with a maximum change of two levels in an 8-bit color channel. The computed styles and boxes matched in those captures.

In 63 cache-disabled loads across 21 page and width combinations, the stylesheet remained render-blocking and arrived before both first paint and first contentful paint. The page viewport and body dimensions matched. Independent loads caught existing motion and asynchronous content at different points, including one-pixel overflow differences around the New Check processor. Swapping the sheet on the same frame reproduced none of those scroll differences. These checks establish no flash of unstyled content in the sampled loads. They do not measure every frame of an animation, canvas pixels, other browser engines, viewport sizes outside the samples, or every saved run.

## Repeat the computed-style comparison

Use the same Chrome instance and the self-test's stand-in workspace for both sides. The optional `--shots` and `--out` arguments to the comparison tool save screenshots and the property-level report.

```sh
PYTHONPATH=src:tests PYTHONDONTWRITEBYTECODE=1 python -c '
import sys
import look_compare
look_compare.WINDOWS = ((1400, 825), (1100, 825), (870, 825))
sys.exit(look_compare.main())
' compare --before e355aff --interact 1400 1100 870
```

## Repository checks

- Full self-tests passed (455 tests), including `test_workbench_pages.py`, `test_other_pages.py`, the layout checks, and the recorded appearance check.
- `ruff check src tests` passed.
- Black passed on `tests/look_compare.py`, `tests/test_look_unchanged.py`, `tests/test_workbench_pages.py`, `tests/test_other_pages.py`, and `tests/test_pages_in_a_browser.py`. This branch changes no Python files.
- `mypy --platform linux` passed on 99 files.
- `mypy --platform darwin` passed on 99 files.
