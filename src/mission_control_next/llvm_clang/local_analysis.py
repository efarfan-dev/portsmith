"""Bounded syntax-only diagnostics. Never run submitted code or build scripts."""

from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import re
import shutil
import tempfile
import sys
import struct
import time

from mission_control_next.github.wire import platform_id, TRIPLES
from mission_control_next.llvm_clang.translation_symbols import SOURCE_SUFFIXES
from mission_control_next.llvm_clang.translation_tokens import includes_safe
from mission_control_next.storage.identities import sha256
from mission_control_next.workflow.process_io import capture, provider_environment


# How much source the local analysis takes on. Each translation unit is compiled a few times
# with a time limit apiece, so the number of units is what bounds the wait. A project beyond
# these is still checked on the build machines; it only goes without the local findings.
LOCAL_FILES = 2000
LOCAL_BYTES = 4 * 1048576
LOCAL_UNITS = 64


def _opened_only_project_files(stderr, root, allowed):
    """Second line of defence behind includes_safe: ask the compiler which files it opened.

    With -H the compiler prints one ". path" line for every file it enters, before any message
    about that file. If one of them is outside the uploaded project (or the compiler's own
    headers), everything this run printed is thrown away unread: nothing from the outside file
    is stored, shown or sent anywhere. Returns the messages with the -H lines removed.
    """
    kept = []
    for line in stderr.decode("utf-8", "replace").splitlines(keepends=True):
        entered = re.match(r"^\.+ (.+?)\r?\n?$", line)
        if entered:
            opened = Path(entered[1])
            opened = (opened if opened.is_absolute() else root / opened).resolve()
            if not any(base == opened or base in opened.parents for base in (root, *allowed)):
                raise ValueError(
                    "Source inspection tried to read a file outside the project; its output was discarded and nothing from that file was kept."
                )
            continue
        outside = re.match(r"^(?:In file included from )?((?:/|[A-Za-z]:[\\/])[^:\n]*):\d+", line)
        if outside:
            named = Path(outside[1]).resolve()
            if not any(base == named or base in named.parents for base in (root, *allowed)):
                raise ValueError(
                    "Source inspection tried to read a file outside the project; its output was discarded and nothing from that file was kept."
                )
        kept.append(line)
    return "".join(kept).encode()


# ---- Does this code depend on whether plain "char" is signed? --------------------------------
# Plain char is signed on x86 (and on Apple and Windows ARM) but unsigned on ARM and RISC-V Linux.
# Code that reads a char as a number can therefore give a different answer after a move, which
# is one of the commonest porting defects and one a compiler never reports. Each file is compiled
# twice, once with -fsigned-char and once with -funsigned-char, down to the compiler's own
# intermediate form, and the two results are compared function by function. Nothing is linked or
# run. A function whose two compilations differ is one whose behaviour can depend on the platform,
# and the debug records say on which lines.
UNSIGNED_CHAR_TARGETS = {("linux", "arm64"), ("linux", "riscv64")}
_NOISE = re.compile(r",? ![A-Za-z_.]+ !\d+|#\d+\b|\b(?:signext|zeroext|noundef) ")


def _system_include_roots(compiler):
    """The folders this computer's compiler searches for its own headers."""
    try:
        _, _, text = capture(
            [compiler, "-E", "-x", "c++", "-", "-v"], stdin=b"", seconds=5, limit=65536, env=provider_environment()
        )
    except (ValueError, OSError):
        return []
    roots, listing = [], False
    for line in text.decode("utf-8", "replace").splitlines():
        if line.startswith("#include <...> search starts here"):
            listing = True
        elif line.startswith("End of search list"):
            break
        elif listing and line.strip():
            roots.append(Path(line.strip().replace(" (framework directory)", "")).resolve())
    return roots


