"""the chat's natural voice, made on this computer.

optional. needs a folder with `model.onnx` and `voices.npz` and three packages (kokoro-onnx,
onnxruntime, numpy). we ship none of them and never download them. PORTSMITH_VOICE names the
folder; without it the page uses the computer's own voice.

kept small, on purpose:

* nothing is sent anywhere. onnxruntime reports to Microsoft unless told not to, so that's
  switched off before it loads (`QUIET`), and the voice won't start without it.
* no words or speech saved to disk. a few recent clips stay in memory.
* speech is made in its own process (`voice_process`). if it crashes or hangs, only the voice
  is lost; a running check goes on.
* a reply can repeat words from someone's project, so only ordinary writing reaches the voice.
  the page can't pick a file, a voice or any setting.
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
MAX_REQUEST = 16384  # biggest request to speak, in bytes
MAX_TEXT = 1600  # most characters read aloud at once
MAX_WORD = 60  # longer run with no space -> read as several words
MAX_SOUND = 16 * 1024 * 1024  # biggest clip accepted, and most kept in memory, in bytes
MAX_WAITING = 4  # requests speaking or waiting at once
SECONDS = 60  # how long one request may take, first load included
MAX_CRASHES = 3  # crashes in a row before the voice stays off until restart
MARKS = "‘’“”–—…•→"


class Speech(BaseModel):
    """what a page may ask to hear. anything else is ignored."""

    model_config = ConfigDict(extra="ignore", strict=True)
    text: str = Field(min_length=1, max_length=MAX_TEXT)


class NotNow(Exception):
    """the voice is set up but didn't speak this time."""


def speakable(text: str) -> str:
    """keep ordinary Latin writing, split anything too long to be a word."""
    kept = "".join(c if c == "\n" or c in MARKS or (ord(c) < 0x250 and c.isprintable()) else " " for c in text)
    return re.sub(r"(\S{%d})(?=\S)" % MAX_WORD, r"\1 ", kept)


def installed() -> Optional[list[str]]:
    """the command that starts the voice, or None when it's off. loads nothing."""
    chosen = os.environ.get("PORTSMITH_VOICE", "").strip()
    folder = Path(chosen)
    if not folder.is_absolute() or not all((folder / name).is_file() for name in FILES):
        return None
    if not all(importlib.util.find_spec(name) for name in PACKAGES):
        return None
    return module_command("mission_control_next.web_api.voice_process", str(folder))


class Voice:
    """starts the voice the first time it's needed, one clip at a time."""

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
        """a WAV clip, or None when there's no voice. raises NotNow after a failure."""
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
        """stop the voice for good, even mid-clip."""
        self._closed = True
        process = self._process
        if process is not None:
            self._end(process)

    def _keep(self, words: str, sound: bytes) -> None:
        self._kept[words] = sound
        while len(self._kept) > 1 and sum(map(len, self._kept.values())) > MAX_SOUND:
            self._kept.popitem(last=False)

    def _ask(self, words: str) -> bytes:
        """send one line of text, read back the clip and its length."""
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
            # words never go to the log.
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
        """let the voice finish (which clears its temp files), or stop it."""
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
