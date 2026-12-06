"""How two machines differ, as the local Clang states it. Nothing is built and no project is read.

Most portability bugs come from a handful of plain facts about a machine: whether a plain `char`
is signed, how many bytes a `long` or a `wchar_t` has, how precise a `long double` is. Clang
knows these for every target it can compile for, and says so in its predefined macros, with no
system headers installed. This module asks it, with an empty input, and puts the differences
between two platforms into sentences.

What this is not: a finding about any project. These are properties of the target machine as
this computer's Clang reports them; the Clang on a build machine can be a different version, and
the result carries the version that answered.
"""

import re
import shutil
import subprocess
from typing import Any, Optional

from mission_control_next.github import wire

SECONDS = 15
OUTPUT = 1048576  # predefined macros are a few tens of kilobytes; anything near this is not Clang's list

_SYSTEMS = {"linux": "Linux", "macos": "macOS", "windows": "Windows"}
_PROCESSORS = {"x86_64": "x64", "arm64": "ARM64", "riscv64": "RISC-V 64", "i686": "32-bit x86"}

# (key, what a person calls it, the macro that holds its size in bytes), most telling first.
_SIZES = (
    ("long", "`long`", "__SIZEOF_LONG__"),
    ("wchar_t", "`wchar_t`", "__SIZEOF_WCHAR_T__"),
    ("long_double", "`long double`", "__SIZEOF_LONG_DOUBLE__"),
    ("pointer", "a pointer", "__SIZEOF_POINTER__"),
    ("size_t", "`size_t`", "__SIZEOF_SIZE_T__"),
    ("int", "`int`", "__SIZEOF_INT__"),
    ("short", "`short`", "__SIZEOF_SHORT__"),
    ("long_long", "`long long`", "__SIZEOF_LONG_LONG__"),
    ("float", "`float`", "__SIZEOF_FLOAT__"),
    ("double", "`double`", "__SIZEOF_DOUBLE__"),
)
# The order differences are listed in: the ones that most often change what a program computes first.
_ORDER = (
    "char_signed",
    "long",
    "wchar_t",
    "wchar_t_signed",
    "long_double",
    "long_double_digits",
    "pointer",
    "size_t",
    "byte_order",
    "int",
    "short",
    "long_long",
    "float",
    "double",
    "largest_alignment",
)

_answers: dict[str, dict[str, Any]] = {}  # per platform, for the life of the process: the answer cannot change


def name(platform: str) -> str:
    """The platform as a person reads it: "ARM64 Linux", "Windows x64"."""
    known = wire.PLATFORMS[platform]
    system, processor = _SYSTEMS[known["os"]], _PROCESSORS[known["cpu"]]
    return processor + " Linux" if known["os"] == "linux" and known["cpu"] != "x86_64" else system + " " + processor


