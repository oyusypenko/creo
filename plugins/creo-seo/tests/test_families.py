"""Families: counts, the stable sample and sampled coverage, on a local copy of a fixture."""

from __future__ import annotations

import contextlib

import pytest

from conftest import local_server
from creo_seo import collectors, envelope, families, runstore
from creo_seo.doctor_checks import families as doctor_families
from creo_seo.resolver import resolve

TODAY = "2027-01-04"
HOST = "https://www.example.com"


@pytest.fixture
def site(copy_fixture):
    """(project root, base URL) of the programmatic fixture served locally."""
    root = copy_fixture("programmatic-recovery")
    with serve(root) as base:
        yield root, base


@contextlib.contextmanager
def serve(root):
    with local_server(root / "site") as base:
        contract = root / ".creo" / "seo.toml"
        text = contract.read_text().replace("http://localhost:3000", base)
        contract.write_text(text)
        yield base


def project(root):
    return resolve(None, root)


def without_adapter(root, name="family_counts"):
    contract = root / ".creo" / "seo.toml"
    lines = [l for l in contract.read_text().splitlines() if not l.startswith(f"{name} =")]
    contract.write_text("\n".join(lines) + "\n")


def add_url(root, path, sitemap="sitemap-parts-1.xml"):
    file = root / "site" / sitemap
    file.write_text(file.read_text().replace(
        "</urlset>", f"<url><loc>{HOST}{path}</loc></url></urlset>"))


def inspection(root, run_date, results):
    """Store a url_inspection reading: {family: (indexed, not indexed)}."""
    rows = [{"url": f"{HOST}/{family}/p{i}/", "family": family, "indexed": i < yes}
            for family, (yes, no) in results.items() for i in range(yes + no)]
    env = collectors.reading("url_inspection", rows, source="test", access="api", summary={})
    runstore.save_reading(project(root).contract, run_date, "url_inspection", env)


def test_counts_from_the_adapter_are_measured_and_stored(site):
    root, base = site
    env = families.counts(project(root), today=TODAY)
    assert env["summary"]["listed.parts"] == {"value": 1200, "state": "measured"}
    families.save_counts(project(root).contract, TODAY, env)
    stored = runstore.load_reading(project(root).contract, TODAY, "family_counts")
    assert stored["summary"]["listed.brands"]["value"] == 25


def test_counts_from_sitemaps_are_estimated_and_report_unmatched(site):
    root, base = site
    without_adapter(root)
    env = families.counts(project(root), today=TODAY, base=base)
    assert env["summary"]["listed.parts"]["value"] == 2
    assert env["summary"]["listed.parts"]["state"] == "estimated"
    assert "counted from sitemaps only" in env["caveats"]
    assert env["unmatched"] == [f"{HOST}/"]
    assert any("match no family" in c for c in env["caveats"])
    assert not envelope.validate({k: v for k, v in env.items() if k != "unmatched"})


def test_a_failed_sitemap_gives_not_read_not_a_smaller_count(site):
    root, base = site
    without_adapter(root)
    (root / "site" / "sitemap-parts-1.xml").unlink()
    env = families.counts(project(root), today=TODAY, base=base)
    assert env["summary"]["listed.categories"]["state"] == "not_read"
    assert env["summary"]["listed.categories"]["value"] is None


def test_the_sample_is_stable_and_refills_only_vacancies(site):
    root, base = site
    for number in range(8):
        add_url(root, f"/parts/n{number}/")
    first = families.sample(project(root), "parts", 3, base=base)["urls"]
    assert families.sample(project(root), "parts", 3, base=base)["urls"] == first
    for number in range(40):
        add_url(root, f"/parts/new{number}/")
    assert families.sample(project(root), "parts", 3, base=base)["urls"] == first
    gone = first[0]
    file = root / "site" / "sitemap-parts-1.xml"
    file.write_text(file.read_text().replace(f"<url><loc>{gone}</loc></url>", "")
                    .replace(f"<url><loc>{gone}</loc><lastmod>2026-12-21</lastmod></url>", ""))
    after = families.sample(project(root), "parts", 3, base=base)["urls"]
    assert gone not in after and set(first[1:]) < set(after) and len(after) == 3


def test_an_unreadable_sitemap_removes_no_member(site):
    root, base = site
    first = families.sample(project(root), "parts", 2, base=base)["urls"]
    (root / "site" / "sitemap-parts-1.xml").unlink()
    again = families.sample(project(root), "parts", 2, base=base)
    assert again["urls"] == first and not again["complete"]


