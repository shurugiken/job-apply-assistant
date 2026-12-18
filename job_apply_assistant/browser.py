"""One direct form per session. Release the page only after the automatic work ends."""

import os
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright

from .inputs import valid_url

HERE = Path(__file__).parent


def executable(chromium):
    override = os.environ.get("JAA_CHROMIUM")
    if override or os.name != "nt" or Path(chromium.executable_path).exists():
        return override
    # Windows users may have another revision in the configured browser cache.
    cache = os.environ.get("PLAYWRIGHT_BROWSERS_PATH")
    if cache and Path(cache).is_absolute():
        for path in sorted(Path(cache).glob("chromium-*/chrome-win*/chrome.exe"), reverse=True):
            if path.is_file():
                return str(path)
    return None


def fill_form(job, answers, image, *, headless, handoff):
    url = job["url"]
    if not valid_url(url, job["adapter"]):
        raise ValueError("Use a direct application URL")
    origin = urlsplit(url)
    local = origin.hostname == "127.0.0.1"

    def intercept(route):
        req = route.request
        target = urlsplit(req.url)
        if (req.method not in {"GET", "HEAD"} or
                (local and target.netloc != origin.netloc) or
                (req.is_navigation_request() and req.frame == page.main_frame
                 and req.url.split("#")[0] != url.split("#")[0])):
            route.abort()
        else:
            route.continue_()

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=headless,
                                             executable_path=executable(playwright.chromium))
        try:
            context = browser.new_context(viewport={"width": 1180, "height": 860},
                                          service_workers="block", accept_downloads=False)
            page = context.new_page()
            context.route("**/*", intercept)
            response = page.goto(url, wait_until="domcontentloaded", timeout=25000)
            if not response or page.url.split("#")[0] != url.split("#")[0]:
                raise ValueError("Open the final form URL directly")
            page.evaluate((HERE / "guard.js").read_text("utf8"))
            page.wait_for_timeout(450)
            stop = page.evaluate("window.reviewGate.check()")
            if stop or not response.ok:
                return {"status": stop or "stopped", "ask": [], "filled": []}
            result = page.evaluate((HERE / "form.js").read_text("utf8"),
                                   {"adapter": job["adapter"], "answers": answers})
            if result["status"] == "review":
                page.wait_for_timeout(300)
                result = page.evaluate("window.reviewGate.summary()")
            if result["status"] == "review":
                shot = page.screenshot(full_page=True, timeout=15000)
                stop = page.evaluate("window.reviewGate.check()")
                if stop:
                    return dict(result, status=stop)
                image.write_bytes(shot)
                if handoff:
                    context.unroute("**/*", intercept)
                    page.evaluate("window.reviewGate.release()")
                    handoff(page, result.copy())
            return result
        finally:
            browser.close()
