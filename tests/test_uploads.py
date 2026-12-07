"""What Portsmith accepts and refuses at the upload door.

Everything in an accepted project can later be sent to a model and to the GitHub repository that
runs the checks, so this is the first line of protection for a user's computer and secrets.
"""

import io
import stat
import unittest
import zipfile
from pathlib import Path

from mission_control_next.file_handling import encodings
from mission_control_next.file_handling.validation import UploadError, validate_upload

EXAMPLES = Path(__file__).resolve().parents[1] / "src/mission_control_next/frontend/examples"
GOOD_C = b"int main(void) { return 0; }\n"
PRIVATE_KEY = (
    b"-----BEGIN OPENSSH PRIVATE KEY-----\n"
    + b"b3BlbnNzaC1rZXktdjEAAAAABG5vbmUAAAAEbm9uZQAAAAAAAAABAAABlwAAAAdzc2gtcn\n" * 3
    + b"-----END OPENSSH PRIVATE KEY-----\n"
)


def project_zip(*entries, compression=zipfile.ZIP_DEFLATED):
    """A ZIP holding one good source file plus the given (name, bytes) entries."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression) as archive:
        archive.writestr("project/main.c", GOOD_C)
        for name, data in entries:
            archive.writestr(name, data)
    return buffer.getvalue()


class AcceptedUploads(unittest.TestCase):
    def test_a_single_c_file(self):
        self.assertEqual(validate_upload("main.c", GOOD_C).kind, "file")

    def test_both_bundled_examples(self):
        for name in ("shopping-total.zip", "thermal-drift-cpp.zip"):
            with self.subTest(name):
                upload = validate_upload(name, (EXAMPLES / name).read_bytes())
                self.assertGreater(len(upload.files), 20)

    def test_public_material_that_only_looks_like_a_secret(self):
        certificate = b"-----BEGIN CERTIFICATE-----\nMIIB\n-----END CERTIFICATE-----\n"
        parser = b'static const char *HEADER = "-----BEGIN RSA PRIVATE KEY-----";\nint main(void) { return 0; }\n'
        for label, data in {
            "a public certificate": project_zip(("project/ca.pem", certificate)),
            "a parser that mentions the key header": project_zip(("project/pem.c", parser)),
            "a header called env.h": project_zip(("project/env.h", b"#define A 1\n")),
            "a source file called credentials.c": project_zip(("project/credentials.c", b"int c;\n")),
        }.items():
            with self.subTest(label):
                validate_upload("project.zip", data)


# One comment in each language, the way a programmer writes one, and the encoding its projects were saved in.
OLDER = {
    "gb18030": "/* 初始化链表：返回头节点的指针，如果内存不够就返回空指针。 */\n/* 在表中查找元素，找到返回它的位置，没有找到返回零。 */\n",
    "big5": "/* 初始化鏈表：返回頭節點的指針，如果記憶體不夠就返回空指針。 */\n/* 在表中查找元素，找到返回它的位置，沒有找到返回零。 */\n",
    "shift_jis": "/* リストを初期化して、先頭ノードへのポインタを返します。 */\n/* 要素を検索して、見つかった位置を返します。 */\n",
    "euc_jp": "/* リストを初期化して、先頭ノードへのポインタを返します。 */\n/* 要素を検索して、見つかった位置を返します。 */\n",
    "euc_kr": "/* 리스트를 초기화하고 첫 노드의 포인터를 돌려준다. */\n/* 원소를 찾아서 그 위치를 돌려주고, 없으면 영을 돌려준다. */\n",
    "cp1251": "/* Создаёт пустой список и возвращает указатель на его голову. */\n/* Ищет элемент в списке и возвращает его позицию. */\n",
    "koi8_r": "/* Создаёт пустой список и возвращает указатель на его голову. */\n/* Ищет элемент в списке и возвращает его позицию. */\n",
    "cp1252": "/* Função que aloca um espaço na memória e devolve o ponteiro para a célula. */\n/* Búsqueda del nodo según su posición. */\n",
}
CODE = "int find(const int *list, int n, int x) { for (int i = 0; i < n; i++) if (list[i] == x) return i + 1; return 0; }\n"


class SourceInAnOlderEncoding(unittest.TestCase):
    """Half the real projects with comments in another language were refused: saved as GBK or Windows-1252."""

    def test_each_encoding_is_read_as_itself_and_no_other(self):
        for encoding, comment in OLDER.items():
            with self.subTest(encoding):
                raw = (comment + CODE).encode(encoding)
                self.assertFalse(encodings.is_utf8(raw), "the fixture must not be UTF-8 already")
                self.assertEqual(encodings.recognise([raw]), (encoding, [encoding]))

    def test_the_project_is_kept_as_utf8_copies_and_the_upload_as_it_arrived(self):
        comment = OLDER["gb18030"]
        packed = project_zip(
            ("project/list.c", (comment + CODE).encode("gb18030")), ("project/logo.png", b"\x89PNG\xff\xfe")
        )
        upload = validate_upload("project.zip", packed)
        self.assertEqual(upload.files["project/list.c"].decode(), comment + CODE)
        self.assertEqual(dict(upload.converted), {"project/list.c": {"from": "gb18030", "prints": False}})
        self.assertEqual(upload.original, packed, "the upload itself is not rewritten")
        self.assertEqual(upload.files["project/main.c"], GOOD_C)
        self.assertEqual(upload.files["project/logo.png"], b"\x89PNG\xff\xfe", "a data file is never converted")

    def test_text_the_program_prints_is_told_apart_from_comments(self):
        printing = 'int main(void) { puts("初始化链表的指针和节点"); return 0; }\n'
        upload = validate_upload(
            "project.zip",
            project_zip(
                ("project/quiet.c", (OLDER["gb18030"] + CODE).encode("gb18030")),
                ("project/loud.c", (OLDER["gb18030"] + printing).encode("gb18030")),
            ),
        )
        self.assertEqual(
            {name: entry["prints"] for name, entry in upload.converted.items()},
            {"project/quiet.c": False, "project/loud.c": True},
        )
        said = encodings.note(dict(upload.converted))
        self.assertIn("2 source files were saved as GBK (Simplified Chinese)", said)
        self.assertIn("In 1 of them that text is also inside quotes", said)
        quiet = encodings.note({"project/quiet.c": upload.converted["project/quiet.c"]})
        self.assertIn("1 source file was saved as", quiet)
        self.assertIn("all in comments, so nothing the program does changes", quiet)
        self.assertIsNone(encodings.note({}))

    def test_a_project_already_in_utf8_is_not_touched(self):
        chinese = (OLDER["gb18030"] + CODE).encode()
        upload = validate_upload("project.zip", project_zip(("project/list.c", chinese)))
        self.assertEqual(upload.files["project/list.c"], chinese)
        self.assertEqual(dict(upload.converted), {})
        self.assertEqual(dict(validate_upload("main.c", GOOD_C).converted), {})

    def refused(self, *entries):
        with self.assertRaises(UploadError) as caught:
            validate_upload("project.zip", project_zip(*entries))
        self.assertIn("cannot read the text", str(caught.exception))

    def test_nothing_is_guessed_when_the_encoding_cannot_be_told(self):
        """Refused exactly as before, with the same words."""
        # One decoration character, 0xB0: a degree sign in Windows-1252, a shaded block in the DOS encodings.
        self.refused(("project/menu.c", b'int main(void) { puts("| \xb0 COLA \xb0 |"); return 0; }\n'))
        # Too little to go on: two accented letters, each sitting in a word exactly as Spanish writes them.
        self.refused(("project/tiny.c", "/* está aquí */\nint x;\n".encode("cp1252")))
        # Two encodings in one project: no one reading fits every file.
        self.refused(
            ("project/a.c", (OLDER["gb18030"] + CODE).encode("gb18030")),
            ("project/b.c", (OLDER["cp1252"] + CODE).encode("cp1252")),
        )
        # Bytes that are no text at all.
        self.refused(("project/noise.c", bytes(range(128, 256)) * 4))

    def test_when_two_readings_fit_neither_is_taken(self):
        """The same bytes can be good text in two encodings. Then there is nothing to choose by, and no guess."""
        from unittest.mock import patch

        fits = lambda text, alone: True  # noqa: E731
        raw = (OLDER["cp1252"] + CODE).encode("cp1252")
        with patch.object(encodings, "READINGS", (("cp1252", "one", fits), ("latin-1", "another", fits))):
            self.assertEqual(encodings.recognise([raw]), (None, ["cp1252", "latin-1"]))
            unchanged, converted = encodings.to_utf8({"a.c": raw}, lambda name: True)
        self.assertEqual((unchanged, converted), ({"a.c": raw}, {}))

    def test_each_language_is_refused_when_laid_out_like_another(self):
        """What keeps one language from being read as another: each near miss must pass no reading."""
        # Accented letters with no plain letter beside them are not a Western European word.
        self.assertEqual(encodings.recognise(["/* é é é é é é é é */".encode("cp1252")]), (None, []))
        # Cyrillic letters one at a time inside plain words are accented letters misread: the same bytes
        # are an ordinary Western European comment, and that is the only reading that passes.
        mixed = "/* funci\u043en b\u0443squeda posici\u043en m\u0435moria c\u0435lula */".encode("cp1251")
        self.assertEqual(encodings.recognise([mixed]), ("cp1252", ["cp1252"]))
        self.assertEqual(mixed.decode("cp1252"), "/* funciîn bósqueda posiciîn måmoria cålula */")
        # Hanzi that are not the common ones: pairs of bytes that merely decode.
        rare = "/* 龘靐齉爩鱻麤龗灪吁嚱囖纞 */".encode("gb18030")
        self.assertEqual(encodings.recognise([rare]), (None, []))


def link(name, points_at, kind=stat.S_IFLNK):
    """A ZIP entry that is a link (or, with `kind`, another thing that is not a real file), and what it holds."""
    entry = zipfile.ZipInfo(name)
    entry.external_attr = (kind | 0o777) << 16
    return entry, points_at


class LinksInAZip(unittest.TestCase):
    """GitHub's own ZIP of json-c holds 24 links: `tests/test4.test` and 23 more point at `test_basic.test`
    beside them. Until 6 December 2026 a ZIP with any link was refused whole, and json-c and libexpat, two of
    ten libraries we had never seen, never reached a plan.

    A link that points at a file inside the project is kept as a copy of that file. One that points at a
    folder or at nothing is left out and named. One that points outside the project is refused, as a file
    named that way is. A link is only ever looked up among the ZIP's own files."""

    def accepted(self, *entries):
        raw = project_zip(*entries)
        upload = validate_upload("project.zip", raw)
        self.assertEqual(upload.original, raw, "the upload is kept as it arrived")
        return upload

    def test_a_link_to_a_file_beside_it_is_kept_as_a_copy(self):
        upload = self.accepted(("project/tests/basic.test", b"run\n"), link("project/tests/four.test", "basic.test"))
        self.assertEqual(upload.files["project/tests/four.test"], b"run\n")
        self.assertEqual(dict(upload.links), {"project/tests/four.test": "project/tests/basic.test"})
        self.assertEqual(dict(upload.links_left_out), {})

    def test_as_json_c_many_links_to_one_file(self):
        names = ["project/tests/t%02d.test" % n for n in range(24)]
        upload = self.accepted(
            *(link(name, "test_basic.test") for name in names), ("project/tests/test_basic.test", b"#!/bin/sh\n")
        )
        self.assertEqual(sorted(upload.links), names)
        self.assertEqual({upload.files[name] for name in names}, {b"#!/bin/sh\n"})
        self.assertEqual(len(upload.files), 26)

    def test_a_link_may_come_before_what_it_points_at_and_reach_up_and_down_inside_the_project(self):
        upload = self.accepted(
            link("project/a/first.h", "../b/real.h"),
            link("project/top.h", "b/real.h"),
            link("project/a/deep/again.h", "../../b/./real.h"),
            ("project/b/real.h", b"#define REAL 1\n"),
        )
        for name in ("project/a/first.h", "project/top.h", "project/a/deep/again.h"):
            self.assertEqual(upload.links[name], "project/b/real.h", name)
            self.assertEqual(upload.files[name], b"#define REAL 1\n")

    def test_a_link_to_a_link_is_followed_to_the_file(self):
        upload = self.accepted(
            link("project/one.h", "two.h"), link("project/two.h", "three.h"), ("project/three.h", b"int x;\n")
        )
        self.assertEqual(dict(upload.links), {"project/one.h": "project/three.h", "project/two.h": "project/three.h"})

    def test_links_in_a_circle_and_a_chain_that_is_too_long_are_left_out(self):
        upload = self.accepted(link("project/a.h", "b.h"), link("project/b.h", "a.h"), link("project/self.h", "self.h"))
        self.assertEqual(sorted(upload.links_left_out), ["project/a.h", "project/b.h", "project/self.h"])
        self.assertTrue(all("link" in why for why in upload.links_left_out.values()))
        self.assertFalse(set(upload.links_left_out) & set(upload.files))
        chain = [link("project/c%02d.h" % n, "c%02d.h" % (n + 1)) for n in range(12)]
        upload = self.accepted(*chain, ("project/c12.h", b"int end;\n"))
        self.assertIn("project/c11.h", upload.links, "near the file it is followed")
        self.assertIn("project/c00.h", upload.links_left_out, "twelve links away it is not")
        self.assertNotIn("project/c00.h", upload.files)

    def test_a_link_to_a_folder_or_to_nothing_is_left_out_and_named(self):
        upload = self.accepted(
            ("project/include/api.h", b"int api;\n"),
            link("project/headers", "include"),
            link("project/gone.h", "missing.h"),
            link("project/empty.h", ""),
            link("project/bytes.h", b"\xff\xfe"),
            link("project/long.h", "a/" * 600 + "x.h"),
        )
        self.assertEqual(dict(upload.links), {})
        self.assertEqual(upload.links_left_out["project/headers"], "a folder")
        for name in ("project/gone.h", "project/empty.h", "project/bytes.h", "project/long.h"):
            self.assertEqual(upload.links_left_out[name], "nothing in the project", name)
            self.assertNotIn(name, upload.files)
        self.assertEqual(sorted(upload.files), ["project/include/api.h", "project/main.c"])

    def test_a_link_too_long_to_read_whole_is_not_followed_by_its_beginning(self):
        """A link is read up to its limit. One that is longer points somewhere we did not read: its first part
        may spell a real file, and it is not that file."""
        whole = "./" * 511 + "r.h"  # exactly as long as a link may be read
        self.assertEqual(len(whole), 1025)
        upload = self.accepted(
            ("project/r.h", b"int r;\n"),
            link("project/near.h", "./" * 510 + "r.h"),
            link("project/far.h", whole + "-not-this-file"),
        )
        self.assertEqual(dict(upload.links), {"project/near.h": "project/r.h"})
        self.assertEqual(dict(upload.links_left_out), {"project/far.h": "nothing in the project"})

    def test_a_file_of_this_computer_is_never_what_a_link_stands_for(self):
        """A link names a path. It is looked up among the ZIP's own files and nowhere else."""
        here = Path(__file__).name  # a file that is certainly on this computer, beside this one
        upload = self.accepted(link("project/" + here, here), link("project/tests/" + here, "../../tests/" + here))
        self.assertEqual(dict(upload.links), {})
        self.assertEqual(sorted(upload.links_left_out), ["project/" + here, "project/tests/" + here])

    def test_a_link_that_points_outside_the_project_is_refused(self):
        for label, points_at in {
            "an absolute path": "/etc/passwd",
            "up past the top folder": "../../etc/passwd",
            "exactly the folder above": "../..",
            "up and back down again": "../../project/main.c",
            "a backslash": "..\\..\\x.h",
            "a drive letter": "C:/Windows/win.ini",
        }.items():
            with self.subTest(label), self.assertRaises(UploadError) as refused:
                validate_upload("project.zip", project_zip(link("project/link.h", points_at)))
            self.assertIn("links that point outside the project folder: project/link.h", str(refused.exception))

    def test_a_link_through_a_link_that_points_outside_is_refused_too(self):
        with self.assertRaisesRegex(UploadError, "point outside the project folder"):
            validate_upload("project.zip", project_zip(link("project/a.h", "b.h"), link("project/b.h", "/etc/hosts")))

    def test_what_a_link_stands_for_counts_towards_the_limits(self):
        big = b"x" * (7 * 1048576)
        few = [link("project/copy%d.bin" % n, "big.bin") for n in range(7)]
        self.assertEqual(len(self.accepted(("project/big.bin", big), *few).links), 7)
        many = [link("project/copy%d.bin" % n, "big.bin") for n in range(9)]
        with self.assertRaisesRegex(UploadError, "more than 64 MB"):
            validate_upload("project.zip", project_zip(("project/big.bin", big), *many))

    def test_a_link_is_held_to_the_rules_for_a_file_of_its_name(self):
        with self.assertRaises(UploadError):
            validate_upload(
                "project.zip", project_zip(("project/notes.txt", b"key=1\n"), link("project/.env", "notes.txt"))
            )
        with self.assertRaisesRegex(UploadError, "same name"):
            validate_upload("project.zip", project_zip(("project/a.h", b"int a;\n"), link("project/A.h", "a.h")))

    def test_other_things_that_are_not_real_files_are_still_refused(self):
        for label, kind in {
            "a pipe": stat.S_IFIFO,
            "a device": stat.S_IFCHR,
            "a disk": stat.S_IFBLK,
            "a socket": stat.S_IFSOCK,
        }.items():
            with self.subTest(label), self.assertRaisesRegex(UploadError, "shortcuts or links instead of real files"):
                validate_upload("project.zip", project_zip(link("project/odd", "", kind)))
        with self.assertRaisesRegex(UploadError, "shortcuts or links instead of real files"):
            validate_upload("project.zip", project_zip(link("project/folder-link/", "")))

    def test_the_project_says_what_its_links_became(self):
        from mission_control_next.project_analysis import inspection

        plain = inspection.inspect_project(self.accepted())
        self.assertEqual(
            plain["limitations"][-1], "All accepted file bytes and the original upload are retained unchanged."
        )
        one = inspection.inspect_project(
            self.accepted(("project/real.h", b"int r;\n"), link("project/alias.h", "real.h"))
        )
        self.assertEqual(
            one["limitations"][-1],
            "All accepted file bytes and the original upload are retained unchanged. 1 link in the upload points at "
            "a file inside the project and is kept as a copy of that file: project/alias.h.",
        )
        row = next(r for r in one["files"] if r["path"] == "project/alias.h")
        self.assertEqual(row["link_to"], "project/real.h")
        self.assertNotIn("link_to", next(r for r in one["files"] if r["path"] == "project/real.h"))
        links = [link("project/l%d.h" % n, "real.h") for n in range(7)]
        many = inspection.inspect_project(
            self.accepted(
                ("project/real.h", b"int r;\n"), *links, link("project/gone.h", "x.h"), link("project/dir", ".")
            )
        )
        said = many["limitations"][-1]
        self.assertIn(
            "7 links in the upload point at files inside the project and are kept as copies of those files: ", said
        )
        self.assertIn("project/l0.h, project/l1.h, project/l2.h, project/l3.h, project/l4.h and 2 more.", said)
        self.assertTrue(
            said.endswith(
                " 2 links point at a folder or at nothing in the project and were left out: project/dir, project/gone.h."
            )
        )