def test_wilson_interval():
    low, high = families.wilson(5, 10)
    assert round(low, 3) == 0.237 and round(high, 3) == 0.763
    assert families.wilson(0, 10)[0] == 0.0


def test_coverage_compares_with_the_previous_run(copy_fixture):
    root = copy_fixture("programmatic-recovery")
    inspection(root, "2026-12-28", {"parts": (18, 2), "guides": (6, 4)})
    inspection(root, TODAY, {"parts": (4, 16), "guides": (5, 5)})
    result = families.coverage(project(root), TODAY)
    by_family = {f["family"]: f for f in result["families"]}
    assert by_family["parts"]["n"] == 20 and by_family["parts"]["comparison"] == "down"
    assert by_family["guides"]["comparison"] == families.NO_CHANGE
    assert by_family["brands"]["state"] != "sampled" and "share" not in by_family["brands"]
    assert [f["catalog_id"] for f in result["findings"]] == ["IDX-01"]
    stored = runstore.load_reading(project(root).contract, TODAY, "url_inspection")
    assert stored["summary"]["indexed_sample.parts"] == {"value": 0.2, "state": "sampled", "n": 20}
    assert stored["summary"]["indexed_sample.brands"]["value"] is None


def test_doctor_warns_on_a_dead_pattern_and_an_overlap(copy_fixture):
    root = copy_fixture("programmatic-recovery")
    with serve(root):
        assert doctor_families.checks(project(root), {})[0].status == "ok"
    contract = root / ".creo" / "seo.toml"
    contract.write_text(contract.read_text()
                        .replace('"^/brands/[^/]+/$"', '"^/makers/"')
                        .replace('"^/categories/[^/]+/$"', '"^/(categories|parts)/"'))
    check = doctor_families.checks(project(root), {})[0]  # server gone: files are read
    assert check.status == "warn"
    text = " ".join(check.detail)
    assert "brands: the pattern matches no URL" in text and "parts and categories both" in text


def test_coverage_counts_canonicals_the_engine_chose_otherwise(copy_fixture):
    root = copy_fixture("programmatic-recovery")
    rows = [{"url": f"{HOST}/parts/p{i}/", "family": "parts", "indexed": True,
             "user_canonical": f"{HOST}/parts/p{i}/",
             "google_canonical": f"{HOST}/parts/{'p0' if i else 'p9'}/"} for i in range(3)]
    env = collectors.reading("url_inspection", rows, source="test", access="api", summary={})
    runstore.save_reading(project(root).contract, TODAY, "url_inspection", env)
    result = families.coverage(project(root), TODAY)
    row = {f["family"]: f for f in result["families"]}["parts"]
    assert (row["canonical_differs"], row["canonical_compared"]) == (3, 3)
    assert [(f["id"], f["catalog_id"]) for f in result["findings"]] == [
        ("coverage.canonical_differs", "IDX-02")]


def test_coverage_counts_invalid_rich_results(copy_fixture):
    from creo_seo.collectors import gsc

    root = copy_fixture("programmatic-recovery")
    answer = lambda rich: {"indexStatusResult": {"verdict": "PASS"}, **rich}
    failed = {"richResultsResult": {"verdict": "FAIL", "detectedItems": [
        {"richResultType": "Product snippets"}, {"richResultType": "Breadcrumbs"}]}}
    passed = {"richResultsResult": {"verdict": "PASS"}}
    env = gsc.build_inspection(
        [("parts", f"{HOST}/parts/{n}/", answer(r)) for n, r in enumerate((failed, passed, {}))],
        {"parts": 3})
    assert collectors.validate_reading(env) == []
    first, _, last = env["rows"]
    assert first["rich_results_verdict"] == "FAIL"
    assert first["rich_result_types"] == ["Breadcrumbs", "Product snippets"]
    assert last["rich_results_verdict"] is None and last["rich_result_types"] is None
    runstore.save_reading(project(root).contract, TODAY, "url_inspection", env, replace=True)
    result = families.coverage(project(root), TODAY, save=False)
    row = next(r for r in result["families"] if r["family"] == "parts")
    assert (row["rich_results_invalid"], row["rich_results_checked"]) == (1, 2)
    found = next(f for f in result["findings"] if f["id"] == "coverage.rich_results_invalid")
    assert found["state"] == "sampled" and found["n"] == 2 and found["catalog_id"] is None
