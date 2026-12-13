"""Development-only Scout comparison client for HUD diagnostics.

No production HUD mutations, persistent settings, reporting, or background polling.
"""
from __future__ import annotations

from datetime import datetime, timezone
import http.client
import json
import re
from urllib.parse import urlsplit

MAX_BODY = 16 * 1024
MAX_PRODUCTION_BODY = 4 * 1024 * 1024
MAX_AGE = 5
MAX_OBSERVATION_SKEW = 5
PRODUCTION_PORT = 43857
TOKEN = re.compile(r"[A-Za-z0-9_-]{43}\Z")


def endpoint_port(endpoint):
    parsed = urlsplit(endpoint)
    if (parsed.scheme != "http" or parsed.hostname != "127.0.0.1"
            or parsed.username is not None or parsed.password is not None
            or parsed.path not in ("", "/") or parsed.query or parsed.fragment):
        raise ValueError("invalid_development_endpoint")
    port = parsed.port
    if port is None or port == PRODUCTION_PORT or port == 43858 or not 1 <= port <= 65535:
        raise ValueError("invalid_development_port")
    if parsed.netloc != f"127.0.0.1:{port}":
        raise ValueError("invalid_development_endpoint")
    return port


def read_json(port, path, limit, token=None):
    # http.client never follows redirects or uses configured HTTP proxies.
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=2)
    try:
        headers = {"Accept": "application/json", "Connection": "close"}
        if token is not None:
            headers["Authorization"] = "Bearer " + token
        connection.request("GET", path, headers=headers)
        response = connection.getresponse()
        if response.status != 200:
            raise ValueError("http_" + str(response.status))
        if response.getheader("Content-Type", "").split(";")[0].strip() != "application/json":
            raise ValueError("invalid_content_type")
        raw = response.read(limit + 1)
        if len(raw) > limit:
            raise ValueError("response_too_large")
        data = json.loads(raw)
        if not isinstance(data, dict):
            raise ValueError("invalid_response")
        return data
    finally:
        connection.close()


def timestamp(value):
    if not isinstance(value, str) or len(value) > 64:
        return None
    try:
        stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return stamp if stamp.tzinfo is not None else None
    except ValueError:
        return None


def mapping(value):
    return value if isinstance(value, dict) else {}


def label(value):
    return value.strip()[:256] if isinstance(value, str) else ""


def count(value):
    return value if type(value) is int and 0 <= value < 2**31 else None


def compare(development, production, now=None):
    now = now or datetime.now(timezone.utc)
    dev, prod = mapping(development), mapping(production)
    result = {"source": "standalone-scout-comparison", "historicalOnly": True,
              "reportingEnabled": False, "status": "unavailable", "fields": {}}
    if (type(dev.get("schemaVersion")) is not int or dev["schemaVersion"] != 1
            or dev.get("source") != "standalone-scout-development"
            or dev.get("historicalOnly") is not True
            or dev.get("liveGalaxyVerified") is not False
            or dev.get("reportingEnabled") is not False):
        result["status"] = "invalid_development_contract"
        return result
    published = timestamp(dev.get("lastPublishedAt"))
    if published is None:
        result["status"] = "no_publication"
        return result
    age = (now - published).total_seconds()
    result["publicationAgeSeconds"] = round(age, 2)
    if age < -2 or age > MAX_AGE:
        result["status"] = "stale_development"
        return result
    if (dev.get("readerStatus") != "observed" or dev.get("recovering") is not False
            or dev.get("shutdownObserved") is not False):
        result["status"] = "development_not_ready"
        return result
    if not label(prod.get("sessionId")) or not label(prod.get("commander")):
        result["status"] = "production_unavailable"
        return result
    if not label(dev.get("commander")) or label(dev["commander"]).casefold() != label(prod["commander"]).casefold():
        result["status"] = "commander_not_matched"
        return result
    dev_time = timestamp(dev.get("observedAt"))
    prod_time = timestamp(prod.get("updatedAt"))
    if dev_time is None or prod_time is None or abs((dev_time-prod_time).total_seconds()) > MAX_OBSERVATION_SKEW:
        result["status"] = "observation_times_not_aligned"
        return result
    # Matching timestamps are not evidence of live play. Historical comparisons only.
    dev_ship, prod_ship = mapping(dev.get("ship")), mapping(prod.get("ship"))
    prod_cargo = mapping(prod.get("cargo"))
    cargo_stamp = timestamp(prod_cargo.get("updatedAt"))
    # Cargo evidence has its own timestamp; old cargo is not comparable.
    cargo_aligned = cargo_stamp is not None and abs((dev_time-cargo_stamp).total_seconds()) <= MAX_OBSERVATION_SKEW
    pairs = {
        "system": (label(dev.get("system")), label(mapping(prod.get("system")).get("name"))),
        "shipName": (label(dev_ship.get("name")), label(prod_ship.get("name"))),
        "shipType": (label(dev_ship.get("type")), label(prod_ship.get("type"))),
        "cargoCapacity": (count(dev_ship.get("cargoCapacity")), count(prod_ship.get("cargoCapacity"))),
        # The initial production zero is not evidence of an observed cargo hold.
        "cargoCount": (count(dev.get("cargoCount")),
                       count(prod_cargo.get("used")) if cargo_aligned else None),
    }
    for key, (a, b) in pairs.items():
        if a is None or b is None or a == "" or b == "":
            state = "unknown"
        elif (a.casefold() == b.casefold()) if isinstance(a, str) and isinstance(b, str) else a == b:
            state = "match"
        else:
            state = "difference"
        result["fields"][key] = {"standalone": a, "production": b, "status": state}
    result["status"] = "compared_historical"
    return result


def fetch_comparison(endpoint, token):
    try:
        port = endpoint_port(endpoint)
        if not isinstance(token, str) or not TOKEN.fullmatch(token):
            raise ValueError("invalid_session_token")
        development = read_json(port, "/dev/v1/state", MAX_BODY, token)
        production = read_json(PRODUCTION_PORT, "/v1/state", MAX_PRODUCTION_BODY)
        return compare(development, production)
    except (OSError, ValueError, http.client.HTTPException, RecursionError):
        return {"source": "standalone-scout-comparison", "historicalOnly": True,
                "reportingEnabled": False, "status": "connection_or_contract_error", "fields": {}}


def main():
    import argparse
    from getpass import getpass
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("endpoint", help="Development bridge loopback URL")
    args = parser.parse_args()
    token = getpass("Development session token: ")
    result = fetch_comparison(args.endpoint, token)
    print(json.dumps(result, indent=2, ensure_ascii=True))
    return 0 if result["status"] == "compared_historical" else 1


if __name__ == "__main__":
    raise SystemExit(main())
