"""Read-only post-deployment check against the current checkout. No installer runs."""
import argparse
import hashlib
import io
import json
import re
import struct
import sys
import urllib.request
import zipfile
import zlib
from pathlib import Path

DOWNLOADS = Path(__file__).resolve().parents[1] / "downloads"
SITE = "https://mongrels-squadron.pages.dev"
RELEASE = "https://api.github.com/repos/CMDRWolf258/mongrels-squadron/releases/tags/mongrel-hud-latest"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def download(url, limit):
    request = urllib.request.Request(url, headers={"User-Agent": "MongrelReleaseVerifier/1.0"})
    with urllib.request.urlopen(request, timeout=90) as response:
        data = response.read(limit + 1)
        require(len(data) <= limit, "Response exceeds the package size limit")
        return data, response.headers


def version(root, source, constant, product):
    text = (root / source).read_text(encoding="utf-8")
    found = re.findall(rf'^{constant} = "(\d+\.\d+\.\d+)"$', text, re.M)
    require(len(found) == 1, f"Missing or ambiguous {constant}")
    heading = (root / "README.md").read_text(encoding="utf-8").splitlines()[0]
    require(heading.startswith(f"## {product} {found[0]} — "), f"{product} release notes disagree")
    return found[0]


def package(data, expected):
    archive = zipfile.ZipFile(io.BytesIO(data))
    require(sorted(archive.namelist()) == sorted(expected), "Missing, unexpected or duplicate ZIP entries")
    return archive


def check_text(data, path, name):
    expected = path.read_bytes().replace(b"\r\n", b"\n")
    require(data.replace(b"\r\n", b"\n") == expected, f"Stale or corrupt {name}")


def read_entry(archive, name, limit):
    require(archive.getinfo(name).file_size <= limit, f"Oversized {name}")
    return archive.read(name)  # zipfile also checks the CRC


def verify_scout(data):
    root = DOWNLOADS / "mongrel-scout"
    current = version(root, "load.py", "PLUGIN_VERSION", "Scout")
    files = {"MongrelScout/" + path.name: path for path in root.glob("*.py")}
    for name in ("README.md", "THIRD_PARTY_NOTICES.md", "licenses/Apache-2.0.txt"):
        files[name] = root / name
    with package(data, files) as archive:
        for name, path in files.items():
            check_text(read_entry(archive, name, 2 * path.stat().st_size), path, name)
    return current


def hud_assets(exe):
    # PyInstaller CArchive cookie and TOC, as documented by PyInstaller's
    # archive/readers.py. Inspect only the two app entries, never unmarshal code.
    cookie = struct.Struct("!8sIIII64s")
    entry = struct.Struct("!iIIIBc")
    pos = exe.rfind(b"MEI\014\013\012\013\016")
    require(exe.startswith(b"MZ") and pos >= 0, "Missing PyInstaller Windows executable")
    _, size, offset, length, _, _ = cookie.unpack_from(exe, pos)
    start = pos + cookie.size - size
    index = start + offset
    end = index + length
    require(0 <= start <= index < end <= pos, "Invalid HUD archive directory")
    assets = {}
    while index < end:
        count, at, stored, raw, compressed, _ = entry.unpack_from(exe, index)
        require(entry.size < count <= end - index, "Invalid HUD directory entry")
        name = exe[index + entry.size:index + count].split(b"\0", 1)[0]
        index += count
        if name not in (b"mongrel_hud", b"controller.html"):
            continue
        require(name not in assets and at + stored <= offset and raw <= 8_000_000, "Invalid packaged asset")
        value = exe[start + at:start + at + stored]
        if compressed:
            decoder = zlib.decompressobj()
            value = decoder.decompress(value, raw + 1)
            require(decoder.eof, "Invalid compressed HUD asset")
        require(len(value) == raw, "Truncated HUD asset")
        assets[name] = value
    require(len(assets) == 2, "HUD entry script or controller missing")
    return assets


def verify_hud(data, release):
    root = DOWNLOADS / "mongrel-hud"
    current = version(root, "mongrel_hud.py", "APP_VERSION", "Mongrel HUD")
    require(release["name"] == "Mongrel HUD Windows v" + current, "GitHub release title disagrees")
    require(f"Current version: {current}." in release["body"], "GitHub release notes disagree")
    assets = [a for a in release["assets"] if a["name"] == "MongrelHUD-Windows.zip"]
    require(len(assets) == 1 and assets[0]["size"] == len(data), "Release asset or size disagrees")
    require(assets[0].get("digest") == "sha256:" + hashlib.sha256(data).hexdigest(), "Release digest disagrees")
    with package(data, ["MongrelHUD.exe", "README.md"]) as archive:
        check_text(read_entry(archive, "README.md", 2_000_000), root / "README.md", "HUD README")
        bundled = hud_assets(read_entry(archive, "MongrelHUD.exe", 300_000_000))
    check_text(bundled[b"controller.html"], root / "controller.html", "iPad controller")
    versions = re.findall(rb"(?<![.0-9])\d+\.\d+\.\d+(?![.0-9])", bundled[b"mongrel_hud"])
    require(current.encode() in versions, "Runtime version missing from packaged HUD script")
    return current


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("product", choices=["scout", "hud", "all", "scout-stdin"], default="all", nargs="?")
    product = parser.parse_args().product
    if product == "scout-stdin":
        verify_scout(sys.stdin.buffer.read())
        return
    if product in ("scout", "all"):
        for route in ("/api/downloads/mongrel-scout", "/downloads/mongrel-scout.zip"):
            data, headers = download(SITE + route, 10_000_000)
            current = verify_scout(data)
            require(headers.get("X-Mongrel-Scout-Version") == current, "Scout response version disagrees")
            require(headers.get_filename() == f"MongrelScout-{current}.zip", "Scout filename disagrees")
            print(route, current, hashlib.sha256(data).hexdigest())
    if product in ("hud", "all"):
        release = json.loads(download(RELEASE, 1_000_000)[0])
        data, _ = download(SITE + "/api/downloads/mongrel-hud", 300_000_000)
        print("MongrelHUD-Windows.zip", verify_hud(data, release), hashlib.sha256(data).hexdigest())


if __name__ == "__main__":
    main()
