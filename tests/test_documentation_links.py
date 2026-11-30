"""Check the links in the repository's onboarding and verification notes."""

from collections import Counter
import html
from pathlib import Path
import re
import unittest
from urllib.parse import unquote, urlsplit


ROOT = Path(__file__).resolve().parents[1]
INLINE_CODE = re.compile(r"`+[^`\n]+`+")
FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")
DESTINATION = r"(<[^>\n]+>|(?:[^\s()]|\([^()\n]*\))+)"
LINK = re.compile(r"\]\([ \t]*" + DESTINATION)
REFERENCE = re.compile(r"^ {0,3}\[[^]\n]+\]:[ \t]*" + DESTINATION)
HTML_LINK = re.compile(r'<[^<>\n]*\b(?:href|src)=["\']([^"\']+)["\']', re.IGNORECASE)
HEADING = re.compile(r"^ {0,3}#{1,6}[ \t]+(.+?)[ \t]*#*[ \t]*$")
LINE = re.compile(r"L([1-9][0-9]*)(?:-L?([1-9][0-9]*))?")


def prose(text):
    """Yield prose with its original line numbers, leaving fenced examples out."""
    marker = None
    for number, line in enumerate(text.splitlines(), 1):
        fence = FENCE.match(line)
        if marker is None:
            if fence:
                marker = fence[1]
            else:
                yield number, line
        elif fence and fence[1].startswith(marker) and not fence[2].strip():
            marker = None


def destinations(text):
    """Read link, image, HTML and reference destinations in the notes."""
    for number, line in prose(text):
        line = INLINE_CODE.sub("", line)
        for pattern in (LINK, REFERENCE, HTML_LINK):
            for found in pattern.finditer(line):
                yield number, html.unescape(found[1].removeprefix("<").removesuffix(">"))


def heading_ids(text):
    """Produce the generated and explicit fragment IDs that GitHub renders."""
    counts = Counter()
    ids = set()
    for _, line in prose(text):
        ids.update(re.findall(r'<a\s+(?:id|name)=["\']([^"\']+)["\']', line))
        heading = HEADING.match(line)
        if heading:
            words = html.unescape(re.sub(r"\[([^]]+)\]\([^)]+\)", r"\1", heading[1]))
            slug = re.sub(r"[^\w\- ]", "", words.lower()).replace(" ", "-")
            count = counts[slug]
            ids.add(f"{slug}-{count}" if count else slug)
            counts[slug] += 1
    return ids


def bad_target(document, destination):
    """Check local paths and anchors without depending on network or private GitHub access."""
    link = urlsplit(destination)
    if link.scheme in {"http", "https"}:
        return None if link.hostname else "missing URL hostname"
    if link.scheme == "mailto":
        return None if "@" in link.path else "missing email address"
    if link.scheme or link.netloc:
        return "unrecognized URL"
    target = (document.parent / unquote(link.path)).resolve() if link.path else document
    if not target.is_relative_to(ROOT) or not target.exists():
        return "missing repository path"
    anchor = unquote(link.fragment)
    if not anchor:
        return None
    if target.suffix == ".md" and anchor in heading_ids(target.read_text(encoding="utf-8")):
        return None
    line = LINE.fullmatch(anchor)
    if line and target.is_file():
        start, end = int(line[1]), int(line[2] or line[1])
        if start <= end <= len(target.read_text(encoding="utf-8").splitlines()):
            return None
    return f"missing fragment #{anchor}"


class DocumentationLinks(unittest.TestCase):
    def test_readme_changelog_and_docs_links_resolve(self):
        documents = [ROOT / "README.md", ROOT / "CHANGELOG.md", *sorted((ROOT / "docs").rglob("*.md"))]
        count = 0
        problems = []
        for document in documents:
            for number, destination in destinations(document.read_text(encoding="utf-8")):
                count += 1
                problem = bad_target(document, destination)
                if problem:
                    problems.append(f"{document.relative_to(ROOT)}:{number}: {destination} ({problem})")
        self.assertGreater(count, 500)
        self.assertEqual(problems, [], "\n" + "\n".join(problems))
