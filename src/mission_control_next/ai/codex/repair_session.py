"""One tools-disabled Codex app-server turn. Status reads never start a turn.

Portsmith starts the Codex program and exchanges one JSON message per line with it: start a
session, ask one question, read events until the turn ends. The model works read-only and may
only write text; anything else ends the session. tests/standin_codex.py plays Codex's side.
"""

from collections.abc import Callable, Mapping, Sequence
import json
from pathlib import Path
import queue
import subprocess
import threading
import time
from typing import Any, Optional, Union

from mission_control_next.storage.identities import sha256
from mission_control_next.ai.shared.usage import thread_credits

Json = Any  # plain data as it travels to and from Codex
EVENT_LIMIT = 2 * 1024 * 1024  # the largest single message accepted from Codex, in bytes
TEXT_ONLY = ("userMessage", "agentMessage", "reasoning")  # the only kinds of item a turn may contain


class DeliveryError(ValueError):
    """Carry the delivery state needed to explain why a repair attempt stopped."""

    def __init__(self, state: str, message: str) -> None:
        self.state = state
        super().__init__(message)


def complete(
    argv: Sequence[str],
    env: Optional[Mapping[str, str]],
    cwd: Union[str, Path],
    model: str,
    instructions: str,
    schema: Json,
    payload: bytes,
    cancel: Optional[threading.Event],
    progress: Optional[Callable[..., None]],
    effort: str = "high",
) -> tuple[Json, dict[str, Json]]:
    """Ask Codex one question and return (its answer, what was used). Raises DeliveryError otherwise."""
    return _Session(argv, env, cwd, model, instructions, schema, payload, cancel, progress, effort).run()


