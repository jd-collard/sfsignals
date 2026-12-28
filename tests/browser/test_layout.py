"""Separate integration test. Requires Node, Playwright and its Chromium shell."""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


class Layout(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.checkout = Path(temp.name)
        for name in ("_sitegen", "assets"):
            shutil.copytree(ROOT / name, self.checkout / name)
        shutil.copyfile(ROOT / "CNAME", self.checkout / "CNAME")

    def build(self, mode):
        return subprocess.check_output(
            [sys.executable, "-B", "_sitegen/build.py", mode], cwd=self.checkout, text=True
        ).strip()

    def check_layout(self, mode):
        subprocess.run(["node", "tests/responsive.cjs", str(self.checkout / ("." + mode))],
                       cwd=ROOT, check=True, timeout=120)

    def test_offline_preview(self):
        self.build("preview")
        self.check_layout("preview")

    def test_bilingual_pages(self):
        # Exercise both file-relative and domain-root links without real subscriptions or issues.
        source = self.checkout / "_sitegen"
        config = source / "site.json"
        url = "https://site-fixture.kit.com/test-page"
        site = {
            "canonical": "https://sfsignals.com/",
            "kit": dict.fromkeys(("url", "verified_url", "approved_url"), url),
            "privacy": {"paragraphs": {
                "en": ["## Your data", "Sample notice."],
                "fr": ["## Vos données", "Exemple de notice."],
            }, "approved_sha256": None},
            "letters": [{"file": "test.json", "slug": "test", "date": "2025-01-02"}],
        }
        config.write_text(json.dumps(site), encoding="utf-8")
        site["privacy"]["approved_sha256"] = self.build("privacy-digest")
        config.write_text(json.dumps(site), encoding="utf-8")
        (source / "letters").mkdir(exist_ok=True)
        reference = "https://example.org/study"
        issue = {
            "title": "Sample issue", "summary": "Sample summary", "paragraphs": ["Sample body."],
            "fr": {"title": "Numéro d’essai", "summary": "Résumé", "paragraphs": ["Texte d’essai."]},
            "references": [{"title": "Test", "url": reference, "verified_url": reference}],
        }
        (source / "letters/test.json").write_text(json.dumps(issue), encoding="utf-8")
        for mode in ("preview", "release"):
            with self.subTest(mode=mode):
                self.build(mode)
                tree = self.checkout / ("." + mode)
                for prefix in ("", "fr"):
                    for route in ("privacy", "letters/test"):
                        self.assertTrue((tree / prefix / route / "index.html").is_file())
                self.check_layout(mode)


if __name__ == "__main__":
    unittest.main()
