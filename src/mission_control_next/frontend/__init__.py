"""Serve the browser screens and their assets from the installed application."""

from typing import Optional
import json
import re
import mimetypes
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PAGES = {
    "index.html": "new-check",
    "projects.html": "projects",
    "settings.html": "settings",
    "journey.html": "workbench",
    "workspace.html": "source-workspace",
}
# Older browser modules used flat URLs. Forward their exports to the same
# canonical modules as the current pages so both share one instance.
LEGACY_SCRIPTS = {
    script.name: "/" + script.relative_to(ROOT).as_posix()
    for folder in (*PAGES.values(), "shared")
    for script in (ROOT / folder).glob("*.js")
}
EXAMPLE_DOWNLOADS = {"examples/mio.zip", "examples/shopping-total.zip", "examples/thermal-drift-cpp.zip"}
PUBLIC_EXTENSIONS = {".html", ".js", ".css", ".json", ".txt", ".woff2", ".webp", ".png"}


# ---- The look -----------------------------------------------------------------------------
# Portsmith's look lives in the "look" folder and is loaded by every page from addresses that
# start with /__up/. Besides its own files, each page gets one generated stylesheet: the app's
# wide-screen rules (its min-width:1280px blocks) for that page, re-issued without the width
# condition, so the side-panel layout holds at any window width.
LOOK_PREFIX = "__up/"
_WIDE_BLOCK = re.compile(r"@media\s*\(\s*min-width\s*:\s*1280px\s*\)\s*\{")
_STYLE_LINK = re.compile(r'<link[^>]+rel="stylesheet"[^>]+href="([^"]+)"|<link[^>]+href="([^"]+)"[^>]+rel="stylesheet"')


def wide_rules(page: str) -> Optional[str]:
    """The generated wide-screen stylesheet for one page ("journey", "index", ...), or None."""
    if page + ".html" not in PAGES:
        return None
    html = (ROOT / PAGES[page + ".html"] / (page + ".html")).read_text(encoding="utf-8")
    blocks = []
    for first, second in _STYLE_LINK.findall(html):
        href = first or second
        if not href.startswith("/") or href.startswith("/" + LOOK_PREFIX):
            continue
        sheet = read_asset(href)
        if sheet is None:
            continue
        css, at = sheet[0].decode(), 0
        while True:
            found = _WIDE_BLOCK.search(css, at)
            if not found:
                break
            end, depth = found.end(), 1
            while depth and end < len(css):
                depth += {"{": 1, "}": -1}.get(css[end], 0)
                end += 1
            blocks.append("/* %s */\n%s" % (href, css[found.end() : end - 1]))
            at = end
    return 'html[data-upgrades="on"] {\n%s\n}\n' % "\n".join(blocks)


def _file_named(name: str) -> Optional[Path]:
    r"""The file with exactly this name, found by going through our own folders, or None.

    The name comes from a web address, which any website can choose, so it never becomes a path.
    On Windows a name can be a file on another computer ("\\host\share\x.png"). Only working out
    where that is contacts the computer, so a check of the finished path would be too late.
    """
    found = ROOT
    for part in name.split("/"):
        if not found.is_dir():
            return None
        inside = [entry for entry in found.iterdir() if entry.name == part]
        if not inside:
            return None
        found = inside[0]
    # A link inside our folders could still lead out of them.
    found = found.resolve()
    return found if ROOT in found.parents and found.is_file() else None


def read_asset(path: str) -> Optional[tuple]:
    """Return public file bytes and their media type, or None for an unknown URL."""
    name = path.lstrip("/") or "index.html"
    if name.startswith(LOOK_PREFIX):
        wide = re.fullmatch(r"wide-([a-z]+)\.css", name[len(LOOK_PREFIX) :])
        if wide:
            rules = wide_rules(wide[1])
            return None if rules is None else (rules.encode(), "text/css")
        name = "look/" + name[len(LOOK_PREFIX) :]
    if name in LEGACY_SCRIPTS:
        source = "export * from " + json.dumps(LEGACY_SCRIPTS[name]) + ";\n"
        return source.encode(), mimetypes.guess_type(name)[0] or "text/javascript"
    if name in PAGES:
        name = PAGES[name] + "/" + name
    elif "/" not in name and name.endswith((".css", ".webp")):
        directory = "styles" if name.endswith(".css") else "images"
        name = directory + "/" + name
    if not name.endswith(tuple(PUBLIC_EXTENSIONS)) and name not in EXAMPLE_DOWNLOADS:
        return None
    file = _file_named(name)
    if file is None or (file.suffix not in PUBLIC_EXTENSIONS and name not in EXAMPLE_DOWNLOADS):
        return None
    return file.read_bytes(), mimetypes.guess_type(file.name)[0] or "application/octet-stream"
