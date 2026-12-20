"""Read-only nLab browser. All data and assets are local, including search."""
import html
import json
import mimetypes
import re
import sqlite3
import unicodedata
from contextlib import closing
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote_plus, unquote, unquote_plus, urlsplit

from build import DATA, PAGES, INDEX, REVISION, REVISED

PUBLIC = DATA.parent / "public"
HOME = "/nlab/show/HomePage"
PORT = 8417
POLICY = ("default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
          "img-src 'self' data:; font-src 'self'; form-action 'self'; "
          "base-uri 'none'; frame-ancestors 'none'")


def database():
    return sqlite3.connect(INDEX.as_uri() + "?mode=ro", uri=True)


def fold(text):
    return unicodedata.normalize("NFC", " ".join(text.split())).casefold()


def article_path(name):
    return "/nlab/show/" + quote_plus(name)


def raw_page(page_id):
    return (PAGES / f"{page_id}.html").read_text(encoding="utf-8")


def article_body(raw):
    body = raw.partition(REVISION)[2].rpartition(REVISED)[0].rpartition("</div>")[0]
    # Some generations of the mirror wrap the article in a second HTML document.
    body = re.sub(r"^\s*<html\b.*?<body\b[^>]*>", "", body, count=1, flags=re.S)
    return re.sub(r"</body>\s*</html>\s*$", "", body)


class Catalog:
    def __init__(self):
        with closing(database()) as db:
            rows = db.execute("SELECT id,title FROM pages ORDER BY revision DESC")
            self.titles = dict(rows)
        self.ordered = sorted(self.titles, key=lambda i: fold(self.titles[i]))
        metadata = json.loads((DATA / "metadata.json").read_text())
        self.categories = metadata["categories"]
        # An article title always wins over an alias, especially for case variants.
        self.names = metadata["aliases"]
        self.names.update({name: i for i, name in self.titles.items()})
        self.names["?ech cohomology"] = self.names["Čech cohomology"]  # legacy broken encoding
        self.folded = {fold(n): i for n, i in self.names.items()}
        self.folded.update({fold(n): i for i, n in self.titles.items()})
        recovery = DATA / "recovered.json"
        if not recovery.exists():
            recovery = DATA.parent / "recovered.json"
        self.recovered = json.loads(recovery.read_text())
        homepage = raw_page(self.names["HomePage"])
        head = homepage.partition("</head>")[0]
        self.styles = "\n".join(re.findall(r"<style\b.*?</style>", head, re.S))
        self.logo = re.search(r"<svg\b.*?</svg>", homepage, re.S)[0]

    def resolve(self, title):
        return self.names.get(title) or self.folded.get(fold(title))

    def search(self, query):
        term = fold(query)
        if not term:
            return []
        titles = [i for i in self.ordered if term in fold(self.titles[i])]
        titles.sort(key=lambda i: (not fold(self.titles[i]).startswith(term), len(self.titles[i])))
        matches = dict.fromkeys(titles)
        for alias, page_id in self.folded.items():
            if term in alias:
                matches.setdefault(page_id, None)
        # Quote the query so mathematical punctuation is never an FTS operator.
        if len(matches) < 200 and re.search(r"\w", term):
            phrase = '"' + term.replace('"', '""') + '"'
            with closing(database()) as db:
                for row in db.execute("SELECT rowid FROM articles WHERE articles MATCH ? "
                                      "ORDER BY rank LIMIT 200", (phrase,)):
                    matches.setdefault(row[0], None)
        return list(matches)[:200]


# Cover both the Rails paths and absolute URLs embedded in the wiki text.
ORIGIN = re.compile(r"""(\b(?:href|src|action)\s*=\s*["']\s*)#?(?:(?:https?:)?//)?"""
                    r"(?:(?:www\.)?ncatlab\.org|localhost)(?::\d+)?(?=/)", re.I)
SCRIPTS = re.compile(r"<script\b[^>]*>.*?</script\s*>|<(?:base|meta|link)\b[^>]*>", re.S | re.I)
ACTIONS = re.compile(r"""<a\b[^>]*\bhref=["']/nlab/(?:new|edit)/[^>]*>(?:\?|Edit this sidebar)</a>""", re.I)
IMAGES = re.compile(r"""<img\b[^>]*?\bsrc\s*=\s*(["'])(.*?)\1[^>]*>""", re.I)


