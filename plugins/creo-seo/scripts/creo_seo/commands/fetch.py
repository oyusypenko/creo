"""Command group ``fetch``: one guarded request, for checks and diagnosis."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from ..credentials import redact

SHOWN_HEADERS = (
    "content-type", "content-length", "content-encoding", "location", "cache-control",
    "x-robots-tag", "link", "last-modified", "etag", "server", "retry-after",
)


def register(subparsers) -> None:
    group = subparsers.add_parser("fetch", help="guarded HTTP requests")
    commands = group.add_subparsers(dest="fetch_command", required=True)
    get = commands.add_parser("get", help="request one URL under the project's fetch policy")
    get.add_argument("url")
    get.add_argument("--extra-host", action="append", default=[], metavar="HOST",
                     help="also allow this host (repeatable; *.name allows subdomains)")
    get.add_argument("--head", action="store_true", help="send a HEAD request")
    get.add_argument("--user-agent", metavar="UA")
    get.add_argument("--no-follow", action="store_true", help="do not follow redirects")
    get.add_argument("--body", action="store_true", help="also print the body")
    get.set_defaults(func=run_get)


def run_get(args: argparse.Namespace) -> int:
    """Exit 0 on any HTTP answer; 1 on a refusal or a failed request."""
    from ..fetch import FetchError, FetchPolicy, FetchRefused, fetch
    from ..resolver import resolve

    cwd = getattr(args, "cwd", None)
    contract = resolve(getattr(args, "contract", None), Path(cwd) if cwd else None).contract
    try:
        policy = FetchPolicy.from_contract(contract, args.extra_host)
        response = fetch(
            args.url, policy, method="HEAD" if args.head else "GET",
            user_agent=args.user_agent, follow=not args.no_follow,
        )
    except FetchRefused as exc:
        return _failed(args, exc.code, str(exc))
    except FetchError as exc:
        return _failed(args, "network", str(exc))
    _show(args, response)
    return 0


def _failed(args: argparse.Namespace, code: str, message: str) -> int:
    if getattr(args, "json", False):
        print(json.dumps({"ok": False, "code": code, "message": message}))
    print(f"{code}: {message}", file=sys.stderr)
    return 1


def _show(args: argparse.Namespace, response) -> None:
    headers = {
        name: redact(response.headers[name])
        for name in SHOWN_HEADERS if name in response.headers
    }
    result = {
        "ok": True,
        "status": response.status,
        "url": redact(response.url),
        "final_url": redact(response.final_url),
        "chain": [{"url": redact(url), "status": status} for url, status in response.chain],
        "headers": headers,
        "bytes": len(response.body),
        "elapsed": round(response.elapsed, 3),
    }
    if args.body:
        result["body"] = response.text()
    if getattr(args, "json", False):
        print(json.dumps(result))
        return
    print(f"status: {result['status']}")
    print(f"final url: {result['final_url']}")
    for hop in result["chain"]:
        print(f"redirect: {hop['status']} {hop['url']}")
    for name, value in headers.items():
        print(f"{name}: {value}")
    print(f"body: {result['bytes']} bytes")
    if args.body:
        print()
        print(result["body"])
