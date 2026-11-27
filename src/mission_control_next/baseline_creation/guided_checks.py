"""Build and curate the bounded input plan shown in the guided workbench."""

from typing import Any, Iterator
from copy import deepcopy
import re

from mission_control_next.github import wire

MINIMUM = 5
MAXIMUM = 10


def declarations(plan: dict) -> dict:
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


def cases(plan: dict) -> list:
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
        command = args[args.index("COMMAND") + 1 :]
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
    keep = set(ids)
    retained = []
    declared = declarations(plan)
    for check in plan["checks"]:
        if check["command"][0] == "{ctest}" and declared:
            names = [name for name in declared if "ctest:" + name in keep]
            if names:
                source_tests = [t for t in plan["inspection"]["tests"]["declarations"] if t["system"] == "ctest"]
                full_suite = names == list(declared) and len(source_tests) == len(names)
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
    plan = deepcopy(original)
    rows = cases(plan)
    if not plan.get("check_policy"):
        select(plan, [row["id"] for row in rows[:MAXIMUM]])
    while len(cases(plan)) < MINIMUM:
        add_case(plan, files)
    rows = cases(plan)
    if operation == "baseline_generate":
        if len(rows) >= MAXIMUM:
            raise ValueError("A baseline can contain up to ten checks.")
        add_case(plan, files)
    if operation == "baseline_delete":
        if len(rows) <= MINIMUM:
            raise ValueError("Keep at least five baseline checks.")
        if identifier not in {row["id"] for row in rows}:
            raise ValueError("Choose a check from the current plan.")
        select(plan, [row["id"] for row in rows if row["id"] != identifier])
    plan["check_policy"] = 1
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
