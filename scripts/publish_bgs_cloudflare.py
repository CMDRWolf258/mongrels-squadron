"""Seed from the last deployed pair, then publish a signed, validated pair to Cloudflare."""
import hashlib
import hmac
import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from validate_bgs_snapshots import validate_pair

ORIGIN = "https://mongrels-squadron.pages.dev"
ENDPOINT = ORIGIN + "/api/internal/bgs-snapshots"
DOMAIN = b"mongrel-bgs-publish-v1\n"
PATHS = ("data/live-bgs.json", "data/live-bgs-boards.json")
MAX_BYTES = 4 * 1024 * 1024


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


opener = urllib.request.build_opener(NoRedirect())


def request(url, body=None, signature=None):
    headers = {"Accept": "application/json", "Cache-Control": "no-cache"}
    if body is not None:
        headers.update({"Content-Type": "application/json", "X-BGS-Signature": signature})
    with opener.open(urllib.request.Request(url, data=body, headers=headers), timeout=30) as response:
        raw = response.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES:
            raise ValueError("BGS response exceeds size limit")
        return json.loads(raw), response.headers.get("X-BGS-Snapshot-Source")


def read_current():
    pair, source = request(ENDPOINT)
    if source not in ("cloudflare-kv", "bundled-fallback"):
        raise ValueError("Cloudflare snapshot route not deployed")
    validate_pair(pair["presence"], pair["boards"])
    return pair, source


def seed():
    # A push-triggered refresh can start before the Pages deploy completes.
    # Fail safely if the route stays unavailable; never seed from stale git
    # files after the storage migration.
    for attempt in range(12):
        try:
            pair, source = read_current()
            break
        except (OSError, ValueError, KeyError):
            if attempt == 11:
                raise RuntimeError("Published BGS snapshot endpoint unavailable") from None
            time.sleep(15)
    for path, name in zip(PATHS, ("presence", "boards")):
        Path(path).write_text(json.dumps(pair[name], ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("Seeded refresh from", source, pair["presence"]["generatedAt"])


def publish():
    secret = os.getenv("BGS_PUBLISH_TOKEN", "").strip()
    if len(secret) < 24:
        raise RuntimeError("BGS publisher credential is not configured")
    pair = dict(zip(("presence", "boards"), (json.loads(Path(p).read_text(encoding="utf-8")) for p in PATHS)))
    validate_pair(pair["presence"], pair["boards"])
    raw = json.dumps(pair, ensure_ascii=False, separators=(",", ":")).encode()
    if len(raw) > MAX_BYTES:
        raise ValueError("BGS snapshot exceeds upload limit")
    sig = "v1=" + hmac.new(secret.encode(), DOMAIN + raw, hashlib.sha256).hexdigest()
    try:
        result, source = request(ENDPOINT, raw, sig)
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"Cloudflare rejected BGS publication: HTTP {exc.code}") from None
    except OSError:
        raise RuntimeError("BGS upload not confirmed; check published data before retrying") from None
    if result.get("ok") is not True or source != "cloudflare-kv":
        raise RuntimeError("BGS upload not confirmed")
    # Verify actual existing consumer URLs, not merely the write receipt.
    for attempt in range(16):
        try:
            live = [request(ORIGIN + "/" + p + "?verify=" + str(int(time.time()))) for p in PATHS]
            if all(source == "cloudflare-kv" and data.get("generatedAt") == pair[name]["generatedAt"]
                   for (data, source), name in zip(live, ("presence", "boards"))):
                print("Verified both live BGS URLs:", pair["presence"]["generatedAt"], pair["boards"]["generatedAt"])
                return
        except (OSError, ValueError, KeyError):
            pass
        time.sleep(10)
    raise RuntimeError("BGS storage write accepted but public URL verification is pending")


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in ("seed", "publish"):
        sys.exit("Usage: publish_bgs_cloudflare.py seed|publish")
    try:
        {"seed": seed, "publish": publish}[sys.argv[1]]()
    except (OSError, ValueError, KeyError, RuntimeError) as exc:
        sys.exit(str(exc))
