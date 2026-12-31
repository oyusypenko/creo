"""The change class ``fix``: its gate, its action items, the settle window, the queue hold."""

from __future__ import annotations

import json

import pytest

from conftest import run_cli

from creo_seo import actionplan, envelope, ledgers, resolver, runstore, verdict, weekly
from creo_seo.analyze import queue

TODAY = "2026-12-30"
LATER = "2027-01-04"


@pytest.fixture
def project(copy_fixture, tmp_path, monkeypatch):
    monkeypatch.setenv("CREO_SEO_HOME", str(tmp_path / "home"))
    monkeypatch.delenv("CREO_SEO_UNATTENDED", raising=False)
    root = copy_fixture("programmatic-recovery")
    (root / "docs/seo/ledgers/action-items.jsonl").unlink(missing_ok=True)
    return root


def of(root):
    return resolver.resolve(cwd=root)


def contract_text(root, old, new):
    path = root / ".creo/seo.toml"
    text = path.read_text()
    assert old in text
    path.write_text(text.replace(old, new, 1))


def item(root, family="parts", accept=True, **fields):
    fields.setdefault("kind", "code")
    added = actionplan.add(of(root), today=TODAY, title="Canonical points at the wrong page",
                           family=family, **fields)
    if accept:
        actionplan.accept(of(root), [added["id"]], today=TODAY, owner_said="yes, do it")
    return added["id"]


def state(root, ident):
    return actionplan.items(of(root).contract)[ident]["state"]


def gated(root, today=TODAY, **kw):
    env = envelope.make("search_performance", [], source="test", access="browser",
                        summary={"google_clicks_7d": envelope.value(100)})
    runstore.save_reading(of(root).contract, today, "search_performance", env, replace=True)
    return weekly.gate(of(root), today, **kw)


def fix(root, items, family="parts", today=TODAY, gate=True, **kw):
    if gate:
        gated(root, today, addresses=kw.get("addresses"))
    return verdict.open_fix(of(root), family=family, statement="Correct the canonical.",
                            check="audit run reports no fail", items=items, today=today, **kw)


def experiment(root, family="parts", today=TODAY, **kw):
    gated(root, today)
    return verdict.open_change(of(root), family=family, statement="s", metric="google_clicks_7d",
                               baseline=100, direction="up", grade_on=None, today=today, **kw)


def refusal(call, *args, **kw):
    with pytest.raises(verdict.GateRefused) as caught:
        call(*args, **kw)
    return " / ".join(caught.value.reasons)


def test_open_records_the_fix_and_starts_its_items(project):
    ids = [item(project), item(project)]
    change = fix(project, ids)
    assert (change["class"], change["items"], change["families"], change["verdict"]) == \
        ("fix", ids, ["parts"], None)
    assert "metric" not in change and "predicted" not in change
    assert change["hold_until"] == "2027-01-13" and change["grade_on"] == "2027-01-06"
    assert [state(project, i) for i in ids] == ["in_progress"] * 2
    assert actionplan.items(of(project).contract)[ids[0]]["change_id"] == change["id"]
    assert not ledgers.check_lines(project / "docs/seo/ledgers/changes.jsonl", "changes")
    assert verdict.class_of(experiment(project, family="brands")) == "experiment"


def test_only_accepted_items_the_engine_may_ship(project):
    proposed = item(project, accept=False)
    edge = item(project, kind="edge")
    other = item(project, family="brands")
    failed = item(project)
    actionplan.set_state(of(project), [failed], "in_progress", today=TODAY)
    actionplan.set_state(of(project), [failed], "failed", today=TODAY, reason="still broken")
    text = refusal(fix, project, [proposed, edge, other, failed])
    assert f"{proposed} is proposed, not accepted" in text and f"{edge} is for the owner" in text
    assert f"{other} belongs to family brands" in text and f"{failed} failed: the owner" in text
    with pytest.raises(verdict.ChangeError, match="no action item"):
        fix(project, ["AP-999"])
    with pytest.raises(verdict.ChangeError, match="at least one"):
        fix(project, [])
    actionplan.accept(of(project), [failed], today=TODAY, owner_said="try again")
    assert fix(project, [failed])["items"] == [failed]


def test_site_scope_takes_any_family_and_holds_them_all(project):
    contract_text(project, "[policy]\n", '[policy]\nfix_scope = "site"\n')
    ids = [item(project), item(project, family="brands")]
    change = fix(project, ids, live=TODAY)
    assert change["families"] == ["brands", "parts"]
    assert "settles on family brands" in refusal(experiment, project, family="brands")


def test_a_site_wide_item_may_join_a_family_batch(project):
    assert fix(project, [item(project, family=None)])["families"] == ["parts"]


def test_batch_size_and_one_batch_per_run(project):
    contract_text(project, "[policy]\n", "[policy]\nfixes_per_batch = 1\n")
    ids = [item(project), item(project)]
    assert "too many items" in refusal(fix, project, ids)
    fix(project, ids[:1])
    assert "one fix batch per run" in refusal(fix, project, ids[1:], family="parts")
    assert state(project, ids[1]) == "accepted"


