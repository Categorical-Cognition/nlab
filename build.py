"""Unpack the official HTML mirror and build a local catalog and full-text index."""
import gzip
import html
import json
from contextlib import closing
from pathlib import Path
import re
import sqlite3
import subprocess
import tarfile

COMMIT = "353b566d6982d19d9139451aa8df0b5e013a356e"
DATA = Path(__file__).resolve().parent / "data"
ARCHIVE = DATA / "nlab-content-html.tar.gz"
PAGES = DATA / "pages"
INDEX = DATA / "catalog.sqlite"
REVISION = '<div id="revision">'
REVISED = '<div class="revisedby">'


def download(url, path):
    temp = path.with_suffix(".part")
    subprocess.run(["curl", "--proto", "=https", "--proto-redir", "=https",
                    "-fsSL", "--retry", "3", "--connect-timeout", "20",
                    "--max-time", "600", "-o", str(temp), url], check=True)
    temp.replace(path)


def records(path=ARCHIVE, commit=COMMIT):
    # Git archives group the three files for a page together. Never extract a
    # pathname from an archive directly into the project.
    with gzip.open(path, "rb") as stream, tarfile.open(fileobj=stream, mode="r|") as archive:
        if archive.pax_headers.get("comment") != commit:
            raise ValueError("HTML export does not match its requested commit")
        group = {}
        for member in archive:
            if not member.isfile():
                continue
            path = Path(member.name)
            if path.name not in {"name", "content.html", "revision_id"}:
                continue
            page_id = int(path.parent.name)
            parts = group.setdefault(page_id, {})
            parts[path.name] = archive.extractfile(member).read()
            if len(parts) == 3:
                group.pop(page_id)
                yield (page_id, parts["name"].decode(), int(parts["revision_id"]),
                       parts["content.html"])
        if group:
            raise ValueError(f"Incomplete pages in archive: {list(group)[:10]}")
        stream.read()  # check the gzip trailer


def build(data=DATA, commit=COMMIT):
    pages = data / "pages"
    pages.mkdir(parents=True, exist_ok=True)
    archive = data / ARCHIVE.name
    if not archive.exists():
        download(f"https://codeload.github.com/ncatlab/nlab-content-html/tar.gz/{commit}", archive)
    index = data / INDEX.name
    temp = index.with_suffix(".building")
    with closing(sqlite3.connect(temp)) as db:
        titles, recovered = index_pages(db, pages, records(archive, commit))
        db.commit()
    temp.replace(index)
    (data / "recovered.json").write_text(json.dumps(recovered, indent=2), encoding="utf-8")
    print(f"Saved {len(titles):,} HTML pages and catalog for {commit}")
    return titles


def index_pages(db, pages, rows):
    db.executescript("""
        DROP TABLE IF EXISTS pages;
        DROP TABLE IF EXISTS articles;
        CREATE TABLE pages (id INTEGER PRIMARY KEY, title TEXT UNIQUE, revision INTEGER);
        CREATE VIRTUAL TABLE articles USING fts5(body, content='');
    """)
    # Only substitute known error pages. Use upstream HTML again once repaired.
    known = json.loads(Path(__file__).with_name("recovered.json").read_text(encoding="utf-8"))
    recovered = {}
    titles = {}
    for page_id, name, revision, raw in rows:
        if b"502 Bad Gateway" in raw and REVISION.encode() not in raw:
            record = known.get(str(page_id))
            if not record or name != record["title"]:
                raise ValueError(f"Unknown export error for page {page_id}: {name}")
            path = pages.parent / "recovered" / f"{page_id}.html"
            if not path.exists():
                path.parent.mkdir(exist_ok=True)
                download(record["url"], path)
            raw = path.read_bytes()
            revision = record["revision_id"]
            recovered[str(page_id)] = record
        text = raw.decode()
        body = text.partition(REVISION)[2].rpartition(REVISED)[0]
        if not body:
            raise ValueError(f"Missing article markup on page {page_id}: {name}")
        # Strip tags for search only. Preserve the complete HTML, including
        # native MathML and inline SVG diagrams, in the original byte stream.
        words = html.unescape(re.sub(r"<[^<>]*>", " ", body))
        db.execute("INSERT INTO pages VALUES (?,?,?)", (page_id, name, revision))
        db.execute("INSERT INTO articles(rowid,body) VALUES (?,?)", (page_id, words))
        (pages / f"{page_id}.html").write_bytes(raw)
        titles[page_id] = name
        if len(titles) % 3000 == 0:
            print(f"Indexed {len(titles):,} pages", flush=True)
    if "HomePage" not in titles.values():
        raise ValueError("HomePage missing from mirror")
    db.execute("INSERT INTO articles(articles) VALUES('optimize')")
    return titles, recovered


if __name__ == "__main__":
    build()
