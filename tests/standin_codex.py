"""a stand-in for the Codex program, for self-tests of Portsmith's live session with it.

Portsmith talks to Codex by starting it and swapping one JSON message per line. run as a program,
this file plays Codex's side from a script, so the session can be checked start to finish with no
Codex sign-in, network or model.

    python standin_codex.py SCENARIO

the scenario says how this "Codex" acts: answers properly, tries a tool, gets cut off, and so on.
each is a situation Portsmith has to handle.
"""

import json
import sys

ANSWER = {"decision": "patch", "explanation": "Stand-in answer.", "edits": []}
THREAD, TURN = "thread-1", "turn-1"


def say(**message):
    sys.stdout.write(json.dumps(message) + "\n")
    sys.stdout.flush()


def event(method, **params):
    say(method=method, params=dict(params, threadId=THREAD))


def answer_the_turn(scenario):
    """everything Codex sends after it's taken the question."""
    if scenario == "reroutes":
        event("model/rerouted", toModel="stand-in-fallback")
    if scenario == "uses_a_tool":
        event("item/started", item={"id": "i0", "type": "commandExecution"})
        return
    event("item/started", item={"id": "i1", "type": "reasoning"})
    event("item/completed", item={"id": "i1", "type": "reasoning"})
    text = '{"decision": "patch", "explanat' if scenario == "cut_off_answer" else json.dumps(ANSWER)
    event("item/completed", item={"id": "i2", "type": "agentMessage", "text": text})
    event("thread/tokenUsage/updated", tokenUsage={"total": {"inputTokens": 120, "outputTokens": 30}})
    if scenario == "hangs_up":
        sys.exit(0)
    status = "failed" if scenario == "turn_fails" else "completed"
    turn = {"id": TURN, "status": status}
    if status == "failed":
        turn["error"] = {"message": "the model stopped early"}
    event("turn/completed", turn=turn)


def main():
    scenario = sys.argv[1] if len(sys.argv) > 1 else "answers"
    for line in sys.stdin:
        message = json.loads(line)
        method, identifier = message.get("method"), message.get("id")
        if method == "initialize":
            say(id=identifier, result={"serverInfo": {"name": "stand-in"}})
        elif method == "thread/start":
            if scenario == "refuses":
                say(id=identifier, error={"message": "this account may not use that model"})
                continue
            say(id=identifier, result={"thread": {"id": THREAD}, "model": message["params"]["model"]})
        elif method == "turn/start":
            say(id=identifier, result={"turn": {"id": TURN}})
            if scenario != "never_answers":
                answer_the_turn(scenario)
        elif method == "turn/interrupt":
            say(id=identifier, result={})
        elif method == "account/usage/read" and scenario != "no_billing_answer":
            say(id=identifier, result={})


if __name__ == "__main__":
    main()