def _functions(ir):
    """Split the compiler's intermediate text into {function: [its lines]}."""
    found, current = {}, None
    for line in ir.splitlines():
        start = re.match(r'define .*?@("[^"]+"|[\w.$]+)\(', line)
        if start:
            current = start[1].strip('"')
            found[current] = []
        elif line == "}":
            current = None
        elif current is not None:
            found[current].append(line)
    return found


def _one_integer_parameter(ir, function):
    """True when the function takes exactly one argument and it is a whole number (char, int and the like)."""
    found = re.search(r'^define [^@]*@"?' + re.escape(function) + r'"?\(([^)]*)\)', ir, re.M)
    return bool(found) and re.fullmatch(r"i(8|16|32|64)\b[^,]*", found[1].strip()) is not None


def _debug_records(ir):
    lines = {m[1]: int(m[2]) for m in re.finditer(r"^!(\d+) = !DILocation\(line: (\d+)", ir, re.M)}
    # A file inside the folder the compiler ran in is recorded by its relative name plus that folder.
    files = {
        m[1]: str(Path(m[3]) / m[2])
        for m in re.finditer(r'^!(\d+) = !DIFile\(filename: "([^"]*)", directory: "([^"]*)"', ir, re.M)
    }
    programs = {}
    for m in re.finditer(r"^!\d+ = distinct !DISubprogram\((.*)$", ir, re.M):
        name, linkage = re.search(r'\bname: "([^"]*)"', m[1]), re.search(r'linkageName: "([^"]*)"', m[1])
        file, line = re.search(r"\bfile: !(\d+)", m[1]), re.search(r"\bline: (\d+)", m[1])
        if name and file and line:
            programs[(linkage or name)[1]] = (name[1], files.get(file[1], ""), int(line[1]))
    return lines, programs


def _side_by_side(work, names):
    """Run `work(name)` for every name, a few at a time, and return the results in the order given.

    Each piece of work starts its own compiler process, so they do not wait for each other.
    """
    names = list(names)
    if len(names) < 2:
        return [work(name) for name in names]
    with ThreadPoolExecutor(max_workers=min(4, os.cpu_count() or 2)) as pool:
        return list(pool.map(work, names))


