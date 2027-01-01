"""The change class ``fix``: its gate, its action items, the settle window, the queue hold."""

from __future__ import annotations

import json
import re
import subprocess
import sys

import pytest

from conftest import run_cli

from creo_seo import actionplan, baseline, envelope, fixes, ledgers, resolver, runstore, verdict, weekly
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


def opened(root, today=TODAY):
    if fixes.active(of(root).contract) is None:
        fixes.start(of(root), today, [])


def fix(root, items, family="parts", today=TODAY, run=True, **kw):
    if run:
        opened(root, today)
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


def test_batch_size_and_several_open_changes_in_one_run(project):
    contract_text(project, "[policy]\n", "[policy]\nfixes_per_batch = 1\n")
    ids = [item(project), item(project)]
    assert "too many items" in refusal(fix, project, ids)
    fix(project, ids[:1])
    fix(project, ids[1:])  # same family, same run
    assert [state(project, i) for i in ids] == ["in_progress"] * 2


def test_what_stops_a_fix(project):
    ident = item(project)
    with pytest.raises(verdict.GateRefused, match="baseline-ship-fixes"):
        fix(project, [ident], run=False)
    opened(project)
    assert "experiment that is not judged (CH-002)" in refusal(
        fix, project, [item(project, family="guides")], family="guides")
    assert "open alarm" in refusal(fix, project, [ident], open_alarms=["sitemap_move"])
    assert state(project, ident) == "accepted"


def test_a_pause_and_a_due_experiment_do_not_stop_a_fix(project):
    contract_text(project, "paused = false",
                  'paused = true\npaused_reason = "owner"\npaused_date = 2026-12-29')
    assert fix(project, [item(project)], today="2027-01-11")["class"] == "fix"


def test_the_weekly_gate_names_the_fix_run(project):
    answer = gated(project, change_class="fix")
    assert not answer["change_allowed"] and "baseline-ship-fixes" in answer["reasons"][0]
    assert "fix" not in gated(project)


def test_an_alarm_fix_is_allowed(project):
    ident = item(project)
    change = fix(project, [ident], open_alarms=["sitemap_move"], addresses="sitemap_move")
    assert change["addresses"] == "sitemap_move"


def test_experiment_stops_do_not_apply(project):
    experiment(project, family="brands", live=TODAY)  # the one experiment of the run
    ident = item(project)
    updates = [{"kind": "ranking", "end": "2027-01-02"}, {"kind": "ranking", "end": "2027-01-03"}]
    assert gated(project, LATER, updates=updates)["recovery"]["state"] == "stopped"
    assert fix(project, [ident], today=LATER)["class"] == "fix"


def test_one_fix_and_one_experiment_on_different_families(project):
    fix(project, [item(project)])
    assert "items in progress or shipped" in refusal(experiment, project)
    assert experiment(project, family="brands")["opened"] == TODAY
    answer = gated(project, family="parts")
    assert answer["families"]["parts"]["change_allowed"] is False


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

    opened_change = ["changes", "open", "--family", "parts", "--statement", "Fix canonicals.",
                     "--class", "fix", "--item", ident]
    assert "baseline-ship-fixes" in cli(*opened_change, "--check", "c", code=1)
    cli("fixes", "start")
    assert "drop --metric" in cli(*opened_change, "--check", "c", "--metric", "m", code=2)
    assert "--class fix" in cli("changes", "open", "--family", "parts", "--statement", "s",
                                "--item", ident, code=2)
    assert "--metric, --direction" in cli("changes", "open", "--family", "parts",
                                          "--statement", "s", code=2)
    assert "baseline-ship-fixes" in cli("weekly", "gate", "--class", "fix", "--family", "parts",
                                        code=1)
    assert "[fix]" in cli(*opened_change, "--check", "audit passes")
    listing = cli("changes", "list")
    assert "[fix]" in listing and "[experiment]" in listing and ident in listing
    change = verdict.changes(of(project))[-1]["id"]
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
    opened(project)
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


# -- the fix run ---------------------------------------------------------------

YES = "yes, merge it"


def git(root, *args):
    return subprocess.run(["git", "-c", "user.name=sample", "-c", "user.email=s@example.com",
                           *args], cwd=root, check=True, capture_output=True, text=True).stdout


def commit(root, message="work"):
    git(root, "add", "-A")
    git(root, "commit", "-qm", message, "--allow-empty")
    return git(root, "rev-parse", "HEAD").strip()


@pytest.fixture
def repo(project, tmp_path):
    """The project as a git checkout with a fake merge command that only writes a log."""
    log = tmp_path / "merge.log"
    script = tmp_path / "merge.py"
    script.write_text(f"import sys\nopen({str(log)!r}, 'a').write(' '.join(sys.argv[1:]) + '\\n')\n")
    contract_text(project, "[repo.commands]\n",
                  f'[repo.commands]\nmerge = "{sys.executable} {script} {{pr}} {{commit}}"\n')
    contract_text(project, 'verify = "python3 -m compileall -q scripts"\n', "")
    git(project, "init", "-q", "-b", "seo/fixes")
    commit(project, "start")
    project_log = log
    return project, project_log


