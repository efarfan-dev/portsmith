# CMake timings in check output

New comparisons store `cmake-elapsed-times-v3` in the result. This rule ignores
only the number of elapsed seconds in a complete `Configuring done (Ns)` or
`Generating done (Ns)` line, with or without CMake's usual `-- ` prefix.
The rest of the line, both output streams, and exit status still have to match
under their existing rules. The original logs and worker receipts are retained
as recorded.

A result stored under v2 still compares the timing text literally and keeps
v2's handling of truncated CTest output. A result without a rule identifier
still uses the original rules.

## Proof

The stand-in sent different CMake times from Linux x64 and Linux ARM64. The
new check matched, saved v3 in its result, and kept the original output.
The same fixture saved by `main` still reports the differences and reopens
with its original PDF. The [saved-run comparison](../saved-runs-compare.md)
recorded six stand-in workspaces on `main` at `bd02eb4` and this branch.
All 69 fingerprints matched byte for byte with no record errors.

```sh
PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1 python -m unittest discover -s tests -p test_output_timings.py
```

Each fault triggered its own self-test failure in a scratch copy.

| Fault planted | What the self-test caught |
| --- | --- |
| Compare the elapsed time in `Configuring done` again | A timing-only change was reported as a difference. |
| Compare the elapsed time in `Generating done` again | A timing-only change was reported as a difference. |
| Discard the whole CMake timing prefix | A change from configuring to generating disappeared. |
| Drop v2's truncation marker | Output that v2 kept in part was compared. |
| Omit v3 when saving a new result | The saved run retained the timing difference. |
| Apply v3 when reopening v2 | The old result lost its original difference. |

The build helper was untouched. No real build or AI request ran. These checks
exercise comparison of captured output with stand-ins.

All 537 self-tests passed. Ruff, Black on the three changed Python files, and
mypy for Linux and Darwin passed.
