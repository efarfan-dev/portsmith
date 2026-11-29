"""Regenerate the shipped picker ZIPs from editable demonstration projects."""

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "src"))
from mission_control_next.file_handling.archives import pack

EXAMPLES = ("shopping-total", "thermal-drift-cpp")
OUTPUT = ROOT / "src/mission_control_next/frontend/examples"
INPUTS = (
    "CMakeLists.txt",
    "README.md",
    "src/*.c",
    "src/*.h",
    "src/*.cpp",
    "src/*.hpp",
    "fixtures/*.cart",
    "fixtures/*.txt",
    "fixtures/*.pkt",
    "fixtures/*.cal",
    "tests/*.cmake",
    "tests/*.c.in",
    "tests/*.cpp.in",
    "tests/expected/*.txt",
)


def archive(name):
    """Package the named example's source files into an upload fixture."""
    source = ROOT / "examples" / name
    members = {}
    for pattern in INPUTS:
        for path in source.glob(pattern):
            if path.name.startswith(".") or not path.is_file():
                continue
            if path.resolve() != path:
                raise ValueError(f"Example input must be a local regular file: {path}")
            members[f"{name}/{path.relative_to(source).as_posix()}"] = path.read_bytes()
    return pack(members)


if __name__ == "__main__":
    for example in EXAMPLES:
        (OUTPUT / f"{example}.zip").write_bytes(archive(example))
