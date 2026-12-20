"""Produce a self-contained GitHub Pages artifact from a verified local snapshot."""
from collections import Counter
from functools import lru_cache
from html import escape, unescape
import json
from pathlib import Path
import re
import shutil
import tempfile
from urllib.parse import quote_plus, unquote, unquote_plus

import build
from diagrams import expand_diagrams
import metadata
from serve import (Catalog, DATA, PUBLIC, REVISED, REVISION, article_path, fold,
                   layout, local_body, raw_page)
from static_search import build_search

SITE = DATA / "site"
HOST = "https://ncatlab.org"
# Keep the policy in the document. Pages does not run the local HTTP server.
HEAD = """<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self'; connect-src 'self'; form-action 'self'; base-uri 'none'">
<meta name="referrer" content="no-referrer">
<meta name="robots" content="noindex">
<link rel="icon" href="/favicon.ico">"""
LINK = re.compile(r"""(<[a-z][\w:-]*\b[^<>]*?\bhref\s*=\s*)(["'])([^<>]*?)\2""", re.I)
FORBIDDEN = re.compile(r"""<(?:script|iframe|embed|object|base|meta|link)\b""", re.I)
ASSETS = ("stylesheets", "fonts", "images", "favicon.ico", "logo.svg", "article.css",
          "reader.js", "reader.css", "mirror.css", "search.js", "routes.js", "nlab-README.md")


def write(root, name, text):
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def category_path(category):
    slug = quote_plus(category)
    if not re.fullmatch(r"[a-zA-Z0-9+-]+", slug):
        slug = "u-" + category.encode().hex()
    return "/nlab/all_pages/" + slug + "/"


def article_file(url):
    # ncatlab/nlab script/src/renderer/link_block.py uses quote_plus.
    # The web server decodes percent escapes but preserves '+' in paths.
    decoded = unquote(url.removeprefix("/nlab/show/")).rstrip("/")
    parts = Path(decoded)
    if not decoded or parts.is_absolute() or any(p.startswith(".") for p in parts.parts):
        raise ValueError(f"Invalid article path {url}")
    return Path("nlab/show") / parts / "index.html"


