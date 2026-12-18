"""Prepare a single application for human review."""

from pathlib import Path

from .browser import fill_form
from .drafts import decision, draft
from .inputs import EXAMPLES, load_jobs, load_sheet, valid_url
from .ledger import export_log, log, record


def screen(jobs, *, sheet=EXAMPLES / "answers.yaml", provider=None):
    rules, _, _ = load_sheet(sheet)
    return [{"id": job["id"], "employer": job["employer"], "title": job["title"],
             "decision": decision(job, rules, provider)} for job in load_jobs(jobs)]


def review(jobs, job_id, *, out, sheet=EXAMPLES / "answers.yaml", resume=EXAMPLES / "resume.txt",
           provider=None, headless=True, handoff=None):
    rules, answers, keys = load_sheet(sheet)
    job = next((j for j in load_jobs(jobs) if j["id"] == job_id), None)
    if not job or decision(job, rules, provider) != "review":
        raise ValueError("Choose a job that passed screening")
    return prepare(job, answers, keys, resume, provider, Path(out), headless, handoff)


def prepare(job, answers, keys, resume, provider, out, headless, handoff, *, demo_url=None):
    target = dict(job, url=demo_url or job["url"])
    if not valid_url(target["url"], job["adapter"]):
        raise ValueError("Use the local demo for example jobs")
    letter = draft(job, keys["name"], resume, provider)
    values = {q: letter if a == "{draft}" else a for q, a in answers.items()}
    out.mkdir(parents=True, exist_ok=True)
    index = 1
    while True:
        stem = job["id"] if index == 1 else f"{job['id']}-{index}"
        note, image = out / f"{stem}.txt", out / f"{stem}.png"
        index += 1
        if image.exists():
            continue
        try:
            with note.open("x", encoding="utf8", newline="\n") as stream:
                stream.write(letter)
            break
        except FileExistsError:
            continue
    result = fill_form(target, values, image, headless=headless, handoff=handoff)
    result["letter"] = str(note)
    result["screenshot"] = str(image) if result["status"] == "review" else None
    log(out, job, result["status"])
    return dict(result, id=job["id"], out=str(out))
