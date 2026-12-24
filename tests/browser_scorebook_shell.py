"""Exercise the shared navigation, archived feeds and charts without external requests."""
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
BASE = "https://audit.invalid/"


def serve(route):
    url = urlsplit(route.request.url)
    path = (ROOT / url.path.lstrip("/")).resolve()
    if (url.hostname == "audit.invalid" and route.request.method == "GET"
            and path.is_relative_to(ROOT) and path.is_file()):
        return route.fulfill(path=path)
    route.abort()


def main():
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page(color_scheme="light")
        page.set_default_timeout(6000)
        page.route("**/*", serve)
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        for width in (320, 390, 768, 1440):
            page.set_viewport_size({"width": width, "height": 850})
            page.goto(BASE + "feed.html")
            page.locator('[data-filter="trade"]').click()
            assert page.locator('[data-filter="trade"]').get_attribute("aria-pressed") == "true"
            assert "events" in page.inner_text("#eventCount")
            page.locator('[data-mode="dark"]').click()
            assert page.evaluate("getComputedStyle(document.body).backgroundColor") == "rgb(11, 23, 37)"
            toggle = page.locator(".global-nav-toggle")
            if width < 768:
                toggle.click()
            section = page.locator(".global-nav-section").first
            section.press("Enter")
            assert page.locator("details.global-nav-group[open]").count() == 1
            page.keyboard.press("Escape")
            assert page.locator("details.global-nav-group[open]").count() == 0
            assert (toggle if width < 768 else section).evaluate("el => el === document.activeElement")
            page.goto(BASE + "league_analytics.html")
            assert page.locator("html").get_attribute("data-theme") == "dark"
            page.locator('[data-mode="auto"]').click()
            assert page.evaluate("getComputedStyle(document.body).backgroundColor") == "rgb(255, 255, 255)"
            row = page.locator(".bar-row").first
            row.focus()
            assert page.locator("#tooltip").is_visible()
            row.press("Escape")
            assert not page.locator("#tooltip").is_visible()
            page.goto(BASE + "win_window.html")
            page.wait_for_url(BASE + "team_intel.html")
            page.wait_for_function("document.querySelectorAll('#ageRows tr').length === 12")
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            if width < 620:
                assert page.locator("#ageRows tr").first.is_visible()
            page.locator("#fb-pill").click()
            assert page.locator("#fb-overlay").is_visible()
            page.keyboard.press("Escape")
            assert not page.locator("#fb-overlay").is_visible()
        page.goto(BASE + "prospects.html")
        statuses = page.evaluate("""() => ['2026-09-19', '2027-04-01', '2027-04-10', ''].map(timestamp =>
            SiteFreshness.derive({ timestamp, now: new Date('2027-04-10T12:00:00Z'), currentHours: 24 }).status)""")
        assert statuses == ["archived", "stale", "current", "unknown"]
        assert not errors, errors
        browser.close()
        print("Navigation, theme persistence, archive status, chart and feedback checks passed.")


if __name__ == "__main__":
    main()
