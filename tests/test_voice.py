"""The chat's optional natural voice, with a stand-in for the voice model.

The stand-in is a small program that uses Portsmith's own voice process code. Each "clip" says
which process made it, how many phrases that process has spoken, and the phrase. So a test can see
whether a clip was made again, came from a new process, or belongs to someone else's request.

No real voice, package or file of a voice is needed, and nothing is played. In the page tests, the
browser's sound and its own voice are replaced by counters.
"""

import contextlib
import importlib
import importlib.util
import io
import json
import logging
import os
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
import wave

from browser import Browser, find_chrome

try:
    from mission_control_next.web_api import voice
    from mission_control_next.web_api.server import Server
except ImportError:  # FastAPI and Uvicorn come with `install/mission_control.py install`
    Server = voice = None

from mission_control_next.web_api import voice_process

FIND = importlib.util.find_spec
SOURCE = Path(voice_process.__file__).resolve().parents[2]
STAND_IN = """
import json, os, sys, time
sys.path.insert(0, %r)
from mission_control_next.web_api import voice_process
count = 0

def speak(words):
    global count
    count += 1
    phrase = words.rstrip(".")  # a full stop is added where there is none
    if phrase.endswith("crash"):
        os._exit(1)
    if phrase == "wait":
        time.sleep(60)
    if phrase.startswith("words"):
        time.sleep(0.02)
    if phrase == "slow":
        time.sleep(1.5)
    if phrase == "refuse":
        raise ValueError("cannot say " + phrase)
    if phrase == "huge":
        sys.stdout.buffer.write((2 ** 31).to_bytes(4, "big"))
        sys.stdout.buffer.flush()
        time.sleep(60)
    said = json.dumps([os.getpid(), count, phrase]).encode()
    if phrase.startswith("long"):
        said += b" " * 6000000
    return said + b" " * (len(said) %% 2)

voice_process.serve(sys.stdin.buffer, sys.stdout.buffer, speak)
"""
# Stand-ins for the three packages. They print, as real ones may. The "sound" is how each was asked.
PACKAGES = {
    "numpy": """
def clip(samples, low, high):
    assert (low, high) == (-1, 1)
    return samples
""",
    "onnxruntime": """
import os
switch = os.environ["ORT_DISABLE_TELEMETRY"]  # read when the package is loaded, as in the real one
quiet = []
def disable_telemetry_events(): quiet.append("also told")
class SessionOptions: pass
class InferenceSession:
    def __init__(self, path, options, providers):
        print("a package prints this", flush=True)
        self.asked = [switch, *quiet, path, options.intra_op_num_threads, options.inter_op_num_threads, providers]
""",
    "kokoro_onnx": """
import json
print("and this", flush=True)
class Samples:
    def __init__(self, asked): self.asked = asked
    def __mul__(self, by): return Samples(self.asked + [by])
    def astype(self, kind): return Samples(self.asked + [kind])
    def tobytes(self):
        raw = json.dumps(self.asked).encode()
        return raw + b" " * (len(raw) % 2)
class Kokoro:
    @classmethod
    def from_session(cls, session, voices):
        made = cls()
        made.asked = session.asked + [voices]
        return made
    def get_voice_style(self, name): return {"bm_george": 10.0, "bm_fable": 100.0}[name]
    def create(self, phrase, voice, speed, lang):
        print("and this, with the words:", phrase, flush=True)
        return Samples(self.asked + [phrase, voice, speed, lang]), 24000
""",
}


def stand_in(folder):
    """Save the stand-in voice in a folder, and return the command that starts it."""
    program = Path(folder) / "stand_in_voice.py"
    program.write_text(STAND_IN % str(SOURCE), encoding="utf-8")
    return [sys.executable, str(program)]


def frames(clip):
    """The samples inside a clip, after checking that the browser could play it."""
    with wave.open(io.BytesIO(clip)) as sound:
        found = sound.getnchannels(), sound.getsampwidth(), sound.getframerate()
        if found != (1, 2, 24000):
            raise AssertionError("not the sound the page expects: %r" % (found,))
        return sound.readframes(sound.getnframes())


def said(clip):
    """What the stand-in wrote in a clip of one phrase: its process, its count and the phrase."""
    return json.loads(frames(clip))


