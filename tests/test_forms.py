import csv
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import tempfile
from threading import Thread
import unittest

ROOT = Path(__file__).resolve().parents[1]
EX = ROOT / "examples"


class LocalForms(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=ROOT)
        self.addCleanup(tmp.cleanup)
        self.out = Path(tmp.name)
        self.requests = []
        self.html = ""
        case = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                case.requests.append((self.command, self.path))
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.end_headers()
                self.wfile.write(case.html.encode())

            do_POST = do_GET

            def log_message(self, *args):
                pass

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.addCleanup(server.server_close)
        Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)
        self.job = json.loads((EX / "jobs.json").read_text("utf8"))[0]
        self.job.update(url=f"http://127.0.0.1:{server.server_port}/form",
                        employer='=École "A"\\B', contact="", phone="+1 555 0100")

    def review(self, fields, *, adapter="greenhouse", provider=None, before=""):
        from job_apply_assistant import review
        self.html = f"""<!doctype html><link rel="icon" href="data:,">{before}
            <form id="application-form" method="post" action="/sent">{fields}
            <button>Send</button><button type="submit">Submit</button>
            <input type="submit" aria-label="Email"><input type="image" alt="Submit">
            </form><script>
            // Install before the guard, on the same capture target.
            window.counts = [0,0];
            window.addEventListener('click', () => counts[0]++, true);
            window.addEventListener('submit', e => {{counts[1]++; e.preventDefault()}}, true);
            </script>"""
        path = self.out / "input.json"
        path.write_text(json.dumps([dict(self.job, adapter=adapter)]))
        self.requests.clear()
        self.state = None

        def inspect(page, summary):
            self.state = page.evaluate("""() => ({
                siteMethod: HTMLFormElement.prototype.submit.name,
                counts, fields: [...document.querySelectorAll('[data-field]')].map(
                  el => [el.value, getComputedStyle(el).outlineStyle]),
                enabled: !document.querySelector('button').disabled
            })""")

        result = review(path, "north", out=self.out, headless=True, handoff=inspect, provider=provider)
        self.assertEqual(self.requests, [("GET", "/form")])
        return result

    def test_never_click_or_submit_all_adapters(self):
        for style, field in {
            "greenhouse": '<label for="mail">Email *</label><input id="mail" data-field>',
            "lever": '<div class="application-question"><span class="application-label">Email</span>'
                     '<input data-field></div>',
            "ashby": '<div data-field-path="mail"><span class="ashby-application-form-question-title">'
                     'Email</span><input data-field></div>',
            "smartrecruiters": '<div data-automation-id="formField"><span class="label">Email</span>'
                               '<input data-field></div>',
        }.items():
            with self.subTest(style=style):
                result = self.review(field, adapter=style)
                self.assertEqual(result["status"], "review")
                self.assertEqual(self.state["counts"], [0, 0])
                self.assertTrue(self.state["enabled"])
                self.assertEqual(self.state["fields"], [["jordan@example.invalid", "solid"]])
                self.assertTrue((self.out / "north.png").is_file())

    def test_unknown_invalid_and_hidden(self):
        result = self.review("""
            <label>First name<input data-field></label>
            <input aria-label="Email" type="hidden" data-field>
            <input aria-label="Email" style="display:none" data-field>
            <input aria-label="Email" maxlength="2" data-field>
            <input aria-label="Phone" value="keep" data-field>
            <input aria-label="Other email" name="email" data-field>
            <select aria-label="Preferred shift" data-field>
              <option value="">Pick</option><option>Night</option>
            </select><input type="file" aria-label="Resume" data-field>""")
        self.assertEqual(result["filled"], ["First name"])
        self.assertEqual(result["ask"], ["Email", "Phone", "Other email", "Preferred shift", "Resume"])
        self.assertEqual([x[0] for x in self.state["fields"]], ["Jordan", "", "", "", "keep", "", "", ""])

    def test_challenge_before_and_during_fill(self):
        for marker in ('<div class="g-recaptcha"></div>', '<p>Verify you are human</p>',
                       '<iframe title="Bot challenge"></iframe>', '<p>Bot check</p>'):
            result = self.review('<input aria-label="Email">', before=marker)
            self.assertEqual(result["status"], "challenge")
            self.assertEqual(result["filled"], [])
            self.assertIsNone(self.state)
        result = self.review("""<input aria-label="Email" oninput="document.body.append(' CAPTCHA ')">
                                <input aria-label="Phone">""")
        self.assertEqual(result["status"], "challenge")
        self.assertNotIn("Phone", result["filled"])
        self.assertFalse((self.out / "north.png").exists())

    def test_unsupported_pages(self):
        for body in ('<input type="password">', '<input autocomplete="one-time-code">', ""):
            self.assertEqual(self.review(body)["status"], "stopped")
            self.assertIsNone(self.state)

    def test_scripted_submission_is_blocked_until_handoff(self):
        result = self.review("""<input aria-label="Email" data-field
             oninput="this.form.requestSubmit()" onchange="this.form.submit()">""")
        self.assertEqual(result["filled"], ["Email"])
        self.assertEqual(self.state["counts"], [0, 0])

    def test_facts_only_and_log_escaping(self):
        from job_apply_assistant import export_log
        calls = []

        def provider(task, data):
            calls.append(task)
            return True if task == "screen" else [1]

        self.review('<textarea aria-label="Cover letter" data-field></textarea>', provider=provider)
        self.assertEqual(calls, ["screen", "cover"])
        draft = (self.out / "north.txt").read_text("utf8")
        facts = (EX / "resume.txt").read_text("utf8").splitlines()
        self.assertIn(facts[1], draft)
        self.assertNotIn(facts[0], draft)
        self.assertEqual(self.state["fields"][0][0], draft)
        self.assertEqual(export_log(self.out), 1)
        with (self.out / "job-search.csv").open(encoding="utf8", newline="") as f:
            row, = list(csv.DictReader(f))
        self.assertEqual(row["employer"], "'" + self.job["employer"])
        self.assertEqual(row["contact"], "")
        self.assertEqual(row["phone"], "'" + self.job["phone"])
        for bad in (["I invented a degree."], [-1], [True], [], [999]):
            with self.assertRaises(ValueError):
                self.review('<input aria-label="Email">',
                            provider=lambda task, data: True if task == "screen" else bad)


    def test_manual_handoff_reports_unknowns_before_browser_closes(self):
        from job_apply_assistant import review
        self.html = """<form><input aria-label="Phone"><input aria-label="Availability">
            <button>Submit</button></form>"""
        path = self.out / "input.json"
        path.write_text(json.dumps([self.job]))
        seen = []

        def check(page, summary):
            seen.append(summary["ask"])
            self.assertIsNone(page.evaluate("typeof window.reviewGate === 'undefined' ? null : 1"))
            self.assertTrue(page.locator("button").is_enabled())

        result = review(path, "north", out=self.out, handoff=check)
        self.assertEqual(seen, [["Availability"]])
        self.assertEqual(result["status"], "review")

    def test_repeat_draft_preserves_previous_artifacts(self):
        original = self.out / "north.txt"
        original.write_text("My earlier draft")
        result = self.review('<input aria-label="Phone">')
        self.assertEqual(original.read_text(), "My earlier draft")
        self.assertTrue(Path(result["screenshot"]).is_file())
        self.assertIn("Jordan Rivera", Path(result["letter"]).read_text("utf8"))

    def test_more_bot_checks(self):
        for marker in ('<p>Are you a robot?</p>', '<iframe title="Bot check"></iframe>'):
            with self.subTest(marker=marker):
                result = self.review('<input aria-label="Email">', before=marker)
                self.assertEqual(result["status"], "challenge")
                self.assertEqual(result["filled"], [])
                self.assertIsNone(self.state)

    def test_event_traps(self):
        # Positive control in the fixture only. Dispatch inert events during filling.
        self.review("""<input aria-label="Email" oninput="
            this.form.querySelector('button').dispatchEvent(new Event('click', {bubbles:true}));
            this.form.dispatchEvent(new Event('submit', {bubbles:true}))">""")
        self.assertEqual(self.state["counts"], [1, 1])

    def test_dynamic_field_and_method(self):
        result = self.review("""<input hidden aria-label="Start date">
            <input aria-label="Email" oninput="
                this.form.elements[0].hidden=false;
                HTMLFormElement.prototype.submit = function siteUpdate() {};
                const extra = document.createElement('input');
                extra.setAttribute('aria-label', 'Availability');
                this.form.append(extra)">""")
        with self.subTest("new fields"):
            self.assertCountEqual(result["ask"], ["Start date", "Availability"])
        with self.subTest("site changes"):
            self.assertEqual(self.state["siteMethod"], "siteUpdate")
