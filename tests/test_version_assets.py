import re
from pathlib import Path
from shutil import copytree

from scripts.version_assets import version_pages


def test_deployed_tools_refresh_changed_assets_without_touching_archives(tmp_path):
    root = Path(__file__).resolve().parents[1]
    copytree(root / "assets", tmp_path / "assets")
    for page in root.glob("*.html"):
        (tmp_path / page.name).write_bytes(page.read_bytes())
    assert version_pages(tmp_path) > 0
    assert version_pages(tmp_path) == 0
    for page in tmp_path.glob("*.html"):
        original = (root / page.name).read_text()
        result = page.read_text()
        if page.name.startswith(("week", "season_")):
            assert result == original
            continue
        for css in ("theme", "nav", "site"):
            if f'assets/{css}.css"' in original:
                assert re.search(rf'assets/{css}\.css\?v=[a-f0-9]{{12}}"', result), page.name
        assert 'assets/analytics.js?' not in result
    home = tmp_path / "index.html"
    before = home.read_text()
    assert 'assets/site-shell.js?v=week' not in before
    (tmp_path / "assets/theme.css").write_text("body { color: navy; }")
    version_pages(tmp_path)
    assert before != home.read_text()
    assert re.sub(r'theme\.css\?v=\w+', '', before) == re.sub(r'theme\.css\?v=\w+', '', home.read_text())
