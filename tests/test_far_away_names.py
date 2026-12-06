r"""A name from outside must never make Portsmith contact another computer.

On Windows, "\\host\share\file" is a file on another computer. Looking for it, or only working out
where it is, contacts that computer, and Windows may send sign-in details along. A check made after
that is too late. Two kinds of name come from outside:

* web addresses. Any website that is open in the browser can ask for one, as a picture.
* names in Clang's messages. "#line" lets an uploaded file choose them.

These tests record every path that Python is asked to look at, and fail if one has the other
computer's name in it. So they also find the fault on a Mac or on Linux, where nothing is contacted.
The computer's name ends in ".invalid", which is reserved and never exists.
"""

import builtins
import http.client
import io
import ntpath
import os
from pathlib import Path, PureWindowsPath
import posixpath
import tempfile
import threading
import time
import typing
import unittest
from unittest.mock import patch
import urllib.parse

from mission_control_next import frontend
from mission_control_next.llvm_clang import reported_paths

try:
    from mission_control_next.web_api import reads
    from mission_control_next.web_api.server import Server
except ImportError:  # FastAPI and Uvicorn come with `install/mission_control.py install`
    Server = reads = None

HOST = "evil.invalid"
NAMES = (
    r"\\evil.invalid\share\x.png",
    "//evil.invalid/share/x.png",
    r"\/evil.invalid\share\x.png",
    r"/\evil.invalid\share\x.png",
    r"\\?\UNC\evil.invalid\share\x.png",
    r"\\.\UNC\evil.invalid\share\x.png",
    r"\??\UNC\evil.invalid\share\x.png",
    "/??/UNC/evil.invalid/share/x.png",
    r"\\evil.invalid@80\share\x.css",
    r"\\evil.invalid\share\x.webp",
)


class Watched:
    """Records every path that Python looks at, opens or works out, as text."""

    MODULES = (
        (os, ("stat", "lstat", "listdir", "scandir", "open", "readlink")),
        (os.path, ("realpath", "exists", "isfile", "isdir", "lexists")),
        (builtins, ("open",)),
        (io, ("open",)),
        (Path, ("resolve", "stat", "lstat", "exists", "is_file", "is_dir", "open", "read_bytes", "iterdir")),
    )

    def __enter__(self):
        self.seen, self.changes = [], []
        for owner, names in self.MODULES:
            for name in names:
                if hasattr(owner, name):
                    self.changes.append(patch.object(owner, name, self._watch(getattr(owner, name))))
                    self.changes[-1].start()
        return self

    def __exit__(self, *_):
        for change in reversed(self.changes):
            change.stop()

    def _watch(self, real):
        def watched(*given, **named):
            if given and isinstance(given[0], (str, bytes, os.PathLike)):
                self.seen.append(os.fsdecode(given[0]))
            return real(*given, **named)

        return watched

    @property
    def far(self):
        return [path for path in self.seen if HOST in path]


class ThisTestItself(unittest.TestCase):
    def test_it_sees_every_way_of_looking_at_a_file(self):
        """A recorder that misses one of them would pass whatever the app does."""
        name = "/nowhere/%s/x" % HOST
        for look in (
            lambda: Path(name).resolve(),
            lambda: Path(name).exists(),
            lambda: Path(name).is_file(),
            lambda: os.path.realpath(name),
            lambda: os.path.isfile(name),
            lambda: os.stat(name),
            lambda: open(name, "rb"),
            lambda: Path(name).read_bytes(),
            lambda: list(Path(name).iterdir()),
        ):
            with Watched() as watched:
                try:
                    look()
                except OSError:
                    pass
            self.assertTrue(watched.far)

    def test_the_old_way_is_caught(self):
        with Watched() as watched:
            (frontend.ROOT / NAMES[0]).resolve()
        self.assertTrue(watched.far)
        whole = PureWindowsPath(r"C:\Portsmith\frontend") / NAMES[0]
        self.assertEqual(whole.drive, r"\\evil.invalid\share", "on Windows this is another computer")


