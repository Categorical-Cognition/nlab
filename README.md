# Omnimodal nLab mirror

[Read the mirror](https://nlab.omnimodal.org/) · [Original nLab](https://ncatlab.org/nlab/show/HomePage) · [Published snapshot](https://nlab.omnimodal.org/snapshot.json)

This is an independent educational mirror, unaffiliated with the nLab. The articles are the work of [nLab contributors](https://ncatlab.org/nlab/show/HomePage#TermsOfUse). Credit them and cite the original article when using their work. Each page identifies the snapshot and links to the original.

## Reading

- The HTML articles, MathML and inline SVG diagrams are static. Wiki links lead to other articles in the mirror. External references such as arXiv and DOI links keep their original destinations.
- Search resolves exact titles and aliases, then lists partial titles and articles containing all query words. It runs in the browser using a small title index and portions of the full-text index. Search for **∞-categories** to try a redirect.
- Hover over or focus a Context box to open it. Double-click a formula with embedded TeX to view its source. Use a current browser with native MathML support.
- All Pages lists the snapshot. Latest Revisions shows the 100 highest page revision IDs. The mirror has one saved revision per article. Uploaded files, companion wikis, discussions and editing are outside this export. Separately hosted illustrations have placeholders. Older diagrams may have browser-specific positioning issues.
- Article addresses follow the [nLab renderer](https://github.com/ncatlab/nlab/blob/355801226cc0fe5566f7a6fe29086d0a077ca735/script/src/renderer/link_block.py#L390-L407). For example, [category theory](https://nlab.omnimodal.org/nlab/show/category+theory/) uses the exported title with Python’s `quote_plus` encoding and the trailing slash of a static directory. Older numeric bookmarks redirect to the named article and preserve the section. Aliases use the custom 404 page and browser search.

## How publication works

The [Pages workflow](.github/workflows/pages.yml) runs on main-branch changes, on demand and daily at 06:27 UTC. The reader and deployment code live in this repository. GitHub Actions downloads the two official GitHub exports as data in a clean runner, identifies a shared revision and timestamp, and verifies commit IDs and page titles. It never merges upstream changes into this repository.

Only the resulting `data/site/` directory is uploaded. The deployment job runs after import tests, internal link and size validation, and a Chromium smoke test. A failed build leaves the existing site in place. To rebuild the original tested snapshot, use **Actions → Refresh and publish the nLab mirror → Run workflow** and select the pinned snapshot. Pages uses the repository's custom domain setting.

## Build and test locally

Use Python 3.11 or newer with SQLite FTS5 and curl. From this directory run the following commands.

```sh
python3 -m unittest discover
python3 refresh.py
python3 fetch-assets.py
python3 export.py
python3 verify.py
python3 preview.py
```

Open [the static preview](http://127.0.0.1:8418/). Use `python3 refresh.py --pinned` for the original December 19, 2026 snapshot. The downloads and generated indexes are ignored by Git.

For the browser test, install Node.js 22 or newer, then run the commands below. Set `BROWSER` to a local Chromium executable to skip the browser download.

```sh
npm ci --ignore-scripts
npx playwright install chromium
npm test
```

The smoke test starts and stops a separate loopback server. It blocks external requests and checks article links, anchors, alias navigation, search, diagrams, formulas, print and a narrow screen.

### Local Python reader

After downloading the data and assets, `python3 serve.py` serves the optional [local Python reader](http://127.0.0.1:8417/) with SQLite phrase search. On macOS, double-click **Start nLab.command** to start it in the background for this login session. Stop that job with `launchctl remove local.math-codex.nlab`. Restart the local reader after refreshing its data.

## Sources

- [Official HTML mirror](https://github.com/ncatlab/nlab-content-html) and [official source mirror](https://github.com/ncatlab/nlab-content) for redirect and category metadata. The export includes three known error pages. For those errors the importer can substitute the last readable HTML from the same repository, listed in [recovered.json](recovered.json). Each substitution is identified in the article footer. A repaired upstream page takes precedence.
- [nLab software](https://github.com/ncatlab/nlab) for the theme and STIX fonts. The shared logo and article styles come from the [pinned HTML export](https://github.com/ncatlab/nlab-content-html/tree/353b566d6982d19d9139451aa8df0b5e013a356e). [Computer Modern](https://github.com/dreampulse/computer-modern-web-font) is bundled locally. Font notices are under `public/fonts/` after setup. No third-party web archive is used.
