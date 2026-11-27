"""A stand-in for the Claude Code program, for checks of Portsmith's session with it.

Portsmith starts Claude Code with its tools switched off, hands it one request, and reads back a
stream of JSON events. Run as a program, this file plays Claude Code's side from a script:

    python standin_claude.py SCENARIO [the options Portsmith passes to Claude Code]

It also refuses to start if Portsmith ever asked for tools, more than one turn, or permission
prompts, so a check fails the moment those protections are loosened.
"""

import json
import sys

ANSWER = {"decision": "patch", "explanation": "Stand-in answer.", "edits": []}


def option(arguments, name):
    return arguments[arguments.index(name) + 1] if name in arguments else None


def say(**event):
    sys.stdout.write(json.dumps(event) + "\n")
    sys.stdout.flush()


def main():
    scenario, arguments = sys.argv[1], sys.argv[2:]
    locked_down = (
        option(arguments, "--tools") == ""
        and option(arguments, "--max-turns") == "1"
        and option(arguments, "--permission-mode") == "dontAsk"
        and option(arguments, "--mcp-config") == '{"mcpServers":{}}'
        and "--no-session-persistence" in arguments
    )
    if not locked_down:
        sys.stderr.write("stand-in Claude: started without the reviewed restrictions\n")
        return 3
    sys.stdin.buffer.read()  # the request
    if scenario == "stops":
        sys.stderr.write("stand-in Claude: no access to that model\n")
        return 1
    if scenario == "garbage":
        sys.stdout.write("this is not a stream of events\n")
        return 0
    model = option(arguments, "--model")
    usage = {"input_tokens": 120, "output_tokens": 30}
    say(
        type="system",
        subtype="init",
        model="some-other-model" if scenario == "other_model" else model,
        tools=["Bash"] if scenario == "tools_enabled" else [],
        mcp_servers=[],
    )
    content = [{"type": "thinking", "thinking": "..."}, {"type": "text", "text": json.dumps(ANSWER)}]
    if scenario == "uses_a_tool":
        content.insert(1, {"type": "tool_use", "name": "Bash", "input": {"command": "ls"}})
    say(type="assistant", message={"id": "msg_1", "model": model, "content": content, "usage": usage})
    text = json.dumps(ANSWER)
    if scenario == "fenced":
        text = "```json\n" + text + "\n```"
    if scenario == "talks_first":
        text = (
            "Understood. Here is the narrower change you asked for:\n\n```json\n"
            + text
            + "\n```\n\nOnly one file is edited."
        )
    if scenario == "talks_first_no_fence":
        text = "Understood, only that file:\n" + text
    if scenario == "two_answers":
        text = "```json\n" + text + "\n```\nor\n```json\n" + text + "\n```"
    if scenario == "only_talks":
        text = "I cannot produce that change."
    if scenario == "says_nothing":
        text = ""
    if scenario == "cut_off":
        text = text[:25]
    say(
        type="result",
        subtype="success",
        is_error=scenario == "reports_an_error",
        result=text,
        total_cost_usd=0.0123,
        usage=usage,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
