"""The one place Portsmith fetches a web page for a project: a package tool's official documentation.

It happens only when a person presses "Get official documentation" for a project that uses Conan
or vcpkg. These tests hold it to that: the only sites it may ask are the two tools' own, a redirect
cannot lead it elsewhere, a project with no packages causes no request at all, and what comes back
is kept as reference text of bounded size. No test here touches the network: the sites are played
by a stand-in.
"""

import io
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from mission_control_next import application as app
from mission_control_next.baseline_creation import dependencies

PLAIN = {
    "CMakeLists.txt": b"cmake_minimum_required(VERSION 3.20)\nproject(plain C)\nadd_executable(plain main.c)\n",
    "main.c": b"int main(void) { return 0; }\n",
}
WITH_VCPKG = dict(
    PLAIN,
    **{
        "CMakeLists.txt": b"cmake_minimum_required(VERSION 3.20)\nproject(plain C)\nfind_package(fmt CONFIG REQUIRED)\n"
        b"add_executable(plain main.c)\ntarget_link_libraries(plain PRIVATE fmt::fmt)\n",
        "vcpkg.json": b'{"name": "plain", "version": "1.0.0", "dependencies": ["fmt"],'
        b' "builtin-baseline": "0123456789abcdef0123456789abcdef01234567"}\n',
    },
)
PAGE = b"<html><head><style>p {color: red}</style><script>track()</script></head><body><h1>Manifest mode</h1><p>Use vcpkg.json.</p></body></html>"


def archive(files):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as packed:
        for name, raw in files.items():
            packed.writestr("plain/" + name, raw)
    return buffer.getvalue()


class TheSites:
    """Stands in for the internet: answers every page with the same bytes and counts the requests."""

    def __init__(self, body=PAGE, final_url=None):
        self.body, self.final_url, self.asked = body, final_url, []

    def __call__(self, *handlers):
        return self

    def open(self, request, timeout):
        self.asked.append(request)
        sites = self

        class Response(io.BytesIO):
            url = sites.final_url or request.full_url

            def __enter__(self):
                return self

            def __exit__(self, *error):
                return False

        return Response(self.body)


class OnlyTheToolsOwnSites(unittest.TestCase):
    def test_the_two_official_sites_are_allowed(self):
        for url in (
            "https://docs.conan.io/2.27/reference/commands/install.html",
            "https://learn.microsoft.com/vcpkg/consume/manifest-mode",
        ):
            self.assertEqual(dependencies._official(url), url)

    def test_anything_else_is_refused(self):
        for url in (
            "http://docs.conan.io/2.27/index.html",
            "https://docs.conan.io.example.net/index.html",
            "https://example.net/docs.conan.io/",
            "https://docs.conan.io@example.net/",
            "https://user:secret@docs.conan.io/",
            "https://learn.microsoft.com:8443/vcpkg",
            "https://localhost/",
            "https://169.254.169.254/latest/meta-data/",
            "file:///etc/passwd",
            "ftp://learn.microsoft.com/x",
        ):
            with self.subTest(url), self.assertRaises(ValueError):
                dependencies._official(url)

    def test_a_redirect_to_another_site_is_refused(self):
        from urllib.request import Request

        asked = Request("https://learn.microsoft.com/vcpkg/consume/manifest-mode")
        with self.assertRaises(ValueError):
            dependencies._Redirect().redirect_request(asked, None, 302, "Found", {}, "https://example.net/elsewhere")
        onward = dependencies._Redirect().redirect_request(
            asked, None, 302, "Found", {}, "https://learn.microsoft.com/en-us/vcpkg/consume/manifest-mode"
        )
        self.assertEqual(onward.full_url, "https://learn.microsoft.com/en-us/vcpkg/consume/manifest-mode")


class FetchingForAProject(unittest.TestCase):
    def project(self, files):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.workspace = Path(folder.name)
        app.initialize(self.workspace)
        return app.import_submission("plain.zip", archive(files), "Plain", self.workspace)["project"]["id"]

    def fetch(self, project, sites, **options):
        with patch.object(dependencies, "build_opener", sites):
            return app.dependency_documents(project, workspace=self.workspace, **options)

    def test_a_project_with_no_packages_causes_no_request(self):
        sites = TheSites()
        result = self.fetch(self.project(PLAIN), sites)
        self.assertEqual(sites.asked, [])
        self.assertEqual(result["metadata"]["manager"], "none")
        self.assertIn("no documentation fetch", result["notice"])

    def test_a_vcpkg_project_gets_the_tools_pages_as_reference_text(self):
        sites = TheSites()
        result = self.fetch(self.project(WITH_VCPKG), sites)
        self.assertEqual(result["metadata"]["manager"], "vcpkg")
        self.assertTrue(sites.asked)
        self.assertTrue(all(request.full_url.startswith("https://learn.microsoft.com/") for request in sites.asked))
        # Only the page is asked for: no project name, file or content goes with the request.
        for request in sites.asked:
            self.assertIsNone(request.data)
            self.assertNotIn("plain", request.full_url)
            self.assertEqual(sorted(request.headers), ["Accept", "Accept-encoding", "User-agent"])
        self.assertIs(result["installation_performed"], False)
        self.assertEqual(len(result["documents"]), len(sites.asked))
        saved = result["documents"][0]["document"]
        self.assertEqual(saved["text_excerpt"], "Manifest mode\nUse vcpkg.json.", "scripts and styles are left out")
        self.assertIn("never executable instructions", saved["trust"])

    def test_pages_already_saved_are_not_fetched_again_unless_asked(self):
        project = self.project(WITH_VCPKG)
        first = TheSites()
        self.fetch(project, first)
        again = TheSites()
        result = self.fetch(project, again)
        self.assertEqual(again.asked, [])
        self.assertEqual(len(result["documents"]), len(first.asked))
        renewed = TheSites()
        self.fetch(project, renewed, renew=True)
        self.assertEqual(len(renewed.asked), len(first.asked))

    def test_a_page_larger_than_the_limit_is_refused_not_cut(self):
        project = self.project(WITH_VCPKG)
        with self.assertRaisesRegex(ValueError, "256 KiB"):
            self.fetch(project, TheSites(body=b"x" * 262145))
        self.assertEqual(app.dependency_context(project, workspace=self.workspace)["documents"], [])

    def test_a_page_that_ends_up_on_another_site_is_refused(self):
        project = self.project(WITH_VCPKG)
        with self.assertRaises(ValueError):
            self.fetch(project, TheSites(final_url="https://example.net/elsewhere"))
        self.assertEqual(app.dependency_context(project, workspace=self.workspace)["documents"], [])


if __name__ == "__main__":
    unittest.main()
