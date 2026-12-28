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
        # Only the disposable copy simulates two public verifications.
        source = self.checkout / "_sitegen"
        config = source / "site.json"
        site = json.loads(config.read_text(encoding="utf-8"))
        for record in site["kit"].values():
            record["verified_url"] = record["url"]
        (source / "letters").mkdir(exist_ok=True)
        reference = "https://example.org/study"
        issue = {
            "title": "Sample issue", "summary": "Sample summary", "paragraphs": ["Sample body."],
            "fr": {"title": "Numéro d’essai", "summary": "Résumé", "paragraphs": ["Texte d’essai."]},
            "references": [{"title": "Test", "url": reference, "verified_url": reference}],
        }
        entries = []
        for slug, day in (("alpha", "2025-01-02"), ("beta", "2025-02-01")):
            entries.append({"file": slug + ".json", "slug": slug, "date": day})
            (source / "letters" / (slug + ".json")).write_text(json.dumps(issue), encoding="utf-8")

        for issues, count in (([], 5), (entries, 11), ([], 5)):
            site["letters"] = issues
            config.write_text(json.dumps(site), encoding="utf-8")
            for mode in ("preview", "release"):
                with self.subTest(mode=mode, count=count):
                    self.build(mode)
                    tree = self.checkout / ("." + mode)
                    self.assertEqual(len(list(tree.rglob("*.html"))), count)
                    self.check_layout(mode)


if __name__ == "__main__":
    unittest.main()
