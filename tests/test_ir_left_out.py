"""The LLVM IR a run keeps: every record of how it was made, and each .ll file while it fits.

argparse's run to Windows stopped on 2 December, and again on 3 December with helper v19, because the
.ll of one C++ file (unit-11.ll) was larger than all a run may keep. The app reads only the records,
which hold the hash of each .ll file. Helper v21 keeps the smallest .ll files first, while they fit,
and names the others in retained/ir-left-out.txt; the app accepts a missing .ll only when that file
names it. No earlier helper writes it, so a missing .ll in any other run is still refused.
"""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import standin_github as github

from mission_control_next.llvm_clang import diagnostics
from mission_control_next.storage.identities import sha256
from mission_control_next.storage.project_store import IntegrityError

ROOT = "/tmp/mission-control-project"
SMALL, LARGE = b"; small unit\n", b"; large unit\n" * 4000


def record(number, raw):
    return dict(
        argv=["clang", "-S", "-emit-llvm", "src/u%d.c" % number, "-o", ROOT + "/ir/unit-%d.ll" % number],
        cwd=ROOT + "/build",
        exit_code=0,
        reason=None,
        stdout="",
        stderr="",
        child_reaped=True,
        llvm_sha256=sha256(raw),
    )


def units(files, records):
    """The app's reading of the IR a run kept, as a saved summary is made."""
    capture = {"runner": {"config": {"build": {"sources": ["src/u0.c", "src/u1.c"]}}, "limits": {}}}
    found = []
    diagnostics._llvm_ir_units(
        dict(files, **{"retained/ir/commands.json": github.wire.encode(records)}),
        [],
        [],
        ROOT,
        lambda arg, cwd=None: arg,
        capture,
        found,
        lambda path, cwd=None: path,
        lambda *args, **options: None,
    )
    return found


class TheAppReadsWhatWasKept(unittest.TestCase):
    def test_a_unit_named_as_left_out_is_not_available_and_its_record_stays(self):
        files = {
            "retained/ir/unit-0.ll": SMALL,
            "retained/ir-left-out.txt": b"ir/unit-1.ll\n",
        }
        found = units(files, [record(0, SMALL), record(1, LARGE)])
        self.assertEqual([unit["available"] for unit in found], [True, False])
        self.assertNotIn("left_out", found[0], "nothing new about a unit that was kept")
        self.assertIs(found[1]["left_out"], True)
        self.assertIsNone(found[1]["sha256"])

    def test_a_missing_unit_that_is_not_named_is_still_refused(self):
        for left in (None, b"ir/unit-0.ll\n", b"retained/ir/unit-1.ll\n", b"ir/unit-10.ll\n"):
            files = {"retained/ir/unit-0.ll": SMALL}
            if left is not None:
                files["retained/ir-left-out.txt"] = left
            with self.subTest(left=left), self.assertRaises(IntegrityError):
                units(files, [record(0, SMALL), record(1, LARGE)])

    def test_a_kept_unit_whose_bytes_changed_is_refused_even_if_named(self):
        files = {"retained/ir/unit-1.ll": b"changed", "retained/ir-left-out.txt": b"ir/unit-1.ll\n"}
        with self.assertRaises(IntegrityError):
            units(files, [record(1, LARGE)])


