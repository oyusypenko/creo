"""The Indexing API eligibility gate. No network."""

from __future__ import annotations

import json

import pytest

from creo_seo import live
from creo_seo.console import indexing_gate
from creo_seo.fetch import FetchError, FetchPolicy, Response

URL = "https://www.example.com/jobs/1/"


def html(*documents) -> str:
    return "".join(f'<script type="application/ld+json">{json.dumps(d)}</script>'
                   for d in documents)


@pytest.mark.parametrize("document, eligible", [
    ({"@type": "JobPosting"}, True),
    ({"@graph": [{"@type": "schema:JobPosting"}]}, True),
    ({"@type": "VideoObject", "publication": {"@type": "BroadcastEvent"}}, True),
    ({"@type": "VideoObject"}, False),
    ({"@type": "BroadcastEvent"}, False),
    ({"@type": "Article"}, False),
])
def test_eligibility(document, eligible):
    assert indexing_gate.is_eligible(html(document), URL) is eligible


@pytest.mark.parametrize("status, body, ok", [
    (200, html({"@type": "JobPosting"}), True), (200, "<p>x</p>", False),
    (404, html({"@type": "JobPosting"}), False), (0, "", False)])
def test_reason_is_read_from_the_served_page(monkeypatch, status, body, ok):
    def fake(url, policy, **kwargs):
        if not status:
            raise FetchError("down")
        return Response(url, url, status, {}, body.encode(), [], 0.0)

    monkeypatch.setattr(live, "fetch", fake)
    policy = FetchPolicy(frozenset({"www.example.com"}))
    assert (indexing_gate.refusal_reason(URL, policy) is None) is ok
