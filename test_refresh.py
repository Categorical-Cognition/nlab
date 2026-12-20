"""Offline refresh tests with tiny GitHub-style export fixtures."""
from io import BytesIO
import json
from pathlib import Path
import sqlite3
import tarfile
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import build
import metadata
import refresh


def commit(sha, time):
    return {"sha": sha, "commit": {"message":
            f"Revision ID: 51\nUpdate date: 2026-12-19 {time}+00:00\nComment: updated 2 pages"}}


def archive(path, sha, pages):
    with tarfile.open(path, "w:gz", pax_headers={"comment": sha}) as out:
        for page_id, files in pages.items():
            for name, raw in files.items():
                member = tarfile.TarInfo(f"repo/pages/{page_id}/{name}")
                member.size = len(raw)
                out.addfile(member, BytesIO(raw))


class RefreshTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.data = Path(folder.name)
        self.article = b'<div id="revision">Some content</div><div class="revisedby"></div>'
        self.html = {1: {"name": b"HomePage", "content.html": self.article, "revision_id": b"51"}}
        self.source = {1: {"name": b"HomePage", "content.md":
                           b"<nowiki>[[!redirects Example]]</nowiki>\n[[!redirects Home]]\ncategory:meta"}}
        for mod in (build, metadata):
            mock = patch.object(mod, "download", self.download)
            mock.start()
            self.addCleanup(mock.stop)

    def download(self, url, path):
        if url.endswith(build.COMMIT):
            archive(path, build.COMMIT, self.html)
        elif url.endswith(metadata.COMMIT):
            archive(path, metadata.COMMIT, self.source)
        elif url.endswith("/4331/content.html"):
            path.write_bytes(self.article)
        else:
            self.fail(f"Unexpected URL {url}")

    def test_latest_common_timestamp(self):
        sources = [commit(metadata.COMMIT, "04:30:00")]
        exports = [commit("f" * 40, "04:31:00"), commit(build.COMMIT, "04:30:00")]
        with patch.object(refresh, "commits", side_effect=[sources, exports]):
            self.assertEqual(refresh.latest_snapshot(), refresh.PINNED)
        with patch.object(refresh, "commits", side_effect=[sources, exports[:1]]):
            with self.assertRaisesRegex(ValueError, "No matching"):
                refresh.latest_snapshot()

    def test_metadata_and_recovery_follow_upstream(self):
        self.html[4331] = {"name": b"C-star dynamical system", "content.html": b"502 Bad Gateway",
                           "revision_id": b"231312"}
        self.source[4331] = {"name": self.html[4331]["name"], "content.md": b"test"}
        refresh.refresh(refresh.PINNED, self.data)
        self.assertEqual(json.loads((self.data / "snapshot.json").read_text()), refresh.PINNED)
        nav = json.loads((self.data / "metadata.json").read_text())
        self.assertEqual(nav["aliases"], {"Home": 1})
        self.assertEqual(nav["categories"], {"meta": [1]})
        self.assertIn("4331", json.loads((self.data / "recovered.json").read_text()))
        self.assertEqual((self.data / "pages/4331.html").read_bytes(), self.article)
        self.html[4331]["content.html"] = self.article.replace(b"Some", b"Corrected")
        refresh.refresh(refresh.PINNED, self.data)
        self.assertEqual(json.loads((self.data / "recovered.json").read_text()), {})
        db = sqlite3.connect(self.data / "catalog.sqlite")
        self.addCleanup(db.close)
        self.assertEqual(db.execute("SELECT revision FROM pages WHERE id=4331").fetchone(), (231312,))

    def test_damaged_exports_leave_previous_build_untouched(self):
        refresh.refresh(refresh.PINNED, self.data)
        self.source[1]["name"] = b"Different title"
        self.html[1]["content.html"] = self.article.replace(b"Some", b"New")
        with self.assertRaisesRegex(ValueError, "IDs or titles differ"):
            refresh.refresh(refresh.PINNED, self.data)
        self.html[1]["content.html"] = b"502 Bad Gateway"
        with self.assertRaisesRegex(ValueError, "Unknown export"):
            refresh.refresh(refresh.PINNED, self.data)
        self.assertEqual((self.data / "pages/1.html").read_bytes(), self.article)

    def test_wrong_archive_sha(self):
        wrong = self.data / "other.tar.gz"
        archive(wrong, "f" * 40, self.html)
        with self.assertRaisesRegex(ValueError, "requested commit"):
            list(build.records(wrong))

    def test_interrupted_install_rolls_back(self):
        refresh.refresh(refresh.PINNED, self.data)
        staging = self.data / "incomplete"
        (staging / "pages").mkdir(parents=True)
        with self.assertRaises(FileNotFoundError):
            refresh.install(staging, self.data)
        self.assertEqual((self.data / "pages/1.html").read_bytes(), self.article)
        self.assertTrue((self.data / "catalog.sqlite").is_file())


if __name__ == "__main__":
    unittest.main()