def test_what_stops_a_fix(project):
    ident = item(project)
    with pytest.raises(verdict.GateRefused, match="run weekly gate first"):
        fix(project, [ident], gate=False)
    assert "experiment that is not judged (CH-002)" in refusal(
        fix, project, [item(project, family="guides")], family="guides")
    answer = gated(project, previous_request_open=True, change_class="fix")
    assert not answer["change_allowed"] and "still open" in " ".join(answer["reasons"])
    assert "still open" in refusal(fix, project, [ident], gate=False)
    gated(project, reset=True)
    assert "open alarm" in refusal(fix, project, [ident], open_alarms=["sitemap_move"])
    assert "grade first: CH-002" in refusal(fix, project, [ident], today="2027-01-11")
    contract_text(project, "paused = false",
                  'paused = true\npaused_reason = "owner"\npaused_date = 2026-12-29')
    assert "paused" in refusal(fix, project, [ident], gate=False)
    assert state(project, ident) == "accepted"


def test_an_alarm_fix_is_allowed(project):
    ident = item(project)
    change = fix(project, [ident], open_alarms=["sitemap_move"], addresses="sitemap_move")
    assert change["addresses"] == "sitemap_move"


def test_experiment_stops_do_not_apply(project):
    experiment(project, family="brands", live=TODAY)  # the one experiment of the run
    ident = item(project)
    updates = [{"kind": "ranking", "end": "2027-01-02"}, {"kind": "ranking", "end": "2027-01-03"}]
    answer = gated(project, LATER, updates=updates)
    assert answer["recovery"]["state"] == "stopped" and answer["fix"]["phase_allowed"]
    assert fix(project, [ident], today=LATER, gate=False)["class"] == "fix"


def test_one_fix_and_one_experiment_on_different_families(project):
    fix(project, [item(project)])
    assert "items in progress or shipped" in refusal(experiment, project)
    assert experiment(project, family="brands")["opened"] == TODAY
    answer = gated(project, family="parts")
    assert answer["families"]["parts"]["change_allowed"] is False
    assert "parts" in verdict.gate(of(project), today=TODAY)["fix_holds"]


def test_items_follow_the_change_to_verified_and_the_family_settles(project):
    ident = item(project)
    change = fix(project, [ident])
    with pytest.raises(verdict.GateRefused, match="not live yet"):
        verdict.grade(of(project), change["id"], today=TODAY, passed=True)
    live = verdict.update_change(of(project), change["id"], today=TODAY, live=TODAY)
    assert state(project, ident) == "shipped"
    assert live["grade_on"] == "2027-01-06" and live["hold_until"] == "2027-01-13"
    with pytest.raises(verdict.ChangeError):
        verdict.grade(of(project), change["id"], today=TODAY)
    with pytest.raises(verdict.ChangeError, match="check only"):
        verdict.grade(of(project), change["id"], today=TODAY, observed=1)
    with pytest.raises(verdict.GateRefused, match="has a live date"):
        verdict.withdraw_change(of(project), change["id"], reason="r", today=TODAY)
    with pytest.raises(verdict.ChangeError, match="say what was checked"):
        verdict.grade(of(project), change["id"], today=TODAY, passed=True)
    with pytest.raises(verdict.ChangeError, match="say what was checked"):
        verdict.grade(of(project), change["id"], today=TODAY, passed=True, note="  ")
    judged = verdict.grade(of(project), change["id"], today=TODAY, passed=True,
                           note="re-ran the audit")
    assert judged["note"] == "re-ran the audit"
    assert judged["verdict"] == "verified" and state(project, ident) == "verified"
    assert "settles on family parts until 2027-01-13" in refusal(
        experiment, project, today="2027-01-10")
    assert "parts" not in verdict.gate(of(project), today="2027-01-13")["fix_holds"]
    assert verdict.summary(of(project)) == {
        "judged": 1, "by_evidence": {"check": {"worked": 1}},
        "fixes": {"verified": 1, "failed": 0}}
    assert verdict.failed_twice(verdict.changes(of(project)), "parts") == {}


def test_failed_and_withdrawn_fixes(project):
    failed, dropped = item(project), item(project)
    change = fix(project, [failed], live=TODAY)
    assert state(project, failed) == "shipped"
    verdict.grade(of(project), change["id"], today=TODAY, passed=False, note="still wrong")
    found = actionplan.items(of(project).contract)[failed]
    assert (found["state"], found["reason"]) == ("failed", "still wrong")
    other = fix(project, [dropped], today=LATER)
    verdict.withdraw_change(of(project), other["id"], reason="not needed", today=LATER)
    assert state(project, dropped) == "accepted"


def test_an_unverified_fix_is_due_after_a_week(project):
    change = fix(project, [item(project)])
    assert change["id"] not in [c["id"] for c in verdict.due(of(project), TODAY)]
    assert change["id"] in [c["id"] for c in verdict.due(of(project), "2027-01-06")]


