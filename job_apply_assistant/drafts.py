"""A provider may reject a job or select facts. It never supplies prose."""

import importlib
import os
from pathlib import Path


def plugin(spec):
    if not spec:
        return None
    key = os.environ.get("JAA_MODEL_KEY")
    if not key:
        raise ValueError("Set JAA_MODEL_KEY for a provider")
    try:
        module, function = spec.split(":")
        call = getattr(importlib.import_module(module), function)
        if not callable(call):
            raise TypeError
    except Exception:
        raise ValueError("Cannot load provider") from None
    return lambda task, data: call(task, data, key)


def ask(provider, task, data):
    try:
        return provider(task, data)
    except Exception:
        raise ValueError("Provider call failed") from None


def decision(job, rules, provider):
    if job["hourly"] < rules["hourly_floor"]:
        return "pay"
    if job["place"].strip().casefold() not in rules["places"]:
        return "place"
    if job["lane"].strip().casefold() not in rules["lanes"]:
        return "lane"
    if provider:
        verdict = ask(provider, "screen", {"job": dict(job), "rules": {
            k: list(v) if isinstance(v, list) else v for k, v in rules.items()}})
        if type(verdict) is not bool:
            raise ValueError("Invalid provider decision")
        if not verdict:
            return "model"
    return "review"


def draft(job, name, resume, provider):
    facts = [s.strip() for s in Path(resume).read_text("utf-8-sig").splitlines() if s.strip()]
    if not facts:
        raise ValueError("Empty resume")
    chosen = list(range(min(2, len(facts))))
    if provider:
        chosen = ask(provider, "cover", {"job": dict(job), "facts": facts.copy()})
        if (type(chosen) is not list or not 1 <= len(chosen) <= 3
                or any(type(i) is not int or not 0 <= i < len(facts) for i in chosen)
                or len(set(chosen)) != len(chosen)):
            raise ValueError("Invalid provider fact selection")
    body = " ".join(facts[i] for i in chosen)
    return (f"Dear {job['employer']} hiring team,\n\n"
            f"I am applying for the {job['title']} role. {body}\n\n"
            f"Thank you for your time,\n{name}")
