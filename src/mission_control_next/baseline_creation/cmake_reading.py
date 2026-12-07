"""Read a CMake project's tests the way a person would, without running anything.

A library rarely writes `add_test(NAME x ...)` in plain sight. Its tests are declared through a
helper function (`create_test(option complex)`), named through variables, and switched on by an
option that is off by default (`if(ENABLE_TESTS)`). This module follows exactly those patterns:

* `set`, `option`, `function`/`macro` and calls to them, `foreach` over a literal list,
  `include(Name)` of a module shipped with the project, and `add_subdirectory`;
* every `add_test` and `add_executable` it reaches, with variables filled in and the `if(...)`
  conditions it sits under written down, not decided;
* runtime output directories when the target properties and build-tree paths can be resolved.

It is a reader, not CMake. Anything it cannot follow is left as written, and the caller treats a
name that still contains `${` as unknown. Nothing here is executed and no file is opened: the
project's files are handed in as bytes.
"""

import posixpath
import re
from pathlib import PurePosixPath
from typing import Any, Iterator, Optional

from mission_control_next.project_analysis.inspection import Quoted, cmake_tokens, line_at, mask_non_code

COMMANDS = 20000  # a runaway loop or recursion in a hostile build file stops here
DEPTH = 12
ITEMS = 512
VALUE = 65536  # the longest value a variable may hold
WORK = 16 * 1048576  # characters of variable filling in one reading; a hostile file stops here
NAME = r"[A-Za-z0-9_.+:-]{1,96}"
# Where the file being read sits, the way CMake says it: a full path. No project writes this one by
# hand, so a path that starts with it is known to be counted from the project's top folder.
HERE = "/portsmith-project"
BINARY = "/portsmith-build"
RUNTIME = ("RUNTIME_OUTPUT_DIRECTORY", "RUNTIME_OUTPUT_DIRECTORY_RELEASE")
OUTPUT_NAME = "OUTPUT_NAME"  # what the finished program is called, when it is not the target's own name
PLACED = (*RUNTIME, OUTPUT_NAME)
RUNTIME_VARIABLES = tuple("CMAKE_" + name for name in RUNTIME)
RuntimeDefaults = dict[str, tuple[Optional[str], list[str]]]
BINARY_VARIABLES = ("CMAKE_CURRENT_BINARY_DIR", "PROJECT_BINARY_DIR", "CMAKE_BINARY_DIR")
# What CMake reads as false in `if(<variable>)`.
FALSE_CONSTANTS = frozenset({"", "0", "OFF", "NO", "FALSE", "N", "IGNORE", "NOTFOUND"})
SKIPPED = "<a branch that never runs>"
# Ways a project asks whether it is the top one: true for the project a check uploads, read from its top folder.
TOP_PROJECT = (
    {"CMAKE_PROJECT_NAME", "PROJECT_NAME"},
    {"CMAKE_CURRENT_SOURCE_DIR", "CMAKE_SOURCE_DIR"},
    {"PROJECT_SOURCE_DIR", "CMAKE_SOURCE_DIR"},
)  # never a CMake condition: it has spaces and angle brackets
# Commands that can bring in a build file in a way this reader does not follow.
NOT_FOLLOWED = frozenset(
    "subdirs cmake_language while fetchcontent_declare fetchcontent_makeavailable fetchcontent_populate "
    "externalproject_add variable_watch cmake_file_api load_command".split()
)


def from_the_top(value: str) -> Optional[str]:
    """A path written with `${CMAKE_CURRENT_LIST_DIR}`, counted from the project's top folder. None for any other."""
    if value != HERE and not value.startswith(HERE + "/"):
        return None
    parts: list[str] = []
    for part in value[len(HERE) :].split("/"):
        if part == "..":
            if not parts:
                return None  # above the project: not followed
            parts.pop()
        elif part not in ("", "."):
            parts.append(part)
    return "/".join(parts)


def commands(text: str) -> Iterator[tuple[str, list[str], int]]:
    """Every `name(arguments)` in a CMake file, in order, with its line."""
    masked = mask_non_code(text, cmake=True)
    position = 0
    for match in re.finditer(r"(?m)^[ \t]*([A-Za-z_][A-Za-z0-9_]*)[ \t]*\(", masked):
        if match.start() < position:
            continue
        depth, end = 1, match.end()
        while end < len(masked) and depth:
            depth += (masked[end] == "(") - (masked[end] == ")")
            end += 1
        if depth:
            return
        position = end
        yield match[1].lower(), cmake_tokens(text[match.end() : end - 1], quoted=True), line_at(text, match.start())