def open_batch(root, ids, family="parts"):
    return fix(root, ids, family=family)


def local(root, ids, state_="passed"):
    commit(root)
    return fixes.verified_local(of(root), TODAY, [f"{i}={state_}:seen" for i in ids])


def merged(root, ids):
    local(root, ids)
    fixes.approve_merge(of(root), TODAY, pr="7", owner_said=YES, checks="passing")
    return fixes.merge(of(root), TODAY, checks="passing")


def stop(call, *args, **kw):
    with pytest.raises(fixes.FixesError) as caught:
        call(*args, **kw)
    return str(caught.value)


def test_start_refusals_resume_and_pause(project, monkeypatch):
    assert "not confirmed" in stop(fixes.start, of(project), TODAY, [])
    item(project, accept=False)
    assert "not confirmed" in stop(fixes.start, of(project), TODAY, [])
    ident = item(project)
    item(project, kind="edge")
    assert "interactive only" in stop(fixes.start, of(project), TODAY, [], unattended=True)
    monkeypatch.setenv("CREO_SEO_UNATTENDED", "1")
    assert "interactive only" in stop(fixes.start, of(project), TODAY, [])
    monkeypatch.delenv("CREO_SEO_UNATTENDED")
    contract_text(project, "paused = false",
                  'paused = true\npaused_reason = "owner"\npaused_date = 2026-12-29')
    first = fixes.start(of(project), TODAY, [], split=True)
    assert first["paused"] and not first["resumed"] and first["split"]
    assert first["batches"][0]["items"] == [ident] and len(first["owner_items"]) == 1
    again = fixes.start(of(project), LATER, [])
    assert again["resumed"] and again["run_date"] == TODAY and again["split"]


def test_a_blocked_batch_does_not_stop_the_others(project):
    item(project, family="guides")
    ident = item(project)
    found = fixes.start(of(project), TODAY, [])
    blocked = {b["family"]: b["blocked"] for b in found["batches"]}
    assert "experiment" in blocked["guides"] and blocked["parts"] is None
    assert fix(project, [ident])["ship_run"] == TODAY


def test_the_merge_needs_a_local_check_and_an_approval_of_that_commit(repo, monkeypatch):
    root, log = repo
    ident = item(root)
    open_batch(root, [ident])
    assert "not verified locally" in stop(fixes.merge, of(root), TODAY, checks="passing")
    assert "not verified locally" in stop(fixes.approve_merge, of(root), TODAY, pr="7",
                                          owner_said=YES, checks="passing")
    (root / "change.txt").write_text("fix")
    assert "commit first" in stop(fixes.verified_local, of(root), TODAY, [f"{ident}=passed:ok"])
    first = local(root, [ident])
    assert "no approval" in stop(fixes.merge, of(root), TODAY, checks="passing")
    assert "owner's own words" in stop(fixes.approve_merge, of(root), TODAY, pr="7",
                                       owner_said=" ", checks="passing")
    assert "failing" in stop(fixes.approve_merge, of(root), TODAY, pr="7", owner_said=YES,
                             checks="failing")
    assert "--pr" in stop(fixes.approve_merge, of(root), TODAY, pr="--admin", owner_said=YES,
                          checks="passing")
    fixes.approve_merge(of(root), TODAY, pr="7", owner_said=YES, checks="passing")
    for state_ in ("pending", "failing", "unknown", None):
        assert "checks are" in stop(fixes.merge, of(root), TODAY, checks=state_)
    commit(root, "one more")  # a new commit voids the approval
    assert "new commit" in stop(fixes.merge, of(root), TODAY, checks="passing")
    assert local(root, [ident])["commit"] != first["commit"]
    assert "no approval" in stop(fixes.merge, of(root), TODAY, checks="passing")
    fixes.approve_merge(of(root), TODAY, pr="7", owner_said=YES, checks="none")
    monkeypatch.setenv("CREO_SEO_UNATTENDED", "1")
    assert "interactive only" in stop(fixes.merge, of(root), TODAY, checks="passing")
    monkeypatch.delenv("CREO_SEO_UNATTENDED")
    assert not log.exists()
    done = fixes.merge(of(root), TODAY, checks="passing")
    assert log.read_text() == f"7 {done['commit']}\n"


@pytest.mark.parametrize("command", [
    "tool merge --admin {pr}", "tool merge {pr} --force", "tool merge -f {pr}",
    "git push --force-with-lease origin main", "git push origin +{branch}:main",
    "tool merge --no-verify {pr}", "tool merge --skip-checks {pr}",
    "tool merge --bypass-protection {pr}"])
