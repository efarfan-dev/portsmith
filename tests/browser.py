"""A hidden Chrome window that the checks can drive, using nothing beyond Python's own library.

Chrome is started with its "remote debugging pipe": commands go in on one pipe and events come
back on another, one JSON message at a time. That is enough to open a page, wait for it, read
what it shows, click things, and collect every script error and failed request along the way.

Used by test_pages_in_a_browser.py. Works on macOS and Linux; the checks skip where Chrome is
not installed.
"""

import json
import os
import shutil
import subprocess
import tempfile
import time

CANDIDATES = (
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "google-chrome",
    "google-chrome-stable",
    "chromium",
    "chromium-browser",
)


# How long Chrome has to answer a command, and how long it has to answer the first one, which is its start.
ANSWERING = 30
STARTING = 180


def find_chrome():
    """The path of a Chrome or Chromium on this computer, or None."""
    if os.name != "posix":
        return None
    for candidate in CANDIDATES:
        found = candidate if os.path.isfile(candidate) else shutil.which(candidate)
        if found:
            return found
    return None


class Browser:
    """One hidden Chrome with one page. Use as `with Browser() as browser:`."""

    def __init__(self, width=1400, height=900):
        self.width, self.height = width, height
        self.errors = []  # script errors and failed requests seen since the last `goto`
        self._buffer, self._next, self._session = b"", 0, None

    def __enter__(self):
        self._profile = tempfile.mkdtemp(prefix="portsmith-chrome-")
        to_chrome_read, self._to_chrome = os.pipe()
        self._from_chrome, from_chrome_write = os.pipe()

        def wire_the_pipes():  # Chrome expects its command pipe on 3 and its event pipe on 4
            import fcntl

            commands = fcntl.fcntl(to_chrome_read, fcntl.F_DUPFD, 10)  # move both clear of 3 and 4 first
            events = fcntl.fcntl(from_chrome_write, fcntl.F_DUPFD, 10)
            os.dup2(commands, 3)
            os.dup2(events, 4)

        arguments = [
            find_chrome(),
            "--headless=new",
            "--remote-debugging-pipe",
            "--user-data-dir=" + self._profile,
            "--no-first-run",
            "--no-default-browser-check",
            "--disable-gpu",
            "--hide-scrollbars",
            "--window-size=%d,%d" % (self.width, self.height),
            # A window that nothing on screen shows can be counted as hidden. A Mac at GitHub has no
            # screen, so the page said it was hidden there: decoration never moved on the shared beat,
            # the stars never drew, and the chat never rested. A person's page is in sight.
            "--disable-backgrounding-occluded-windows",
            "--disable-renderer-backgrounding",
            "--disable-background-timer-throttling",
        ]
        if os.environ.get("CI"):  # GitHub's runners do not allow Chrome's own sandbox
            arguments.append("--no-sandbox")
        self._chrome = subprocess.Popen(
            arguments + ["about:blank"],
            close_fds=False,  # 3 and 4 must survive into Chrome; Python's other files are not inherited anyway
            preexec_fn=wire_the_pipes,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        os.close(to_chrome_read)
        os.close(from_chrome_write)
        # Chrome's first answer is its own start. On GitHub's shared machines that took more than 30
        # seconds twice on 4 December 2026 ("Chrome did not answer Target.createTarget"), in changes that
        # touched no page. Every answer after it keeps the 30 seconds, so a page that stops answering is
        # still found as quickly.
        target = self._command("Target.createTarget", STARTING, url="about:blank")["targetId"]
        self._session = self._command("Target.attachToTarget", targetId=target, flatten=True)["sessionId"]
        for domain in ("Page", "Runtime", "Network", "Log"):
            self._command(domain + ".enable")
        self._command(
            "Emulation.setDeviceMetricsOverride",
            width=self.width,
            height=self.height,
            deviceScaleFactor=1,
            mobile=False,
        )
        return self

    def __exit__(self, *_):
        try:
            self._chrome.terminate()
            self._chrome.wait(timeout=5)
        except (OSError, subprocess.TimeoutExpired):
            self._chrome.kill()
            self._chrome.wait(timeout=5)
        for pipe in (self._to_chrome, self._from_chrome):
            try:
                os.close(pipe)
            except OSError:
                pass
        # Chrome's helper processes can still be writing to the profile for a moment after the main
        # one has gone, and removing the folder then fails with "Directory not empty" (seen once on
        # GitHub). Try again briefly; a leftover temporary folder is never a failed check.
        for _ in range(20):
            shutil.rmtree(self._profile, ignore_errors=True)
            if not os.path.exists(self._profile):
                break
            time.sleep(0.25)

    # ----- the pipe -----

    def _read(self, seconds):
        """The next message from Chrome, or None when nothing arrives in time."""
        import select

        deadline = time.monotonic() + seconds
        while b"\0" not in self._buffer:
            left = deadline - time.monotonic()
            if left <= 0 or not select.select([self._from_chrome], [], [], left)[0]:
                return None
            chunk = os.read(self._from_chrome, 1 << 20)
            if not chunk:
                raise RuntimeError("Chrome closed its pipe.")
            self._buffer += chunk
        raw, self._buffer = self._buffer.split(b"\0", 1)
        return json.loads(raw)

    def _note(self, message):
        """Keep what a check needs from Chrome's events: script errors and requests that failed."""
        method, params = message.get("method"), message.get("params", {})
        if method == "Runtime.exceptionThrown":
            detail = params["exceptionDetails"]
            text = (detail.get("exception") or {}).get("description") or detail.get("text", "")
            self.errors.append("script error: " + text.split("\n")[0][:300])
        elif method == "Log.entryAdded" and params["entry"].get("level") == "error":
            self.errors.append("page error: " + params["entry"].get("text", "")[:300])
        elif method == "Runtime.consoleAPICalled" and params.get("type") == "error":
            words = " ".join(str(a.get("value", a.get("description", ""))) for a in params.get("args", []))
            self.errors.append("console error: " + words[:300])
        elif method == "Network.responseReceived" and params["response"]["status"] >= 400:
            self.errors.append("%d %s" % (params["response"]["status"], params["response"]["url"][:200]))
        elif method == "Network.loadingFailed" and not params.get("canceled"):
            self.errors.append("request failed: " + params.get("errorText", ""))

    def _command(self, method, seconds=ANSWERING, **params):
        self._next += 1
        message = {"id": self._next, "method": method, "params": params}
        if self._session:
            message["sessionId"] = self._session
        os.write(self._to_chrome, json.dumps(message).encode() + b"\0")
        while True:
            answer = self._read(seconds)
            if answer is None:
                raise RuntimeError("Chrome did not answer " + method)
            if answer.get("id") == self._next:
                if "error" in answer:
                    raise RuntimeError(method + ": " + answer["error"].get("message", ""))
                return answer.get("result", {})
            self._note(answer)

    def settle(self, seconds=0.3):
        """Take in whatever Chrome reports during the next moment."""
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            message = self._read(max(0.01, deadline - time.monotonic()))
            if message:
                self._note(message)

    # ----- what a check does -----

    def evaluate(self, script):
        """Run a line of JavaScript in the page and return its value."""
        result = self._command("Runtime.evaluate", expression=script, returnByValue=True, awaitPromise=True)
        if "exceptionDetails" in result:
            raise RuntimeError(result["exceptionDetails"].get("text", "script failed"))
        return result["result"].get("value")

    def resize(self, width, height):
        """Give the page a window of this size, as if a person had dragged its edge."""
        self.width, self.height = width, height
        self._command(
            "Emulation.setDeviceMetricsOverride", width=width, height=height, deviceScaleFactor=1, mobile=False
        )
        self.settle(0.5)

    def goto(self, url, ready, seconds=20):
        """Open a page and wait until the JavaScript expression `ready` is true. Clears earlier errors."""
        self.errors = []
        self._command("Page.navigate", url=url)
        self.wait_for(ready, seconds)

    def wait_for(self, condition, seconds=15):
        """Wait for the page to reach the state required by the assertion."""
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            self.settle(0.2)
            try:
                if self.evaluate("Boolean(" + condition + ")"):
                    self.settle(0.3)
                    return
            except RuntimeError:
                pass
        raise AssertionError("The page never reached: " + condition)

    def click(self, selector):
        """Activate the selected page control and let the resulting state settle."""
        clicked = self.evaluate(
            "(() => { const e = document.querySelector(%s); if (!e) return false; e.click(); return true; })()"
            % json.dumps(selector)
        )
        if not clicked:
            raise AssertionError("Nothing to click at " + selector)
        self.settle(0.3)

    def before_every_page(self, script):
        """Run this JavaScript in every page opened from now on, before the page's own scripts.

        Lets a check watch something a page does not show in its words, such as what it draws on a
        canvas. Returns a name to pass to `stop_before_every_page`.
        """
        return self._command("Page.addScriptToEvaluateOnNewDocument", source=script)["identifier"]

    def stop_before_every_page(self, name):
        """Remove a setup script from future document loads in this browser."""
        self._command("Page.removeScriptToEvaluateOnNewDocument", identifier=name)