class Reading:
    """What one pass over a project's build files found."""

    def __init__(self, files: dict[str, bytes], systems: frozenset[str] = frozenset()) -> None:
        self.files = files
        self.systems = systems  # the operating systems of the check's two build machines, when known
        self.variables: dict[str, str] = {}
        self.options: dict[str, bool] = {}
        self.functions: dict[str, tuple[bool, list[str], list[tuple[str, list[str], int]]]] = {}
        self.tests: list[dict[str, Any]] = []
        self.never_built: list[str] = []  # tests declared only in a branch that never runs on the build machines
        self.executables: dict[str, dict[str, Any]] = {}
        self.runtime_defaults: RuntimeDefaults = {}
        self.outward_defaults: list[RuntimeDefaults] = []
        self.variable_conditions: dict[str, Optional[frozenset[str]]] = {}
        self.included: set[str] = set()
        self.packages: list[tuple[str, list[str]]] = []  # each package that must be found, and its conditions
        self.partial = False  # something here could bring in a build file that was not read
        self.nested_project = False  # a folder below the top one says project() again
        self.ctest_module = False
        self.probed: set[str] = set()  # names a configure-time probe (check_...) sets
        # Switches whose default is a variable set only under a condition that is not settled here.
        self.unsettled: set[str] = set()
        self.budget = COMMANDS
        self.work = WORK
        self.context: list[str] = []  # the conditions around the call being followed

    def fill(self, token: str) -> str:
        """Replace `${NAME}` with its value, innermost first. An unknown name is left as written."""
        if "${" not in token:
            return token
        for _ in range(64):
            self.work -= len(token)
            if self.work < 0:
                self.budget = -1  # too much work for one reading: stop following the build files
                break
            known = [m for m in re.finditer(r"\$\{([A-Za-z0-9_.+-]+)\}", token) if m[1] in self.variables]
            if not known or len(token) > VALUE:
                break
            match = known[0]
            token = token[: match.start()] + self.variables[match[1]] + token[match.end() :]
        return token[:VALUE]

    def values(self, tokens: list[str]) -> list[str]:
        """Arguments with variables filled in; a variable holding a list becomes several arguments.

        Not in double quotes: magic_enum passes "${test_sources}", a list of two files, to its helper function
        as one argument. Split, it moved every later argument along one, and a source file became a test name.
        """
        result: list[str] = []
        for token in tokens:
            filled = self.fill(token)
            if ";" in filled and not isinstance(token, Quoted):
                result.extend(part for part in filled.split(";") if part)
            else:
                result.append(filled)
        return result

    def run(
        self, body: list[tuple[str, list[str], int]], folder: str, path: str, site: Optional[int], depth: int
    ) -> None:
        """Walk a list of commands. `site` is the line of the call in the file a person would open."""
        conditions: list[list[str]] = []
        # One entry for each open `if`: whether a branch is known to run ("taken"), every branch so far is
        # known not to run ("pending"), or neither ("open"); the conditions the reading has always written
        # for its branches ("written"), which are kept for any branch not decided; and what each branch set.
        chains: list[dict[str, Any]] = []
        index = 0
        while index < len(body):
            name, tokens, line = body[index]
            index += 1
            self.budget -= 1
            if self.budget < 0 or depth > DEPTH:
                self.partial = True
                return
            skipped = any(SKIPPED in group for group in conditions)
            if name == "if":
                text = " ".join(self.fill(t) for t in tokens)
                known = None if skipped else self.known(text, self.under(conditions))
                state = "taken" if known is True else "pending" if known is False else "open"
                chains.append(dict(state=state, written=[text], branches=[], exhaustive=known is True))
                conditions.append([] if known is True else [SKIPPED] if known is False else [text])
                chains[-1]["branches"].append(dict(reached=known is not False, sets={}))
            elif name in ("elseif", "else") and conditions and chains:
                chain = chains[-1]
                text = " ".join(self.fill(t) for t in tokens) if name == "elseif" else ""
                if name == "elseif":
                    chain["written"] = ["not (" + chain["written"][0] + ")", text]
                else:
                    chain["written"] = ["not (" + t + ")" for t in chain["written"][:1]]
                outer = any(SKIPPED in group for group in conditions[:-1])
                known = True if name == "else" else (None if outer else self.known(text, self.under(conditions[:-1])))
                if chain["state"] == "taken":
                    group, reached = [SKIPPED], False
                elif known is False:
                    group, reached = [SKIPPED], False
                elif chain["state"] == "pending":
                    # Every branch before this one is known not to run: this one is as if it stood alone.
                    group, reached = ([] if known else [text]), True
                    chain["state"] = "taken" if known else "open"
                else:
                    group = chain["written"][:1] if known else list(chain["written"])
                    reached = True
                    if known:
                        chain["state"] = "taken"
                if known and reached:
                    chain["exhaustive"] = True
                conditions[-1] = group
                chain["branches"].append(dict(reached=reached, sets={}))
            elif name == "endif" and conditions and chains:
                conditions.pop()
                self.merge(chains.pop(), self.under(conditions))
            elif name in ("function", "macro") and tokens:
                closing = "end" + name
                stop = next((i for i in range(index, len(body)) if body[i][0] == closing), len(body))
                if not skipped:
                    self.functions[tokens[0].lower()] = (name == "function", tokens[1:], body[index:stop])
                index = stop + 1
            elif name == "foreach" and tokens:
                stop, nested = index, 1
                while stop < len(body) and nested:
                    nested += (body[stop][0] == "foreach") - (body[stop][0] == "endforeach")
                    stop += 1
                if not skipped:
                    self.loop(tokens, body[index : stop - 1], folder, path, site, depth, self.under(conditions))
                index = stop
            elif skipped:
                if name == "add_test" and (never := test_name(self.values(tokens))):
                    self.never_built.append(never)
            else:
                self.command(name, tokens, site or line, folder, path, depth, self.under(conditions))
                literal = tokens[1:] if name == "set" and len(tokens) == 2 else None
                if chains and literal and re.fullmatch(r"[A-Za-z0-9_.+-]{1,64}", literal[0]):
                    chains[-1]["branches"][-1]["sets"][tokens[0]] = literal[0]

    def merge(self, chain: dict[str, Any], scope: list[str]) -> None:
        """A variable that every branch able to run sets to the same plain value, in a chain where one branch
        always runs, has that value whichever branch it is. optional-lite sets HAS_STD_FLAGS to TRUE both for
        Microsoft's compiler and for Clang; read branch by branch, the value stayed unknown."""
        reached = [branch["sets"] for branch in chain["branches"] if branch["reached"]]
        if not chain["exhaustive"] or not reached:
            return
        for variable, value in reached[0].items():
            if variable in RUNTIME_VARIABLES or not all(sets.get(variable) == value for sets in reached):
                continue
            if self.variables.get(variable) == value:
                self.variable_conditions[variable] = frozenset(scope)

    def known(self, text: str, scope: list[str]) -> Optional[bool]:
        """Whether a condition holds on every build machine, when that is known from the build files alone.

        Known: a program folder nothing has set (never_set); which compiler it is, for a test that gives the
        same answer for Clang and for Apple's Clang, the two compilers the build machines use (clang-cl on
        Windows calls itself Clang); and a variable the build files set to a plain value wherever this is
        read. `MSVC` is known only when the check's two machines are both Windows or neither is.
        """
        if self.never_set(text):
            return True
        found = re.fullmatch(r"NOT\s+(.+)", text.strip())
        inner = found[1] if found else text.strip()
        value = self._known(inner, scope)
        return None if value is None else value != bool(found)

    def _known(self, text: str, scope: list[str]) -> Optional[bool]:
        if text == "CMAKE_CUDA_COMPILER":
            return False  # set only when CMake finds a CUDA compiler, which no build machine has
        top = re.fullmatch(r"([A-Z_]+)\s+STREQUAL\s+([A-Z_]+)", text)
        if top and {top[1], top[2]} in TOP_PROJECT:
            # Is this the top project? optional-lite, cxxopts and fmt decide their test switches' defaults so.
            # It is, in the upload's top folder, when nothing there says project() again.
            return True if self.variables.get("CMAKE_CURRENT_LIST_DIR") == HERE and not self.nested_project else None
        defined = re.fullmatch(r"DEFINED\s+([A-Za-z_][A-Za-z0-9_]{0,63})", text)
        if defined:
            # fmt: `if (NOT DEFINED PROJECT_NAME)` before its project() call. A name the build files have set
            # here is defined; one nothing has set, and that no build machine passes, is not. CMake's own
            # names, and anything after a reading that could not follow every file, stay unknown.
            name = defined[1]
            if self.partial or name.startswith(("CMAKE_", "ENV")):
                return None
            if name in self.variables:
                where = self.variable_conditions.get(name, frozenset())  # project() sets its names plainly
                return True if where is not None and where <= frozenset(scope) else None
            return True if name in self.options else False
        if text == "MSVC" and self.systems:
            windows = {system == "windows" for system in self.systems}
            return windows.pop() if len(windows) == 1 else None
        compiler = re.fullmatch(r"(?:\$\{)?CMAKE_(?:C|CXX)_COMPILER_ID\}?\s+(MATCHES|STREQUAL)\s+(\S+)", text)
        if compiler:
            test, pattern = compiler[1], compiler[2]
            if test == "STREQUAL":
                return None if pattern in ("Clang", "AppleClang") else False
            if not re.fullmatch(r"[A-Za-z0-9|^$.()]{1,80}", pattern):
                return None
            try:
                answers = {bool(re.search(pattern, name)) for name in ("Clang", "AppleClang")}
            except re.error:
                return None
            return answers.pop() if len(answers) == 1 else None
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,63}", text) or text not in self.variables:
            return None
        where = self.variable_conditions.get(text)
        value = self.variables[text]
        if where is None or not where <= frozenset(scope) or "${" in value or ";" in value:
            return None
        return not (value.upper() in FALSE_CONSTANTS or value.upper().endswith("-NOTFOUND"))

    def never_set(self, text: str) -> bool:
        """`if(NOT DEFINED CMAKE_RUNTIME_OUTPUT_DIRECTORY)`, or `if(NOT CMAKE_RUNTIME_OUTPUT_DIRECTORY)`, before
        anything in the build files has set or unset it: true on the build machines, which never pass it.

        libyaml and fmt choose their own output folder this way. Read as an unknown condition, it left
        their test programs with no known place, and the plan asked where CMake writes them.
        """
        found = re.fullmatch(r"NOT\s+(?:DEFINED\s+)?(CMAKE_RUNTIME_OUTPUT_DIRECTORY(?:_RELEASE)?)", text.strip())
        return found is not None and found[1] not in self.runtime_defaults and found[1] not in self.variables

    def under(self, conditions: list[list[str]]) -> list[str]:
        """Combine the active conditions so callers can explain a finding's scope."""
        return self.context + [text for group in conditions for text in group]

    def within(self, conditions: list[str], action: Any) -> None:
        """Run `action` with these conditions added to everything it records."""
        saved, self.context = self.context, conditions
        try:
            action()
        finally:
            self.context = saved

    def loop(
        self,
        tokens: list[str],
        body: list,
        folder: str,
        path: str,
        site: Optional[int],
        depth: int,
        conditions: list[str],
    ) -> None:
        """Follow supported CMake loops so repeated declarations appear in the findings."""
        variable, rest = tokens[0], tokens[1:]
        if rest[:1] == ["RANGE"] or (rest[:1] == ["IN"] and rest[1:2] not in (["LISTS"], ["ITEMS"])):
            self.partial = True
            return
        if rest[:2] == ["IN", "LISTS"]:
            items = [part for name in rest[2:] for part in self.variables.get(name, "").split(";") if part]
        else:
            # A variable that holds nothing adds no turn to the loop. An empty item written out does.
            items = [
                item
                for token in rest[2 * (rest[:2] == ["IN", "ITEMS"]) :]
                for item in self.values([token])
                if item or not token
            ]
        self.partial = self.partial or len(items) > ITEMS
        saved = self.variables.get(variable)
        for item in items[:ITEMS]:
            self.variables[variable] = item
            self.within(conditions, lambda: self.run(body, folder, path, site, depth + 1))
        if saved is None:
            self.variables.pop(variable, None)
        else:
            self.variables[variable] = saved

    def runtime_value(self, tokens: list[str], conditions: list[str]) -> Optional[str]:
        """Resolve an output directory only when its variables have a known value here."""
        needed = set(re.findall(r"\$\{([A-Za-z0-9_.+-]+)\}", " ".join(tokens)))
        scope = frozenset(conditions)
        for name in needed:
            required = self.variable_conditions.get(name, frozenset())
            if required is None or not required <= scope:
                return None
        return self.fill(tokens[0]) if len(tokens) == 1 else "" if not tokens else None

    def runtime_properties(
        self, targets: list[str], assignments: list[tuple[str, list[str]]], conditions: list[str]
    ) -> None:
        """Set supported target properties, preserving any uncertainty from conditional assignments."""
        for prop, words in assignments:
            if prop not in PLACED:
                continue
            for target, executable in self.executables.items():
                uncertain_target = any("$" in value for value in targets)
                if target not in targets and not uncertain_target:
                    continue
                runtime = executable["runtime"]
                value = None if uncertain_target else self.runtime_value(words, conditions)
                if set(conditions) - set(executable["conditions"]) and runtime.get(prop) != value:
                    value = None
                runtime[prop] = value

    def subdirectory(self, source: str, output: str, folder: str, depth: int, conditions: list[str]) -> None:
        """Read a child with scoped CMake output defaults and its own source and binary directory."""
        top = from_the_top(source)
        inner = top if top is not None else (PurePosixPath(folder) / source).as_posix()
        binary = self.variables["CMAKE_CURRENT_BINARY_DIR"]
        if output:
            child_binary = PurePosixPath(binary, output).as_posix()
        else:
            child_binary = PurePosixPath(binary, source if top is None else PurePosixPath(source).name).as_posix()
        saved = self.variables.copy()
        defaults = self.runtime_defaults.copy()
        prior_conditions = self.variable_conditions.copy()
        self.variables["CMAKE_CURRENT_BINARY_DIR"] = child_binary
        self.outward_defaults.append({})
        try:
            self.file(inner + "/CMakeLists.txt", inner, depth, conditions)
        finally:
            # Keep the original reader's values for unrelated settings.
            self.variables.update({name: saved[name] for name in BINARY_VARIABLES})
            for name in set(self.variables) | set(saved):
                if name in RUNTIME_VARIABLES or self.variables.get(name) != saved.get(name):
                    if name in RUNTIME_VARIABLES:
                        if name in saved:
                            self.variables[name] = saved[name]
                        else:
                            self.variables.pop(name, None)
                    elif name not in BINARY_VARIABLES:
                        self.variable_conditions[name] = None
            self.runtime_defaults = defaults | self.outward_defaults.pop()
            for name in (*RUNTIME_VARIABLES, *BINARY_VARIABLES):
                self.variable_conditions.pop(name, None)
                if name in prior_conditions:
                    self.variable_conditions[name] = prior_conditions[name]

    def command(
        self, name: str, tokens: list[str], line: int, folder: str, path: str, depth: int, conditions: list[str]
    ) -> None:
        """Record what a CMake command declares within the active conditions."""
        values = self.values(tokens)
        if name == "set" and tokens:
            rest = [v for v in values[1:] if v not in ("PARENT_SCOPE", "FORCE")]
            if "CACHE" in rest:
                rest = rest[: rest.index("CACHE")]
            variable = self.fill(tokens[0])
            raw_values = [v for v in tokens[1:] if v not in ("PARENT_SCOPE", "FORCE")]
            if "CACHE" in raw_values:
                raw_values = raw_values[: raw_values.index("CACHE")]
            value = self.runtime_value(raw_values, conditions)
            if variable in RUNTIME_VARIABLES:
                if "PARENT_SCOPE" in values:
                    if self.outward_defaults:
                        self.outward_defaults[-1][variable] = (value, conditions)
                    return
                self.runtime_defaults[variable] = (value, conditions)
            self.variable_conditions[variable] = None if value is None else frozenset(conditions)
            # A name that was not set yet is empty in CMake; left in, it would refer to itself.
            self.variables[variable] = ";".join(rest).replace("${" + variable + "}", "")[:VALUE]
        elif name == "unset" and values and values[0] in RUNTIME_VARIABLES:
            if values[1:] == ["PARENT_SCOPE"]:
                if self.outward_defaults:
                    self.outward_defaults[-1][values[0]] = ("", conditions)
            else:
                self.runtime_defaults[values[0]] = ("" if len(values) == 1 else None, conditions)
        elif name in NOT_FOLLOWED:
            self.partial = True
        elif name.startswith("check_"):
            # check_cxx_compiler_flag(-std=c++20 HAS_CPP20_FLAG) and the like: what a probe finds, not a switch.
            self.probed.update(v for v in values if re.fullmatch(SWITCH, v))
        elif name == "find_package" and "REQUIRED" in values[1:]:
            self.packages.append((values[0], conditions))
        elif name == "project" and values:
            self.nested_project = self.nested_project or bool(folder)
            self.variables.update(
                PROJECT_NAME=values[0],
                CMAKE_PROJECT_NAME=values[0],
                PROJECT_BINARY_DIR=self.variables["CMAKE_CURRENT_BINARY_DIR"],
            )
        elif name == "option" and values:
            self.options.setdefault(values[0], len(values) > 2 and values[2].upper() in ("ON", "TRUE", "YES", "1"))
            scope = frozenset(conditions)
            for used in re.findall(r"\$\{([A-Za-z0-9_.+-]+)\}", tokens[2] if len(tokens) > 2 else ""):
                where = self.variable_conditions.get(used, frozenset())
                if where is None or not where <= scope:
                    self.unsettled.add(values[0])
        elif name == "enable_testing":
            pass
        elif name == "include" and values:
            self.ctest_module = self.ctest_module or values[0] == "CTest"
            self.include(values[0], folder, depth, conditions)
        elif name == "add_subdirectory" and values:
            output = values[1] if len(values) > 1 and values[1] not in ("EXCLUDE_FROM_ALL", "SYSTEM") else ""
            self.subdirectory(values[0], output, folder, depth, conditions)
        elif name == "add_executable" and values and "IMPORTED" not in values and "ALIAS" not in values:
            runtime = {
                prop: value if set(scope) <= set(conditions) else None
                for prop, var in zip(RUNTIME, RUNTIME_VARIABLES)
                if var in self.runtime_defaults
                for value, scope in [self.runtime_defaults[var]]
            }
            self.executables.setdefault(
                values[0],
                dict(
                    folder=folder,
                    binary=self.variables["CMAKE_CURRENT_BINARY_DIR"],
                    runtime=runtime,
                    conditions=conditions,
                    path=path,
                    line=line,
                    sources=values[1:],
                ),
            )
        elif name == "set_target_properties" and "PROPERTIES" in values:
            split = values.index("PROPERTIES")
            if len(tokens) == len(values):
                assignments = [(prop, [word]) for prop, word in zip(values[split + 1 :: 2], tokens[split + 2 :: 2])]
            else:
                assignments = [(prop, []) for prop in PLACED if prop in values[split + 1 :]]
                self.runtime_properties(
                    values[:split], [(prop, ["${unresolved}"]) for prop, _ in assignments], conditions
                )
                return
            self.runtime_properties(values[:split], assignments, conditions)
        elif name == "set_property" and values[:1] == ["TARGET"] and "PROPERTY" in values:
            split = values.index("PROPERTY")
            if split + 1 < len(values):
                targets = values[1:split]
                words = (
                    tokens[split + 2 :]
                    if len(tokens) == len(values) and not {"APPEND", "APPEND_STRING"} & set(targets)
                    else ["${unresolved}"]
                )
                self.runtime_properties(targets, [(values[split + 1], words)], conditions)
        elif name == "add_test" and values:
            self.tests.append(
                dict(
                    path=path,
                    line=line,
                    system="ctest",
                    arguments=values,
                    conditions=conditions,
                    binary=self.variables["CMAKE_CURRENT_BINARY_DIR"],
                )
            )
        elif name in self.functions:
            scoped, parameters, body = self.functions[name]
            saved = {p: self.variables.get(p) for p in (*parameters, *RUNTIME_VARIABLES)}
            if scoped:
                defaults = self.runtime_defaults.copy()
                self.outward_defaults.append({})
            self.variables.update(dict(zip(parameters, values)))
            self.within(conditions, lambda: self.run(body, folder, path, line, depth + 1))
            if scoped:
                self.runtime_defaults = defaults | self.outward_defaults.pop()
            for parameter, value in saved.items():
                if not scoped and parameter in RUNTIME_VARIABLES:
                    continue
                if value is None:
                    self.variables.pop(parameter, None)
                else:
                    self.variables[parameter] = value

    def include(self, name: str, folder: str, depth: int, conditions: list[str]) -> None:
        """Follow a locally resolvable include so its declarations count toward the reading."""
        top = from_the_top(name)
        if top is not None:
            wanted = [top] if top in self.files else []
        elif name.endswith(".cmake"):
            wanted = [n for n in self.files if n == name or n.endswith("/" + name)]
        else:
            wanted = [n for n in self.files if PurePosixPath(n).name == name + ".cmake"]
        if len(wanted) == 1:
            self.file(wanted[0], folder, depth, conditions)
        elif wanted or not re.fullmatch(r"[A-Za-z0-9_]+", name):
            self.partial = True  # one of several files, or one that is not in the project: CMake's own have plain names

    def file(self, path: str, folder: str, depth: int, conditions: list[str]) -> None:
        """Read one CMake file within the current project and condition scope."""
        raw = self.files.get(path)
        if raw is None or path in self.included or len(raw) > 1048576:
            self.partial = self.partial or path not in self.included
            return
        self.included.add(path)
        try:
            text = raw.decode()
        except UnicodeDecodeError:
            self.partial = True
            return
        parent = str(PurePosixPath(path).parent)
        saved = self.variables.get("CMAKE_CURRENT_LIST_DIR")
        self.variables["CMAKE_CURRENT_LIST_DIR"] = HERE + ("" if parent == "." else "/" + parent)
        try:
            self.within(conditions, lambda: self.run(list(commands(text)), folder, path, None, depth + 1))
        finally:
            if saved is None:
                self.variables.pop("CMAKE_CURRENT_LIST_DIR", None)
            else:
                self.variables["CMAKE_CURRENT_LIST_DIR"] = saved


