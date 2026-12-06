"""Portsmith's look is part of the app: every page loads it and the app serves its files."""

import re
import unittest
from pathlib import Path

from mission_control_next.frontend import PAGES, ROOT, read_asset, wide_rules

LOOK_FILES = (
    "flag.js",
    "upgrades.css",
    "upgrades.js",
    "cpu3d.js",
    "matrix.js",
    "space.js",
    "pace.js",
    "chat3d.js",
    "stopped.css",
)


def look_stylesheets():
    """Follow the look's public stylesheet entry point in cascade order."""
    entry = ROOT / "look" / "upgrades.css"
    imports = re.findall(r'^@import "([a-z-]+\.css)";', entry.read_text(), flags=re.M)
    return [entry, *(entry.parent / name for name in imports)]


class Look(unittest.TestCase):
    def test_every_page_loads_the_look_once_and_before_anything_else(self):
        for name, folder in PAGES.items():
            with self.subTest(name):
                html = (ROOT / folder / name).read_text()
                head = html[html.index("<head>") : html.index("</head>")]
                page = name[: -len(".html")]
                for needed in ('src="/__up/flag.js"', 'href="/__up/upgrades.css"', 'href="/__up/wide-%s.css"' % page):
                    self.assertEqual(head.count(needed), 1, needed)
                self.assertEqual(head.count('<script type="module" src="/__up/upgrades.js" blocking="render">'), 1)
                first_app_sheet = head.index('href="/styles/') if 'href="/styles/' in head else len(head)
                self.assertLess(head.index("/__up/upgrades.css"), first_app_sheet)

    def test_the_app_serves_every_look_file(self):
        for name in (*LOOK_FILES, *(sheet.name for sheet in look_stylesheets()[1:])):
            with self.subTest(name):
                served = read_asset("/__up/" + name)
                self.assertIsNotNone(served)
                self.assertEqual(served[0], (ROOT / "look" / name).read_bytes())
                self.assertIn(served[1], ("text/javascript", "application/javascript", "text/css"))

    def test_each_look_fragment_is_loaded_once(self):
        sheets = look_stylesheets()
        content = re.sub(r"/\*.*?\*/", "", sheets[0].read_text(), flags=re.S)
        statements = [line.strip() for line in content.splitlines() if line.strip()]
        self.assertTrue(statements[0].startswith("@layer "))
        self.assertTrue(all(line.startswith("@import ") for line in statements[1:]))
        on_disk = set((ROOT / "look").glob("*.css")) - {ROOT / "look" / "stopped.css"}
        self.assertEqual(set(sheets), on_disk)
        self.assertEqual(len(sheets), len(on_disk))

    def test_each_page_gets_its_own_wide_screen_rules(self):
        for name in PAGES:
            page = name[: -len(".html")]
            with self.subTest(page):
                css = read_asset("/__up/wide-%s.css" % page)[0].decode()
                self.assertEqual(css, wide_rules(page))
                self.assertTrue(css.startswith('html[data-upgrades="on"] {'), "only applies when the look is on")
                self.assertNotIn("min-width", css.split("\n")[0])
                self.assertEqual(css.count("{"), css.count("}"))
        self.assertGreater(len(wide_rules("journey")), 1000)

    def test_nothing_else_can_be_reached_through_the_look_address(self):
        for path in (
            "/__up/../api.py",
            "/__up/../../../etc/passwd",
            "/__up/wide-nothere.css",
            "/__up/wide-../x.css",
            "/__up/notes.txt.py",
        ):
            with self.subTest(path):
                self.assertIsNone(read_asset(path))

    def test_the_look_is_packaged_with_the_app(self):
        project = (Path(__file__).resolve().parents[1] / "pyproject.toml").read_text()
        listed = re.search(r'"mission_control_next.frontend" = \[(.*?)\]', project, re.S).group(1)
        self.assertIn('"look/*.js"', listed)
        self.assertIn('"look/*.css"', listed)

    def test_the_look_is_always_on_and_there_is_no_switch(self):
        flag = (ROOT / "look" / "flag.js").read_text(encoding="utf-8")
        self.assertIn('document.documentElement.dataset.upgrades = "on";', flag)
        self.assertNotIn(
            'getItem("portsmith-upgrades")', flag, "an old saved choice of Original or Clean must not be honoured"
        )
        script = (ROOT / "look" / "upgrades.js").read_text()
        for gone in ("up-switch", "mountSwitch", "titlePicker"):
            self.assertNotIn(gone, script)

    def test_no_styles_are_kept_for_looks_and_controls_that_no_longer_exist(self):
        """Original and Clean modes, the switch and the Titles control are gone; so are their rules."""
        sheet = re.sub(r"/\*.*?\*/", "", "\n".join(sheet.read_text() for sheet in look_stylesheets()), flags=re.S)
        for gone in (
            r'(?<!:not\()\[data-style\s*=\s*"?clean"?\]',
            r'\[data-upgrades\s*=\s*"?off"?\]',
            r':not\(\[data-upgrades\s*=\s*"?on"?\]\)',
            r"\.up-switch\b",
            r"\.up-titles\b",
        ):
            with self.subTest(gone):
                self.assertIsNone(re.search(gone, sheet))
        self.assertNotIn('dataset.style === "clean"', (ROOT / "look" / "upgrades.js").read_text())

    def test_the_leftover_not_clean_qualifier_does_not_spread(self):
        """44 rules keep it so they still beat an older rule; it must only ever go down from there."""
        sheet = re.sub(r"/\*.*?\*/", "", "\n".join(sheet.read_text() for sheet in look_stylesheets()), flags=re.S)
        self.assertLessEqual(sheet.count(':not([data-style="clean"])'), 45)

    def test_reload_on_change_only_runs_under_the_preview_relay(self):
        entry = (ROOT / "look" / "upgrades.js").read_text()
        self.assertIn('from "./look-preview.js"', entry)
        script = (ROOT / "look" / "look-preview.js").read_text()
        guard = script.index('meta[name="portsmith-preview"]')
        self.assertLess(guard, script.index('fetch("/__up/stamp"'))
        for name, folder in PAGES.items():
            self.assertNotIn("portsmith-preview", (ROOT / folder / name).read_text())


