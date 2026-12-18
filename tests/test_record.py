from pathlib import Path
import csv
import tempfile
import unittest


class Record(unittest.TestCase):
    def test_manual_update_only(self):
        from job_apply_assistant import export_log, record
        from job_apply_assistant.ledger import log
        with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parents[1]) as tmp:
            out = Path(tmp)
            job = dict(id="x", employer="Maple\rLibrary", url="https://maple.example.invalid/")
            log(out, job, "review")
            with self.assertRaises(ValueError):
                record(out, "missing", "By hand", "Received")
            with self.assertRaises(ValueError):
                record(out, "x", " ", "Received")
            record(out, "x", "By hand", "Received")
            log(out, job, "review")
            self.assertEqual(export_log(out), 2)
            with (out / "job-search.csv").open(encoding="utf8", newline="") as f:
                first, last = list(csv.DictReader(f))
            self.assertEqual(first["employer"], job["employer"])
            self.assertEqual(first["result"], "Received")
            self.assertEqual(first["how applied"], "By hand")
            self.assertEqual(last["result"], "Draft for review")

            log(out, job, "challenge")
            with self.assertRaises(ValueError):
                record(out, "x", "By hand", "Received")
