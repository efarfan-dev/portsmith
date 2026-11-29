"""Portsmith's live session with the Codex program, played against a stand-in.

Portsmith starts Codex as a program and exchanges one JSON message per line with it. The model
gets one turn, read-only, with no tools. These tests start standin_codex.py in Codex's place and
check both that a proper answer comes back whole and that every way a session can go wrong is
reported as that, never as an answer.
"""

import json
import sys
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from mission_control_next.ai.codex.repair_session import DeliveryError, complete

STAND_IN = Path(__file__).with_name("standin_codex.py")
QUESTION = b'{"task": "explain"}'
SCHEMA = {"type": "object"}


class CodexSession(unittest.TestCase):
    def ask(self, scenario, cancel=None, notes=None):
        argv = [sys.executable, str(STAND_IN), scenario]

        def progress(state, **fields):
            if notes is not None:
                notes.append((state, fields))

        return complete(
            argv, None, Path(__file__).parent, "stand-in-model", "Be exact.", SCHEMA, QUESTION, cancel, progress
        )

    def refused(self, scenario, state, saying, cancel=None):
        with self.assertRaises(DeliveryError) as stopped:
            self.ask(scenario, cancel=cancel)
        self.assertEqual(stopped.exception.state, state)
        self.assertIn(saying, str(stopped.exception))

    # ----- a proper answer -----

    def test_a_complete_answer_comes_back_whole_with_what_was_used(self):
        notes = []
        reply, used = self.ask("answers", notes=notes)
        self.assertEqual(reply, {"decision": "patch", "explanation": "Stand-in answer.", "edits": []})
        self.assertEqual(json.loads(used["raw_reply"]), reply, "the exact text Codex sent is kept")
        self.assertEqual((used["requested_model"], used["reported_model"]), ("stand-in-model", "stand-in-model"))
        self.assertEqual((used["thread_id"], used["turn_id"]), ("thread-1", "turn-1"))
        self.assertEqual(used["usage"], {"inputTokens": 120, "outputTokens": 30})
        said = [state for state, _ in notes]
        self.assertEqual(said, ["Codex session started", "Codex turn acknowledged", "Codex turn completed"])

    def test_the_model_codex_actually_used_is_reported_when_it_switches(self):
        _, used = self.ask("reroutes")
        self.assertEqual((used["requested_model"], used["reported_model"]), ("stand-in-model", "stand-in-fallback"))

    def test_an_answer_still_counts_when_the_billing_question_goes_unanswered(self):
        reply, used = self.ask("no_billing_answer")
        self.assertEqual(reply["decision"], "patch")
        self.assertIsNone(used["estimated_credits_micros"])

    # ----- sessions that must not produce an answer -----

    def test_a_model_that_tries_to_use_a_tool_is_stopped(self):
        self.refused("uses_a_tool", "unexpected_tool", "outside the reviewed text-only policy")

    def test_a_refusal_from_codex_is_reported_in_its_own_words(self):
        self.refused("refuses", "provider_error", "this account may not use that model")

    def test_a_turn_that_fails_is_not_an_answer(self):
        self.refused("turn_fails", "provider_incomplete", "the model stopped early")

    def test_an_answer_cut_off_part_way_is_not_an_answer(self):
        self.refused("cut_off_answer", "invalid_output", "incomplete JSON")

    def test_codex_hanging_up_before_it_finishes_is_not_an_answer(self):
        self.refused("hangs_up", "connection_lost", "closed its protocol stream")

    def test_a_codex_that_goes_silent_is_asked_once_and_then_given_up_on(self):
        """After 30 quiet seconds Portsmith asks Codex if it is still there, and stops if that is ignored too.

        The clock is sped up here: every look at it moves it 12 seconds on.
        """
        ticks = iter(range(0, 10**6, 12))
        notes = []
        with patch("mission_control_next.ai.codex.repair_session.time.monotonic", side_effect=lambda: next(ticks)):
            with self.assertRaises(DeliveryError) as stopped:
                self.ask("never_answers", notes=notes)
        self.assertEqual(stopped.exception.state, "status_unavailable")
        self.assertIn("Checking the current Codex session", [state for state, _ in notes])

    def test_a_person_can_cancel_while_codex_is_still_thinking(self):
        cancel = threading.Event()
        threading.Timer(0.6, cancel.set).start()
        self.refused("never_answers", "canceled", "canceled", cancel=cancel)


if __name__ == "__main__":
    unittest.main()
