"""Offline checks for the published advanced course. No browser or Mermaid CLI required."""

import base64
from collections import Counter, defaultdict
from html.parser import HTMLParser
from pathlib import Path
import re
import sys
import tempfile
import unittest
from unittest.mock import patch
from urllib.parse import unquote, urlsplit
from xml.etree import ElementTree as ET

with patch.object(sys, "path", [str(Path(__file__).resolve().parent), *sys.path]):
    import build_advanced_reader as builder
    import build_ai_learning_html as site


ROOT = Path(__file__).resolve().parents[1]
COURSE = ROOT / "advanced-ai-system"
PUBLISHED = COURSE / "index.html"
CHAPTERS = [f"ch{i:02}" for i in range(1, 29)]
PANELS = {"overview", "catalog", *(f"lab-{i}" for i in range(1, 5)), *CHAPTERS}
SVG = "{http://www.w3.org/2000/svg}"


class ReaderHTML(HTMLParser):
    """Collect what a reader can reach, retaining the enclosing course panel."""

    def __init__(self, source):
        super().__init__()
        self.ids = Counter()
        self.panels = set()
        self.sections = []
        self.images = defaultdict(list)
        self.links = defaultdict(list)
        self.resources = []
        self.practice = defaultdict(list)
        self.h2 = None
        self.feed(source)
        self.close()

    @property
    def panel(self):
        return next((item for item in reversed(self.sections) if item), None)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        ident = attrs.get("id")
        if ident:
            self.ids[ident] += 1
        if tag == "section":
            route = ident if "panel" in attrs.get("class", "").split() else None
            self.sections.append(route)
            if route:
                self.panels.add(route)
        if tag == "img":
            self.images[self.panel].append(attrs)
        if tag == "a" and "href" in attrs:
            self.links[self.panel].append(attrs["href"])
        if tag == "h2":
            self.h2 = []
        if tag in {"img", "script", "source", "audio", "video", "iframe"} and "src" in attrs:
            self.resources.append(attrs["src"])
        if tag == "link" and "href" in attrs:
            self.resources.append(attrs["href"])

    def handle_data(self, data):
        if self.h2 is not None:
            self.h2.append(data)

    def handle_endtag(self, tag):
        if tag == "section":
            self.sections.pop()
        if tag == "h2" and self.h2 is not None:
            if re.search("动手|练习|毕业作业", "".join(self.h2)):
                self.practice[self.panel].append(len(self.images[self.panel]))
            self.h2 = None


class AdvancedCourseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.page = PUBLISHED.read_text(encoding="utf-8")
        cls.reader = ReaderHTML(cls.page)
        cls.sources = sorted(COURSE.glob("[0-9][0-9]-*.md"))

    def test_routes_and_links(self):
        self.assertEqual(self.reader.panels, PANELS)
        self.assertEqual([key for key, n in self.reader.ids.items() if n > 1], [])
        graph = defaultdict(set)
        for panel, hrefs in self.reader.links.items():
            for href in hrefs:
                ref = urlsplit(href)
                if ref.scheme in {"https", "http", "mailto"}:
                    continue  # Optional reading. The course never needs to fetch it.
                self.assertFalse(ref.netloc or ref.scheme, href)
                if ref.path:
                    self.assertTrue((COURSE / unquote(ref.path)).is_file(), href)
                elif ref.fragment:
                    target = unquote(ref.fragment)
                    self.assertIn(target, self.reader.ids, href)
                    if target in PANELS:
                        graph[panel].add(target)
        reached, pending = set(), ["overview", *graph[None]]
        while pending:
            panel = pending.pop()
            if panel not in reached:
                reached.add(panel)
                pending.extend(graph[panel] - reached)
        self.assertEqual(reached, PANELS, "Some routes cannot be reached from the course entrance")
        for index, chapter in enumerate(CHAPTERS):
            neighbors = CHAPTERS[max(0, index - 1):index] + CHAPTERS[index + 1:index + 2]
            for other in neighbors:
                self.assertIn(f"#{other}", self.reader.links[chapter], chapter)

    def test_chapter_diagrams_follow_source_and_precede_exercises(self):
        self.assertEqual([p.name[:2] for p in self.sources], [c[2:] for c in CHAPTERS])
        for chapter, path in zip(CHAPTERS, self.sources):
            with self.subTest(chapter=chapter):
                markdown = path.read_text(encoding="utf-8")
                diagrams = re.findall(r"^```mermaid[ \t]*\n(.*?)\n```[ \t]*$", markdown, re.M | re.S)
                self.assertTrue(diagrams, path)
                imgs = [im for im in self.reader.images[chapter] if "data-digest" in im]
                self.assertEqual([im["data-digest"] for im in imgs], list(map(builder.digest, diagrams)))
                for im in imgs:
                    head, encoded = im["src"].split(",", 1)
                    self.assertEqual(head, "data:image/svg+xml;base64")
                    self.assertTrue(im.get("alt", "").strip())
                    svg = ET.fromstring(base64.b64decode(encoded, validate=True))
                    self.assertEqual(svg.tag, SVG + "svg")
                    self.assertTrue(svg.findall(".//" + SVG + "path"))
                self.assertTrue(any(self.reader.practice[chapter]), f"Missing exercise after a figure: {chapter}")

    def test_local_illustrations_and_home_entry(self):
        for url in self.reader.resources:
            ref = urlsplit(url)
            if ref.scheme == "data":
                continue
            self.assertFalse(ref.scheme or ref.netloc, f"Reader would request {url} offline")
            self.assertTrue((COURSE / unquote(ref.path)).is_file(), url)
        # Check the Markdown figures through their actual usage, including names
        # with Unicode or spaces, so moving a figure breaks the test.
        overview = (COURSE / "README.md").read_text(encoding="utf-8")
        figure_paths = re.findall(r'!\[[^\]]*\]\(([^)]+?\.svg)(?:\s+"[^"]*")?\)', overview)
        self.assertTrue(figure_paths, "Missing illustrated course overview")
        overview_images = {
            (COURSE / unquote(urlsplit(img["src"]).path)).resolve()
            for img in self.reader.images["overview"]
            if img.get("src") and not urlsplit(img["src"]).scheme and img.get("alt", "").strip()
        }
        for href in figure_paths:
            svg = ET.parse(COURSE / unquote(href)).getroot()
            self.assertEqual(svg.tag, SVG + "svg")
            self.assertIn((COURSE / unquote(href)).resolve(), overview_images)
        home = (ROOT / "index.html").read_text(encoding="utf-8")
        for content in (home, site.render_index()):
            hrefs = [href for group in ReaderHTML(content).links.values() for href in group]
            self.assertTrue(any(not urlsplit(h).scheme and not urlsplit(h).netloc and
                                (ROOT / unquote(urlsplit(h).path)).resolve() == PUBLISHED
                                for h in hrefs), "Missing advanced course on the site home page")

    def test_rebuild_is_identical_using_published_diagrams(self):
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / "index.html"
            output.write_text(self.page, encoding="utf-8")
            with patch.object(builder, "OUTPUT", output), patch.object(
                builder.subprocess, "run", side_effect=AssertionError("Cached rebuild called an external renderer")
            ):
                builder.main([])
            self.assertTrue(output.read_text(encoding="utf-8") == self.page, "Reader is out of date; rebuild it")


if __name__ == "__main__":
    unittest.main()