class _Session:
    """One conversation with the Codex program, from starting it to shutting it down."""

    def __init__(
        self,
        argv: Sequence[str],
        env: Optional[Mapping[str, str]],
        cwd: Union[str, Path],
        model: str,
        instructions: str,
        schema: Json,
        payload: bytes,
        cancel: Optional[threading.Event],
        progress: Optional[Callable[..., None]],
        effort: str,
    ) -> None:
        self.cwd, self.model, self.instructions, self.schema = cwd, model, instructions, schema
        self.payload, self.cancel, self.progress, self.effort = payload, cancel, progress, effort
        self.started = time.monotonic()
        self.messages: queue.Queue[Json] = queue.Queue(maxsize=64)
        self.stop = threading.Event()
        self.diagnostics = bytearray()
        self.process = subprocess.Popen(
            argv, cwd=cwd, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE
        )
        if self.process.stdin is None or self.process.stdout is None or self.process.stderr is None:
            raise DeliveryError("connection_lost", "Codex could not be started with its three pipes.")
        self.to_codex, self.from_codex, self.codex_errors = self.process.stdin, self.process.stdout, self.process.stderr
        self.thread_id: Optional[str] = None
        self.turn_id: Optional[str] = None
        self.effective: Optional[str] = None
        self.final: dict[str, str] = {}
        self.usage: Json = {}
        self.events: list[dict[str, Json]] = []
        self.last = time.monotonic()
        self.probe: Optional[int] = None
        self.probe_at, self.next_probe = 0.0, 10
        self.readers = [
            threading.Thread(target=self._read, daemon=True),
            threading.Thread(target=self._read_errors, daemon=True),
        ]
        for reader in self.readers:
            reader.start()

    # ----- the two pipes coming back from Codex -----

    def _read(self) -> None:
        try:
            while not self.stop.is_set():
                line = self.from_codex.readline(EVENT_LIMIT + 1)
                if not line:
                    break
                if len(line) > EVENT_LIMIT:
                    raise DeliveryError("output_limit", "Codex app-server event exceeded 2097152 bytes.")
                value = json.loads(line)
                while not self.stop.is_set():
                    try:
                        self.messages.put(value, timeout=0.25)
                        break
                    except queue.Full:
                        pass
        except (ValueError, OSError) as error:
            self.messages.put(error)
        finally:
            if not self.stop.is_set():
                self.messages.put(None)

    def _read_errors(self) -> None:
        for chunk in iter(lambda: self.codex_errors.read(4096), b""):
            self.diagnostics.extend(chunk)
            del self.diagnostics[:-8192]

    # ----- talking to Codex -----

    def send(self, identifier: Optional[int], method: str, params: Json) -> None:
        packet = dict(method=method, params=params)
        if identifier is not None:
            packet["id"] = identifier
        try:
            self.to_codex.write((json.dumps(packet) + "\n").encode())
            self.to_codex.flush()
        except (OSError, ValueError) as error:
            raise DeliveryError(
                "connection_lost", "The Codex protocol connection closed while sending " + method + "."
            ) from error

    def note(self, state: str, **fields: Json) -> None:
        if self.progress:
            self.progress(state, **fields)

    # ----- the conversation -----

    def run(self) -> tuple[Json, dict[str, Json]]:
        try:
            self.send(
                1,
                "initialize",
                dict(clientInfo=dict(name="mission_control_next", version="1"), capabilities={"experimentalApi": True}),
            )
            while True:
                self._stop_if_canceled()
                try:
                    message = self.messages.get(timeout=0.3)
                except queue.Empty:
                    self._check_on_a_quiet_session()
                    continue
                if message is None:
                    raise DeliveryError(
                        "connection_lost",
                        "Codex closed its protocol stream before a completed turn. Diagnostic "
                        + sha256(bytes(self.diagnostics))[:16],
                    )
                if isinstance(message, Exception):
                    raise message
                self.last = time.monotonic()
                finished = self._handle(message)
                if finished is not None:
                    return finished
        finally:
            self._shut_down()

    def _stop_if_canceled(self) -> None:
        if self.cancel is not None and self.cancel.is_set():
            if self.thread_id and self.turn_id:
                self.send(8, "turn/interrupt", dict(threadId=self.thread_id, turnId=self.turn_id))
            raise DeliveryError("canceled", "The operator canceled this repair.")

    def _check_on_a_quiet_session(self) -> None:
        """After 30 quiet seconds ask Codex whether it is still there; give up if that goes unanswered too."""
        now = time.monotonic()
        if now - self.last > 30 and self.probe is None:
            self.probe = self.next_probe
            self.next_probe += 1
            self.probe_at = now
            if self.thread_id:
                self.send(self.probe, "thread/read", dict(threadId=self.thread_id, includeTurns=False))
            else:
                self.send(self.probe, "account/read", dict(refreshToken=False))
            self.note("Checking the current Codex session")
        if self.probe is not None and now - self.probe_at > 35 and now - self.last > 35:
            raise DeliveryError(
                "status_unavailable",
                "Codex stopped answering both the turn stream and the read-only status query. The attempt is blocked.",
            ) from None

    def _handle(self, message: dict[str, Json]) -> Optional[tuple[Json, dict[str, Json]]]:
        """Act on one message from Codex. Returns (answer, what was used) when the turn is over, else None."""
        method = message.get("method")
        ident = message.get("id")
        p = message.get("params") or {}
        if "error" in message:
            raise DeliveryError(
                "provider_error",
                "Codex rejected the "
                + ("status query" if ident == self.probe else "session request")
                + ": "
                + str(message["error"].get("message", "provider error"))[:400],
            )
        if ident == 1:
            self._start_the_thread()
        elif ident == 2:
            self._ask_the_question(message["result"])
        elif ident == 3:
            self.turn_id = message["result"]["turn"]["id"]
            self.note("Codex turn acknowledged", turn_id=self.turn_id)
        elif self.probe is not None and ident == self.probe:
            self.probe = None
            self.note("Codex session responded to its status check")
        elif method in ("model/rerouted", "model/reroute") and p.get("threadId") == self.thread_id:
            self.effective = p.get("toModel")
            self.note("Codex rerouted the model", reported_model=self.effective, model_source="Codex model/rerouted")
            self.events.append(dict(type="rerouted", model=self.effective))
        elif method == "thread/tokenUsage/updated" and p.get("threadId") == self.thread_id:
            self.usage = (p.get("tokenUsage") or {}).get("total", {})
        elif method in ("item/started", "item/completed") and p.get("threadId") == self.thread_id:
            self._note_item(method, p["item"])
        elif method == "turn/completed" and p.get("threadId") == self.thread_id:
            turn = p["turn"]
            if self.turn_id and turn["id"] != self.turn_id:
                return None
            return self._finish(turn)
        return None

    def _start_the_thread(self) -> None:
        self.send(None, "initialized", {})
        self.send(
            2,
            "thread/start",
            dict(
                cwd=str(self.cwd),
                model=self.model,
                ephemeral=True,
                sandbox="read-only",
                approvalPolicy="never",
                baseInstructions=self.instructions,
            ),
        )

    def _ask_the_question(self, result: dict[str, Json]) -> None:
        self.thread_id = result["thread"]["id"]
        self.effective = result.get("model")
        self.note(
            "Codex session started",
            thread_id=self.thread_id,
            reported_model=self.effective,
            model_source="Codex thread/start",
        )
        self.events.append(dict(type="session", thread=self.thread_id, model=self.effective))
        self.send(
            3,
            "turn/start",
            dict(
                threadId=self.thread_id,
                input=[dict(type="text", text=self.payload.decode(), text_elements=[])],
                outputSchema=self.schema,
                effort=self.effort,
            ),
        )

    def _note_item(self, method: str, item: dict[str, Json]) -> None:
        kind = item["type"]
        if kind not in TEXT_ONLY:
            raise DeliveryError(
                "unexpected_tool", "Codex returned an item outside the reviewed text-only policy: " + kind
            )
        if method == "item/completed" and kind == "agentMessage":
            self.final[item["id"]] = item.get("text", "")

    def _finish(self, turn: dict[str, Json]) -> tuple[Json, dict[str, Json]]:
        """The turn is over: refuse anything but a completed one, then return its last message as the answer."""
        if turn.get("status") != "completed":
            raise DeliveryError(
                "provider_incomplete",
                "Codex reported "
                + str(turn.get("status"))
                + ": "
                + str((turn.get("error") or {}).get("message", ""))[:400],
            )
        elapsed = time.monotonic() - self.started
        credits = self._credits_used()
        self.note("Codex turn completed", usage=self.usage, estimated_credits_micros=credits)
        raw = next(reversed(self.final.values()), "")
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
            model=self.effective,
            requested_model=self.model,
            reported_model=self.effective,
            model_source="Codex thread/start and model/rerouted",
            thread_id=self.thread_id,
            turn_id=turn["id"],
            usage=self.usage,
            estimated_credits_micros=credits,
            raw_reply=raw,
            elapsed_seconds=elapsed,
            events_sha256=sha256(json.dumps(self.events).encode()),
        )

    def _credits_used(self) -> Json:
        """Ask what the turn cost, for up to two seconds. A missing answer never discards a completed turn."""
        credits = None
        try:
            self.send(9, "account/usage/read", {"threadId": self.thread_id})
            deadline = time.monotonic() + 2
            while time.monotonic() < deadline:
                packet = self.messages.get(timeout=max(0, deadline - time.monotonic()))
                if not isinstance(packet, dict):
                    break
                if packet.get("id") == 9:
                    credits = thread_credits(packet.get("result") or {}, self.thread_id)
                    break
                if packet.get("method") == "thread/tokenUsage/updated":
                    update = packet.get("params") or {}
                    if update.get("threadId") == self.thread_id:
                        self.usage = (update.get("tokenUsage") or {}).get("total", self.usage)
        except (DeliveryError, queue.Empty):
            pass
        return credits

    def _shut_down(self) -> None:
        self.stop.set()
        try:
            self.to_codex.close()
        except OSError:
            pass
        if self.process.poll() is None:
            self.process.terminate()
        try:
            self.process.wait(timeout=4)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait()
        # The program has ended, so both readers reach the end of their pipe. Let them finish, then
        # release the pipes instead of leaving them open until Python gets round to it.
        for reader in self.readers:
            reader.join(timeout=2)
        for pipe in (self.from_codex, self.codex_errors):
            try:
                pipe.close()
            except OSError:
                pass
