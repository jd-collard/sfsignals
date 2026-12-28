"""Black-box coverage. All example publications live in disposable copies."""
import hashlib
import json
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from urllib.parse import urljoin, urlsplit
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]
BASE = "https://sfsignals.com/"
SIGNUP = "https://site-fixture.kit.com/test-page"


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def fingerprint(folder):
    return {f.relative_to(folder): hashlib.sha256(f.read_bytes()).digest()
            for f in folder.rglob("*") if f.is_file()}


def link(title, url):
    return {"title": title, "url": url, "verified_url": url}


def kit(url):
    return {"url": url, "verified_url": url, "approved_url": url}


class Site(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name).resolve()
        self.root = self.folder / "site"
        for name in ("_sitegen", "assets"):
            shutil.copytree(ROOT / name, self.root / name)
        shutil.copyfile(ROOT / "CNAME", self.root / "CNAME")
        self.preview = self.root / ".preview"
        self.release = self.root / ".release"
        self.config = self.root / "_sitegen/site.json"
        self.letters = self.root / "_sitegen/letters"
        self.letters.mkdir(exist_ok=True)
        self.site = {"canonical": None, "kit": kit(None), "letters": [],
                     "privacy": {"paragraphs": [], "approved_sha256": None}}

    def run_build(self, mode="release", error=None, args=()):
        write(self.config, self.site)
        result = subprocess.run([sys.executable, "-B", "_sitegen/build.py", mode, *args],
                                cwd=self.root, capture_output=True, text=True)
        if error is not None:
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(error, result.stderr)
            return result.stderr
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout.strip()

    def authorize_fixture(self):
        self.site["canonical"] = BASE
        self.site["kit"] = kit(SIGNUP)
        self.site["privacy"]["paragraphs"] = {
            "en": ["## Privacy terms", "Example notice.", "A & B."],
            "fr": ["## Vos droits", "Exemple de notice."],
        }
        self.site["privacy"]["approved_sha256"] = self.run_build("privacy-digest")

    def add(self, slug="alpha", day="2023-01-03", **changes):
        entry = {"file": slug + ".json", "slug": slug, "date": day}
        data = {"title": f"Test {slug} & sample", "summary": f"Issue {slug}",
                "paragraphs": ["A <script>bad</script> and B."],
                "fr": {"title": f"Essai {slug}", "summary": f"Numéro {slug}",
                       "paragraphs": ["Texte en français."]},
                "references": [link("Research & evidence", "https://example.org/study")]}
        write(self.letters / entry["file"], {**data, **changes})
        self.site["letters"].append(entry)
        return entry

    def read(self, name="index.html"):
        return (self.release / name).read_text(encoding="utf-8")

    def test_pages_exclusions_and_local_typography(self):
        excludes = (ROOT / "_config.yml").read_text()
        self.assertIn("exclude:", excludes)
        for path in ("tests", "_sitegen", "AGENTS.md", "README.md", ".preview", ".release"):
            self.assertIn("  - " + path, excludes.splitlines())
        self.run_build("preview")
        assets = self.preview / "assets"
        css = (assets / "site.css").read_text()
        self.assertIn(":focus-visible", css)
        self.assertNotIn("@import", css)
        fonts = re.findall(r"url\(([^)]+)\)", css)
        self.assertEqual(len(fonts), 4)
        for font in fonts:
            self.assertTrue(font.startswith("fonts/"))
            self.assertTrue((assets / font).read_bytes().startswith(b"wOF2"))
        license_text = (assets / "fonts/OFL.txt").read_text()
        self.assertIn("SIL OPEN FONT LICENSE", license_text)
        self.assertEqual(license_text, (ROOT / "assets/fonts/OFL.txt").read_text())
        self.assertTrue((assets / "jdc-pro.webp").read_bytes().startswith(b"RIFF"))
        self.assertIn("<svg", (assets / "mark.svg").read_text())

    def test_preview_is_private_and_does_not_bind_domain(self):
        log = self.run_build("preview")
        self.assertIn("Kit", log)
        self.assertIn("privacy", log)
        for name in ("index.html", "privacy/index.html", "fr/privacy/index.html", "404.html"):
            page = (self.preview / name).read_text()
            self.assertIn("noindex", page)
            self.assertNotIn("Subscribe to", page)
            self.assertNotIn('rel="canonical"', page)
        home = (self.preview / "index.html").read_text()
        self.assertIn('href="privacy/index.html"', home)
        self.assertIn("Letters on", home)
        self.assertIn("Jean-David Collard, PhD", home)
        for file in ("CNAME", "archive", "letters", "sitemap.xml"):
            self.assertFalse((self.preview / file).exists())
        self.run_build(error="Release blocked")
        self.assertFalse(self.release.exists())

    def test_zero_issues_and_share_assets(self):
        self.authorize_fixture()
        self.run_build()
        self.assertEqual((self.root / "CNAME").read_bytes(), (self.release / "CNAME").read_bytes())
        self.assertEqual(self.read().count(f'href="{SIGNUP}"'), 1)
        self.assertIn("A &amp; B.", self.read("privacy/index.html"))
        for part in ("letters", "archive"):
            self.assertFalse((self.release / part).exists())
            self.assertNotIn(f"/{part}/", self.read())
            self.assertNotIn(f"/{part}/", self.read("sitemap.xml"))
        self.assertNotIn("jdcollard.com/notes", self.read())
        image = (self.release / "assets/share.png").read_bytes()
        self.assertEqual(image[:8], b"\x89PNG\r\n\x1a\n")
        self.assertEqual(struct.unpack(">II", image[16:24]), (1200, 630))
        self.assertEqual(self.read("assets/signal.svg").count("<path "), 75)

    def test_order_and_removal_in_same_output(self):
        self.authorize_fixture()
        a = self.add()
        self.run_build()
        self.assertIn('href="/archive/"', self.read())
        self.assertIn("Test alpha &amp; sample", self.read())
        b = self.add("beta", "2024-02-29")
        self.run_build()
        self.assertIn("Test beta", self.read())
        self.assertNotIn("Test alpha", self.read())
        archive = self.read("archive/index.html")
        self.assertLess(archive.index("Test beta"), archive.index("Test alpha"))
        self.assertIn('datetime="2024-02-29"', archive)
        b["date"] = a["date"]
        self.run_build()
        self.assertIn("Test alpha", self.read())
        before = fingerprint(self.release)
        self.run_build()
        self.assertEqual(before, fingerprint(self.release))
        self.site["letters"] = [b]
        self.run_build()
        self.assertFalse((self.release / "letters/alpha").exists())
        self.assertFalse((self.release / "fr/letters/alpha").exists())
        self.assertNotIn("alpha", self.read("sitemap.xml"))
        self.assertNotIn("alpha", self.read("archive/index.html"))
        self.site["letters"].clear()
        self.run_build()
        self.assertFalse((self.release / "archive").exists())
        self.assertFalse((self.release / "letters").exists())
        self.assertFalse((self.release / "fr/letters").exists())
        self.assertNotIn("/letters/", self.read("sitemap.xml"))

    def test_metadata_sitemap_and_internal_links(self):
        self.authorize_fixture()
        self.add()
        self.add("beta")
        self.run_build()
        titles, descriptions, urls = set(), set(), set()
        for path in self.release.rglob("*.html"):
            html = path.read_text()
            self.assertNotRegex(html, r"(?m)[ \t]+$", str(path))
            route = path.relative_to(self.release).as_posix().removesuffix("index.html")
            self.assertNotRegex(html, r"<(form|script|input|iframe)\b|Private preview|\.preview")
            lang = "fr" if route.startswith("fr/") else "en"
            self.assertIn(f'<html lang="{lang}">', html)
            self.assertIn(f'content="{BASE}assets/share.png"', html)
            title = re.search(r"<title>(.*?)</title>", html)[1]
            desc = re.search(r'<meta name="description" content="(.*?)"', html)[1]
            self.assertNotIn(title, titles)
            self.assertNotIn(desc, descriptions)
            titles.add(title)
            descriptions.add(desc)
            if path.name == "404.html":
                self.assertIn("noindex", html)
                self.assertIn('href="/"', html)
                self.assertNotIn('rel="canonical"', html)
                route = "letters/unknown/missing-page"
            else:
                urls.add(BASE + route)
                self.assertIn(f'rel="canonical" href="{BASE}{route}"', html)
                self.assertIn(f'property="og:url" content="{BASE}{route}"', html)
                self.assertNotIn("noindex", html)
            for attr in re.findall(r'(?:href|src)="(.*?)"', html):
                if attr.startswith("#"):
                    # Fragment navigation stays in the current document, including a 404
                    # served under an arbitrary path that has no file on disk.
                    self.assertIn(f'id="{attr[1:]}"', html)
                    continue
                url = urlsplit(urljoin(BASE + route, attr))
                self.assertEqual(url.scheme, "https")
                if url.hostname == "sfsignals.com":
                    target = self.release / url.path.lstrip("/")
                    self.assertTrue((target / "index.html" if target.is_dir() else target).is_file(), attr)
        sitemap = ElementTree.fromstring(self.read("sitemap.xml"))
        self.assertEqual(sorted(urls), sorted(node.text for node in sitemap.findall(".//{*}loc")))
        self.assertIn("Allow: /", self.read("robots.txt"))
        self.assertNotIn("Disallow:", self.read("robots.txt"))
        self.assertIn(BASE + "sitemap.xml", self.read("robots.txt"))

    def test_confirmed_sources_only_and_safe_markup(self):
        self.authorize_fixture()
        note = "https://www.jdcollard.com/notes/test-note/"
        entry = self.add(notes=[link("Example", note), {"url": "https://example.com/pending"}])
        self.run_build()
        page = self.read("letters/alpha/index.html")
        self.assertIn(note, page)
        self.assertNotIn("pending", page)
        self.assertIn("&lt;script&gt;", page)
        self.assertIn("Research &amp; evidence", page)
        self.assertIn("January 3, 2023", page)
        self.assertIn("By Jean-David Collard, PhD", page)
        data = json.loads((self.letters / entry["file"]).read_text())
        data["notes"][0]["url"] = note + "changed"
        write(self.letters / entry["file"], data)
        self.run_build()
        self.assertNotIn("Full notes", self.read("letters/alpha/index.html"))
        data["references"] = [link("Bad", "javascript:void(0)")]
        write(self.letters / entry["file"], data)
        self.run_build(error="HTTPS")

    def test_unlisted_content_omitted_even_from_preview(self):
        self.authorize_fixture()
        (self.letters / "ignored.json").write_text("UNLISTED")
        (self.root / "assets/private.txt").write_text("UNLISTED")
        self.add()
        for mode in ("preview", "release"):
            self.run_build(mode)
            for f in (self.root / ("." + mode)).rglob("*"):
                if f.is_file():
                    self.assertNotIn(b"UNLISTED", f.read_bytes())
        page = (self.preview / "archive/index.html").read_text()
        self.assertIn('href="../letters/alpha/index.html"', page)

    def test_invalid_slug_or_day_leaves_existing_tree_unchanged(self):
        self.authorize_fixture()
        self.run_build()
        before = fingerprint(self.release)
        entry = self.add()
        for slug in ("A", "two--words", "../outside", "space here", "abc-", "x/y"):
            with self.subTest(slug=slug):
                entry["slug"] = slug
                self.run_build(error="invalid slug")
        entry["slug"] = "alpha"
        for day in ("2024-1-01", "2023-02-29", "9999-12-31", "20240101"):
            with self.subTest(day=day):
                entry["date"] = day
                self.run_build(error="SF Signals")
        self.assertEqual(before, fingerprint(self.release))

    def test_malformed_manifest_never_unpublishes(self):
        self.authorize_fixture()
        self.add()
        self.run_build()
        before = fingerprint(self.release)
        for value in ({}, "", None):
            self.site["letters"] = value
            self.run_build(error="letters must be an array")
            self.assertEqual(before, fingerprint(self.release))

    def test_only_public_permalinks_are_accepted(self):
        self.authorize_fixture()
        self.add()
        path = self.letters / "alpha.json"
        data = json.loads(path.read_text())
        for address in ("https://127.0.0.1/test", "https://internal.localhost/page",
                        "https://example.internal/a"):
            write(path, {**data, "references": [link("Test", address)]})
            self.run_build(error="HTTPS")
        for tail in ("", "index.html", "old-preview.html", "note/?preview=1", "note/#here"):
            url = "https://www.jdcollard.com/notes/" + tail
            write(path, {**data, "notes": [link("Test", url)]})
            self.run_build(error="permalink")

    def test_duplicates_report_both_files_before_writing(self):
        self.authorize_fixture()
        self.add()
        self.add("other")["slug"] = "alpha"
        log = self.run_build(error="Duplicate slug")
        for filename in ("alpha.json", "other.json"):
            self.assertIn(filename, log)
        self.assertFalse(self.release.exists())

    def test_two_slugs_cannot_reuse_one_letter(self):
        self.authorize_fixture()
        first = self.add()
        self.site["letters"].append({**first, "slug": "beta"})
        message = self.run_build(error="Duplicate source")
        for label in ("alpha.json", "alpha", "beta"):
            self.assertIn(label, message)
        self.assertFalse(self.release.exists())

    def test_no_confirmed_source_preserves_last_good_release(self):
        self.authorize_fixture()
        self.run_build()
        before = fingerprint(self.release)
        self.add(references=[{"url": "https://example.org/pending"}])
        self.run_build(error="no confirmed sources")
        self.assertEqual(fingerprint(self.release), before)

    def test_duplicate_json_key_never_silently_overwrites_a_title(self):
        self.authorize_fixture()
        row = self.add()
        path = self.letters / row["file"]
        path.write_text('{"title":"other",' + path.read_text()[1:])
        self.run_build(error="duplicate key title")
        self.assertFalse(self.release.exists())

    def test_sources_cannot_leave_letters_folder(self):
        self.authorize_fixture()
        row = self.add()
        (self.letters / "escape.json").symlink_to(self.config)
        for item in ("../site.json", str(self.config), "escape.json", "x/../../site.json"):
            row["file"] = item
            self.run_build(error="unsafe letter")
        self.assertFalse(self.release.exists())

    def test_kit_url_must_be_public_and_exact(self):
        self.authorize_fixture()
        for url in ("http://sample.kit.com/page", "https://app.kit.com/landing-pages/123/edit",
                    "https://app.kit.com/form", "https://a.kit.com/preview", "https://localhost/a",
                    "https://user@sample.kit.com/form", SIGNUP + "?preview=1", SIGNUP + "/edit",
                    "https://a.kit.com.bad.test/path", "https://a.kit.com/%2Fedit"):
            with self.subTest(url=url):
                self.site["kit"] = kit(url)
                self.run_build(error="Kit")
        for key in ("url", "verified_url", "approved_url"):
            self.site["kit"] = {**kit(SIGNUP), key: SIGNUP + "changed"}
            self.run_build(error="Kit")
        self.run_build("preview")
        self.assertNotIn("kit.com", (self.preview / "index.html").read_text())

    def test_local_review_never_enables_signup_or_overrides_public_text(self):
        self.authorize_fixture()
        review = self.folder / "review.md"
        review.write_text("# Notice\n\n## Français\n### Droit & accès\nTexte privé.\n"
                          "## English\n### Your rights\nMy <script>draft</script>.")
        args = ["--review-notice", str(review)]
        self.run_build("preview", args=args)
        self.assertIn("<h2>Droit &amp; accès</h2>", (self.preview / "fr/privacy/index.html").read_text())
        self.assertIn("My &lt;script&gt;", (self.preview / "privacy/index.html").read_text())
        self.assertNotIn(SIGNUP, (self.preview / "index.html").read_text())
        for mode in ("release", "privacy-digest", "check-pages"):
            self.run_build(mode, error="preview only", args=args)
        self.run_build()
        self.assertIn("Exemple de notice.", self.read("fr/privacy/index.html"))
        self.assertNotIn("Texte privé", self.read("fr/privacy/index.html"))
        review.write_text("## Français\nSeul")
        self.run_build("preview", error="Missing English", args=args)
        review.replace(self.root / "draft.md")
        self.run_build("preview", error="outside the checkout",
                       args=["--review-notice", str(self.root / "draft.md")])

    def test_both_languages_covered_by_one_approval(self):
        for lang in ("fr", "en"):
            self.authorize_fixture()
            self.site["privacy"]["paragraphs"][lang][1] += " changed"
            self.run_build(error="privacy")
            self.run_build("preview")
            self.assertNotIn(SIGNUP, (self.preview / "index.html").read_text())
            self.assertNotIn("changed", (self.preview / "fr/privacy/index.html").read_text())
            self.site["privacy"]["paragraphs"][lang] = []
            self.site["privacy"]["approved_sha256"] = self.run_build("privacy-digest")
            self.run_build(error="privacy")

    def test_paired_issues_and_privacy(self):
        self.authorize_fixture()
        self.add()
        self.run_build()
        for pair in ("privacy/", "letters/alpha/"):
            english = self.read(pair + "index.html")
            french = self.read("fr/" + pair + "index.html")
            self.assertIn(f'href="/fr/{pair}">Lire en français</a>', english)
            self.assertIn(f'href="/{pair}">Read in English</a>', french)
            for page in (english, french):
                for lang, path in (("en", pair), ("fr", "fr/" + pair)):
                    self.assertIn(f'rel="alternate" hreflang="{lang}" href="{BASE}{path}"', page)
        self.assertIn('datetime="2023-01-03">3 janvier 2023', french)
        self.assertIn("Texte en français.", french)
        self.assertIn("https://example.org/study", french)
        self.assertIn("Par Jean-David Collard, PhD", french)
        self.assertNotIn("Texte en français.", english)
        self.run_build("preview")
        for path in ("privacy", "fr/privacy", "letters/alpha", "fr/letters/alpha"):
            page = self.preview / path / "index.html"
            target = path.removeprefix("fr/") if path.startswith("fr/") else "fr/" + path
            link = re.search(r'<a [^>]+hreflang="(?:en|fr)" href="([^"]+)"', page.read_text())[1]
            self.assertEqual((page.parent / link).resolve(), self.preview / target / "index.html")

    def test_incomplete_translation_leaves_release_unchanged(self):
        self.authorize_fixture()
        self.run_build()
        before = fingerprint(self.release)
        self.add(fr=None)
        self.run_build(error="missing fr edition")
        self.assertEqual(fingerprint(self.release), before)

    def test_domain_and_exact_notice_required(self):
        self.authorize_fixture()
        self.site["canonical"] = "https://www.sfsignals.com/"
        self.run_build(error="canonical")
        self.site["canonical"] = BASE
        for paragraphs in ([], ["New"], ["Example notice.", "A & B. "]):
            self.site["privacy"]["paragraphs"] = paragraphs
            self.run_build(error="privacy")
            self.run_build("preview")
            self.assertNotIn(SIGNUP, (self.preview / "index.html").read_text())
        self.authorize_fixture()
        (self.root / "CNAME").write_text("example.org")
        self.run_build(error="CNAME")

    def test_pages_check_requires_current_approvals_and_exact_root(self):
        self.run_build("check-pages", error="Release blocked")
        self.authorize_fixture()
        self.run_build()
        self.run_build("check-pages", error="missing or unsafe index.html")
        shutil.copytree(self.release, self.root, dirs_exist_ok=True)
        self.assertIn("matches", self.run_build("check-pages"))
        (self.root / "index.html").write_text("Private preview.")
        self.run_build("check-pages", error="out of date index.html")
        self.assertEqual((self.root / "index.html").read_text(), "Private preview.")
        self.site["kit"]["url"] = None
        self.run_build("check-pages", error="Release blocked")

    def test_pages_check_detects_stale_pages_even_after_release_rebuilt(self):
        self.authorize_fixture()
        self.add()
        self.run_build()
        shutil.copytree(self.release, self.root, dirs_exist_ok=True)
        self.assertIn("matches", self.run_build("check-pages"))
        self.site["letters"].clear()
        self.run_build()
        shutil.copytree(self.release, self.root, dirs_exist_ok=True)
        failure = self.run_build("check-pages", error="unexpected letters/alpha/index.html")
        self.assertIn("unexpected archive/index.html", failure)

    def test_foreign_output_is_preserved(self):
        self.authorize_fixture()
        self.release.mkdir()
        (self.release / "index.html").write_text("unrelated")
        self.run_build(error="unrelated directory")
        self.assertEqual(self.read(), "unrelated")


if __name__ == "__main__":
    unittest.main()
