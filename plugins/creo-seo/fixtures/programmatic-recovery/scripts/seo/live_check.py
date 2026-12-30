#!/usr/bin/env python3
"""Sample adapter for the live_check port: prints one envelope with invented rows."""

import argparse
import json
from datetime import datetime, timezone

parser = argparse.ArgumentParser()
parser.add_argument("--from", dest="start", required=True)
parser.add_argument("--to", dest="end", required=True)

args = parser.parse_args()
rows = [{'check': 'home page answers', 'status': 'pass', 'detail': '200'}, {'check': 'robots.txt is served', 'status': 'pass', 'detail': '200'}, {'check': 'sitemap index is served', 'status': 'pass', 'detail': '200'}]
print(json.dumps({
    "port": "live_check",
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
