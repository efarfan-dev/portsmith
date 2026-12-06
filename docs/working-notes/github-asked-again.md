# When GitHub does not answer, Portsmith asks again

Branch `claude/github-read-again`, from `main` on 5 December 2026.

## Why

On 5 December 2026 we ran 16 real checks from Linux x64 to Windows x64 in one afternoon. GitHub's machines
ran every build. GitHub's API did not always answer.

- Three checks stopped while Portsmith was only asking how a run was going. GitHub answered 502, and the
  check said "GitHub API retrieval failed: CLI operation stopped without a classified HTTP response". Five
  times a person had to resume a check. Every time the run was where it had been: nothing was wrong with it.
- One check stopped for good. The request that starts its third build never arrived, and Portsmith does not
  send a request twice. It was a large project, so the request is first stored in the build repository and
  then started; one of those steps failed, and we cannot tell which.

A question changes nothing at GitHub. Asking it again is safe. Starting a build is different: a start that
failed may have arrived, and a second one would run a second build on the owner's minutes.

## What changed

**A question is asked again.** When GitHub's servers answer with an error (500, 502, 503, 504), when the
connection fails, or when the GitHub CLI stops with no answer from GitHub at all, Portsmith waits and asks
the same question again: after 2 seconds, then 5, then 10. If the fourth asking fails too, the check stops
as it did before, and can be resumed as before.

The questions are: the list of runs, a run by its number, the list of a run's results, the results
themselves, the run's log, a job's notes, and whether a stored request has a name.

**Storing a large request is done again** in the same way. Storing the same request twice gives the same
file, and a name is given only if it has none, so a repeat changes nothing.

**What starts a build is sent once, as before.** If that fails, the run stays reserved and nothing is sent
again, whatever the failure was.

**A refusal is final, as before.** 401, 403, 404 and any other status GitHub gave about the request itself
are not asked again. Nor is a fault on this computer: a file that cannot be written, a certificate that
does not check, the CLI's cache.

**One exception, added the same evening: a run's log that is not there yet.** That night we checked eight
libraries a second time, with the change above merged. One check, libyaml, stopped once: seconds after its
Windows run ended, GitHub answered "not found" (404) to a question about that run. Resumed, the check went
on from where it was. Of the questions Portsmith asks at that point, only the run's log can be "not found"
for a run that exists: GitHub has called the run finished, and its log is not always there at once.

So for that one question, "not found" is asked again like a failure to answer: after 2, 5 and 10 seconds,
and then the answer stands. For every other question, and for storing a request, 404 is final as before.
The app's log says:

> GitHub does not have it yet (GitHub API retrieval, HTTP 404). Asking again in 2 seconds; what starts a
> build is never repeated.

**A server error is called one.** The message for 500, 502, 503 and 504 now reads "GitHub's servers had an
error" where it read "CLI operation stopped without a classified HTTP response". The other messages are
word for word what they were.

**The app's log says when it asked again**, with GitHub's status and the wait:

> GitHub did not answer (GitHub API retrieval, HTTP 502). Asking again in 2 seconds; what starts a build is
> never repeated.

Nothing is shown in the page while it waits: at most 17 seconds pass.

## What stays as it was

- **A saved check reads as it did.** A message saved with a check is kept as it was written.
- **Reading a run's steps for the progress display** already let a failure pass, and still does.
- **Connecting an account, checking the build helper and installing it** are not changed: a person is at
  the page then, and sees the failure.
- **No helper release.** This is in the app.

## How to check it

```sh
PYTHONPATH=src:tests PYTHONDONTWRITEBYTECODE=1 python -m unittest test_github_asked_again
```

## What is proven

All of it ran on one computer, with the stand-in GitHub made to fail.

