"""Offline Playwright smoke checks for the utility routes. Run as a script."""
from pathlib import Path
from urllib.parse import unquote, urlsplit

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]


def serve(route):
    parts = urlsplit(route.request.url)
    path = (ROOT / unquote(parts.path).lstrip("/")).resolve()
    if (parts.hostname == "audit.invalid" and route.request.method == "GET"
            and path.is_relative_to(ROOT) and path.is_file()):
        return route.fulfill(path=path)
    route.abort()


def main():
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        errors = []
        for mode in ("light", "dark", "auto"):
            context = browser.new_context(color_scheme="dark" if mode == "dark" else "light")
            if mode != "auto":
                context.add_init_script(f"localStorage.setItem('pr-theme', '{mode}')")
            context.route("**/*", serve)
            page = context.new_page()
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.set_default_timeout(4000)
            for width in (320, 390, 768, 1440):
                page.set_viewport_size({"width": width, "height": 900})
                for tool, selector in (
                    ("closers", "#boardBody tr"),
                    ("rules", '[id="2027-waivers"]'),
                    ("roster_depth", ".legend-card"),
                    ("team_intel", "#barChart a"),
                ):
                    fragment = "#2027-waivers" if tool == "rules" else ""
                    page.goto(f"https://audit.invalid/{tool}.html{fragment}")
                    page.locator(selector).first.wait_for()
                    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), (tool, mode, width)
                    if tool == "closers":
                        page.select_option("#roleFilter", "strong")
                        assert page.locator(".board-row .flag").count() == 0
                        page.select_option("#ownerFilter", ":free")
                        assert page.locator(".board-row.rostered").count() == 0
                        page.select_option("#ownerFilter", "")
                        page.select_option("#roleFilter", "")
                        page.select_option("#sortClosers", "oracle_rank")
                        ranks = page.locator(".p-rank:not(.unranked)").all_text_contents()
                        assert ranks == sorted(ranks, key=lambda rank: int(rank[1:]))
                    elif tool == "rules":
                        assert 0 <= page.locator(selector).bounding_box()["y"] < 900
                        if width < 900:
                            page.locator("#tocToggle").click()
                        page.locator('#tocList a[href="#2027-renewal"]').click()
                        assert page.url.endswith("#2027-renewal")
                    elif tool == "roster_depth":
                        page.locator(".legend-card summary").press("Enter")
                        assert page.locator(".legend-row").first.is_visible()
                    else:
                        page.locator('.intel-mode-nav a[href="#projection"]').click()
                        page.locator("#projection summary").press("Enter")
                        assert page.locator("#projection .intel-help").is_visible()
            context.close()
        browser.close()
        assert not errors, errors
        print("Verified 4 utility pages at 4 widths in 3 theme modes.")


if __name__ == "__main__":
    main()
