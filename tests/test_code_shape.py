"""The shape of the Python code itself: layout, well-known mistakes, and function length.

These do not test behaviour. They keep the code readable for the next person: one layout, no
names that are never used, and long functions that only ever get shorter.
"""

import ast
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "src" / "mission_control_next"
# Text that is used as data and so is never reformatted (see pyproject.toml).
FROZEN = ("worker_template", "capture_kit.py", "portable_format.py")

# Long functions are being split up. These two numbers may only go down.
LONGEST_ALLOWED = 458
OVER_200_LINES_ALLOWED = 11


def functions():
    for path in sorted(SOURCE.rglob("*.py")):
        if any(part in str(path) for part in FROZEN):
            continue
        for node in ast.walk(ast.parse(path.read_text())):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                yield node.end_lineno - node.lineno + 1, path.relative_to(ROOT), node.name


class CodeShape(unittest.TestCase):
    def test_long_functions_only_get_shorter(self):
        lengths = sorted(functions(), reverse=True)
        longest = lengths[0]
        self.assertLessEqual(longest[0], LONGEST_ALLOWED, "%s in %s grew" % (longest[2], longest[1]))
        over = [(name, str(path), length) for length, path, name in lengths if length > 200]
        self.assertLessEqual(len(over), OVER_200_LINES_ALLOWED, over)

    def test_the_server_answers_each_address_from_a_short_function(self):
        for length, path, name in functions():
            if path.name in ("api.py", "api_reads.py", "api_requests.py", "api_actions.py"):
                if name == "operations":  # the list of actions, one line each
                    continue
                with self.subTest(name):
                    self.assertLessEqual(length, 70)

    @unittest.skipUnless(shutil.which("ruff"), "needs ruff:  pip install ruff")
    def test_the_mistake_finder_is_clean(self):
        found = subprocess.run(["ruff", "check", "--quiet", "."], cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(found.returncode, 0, found.stdout[-2000:])

    @unittest.skipUnless(shutil.which("black"), "needs black:  pip install black")
    def test_every_file_has_the_one_layout(self):
        found = subprocess.run(["black", "--check", "--quiet", "."], cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(found.returncode, 0, found.stderr[-2000:])


if __name__ == "__main__":
    unittest.main()
