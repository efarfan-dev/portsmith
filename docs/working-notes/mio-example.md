# mio as a built-in example

mio is the third example on New check. The first two have a bug we planted. mio is a real library
with a real bug, described in [what happened with real projects](../real-projects.md).

## What changed

- `frontend/examples/mio.zip` is the ZIP that GitHub makes of its authors' commit `8b6b7d87`,
  unchanged (48,644 bytes). It holds mio's MIT license and the license of one script that comes
  with it. A self-test checks the ZIP's fingerprint and looks for both licenses. Do not repack it.
- Each example now chooses both of its computers. Before, every example went to ARM Linux. mio goes
  from Linux x64 to Windows x64, the way we found its bug. The other two are as before.
- The rows in Start here are 46 pixels high instead of 64, so three fit. With the old height, 14 to
  43 pixels of the panel were cut off on a first visit at four of five window sizes. The new test
  `test_every_example_fits_on_a_first_visit` failed at those four sizes with the old height.
- With a recorded run as well, the third example hid Resume (the last unfinished check) at 17 of 72
  window sizes, almost all 825 or 864 high. No test had both. Where there is a check to resume, the
  rows are 42 pixels high in windows up to 900 high, and Resume is shown at every one of the 213
  sizes we checked where it was shown with two examples. `ResumeBesideTheExamples` keeps it there.
- The packed app's trial (`install/try_bundle.py`) finishes all three examples, each with its own
  computers.
- The test that only two examples ship now expects exactly these three, because we added one.

## How to check it

```sh
PYTHONPATH=src:tests PYTHONDONTWRITEBYTECODE=1 python -m unittest test_first_launch test_example_drafts test_app_bundle
```

## What is proven

Opening mio plans the one test that Linux and Windows share, `mio.test`, with nothing missing. It
names the three tests that are only for Windows and leaves them out. A packed Mac app finished mio
without a build or an AI request.

**Adding mio as an example ran no real build.** We found its bug in an earlier check. Finding it
again needs real builds on Linux and Windows, which use the person's GitHub minutes. We have not
reported the bug to mio's authors.

`test_look_unchanged` fails until the owner has looked at New check and the pages are recorded
again. Only New check's four readings differ from the recorded 28.
