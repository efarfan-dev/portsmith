"""Local server for the Portsmith redesign previews.

Serves the static previews, relays /api/* and /app/* to the running Portsmith
backend (so the chat can use its real explanation connection), and renders
speech on this Mac through /tts. Nothing here is reachable off the loopback
interface, and no text is sent anywhere except the local Portsmith backend.

    PYTHONPATH=src .venv/bin/python tests/design-previews/serve.py --port 57074 --app 56934
"""

import argparse
import os
import hashlib
import http.client
import io
import json
import mimetypes
import re
import subprocess
import tempfile
import threading
import wave
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REPO = ROOT.parent
# Private working files (the on-device voice model, the speech cache, saved replays, the weather
# place) are kept outside the app folder so the folder can be handed to someone else as it is.
# PORTSMITH_DEV_DATA names that outside folder. Without it, a ".local" folder beside the app is
# used; it is ignored by git and simply starts empty.
DEV_DATA = Path(os.environ.get("PORTSMITH_DEV_DATA") or REPO / ".local").expanduser()
KOKORO_DIR = DEV_DATA / "kokoro"
CACHE = DEV_DATA / "tts-cache"
KOKORO_VOICES = {
    "bm_george": "George",
    "bm_lewis": "Lewis",
    "bm_daniel": "Daniel (neural)",
    "bm_fable": "Fable",
}
# Tuned voices: weighted mixes of the installed British voices, rendered by the same on-device model.
# George carries the calm, measured delivery; Fable adds crisp, refined articulation; Lewis adds depth.
KOKORO_BLENDS = {
    "ps_core": ("Portsmith (tuned)", {"bm_george": 0.6, "bm_fable": 0.4}),
    "ps_core_deep": ("Portsmith (tuned, deeper)", {"bm_george": 0.6, "bm_lewis": 0.4}),
}
_blend_cache = {}
MAC_VOICES = {"Daniel": "Daniel (macOS)", "Reed (English (UK))": "Reed (macOS)", "Eddy (English (UK))": "Eddy (macOS)"}
MAX_TEXT = 1600

_kokoro = None
_kokoro_lock = threading.Lock()


def kokoro():
    """Make the local narration engine available to preview requests."""
    global _kokoro
    with _kokoro_lock:
        if _kokoro is None:
            # onnxruntime reports its use to Microsoft unless this is set before it is loaded.
            os.environ["ORT_DISABLE_TELEMETRY"] = "1"
            import numpy as np
            from kokoro_onnx import Kokoro

            pack = KOKORO_DIR / "voices.npz"
            if not pack.exists():
                voices = {
                    v: np.fromfile(KOKORO_DIR / (v + ".bin"), dtype=np.float32).reshape(-1, 1, 256)
                    for v in KOKORO_VOICES
                    if (KOKORO_DIR / (v + ".bin")).exists()
                }
                np.savez(pack, **voices)
            _kokoro = Kokoro(str(KOKORO_DIR / "model.onnx"), str(pack))
        return _kokoro


def phrases(text):
    """Split text into spoken phrases, each with the pause that follows it (seconds)."""
    text = re.sub(r"[*_`#>]", "", text).strip()
    out = []
    for paragraph in re.split(r"\n\s*\n|\n", text):
        paragraph = paragraph.strip()
        if not paragraph:
            continue
        sentences = re.split(r"(?<=[.!?…])\s+", paragraph)
        for sentence in sentences:
            parts = re.split(r"\s+[—–]\s+|;\s+", sentence)
            for index, part in enumerate(parts):
                part = part.strip()
                if part:
                    last = index == len(parts) - 1
                    out.append([part, 0.34 if last else 0.2])
        if out:
            out[-1][1] = 0.55
    if out:
        out[-1][1] = 0.0
    return out


def wav_bytes(samples, rate):
    """Package preview narration samples as playable WAV audio."""
    import numpy as np

    pcm = (np.clip(samples, -1, 1) * 32767).astype("<i2").tobytes()
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm)
    return buffer.getvalue()


def kokoro_style(engine, voice):
    """A voice name the model knows, or the mixed style for one of the tuned voices."""
    if voice not in KOKORO_BLENDS:
        return voice
    if voice not in _blend_cache:
        parts = KOKORO_BLENDS[voice][1]
        total = sum(parts.values())
        _blend_cache[voice] = sum(engine.get_voice_style(name) * (weight / total) for name, weight in parts.items())
    return _blend_cache[voice]


def synth_kokoro(text, voice, speed):
    """Produce preview narration with the selected local Kokoro voice."""
    import numpy as np

    engine = kokoro()
    voice = kokoro_style(engine, voice)
    chunks, rate = [], 24000
    for phrase, pause in phrases(text):
        samples, rate = engine.create(phrase, voice=voice, speed=speed, lang="en-gb")
        chunks.append(samples)
        if pause:
            chunks.append(np.zeros(int(rate * pause), dtype=np.float32))
    return wav_bytes(np.concatenate(chunks) if chunks else np.zeros(1, dtype=np.float32), rate)


def synth_mac(text, voice, speed):
    """Produce preview narration with an available macOS system voice."""
    spoken = " ".join(phrase + (" [[slnc %d]]" % int(pause * 1000) if pause else "") for phrase, pause in phrases(text))
    with tempfile.TemporaryDirectory() as directory:
        target = Path(directory) / "out.wav"
        subprocess.run(
            [
                "say",
                "-v",
                voice,
                "-r",
                str(int(178 * speed)),
                "--file-format=WAVE",
                "--data-format=LEI16@22050",
                "-o",
                str(target),
                "--",
                spoken,
            ],
            check=True,
            timeout=60,
            capture_output=True,
        )
        return target.read_bytes()


