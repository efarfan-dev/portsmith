"""measure exactly how every page is drawn, so a style change can be shown to change nothing.

for each page at each window size: open it in a hidden Chrome against a temp copy of the app (the
same one the browser self-tests use: two bundled examples, a finished check, a check waiting at
Review), hold everything still, and read the computed style of every element and its ::before,
::after, ::backdrop, ::placeholder and ::marker: every property Chrome reports, plus where the box
sits. two readings of the same pages can then be compared property by property.

two ways to use it:

* test_look_unchanged.py keeps a short fingerprint of today's readings in look_reference.json.gz
  and fails when pages are drawn differently.
* run directly, it compares an earlier commit's style files with this folder's, in one go against
  one copy of the app, and lists every property that differs:

      PYTHONPATH=src:tests python tests/look_compare.py compare --before <commit> [--shots <folder>]
      PYTHONPATH=src:tests python tests/look_compare.py record      # rewrite the reference

what's held still and what's left out is written by each piece below and in test_look_unchanged.py.
"""

import argparse
import gzip
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
REFERENCE = HERE / "look_reference.json.gz"

# window sizes: a narrow side pane, a laptop, a wide pane, all about 825 high, plus a narrow width near
# 870 where the chat's six side panels aren't drawn on purpose.
WINDOWS = ((973, 825), (1201, 825), (1395, 825), (870, 825))

# the temp app's clock starts here (1 Jan 2026, 10:00 UTC) whatever today is, so dates and times on
# the pages read the same any day.
FIXED = 1767261600

# Math.random gives the same numbers every load, so stars, chip and chat scene lay out the same each
# time; and the page's clock stands at the same moment every load (five minutes after the temp app's
# clock started), so "5 min ago" and the chat's greeting read the same. added before any page script.
SEEDED = """(() => {
  let s = 0x2f6b9a1d;
  Math.random = () => { s ^= s << 13; s ^= s >>> 17; s ^= s << 5; return ((s >>> 0) % 1000000) / 1000000; };
  const T0 = MADE, Real = Date;
  const now = () => T0;
  class Steady extends Real {
    constructor(...a) { if (a.length) super(...a); else super(now()); }
    static now() { return now(); }
  }
  window.Date = Steady;
})();"""

# hold everything still: finish each animation and transition that ends, stop each endless one at its
# first frame. then stop the page's own timers and frame callbacks (stars, chip, chat scene), so
# nothing moves while it's read.
FREEZE = """(() => {
  for (const a of document.getAnimations()) {
    try {
      const end = a.effect && a.effect.getComputedTiming().endTime;
      if (end === Infinity || !isFinite(end)) { a.pause(); a.currentTime = 0; } else { a.finish(); }
    } catch (e) { try { a.pause(); a.currentTime = 0; } catch (f) {} }
  }
  window.requestAnimationFrame = () => 0;
  window.setInterval = () => 0;
  window.setTimeout = () => 0;
  return document.getAnimations().filter(a => a.playState === 'running').length;
})()"""

# read the page: every element in document order with a path naming it, its box and every computed
# property; same for its pseudo-elements when drawn. children of an element that isn't drawn at all
# (display: none) are skipped: none of them can be seen.
READ = """(() => {
  const names = [...getComputedStyle(document.documentElement)].filter(n => !n.startsWith('--')).sort();
  const pseudos = ['::before', '::after', '::backdrop', '::placeholder', '::marker'];
  const label = e => {
    let s = e.localName;
    if (e.id) s += '#' + e.id;
    const c = (e.getAttribute('class') || '').trim().split(/\\s+/).filter(Boolean);
    if (c.length) s += '.' + c.join('.');
    const p = e.parentElement;
    if (p) s += ':' + ([...p.children].indexOf(e) + 1);
    return s;
  };
  // Addresses inside values (url(...)) carry the temporary server's port; leave it out.
  const here0 = location.origin;
  const clean = v => v.includes(here0) ? v.split(here0).join('') : v;
  const rows = [];
  const visit = (e, path) => {
    const here = path + '>' + label(e);
    const s = getComputedStyle(e), r = e.getBoundingClientRect();
    const row = {p: here, b: [r.x, r.y, r.width, r.height].map(v => Math.round(v * 100) / 100), v: names.map(n => clean(s.getPropertyValue(n)))};
    for (const pseudo of pseudos) {
      if (pseudo === '::backdrop' && !(e.matches('dialog[open], [popover]:popover-open') )) continue;
      if (pseudo === '::placeholder' && !e.matches('input, textarea')) continue;
      if (pseudo === '::marker' && !(s.display.includes('list-item'))) continue;
      const q = getComputedStyle(e, pseudo);
      if ((pseudo === '::before' || pseudo === '::after') && (q.content === 'none' || q.content === 'normal')) continue;
      (row.x = row.x || {})[pseudo] = names.map(n => clean(q.getPropertyValue(n)));
    }
    rows.push(row);
    if (s.display === 'none') return;
    for (const c of e.children) visit(c, here);
  };
  visit(document.documentElement, '');
  return {names, rows, scroll: [scrollX, scrollY, document.documentElement.scrollWidth, document.documentElement.scrollHeight]};
})()"""