def image_tag(match):
    src = html.unescape(match[2])
    if src.startswith(("data:", "/images/")):
        return match[0]
    # The HTML export excludes uploaded files. Keep the figure's caption or
    # name visible and don't send requests to outside hosts while reading.
    label = re.search(r"""\balt=(["'])(.*?)\1""", match[0], re.I)
    text = html.unescape(label[2]).strip() if label else ""
    text = text or unquote(src.rsplit("/", 1)[-1]) or "Image"
    if src.startswith("/nlab/files/"):
        return f'<span class="attachment">{escape(text)} (image outside the snapshot)</span>'
    return f'<span class="attachment">{escape(text)} (external image)</span>'


def local_body(raw):
    body = article_body(raw)
    if 'name="gsearch"' in body:
        body = body.replace("Search the nLab (Google)", "Search the local nLab")
        body = re.sub(r'<form name="gsearch".*?</form>',
                      '<form action="/nlab/search" method="get" id="gsearch">'
                      '<input name="query" size="30" aria-label="Search the local nLab"></form>',
                      body, flags=re.S)
    body = SCRIPTS.sub("", body)
    body = ORIGIN.sub(r"\1", body)
    body = ACTIONS.sub("", body)
    return IMAGES.sub(image_tag, body)


def layout(catalog, title, body, query="", printing=False):
    stylesheets = ("instiki", "mathematics", "syntax", "nlab", "computer-modern")
    styles = "".join(f'<link rel="stylesheet" href="/stylesheets/{s}.css">' for s in stylesheets)
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(title) if title == "nLab" else escape(title) + " in nLab"}</title>
{styles}{catalog.styles}
<link rel="stylesheet" href="/reader.css">
<script src="/reader.js" defer></script>
</head><body class="{'printing' if printing else 'reading'}">
<div id="Container"><div id="Content">
<h1 id="pageName">
<span style="float:left;margin:0.5em 0.25em -0.25em 0">{catalog.logo}</span>
<span class="webName"><a href="{HOME}">nLab</a></span> {escape(title)}</h1>
<div class="navigation">
<a accesskey="H" href="{HOME}">Home Page</a>
<a accesskey="A" href="/nlab/all_pages">All Pages</a>
<a accesskey="U" href="/nlab/latest_revisions">Latest Revisions</a>
<a href="/nlab/page_categories">Categories</a>
<form action="/nlab/search" id="navigationSearchForm" method="get">
<fieldset class="search"><input type="text" id="searchField" name="query"
 value="{escape(query)}" placeholder="Search" aria-label="Search local nLab"></fieldset>
