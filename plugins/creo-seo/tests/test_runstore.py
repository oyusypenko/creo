"""The run store: folders on first write, validated readings, no escape."""

from __future__ import annotations

import pytest

from creo_seo import envelope, resolver, runstore
from conftest import fixture_path

DATE = "2027-01-04"


@pytest.fixture
def contract(copy_fixture):
    return resolver.resolve(cwd=copy_fixture("programmatic-recovery")).contract


def reading(port="live_check", rows=None):
    return envelope.make(port, rows or [], source="test", access="command")


def test_engine_home_follows_the_variable(monkeypatch, tmp_path):
    monkeypatch.setenv("CREO_SEO_HOME", str(tmp_path))
    assert runstore.engine_home() == tmp_path


def test_folder_is_created_on_first_write_only(contract):
    folder = runstore.run_dir(contract, DATE)
    assert not folder.exists()
    assert runstore.list_readings(contract, DATE) == {}
    assert runstore.load_json(contract, DATE, "plan.json") is None
    assert not folder.exists()
    runstore.save_json(contract, DATE, "lists/a.json", [1])
    assert runstore.load_json(contract, DATE, "lists/a.json") == [1]


def test_readings_round_trip_and_are_not_overwritten(contract):
    runstore.save_reading(contract, DATE, "search_performance", reading("search_performance"))
    runstore.save_reading(contract, DATE, "search_performance", reading("search_performance"),
                          variant="branded")
    assert set(runstore.list_readings(contract, DATE)) == {
        "search_performance", "search_performance.branded"}
    assert runstore.load_reading(contract, DATE, "search_performance", "branded")["source"] == "test"
    with pytest.raises(runstore.RunStoreError, match="already exists"):
        runstore.save_reading(contract, DATE, "search_performance", reading("search_performance"))
    runstore.save_reading(contract, DATE, "search_performance", reading("search_performance"),
                          replace=True)


@pytest.mark.parametrize("capability,env", [
    ("live_check", {"port": "live_check"}),
    ("live_check", None),
    ("outcomes", None),
    ("../x", None),
])
def test_bad_readings_are_refused(contract, capability, env):
    with pytest.raises(runstore.RunStoreError):
        runstore.save_reading(contract, DATE, capability,
                              env if env else reading("x" if capability == "live_check" else capability + "x"))
    assert not runstore.run_dir(contract, DATE).exists()


def test_names_and_dates_cannot_leave_the_run_folder(contract):
    for relative in ("../x.json", "/etc/x.json", ""):
        with pytest.raises(runstore.RunStoreError):
            runstore.save_json(contract, DATE, relative, {})
    for bad in ("2027-1-4", "..", "20270104"):
        with pytest.raises(runstore.RunStoreError):
            runstore.run_dir(contract, bad)


def test_previous_run(contract):
    for day in ("2026-12-21", "2026-12-28", DATE):
        runstore.save_json(contract, day, "plan.json", {})
    assert runstore.previous_run(contract, DATE) == "2026-12-28"
    assert runstore.previous_run(contract, "2026-12-21") is None


def test_fixture_is_untouched():
    assert not (fixture_path("programmatic-recovery") / "docs/seo/runs" / DATE).exists()