class WhatIsSpoken(unittest.TestCase):
    def test_names_times_and_lists_are_written_the_way_they_are_said(self):
        for text, words in (
            ("In test.cpp:170, `size_t` prints **wrong**.", "In test dot cpp, line 170, size t prints wrong."),
            ("CMakeLists.txt, main.cpp: ok", "CMakeLists dot txt, main dot cpp: ok."),
            ("It’s 2:23 PM, not 9:00 am.", "It’s 2 23 PM, not 9 am."),
            ("Version 0.6.0 and 3.14, at 3:1.", "Version 0.6.0 and 3.14, at 3:1."),
            ("Linux x86-64 → Windows x64 -> done", "Linux x86 64 to Windows x64 to done."),
            ("This – e.g. here - works, i.e. well", "This — for example here — works, that is well."),
            ("## Summary\n\n- One file\n* Two *tests*\n> So:\n", "Summary. One file. Two tests. So:"),
            ("```cpp\nint x;\n```\nHe said “stop.”\n(Yes.)", "int x; He said “stop.” (Yes.)"),
            ("The U.S. at 5 p.m. is -5 degrees, with well-known tests.",) * 2,
        ):
            with self.subTest(text):
                self.assertEqual(voice_process.spoken(text), words)

    def test_marks_with_no_words_are_never_sent_to_the_model(self):
        for text in ("", "```", " — ; … \n *** ", "!?", "```cpp\n```"):
            with self.subTest(text):
                self.assertEqual(voice_process.spoken(text), "")
                sound = frames(voice_process.clip(text, lambda words: self.fail(words)))
                self.assertEqual(sound, bytes(2400), "a twentieth of a second of silence")

    def test_a_passage_is_one_recording(self):
        """Each recording starts with a fresh tone, so separate ones sound like a list being read."""
        asked = []
        voice_process.clip("One passed; one did not — look. Is it ready?\n\nYes!", lambda w: asked.append(w) or b"ab")
        self.assertEqual(asked, ["One passed; one did not — look. Is it ready? Yes!"])

    def test_text_that_fails_does_not_end_the_voice(self):
        def speak(phrase):
            if phrase == "refuse.":
                raise ValueError(phrase)
            return phrase.encode()

        answers = io.BytesIO()
        voice_process.serve(io.BytesIO(b'"refuse"\nnot json\n"yes"\n'), answers, speak)
        raw = answers.getvalue()
        self.assertEqual(raw[:8], bytes(8))
        self.assertEqual(int.from_bytes(raw[8:12], "big"), len(raw[12:]))
        self.assertEqual(frames(raw[12:]), b"yes.")


@unittest.skipUnless(Server, "needs the app's installed packages: run `python3 install/mission_control.py test`")
class OrdinaryWritingOnly(unittest.TestCase):
    def test_usual_replies_are_not_changed(self):
        for text in (
            "Good afternoon — it’s ready… Linux → Windows. “Yes”, 3.14 * (2 + 1) = 9.42; see main.cpp:12.\nCafé & naïve: 100% [done]",
            "a" * 60 + " " + "b" * 60 + "\n" + "c" * 60,
        ):
            self.assertEqual(voice.speakable(text), text)

    def test_anything_else_is_left_out(self):
        self.assertEqual(voice.speakable("a\x00b\x1bc\x7fd‮e​f\ud83dg漢h😀i\tj\rk\x85l"), "a b c d e f g h i j k l")

    def test_no_word_is_endless(self):
        for text in ("x" * 1600, "é/" * 800):
            words = voice.speakable(text).split(" ")
            self.assertEqual("".join(words), text)
            self.assertLessEqual(max(map(len, words)), 60)


