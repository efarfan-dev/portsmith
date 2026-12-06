"""How two machines differ, as the local Clang states it.

Portsmith asks Clang, with an empty input, for the plain facts behind most portability bugs:
whether a plain `char` is signed, how many bytes a `long` or a `wchar_t` has, how precise a
`long double` is. These tests hold it to what Clang really reports for the machines Portsmith
knows, to listing only real differences, and to saying plainly when it could not ask.
"""

import json
import shutil
import subprocess
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest.mock import patch

from mission_control_next.github import wire
from mission_control_next.llvm_clang import machine_facts

try:
    from mission_control_next.web_api.server import Server
except ImportError:  # FastAPI and Uvicorn come with `install/mission_control.py install`
    Server = None

CLANG = shutil.which("clang")


def fresh():
    machine_facts._answers.clear()


@unittest.skipUnless(CLANG, "needs the clang compiler")
class WhatClangSaysAboutEachMachine(unittest.TestCase):
    def setUp(self):
        fresh()

    def test_the_facts_behind_the_classic_portability_bugs(self):
        linux, arm, windows = (machine_facts.facts(p)["values"] for p in ("linux-x64", "linux-arm64", "windows-x64"))
        self.assertEqual((linux["char_signed"], linux["long"], linux["wchar_t"]), (True, 8, 4))
        self.assertEqual(
            (arm["char_signed"], arm["long"], arm["wchar_t"]), (False, 8, 4), "plain char is unsigned on ARM Linux"
        )
        self.assertEqual(
            (windows["char_signed"], windows["long"], windows["wchar_t"]), (True, 4, 2), "long is 4 bytes on Windows"
        )
        self.assertEqual((linux["long_double"], windows["long_double"]), (16, 8))

    def test_every_platform_portsmith_knows_is_answered_or_plainly_not_known(self):
        for platform in wire.PLATFORMS:
            with self.subTest(platform):
                answer = machine_facts.facts(platform)
                self.assertEqual(answer["triple"], wire.TRIPLES[platform])
                if answer["available"]:
                    wide = 4 if platform in wire.BUILT_ON else 8  # the 32-bit one is built on another's machine
                    self.assertEqual((answer["values"]["int"], answer["values"]["pointer"]), (4, wide))
                    self.assertIn("clang", answer["clang"].lower())
                else:
                    self.assertIn("does not know the target", answer["reason"])
                    self.assertEqual(answer["values"], {})

    def test_only_real_differences_are_listed_each_with_both_values(self):
        result = machine_facts.differences("linux-x64", "linux-arm64")
        self.assertTrue(result["available"])
        listed = {row["fact"]: row for row in result["differences"]}
        self.assertEqual(result["differences"][0]["fact"], "char_signed", "the most telling difference comes first")
        self.assertEqual(
            listed["char_signed"]["sentence"], "A plain `char` is unsigned on ARM64 Linux and signed on Linux x64."
        )
        self.assertEqual((listed["char_signed"]["original"], listed["char_signed"]["target"]), (True, False))
        self.assertNotIn("long", listed, "long is 8 bytes on both, so it is not a difference")
        for row in result["differences"]:
            self.assertNotEqual(row["original"], row["target"])
        self.assertIn("long", result["compared"])

    def test_linux_to_windows_names_long_and_wchar_t(self):
        sentences = [row["sentence"] for row in machine_facts.differences("linux-x64", "windows-x64")["differences"]]
        self.assertIn("`long` is 4 bytes on Windows x64 and 8 bytes on Linux x64.", sentences)
        self.assertIn("`wchar_t` is 2 bytes on Windows x64 and 4 bytes on Linux x64.", sentences)
        self.assertFalse([s for s in sentences if "char` is" in s], "plain char is signed on both")

    def test_a_machine_compared_with_itself_differs_in_nothing_and_does_not_claim_more(self):
        result = machine_facts.differences("linux-x64", "linux-x64")
        self.assertEqual(result["differences"], [])
        self.assertIn("are the same", result["summary"])
        self.assertIn("can still differ", result["summary"])

    def test_the_answer_says_it_is_about_machines_not_about_a_project(self):
        result = machine_facts.differences("linux-x64", "windows-x64")
        self.assertIn("not findings about a project", result["notice"])
        self.assertIn("different version", result["notice"])


