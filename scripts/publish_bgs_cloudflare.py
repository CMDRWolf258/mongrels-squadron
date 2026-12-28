"""Seed from the last deployed pair, then publish a signed, validated pair to Cloudflare."""
import hashlib
import hmac
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from datetime import datetime
from validate_bgs_snapshots import validate_pair

ORIGIN = "https://mongrels-squadron.pages.dev"
ENDPOINT = ORIGIN + "/api/internal/bgs-snapshots"
DOMAIN = b"mongrel-bgs-publish-v1\n"
EVIDENCE_ENDPOINT = ORIGIN + "/api/internal/bgs-evidence-capture"
EVIDENCE_DOMAIN = b"mongrel-bgs-evidence-capture-v1\n"
PATHS = ("data/live-bgs.json", "data/live-bgs-boards.json")
MAX_BYTES = 4 * 1024 * 1024


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


opener = urllib.request.build_opener(NoRedirect())


def response_details(headers):
    # Only log bounded, non-secret response metadata; never bodies or credentials.
    source = headers.get("X-BGS-Snapshot-Source", "")
    if source not in ("cloudflare-kv", "bundled-fallback", "unavailable", ""):
        source = "unexpected"
    content_type = headers.get("Content-Type", "").split(";", 1)[0].lower()
    if not re.fullmatch(r"[a-z0-9.+-]+/[a-z0-9.+-]+", content_type):
        content_type = "unknown"
    ray = headers.get("CF-Ray", "")
    if not re.fullmatch(r"[0-9a-fA-F]{8,32}-[A-Z]{3}", ray):
        ray = "none"
    challenge = headers.get("CF-Mitigated", "").lower() == "challenge"
    return (f"source={source or 'missing'} content-type={content_type} "
            f"cf-ray={ray} challenge={challenge}")


def describe_error(exc):
    if isinstance(exc, urllib.error.HTTPError):
        return f"HTTP {exc.code}; {response_details(exc.headers)}"
    if isinstance(exc, urllib.error.URLError):
        reason = exc.reason
        return f"network error ({type(reason).__name__}, errno={getattr(reason, 'errno', None)})"
    if isinstance(exc, json.JSONDecodeError):
        return f"invalid JSON at line {exc.lineno}, column {exc.colno}"
    if isinstance(exc, KeyError):
        return "required snapshot field missing"
    if isinstance(exc, ValueError):
        known = {
            "BGS response exceeds size limit", "Cloudflare snapshot route not deployed",
            "snapshot timestamp lacks timezone", "presence refresh did not succeed",
            "boards refresh did not succeed", "presence incomplete system coverage",
            "boards incomplete system coverage", "presence and board system counts differ",
            "boards were not derived from this presence snapshot", "boards predate presence",
            "snapshot response is not an object", "snapshot pair must contain two objects",
        }
        return str(exc) if str(exc) in known else f"invalid snapshot ({type(exc).__name__})"
    return type(exc).__name__


def request(url, body=None, signature=None):
    headers = {"Accept": "application/json", "Cache-Control": "no-cache",
               "User-Agent": "Mongrel-BGS-Refresh/1.0", "Accept-Encoding": "identity"}
    if body is not None:
        headers.update({"Content-Type": "application/json", "X-BGS-Signature": signature})
    with opener.open(urllib.request.Request(url, data=body, headers=headers), timeout=30) as response:
        print(f"BGS {'POST' if body is not None else 'GET'} {urllib.parse.urlsplit(url).path}: HTTP {response.status}; {response_details(response.headers)}", flush=True)
        raw = response.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES:
            raise ValueError("BGS response exceeds size limit")
        return json.loads(raw), response.headers.get("X-BGS-Snapshot-Source")


