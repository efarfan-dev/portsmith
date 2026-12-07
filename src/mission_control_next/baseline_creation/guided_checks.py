"""Build and curate the bounded input plan shown in the guided workbench."""

from typing import Any, Iterator
from copy import deepcopy
import re

from mission_control_next.baseline_creation import cmake_reading
from mission_control_next.github import wire

MINIMUM = 5
MAXIMUM = 10


def declarations(plan: dict) -> dict:
    """Index source-declared tests so the review can distinguish them from suggested checks."""
    result: dict[Any, Any] = {}
    for entry in plan["inspection"]["tests"]["declarations"]:
        if entry["system"] != "ctest":
            continue
        args = entry["arguments"]
        index = args.index("NAME") + 1 if "NAME" in args else 0
        if index >= len(args) or not re.fullmatch(r"[A-Za-z0-9_.+:-]{1,96}", args[index]):
            continue
        result.setdefault(args[index], entry)
    return result


def runs_its_test_program(plan: dict) -> bool:
    """True when the check is the project's own test program, which CTest does not know about.

    The project's test files must be known too: they are what makes an error exit a failed test
    (see observations.summarize) instead of something the program is simply allowed to do.
    """
    target = (plan.get("configuration") or {}).get("build", {}).get("target")
    return bool(target and plan.get("test_run") == target and plan.get("existing_test_files"))


def own_tests_only(plan: dict) -> bool:
    """True when the program that is built is the project's own test program.

    A library has no program of its own: what is built and run is its test runner, and every
    declared test runs it. Its checks are then those tests and nothing else. Feeding a test runner
    made-up input, the way a command-line program is probed, would only add checks that mean nothing.
    """
    declared = declarations(plan)
    target = (plan.get("configuration") or {}).get("build", {}).get("target")
    if runs_its_test_program(plan):
        return True
    # Either the build files say so (the program is only built together with the tests), or the
    # project keeps its tests in files of their own. A program that is the project's product and is
    # also run by its tests is neither, and keeps its input checks.
    if not declared or not target or not (plan.get("test_program") == target or plan.get("existing_test_files")):
        return False
    if plan.get("test_programs"):
        # Several programs, each run by a test: every one is a test runner. A test that runs one of them
        # through another tool (xml.c runs two of its four under valgrind) is still the project's own test.
        return True
    for entry in declared.values():
        # As the plan reads it: without CMake's emulator word in front (jsoncpp), or its made-up input
        # checks would be added to a test program again.
        command = cmake_reading.command_of(entry["arguments"])
        if not command or command[0] not in (target, "$<TARGET_FILE:" + target + ">"):
            return False
    return True


def most(plan: dict) -> int:
    """The most checks this plan may have.

    Only a library's own tests can be more than ten, and only when the plan was made for a build
    helper that runs more (see allow_more_tests). A plan saved before that has no limit of its own
    and keeps ten. Checks with made-up input stay at ten: they are what a kit for another computer
    can hold (portable_format.py, which must not change).
    """
    return plan.get("check_limit", MAXIMUM) if own_tests_only(plan) else MAXIMUM


def allow_more_tests(plan: dict, allowed: int) -> None:
    """Record a new plan's higher limit. A plan that cannot use it is left exactly as it was."""
    if allowed > MAXIMUM and len(declarations(plan)) > MAXIMUM and own_tests_only(plan):
        plan["check_limit"] = allowed


def add_own_test(plan: dict) -> None:
    """Select the next of the project's own tests that is not yet a check."""
    if runs_its_test_program(plan):
        raise ValueError("The project has one test program, and it is already the check.")
    declared = list(declarations(plan))
    chosen = {row["name"] for row in cases(plan) if row["id"].startswith("ctest:")}
    later = next((name for name in declared if name not in chosen), None)
    if later is None:
        raise ValueError("Every one of the project's tests is already a check.")
    select(plan, ["ctest:" + name for name in declared if name in chosen or name == later])


def cases(plan: dict) -> list:
    """Present declared, selected, and available cases for the baseline check review."""
    declared = declarations(plan)
    rows = []
    for check in plan["checks"]:
        cmd = check["command"]
        if cmd[0] == "{ctest}" and declared:
            for name in cmd[1:] or declared:
                entry = declared[name]
                rows.append(dict(id="ctest:" + name, name=name, path=entry["path"], line=entry.get("line")))
        else:
            rows.append(
                dict(
                    id="input:" + check["name"],
                    name=check["name"],
                    behavior=check["behavior"],
                    command=cmd,
                    stdin=check["inputs"]["stdin"],
                )
            )
    return rows