class WhenClangCannotBeAsked(unittest.TestCase):
    def setUp(self):
        fresh()
        self.addCleanup(fresh)

    def test_no_clang_gives_a_plain_message_and_no_guess(self):
        with patch.object(machine_facts.shutil, "which", return_value=None):
            result = machine_facts.differences("linux-x64", "windows-x64")
        self.assertFalse(result["available"])
        self.assertIn("Clang is not installed", result["reason"])
        self.assertEqual(result["differences"], [])
        self.assertEqual(result["target"]["values"], {})

    def test_a_target_clang_does_not_know_is_said_so(self):
        refused = subprocess.CompletedProcess([], 1, b"", b"error: unknown target triple")
        version = subprocess.CompletedProcess([], 0, b"clang version 99.0\n", b"")
        with (
            patch.object(machine_facts.shutil, "which", return_value="/usr/bin/clang"),
            patch.object(machine_facts.subprocess, "run", side_effect=[version, refused]),
        ):
            answer = machine_facts.facts("linux-riscv64")
        self.assertFalse(answer["available"])
        self.assertIn("does not know the target riscv64-linux-gnu", answer["reason"])

    def test_clang_is_given_no_project_and_no_shell(self):
        asked = []

        def run(argv, **options):
            asked.append((argv, options))
            return subprocess.CompletedProcess(argv, 0, b"#define __SIZEOF_INT__ 4\n", b"")

        with (
            patch.object(machine_facts.shutil, "which", return_value="/usr/bin/clang"),
            patch.object(machine_facts.subprocess, "run", side_effect=run),
        ):
            machine_facts.facts("windows-x64")
        argv, options = asked[-1]
        self.assertEqual(argv, ["/usr/bin/clang", "--target=x86_64-pc-windows-msvc", "-x", "c", "-E", "-dM", "-"])
        self.assertEqual(options["input"], b"", "the input is empty: nothing from a project is read")
        self.assertNotIn("shell", options)
        self.assertEqual(options["timeout"], machine_facts.SECONDS)

    def test_an_unknown_platform_is_refused(self):
        with self.assertRaises(ValueError):
            machine_facts.facts("linux-x64; rm -rf /")
        with self.assertRaises(ValueError):
            machine_facts.differences("linux-x64", "amiga")

    def test_an_answer_that_failed_is_asked_again_next_time(self):
        with patch.object(machine_facts.shutil, "which", return_value=None):
            self.assertFalse(machine_facts.facts("linux-x64")["available"])
        self.assertNotIn("linux-x64", machine_facts._answers)


@unittest.skipUnless(Server and CLANG, "needs the app's installed packages and the clang compiler")
class TheServerAddress(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory()
        workspace = Path(cls.folder.name) / "workspace"
        workspace.mkdir()
        cls.server = Server(("127.0.0.1", 0), workspace, initialize=True)
        cls.address = "http://127.0.0.1:%d" % cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        for _ in range(100):
            try:
                urllib.request.urlopen(cls.address + "/manifest.json", timeout=1).close()
                break
            except OSError:
                time.sleep(0.05)

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.thread.join(timeout=5)
        cls.folder.cleanup()

    def ask(self, query):
        try:
            with urllib.request.urlopen(self.address + "/api/machine-differences?" + query, timeout=30) as response:
                return response.status, json.loads(response.read())
        except urllib.error.HTTPError as error:
            return error.code, json.loads(error.read() or b"{}")

    def test_two_known_platforms_are_compared(self):
        status, body = self.ask("original=linux-x64&target=linux-arm64")
        self.assertEqual(status, 200)
        self.assertEqual(
            body["differences"][0]["sentence"], "A plain `char` is unsigned on ARM64 Linux and signed on Linux x64."
        )

    def test_anything_that_is_not_a_known_platform_is_refused(self):
        for query in ("original=linux-x64&target=amiga", "original=..%2F..&target=linux-x64", "original=linux-x64"):
            with self.subTest(query):
                status, body = self.ask(query)
                self.assertGreaterEqual(status, 400)
                self.assertNotIn("differences", body)


if __name__ == "__main__":
    unittest.main()