def available_mac_voices():
    """List the supported system voices available for preview narration."""
    try:
        listing = subprocess.run(["say", "-v", "?"], capture_output=True, text=True, timeout=10).stdout
    except (OSError, subprocess.SubprocessError):
        return {}
    names = {m.group(1).strip() for m in (re.match(r"(.+?)\s+en_GB\b", line) for line in listing.splitlines()) if m}
    found = {k: v for k, v in MAC_VOICES.items() if k in names}
    for name in sorted(names):  # Enhanced or Premium voices the user installs show up automatically.
        if ("Enhanced" in name or "Premium" in name) and name not in found:
            found[name] = name + " (macOS)"
    return found


class Handler(BaseHTTPRequestHandler):
    """Serve design previews and local narration requests to trusted clients."""

    server_version = "PortsmithPreviews/1"

    def log_message(self, fmt, *args):
        """Keep routine preview HTTP traffic out of the console."""
        pass

    def _trusted(self):
        host = self.headers.get("Host", "")
        allowed = {"127.0.0.1:%d" % self.server.port, "localhost:%d" % self.server.port}
        origin = self.headers.get("Origin")
        if host not in allowed or (origin and origin != "http://" + host):
            self.send_error(403, "Loopback only")
            return False
        return True

    def _send(self, status, body, content_type, extra=None):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for key, value in (extra or {}).items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(body)

    def _relay(self, path, body=None):
        connection = http.client.HTTPConnection("127.0.0.1", self.server.app_port, timeout=60)
        headers = {"Host": "127.0.0.1:%d" % self.server.app_port}
        for name in ("Content-Type", "X-Mission-Control-Session", "Accept"):
            if self.headers.get(name):
                headers[name] = self.headers[name]
        try:
            connection.request(self.command, path, body=body, headers=headers)
            response = connection.getresponse()
            data = response.read()
        except OSError:
            return self._send(502, b'{"error":"Portsmith is not running"}', "application/json")
        finally:
            connection.close()
        self._send(response.status, data, response.getheader("Content-Type", "application/octet-stream"))

    def do_GET(self):
        """Serve a requested preview asset or the available narration voices."""
        if not self._trusted():
            return
        path = self.path.split("?", 1)[0]
        if path.startswith("/api/"):
            return self._relay(self.path)
        if path.startswith("/app/"):
            return self._relay(self.path[4:])
        if path == "/tts/voices":
            voices = []
            if (KOKORO_DIR / "model.onnx").exists():
                have = {k for k in KOKORO_VOICES if (KOKORO_DIR / (k + ".bin")).exists()}
                voices += [
                    {"engine": "kokoro", "id": k, "name": name, "detail": "Tuned · on this Mac"}
                    for k, (name, parts) in KOKORO_BLENDS.items()
                    if set(parts) <= have
                ]
                voices += [
                    {"engine": "kokoro", "id": k, "name": v, "detail": "Neural · on this Mac"}
                    for k, v in KOKORO_VOICES.items()
                    if k in have
                ]
            voices += [
                {"engine": "mac", "id": k, "name": v, "detail": "macOS system voice"}
                for k, v in available_mac_voices().items()
            ]
            return self._send(200, json.dumps(voices).encode(), "application/json")
        if "\\" in path or ":" in path:  # on Windows this could name another computer
            return self._send(404, b"Not found", "text/plain")
        target = (ROOT / path.lstrip("/")).resolve()
        if target.is_dir():
            target = target / "index.html"
        if ROOT not in target.parents and target != ROOT or not target.is_file() or target.suffix == ".py":
            return self._send(404, b"Not found", "text/plain")
        kind = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
        if kind.startswith("text/") or kind in ("application/javascript",):
            kind += "; charset=utf-8"
        self._send(200, target.read_bytes(), kind)

    def do_POST(self):
        """Produce local narration for an accepted preview request."""
        if not self._trusted():
            return
        length = int(self.headers.get("Content-Length") or 0)
        if length > 300000:
            return self._send(413, b"Too large", "text/plain")
        body = self.rfile.read(length)
        path = self.path.split("?", 1)[0]
        if path.startswith("/api/"):
            return self._relay(self.path, body)
        if path == "/tts":
            try:
                request = json.loads(body)
                text = str(request["text"])[:MAX_TEXT]
                engine, voice = request["engine"], request["voice"]
                speed = min(max(float(request.get("speed", 1)), 0.7), 1.3)
            except (ValueError, KeyError, TypeError):
                return self._send(400, b"Bad request", "text/plain")
            key = hashlib.sha256(json.dumps([engine, voice, speed, text]).encode()).hexdigest()
            cached = CACHE / (key + ".wav")
            if cached.exists():
                return self._send(200, cached.read_bytes(), "audio/wav")
            try:
                if engine == "kokoro" and (voice in KOKORO_VOICES or voice in KOKORO_BLENDS):
                    audio = synth_kokoro(text, voice, speed)
                elif engine == "mac" and voice in available_mac_voices():
                    audio = synth_mac(text, voice, speed)
                else:
                    return self._send(400, b"Unknown voice", "text/plain")
            except Exception as error:  # Report synthesis failures to the page instead of hanging.
                return self._send(500, str(error).encode(), "text/plain")
            CACHE.mkdir(parents=True, exist_ok=True)
            cached.write_bytes(audio)
            return self._send(200, audio, "audio/wav")
        self._send(404, b"Not found", "text/plain")


def main():
    """Start the loopback server for design previews and narration."""
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--port", type=int, default=57074)
    cli.add_argument("--app", type=int, default=56934, help="Port of the running Portsmith backend")
    args = cli.parse_args()
    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    server.port, server.app_port = args.port, args.app
    print("Portsmith previews on http://127.0.0.1:%d/" % args.port, flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
