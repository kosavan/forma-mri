"""Offline checks for the English and Russian GitHub Pages documentation."""
from collections import defaultdict
from html.parser import HTMLParser
import json
from pathlib import Path
import unittest
from urllib.parse import unquote, urljoin, urlsplit
import xml.etree.ElementTree as ET


DOCS = Path(__file__).resolve().parents[1] / "docs"
BASE = "https://kosavan.github.io/forma-mri/"


class Page(HTMLParser):
    def __init__(self, path):
        super().__init__()
        self.meta = defaultdict(list)
        self.canonicals, self.alternates, self.links = [], [], []
        self.ids = set()
        self.text = defaultdict(list)
        self.capture = self.lang = None
        self.feed(path.read_text(encoding="utf-8"))
        self.close()

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if "id" in a:
            self.ids.add(a["id"])
        self.links.extend(a[k] or "" for k in ("href", "src") if k in a)
        if tag == "html":
            self.lang = a.get("lang")
        elif tag == "meta":
            key = a.get("name", a.get("property", "")).lower()
            self.meta[key].append(a.get("content", "").strip())
        elif tag == "link":
            rel = a.get("rel", "").lower().split()
            if "canonical" in rel:
                self.canonicals.append(a.get("href"))
            if "alternate" in rel and "hreflang" in a:
                self.alternates.append((a["hreflang"], a.get("href")))
        elif tag in ("title", "h1") or (tag == "script" and a.get("type") == "application/ld+json"):
            self.capture = tag
            self.text[tag].append("")

    def handle_data(self, data):
        if self.capture:
            self.text[self.capture][-1] += data

    def handle_endtag(self, tag):
        if tag == self.capture:
            self.capture = None


class PublicSite(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Compare URL paths case-sensitively even on Windows. Only read index pages.
        cls.files = {p.relative_to(DOCS).as_posix() for p in DOCS.rglob("*") if p.is_file()}
        cls.pages = {name: Page(DOCS / name) for name in sorted(cls.files)
                     if Path(name).name == "index.html"}

    def test_metadata(self):
        seen = {"title": set(), "description": set()}
        for name, page in self.pages.items():
            with self.subTest(page=name):
                for key, values, minimum in (("title", page.text["title"], 12),
                                             ("description", page.meta["description"], 40)):
                    self.assertEqual(len(values), 1, key)
                    value = " ".join(values[0].casefold().split())
                    self.assertGreaterEqual(len(value), minimum, key)
                    self.assertNotIn(value, seen[key], f"Duplicate {key}")
                    seen[key].add(value)
                self.assertEqual(len(page.text["h1"]), 1)
                self.assertTrue(page.text["h1"][0].strip())
                for key, values in page.meta.items():
                    if key == "robots" or "bot" in key:
                        self.assertNotRegex(" ".join(values), r"(?i)\b(?:noindex|none)\b")
                self.assertTrue(any(page.meta["og:title"]))
                self.assertTrue(page.text["script"], "Missing JSON-LD")
                for script in page.text["script"]:
                    data = json.loads(script)
                    nodes = data if isinstance(data, list) else [data]
                    self.assertTrue(nodes and all(isinstance(n, dict) and n.get("@context")
                                                  and (n.get("@type") or n.get("@graph")) for n in nodes))

    def test_language_links(self):
        for name, page in self.pages.items():
            with self.subTest(page=name):
                route = name.removesuffix("index.html")
                en = BASE + route.removeprefix("ru/")
                ru = BASE + "ru/" + route.removeprefix("ru/")
                self.assertEqual(page.lang, "ru" if route.startswith("ru/") else "en")
                self.assertEqual(page.canonicals, [BASE + route])
                self.assertEqual(page.meta["og:url"], [BASE + route])
                self.assertCountEqual(page.alternates, [("en", en), ("ru", ru), ("x-default", en)])

    def test_local_links(self):
        root = urlsplit(BASE)
        for name, page in self.pages.items():
            for link in set(page.links + page.meta["og:image"]):
                with self.subTest(page=name, link=link):
                    self.assertTrue(link.strip())
                    target = urlsplit(urljoin(BASE + name.removesuffix("index.html"), link))
                    if target.hostname != root.hostname:
                        continue
                    path = unquote(target.path)
                    self.assertTrue(path.startswith(root.path), "Link outside project site")
                    dest = path.removeprefix(root.path) + ("index.html" if path.endswith("/") else "")
                    self.assertIn(dest, self.files)
                    if target.fragment and dest in self.pages:
                        self.assertIn(unquote(target.fragment), self.pages[dest].ids)

    def test_sitemap(self):
        self.assertIn("index.html", self.pages)
        self.assertIn("ru/index.html", self.pages)
        tree = ET.parse(DOCS / "sitemap.xml")
        urls = tree.findall("s:url/s:loc", {"s": "http://www.sitemaps.org/schemas/sitemap/0.9"})
        self.assertCountEqual([loc.text for loc in urls],
                              [BASE + name.removesuffix("index.html") for name in self.pages])

    def test_discovery_and_limits(self):
        catalog = (DOCS / 'llms.txt').read_text(encoding="utf-8")
        for name, page in self.pages.items():
            path = name.removesuffix("index.html")
            home = "ru/" if path.startswith("ru/") else ""
            url = BASE + path
            with self.subTest(page=name):
                self.assertIn(f"]({url})", catalog)
                self.assertIn("медицинские документы" if home else "medical records",
                              (DOCS / name).read_text(encoding="utf-8"))
                if path != home:
                    self.assertIn(url, {urljoin(BASE + home, a)
                                        for a in self.pages[home + 'index.html'].links})
                graph = json.loads(page.text["script"][0])["@graph"]
                main = next(g for g in graph if g["@type"] in ("TechArticle", "WebPage"))
                self.assertEqual(main["url"], url)
                self.assertEqual(main["inLanguage"], page.lang)
                self.assertEqual(main["description"], page.meta["description"][0])
                self.assertEqual(main["name"], page.text["title"][0])
                self.assertIn(BASE + "assets/forma-sample.zip",
                              {urljoin(url, a) for a in page.links})


if __name__ == "__main__":
    unittest.main()
