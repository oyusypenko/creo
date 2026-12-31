"""Three columns, never added together."""

from __future__ import annotations

from creo_seo.analyze import exposure

from test_analyze_support import BASE, RUN, project  # noqa: F401


def _keys(node):
    if isinstance(node, dict):
        for key, value in node.items():
            yield key
            yield from _keys(value)
    elif isinstance(node, list):
        for value in node:
            yield from _keys(value)


def test_three_columns_with_own_states(project):
    found = exposure.build(project.resolved, RUN)
    rows = {f["family"]: f for f in found["families"]}
    assert rows["parts"]["google_ai"]["impressions"]["value"] == 999
    assert rows["parts"]["bing_ai"]["citations"]["value"] == 3
    assert rows["parts"]["assistant_referrals"]["sessions"]["value"] == 40
    assert set(found["columns"]) == {"google_ai", "bing_ai", "assistant_referrals"}
    assert all(c["window"] == {"from": "2026-11-30", "to": "2026-12-27"}
               for c in found["columns"].values())
    top = found["pages"][0]
    assert top["page"] == BASE + "/guides/a/"
    assert top["assistant_referrals"]["sessions"]["state"] == "not_read"


def test_exposure_never_sums(project):
    found = exposure.build(project.resolved, RUN)
    assert not [k for k in _keys(found) if "total" in k.lower() or "score" in k.lower()]
    allowed = {"id", "catalog_id", "family", "state", "evidence", "page", "google_ai", "bing_ai",
               "assistant_referrals"}
    for row in found["families"] + found["pages"]:
        assert set(row) <= allowed


def test_no_source_declared_is_unavailable(project):
    for name in ("search_ai_performance", "bing_ai_performance"):
        project.edit_contract(f"[sources.{name}]", f"[sources.x_{name}]")
    project.edit_contract('[sources.outcomes]\naccess = "command"', '[sources.outcomes]\naccess = "none"')
    assert exposure.build(project.resolved, RUN)["state"] == "unavailable"
