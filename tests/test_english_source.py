"""English reading copies of saved source: what the Files tab shows and what a zip download holds."""

import io
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from mission_control_next import application as app
from mission_control_next.ai.shared import english_source
from mission_control_next.file_handling.archives import pack
from mission_control_next.llvm_clang import translation_symbols


class EnglishSourceTest(unittest.TestCase):
    def test_the_name_finder_works_on_this_computer(self):
        """a name is only renamed when clang can say which uses of it belong together.

        when that's not there, Portsmith still translates comments and leaves names alone, so the self-tests
        below would fail without saying why. this one says why.
        """
        found = translation_symbols.analyze(
            {"src/cart.c": b"int total(int cantidad, int b) { return cantidad + b; }\n"}
        )
        self.assertTrue(found["available"], "Names cannot be checked here: " + str(found.get("reason")))

    def test_reader_and_download_use_the_same_revision_bound_copy(self):
        files = {
            "src/cart.cpp": "// Suma los precios.\r\nint total(int cantidad, int b) { return cantidad + b; }\r\n".encode(),
            "README.md": b"Muestra el total.\n\n\x60\x60\x60sh\n./cart\n\x60\x60\x60\n",
            "CMakeLists.txt": b"# Configura el proyecto.\nset(text [=[\n# texto literal\n]=])\n",
            "tests/expected/receipt.txt": b"Total: 9\n",
            "image.bin": b"\0\xff",
        }
        english = {
            "Suma los precios.": "Add the prices.",
            "Muestra el total.": "Show the total.",
            "Configura el proyecto.": "Configure the project.",
            "cantidad": "quantity",
        }

        def translate(document, **options):
            passages = document["context"]["passages"]
            return {
                "changes": [{"id": p["id"], "english": english[p["text"]]} for p in passages if p["text"] in english]
            }, {}

        with tempfile.TemporaryDirectory() as temp:
            workspace = Path(temp)
            app.initialize(workspace)
            view = app.import_submission("example.zip", pack(files, ["empty"]), "Example", workspace)
            project, revision = view["project"]["id"], view["revision"]["id"]
            export = app.export_source(project, revision=revision, workspace=workspace)
            original = app.read_export(export["export_id"], workspace)
            with (
                patch.object(english_source, "codex_binding", return_value={}),
                patch.object(english_source.CodexConnection, "request", side_effect=translate) as request,
            ):
                choice = english_source.prepare(workspace, project, revision)
                self.assertEqual(english_source.prepare(workspace, project, revision), choice)
                request.assert_called_once()

            identifier = choice["translation"]
            translated = english_source.archive(workspace, original, identifier, revision)
            with zipfile.ZipFile(io.BytesIO(original)) as source, zipfile.ZipFile(io.BytesIO(translated)) as result:
                self.assertEqual(source.namelist(), result.namelist())
                for path, raw in files.items():
                    self.assertEqual(source.read("source/" + path), raw)
                    reader = english_source.read(workspace, identifier, project, revision, path)
                    self.assertEqual(result.read("source/" + path), reader)
                self.assertEqual(
                    result.read("source/src/cart.cpp"),
                    files["src/cart.cpp"]
                    .replace(b"Suma los precios.", b"Add the prices.")
                    .replace(b"cantidad", b"quantity"),
                )
                self.assertEqual(
                    result.read("source/README.md"),
                    files["README.md"].replace(b"Muestra el total.", b"Show the total."),
                )
                self.assertEqual(
                    result.read("source/CMakeLists.txt"),
                    files["CMakeLists.txt"].replace(b"Configura el proyecto.", b"Configure the project."),
                )
                for path in ("image.bin", "tests/expected/receipt.txt"):
                    self.assertEqual(result.read("source/" + path), files[path])
            with self.assertRaises(ValueError):
                english_source.archive(workspace, original, identifier, "other-revision")
            with self.assertRaises(ValueError):
                english_source.archive(workspace, pack({"source/src/cart.cpp": b"int other;"}), identifier, revision)
            self.assertEqual(app.read_export(export["export_id"], workspace), original)


class OtherLanguages(unittest.TestCase):
    """the reading aid has to work for any language, not just the Spanish demo.

    a stand-in plays the model: it gets the passages Portsmith pulled out and answers from a fixed word
    list, so these self-tests contact nobody.
    """

    CASES = {
        "French (accents)": (
            "// Calcule le prix total après remise.",
            "Calculate the total price after the discount.",
            "quantite",
            "quantity",
        ),
        "German (umlauts and ß)": (
            "// Prüft die Größe des Puffers.",
            "Check the size of the buffer.",
            "groesse",
            "size",
        ),
        "Russian (Cyrillic)": ("// Считает общую сумму заказа.", "Count the order total.", "kolichestvo", "quantity"),
        "Japanese": ("// 合計金額を計算する。", "Calculate the total amount.", "kazu", "count"),
        "Arabic (right to left)": ("// يحسب المجموع الكلي للطلب.", "Calculate the order total.", "kammiya", "quantity"),
        "Mixed in one line": ("// Suma 合計 и итог.", "Sum, total and result.", "cantidad", "quantity"),
    }

    def translate_project(self, comment, comment_english, name, name_english):
        source = (comment + "\r\nint total(int " + name + ", int b) { return " + name + " + b; }\r\n").encode()
        files = {"src/cart.c": source, "tests/expected/receipt.txt": "Total: 9\n".encode(), "image.bin": b"\0\xff"}
        english = {comment[3:]: comment_english, name: name_english}
        seen = []

        def stand_in(document, **options):
            passages = document["context"]["passages"]
            seen.extend(p["text"] for p in passages)
            return {
                "changes": [{"id": p["id"], "english": english[p["text"]]} for p in passages if p["text"] in english]
            }, {}

        with tempfile.TemporaryDirectory() as temp:
            workspace = Path(temp)
            app.initialize(workspace)
            view = app.import_submission("example.zip", pack(files, []), "Example", workspace)
            project, revision = view["project"]["id"], view["revision"]["id"]
            original = app.read_export(
                app.export_source(project, revision=revision, workspace=workspace)["export_id"], workspace
            )
            with (
                patch.object(english_source, "codex_binding", return_value={}),
                patch.object(english_source.CodexConnection, "request", side_effect=stand_in),
            ):
                choice = english_source.prepare(workspace, project, revision)
            translated = english_source.archive(workspace, original, choice["translation"], revision)
            with zipfile.ZipFile(io.BytesIO(original)) as before, zipfile.ZipFile(io.BytesIO(translated)) as after:
                return (
                    files,
                    seen,
                    {n: before.read("source/" + n) for n in files},
                    {n: after.read("source/" + n) for n in files},
                )

    def test_comments_and_names_are_translated_and_nothing_else_changes(self):
        for language, (comment, comment_english, name, name_english) in self.CASES.items():
            with self.subTest(language):
                files, seen, before, after = self.translate_project(comment, comment_english, name, name_english)
                self.assertIn(comment[3:], seen, "the comment was offered for translation exactly as written")
                self.assertEqual(before["src/cart.c"], files["src/cart.c"], "the user's own file is never altered")
                expected = (
                    files["src/cart.c"]
                    .replace(comment[3:].encode(), comment_english.encode())
                    .replace(name.encode(), name_english.encode())
                )
                self.assertEqual(after["src/cart.c"], expected)
                self.assertIn(b"\r\n", after["src/cart.c"], "line endings are kept")
                for untouched in ("tests/expected/receipt.txt", "image.bin"):
                    self.assertEqual(after[untouched], files[untouched])