def test_a_forcing_command_is_refused(repo, command):
    root, log = repo
    path = root / ".creo/seo.toml"
    path.write_text(re.sub(r'merge = ".*"', f'merge = "{command}"', path.read_text()))
    ident = item(root)
    open_batch(root, [ident])
    local(root, [ident])
    fixes.approve_merge(of(root), TODAY, pr="7", owner_said=YES, checks="passing")
    assert "forces, skips checks" in stop(fixes.merge, of(root), TODAY, checks="passing")
    assert fixes.command_problem("scripts/merge.sh {pr} {commit}") is None
    code, out, _ = run_cli(["doctor"], cwd=root)
    assert "repo.commands.merge" in out and "refused" in out


def test_a_merge_command_pins_the_commit_and_does_not_queue(repo):
    root, log = repo
    assert fixes.command_problem("scripts/release.sh") is None
    assert "only queues" in fixes.command_problem("tool merge --auto {pr} {commit}", "merge")
    path = root / ".creo/seo.toml"
    path.write_text(re.sub(r'merge = ".*"', 'merge = "tool merge {pr}"', path.read_text()))
    ident = item(root)
    open_batch(root, [ident])
    local(root, [ident])
    fixes.approve_merge(of(root), TODAY, pr="7", owner_said=YES, checks="passing")
    assert "does not take {commit}" in stop(fixes.merge, of(root), TODAY, checks="passing")
    assert not log.exists()
    code, out, _ = run_cli(["doctor"], cwd=root)
    assert "does not take {commit}" in out


def test_a_release_has_its_own_approval(repo):
    root, log = repo
    path = root / ".creo/seo.toml"
    path.write_text(path.read_text().replace(
        "[repo.commands]\n", f'[repo.commands]\nrelease = "{sys.executable} -c pass"\n'))
    ident = item(root)
    open_batch(root, [ident])
    merged(root, [ident])
    assert "its own approval" in stop(fixes.release, of(root), TODAY)
    assert "not released" in stop(fixes.live, of(root), TODAY, [f"{ident}=passed:ok"],
                                  deployed="seen")
    fixes.approve_release(of(root), TODAY, "yes, release it")
    assert fixes.release(of(root), TODAY)["by"] == "command"


def test_two_rounds_and_the_same_item_failing_twice(repo):
    root, _ = repo
    good, bad = item(root), item(root)
    open_batch(root, [good, bad])
    merged(root, [good, bad])
    assert "not merged" not in stop(fixes.live, of(root), TODAY, [f"{good}=passed:ok"],
                                    deployed="seen")  # every item of the batch is needed
    assert "--deployed" in stop(fixes.live, of(root), TODAY,
                                [f"{good}=passed:ok", f"{bad}=failed:still"])
    found = fixes.live(of(root), TODAY, [f"{good}=passed:ok", f"{bad}=failed:still wrong"],
                       deployed="the deploy record")
    assert found["verified"] == [good] and found["failed"] == [bad]
    assert (state(root, good), state(root, bad)) == ("verified", "accepted")
    second = open_batch(root, [bad])
    assert "not merged" in stop(fixes.live, of(root), TODAY, [f"{bad}=passed:ok"], deployed="x")
    merged(root, [bad])
    found = fixes.live(of(root), TODAY, [f"{bad}=failed:the same"], deployed="seen")
    assert list(found["stopped"]) == [bad] and len(found["stopped"][bad]) == 2
    assert verdict.changes(of(root))[-1]["id"] == second["id"]
    assert "failed twice" in refusal(fix, root, [bad])
    assert fixes.start(of(root), TODAY, [])["batches"] == []


def test_take_out_and_round_cap(repo):
    root, _ = repo
    contract_text(root, "[policy]\n", "[policy]\nfix_rounds = 1\n")
    ident, other = item(root), item(root)
    open_batch(root, [ident, other])
    local(root, [ident], "passed") if False else None
    commit(root)
    fixes.verified_local(of(root), TODAY, [f"{ident}=failed:wrong", f"{other}=passed:ok"])
    assert "failed locally" in stop(fixes.approve_merge, of(root), TODAY, pr="7",
                                    owner_said=YES, checks="passing")
    assert fixes.take_out(of(root), TODAY, ident, "not fixed")["withdrawn"] is False
    assert state(root, ident) == "accepted"
    of_run = fixes.active(of(root).contract)
    of_run["round"] = 2
    fixes._save(of(root).contract, of_run)
    assert "used its 1 round" in refusal(fix, root, [ident])