class Opening(unittest.TestCase):
    """The short opening must never get in the way of the page it opens."""

    BOXES = ("reveal", "glass", "shine")

    def setUp(self):
        self.script = (ROOT / "look" / "opening.js").read_text(encoding="utf-8")
        self.styles = (ROOT / "look" / "look-opening.css").read_text(encoding="utf-8")

    def body_of(self, name):
        """One function's own lines, from its opening line to the brace at the same indent."""
        found = re.search(r"^( +)function %s\([^)]*\) \{\n(.*?)^\1\}" % name, self.script, re.S | re.M)
        self.assertIsNotNone(found, name)
        return found.group(2)

    def test_only_new_check_loads_it_before_the_page_is_drawn(self):
        for name, folder in PAGES.items():
            html = (ROOT / folder / name).read_text(encoding="utf-8")
            self.assertEqual(html.count("opening.js"), int(name == "index.html"), name)
        html = (ROOT / PAGES["index.html"] / "index.html").read_text(encoding="utf-8")
        tag = '<script src="/__up/opening.js"></script>'
        self.assertIn(tag, html, "it must run before the first paint, so no async, defer or module")
        self.assertLess(html.index("/__up/flag.js"), html.index(tag))
        self.assertLess(html.index(tag), html.index("<body"))
        served = read_asset("/__up/opening.js")
        self.assertEqual(served[0], (ROOT / "look" / "opening.js").read_bytes())

    def test_it_only_plays_when_the_address_asks_for_it(self):
        self.assertIn('const FIRST = "#opening", AGAIN = "#intro"', self.script)
        launcher = (ROOT.parent / "startup" / "launcher.py").read_text(encoding="utf-8")
        self.assertIn('url + "#opening" if args.desktop else url', launcher)
        asked = self.body_of("asked")
        self.assertLess(asked.index("mark !== FIRST && mark !== AGAIN) return;"), asked.index("play()"))
        self.assertLess(asked.index("mark === FIRST && seen) return;"), asked.index("play()"))
        self.assertEqual(len(re.findall(r"(?<!function )\bplay\(\)", self.script)), 1)

    def test_the_pages_own_clicks_never_skip_it_and_are_never_stopped(self):
        """New check clicks its own controls while it loads, to fill in the Start here list. The first
        version of the opening took those for a person skipping it, and stopped them."""
        for name in ("skip", "key", "keyUp"):
            first = self.body_of(name).strip().splitlines()[0]
            self.assertRegex(first, r"^if \(!event\.isTrusted( \|\| [^)]*)?\) return;$", name)
        self.assertIn('cover.addEventListener("click", skip);', self.script)
        self.assertNotRegex(self.script, r"(?<!cover\.)\baddEventListener\(\"(click|pointer|mouse|touch)")
        self.assertEqual(self.script.count("preventDefault"), 1)

    def test_it_always_ends_and_respects_less_motion(self):
        self.assertIn("setTimeout(remove, LIMIT)", self.script)
        self.assertLessEqual(int(re.search(r"const LIMIT = (\d+);", self.script).group(1)), 6000)
        play = self.script[self.script.index("function play()") :]
        self.assertLess(play.index("(prefers-reduced-motion: reduce)"), play.index("createElement"))
        self.assertIn('setAttribute("aria-hidden", "true")', play)
        self.assertIn('classList.remove("opening-landing")', self.body_of("remove"))
        for line in self.script.splitlines():
            if "localStorage." in line:
                self.assertRegex(line, r"\btry \{", "a browser that blocks storage must still open the page")

    def test_the_dark_stays_still_while_its_soft_edge_moves(self):
        """Two moves cancel out, so both need the same timing, and the widths need to agree."""
        moves = re.findall(
            r'move\((back|dark), \{transform: \["none", "translateX\((-?\d+)%\)"\]\}, (\d+, \d+, \w+)\)', self.script
        )
        self.assertEqual([name for name, _, _ in moves], ["back", "dark"])
        self.assertEqual(moves[0][2], moves[1][2])
        back = float(re.search(r"^\.opening-back \{[^}]*\bwidth: ([\d.]+)%", self.styles, re.M).group(1))
        dark = float(re.search(r"^\.opening-dark \{[^}]*\bwidth: ([\d.]+)%", self.styles, re.M).group(1))
        self.assertAlmostEqual(back * dark / 100, 100, msg="the dark must be as wide as the screen")
        moved = [int(moves[0][1]) * back / 100, int(moves[1][1]) * back * dark / 10000]
        self.assertAlmostEqual(sum(moved), 0)
        self.assertLessEqual(moved[0], -back, "all of it must leave the screen")

    def test_nothing_bright_reaches_the_edge_of_the_ps_box(self):
        """A thin bright line used to show for a frame or two at the edges of the P's box."""
        rule = {name: re.search(r"^\.opening-%s \{[^}]*\}" % name, self.styles, re.M).group(0) for name in self.BOXES}
        self.assertRegex(rule["reveal"], r"\binset: -\d+%;", "the box must be larger than the P")
        kept_off = re.search(r"\bpadding: ([\d.]+)% ([\d.]+)%; background-clip: content-box !important;", rule["glass"])
        self.assertGreater(min(map(float, kept_off.groups())), 5)
        self.assertIn("inset: %s%% %s%%; overflow: hidden;" % kept_off.groups(), rule["shine"])
        self.assertIn('add(add(add(reveal, "opening-glass"), "opening-shine"), "opening-glare")', self.script)