class TheHelperKeepsWhatFits(unittest.TestCase):
    def keep(self, files, available):
        with github._worker(github.REPOSITORY["full_name"]) as (module, _), tempfile.TemporaryDirectory() as folder:
            root = Path(folder) / "ir"
            for name, raw in files.items():
                (root / name).parent.mkdir(parents=True, exist_ok=True)
                (root / name).write_bytes(raw)
            return module.retain_ir(root, available)

    def test_the_records_and_the_smallest_units_are_kept_and_the_rest_named(self):
        files = {"commands.json": b"[]", "unit-0.ll": SMALL, "unit-1.ll": LARGE, "debug/unit-2.ll": SMALL * 2}
        kept, left = self.keep(files, 10000)
        self.assertEqual(set(kept), {"commands.json", "unit-0.ll", "debug/unit-2.ll"})
        self.assertEqual(left, ["ir/unit-1.ll"])
        self.assertEqual(kept["debug/unit-2.ll"], SMALL * 2)

    def test_the_smallest_units_go_first_so_as_many_as_possible_are_kept(self):
        files = {"commands.json": b"[]", "unit-0.ll": b"a" * 1000, "unit-1.ll": b"b" * 1000, "unit-2.ll": b"c" * 1000}
        files["unit-3.ll"] = b"d" * 2500
        kept, left = self.keep(files, 6002)  # room for 3,000 bytes of units
        self.assertEqual(left, ["ir/unit-3.ll"])
        self.assertEqual(len(kept), 4)

    def test_with_room_for_all_of_them_nothing_is_left_out(self):
        kept, left = self.keep({"commands.json": b"[]", "unit-0.ll": SMALL, "unit-1.ll": LARGE}, 10 * len(LARGE))
        self.assertEqual(left, [])
        self.assertEqual(len(kept), 3)

    def test_the_units_kept_fit_in_half_of_what_is_left(self):
        files = {"commands.json": b"[]", **{"unit-%d.ll" % n: SMALL * 50 for n in range(10)}}
        kept, left = self.keep(files, 4000)
        self.assertLessEqual(sum(len(raw) for name, raw in kept.items() if name.endswith(".ll")), (4000 - 2) // 2)
        self.assertEqual(len(left) + len(kept) - 1, 10)

    def test_records_that_do_not_fit_still_stop_the_run(self):
        with self.assertRaisesRegex(ValueError, "Evidence at retained/ir exceeds the reviewed storage bound"):
            self.keep({"commands.json": b"x" * 5000, "unit-0.ll": SMALL}, 4000)

    def test_no_ir_folder_keeps_nothing(self):
        with github._worker(github.REPOSITORY["full_name"]) as (module, _), tempfile.TemporaryDirectory() as folder:
            self.assertEqual(module.retain_ir(Path(folder) / "ir", 1000), ({}, []))

    def test_a_receipt_names_the_units_it_left_out(self):
        with github._worker(github.REPOSITORY["full_name"]) as (module, _), tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for name, raw in {
                "source/u0.c": b"int u0;\n",
                "build/program": b"stand-in",
                "ir/commands.json": b"[]",
                "ir/unit-0.ll": SMALL,
                "ir/unit-1.ll": LARGE,
            }.items():
                (root / name).parent.mkdir(parents=True, exist_ok=True)
                (root / name).write_bytes(raw)
            with patch.dict(module.ci.LIMITS, artifact_bytes=20000):
                retained, _, _ = module.retain_deliverables(root, {"u0.c": b"int u0;\n"}, {}, ())
        self.assertIn("retained/ir/unit-0.ll", retained)
        self.assertNotIn("retained/ir/unit-1.ll", retained)
        self.assertEqual(retained[module.IR_LEFT_OUT], b"ir/unit-1.ll\n")
        self.assertIn("retained/ir/commands.json", retained)

    def test_a_receipt_with_room_for_every_unit_has_no_list(self):
        with github._worker(github.REPOSITORY["full_name"]) as (module, _), tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for name, raw in {"source/u0.c": b"int u0;\n", "ir/commands.json": b"[]", "ir/unit-0.ll": SMALL}.items():
                (root / name).parent.mkdir(parents=True, exist_ok=True)
                (root / name).write_bytes(raw)
            retained, _, _ = module.retain_deliverables(root, {"u0.c": b"int u0;\n"}, {}, ())
        self.assertNotIn(module.IR_LEFT_OUT, retained)
        self.assertIn("retained/ir/unit-0.ll", retained)


if __name__ == "__main__":
    unittest.main()
