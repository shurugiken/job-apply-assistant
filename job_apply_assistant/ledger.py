from contextlib import closing
import csv
from datetime import date
from pathlib import Path
import sqlite3

from .inputs import text

HEADER = ["date", "employer", "address or website", "phone", "how applied", "contact", "result"]
RESULTS = {"review": "Draft for review", "challenge": "Bot check", "stopped": "Stopped"}


def log(out, job, status):
    with closing(sqlite3.connect(out / "ledger.sqlite3")) as db, db:
        db.execute("""CREATE TABLE IF NOT EXISTS log (
            id TEXT, day TEXT, employer TEXT, website TEXT, phone TEXT, method TEXT,
            contact TEXT, result TEXT, manual INTEGER DEFAULT 0)""")
        db.execute("INSERT INTO log VALUES (?,?,?,?,?,?,?,?,0)", (
            job["id"], date.today().isoformat(), job["employer"], job["url"],
            job.get("phone", ""), "Not applied", job.get("contact", ""), RESULTS[status]))


def existing(out, mode):
    uri = (Path(out).resolve() / "ledger.sqlite3").as_uri()
    return sqlite3.connect(f"{uri}?mode={mode}", uri=True)


def record(out, job_id, method, result):
    """Update only if the last attempt for this ID is a pending draft."""
    if not text(method) or not text(result):
        raise ValueError("Enter method and result")
    with closing(existing(out, "rw")) as db, db:
        changed = db.execute("""UPDATE log SET day=?, method=?, result=?, manual=1
            WHERE rowid=(SELECT max(rowid) FROM log WHERE id=?) AND manual=0 AND result=?""",
            (date.today().isoformat(), method, result, job_id, RESULTS["review"]))
        if not changed.rowcount:
            raise ValueError("No pending draft for this job")


def export_log(out):
    def cell(value):
        return "'" + value if value.lstrip().startswith(("=", "+", "-", "@")) else value

    with closing(existing(out, "ro")) as db:
        rows = db.execute("""SELECT day, employer, website, phone, method, contact, result
                             FROM log ORDER BY rowid""").fetchall()
    with (Path(out) / "job-search.csv").open("w", encoding="utf8", newline="") as stream:
        writer = csv.writer(stream, quoting=csv.QUOTE_ALL, lineterminator="\n")
        writer.writerow(HEADER)
        writer.writerows([cell(v) for v in row] for row in rows)
    return len(rows)
