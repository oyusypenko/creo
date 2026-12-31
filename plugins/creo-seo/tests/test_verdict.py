"""The gate before a change and the verdict after it."""

from __future__ import annotations

import pytest

from creo_seo import envelope, ledgers, resolver, runstore, verdict, weekly

TODAY = "2026-12-30"


@pytest.fixture
def recovery(copy_fixture):
    return copy_fixture("programmatic-recovery")


@pytest.fixture
def growth(copy_fixture):
    return copy_fixture("content-locales")


def of(project):
    return resolver.resolve(cwd=project)


def gated(project, today=TODAY, **kw):
    """Read the baseline and run weekly gate, as a run does before a change."""
    env = envelope.make("search_performance", [], source="test", access="browser",
                        summary={"google_clicks_7d": envelope.value(100)})
    runstore.save_reading(of(project).contract, today, "search_performance", env, replace=True)
    return weekly.gate(of(project), today, **kw)


def open_change(project, family="parts", today=TODAY, **kw):
    values = {"statement": "Better titles get more clicks.", "metric": "google_clicks_7d",
              "baseline": 100, "direction": "up", "grade_on": None, "live": today, **kw}
    gated(project, today, addresses=values.get("addresses"))
    return verdict.open_change(of(project), family=family, today=today, **values)


def refusal(project, **kw):
    path = project / "docs/seo/ledgers/changes.jsonl"
    before = path.read_bytes()
    with pytest.raises(verdict.GateRefused) as caught:
        open_change(project, **kw)
    assert path.read_bytes() == before
    return " / ".join(caught.value.reasons)


def test_open_records_hold_and_grade_date(recovery):
    change = open_change(recovery)
    assert change["id"] == f"C-{TODAY}-1" and change["evidence"] == "before-after"
    assert change["hold_until"] == change["grade_on"] == "2027-01-27"


def test_live_date_and_longer_family_hold(recovery):
    path = recovery / ".creo/seo.toml"
    path.write_text(path.read_text().replace("hold_weeks = 4\n\n[[families]]", "hold_weeks = 6\n\n[[families]]", 1))
    assert open_change(recovery, live="2027-01-01")["hold_until"] == "2027-02-12"


@pytest.mark.parametrize("kw", [
    {"statement": " "}, {"metric": ""}, {"direction": "sideways"}, {"family": "nope"},
    {"grade_on": "2027-01-05"}, {"baseline": None},
    {"evidence": "controlled"}, {"control": "rest-of-family"},
])
def test_incomplete_change_is_rejected(recovery, kw):
    with pytest.raises(verdict.ChangeError):
        open_change(recovery, **kw)


def test_prelaunch_defaults_to_check_without_a_number(copy_fixture):
    project = copy_fixture("prelaunch")
    change = open_change(project, family="tools", baseline=None, grade_on=TODAY)
    assert change["evidence"] == "check"
    graded = verdict.grade(of(project), change["id"], today=TODAY, passed=True)
    assert graded["verdict"] == "worked"
    other = open_change(project, family="home", today="2026-12-31", baseline=None)
    with pytest.raises(verdict.ChangeError):
        verdict.grade(of(project), other["id"], today="2027-02-01")
    assert verdict.grade(of(project), other["id"], today="2027-02-01",
                         passed=False)["verdict"] == "no effect"


def test_family_on_hold_is_refused(growth):
    assert "on hold until 2027-01-04" in refusal(growth, family="articles")
    assert open_change(growth, family="home")["family"] == "home"


def test_second_change_same_day(growth, recovery):
    day = "2027-01-04"
    verdict.grade(of(growth), "CH-001", today=day, observed=5200)
    open_change(growth, family="articles", today=day)
    assert "already has a change today" in refusal(growth, family="articles", today=day)
    assert open_change(growth, family="home", today=day)["id"] == f"C-{day}-2"
    assert "2 of 2" in refusal(growth, family="home", today=day)
    open_change(recovery)  # effective changes_per_run is 1 outside stage growth
    assert "1 of 1" in refusal(recovery, family="brands")


def test_due_change_blocks_until_graded(recovery):
    assert "grade first: CH-002" in refusal(recovery, today="2027-01-11")
    assert [c["id"] for c in verdict.due(of(recovery), "2027-01-11")] == ["CH-002"]
    verdict.grade(of(recovery), "CH-002", today="2027-01-11", observed=95)
    assert verdict.due(of(recovery), "2027-01-11") == []
    open_change(recovery, family="guides", today="2027-01-11")


