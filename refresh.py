"""Refresh the nLab reader from a matched pair of official GitHub exports."""
import argparse
from datetime import datetime
import json
import os
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

import build
import metadata


PINNED = {"html": build.COMMIT, "source": metadata.COMMIT, "date": "2026-12-19"}


def commits(repo):
    url = f"https://api.github.com/repos/ncatlab/{repo}/commits?per_page=100"
    cmd = ["curl", "--proto", "=https", "-fsS", "--retry", "3",
           "--connect-timeout", "20", "--max-time", "60", url]
    token = os.getenv("GITHUB_TOKEN")
    header = None
    if token:
        # Only send the optional Actions token to the GitHub API, never to
        # redirects, codeload or raw URLs. Keep it out of the command line.
        header = f"Authorization: Bearer {token}\n".encode()
        cmd.extend(["--header", "@-"])
    return json.loads(subprocess.check_output(cmd, input=header))


def revisions(entries):
    for entry in entries:
        message = entry["commit"]["message"]
        match = re.match(r"Revision ID: (\d+)\nUpdate date: ([^\n]+)", message)
        if match and re.fullmatch("[0-9a-f]{40}", entry["sha"]):
            yield (int(match[1]), datetime.fromisoformat(match[2])), entry["sha"]


def latest_snapshot():
    # HTML commits can batch several source edits. A single revision ID can
    # also be used for multiple edits, so match both ID and wiki timestamp.
    source = dict(revisions(commits("nlab-content")))
    for key, html in revisions(commits("nlab-content-html")):
        if key in source:
            return {"html": html, "source": source[key], "date": key[1].date().isoformat()}
    raise ValueError("No matching nLab revision in recent exports. Retry after the mirrors sync.")


def install(staging, data):
    # Keep previous files available for rollback on a failed rename. Leave
    # local logs, the pinned archive and unrelated data in place.
    previous = staging / "previous"
    previous.mkdir()
    changed = []
    try:
        for name in ("pages", "catalog.sqlite", "metadata.json", "recovered.json", "snapshot.json"):
            target = data / name
            if target.exists():
                target.replace(previous / name)
            changed.append(name)
            (staging / name).replace(target)
    except BaseException:
        for name in reversed(changed):
            if (data / name).exists():
                (data / name).replace(staging / name)
            if (previous / name).exists():
                (previous / name).replace(data / name)
        raise


def refresh(snapshot, data=build.DATA):
    print(f"Building nLab snapshot {snapshot}", flush=True)
    data.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=data) as folder:
        staging = Path(folder)
        titles = build.build(staging, snapshot["html"])
        metadata.main(staging, snapshot["source"], titles)
        (staging / "snapshot.json").write_text(json.dumps(snapshot, indent=2) + "\n",
                                                encoding="utf-8")
        install(staging, data)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pinned", action="store_true", help="Use the original December 2026 snapshot")
    args = parser.parse_args()
    refresh(PINNED if args.pinned else latest_snapshot())