class PageFiles(unittest.TestCase):
    def test_an_address_is_never_a_path(self):
        for name in NAMES:
            for path in (name, "/" + name, "//" + name, "/__up/" + name, "/shared/" + name, "/examples/" + name):
                with self.subTest(path), Watched() as watched:
                    self.assertIsNone(frontend.read_asset(path))
                self.assertEqual(watched.far, [])

    def test_nothing_outside_the_pages_is_served(self):
        for path in (
            "/../web_api/server.py",
            "/shared/../../pyproject.toml",
            "/shared/../shared/ui.js",
            "/./shared/ui.js",
            "/shared//ui.js",
            "/shared/ui.js/",
            "/share/ui.js",
            "/shared./ui.js",
            "/shared /ui.js",
            "/Shared/ui.js",
            "/shared",
            "/shared/",
            "/..",
            "/.",
            "/C:/Windows/win.ini",
            "/C:x.png",
            "/shared\\ui.js",
            "/__up/..\\shared\\ui.js",
            "/shared/ui.js::$DATA",
            "/shared/ui.js.",
            "/shared/ui.js ",
            "/NUL.txt",
            "/CON.txt",
            "/a\0.png",
            "/__init__.py",
            "/examples/nothing.zip",
        ):
            with self.subTest(path):
                self.assertIsNone(frontend.read_asset(path))

    def test_every_public_file_is_still_served_as_it_is(self):
        """The same bytes as before, at its own address and at the shorter ones that pages use."""
        served = 0
        for file in sorted(frontend.ROOT.rglob("*")):
            name = file.relative_to(frontend.ROOT).as_posix()
            if not file.is_file() or not (
                file.suffix in frontend.PUBLIC_EXTENSIONS or name in frontend.EXAMPLE_DOWNLOADS
            ):
                continue
            addresses = ["/" + name]
            if name.startswith("look/"):
                addresses.append("/__up/" + name[len("look/") :])
            if name.count("/") == 1 and file.suffix in (".css", ".webp") and name.split("/")[0] in ("styles", "images"):
                addresses.append("/" + file.name)
            for address in addresses:
                with self.subTest(address):
                    found = frontend.read_asset(address)
                    self.assertIsNotNone(found)
                    self.assertEqual(found[0], file.read_bytes())
                    served += 1
        self.assertGreater(served, 100)

    @unittest.skipIf(os.name == "nt", "Windows does not let everyone make links")
    def test_a_link_that_leaves_the_pages_is_not_followed(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve() / "pages"
            (root / "shared").mkdir(parents=True)
            (root.parent / "private.txt").write_text("private", encoding="utf-8")
            (root / "shared" / "own.txt").write_text("own", encoding="utf-8")
            (root / "shared" / "link.txt").symlink_to(root.parent / "private.txt")
            (root / "up").symlink_to(root.parent)
            (root / "shared" / "code.py").write_text("code", encoding="utf-8")
            (root / "shared" / "code.txt").symlink_to(root / "shared" / "code.py")
            (root / "shared" / "folder.txt").mkdir()
            with patch.object(frontend, "ROOT", root):
                self.assertEqual(frontend.read_asset("/shared/own.txt")[0], b"own")
                self.assertIsNone(frontend.read_asset("/shared/link.txt"))
                self.assertIsNone(frontend.read_asset("/up/private.txt"))
                self.assertIsNone(frontend.read_asset("/shared/code.txt"), "what it leads to is not a public file")
                self.assertIsNone(frontend.read_asset("/shared/folder.txt"))


class NamesFromClang(unittest.TestCase):
    ROOTS = ("/tmp/mc-static-1", "/usr/lib/clang/21/include")

    def test_another_computers_name_is_refused_without_looking(self):
        roots = [Path(root) for root in self.ROOTS]
        for name in NAMES:
            for folder in (None, roots[0]):
                with self.subTest(name, folder=folder), Watched() as watched:
                    self.assertIsNone(reported_paths.reported(name, roots, folder))
                self.assertEqual(watched.far, [])

    def test_names_on_this_computer_work_as_before(self):
        with tempfile.TemporaryDirectory() as made:
            root = Path(made).resolve()
            (root / "src").mkdir()
            (root / "src" / "a.c").write_text("int a;\n", encoding="utf-8")
            whole = root / "src" / "a.c"
            self.assertEqual(reported_paths.reported(str(whole), [root]), whole)
            self.assertEqual(reported_paths.reported("src/a.c", [root], root), whole)
            self.assertEqual(reported_paths.reported(str(whole), [root], root), whole)
            self.assertEqual(reported_paths.reported(str(root / "src/../src/a.c"), [root]), whole)
            outside = reported_paths.reported(str(root.parent / "other.c"), [root])
            self.assertEqual(outside, (root.parent / "other.c").resolve(), "the caller decides about other folders")

    def test_windows_rules(self):
        """Some organisations keep a person's folders on a server. Clang's names there must still work."""
        home = r"\\server.example\home\me\AppData\Local\Temp\mc-static-1"
        for name, roots, far in (
            (home + r"\src\a.c", [home], False),
            (home.replace("\\", "/") + "/src/a.c", [home], False),
            (home.upper() + r"\SRC\A.C", [home], False),
            (home + r"\src\..\a.c", [home], False),
            (home, [home], False),
            (home + r"\..\other\a.c", [home], True),
            (home + r"-other\a.c", [home], True),
            (home + r"\src\a.c", [r"C:\Temp\mc-static-1"], True),
            (r"\\server.example\other\a.c", [home], True),
            (r"\\evil.invalid\share\a.c", [home], True),
            (r"C:\Temp\mc-static-1\a.c", [r"C:\Temp\mc-static-1"], False),
            (r"D:\somewhere\else.h", [r"C:\Temp\mc-static-1"], False),
            (r"src\a.c", [home], False),
            (r"\??\C:\x", [r"C:\Temp"], True),
        ):
            with self.subTest(name, roots=roots):
                self.assertEqual(reported_paths.far(name, roots, ntpath), far)
        for name in NAMES:
            for rules in (ntpath, posixpath):
                with self.subTest(name, rules=rules.__name__):
                    self.assertTrue(reported_paths.far(name, [home, r"C:\Temp", "/tmp/x"], rules))


# These ask an account tool, the internet or the computer's hardware, and none takes a file's name.
NOT_ASKED = {
    "/api/weather",
    "/api/connections",
    "/api/comparison-status",
    "/api/system-info",
}


@unittest.skipUnless(Server, "needs the app's installed packages: run `python3 install/mission_control.py test`")
class EveryWebAddress(unittest.TestCase):
    """The whole app, asked as a website can ask it: with a picture's request, so without an Origin."""

    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory()
        workspace = Path(cls.folder.name) / "workspace"
        workspace.mkdir()
        cls.server = Server(("127.0.0.1", 0), workspace, initialize=True)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        for _ in range(200):
            try:
                if cls.ask("/manifest.json") == 200:
                    return
            except OSError:
                pass
            time.sleep(0.05)
        raise RuntimeError("The temporary Portsmith did not start.")

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.thread.join(timeout=10)
        cls.folder.cleanup()

    @classmethod
    def ask(cls, address):
        connection = http.client.HTTPConnection("127.0.0.1", cls.server.server_address[1], timeout=30)
        try:
            connection.request("GET", address)
            reply = connection.getresponse()
            reply.read()
            return reply.status
        finally:
            connection.close()

    def test_a_page_address_is_never_a_path(self):
        for name in NAMES:
            for start in ("/", "/__up/", "/shared/"):
                address = start + urllib.parse.quote(name, safe="")
                with self.subTest(address), Watched() as watched:
                    status = self.ask(address)
                self.assertEqual((status, watched.far), (404, []))

    def test_the_address_is_read_as_it_was_sent(self):
        """`request.url` is built again from its parts: there, a "?" in a name starts the options."""
        asked = []
        with patch.object(reads, "read_asset", lambda path: asked.append(path)):
            for address, path in (("/a%3Fb=1&b=2", "/a?b=1&b=2"), ("/a%23b", "/a#b"), ("/%3F%3F%2FUNC", "/??/UNC")):
                with self.subTest(address):
                    self.assertEqual(self.ask(address), 404)
                    self.assertEqual(asked.pop(), path)
        self.assertEqual(self.ask("/api/events?project=a&project=b"), 400, "a value given twice is still refused")

    def test_no_value_in_an_address_is_ever_a_path(self):
        asked = 0
        for address, function in reads.PAGES:
            if address in NOT_ASKED:
                continue
            model = typing.get_type_hints(function)["asked"]
            fields = [name for name, field in model.model_fields.items() if "str" in str(field.annotation)]
            for name in NAMES[:3]:
                query = urllib.parse.urlencode({field: name for field in fields})
                with self.subTest(address, name=name), Watched() as watched:
                    self.ask(address + "?" + query)
                self.assertEqual(watched.far, [])
                asked += 1
        self.assertGreater(asked, 60)


if __name__ == "__main__":
    unittest.main()
