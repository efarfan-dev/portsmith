"""What Portsmith accepts and refuses at the upload door.

Everything in an accepted project can later be sent to a model and to the GitHub repository that
runs the checks, so this is the first line of protection for a user's computer and secrets.
"""

import io
import stat
import unittest
import zipfile
from pathlib import Path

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
            *[("project/f%05d.c" % i, b"int x;\n") for i in range(4200)], compression=zipfile.ZIP_STORED
        )
        self.assertRefused("project.zip", crowd, saying="more than 4096 items")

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