def test_queue_holds_a_family_with_a_fix(project):
    fix(project, [item(project)])
    candidate = {"family": "parts", "kind": "content", "evidence": "e", "direction": "up"}
    found = queue.build(of(project), TODAY, TODAY, [candidate])["items"][0]
    assert not found["eligible"]
    assert any("action items in progress or shipped" in r for r in found["reasons"])


def test_command_line(project):
    ident = item(project)

    def cli(*args, code=0):
        got, out, err = run_cli([*args, "--today", TODAY] if args[1] != "list" else list(args),
                                cwd=project)
        assert got == code, (out, err)
        return out + err

    opened = ["changes", "open", "--family", "parts", "--statement", "Fix canonicals.",
              "--class", "fix", "--item", ident]
    gated(project)
    assert "run weekly gate first" not in cli(*opened, code=2)  # no --check
    assert "drop --metric" in cli(*opened, "--check", "c", "--metric", "m", code=2)
    assert "--class fix" in cli("changes", "open", "--family", "parts", "--statement", "s",
                                "--item", ident, code=2)
    assert "--metric, --direction" in cli("changes", "open", "--family", "parts",
                                          "--statement", "s", code=2)
    assert "Fix batch: may run" in cli("weekly", "gate", "--class", "fix", "--family", "parts")
    assert "[fix]" in cli(*opened, "--check", "audit passes")
    listing = cli("changes", "list")
    assert "[fix]" in listing and "[experiment]" in listing and ident in listing
    assert "one fix batch" in cli("changes", "gate", "--class", "fix", code=1)
    assert "fix batch: " in cli("weekly", "status") and ident in cli("weekly", "status")
    record = json.loads(run_cli(["weekly", "record", "--dry-run", "--json", "--today", TODAY],
                                cwd=project)[1])
    assert record["fix_batch"]["items"] == [ident]
    assert record["row"]["change_state"] == "proposed"
    change = record["fix_batch"]["id"]
    cli("changes", "update", change, "--live", TODAY)
    assert "say what was checked" in cli("changes", "grade", change, "--passed", code=2)
    assert "verified" in cli("changes", "grade", change, "--passed", "--note", "audit re-run")
    assert "fixes: verified 1, failed 0" in run_cli(["changes", "summary"], cwd=project)[1]
    assert state(project, ident) == "verified"


def test_a_site_wide_batch_needs_no_family_and_holds_none(project):
    ids = [item(project, family=None), item(project, family=None, kind="tracking")]
    family_item = item(project)
    batch = actionplan.next_batch(of(project).contract)
    assert batch["family"] is None and [i["id"] for i in batch["items"]] == ids
    assert "belongs to family parts" in refusal(fix, project, [family_item], family=None)
    gated(project, change_class="fix")
    code, out, err = run_cli(["--json", "changes", "open", "--class", "fix", "--item", ids[0],
                              "--item", ids[1], "--statement", "s", "--check", "c", "--live",
                              TODAY, "--today", TODAY], cwd=project)
    assert code == 0, out + err
    change = json.loads(out)["change"]
    assert (change["family"], change["families"]) == ("site", [])
    assert verdict.gate(of(project), today=TODAY)["fix_holds"] == {}
    assert [state(project, i) for i in ids] == ["shipped"] * 2
    assert not ledgers.check_lines(project / "docs/seo/ledgers/changes.jsonl", "changes")


def test_site_scope_without_family_lists_and_holds_the_items_families(project):
    contract_text(project, "[policy]\n", '[policy]\nfix_scope = "site"\n')
    ids = [item(project, family="brands"), item(project, family=None)]
    assert "experiment that is not judged" in refusal(
        fix, project, [item(project, family="guides")], family=None)
    change = fix(project, ids, family=None, live=TODAY)
    assert (change["family"], change["families"]) == ("site", ["brands"])
    assert set(verdict.gate(of(project), today=TODAY)["fix_holds"]) == {"brands"}


def test_an_experiment_still_needs_a_family(project):
    code, _, err = run_cli(["changes", "open", "--statement", "s", "--metric", "m",
                            "--direction", "up", "--today", TODAY], cwd=project)
    assert code == 2 and "--family" in err


def test_queue_holds_a_family_with_accepted_fixes_but_the_gate_does_not(project):
    item(project, family="brands", accept=False)
    item(project, family="guides", kind="edge")
    item(project)
    wanted = [{"family": name, "kind": "code", "evidence": "e", "direction": "up"}
              for name in ("parts", "brands", "guides")]
    rows = queue.build(of(project), TODAY, TODAY, wanted)["items"]
    held = {r["family"] for r in rows
            if "has accepted fixes: ship them first" in " ".join(r["reasons"])}
    assert held == {"parts"}
    assert "parts" not in verdict.gate(of(project), today=TODAY)["fix_holds"]
