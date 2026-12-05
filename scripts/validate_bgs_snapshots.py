"""Reject failed, partial, mismatched or regressing BGS snapshot pairs."""
import argparse
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path

PRESENCE = "data/live-bgs.json"
BOARDS = "data/live-bgs-boards.json"


def stamp(value):
    parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("snapshot timestamp lacks timezone")
    return parsed.astimezone(timezone.utc)


def validate_pair(presence, boards, baseline=None):
    for name, data in (("presence", presence), ("boards", boards)):
        if data.get("syncOk") is not True:
            raise ValueError(f"{name} refresh did not succeed")
        total, success = data.get("requestedSystems"), data.get("successfulSystems")
        if type(total) is not int or total <= 0 or type(success) is not int or success != total:
            raise ValueError(f"{name} incomplete system coverage")
        stamp(data.get("generatedAt"))
    if presence["requestedSystems"] != boards["requestedSystems"]:
        raise ValueError("presence and board system counts differ")
    if stamp(boards.get("sourcePresenceGeneratedAt")) != stamp(presence["generatedAt"]):
        raise ValueError("boards were not derived from this presence snapshot")
    if stamp(boards["generatedAt"]) < stamp(presence["generatedAt"]):
        raise ValueError("boards predate presence")
    if baseline is not None:
        for name, fresh, previous in zip(("presence", "boards"), (presence, boards), baseline):
            if stamp(fresh["generatedAt"]) <= stamp(previous["generatedAt"]):
                raise ValueError(f"{name} snapshot does not advance current main")
    print(f"Validated coherent BGS snapshots: {presence['requestedSystems']} systems.")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--baseline")
    args = parser.parse_args()
    try:
        current = [json.loads(Path(path).read_text(encoding="utf-8")) for path in (PRESENCE, BOARDS)]
        baseline = None
        if args.baseline:
            baseline = [json.loads(subprocess.check_output(["git", "show", f"{args.baseline}:{path}"], text=True)) for path in (PRESENCE, BOARDS)]
        validate_pair(*current, baseline=baseline)
    except (ValueError, TypeError, KeyError, AttributeError, OSError, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"BGS publication blocked: {exc}\n")


if __name__ == "__main__":
    main()
