"""Portsmith's natural voice for the chat, made on this computer.

The voice is optional. It needs a folder with two files (`model.onnx` and `voices.npz`) and three
Python packages (kokoro-onnx, onnxruntime and numpy). Portsmith comes with none of them, and never
downloads them. PORTSMITH_VOICE names the folder. Without it, or without the packages, the page
reads aloud with the computer's own voice.

What is kept small, and why:

* Nothing is sent anywhere. onnxruntime reports its use to Microsoft unless it is told not to, so
  that is switched off before it is loaded (`QUIET`), and the voice refuses to start without it.
* No words or speech are saved to disk. A few recent clips are kept in memory, so hearing a
  reply again does not make the same speech twice.
* Speech is made in a separate process (`voice_process`). If it runs out of memory, crashes or
  stops answering, only the voice is lost. A check that is running goes on.
* A reply can repeat words from someone else's project, so only ordinary writing reaches the
  voice. The page cannot choose a file, a voice or any other setting.
"""

from collections import OrderedDict
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import threading
from typing import Any, Optional, Sequence

from pydantic import BaseModel, ConfigDict, Field

from mission_control_next.startup.processes import module_command
from mission_control_next.web_api.answers import LOGGER
from mission_control_next.web_api.voice_process import QUIET

FILES = ("model.onnx", "voices.npz")
PACKAGES = ("kokoro_onnx", "onnxruntime", "numpy")
MAX_REQUEST = 16384  # the largest request to speak, in bytes
MAX_TEXT = 1600  # the most characters read aloud at once
MAX_WORD = 60  # a longer run without a space is read as several words
MAX_SOUND = 16 * 1024 * 1024  # the largest clip accepted, and the most kept in memory, in bytes
MAX_WAITING = 4  # requests that may be speaking or waiting at once
SECONDS = 60  # how long one request may take, with loading the voice the first time
MAX_CRASHES = 3  # crashes in a row before the voice is left off until Portsmith starts again
MARKS = "‘’“”–—…•→"


class Speech(BaseModel):
    """What a page may ask to hear. Anything else it sends is ignored."""

    model_config = ConfigDict(extra="ignore", strict=True)
    text: str = Field(min_length=1, max_length=MAX_TEXT)


class NotNow(Exception):
    """The voice is set up, but did not speak this time."""


def speakable(text: str) -> str:
    """Keep ordinary Latin writing, and split anything too long to be a word."""
    kept = "".join(c if c == "\n" or c in MARKS or (ord(c) < 0x250 and c.isprintable()) else " " for c in text)
    return re.sub(r"(\S{%d})(?=\S)" % MAX_WORD, r"\1 ", kept)


def installed() -> Optional[list[str]]:
    """The command that starts the voice, or None when it is off or not set up. Loads nothing."""
    chosen = os.environ.get("PORTSMITH_VOICE", "").strip()
    folder = Path(chosen)
    if not folder.is_absolute() or not all((folder / name).is_file() for name in FILES):
        return None
    if not all(importlib.util.find_spec(name) for name in PACKAGES):
        return None
    return module_command("mission_control_next.web_api.voice_process", str(folder))


class Voice:
    """Starts the voice the first time it is needed, and asks it for one clip at a time."""

    def __init__(self, command: Optional[Sequence[str]], seconds: float = SECONDS) -> None:
        self.command = command
        self.seconds = seconds
        self.crashes = 0
        self._process: Any = None
        self._closed = False
        self._places = threading.BoundedSemaphore(MAX_WAITING)
        self._turn = threading.Lock()
        self._kept: "OrderedDict[str, bytes]" = OrderedDict()

    def say(self, text: str) -> Optional[bytes]:
        """Return a WAV clip, or None when there is no voice here. Raises NotNow after a failure."""
        words = speakable(text)
        if not self._places.acquire(blocking=False):
            raise NotNow
        try:
            with self._turn:
                if not self.command or self._closed or self.crashes >= MAX_CRASHES:
                    return None
                if words not in self._kept:
                    self._keep(words, self._ask(words))
                self._kept.move_to_end(words)
                return self._kept[words]
        finally:
            self._places.release()

    def close(self) -> None:
        """Stop the voice for good, even in the middle of a clip."""
        self._closed = True
        process = self._process
        if process is not None:
            self._end(process)

    def _keep(self, words: str, sound: bytes) -> None:
        self._kept[words] = sound
        while len(self._kept) > 1 and sum(map(len, self._kept.values())) > MAX_SOUND:
            self._kept.popitem(last=False)

    def _ask(self, words: str) -> bytes:
        """Send one line of text to the voice, and read back the clip and its length."""
        process = timer = None
        try:
            process = self._started()
            timer = threading.Timer(self.seconds, process.kill)
            timer.daemon = True
            timer.start()
            process.stdin.write(json.dumps(words).encode() + b"\n")
            process.stdin.flush()
            length = int.from_bytes(self._read(process, 4), "big")
            if length > MAX_SOUND:
                raise EOFError
            sound = self._read(process, length)
        except (OSError, ValueError, EOFError) as error:
            # The words are never written to the log.
            self.crashes += 1
            LOGGER.warning("The voice stopped (%s, %d in a row).", type(error).__name__, self.crashes)
            self._process = None
            if process is not None:
                self._end(process)
            raise NotNow from None
        finally:
            if timer is not None:
                timer.cancel()
        self.crashes = 0
        if not sound:
            raise NotNow
        return sound

    def _started(self) -> Any:
        if self._process is None and self.command and not self._closed:
            self._process = subprocess.Popen(
                list(self.command),
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                env={**os.environ, **QUIET},
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            if self._closed:
                self._end(self._process)
        if self._process is None:
            raise EOFError
        return self._process

    @staticmethod
    def _read(process: Any, length: int) -> bytes:
        raw = bytes(process.stdout.read(length))
        if len(raw) != length:
            raise EOFError
        return raw

    @staticmethod
    def _end(process: Any) -> None:
        """Let the voice finish on its own, which also clears its temporary files, or stop it."""
        try:
            process.stdin.close()
        except (OSError, ValueError):
            pass
        try:
            process.wait(timeout=2)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
        process.stdout.close()
