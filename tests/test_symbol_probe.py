"""Drive the probe with a stand-in for libclang. No native library or project is loaded."""

from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from mission_control_next.llvm_clang import symbol_probe


class StandInClang:
    """Supply cursor locations and strings through the probe's real ctypes structures and visitor."""

    def __init__(self, root):
        self.root = root
        self.strings = []
        self.files = [root / "main.c", root.parent / (root.name + "-other") / "dependency.h"]
        self.locations = {}
        self.expansions = {}
        self.names = {}
        self.parents = {}
        self.canonicals = {}
        self.referents = {}
        self.diagnostics = {}
        self.parse_results = [(0, 1)]
        self.parsed = []
        self.walk = lambda visitor: None
        self.clang_disposeString = Mock()
        self.clang_disposeDiagnostic = Mock()
        self.clang_disposeTranslationUnit = Mock()
        self.clang_disposeIndex = Mock()
        bindings = {
            "getCString": lambda value: self.strings[value.flags - 1],
            "getCursorSpelling": lambda cursor: self.string(self.names[cursor.xdata]),
            "getCursorUSR": lambda cursor: self.string(b"outside-usr"),
            "getCanonicalCursor": lambda cursor: self.canonicals.get(cursor.xdata, cursor),
            "getCursorSemanticParent": lambda cursor: self.parents[cursor.xdata],
            "getCursorReferenced": lambda cursor: self.referents[cursor.xdata],
            "getCursorLocation": lambda cursor: symbol_probe.Location(integer=cursor.xdata),
            "getFileName": lambda file: self.string(str(self.files[file.value - 1]).encode()),
            "getSpellingLocation": self.spelling_location,
            "getExpansionLocation": self.expansion_location,
            "getCursorLinkage": lambda cursor: 2,
            "isCursorDefinition": lambda cursor: 1,
            "createIndex": lambda exclude_pch, display: 17,
            "parseTranslationUnit2": self.parse,
            "getTranslationUnitCursor": lambda tu: symbol_probe.Cursor(kind=350),
            "getNumDiagnostics": lambda tu: len(self.diagnostics.get(tu.value, [])),
            "getDiagnostic": lambda tu, i: (tu.value, i),
            "getDiagnosticSeverity": lambda diagnostic: self.diagnostics[diagnostic[0]][diagnostic[1]][0],
            "getDiagnosticSpelling": lambda diagnostic: self.string(self.diagnostics[diagnostic[0]][diagnostic[1]][1]),
            "visitChildren": lambda root, visitor, data: self.walk(visitor),
            "getClangVersion": lambda: self.string(b"stand-in clang"),
        }
        for name, action in bindings.items():
            setattr(self, "clang_" + name, self.export(action))

    @staticmethod
    def export(action):
        # A CDLL function can carry argtypes/restype attributes. Give each fake
        # function the same surface without adding a mock call log for every cursor.
        def call(*args):
            return action(*args)

        return call

    def string(self, raw):
        self.strings.append(raw)
        return symbol_probe.String(flags=len(self.strings))

    def cursor(self, number, kind, name=b"", *, file=1, offset=0, line=1):
        self.locations[number] = (file, offset, line)
        self.names[number] = name
        return symbol_probe.Cursor(kind=kind, xdata=number)

    @staticmethod
    def write_location(values, file, line, column, offset):
        file._obj.value, offset._obj.value, line._obj.value = values
        column._obj.value = 1

    def spelling_location(self, location, *outputs):
        self.write_location(self.locations[location.integer], *outputs)

    def expansion_location(self, location, *outputs):
        self.write_location(self.expansions.get(location.integer, self.locations[location.integer]), *outputs)

    def parse(self, index, name, args, count, unsaved, unsaved_count, flags, out):
        rc, handle = self.parse_results[len(self.parsed)]
        self.parsed.append((Path(name.decode()), [arg.decode() for arg in args[:count]]))
        out._obj.value = handle
        return rc