# the controls on a page and how to hover and focus each. each is named by the same path the readings
# use; a control can be hovered only where it's on screen and on top.
CONTROLS = """(() => {
  const label = e => {
    let s = e.localName;
    if (e.id) s += '#' + e.id;
    const c = (e.getAttribute('class') || '').trim().split(/\\s+/).filter(Boolean);
    if (c.length) s += '.' + c.join('.');
    const p = e.parentElement;
    if (p) s += ':' + ([...p.children].indexOf(e) + 1);
    return s;
  };
  const path = e => { const parts = []; for (let n = e; n; n = n.parentElement) parts.unshift(label(n)); return '>' + parts.join('>'); };
  const all = [...document.querySelectorAll('a[href], button, input:not([type=hidden]), select, textarea, summary, [tabindex], [role=tab], [role=button], label[for]')];
  window.__controls = all;
  return all.map((e, i) => {
    const r = e.getBoundingClientRect();
    const x = r.left + r.width / 2, y = r.top + r.height / 2;
    const top = x >= 0 && y >= 0 && x < innerWidth && y < innerHeight ? document.elementFromPoint(x, y) : null;
    const shown = r.width > 0 && r.height > 0 && e.checkVisibility({visibilityProperty: true});
    return {i, p: path(e), x, y, hover: shown && !!top && (top === e || e.contains(top)), focus: shown};
  });
})()"""

# finish what an interaction started (transitions, entrance movement), then report every element and
# pseudo-element whose computed style now differs from the page at rest.
SETTLE = """(() => {
  for (const a of document.getAnimations()) {
    try {
      const end = a.effect && a.effect.getComputedTiming().endTime;
      if (end === Infinity || !isFinite(end)) { a.pause(); a.currentTime = 0; } else { a.finish(); }
    } catch (e) {}
  }
})()"""


def interact(browser, rest):
    """hover, then keyboard-focus, each control in turn: {"hover <path>": rows, "focus <path>": rows}.

    rows only hold what differs from the page at rest; the page is read whole each time.
    """
    browser.evaluate("window.__rest = new Map(%s.rows.map(r => [r.p, JSON.stringify(r)]))" % READ)
    out = {}
    controls = browser.evaluate(CONTROLS)
    away = (browser.width - 2, 2)
    for control in controls:
        if control["hover"]:
            browser._command("Input.dispatchMouseEvent", type="mouseMoved", x=control["x"], y=control["y"])
            browser.evaluate(SETTLE)
            out["hover " + control["p"]] = browser.evaluate(CHANGED)
            browser._command("Input.dispatchMouseEvent", type="mouseMoved", x=away[0], y=away[1])
            browser.evaluate(SETTLE)
        if control["focus"]:
            browser.evaluate("window.__controls[%d].focus({focusVisible: true})" % control["i"])
            browser.evaluate(SETTLE)
            out["focus " + control["p"]] = browser.evaluate(CHANGED)
            browser.evaluate("document.activeElement && document.activeElement.blur()")
            browser.evaluate(SETTLE)
    return out


CHANGED = READ.replace(
    "return {names, rows,",
    "rows.splice(0, rows.length, ...rows.filter(r => window.__rest.get(r.p) !== JSON.stringify(r))); return {names, rows,",
)


