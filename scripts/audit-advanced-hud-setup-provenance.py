"""Static comparison of exact build 330 with upstream references.

Run on a disposable Linux environment. Bytes are parsed and hashed only:
no installer, wheel, module or extracted DLL is imported or executed.
A match is provenance evidence, never malware clearance.
"""
import argparse
import hashlib
import io
import json
from pathlib import Path
import struct
import urllib.request
from urllib.parse import urlsplit
import zipfile
import zlib

SHA = "cd7e36b52a2e7e86b91a53cd7f042dddd298aa37996a60e6a5b152ec30836f6e"
SIZE = 12817501
COOKIE = b"MEI\014\013\012\013\016"

def sha(data):
    return hashlib.sha256(data).hexdigest()

def archive_entries(data):
    pos = data.rfind(COOKIE)
    if pos < 0 or pos + 88 != len(data):
        raise ValueError("Not the expected PyInstaller archive")
    _, pkg, offset, length, version, _ = struct.unpack_from("!8sIIII64s", data, pos)
    base = pos + 88 - pkg
    stop = base + offset + length
    cursor = base + offset
    if version != 312 or not 0 < base <= cursor < stop <= pos:
        raise ValueError("Invalid CArchive layout")
    rows = {}
    while cursor < stop:
        if cursor + 18 > stop:
            raise ValueError("Truncated entry")
        record_len, off, compressed, expanded, flag, kind = struct.unpack_from("!IIIIBc", data, cursor)
        if not 18 < record_len <= stop - cursor or off + compressed > offset or expanded > 32 * 1024**2 or flag not in (0, 1):
            raise ValueError("Unexpected archive entry metadata")
        name = data[cursor + 18:cursor + record_len].split(b"\0", 1)[0].decode("utf-8").replace("\\", "/")
        if name in rows or not name:
            raise ValueError("Duplicate or empty archive entry")
        rows[name] = (base + off, compressed, expanded, flag, kind)
        cursor += record_len
    if cursor != stop or len(rows) != 1021:
        raise ValueError("Unexpected archive entry count")
    return rows

def read_entry(data, entries, name):
    off, compressed, expanded, flag, _ = entries[name]
    raw = data[off:off + compressed]
    if flag:
        decoder = zlib.decompressobj()
        raw = decoder.decompress(raw, expanded + 1)
        if not decoder.eof or decoder.unused_data or decoder.unconsumed_tail:
            raise ValueError("Invalid compressed member")
    if len(raw) != expanded:
        raise ValueError("Entry size mismatch")
    return raw

def pe_sections(data):
    if len(data) < 64 or data[:2] != b"MZ":
        raise ValueError("Not a PE executable")
    off = struct.unpack_from("<I", data, 60)[0]
    if off + 24 > len(data) or data[off:off+4] != b"PE\0\0":
        raise ValueError("Invalid PE header")
    machine, count = struct.unpack_from("<HH", data, off + 4)
    if machine != 0x8664 or not 0 < count < 32:
        raise ValueError("Unexpected architecture")
    opt_size = struct.unpack_from("<H", data, off + 20)[0]
    start = off + 24 + opt_size
    rows = {}
    for i in range(count):
        p = start + 40 * i
        if p + 40 > len(data):
            raise ValueError("Truncated PE section table")
        name = data[p:p+8].rstrip(b"\0").decode("ascii")
        size, raw = struct.unpack_from("<II", data, p + 16)
        if raw + size > len(data) or name in rows:
            raise ValueError("Invalid PE section")
        rows[name] = data[raw:raw+size]
    return rows

def fetch(url, hosts, limit):
    def trusted(candidate):
        u = urlsplit(candidate)
        return u.scheme == "https" and u.hostname in hosts and not u.username and not u.password and u.port in (None, 443)
    if not trusted(url):
        raise ValueError("Unexpected reference URL")
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mongrel-setup-provenance-review"}), timeout=30) as response:
        if not trusted(response.geturl()):
            raise ValueError("Unexpected reference redirect")
        data = response.read(limit + 1)
    if len(data) > limit:
        raise ValueError("Reference too large")
    return data

