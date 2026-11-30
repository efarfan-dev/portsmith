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
LONGEST_ALLOWED = 196
OVER_200_LINES_ALLOWED = 0


def functions():
    for path in sorted(SOURCE.rglob("*.py")):
        if any(part in str(path) for part in FROZEN):
            continue
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                yield node.end_lineno - node.lineno + 1, path.relative_to(ROOT), node.name


def always_sets(statements, name):
    """True when running these statements gives `name` a value on every path (errs toward False)."""

    def branch(block):
        return always_sets(block, name) or isinstance(block[-1], (ast.Raise, ast.Return))

    for statement in statements:
        if isinstance(statement, (ast.Assign, ast.AnnAssign, ast.AugAssign)):
            targets = statement.targets if isinstance(statement, ast.Assign) else [statement.target]
            if any(isinstance(n, ast.Name) and n.id == name for target in targets for n in ast.walk(target)):
                return True
        elif isinstance(statement, (ast.Import, ast.ImportFrom)):
            if any((alias.asname or alias.name).split(".")[0] == name for alias in statement.names):
                return True
        elif isinstance(statement, (ast.FunctionDef, ast.ClassDef)):
            if statement.name == name:
                return True
        elif isinstance(statement, ast.If):
            if statement.orelse and branch(statement.body) and branch(statement.orelse):
                return True
        elif isinstance(statement, ast.With):
            if always_sets(statement.body, name):
                return True
        elif isinstance(statement, ast.Try):
            # set in the try, and every except leaves the function instead of carrying on
            leaves = all(isinstance(handler.body[-1], (ast.Raise, ast.Return)) for handler in statement.handlers)
            if always_sets(statement.finalbody, name) or (always_sets(statement.body, name) and leaves):
                return True
    return False


class CodeShape(unittest.TestCase):
    def test_long_functions_only_get_shorter(self):
        lengths = sorted(functions(), reverse=True)
        longest = lengths[0]
        self.assertLessEqual(longest[0], LONGEST_ALLOWED, "%s in %s grew" % (longest[2], longest[1]))
        over = [(name, str(path), length) for length, path, name in lengths if length > 200]
        self.assertLessEqual(len(over), OVER_200_LINES_ALLOWED, over)

    def test_the_server_answers_each_address_from_a_short_function(self):
        for length, path, name in functions():
            if path.parent.name == "web_api" and path.name in ("server.py", "reads.py", "requests.py", "actions.py"):
                if name == "operations":  # the list of actions, one line each
                    continue
                with self.subTest(name):
                    self.assertLessEqual(length, 70)

    def test_no_helper_hands_back_a_value_it_may_never_have_set(self):
        """A helper that returns `x` must set `x` on every path, or receive it. Otherwise one rare
        path ends in an error nobody saw coming. Splitting long functions makes this easy to get wrong."""
        known = {("storage/project_store.py", "_report")}  # sets it in a try whose other path raises
        risky = []
        for path in sorted(SOURCE.rglob("*.py")):
            if any(part in str(path) for part in FROZEN):
                continue
            for function in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                if not isinstance(function, ast.FunctionDef) or not function.name.startswith("_"):
                    continue
                last = function.body[-1]
                if not isinstance(last, ast.Return) or last.value is None:
                    continue
                handed_in = {a.arg for a in function.args.args + function.args.kwonlyargs + function.args.posonlyargs}
                set_somewhere = {
                    n.id for n in ast.walk(function) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)
                }
                values = last.value.elts if isinstance(last.value, ast.Tuple) else [last.value]
                for value in values:
                    if not isinstance(value, ast.Name) or value.id in handed_in or value.id not in set_somewhere:
                        continue
                    if not always_sets(function.body[:-1], value.id):
                        risky.append((path.relative_to(SOURCE).as_posix(), function.name))
        self.assertEqual(sorted(set(risky) - known), [])

    @unittest.skipUnless(shutil.which("ruff"), "needs ruff:  pip install ruff")
    def test_the_mistake_finder_is_clean(self):
        found = subprocess.run(["ruff", "check", "--quiet", "."], cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(found.returncode, 0, found.stdout[-2000:])

    @unittest.skipUnless(shutil.which("mypy"), "needs mypy:  pip install mypy")
    def test_the_typed_files_agree_with_their_own_type_hints(self):
        """The server, service and Codex session files state what every function takes and returns.

        The list of files is in pyproject.toml. It only grows.

        Checked as each system we run on reads the code, not only the one the self-tests are on: two
        mistakes that only a Linux reading shows once passed every check on a Mac and failed on GitHub.
        """
        for system in ("linux", "darwin"):
            with self.subTest(system=system):
                found = subprocess.run(["mypy", "--platform", system], cwd=ROOT, capture_output=True, text=True)
                self.assertEqual(found.returncode, 0, found.stdout[-2000:])

    @unittest.skipUnless(shutil.which("black"), "needs black:  pip install black")
    def test_every_file_has_the_one_layout(self):
        found = subprocess.run(["black", "--check", "--quiet", "."], cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(found.returncode, 0, found.stderr[-2000:])


if __name__ == "__main__":
    unittest.main()