def pages(fixture):
    """the page states compared: (name, address, ready condition, what to do once ready)."""
    finished = "/journey.html?project=%s&journey=%s" % (fixture.finished_project, fixture.finished)
    waiting = "/journey.html?project=%s&journey=%s" % (fixture.waiting_project, fixture.waiting)

    def at(stage):
        return (
            "document.querySelector('.branch-shell[data-stage=%s]') && document.querySelectorAll('.branch-shell button').length"
            % stage
        )

    chat = "document.querySelector('dialog.explanation-chat[open]')"
    return (
        ("new-check", "/", "document.querySelector('input[type=file]')", None),
        ("projects", "/projects.html", "document.body.textContent.includes('Shopping Total')", None),
        ("settings", "/settings.html", "document.querySelectorAll('h2, h3').length >= 3", None),
        ("workbench-finished", finished, at("complete"), None),
        ("workbench-review", waiting, at("changes"), None),
        ("chat", finished, at("complete"), ("document.querySelector('.up-core-button').click()", chat)),
        (
            "workspace",
            "/workspace.html?project=%s" % fixture.waiting_project,
            "document.querySelector('[id$=state-label]') && document.querySelector('[id$=state-label]').textContent.trim()",
            None,
        ),
    )


def read_page(browser, address, ready, then=None, settle=2.5, interactions=False):
    """open one page, let it arrive, hold it still and read it (and, if asked, each control hovered and
    focused: reading["interactions"]).
    """
    # every page starts from a browser with nothing saved: what an earlier page left (the last project
    # opened shows a "return to project" link) would otherwise depend on page order.
    try:
        browser.evaluate("localStorage.clear(), sessionStorage.clear()")
    except RuntimeError:
        pass  # about:blank has no storage
    browser.goto(address, ready, seconds=30)
    if then:
        browser.evaluate(then[0])
        browser.wait_for(then[1], 15)
    browser.settle(settle)  # entrance movement and late scripts finish before anything's read
    browser._command("Input.dispatchMouseEvent", type="mouseMoved", x=browser.width - 2, y=2)
    browser.evaluate(FREEZE)
    browser.settle(0.2)
    reading = browser.evaluate(READ)
    if interactions:
        reading["interactions"] = interact(browser, reading)
    return reading


def read_all(fixture, browser, windows=WINDOWS, only=None, shots=None, tag="", interactions=()):
    """every page at every window size: {"page@width": reading}. controls are hovered and focused at the
    widths in `interactions`.
    """
    readings = {}
    try:
        for width, height in windows:
            browser.resize(width, height)
            for name, path, ready, then in pages(fixture):
                if only and name not in only:
                    continue
                key = "%s@%d" % (name, width)
                readings[key] = read_page(
                    browser, fixture.address + path, ready, then, interactions=width in interactions
                )
                if shots:
                    screenshot(browser, Path(shots) / ("%s-%s.png" % (key, tag)))
    finally:
        browser.resize(1400, 900)
    return readings


def screenshot(browser, file):
    """the second witness: a picture of the page held still, moving pictures left out.

    stars and the chat scene (its side panels too) draw on canvases. they're hidden for the picture, so
    what shows there is whatever the style files put behind them. (covering them doesn't work: the chat
    is a modal dialog, which the browser draws above everything.)
    """
    import base64

    browser.evaluate(
        "for (const c of document.querySelectorAll('canvas')) "
        "{ c.dataset.shotWas = c.style.visibility; c.style.visibility = 'hidden'; }"
    )
    data = browser._command("Page.captureScreenshot", format="png")["data"]
    browser.evaluate(
        "for (const c of document.querySelectorAll('canvas')) { c.style.visibility = c.dataset.shotWas; delete c.dataset.shotWas; }"
    )
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_bytes(base64.b64decode(data))


# ---- comparing ----


def rows_by_path(reading):
    """index readings by their DOM path for comparing."""
    return {row["p"]: row for row in reading["rows"]}