def char_signedness(compiler, root, units, target, *, cancel=None):
    """Functions in the uploaded files whose behaviour depends on whether plain char is signed.

    Each file is compiled twice, once each way, and the two results compared function by function.
    Many functions differ only on paper: `c == '#'` reads a char as a number, but gives the same
    answer either way. So a function that differs is compiled twice more with the optimiser on. The
    optimiser removes differences that cannot affect the result; a function that then comes out
    the same both ways is dropped. What remains depends on the sign for real.
    """
    report = dict(
        method="Each file was compiled twice without being run, once with plain char signed and once unsigned. "
        "The functions listed produced different code even after the compiler's optimiser had removed "
        "differences that cannot change a result, and, where a function takes a single number, after trying "
        "every value above 127.",
        target_plain_char="unsigned" if (target.get("os"), target.get("cpu")) in UNSIGNED_CHAR_TARGETS else "signed",
        checked_files=[],
        skipped_files=[],
        functions=[],
        same_after_optimising=0,
        same_for_every_value=0,
    )
    roots = _system_include_roots(compiler)

    def one_way(name, flag, level):
        """The file's code compiled with this meaning of plain char, or None when it cannot be compiled."""
        argv = [
            compiler,
            "-S",
            "-emit-llvm",
            *level,
            "-g",
            "-o",
            "-",
            flag,
            "-H",
            "-w",
            "-fno-crash-diagnostics",
            "-fno-modules",
            "-fno-implicit-modules",
            "-ferror-limit=1",
            "-fno-color-diagnostics",
            "-x",
            "c" if name.endswith(".c") else "c++",
            "-std=c17" if name.endswith(".c") else "-std=c++17",
            "-I",
            str(root),
            str(root / name),
        ]
        try:
            code, out, err = capture(
                argv, seconds=20, limit=6 * 1048576, env=provider_environment(), cwd=root, cancel=cancel
            )
            _opened_only_project_files(err, root, roots)
        except (ValueError, OSError):
            return None
        return None if code else out.decode("utf-8", "replace")

    def both_ways(name, *level):
        """The file's code with plain char signed, then unsigned. An empty list when it cannot be compiled.

        The two compiles do not depend on each other, so they run at the same time.
        """
        with ThreadPoolExecutor(max_workers=2) as pool:
            versions = list(pool.map(lambda flag: one_way(name, flag, level), ("-fsigned-char", "-funsigned-char")))
        return [] if None in versions else versions

    def differing(versions):
        """{function: (signed body, unsigned body)} for functions whose two bodies are not the same."""
        signed, unsigned = _functions(versions[0]), _functions(versions[1])
        found = {}
        for function, body in signed.items():
            other = unsigned.get(function)
            if other is not None and [_NOISE.sub("", l) for l in body] != [_NOISE.sub("", l) for l in other]:
                found[function] = (body, other)
        return found

    def same_for_every_high_value(name, functions):
        """Of these one-number functions, the ones that do the same thing for every value above 127.

        Signed and unsigned char only disagree about values above 127. For each function a tiny
        caller is written per value, `f(128)` to `f(255)`, and compiled both ways with the function
        folded into it. If all 128 callers come out identical both ways, the sign changes nothing.
        The callers are compiled, never run.
        """
        if not functions:
            return []
        probe = root / (name + ".probe" + Path(name).suffix)
        text = ['#include "%s"' % Path(name).name]
        for index, display in enumerate(functions.values()):
            for value in range(128, 256):
                call = "%s(%d)" % (display, value)
                text.append("__typeof__(%s) portsmith_probe_%d_%d(void) { return %s; }" % (call, index, value, call))
        try:
            probe.write_text("\n".join(text) + "\n")
            compiled = both_ways(probe.relative_to(root).as_posix(), "-O2", "-mllvm", "-inline-threshold=100000")
        finally:
            probe.unlink(missing_ok=True)
        if len(compiled) != 2:
            return []  # the callers did not compile (an overloaded or namespaced function): nothing is cleared
        signed, unsigned = _functions(compiled[0]), _functions(compiled[1])
        same = []
        for index, function in enumerate(functions):
            mark = "portsmith_probe_%d_" % index
            callers = [n for n in signed if mark in n]
            folded_in = not any(
                "@" + function in line or '@"' + function in line for n in callers for line in signed[n]
            )
            identical = all(
                n in unsigned and [_NOISE.sub("", l) for l in signed[n]] == [_NOISE.sub("", l) for l in unsigned[n]]
                for n in callers
            )
            if len(callers) == 128 and folded_in and identical:
                same.append(function)
        return same

    def compile_twice(name):
        return name, both_ways(name, "-O0")

    for name, versions in _side_by_side(compile_twice, units):
        if len(versions) != 2:
            report["skipped_files"].append(name)  # needs headers this computer does not have
            continue
        report["checked_files"].append(name)
        line_of, programs = _debug_records(versions[0])
        candidates = {}
        for function, (body, other) in differing(versions).items():
            display, file, declared = programs.get(function, (function, "", 0))
            inside = Path(file).resolve() if file else None
            if inside and root in inside.parents:  # only functions written in the uploaded files
                candidates[function] = (body, other, display, inside, declared)
        if not candidates:
            continue
        # Functions are kept apart (no inlining) so each one can be judged on its own. If the
        # optimised compile fails, nothing is dropped: an unconfirmed finding stays a finding.
        optimised = both_ways(name, "-O1", "-fno-inline")
        still = differing(optimised) if len(optimised) == 2 else candidates
        present = _functions(optimised[0]) if len(optimised) == 2 else candidates
        unsettled = {}
        for function, found in candidates.items():
            if function in present and function not in still:
                report["same_after_optimising"] += 1
            else:
                unsettled[function] = found
        takes_one_number = {
            function: found[2] for function, found in unsettled.items() if _one_integer_parameter(versions[0], function)
        }
        for function in same_for_every_high_value(name, takes_one_number):
            report["same_for_every_value"] += 1
            del unsettled[function]
        for body, other, display, inside, declared in unsettled.values():
            plain, plain_other = [_NOISE.sub("", l) for l in body], [_NOISE.sub("", l) for l in other]
            where = (
                sorted(
                    {
                        line_of[m[1]]
                        for a, b, raw in zip(plain, plain_other, body)
                        if a != b
                        for m in [re.search(r"!dbg !(\d+)", raw)]
                        if m and m[1] in line_of
                    }
                )
                if len(plain) == len(plain_other)
                else []
            )
            report["functions"].append(
                dict(
                    path=inside.relative_to(root).as_posix(),
                    function=display,
                    line=where[0] if where else declared,
                    lines=where[:12],
                )
            )
    report["functions"].sort(key=lambda f: (f["path"], f["line"]))
    del report["functions"][40:]
    return report


