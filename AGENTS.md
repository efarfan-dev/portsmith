# Working on Portsmith with an AI coding tool

Read this before changing anything. It is short on purpose. The README says what Portsmith is;
this says how to work on it without breaking what people rely on.

## Rules that are never bent

1. **Never run a project's code on this computer.** Portsmith checks other people's C and C++.
   Uploaded source is read as data. Builds and tests happen only on GitHub's machines.
2. **Real services need the owner's yes, each time.** A real build uses the owner's GitHub minutes
   and a real AI request uses their Codex or Claude sign-in. Do not start either from a script, a
   test or the running app unless the owner has agreed to that job and its size. Self-tests use
   stand-ins (`tests/standin_github.py`, `StandInModel`) and need no permission.
3. **Commit only when the owner says "commit". Push only when they say so, and only `main` or
   your own work branch.** Never push the local `history/` branches or `backup/` branches, and
   never use `--all` or `--mirror`. The owner decides when it is public, and no tool makes it public.
4. **Saved runs must still open.** People have months of saved checks. A change that makes an
   earlier run, report or plan read differently is a bug, however good the reason.
5. **Never weaken a check to make it pass.** No deleted assertions, no skipped tests, no widened
   limits without saying so. If a test is wrong, say why and fix the test in its own change.
6. **Say what is not done.** "Tried once" is not "proven". A result from one real run is reported
   as one real run.

## Before you say a change is finished

```
PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1 python -m unittest discover -s tests    # about five minutes
ruff check src tests
black --check <the files you changed>     # name the files; never a whole folder
mypy --platform linux                     # the files listed in pyproject.toml, as Linux reads them
mypy --platform darwin                    # and as a Mac reads them: a mistake can show on one only
```

All of them must be clean. Do not edit files under `src/` while the self-tests are running: a run
that sees half of a change gives a result nobody can trust.

`baseline_creation/portable_format.py` and `baseline_creation/capture_kit.py` are frozen: they
are copied into kits that run on other machines. Do not reformat or edit them.

## The build helper

`src/mission_control_next/github/worker_template/` is the code that runs on GitHub's machines.
The running app reads it from disk and checks its fingerprints, so:

- Do not touch it, or `worker_provenance.json`, while a real build is in flight.
- Any change there is a new release. Archive the current one as a zip in `worker_versions/`
  first, bump `WORKER_RELEASE` in `github/wire.py` and in the template's `project_ci.py`,
  regenerate the fingerprints, and add the old release to `worker.ARCHIVES` and to the allowed
  list in `workflow/journey_execution.py`. Changing a limit also needs the old limits added to
  `wire.EARLIER_LIMITS`.
- Only one person or tool changes the helper at a time.

## Working alongside another tool

- Work on your own branch. Two tools never edit the same file at the same time.
- Leave a note with each branch: what changed, how to run it, what is proven and what is not.
- Tests you add should try to break the thing, not only confirm it. Plant a fault and watch your
  test fail before you trust it.

## Writing

Plain words, in the team's voice ("we"). One README. Say "self-tests" for the developer tests and
"a check" for what Portsmith does for a user.
