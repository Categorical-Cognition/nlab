"""Check the generated files, independently of the Python article server."""
import json
import os
from pathlib import Path
import re
from urllib.parse import quote_plus, unquote

from build import DATA

SITE = DATA / "site"
# Only check actual elements. HowTo includes escaped examples of image URLs.
TAG = rb"""<(?:a|link|form|img|script|use|image|area)\b[^<>]*?\b"""
LOCAL_URL = re.compile(TAG + rb"""(?:href|src|action)\s*=\s*["'](/(?!/)[^"?#']*)""", re.I)
LINK_TO_WIKI = re.compile(TAG + rb"""(?:href|action)\s*=\s*["'](?:https?:)?//(?:www\.)?ncatlab\.org/nlab/""", re.I)
SCRIPTS = re.compile(rb"<script\b[^>]*>", re.I)
ALLOWED = {f'<script src="/{script}.js" defer>'.encode() for script in ("reader", "routes", "search")}


def check_site():
    details = json.loads((SITE / "snapshot.json").read_text())
    titles = json.loads((SITE / "search-index/titles.json").read_text())
    urls = json.loads((SITE / "search-index/urls.json").read_text())
    if urls != {i: "/nlab/show/" + quote_plus(name) + "/" for i, name in titles.items()}:
        raise ValueError("Published article paths differ from the nLab title encoding")
    aliases = json.loads((SITE / "search-index/aliases.json").read_text())
    if len(titles) < 20000 or details["articles"] != len(titles):
        raise ValueError("Incomplete article catalog")
    if len(aliases) < 50000 or any(str(target) not in titles for target in aliases.values()):
        raise ValueError("Incomplete or broken alias index")
    required = {f"/p/{i}/" for i in titles}
    required.update(urls.values())
    variants = SITE / "case-variants.json"
    lookup = json.loads(variants.read_text()) if variants.exists() else {}
    if os.environ.get("GITHUB_ACTIONS") and lookup:
        raise ValueError("Publishing requires a case-sensitive filesystem")
    required.update(f"/search-index/{i}.json" for i in range(128))
    required.update({"/", "/fonts/CM-OFL.txt", "/fonts/STIX-OFL.txt", "/404.html",
                     "/search-index/lengths.json", "/nlab/search/", "/logo.svg"})
    published = set()
    html_count = 0
    tar_bytes = 1024
    for path in SITE.rglob("*"):
        if path.is_symlink() or path.name.startswith("."):
            raise ValueError(f"Unexpected link or hidden path {path}")
        tar_bytes += 512
        if not path.is_file():
            continue
        tar_bytes += ((path.stat().st_size + 511) // 512) * 512
        if path.suffix not in {".html", ".json", ".css", ".js", ".svg", ".txt", ".md",
                               ".png", ".ico", ".gif", ".woff", ".woff2", ".otf"}:
            raise ValueError(f"Unexpected public file {path}")
        published.add("/" + path.relative_to(SITE).as_posix().removesuffix("index.html"))
        if path.suffix != ".html":
            continue
        html_count += 1
        data = path.read_bytes()
        if b'http-equiv="Content-Security-Policy"' not in data or set(SCRIPTS.findall(data)) - ALLOWED:
            raise ValueError(f"Unexpected scripts or missing policy in {path}")
        article = data.partition(b'<div id="revision">')[2].rpartition(b'<div class="revisedby">')[0]
        if LINK_TO_WIKI.search(article):
            raise ValueError(f"Raw wiki navigation in {path}")
        required.update(url.decode() for url in LOCAL_URL.findall(data))
    paths = {"/" + lookup[url] if url in lookup else Path(unquote(url)).as_posix()
             + ("/" if url.endswith("/") and url != "/" else "") for url in required}
    missing = paths - published
    if lookup:
        # A parent directory on a Mac can inherit its casing from a longer
        # title (e.g. Test and test/pa ge). Verify the actual requested path.
        missing = {url for url in missing if not (SITE / url[1:] / "index.html").is_file()}
    if missing:
        raise ValueError(f"Broken internal URLs: {sorted(missing)[:12]}")
    if tar_bytes > 990_000_000:
        raise ValueError("Insufficient headroom for the Pages deployment archive")
    print(f"Verified {html_count:,} HTML files, {len(aliases):,} aliases and {len(required):,} "
          f"internal destinations. Estimated tar size {tar_bytes:,} bytes.")


if __name__ == "__main__":
    check_site()
