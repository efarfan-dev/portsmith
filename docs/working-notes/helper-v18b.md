# Build helper v18b

We brought the v18 changes onto `main` at `7850e71` and updated the helper as
`native-runtime-evidence-v18b`. Unmanaged optional packages are disabled explicitly
and named in the plan. A required outside package or a vcpkg or Conan manifest still
requires a reviewed dependency configuration. Both sides admit 20 build include
directories. The cglm trial needs 18 including the source root, so we rounded up
from the old cap of 16. Auxiliary harness limits are unchanged.

## Runtime paths and retained evidence

The planner reads CMake's global and per-target runtime output directories, including
the Release-specific settings. It accounts for the declaring directory and the
project and current binary directories. If it cannot resolve a safe path inside the
build folder, the plan asks where the executable goes and leaves commands unprepared
until the owner supplies the path. Dynamic expressions that the static reader cannot
resolve are a question for the reviewer.

The helper keeps reviewed executables, suite programs, libraries, compile commands,
CTest files, test inputs, source, harnesses, analysis files, and dependency evidence.
It leaves out compiler and linker intermediates and internal CMake, CTest, and Ninja
working files. The receipt's `build_files_left_out` lists each discarded file or
directory and its reason. Symlinks are still listed and never followed. The evidence
bound stays at 32 MiB with a 2,048-entry cap. The helper counts the receipt and
captured streams toward that bound.

If an expected executable is missing or required evidence exceeds the bound, the
worker writes a normal authenticated receipt with a plain sentence naming the
location. It retains the reviewed request and the process evidence that fits.
The app records and displays the sentence, and the failed run cannot be counted
as a successful build or check.

## Trial plans

We read the ZIPs as data and planned Linux x64 to Linux ARM64. We also checked
command and dependency parity between the app and packaged worker for Linux ARM64,
macOS ARM64, and Windows x64. The Windows cglm executable is `build/tests.exe`.

| Trial | `main` (v17) | Held-back v18 | v18b |
| --- | --- | --- | --- |
| `cglm.zip` | Include cap refused its 18 entries | Reviewable, with the wrong path `test/tests` | Reviewable, with build-relative `tests`, which is `build/tests` on the runner |
| `cxxopts.zip` | Unmanaged `PkgConfig` blocked the plan | Reviewable, with `test/options_test` | Reviewable, with `test/options_test` and an explicit note that `PkgConfig` is omitted |

## Stand-in self-tests

```sh
PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1 python -m unittest discover -s tests -p 'test_helper_v18*.py'
```

The stand-in wrote a test executable at the top of the build folder and ran the
planned suite. A second run left more than 32 MiB of intermediates and kept all
four test programs, its compile database, its CTest definition, and its input
fixture. The two failure cases went through receipt collection and guided status.
The wrong-path run showed “The expected executable is missing from build/test/tests.”
The oversized run showed “Evidence at retained/build/required.data exceeds the
reviewed storage bound.” Both errors also surfaced in the guided target-run
state when replayed after a successful stand-in baseline.

Each fault below was planted on its own in a scratch copy. The named self-test failed.

| Fault | Self-test |
| --- | --- |
| Ignore the target output directory | `test_target_output_directory_puts_the_runner_at_the_build_root` |
| Ignore the global runtime directory | `test_global_and_release_directories_are_resolved_in_the_right_scope` |
| Substitute the default folder for an unknown output path | `test_an_unresolved_output_directory_is_a_question_until_the_owner_names_it` |
| Keep the CMake and object-file intermediates | `test_object_and_cmake_work_beyond_the_bound_are_omitted_with_reasons` |
| Raise `FileNotFoundError` for a missing executable or hide the receipt sentence in the app | `test_a_missing_test_program_has_an_authenticated_failure_receipt` |
| Raise an ordinary exception for oversized evidence | `test_oversized_kept_evidence_has_an_authenticated_failure_receipt` |
| Remove v18 from the archive registry | `test_an_archived_v18_receipt_is_verified_with_its_own_rules` |
| Refuse the optional package on either side or omit the plan note | `test_optional_packages_are_named_once_and_the_worker_configures_without_them` |
| Ignore `REQUIRED` on either side | `test_a_required_call_wins_over_a_quiet_call_even_in_a_long_declaration` |
| Ignore manifests on either side | `test_neither_manager_manifest_can_be_bypassed_by_selecting_none` |
| Restore the 16-directory cap on either side | `test_cglm_size_include_list_is_admitted_and_twenty_remains_the_limit` |

## Saved-run compatibility

The v17 ZIP matches the seven template files on `main`. The v18 ZIP matches the
seven template files and fingerprints from `8f31c65`. The app recognizes both
archives by their original fingerprints. V17 retains its original limits and
commands. The archived v18 receipt was produced and verified with the stand-in
using the exact old worker.

The [saved-run comparison tool](../saved-runs-compare.md) recorded five stand-in
workspaces against `main` and this branch. All 62 fingerprints matched and no
record produced an error. These workspaces cover retained guided results, saved
analyses, uploads, reports, and plans. A separate workspace with six planning
projects produced these 12 expected changes out of 24 entries. Every changed
entry is one of the three platform plans for a project below. The two other
projects (required package and manager manifest) and all upload entries matched.

| Project | Saved project ID | Changed platform plans |
| --- | --- | --- |
| Optional package | `55362a2455f049afa8e13bc7d238ddfd` | Linux ARM64, macOS ARM64, Windows x64 |
| Top-level test program | `95014b23b3974f7b9bc3e25d2556f4d2` | Linux ARM64, macOS ARM64, Windows x64 |
| 18 include directories | `adeb079f603c49228a18a8c83d84cb8f` | Linux ARM64, macOS ARM64, Windows x64 |
| Unresolved runtime directory | `ea4f9055f32640b4b256f02d659ec7be` | Linux ARM64, macOS ARM64, Windows x64 |

**No real builds or AI requests ran.** The helper was not published. We verified
planning and receipt handling with stand-ins. The trial ZIPs still need a real
runner to establish whether they build and pass their tests.

## Repository checks

All 531 self-tests passed. Ruff passed. Black passed on all 13 changed Python files
covered by the repository's configuration. Forcing Black to include the two excluded
worker template files reported formatting differences on both `main` and this
branch. Mypy passed for Linux and Darwin across 107 files.
