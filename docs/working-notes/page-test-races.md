# Workbench page-test races

We carried the two pending self-test fixes onto `main` at `6abf25a`.

- **Run panel size and scroll.** Several identical measurements could come before fonts finished loading or before the entrance and lane measurement took effect. We now wait for the fonts, the entrance's `.up-settled` marker, and the single lane's `--up-stage` measurement. The test checks the same panel dimensions and scroll limits across the saved stages and both window sizes.
- **Chat side panels.** The entrance progresses on an animation clock. A fast frame counter could pass while some wide-chat panels had yet to draw, or let the narrow-chat absence check finish early. At 1201 pixels we wait for the six titles and a full-opacity `READY` draw on the main canvas. At 870 pixels we step the canvas through the entire entrance, require the same `READY` draw, and check that it drew no side-panel titles.

Run the file with the app's Python environment active.

```sh
PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1 python -m unittest discover -s tests -p test_workbench_pages.py
```

## Verification

All ten consecutive Workbench runs passed on this Mac, with 18 self-tests per run. The separate full-suite run overlapped some repeats and passed all 508 self-tests. Ruff, Black on the named test file, and mypy for Linux and macOS passed. These runs cover the stand-in workspace and local Chrome.
