#!/usr/bin/env python3
"""Sample adapter for the family_counts port: prints one envelope with invented rows."""

import argparse
import json
from datetime import datetime, timezone

parser = argparse.ArgumentParser()
parser.add_argument("--from", dest="start", required=True)
parser.add_argument("--to", dest="end", required=True)

args = parser.parse_args()
rows = [{'family': 'parts', 'locale': 'en', 'listed': 1200, 'intended_index': 800, 'intended_noindex': 400}, {'family': 'categories', 'locale': 'en', 'listed': 40, 'intended_index': 40, 'intended_noindex': 0}, {'family': 'brands', 'locale': 'en', 'listed': 25, 'intended_index': 25, 'intended_noindex': 0}, {'family': 'guides', 'locale': 'en', 'listed': 12, 'intended_index': 12, 'intended_noindex': 0}]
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