- **17 new self-tests** (`tests/test_github_asked_again.py`).
  - Which failures may pass and which are final, for 25 things the CLI can say.
  - The GitHub client: one failure and the answer comes on the second asking; three more askings and no
    more; the waits; a refusal and any other fault asked once; the log.
  - Whole runs on the stand-in machines: one failed answer to each of five questions changes nothing about
    the result, and the build is sent once; a question that keeps failing stops the run, and taking it up
    again collects the same run with nothing sent; a refusal stops it at once; the send that starts a build
    is never repeated and the run stays reserved; storing a large request is done again and its build is
    still sent once.
  - The stand-in run is still going the first time Portsmith looks, as a real one is. Until now every
    stand-in run was finished at the first look, so the question GitHub failed to answer on 5 December, a
    run by its number, was never asked in a self-test.
- **30 faults planted, one at a time. Each made at least one self-test fail**, the first time it was planted.
- The new self-tests also pass on Python 3.9.
- **For the log that is not there yet: 6 more self-tests.** The client asks for a log again when it is not
  found, three more times and no more, and the last answer stands; 401, 403, 410 and 422 for the log are
  final; "not found" for any other question is final; a whole run whose log is not there at first ends as a
  clean one does, with its build sent once; any other question that is "not found" stops a whole run at
  once; storing a large request is not done again on "not found".
- **11 more faults planted, one at a time.** Each made at least one self-test fail; one of them only after
  the self-test about storing a request was added.

## The questions just before a build is sent

Added on its own branch, `claude/asked-again-before-a-send`, on 6 December 2026.

That night a real check (span-lite) stopped with nothing sent: "GitHub API retrieval failed: GitHub's
servers had an error (HTTP 502)". Taken up again by hand, the app sent the build once and the check went on.

Two questions are asked just before a build is sent, and neither was asked again:

- **which account this is**, when the app makes its GitHub client, and again right before a send or a
  cancellation;
- **whether the build helper in the repository is the one the run was reviewed for.**

Both only read. They are now asked again like every other question: after 2, 5 and 10 seconds, and then the
failure stands. An answer that is final stays final at once: another account, a refusal, a helper that
changed or is not there.

**What sends is unchanged.** The send that starts a build goes once, and so does a cancellation.

Proven on one computer with stand-ins:

- **13 more self-tests** (`tests/test_github_asked_again.py`). Each of the two questions is asked again
  after one failure and the answer is used; after four failures the failure stands; another account, a
  refusal and a helper that changed or is not there are final at once; the helper's check only reads. Before
  a send the account is asked again and the send goes once; nothing is sent when the account cannot be
  asked; a send that fails is not sent again; the same for a cancellation.
- **10 more faults planted, one at a time.** Each made at least one self-test fail, one of them only after a
  self-test was added: a cancellation that fails was not held to going once.
- Full self-tests: 1681, OK (4 skipped). ruff, black, and mypy for Linux and for a Mac are clean. The saved
  checks read the same (all 573 entries). The self-tests of this note also pass on Python 3.9.

Not proven: a real failure of GitHub's at that moment. We do not know which of the two questions failed on
6 December; the message a check keeps does not name it.

## What is not proven

- **A real failure of GitHub's.** We cannot make GitHub answer 502. The five real ones of 5 December were
  each followed by a resume that found the run at once, which is why we think asking again within seconds
  will do. That is a reading of five cases.
- **A longer outage.** After 17 seconds the check stops as before, and a person resumes it.
- **Which question GitHub answered "not found".** The message a check keeps does not name the question. We
  reasoned it out: the run existed, and the log is the one thing asked about it then that can be missing.
  One case, and a log that takes longer than 17 seconds still stops the check until it is resumed.
- **The results themselves, not there yet.** If GitHub lists a finished run's results a moment late, the
  check takes the run for one that left none. We have not seen that, and this does not change it.
- **The request that never arrived.** If its failure was in storing the request, this change would have
  asked again. If it was in the start itself, the check would stop as it did. We do not know which it was.
- **A start that failed and did arrive** is still left to a person: Portsmith shows no way yet to say "look
  again, and send it if GitHub has no such run".