def read(files: dict[str, bytes], systems: Any = ()) -> Optional[Reading]:
    """Follow the root CMakeLists.txt of a project. None when there is none.

    `systems` names the operating systems of the check's two build machines. Given, `if(MSVC)` is known:
    true when both are Windows (clang-cl, which takes Microsoft's command line), false when neither is.
    """
    if "CMakeLists.txt" not in files:
        return None
    reading = Reading(files, frozenset(systems))
    reading.variables.update(CMAKE_CURRENT_SOURCE_DIR=".", CMAKE_SOURCE_DIR=".", PROJECT_SOURCE_DIR=".")
    reading.variables.update(dict.fromkeys(BINARY_VARIABLES, BINARY))
    reading.file("CMakeLists.txt", "", 0, [])
    return reading


def runtime_executable(target: str, declaration: dict[str, Any]) -> Optional[str]:
    """Return the executable relative to the build tree for the worker's Release configuration."""
    runtime = declaration["runtime"]
    binary = declaration["binary"]
    output = runtime.get(RUNTIME[1], runtime.get(RUNTIME[0], ""))
    if output is None or any(c in output for c in ("$", "\\", ";")):
        return None
    if output.startswith("/") and output != BINARY and not output.startswith(BINARY + "/"):
        return None
    directory = posixpath.normpath(posixpath.join(binary, output))
    if directory != BINARY and not directory.startswith(BINARY + "/"):
        return None
    called = runtime.get(OUTPUT_NAME, target)
    if called is None or "/" in called:
        return None
    relative = posixpath.relpath(posixpath.join(directory, called or target), BINARY)
    if len(relative) > 180 or not all(
        re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.+ -]{0,63}", part) for part in relative.split("/")
    ):
        return None
    return relative


