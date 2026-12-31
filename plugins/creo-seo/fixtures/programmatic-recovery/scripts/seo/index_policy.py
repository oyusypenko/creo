#!/usr/bin/env python3
"""Sample adapter for the index_policy port: prints one envelope with invented rows."""

import argparse
import json
from datetime import datetime, timezone

parser = argparse.ArgumentParser()
parser.add_argument("--from", dest="start", required=True)
parser.add_argument("--to", dest="end", required=True)
parser.add_argument("--urls", required=True)
args = parser.parse_args()
import re
from urllib.parse import urlsplit

BASE = 'https://www.example.com'
RULES = [('parts', '^/parts/discontinued', 'noindex', 'discontinued part'), ('parts', '^/parts/', 'index', 'part with description'), ('categories', '^/categories/', 'index', 'listing'), ('brands', '^/brands/', 'index', 'hub'), ('guides', '^/guides/', 'index', 'editorial page')]

rows = []
with open(args.urls, encoding="utf-8") as handle:
    for url in (line.strip() for line in handle):
        if not url:
            continue
        path = urlsplit(url).path or "/"
        family, intended, rule = next(
            ((f, i, r) for f, p, i, r in RULES if re.search(p, path)),
            ("other", "index", "default"))
        rows.append({"url": url, "family": family, "intended": intended,
                      "canonical": BASE + path, "in_sitemap": intended == "index", "rule": rule})
print(json.dumps({
    "port": "index_policy",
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
