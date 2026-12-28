"""Separate integration test. Requires Node, Playwright and its Chromium shell."""
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


class Layout(unittest.TestCase):
    def test_offline_preview(self):
        root = Path(__file__).resolve().parents[2]
        with tempfile.TemporaryDirectory() as temp:
            checkout = Path(temp)
            for name in ("_sitegen", "assets"):
                shutil.copytree(root / name, checkout / name)
            subprocess.run([sys.executable, "-B", "_sitegen/build.py", "preview"],
                           cwd=checkout, check=True)
            subprocess.run(["node", "tests/responsive.cjs", str(checkout / ".preview")],
                           cwd=root, check=True, timeout=120)


if __name__ == "__main__":
    unittest.main()