class NoStyleWaitsForANameNothingUses(unittest.TestCase):
    """A style rule that needs a class or id no page or script ever sets can never apply.

    484 such rules were removed. This keeps them from coming back: when a class is deleted from a
    page or script, the rules written for it must go too.
    """

    @classmethod
    def setUpClass(cls):
        app = ROOT.parent
        texts = [p for p in ROOT.rglob("*") if p.suffix in (".js", ".html", ".svg", ".json", ".webmanifest")]
        texts += list(app.rglob("*.py"))
        texts += [
            p for p in (app.parents[1] / "tests" / "design-previews").rglob("*") if p.suffix in (".py", ".js", ".html")
        ]
        written = "\n".join(p.read_text(errors="replace") for p in texts if p.is_file())
        cls.words = set(re.findall(r"[A-Za-z0-9_-]+", written))
        # pieces of names that scripts glue together:  "stage-" + x   `stage-${x}`   x + "-open"
        cls.starts = set(re.findall(r"([A-Za-z][A-Za-z0-9_-]*-)(?:[\"'`]\s*\+|\$\{)", written))
        cls.ends = set(re.findall(r"(?:\+\s*[\"'`]|\})(-[A-Za-z0-9_-]+)", written))

    def used(self, name):
        return name in self.words or name.startswith(tuple(self.starts)) or name.endswith(tuple(self.ends))

    def unused_names(self, selector):
        """Class and id names this selector's own elements must carry that nothing ever sets."""
        plain, depth = "", 0
        for piece in re.split(r"(:[a-z-]+\(|\(|\))", selector):  # leave out what is inside :not(...), :is(...)
            if piece.endswith("("):
                depth += 1
            elif piece == ")":
                depth -= 1
            elif depth == 0:
                plain += piece
        plain = re.sub(r"\[[^\]]*\]", "", plain)
        return [n for n in re.findall(r"[.#](-?[A-Za-z_][A-Za-z0-9_-]*)", plain) if not self.used(n)]

    def test_every_style_rule_can_still_apply_to_something(self):
        waiting = []
        for sheet in sorted((ROOT / "styles").glob("*.css")) + look_stylesheets():
            css = re.sub(r"/\*.*?\*/", "", sheet.read_text(), flags=re.S)
            css = re.sub(r"\"[^\"\n]*\"|'[^'\n]*'", '""', css)
            for prelude in re.findall(r"([^{};]+)\{", css):
                if prelude.strip().startswith("@"):
                    continue
                selectors = re.split(r",(?![^()]*\))", prelude)
                if all(self.unused_names(selector) for selector in selectors):
                    waiting.append(sheet.name + ": " + " ".join(prelude.split())[:90])
        self.assertEqual(waiting, [])


if __name__ == "__main__":
    unittest.main()