def pypi_wheel(package, version, filename):
    info = json.loads(fetch(f"https://pypi.org/pypi/{package}/{version}/json", {"pypi.org"}, 4*1024**2))
    rows = [x for x in info["urls"] if x["filename"] == filename and x["packagetype"] == "bdist_wheel"]
    if len(rows) != 1:
        raise ValueError("Expected exact PyPI wheel unavailable")
    row = rows[0]
    data = fetch(row["url"], {"files.pythonhosted.org"}, 16*1024**2)
    if len(data) != row["size"] or sha(data) != row["digests"]["sha256"]:
        raise ValueError("Reference wheel digest mismatch")
    print(f"Reference wheel {filename} SHA256 {sha(data)}")
    return zipfile.ZipFile(io.BytesIO(data))

def compare(data, entries, wheel, name):
    matches = [p for p in wheel.namelist() if p == name]
    if len(matches) != 1:
        raise ValueError(f"Reference member unavailable: {name}")
    same = read_entry(data, entries, name) == wheel.read(name)
    print(f"{name}: {'MATCH' if same else 'DIFFERS'}")
    return same

def main():
    p = argparse.ArgumentParser()
    p.add_argument("setup", type=Path)
    p.add_argument("--upstream", action="store_true")
    args = p.parse_args()
    data = args.setup.read_bytes()
    if len(data) != SIZE or sha(data) != SHA:
        raise ValueError("Exact build 330 installer hash/size mismatch")
    entries = archive_entries(data)
    print(f"Exact build 330 installer verified; {len(entries)} archive entries. No code executed.")
    if not args.upstream:
        return
    results = []
    with pypi_wheel("pyinstaller", "6.22.3", "pyinstaller-6.22.3-py3-none-win_amd64.whl") as z:
        candidates = [p for p in z.namelist() if p.lower().endswith("/windows-64bit-intel/runw.exe")]
        if len(candidates) != 1:
            raise ValueError("Exact official Windows GUI bootloader unavailable")
        actual, original = pe_sections(data), pe_sections(z.read(candidates[0]))
        for name in (".text", ".data", ".pdata", ".fptable", ".reloc", ".rdata"):
            if name not in actual or name not in original:
                print(f"PyInstaller bootloader {name}: unavailable")
            else:
                same = actual[name] == original[name]
                print(f"PyInstaller bootloader {name}: {'MATCH' if same else 'DIFFERS'}")
                if name == ".text":
                    results.append(same)
        if ".text" not in actual or ".text" not in original:
            raise ValueError("Native code comparison unavailable")
    with pypi_wheel("psutil", "6.1.1", "psutil-6.1.1-cp37-abi3-win_amd64.whl") as z:
        results.append(compare(data, entries, z, "psutil/_psutil_windows.pyd"))
    with pypi_wheel("truststore", "0.10.5", "truststore-0.10.5-py3-none-any.whl") as z:
        names = [n for n in entries if n.startswith("truststore/")]
        if not names:
            raise ValueError("Missing embedded truststore references")
        for name in names:
            results.append(compare(data, entries, z, name))
    ref = fetch("https://www.python.org/ftp/python/3.12.10/python-3.12.10-embed-amd64.zip",
                {"www.python.org", "python.org"}, 32*1024**2)
    print(f"Official python.org embeddable reference (HTTPS; not independently signature-verified) SHA256 {sha(ref)}")
    with zipfile.ZipFile(io.BytesIO(ref)) as z:
        names = [n for n in z.namelist() if n in entries and n.lower().endswith((".dll", ".pyd"))]
        if "python312.dll" not in names:
            raise ValueError("Official Python runtime unavailable")
        for name in names:
            results.append(compare(data, entries, z, name))
        native = sorted(n for n in entries if n.lower().endswith((".dll", ".pyd")) and n not in names and n != "psutil/_psutil_windows.pyd")
        print(f"Additional native members not compared against these references: {len(native)}")
    print(f"Compared {len(results)} selected code/dependency items; matched {sum(results)}. Different packaging or upstream builds can cause differences; investigate all mismatches.")
    if not all(results):
        raise SystemExit("PROVENANCE INCONCLUSIVE: one or more compared items differed.")
    print("Selected upstream provenance checks matched. Not malware clearance; untested components remain.")

if __name__ == "__main__":
    main()
