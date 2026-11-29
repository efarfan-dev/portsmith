"""Portsmith's session with Claude Code, played against a stand-in.

Portsmith starts Claude Code with every tool switched off, gives it one turn, and reads its
answer from a stream of events. These tests put standin_claude.py in Claude Code's place and
check that a proper answer comes back whole, and that anything outside the agreed limits (a
tool, another model, a failed or garbled run) is refused instead of being taken as an answer.
"""

import json
import os
import stat
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from mission_control_next.ai.claude import cli as claude_code
from mission_control_next.ai.claude.api import ProviderError

STAND_IN = Path(__file__).with_name("standin_claude.py")
MODEL = "claude-stand-in"
CONNECTION = {"provider": "claude", "id": "stand-in-connection", "model": MODEL}
SCHEMA = {"type": "object"}


@unittest.skipUnless(os.name == "posix", "the stand-in is started through a small shell script")
class ClaudeSession(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)

    def program(self, scenario):
        """A file Portsmith can start as if it were Claude Code, playing one scenario."""
        script = Path(self.folder.name) / ("claude-" + scenario)
        script.write_text('#!/bin/sh\nexec "%s" "%s" %s "$@"\n' % (sys.executable, STAND_IN, scenario))
        script.chmod(script.stat().st_mode | stat.S_IXUSR)
        return str(script)

    def ask(self, scenario, notes=None, journey=None):
        selected = {
            "claude": {"executable_path": self.program(scenario), "config_dir": None, "client_version": "stand-in"}
        }
        document = {"codex_connection": dict(CONNECTION), "context": {"model": MODEL, "reasoning_effort": "high"}}
        if journey:
            document["journey_id"] = journey

        def progress(state, **fields):
            if notes is not None:
                notes.append((state, fields))

        with (
            patch.object(claude_code.settings, "load", return_value=selected),
            patch("mission_control_next.ai.claude.api.binding", return_value=dict(CONNECTION)),
        ):
            return claude_code.complete(
                Path(self.folder.name),
                document,
                instructions="Be exact.",
                response_schema=SCHEMA,
                prompt_version="repair-check",
                progress=progress,
            )

    # ----- a proper answer -----

    def test_a_complete_answer_comes_back_whole_with_what_was_used(self):
        reply, used = self.ask("answers")
        self.assertEqual(reply, {"decision": "patch", "explanation": "Stand-in answer.", "edits": []})
        self.assertEqual(json.loads(used["raw_reply"]), reply, "the exact text Claude sent is kept")
        self.assertEqual((used["requested_model"], used["reported_model"]), (MODEL, MODEL))
        self.assertEqual(used["usage"], {"input_tokens": 120, "output_tokens": 30})
        self.assertTrue(used["usage_complete"])
        self.assertEqual(used["estimated_cost_usd"], 0.0123)

    def test_claude_is_started_with_tools_off_one_turn_and_a_spending_cap(self):
        _, used = self.ask("answers")
        started_with = used["invocation"]["argv"]
        self.assertEqual(started_with[started_with.index("--tools") + 1], "", "no tools at all")
        self.assertEqual(started_with[started_with.index("--max-turns") + 1], "1")
        self.assertEqual(started_with[started_with.index("--max-budget-usd") + 1], "1")
        self.assertEqual(started_with[started_with.index("--mcp-config") + 1], '{"mcpServers":{}}')
        self.assertEqual(used["tools"], "disabled")

    def test_an_answer_wrapped_in_a_code_fence_is_still_read(self):
        reply, _ = self.ask("fenced")
        self.assertEqual(reply["decision"], "patch")

    def test_an_answer_with_a_sentence_around_it_is_still_read(self):
        # A real revise request came back unreadable: Claude answers the reviewer first.
        for scenario in ("talks_first", "talks_first_no_fence"):
            reply, used = self.ask(scenario)
            self.assertEqual(reply, {"decision": "patch", "explanation": "Stand-in answer.", "edits": []})
            self.assertEqual(json.loads(used["raw_reply"]), reply, "only the answer itself is kept, not the chat")

    def test_progress_is_reported_while_a_check_is_running(self):
        notes = []
        self.ask("answers", notes=notes, journey="a" * 32)
        said = [state for state, _ in notes]
        self.assertIn("Claude Code reported message usage", said)
        self.assertIn("Claude Code reported request billing", said)

    # ----- runs that must not produce an answer -----

    def refused(self, scenario, saying, kind=ValueError):
        with self.assertRaises(kind) as stopped:
            self.ask(scenario)
        self.assertIn(saying, str(stopped.exception))

    def test_a_reply_that_used_a_tool_is_refused(self):
        self.refused("uses_a_tool", "outside the selected model and tool scope")

    def test_a_session_that_reports_tools_switched_on_is_refused(self):
        self.refused("tools_enabled", "different model or enabled tools")

    def test_an_answer_from_another_model_is_refused(self):
        self.refused("other_model", "different model or enabled tools")

    def test_claude_stopping_with_an_error_is_not_an_answer(self):
        self.refused("stops", "Claude Code stopped (exit 1")

    def test_a_run_that_reports_its_own_failure_is_not_an_answer(self):
        self.refused("reports_an_error", "did not finish the reviewed request")

    def test_an_answer_cut_off_part_way_is_not_an_answer(self):
        self.refused("cut_off", "returned invalid JSON", kind=ProviderError)

    def test_two_answers_in_one_reply_are_not_an_answer(self):
        self.refused("two_answers", "returned invalid JSON", kind=ProviderError)

    def test_a_reply_with_no_answer_in_it_is_not_an_answer(self):
        self.refused("only_talks", "returned invalid JSON at character 0 of 29", kind=ProviderError)

    def test_an_empty_reply_is_named_as_empty(self):
        self.refused("says_nothing", "returned an empty answer", kind=ProviderError)

    def test_output_that_is_not_a_stream_of_events_is_refused(self):
        with self.assertRaises(ValueError):
            self.ask("garbage")


if __name__ == "__main__":
    unittest.main()
