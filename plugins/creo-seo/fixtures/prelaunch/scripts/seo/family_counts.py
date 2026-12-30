#!/usr/bin/env python3
"""Sample adapter for the family_counts port: prints one envelope with invented rows."""

import argparse
import json
from datetime import datetime, timezone

parser = argparse.ArgumentParser()
parser.add_argument("--from", dest="start", required=True)
parser.add_argument("--to", dest="end", required=True)

args = parser.parse_args()
rows = [{'family': 'plants', 'locale': 'en', 'listed': 300, 'intended_index': 0, 'intended_noindex': 300}, {'family': 'plants', 'locale': 'de', 'listed': 300, 'intended_index': 0, 'intended_noindex': 300}, {'family': 'tools', 'locale': 'en', 'listed': 3, 'intended_index': 0, 'intended_noindex': 3}, {'family': 'home', 'locale': 'en', 'listed': 1, 'intended_index': 0, 'intended_noindex': 1}]
print(json.dumps({
    "port": "family_counts",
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