def _ask(triple: str) -> tuple[Optional[dict[str, str]], str, str]:
    """Clang's predefined macros for a target, its version line, and why there are none if so."""
    compiler = shutil.which("clang")
    if not compiler:
        return None, "", "Clang is not installed on this computer, so the machines could not be compared."
    try:
        version = subprocess.run(  # noqa: S603 - a fixed argument list, no shell, no project input
            [compiler, "--version"], capture_output=True, timeout=SECONDS, check=False
        ).stdout.decode("utf-8", "replace")
        asked = subprocess.run(  # noqa: S603
            [compiler, "--target=" + triple, "-x", "c", "-E", "-dM", "-"],
            input=b"",
            capture_output=True,
            timeout=SECONDS,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None, "", "Clang did not answer on this computer, so the machines could not be compared."
    first = version.splitlines()[0].strip()[:160] if version.strip() else ""
    if asked.returncode != 0 or len(asked.stdout) > OUTPUT:
        return None, first, "This computer's Clang does not know the target " + triple + "."
    macros: dict[str, str] = {}
    for line in asked.stdout.decode("utf-8", "replace").splitlines():
        found = re.fullmatch(r"#define ([A-Za-z_][A-Za-z0-9_]*)(?: (.*))?", line)
        if found:
            macros[found[1]] = (found[2] or "").strip()
    if "__SIZEOF_INT__" not in macros:
        return None, first, "This computer's Clang gave no answer for the target " + triple + "."
    return macros, first, ""


def facts(platform: str) -> dict[str, Any]:
    """What the local Clang reports about one platform. Never raises for a known platform."""
    if platform not in wire.PLATFORMS:
        raise ValueError("Choose a platform Portsmith knows.")
    if platform in _answers:
        return _answers[platform]
    triple = wire.TRIPLES[platform]
    macros, version, reason = _ask(triple)
    result: dict[str, Any] = {"platform": platform, "name": name(platform), "triple": triple, "clang": version}
    if macros is None:
        result.update(available=False, reason=reason, values={})
        return result  # not remembered: Clang may be installed while the app runs
    values: dict[str, Any] = {"char_signed": "__CHAR_UNSIGNED__" not in macros}
    for key, _, macro in _SIZES:
        if macros.get(macro, "").isdigit():
            values[key] = int(macros[macro])
    values["wchar_t_signed"] = "__WCHAR_UNSIGNED__" not in macros
    if macros.get("__LDBL_MANT_DIG__", "").isdigit():
        values["long_double_digits"] = int(macros["__LDBL_MANT_DIG__"])
    order = macros.get("__BYTE_ORDER__", "")
    if order in ("__ORDER_LITTLE_ENDIAN__", "__ORDER_BIG_ENDIAN__"):
        values["byte_order"] = "little" if order == "__ORDER_LITTLE_ENDIAN__" else "big"
    if macros.get("__BIGGEST_ALIGNMENT__", "").isdigit():
        values["largest_alignment"] = int(macros["__BIGGEST_ALIGNMENT__"])
    result.update(available=True, reason="", values=values)
    _answers[platform] = result
    return result


def _bytes(count: int) -> str:
    return "1 byte" if count == 1 else str(count) + " bytes"


def _sentence(key: str, there: Any, here: Any, target: str, original: str) -> str:
    """One difference, with both values, the target's first."""
    sizes = {k: label for k, label, _ in _SIZES}
    if key == "char_signed":
        words = {True: "signed", False: "unsigned"}
        return "A plain `char` is %s on %s and %s on %s." % (words[there], target, words[here], original)
    if key == "wchar_t_signed":
        words = {True: "signed", False: "unsigned"}
        return "`wchar_t` is %s on %s and %s on %s." % (words[there], target, words[here], original)
    if key == "long_double_digits":
        return "`long double` carries %d binary digits of precision on %s and %d on %s." % (
            there,
            target,
            here,
            original,
        )
    if key == "byte_order":
        return "Bytes are stored %s-endian on %s and %s-endian on %s." % (there, target, here, original)
    if key == "largest_alignment":
        return "The strictest alignment of an ordinary type is %s on %s and %s on %s." % (
            _bytes(there),
            target,
            _bytes(here),
            original,
        )
    label = sizes[key]
    return "%s is %s on %s and %s on %s." % (
        label[0].upper() + label[1:],
        _bytes(there),
        target,
        _bytes(here),
        original,
    )


def differences(original: str, target: str) -> dict[str, Any]:
    """How the target differs from the original among the facts asked, and nothing beyond them."""
    here, there = facts(original), facts(target)
    result: dict[str, Any] = {"original": here, "target": there, "differences": [], "compared": []}
    result["notice"] = (
        "What this computer's Clang reports about each machine. They are facts about the machines, not findings "
        "about a project, and the Clang on a build machine can be a different version."
    )
    if not (here["available"] and there["available"]):
        result["available"] = False
        result["reason"] = here["reason"] or there["reason"]
        return result
    result["available"] = True
    shared = [key for key in _ORDER if key in here["values"] and key in there["values"]]
    result["compared"] = shared
    for key in shared:
        if here["values"][key] != there["values"][key]:
            result["differences"].append(
                {
                    "fact": key,
                    "original": here["values"][key],
                    "target": there["values"][key],
                    "sentence": _sentence(key, there["values"][key], here["values"][key], there["name"], here["name"]),
                }
            )
    result["summary"] = (
        "Among the %d basic facts compared, %s and %s differ in %d."
        % (len(shared), there["name"], here["name"], len(result["differences"]))
        if result["differences"]
        else "Among the %d basic facts compared, %s and %s are the same. Other things about the two machines can "
        "still differ." % (len(shared), there["name"], here["name"])
    )
    return result