def test_open_alarm(recovery):
    assert "open alarm" in refusal(recovery, open_alarms=["sitemap_move"])
    assert "open alarm" in refusal(recovery, open_alarms=["sitemap_move"], addresses="manual_action")
    change = open_change(recovery, open_alarms=["sitemap_move"], addresses="sitemap_move")
    assert change["addresses"] == "sitemap_move"


def test_gate_states(recovery):
    state = verdict.gate(of(recovery), today=TODAY)
    assert state["change_allowed"] and state["run_state"] == "full"
    assert state["families_on_hold"] == {"guides": "2027-01-11"} and state["limit"] == 1
    state = verdict.gate(of(recovery), today=TODAY, family="guides")
    assert state["run_state"] == "measure_only"
    path = recovery / ".creo/seo.toml"
    path.write_text(path.read_text().replace(
        "paused = false", 'paused = true\npaused_reason = "owner"\npaused_date = 2026-12-29'))
    assert verdict.gate(of(recovery), today=TODAY)["run_state"] == "paused"
    assert "paused" in refusal(recovery)


def test_swing():
    assert verdict.swing([10, 11, 10, 11, 10]) is None
    assert verdict.swing([100, 110, 99, 108.9, 98.01, 107.811]) == pytest.approx(0.10)
    assert verdict.swing([0] * 6) is None


def test_too_early(recovery):
    ledger = recovery / "docs/seo/ledgers/changes.jsonl"
    before = ledger.read_bytes()
    with pytest.raises(verdict.GateRefused, match="too early"):
        verdict.grade(of(recovery), "CH-002", today="2027-01-10", observed=200)
    with pytest.raises(verdict.GateRefused, match="after the update"):
        verdict.grade(of(recovery), "CH-002", today="2027-01-11", observed=200,
                      update_ended="2027-01-08")
    assert ledger.read_bytes() == before
    verdict.grade(of(recovery), "CH-002", today="2027-01-15", observed=200, update_ended="2027-01-08")


def test_graded_once_and_lines_are_kept(recovery):
    ledger = recovery / "docs/seo/ledgers/changes.jsonl"
    before = ledger.read_text()
    verdict.grade(of(recovery), "CH-002", today="2027-01-11", observed=200, swing_value=0.1)
    assert ledger.read_text().startswith(before)
    assert ledgers.current(ledger)["CH-002"]["verdict"] == "worked"
    with pytest.raises(verdict.GateRefused, match="already"):
        verdict.grade(of(recovery), "CH-002", today="2027-01-11", observed=1)
    with pytest.raises(verdict.ChangeError):
        verdict.grade(of(recovery), "CH-999", today="2027-01-11")


def graded(project, open_kw, **grade_kw):
    change = open_change(project, **open_kw)
    return verdict.grade(of(project), change["id"], today="2027-01-27", **grade_kw)


@pytest.mark.parametrize("direction, observed, swing, confounders, expected", [
    ("up", 130, 0.2, None, "worked"), ("up", 70, 0.2, None, "worse"),
    ("up", 115, 0.2, None, "inconclusive"), ("up", 120, 0.2, None, "inconclusive"),
    ("up", 200, None, None, "inconclusive"), ("up", 200, 0.2, ["release"], "inconclusive"),
    ("down", 70, 0.2, None, "worked"), ("down", 130, 0.2, None, "worse"),
    ("hold", 95, None, None, "worked"), ("hold", 80, None, None, "worse"),
    ("up", None, 0.2, None, "inconclusive"),
])
def test_before_after(recovery, direction, observed, swing, confounders, expected):
    record = graded(recovery, {"direction": direction}, observed=observed, swing_value=swing,
                    confounders=confounders)
    assert record["verdict"] == expected
    assert record["threshold_source"] == ("swing" if swing else "verdict_min_effect")


def test_zero_baseline_is_inconclusive(recovery):
    assert graded(recovery, {"baseline": 0}, observed=50, swing_value=0.1)["verdict"] == "inconclusive"


@pytest.mark.parametrize("direction, observed, control, expected", [
    ("up", 130, 100, "worked"), ("up", 130, 125, "no effect"), ("up", 100, 130, "worse"),
    ("up", 110, 100, "no effect"), ("down", 70, 100, "worked"), ("up", 130, None, "inconclusive"),
])
def test_controlled(recovery, direction, observed, control, expected):
    record = graded(recovery, {"direction": direction, "control": "rest-of-family",
                               "control_baseline": 100},
                    observed=observed, control_observed=control)
    assert record["evidence"] == "controlled" and record["verdict"] == expected
    assert record["threshold"] == 0.10 and record["threshold_source"] == "verdict_min_effect"


