"""Version local dashboard styles and scripts in the Pages artifact only."""
import hashlib
import re
from pathlib import Path

ASSET = re.compile(
    r'(<(?:link|script)\b[^>]*?\b(?:href|src)=")(assets/[\w.-]+\.(?:css|js))(?:\?v=[\w.-]+)?(")'
)


def version_pages(root: Path) -> int:
    versions = {}

    def replace(match):
        prefix, asset, quote = match.groups()
        # The shell also loads analytics dynamically using its exact path.
        if asset == "assets/analytics.js":
            return match[0]
        if asset not in versions:
            versions[asset] = hashlib.sha256((root / asset).read_bytes()).hexdigest()[:12]
        return f"{prefix}{asset}?v={versions[asset]}{quote}"

    count = 0
    for page in root.glob("*.html"):
        source = page.read_text(encoding="utf-8")
        if not re.search(r'<body class="(?:utility-page|hub-page)\b', source):
            continue
        versioned = ASSET.sub(replace, source)
        if versioned != source:
            page.write_text(versioned, encoding="utf-8")
            count += 1
    return count


if __name__ == "__main__":
    print(f"Versioned assets on {version_pages(Path(__file__).resolve().parents[1])} pages")