def read_current():
    pair, source = request(ENDPOINT)
    if source not in ("cloudflare-kv", "bundled-fallback"):
        raise ValueError("Cloudflare snapshot route not deployed")
    if not isinstance(pair, dict):
        raise ValueError("snapshot response is not an object")
    if not all(isinstance(pair.get(key), dict) for key in ("presence", "boards")):
        raise ValueError("snapshot pair must contain two objects")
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
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
            detail = describe_error(exc)
            print(f"BGS seed attempt {attempt + 1}/12: {detail}", flush=True)
            if attempt == 11:
                raise RuntimeError(f"Published BGS snapshot endpoint unavailable: {detail}") from None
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
        raise RuntimeError(f"Cloudflare rejected BGS publication: {describe_error(exc)}") from None
    except (OSError, ValueError) as exc:
        raise RuntimeError(f"BGS upload not confirmed; check published data before retrying: {describe_error(exc)}") from None
    if not isinstance(result, dict) or result.get("ok") is not True or source != "cloudflare-kv":
        raise RuntimeError("BGS upload not confirmed")
    # Verify actual existing consumer URLs, not merely the write receipt.
    for attempt in range(16):
        try:
            live = [request(ORIGIN + "/" + p + "?verify=" + str(int(time.time()))) for p in PATHS]
            if all(source == "cloudflare-kv" and data.get("generatedAt") == pair[name]["generatedAt"]
                   for (data, source), name in zip(live, ("presence", "boards"))):
                print("Verified both live BGS URLs:", pair["presence"]["generatedAt"], pair["boards"]["generatedAt"])
                return
            print(f"BGS readback attempt {attempt + 1}/16: source or timestamp mismatch", flush=True)
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
            print(f"BGS readback attempt {attempt + 1}/16: {describe_error(exc)}", flush=True)
        time.sleep(10)
    raise RuntimeError("BGS storage write accepted but public URL verification is pending")


def capture_evidence():
    # This is deliberately a separate scheduler step, never a prerequisite
    # for regular refresh. The endpoint verifies the exact current KV pair.
    secret = os.getenv("BGS_PUBLISH_TOKEN", "").strip()
    if len(secret) < 24:
        raise RuntimeError("BGS evidence credential is not configured")
    pair = dict(zip(("presence", "boards"), (json.loads(Path(p).read_text(encoding="utf-8")) for p in PATHS)))
    validate_pair(pair["presence"], pair["boards"])
    raw = json.dumps(pair, ensure_ascii=False, separators=(",", ":")).encode()
    if len(raw) > MAX_BYTES:
        raise ValueError("BGS pair exceeds evidence input limit")
    sig = "v1=" + hmac.new(secret.encode(), EVIDENCE_DOMAIN + raw, hashlib.sha256).hexdigest()
    def clock(value):
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            raise ValueError("Unqualified receipt clock")
        return dt
    for attempt in range(3):
        try:
            result, _ = request(EVIDENCE_ENDPOINT, raw, sig)
            totals = result.get("totals", {})
            counts = ("systems", "admitted", "held", "rejected", "newReports", "repeatedReports")
            if (result.get("ok") is not True or result.get("tickConfirmed") is not False
                    or result.get("calibrationEligible") is not False
                    or not re.fullmatch(r"[a-f0-9]{64}", result.get("captureId", ""))
                    or type(result.get("sequence")) is not int or result["sequence"] <= 0
                    or type(result.get("unchanged")) is not bool
                    or type(result.get("generationConflict")) is not bool or type(result.get("lateCapture")) is not bool
                    or not all(type(totals.get(k)) is int and totals[k] >= 0 for k in counts)
                    or totals["systems"] != pair["presence"]["requestedSystems"]
                    or not 0 <= totals["systems"] - totals["admitted"] - totals["held"] - totals["rejected"] <= totals["repeatedReports"]
                    or totals["newReports"] + totals["repeatedReports"] != totals["systems"] - totals["rejected"]
                    or clock(result["presenceGeneratedAt"]) != clock(pair["presence"]["generatedAt"])
                    or clock(result["boardsGeneratedAt"]) != clock(pair["boards"]["generatedAt"])):
                raise ValueError("Unconfirmed evidence receipt")
            summary = {k: result[k] for k in ("captureId", "sequence", "unchanged", "generationConflict", "lateCapture")}
            summary["totals"] = {k: totals[k] for k in counts}
            print("BGS EVIDENCE RECEIPT:", json.dumps(summary, sort_keys=True), flush=True)
            return
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
            detail = describe_error(exc)
            print(f"BGS evidence attempt {attempt+1}/3: {detail}", flush=True)
            if attempt == 2 or isinstance(exc, urllib.error.HTTPError) and exc.code not in (409, 503):
                raise RuntimeError(f"BGS evidence not confirmed: {detail}") from None
            time.sleep(10)


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in ("seed", "publish", "evidence"):
        sys.exit("Usage: publish_bgs_cloudflare.py seed|publish|evidence")
    try:
        {"seed": seed, "publish": publish, "evidence": capture_evidence}[sys.argv[1]]()
    except (OSError, ValueError, KeyError, RuntimeError) as exc:
        sys.exit(str(exc))
