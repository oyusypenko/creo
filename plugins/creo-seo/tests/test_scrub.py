"""The scrub check: what a lesson may not contain."""

from __future__ import annotations

import pytest

from creo_seo import catalog, resolver, scrub


@pytest.fixture
def contract(copy_fixture):
    return resolver.resolve(None, copy_fixture("programmatic-recovery")).contract


def rules(text, contract):
    return {f.rule for f in scrub.scrub(text, contract)}


@pytest.mark.parametrize("text, rule", [
    ("Seen on partsbin-sample last week.", "site-name"),
    ("Seen on Partsbin Sample.", "site-name"),
    ("The app.example.com host answered.", "host"),
    ("Everything under example.com moved.", "domain"),
    ("The brands pages fell.", "family-id"),
    ("Pattern ^/parts/[^/]+/$ matched.", "family-pattern"),
    ("Every /categories/ address.", "family-id"),
    ("Edit docs/seo/PLAN.md first.", "mapped-path"),
    ("Run scripts/seo/index_policy.py again.", "mapped-path"),
    ("Mail owner@shop.test today.", "email"),
    ("See https://shop.test/page for it.", "url"),
    ("The total was 940 pages.", "figure"),
    ("About 1,200 rows.", "figure"),
    ("Roughly 12k sessions.", "figure"),
    ("token = abcdefgh12345678", "credential"),
    ("Key AIza" + "A1b2C3d4" * 4 + " leaked.", "credential"),
])
def test_product_detail_is_found(contract, text, rule):
    assert rule in rules(text, contract)


@pytest.mark.parametrize("text", [
    "The indexed share fell by 45% and clicks dropped 3x over 14 days.",
    "Dated 2027-01-23, again on 23 January 2027, during the 2026 update.",
    "See IDX-01, CH-001 and https://developers.google.com/search/docs/fundamentals.",
    "Gone pages answer HTTP 410 and unchanged ones status 304. A ratio of 25:1.",
    "Twelve of 20 sampled pages were kept.",
])
def test_generic_text_passes(contract, text):
    assert scrub.scrub(text, contract) == []


def test_credential_is_not_repeated(contract):
    secret = "ghp_" + "Z" * 30
    found = scrub.scrub(f"value {secret}", contract)
    assert found and all(secret not in str(f) for f in found)


def test_path_segments_of_a_pattern(contract):
    assert scrub._segments(r"^/(de/)?plant-care/(?P<name>[a-z]+)/\d{4}/$") == {"plant-care"}
    assert scrub._segments("^/categories/[^/]+/$") == {"categories"}


def test_registrable_domain():
    assert scrub.registrable_domain("www.shop.co.uk") == "shop.co.uk"
    assert scrub.registrable_domain("*.example.org") == "example.org"


def test_documentation_links_of_the_catalog_are_allowed():
    for entry in catalog.load()[0]:
        for url in scrub._URL.findall(entry.sections["Evidence"]):
            assert scrub._is_documentation(url.rstrip(".,;")), (entry.id, url)
