"""Portsmith's direct connection to Claude (an API key, no Claude Code), played against a stand-in.

standin_claude_api.py takes the place of Claude's web address. These tests check what Portsmith
sends (the key in the right place, no tools, the answer format), that a proper answer comes back
whole, and that anything else (a tool, another model, a cut-off or failed reply, a refused or
redirected request) is never taken as an answer and never sent a second time.
"""

import socket
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from standin_claude_api import ANSWER, StandInClaudeAPI

from mission_control_next.ai.claude import api as claude
from mission_control_next.ai.claude.api import ProviderError

MODEL = "claude-stand-in"
KEY = "stand-in-key-not-a-real-one"
CONNECTION = {"provider": "claude", "id": "stand-in-connection", "model": MODEL, "client": claude.CLIENT}
SCHEMA = {"type": "object"}


class ClaudeDirect(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)

    def stand_in(self, scenario="answers", **more):
        server = StandInClaudeAPI(scenario, **more)
        self.addCleanup(server.close)
        return server

    def ask(self, server, notes=None, journey=None, address=None):
        document = {"codex_connection": dict(CONNECTION), "context": {"model": MODEL, "reasoning_effort": "high"}}
        if journey:
            document["journey_id"] = journey

        def progress(state, **fields):
            if notes is not None:
                notes.append((state, fields))

        with (
            patch.object(claude, "API", address or server.address),
            patch.object(claude, "require", return_value=(dict(CONNECTION), KEY)),
        ):
            return claude.complete(
                Path(self.folder.name),
                document,
                instructions="Be exact.",
                response_schema=SCHEMA,
                prompt_version="repair-check",
                progress=progress,
            )

    # ----- what Portsmith sends -----

    def test_the_key_goes_in_the_place_the_service_reads_it(self):
        server = self.stand_in()
        self.ask(server)
        sent = server.requests[0]
        headers = {name.lower(): value for name, value in sent["headers"].items()}
        self.assertEqual(sent["path"], "/v1/messages")
        self.assertEqual(headers["x-api-key"], KEY)
        self.assertNotIn("authorization", headers, "a key sent as a sign-in token is refused by the real service")
        self.assertEqual(headers["anthropic-version"], claude.VERSION)

    def test_the_request_carries_no_tools_and_asks_for_the_answer_format(self):
        server = self.stand_in()
        self.ask(server)
        body = server.requests[0]["body"]
        self.assertNotIn("tools", body)
        self.assertNotIn("mcp_servers", body)
        self.assertEqual((body["model"], body["stream"], body["system"]), (MODEL, True, "Be exact."))
        self.assertEqual(body["output_config"], {"format": {"type": "json_schema", "schema": SCHEMA}, "effort": "high"})
        self.assertEqual(len(body["messages"]), 1)

    # ----- a proper answer -----

    def test_a_complete_answer_comes_back_whole_with_what_was_used(self):
        reply, used = self.ask(self.stand_in())
        self.assertEqual(reply, ANSWER)
        self.assertEqual((used["requested_model"], used["reported_model"]), (MODEL, MODEL))
        self.assertEqual(used["usage"], {"input_tokens": 120, "output_tokens": 30})
        self.assertTrue(used["usage_complete"])
        self.assertEqual(used["tools"], "disabled")

    def test_thinking_before_the_answer_is_allowed_and_left_out_of_it(self):
        reply, used = self.ask(self.stand_in("thinks_first"))
        self.assertEqual(reply, ANSWER)
        self.assertNotIn("thinking", used["raw_events"])

    def test_the_services_own_request_number_is_noted_for_a_check(self):
        notes = []
        self.ask(self.stand_in(), notes=notes, journey="a" * 32)
        accepted = [fields for state, fields in notes if state == "Claude accepted the API request"]
        self.assertEqual(accepted, [{"provider_request_id": "req_stand_in_1"}])

    # ----- replies that must not count as an answer, and are never sent twice -----

    def refused(self, scenario, saying, state=None, **more):
        server = self.stand_in(scenario, **more)
        with self.assertRaises(ProviderError) as stopped:
            self.ask(server)
        self.assertIn(saying, str(stopped.exception))
        if state:
            self.assertEqual(stopped.exception.state, state)
        self.assertEqual(len(server.requests), 1, "the request was sent once and not repeated")

    def test_a_reply_that_used_a_tool_is_refused(self):
        self.refused("uses_a_tool", "unsupported content/tool block", "invalid_output")

    def test_an_answer_from_another_model_is_refused(self):
        self.refused("other_model", "different model")

    def test_a_reply_cut_off_part_way_is_not_an_answer(self):
        self.refused("cut_off", "closed before message_stop", "connection_lost")

    def test_a_reply_that_ran_out_of_room_is_not_an_answer(self):
        self.refused("runs_out", "stopped with max_tokens", "provider_incomplete")

    def test_a_reply_that_reports_its_own_failure_is_not_an_answer(self):
        self.refused("reports_an_error", "stream error", "failed")

    def test_a_reply_that_is_not_in_the_answer_format_is_refused(self):
        self.refused("not_json", "unreadable proposal JSON", "invalid_output")

    def test_an_oversized_reply_is_stopped(self):
        self.refused("too_much", "stream limit", "output_limit")

    def test_a_refused_key_is_said_plainly(self):
        self.refused("unauthorized", "reconnect your API account", "expired")

    def test_a_rate_limit_is_said_plainly(self):
        self.refused("rate_limited", "rate limit reached", "rate_limited")

    def test_a_service_fault_is_said_plainly(self):
        self.refused("broken", "HTTP 500", "unavailable")

    def test_the_key_never_follows_a_redirect_to_another_address(self):
        elsewhere = self.stand_in()
        self.refused("redirects", "HTTP 302", send_elsewhere=elsewhere.address + "/messages")
        self.assertEqual(elsewhere.requests, [], "nothing, and so no key, reached the other address")

    def test_an_unreachable_service_is_said_plainly(self):
        with socket.socket() as free:
            free.bind(("127.0.0.1", 0))
            nowhere = "http://127.0.0.1:%d/v1" % free.getsockname()[1]
        with self.assertRaises(ProviderError) as stopped:
            self.ask(None, address=nowhere)
        self.assertEqual(stopped.exception.state, "offline")