BUG_CHECKERS = "core,cplusplus,deadcode,unix,security.insecureAPI.UncheckedReturn,optin.portability"
_BUG_LINE = re.compile(
    r"^(?P<file>.+?):(?P<line>\d+):\d+: warning: (?P<text>.+?)(?: \[(?P<checker>[A-Za-z0-9_.,-]+)\])?$"
)


def bug_check(compiler, root, units, *, cancel=None, seconds=45):
    """Likely bugs in the uploaded files, found by the checker built into clang. Nothing is run.

    The checker follows each function's possible paths and reports things such as reading through
    a null pointer, using a value that was never set, dividing by zero, and memory that is never
    freed. It needs this computer's own standard headers; a file it cannot read is skipped.
    """
    report = dict(
        method="Each file was read by clang's built-in bug checker (the Clang Static Analyzer). "
        "It follows the code's possible paths without running the program.",
        checkers=BUG_CHECKERS.split(","),
        checked_files=[],
        skipped_files=[],
        findings=[],
    )
    roots = _system_include_roots(compiler)
    stop_at = time.monotonic() + seconds

    def read_one(name):
        """(file, findings) for one file, or (file, None) when it could not be read in full or in time."""
        if time.monotonic() > stop_at:
            return name, None
        argv = [
            compiler,
            "--analyze",
            "-Xclang",
            "-analyzer-output=text",
            "-Xclang",
            "-analyzer-checker=" + BUG_CHECKERS,
            "-o",
            os.devnull,
            "-H",
            "-w",
            "-fno-crash-diagnostics",
            "-fno-modules",
            "-fno-implicit-modules",
            "-fno-color-diagnostics",
            "-x",
            "c" if name.endswith(".c") else "c++",
            "-std=c17" if name.endswith(".c") else "-std=c++17",
            "-I",
            str(root),
            str(root / name),
        ]
        try:
            code, _, err = capture(argv, seconds=20, limit=262144, env=provider_environment(), cwd=root, cancel=cancel)
            _opened_only_project_files(err, root, roots)
        except (ValueError, OSError):
            return name, None
        if code:
            return name, None
        findings = []
        for line in err.decode("utf-8", "replace").splitlines():
            found = _BUG_LINE.match(line)
            if not found:
                continue
            inside = Path(found["file"]).resolve()
            if root not in inside.parents:
                continue  # only what is written in the uploaded files
            findings.append(
                dict(
                    path=inside.relative_to(root).as_posix(),
                    line=int(found["line"]),
                    checker=found["checker"] or "",
                    message=found["text"][:400],
                )
            )
        return name, findings

    for name, findings in _side_by_side(read_one, units):
        if findings is None:
            report["skipped_files"].append(name)
            continue
        report["checked_files"].append(name)
        report["findings"].extend(f for f in findings if f not in report["findings"])
    report["findings"].sort(key=lambda f: (f["path"], f["line"]))
    del report["findings"][40:]
    return report


