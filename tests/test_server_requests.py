"""What the local server answers, and what it refuses.

Portsmith's server listens only on this computer, but any website open in the browser can still
try to talk to it. These tests start a real server on a spare port, with an empty temporary
workspace, and send it the requests a hostile page or a broken link would send.
"""

import json
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

try:
    from mission_control_next.web_api.server import Server
except ImportError:  # FastAPI and Uvicorn come with `install/mission_control.py install`
    Server = None

from mission_control_next import application as app

EXAMPLES = Path(__file__).resolve().parents[1] / "src/mission_control_next/frontend/examples"


@unittest.skipUnless(Server, "needs the app's installed packages: run `python3 install/mission_control.py test`")
class ServerRequests(unittest.TestCase):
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
        imported = app.import_submission(
            "thermal-drift-cpp.zip", (EXAMPLES / "thermal-drift-cpp.zip").read_bytes(), None, workspace, draft=True
        )
        cls.project = imported["project"]["id"]
        cls.source_file = imported["inspection"]["files"][0]["path"]
        cls.run_id = app.start_journey(cls.project, "unknown", "linux-arm64", "", "codex", None, None, workspace)[
            "root"
        ]["id"]

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.thread.join(timeout=5)
        cls.folder.cleanup()

    def send(self, where, *, method="GET", headers=None, body=None, **query):
        url = self.address + where + ("?" + urllib.parse.urlencode(query) if query else "")
        request = urllib.request.Request(url, data=body, method=method, headers=headers or {})
        try:
            with urllib.request.urlopen(request, timeout=20) as response:
                return response.status, response.read(), response.headers
        except urllib.error.HTTPError as error:
            return error.code, error.read(), error.headers

    # ----- who may talk to the server -----

    def test_a_request_for_another_address_is_refused(self):
        self.assertEqual(self.send("/api/state", headers={"Host": "evil.example"})[0], 403)

    def test_a_request_from_another_website_is_refused(self):
        self.assertEqual(self.send("/api/state", headers={"Origin": "http://evil.example"})[0], 403)

    def test_an_action_without_this_sessions_key_is_refused(self):
        action = json.dumps({"operation": "save-project", "arguments": {"project": self.project}}).encode()
        json_type = {"Content-Type": "application/json"}
        self.assertEqual(self.send("/api/actions", method="POST", headers=json_type, body=action)[0], 403)
        wrong = dict(json_type, **{"X-Mission-Control-Session": "not-the-key"})
        self.assertEqual(self.send("/api/actions", method="POST", headers=wrong, body=action)[0], 403)
        right = dict(json_type, **{"X-Mission-Control-Session": self.server.session_token})
        self.assertEqual(self.send("/api/actions", method="POST", headers=right, body=action)[0], 200)

    def test_an_action_cannot_choose_another_storage_folder_or_an_unknown_operation(self):
        key = {"Content-Type": "application/json", "X-Mission-Control-Session": self.server.session_token}
        for payload in (
            {"operation": "journey-start", "arguments": {"workspace": "/tmp/elsewhere"}},
            {"operation": "__class__", "arguments": {}},
            {"operation": "journey-start", "arguments": ["not", "an", "object"]},
        ):
            with self.subTest(payload=payload):
                self.assertEqual(
                    self.send("/api/actions", method="POST", headers=key, body=json.dumps(payload).encode())[0], 400
                )

    # ----- what can be read -----

    def test_page_files_outside_the_app_cannot_be_read(self):
        for where in (
            "/../../../../etc/passwd",
            "/%2e%2e/%2e%2e/etc/passwd",
            "/styles/..%2f..%2fapi.py",
            "/__init__.py",
        ):
            with self.subTest(where):
                status, body, _ = self.send(where)
                self.assertEqual(status, 404)
                self.assertNotIn(b"root:", body)

    def test_source_files_outside_the_project_cannot_be_read(self):
        status, _, _ = self.send("/api/source", id=self.project, path=self.source_file)
        self.assertEqual(status, 200, "a real project file opens")
        for path in ("../../../../etc/passwd", "/etc/passwd", "..\\..\\etc\\passwd", "file:///etc/passwd"):
            with self.subTest(path):
                status, body, _ = self.send("/api/source", id=self.project, path=path)
                self.assertEqual(status, 400)
                self.assertNotIn(b"root:", body)

    def test_made_up_identifiers_are_refused_without_revealing_anything(self):
        for where, query in (
            ("/api/project", {"id": "' OR '1'='1"}),
            ("/api/journey", {"id": "0" * 32}),
            ("/api/export", {"id": "../../etc/passwd"}),
        ):
            with self.subTest(where):
                status, body, _ = self.send(where, **query)
                self.assertEqual(status, 404)
                for leak in (b"Traceback", b'File "', b"sqlite", b"/Users/", b"/home/"):
                    self.assertNotIn(leak, body)

    # ----- requests that do not fit are refused before any work is done -----

    def test_a_link_that_is_missing_a_value_or_says_it_twice_is_refused(self):
        for label, where, query in (
            ("no id", "/api/journey", ""),
            ("a blank id", "/api/journey", "id="),
            ("two ids", "/api/journey", "id=a&id=b"),
            ("half a pair", "/api/journey", "id"),
            ("a number that is not one", "/api/memory", "project=" + self.project + "&max_items=many"),
            ("half of a comparison", "/api/library", "comparison=x"),
        ):
            with self.subTest(label):
                status, body, _ = self.send(where + "?" + query)
                self.assertIn(status, (400, 404))
                answer = json.loads(body)
                self.assertEqual(set(answer), {"error", "message"}, "refusals keep the app's own shape")
                self.assertNotIn("validation error", answer["message"])
                self.assertNotIn("invalid literal", answer["message"])

    def test_an_action_whose_arguments_do_not_fit_never_reaches_its_operation(self):
        key = {"Content-Type": "application/json", "X-Mission-Control-Session": self.server.session_token}
        before = app.open_project(self.project, None, self.server.workspace)["project"]["name"]
        for label, arguments in (
            ("a missing argument", {"project": self.project}),
            ("an argument that does not exist", {"project": self.project, "name": "Changed", "extra": 1}),
            ("a number where text belongs", {"project": 5, "name": "Changed"}),
            ("a list where text belongs", {"project": self.project, "name": ["Changed"]}),
        ):
            with self.subTest(label):
                body = json.dumps({"operation": "rename-project", "arguments": arguments}).encode()
                status, answer, _ = self.send("/api/actions", method="POST", headers=key, body=body)
                self.assertEqual(status, 400)
                self.assertEqual(json.loads(answer)["error"], "RequestError")
        after = app.open_project(self.project, None, self.server.workspace)["project"]["name"]
        self.assertEqual(after, before, "a refused action changed nothing")

    def test_every_address_and_every_action_has_a_declared_shape(self):
        from mission_control_next.web_api import reads as api_reads, requests as api_requests
        from mission_control_next.web_api.actions import operations

        for address, function in api_reads.PAGES:
            with self.subTest(address):
                model = function.__annotations__["asked"]
                self.assertTrue(issubclass(model, api_requests.Asked))
        for name, function in operations().items():
            with self.subTest(name):
                model = api_requests._arguments_model(function)
                self.assertNotIn("workspace", model.model_fields, "a request can never choose the storage folder")

    # ----- translating a project before its check is no longer offered -----

    def test_the_source_can_no_longer_be_translated_before_a_check(self):
        """English is a reading view and a download option at the end; the check runs on the real code."""
        from mission_control_next.web_api.actions import operations
        from mission_control_next.startup.cli import _parser

        key = {"Content-Type": "application/json", "X-Mission-Control-Session": self.server.session_token}
        for gone in ("prepare-translation", "request-translation", "revise-translation"):
            with self.subTest(gone):
                self.assertNotIn(gone, operations())
                body = json.dumps({"operation": gone, "arguments": {"project": self.project}}).encode()
                self.assertEqual(self.send("/api/actions", method="POST", headers=key, body=body)[0], 400)
                with self.assertRaises(SystemExit):
                    _parser().parse_args([gone, self.project])
        # Translations accepted in the past can still be opened, and English reading copies still exist.
        self.assertIn("open-translation", operations())
        self.assertIn("english-source", operations())

    def test_the_pages_offer_english_as_a_view_and_at_download_only(self):
        pages = Path(__file__).resolve().parents[1] / "src/mission_control_next/frontend"
        older_screen = (pages / "source-workspace/workspace.html").read_text()
        self.assertNotIn("translation-prepare", older_screen)
        self.assertIn("no longer offered", older_screen)
        download = (pages / "shared/english-source.js").read_text()
        for wording in ("Original language", "In English", "after the checks"):
            self.assertIn(wording, download)
        reader = (pages / "workbench/source-reader.js").read_text()
        self.assertIn("Read in English", reader)
        self.assertNotIn("Files and ZIP", reader)
        older_download = (pages / "shared/api-client.js").read_text()
        self.assertNotIn(
            "exportLanguage", older_download, "the older screen's download no longer follows a switch elsewhere"
        )

    # ----- how it answers -----

    def test_errors_are_sentences_a_person_can_act_on(self):
        for where, query in (("/api/nothing-here", {}), ("/api/journey", {"id": "0" * 32}), ("/api/journey", {})):
            with self.subTest(where=where, query=query):
                message = json.loads(self.send(where, **query)[1])["message"]
                self.assertGreater(len(message.split()), 5)
                self.assertTrue(message.endswith("."))

    def test_every_answer_carries_the_safety_headers(self):
        for where in ("/", "/api/state", "/styles/style.css"):
            with self.subTest(where):
                headers = self.send(where)[2]
                self.assertIn("script-src 'self'", headers["Content-Security-Policy"])
                self.assertIn("frame-ancestors 'none'", headers["Content-Security-Policy"])
                self.assertEqual(headers["X-Content-Type-Options"], "nosniff")
                self.assertEqual(headers["Cache-Control"], "no-store")
                self.assertIsNone(headers["Access-Control-Allow-Origin"])

    def test_an_unchanged_run_is_not_sent_twice(self):
        status, body, headers = self.send("/api/journey", id=self.run_id)
        self.assertEqual(status, 200)
        mark = headers["ETag"]
        self.assertTrue(mark)
        again = self.send("/api/journey", id=self.run_id, headers={"If-None-Match": mark})
        self.assertEqual((again[0], again[1]), (304, b""))
        other = self.send("/api/journey", id=self.run_id, headers={"If-None-Match": '"something-else"'})
        self.assertEqual((other[0], other[1]), (200, body))


if __name__ == "__main__":
    unittest.main()