class Export:
    def __init__(self, root):
        self.root = root
        self.catalog = Catalog()
        self.urls = {i: article_path(name) + "/" for i, name in self.catalog.titles.items()}
        self.stats = Counter()
        self.missing = Counter()
        info = DATA / "snapshot.json"
        self.snapshot = json.loads(info.read_text()) if info.exists() else {
            "date": "2026-12-19", "html": build.COMMIT, "source": metadata.COMMIT,
        }
        # Shared, reviewed assets replace the repeated header in the upstream pages.
        self.catalog.logo = '<img src="/logo.svg" alt="">'
        self.catalog.styles = '<link rel="stylesheet" href="/article.css">'
        self.categories = {fold(k): k for k in self.catalog.categories}

    @lru_cache(maxsize=100000)
    def resolve(self, title):
        i = self.catalog.resolve(title)
        if not i and "%" in title:
            i = self.catalog.resolve(unquote(title))
        return i if i in self.catalog.titles else None

    def rewrite(self, match):
        href = unescape(match[3]).strip().replace("\n", "").replace("\r", "").replace("\t", "")
        if href.startswith("#") or not href:
            return match[0]
        if re.match(r"^(?:https?:|mailto:|//)", href, re.I):
            if not re.match(r"^(?:https?:)?//(?:www\.)?ncatlab\.org(?:[/?#]|$)", href, re.I):
                return match[0]
            href = re.sub(r"^(?:https?:)?//(?:www\.)?ncatlab\.org", "", href, flags=re.I)
        path, sep, fragment = href.partition("#")
        path = path.partition("?")[0]
        if path.startswith("/nlab/"):
            action, _, key = path[len("/nlab/"):].partition("/")
        elif path.startswith("/") or re.match(r"^[a-zA-Z][\w+.-]*:", path):
            action, key = "outside", ""
        else:
            # Older articles also have relative links such as Top#UniversalConstructions.
            action, key = "show", path.removeprefix("./")
        title = unquote_plus(key)
        if action in {"show", "published", "print", "author"}:
            page_id = self.resolve(title)
            if not page_id and "+" in key:
                page_id = self.resolve(unquote(key))
            if page_id:
                self.stats["linked"] += 1
                url = self.urls[page_id] + sep + fragment
            else:
                self.missing[title] += 1
                url = "/nlab/search/?query=" + quote_plus(title)
        elif action in {"all_pages", "list"}:
            category = self.categories.get(fold(title))
            url = category_path(category) if category else "/nlab/all_pages/"
        elif action in {"latest_revisions", "page_categories", "search"}:
            url = "/nlab/" + action + "/"
        elif action == "show_by_id" and re.fullmatch(r"[0-9]{1,9}", key) and int(key) in self.catalog.titles:
            url = self.urls[int(key)] + sep + fragment
        elif action == "":
            url = "/"
        else:
            url = "/outside/"
        return match[1] + '"' + escape(url) + '"'

    def document(self, title, body, original=None, script=None):
        note = f"""<aside class="mirror-note"><strong>Unofficial educational mirror</strong>
<span>{escape(self.snapshot['date'])}</span><a href="/about/">About this copy</a>
<span class="credit">By nLab contributors</span></aside>"""
        head = HEAD
        if original:
            head += f'<link rel="canonical" href="{escape(original)}">'
        if script:
            head += f'<script src="/{script}" defer></script>'
        shell = layout(self.catalog, title, "<!--content-->")
        shell = (shell.replace('<meta charset="utf-8">', '<meta charset="utf-8">' + head)
                 .replace('href="/nlab/show/HomePage"', 'href="/"')
                 .replace('Search local nLab', 'Search the nLab mirror')
                 .replace("</head>", '<link rel="stylesheet" href="/mirror.css"></head>'))
        shell = re.sub(r'"/nlab/(all_pages|latest_revisions|page_categories|search)"', r'"/nlab/\1/"', shell)
        return shell.replace("<!--content-->", note + body)

    def article(self, page_id, name):
        raw = raw_page(page_id)
        content = expand_diagrams(local_body(raw), self.catalog)
        if FORBIDDEN.search(content):
            raise ValueError(f"Unexpected active markup on page {page_id}")
        content = LINK.sub(self.rewrite, content)
        if 'id="gsearch"' in content:
            content = (content.replace('action="/nlab/search"', 'action="/nlab/search/"')
                       .replace("Search the local nLab", "Search this nLab mirror"))
        if not content.strip():
            content = "<p>This page is empty in the official HTML snapshot.</p>"
        date = re.search(r"Last revised on [^<\n]+", raw.rpartition(REVISED)[2])
        stamp = escape(date[0]) if date else ""
        if str(page_id) in self.catalog.recovered:
            stamp += " This is an earlier readable revision from the official GitHub mirror."
        original = HOST + article_path(name)
        body = f"""{REVISION}{content}</div>
<div class="revisedby"><p>{stamp} From the <a href="{original}">original nLab article</a>.</p></div>
<div class="navigation navfoot"><button id="print-article" accesskey="p">Print</button>
<a href="#pageName">Back to top</a></div>"""
        return self.document("nLab" if name == "HomePage" else name, body, original)

    def directory(self, path, title, ids):
        items = "".join(f'<li><a class="existingWikiWord" href="{self.urls[i]}">'
                        f'{escape(self.catalog.titles[i])}</a></li>' for i in ids)
        write(self.root, path + "index.html", self.document(title,
              f'<p>{len(ids):,} pages in this snapshot.</p><ul class="directory">{items}</ul>'))

    def other_pages(self):
        self.directory("nlab/all_pages/", "All Pages", self.catalog.ordered)
        self.directory("nlab/latest_revisions/", "Latest Revisions", list(self.catalog.titles)[:100])
        items = []
        for name, members in sorted(self.catalog.categories.items(), key=lambda pair: fold(pair[0])):
            url = category_path(name)
            ids = sorted(members, key=lambda i: fold(self.catalog.titles[i]))
            self.directory(url[1:], name, ids)
            items.append(f'<li><a class="existingWikiWord" href="{url}">{escape(name)}</a> ({len(ids)})</li>')
        write(self.root, "nlab/page_categories/index.html", self.document(
            "Categories", '<ul class="directory">' + "".join(items) + "</ul>"))
        write(self.root, "nlab/search/index.html", self.document(
            "Search", '<div id="search-results" aria-live="polite"><p>Searching…</p>'
            '<noscript>Search requires JavaScript. You can also browse All Pages.</noscript></div>',
            script="search.js"))
        write(self.root, "404.html", self.document("Looking for an article?",
            '<p>Use the search box to find a page by title or browse <a href="/nlab/all_pages/">All Pages</a>.</p>',
            script="routes.js"))
        write(self.root, "outside/index.html", self.document("Outside this snapshot",
            "<p>The GitHub export contains nLab articles. Uploaded files, other wikis, editing and page histories "
            "are separate. Use your browser’s Back button to return to the article.</p>"))
        about = f"""<p>This independent educational mirror is unaffiliated with the nLab. The articles are the
work of the <a href="{HOST}/nlab/show/HomePage#TermsOfUse">nLab contributors</a>.
Please credit them and cite the original page when using their work.</p>
<p>The article text, MathML and inline diagrams come from the
<a href="https://github.com/ncatlab/nlab-content-html/tree/{self.snapshot['html']}">HTML export</a>.
Redirects and categories come from the
<a href="https://github.com/ncatlab/nlab-content/tree/{self.snapshot['source']}">matching source</a>.
The reader has its own navigation and search. Separate uploads are omitted, and older recovered pages are marked.</p>
<p>Search accepts exact titles, alternate names and words appearing together in an article.
To see TeX when available, double-click a formula.</p>
<p>With the <a href="https://github.com/ncatlab/nlab">nLab theme</a>,
<a href="/fonts/STIX-OFL.txt">STIX</a> and <a href="/fonts/CM-OFL.txt">Computer Modern</a> fonts.</p>"""
        write(self.root, "about/index.html", self.document("About this copy", about))

    def run(self):
        for name in ASSETS:
            src = PUBLIC / name
            if src.is_dir():
                shutil.copytree(src, self.root / name, ignore=shutil.ignore_patterns(".*"))
            else:
                shutil.copyfile(src, self.root / name)
        written = set()
        preview_paths = {}
        for i, name in self.catalog.titles.items():
            doc = self.article(i, name)
            url = self.urls[i]
            target = article_file(url)
            if target in written:
                raise ValueError(f"Two titles require the same URL: {url}")
            written.add(target)
            if (self.root / target).exists():
                # Case-insensitive macOS volumes merge distinct titles such as
                # Set and set. Only the preview needs this filesystem workaround.
                target = Path("case-variants") / f"{i}.html"
                preview_paths[url] = target.as_posix()
            write(self.root, target, doc)
            if name == "HomePage":
                write(self.root, "index.html", doc)
                write(self.root, "nlab/index.html", doc)
            # Keep previously shared numeric links alive, including fragments.
            redirect = (f'<!doctype html><meta charset="utf-8">{HEAD}<title>{escape(name)}</title>'
                        f'<a id="article-destination" href="{url}">{escape(name)}</a>'
                        '<script src="/routes.js" defer></script>')
            write(self.root, f"p/{i}/index.html", redirect)
            self.stats["articles"] += 1
            if self.stats["articles"] % 5000 == 0:
                print(f"Rendered {self.stats['articles']:,} articles", flush=True)
        if preview_paths:
            write(self.root, "case-variants.json", json.dumps(preview_paths))
        self.other_pages()
        build_search(self.catalog, self.root, self.urls)
        self.stats["search_fallbacks"] = sum(self.missing.values())
        if self.stats["linked"] < 1000000 or self.stats["search_fallbacks"] > self.stats["linked"] * .01:
            raise ValueError(f"Unexpected link coverage: {self.stats}, {self.missing.most_common(4)}")
        write(self.root, "snapshot.json", json.dumps(dict(self.snapshot, **self.stats), indent=2))
        size = sum(p.stat().st_size for p in self.root.rglob("*") if p.is_file())
        if size >= 1_000_000_000:
            raise ValueError(f"Pages artifact too large ({size:,} bytes)")
        print(f"Site size {size:,} bytes. {dict(self.stats)}", flush=True)


if __name__ == "__main__":
    # Never publish partial output or copy the Python workspace to the site.
    with tempfile.TemporaryDirectory(dir=DATA) as tmp:
        dest = Path(tmp) / "site"
        dest.mkdir()
        Export(dest).run()
        if SITE.exists():
            SITE.rename(Path(tmp) / "previous-site")
        dest.rename(SITE)