def test_name(arguments: list[str]) -> Optional[str]:
    """The name of a declared test when it is a plain one."""
    index = arguments.index("NAME") + 1 if "NAME" in arguments else 0
    return arguments[index] if index < len(arguments) and re.fullmatch(NAME, arguments[index]) else None


NO_EMULATOR = "${CMAKE_CROSSCOMPILING_EMULATOR}"


def command_of(arguments: list[str]) -> list[str]:
    """The command of a declared test, as CMake runs it on our build machines.

    jsoncpp writes `COMMAND ${CMAKE_CROSSCOMPILING_EMULATOR} $<TARGET_FILE:jsoncpp_test>`. The name is
    CMake's own, for a build made on one kind of machine to run on another through an emulator. Our builds
    are made on the machine they run on and set no such thing, so CMake drops the word. Everything that
    asks what a test runs asks here, so the plan and the list of checks read it the same way.
    """
    command = arguments[arguments.index("COMMAND") + 1 :] if "COMMAND" in arguments else arguments[1:]
    while command and command[0] == NO_EMULATOR:
        command = command[1:]
    return command


def test_program(
    arguments: list[str], executables: Optional[dict[str, Any]] = None, binary: Optional[str] = None
) -> Optional[str]:
    """The program a declared test runs.

    A test may run its program by path, the way cJSON does: `COMMAND "${CMAKE_CURRENT_BINARY_DIR}/cJSON_test"`.
    Given the project's programs, a path inside the build folder that is exactly where one of them is
    written names that program; any other path is left as written. `./parse_number`, as cJSON's unit
    tests write it, is counted from the test's own build folder, where CTest runs it.
    """
    command = command_of(arguments)
    if not command:
        return None
    target = re.fullmatch(r"\$<TARGET_FILE:([A-Za-z0-9_.+-]+)>", command[0])
    program = target[1] if target else command[0]
    if binary and program.startswith("./") and "WORKING_DIRECTORY" not in arguments:
        program = posixpath.join(binary, program[2:])
    if executables and program.startswith(BINARY + "/") and posixpath.normpath(program) == program:
        written = [n for n, d in executables.items() if runtime_executable(n, d) == program[len(BINARY) + 1 :]]
        if len(written) == 1:
            return written[0]
    return target[1] if target else command[0]


