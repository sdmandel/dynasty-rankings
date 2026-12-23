"""Homepage hierarchy and progressive-enhancement regressions."""
from pathlib import Path

from scripts.build_home_preview import update_index_fallback


ROOT = Path(__file__).resolve().parent.parent
PAGE = (ROOT / "index.html").read_text(encoding="utf-8")


def test_homepage_prioritizes_repeat_visit_tasks() -> None:
    order = [
        'id="offseasonRules"', 'class="league-links"', 'id="backyard"',
        'id="nextDates"', 'id="fullCalendar"', '<h2>League tools</h2>',
    ]
    positions = [PAGE.index(part) for part in order]
    assert positions == sorted(positions)
    assert 'data-home-preview="json"' in PAGE
    assert 'const DEPTH_PREVIEW' not in PAGE
    assert '#backyard:not(.dismissed):focus-within:has(input:placeholder-shown) .examples' in PAGE


def test_homepage_offseason_rules_replace_standings() -> None:
    assert 'id="offseasonRules"' in PAGE
    assert 'href="rules.html#2027-renewal"' in PAGE
    assert 'Pay $30 per franchise before making offseason moves.' in PAGE
    assert 'Renew by January 31, 2027' in PAGE
    assert 'id="seasonBoard" hidden' in PAGE
    assert 'id="leaderboardList"' not in PAGE
    assert 'id="standingsFreshness"' not in PAGE
    assert "SiteFreshness.render('#transactionsFreshness'" in PAGE


def test_full_calendar_remains_usable_without_scripts() -> None:
    block = PAGE.split('<details id="fullCalendar">')[1].split('</details>')[0]
    assert '<summary>Full calendar</summary>' in block
    assert block.count('<li>') == 12
    assert 'datetime="2027-01-31"' in block
    assert 'datetime="2027-02-19"' in block
    assert "Fantasy trade deadline" in block
    assert "Tentative" in block


def test_homepage_links_have_visible_keyboard_focus() -> None:
    newest_rankings_route = max(
        ROOT.glob("week*_power_rankings.html"),
        key=lambda path: int(path.name.split("_", 1)[0].removeprefix("week")),
    ).name
    for route in (
        newest_rankings_route,
        "standings.html",
        "dynasty_rankings.html",
        "transactions.html",
        "team_intel.html",
        "roster_depth.html",
        "prospects.html",
        "closers.html",
        "rules.html",
        "franchise_history.html",
    ):
        assert f'<a href="{route}"' in PAGE
    assert ".hub-page main :focus-visible" in PAGE
    assert "outline: 3px solid var(--gold)" in PAGE


def test_homepage_generator_preserves_offseason_rules(tmp_path: Path) -> None:
    (tmp_path / "index.html").write_text(PAGE, encoding="utf-8")
    update_index_fallback({"leaderboard": []}, site_root=tmp_path)
    assert (tmp_path / "index.html").read_text(encoding="utf-8") == PAGE


def test_homepage_generator_still_refreshes_inseason_fallback(tmp_path: Path) -> None:
    page = '<div>Before</div>\n    <div class="lb-list" id="leaderboardList">\n    </div>\n  </div>\n<div>After</div>'
    (tmp_path / "index.html").write_text(page, encoding="utf-8")
    preview = {"leaderboard": [{"rank": 1, "team": "Test Team", "total_pts": 99, "pts_change": 1.5}]}
    update_index_fallback(preview, site_root=tmp_path)
    updated = (tmp_path / "index.html").read_text(encoding="utf-8")
    assert '<div class="lb-team">Test Team</div>' in updated
    assert '<div class="lb-change up">+1.5</div>' in updated
    assert '<div>After</div>' in updated