def analyze(files, target, *, cancel=None, object_blobs=None):
    result = dict(
        profile="local-static-v1",
        target=target,
        code_executed=False,
        target_compiled=False,
        stages=[],
        findings=[],
        limitations=[],
    )
    compiler = shutil.which("clang")
    if not compiler:
        result["limitations"].append("Local Clang is unavailable; source inspection only.")
        return result
    try:
        if len(files) > LOCAL_FILES or sum(map(len, files.values())) > LOCAL_BYTES:
            raise ValueError("Local analysis is limited to 2000 files / 4 MiB.")
        files = {name: raw for name, raw in files.items() if Path(name).suffix.lower() in SOURCE_SUFFIXES}
        includes_safe(files)
        units = [n for n in files if Path(n).suffix.lower() in (".c", ".cc", ".cpp", ".cxx")]
        if len(units) > LOCAL_UNITS:
            raise ValueError("Local analysis supports at most %d translation units." % LOCAL_UNITS)
        with tempfile.TemporaryDirectory(prefix="mc-static-") as temporary:
            root = Path(temporary).resolve()
            for name, raw in files.items():
                path = root / name
                if root not in path.resolve().parents:
                    raise ValueError("Unsafe analysis path.")
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(raw)
            flags = []
            allowed = []
            cross = target == {"os": "linux", "cpu": "riscv64"}
            if cross:
                flags = ["-ffreestanding"]
                status, raw, _ = capture([compiler, "-print-resource-dir"], seconds=5, limit=4096)
                resource = Path(raw.decode().strip()) / "include"
                if not status and resource.is_dir():
                    flags += ["-isystem", str(resource)]
                    allowed.append(resource.resolve())
            for name in units:
                # No SDK or compiler options from uploaded build metadata. Missing
                # headers are limitations, not target compilation failures.
                is_c = name.endswith(".c")
                argv = [
                    compiler,
                    "--target=" + TRIPLES[platform_id(target)],
                    "-fsyntax-only",
                    "-nostdinc",
                    *([] if is_c else ["-nostdinc++"]),
                    *flags,
                    "-H",
                    "-fno-crash-diagnostics",
                    "-fno-modules",
                    "-fno-implicit-modules",
                    "-ferror-limit=5",
                    "-fno-color-diagnostics",
                    "-x",
                    "c" if name.endswith(".c") else "c++",
                    "-std=c17" if name.endswith(".c") else "-std=c++17",
                    "-I",
                    str(root),
                    str(root / name),
                ]
                code, stdout, stderr = capture(
                    argv, seconds=15, limit=16384, env=provider_environment(), cwd=root, cancel=cancel
                )
                stderr = _opened_only_project_files(stderr, root, allowed)
                clean = lambda value: value.decode("utf-8", "replace").replace(str(root), "{source}")
                stage = dict(
                    name="Syntax inspection: " + name,
                    argv=[v.replace(str(root), "{source}") for v in argv],
                    stdout=clean(stdout),
                    stderr=clean(stderr),
                    exit_code=code,
                    recorded=True,
                )
                result["stages"].append(stage)
                for line in stage["stderr"].splitlines():
                    match = re.match(r"\{source\}/(.+?):(\d+):(\d+):\s*(fatal error|error|warning):\s*(.*)", line)
                    if match:
                        result["findings"].append(
                            dict(
                                id="local-" + sha256(line.encode())[:12],
                                path=match[1],
                                line=int(match[2]),
                                severity=match[4],
                                message=match[5],
                            )
                        )
                if cross and code == 0 and sys.platform.startswith("linux"):
                    output = root / "probe.o"
                    if "probe.o" in files:
                        raise ValueError("Object probe output conflicts with an input file.")
                    output.write_bytes(b"")
                    args = ["-c" if a == "-fsyntax-only" else a for a in argv] + ["-o", str(output)]
                    launcher = [sys.executable, "-I", str(Path(__file__).with_name("object_probe.py"))]
                    rc, out, err = capture(
                        launcher + args,
                        seconds=15,
                        limit=16384,
                        cwd=root,
                        cancel=cancel,
                        env={"PATH": "/usr/bin:/bin", "LANG": "C", "TMPDIR": str(root)},
                    )
                    err = _opened_only_project_files(err, root, allowed)
                    observation = dict(
                        name="RISC-V cross-compilation: " + name,
                        argv=[a.replace(str(root), "{source}") for a in args],
                        stdout=clean(out),
                        stderr=clean(err),
                        exit_code=rc,
                        recorded=True,
                    )
                    result["stages"].append(observation)
                    if rc == 0:
                        obj = output.read_bytes()
                        if (
                            len(obj) < 64
                            or obj[:6] != b"\x7fELF\x02\x01"
                            or struct.unpack_from("<HH", obj, 16) != (1, 243)
                        ):
                            raise ValueError("Compiler output did not identify a 64-bit RISC-V ELF relocatable object.")
                        digest = sha256(obj)
                        result.setdefault("objects", []).append(
                            dict(
                                path=name,
                                sha256=digest,
                                bytes=len(obj),
                                format="ELF64 little-endian",
                                machine="RISC-V",
                                e_machine=243,
                                type="relocatable",
                                execution="cross-compiled only",
                            )
                        )
                        if object_blobs is not None:
                            object_blobs[digest] = obj
                    elif rc != 125:
                        result["findings"].append(
                            dict(
                                id="local-" + sha256((name + clean(err)).encode())[:12],
                                path=name,
                                severity="error",
                                message="Target object compilation failed. " + clean(err)[:2048],
                            )
                        )
            signedness = char_signedness(compiler, root, units, target, cancel=cancel)
            result["char_signedness"] = signedness
            for function in signedness["functions"]:
                lines = ", ".join(str(n) for n in function["lines"]) or str(function["line"])
                result["findings"].append(
                    dict(
                        id="signedness-" + sha256((function["path"] + ":" + function["function"]).encode())[:12],
                        path=function["path"],
                        line=function["line"],
                        severity="warning",
                        message="'"
                        + function["function"]
                        + "' reads a plain char as a number (line "
                        + lines
                        + "). Plain char is signed on "
                        "x86 and unsigned on ARM and RISC-V Linux, so a value of 128 or more can be read as negative on one and "
                        "positive on the other. On this target plain char is " + signedness["target_plain_char"] + ".",
                    )
                )
            bugs = bug_check(compiler, root, units, cancel=cancel)
            result["bug_check"] = bugs
            for bug in bugs["findings"]:
                result["findings"].append(
                    dict(
                        id="bugcheck-" + sha256((bug["path"] + ":" + str(bug["line"]) + bug["message"]).encode())[:12],
                        path=bug["path"],
                        line=bug["line"],
                        severity="warning",
                        message="Possible bug at line "
                        + str(bug["line"])
                        + ": "
                        + bug["message"].rstrip(".")
                        + ". Found by reading the code, not by running it; review it before relying on it.",
                    )
                )
            if cross:
                result["target_compiled"] = bool(units and len(result.get("objects", [])) == len(units))
                result["limitations"].append(
                    "Freestanding object evidence covers only the listed translation units. Runtime tests require a matching execution environment."
                )
    except (ValueError, OSError, UnicodeError) as error:
        result["limitations"].append(str(error))
    result["limitations"].append(
        "Local syntax inspection uses no target SDK, dependency installation or uploaded build scripts. Missing headers/context are not evidence of a target defect. No application was linked or executed. Runtime behavior remains untested."
    )
    return result
