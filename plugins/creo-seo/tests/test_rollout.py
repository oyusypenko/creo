"""Staged rollout and guarded removal."""

from __future__ import annotations

import pytest

from creo_seo import collectors, rollout, runstore
from test_families import HOST, TODAY, inspection, project

BATCH = [f"{HOST}/parts/p{i}/" for i in range(10)]


@pytest.fixture
def root(copy_fixture):
    return copy_fixture("programmatic-recovery")


def test_plan_batches(root):
    result = rollout.plan(project(root), "parts", 250, today=TODAY)
    assert [b["size"] for b in result["batches"]] == [100, 100, 50]
    assert result["batches"][1]["earliest"] == "2027-01-11"


def test_an_unread_coverage_refuses_the_next_batch(root):
    result = rollout.next_batch(project(root), "parts", today=TODAY, urls=BATCH)
    assert not result["allowed"] and result["coverage"]["state"] == "not_read"
    assert result["findings"][0]["catalog_id"] == "IDX-09"


def test_without_a_named_batch_nothing_is_allowed(root):
    inspection(root, TODAY, {"parts": (10, 0)})
    assert not rollout.next_batch(project(root), "parts", today=TODAY)["allowed"]


@pytest.mark.parametrize("yes,no,allowed", [(8, 2, True), (3, 7, False)])
def test_stop_rule(root, yes, no, allowed):
    inspection(root, TODAY, {"parts": (yes, no)})
    result = rollout.next_batch(project(root), "parts", today=TODAY, urls=BATCH)
    assert result["allowed"] is allowed
    again = rollout.next_batch(project(root), "parts", today=TODAY)  # batch remembered
    assert again["batch_urls"] == 10 and again["allowed"] is allowed


def test_unanswered_inspections_count_against_the_batch(root):
    rows = [{"url": u, "family": "parts", "indexed": True if i < 2 else None}
            for i, u in enumerate(BATCH)]
    env = collectors.reading("url_inspection", rows, source="test", access="api", summary={})
    runstore.save_reading(project(root).contract, TODAY, "url_inspection", env)
    result = rollout.next_batch(project(root), "parts", today=TODAY, urls=BATCH)
    assert not result["allowed"] and result["coverage"]["floor"] == 0.2


def test_one_batch_a_week(root):
    inspection(root, TODAY, {"parts": (10, 0)})
    result = rollout.next_batch(project(root), "parts", today=TODAY, urls=BATCH,
                                shipped_on="2027-01-01")
    assert not result["allowed"]


def performance(root, capability, rows, start, end, caveats=()):
    env = collectors.reading(capability, rows, source="test", access="browser",
                             window={"from": start, "to": end}, data_through=end,
                             caveats=list(caveats), summary={})
    runstore.save_reading(project(root).contract, end, capability, env)


def covered(root, rows=(), caveats=()):
    other = [{"breakdown": "page", "page": f"{HOST}/", "clicks": 1}]
    performance(root, "search_performance", [*rows, *other], "2026-10-01", "2027-01-02", caveats)
    performance(root, "bing_performance", other, "2026-10-01", "2027-01-02")


def check(root, urls):
    return rollout.removal_check(project(root), urls, today=TODAY)


def test_a_url_with_a_click_inside_the_look_back_is_protected(root):
    covered(root, [{"breakdown": "page", "page": BATCH[0], "clicks": 2, "date": "2026-11-01"},
                   {"breakdown": "page", "page": BATCH[1], "clicks": 0, "date": "2026-11-01"}])
    result = check(root, ["/parts/p0/", BATCH[1]])
    assert result["covered"] and result["protected"] == 1
    assert result["urls"][0]["protected"] and not result["urls"][1]["protected"]
    assert result["families"] == {"parts": {"affected": 2, "protected": 1}}


def test_a_click_older_than_the_look_back_does_not_protect(root):
    covered(root, [{"breakdown": "page", "page": BATCH[0], "clicks": 2, "date": "2026-10-01"}])
    assert check(root, [BATCH[0]])["protected"] == 0


@pytest.mark.parametrize("case", ["none", "truncated", "short"])
def test_uncovered_look_back_protects_everything(root, case):
    if case == "truncated":
        covered(root, caveats=["truncated: exactly 1000 rows; an absent item may have data"])
    elif case == "short":
        row = [{"breakdown": "page", "page": f"{HOST}/", "clicks": 1}]
        performance(root, "search_performance", row, "2026-12-01", "2027-01-02")
        performance(root, "bing_performance", row, "2026-12-01", "2027-01-02")
    result = check(root, BATCH[:3])
    assert not result["covered"] and result["protected"] == 3
    assert result["urls"][0]["state"] == "not_read"
    assert "not covered" in result["urls"][0]["reason"]