def differences(before, after, limit=None):
    """every property that differs between two readings of one page: [(path, what, before, after)]."""
    found = []
    names_a, names_b = before["names"], after["names"]
    a, b = rows_by_path(before), rows_by_path(after)
    for path in a.keys() - b.keys():
        found.append((path, "element", "drawn", "missing"))
    for path in b.keys() - a.keys():
        found.append((path, "element", "missing", "drawn"))
    if before["scroll"] != after["scroll"]:
        found.append(("page", "scroll", before["scroll"], after["scroll"]))
    for path in a.keys() & b.keys():
        x, y = a[path], b[path]
        if x["b"] != y["b"]:
            found.append((path, "box", x["b"], y["b"]))
        found += _values(path, "", names_a, x["v"], names_b, y["v"])
        for pseudo in set(x.get("x", {})) | set(y.get("x", {})):
            p, q = x.get("x", {}).get(pseudo), y.get("x", {}).get(pseudo)
            if p is None or q is None:
                found.append((path, pseudo, "drawn" if p else "not drawn", "drawn" if q else "not drawn"))
            else:
                found += _values(path, pseudo, names_a, p, names_b, q)
        if limit and len(found) > limit:
            break
    return sorted(found, key=lambda one: (one[0], one[1]))


def _values(path, pseudo, names_a, values_a, names_b, values_b):
    one, two = dict(zip(names_a, values_a)), dict(zip(names_b, values_b))
    what = (pseudo + " ") if pseudo else ""
    return [
        (path, what + name, one.get(name), two.get(name))
        for name in sorted(one.keys() | two.keys())
        if one.get(name) != two.get(name)
    ]


def interaction_differences(before, after):
    """what differs between two readings with each control hovered and focused.

    [(interaction, path, what, before, after)]; an element counts at its resting style where an
    interaction left it alone.
    """
    found = []
    one, two = before.get("interactions", {}), after.get("interactions", {})
    rest_a, rest_b = rows_by_path(before), rows_by_path(after)
    for name in sorted(one.keys() | two.keys()):
        if name not in one or name not in two:
            found.append(
                (name, "", "control", "present" if name in one else "absent", "present" if name in two else "absent")
            )
            continue
        a, b = rows_by_path(one[name]), rows_by_path(two[name])
        paths = sorted(a.keys() | b.keys())
        x = dict(before, rows=[a.get(p) or rest_a.get(p) for p in paths if (a.get(p) or rest_a.get(p))])
        y = dict(after, rows=[b.get(p) or rest_b.get(p) for p in paths if (b.get(p) or rest_b.get(p))])
        x["scroll"] = y["scroll"] = None
        for path, what, v1, v2 in differences(x, y):
            found.append((name, path, what, v1, v2))
    return found


def material(row, names, leave_out=()):
    """one element's box and computed values, minus the parts in leave_out."""
    leave_out = set(leave_out)
    values = {n: v for n, v in zip(names, row["v"]) if n not in leave_out}
    pseudo = {
        k: {n: v for n, v in zip(names, vs) if (k + " " + n) not in leave_out}
        for k, vs in sorted(row.get("x", {}).items())
    }
    return json.dumps([None if "box" in leave_out else row["b"], values, pseudo], sort_keys=True)


def fingerprint(reading, moving=None):
    """a short record of one reading, small enough for the repo: a digest of the list of element paths, and
    one 8-character digest per element in document order.

    `moving` ({path: [what, ...]}) names the parts that move by themselves; they're left out.
    """
    moving = moving or {}
    names = reading["names"]
    paths = [row["p"] for row in reading["rows"]]
    digests = "".join(
        hashlib.sha256(material(row, names, moving.get(row["p"], ())).encode()).hexdigest()[:8]
        for row in reading["rows"]
    )
    return {
        "scroll": reading["scroll"],
        "paths": hashlib.sha256("\n".join(paths).encode()).hexdigest()[:16],
        "digests": digests,
    }


def against_reference(readings, reference):
    """every way the readings differ from the recorded reference: [(page, element or "", problem)]."""
    found = []
    for key, recorded in sorted(reference["pages"].items()):
        if key not in readings:
            found.append((key, "", "not read"))
            continue
        reading = readings[key]
        now = fingerprint(reading, reference["moving"].get(key))
        if now["scroll"] != recorded["scroll"]:
            found.append(
                (key, "", "the page scrolls differently: %s, recorded %s" % (now["scroll"], recorded["scroll"]))
            )
        if now["paths"] != recorded["paths"]:
            found.append(
                (key, "", "the page holds different elements than when recorded (%d now)" % len(reading["rows"]))
            )
            continue
        for i, row in enumerate(reading["rows"]):
            if now["digests"][i * 8 : i * 8 + 8] != recorded["digests"][i * 8 : i * 8 + 8]:
                found.append((key, row["p"], "drawn differently"))
    return found


