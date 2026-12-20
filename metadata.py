"""Build an offline nLab redirect and category index from the matching wiki source."""

import gzip
import json
import re
import tarfile
from collections import defaultdict
from tempfile import TemporaryDirectory
from pathlib import Path

from build import DATA, download


COMMIT = "5e3647b4b9c7855e00d994f2214cb278780bd27a"


def collect(archive, commit=COMMIT, html_titles=None):
    if archive.pax_headers.get("comment") != commit:
        raise ValueError("Source export does not match its requested commit")
    aliases = {}
    categories = defaultdict(set)
    source_titles = {}
    content_ids = set()
    for member in archive:
        if not member.isfile() or not member.name.endswith(("/content.md", "/name")):
            continue
        page_id = int(member.name.split("/")[-2])
        source = archive.extractfile(member).read().decode("utf-8")
        if member.name.endswith("/name"):
            source_titles[page_id] = source
            continue
        content_ids.add(page_id)
        # The HowTo page demonstrates real aliases inside literal examples.
        source = re.sub(r"<nowiki>.*?</nowiki>|<!--.*?-->", "", source, flags=re.DOTALL)
        for name in re.findall(r"\[\[!redirects ([^\r\n]*?)\]\]", source):
            if name.strip():
                aliases[name.strip()] = page_id
        for line in re.findall(r"^category:(.*)$", source, flags=re.MULTILINE):
            for category in line.split(","):
                if category.strip():
                    categories[category.strip()].add(page_id)
    if not aliases or not categories:
        raise ValueError("Missing nLab redirect or category data")
    if source_titles.keys() != content_ids:
        raise ValueError("Missing source page titles or content")
    if html_titles is not None and html_titles != source_titles:
        raise ValueError("Source and HTML page IDs or titles differ")
    return {"commit": commit, "aliases": aliases,
            "categories": {k: sorted(v) for k, v in categories.items()}}


def main(data=DATA, commit=COMMIT, html_titles=None):
    # Retry downloads before streaming the tar. Keep only the navigation index.
    with TemporaryDirectory() as folder:
        path = Path(folder) / "source.tar.gz"
        download(f"https://codeload.github.com/ncatlab/nlab-content/tar.gz/{commit}", path)
        with gzip.open(path, "rb") as stream:
            with tarfile.open(fileobj=stream, mode="r|") as archive:
                metadata = collect(archive, commit, html_titles)
            stream.read()  # check the gzip trailer
    data.mkdir(parents=True, exist_ok=True)
    target = data / "metadata.json"
    temporary = target.with_suffix(".tmp")
    temporary.write_text(json.dumps(metadata, ensure_ascii=False, sort_keys=True),
                         encoding="utf-8")
    temporary.replace(target)
    print(f"{len(metadata['aliases'])} aliases, {len(metadata['categories'])} categories")


if __name__ == "__main__":
    main()
