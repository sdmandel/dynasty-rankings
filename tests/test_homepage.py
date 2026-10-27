"""Homepage hierarchy and progressive-enhancement regressions."""
from pathlib import Path

from scripts.build_home_preview import update_index_fallback


ROOT = Path(__file__).resolve().parent.parent
PAGE = (ROOT / "index.html").read_text(encoding="utf-8")


def test_homepage_prioritizes_repeat_visit_tasks() -> None:
    headings = [
        "The 2027 Offseason",
        "Latest Around the League",
        "Strategic Tools",
        "League Reference",
    ]
    positions = [PAGE.index(f'<div class="section-label">{heading}</div>') for heading in headings]
    assert positions == sorted(positions)


def test_homepage_offseason_rules_replace_standings() -> None:
    assert 'id="offseasonRules"' in PAGE
    assert 'href="rules.html" class="card offseason-rules"' in PAGE
    assert '<strong>$30</strong>' in PAGE
    assert '<strong>Jan 31</strong>' in PAGE
    assert '<strong>Renew first</strong>' in PAGE
    assert 'id="leaderboardList"' not in PAGE
    assert 'id="standingsFreshness"' not in PAGE
    assert "SiteFreshness.render('#transactionsFreshness'" in PAGE


def test_homepage_cards_are_links_with_visible_keyboard_focus() -> None:
    newest_rankings_route = max(
        ROOT.glob("week*_power_rankings.html"),
        key=lambda path: int(path.name.split("_", 1)[0].removeprefix("week")),
    ).name
    for route in (
        newest_rankings_route,
        "transactions.html",
        "team_intel.html",
        "roster_depth.html",
        "prospects.html",
        "closers.html",
        "rules.html",
        "franchise_history.html",
    ):
        assert f'<a href="{route}"' in PAGE or f'<a class="header-link" href="{route}"' in PAGE
    assert ".card:focus-visible" in PAGE
    assert ".tool-tile:focus-visible" in PAGE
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
