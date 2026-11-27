"""A stand-in for Claude's own web address, for testing Portsmith's direct connection (an API key, no Claude Code).

It is a small web server on this computer only. It records what Portsmith sent and answers with a
stream of events in the same form the real service uses, playing one scenario per server.
"""

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ANSWER = {"decision": "patch", "explanation": "Stand-in answer.", "edits": []}


def events(scenario, model):
    text = "I cannot do that." if scenario == "not_json" else json.dumps(ANSWER)
    yield {
        "type": "message_start",
        "message": {
            "id": "msg_1",
            "model": "some-other-model" if scenario == "other_model" else model,
            "content": [],
            "usage": {"input_tokens": 120},
        },
    }
    index = 0
    if scenario == "thinks_first":
        yield {"type": "content_block_start", "index": 0, "content_block": {"type": "thinking", "thinking": ""}}
        yield {"type": "content_block_delta", "index": 0, "delta": {"type": "thinking_delta", "thinking": "..."}}
        yield {"type": "content_block_stop", "index": 0}
        index = 1
    if scenario == "uses_a_tool":
        yield {"type": "content_block_start", "index": index, "content_block": {"type": "tool_use", "name": "bash"}}
    yield {"type": "content_block_start", "index": index, "content_block": {"type": "text", "text": ""}}
    for start in range(0, len(text), 16):
        yield {
            "type": "content_block_delta",
            "index": index,
            "delta": {"type": "text_delta", "text": text[start : start + 16]},
        }
    if scenario == "too_much":
        for _ in range(6):
            yield {"type": "content_block_delta", "index": index, "delta": {"type": "text_delta", "text": "x" * 100000}}
    yield {"type": "content_block_stop", "index": index}
    if scenario == "reports_an_error":
        yield {"type": "error", "error": {"type": "overloaded_error"}}
        return
    if scenario == "cut_off":
        return
    reason = "max_tokens" if scenario == "runs_out" else "end_turn"
    yield {"type": "message_delta", "delta": {"stop_reason": reason}, "usage": {"output_tokens": 30}}
    yield {"type": "message_stop"}


class StandInClaudeAPI:
    REFUSALS = {"unauthorized": 401, "rate_limited": 429, "broken": 500}

    def __init__(self, scenario="answers", send_elsewhere=None):
        self.scenario, self.requests = scenario, []
        stand_in = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_POST(self):
                body = self.rfile.read(int(self.headers.get("Content-Length", "0")))
                stand_in.requests.append(
                    {"path": self.path, "headers": dict(self.headers.items()), "body": json.loads(body)}
                )
                if scenario in stand_in.REFUSALS:
                    self.send_response(stand_in.REFUSALS[scenario])
                    self.end_headers()
                    return
                if scenario == "redirects":
                    self.send_response(302)
                    self.send_header("Location", send_elsewhere)
                    self.end_headers()
                    return
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("request-id", "req_stand_in_1")
                self.end_headers()
                for event in events(scenario, stand_in.requests[-1]["body"]["model"]):
                    self.wfile.write(
                        b"event: " + event["type"].encode() + b"\ndata: " + json.dumps(event).encode() + b"\n\n"
                    )
                    self.wfile.flush()

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.address = "http://127.0.0.1:%d/v1" % self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()
