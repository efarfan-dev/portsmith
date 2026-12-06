# A slow start of Chrome no longer fails a page self-test

Branch `claude/chrome-slow-start`, from `main` on 4 December 2026.

## What happened

On 4 December two runs of our self-tests on GitHub failed in the same place:
`RuntimeError: Chrome did not answer Target.createTarget`, in `test_clean_first_run`. One was pull request 7
(the build helper), the other pull request 8, which changes one page of documentation. Neither touches a
page. Each time the other three jobs of the same run passed, and the failed job passed when run again.

`Target.createTarget` is the first thing the helper asks Chrome, so the wait for its answer is the wait for
Chrome to start. It was 30 seconds, like every other answer. On a shared machine that was not always enough.

## What changed

`tests/browser.py` waits up to 180 seconds for that first answer. Every answer after it keeps its 30 seconds,
so a page that stops answering is found as quickly as before. A Chrome that never starts still stops the
self-test, with the same message.

## How to check it

```sh
PYTHONPATH=src:tests PYTHONDONTWRITEBYTECODE=1 python -m unittest test_browser_start
```

## What is proven

- Two new self-tests with a stand-in for Chrome: the first wait is the long one and all later ones are 30
  seconds; a Chrome that never answers still raises.
- Four faults planted one at a time; each made a self-test fail.

## What is not proven

- **That 180 seconds is enough.** We saw two failures in about a dozen jobs in one night, and do not know how
  long those starts would have taken. If it fails again with this change, the cause is something else.
- We did not make Chrome start slowly for real.
