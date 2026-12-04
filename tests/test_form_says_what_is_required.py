"""The form a model fills in for a repair asks for at least one entry wherever the app refuses an empty list.

On 4 December 2026 we asked a model to repair Mustache for Linux ARM64, in a real check. Its answer listed no
assumptions. The instructions said "Explain every assumption", the form allowed an empty list, and the app
refuses one, so the whole answer was thrown away and the request was spent. A model is now told what is
required: the form says "at least one", and so do the instructions.

The rule that checks an answer is unchanged.
"""

import copy
import shutil
import unittest

import test_whole_check as whole

from mission_control_next.workflow.repairs import repair

# (where in the answer, the list) for each list the app refuses when it is empty.
REFUSED_EMPTY = (
    ((), "assumptions"),
    ((), "limitations"),
    (("comparison",), "preserved_assertions"),
    (("comparison",), "limitations"),
)
# Lists an answer may leave empty.
MAY_BE_EMPTY = (
    ((), "behavior_effects"),
    ((), "validation_plan"),
    ((), "questions"),
    (("inspection",), "existing_tests"),
)


def part(value, path, properties=False):
    for key in path:
        value = value["properties"][key] if properties else value[key]
    return value["properties"] if properties else value


@unittest.skipUnless(shutil.which("clang"), "needs the clang compiler")
class TheRepairForm(unittest.TestCase):
    # A stand-in check, started as test_whole_check starts one.
    setUp = whole.WholeCheck.setUp
    start_and_propose = whole.WholeCheck.start_and_propose

    def an_answer(self):
        """The context of a real request in a stand-in check, and a complete answer to it."""
        seen = []

        def respond(context):
            seen.append(context)
            return whole.the_real_fix(context)

        self.start_and_propose(whole.StandInModel(respond))
        context = seen[-1]
        reply = whole.the_real_fix(context)
        repair._proposal(context, copy.deepcopy(reply))  # complete as it is
        return context, reply

    def test_the_form_asks_for_at_least_one_entry_exactly_where_an_empty_list_is_refused(self):
        form = repair.schema()
        for path, key in REFUSED_EMPTY:
            self.assertEqual(part(form, path, properties=True)[key].get("minItems"), 1, key)
        for path, key in MAY_BE_EMPTY:
            self.assertNotIn("minItems", part(form, path, properties=True)[key], key)
        self.assertIn("list at least one", repair.INSTRUCTIONS)
        self.assertIn("at least one limitation", repair.INSTRUCTIONS)

    def test_the_app_refuses_those_lists_empty_and_accepts_the_others_empty(self):
        context, reply = self.an_answer()
        for path, key in REFUSED_EMPTY:
            with self.subTest(refused=key):
                changed = copy.deepcopy(reply)
                part(changed, path)[key] = []
                with self.assertRaisesRegex(ValueError, "bounded list of nonempty text"):
                    repair._proposal(context, changed)
        for path, key in MAY_BE_EMPTY:
            with self.subTest(accepted=key):
                changed = copy.deepcopy(reply)
                part(changed, path)[key] = []
                repair._proposal(context, changed)


if __name__ == "__main__":
    unittest.main()
