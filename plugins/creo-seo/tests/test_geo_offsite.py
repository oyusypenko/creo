"""Cited third parties, the listing tracker and drafts."""

from __future__ import annotations

from creo_seo.geo import offsite
from test_geo_common import cli, project
from test_panel import answer

PANEL = {"brand_terms": ["Partsbin"], "competitors": ["Widgetly"]}
TRACKER = """review_interval_days = 30
[[listing]]
name = "Example Directory"
kind = "assistant_directory"
state = "proposed"
date = 2025-11-01
[[listing]]
name = "Parts List"
state = "live"
date = 2026-01-02
[[listing]]
name = "Review Board"
state = "rejected"
date = 2026-01-03
"""


def test_domains_counted_only_where_brand_is_absent():
    records = [answer("chatgpt", "p01", 1), answer("chatgpt", "p01", 2, mentions=True),
               answer("perplexity", "p02", 1, state="sampled")]
    result = offsite.cited_domains(PANEL, records, ["www.example.com"])
    assert result["n"] == 2
    assert result["domains"][0] == {"domain": "reviews.example.net", "answers": 2,
                                    "prompts": ["p01", "p02"],
                                    "engines": ["chatgpt", "perplexity"]}
    assert result["competitors"] == {"Widgetly": 2}


def test_listings_and_drafts(copy_fixture):
    root = project(copy_fixture)
    tracker = root / "docs/seo/geo/listings.toml"
    tracker.write_text(TRACKER)
    result = cli(root, "geo", "listings", "--draft")
    assert result["listings_live"] == {"value": 1, "state": "measured"}
    assert {f["id"] for f in result["findings"]} == {"listing.stale", "listing.rejected"}
    assert result["cited_when_absent"]["state"] == "not_read"
    [draft] = result["drafts"]
    text = (root / "docs/seo/drafts/listing-example-directory.md").read_text()
    assert draft.endswith("listing-example-directory.md") and "The owner sends this" in text
    assert "invented sample" in text and "Number of parts" not in text
    assert cli(root, "geo", "listings", "--draft")["drafts"] == []  # never overwritten


def test_no_tracker_is_unavailable_not_zero(copy_fixture):
    result = cli(project(copy_fixture), "geo", "listings")
    assert result["listings_live"]["value"] is None
    assert result["listings_live"]["state"] == "unavailable"


def test_listings_reading_fills_the_run_record(copy_fixture):
    root = project(copy_fixture)
    (root / "docs/seo/geo/listings.toml").write_text(TRACKER)
    cli(root, "geo", "listings")
    row = cli(root, "weekly", "record", "--dry-run", code=None)["row"]
    assert row["listings_live"] == "1"
