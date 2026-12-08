# Type hints

We added these seven modules to the mypy file list.

- `cli.py` and `github/account.py`
- `storage/library.py` and `storage/project_store.py`
- `workflow/state.py`, `workflow/presentation.py` and `workflow/run_usage.py`

## Type checker disagreements

- The CLI account commands shared a callable signature that mypy could not infer from the dispatch table. We annotated that signature.
- Workflow configuration used one variable for a list of frozen baselines and for a single optional reference baseline. We gave the reference its own name and typed the saved settings document used as a fallback.
- The presentation label lookup can receive no action kind. The lookup still returns no label in that case.
- For usage accounting, mypy could not infer that partial usage carries metering or that receipt matches require a selected journey. Casts record those existing conditions. GitHub sign-in similarly relies on account construction having checked for the CLI path.

The storage annotations describe SQLite connections, optional records, validated uploads, and returned bytes. Saved JSON and external GitHub responses still use their existing runtime validation and decoding. We did not verify live services.

Run `mypy` from the repository root to check the 81-file list. The seven added files also pass when checked on their own with `--python-version 3.9`. For the full list, that extra check reports the same five diagnostics as the branch base in `api.py` and `api_requests.py`, involving request state and local type inference. The full self-tests, Ruff, and Black commands are in `CONTRIBUTING.md`.
