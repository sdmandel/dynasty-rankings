"""Run explicitly with Playwright installed. All network requests stay offline."""
import json
import mimetypes
import tempfile
import time
from pathlib import Path
from urllib.parse import unquote, urlsplit

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]


def main():
    import importlib.util
    spec = importlib.util.spec_from_file_location("shards", ROOT / "scripts/build_history_shards.py")
    shards = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(shards)
    with tempfile.TemporaryDirectory() as directory, sync_playwright() as playwright:
        generated = Path(directory).resolve()
        for dataset in ("dynasty_player_trajectories", "player_rank_trajectories"):
            shards.write_history_shards(generated, dataset, json.loads((ROOT / f"data/{dataset}.json").read_text()))
        browser = playwright.chromium.launch()
        context = browser.new_context(viewport={"width": 1440, "height": 900})
        context.add_init_script("try {localStorage.setItem('oracle_adv_unlocked', '1')} catch {}")
        requests, errors = [], []
        def serve(route):
            parts = urlsplit(route.request.url)
            if parts.hostname != "audit.invalid" or route.request.method != "GET":
                route.abort()
                return
            relative = unquote(parts.path).lstrip("/")
            requests.append(relative)
            path = (generated / relative).resolve()
            if not path.is_relative_to(generated) or not path.is_file():
                path = (ROOT / relative).resolve()
            if not path.is_relative_to(ROOT) and not path.is_relative_to(generated):
                route.abort()
            elif not path.is_file():
                route.fulfill(status=404, body="Not found")
            else:
                route.fulfill(status=200, content_type=mimetypes.guess_type(path)[0] or "application/octet-stream", body=path.read_bytes())
        context.route("**/*", serve)
        page = context.new_page()
        page.on("pageerror", lambda error: errors.append(str(error)))
        cdp = context.new_cdp_session(page)
        cdp.send("Emulation.setCPUThrottlingRate", {"rate": 4})
        started = time.monotonic()
        page.goto("https://audit.invalid/dynasty_rankings.html")
        page.wait_for_function("document.querySelectorAll('#tableBody tr').length === 200")
        initial_ms = round((time.monotonic() - started) * 1000)
        nodes = page.locator("*").count()
        cells = page.locator("#tableBody tr").first.locator("td").count()
        assert page.locator("#tableBody .col-advanced").count() == 0
        page.locator("#btnAdvanced").click()
        assert page.locator("#tableBody tr").first.locator("td").count() > cells
        page.locator("#btnSimple").click()
        page.locator("#tableBody .pin-btn").first.click()
        assert page.locator("#tableBody .row-pinned").count() == 1
        page.locator("#posFilter").select_option("SP")
        assert page.locator('#tableBody [data-stat-type="bat"]').count() == 0
        page.locator("#posFilter").select_option("all")
        started = time.monotonic()
        page.locator("#searchInput").fill("Soto")
        page.wait_for_function("document.querySelectorAll('#tableBody tr:not(.pin-sep)').length < 20")
        search_ms = round((time.monotonic() - started) * 1000)
        with page.expect_response(lambda response: "/data/history/dynasty_player_trajectories/" in response.url):
            page.locator("#tableBody .player-link").first.click()
        page.wait_for_selector("#playerModal.open")
        page.wait_for_selector("#playerModalChart circle")
        page.keyboard.press("Escape")
        assert page.locator("#playerModal").get_attribute("aria-hidden") == "true"
        assert any(path.startswith("data/history/dynasty_player_trajectories/") for path in requests)
        assert "data/dynasty_player_trajectories.json" not in requests
        page.goto("https://audit.invalid/dynasty_rankings.html?search=Juan%20Soto")
        page.wait_for_function("document.querySelector('#searchInput').value === 'Juan Soto'")
        # Pin across searches, share a comparison, then narrow to listed trade targets.
        page.locator("#tableBody .pin-btn").first.click()
        page.locator("#searchInput").fill("acuna")
        page.locator("#tableBody .pin-btn").first.click()
        page.locator("#comparePins").click()
        assert page.url.count("compare=") == 2
        selected = page.locator(".row-pinned .player-link").all_text_contents()
        assert len(selected) == 2 and "Juan Soto" in selected
        # A matching name with the wrong owner must never show up as available.
        players = json.loads((ROOT / "data/dynasty_rankings_latest.json").read_text())["rankings"]
        listed = next(row for row in players if row.get("owned_by") and row["level"] != "PICK")
        other = next(row for row in players if row["name"] != listed["name"] and row["level"] != "PICK")
        page.route("**/data/trade_block.json", lambda route: route.fulfill(json={"entries": [
            {"player": listed["display_name"], "team": listed["owned_by"]},
            {"player": other["display_name"], "team": "Former owner"},
        ]}))
        page.reload()
        page.wait_for_selector(".row-pinned")
        assert page.locator("#tableBody .player-link").all_text_contents() == selected
        page.locator("#tradeBlock").click()
        assert "compare=" not in page.url
        assert page.locator("#tradeBlock").get_attribute("aria-pressed") == "true"
        assert page.locator("#tableBody .player-link").all_text_contents() == [listed["display_name"]]
        page.locator("#clearPins").click()
        assert not page.locator("#comparePins").is_visible()
        for name, selector in [("roster_depth.html", ".pill[data-player-key]:visible"),
                               ("prospects.html", ".player-detail-button[data-player-name]:visible")]:
            page.goto("https://audit.invalid/" + name)
            if name == "prospects.html":
                page.locator("#tab-radar").click()
            page.locator(selector).first.click()
            page.wait_for_selector("#playerModal.open")
            page.wait_for_timeout(300)
            page.keyboard.press("Escape")
            assert page.locator("#playerModal").get_attribute("aria-hidden") == "true"
        assert "data/player_rank_trajectories.json" not in requests
        assert page.evaluate("['','juan soto','josé','大谷'].map(k => PlayerHistory.bucketFor(k,64))") == [5, 26, 39, 50]
        page.set_viewport_size({"width": 390, "height": 844})
        page.goto("https://audit.invalid/standings.html")
        page.wait_for_selector("#summaryBody tr")
        standings = json.loads((ROOT / "data/standings.json").read_text())
        assert page.locator("#summaryBody tr").count() == len(standings["teams"])
        assert page.locator("#changeHeading").is_visible() == any(
            row.get("pts_change") is not None for row in standings["teams"]
        )
        if any(row.get("waiver_order") is not None for row in standings["teams"]):
            page.locator("#waiverDetails summary").click()
            assert page.locator("#waiverList li").first.is_visible()
        page.locator('[data-col="SVH"] button').press("Enter")
        assert page.locator('[data-col="SVH"]').get_attribute("aria-sort") == "descending"
        assert page.locator("#catBody .team-link").first.inner_text() == standings["category_leaders"]["SVH"]
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        page.set_viewport_size({"width": 320, "height": 844})
        page.add_init_script("Object.defineProperty(window, 'localStorage', {get() {throw new Error('Denied')}})")
        page.goto("https://audit.invalid/dynasty_rankings.html?compare=juan+soto")
        page.wait_for_selector(".row-pinned")
        assert page.locator(".row-pinned .player-link").all_text_contents() == ["Juan Soto"]
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        assert page.locator("#tableBody .col-owner").first.bounding_box()["x"] < 320
        page.locator('[data-jump="mlb_qs"]').click()
        assert page.locator(".table-wrap").evaluate("node => node.scrollLeft > 0")
        for direction in ("descending", "ascending"):
            page.locator('[data-col="mlb_qs"] button').press("Enter")
            assert page.locator('[data-col="mlb_qs"]').get_attribute("aria-sort") == direction
        page.locator("#ownerTrigger").click()
        assert page.locator("#ownerMenu").bounding_box()["x"] >= 0
        page.locator("#ownerMenu input").first.press("Space")
        page.keyboard.press("Escape")
        assert page.locator("#ownerTrigger").get_attribute("aria-expanded") == "false"
        page.goto("https://audit.invalid/index.html")
        assert page.locator(".global-nav").is_visible()
        page.locator('[data-mode="dark"]').click()
        assert page.locator("html").get_attribute("data-theme") == "dark"
        assert "data/dynasty_rankings_latest.json" not in requests[requests.index("index.html"):]
        def ask(query, expected):
            page.fill("#question", query)
            page.press("#question", "Enter")
            page.wait_for_function("s => document.querySelector('#answer').textContent.includes(s)", arg=expected)
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        ask("Can I trade FYPD picks?", "Future-pick trades")
        ask("Scoring categories", "OPS")
        ask("When are offseason dues due?", "$30")
        ask("Who owns Soto?", "Juan Soto")
        assert "Ownership" in page.inner_text("#answer")
        ask("Free agents at SS", "Unowned")
        assert all("SS" in text and "Unowned" in text for text in page.locator("#answer a").all_text_contents())
        ask("Sam roster", "found")
        assert all(text.endswith("· Sam") for text in page.locator("#answer a").all_text_contents())
        assert not errors, errors
        print(json.dumps({"rankings_nodes": nodes, "simple_cells": cells,
                          "initial_4x_cpu_ms": initial_ms, "search_4x_cpu_ms": search_ms,
                          "browser_errors": errors}))
        browser.close()


if __name__ == "__main__":
    main()
