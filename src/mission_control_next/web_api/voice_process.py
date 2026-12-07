"""text -> speech, in its own process. started only by `voice.py`.

each line in is one text, as JSON. answer: clip length in four bytes, then the WAV. length zero
-> couldn't speak it. ends when Portsmith closes the pipe (also if Portsmith stops).

the voice is "Portsmith (tuned)": George for calm, Fable for clear words.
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
# the chat draws while it speaks. on our Mac, four threads sounded the same as the package's own
# pick (18 cores) with 30% less CPU. two sounded different.
THREADS = 4
# onnxruntime's switch for its reports to Microsoft (on by default, see Privacy.md in that package).
# must be set before it loads: checked with 1.32 on a Mac.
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
    """write text the way people say it, so the voice doesn't stop mid-sentence.

    it pauses at every full stop and colon, even in "test.cpp" and "2:23".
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
    """16-bit samples -> a sound file the browser can play."""
    made = io.BytesIO()
    with wave.open(made, "wb") as sound:
        sound.setnchannels(1)
        sound.setsampwidth(2)
        sound.setframerate(RATE)
        sound.writeframes(samples)
    return made.getvalue()


def load(folder: Path) -> Callable[[str], bytes]:
    """read the voice files, return the function that speaks a passage as 16-bit samples."""
    if any(os.environ.get(name) != value for name, value in QUIET.items()):
        raise SystemExit("The voice's packages are not loaded unless their reports are switched off.")
    # optional packages: nothing else in Portsmith may import them.
    np: Any = importlib.import_module("numpy")
    runtime: Any = importlib.import_module("onnxruntime")
    kokoro: Any = importlib.import_module("kokoro_onnx")
    runtime.disable_telemetry_events()  # for Windows versions that ignore the switch above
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
    """speak a whole passage as one recording, so the tone carries across sentences.

    nothing to say -> a short silence.
    """
    words = spoken(text)
    return wav(speak(words) if words else bytes(2 * RATE // 20))


def serve(lines: BinaryIO, answers: BinaryIO, speak: Callable[[str], bytes]) -> None:
    """answer each line with its clip until there are no more."""
    for line in lines:
        try:
            sound = clip(json.loads(line), speak)
        except (ValueError, KeyError, IndexError, RuntimeError):
            sound = b""  # the next text may still work
        answers.write(len(sound).to_bytes(4, "big") + sound)
        answers.flush()


def main() -> None:
    """keep the answer pipe for clips only. anything a package prints goes nowhere."""
    answers = os.fdopen(os.dup(1), "wb")
    os.dup2(2, 1)
    serve(sys.stdin.buffer, answers, load(Path(sys.argv[1])))


if __name__ == "__main__":
    main()
