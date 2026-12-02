"""Turn text into speech in a process of its own. Started only by `voice.py`.

Each line it reads is one piece of text, as JSON. It answers with the clip's length in four bytes,
then the clip itself (a WAV). A length of zero means that this text could not be spoken. It ends
when Portsmith closes the pipe, which also happens if Portsmith itself stops.

The voice is "Portsmith (tuned)": George for the calm delivery, and Fable for clear words.
"""

import importlib
import io
import json
import os
from pathlib import Path
import re
import sys
from typing import Any, BinaryIO, Callable
import wave

STYLE = (("bm_george", 0.6), ("bm_fable", 0.4))
SPEED = 0.95
RATE = 24000
# The chat is drawing while it speaks. On our Mac, four threads made exactly the same sound as the
# package's own choice (18 cores), with 30% less processor time. Two made a different sound.
THREADS = 4
# onnxruntime's own switch for its reports to Microsoft (see Privacy.md in that package). They are
# on by default. It must be set before the package is loaded: we checked version 1.32 on a Mac.
QUIET = {"ORT_DISABLE_TELEMETRY": "1"}
SAID = (
    (r"\be\.g\.,?", "for example"),
    (r"\bi\.e\.,?", "that is"),
    (r"(\.(?:c|cc|cpp|cxx|h|hh|hpp|txt|cmake)):(\d+)\b", r"\1, line \2"),  # test.cpp:170
    (r"(?<=[A-Za-z0-9]{2})\.(?=[A-Za-z])", " dot "),
    (r"\b(\d{1,2}):00(?=\s*[AaPp]\.?[Mm])", r"\1"),
    (r"\b(\d{1,2}):(?=[0-5]\d\b)", r"\1 "),
    (r"\bx86[-_ ]64\b", "x86 64"),
    (r"\s+[–—-]\s+", " — "),
)


def spoken(text: str) -> str:
    """Write text the way a person would say it, so the voice has no reason to stop mid-sentence.

    The voice pauses at every full stop and colon, also the ones in "test.cpp" and "2:23".
    """
    lines = []
    for line in re.sub(r"(?m)^\s*```.*$", "", text).split("\n"):
        line = re.sub(r"^\s*(?:[-•+*>]\s+|#+\s*)+", "", line)
        line = re.sub(r"(?<=[A-Za-z0-9])_(?=[A-Za-z0-9])", " ", line)
        line = re.sub(r"[*_`#>]", "", re.sub(r"\s*(?:→|->)\s*", " to ", line)).strip()
        for pattern, words in SAID:
            line = re.sub(pattern, words, line)
        if any(c.isalnum() for c in line):
            lines.append(line if re.search(r"[.!?…:;,–—][\"”’)\]]*$", line) else line + ".")
    return " ".join(lines)


def wav(samples: bytes) -> bytes:
    """Wrap 16-bit samples as a sound file the browser can play."""
    made = io.BytesIO()
    with wave.open(made, "wb") as sound:
        sound.setnchannels(1)
        sound.setsampwidth(2)
        sound.setframerate(RATE)
        sound.writeframes(samples)
    return made.getvalue()


def load(folder: Path) -> Callable[[str], bytes]:
    """Read the voice's files, and return the function that speaks a passage as 16-bit samples."""
    if any(os.environ.get(name) != value for name, value in QUIET.items()):
        raise SystemExit("The voice's packages are not loaded unless their reports are switched off.")
    # These packages are optional, so nothing else in Portsmith may import them.
    np: Any = importlib.import_module("numpy")
    runtime: Any = importlib.import_module("onnxruntime")
    kokoro: Any = importlib.import_module("kokoro_onnx")
    runtime.disable_telemetry_events()  # for Windows versions that do not use the switch above
    options = runtime.SessionOptions()
    options.intra_op_num_threads = min(THREADS, os.cpu_count() or 1)
    options.inter_op_num_threads = 1
    session = runtime.InferenceSession(str(folder / "model.onnx"), options, providers=["CPUExecutionProvider"])
    engine = kokoro.Kokoro.from_session(session, str(folder / "voices.npz"))
    style = sum(engine.get_voice_style(name) * share for name, share in STYLE)

    def speak(words: str) -> bytes:
        samples, _ = engine.create(words, voice=style, speed=SPEED, lang="en-gb")
        return bytes((np.clip(samples, -1, 1) * 32767).astype("<i2").tobytes())

    return speak


def clip(text: str, speak: Callable[[str], bytes]) -> bytes:
    """Speak a whole passage as one recording, so its tone carries on from sentence to sentence.

    Text with nothing to say is a short silence.
    """
    words = spoken(text)
    return wav(speak(words) if words else bytes(2 * RATE // 20))


def serve(lines: BinaryIO, answers: BinaryIO, speak: Callable[[str], bytes]) -> None:
    """Answer each line of text with its clip until there are no more."""
    for line in lines:
        try:
            sound = clip(json.loads(line), speak)
        except (ValueError, KeyError, IndexError, RuntimeError):
            sound = b""  # the next piece of text may still work
        answers.write(len(sound).to_bytes(4, "big") + sound)
        answers.flush()


def main() -> None:
    """Keep the answers' pipe for clips only. Anything a package prints goes nowhere."""
    answers = os.fdopen(os.dup(1), "wb")
    os.dup2(2, 1)
    serve(sys.stdin.buffer, answers, load(Path(sys.argv[1])))


if __name__ == "__main__":
    main()
