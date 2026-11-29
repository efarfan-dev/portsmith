"""Check that existing Python files differ from a Git revision only in documentation."""

import argparse
import ast
from pathlib import Path
import subprocess


ROOT = Path(__file__).resolve().parents[1]
CHECKER = Path(__file__).resolve().relative_to(ROOT).as_posix()


class Documentation(ast.NodeTransformer):
    """Discard docstrings and ignore the source positions of type ignore comments."""

    def visit_Module(self, node):
        if ast.get_docstring(node, clean=False) is not None:
            node.body.pop(0)
        return self.generic_visit(node)

    visit_ClassDef = visit_FunctionDef = visit_AsyncFunctionDef = visit_Module

    def visit_TypeIgnore(self, node):
        node.lineno = 0
        return node


def signature(source, filename):
    """Represent executable syntax and type comments without documentation or positions."""
    tree = ast.parse(source, filename=filename, type_comments=True)
    return ast.dump(Documentation().visit(tree), include_attributes=False)


def git(*arguments):
    """Read Git metadata or file contents without changing the worktree."""
    return subprocess.check_output(["git", *arguments], cwd=ROOT)


def python_paths(raw):
    """Return the Python paths in a null-delimited Git listing."""
    return {path for path in raw.decode("utf-8").split("\0") if path.endswith(".py")}


def main():
    """Check the worktree against the given Git revision and report every difference."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--before", default="main", help="Git revision to compare with")
    before = git("rev-parse", "--verify", parser.parse_args().before + "^{commit}").decode().strip()
    old = python_paths(git("ls-tree", "-rz", "--name-only", before))
    current = python_paths(git("ls-files", "-z", "--cached", "--others", "--exclude-standard"))
    problems = [f"{path}: added" for path in sorted(current - old - {CHECKER})]
    problems.extend(f"{path}: removed" for path in sorted(old - current))
    for path in sorted(old & current):
        try:
            baseline = signature(git("show", f"{before}:{path}"), path)
            after = signature((ROOT / path).read_bytes(), path)
            if after != baseline:
                problems.append(f"{path}: syntax tree changed")
        except (SyntaxError, OSError) as error:
            problems.append(f"{path}: {error}")
    if problems:
        print("\n".join(problems))
        return 1
    print(f"{len(old)} Python syntax trees match {before[:12]} after removing docstrings.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
