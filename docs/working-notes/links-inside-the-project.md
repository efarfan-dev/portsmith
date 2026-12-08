# A link inside the project is read as the file it points at

Branch `links-inside-the-project`, from `main` on 6 December 2026.

## What we measured first

On 6 December we gave Portsmith ten libraries it had never seen, as GitHub's own ZIP of each. Two were
refused at the door before a line of their code was read:

- **json-c** holds 24 links. `tests/test4.test`, `tests/test_cast.test` and 22 more are each a link to
  `test_basic.test` beside them: one script, run under 24 names.
- **libexpat** holds one. `README.md` at the top is a link to `expat/README.md`.

Both were told "That ZIP holds shortcuts or links instead of real files. Make the ZIP again with the real
files and upload it." That was true, and it asked a person to change a library that is not theirs.
A link that stays inside the project asks for nothing a file in the same place does not. None of our 29
earlier trial libraries holds a link, which is why we had not met this.

## What changed

A link in a ZIP holds a path. We now read that path as text and look for it **in the ZIP's own list of
files**. Nothing on this computer is looked at, and nothing is unpacked.

- **It points at a file inside the project:** the link is kept as a copy of that file, under the link's
  name. A link may point at a link; up to 8 are followed.
- **It points at a folder, at nothing in the project, back at itself, or through more than 8 links:** the
  link is left out. The upload is still accepted, and the project page names what was left out.
- **It points outside the project** (a path from the root, another drive, or up past the top folder): the
  upload is refused, as it was, and the message now names the link.
- A path longer than 1024 bytes, or one that is not plain text, is read as pointing at nothing.

A copy counts as a file: its bytes count towards the 64 MB limit, it counts towards the 4096 files, and its
name must pass every rule a real file of that name passes. Other things that are not real files (devices,
pipes, sockets) are refused as before.

The project page says what happened, in the sentence that says what is kept: how many links were kept as
copies and how many were left out, with the first five names of each. A project with no links reads exactly
as it did. The upload as it arrived is kept unchanged, links and all.

**One thing a person should know.** On the build machines the copy is a file, not a link. A test that asks
whether `test4.test` is a link, or that reads its own name through the link, would see something else than
on the author's machine. We have not met such a test.

## What it does on the real ZIPs

No build and no AI request was used. Both ZIPs were read through the new door and then planned.

| Library | Before | After |
| --- | --- | --- |
| json-c | refused: links | accepted, 24 links kept as copies, 10 tests found by name. **Still not set up**: planning stops at "multiple or no literal targets were detected", because the tests are made in a loop |
| libexpat | refused: links | the link is read, then **refused for size**: it unpacks to 133 MB and the limit is 64 MB |

So the count of the ten that planning sets up on its own **is still 2 of 10**. This change moves two
libraries one step on and shows what stops them next. It does not make either one checkable yet.

The ten are no longer unseen for this cause: we read why they stopped and then fixed it. A fair count of
how often links stop a project needs libraries we have not looked at.

## We tried to break it

We planted 27 faults in the new code, one at a time, and ran the upload self-tests against each.

- 25 made a self-test fail at once.
- One, "a circle of links is followed for ever", made the self-tests hang instead of fail. That is a catch,
  and it is how the fault would show in the app too; we stopped the run by hand.
- One slipped: with "a link longer than the limit is read anyway" every self-test still passed. We added a
  self-test for a link too long to read whole, planted the fault again and watched it fail.

The older self-test that a link to `/etc/passwd` is refused is unchanged and still passes.

## How to run it

```
PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1 python -m unittest tests.test_uploads
```

The 14 new self-tests are in the class `LinksInAZip`.

## What we know and what we don't yet

- Proven by self-tests: each case in the list above, the limits, and that no file of this computer can be
  what a link stands for.
- Proven on real ZIPs: json-c and libexpat get past their links; the 37 other trial ZIPs hold none and read
  as before.
- Saved checks: we recorded two saved workspaces with `main` and with this branch, on copies, with
  `tests/saved_runs_compare.py`. The 573 entries of one and the 493 of the other are the same on both.
- **Not shown yet:** a real build of a project with links. None has been run, so we have not seen a copied
  link behave on GitHub's machines.
- **Not done:** json-c's tests made in a loop, and libexpat's size. Each is its own change.