@unittest.skipUnless(Server, "needs the app's installed packages: run `python3 install/mission_control.py test`")
class TheVoiceItself(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.command = stand_in(self.folder)
        self.voices = []
        self.addCleanup(lambda: [each.close() for each in self.voices])
        logging.getLogger("mission_control_next.api").setLevel(logging.CRITICAL)
        self.addCleanup(logging.getLogger("mission_control_next.api").setLevel, logging.NOTSET)

    def voice(self, **options):
        self.voices.append(voice.Voice(self.command, **options))
        return self.voices[-1]

    def test_it_starts_only_when_it_is_first_needed(self):
        made = self.voice()
        self.assertIsNone(made._process)
        process, count, phrase = said(made.say("Hello"))
        self.assertEqual((process, count, phrase), (made._process.pid, 1, "Hello"))
        self.assertEqual(said(made.say("Again"))[:2], [process, 2])

    def test_only_ordinary_writing_reaches_the_voice(self):
        self.assertEqual(said(self.voice().say("a\x00b\u202e\u6f22c"))[2], "a b  c")

    def test_without_a_voice_nothing_is_started(self):
        made = voice.Voice(None)
        with patch.object(voice.subprocess, "Popen", side_effect=AssertionError("started")):
            self.assertIsNone(made.say("Hello"))

    def test_a_clip_is_made_once_and_only_a_few_are_kept(self):
        made = self.voice()
        first = made.say("Hello")
        self.assertIs(made.say("Hello"), first)
        for name in ("long one", "long two", "Hello", "long three"):
            made.say(name)
            self.assertLessEqual(sum(map(len, made._kept.values())), voice.MAX_SOUND)
        self.assertEqual(list(made._kept), ["long two", "Hello", "long three"], "the oldest goes first")
        self.assertIs(made.say("Hello"), first)
        self.assertEqual(said(made.say("long one"))[1], 5)

    def test_nothing_is_saved_to_disk(self):
        before = sorted(self.folder.rglob("*"))
        made = self.voice()
        with patch.dict(os.environ, TMPDIR=str(self.folder), TEMP=str(self.folder), TMP=str(self.folder)):
            made.say("Hello")
        self.assertEqual([path for path in sorted(self.folder.rglob("*")) if path.suffix != ".pyc"], before)

    def test_many_requests_at_once_each_get_their_own_words(self):
        made, results = self.voice(), {}

        def ask(words):
            results[words] = said(made.say(words))[2]

        names = ["words %d" % i for i in range(voice.MAX_WAITING)]
        for _ in range(5):
            made._kept.clear()
            threads = [threading.Thread(target=ask, args=(name,)) for name in names]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join(30)
            self.assertEqual(results, {name: name for name in names})
            results.clear()

    def test_one_clip_is_made_at_a_time(self):
        """Two at once could mix up their words, or start two voices."""
        made, now, most = self.voice(), [], []

        def ask(words):
            now.append(words)
            most.append(len(now))
            time.sleep(0.05)
            now.remove(words)
            return words.encode()

        with patch.object(made, "_ask", ask):
            names = ["name %d" % i for i in range(voice.MAX_WAITING)]
            threads = [threading.Thread(target=made.say, args=(name,)) for name in names]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join(30)
        self.assertEqual(most, [1] * voice.MAX_WAITING)

    def test_only_a_few_requests_may_wait(self):
        made = self.voice()
        threads = [threading.Thread(target=made.say, args=("slow",), daemon=True) for _ in range(voice.MAX_WAITING)]
        for thread in threads:
            thread.start()
        deadline = time.monotonic() + 10
        while made._places._value and time.monotonic() < deadline:
            time.sleep(0.01)
        started = time.monotonic()
        with self.assertRaises(voice.NotNow):
            made.say("one too many")
        self.assertLess(time.monotonic() - started, 1)
        for thread in threads:
            thread.join(30)
        self.assertEqual(said(made.say("Hello"))[1:], [2, "Hello"], "every place is free again")

    def test_text_it_cannot_speak_does_not_stop_it(self):
        made = self.voice()
        process = said(made.say("Hello"))[0]
        for _ in range(voice.MAX_CRASHES + 1):
            with self.assertRaises(voice.NotNow):
                made.say("refuse")
        self.assertEqual(said(made.say("Again"))[0], process)
        self.assertEqual(made.crashes, 0)

    def test_after_a_crash_it_starts_again(self):
        made = self.voice()
        process = said(made.say("Hello"))[0]
        for _ in range(voice.MAX_CRASHES - 1):
            with self.assertRaises(voice.NotNow):
                made.say("crash")
        fresh, count, _ = said(made.say("Again"))
        self.assertNotEqual(fresh, process)
        self.assertEqual((count, made.crashes), (1, 0))

    def test_after_too_many_crashes_it_stays_off(self):
        made = self.voice()
        for _ in range(voice.MAX_CRASHES):
            with self.assertRaises(voice.NotNow):
                made.say("crash")
        with patch.object(voice.subprocess, "Popen", side_effect=AssertionError("started again")):
            self.assertIsNone(made.say("Hello"))

    def test_a_voice_that_cannot_start_is_a_failure_and_not_a_crash_of_portsmith(self):
        made = voice.Voice([str(self.folder / "missing")])
        for _ in range(voice.MAX_CRASHES):
            with self.assertRaises(voice.NotNow):
                made.say("Hello")
        self.assertIsNone(made.say("Hello"))

    def test_a_voice_that_stops_answering_is_ended(self):
        for words in ("wait", "huge"):
            with self.subTest(words):
                made = self.voice(seconds=3 if words == "wait" else 60)
                made.say("Hello")
                process, started = made._process, time.monotonic()
                with self.assertRaises(voice.NotNow):
                    made.say(words)
                self.assertLess(time.monotonic() - started, 20)
                self.assertIsNotNone(process.poll(), "the old voice is still running")
                self.assertNotEqual(said(made.say("Again"))[0], process.pid)

    def test_closing_ends_it_even_in_the_middle_of_a_clip(self):
        idle, busy = self.voice(), self.voice()
        idle.say("Hello")
        busy.say("Hello")
        failed = []

        def ask():
            try:
                busy.say("wait")
            except voice.NotNow:
                failed.append(True)

        thread = threading.Thread(target=ask)
        thread.start()
        time.sleep(0.5)
        for made in (idle, busy):
            process, started = made._process, time.monotonic()
            made.close()
            self.assertLess(time.monotonic() - started, 10)
            self.assertIsNotNone(process.poll())
            self.assertIsNone(made.say("Again"), "a closed voice must not start again")
        thread.join(10)
        self.assertEqual(failed, [True])

    def test_the_words_are_never_written_to_the_log(self):
        made, log = self.voice(), logging.getLogger("mission_control_next.api")
        log.setLevel(logging.NOTSET)
        with self.assertLogs(log, "DEBUG") as seen, self.assertRaises(voice.NotNow):
            made.say("A private sentence. crash")
        self.assertEqual(len(seen.output), 1)
        self.assertNotIn("private", seen.output[0])


@unittest.skipUnless(Server, "needs the app's installed packages: run `python3 install/mission_control.py test`")
class WhereTheVoiceComesFrom(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name).resolve()
        for name in voice.FILES:
            (self.folder / name).write_bytes(b"stand-in")
        self.missing = ""
        for change in (
            patch.dict(os.environ, PORTSMITH_VOICE=str(self.folder)),
            patch.object(importlib.util, "find_spec", lambda name: None if name == self.missing else object()),
        ):
            change.start()
            self.addCleanup(change.stop)

    def test_a_folder_with_both_files_is_used(self):
        command = voice.installed()
        self.assertEqual(command[-2:], ["mission_control_next.web_api.voice_process", str(self.folder)])

    def test_it_is_off_unless_a_whole_folder_is_named(self):
        for value in ("", "  ", "off", "voice", ".", str(self.folder / "missing"), str(self.folder / "model.onnx")):
            with self.subTest(value), patch.dict(os.environ, PORTSMITH_VOICE=value):
                self.assertIsNone(voice.installed())
        with patch.dict(os.environ):
            del os.environ["PORTSMITH_VOICE"]
            self.assertIsNone(voice.installed())
        here = os.getcwd()
        os.chdir(self.folder)
        self.addCleanup(os.chdir, here)
        with patch.dict(os.environ, PORTSMITH_VOICE="."):
            self.assertIsNone(voice.installed(), "a folder must not depend on where Portsmith was started")

    def test_it_is_off_without_every_file_and_package(self):
        for name in voice.PACKAGES:
            with self.subTest(name):
                self.missing = name
                self.assertIsNone(voice.installed())
        self.missing = ""
        for name in voice.FILES:
            with self.subTest(name):
                (self.folder / name).unlink()
                self.assertIsNone(voice.installed())
                (self.folder / name).write_bytes(b"stand-in")
        self.assertIsNotNone(voice.installed())

    def test_looking_for_it_loads_none_of_its_packages(self):
        """The check runs each time Portsmith starts, so it must not load 300 MB or a missing package."""
        for name in voice.PACKAGES:
            (self.folder / (name + ".py")).write_text("raise SystemExit('loaded')", encoding="utf-8")
        with (
            patch.dict(sys.modules),
            patch.object(sys, "path", [str(self.folder), *sys.path]),
            patch.object(importlib.util, "find_spec", FIND),
        ):
            for name in voice.PACKAGES:
                sys.modules.pop(name, None)
            self.assertIsNotNone(voice.installed())
            self.assertFalse([name for name in voice.PACKAGES if name in sys.modules])

    def test_the_real_process_uses_the_chosen_voice_and_ignores_what_packages_print(self):
        for name, text in PACKAGES.items():
            (self.folder / (name + ".py")).write_text(text, encoding="utf-8")
        path = os.pathsep.join((str(self.folder), str(SOURCE)))
        with patch.dict(os.environ, PYTHONPATH=path, PYTHONDONTWRITEBYTECODE="1"):
            made = voice.Voice(voice.installed())
            self.addCleanup(made.close)
            first, second = json.loads(frames(made.say("Hello"))), json.loads(frames(made.say("Again")))
        self.assertEqual(
            first,
            [
                "1",
                "also told",
                str(self.folder / "model.onnx"),
                min(4, os.cpu_count() or 1),
                1,
                ["CPUExecutionProvider"],
                str(self.folder / "voices.npz"),
                "Hello.",
                46.0,  # 60% of George (10) and 40% of Fable (100)
                0.95,
                "en-gb",
                32767,
                "<i2",
            ],
        )
        self.assertEqual(second[7], "Again.")

    def test_the_packages_are_never_loaded_with_their_reports_on(self):
        """onnxruntime reports its use to Microsoft unless the switch is set before it is loaded."""
        for value in (None, "", "0", "true"):
            with self.subTest(value), patch.dict(os.environ), patch.object(importlib, "import_module") as loaded:
                os.environ.pop("ORT_DISABLE_TELEMETRY", None)
                if value is not None:
                    os.environ["ORT_DISABLE_TELEMETRY"] = value
                with self.assertRaises(SystemExit):
                    voice_process.load(self.folder)
                loaded.assert_not_called()

    def test_a_person_cannot_turn_the_reports_on_by_accident(self):
        with patch.dict(os.environ, ORT_DISABLE_TELEMETRY="0"), patch.object(voice.subprocess, "Popen") as started:
            started.side_effect = OSError
            with self.assertRaises(voice.NotNow), self.assertLogs("mission_control_next.api"):
                voice.Voice([sys.executable]).say("Hello")
        self.assertEqual(started.call_args.kwargs["env"]["ORT_DISABLE_TELEMETRY"], "1")


class RunningServer:
    """A real server with an empty workspace, and the stand-in voice or none."""

    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory()
        cls.workspace = Path(cls.folder.name) / "workspace"
        cls.workspace.mkdir()
        cls.server = Server(("127.0.0.1", 0), cls.workspace, initialize=True)
        cls.port = cls.server.server_address[1]
        cls.address = "http://127.0.0.1:%d" % cls.port
        cls.command = stand_in(cls.folder.name)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        for _ in range(200):
            with contextlib.suppress(OSError):
                if cls.send(b"", method="GET", where="/manifest.json")[0] == 200:
                    return
            time.sleep(0.05)
        raise RuntimeError("The temporary Portsmith did not start.")

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.thread.join(timeout=10)
        cls.folder.cleanup()

    def use(self, command):
        self.server.app.state.voice.close()
        self.server.app.state.voice = voice.Voice(command)
        self.addCleanup(self.server.app.state.voice.close)
        return self.server.app.state.voice

    @classmethod
    def send(cls, body, method="POST", where="/tts", **changed):
        import http.client

        headers = {"Content-Type": "application/json", "X-Mission-Control-Session": cls.server.session_token}
        headers.update({name.replace("_", "-"): value for name, value in changed.items()})
        connection = http.client.HTTPConnection("127.0.0.1", cls.port, timeout=30)
        try:
            connection.request(method, where, body, {k: v for k, v in headers.items() if v is not None})
            reply = connection.getresponse()
            return reply.status, reply.read(), reply.headers
        finally:
            connection.close()


@unittest.skipUnless(Server, "needs the app's installed packages: run `python3 install/mission_control.py test`")
class AskingToSpeak(RunningServer, unittest.TestCase):
    def setUp(self):
        self.voice = self.use(self.command)
        logging.getLogger("mission_control_next.api").setLevel(logging.CRITICAL)
        self.addCleanup(logging.getLogger("mission_control_next.api").setLevel, logging.NOTSET)

    def test_a_page_gets_the_sound(self):
        status, sound, headers = self.send(b'{"text": "Hello"}')
        self.assertEqual((status, said(sound)[2], headers["content-type"]), (200, "Hello", "audio/wav"))
        self.assertEqual(headers["Cache-Control"], "no-store")
        self.assertIn("connect-src 'self'", headers["Content-Security-Policy"])

    def test_only_this_computers_own_page_may_ask(self):
        body = b'{"text": "Hello"}'
        for changed in (
            {"X_Mission_Control_Session": None},
            {"X_Mission_Control_Session": "wrong"},
            {"Origin": "http://evil.example"},
            {"Host": "evil.example"},
        ):
            with self.subTest(changed):
                self.assertEqual(self.send(body, **changed)[0], 403)
        self.assertNotEqual(self.send(None, method="GET")[0], 200)
        self.assertIsNone(self.voice._process, "a refused request started the voice")

    def test_a_page_cannot_choose_a_file_a_voice_or_a_setting(self):
        body = {"text": "Hello", "voice": "/etc/passwd", "engine": "mac", "speed": 99, "folder": "/", "lang": "fr"}
        status, sound, _ = self.send(json.dumps(body).encode())
        self.assertEqual((status, said(sound)[2]), (200, "Hello"))
        self.assertEqual(self.voice._process.args, self.command)

    def test_a_request_that_does_not_fit_is_refused(self):
        for body in (
            b"",
            b"Hello",
            b"[]",
            b"{}",
            b'{"text": ""}',
            b'{"text": 5}',
            b'{"text": ["Hello"]}',
            b'{"text": "one", "text": "two"}',
            b'{"text": "\xff"}',
            json.dumps({"text": "x" * (voice.MAX_TEXT + 1)}).encode(),
            json.dumps({"text": "Hello", "more": "x" * voice.MAX_REQUEST}).encode(),
        ):
            with self.subTest(body[:40]):
                self.assertEqual(self.send(body)[0], 400)
        self.assertEqual(self.send(b'{"text": "Hello"}', Content_Type="text/plain")[0], 400)
        self.assertIsNone(self.voice._process)
        self.assertEqual(self.send(json.dumps({"text": "x" * voice.MAX_TEXT}).encode())[0], 200)

    def test_with_no_voice_the_answer_is_empty(self):
        self.use(None)
        status, sound, headers = self.send(b'{"text": "Hello"}')
        self.assertEqual((status, sound), (204, b""))
        self.assertEqual(headers["Cache-Control"], "no-store")

    def test_a_crash_of_the_voice_is_not_a_crash_of_portsmith(self):
        before = sorted(path for path in self.workspace.rglob("*"))
        status, raw, _ = self.send(b'{"text": "A private sentence. crash"}')
        self.assertEqual((status, json.loads(raw)["error"]), (503, "VoiceNotReady"))
        self.assertNotIn(b"private", raw)
        self.assertEqual(self.send(None, method="GET", where="/api/state")[0], 200)
        self.assertEqual(self.send(b'{"text": "Hello"}')[0], 200)
        self.assertEqual(sorted(path for path in self.workspace.rglob("*")), before)


@unittest.skipUnless(Server, "needs the app's installed packages: run `python3 install/mission_control.py test`")
class Stopping(unittest.TestCase):
    def test_the_voice_stops_with_portsmith(self):
        class Own(RunningServer):
            pass

        Own.setUpClass()
        try:
            made = Own.server.app.state.voice = voice.Voice(Own.command)
            self.assertEqual(Own.send(b'{"text": "Hello"}')[0], 200)
            process = made._process
            self.assertIsNone(process.poll())
        finally:
            Own.tearDownClass()
        self.assertIsNotNone(process.poll(), "the voice kept running after Portsmith stopped")


# Counters in place of the browser's sound and its own voice. Nothing is played.
NO_SOUND = """
window.robot = []; window.played = 0; window.asked = []; window.ended = []; window.texts = []; window.starts = [];
window.clipSeconds = 0.01; window.clipWait = 30; window.heard = 0; window.robotAfter = -1;
SpeechSynthesis.prototype.speak = function (u) { robot.push(u.text); robotAfter = heard; setTimeout(() => u.onend && u.onend({}), 10); };
SpeechSynthesis.prototype.cancel = function () {};
const part = () => ({connect() {}, frequency: {}, Q: {}, gain: {}, threshold: {}, knee: {}, ratio: {}, attack: {},
  release: {}, fftSize: 512, getByteTimeDomainData() {}});
window.AudioContext = class {
  state = "running"; currentTime = 0; destination = {};
  createAnalyser = part; createBiquadFilter = part; createDynamicsCompressor = part; createGain = part;
  async decodeAudioData(raw) {
    if (new TextDecoder().decode(raw.slice(0, 4)) !== "RIFF") throw new Error("not a sound");
    return {duration: clipSeconds};
  }
  createBufferSource() {
    return {connect() {}, stop() {}, start(at) {
      played++; starts.push(at); setTimeout(() => { heard++; if (this.onended) this.onended(); }, clipWait);
    }};
  }
};
const plain = window.fetch;
window.fetch = async (...sent) => {
  const reply = await plain(...sent);
  if (String(sent[0]) === "/tts") { asked.push(reply.status); texts.push(JSON.parse(sent[1].body).text); }
  return reply;
};
window.talk = words => {
  const u = new SpeechSynthesisUtterance(words);
  u.onend = () => ended.push("end"); u.onerror = () => ended.push("error");
  window.speechSynthesis.speak(u);
};
"""


REPLY = (
    "I checked mio for Windows, and I found one likely problem. In test.cpp, line 170 prints 3.14, e.g. in the "
    "wrong format. That works on Linux, but on Windows the number could be wrong. It's a small fix; you only need "
    "to change one line. The other warnings are about style, so they make no difference to what the program does "
    "on either system. Would you like me to explain it, or shall we look at the code?"
)


@unittest.skipUnless(Server and find_chrome(), "needs Chrome and the app's installed packages")
class TheVoiceInAPage(RunningServer, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        try:
            cls.browser = Browser().__enter__()
        except BaseException:
            super().tearDownClass()
            raise
        cls.browser.before_every_page(NO_SOUND)

    @classmethod
    def tearDownClass(cls):
        cls.browser.__exit__(None, None, None)
        super().tearDownClass()

    def setUp(self):
        logging.getLogger("mission_control_next.api").setLevel(logging.CRITICAL)
        self.addCleanup(logging.getLogger("mission_control_next.api").setLevel, logging.NOTSET)

    def start(self, command):
        self.use(command)
        self.browser.goto(self.address + "/", "document.readyState === 'complete' && window.talk")

    def talk(self, words):
        """Speak, wait for the end, and return the answers, the clips played and the other voice's words."""
        self.browser.evaluate(
            "(() => { asked = []; played = 0; robot = []; ended = []; texts = []; starts = []; talk(%s); })()"
            % json.dumps(words)
        )
        self.browser.wait_for("ended.length")
        self.assertEqual(self.browser.evaluate("ended"), ["end"])
        return [self.browser.evaluate(name) for name in ("asked", "played", "robot")]

    def test_every_sentence_is_in_the_natural_voice(self):
        self.start(self.command)
        self.assertEqual(self.talk("Two passed. One did not! Shall we look?"), [[200], 1, []])
        self.assertEqual(self.talk(REPLY), [[200, 200, 200], 3, []])
        self.browser.settle(0.5)
        self.assertEqual(self.browser.errors, [])

    def passages(self, text):
        self.talk(text)
        return self.browser.evaluate("texts")

    def test_a_greeting_is_read_in_one_go(self):
        self.start(self.command)
        text = "Afternoon! It’s 2:23 PM. Coffee weather, or iced coffee weather? What would you like to talk through?"
        self.assertEqual(self.passages(text), [text])

    def test_sentences_are_joined_and_none_is_cut(self):
        self.start(self.command)
        first, second, third = self.passages(REPLY)
        self.assertEqual(first, "I checked mio for Windows, and I found one likely problem.")
        self.assertTrue(second.startswith("In test.cpp, line 170 prints 3.14,") and second.endswith("change one line."))
        self.assertTrue(third.startswith("The other warnings") and third.endswith("look at the code?"))
        self.assertEqual(" ".join((first + " " + second + " " + third).split()), " ".join(REPLY.split()))

    def test_a_passage_never_ends_inside_a_sentence(self):
        self.start(self.command)
        rest = "This is the next sentence, and it is long enough to be a passage of its own."
        for middle in ("e.g. this", "i.e. this", "test.cpp, main.h and 3.14", "the U.S.A and x.y", "1. this"):
            first = (
                "This sentence already has more than fifty letters before %s and then it goes on to its end." % middle
            )
            with self.subTest(middle):
                self.assertEqual(self.passages(first + " " + rest), [first, rest])

    def test_every_word_is_read_once_and_in_order(self):
        """Also in lists, in a long text with no full stop, and in one long word."""
        self.start(self.command)
        for text in (
            "Files:\n" + "".join("- file number %d\n" % i for i in range(60)),
            "word " * 300,
            "a word, " * 200,
            "One. " * 150,
            "x" * 900,
            "First paragraph here.\n\n" * 12,
        ):
            with self.subTest(text[:20]):
                found = self.passages(text)
                self.assertEqual("".join("".join(found).split()), "".join(text.split()))
                self.assertLess(max(map(len, found)), 600)
                self.assertGreaterEqual(min(map(len, found)), 50, "a few words alone sound abrupt")

    def test_the_voice_hardly_waits_between_passages(self):
        self.start(self.command)
        self.browser.evaluate("(() => { clipSeconds = 5; })()")
        self.talk(REPLY)
        starts = self.browser.evaluate("starts")
        gaps = [round(after - before - 5, 2) for before, after in zip(starts, starts[1:])]
        self.assertEqual(gaps, [0.08, 0.08])
        self.talk(REPLY.replace("one line. The", "one line.\n\nThe"))
        starts = self.browser.evaluate("starts")
        gaps = [round(after - before - 5, 2) for before, after in zip(starts, starts[1:])]
        self.assertEqual(gaps, [0.08, 0.22], "a new paragraph needs a slightly longer pause")

    def test_without_it_the_computers_voice_is_used_and_the_page_stops_asking(self):
        self.start(None)
        self.assertEqual(self.talk("Two passed. One did not."), [[204], 0, ["Two passed. One did not."]])
        self.assertEqual(self.talk("Again."), [[], 0, ["Again."]])
        self.browser.settle(0.5)
        self.assertEqual(self.browser.errors, [], "a computer without the voice must not look broken")

    def test_an_open_page_keeps_the_voice_when_portsmith_starts_again(self):
        self.start(self.command)
        self.assertEqual(self.talk("Before."), [[200], 1, []])
        state = self.server.app.state
        self.addCleanup(setattr, state, "session_token", state.session_token)
        state.session_token = "a-new-session"
        self.assertEqual(self.talk("After. And again."), [[403, 200], 1, []])

    def test_a_page_that_is_always_refused_asks_only_twice(self):
        self.start(self.command)
        with patch("mission_control_next.web_api.server.secrets.compare_digest", return_value=False):
            self.assertEqual(self.talk("Hello."), [[403, 403], 0, ["Hello."]])

    def chat(self, text):
        """Have the real chat controls read a text aloud, and wait until they are done."""
        self.browser.evaluate(
            """(async () => {
              const {chatPresence} = await import("/shared/chat-presence.js");
              document.querySelectorAll("dialog.test").forEach(old => old.close());
              asked = []; played = 0; robot = []; texts = []; heard = 0; robotAfter = -1;
              const dialog = document.createElement("dialog");
              dialog.className = "test"; document.body.append(dialog); dialog.showModal();
              window.talker = chatPresence(dialog, %s);
              dialog.append(talker.element);
              talker.element.querySelector(".voice-read").click();
            })()"""
            % json.dumps(text)
        )
        self.browser.wait_for("document.querySelector('dialog.test[open]')?.dataset.voicePhase === 'ready'")
        return [self.browser.evaluate(name) for name in ("texts", "robot")]

    def test_the_chat_gives_the_natural_voice_the_whole_reply(self):
        self.start(self.command)
        texts, robot = self.chat(REPLY)
        self.assertEqual((len(texts), robot), (3, []))
        self.assertEqual(" ".join(texts), REPLY)
        self.assertEqual(self.browser.errors, [])

    def test_the_chat_still_gives_the_computers_voice_a_little_at_a_time(self):
        self.start(None)
        for asks in (1, 0):
            texts, robot = self.chat(REPLY)
            self.assertEqual(len(texts), asks)
            self.assertEqual(" ".join(robot), REPLY)
            self.assertLessEqual(max(map(len, robot)), 211)
        self.assertEqual(self.browser.errors, [])

    def test_if_it_fails_partway_the_rest_is_read_and_nothing_is_read_twice(self):
        self.start(self.command)
        self.browser.evaluate("(() => { clipWait = 800; })()")
        first = "This first part is long enough to be a passage of its own."
        last = "It has a second part, which is also long enough to be one, and the voice will crash"
        texts, robot = self.chat(first + " " + last)
        self.assertEqual((texts, robot), ([first, last], [last]))
        self.assertEqual(self.browser.evaluate("robotAfter"), 1, "the first part was cut off")

    def test_one_failure_does_not_end_the_natural_voice(self):
        self.start(self.command)
        self.assertEqual(self.talk("refuse"), [[503], 0, ["refuse"]])
        self.assertEqual(self.talk("Hello."), [[200], 1, []])


if __name__ == "__main__":
    unittest.main()
