# Compare saved runs across source trees

Run from this checkout with the app's Python environment active. Use an idle workspace or a copy made while the app was closed. A recording copies each input into a temporary directory beside the output file, opens the copy using the selected source tree, and removes the copy when finished. Give the output a path outside the inputs. Keep the source trees trusted. The recording process refuses Python socket and DNS operations, subprocesses, and native calls through ctypes.

## Record and compare

The example compares `main` with `HEAD`, using the same workspace on each side. Replace the two Git refs and the workspace path as needed. Each source directory must contain the complete `src/` from that revision, including bundled fonts and worker files.

```sh
compare_dir="$(mktemp -d)"
mkdir "$compare_dir/before" "$compare_dir/after"
git archive main src | tar -x -C "$compare_dir/before"
git archive HEAD src | tar -x -C "$compare_dir/after"

workspace="$HOME/.mission-control-next"
python -I -B tests/saved_runs_compare.py record \
  --source "$compare_dir/before/src" --out "$compare_dir/before.json" "$workspace"
python -I -B tests/saved_runs_compare.py record \
  --source "$compare_dir/after/src" --out "$compare_dir/after.json" "$workspace"
python -I -B tests/saved_runs_compare.py compare \
  "$compare_dir/before.json" "$compare_dir/after.json"
```

Pass additional workspace folders after the first. Keys use the saved workspace, project, and run IDs, with record IDs or platform names where applicable. Pass each saved workspace identity once per recording. Project plans use the current saved revision and prepare a baseline proposal for each of `linux-arm64`, `macos-arm64`, and `windows-x64`. The tool also fingerprints every retained upload inspection, the Workbench run response, and saved guided and older analysis records.

Reports are rebuilt from the older report's retained snapshot or the guided run's journal as of the saved PDF. The fingerprint covers the paragraph text in order, including explicit line breaks. Pagination, footers, font appearance, and canvas or browser rendering are outside this comparison. Plan-review expiry uses the latest retained database timestamp so a repeat can compare the same saved evidence even if the wall clock has advanced.

Compare exits `0` for matching entries and `1` for differences. It prints each added, removed, or changed key. Invalid commands and argument combinations exit `2`. A record that fails to read gets an error type, message, and fingerprint in the JSON. Check those entries even if both recordings match, since the same error can occur on both sides.

## Proof

We recorded two stand-in workspaces twice and compared the files byte for byte. A one-line change in a temporary source tree changes exactly one project's macOS plan. Disabling changed-entry reporting in a temporary copy of the tool made the plan self-test fail. Additional tests reorder older PDF paragraphs, change a guided report after the run advances, remove a saved PDF blob, damage a saved analysis, attempt socket creation, and try to put the output into an input workspace. They also reopen an older analysis with its retained stand-in result. No real builds or AI requests ran.

```sh
PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1 python -m unittest discover -s tests -p test_saved_runs_compare.py
```

All 508 repository self-tests passed. Ruff, Black on the two changed Python files, and mypy for Linux and macOS passed.