def test_waiting_is_never_fixed_and_finish_needs_everything(repo):
    root, _ = repo
    ident = item(root)
    open_batch(root, [ident])
    assert "is not checked live" in stop(fixes.finish, of(root), TODAY)
    merged(root, [ident])
    found = fixes.live(of(root), TODAY, [f"{ident}=waiting:2027-02-01:not indexed yet"],
                       deployed="seen")
    assert found["waiting"] == [ident] and state(root, ident) == "shipped"
    gaps = stop(fixes.finish, of(root), TODAY)
    assert "second audit is missing" in gaps and "report is missing" in gaps


def test_one_answer_gives_one_record_per_console_action(repo):
    root, _ = repo
    contract_text(root, "paused = false",
                  'paused = true\npaused_reason = "owner"\npaused_date = 2026-12-29')
    ident = item(root)
    open_batch(root, [ident])
    one, two = "https://www.example.com/parts/a/", "https://www.example.com/parts/b/"
    actions = [f"console.request_indexing={one}", f"console.request_indexing={two}",
               "console.removals=" + one]
    assert "follows the live check" in stop(fixes.approve_consoles, of(root), TODAY, actions,
                                            YES)
    merged(root, [ident])
    fixes.live(of(root), TODAY, [f"{ident}=passed:ok"], deployed="seen")
    found = fixes.approve_consoles(of(root), TODAY, actions, "yes, all of these")
    assert [a["target"] for a in found["approved"]] == [one, two]
    assert len(found["refused"]) == 1
    contract = of(root).contract
    assert len(fixes.active(contract)["consoles"]) == 2
    assert fixes.console_approved(contract, "console.request_indexing", one, TODAY)
    assert not fixes.console_approved(contract, "console.request_indexing",
                                      "https://www.example.com/parts/c/", TODAY)


def test_the_second_audit_reopens_and_proposes(repo):
    root, _ = repo
    ident = item(root)
    open_batch(root, [ident])
    merged(root, [ident])
    assert "not live yet" in stop(fixes.recheck, of(root), TODAY)
    fixes.live(of(root), TODAY, [f"{ident}=passed:ok"], deployed="seen")
    assert "nothing was read" in stop(fixes.recheck, of(root), TODAY)
    runstore.save_json(of(root).contract, TODAY, "checks/site-verify.json", {"findings": []})
    found = fixes.recheck(of(root), TODAY)
    assert found["not_fixed"] == [] and found["round"] == 1
    (runstore.run_dir(of(root).contract, TODAY) / fixes.REPORT).write_text("Report.\n")
    assert fixes.finish(of(root), TODAY)["open"] == []
    assert fixes.active(of(root).contract) is None


def test_what_is_still_reported_goes_back_and_new_problems_are_only_proposed(repo):
    root, _ = repo

    def row(ident, message, family="parts"):
        return {"id": ident, "step": "codebase", "source": baseline.ADDED_FILE, "kind": "code",
                "level": "fail", "family": family, "message": message, "state": "measured",
                "evidence": "scripts/x.py:1", "catalog_id": None}

    contract = of(root).contract
    old = row("f-1", "canonical is wrong")
    runstore.save_json(contract, "2026-12-28", "baseline.json",
                       {"finished_at": "2026-12-28T10:00:00Z"})
    runstore.save_json(contract, "2026-12-28", "lists/findings.json", {"findings": [old]})
    ident = item(root, findings=["f-1"])
    open_batch(root, [ident])
    merged(root, [ident])
    fixes.live(of(root), TODAY, [f"{ident}=passed:ok"], deployed="seen")
    runstore.save_json(contract, TODAY, "checks/site-verify.json", {"findings": []})
    runstore.save_json(contract, TODAY, baseline.ADDED_FILE,
                       {"findings": [old, row("f-2", "the title is gone")]})
    found = fixes.recheck(of(root), TODAY)
    assert [r["id"] for r in found["not_fixed"]] == [ident]
    assert found["new"][0]["regression"] and found["round"] == 2
    assert state(root, ident) == "accepted"
    assert [actionplan.items(of(root).contract)[i]["state"] for i in found["proposed"]] \
        == ["proposed"]


def test_status_names_the_next_step(repo):
    root, _ = repo
    assert fixes.status(of(root), TODAY, [])["run"] is None
    ident = item(root)
    fixes.start(of(root), TODAY, [])
    assert "fix the next batch" in fixes.status(of(root), TODAY, [])["next"]
    open_batch(root, [ident])
    assert "verified-local" in fixes.status(of(root), TODAY, [])["next"]
    local(root, [ident])
    assert "approve-merge" in fixes.status(of(root), TODAY, [])["next"]
    code, out, err = run_cli(["fixes", "status", "--today", TODAY], cwd=root)
    assert code == 0 and "next:" in out, err
    code, out, err = run_cli(["fixes", "approve-merge", "--pr", "7", "--checks", "passing",
                              "--today", TODAY], cwd=root)
    assert code == 0 and "nothing is approved yet" in out, err
