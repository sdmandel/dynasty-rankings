"""Offline checks for the homepage calendar, search, season transition and outage."""
import json
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]


def main():
    mode = "archive"

    def serve(route):
        url = urlsplit(route.request.url)
        path = (ROOT / url.path.lstrip("/")).resolve()
        if (url.hostname != "audit.invalid" or route.request.method != "GET"
                or not path.is_relative_to(ROOT) or not path.is_file()):
            return route.abort()
        if url.path == "/data/home_preview.json":
            if mode == "failed":
                return route.fulfill(status=503, body="offline")
            data = json.loads(path.read_text())
            stamp = "2027-04-11" if mode == "season" else "2026-09-19"
            data["generated"] = stamp
            data["source_dates"]["transactions"] = stamp
            return route.fulfill(json=data)
        return route.fulfill(path=path)

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page()
        page.set_default_timeout(4000)
        errors = []
        page.on("pageerror", lambda err: errors.append(str(err)))
        page.route("**/*", serve)
        page.clock.set_fixed_time(datetime(2026, 12, 22, 15, tzinfo=timezone.utc))
        page.goto("https://audit.invalid/index.html")
        page.wait_for_selector("#transactionsFreshness span")
        assert "Archived" in page.inner_text("#transactionsFreshness")
        for width in (1440, 768, 390, 320):
            page.set_viewport_size({"width": width, "height": 950})
            for theme in ("light", "dark", "auto"):
                page.locator(f'[data-mode="{theme}"]').first.click()
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), (width, theme)
            assert page.locator("#nextDates li").count() == 3
            assert page.locator("#fullCalendar li").count() == 12
            page.locator("#fullCalendar summary").press("Enter")
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            page.locator("#fullCalendar summary").press("Enter")
            assert not page.locator(".examples").is_visible()
            page.locator("#question").focus()
            assert page.locator(".examples").is_visible()
            page.locator(".examples button").first.click()
            page.wait_for_function("document.querySelector('#answer').textContent.includes('Juan Soto')")
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            page.fill("#question", "")
            page.locator("h1").click()
        for query, result in (("Opening Day?", "Mar 25"), ("Trade deadline", "TBD")):
            page.fill("#question", query)
            page.press("#question", "Enter")
            page.wait_for_function("s => document.querySelector('#answer').textContent.includes(s)", arg=result)
        page.press("#question", "Escape")
        assert not page.locator(".examples").is_visible()
        assert page.evaluate("document.activeElement.id") == "question"
        for date, expected in (("2027-02-01", "Feb 1"), ("2027-02-20", "Feb 28"), ("2027-03-02", "Mar 24")):
            page.clock.set_fixed_time(datetime.fromisoformat(date + "T14:00:00+00:00"))
            page.reload()
            assert page.locator("#nextDates time").first.inner_text() == expected
        mode = "season"
        page.clock.set_fixed_time(datetime(2027, 4, 11, 9, tzinfo=timezone.utc))
        page.reload()
        page.wait_for_selector("#boardRows .board-row")
        assert not page.locator("#offseasonRules").is_visible()
        mode = "failed"
        page.reload()
        page.get_by_text("Transaction preview unavailable.", exact=False).wait_for()
        assert not errors, errors
        browser.close()


if __name__ == "__main__":
    main()
