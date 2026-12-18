import csv
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from urllib.parse import quote

import yaml

ROOT = Path(__file__).resolve().parents[1]
EX = ROOT / "examples"


def snapshot(root):
    return {p: (p.stat().st_size, p.stat().st_mtime_ns, hashlib.sha256(p.read_bytes()).digest())
            for p in root.rglob("*") if p.is_file()}


class Commands(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=ROOT)
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name)
        self.jobs = self.work / "jobs.json"
        self.sheet = self.work / "answers.yaml"
        self.env = dict(os.environ, PYTHONPATH=str(ROOT), PYTHONUTF8="1")
        self.env.pop("JAA_MODEL_KEY", None)

    def cli(self, *args, error=False):
        proc = subprocess.run([sys.executable, "-B", "-m", "job_apply_assistant", *args],
                              stdin=subprocess.DEVNULL, capture_output=True, encoding="utf8", cwd=self.work,
                              env=self.env, timeout=55)
        self.assertEqual(proc.returncode, 2 if error else 0, proc.stderr)
        if error:
            self.assertEqual(proc.stdout, "")
            self.assertIn("error", proc.stderr.lower())
            self.assertNotIn("Traceback", proc.stderr)
            return proc.stderr
        self.assertEqual(proc.stderr, "")
        return json.loads(proc.stdout)

    def data(self):
        return json.loads((EX / "jobs.json").read_text("utf8"))

    def test_screen_json_and_csv_read_only(self):
        rows = self.data()
        rows[0]["employer"] = 'Café "Été" \\ ' + "x" * 4000
        rows[0]["hourly"] = 24
        self.jobs.write_text(json.dumps(rows), "utf8")
        other = self.work / "jobs.csv"
        with other.open("w", newline="", encoding="utf8") as f:
            writer = csv.DictWriter(f, fieldnames=rows[0])
            writer.writeheader()
            writer.writerows(rows)
        before = snapshot(self.work)
        results = self.cli("screen", self.jobs)
        self.assertEqual(results, self.cli("screen", other))
        self.assertEqual(results[0]["employer"], rows[0]["employer"])
        self.assertEqual([r["decision"] for r in results], ["review", "pay", "place", "lane"])
        self.assertEqual(before, snapshot(self.work))

    def test_invalid_intake_and_missing_inputs(self):
        self.assertIn("error", self.cli("screen", self.jobs, error=True))
        for raw in ("[", "{}", "[]", "[null]", '[{"id":"x"}]'):
            self.jobs.write_text(raw)
            self.assertIn("input", self.cli("screen", self.jobs, error=True))
        row = self.data()[0]
        for change in ({"hourly": "NaN"}, {"hourly": True}, {"hourly": -1}, {"employer": ""},
                       {"url": "file:///bad"}, {"url": "https://lever.co.example.invalid/"},
                       {"url": "https://user@lever.co/"}, {"adapter": "other"}, {"id": "../file"}):
            self.jobs.write_text(json.dumps([dict(row, **change)]))
            self.cli("screen", self.jobs, error=True)
        self.jobs.write_text(json.dumps([row, row]))
        self.cli("screen", self.jobs, error=True)
        self.cli("review", EX / "jobs.json", "unknown", "--sheet", EX / "answers.yaml", "--resume", EX / "resume.txt", "--headless", error=True)
        self.cli("review", EX / "jobs.json", "blue", "--sheet", EX / "answers.yaml", "--resume", EX / "resume.txt", "--headless", error=True)
        self.assertFalse((self.work / "review").exists())

    def test_sheet_validation_read_only(self):
        data = yaml.safe_load((EX / "answers.yaml").read_text("utf8"))
        self.assertGreater(self.cli("validate", EX / "answers.yaml")["entries"], 3)
        entry = data["entries"][0]
        for bad in (None, {}, dict(entry, answer="  "), dict(entry, question_patterns=[]),
                    dict(entry, approved_on="yesterday"), dict(entry, source="unapproved"),
                    dict(entry, answer=[]), dict(entry, key="collision"), entry):
            self.sheet.write_text(yaml.safe_dump(dict(data, entries=[*data["entries"], bad])))
            before = snapshot(self.work)
            self.assertIn("sheet", self.cli("validate", self.sheet, error=True))
            self.assertEqual(before, snapshot(self.work))
        for raw in ("", "key: [", "entries: []", "entries: {}\nentries: []"):
            self.sheet.write_text(raw)
            self.cli("validate", self.sheet, error=True)

    def test_demo_and_log(self):
        result = self.cli("demo")
        self.assertEqual([r["decision"] for r in result["screen"]], ["review", "pay", "place", "lane"])
        self.assertEqual(result["status"], "review")
        self.assertIn("Email", result["filled"])
        self.assertEqual(result["ask"], ["When can you start?"])
        out = self.work / "demo-output"
        self.assertEqual((out / "north.png").read_bytes()[:8], b"\x89PNG\r\n\x1a\n")
        letter = (out / "north.txt").read_text("utf8")
        self.assertIn("Jordan Rivera", letter)
        self.assertIn((EX / "resume.txt").read_text("utf8").splitlines()[0], letter)
        db = sqlite3.connect((out / "ledger.sqlite3").as_uri() + "?mode=ro", uri=True)
        try:
            self.assertEqual(db.execute("select result from log").fetchall(), [("Draft for review",)])
        finally:
            db.close()
        self.assertEqual(self.cli("export", "--out", out)["rows"], 1)
        with (out / "job-search.csv").open(encoding="utf8", newline="") as f:
            row, = list(csv.DictReader(f))
        self.assertEqual(list(row), ["date", "employer", "address or website", "phone",
                                     "how applied", "contact", "result"])
        self.assertEqual(row["employer"], "Northwind Clinic")
        self.assertEqual(row["result"], "Draft for review")
        self.assertEqual(row["how applied"], "Not applied")

    def test_provider_contract_and_no_secret_echo(self):
        secret = 'mock/"\\?é=' + "q" * 26
        plugin = self.work / "sample.py"
        plugin.write_text('def decide(task, data, key):\n    return False\n')
        self.cli("screen", EX / "jobs.json", "--provider", "sample:decide", error=True)
        self.env["JAA_MODEL_KEY"] = secret
        args = ("screen", EX / "jobs.json", "--provider", "sample:decide")
        self.assertEqual([r["decision"] for r in self.cli(*args)],
                         ["model", "pay", "place", "lane"])
        for action in ("raise RuntimeError(key)", "return key",
                       "return __import__('urllib.parse', fromlist=['quote']).quote(key, safe='')",
                       "return __import__('json').dumps(key)",
                       "return __import__('json').dumps(__import__('json').dumps(key))"):
            plugin.write_text("def decide(task, data, key):\n    " + action + "\n")
            err = self.cli(*args, error=True)
            for variant in (secret, quote(secret, safe=""), json.dumps(secret), json.dumps(json.dumps(secret))):
                self.assertNotIn(variant, err)

    def test_missing_ledger(self):
        self.cli("export", error=True)
        self.assertFalse((self.work / "review").exists())
