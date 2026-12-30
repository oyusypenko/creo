#!/usr/bin/env python3
"""Sample adapter for the outcomes port: prints one envelope with invented rows."""

import argparse
import json
from datetime import datetime, timezone

parser = argparse.ArgumentParser()
parser.add_argument("--from", dest="start", required=True)
parser.add_argument("--to", dest="end", required=True)

args = parser.parse_args()

MIN_GROUP = 5  # STATS-PANEL-SPEC: smaller groups are "suppressed"
rows = [
    {"period": args.start, "channel": "organic_search", "sessions": 96, "engaged_sessions": 51,
     "visitors": 90, "signup": 6, "trial": 1},
    {"period": args.start, "channel": "ai_assistant", "sessions": 41, "engaged_sessions": 26,
     "visitors": 37, "signup": 8, "trial": 1},
]


def suppress(rows):
    """Hide counts under MIN_GROUP, and a second one where a total would reveal the first."""
    for column in ("sessions", "engaged_sessions", "visitors", "signup", "trial"):
        small = [row for row in rows if 0 < row[column] < MIN_GROUP]
        if len(small) == 1:
            others = [row for row in rows if row is not small[0] and row[column] > 0]
            small += sorted(others, key=lambda row: row[column])[:1]
        for row in small:
            row[column] = "suppressed"
    return rows


rows = suppress(rows)
print(json.dumps({
    "port": "outcomes",
    "spec": 1,
    "status": "ok",
    "reason": None,
    "source": "fixture data",
    "access": "command",
    "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    "data_through": args.end,
    "window": {"from": args.start, "to": args.end},
    "caveats": [],
    "rows": rows,
}))
