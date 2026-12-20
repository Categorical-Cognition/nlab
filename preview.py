"""Preview only the generated static folder, with GitHub Pages-style 404s."""
import argparse
import json
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import subprocess
from threading import Thread
from urllib.parse import unquote, urlsplit


ROOT = Path(__file__).resolve().parent
SITE = ROOT / "data" / "site"


class Static(SimpleHTTPRequestHandler):
    def translate_path(self, path):
        # A Mac can store only one of Set and set at the normal location.
        # The Linux runner and GitHub Pages have case-sensitive filesystems.
        key = unquote(urlsplit(path).path).rstrip("/")
        if key in self.server.variants:
            return str(SITE / self.server.variants[key])
        return super().translate_path(path)

    def send_error(self, code, *args):
        if code != 404:
            return super().send_error(code, *args)
        page = (SITE / "404.html").read_bytes()
        self.send_response(404)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(page)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(page)

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--test", action="store_true")
    args = parser.parse_args()
    if not (SITE / "snapshot.json").exists():
        raise SystemExit("Run python3 export.py first.")
    with ThreadingHTTPServer(("127.0.0.1", 0 if args.test else 8418),
                            partial(Static, directory=SITE)) as server:
        variants = SITE / "case-variants.json"
        entries = json.loads(variants.read_text()) if variants.exists() else {}
        server.variants = {unquote(k).rstrip("/"): v for k, v in entries.items()}
        url = f"http://127.0.0.1:{server.server_port}"
        print(f"Static mirror at {url}/", flush=True)
        if args.test:
            Thread(target=server.serve_forever, daemon=True).start()
            try:
                subprocess.run(["node", "smoke-static.cjs", url], check=True, cwd=ROOT)
            finally:
                server.shutdown()
        else:
            server.serve_forever()
