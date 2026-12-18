"""Scan the full release tree, including paths, hidden files and binary assets."""

from fnmatch import fnmatchcase
from hashlib import sha256
import os
from pathlib import Path
import re

# Byte lengths and SHA-256 prefixes keep private search terms out of the tree.
DENY = {
    3: {"cebe3d9d614ba5c1", "a019d0f3d820194e", "7381ca4f13808" "56d"},
    5: {"a30a997579a6d873", "cdbe6f14b1790b5c", "47b08153" "9472ebef", "576ba7c2e4abb718",
        "bc5bee2cdbfd265f", "e8c03414" "5613f217"},
    6: {"ffd0aee5edcfef72", "78691" "60f245f5de4", "21bd015e3675d546"},
    7: {"e39f543170c7bcc4", "1bfe269c61f023e0"},
    8: {"d6d7a7683a70328c", "12a2625b97b816ad", "3c054e0895eb3881", "dde6e8974b46a1ed",
        "1cd38b20bf937895"},
    10: {"e58d90eed13fe528", "1c3067d00611" "7166", "36d0b1b4dad1fdb5"},
    15: {"35d1f4f8f717cd29"},
    17: {"0ca957d6b204b403"},
}

SENSITIVE = re.compile(
    rb"(?:sk[-_]|gh[pousr]_|github_pat_|xox[baprs]-|AIza|AKIA|ASIA|glpat-|npm_)[\w-]{12,}"
    rb"|-----BEGIN [A-Z ]*PRIVATE KEY-----|Bearer\s+[a-z0-9._~+/-]{10,}"
    rb"""|(?:token|api[_-]?key|secret|password)['"]?\s*[:=]\s*['"]?[\w./+=-]{8,}"""
    rb"|\d{6,}:[\w-]{20,}|\d{7,}"
    rb"|eyJ[\w-]{8,}\.[\w-]{8,}\.[\w-]+", re.I)
OPAQUE = re.compile(rb"[A-Za-z0-9_+/=-]{32,}")


def flagged(name, data):
    if name == "LICENSE":
        # Exempt just the expected legal credit, once.
        lines = data.split(b"\n")
        if len(lines) > 2 and sha256(lines[2]).hexdigest()[:16] == "4dae83824" "64eece0":
            lines[2] = b""
        data = b"\n".join(lines)
    if SENSITIVE.search(data):
        return True
    for match in OPAQUE.finditer(data):
        value = match.group()
        if re.search(rb"[0-9]", value) and re.search(rb"[a-zA-Z]", value):
            return True
    lowered = data.lower()
    for width, digests in DENY.items():
        for i in range(len(lowered) - width + 1):
            if sha256(lowered[i:i + width]).hexdigest()[:16] in digests:
                return True
    return False


def _ignored(rel, is_dir, rules):
    if rel.parts[0] == ".git":
        return True
    # Last match wins. A slash inside a pattern anchors it to the project root.
    for rule in reversed(rules):
        if rule.endswith("/") and not is_dir:
            continue
        parts = rule.removeprefix("!").removesuffix("/").split("/")
        names = rel.parts if len(parts) > 1 else (rel.name,)
        if len(names) == len(parts) and all(fnmatchcase(n, p) for n, p in zip(names, parts)):
            return not rule.startswith("!")
    return False


def _release_files(root):
    ignore = root / ".gitignore"
    lines = ignore.read_text("utf8").splitlines() if ignore.is_file() else []
    rules = [line for line in lines if line and not line.startswith("#")]
    for directory, dirs, files in os.walk(root):
        parent = Path(directory).relative_to(root)
        dirs[:] = [d for d in dirs if not _ignored(parent / d, True, rules)]
        for file in files:
            rel = parent / file
            if not _ignored(rel, False, rules) and (root / rel).is_file():
                yield rel


def scan(root):
    issues = []
    for rel in sorted(_release_files(root)):
        path = root / rel
        name = rel.as_posix()
        data = path.read_bytes()
        if flagged("", name.encode()) or flagged(name, data):
            issues.append((name, "possible private data"))
        if path.suffix != ".png" and (b"\r" in data or re.search(rb"\xe2\x80[\x93\x94]", data)):
            issues.append((name, "line endings or punctuation"))
    return issues
