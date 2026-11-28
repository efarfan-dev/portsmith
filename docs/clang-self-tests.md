# Clang self-tests

We added 16 self-tests for failure cases in three modules.

- `analysis.py` refuses failed baselines when planning, and refuses saved analysis if the original baseline result is no longer frozen. We also check changed evidence, altered frozen inputs, different repository identities, exact offline reopening, and renewal after a completed source failure.
- `diagnostics.py` distinguishes linker errors from compiler warnings, reports cleanup failures, and keeps rejected compile databases and incomplete IR out of the observed coverage. We check stream and line references, both saved projection versions, and refusal of missing or changed IR bytes.
- `symbol_probe.py` keeps external and duplicate cursors out of the project index, tracks canonical symbols and macro references, and releases handles on parse failures. We check the limits on diagnostic text, diagnostic count and visited nodes.

Run the new self-tests with

```sh
PYTHONPATH=src:tests PYTHONDONTWRITEBYTECODE=1 python -m unittest test_clang_analysis test_symbol_probe
```

We planted one fault per test in a scratch copy and saw all 16 tests fail on their respective faults. The new tests exercised 90% of the statements in `analysis.py`, 90% in `diagnostics.py`, and 95% in `symbol_probe.py`.

The analysis cases use the GitHub stand-in, and the probe cases use a fake libclang. Live runner behavior, model responses, native libclang ABI compatibility, and runtime portability remain outside this coverage. The new tests also leave the Conan lock handoff and the symbol probe's command-line wrapper unexercised.
