#!/usr/bin/env python3
"""Enrich Mongrel BGS data with complete faction boards from EliteHub Vault / EDDN.

The existing update_bgs.py remains the authoritative Mongrel-presence updater. This
script independently resolves the Mongrel faction's current system UUIDs, then fetches
all faction-state rows for each active Mongrel system and writes them to a separate
snapshot. Keeping board data separate means a temporary board-enrichment failure can
preserve the last known full board without interfering with presence discovery.
"""
from __future__ import annotations

import json
import re
import math
import os
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
LIVE_PATH = ROOT / "data" / "live-bgs.json"
BOARD_PATH = ROOT / "data" / "live-bgs-boards.json"
FACTION_NAME = "Regiment of Imperial Mongrels"
API_URL = "https://vault.elitehub.eu/graphql"
USER_AGENT = "MongrelsSquadronSite-BGS-Boards/1.1 (+Cloudflare Pages)"
API_KEY = os.getenv("ELITEHUB_VAULT_API_KEY", "").strip()
PRESENCE_PAGE_SIZE = 40
CONFLICT_PAGE_SIZE = 50
BOARD_BATCH_SIZE = 8
MAX_FACTIONS_PER_SYSTEM = 12
BOARD_REQUEST_PAUSE_SECONDS = 1.5
RATE_LIMIT_BACKOFF_SECONDS = (20, 40, 60)


class VaultGraphQLError(RuntimeError):
    """GraphQL errors distinct from HTTP/rate-limit/network failures."""


class VaultRateLimitError(RuntimeError):
    """Raised only after Vault 429 retry/backoff has been exhausted."""


def load_json(path: Path, default: Any) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def iso(dt: datetime) -> str:
    return dt.replace(microsecond=0).isoformat().replace("+00:00", "Z")


def norm(value: Any) -> str:
    return str(value or "").strip().casefold()


def number(value: Any) -> float | None:
    try:
        n = float(value)
    except (TypeError, ValueError):
        return None
    if 0 <= n <= 1:
        n *= 100
    return round(n, 2)


def states(value: Any) -> list[str]:
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    if isinstance(value, str):
        text = value.strip()
        if not text or text.lower() == "none":
            return []
        # Be tolerant of legacy stringified arrays from older snapshots.
        if text.startswith("[") and text.endswith("]"):
            try:
                parsed = json.loads(text.replace("'", '"'))
                if isinstance(parsed, list):
                    return [str(item).strip() for item in parsed if str(item).strip()]
            except Exception:
                pass
        return [part.strip() for part in text.split(",") if part.strip()]
    return []


