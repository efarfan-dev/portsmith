# The repair form says what the app requires

Branch `claude/form-says-what-is-required`, from `main` on 4 December 2026.

## What happened

On 4 December we asked a model to repair Mustache for Linux ARM64, in a real check. Its answer was thrown
away: "assumptions must be a bounded list of nonempty text." The request was spent and nothing came of it.

The model had not made a mistake it could have known about.

- The instructions said: "Explain every assumption."
- The form it fills in allowed an empty list of assumptions.
- The app refuses an answer whose list of assumptions is empty.

A model that made no assumptions gave an empty list, which the form allowed, and was refused. The same is
true of three more lists: the limitations, and in the part about the comparison, the checks that are kept
and its limitations.

## What changed

**The form now asks for at least one entry in each of those four lists**, and the instructions say: "Explain
every assumption, and list at least one: if you made none, say so in one sentence. List at least one
limitation in the same way."

The rule that checks an answer is unchanged. Lists an answer may leave empty are not asked for more.

A saved request holds the words and the form it was sent with, so a saved check opens as it did.

## How to check it

```sh
PYTHONPATH=src:tests PYTHONDONTWRITEBYTECODE=1 python -m unittest test_form_says_what_is_required
```

## What is proven

- **One real retry.** With this change, and a note saying what was missing, the same model answered the same
  check again and the answer was accepted. Its one assumption read: "No additional behavioral assumptions
  were made ...". It asked a question; we answered it; its third answer was a change to one header, which
  we accepted, and Mustache then built and matched on ARM64 (one build). Three AI requests in all.
- Two self-tests tie the form to the rule in both directions: every list the app refuses empty is asked
  for with at least one entry, and no other is.
- Four faults planted one at a time each made a self-test fail.

## What is not proven

- **Whether the note or the form made the difference.** The retry had both. We have not asked a model
  with the corrected form and no note.
- One answer from one model (Codex). Claude was not asked.
- Answers lost for other reasons are not touched. Of the 30 requests of 26 November to 2 December, 6 gave
  nothing usable: two replaced a file that is too large to replace whole, one named a file it was not
  given, one was not JSON, one changed a build setting it may not, and one request failed. None was lost
  to an empty list, so this fix would not have saved any of them.
