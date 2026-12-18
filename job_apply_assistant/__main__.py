import argparse
import json
from pathlib import Path
import sqlite3
import sys

from playwright.sync_api import Error

from . import export_log, record, review, screen
from .demo import demo
from .drafts import plugin
from .inputs import EXAMPLES, load_sheet


def pause(page, summary):
    for label in summary["ask"]:
        print("Answer in the browser:", json.dumps(label), file=sys.stderr)
    print("Review the highlighted fields. Close the browser when finished.", file=sys.stderr)
    page.wait_for_event("close", timeout=0)


def main():
    cli = argparse.ArgumentParser(description="Screen local jobs and prepare one draft.")
    subs = cli.add_subparsers(dest="command", required=True)
    for name in ("validate", "screen", "review", "demo", "record", "export"):
        p = subs.add_parser(name)
        if name == "validate":
            p.add_argument("sheet", type=Path)
        if name in ("screen", "review"):
            p.add_argument("jobs", type=Path)
            p.add_argument("--sheet", type=Path, default=EXAMPLES / "answers.yaml",
                           required=name == "review")
            p.add_argument("--provider", metavar="MODULE:FUNCTION")
        if name in ("review", "record"):
            p.add_argument("id")
        if name == "review":
            p.add_argument("--resume", type=Path, required=True)
        if name == "record":
            p.add_argument("--method", required=True)
            p.add_argument("--result", required=True)
        if name in ("review", "demo"):
            p.add_argument("--headless", action="store_true")
        if name in ("review", "demo", "record", "export"):
            p.add_argument("--out", type=Path, default="demo-output" if name == "demo" else "review")
    args = cli.parse_args()
    try:
        if args.command == "validate":
            result = {"entries": len(load_sheet(args.sheet)[2])}
        elif args.command == "screen":
            result = screen(args.jobs, sheet=args.sheet, provider=plugin(args.provider))
        elif args.command in ("review", "demo"):
            headless = args.headless or not (sys.stdin.isatty() and sys.stdout.isatty())
            handoff = None if headless else pause
            if args.command == "demo":
                result = demo(args.out, headless, handoff)
            else:
                result = review(args.jobs, args.id, out=args.out, sheet=args.sheet, resume=args.resume,
                                provider=plugin(args.provider), headless=headless, handoff=handoff)
        elif args.command == "record":
            record(args.out, args.id, args.method, args.result)
            result = {"recorded": args.id}
        else:
            result = {"rows": export_log(args.out)}
    except Error:
        cli.error("Browser error. Check Chromium, the direct form URL and page availability.")
    except (OSError, sqlite3.Error):
        cli.error("Cannot open input or output. Check paths and ledger.")
    except ValueError as exc:
        cli.error(str(exc))
    print(json.dumps(result))


if __name__ == "__main__":
    main()
