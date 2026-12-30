"""Index-policy consistency against a locally served copy of the programmatic fixture."""

from __future__ import annotations

import pytest

from conftest import run_cli
from creo_seo import families, index_policy
from creo_seo.collectors import Unavailable
from test_families import HOST, TODAY, project, serve

PARTS = [f"{HOST}/parts/bolt-m6/", f"{HOST}/parts/hinge-40/"]


@pytest.fixture
def root(copy_fixture):
    return copy_fixture("programmatic-recovery")


def edit(root, page, old, new):
    file = root / "site" / page / "index.html"
    file.write_text(file.read_text().replace(old, new))


def run(root, urls):
    with serve(root) as base:
        return index_policy.check(project(root), urls, today=TODAY, base=base)


def codes(result):
    return {(f["id"], f["catalog_id"], f["url"]) for f in result["findings"]}


def test_consistent_pages_have_no_finding(root):
    result = run(root, PARTS)
    assert result["findings"] == [] and result["read"] == 2


def test_a_noindex_that_contradicts_the_sitemap_is_reported(root):
    edit(root, "parts/hinge-40", "index, follow", "noindex, follow")
    result = run(root, PARTS)
    assert ("policy.noindex_in_sitemap", "IDX-02", PARTS[1]) in codes(result)
    assert ("policy.noindex_intended_index", "IDX-02", PARTS[1]) in codes(result)
    assert all(f["state"] == "measured" and f["evidence"] for f in result["findings"])


def test_canonical_intention_and_missing_sitemap(root):
    edit(root, "parts/bolt-m6", 'href="https://www.example.com/parts/bolt-m6/"',
         'href="https://www.example.com/parts/hinge-40/"')
    edit(root, "parts/discontinued-clip", "noindex, follow", "index, follow")
    sitemap = root / "site" / "sitemap-parts-1.xml"
    sitemap.write_text("\n".join(l for l in sitemap.read_text().splitlines()
                                 if "hinge-40" not in l))
    clip = f"{HOST}/parts/discontinued-clip/"
    result = run(root, [*PARTS, clip])
    assert ("policy.canonical_elsewhere", "IDX-02", PARTS[0]) in codes(result)
    assert ("policy.indexable_intended_noindex", "IDX-02", clip) in codes(result)
    assert ("policy.missing_from_sitemaps", "IDX-04", PARTS[1]) in codes(result)


@pytest.mark.parametrize("intended", ["redirect", "gone"])
def test_redirect_or_gone_that_answers_200(intended):
    facts = {"state": "measured", "status": 200, "chain": [], "final_url": PARTS[0],
             "canonical": None, "robots_meta": None, "x_robots_tag": None}
    found = index_policy.judge(PARTS[0], "parts", {"intended": intended}, facts, False)
    assert [f["id"] for f in found] == [f"policy.{intended}_answers_200"]


def test_an_unread_page_and_an_unproven_absence_are_not_findings_of_fact():
    found = index_policy.judge(PARTS[0], "parts", {"intended": "index"},
                               {"state": "not_read", "reason": "network"}, None)
    assert [(f["state"], f["level"]) for f in found] == [("not_read", "warn")]


def test_an_undeclared_port_is_unavailable(root):
    contract = root / ".creo" / "seo.toml"
    contract.write_text("\n".join(l for l in contract.read_text().splitlines()
                                  if not l.startswith("index_policy =")) + "\n")
    with pytest.raises(Unavailable):
        index_policy.check(project(root), PARTS, today=TODAY, listed=families.Listing())


def test_internal_links_to_excluded_urls_are_counted_from_a_saved_crawl(root):
    clip = f"{HOST}/parts/discontinued-clip/"
    edit(root, "parts/bolt-m6", "</body>", f'<a href="{clip}">clip</a></body>')
    with serve(root) as base:
        before = index_policy.check(project(root), PARTS, today=TODAY, base=base)
        assert before["internal_links"]["state"] == "not checked"
        code, out, err = run_cli(["site", "crawl", "--base", base, "--save", "--today", TODAY],
                                 cwd=root)
        assert code in (0, 1), (out, err)
        after = index_policy.check(project(root), PARTS, today=TODAY, base=base)
    assert after["internal_links"]["state"] == "checked"
    found = {(g["family"], g["intended"]): g["links"]
             for g in after["internal_links"]["groups"]}
    assert found[("parts", "noindex")] >= 1
    assert ("policy.internal_link_noindex", "IDX-02") in {(i, c) for i, c, _ in codes(after)}