class RefusedUploads(unittest.TestCase):
    def assertRefused(self, filename, data, *, saying):
        with self.assertRaises(UploadError) as caught:
            validate_upload(filename, data)
        message = str(caught.exception)
        self.assertIn(saying, message)
        # Messages are read by people: no error numbers, no stack traces, a full sentence.
        self.assertNotIn("Errno", message)
        self.assertNotIn("Traceback", message)
        self.assertTrue(message.rstrip().endswith("."), message)

    def test_files_that_are_not_c_or_cpp(self):
        self.assertRefused("notes.txt", b"hello", saying="not a C or C++ file")
        self.assertRefused("empty.c", b"", saying="empty")
        self.assertRefused("broken.zip", b"this is not a zip", saying="damaged")

    def test_text_the_compiler_could_not_read(self):
        self.assertRefused("latin.c", b"\xff\xfe\xfdA", saying="cannot read the text")
        self.assertRefused("binary.c", b"int\x00\x00 x", saying="does not look like plain text")

    def test_entries_that_point_outside_the_project(self):
        for label, name in {
            "parent folders": "../../../etc/escaped.c",
            "an absolute path": "/tmp/escaped.c",
            "backslashes": "..\\..\\escaped.c",
            "a drive letter": "C:/escaped.c",
        }.items():
            with self.subTest(label):
                self.assertRefused("project.zip", project_zip((name, GOOD_C)), saying="outside the project folder")

    def test_file_names_that_cannot_be_used(self):
        self.assertRefused("../../escaped.c", GOOD_C, saying="could not be used")
        self.assertRefused("a\x00.c", GOOD_C, saying="cannot be used")
        self.assertRefused("a" * 5000 + ".c", GOOD_C, saying="too long")

    def test_links_instead_of_real_files(self):
        link = zipfile.ZipInfo("project/link.c")
        link.external_attr = (stat.S_IFLNK | 0o777) << 16
        self.assertRefused("project.zip", project_zip((link, "/etc/passwd")), saying="links")

    def test_archives_that_unpack_too_large_or_hold_too_much(self):
        bomb = project_zip(("project/big.c", b" " * (9 * 1024 * 1024)))
        self.assertLess(len(bomb), 64 * 1024, "the bomb should be tiny on disk")
        self.assertRefused("project.zip", bomb, saying="larger than 8 MB")
        crowd = project_zip(
            *[("project/f%05d.c" % i, b"int x;\n") for i in range(8200)], compression=zipfile.ZIP_STORED
        )
        self.assertRefused("project.zip", crowd, saying="more than 8192 items")
        files = project_zip(
            *[("project/f%05d.c" % i, b"int x;\n") for i in range(4200)], compression=zipfile.ZIP_STORED
        )
        self.assertRefused("project.zip", files, saying="more than 4096 files")

    def test_two_files_with_the_same_name(self):
        self.assertRefused("project.zip", project_zip(("project/MAIN.c", GOOD_C)), saying="same name")

    def test_sign_in_files_and_version_control_folders(self):
        for name in (
            "project/.git/config",
            "project/.env",
            "project/.env.local",
            "project/id_rsa",
            "project/.npmrc",
            "project/.ssh/known_hosts",
            "project/.gnupg/pubring",
            "project/keys.p12",
        ):
            with self.subTest(name):
                self.assertRefused("project.zip", project_zip((name, b"x")), saying="saved passwords, keys")

    def test_a_private_key_under_any_name(self):
        for name in ("project/notes.txt", "project/certs/server.key", "project/README.md"):
            with self.subTest(name):
                self.assertRefused("project.zip", project_zip((name, PRIVATE_KEY)), saying="private key")


if __name__ == "__main__":
    unittest.main()