def test_summary(recovery):
    assert verdict.summary(of(recovery)) == {"judged": 1, "by_evidence": {"check": {"worked": 1}}}


def raw_open(project, today=TODAY, family="parts", **kw):
    """open_change without running weekly gate first."""
    values = {"statement": "s", "metric": "google_clicks_7d", "baseline": 100,
              "direction": "up", "grade_on": None, **kw}
    return verdict.open_change(of(project), family=family, today=today, **values)


def test_a_change_needs_the_weekly_gate_of_this_run(recovery):
    with pytest.raises(verdict.GateRefused, match="run weekly gate first"):
        raw_open(recovery)
    gated(recovery, "2026-12-29")  # an older run does not count
    with pytest.raises(verdict.GateRefused, match="run weekly gate first"):
        raw_open(recovery)
    gated(recovery, previous_request_open=True)
    with pytest.raises(verdict.GateRefused, match="stopped the change phase.*still open"):
        raw_open(recovery)
    answer = gated(recovery, reset=True)
    assert answer["families"]["parts"]["change_allowed"]
    assert not answer["families"]["guides"]["change_allowed"]
    with pytest.raises(verdict.GateRefused, match="holds family guides"):
        raw_open(recovery, family="guides")
    with pytest.raises(verdict.GateRefused, match="google_indexed could not be read"):
        raw_open(recovery, metric="google_indexed")
    assert raw_open(recovery)["family"] == "parts"


def test_a_held_family_named_to_the_gate_does_not_stop_the_others(recovery):
    answer = gated(recovery, family="guides")
    assert not answer["change_allowed"] and answer["phase_allowed"]
    raw_open(recovery, family="brands")


def fail_once(project, opened, graded_on, observed):
    change = open_change(project, today=opened)
    return verdict.grade(of(project), change["id"], today=graded_on, observed=observed,
                         swing_value=0.1)


def test_the_same_fix_failing_twice_returns_to_the_owner(recovery):
    verdict.grade(of(recovery), "CH-002", today="2027-01-11", observed=95)
    fail_once(recovery, "2027-01-11", "2027-02-08", 70)
    fail_once(recovery, "2027-02-08", "2027-03-08", 100)  # inconclusive, not a failure
    assert verdict.failed_twice(verdict.changes(of(recovery)), "parts") == {}
    fail_once(recovery, "2027-03-08", "2027-04-05", 70)
    change = open_change(recovery, today="2027-04-05")
    verdict.grade(of(recovery), change["id"], today="2027-05-03", observed=60, swing_value=0.1)
    day = "2027-05-03"
    assert list(verdict.failed_twice(verdict.changes(of(recovery)), "parts")) == ["google_clicks_7d"]
    assert "failed twice" in refusal(recovery, today=day)
    answer = gated(recovery, day)
    assert answer["families"]["parts"]["stopped_metrics"] == ["google_clicks_7d"]
    with pytest.raises(verdict.ChangeError):
        verdict.decide(of(recovery), family="parts", note=" ", today=day)
    written = verdict.decide(of(recovery), family="parts", note="try once more", today=day)
    assert written[0]["owner_decision"]["date"] == day
    assert open_change(recovery, today=day)["opened"] == day


def test_another_metric_is_not_stopped_and_decide_needs_a_stop(growth):
    with pytest.raises(verdict.GateRefused, match="no stop to lift"):
        verdict.decide(of(growth), family="home", note="n", today=TODAY)


