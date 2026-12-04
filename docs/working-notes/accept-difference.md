# Accepting a harmless difference

Branch `claude/accept-named-difference`, from `main` on 3 December 2026.

## Why

We counted the checks saved on one of our computers (26 November to 2 December). Of the 21 real-library
runs on a target machine that did not pass, 3 were a real bug in the code. **10 differed from the original
only in a way that is not about behaviour**: line endings (termcolor, argparse and Mustache on Windows), the
`.exe` Windows puts on a test program (libyaml), a printed time (SPSCQueue, utf8.h) or a random seed
(frozen). Each run already said so in words, and each could still only fail. Where a model was connected,
the check went on to ask it for a repair of code that was not broken.

## What changed

A person can now accept such a difference. Nothing wider:

- **Only when every difference in the run is one kind, and that kind is one of three**: line endings, the
  `.exe` on the project's own test programs, or numbers the program printed. These are the three kinds
  Portsmith could already recognise exactly (`journey.line_ending_checks`, `program_suffix_checks`,
  `numbers_only_words`). Two kinds in one run, a run the sanitizer stopped, and a run that did not finish
  cannot be accepted.
- **Only as what it is, and only for that run.** The choice names the kind and the run's record; a
  different kind or another run is refused.
- **Numbers need a reason.** A measured time changes from run to run, and a wrong answer can be a number
  too. The person has to say why these may differ.
- **Not in a check shared with a model comparison**, as for the sanitizer choice: both runs are judged the
  same way.

**The run is still recorded as not matching.** `passed`, `matched` and `verified` stay false. What changes
is the heading ("Only line endings differ on Windows x64 · accepted") and one sentence in the result that
says who accepted what, and their reason. The report and `assessment.json` carry the same.

**A model is not asked to repair such a difference.** Where the check would have gone on to ask one, it now
waits for the person, who can accept the difference or still ask for a change. A check with no model chosen
already waited there, and reads as it did.

On the page, the card's heading names the difference where it used to say "Target checks failed", and
"Accept difference" opens one small pop-up before anything is recorded.

## Saved checks

A saved check reads exactly as it did. Nothing here is worked out again for a finished check: the new
words appear only where a person made the new choice, which no saved check has. The report's version
string is unchanged, so no earlier report is made again.

## How to check it

```sh
PYTHONPATH=src:tests PYTHONDONTWRITEBYTECODE=1 python -m unittest test_accept_difference
```

## What is proven

- 14 new self-tests, with stand-ins for GitHub's machines and for the model. They try to get more accepted
  than is allowed: a real difference, a difference as another kind, another run's difference, numbers
  with no reason.
- Eight faults planted one at a time each made at least one of them fail: the kind not compared, the run
  not compared, numbers needing no reason, an accepted run said to have matched, the check not waiting and
  asking the model, accepting when nothing is offered, offering it in a shared comparison, and the `.exe`
  counting beside another difference.
- The 40 self-tests that were already there for these three kinds pass unchanged.
- In a browser, on a throwaway check with stand-in machines: the card names the difference, the pop-up
  opens, and accepting finishes the check with the new heading.

## What is not proven

- **One real run of line endings.** On 4 December 2026 we checked termcolor from Linux x64 to Windows
  x64 on GitHub's machines (2 builds, no AI request). The difference was offered as line endings, we accepted
  it with a reason, and the check finished as "Only line endings differ on Windows x64 · accepted", with the
  run still recorded as not matching. That run showed two things, both changed since and self-tested:
  - With no model chosen, the message named only "connect a provider" and "keep this source". It now names
    accepting first. One older self-test (`test_line_endings`) expected the earlier words; its expected
    text changed with them.
  - The accepted result began with the start of what each machine printed, two dumps that read the same.
    An accepted result no longer begins with them.
- **One real run of numbers.** The same night we checked SPSCQueue from Linux x64 to Linux ARM64 (2 builds).
  Its test printed "7 ns/iter" on one machine and "9 ns/iter" on the other, and the difference was offered
  as numbers. We accepted it in the page: the pop-up's button stayed off until a reason was typed, and the
  check finished as "Only printed numbers differ on Linux ARM64 · accepted".
- The .exe kind has not been through a real run.
- The pop-up does not show the lines that differ; the message behind it does.
- The page's button has no self-test of its own; only the decision behind it does.
- A run with two harmless kinds at once (line endings in one check, a time in another) cannot be accepted.
  That is on purpose for now, and it may turn out to be too strict.