</form></div><span id="navEnd"></span>
{body}
</div></div></body></html>"""


def article(catalog, page_id, printing=False):
    name = catalog.titles[page_id]
    raw = raw_page(page_id)
    date = re.search(r"Last revised on [^<\n]+", raw.rpartition(REVISED)[2])
    stamp = escape(date[0]) if date else ""
    if str(page_id) in catalog.recovered:
        stamp += " Using the last readable revision before an export error."
    action = (f'<a href="{article_path(name)}">Return to article</a>' if printing else
              f'<a href="/nlab/print/{quote_plus(name)}" accesskey="p">Print</a>')
    content = local_body(raw)
    if not content.strip():
        content = "<p>This page is empty in the official HTML snapshot.</p>"
    body = f"""{REVISION}{content}</div>
    <div class="revisedby"><p>{stamp} Local copy of the nLab.</p></div>
    <div class="navigation navfoot">{action}<a href="#pageName">Back to top</a></div>"""
    return layout(catalog, "nLab" if name == "HomePage" else name, body, printing=printing)


def links(catalog, ids):
    return '<ul class="directory">' + "".join(
        f'<li><a class="existingWikiWord" href="{article_path(name)}">{escape(name)}</a></li>'
        for name in map(catalog.titles.get, ids)
    ) + "</ul>"


class Reader(BaseHTTPRequestHandler):
    def send(self, status, content, mime="text/html; charset=utf-8", location=None):
        if isinstance(content, str):
            content = content.encode()
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Content-Security-Policy", POLICY)
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        if location:
            self.send_header("Location", location)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(content)

    def redirect(self, path):
        self.send(302, b"", location=path)

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        catalog = self.server.catalog
        url = urlsplit(self.path)
        path = url.path
        if path in {"/", "/nlab", "/nlab/", "/nlab/show", "/nlab/show/"}:
            return self.redirect(HOME)
        if not path.startswith("/nlab/"):
            if re.fullmatch(r"/(?:(?:fonts|images|stylesheets)/)?[\w-]+\.[\w-]+", path):
                asset = PUBLIC / path[1:]
                if asset.is_file() and asset.resolve().is_relative_to(PUBLIC):
                    return self.send(200, asset.read_bytes(), mimetypes.guess_type(asset)[0]
                                     or "application/octet-stream")
        route, _, rest = path.removeprefix("/nlab/").partition("/")
        title = unquote_plus(rest)
        if route in {"show", "published", "print", "show_by_id", "author"}:
            if route == "show_by_id":
                page_id = int(rest) if re.fullmatch(r"[0-9]{1,9}", rest) else None
            else:
                page_id = catalog.resolve(title)
                if not page_id and "%" in title:
                    page_id = catalog.resolve(unquote(title))
            if page_id in catalog.titles:
                name = catalog.titles[page_id]
                if route != "print" and (route != "show" or name != title):
                    return self.redirect(article_path(name))
                return self.send(200, article(catalog, page_id, route == "print"))
            return self.results(title, missing=True)
        if route == "search":
            query = parse_qs(url.query).get("query", [""])[0].strip()[:240]
            if page_id := catalog.resolve(query):
                return self.redirect(article_path(catalog.titles[page_id]))
            return self.results(query)
        if route == "page_categories":
            items = "".join(
                f'<li><a class="existingWikiWord" href="/nlab/all_pages/{quote_plus(c)}">'
                f'{escape(c)}</a> ({len(ids)})</li>'
                for c, ids in sorted(catalog.categories.items(), key=lambda item: fold(item[0]))
            )
            return self.send(200, layout(catalog, "Categories", f'<ul class="directory">{items}</ul>'))
        if route in {"all_pages", "list", "latest_revisions", "recently_revised"}:
            latest = route in {"latest_revisions", "recently_revised"}
            ids = list(catalog.titles) if latest else catalog.ordered
            heading = "Latest Revisions" if latest else "All Pages"
            if title:
                members = set(catalog.categories.get(title, []))
                ids = [i for i in ids if i in members]
                heading += " — " + title
            if latest:
                ids = ids[:100]
            body = f"<p>{len(ids):,} pages in the local snapshot.</p>" + links(catalog, ids)
            return self.send(200, layout(catalog, heading, body))
        if route in {"files", "file_list"}:
            body = f"<p>{escape(unquote(rest)) or 'Uploaded files'} &mdash; the nLab stores uploads separately from the HTML mirror.</p>"
            return self.send(404, layout(catalog, "File outside the snapshot", body))
        if route in {"source", "revision", "history"}:
            name = title.rsplit("/", 1)[0] if route == "revision" else title
            if page_id := catalog.resolve(name):
                target = article_path(catalog.titles[page_id])
                body = ('<p>The HTML snapshot includes one version of this page. '
                        f'<a href="{target}">Read {escape(name)} in this copy</a>.</p>')
                return self.send(404, layout(catalog, "Version outside the snapshot", body))
        body = "<p>This local copy includes the nLab articles. Other wikis and live wiki features are outside this snapshot.</p>"
        return self.send(404, layout(catalog, "Outside the local nLab", body))

    def results(self, query, missing=False):
        catalog = self.server.catalog
        ids = catalog.search(query)
        heading = "Search results" if query else "Search"
        body = f"<p>Matches for <strong>{escape(query)}</strong></p>" if query else ""
        if missing:
            heading = "Page missing from this snapshot"
            body = f"<p>No page has the title <strong>{escape(query)}</strong>. Related local results follow.</p>"
        body += links(catalog, ids) if ids else "<p>Try another title or a shorter phrase in the search box.</p>"
        self.send(404 if missing else 200, layout(catalog, heading, body, query))


if __name__ == "__main__":
    with ThreadingHTTPServer(("127.0.0.1", PORT), Reader) as server:
        server.catalog = Catalog()
        print(f"Serving {len(server.catalog.titles):,} nLab pages at http://127.0.0.1:{PORT}/", flush=True)
        server.serve_forever()