# Names CMake itself sets to describe the machine or the compiler, and the usual names for what a
# probe or a search found. A project's own switch is none of these.
NOT_SWITCHES = frozenset(
    "WIN32 MSVC MSVC_IDE APPLE UNIX LINUX BSD MINGW CYGWIN MSYS ANDROID IOS EMSCRIPTEN XCODE BORLAND WATCOM "
    "PROJECT_IS_TOP_LEVEL".split()
)
# What a search found is not a switch either. cJSON runs its tests under valgrind `if(MEMORYCHECK_COMMAND)`,
# the program CTest found; turned "on", every test ran a program called ON.
NOT_A_SWITCH = re.compile(
    r"HAVE_.+|.+_(?:FOUND|EXECUTABLE|LIBRARY|LIBRARIES|INCLUDE_DIRS?|COMPILER|VERSION|COMMAND|PROGRAM)"
)


SWITCH = r"[A-Za-z_][A-Za-z0-9_]{0,63}"


def switches(reading: Reading, conditions: list[str]) -> tuple[list[str], list[str]]:
    """The options to turn on so these conditions hold, and the conditions that cannot be met that way.

    Only `if(NAME)` is met by an option. `if(BUILD_TESTING)` already holds when the project includes
    CMake's CTest module, and an option the project declares ON needs nothing. `if(A AND B)` is A and B,
    when both are plain names.
    """
    on: list[str] = []
    unread: list[str] = []
    each: dict[str, None] = {}
    for condition in conditions:
        parts = condition.split(" AND ")
        plain = all(re.fullmatch(SWITCH, part) for part in parts)
        each.update(dict.fromkeys(parts if plain else [condition]))
    for condition in each:
        if not re.fullmatch(SWITCH, condition):
            unread.append(condition)
        elif condition == "PROJECT_IS_TOP_LEVEL" and "PROJECT_NAME" in reading.variables and not reading.nested_project:
            continue  # the project being built is the top one, and nothing below it says project() again
        elif reading.options.get(condition) or (condition == "BUILD_TESTING" and reading.ctest_module):
            continue
        elif reading.variables.get(condition, "").upper() in ("ON", "TRUE", "YES", "1"):
            continue
        elif condition.startswith(("CMAKE_", "VCPKG_", "CONAN_")) or condition in reading.variables:
            unread.append(condition)
        elif condition in NOT_SWITCHES or NOT_A_SWITCH.fullmatch(condition) or condition in reading.probed:
            # `if(WIN32)` asks what the machine is, and `if(HAVE_OFF64_T)` what a probe found. Turning
            # those "on" would tell a Linux build it is Windows. (Two real libraries showed this.)
            unread.append(condition)
        else:
            on.append(condition + "=ON")
    return on, unread
