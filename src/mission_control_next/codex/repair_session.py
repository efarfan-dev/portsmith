"""One tools-disabled Codex app-server turn. Status reads never start a turn."""

import json
import queue
import subprocess
import threading
import time
from mission_control_next.storage.identities import sha256
from mission_control_next.providers.usage import thread_credits


class DeliveryError(ValueError):
    def __init__(self, state, message):
        self.state = state
        super().__init__(message)


def complete(argv, env, cwd, model, instructions, schema, payload, cancel, progress, effort="high"):
    started = time.monotonic()
    messages = queue.Queue(maxsize=64)
    stop = threading.Event()
    diagnostics = bytearray()
    process = subprocess.Popen(
        argv, cwd=cwd, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE
    )

    def read():
        try:
            while not stop.is_set():
                line = process.stdout.readline(2 * 1024 * 1024 + 1)
                if not line:
                    break
                if len(line) > 2 * 1024 * 1024:
                    raise DeliveryError("output_limit", "Codex app-server event exceeded 2097152 bytes.")
                value = json.loads(line)
                while not stop.is_set():
                    try:
                        messages.put(value, timeout=0.25)
                        break
                    except queue.Full:
                        pass
        except (ValueError, OSError) as error:
            messages.put(error)
        finally:
            if not stop.is_set():
                messages.put(None)

    def read_errors():
        for chunk in iter(lambda: process.stderr.read(4096), b""):
            diagnostics.extend(chunk)
            del diagnostics[:-8192]

    threading.Thread(target=read, daemon=True).start()
    threading.Thread(target=read_errors, daemon=True).start()

    def send(identifier, method, params):
        packet = dict(method=method, params=params)
        if identifier is not None:
            packet["id"] = identifier
        try:
            process.stdin.write((json.dumps(packet) + "\n").encode())
            process.stdin.flush()
        except (OSError, ValueError) as error:
            raise DeliveryError(
                "connection_lost", "The Codex protocol connection closed while sending " + method + "."
            ) from error

    thread_id = turn_id = effective = None
    final = {}
    usage = {}
    events = []
    last = time.monotonic()
    probe = None
    next_probe = 10

    def note(state, **fields):
        if progress:
            progress(state, **fields)

    try:
        send(
            1,
            "initialize",
            dict(clientInfo=dict(name="mission_control_next", version="1"), capabilities={"experimentalApi": True}),
        )
        while True:
            if cancel is not None and cancel.is_set():
                if thread_id and turn_id:
                    send(8, "turn/interrupt", dict(threadId=thread_id, turnId=turn_id))
                raise DeliveryError("canceled", "The operator canceled this repair.")
            try:
                msg = messages.get(timeout=0.3)
            except queue.Empty:
                now = time.monotonic()
                if now - last > 30 and probe is None:
                    probe = next_probe
                    next_probe += 1
                    probe_at = now
                    if thread_id:
                        send(probe, "thread/read", dict(threadId=thread_id, includeTurns=False))
                    else:
                        send(probe, "account/read", dict(refreshToken=False))
                    note("Checking the current Codex session")
                if probe is not None and now - probe_at > 35 and now - last > 35:
                    raise DeliveryError(
                        "status_unavailable",
                        "Codex stopped answering both the turn stream and the read-only status query. The attempt is blocked.",
                    ) from None
                continue
            if msg is None:
                raise DeliveryError(
                    "connection_lost",
                    "Codex closed its protocol stream before a completed turn. Diagnostic "
                    + sha256(bytes(diagnostics))[:16],
                )
            if isinstance(msg, Exception):
                raise msg
            last = time.monotonic()
            method = msg.get("method")
            ident = msg.get("id")
            p = msg.get("params") or {}
            if "error" in msg:
                raise DeliveryError(
                    "provider_error",
                    "Codex rejected the "
                    + ("status query" if ident == probe else "session request")
                    + ": "
                    + str(msg["error"].get("message", "provider error"))[:400],
                )
            if ident == 1:
                send(None, "initialized", {})
                send(
                    2,
                    "thread/start",
                    dict(
                        cwd=str(cwd),
                        model=model,
                        ephemeral=True,
                        sandbox="read-only",
                        approvalPolicy="never",
                        baseInstructions=instructions,
                    ),
                )
            elif ident == 2:
                result = msg["result"]
                thread_id = result["thread"]["id"]
                effective = result.get("model")
                note(
                    "Codex session started",
                    thread_id=thread_id,
                    reported_model=effective,
                    model_source="Codex thread/start",
                )
                events.append(dict(type="session", thread=thread_id, model=effective))
                send(
                    3,
                    "turn/start",
                    dict(
                        threadId=thread_id,
                        input=[dict(type="text", text=payload.decode(), text_elements=[])],
                        outputSchema=schema,
                        effort=effort,
                    ),
                )
            elif ident == 3:
                turn_id = msg["result"]["turn"]["id"]
                note("Codex turn acknowledged", turn_id=turn_id)
            elif probe is not None and ident == probe:
                probe = None
                note("Codex session responded to its status check")
            elif method in ("model/rerouted", "model/reroute") and p.get("threadId") == thread_id:
                effective = p.get("toModel")
                note("Codex rerouted the model", reported_model=effective, model_source="Codex model/rerouted")
                events.append(dict(type="rerouted", model=effective))
            elif method == "thread/tokenUsage/updated" and p.get("threadId") == thread_id:
                usage = (p.get("tokenUsage") or {}).get("total", {})
            elif method in ("item/started", "item/completed") and p.get("threadId") == thread_id:
                item = p["item"]
                kind = item["type"]
                if kind not in ("userMessage", "agentMessage", "reasoning"):
                    raise DeliveryError(
                        "unexpected_tool", "Codex returned an item outside the reviewed text-only policy: " + kind
                    )
                if method == "item/completed" and kind == "agentMessage":
                    final[item["id"]] = item.get("text", "")
            elif method == "turn/completed" and p.get("threadId") == thread_id:
                turn = p["turn"]
                if turn_id and turn["id"] != turn_id:
                    continue
                if turn.get("status") != "completed":
                    raise DeliveryError(
                        "provider_incomplete",
                        "Codex reported "
                        + str(turn.get("status"))
                        + ": "
                        + str((turn.get("error") or {}).get("message", ""))[:400],
                    )
                # A missing optional billing read must never discard a completed turn.
                elapsed = time.monotonic() - started
                credits = None
                try:
                    send(9, "account/usage/read", {"threadId": thread_id})
                    deadline = time.monotonic() + 2
                    while time.monotonic() < deadline:
                        packet = messages.get(timeout=max(0, deadline - time.monotonic()))
                        if not isinstance(packet, dict):
                            break
                        if packet.get("id") == 9:
                            credits = thread_credits(packet.get("result") or {}, thread_id)
                            break
                        if packet.get("method") == "thread/tokenUsage/updated":
                            update = packet.get("params") or {}
                            if update.get("threadId") == thread_id:
                                usage = (update.get("tokenUsage") or {}).get("total", usage)
                except (DeliveryError, queue.Empty):
                    pass
                note("Codex turn completed", usage=usage, estimated_credits_micros=credits)
                raw = next(reversed(final.values()), "")
                try:
                    reply = json.loads(raw)
                except ValueError as error:
                    raise DeliveryError(
                        "invalid_output",
                        "Codex completed the turn but its final message was incomplete JSON ("
                        + str(len(raw.encode()))
                        + " bytes).",
                    ) from error
                return reply, dict(
                    model=effective,
                    requested_model=model,
                    reported_model=effective,
                    model_source="Codex thread/start and model/rerouted",
                    thread_id=thread_id,
                    turn_id=turn["id"],
                    usage=usage,
                    estimated_credits_micros=credits,
                    raw_reply=raw,
                    elapsed_seconds=elapsed,
                    events_sha256=sha256(json.dumps(events).encode()),
                )
    finally:
        stop.set()
        try:
            process.stdin.close()
        except OSError:
            pass
        if process.poll() is None:
            process.terminate()
        try:
            process.wait(timeout=4)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
