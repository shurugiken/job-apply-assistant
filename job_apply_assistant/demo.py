"""Serve just the bundled fictional form, on a random loopback port."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from . import prepare, screen
from .inputs import EXAMPLES, load_jobs, load_sheet


class Form(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path != "/form":
            self.send_error(404)
            return
        html = (EXAMPLES.parent / "demo" / "index.html").read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Security-Policy",
                         "default-src 'none'; style-src 'unsafe-inline'; img-src data:; form-action 'none'")
        self.end_headers()
        self.wfile.write(html)

    def log_message(self, *args):
        pass


def demo(out, headless, handoff):
    path = EXAMPLES / "jobs.json"
    decisions = screen(path)
    selected = next((row["id"] for row in decisions if row["decision"] == "review"), None)
    if not selected:
        raise ValueError("No demo match")
    job = next(j for j in load_jobs(path) if j["id"] == selected)
    _, answers, keys = load_sheet(EXAMPLES / "answers.yaml")
    with ThreadingHTTPServer(("127.0.0.1", 0), Form) as server:
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            result = prepare(job, answers, keys, EXAMPLES / "resume.txt", None, Path(out),
                             headless, handoff, demo_url=f"http://127.0.0.1:{server.server_port}/form")
            return dict(result, screen=decisions)
        finally:
            server.shutdown()