def write_reference(readings, moving, browser):
    """save the element digests and the Chrome version the look tests used."""
    agent = browser.evaluate("navigator.userAgent")
    data = {
        "about": "How each page is drawn, one digest per element. Rewrite: see tests/test_look_unchanged.py",
        "chrome": re.search(r"Chrome/(\d+)", agent).group(1),
        "platform": sys.platform,
        "windows": [list(w) for w in WINDOWS],
        "moving": moving,
        "pages": {key: fingerprint(reading, moving.get(key)) for key, reading in sorted(readings.items())},
    }
    REFERENCE.write_bytes(gzip.compress(json.dumps(data, separators=(",", ":"), sort_keys=True).encode(), mtime=0))


def read_reference():
    """load the recorded look digests for comparing."""
    return json.loads(gzip.decompress(REFERENCE.read_bytes()))


def moving_parts(*loads):
    """what differs between loads of the very same pages: the parts that move or vary by themselves.

    {"page@width": {path: [what, ...]}}. left out of every comparison and listed.
    """
    moving = {}
    first = loads[0]
    for other in loads[1:]:
        for key in first:
            for path, what, _, _ in differences(first[key], other[key]):
                found = moving.setdefault(key, {}).setdefault(path, [])
                if what not in found:
                    found.append(what)
    # a part that moves by itself at one window size moves at the others too, even if the loads caught it
    # at the same moment there (seen once: the chip's sheen at 973).
    for key in first:
        page = key.split("@")[0]
        for other, paths in list(moving.items()):
            if other.split("@")[0] != page or other == key:
                continue
            rows = {row["p"] for row in first[key]["rows"]}
            for path, whats in paths.items():
                if path in rows:
                    found = moving.setdefault(key, {}).setdefault(path, [])
                    found.extend(w for w in whats if w not in found)
    return moving


# ---- running it ----


def shifted_clock():
    """patches that run the app's clock from FIXED instead of today, while they're on."""
    import datetime as dt

    offset = time.time() - FIXED
    real_time, real = time.time, dt.datetime

    class Shifted(real):
        @classmethod
        def now(cls, tz=None):
            return real.now(tz) - dt.timedelta(seconds=offset)

        @classmethod
        def utcnow(cls):
            return real.utcnow() - dt.timedelta(seconds=offset)

        @classmethod
        def today(cls):
            return cls.now()

    patches = [patch("time.time", lambda: real_time() - offset), patch("datetime.datetime", Shifted)]
    for name, module in list(sys.modules.items()):
        if (
            name.startswith(("mission_control_next", "standin_github", "test_"))
            and getattr(module, "datetime", None) is real
        ):
            patches.append(patch.object(module, "datetime", Shifted))
    return patches


class Fixture:
    """the temp app the browser self-tests use, with its finished check and its check at Review."""

    def __enter__(self):
        from test_pages_in_a_browser import PagesInABrowser

        self._class = type("LookFixture", (), {})
        self._patches = [patch.dict(os.environ, PORTSMITH_WEATHER="off")] + shifted_clock()  # no weather lookups
        for one in self._patches:
            one.start()
        PagesInABrowser.setUpClass.__func__(self._class)
        for name in ("address", "finished_project", "finished", "waiting_project", "waiting", "browser"):
            setattr(self, name, getattr(self._class, name))
        self.browser._command(
            "Page.addScriptToEvaluateOnNewDocument", source=SEEDED.replace("MADE", str((FIXED + 300) * 1000))
        )
        self.browser._command("Emulation.setTimezoneOverride", timezoneId="UTC")
        self.browser._command("Emulation.setLocaleOverride", locale="en-US")
        return self

    def __exit__(self, *_):
        from test_pages_in_a_browser import PagesInABrowser

        PagesInABrowser.tearDownClass.__func__(self._class)
        for one in reversed(self._patches):
            one.stop()


