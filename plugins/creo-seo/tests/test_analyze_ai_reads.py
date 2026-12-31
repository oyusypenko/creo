"""The gaining/losing list and the shown-and-not-clicked list."""

from __future__ import annotations

from creo_seo.analyze import ai_reads

from test_analyze_support import BASE, RUN, project  # noqa: F401


def test_families_then_pages(project):
    found = ai_reads.build(project.resolved, RUN)
    families = {f["family"]: f for f in found["gaining_losing"]}
    assert [f["family"] for f in found["gaining_losing"]] == ["parts", "guides"]
    assert families["parts"]["change"]["impressions"]["value"] == 299
    assert families["guides"]["change"]["impressions"]["value"] == 140
    assert families["guides"]["current"]["impressions"]["state"] == "estimated"
    assert [p["page"] for p in families["guides"]["pages"]] == [BASE + "/guides/a/",
                                                                BASE + "/guides/b/"]
    assert families["guides"]["pages"][1]["change"]["impressions"]["value"] == -420
    assert "position" not in str(found["gaining_losing"]) and "query" not in str(found["totals"])


def test_zero_click_threshold_boundary(project):
    found = ai_reads.build(project.resolved, RUN)
    pages = [e["page"] for e in found["shown_not_clicked"]]
    assert found["threshold"] == 500
    assert pages == [BASE + "/guides/a/", BASE + "/parts/x/"]  # 500 is in, 499 is out


def test_every_item_has_id_state_and_evidence(project):
    found = ai_reads.build(project.resolved, RUN)
    for entry in found["gaining_losing"] + found["shown_not_clicked"]:
        assert entry["id"] and entry["state"] and entry["evidence"] and "catalog_id" in entry


def test_uncovered_window_is_not_read(project):
    project.drop_days("search_ai_performance", "2026-11-04")
    found = ai_reads.build(project.resolved, RUN)
    assert found["state"] == "not_read" and found["gaining_losing"] == []
    assert found["totals"]["previous"]["impressions"]["value"] is None
    assert found["totals"]["current"]["impressions"]["value"] == 1979
    assert found["shown_not_clicked"]  # the current window is complete


def test_excluded_days_shrink_both_sides(project):
    project.exclude("2026-12-01")
    found = ai_reads.build(project.resolved, RUN)
    assert found["windows"]["days_used_per_side"] == 27
    assert found["totals"]["previous"]["impressions"]["state"] == "estimated"
    assert [e["page"] for e in found["shown_not_clicked"]] == [BASE + "/guides/a/"]


def test_truncated_list_gives_no_family_sum(project):
    document = project.read("search_ai_performance")
    document["caveats"] = ["truncated: exactly 1000 rows"]
    project.write("search_ai_performance", document)
    found = ai_reads.build(project.resolved, RUN)
    assert all(f["current"]["impressions"]["state"] == "not_read" for f in found["gaining_losing"])


def test_undeclared_source_is_unavailable(project):
    project.edit_contract('[sources.search_ai_performance]\nprovider = "google-search-console"\n'
                          'access = "api"\n', "")
    assert ai_reads.build(project.resolved, RUN)["state"] == "unavailable"


def _table(project, variant, first, last, impressions):
    """A console page table of one stated range, saved as a variant."""
    document = project.read("search_ai_performance") if project.path(
        "search_ai_performance").exists() else project.read("search_ai_performance.last28")
    document["window"] = {"from": first, "to": last}
    document["data_through"] = last
    document["access"] = "browser"
    document["rows"] = [{"breakdown": "page", "page": BASE + "/guides/a/",
                         "impressions": impressions, "clicks": 0}]
    project.write(f"search_ai_performance.{variant}", document)


def test_two_saved_page_tables_are_compared(project):
    _table(project, "last28", "2026-11-28", "2026-12-25", 900)
    _table(project, "prev28", "2026-10-31", "2026-11-27", 600)
    project.path("search_ai_performance").unlink()
    found = ai_reads.build(project.resolved, RUN)
    assert found["state"] == "estimated", found["reason"]
    assert found["windows"]["previous"] == {"from": "2026-10-31", "to": "2026-11-27"}
    assert found["gaining_losing"][0]["change"]["impressions"]["value"] == 300


def test_one_saved_page_table_is_not_a_comparison(project):
    _table(project, "last28", "2026-11-28", "2026-12-25", 900)
    project.path("search_ai_performance").unlink()
    found = ai_reads.build(project.resolved, RUN)
    assert found["state"] == "not_read" and "prev28 reading is missing" in found["reason"]
    assert found["shown_not_clicked"]


def test_saved_page_tables_must_be_adjacent_and_28_days(project):
    _table(project, "last28", "2026-11-28", "2026-12-25", 900)
    _table(project, "prev28", "2026-10-30", "2026-11-26", 600)
    project.path("search_ai_performance").unlink()
    assert "not adjacent" in ai_reads.build(project.resolved, RUN)["reason"]
    _table(project, "prev28", "2026-11-01", "2026-11-27", 600)
    assert "27 days" in ai_reads.build(project.resolved, RUN)["reason"]
