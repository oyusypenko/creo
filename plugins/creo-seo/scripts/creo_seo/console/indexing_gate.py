"""The Indexing API eligibility gate.

Rule enforced: the Indexing API covers only pages with JobPosting, or with a
VideoObject that contains a BroadcastEvent (reference/search-engine-rules.md).
The markup is read from the SERVED page. A page that cannot be read is not
eligible. The engine has no command that calls the Indexing API; this gate is
what any future or project-side caller has to pass.
"""

from __future__ import annotations

from collections.abc import Iterator

from .. import live
from ..fetch import FetchError, FetchPolicy, FetchRefused
from ..htmlmeta import extract

_PREFIXES = ("http://schema.org/", "https://schema.org/", "schema:")


def _nodes(value) -> Iterator[dict]:
    """Every object in a JSON-LD value, including @graph and array members."""
    stack = [value]
    while stack:
        item = stack.pop()
        if isinstance(item, dict):
            yield item
            stack.extend(item.values())
        elif isinstance(item, list):
            stack.extend(item)


def _types(node: dict) -> set[str]:
    raw = node.get("@type")
    found = set()
    for name in raw if isinstance(raw, list) else [raw]:
        if isinstance(name, str):
            for prefix in _PREFIXES:
                name = name.removeprefix(prefix)
            found.add(name)
    return found


def is_eligible(html: str, url: str) -> bool:
    """JobPosting anywhere, or a VideoObject that contains a BroadcastEvent."""
    for node in _nodes(extract(html, url).jsonld):
        types = _types(node)
        if "JobPosting" in types:
            return True
        if "VideoObject" in types and any("BroadcastEvent" in _types(n) for n in _nodes(node)):
            return True
    return False


def refusal_reason(url: str, policy: FetchPolicy) -> str | None:
    """None when the served page is eligible, else why not. Fails closed."""
    try:
        response = live.fetch(url, policy, follow=False)
    except (FetchRefused, FetchError) as exc:
        return f"page could not be read ({exc}); eligibility cannot be checked"
    if response.status != 200:
        return f"page answers {response.status}; eligibility cannot be checked"
    if is_eligible(response.text(), url):
        return None
    return ("page has no JobPosting and no VideoObject with BroadcastEvent; "
            "the Indexing API is not allowed for it")
