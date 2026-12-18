from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import yaml

ROOT = Path(__file__).resolve().parents[1]


class Release(unittest.TestCase):
    def test_every_file(self):
        from tests.leaks import scan
        issues = scan(ROOT)
        self.assertEqual(issues, [], f"Review flagged paths: {issues}")

    def test_scan_gitignore(self):
        from tests.leaks import scan

        def snapshot(root):
            return {p: (p.stat().st_size, p.stat().st_mtime_ns, sha256(p.read_bytes()).digest())
                    for p in root.rglob("*") if p.is_file()}

        ignored = [
            "pkg/__pycache__/mod.cpython-312.pyc", "pkg/__pycache__/note.txt",
            "pkg/.venv/a", "pkg/private/a", "pkg/demo-output/a", "pkg/review/a",
            "pkg/.env", "pkg/mod.pyc", "mod.pyo", "mod.pyd", "pkg/db.sqlite3-wal",
            "x.csv", "pkg/examples/x.csv", "examples/nested/x.csv", ".git/config",
        ]
        included = ["pkg/note.txt", "examples/x.csv", "review", ".env.example", "caf\u00e9.py"]
        with TemporaryDirectory(dir=ROOT) as tmp:
            root = Path(tmp)
            (root / ".gitignore").write_bytes((ROOT / ".gitignore").read_bytes())
            for name in ignored + included:
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(b"1" * 7)
            before = snapshot(root)
            issues = scan(root)
            self.assertEqual(snapshot(root), before)
            self.assertCountEqual(issues, [(name, "possible private data") for name in included])

    def test_scan_uses_current_ignore_file(self):
        from tests.leaks import scan
        with TemporaryDirectory(dir=ROOT) as tmp:
            root = Path(tmp)
            (root / "x.csv").write_bytes(b"1" * 7)
            self.assertEqual(scan(root), [("x.csv", "possible private data")])
            (root / ".gitignore").write_bytes(b"*.csv\n!x.csv\nx.csv\n")
            self.assertEqual(scan(root), [])

    def test_scanner_finds_embedded_and_mixed_case_values(self):
        from tests.leaks import flagged
        for value in (b"sk-" + b"x" * 35, b"AKIA" + b"A" * 16, b"ghp_" + b"a" * 36,
                      b"api_key = '" + b"demo" * 5 + b"'", b"-----BEGIN " + b"PRIVATE KEY-----",
                      b"1234" + b"567" + b"890", b"Gm" + b"AiL", b"w" + b"Gu", b"6" + b"78",
                      b"Bearer " + b"Ab9" * 12, b"Z7hG" * 11):
            self.assertTrue(flagged("images/asset.bin", b"\0Prefix" + value + b"suffix"))
        license_text = (ROOT / "LICENSE").read_bytes()
        self.assertFalse(flagged("LICENSE", license_text))
        self.assertTrue(flagged("other.txt", license_text))
        self.assertTrue(flagged("LICENSE", license_text + b"6" + b"78"))

    def test_distribution(self):
        self.assertEqual((ROOT / ".gitattributes").read_text().splitlines()[0], "* text=auto eol=lf")
        readme = (ROOT / "README.md").read_text("utf8")
        self.assertEqual([s for s in readme.splitlines() if s.startswith("## ")], [
            "## What it does", "## How it works", "## Quick start", "## Use it responsibly",
            "## Current limitations", "## What's next"])
        workflow = yaml.safe_load((ROOT / ".github/workflows/ci.yml").read_text("utf8"))
        steps = workflow["jobs"]["test"]["steps"]
        self.assertTrue(any("unittest" in s.get("run", "") for s in steps))
        self.assertEqual((ROOT / "docs/demo.png").read_bytes()[:8], b"\x89PNG\r\n\x1a\n")