def parse_time(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    text = value.strip().replace("Z", "+00:00")
    try:
        dt = datetime.fromisoformat(text)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def newest_time(values: list[Any]) -> str | None:
    candidates: list[tuple[datetime, str]] = []
    for value in values:
        dt = parse_time(value)
        if dt:
            candidates.append((dt, str(value)))
    return max(candidates, key=lambda item: item[0])[1] if candidates else None


def refresh_statistics(previous_systems: dict, current_systems: dict, now: datetime) -> dict:
    """Legacy materialized revision diagnostics, not observation or tick times."""
    previous = {norm(name): board for name, board in previous_systems.items()
                if isinstance(board, dict)}
    stats = dict(systems=0, new_systems=0, newer_source_systems=0,
                 changed_faction_systems=0, unchanged_faction_systems=0,
                 old_source_systems=0, unknown_source_systems=0,
                 stale_or_failed_boards=0, conflict_stale_systems=0)
    def rows(board):
        return {norm(row.get("name")): row for row in board.get("factions", [])
                if isinstance(row, dict) and row.get("name")}
    def values(factions):
        return {name: (row.get("influence"), *(tuple(sorted(norm(s) for s in states(row.get(key))))
                        for key in ("activeStates", "pendingStates", "recoveringStates")))
                for name, row in factions.items()}
    for name, board in current_systems.items():
        stats["systems"] += 1
        if not board.get("ok") or board.get("stale"):
            stats["stale_or_failed_boards"] += 1
            continue
        if board.get("conflictStale") or board.get("systemConflictsStale"):
            stats["conflict_stale_systems"] += 1
        current = rows(board)
        old_board = previous.get(norm(name))
        old = rows(old_board) if old_board else {}
        if not old:
            stats["new_systems"] += 1
        else:
            if values(current) != values(old):
                stats["changed_faction_systems"] += 1
            else:
                stats["unchanged_faction_systems"] += 1
        newer = False
        old_source = False
        unknown = not current
        for faction, row in current.items():
            stamp = parse_time(row.get("updatedAt"))
            if not stamp or stamp > now:
                unknown = True
                continue
            if (now - stamp).total_seconds() > 86400:
                old_source = True
            before = parse_time(old.get(faction, {}).get("updatedAt"))
            if before and stamp > before:
                newer = True
        stats["newer_source_systems"] += int(newer)
        stats["old_source_systems"] += int(old_source)
        stats["unknown_source_systems"] += int(unknown)
    return stats


def retry_after_seconds(exc: urllib.error.HTTPError, fallback: int) -> int:
    raw = exc.headers.get("Retry-After") if exc.headers else None
    try:
        parsed = int(str(raw).strip()) if raw is not None else 0
    except (TypeError, ValueError):
        parsed = 0
    return max(fallback, parsed)


def gql(query: str, variables: dict[str, Any] | None = None, timeout: int = 25) -> dict[str, Any]:
    body = json.dumps({"query": query, "variables": variables or {}}).encode("utf-8")
    headers = {
        "User-Agent": USER_AGENT,
        "Accept": "application/json",
        "Content-Type": "application/json",
    }
    if API_KEY:
        headers["X-API-Key"] = API_KEY

    for attempt in range(len(RATE_LIMIT_BACKOFF_SECONDS) + 1):
        request = urllib.request.Request(API_URL, data=body, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                payload = json.loads(response.read().decode("utf-8"))
            if payload.get("errors"):
                message = "; ".join(str(item.get("message", item)) for item in payload["errors"])
                raise VaultGraphQLError(f"GraphQL error: {message}")
            return payload.get("data") or {}
        except urllib.error.HTTPError as exc:
            detail = ""
            try:
                error_body = exc.read(8192).decode("utf-8")
                detail = error_body[:500]
                if exc.code == 400:
                    try:
                        errors = json.loads(error_body).get("errors") or []
                        messages = "; ".join(str(item.get("message", "")) for item in errors if isinstance(item, dict))
                    except (ValueError, AttributeError, TypeError):
                        messages = ""
                    if messages:
                        graphql_error = VaultGraphQLError(messages)
                        if metadata_schema_error(graphql_error):
                            raise graphql_error from exc
            except VaultGraphQLError:
                raise
            except Exception:
                pass
            if exc.code == 429:
                if attempt < len(RATE_LIMIT_BACKOFF_SECONDS):
                    delay = retry_after_seconds(exc, RATE_LIMIT_BACKOFF_SECONDS[attempt])
                    print(
                        f"VAULT RATE LIMIT: waiting {delay}s before retry {attempt + 2}/{len(RATE_LIMIT_BACKOFF_SECONDS) + 1}",
                        flush=True,
                    )
                    time.sleep(delay)
                    continue
                raise VaultRateLimitError(f"Vault HTTP 429 after retries: {detail or exc.reason}") from exc
            raise RuntimeError(f"Vault HTTP {exc.code}: {detail or exc.reason}") from exc

    raise RuntimeError("Vault request retry loop exited unexpectedly")


FACTION_ID_QUERY = r"""
query MongrelFactionId($name: String!) {
  factionByName(name: $name) { id name }
}
"""

MONGREL_STATES_QUERY = r"""
query MongrelSystemIds($factionId: UUID!, $first: Int!, $after: Cursor) {
  factionStates(
    condition: { factionId: $factionId }
    orderBy: UPDATED_AT_DESC
    first: $first
    after: $after
  ) {
    edges {
      cursor
      node {
        influence
        activeStates
        pendingStates
        recoveringStates
        updatedAt
        system { id name }
      }
    }
    pageInfo { hasNextPage endCursor }
  }
}
"""


MONGREL_CONFLICTS_QUERY = r"""
query MongrelConflicts($factionId: UUID!, $first: Int!, $after: Cursor) {
  factionConflicts(condition: { factionId: $factionId }, first: $first, after: $after) {
    edges {
      cursor
      node {
        id
        type
        status
        factionWonDays
        opponentWonDays
        factionStake
        opponentStake
        updatedAt
        faction { id name }
        opponentFaction { id name }
        system { id name }
      }
    }
    pageInfo { hasNextPage endCursor }
  }
}
"""

MONGREL_OPPONENT_CONFLICTS_QUERY = r"""
query MongrelOpponentConflicts($factionId: UUID!, $first: Int!, $after: Cursor) {
  factionConflicts(condition: { opponentFactionId: $factionId }, first: $first, after: $after) {
    edges {
      cursor
      node {
        id
        type
        status
        factionWonDays
        opponentWonDays
        factionStake
        opponentStake
        updatedAt
        faction { id name }
        opponentFaction { id name }
        system { id name }
      }
    }
    pageInfo { hasNextPage endCursor }
  }
}
"""

FACTION_CONFLICTS_BY_NAME_QUERY = r"""
query ActiveFactionConflicts($name: String!, $first: Int!) {
  factionByName(name: $name) {
    id
    name
    factionConflicts(first: $first) {
      edges {
        node {
          id
          type
          status
          factionWonDays
          opponentWonDays
          factionStake
          opponentStake
          updatedAt
          faction { id name }
          opponentFaction { id name }
          system { id name }
        }
      }
    }
  }
}
"""



def fetch_faction_id() -> str:
    data = gql(FACTION_ID_QUERY, {"name": FACTION_NAME})
    faction = data.get("factionByName")
    if not isinstance(faction, dict) or not faction.get("id"):
        raise RuntimeError(f"{FACTION_NAME} was not returned by Vault")
    return str(faction["id"])


def fetch_mongrel_states(faction_id: str) -> dict[str, dict[str, Any]]:
    rows: dict[str, dict[str, Any]] = {}
    after: str | None = None
    page = 1
    while True:
        data = gql(
            MONGREL_STATES_QUERY,
            {"factionId": faction_id, "first": PRESENCE_PAGE_SIZE, "after": after},
        )
        connection = data.get("factionStates") or {}
        edges = connection.get("edges") if isinstance(connection, dict) else []
        batch = 0
        for edge in edges or []:
            node = edge.get("node") if isinstance(edge, dict) else None
            system = node.get("system") if isinstance(node, dict) else None
            if not isinstance(system, dict) or not system.get("id") or not system.get("name"):
                continue
            rows[norm(system["name"])] = {
                "systemId": str(system["id"]),
                "name": str(system["name"]),
                "mongrelInfluence": number(node.get("influence")),
                "mongrelActiveStates": states(node.get("activeStates")),
                "mongrelPendingStates": states(node.get("pendingStates")),
                "mongrelRecoveringStates": states(node.get("recoveringStates")),
                "mongrelUpdatedAt": node.get("updatedAt"),
            }
            batch += 1
        print(f"MONGREL PAGE {page}: {batch} systems (total {len(rows)})", flush=True)
        info = connection.get("pageInfo") if isinstance(connection, dict) else {}
        if not isinstance(info, dict) or not info.get("hasNextPage"):
            break
        next_cursor = info.get("endCursor")
        if not next_cursor or next_cursor == after:
            raise RuntimeError("Vault Mongrel-state pagination returned no usable next cursor")
        after = str(next_cursor)
        page += 1
        if page > 100:
            raise RuntimeError("Vault Mongrel-state pagination exceeded 100 pages")
    return rows


def fetch_conflict_side(
    query: str,
    faction_id: str,
    mongrel_is_opponent: bool,
) -> dict[str, dict[str, Any]]:
    rows: dict[str, dict[str, Any]] = {}
    after: str | None = None
    page = 1
    while True:
        data = gql(
            query,
            {"factionId": faction_id, "first": CONFLICT_PAGE_SIZE, "after": after},
        )
        connection = data.get("factionConflicts") or {}
        edges = connection.get("edges") if isinstance(connection, dict) else []
        batch = 0
        for edge in edges or []:
            node = edge.get("node") if isinstance(edge, dict) else None
            system = node.get("system") if isinstance(node, dict) else None
            faction = node.get("faction") if isinstance(node, dict) else None
            opponent = node.get("opponentFaction") if isinstance(node, dict) else None
            if not isinstance(system, dict) or not system.get("name"):
                continue
            faction_won = node.get("factionWonDays")
            opponent_won = node.get("opponentWonDays")
            try:
                faction_won = int(faction_won)
                opponent_won = int(opponent_won)
            except (TypeError, ValueError):
                continue

            if mongrel_is_opponent:
                mongrel_won = opponent_won
                other_won = faction_won
                other_name = str(faction.get("name") or "") if isinstance(faction, dict) else ""
                mongrel_stake = str(node.get("opponentStake") or "")
                other_stake = str(node.get("factionStake") or "")
            else:
                mongrel_won = faction_won
                other_won = opponent_won
                other_name = str(opponent.get("name") or "") if isinstance(opponent, dict) else ""
                mongrel_stake = str(node.get("factionStake") or "")
                other_stake = str(node.get("opponentStake") or "")

            rows[norm(system["name"])] = {
                "id": str(node.get("id") or ""),
                "type": str(node.get("type") or ""),
                "status": str(node.get("status") or ""),
                "factionWonDays": max(0, mongrel_won),
                "opponentWonDays": max(0, other_won),
                "opponentFaction": other_name,
                "factionStake": mongrel_stake,
                "opponentStake": other_stake,
                "updatedAt": node.get("updatedAt"),
                "source": "EliteHub Vault / EDDN",
            }
            batch += 1

        side = "OPPONENT" if mongrel_is_opponent else "FACTION"
        print(f"CONFLICT {side} PAGE {page}: {batch} records (total {len(rows)})", flush=True)
        info = connection.get("pageInfo") if isinstance(connection, dict) else {}
        if not isinstance(info, dict) or not info.get("hasNextPage"):
            break
        next_cursor = info.get("endCursor")
        if not next_cursor or next_cursor == after:
            raise RuntimeError(f"Vault conflict {side.lower()} pagination returned no usable next cursor")
        after = str(next_cursor)
        page += 1
        if page > 100:
            raise RuntimeError(f"Vault conflict {side.lower()} pagination exceeded 100 pages")
    return rows


def fetch_mongrel_conflicts(faction_id: str) -> dict[str, dict[str, Any]]:
    """Return current conflict scores from the Mongrels' point of view."""
    rows = fetch_conflict_side(MONGREL_CONFLICTS_QUERY, faction_id, False)
    reverse = fetch_conflict_side(MONGREL_OPPONENT_CONFLICTS_QUERY, faction_id, True)
    for key, value in reverse.items():
        current = rows.get(key)
        if not current or compare_conflict_time(value.get("updatedAt"), current.get("updatedAt")) >= 0:
            rows[key] = value
    return rows


def conflict_state_name(value: Any) -> str:
    text = norm(value).replace("_", " ")
    if text in {"civilwar", "civil war"}:
        return "Civil War"
    if text == "war":
        return "War"
    if text == "election":
        return "Election"
    return ""


def board_active_conflict_factions(board: dict[str, Any]) -> list[str]:
    names: list[str] = []
    seen: set[str] = set()
    for row in board.get("factions") or []:
        if not isinstance(row, dict):
            continue
        if not any(conflict_state_name(state) for state in (row.get("activeStates") or [])):
            continue
        name = str(row.get("name") or "").strip()
        key = norm(name)
        if name and key not in seen:
            seen.add(key)
            names.append(name)
    return names


def fetch_tracked_system_conflicts(boards: dict[str, dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    """Fetch score records for active conflicts in tracked Mongrel systems, regardless of participants."""
    wanted_by_faction: dict[str, set[str]] = {}
    display_names: dict[str, str] = {}
    for system_key, board in boards.items():
        if not isinstance(board, dict) or not board.get("ok"):
            continue
        for faction_name in board_active_conflict_factions(board):
            faction_key = norm(faction_name)
            display_names[faction_key] = faction_name
            wanted_by_faction.setdefault(faction_key, set()).add(system_key)

    output: dict[str, dict[str, dict[str, Any]]] = {}
    for faction_key, system_keys in wanted_by_faction.items():
        faction_name = display_names[faction_key]
        data = gql(FACTION_CONFLICTS_BY_NAME_QUERY, {"name": faction_name, "first": 100})
        faction = data.get("factionByName") or {}
        connection = faction.get("factionConflicts") if isinstance(faction, dict) else {}
        edges = connection.get("edges") if isinstance(connection, dict) else []
        for edge in edges or []:
            node = edge.get("node") if isinstance(edge, dict) else None
            system = node.get("system") if isinstance(node, dict) else None
            one = node.get("faction") if isinstance(node, dict) else None
            two = node.get("opponentFaction") if isinstance(node, dict) else None
            if not isinstance(system, dict):
                continue
            system_key = norm(system.get("name"))
            if system_key not in system_keys:
                continue
            one_name = str(one.get("name") or faction_name) if isinstance(one, dict) else faction_name
            two_name = str(two.get("name") or "") if isinstance(two, dict) else ""
            if not one_name or not two_name:
                continue
            try:
                one_won = max(0, int(node.get("factionWonDays")))
                two_won = max(0, int(node.get("opponentWonDays")))
            except (TypeError, ValueError):
                continue
            record = {
                "id": str(node.get("id") or ""),
                "type": str(node.get("type") or ""),
                "status": str(node.get("status") or ""),
                "faction": one_name,
                "factionWonDays": one_won,
                "opponentFaction": two_name,
                "opponentWonDays": two_won,
                "factionStake": str(node.get("factionStake") or ""),
                "opponentStake": str(node.get("opponentStake") or ""),
                "updatedAt": node.get("updatedAt"),
                "source": "EliteHub Vault / EDDN",
            }
            pair_key = "::".join(sorted((norm(one_name), norm(two_name))))
            current = output.setdefault(system_key, {}).get(pair_key)
            if not current or compare_conflict_time(record.get("updatedAt"), current.get("updatedAt")) >= 0:
                output[system_key][pair_key] = record
        time.sleep(BOARD_REQUEST_PAUSE_SECONDS)

    return {key: list(records.values()) for key, records in output.items()}


def compare_conflict_time(left: Any, right: Any) -> int:
    left_dt = parse_time(left)
    right_dt = parse_time(right)
    if left_dt and right_dt:
        return (left_dt > right_dt) - (left_dt < right_dt)
    if left_dt:
        return 1
    if right_dt:
        return -1
    return 0


def build_board_query(batch: list[dict[str, Any]], metadata: bool | str = True) -> tuple[str, dict[str, str]]:
    declarations: list[str] = []
    selections: list[str] = []
    variables: dict[str, str] = {}
    for index, item in enumerate(batch):
        var = f"s{index}"
        alias = f"b{index}"
        declarations.append(f"${var}: UUID!")
        variables[var] = str(item["systemId"])
        selections.append(
            f"""{alias}: factionStates(condition: {{ systemId: ${var} }}, first: {MAX_FACTIONS_PER_SYSTEM}) {{
              nodes {{
                influence
                activeStates
                pendingStates
                recoveringStates
                updatedAt
                faction {{ name }}
                {"system { id name systemAddress factionsObservedAt }" if metadata is True else "system { id name systemAddress }" if metadata == "identity" else ""}
              }}
              {"totalCount pageInfo { hasNextPage }" if metadata else ""}
            }}"""
        )
    query = "query MongrelFullBoards(" + ", ".join(declarations) + ") {\n" + "\n".join(selections) + "\n}"
    return query, variables


def normalize_board_node(node: dict[str, Any]) -> dict[str, Any] | None:
    faction = node.get("faction")
    name = faction.get("name") if isinstance(faction, dict) else None
    influence = number(node.get("influence"))
    if not name or influence is None:
        return None
    active = states(node.get("activeStates"))
    pending = states(node.get("pendingStates"))
    recovering = states(node.get("recoveringStates"))
    return {
        "name": str(name),
        "influence": influence,
        "state": ", ".join(active) if active else "None",
        "activeStates": active,
        "pendingStates": pending,
        "recoveringStates": recovering,
        "updatedAt": node.get("updatedAt"),
        "source": "EliteHub Vault / EDDN",
    }


# One capability decision per refresh. A schema validation failure of one
# of the added fields may use the existing query; HTTP/auth/rate limits and
# other GraphQL failures keep the normal adaptive failure handling.
BOARD_METADATA_MODE = "probe"


def rejected_metadata_fields(exc: VaultGraphQLError) -> list[str]:
    # Log only a fixed whitelist, never the provider's full error body.
    fields = re.findall(r'(?:Cannot query field|Unknown field)\s+["\'](systemAddress|factionsObservedAt|totalCount|pageInfo|hasNextPage|system)["\']', str(exc), re.I)
    return sorted(set(fields))


def metadata_schema_error(exc: VaultGraphQLError) -> bool:
    return bool(rejected_metadata_fields(exc))


def schema_hint_mode(live: dict) -> str:
    path = os.getenv("BGS_VAULT_CAPABILITY_FILE")
    if not path:
        return "probe"
    try:
        hint = json.loads(Path(path).read_text(encoding="utf-8"))
        if live.get("syncOk") is not True or hint.get("contract") != "vault-board-schema-v1" or hint.get("presenceGeneratedAt") != live.get("generatedAt"):
            return "probe"
        keys = ("totalCount", "pageInfo.hasNextPage", "system.id", "system.name", "system.systemAddress", "system.factionsObservedAt")
        available = hint.get("available", {})
        if set(available) != set(keys) or any(type(available[k]) is not bool for k in keys):
            return "probe"
        complete = available[keys[0]] and available[keys[1]]
        identity = complete and all(available[k] for k in keys[2:5])
        mode = "enhanced" if all(available.values()) else "identity" if identity else "connection" if complete else "legacy"
        print("VAULT BOARD SCHEMA MODE: " + mode + "; unsupported: " + ", ".join(k for k in keys if not available[k]), flush=True)
        return mode
    except (OSError, ValueError, TypeError, AttributeError):
        return "probe"


def explicit_observation_clock(value: Any) -> bool:
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,6})?(?:Z|[+-][0-9]{2}:[0-9]{2})", value) or value.endswith("-00:00"):
        return False
    if not value.endswith("Z") and (int(value[-2:]) >= 60 or int(value[-5:-3]) > 14 or (int(value[-5:-3]) == 14 and int(value[-2:]) != 0)):
        return False
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return 1970 <= dt.year <= 9998 and dt.utcoffset() is not None and abs(dt.utcoffset().total_seconds()) <= 14 * 3600
    except ValueError:
        return False


def exact_address(value: Any) -> bool:
    # PostGraphile BigInt is expected as text. Do not repair a potentially
    # rounded numeric address received through an unqualified API scalar.
    return isinstance(value, str) and bool(re.fullmatch(r"[1-9][0-9]{0,19}", value)) and int(value) <= 18446744073709551615


def board_observation_metadata(item: dict, connection: Any, nodes: list, factions: list, enabled: bool | str) -> dict:
    proof = {"contract": "vault-board-v1", "status": "held", "connectionComplete": False,
             "nodeCount": len(nodes), "totalCount": None, "reason": "schema-unavailable"}
    out = {"observationEvidence": proof, "systemAddress": None, "factionsObservedAt": None}
    if not enabled:
        return out
    if not isinstance(connection, dict):
        proof["reason"] = "connection-missing"
        return out
    total = connection.get("totalCount")
    page = connection.get("pageInfo")
    proof["totalCount"] = total if type(total) is int else None
    if type(total) is not int or total != len(nodes) or not isinstance(page, dict) or page.get("hasNextPage") is not False:
        proof["reason"] = "connection-incomplete"
        return out
    proof["connectionComplete"] = True
    if not nodes or len(factions) != len(nodes) or len({norm(f["name"]) for f in factions}) != len(nodes) or any(not math.isfinite(f["influence"]) or not 0 <= f["influence"] <= 100 for f in factions):
        proof["reason"] = "invalid-faction-projection"
        return out
    if enabled == "connection":
        proof["reason"] = "schema-partial"
        return out
    expected_id = str(item.get("systemId", "")).lower()
    if not re.fullmatch(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", expected_id):
        proof["reason"] = "invalid-provider-identity"
        return out
    metadata = [node.get("system") if isinstance(node, dict) else None for node in nodes]
    if any(not isinstance(m, dict) or str(m.get("id", "")).lower() != expected_id or norm(m.get("name")) != norm(item.get("name")) for m in metadata):
        proof["reason"] = "system-metadata-mismatch"
        return out
    address, clock = metadata[0].get("systemAddress"), metadata[0].get("factionsObservedAt")
    if any(m.get("systemAddress") != address or m.get("factionsObservedAt") != clock for m in metadata):
        proof["reason"] = "mixed-system-observation-metadata"
        return out
    if not exact_address(address):
        proof["reason"] = "address-not-exact"
        return out
    if enabled == "identity":
        # Exact same-query identity, NOT an observation time. Keep the strict
        # top-level address/clock fields null so older consumers cannot promote it.
        out["identityEvidence"] = {"contract": "vault-board-identity-v1", "status": "verified",
            "systemId": expected_id, "name": item["name"], "systemAddress": address, "nodeCount": len(nodes)}
        proof["reason"] = "observation-clock-unqualified"
        return out
    if not explicit_observation_clock(clock):
        proof["reason"] = "observation-clock-unqualified"
        return out
    proof.update(status="qualified", reason=None)
    out.update(systemAddress=address, factionsObservedAt=clock)
    return out


def fetch_board_batch(batch: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    global BOARD_METADATA_MODE
    enhanced = BOARD_METADATA_MODE if BOARD_METADATA_MODE in ("identity", "connection") else BOARD_METADATA_MODE != "legacy"
    query, variables = build_board_query(batch, enhanced)
    try:
        data = gql(query, variables)
    except VaultGraphQLError as exc:
        if not enhanced or not metadata_schema_error(exc):
            raise
        BOARD_METADATA_MODE = "legacy"
        enhanced = False
        print("VAULT BOARD CONTRACT: added metadata unsupported (" + ", ".join(rejected_metadata_fields(exc)) + "); using legacy boards for this refresh", flush=True)
        query, variables = build_board_query(batch, False)
        data = gql(query, variables)
    else:
        if enhanced is True:
            BOARD_METADATA_MODE = "enhanced"
    output: dict[str, dict[str, Any]] = {}
    for index, item in enumerate(batch):
        alias = f"b{index}"
        connection = data.get(alias)
        raw_nodes = connection.get("nodes") if isinstance(connection, dict) else []
        nodes = raw_nodes if isinstance(raw_nodes, list) else []
        factions = [entry for entry in (normalize_board_node(node) for node in nodes if isinstance(node, dict)) if entry]
        factions.sort(key=lambda row: (0 if norm(row["name"]) == norm(FACTION_NAME) else 1, row["name"].casefold()))
        output[norm(item["name"])] = {
            "name": item["name"],
            "systemId": item["systemId"],
            "updatedAt": newest_time([row.get("updatedAt") for row in factions]) or item.get("mongrelUpdatedAt"),
            "factionCount": len(factions),
            "factions": factions,
            "ok": bool(factions),
            **board_observation_metadata(item, connection, nodes, factions, enhanced),
        }
    return output


def fetch_boards_adaptive(
    batch: list[dict[str, Any]],
    output: dict[str, dict[str, Any]],
    errors: list[dict[str, str]],
) -> None:
    if not batch:
        return
    try:
        output.update(fetch_board_batch(batch))
        print(f"BOARD BATCH: {len(batch)} systems", flush=True)
        time.sleep(BOARD_REQUEST_PAUSE_SECONDS)
    except VaultRateLimitError as exc:
        # Splitting a batch cannot cure an exhausted request-window limit; preserve
        # prior rows and allow the next scheduled cycle to fill any remaining gap.
        for item in batch:
            name = str(item.get("name") or "unknown")
            errors.append({"name": name, "error": str(exc)[:500]})
        print(f"BOARD RATE-LIMIT ERR: {len(batch)} systems deferred after retries", flush=True)
    except Exception as exc:
        if len(batch) == 1:
            name = str(batch[0].get("name") or "unknown")
            errors.append({"name": name, "error": str(exc)[:500]})
            print(f"BOARD ERR {name}: {exc}", flush=True)
            return
        middle = len(batch) // 2
        print(f"BOARD BATCH RETRY: splitting {len(batch)} after {exc}", flush=True)
        fetch_boards_adaptive(batch[:middle], output, errors)
        fetch_boards_adaptive(batch[middle:], output, errors)


def write_failure(existing: dict[str, Any], error: str, live_generated_at: str | None) -> int:
    now_iso = iso(utc_now())
    output = dict(existing) if isinstance(existing, dict) else {}
    output.update({
        "generatedAt": now_iso,
        "source": "EliteHub Vault / EDDN",
        "faction": FACTION_NAME,
        "sourcePresenceGeneratedAt": live_generated_at,
        "syncOk": False,
        "errors": [{"name": "vault", "error": error[:500]}],
    })
    output.setdefault("systems", {})
    BOARD_PATH.write_text(json.dumps(output, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return 0


def main() -> int:
    global BOARD_METADATA_MODE
    live = load_json(LIVE_PATH, {"systems": []})
    BOARD_METADATA_MODE = schema_hint_mode(live)
    existing = load_json(BOARD_PATH, {"systems": {}})
    active_rows = [
        row for row in (live.get("systems") or [])
        if isinstance(row, dict) and row.get("name") and row.get("present") is not False and not row.get("formerPresence")
    ]
    active_names = {norm(row["name"]): str(row["name"]) for row in active_rows}
    print(f"Preparing full boards for {len(active_names)} active Mongrel systems...", flush=True)

    try:
        faction_id = fetch_faction_id()
        mongrel_states = fetch_mongrel_states(faction_id)
    except Exception as exc:
        print(f"BOARD DISCOVERY ERR: {exc}", flush=True)
        return write_failure(existing, str(exc), live.get("generatedAt"))

    conflict_rows: dict[str, dict[str, Any]] = {}
    conflict_sync_ok = True
    conflict_error = ""
    try:
        conflict_rows = fetch_mongrel_conflicts(faction_id)
    except Exception as exc:
        conflict_sync_ok = False
        conflict_error = str(exc)
        print(f"CONFLICT SCORE ERR: {exc}", flush=True)

    targets: list[dict[str, Any]] = []
    discovery_errors: list[dict[str, str]] = []
    for key, display_name in active_names.items():
        state = mongrel_states.get(key)
        if not state:
            discovery_errors.append({"name": display_name, "error": "No current Mongrel faction-state row returned by Vault"})
            continue
        targets.append(state)

    fetched: dict[str, dict[str, Any]] = {}
    errors = list(discovery_errors)
    for start in range(0, len(targets), BOARD_BATCH_SIZE):
        fetch_boards_adaptive(targets[start:start + BOARD_BATCH_SIZE], fetched, errors)

    system_conflict_rows: dict[str, list[dict[str, Any]]] = {}
    system_conflict_sync_ok = True
    system_conflict_error = ""
    try:
        system_conflict_rows = fetch_tracked_system_conflicts(fetched)
    except Exception as exc:
        system_conflict_sync_ok = False
        system_conflict_error = str(exc)
        print(f"SYSTEM CONFLICT SCORE ERR: {exc}", flush=True)

    now_iso = iso(utc_now())
    previous_systems = existing.get("systems") if isinstance(existing, dict) else {}
    if not isinstance(previous_systems, dict):
        previous_systems = {}

    merged: dict[str, dict[str, Any]] = {}
    successful = 0
    for key, display_name in active_names.items():
        board = fetched.get(key)
        if board and board.get("ok"):
            board["fetchedAt"] = now_iso
            board["lastAttemptAt"] = now_iso
            board["stale"] = False
            if conflict_sync_ok:
                board["conflict"] = conflict_rows.get(key)
                board["conflictStale"] = False
            else:
                previous = previous_systems.get(display_name)
                if not previous:
                    previous = next((value for name, value in previous_systems.items() if norm(name) == key), None)
                board["conflict"] = previous.get("conflict") if isinstance(previous, dict) else None
                board["conflictStale"] = bool(board.get("conflict"))

            if system_conflict_sync_ok:
                board["systemConflicts"] = system_conflict_rows.get(key, [])
                board["systemConflictsStale"] = False
            else:
                previous = previous_systems.get(display_name)
                if not previous:
                    previous = next((value for name, value in previous_systems.items() if norm(name) == key), None)
                board["systemConflicts"] = previous.get("systemConflicts", []) if isinstance(previous, dict) else []
                board["systemConflictsStale"] = bool(board.get("systemConflicts"))
            merged[display_name] = board
            successful += 1
            continue

        previous = previous_systems.get(display_name)
        if not previous:
            # Be tolerant of case-only naming differences in existing data.
            previous = next((value for name, value in previous_systems.items() if norm(name) == key), None)
        if isinstance(previous, dict) and previous.get("factions"):
            retained = dict(previous)
            retained.update({"name": display_name, "ok": False, "stale": True, "lastAttemptAt": now_iso, "systemAddress": None, "factionsObservedAt": None, "identityEvidence": None, "observationEvidence": {"contract": "vault-board-v1", "status": "held", "connectionComplete": False, "reason": "board-retained-after-failure"}})
            if conflict_sync_ok:
                retained["conflict"] = conflict_rows.get(key)
                retained["conflictStale"] = False
            elif retained.get("conflict"):
                retained["conflictStale"] = True
            if system_conflict_sync_ok:
                retained["systemConflicts"] = system_conflict_rows.get(key, [])
                retained["systemConflictsStale"] = False
            elif retained.get("systemConflicts"):
                retained["systemConflictsStale"] = True
            merged[display_name] = retained
        else:
            merged[display_name] = {
                "name": display_name,
                "systemId": (mongrel_states.get(key) or {}).get("systemId"),
                "updatedAt": None,
                "factionCount": 0,
                "factions": [],
                "ok": False,
                "stale": True,
                "fetchedAt": None,
                "lastAttemptAt": now_iso,
                "conflict": conflict_rows.get(key) if conflict_sync_ok else None,
                "conflictStale": not conflict_sync_ok,
                "systemConflicts": system_conflict_rows.get(key, []) if system_conflict_sync_ok else [],
                "systemConflictsStale": not system_conflict_sync_ok,
            }

    output = {
        "generatedAt": now_iso,
        "source": "EliteHub Vault / EDDN",
        "faction": FACTION_NAME,
        "sourcePresenceGeneratedAt": live.get("generatedAt"),
        "syncOk": successful == len(active_names),
        "successfulSystems": successful,
        "requestedSystems": len(active_names),
        "conflictSyncOk": conflict_sync_ok,
        "conflictError": conflict_error[:500] if conflict_error else "",
        "conflictRecords": len(conflict_rows),
        "systemConflictSyncOk": system_conflict_sync_ok,
        "systemConflictError": system_conflict_error[:500] if system_conflict_error else "",
        "systemConflictRecords": sum(len(rows) for rows in system_conflict_rows.values()),
        "errors": errors[:50],
        "systems": merged,
    }
    BOARD_PATH.write_text(json.dumps(output, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    # Diagnostic only: never invalidate or block publication because of statistics.
    try:
        coverage: dict[str, int] = {}
        for board in merged.values():
            proof = board.get("observationEvidence") or {}
            reason = "qualified" if board.get("ok") and not board.get("stale") and proof.get("status") == "qualified" else (proof.get("reason") or "board-unqualified")
            coverage[reason] = coverage.get(reason, 0) + 1
        # Separate usable identity coverage from observation coverage, and
        # never count duplicate exact address or provider-ID claims as usable.
        claims = []
        for board in merged.values():
            if board.get("ok") is not True or board.get("stale") is not False:
                continue
            identity = board.get("identityEvidence") or {}
            addr = board.get("systemAddress") if (board.get("observationEvidence") or {}).get("status") == "qualified" else identity.get("systemAddress") if identity.get("status") == "verified" else None
            if exact_address(addr):
                claims.append((str(board.get("systemId", "")).lower(), addr))
        from collections import Counter
        ids = Counter(i for i, _ in claims)
        addresses = Counter(a for _, a in claims)
        usable = sum(ids[i] == 1 and addresses[a] == 1 for i, a in claims)
        print("BGS OBSERVATION CONTRACT: " + json.dumps({"systems": len(merged), "mode": BOARD_METADATA_MODE,
            "coverage": coverage, "identityCoverage": {"uniqueExact": usable, "duplicateClaims": len(claims) - usable,
                "unavailable": len(merged) - len(claims)}}, sort_keys=True), flush=True)
    except Exception:
        print("BGS OBSERVATION CONTRACT statistics unavailable", flush=True)
    try:
        stats = refresh_statistics(previous_systems, merged, utc_now())
        print("BGS REFRESH STATS: " + json.dumps(stats, sort_keys=True), flush=True)
    except Exception as exc:
        print("BGS REFRESH STATS unavailable: " + type(exc).__name__, flush=True)
    print(f"WROTE FULL BOARDS: {successful}/{len(active_names)} systems; {len(errors)} errors", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