class SymbolProbe(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = (Path(folder.name) / "project").resolve()
        self.clang = StandInClang(self.root)
        library = patch.object(symbol_probe.C, "CDLL", return_value=self.clang)
        library.start()
        self.addCleanup(library.stop)

    def probe(self, *units):
        return symbol_probe.run(
            {"library": "stand-in", "root": str(self.root), "units": units, "flags": ["-fsyntax-only"]}
        )

    def assert_disposed(self, *units):
        clang = self.clang
        clang.clang_disposeIndex.assert_called_once_with(17)
        self.assertEqual(
            [call.args[0].value for call in clang.clang_disposeTranslationUnit.call_args_list], list(units)
        )
        self.assertEqual(
            [call.args[0].flags for call in clang.clang_disposeString.call_args_list],
            list(range(1, len(clang.strings) + 1)),
        )

    def test_duplicate_and_external_cursors_do_not_become_project_symbols(self):
        clang = self.clang
        local = clang.cursor(1, 8, b"read", offset=10, line=2)
        redeclared = clang.cursor(2, 8, b"read", offset=20, line=3)
        external = clang.cursor(3, 8, b"outside", file=2)
        reference = clang.cursor(4, 101, b"read", offset=30, line=4)
        macro = clang.cursor(5, 502, b"CALL", offset=29, line=4)
        clang.canonicals[2] = local
        clang.parents.update({1: external, 2: external})
        clang.referents[4] = redeclared
        clang.expansions[4] = (1, 29, 4)
        clang.parse_results = [(0, 1), (0, 2)]
        visits = []

        def walk(visitor):
            visits.append([visitor(cur, external, None) for cur in (external, reference, redeclared, macro, local)])

        clang.walk = walk
        answer = self.probe("main.c", "consumer.cpp")
        self.assertEqual(visits, [[1, 2, 2, 2, 2]] * 2)
        self.assertEqual(
            clang.parsed,
            [
                (self.root / "main.c", ["-fsyntax-only", "-x", "c", "-std=c17"]),
                (self.root / "consumer.cpp", ["-fsyntax-only", "-x", "c++", "-std=c++17"]),
            ],
        )
        target = "project:main.c:10:8"
        self.assertEqual(
            [(row["offset"], row["target"], row["parent"]) for row in answer["declarations"]],
            [(10, target, "external:outside-usr"), (20, target, "external:outside-usr")],
        )
        self.assertEqual(
            answer["references"],
            [{"path": "main.c", "offset": 30, "line": 4, "kind": 101, "name": "read", "target": target, "macro": True}],
        )
        self.assertEqual(answer["macro_expansions"], [{"path": "main.c", "offset": 29, "line": 4, "name": "CALL"}])
        self.assertTrue(answer["syntax_only"])
        self.assertFalse(answer["code_executed"])
        self.assert_disposed(1, 2)

    def test_a_parse_error_or_null_translation_unit_releases_the_index(self):
        for rc in (1, 0):
            with self.subTest(return_code=rc):
                clang = self.clang
                clang.parsed.clear()
                clang.strings.clear()
                for release in (
                    clang.clang_disposeIndex,
                    clang.clang_disposeString,
                    clang.clang_disposeTranslationUnit,
                ):
                    release.reset_mock()
                clang.parse_results = [(0, 1), (rc, None), (0, 3)]
                with self.assertRaisesRegex(ValueError, "could not parse this translation unit"):
                    self.probe("main.c", "bad.cpp", "never.cpp")
                self.assertEqual([path.name for path, _ in clang.parsed], ["main.c", "bad.cpp"])
                self.assert_disposed(1)

    def test_syntax_errors_prevent_indexing_and_the_report_is_bounded(self):
        clang = self.clang
        clang.diagnostics[1] = [(2, b"warning only"), (3, b"\xff" + b"x" * 700)]
        clang.diagnostics[1] += [(4, b"two"), (4, b"three"), (4, b"four"), (4, b"hidden fifth")]
        clang.walk = Mock(side_effect=AssertionError("must not visit a unit with syntax errors"))
        with self.assertRaises(ValueError) as refused:
            self.probe("main.c")
        self.assertEqual(
            str(refused.exception), "Local syntax/bindings unavailable: " + "\ufffd" + "x" * 599 + "; two; three; four"
        )
        clang.walk.assert_not_called()
        self.assertEqual(
            [call.args[0] for call in clang.clang_disposeDiagnostic.call_args_list],
            [(1, index) for index in range(6)],
        )
        self.assert_disposed(1)

    def test_more_than_twenty_thousand_project_nodes_cannot_return_a_partial_index(self):
        clang = self.clang
        node = clang.cursor(1, 100)
        decisions = []

        def walk(visitor):
            for index in range(20001):
                decision = visitor(node, node, None)
                if not decision:
                    decisions.append(index)
                    break

        clang.walk = walk
        with self.assertRaisesRegex(ValueError, "exceeds 20000 nodes"):
            self.probe("main.c")
        self.assertEqual(decisions, [20000])
        self.assert_disposed(1)
