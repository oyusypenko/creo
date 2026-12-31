"""JSON-LD of served HTML against the rules file."""

from __future__ import annotations

import json

from creo_seo import structured_data

URL = "https://www.example.com/p/"


def page(*blocks):
    return "".join(f'<script type="application/ld+json">{json.dumps(b)}</script>' for b in blocks)


def levels(findings):
    return {(f["type"], f["property"], f["level"]) for f in findings}


def test_missing_properties_by_level():
    found = structured_data.validate_html(page({"@type": "Product", "name": "x"}), URL)
    assert ("Product", "offers|review|aggregateRating", "required") in levels(found)
    assert ("Product", "image", "recommended") in levels(found)
    assert {f["url"] for f in found} == {URL}


def test_complete_nodes_graph_and_nested_reference():
    graph = {"@graph": [
        {"@type": "WebSite", "name": "n", "url": URL},
        {"@type": "SoftwareApplication", "name": "a", "offers": {"price": 0},
         "aggregateRating": {"ratingValue": 1}, "applicationCategory": "c", "operatingSystem": "o"},
    ]}
    assert structured_data.validate_html(page(graph), URL) == []


def test_breadcrumb_items_parse_errors_and_no_rich_result():
    crumbs = {"@type": "BreadcrumbList", "itemListElement": [
        {"position": 1, "name": "a"}, {"position": 2, "name": "b"}]}
    found = structured_data.validate_html(
        page(crumbs, {"@type": "FAQPage", "mainEntity": []})
        + '<script type="application/ld+json">{x</script>', URL)
    assert ("BreadcrumbList", "itemListElement[0].item", "required") in levels(found)
    assert ("BreadcrumbList", "itemListElement[1].item", "required") not in levels(found)
    assert ("FAQPage", None, "info") in levels(found)
    assert (None, None, "required") in levels(found)


def test_rules_file_carries_sources_and_no_faq_requirement():
    rules = structured_data.load_rules()
    assert not {"FAQPage", "HowTo"} & set(rules["types"])
    for rule in rules["types"].values():
        assert rule["source"].startswith(("https://developers.google.com/", "https://schema.org/"))
        assert rule["checked_on"] is None
