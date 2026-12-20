"""Publish small, queryable pieces of the existing SQLite full-text index."""
from collections import Counter, defaultdict
from contextlib import closing
from itertools import groupby
import json
from operator import itemgetter

from serve import database


def build_search(catalog, out, urls):
    directory = out / "search-index"
    directory.mkdir(parents=True, exist_ok=True)

    def write(name, data):
        with (directory / f"{name}.json").open("w", encoding="utf-8") as file:
            json.dump(data, file, ensure_ascii=False, separators=(",", ":"))

    write("titles", catalog.titles)
    write("urls", {page_id: urls[page_id] for page_id in catalog.titles})
    write("aliases", {name: page_id for name, page_id in catalog.names.items()
                      if catalog.titles.get(page_id) != name})

    # Read the same terms as the local reader. Browser queries fetch one
    # shard per word, without downloading the SQLite database or the corpus.
    shards = defaultdict(dict)
    lengths = Counter()
    with closing(database()) as db:
        db.execute("CREATE VIRTUAL TABLE temp.words USING fts5vocab(main, 'articles', 'instance')")
        words = db.execute("SELECT term, doc FROM words ORDER BY term")
        for term, group in groupby(words, itemgetter(0)):
            counts = Counter(doc for _, doc in group)
            lengths.update(counts)
            bucket = sum(map(ord, term)) % 128
            entries = shards[bucket][term] = []
            # Store successive ID gaps and capped word frequencies as one
            # number per document. See postings() in public/search.js.
            previous = 0
            for doc, frequency in sorted(counts.items()):
                entries.append((doc - previous) * 16 + min(frequency, 16) - 1)
                previous = doc
    write("lengths", lengths)
    for bucket in range(128):
        write(bucket, shards[bucket])