def frontend_at(commit, into):
    """the frontend folder as it was at a commit, unpacked: the "before" side."""
    root = subprocess.run(
        ["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True, check=True, cwd=HERE
    ).stdout.strip()
    archive = subprocess.run(
        ["git", "archive", "--format=tar", commit, "src/mission_control_next/frontend"],
        capture_output=True,
        check=True,
        cwd=root,
    ).stdout
    subprocess.run(["tar", "-x", "-C", str(into)], input=archive, check=True)
    return (Path(into) / "src" / "mission_control_next" / "frontend").resolve()


def main(argv=None):
    """record how pages look, or compare two source trees on the same fixtures."""
    from mission_control_next import frontend

    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("action", choices=("compare", "record"))
    parser.add_argument("--before", default="HEAD", help="the commit whose frontend folder is the 'before' side")
    parser.add_argument("--shots", help="a folder (outside the repository) for before and after screenshots")
    parser.add_argument("--only", nargs="*", help="page names to read (default: all)")
    parser.add_argument("--widths", nargs="*", type=int, help="window widths to read (default: all four)")
    parser.add_argument("--save", help="record: also keep the full readings in this file (outside the repository)")
    parser.add_argument(
        "--interact", nargs="*", type=int, default=[1395], help="widths at which every control is hovered and focused"
    )
    parser.add_argument("--out", help="write the full list of differences to this file as JSON")
    args = parser.parse_args(argv)
    windows = [w for w in WINDOWS if not args.widths or w[0] in args.widths]
    with Fixture() as fixture, tempfile.TemporaryDirectory() as folder:
        browser = fixture.browser
        if args.action == "record":
            first = read_all(fixture, browser, windows, args.only)
            second = read_all(fixture, browser, windows, args.only)
            third = read_all(fixture, browser, windows, args.only)
            moving = moving_parts(first, second, third)
            write_reference(first, moving, browser)
            if args.save:
                Path(args.save).write_bytes(gzip.compress(json.dumps(first).encode()))
            print(
                "Wrote %s (%d bytes); %d page readings; moving parts: %s"
                % (REFERENCE, REFERENCE.stat().st_size, len(first), summary(moving))
            )
            return 0
        old = frontend_at(args.before, folder)
        with patch.object(frontend, "ROOT", old):
            before = read_all(fixture, browser, windows, args.only, args.shots, "before", args.interact)
            again = read_all(fixture, browser, windows, args.only, interactions=args.interact)
            third = read_all(fixture, browser, windows, args.only)
        after = read_all(fixture, browser, windows, args.only, args.shots, "after", args.interact)
        moving = moving_parts(before, again, third)
        report, total = {}, 0
        for key in sorted(before):
            found = [d for d in differences(before[key], after[key]) if d[1] not in moving.get(key, {}).get(d[0], [])]
            elements = len(before[key]["rows"])
            pseudo = sum(len(r.get("x", {})) for r in before[key]["rows"])
            print(
                "%-24s %5d elements, %4d pseudo-elements, %3d properties each: %s"
                % (
                    key,
                    elements,
                    pseudo,
                    len(before[key]["names"]),
                    "%d differences" % len(found) if found else "identical",
                )
            )
            total += len(found)
            report[key] = found
            if "interactions" in before[key]:
                noise = {(n, p, w) for n, p, w, _, _ in interaction_differences(before[key], again[key])}
                moved = moving.get(key, {})
                acted = [
                    d
                    for d in interaction_differences(before[key], after[key])
                    if (d[0], d[1], d[2]) not in noise and d[2] not in moved.get(d[1], [])
                ]
                print(
                    "%-24s %4d controls hovered and focused (%d states): %s"
                    % (
                        key,
                        len({n.split(" ", 1)[1] for n in before[key]["interactions"]}),
                        len(before[key]["interactions"]),
                        "%d differences" % len(acted) if acted else "identical",
                    )
                )
                if noise:
                    print("%-24s %4d interaction properties vary on their own and are left out" % (key, len(noise)))
                total += len(acted)
                report[key + " interactions"] = acted
        print("Moving parts left out:", summary(moving))
        if args.out:
            Path(args.out).write_text(json.dumps({"differences": report, "moving": moving}, indent=1))
        for key, found in report.items():
            for one in found[:40]:
                print("  ", key, *one)
        print("TOTAL differences:", total)
        return 1 if total else 0


def summary(moving):
    """group look differences by page state for the report."""
    return (
        "; ".join(
            "%s: %s" % (key, ", ".join(sorted({w for whats in paths.values() for w in whats}))[:200])
            for key, paths in sorted(moving.items())
        )
        or "none"
    )


if __name__ == "__main__":
    sys.exit(main())
