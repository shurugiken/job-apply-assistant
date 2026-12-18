"""Strict local inputs. Only approved, unambiguous prompts become answers."""

import csv
from datetime import date
import json
import math
from pathlib import Path
import re
from urllib.parse import urlsplit

import yaml

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
HOSTS = {
    "greenhouse": ("greenhouse.io", "greenhouse.com"),
    "lever": ("lever.co",),
    "ashby": ("ashbyhq.com",),
    "smartrecruiters": ("smartrecruiters.com",),
}


def check(ok):
    if not ok:
        raise ValueError("Invalid input")


def unique(pairs):
    result = {}
    for key, value in pairs:
        check(isinstance(key, str) and key not in result)
        result[key] = value
    return result


class SheetLoader(yaml.SafeLoader):
    def construct_mapping(self, node, deep=False):
        return unique(self.construct_pairs(node, deep=deep))


def label(text):
    return " ".join(re.sub(r"^\s*[*✱]|\s*(?:[*✱]|\(required\))\s*$", "", text,
                           flags=re.I).casefold().split())


def text(value):
    return isinstance(value, str) and bool(value.strip()) and "\0" not in value


def strings(values):
    check(isinstance(values, list) and values and all(text(v) for v in values))
    return [v.strip().casefold() for v in values]


def money(value):
    check(type(value) in (int, float, str))
    number = float(value)
    check(math.isfinite(number) and number >= 0)
    return number


def load_sheet(path):
    try:
        doc = yaml.load(Path(path).read_text("utf-8-sig"), Loader=SheetLoader)
        check(isinstance(doc, dict) and set(doc) == {"screen", "entries"})
        rules = doc["screen"]
        check(isinstance(rules, dict) and set(rules) == {"hourly_floor", "places", "lanes"})
        rules["hourly_floor"] = money(rules["hourly_floor"])
        for field in ("places", "lanes"):
            rules[field] = strings(rules[field])
        answers, keys = {}, {}
        check(isinstance(doc["entries"], list))
        for entry in doc["entries"]:
            check(isinstance(entry, dict) and set(entry) == {
                "source", "approved_on", "key", "answer", "question_patterns"})
            check(entry["source"] == "owner-approved")
            date.fromisoformat(str(entry["approved_on"]))
            key, answer = entry["key"], entry["answer"]
            check(text(key) and re.fullmatch("[a-z][a-z0-9_]*", key) and key not in keys)
            if isinstance(answer, bool):
                answer = "Yes" if answer else "No"
            elif type(answer) in (float, int):
                check(math.isfinite(answer))
                answer = str(answer)
            check(text(answer) and (key == "cover") == (answer == "{draft}"))
            keys[key] = answer
            for pattern in strings(entry["question_patterns"]):
                prompt = label(pattern)
                check(prompt and prompt not in answers)
                answers[prompt] = answer
        check("name" in keys and text(keys["name"]))
        return rules, answers, keys
    except (OSError, ValueError, TypeError, OverflowError, RecursionError, yaml.YAMLError):
        raise ValueError("Invalid answer sheet") from None


def valid_url(url, adapter, *, example=False):
    if re.search(r"[\s\\\x00-\x1f]", url):
        return False
    parts = urlsplit(url)
    host = parts.hostname or ""
    if parts.username is not None or parts.password is not None:
        return False
    if host == "127.0.0.1":
        return parts.scheme == "http" and bool(parts.port)
    allowed = HOSTS[adapter]
    if example and re.fullmatch(r"[a-z]+\.example\.invalid", host):
        allowed = (*allowed, host)
    return (parts.scheme == "https" and parts.port in (None, 443)
            and any(host == d or host.endswith("." + d) for d in allowed))


def load_jobs(path):
    required = {"id", "employer", "title", "place", "lane", "adapter", "url"}
    optional = {"phone", "contact", "description"}
    try:
        with Path(path).open(encoding="utf-8-sig", newline="") as stream:
            if Path(path).suffix.lower() == ".csv":
                reader = csv.DictReader(stream, strict=True)
                check(reader.fieldnames and len(reader.fieldnames) == len(set(reader.fieldnames)))
                jobs = list(reader)
            else:
                check(Path(path).suffix.lower() == ".json")
                jobs = json.load(stream, object_pairs_hook=unique)
        check(isinstance(jobs, list) and jobs)
        seen = set()
        for job in jobs:
            check(isinstance(job, dict) and required <= job.keys() <= required | optional | {"hourly"})
            check(all(text(job[k]) for k in required))
            check(all(isinstance(job.get(k, ""), str) for k in optional))
            check(re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,59}", job["id"]) and job["id"] not in seen)
            seen.add(job["id"])
            check(job["adapter"] in HOSTS and valid_url(job["url"], job["adapter"], example=True))
            job["hourly"] = money(job["hourly"])
        return jobs
    except (KeyError, TypeError, OSError, ValueError, OverflowError, RecursionError, csv.Error):
        raise ValueError("Invalid job input") from None