def test_recovery_stop(recovery):
    updates = [{"kind": "ranking", "start": "2026-11-01", "end": "2026-12-27"},
               {"kind": "ranking", "start": "2026-12-28", "end": "2026-12-29"},
               {"kind": "ranking", "start": "2026-12-29", "end": None}]
    state = gated(recovery)["recovery"]
    assert state["state"] == "not_evaluated" and "not evaluated" in state["detail"]
    records = verdict.changes(of(recovery))
    worked = max(str(c.get("verdict_date") or "") for c in records if c.get("verdict") == "worked")
    later = [{"kind": "ranking", "end": "2027-01-02"}, {"kind": "ranking", "end": "2027-01-09"}]
    assert worked < "2027-01-02"
    assert gated(recovery, "2027-01-04", updates=later[:1])["recovery"]["state"] == "clear"
    answer = gated(recovery, "2027-01-11", updates=later + updates[2:])
    assert answer["recovery"]["state"] == "stopped" and answer["run_state"] == "measure_only"
    with pytest.raises(verdict.GateRefused, match="ranking updates ended"):
        raw_open(recovery, "2027-01-11")
    verdict.decide(of(recovery), family="parts", note="keep going", today="2027-01-11")
    assert gated(recovery, "2027-01-11", updates=later)["recovery"]["state"] == "clear"


def test_update_moves_the_hold_and_the_default_grade_date(recovery):
    change = open_change(recovery, live=None)
    assert verdict.state_of(change) == "proposed"
    linked = verdict.update_change(of(recovery), change["id"], today=TODAY, pr="#12", note="n")
    assert verdict.state_of(linked) == "in review" and linked["grade_on"] == "2027-01-27"
    live = verdict.update_change(of(recovery), change["id"], today="2027-01-10", live="2027-01-09")
    assert live["hold_until"] == live["grade_on"] == "2027-02-06"
    assert verdict.state_of(live) == "live" and live["pr"] == "#12" and live["note"] == "n"
    assert ledgers.current(recovery / "docs/seo/ledgers/changes.jsonl")[change["id"]] == live
    with pytest.raises(verdict.ChangeError):
        verdict.update_change(of(recovery), change["id"], today=TODAY)


@pytest.mark.parametrize("grade_on, expected", [("2027-03-01", "2027-03-01"),
                                                ("2027-01-10", "2027-01-27")])
def test_update_keeps_a_chosen_grade_date_but_not_before_seven_days(recovery, grade_on, expected):
    change = open_change(recovery, live=None, grade_on=grade_on)
    live = verdict.update_change(of(recovery), change["id"], today="2027-01-20", live="2027-01-20")
    assert live["grade_on"] == expected and live["hold_until"] == "2027-02-17"


def test_a_change_that_is_not_live_is_held_and_not_graded(growth):
    day = "2027-01-04"
    verdict.grade(of(growth), "CH-001", today=day, observed=5200)
    change = open_change(growth, family="articles", today=day, live=None)
    later = "2027-03-01"
    state = verdict.gate(of(growth), today=later, family="articles")
    assert any("articles is held" in r and "not live yet" in r for r in state["reasons"])
    assert "articles" in state["families_on_hold"]
    with pytest.raises(verdict.GateRefused, match="not live yet: record the live date"):
        verdict.grade(of(growth), change["id"], today=later, observed=1)


def test_withdraw(recovery):
    change = open_change(recovery, live=None)
    with pytest.raises(verdict.ChangeError):
        verdict.withdraw_change(of(recovery), change["id"], reason=" ", today=TODAY)
    line = verdict.withdraw_change(of(recovery), change["id"], reason="dropped", today=TODAY)
    assert (line["state"], line["withdrawn_reason"], line["withdrawn_date"]) == \
        ("withdrawn", "dropped", TODAY)
    assert verdict.state_of(line) == "withdrawn" and line["verdict"] is None
    state = verdict.gate(of(recovery), today=TODAY, family="parts")
    assert "parts" not in state["families_on_hold"] and state["changes_this_run"] == 1
    assert "1 of 1" in " ".join(state["reasons"])  # no second change in the same run
    assert change["id"] not in [c["id"] for c in verdict.due(of(recovery), "2028-01-01")]
    assert verdict.summary(of(recovery))["judged"] == 1
    for call in (lambda: verdict.grade(of(recovery), change["id"], today="2027-02-01", observed=1),
                 lambda: verdict.update_change(of(recovery), change["id"], today=TODAY, pr="x"),
                 lambda: verdict.withdraw_change(of(recovery), change["id"], reason="r",
                                                 today=TODAY)):
        with pytest.raises(verdict.GateRefused, match="withdrawn"):
            call()


def test_withdrawn_changes_do_not_count_as_failed_twice(recovery):
    records = [{"id": "a", "family": "parts", "metric": "m", "verdict": "worse",
                "verdict_date": "2026-12-01"},
               {"id": "b", "family": "parts", "metric": "m", "verdict": None, "state": "withdrawn"}]
    assert verdict.failed_twice(records, "parts") == {}
