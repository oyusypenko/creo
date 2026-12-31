"""Claims against the facts file."""

from __future__ import annotations

from creo_seo.geo import facts_fit
from test_geo_common import cli, project

FACTS = """# Facts

## Confirmed

| Claim | Source | Date |
|---|---|---|
| The catalogue covers 40 brands of pumps | database | 2026-01-01 |

## To confirm

| Claim | Where it was met | Date |
|---|---|---|
| Number of parts in stock | draft | 2026-01-01 |
"""


def check(text):
    return facts_fit.check(text, "a.md", facts_fit.parse_facts(FACTS))


def test_confirmed_or_linked_claims_pass():
    result = check("The catalogue covers 40 brands of pumps.\n\n"
                   "We are the fastest ([test](https://example.net/t)).\n\n"
                   "Updated 2026-01-01. Search by part number.\n")
    assert result["findings"] == [] and result["claims"] == 2


def test_unsupported_and_to_confirm():
    result = check("The catalogue covers 90 brands of pumps.\n\nWe are the best shop.\n\n"
                   "We hold 12,000 parts in stock ([page](https://example.com/s)).\n")
    assert [f["id"] for f in result["findings"]] == [
        "facts.unsupported_claim", "facts.unsupported_claim", "facts.to_confirm"]
    assert all(f["level"] == "fail" for f in result["findings"])


def test_command(copy_fixture):
    root = project(copy_fixture)
    (root / "page.md").write_text("We have 500 parts in stock.\n")
    result = cli(root, "geo", "facts-fit", "page.md", code=1)
    assert result["findings"][0]["id"] == "facts.to_confirm"
    assert result["to_confirm"] == 1


def test_most_before_a_noun_is_a_quantifier():
    from creo_seo.geo import facts_fit

    facts = {"confirmed": ["Bags weigh 14 kg"], "to_confirm": []}
    assert facts_fit.check("Most bags weigh 14 kg.", "a.md", facts)["findings"] == []
    for text in ("We are the most reliable.", "The most frequently chosen.",
                 "It is the most popular."):
        assert facts_fit.check(text, "a.md", facts)["findings"], text
    assert facts_fit.check("Most customers and most equipment.", "a.md", facts)["claims"] == 0


def test_only_an_external_link_is_a_source():
    from creo_seo.geo import facts_fit

    facts, own = {"confirmed": [], "to_confirm": []}, ["www.example.com", "*.example.org"]
    for target in ("/parts/", "https://example.com/parts/", "https://shop.example.org/x"):
        for text, name in ((f"Holds [500 parts]({target}).", "a.md"),
                           (f'<p>Holds <a href="{target}">500 parts</a>.</p>', "a.html")):
            assert facts_fit.check(text, name, facts, hosts=own)["findings"], (target, name)
    for text, name in (("Holds [500 parts](https://example.net/r).", "a.md"),
                       ('<p>Holds <a href="https://example.net/r">500 parts</a>.</p>', "a.html")):
        assert facts_fit.check(text, name, facts, hosts=own)["findings"] == []


def test_code_is_not_checked_as_claims():
    from creo_seo.geo import facts_fit, integrity

    facts = {"confirmed": [], "to_confirm": []}
    markdown = "Run `limit 500` now.\n\n```\nbest 900\n```\n\n    best 700\n"
    page = "<p>Run <code>limit 500</code> now.</p><pre>best 90% of 700</pre>"
    assert facts_fit.check(markdown, "a.md", facts)["claims"] == 0
    assert facts_fit.check(page, "a.html", facts)["claims"] == 0
    assert integrity.lint(page, "a.html") == []
    assert facts_fit.check("- item\n\n    holds 500 parts\n", "a.md", facts)["claims"] == 1


def test_titles_and_descriptions_are_checked():
    from creo_seo.geo import facts_fit

    facts = {"confirmed": [], "to_confirm": []}
    html = ('<html><head><title>The best store</title><meta name="description" '
            'content="500 parts in stock"></head><body><p>Hello</p></body></html>')
    markdown = "---\ntitle: The best store\ndescription: 500 parts in stock\n---\nHello\n"
    for text, name in ((html, "a.html"), (markdown, "a.md")):
        result = facts_fit.check(text, name, facts)
        assert result["claims"] == 2 and len(result["findings"]) == 2, name
