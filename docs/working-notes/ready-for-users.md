# Getting the repository ready for users

The trial library self-test reads its ZIP folder from
`PORTSMITH_TRIAL_LIBRARIES`. A fresh checkout skips the archive case with a
message and still runs the built-in Clang cases. The command for supplying your
own archives is in the [Clang analysis notes](../clang-analysis.md#rerun-the-trial-library-self-test).

The [working notes index](index.md) collects the earlier change and verification
notes. The archived code review links to the source snapshot it described.
The offline self-test checks repository paths and heading and line fragments.
We also checked the 33 current external destinations, and the 120 source
links against the archived checkout. Run the self-test from the repository root.

```sh
PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1 python -m unittest discover -s tests -p test_documentation_links.py
```

We pointed a README image at a missing file and changed the portable Linux
entry back to its generic icon in isolated copies. Each new self-test caught
its fault.

We captured the three README screenshots from the running app in a throwaway
workspace and a fresh browser profile. They show the built-in Thermal Drift
example with stand-in model replies and a fixture RAM reading. No real build
or model request ran.

The Linux menu entry points to the Portsmith mark in the installed
environment. The portable bundle supplies the PNG beside the desktop entry.
The self-tests check both references and the PNG bytes. A desktop that looks
up the portable entry's icon by name may require the icon in its theme search
path. We did not open the new entry on a Linux desktop or check the Windows
shell's icon rendering. All 16 Windows ICO images match the source mark
resized to 16 through 256 pixels. We unpacked the macOS ICNS with Apple's
icon tool and checked all ten standard and Retina sizes up to 1024 pixels.
The two small legacy frames retain the mark's shape and alpha, with color
changes from Apple's encoding.

The full suite ran 561 self-tests with one expected skip. The optional archive
case passed separately with the trial ZIP directory configured. Ruff, Black,
and mypy for Linux and macOS passed.
