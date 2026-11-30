"""Challenge the offline comparison using only retained stand-in evidence."""

import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from fastapi import Request

from memory_bench import create_fixture
from mission_control_next.web_api import reads as api_reads
from mission_control_next import application as app
from mission_control_next.web_api.requests import ById
from mission_control_next.storage import database
from mission_control_next.workflow.guided import journey
from saved_runs_compare import PLATFORMS, key
from test_clang_analysis import AnalysisFixture


REPOSITORY = Path(__file__).resolve().parents[1]
SOURCE = REPOSITORY / "src"
TOOL = REPOSITORY / "tests/saved_runs_compare.py"
PLANNER = Path("mission_control_next/baseline_creation/planner.py")
WARNING = (
    '    missing, warnings = [], ["Static configuration is a proposal until the remote compiler and tests confirm it."]'
)


class SavedRunsCompare(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        scratch = tempfile.TemporaryDirectory()
        cls.addClassCleanup(scratch.cleanup)
        cls.folder = Path(scratch.name)
        cls.workspace = cls.folder / "archive"
        cls.workspace.mkdir()
        cls.fixture = create_fixture(cls.workspace)
        cls.pdf = app.generate_report(cls.fixture.project, cls.fixture.revision, cls.workspace)
        cls.value = journey.status(cls.workspace, cls.fixture.run)
        cls.other = cls.folder / "second-archive"
        cls.second_project = app.import_submission("small.cpp", b"int main() { return 0; }", "Small", cls.other)
        cls.instance = database.inspect_database(cls.workspace)["instance_id"]
        cls.second_instance = database.inspect_database(cls.other)["instance_id"]

    def run_tool(self, *args, exit_code=0):
        result = subprocess.run(
            [sys.executable, "-I", "-B", str(TOOL), *map(str, args)],
            capture_output=True,
            text=True,
            timeout=60,
        )
        self.assertEqual(result.returncode, exit_code, result.stdout + result.stderr)
        return result

    def record(self, label, *, source=SOURCE, workspaces=None):
        output = self.folder / (label + ".json")
        self.run_tool("record", "--source", source, "--out", output, *(workspaces or (self.workspace, self.other)))
        return output

    def project_entry(self, *parts):
        return key("workspace", self.instance, "project", self.fixture.project, *parts)

    def mutate_source(self, label, file, old, new):
        source = self.folder / label / "src"
        shutil.copytree(SOURCE, source, ignore=shutil.ignore_patterns("__pycache__"))
        path = source / file
        text = path.read_text(encoding="utf-8")
        self.assertEqual(text.count(old), 1)
        path.write_text(text.replace(old, new), encoding="utf-8")
        return source

    def test_equal_runs_are_byte_identical_and_the_inputs_are_preserved(self):
        def files():
            return {
                (workspace.name, path.relative_to(workspace)): (path.stat().st_mtime_ns, path.read_bytes())
                for workspace in (self.workspace, self.other)
                for path in workspace.rglob("*")
                if path.is_file()
            }

        original = files()
        before = self.record("identical-before")
        after = self.record("identical-after", workspaces=(self.other, self.workspace))
        self.assertEqual(before.read_bytes(), after.read_bytes())
        self.assertEqual(self.run_tool("compare", before, after).stdout, "")
        self.assertEqual(files(), original)

        entries = json.loads(before.read_bytes())["entries"]
        run = self.fixture.run
        self.assertTrue(self.value["analyses"])
        page = api_reads.run(self.workspace, ById(id=run), Request({"type": "http", "headers": []}))
        self.assertEqual(
            entries[self.project_entry("run", run, "status")],
            {"sha256": hashlib.sha256(page.body).hexdigest()},
        )
        for analysis in self.value["analyses"]:
            self.assertIn(self.project_entry("run", run, "journey-analysis", analysis["record_id"]), entries)
        self.assertIn(self.project_entry("pdf", self.pdf["export_id"]), entries)
        self.assertTrue(any(entry.startswith(self.project_entry("run", run, "pdf") + "/") for entry in entries))
        for platform in PLATFORMS:
            self.assertIn(self.project_entry("plan", platform), entries)
        second = key("workspace", self.second_instance, "project", self.second_project["project"]["id"])
        self.assertIn(second + "/" + key("upload", self.second_project["upload"]["id"]), entries)
        self.assertTrue(all("error" not in entry for entry in entries.values()), entries)

    def test_a_one_line_plan_fault_changes_only_that_project_and_platform(self):
        mutant = self.mutate_source(
            "plan-fault",
            PLANNER,
            WARNING,
            WARNING + f'; warnings.extend(["Planted plan fault"] if project == {self.fixture.project!r}'
            ' and platform == "macos-arm64" else [])',
        )
        before = self.record("clean-plan")
        after = self.record("broken-plan", source=mutant)
        reported = self.run_tool("compare", before, after, exit_code=1)
        self.assertEqual(reported.stdout, f'changed {self.project_entry("plan", "macos-arm64")}\n')

    def test_pdf_text_is_rendered_again_and_paragraph_order_matters(self):
        mutant = self.mutate_source(
            "pdf-fault",
            Path("mission_control_next/reports/pdf.py"),
            '    heading("Next action")\n    p(data["next_action"])',
            '    p(data["next_action"])\n    heading("Next action")',
        )
        before = self.record("clean-pdf")
        after = self.record("broken-pdf", source=mutant)
        self.assertEqual(
            self.run_tool("compare", before, after, exit_code=1).stdout,
            f'changed {self.project_entry("pdf", self.pdf["export_id"])}\n',
        )

    def test_failed_run_pdf_is_rebuilt_after_the_run_advances(self):
        pdf = next(
            record
            for record in journey.history(self.workspace, self.value["root"])
            if record["kind"] == "journey-artifact" and record["document"]["kind"] == "pdf"
        )
        self.assertEqual(self.value["state"]["stage"], "changes")
        mutant = self.mutate_source(
            "guided-pdf-fault",
            Path("mission_control_next/reports/journey_report.py"),
            '    p("Portsmith · " + view["project"]["name"], heading)',
            '    p("Planted report fault · " + view["project"]["name"], heading)',
        )
        before = self.record("clean-guided-pdf")
        after = self.record("broken-guided-pdf", source=mutant)
        entry = self.project_entry("run", self.fixture.run, "pdf", pdf["id"])
        self.assertEqual(self.run_tool("compare", before, after, exit_code=1).stdout, f"changed {entry}\n")

    def test_missing_pdf_becomes_a_record_error_without_losing_other_entries(self):
        broken = self.folder / "missing-pdf"
        shutil.copytree(self.workspace, broken)
        with database.database_connection(database.database_path(broken)) as connection, connection:
            connection.execute("DROP TRIGGER blobs_no_delete")
            connection.execute("DELETE FROM blobs WHERE sha256=?", (self.pdf["sha256"],))
        before = self.record("intact-blob")
        after = self.record("lost-blob", workspaces=(broken, self.other))
        entry = self.project_entry("pdf", self.pdf["export_id"])
        data = json.loads(after.read_bytes())["entries"]
        self.assertIn("missing", data[entry]["error"]["message"])
        self.assertEqual(self.run_tool("compare", before, after, exit_code=1).stdout, f"changed {entry}\n")

    def test_network_attempt_is_refused_in_the_selected_source_process(self):
        mutant = self.mutate_source(
            "network-fault",
            PLANNER,
            WARNING,
            WARNING + f'; __import__("socket").socket() if project == {self.fixture.project!r}'
            ' and platform == "windows-x64" else None',
        )
        output = self.record("blocked-network", source=mutant)
        entries = json.loads(output.read_bytes())["entries"]
        self.assertEqual(
            entries[self.project_entry("plan", "windows-x64")]["error"],
            {"type": "OfflineError", "message": "Saved-run comparisons are offline. Refused socket.__new__."},
        )
        self.assertIn("sha256", entries[self.project_entry("plan", "linux-arm64")])

    def test_output_inside_a_workspace_is_refused_before_it_can_be_written(self):
        out = self.workspace / "trample.json"
        response = self.run_tool("record", "--source", SOURCE, "--out", out, self.workspace, exit_code=2)
        self.assertIn("outside the source tree and all input workspaces", response.stderr)
        self.assertFalse(out.exists())

    def test_corrupt_analysis_does_not_disappear_from_the_inventory(self):
        broken = self.folder / "bad-analysis"
        shutil.copytree(self.workspace, broken)
        identifier = self.value["analyses"][0]["record_id"]
        with database.database_connection(database.database_path(broken)) as connection, connection:
            connection.execute("DROP TRIGGER baseline_records_no_update")
            connection.execute("UPDATE baseline_records SET document_json='{' WHERE id=?", (identifier,))
        output = self.record("broken-analysis", workspaces=(broken,))
        entries = json.loads(output.read_bytes())["entries"]
        self.assertIn("error", entries[self.project_entry("run", self.fixture.run, "journey-analysis", identifier)])
        self.assertIn("sha256", entries[self.project_entry("plan", "windows-x64")])

    def test_the_older_analysis_is_reopened_with_its_retained_result(self):
        fixture = AnalysisFixture(self.addCleanup)
        fixture.run_on_stand_in(fixture.baseline)
        plan = fixture.prepare()
        saved = fixture.run_on_stand_in(plan)
        output = self.record("older-analysis", workspaces=(fixture.workspace,))
        instance = database.inspect_database(fixture.workspace)["instance_id"]
        prefix = key("workspace", instance, "project", fixture.project)
        entries = json.loads(output.read_bytes())["entries"]
        for kind, identifier in (("analysis-plan", plan["id"]), ("analysis-result", saved["result"]["id"])):
            self.assertEqual(set(entries[prefix + "/" + key(kind, identifier)]), {"sha256"})
