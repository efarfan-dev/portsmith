"""The shared beat (look/pace.js): decoration moves together, 30 times a second, at its usual speed.

Left alone, endless animations kept more than one processor core busy on a page nobody was using.
Each test opens a small page of its own in a hidden Chrome with a pretend screen and clock, so the
answers do not depend on how fast the computer is. test_pages_in_a_browser.py and
test_workbench_pages.py check the same thing on the app's real pages.

They skip where Chrome is not installed.
"""

import json
import re
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from browser import Browser, find_chrome

from mission_control_next.frontend import ROOT, read_asset

# Animations that say work is going on, or blink to mark a place. They must never stop.
NEVER_STOP = (
    "board-live",
    "circuit-build",
    "provider-check",
    "ram-refresh-turn",
    "source-transfer",
    "spin",
    "up-caret",
    "up-prompt",
    "up-scan-wait",
    "up-status-beat",
)
DECORATION = ("up-glide", "up-pk", "up-veil-drop", "workbench-dial-turn", "chip-transmit", "pin-discharge")

PAGE = (
    """<!doctype html><title>pace</title><style>
@keyframes up-slide {from {translate: 0} to {translate: 1000px}}
@keyframes up-blink {0%, 6%, 100% {opacity: 1} 3% {opacity: .2}}
@keyframes up-swing {0%, 50% {opacity: 1} 100% {opacity: .2}}
div {width: 9px; height: 9px}
.held {animation-play-state: paused !important}
#slide, #late, dialog div {animation: up-slide 10s linear infinite}
#once {animation: up-slide 600s linear}
#blink, #like-blink {animation: up-blink 1s linear .2s infinite}
#swing, #like-swing {animation: up-swing 1s linear infinite alternate}
"""
    + "".join(
        "@keyframes %s {to {opacity: .5}} .%s {animation: %s 9s linear infinite}\n" % (n, n, n)
        for n in NEVER_STOP + DECORATION
    )
    + """</style>
<div id="slide"></div><div id="once"></div><div id="blink"></div><div id="like-blink"></div>
<div id="swing"></div><div id="like-swing"></div><dialog open><div></div></dialog>
"""
    + "".join('<div class="%s"></div>' % n for n in NEVER_STOP + DECORATION)
)

# A screen and a clock that move only when the test says so.
PRETEND = """(() => {
  let clock = 1000, waiting = [];
  performance.now = () => clock;
  window.requestAnimationFrame = f => waiting.push(f);
  window.frames_ = (count, hz = 60) => {for (let i = 0; i < count; i++) {clock += 1000 / hz; const now = waiting; waiting = []; for (const f of now) f(clock);}};
  window.leave = ms => {clock += ms;};
  window.of = where => (typeof where === 'string' ? document.querySelector(where) : where).getAnimations()[0];
  window.at = where => of(where).currentTime;
})()"""


class Pages(BaseHTTPRequestHandler):
    def do_GET(self):
        body, kind = (PAGE.encode(), "text/html") if self.path == "/" else read_asset(self.path) or (b"", "text/plain")
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_):
        """Say nothing: these requests are the tests' own."""


class NamesInTheStyles(unittest.TestCase):
    def test_the_animations_these_tests_name_are_really_in_the_styles(self):
        styles = "".join(path.read_text(encoding="utf-8") for path in ROOT.rglob("*.css"))
        defined = set(re.findall(r"@keyframes ([\w-]+)", styles))
        self.assertEqual(set(NEVER_STOP + DECORATION) - defined, set())