def candidates(plan: dict, files: dict) -> Iterator[Any]:
    """Prefer variations of declared executable arguments over generic stream probes."""
    target = (plan.get("configuration") or {}).get("build", {}).get("target")
    seeds = []
    for entry in declarations(plan).values():
        args = entry["arguments"]
        if "COMMAND" not in args:
            continue
        command = cmake_reading.command_of(args)
        if command and target and command[0] in (target, "$<TARGET_FILE:" + target + ">"):
            if all(re.fullmatch(r"[-+.a-zA-Z0-9_]{1,64}", a) for a in command[1:]):
                seeds.append(command[1:])
    for seed in seeds:
        for index, arg in enumerate(seed):
            if not re.fullmatch(r"-?\d{1,8}", arg):
                continue
            for delta in (1, -1, 2, -2, 3, 4, 5, 6, 7, 8):
                args = seed.copy()
                args[index] = str(int(arg) + delta)
                if args not in seeds:
                    yield args, "", "Observe the declared command with argument %d set to %s." % (
                        index + 1,
                        args[index],
                    )
    # Some CMake tests pass a literal through a wrapper to the tested executable.
    # Derive the input variable from the wrapper itself; expected values are never inputs.
    wrappers = [raw.decode(errors="replace") for path, raw in files.items() if path.endswith(".cmake")]
    variables = {
        match
        for script in wrappers
        for match in re.findall(
            r'execute_process\s*\(\s*COMMAND\s+"?\$\{\w+\}"?\s+"?\$\{(\w+)\}"?\s+RESULT_VARIABLE', script, re.I
        )
    }
    for variable in sorted(variables):
        prefix = "-D" + variable + "="
        samples = {
            arg[len(prefix) :]
            for entry in declarations(plan).values()
            for arg in entry["arguments"]
            if arg.startswith(prefix)
        }
        if samples and all(re.fullmatch(r"(?:[0-9A-Fa-f]{2})+", arg) for arg in samples):
            for data in ("01", "7F", "81", "FE", "00FF", "FF01", "8080", "7F01", "010203", "FFFFFFFF"):
                if data not in samples:
                    yield [data], "", "Observe " + variable.lower() + " input " + data + "."
    for name, data in [
        ("end of input", ""),
        ("a blank line", "\n"),
        ("zero", "0\n"),
        ("one", "1\n"),
        ("a negative value", "-1\n"),
        ("two numbers", "1 2\n"),
        ("multiple lines", "1\n2\n"),
        ("text", "abc\n"),
        ("whitespace", " \t\n"),
        ("an unterminated line", "1"),
        ("a decimal", "0.5\n"),
    ]:
        yield [], data, "Observe program output and exit status with " + name + " on standard input."


def add_case(plan: dict, files: dict) -> None:
    """Add a distinct input to give an executable another useful check."""
    used = {(tuple(c["command"]), c["inputs"]["stdin"]) for c in plan["checks"]}
    names = {c["name"] for c in plan["checks"]} | set(declarations(plan))
    for i, (args, stdin, purpose) in enumerate(candidates(plan, files), 1):
        name = "input_" + str(i)
        command = ["{program}", *args]
        if name not in names and (tuple(command), stdin) not in used:
            plan["checks"].append(dict(name=name, command=command, inputs={"stdin": stdin}, behavior=purpose))
            return
    raise ValueError("No additional distinct input is available for this plan.")


def select(plan: dict, ids: list) -> None:
    """Retain the owner's selected checks so only approved cases run."""
    keep = set(ids)
    retained = []
    declared = declarations(plan)
    for check in plan["checks"]:
        if check["command"][0] == "{ctest}" and declared:
            names = [name for name in declared if "ctest:" + name in keep]
            if names:
                source_tests = [t for t in plan["inspection"]["tests"]["declarations"] if t["system"] == "ctest"]
                # Tests built only for another system are named out: the other machine would run them too,
                # and its list of tests would then never match this one's.
                whole = names == list(declared) and len(source_tests) == len(names)
                full_suite = whole and not plan.get("tests_elsewhere")
                command = ["{ctest}"] if full_suite else ["{ctest}", *names]
                retained.append(
                    dict(
                        check,
                        command=command,
                        behavior="Run the selected project tests." if command[1:] else check["behavior"],
                    )
                )
        elif "input:" + check["name"] in keep:
            retained.append(check)
    plan["checks"] = retained


def prepare(original: dict, files: dict, operation: Any = None, identifier: Any = None) -> Any:
    """Apply the owner's case selections and additions to a copy of the proposed plan."""
    plan = deepcopy(original)
    rows = cases(plan)
    maximum = most(plan)
    if not plan.get("check_policy"):
        select(plan, [row["id"] for row in rows[:maximum]])
    own = own_tests_only(plan)
    minimum = 1 if own else MINIMUM
    while len(cases(plan)) < minimum:
        add_case(plan, files)
    rows = cases(plan)
    if operation == "baseline_generate":
        if len(rows) >= maximum:
            raise ValueError("A baseline can contain up to %s checks." % ("ten" if maximum == MAXIMUM else maximum))
        if own:
            add_own_test(plan)
        else:
            add_case(plan, files)
    if operation == "baseline_delete":
        if len(rows) <= minimum:
            raise ValueError(
                "Keep at least one of the project's tests." if own else "Keep at least five baseline checks."
            )
        if identifier not in {row["id"] for row in rows}:
            raise ValueError("Choose a check from the current plan.")
        select(plan, [row["id"] for row in rows if row["id"] != identifier])
    plan["check_policy"] = 1
    if own:
        plan["own_tests_only"] = True
    plan["baseline_cases"] = cases(plan)
    plan["commands"] = []
    if plan.get("configuration") and plan.get("original") in wire.PLATFORMS:
        try:
            plan["commands"] = wire.steps(
                files, plan["configuration"], plan["checks"], wire.PLATFORMS[plan["original"]], "original"
            )
        except ValueError as error:
            if str(error) not in plan["missing_configuration"]:
                plan["missing_configuration"].append(str(error))
    return plan
