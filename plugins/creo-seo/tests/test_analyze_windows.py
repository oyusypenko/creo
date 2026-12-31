"""Equal windows, excluded days and coverage."""

from __future__ import annotations

from datetime import date

from creo_seo.analyze import windows

from test_analyze_support import RUN, project  # noqa: F401

CAP = "search_ai_performance"


def test_pair_is_aligned_to_the_data_date(project):
    readings = windows.load(project.contract, CAP, RUN)
    pair = windows.pair(project.contract, windows.data_date(readings), 28)
    assert pair.current == (date(2026, 11, 30), date(2026, 12, 27))
    assert pair.previous == (date(2026, 11, 2), date(2026, 11, 29))


def test_excluded_days_leave_both_windows_in_equal_number(project):
    project.exclude("2026-12-01", "2026-11-05")
    pair = windows.pair(project.contract, date(2026, 12, 27), 28)
    assert len(pair.current_days) == len(pair.previous_days) == 26
    assert date(2026, 11, 3) not in pair.previous_days  # same offset as 12-01
    assert date(2026, 12, 3) not in pair.current_days   # same offset as 11-05
    assert pair.removed == ["2026-11-05", "2026-12-01"]


def test_a_gap_is_not_read_never_a_partial_sum(project):
    project.drop_days(CAP, "2026-11-04")
    readings = windows.load(project.contract, CAP, RUN)
    pair = windows.pair(project.contract, date(2026, 12, 27), 28)
    record, _ = windows.daily_sum(readings, pair.previous_days, "impressions")
    assert record["state"] == "not_read" and record["value"] is None
    page = windows.pages(readings, pair.previous_days, pair.previous, ("impressions",))
    assert page.values is None
    record, _ = windows.daily_sum(readings, pair.current_days, "impressions")
    assert record["value"] == 1979


def test_outcomes_need_readings_that_tile_the_window(project):
    readings = windows.load(project.contract, "outcomes", RUN)
    assert windows.outcome_rows(readings, date(2026, 11, 2), date(2026, 12, 27))[0]
    assert windows.outcome_rows(readings, date(2026, 11, 9), date(2026, 12, 27))[0] is None
