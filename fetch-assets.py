"""Fetch the pinned nLab reading theme and its font dependencies for offline use."""

import io
import re
import subprocess
import tarfile
from pathlib import Path


PUBLIC = Path(__file__).resolve().parent / "public"
NLAB = "355801226cc0fe5566f7a6fe29086d0a077ca735"
CM = "e9977be1283466992a2dede47a342655d8426fee"
STIX = "bea1dc9a3cc2d8b57e412dfd0f448a84382dfe46"


def download(url):
    return subprocess.check_output([
        "curl", "--fail", "--silent", "--show-error", "--location",
        "--retry", "2", "--max-time", "120", url,
    ])


def files(repo, commit):
    data = download(f"https://codeload.github.com/{repo}/tar.gz/{commit}")
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as archive:
        for item in archive:
            if item.isfile():
                yield item.name.split("/", 1)[1], archive.extractfile(item)


def save(name, data):
    path = PUBLIC / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def fetch_theme():
    for name, stream in files("ncatlab/nlab", NLAB):
        if name == "README.md":
            save("nlab-README.md", stream.read())
        elif re.fullmatch(r"public/(favicon\.ico|(?:stylesheets|fonts|images)/[\w-]+\.(?:css|woff2?|otf|png|gif))", name):
            save(name[len("public/"):], stream.read())
    save("fonts/STIX-OFL.txt", download(
        f"https://raw.githubusercontent.com/stipub/stixfonts/{STIX}/OFL.txt"))


def fetch_computer_modern():
    # Inline the CDN stylesheet's imports, keeping only the WOFF source per face.
    styles = []
    for name, stream in files("dreampulse/computer-modern-web-font", CM):
        if name == "font/Serif/OFL.txt":
            save("fonts/CM-OFL.txt", stream.read())
        elif name.startswith("font/") and name.endswith(".woff"):
            save("fonts/" + Path(name).name, stream.read())
        elif name.startswith("font/") and name.endswith(".css"):
            for face in re.findall(r"@font-face\s*\{[^}]+\}", stream.read().decode()):
                font = re.search(r"(cmun\w+\.woff)", face)[1]
                src = f"src: url('../fonts/{font}') format('woff');"
                styles.append(re.sub(r"src:.*?;(\s*src:.*?;)*", src, face, flags=re.S))
    save("stylesheets/computer-modern.css", ("\n\n".join(styles) + "\n").encode())


if __name__ == "__main__":
    fetch_theme()
    fetch_computer_modern()
    print(f"Saved nLab styles and webfonts to {PUBLIC}")