@unittest.skipUnless(find_chrome(), "needs Chrome or Chromium")
class SharedBeat(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), Pages)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.browser = Browser().__enter__()
        cls.browser.before_every_page(PRETEND)

    @classmethod
    def tearDownClass(cls):
        cls.browser.__exit__(None, None, None)
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=5)

    def setUp(self):
        self.browser.goto(
            "http://127.0.0.1:%d/" % self.server.server_address[1], "window.frames_ && document.querySelector('dialog')"
        )
        # The two "like" copies stay with the test, which moves them by hand to compare.
        self.js("for (const id of ['#like-blink', '#like-swing']) of(id).pause()")
        self.js("import('/__up/pace.js').then(m => {window.pace = m; m.setupPace(); frames_(2); return true;})")

    def tearDown(self):
        self.assertEqual(self.browser.errors, [])

    def js(self, script):
        return self.browser.evaluate(script)

    def test_there_are_about_30_beats_a_second_on_any_screen_and_all_who_ask_agree(self):
        for hz, beats in ((30, 30), (60, 30), (90, 30), (120, 30), (144, 28.8)):
            with self.subTest(hz=hz):
                counted, split = self.js(
                    "(() => {let n = 0, split = 0; for (let t = 5e6, i = 0; i < %d * 10; i++, t += 1000 / %d)"
                    " {const first = pace.beat(t); if (pace.beat(t) !== first) split++; n += first;} return [n, split];})()"
                    % (hz, hz)
                )
                self.assertAlmostEqual(counted / 10, beats, delta=0.3)
                self.assertEqual(split, 0, "two pictures in the same frame were told different things")

    def test_the_beat_goes_on_after_the_clock_goes_back(self):
        self.assertEqual(
            self.js("[pace.beat(9e6), pace.beat(2e6), pace.beat(2e6 + 5), pace.beat(2e6 + 40)]"),
            [True, True, False, True],
        )

    def test_the_beat_follows_the_chat(self):
        self.assertEqual(
            self.js(
                "(() => {pace.beat(5e6); pace.follow(5e6 + 20); return [20, 45, 50, 52, 80, 85].map(t => pace.beat(5e6 + t));})()"
            ),
            [True, False, False, True, False, True],
        )

    def test_an_endless_animation_moves_at_its_usual_speed_but_only_on_the_beat(self):
        for hz in (60, 120):
            with self.subTest(hz=hz):
                moved, places = self.js(
                    "(() => {frames_(8, %d); const from = at('#slide'), places = new Set();"
                    " for (let i = 0; i < %d * 2; i++) {frames_(1, %d); places.add(at('#slide'));} return [at('#slide') - from, places.size];})()"
                    % (hz, hz, hz)
                )
                self.assertAlmostEqual(moved, 2000, delta=40)
                self.assertTrue(59 <= places <= 61, places)
        self.assertEqual(self.js("of('#slide').playState"), "paused", "the browser must not be moving it too")

    def test_an_animation_that_ends_is_left_to_the_browser(self):
        self.assertEqual(self.js("(frames_(60), of('#once').playState)"), "running")

    def test_an_animation_that_starts_later_joins_in(self):
        self.js("document.body.insertAdjacentHTML('beforeend', '<div id=late></div>')")
        self.browser.wait_for("(frames_(2), of('#late').playState === 'paused')")
        moved = self.js("(() => {const from = at('#late'); frames_(60); return at('#late') - from;})()")
        self.assertAlmostEqual(moved, 1000, delta=40)

    def test_one_moved_by_something_else_is_let_go_and_one_started_again_joins_in(self):
        self.assertEqual(self.js("(of('#slide').currentTime = 0, frames_(120), at('#slide'))"), 0)
        self.js("of('#slide').play()")
        self.browser.wait_for("(frames_(2), of('#slide').playState === 'paused')")
        moved = self.js("(() => {const from = at('#slide'); frames_(60); return at('#slide') - from;})()")
        self.assertAlmostEqual(moved, 1000, delta=40)

    def test_it_keeps_moving_where_the_browser_rounds_the_times_it_gives_back(self):
        """Firefox does, to protect people's privacy, and everything once stood still there."""
        moved = self.js(
            "(() => {const own = Object.getOwnPropertyDescriptor(Animation.prototype, 'currentTime');"
            " Object.defineProperty(Animation.prototype, 'currentTime', {...own, get() {const t = own.get.call(this); return t === null ? t : Math.floor(t);}});"
            " document.querySelector('#slide').style.animationDuration = '11s'; of('#slide').play(); frames_(40);"
            " const from = at('#slide'); frames_(60); return [of('#slide').playState, at('#slide') - from];})()"
        )
        self.assertEqual(moved[0], "paused")
        self.assertAlmostEqual(moved[1], 1000, delta=40)

    def test_one_the_styles_pause_holds_still_and_then_goes_on(self):
        still, moved = self.js(
            "(() => {const box = document.querySelector('#slide'); box.className = 'held'; frames_(40); const from = at(box);"
            " frames_(120); const still = at(box) - from; box.className = ''; frames_(40); const again = at(box);"
            " frames_(60); return [still, at(box) - again];})()"
        )
        self.assertEqual(still, 0)
        self.assertAlmostEqual(moved, 1000, delta=40)

    def test_what_is_behind_the_chat_holds_still_and_what_is_in_it_moves(self):
        root = "document.documentElement.classList"
        behind, inside, after = self.js(
            "(() => {%s.add('up-chat-open'); const a = at('#slide'), b = at('dialog div'); frames_(60);"
            " const seen = [at('#slide') - a, at('dialog div') - b]; %s.remove('up-chat-open'); frames_(60); return [...seen, at('#slide') - a];})()"
            % (root, root)
        )
        self.assertEqual(behind, 0)
        self.assertAlmostEqual(inside, 1000, delta=40)
        self.assertAlmostEqual(after, 1000, delta=40, msg="it goes on from the same place")

    def test_decoration_stops_after_two_minutes_and_goes_on_from_the_same_place(self):
        names = json.dumps(["." + name for name in DECORATION])
        self.assertEqual(self.js("(leave(115000), frames_(2), pace.idle())"), False, "not before two minutes")
        early, still, back = self.js(
            "(() => {const all = %s, read = () => all.map(at), less = (a, b) => a.map((x, i) => x - b[i]);"
            " let from = read(); frames_(60); const early = less(read(), from);"
            " leave(6000); frames_(2); from = read(); frames_(600); const still = less(read(), from);"
            " dispatchEvent(new PointerEvent('pointermove')); frames_(60); return [early, still, less(read(), from)];})()"
            % names
        )
        self.assertEqual(still, [0] * len(DECORATION))
        for name, before, after in zip(DECORATION, early, back):
            with self.subTest(name):
                self.assertAlmostEqual(before, 1000, delta=40)
                self.assertAlmostEqual(after, 1000, delta=40, msg="it must not jump")

    def test_after_a_hidden_tab_it_goes_on_from_where_it_was(self):
        moved = self.js("(() => {const from = at('#slide'); leave(60000); frames_(2); return at('#slide') - from;})()")
        self.assertTrue(0 < moved <= 101, moved)

    def test_what_shows_that_work_is_going_on_never_stops(self):
        moved = self.js(
            "(() => {const all = %s; leave(600000); frames_(2); const from = all.map(at); frames_(60);"
            " return all.map((x, i) => (at(x) - from[i] + 9000) %% 9000);})()"
            % json.dumps(["." + n for n in NEVER_STOP])
        )
        self.assertEqual(self.js("pace.idle()"), True)
        for name, distance in zip(NEVER_STOP, moved):
            with self.subTest(name):
                self.assertAlmostEqual(distance, 1000, delta=40)

    def test_each_way_of_using_the_page_counts_as_someone_being_there(self):
        for kind in ("pointermove", "pointerdown", "keydown", "wheel", "input", "focus"):
            with self.subTest(kind):
                self.assertEqual(
                    self.js(
                        "(() => {leave(130000); const gone = pace.idle(); document.querySelector('#slide').dispatchEvent(new Event(%s)); return [gone, pace.idle()];})()"
                        % json.dumps(kind)
                    ),
                    [True, False],
                )

    def test_the_part_of_a_round_where_nothing_changes_is_skipped_and_looks_the_same(self):
        # #swing goes back and forth, so no part of its round may be skipped.
        for name, most in (("blink", 60), ("swing", 301)):
            with self.subTest(name):
                worst, writes = self.js(
                    """(() => {
                      const id = %s, mine = of('#' + id), copy = of('#like-' + id), look = e => +getComputedStyle(document.querySelector(e)).opacity;
                      const set = Object.getOwnPropertyDescriptor(Animation.prototype, 'currentTime');
                      let writes = 0, worst = 0, reached = mine.currentTime;
                      Object.defineProperty(mine, 'currentTime', {configurable: true, get() {return set.get.call(this);}, set(v) {writes++; set.set.call(this, v);}});
                      for (let i = 0; i < 300; i++) {
                        frames_(2); reached += 2000 / 60; copy.currentTime = reached;
                        worst = Math.max(worst, Math.abs(look('#' + id) - look('#like-' + id)));
                      }
                      delete mine.currentTime;
                      return [worst, writes];
                    })()"""
                    % json.dumps(name)
                )
                self.assertLess(worst, 0.02, "it must look the same as an ordinary animation")
                self.assertTrue(10 <= writes <= most, writes)
        self.assertGreater(writes, 290, "an animation that goes back and forth is moved on every beat")
