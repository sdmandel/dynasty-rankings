"""Offline Playwright smoke checks for the utility routes. Run as a script."""
import json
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
                        assert page.locator("#barChart a").count() == 12
                        assert page.locator("#ageRows tr").count() == 12
                        assert page.locator("#scatterSvg g[role=link]").count() == 12
                        page.locator('.intel-mode-nav a[href="#values"]').click()
                        assert page.locator('#values-heading').is_visible()
                        page.locator('[href="#values"][aria-current=location]').wait_for()
                        page.locator("#barChart a").first.click()
                        page.wait_for_url("**/roster_depth.html?team=*")
                        assert page.locator(".team-target:visible").count() == 1
            context.close()
        phone = browser.new_page(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
        phone.on("pageerror", lambda error: errors.append(str(error)))
        phone.set_default_timeout(4000)
        phone.route("**/*", serve)
        phone.goto("https://audit.invalid/team_intel.html")
        dot = phone.locator("#scatterSvg g[role=link]").nth(1)
        dot.tap()
        phone.locator("#tooltip").wait_for()
        assert phone.inner_text("#tt-name") == phone.locator("#ageRows tr a").nth(1).inner_text()
        dot.tap()
        phone.wait_for_url("**/roster_depth.html?team=*")
        phone.locator("details.mobile-team.team-target[open]").wait_for()

        payload = json.loads((ROOT / "data/oracle_public.json").read_text())
        phone.route("**/oracle_public.json*", lambda route: route.fulfill(json=payload))
        payload["teams"][0]["trade_needs"] = ["stale advice"]
        payload["teams"][0]["active_projection"] = {"strength_z": 0}
        for name in ("team_intel", "league_analytics"):
            phone.goto(f"https://audit.invalid/{name}.html#projection")
            phone.locator("#barChart .bar-row").first.wait_for()
            assert "stale advice" not in phone.inner_text("body")
        payload["teams"].pop()
        for name in ("team_intel", "league_analytics"):
            phone.goto(f"https://audit.invalid/{name}.html")
            phone.get_by_text("Roster values are currently unavailable.", exact=True).wait_for()
            assert not phone.locator("#barChart .bar-row").count()
        phone.close()
        browser.close()
        assert not errors, errors
        print("Verified 4 utility pages at 4 widths in 3 theme modes.")


if __name__ == "__main__":
    main()
